"""Pydantic models: the shape of data going in and out of the API.

MongoDB itself has no schema, so these classes are where the rules live. A request body
that doesn't match is rejected with 422 before your handler runs.

How a model is stored (one document per model, quantized files embedded inside it):

    {
      "_id": "smollm2-135m",               <- the slug doubles as the primary key
      "name": "SmolLM2-135M-Instruct",
      "tier": "130M", "family": "GQA", "params_m": 135, "chat": true, ...
      "variants": [ {"quant": "Q8_0", "file": "SmolLM2-...-Q8_0.gguf", "size_mb": 144.8}, ... ],
      "tokenizer": {"bytes_per_token": 4.1, ...}   <- null until measured (exercise 5)
    }

Embedding the variants (instead of a separate collection) fits because they are always
read together with their model and never on their own.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

Family = Literal["MHA", "GQA", "SSM", "Hybrid"]
Tier = Literal["130M", "350M", "0.5B", "1.5B"]
SLUG = r"^[a-z0-9][a-z0-9._-]*$"


class Variant(BaseModel):
    quant: str = Field(pattern=r"^[A-Za-z0-9_-]{1,16}$", examples=["Q4_K_M"])
    file: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*\.gguf$", max_length=128)
    size_mb: float | None = Field(None, ge=0)


class TokenizerProfile(BaseModel):
    tokens: int
    bytes: int
    bytes_per_token: float
    measured_at: datetime


class ModelBase(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    tier: Tier
    family: Family
    arch_notes: str = Field("", max_length=300)
    params_m: int = Field(ge=1, le=10_000, description="parameters, in millions")
    chat: bool = Field(description="instruct/chat model (usable in the arena)")
    repo: str | None = Field(None, max_length=120, description="Hugging Face repo of the GGUF files")
    variants: list[Variant] = []


class ModelCreate(ModelBase):
    id: str = Field(pattern=SLUG, max_length=64, examples=["smollm2-135m"])


class ModelOut(ModelBase):
    id: str
    tokenizer: TokenizerProfile | None = None


# EXERCISE 2: every field of ModelBase becomes optional (default None) but keeps its
# validation rules, so a PATCH body can contain only the fields being changed. `id` can't change.
class ModelUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=80)
    tier: Tier | None = None
    family: Family | None = None
    arch_notes: str | None = Field(None, max_length=300)
    params_m: int | None = Field(None, ge=1, le=10_000)
    chat: bool | None = None
    repo: str | None = Field(None, max_length=120)
    variants: list[Variant] | None = None


def model_from_doc(doc: dict) -> ModelOut:
    """MongoDB document -> API response (rename `_id` to `id`)."""
    doc = dict(doc)
    doc["id"] = doc.pop("_id")
    return ModelOut(**doc)
