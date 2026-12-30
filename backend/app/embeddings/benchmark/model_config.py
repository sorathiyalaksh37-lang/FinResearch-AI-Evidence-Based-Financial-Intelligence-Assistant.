"""Candidate embedding model specifications for Phase 4 Step 4.4 benchmarking."""

from __future__ import annotations

from pydantic import BaseModel, Field


class CandidateModelSpec(BaseModel):
    """Configuration for a candidate embedding model."""

    model_key: str = Field(..., min_length=1)
    model_id: str = Field(..., min_length=1)
    expected_dimension: int = Field(..., ge=1)
    declared_max_seq_length: int = Field(..., ge=1)
    query_prefix: str = Field(default="")
    passage_prefix: str = Field(default="")
    normalize_embeddings: bool = Field(default=True)
    pooling_mode: str = Field(default="cls_or_mean")
    precision: str = Field(default="float32")


CANDIDATE_MODELS: dict[str, CandidateModelSpec] = {
    "bge-base": CandidateModelSpec(
        model_key="bge-base",
        model_id="BAAI/bge-base-en-v1.5",
        expected_dimension=768,
        declared_max_seq_length=512,
        query_prefix="Represent this sentence for searching relevant passages: ",
        passage_prefix="",
        normalize_embeddings=True,
        pooling_mode="cls",
        precision="float32",
    ),
    "bge-small": CandidateModelSpec(
        model_key="bge-small",
        model_id="BAAI/bge-small-en-v1.5",
        expected_dimension=384,
        declared_max_seq_length=512,
        query_prefix="Represent this sentence for searching relevant passages: ",
        passage_prefix="",
        normalize_embeddings=True,
        pooling_mode="cls",
        precision="float32",
    ),
    "e5-base": CandidateModelSpec(
        model_key="e5-base",
        model_id="intfloat/e5-base-v2",
        expected_dimension=768,
        declared_max_seq_length=512,
        query_prefix="query: ",
        passage_prefix="passage: ",
        normalize_embeddings=True,
        pooling_mode="mean",
        precision="float32",
    ),
    "minilm": CandidateModelSpec(
        model_key="minilm",
        model_id="sentence-transformers/all-MiniLM-L6-v2",
        expected_dimension=384,
        declared_max_seq_length=256,
        query_prefix="",
        passage_prefix="",
        normalize_embeddings=True,
        pooling_mode="mean",
        precision="float32",
    ),
}
