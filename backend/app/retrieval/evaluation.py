"""Reproducible Phase 5 Step 5.7 retrieval ablation & SQL metric evaluation."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import statistics
import time
from collections import defaultdict
from pathlib import Path
from typing import Any, Mapping, Sequence

from backend.app.embeddings.benchmark.embedding_encoder import encode_texts
from backend.app.embeddings.benchmark.model_config import CANDIDATE_MODELS
from backend.app.embeddings.benchmark.model_loader import LoadedCandidateModel, load_candidate_model
from backend.app.embeddings.benchmark.retrieval_metrics import (
    ndcg_at_k,
    precision_at_k,
    recall_at_k,
    reciprocal_rank,
)
from backend.app.retrieval.cross_encoder_reranker import (
    LoadedReranker,
    get_reranker,
    rerank_rrf_candidates,
)
from backend.app.retrieval.financial_metric_retrieval import (
    FinancialMetricQuery,
    FinancialMetricRetrievalStatus,
    retrieve_financial_metrics,
    retrieve_metrics_for_query,
)
from backend.app.retrieval.fts_search import search_fts
from backend.app.retrieval.hybrid_rrf import compute_rrf_fusion
from backend.app.retrieval.query_preprocessor import preprocess_query
from backend.app.retrieval.vector_search import search_by_vector

DEFAULT_QUERIES_PATH = "data/metadata/embedding_benchmark_queries.jsonl"
DEFAULT_EVAL_DIR = "reports/retrieval_evaluation"


def sha256_file(path: str | Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def compute_metrics_at_cutoffs(
    ranked_ids: Sequence[str],
    relevance_grades: Mapping[str, int | float],
) -> dict[str, float]:
    """Compute Recall@5/10/25, MRR, nDCG@5/10/25, and Hit@5/10/25."""
    # Deduplicate ranked_ids preserving order so duplicate chunks never inflate recall
    dedup_ids: list[str] = []
    seen: set[str] = set()
    for cid in ranked_ids:
        if cid not in seen:
            seen.add(cid)
            dedup_ids.append(cid)

    rel_set = {cid for cid, g in relevance_grades.items() if g > 0}
    r5 = recall_at_k(dedup_ids, rel_set, 5)
    r10 = recall_at_k(dedup_ids, rel_set, 10)
    r25 = recall_at_k(dedup_ids, rel_set, 25)
    return {
        "recall_at_5": round(r5, 4),
        "recall_at_10": round(r10, 4),
        "recall_at_25": round(r25, 4),
        "precision_at_5": round(precision_at_k(dedup_ids, rel_set, 5), 4),
        "precision_at_10": round(precision_at_k(dedup_ids, rel_set, 10), 4),
        "mrr": round(reciprocal_rank(dedup_ids, rel_set), 4),
        "ndcg_at_5": round(ndcg_at_k(dedup_ids, relevance_grades, 5), 4),
        "ndcg_at_10": round(ndcg_at_k(dedup_ids, relevance_grades, 10), 4),
        "ndcg_at_25": round(ndcg_at_k(dedup_ids, relevance_grades, 25), 4),
        "hit_at_5": 1.0 if r5 > 0 else 0.0,
        "hit_at_10": 1.0 if r10 > 0 else 0.0,
        "hit_at_25": 1.0 if r25 > 0 else 0.0,
    }


def aggregate_metric_rows(rows: Sequence[Mapping[str, float]]) -> dict[str, float]:
    if not rows:
        return {"count": 0}
    keys = [
        "recall_at_5", "recall_at_10", "recall_at_25",
        "precision_at_5", "precision_at_10",
        "mrr",
        "ndcg_at_5", "ndcg_at_10", "ndcg_at_25",
        "hit_at_5", "hit_at_10", "hit_at_25",
    ]
    out: dict[str, float] = {"count": len(rows)}
    for k in keys:
        out[k] = round(sum(float(r[k]) for r in rows) / len(rows), 4)
    return out


def round_robin_baseline_merge(
    dense_ids: Sequence[str],
    fts_ids: Sequence[str],
    *,
    limit: int = 25,
) -> list[str]:
    """Deterministic non-RRF baseline: interleave dense & FTS ranks without score comparison."""
    merged: list[str] = []
    seen: set[str] = set()
    max_len = max(len(dense_ids), len(fts_ids))
    for i in range(max_len):
        for seq in (dense_ids, fts_ids):
            if i < len(seq):
                cid = seq[i]
                if cid not in seen:
                    seen.add(cid)
                    merged.append(cid)
                    if len(merged) >= limit:
                        return merged
    return merged


def summarize_latencies(values_ms: Sequence[float]) -> dict[str, float]:
    if not values_ms:
        return {"count": 0, "mean_ms": 0.0, "median_ms": 0.0, "p95_ms": 0.0, "min_ms": 0.0, "max_ms": 0.0}
    s = sorted(values_ms)
    p95_idx = int(0.95 * (len(s) - 1))
    return {
        "count": len(s),
        "mean_ms": round(statistics.mean(s), 3),
        "median_ms": round(statistics.median(s), 3),
        "p95_ms": round(s[p95_idx], 3),
        "min_ms": round(s[0], 3),
        "max_ms": round(s[-1], 3),
    }


def evaluate_sql_metric_suite(database_url: str | None = None) -> dict[str, Any]:
    """Evaluate structured SQL financial metric retrieval across supported & edge cases."""
    cases = [
        ("SQL-01", "What was Apple's revenue in FY2024?", "FOUND", "391035000000.000000"),
        ("SQL-02", "What was Apple's net income in FY2025?", "FOUND", "112010000000.000000"),
        ("SQL-03", "What was Apple's diluted earnings per share in FY2024?", "FOUND", "6.080000"),
        ("SQL-04", "What were Apple's total assets in FY2026?", "FOUND", "404548000000.000000"),
        ("SQL-05", "What was Microsoft's revenue in FY2025?", "FOUND", "281724000000.000000"),
        ("SQL-06", "What was Microsoft's net income in FY2024?", "FOUND", "88136000000.000000"),
        ("SQL-07", "What was Microsoft's operating income in FY2025?", "FOUND", "128528000000.000000"),
        ("SQL-08", "What was Microsoft's operating cash flow in FY2025?", "FOUND", "136162000000.000000"),
        ("SQL-09", "What was TCS's consolidated revenue in FY2024?", "FOUND", "240893.000000"),
        ("SQL-10", "Show TCS standalone revenue in FY2025.", "FOUND", "214853.000000"),
        ("SQL-11", "What was TCS's consolidated net income in FY2025?", "FOUND", "48797.000000"),
        ("SQL-12", "What was Reliance's revenue in FY2024?", "NOT_FOUND", None),
        ("SQL-13", "What was Apple's free cash flow in FY2024?", "NOT_FOUND", None),
        ("SQL-14", "What was its revenue?", "AMBIGUOUS_QUERY", None),
        ("SQL-15", "Explain Apple's supply chain risks in FY2024", "UNSUPPORTED_METRIC", None),
    ]

    results = []
    latencies = []
    passed = 0
    for cid, q_text, exp_status, exp_val in cases:
        res = retrieve_metrics_for_query(q_text, database_url=database_url)
        latencies.append(res.query_latency_ms)
        actual_val = str(res.records[0].normalized_value) if res.records else None
        ok = (res.status.value == exp_status) and (exp_val is None or actual_val == exp_val)
        if ok:
            passed += 1
        results.append({
            "case_id": cid,
            "query": q_text,
            "expected_status": exp_status,
            "actual_status": res.status.value,
            "expected_value": exp_val,
            "actual_value": actual_val,
            "unit": res.records[0].unit if res.records else None,
            "reporting_basis": res.records[0].reporting_basis if res.records else None,
            "latency_ms": res.query_latency_ms,
            "passed": ok,
        })

    # Direct typed conflict/multi-year check
    multi_yr = retrieve_financial_metrics(
        FinancialMetricQuery(
            ticker_symbols=["AAPL"],
            metric_codes=["REVENUE"],
            fiscal_years=["FY2024", "FY2025", "FY2026"],
            reporting_bases=["CONSOLIDATED"],
        ),
        database_url=database_url,
    )

    return {
        "total_cases": len(cases),
        "passed_cases": passed,
        "accuracy": round(passed / len(cases), 4),
        "multi_year_aapl_revenue_count": multi_yr.record_count,
        "latency_stats": summarize_latencies(latencies),
        "cases": results,
    }


def run_ablation_benchmark(
    *,
    queries_path: str = DEFAULT_QUERIES_PATH,
    output_dir: str = DEFAULT_EVAL_DIR,
    device: str = "mps",
    database_url: str | None = None,
    loaded_emb: LoadedCandidateModel | None = None,
    loaded_rerank: LoadedReranker | None = None,
) -> dict[str, Any]:
    """Run all 5 chunk retrieval configs + SQL evaluation on the 48-query dataset."""
    os.makedirs(output_dir, exist_ok=True)
    dataset_sha256 = sha256_file(queries_path)
    with open(queries_path, encoding="utf-8") as f:
        queries = [json.loads(line) for line in f if line.strip()]

    emb_model = loaded_emb or load_candidate_model(CANDIDATE_MODELS["bge-base"], device=device)
    rerank_model = loaded_rerank or get_reranker(device=device)

    # Warmup
    _q0 = preprocess_query(queries[0]["query_text"])
    _v0 = encode_texts(emb_model.model, CANDIDATE_MODELS["bge-base"], [_q0.original_query], is_query=True, batch_size=1)[0]
    _ = search_by_vector(_v0, top_k=5, filters=_q0.metadata_filters, database_url=database_url)
    _ = search_fts(_q0.fts_query, filters=_q0.metadata_filters, top_k=5, database_url=database_url)

    configs = [
        "DENSE_ONLY",
        "FTS_ONLY",
        "DENSE_FTS_NO_RRF",
        "DENSE_FTS_RRF",
        "DENSE_FTS_RRF_RERANK",
    ]
    per_cfg_rows: dict[str, list[dict[str, float]]] = {c: [] for c in configs}
    by_company: dict[str, dict[str, list[dict[str, float]]]] = {c: defaultdict(list) for c in configs}
    by_chunk_type: dict[str, dict[str, list[dict[str, float]]]] = {c: defaultdict(list) for c in configs}
    by_category: dict[str, dict[str, list[dict[str, float]]]] = {c: defaultdict(list) for c in configs}
    by_complexity: dict[str, dict[str, list[dict[str, float]]]] = {c: defaultdict(list) for c in configs}

    lat_prep: list[float] = []
    lat_dense: list[float] = []
    lat_fts: list[float] = []
    lat_no_rrf: list[float] = []
    lat_rrf: list[float] = []
    lat_rerank_prep: list[float] = []
    lat_rerank_inf: list[float] = []
    lat_rerank_total: list[float] = []
    lat_e2e_rrf: list[float] = []
    lat_e2e_rerank: list[float] = []

    query_records: list[dict[str, Any]] = []

    for q in queries:
        qid = q["query_id"]
        qtext = q["query_text"]
        grades = {r["chunk_id"]: r["relevance_grade"] for r in q["relevant_chunks"]}

        t_p0 = time.perf_counter()
        pq = preprocess_query(qtext)
        prep_ms = (time.perf_counter() - t_p0) * 1000.0
        lat_prep.append(prep_ms)

        # A. Dense-Only (40 candidates)
        t_d0 = time.perf_counter()
        q_vec = encode_texts(emb_model.model, CANDIDATE_MODELS["bge-base"], [pq.original_query], is_query=True, batch_size=1)[0]
        dense_res = search_by_vector(q_vec, top_k=40, filters=pq.metadata_filters, database_url=database_url)
        dense_ms = (time.perf_counter() - t_d0) * 1000.0
        lat_dense.append(dense_ms)
        dense_ids = [r["chunk_id"] for r in dense_res]

        # B. FTS-Only (40 candidates)
        t_f0 = time.perf_counter()
        fts_res = search_fts(pq.fts_query, filters=pq.metadata_filters, top_k=40, database_url=database_url)
        fts_ms = (time.perf_counter() - t_f0) * 1000.0
        lat_fts.append(fts_ms)
        fts_ids = [r.chunk_id for r in fts_res]

        # C. Dense + FTS without RRF (interleaved baseline up to 25)
        t_nr0 = time.perf_counter()
        no_rrf_ids = round_robin_baseline_merge(dense_ids, fts_ids, limit=25)
        no_rrf_ms = (time.perf_counter() - t_nr0) * 1000.0
        lat_no_rrf.append(no_rrf_ms)

        # D. Dense + FTS + RRF (k=20, top 25)
        t_r0 = time.perf_counter()
        fused, uniq_count = compute_rrf_fusion(dense_res, fts_res, k=20, dense_weight=1.0, fts_weight=1.0, final_top_k=25)
        rrf_ms = (time.perf_counter() - t_r0) * 1000.0
        lat_rrf.append(rrf_ms)
        rrf_ids = [c.chunk_id for c in fused]
        lat_e2e_rrf.append(prep_ms + dense_ms + fts_ms + rrf_ms)

        # E. Dense + FTS + RRF + Cross-Encoder Rerank (top 25 -> top 8)
        from backend.app.retrieval.hybrid_rrf import HybridSearchResponse, RRFConfigSummary

        rrf_resp = HybridSearchResponse(
            original_query=pq.original_query,
            preprocessed_query=pq,
            metadata_filters=pq.metadata_filters,
            dense_status="OK",
            fts_status="OK",
            retrieval_warnings=[],
            dense_candidate_count=len(dense_res),
            fts_candidate_count=len(fts_res),
            unique_candidate_count=uniq_count,
            final_candidate_count=len(fused),
            rrf_config=RRFConfigSummary(k=60, dense_weight=1.0, fts_weight=1.0, dense_top_k=40, fts_top_k=40, final_top_k=25),
            dense_latency_ms=round(dense_ms, 3),
            fts_latency_ms=round(fts_ms, 3),
            fusion_latency_ms=round(rrf_ms, 3),
            total_latency_ms=round(prep_ms + dense_ms + fts_ms + rrf_ms, 3),
            candidates=fused,
        )
        rerank_resp = rerank_rrf_candidates(rrf_resp, final_top_k=8, batch_size=16, loaded_reranker=rerank_model)
        rerank_ids = [c.chunk_id for c in rerank_resp.candidates]
        lat_rerank_prep.append(rerank_resp.input_prep_time_ms)
        lat_rerank_inf.append(rerank_resp.inference_time_ms)
        lat_rerank_total.append(rerank_resp.total_reranking_time_ms)
        lat_e2e_rerank.append(prep_ms + dense_ms + fts_ms + rrf_ms + rerank_resp.total_reranking_time_ms)

        cfg_lists = {
            "DENSE_ONLY": dense_ids[:25],
            "FTS_ONLY": fts_ids[:25],
            "DENSE_FTS_NO_RRF": no_rrf_ids,
            "DENSE_FTS_RRF": rrf_ids,
            "DENSE_FTS_RRF_RERANK": rerank_ids,
        }

        q_metrics: dict[str, Any] = {}
        for cfg_name, ranked_ids in cfg_lists.items():
            m = compute_metrics_at_cutoffs(ranked_ids, grades)
            q_metrics[cfg_name] = m
            per_cfg_rows[cfg_name].append(m)
            by_category[cfg_name][q["query_category"]].append(m)
            for comp in q["companies"]:
                by_company[cfg_name][comp].append(m)
            for ct in {r["chunk_type"] for r in q["relevant_chunks"]}:
                by_chunk_type[cfg_name][ct].append(m)
            comp_label = "multi_evidence" if q.get("multi_evidence") else "single_evidence"
            by_complexity[cfg_name][comp_label].append(m)
            if q.get("multi_document"):
                by_complexity[cfg_name]["multi_document"].append(m)

        query_records.append({
            "query_id": qid,
            "query_text": qtext,
            "query_category": q["query_category"],
            "companies": q["companies"],
            "expected_chunk_ids": list(grades.keys()),
            "top_ids": {k: v[:5] for k, v in cfg_lists.items()},
            "metrics": q_metrics,
            "latencies_ms": {
                "prep": round(prep_ms, 3),
                "dense": round(dense_ms, 3),
                "fts": round(fts_ms, 3),
                "rrf": round(rrf_ms, 3),
                "rerank_total": rerank_resp.total_reranking_time_ms,
            },
        })

    aggregate = {cfg: aggregate_metric_rows(rows) for cfg, rows in per_cfg_rows.items()}
    category_breakdown = {
        "by_company": {cfg: {k: aggregate_metric_rows(v) for k, v in sorted(d.items())} for cfg, d in by_company.items()},
        "by_chunk_type": {cfg: {k: aggregate_metric_rows(v) for k, v in sorted(d.items())} for cfg, d in by_chunk_type.items()},
        "by_category": {cfg: {k: aggregate_metric_rows(v) for k, v in sorted(d.items())} for cfg, d in by_category.items()},
        "by_complexity": {cfg: {k: aggregate_metric_rows(v) for k, v in sorted(d.items())} for cfg, d in by_complexity.items()},
    }
    latency_summary = {
        "model_load_time_ms": {
            "bge_base_embedding": round(emb_model.load_time_sec * 1000.0, 3),
            "bge_reranker_base": rerank_model.load_time_ms,
        },
        "query_preprocessing": summarize_latencies(lat_prep),
        "dense_retrieval": summarize_latencies(lat_dense),
        "fts_retrieval": summarize_latencies(lat_fts),
        "baseline_no_rrf_merge": summarize_latencies(lat_no_rrf),
        "rrf_fusion": summarize_latencies(lat_rrf),
        "reranker_prep": summarize_latencies(lat_rerank_prep),
        "reranker_inference": summarize_latencies(lat_rerank_inf),
        "reranker_total": summarize_latencies(lat_rerank_total),
        "end_to_end_rrf": summarize_latencies(lat_e2e_rrf),
        "end_to_end_rrf_plus_rerank": summarize_latencies(lat_e2e_rerank),
    }
    sql_eval = evaluate_sql_metric_suite(database_url=database_url)

    out_p = Path(output_dir)
    with open(out_p / "query_level_results.jsonl", "w", encoding="utf-8") as f:
        for rec in query_records:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    (out_p / "aggregate_metrics.json").write_text(json.dumps(aggregate, indent=2), encoding="utf-8")
    (out_p / "category_metrics.json").write_text(json.dumps(category_breakdown, indent=2), encoding="utf-8")
    (out_p / "latency_metrics.json").write_text(json.dumps(latency_summary, indent=2), encoding="utf-8")
    (out_p / "sql_metric_evaluation.json").write_text(json.dumps(sql_eval, indent=2), encoding="utf-8")

    with open(out_p / "ablation_comparison.csv", "w", newline="", encoding="utf-8") as cf:
        writer = csv.writer(cf)
        writer.writerow(["configuration", "count", "recall_at_5", "recall_at_10", "recall_at_25", "mrr", "ndcg_at_5", "ndcg_at_10", "ndcg_at_25", "hit_at_5", "hit_at_10"])
        for cfg in configs:
            m = aggregate[cfg]
            writer.writerow([
                cfg, m["count"], m["recall_at_5"], m["recall_at_10"], m["recall_at_25"],
                m["mrr"], m["ndcg_at_5"], m["ndcg_at_10"], m["ndcg_at_25"], m["hit_at_5"], m["hit_at_10"],
            ])

    summary = {
        "dataset_path": queries_path,
        "dataset_sha256": dataset_sha256,
        "query_count": len(queries),
        "embedding_model": emb_model.model_id,
        "embedding_revision": emb_model.revision,
        "reranker_model": rerank_model.model_name,
        "reranker_revision": rerank_model.revision,
        "device": rerank_model.device,
        "aggregate_metrics": aggregate,
        "sql_evaluation_accuracy": sql_eval["accuracy"],
    }
    (out_p / "benchmark_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Phase 5 Step 5.7 Retrieval Evaluation.")
    parser.add_argument("--queries-path", default=DEFAULT_QUERIES_PATH)
    parser.add_argument("--output-dir", default=DEFAULT_EVAL_DIR)
    parser.add_argument("--device", default="mps")
    parser.add_argument("--database-url", default=None)
    args = parser.parse_args()

    summary = run_ablation_benchmark(
        queries_path=args.queries_path,
        output_dir=args.output_dir,
        device=args.device,
        database_url=args.database_url,
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
