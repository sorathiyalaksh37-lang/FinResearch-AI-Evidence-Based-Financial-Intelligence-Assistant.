"""Unit tests for Phase 4 Step 4.5 production embedding generation & search validation."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pytest

from backend.app.db.ingest_embeddings import (
    EmbeddingIngestionError,
    format_pgvector,
    validate_vector,
)
from backend.app.embeddings.benchmark.model_config import CANDIDATE_MODELS
from backend.app.embeddings.benchmark.model_loader import LoadedCandidateModel, ModelLoadError
from backend.app.embeddings.production_generator import (
    generate_production_embeddings,
    load_validated_chunks,
)
from backend.app.retrieval.vector_search import VectorSearchError, search_by_text, search_by_vector


class _MockTokenizer:
    def encode(self, text: str, add_special_tokens: bool = True, truncation: bool = False) -> list[int]:
        toks = list(range(len(text.split())))
        return ([101] + toks + [102]) if add_special_tokens else toks


class _MockBGEBase:
    def __init__(self, dim: int = 768, fail_nan: bool = False):
        self._dim = dim
        self.max_seq_length = 512
        self.tokenizer = _MockTokenizer()
        self.fail_nan = fail_nan

    def get_sentence_embedding_dimension(self) -> int:
        return self._dim

    def encode(self, texts, batch_size=32, normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=False):
        out = np.zeros((len(texts), self._dim), dtype=np.float32)
        for i, t in enumerate(texts):
            for w in t.lower().split():
                out[i, sum(ord(c) for c in w) % self._dim] += 1.0
            if np.linalg.norm(out[i]) == 0:
                out[i, 0] = 1.0
            if normalize_embeddings:
                out[i] /= np.linalg.norm(out[i])
        if self.fail_nan:
            out[0, 0] = np.nan
        return out


def _sample_chunk_dict(cid: str = "aapl-10k-fy2024:narrative:00000:abc123def456") -> dict:
    return {
        "chunk_id": cid,
        "document_id": "aapl-10k-fy2024",
        "source_sha256": "a" * 64,
        "content_hash": "b" * 64,
        "company_name": "Apple Inc.",
        "ticker_symbol": "AAPL",
        "fiscal_year": "FY2024",
        "chunk_type": "narrative",
        "chunk_index": 0,
        "content": "Apple Inc. consolidated net sales were $391,035 million in FY2024.",
        "token_count": 16,
        "section_title": "Item 7. MD&A",
        "section_hierarchy": ["Item 7. MD&A"],
        "reporting_period": "2023-10-01 to 2024-09-28",
        "reporting_currency": "USD",
        "accounting_standard": "US GAAP",
        "reporting_basis": "CONSOLIDATED",
        "source_format": "HTML_IXBRL",
        "citation_reference_type": "SECTION_AND_HTML_ANCHOR",
        "page_number": None,
        "page_numbers": [],
        "html_anchor": "#dom_block_1",
        "sec_accession_number": "0000320193-24-000123",
        "table_id": None,
        "ixbrl_fact_ids": [],
        "source_block_ids": ["b1"],
        "metadata": {},
    }


def test_production_embedding_generation_mocked(tmp_path: Path) -> None:
    chunks_dir = tmp_path / "chunks"
    chunks_dir.mkdir()
    out_dir = tmp_path / "prod_emb"

    c1 = _sample_chunk_dict("aapl-10k-fy2024:narrative:00000:111111111111")
    c2 = _sample_chunk_dict("aapl-10k-fy2024:narrative:00001:222222222222")
    c2["chunk_index"] = 1
    c2["content"] = "Services net sales grew to $96,169 million."
    (chunks_dir / "aapl-10k-fy2024.jsonl").write_text(
        json.dumps(c1) + "\n" + json.dumps(c2) + "\n", encoding="utf-8"
    )

    mock_model = _MockBGEBase(dim=768)
    loaded = LoadedCandidateModel(
        model_key="bge-base",
        model_id="BAAI/bge-base-en-v1.5",
        model=mock_model,
        tokenizer=mock_model.tokenizer,
        revision="rev-test",
        actual_dimension=768,
        max_seq_length=512,
        parameter_count=109482240,
        device="cpu",
        load_time_sec=0.01,
    )

    with patch("backend.app.embeddings.production_generator.load_candidate_model", return_value=loaded):
        manifest = generate_production_embeddings(
            chunks_dir=str(chunks_dir),
            output_dir=str(out_dir),
            batch_size=1,
            device="cpu",
        )

    assert manifest["generated_embeddings"] == 2
    assert manifest["embedding_dimension"] == 768
    assert manifest["failed_count"] == 0
    vecs = np.load(out_dir / "vectors.npy")
    assert vecs.shape == (2, 768)
    assert np.allclose(np.linalg.norm(vecs, axis=1), 1.0, atol=1e-5)
    assert np.all(np.isfinite(vecs))


def test_duplicate_and_invalid_chunk_detection(tmp_path: Path) -> None:
    chunks_dir = tmp_path / "chunks"
    chunks_dir.mkdir()
    c1 = _sample_chunk_dict("dup-id")
    bad = {"chunk_id": "bad-id", "content": ""}
    (chunks_dir / "doc.jsonl").write_text(
        json.dumps(c1) + "\n" + json.dumps(c1) + "\n" + json.dumps(bad) + "\n",
        encoding="utf-8",
    )
    chunks, failed = load_validated_chunks(str(chunks_dir))
    assert len(chunks) == 1
    assert len(failed) == 2


def test_model_load_failure_and_empty_dir(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        load_validated_chunks(str(tmp_path / "missing"))

    chunks_dir = tmp_path / "chunks"
    chunks_dir.mkdir()
    (chunks_dir / "doc.jsonl").write_text(json.dumps(_sample_chunk_dict()) + "\n", encoding="utf-8")

    with patch(
        "backend.app.embeddings.production_generator.load_candidate_model",
        side_effect=ModelLoadError("device unavailable"),
    ):
        with pytest.raises(ModelLoadError, match="device unavailable"):
            generate_production_embeddings(chunks_dir=str(chunks_dir), output_dir=str(tmp_path / "out"))


def test_vector_validation_and_search_input_errors() -> None:
    valid = np.ones(768, dtype=np.float32) / np.sqrt(768.0)
    validate_vector(valid, 768)
    assert format_pgvector(valid).startswith("[")

    with pytest.raises(EmbeddingIngestionError, match="768-d"):
        validate_vector(np.ones(384, dtype=np.float32), 768)
    with pytest.raises(EmbeddingIngestionError, match="NaN"):
        bad = valid.copy()
        bad[0] = np.nan
        validate_vector(bad, 768)
    with pytest.raises(EmbeddingIngestionError, match="zero norm"):
        validate_vector(np.zeros(768, dtype=np.float32), 768)

    with pytest.raises(VectorSearchError, match="Invalid query vector"):
        search_by_vector(np.ones(384, dtype=np.float32))
    with pytest.raises(VectorSearchError, match="top_k"):
        search_by_vector(valid, top_k=0)
    with pytest.raises(VectorSearchError, match="non-empty"):
        search_by_text("   ")
