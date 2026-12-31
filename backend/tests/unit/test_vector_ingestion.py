"""Unit tests for Phase 4 Step 4.8 vector artifact validation & ingestion."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from backend.app.db.ingest_embeddings import EmbeddingIngestionError
from backend.app.db.vector_ingestion import validate_embedding_artifacts


def _write_artifacts(
    emb_dir: Path,
    vecs: np.ndarray,
    records: list[dict],
    *,
    manifest: dict | None = None,
) -> None:
    np.save(emb_dir / "vectors.npy", vecs)
    (emb_dir / "records.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in records),
        encoding="utf-8",
    )
    if manifest is not None:
        (emb_dir / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")


def _unit_vec(idx: int = 0, dim: int = 768) -> np.ndarray:
    v = np.zeros(dim, dtype=np.float32)
    v[idx] = 1.0
    return v


def _rec(cid: str = "cid-1", v_idx: int = 0, content_hash: str = "b" * 64, dim: int = 768) -> dict:
    return {
        "chunk_id": cid,
        "document_id": "doc-1",
        "vector_index": v_idx,
        "content_hash": content_hash,
        "model_name": "BAAI/bge-base-en-v1.5",
        "model_revision": "rev-1",
        "embedding_dimension": dim,
    }


def test_valid_artifacts_and_bad_dimension_or_norm(tmp_path: Path) -> None:
    good_dir = tmp_path / "good"
    good_dir.mkdir()
    _write_artifacts(
        good_dir,
        _unit_vec(0).reshape(1, 768),
        [_rec("cid-1", 0)],
        manifest={"model_name": "BAAI/bge-base-en-v1.5", "embedding_dimension": 768, "generated_embeddings": 1},
    )
    recs, _, _, failed = validate_embedding_artifacts(str(good_dir), expected_chunk_hashes={"cid-1": "b" * 64})
    assert len(recs) == 1
    assert failed == []

    # Wrong matrix dimension
    bad_dim_dir = tmp_path / "bad_dim"
    bad_dim_dir.mkdir()
    _write_artifacts(bad_dim_dir, np.ones((1, 384), dtype=np.float32), [_rec("cid-1", 0, dim=384)])
    with pytest.raises(EmbeddingIngestionError, match="768"):
        validate_embedding_artifacts(str(bad_dim_dir))

    # NaN vector & unnormalized vector & stale content_hash
    bad_vec_dir = tmp_path / "bad_vec"
    bad_vec_dir.mkdir()
    nan_v = _unit_vec(0)
    nan_v[5] = np.nan
    unnorm_v = _unit_vec(0) * 5.0
    stale_v = _unit_vec(1)
    _write_artifacts(
        bad_vec_dir,
        np.vstack([nan_v, unnorm_v, stale_v]),
        [_rec("c1", 0), _rec("c2", 1), _rec("c3", 2, content_hash="x" * 64)],
    )
    recs2, _, _, failed2 = validate_embedding_artifacts(
        str(bad_vec_dir),
        expected_chunk_hashes={"c1": "b" * 64, "c2": "b" * 64, "c3": "b" * 64},
    )
    assert recs2 == []
    assert len(failed2) == 3
    reasons = " | ".join(f["reason"] for f in failed2)
    assert "NaN" in reasons
    assert "norm" in reasons.lower()
    assert "stale" in reasons.lower()
