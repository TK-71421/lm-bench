"""Request bodies. Pydantic rejects anything outside these bounds with a 422 error
before any of it reaches llama-server or the filesystem."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

CacheType = Literal["f16", "q8_0", "q4_0"]
SAFE_NAME = r"^[A-Za-z0-9][A-Za-z0-9._-]*$"  # no leading dot, so no "." or ".."


class ServerConfig(BaseModel):
    """How to launch llama-server: which model file plus the settings swept in benchmarks."""

    model_config = ConfigDict(protected_namespaces=())

    model_id: str = Field(pattern=SAFE_NAME, max_length=64, description="folder under ~/llm/models")
    file: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*\.gguf$", max_length=128)
    ctx_size: int = Field(2048, ge=128, le=8192, description="context window in tokens")
    threads: int = Field(2, ge=1, le=8)
    cache_type_k: CacheType = "f16"
    cache_type_v: CacheType = "f16"
    flash_attn: Literal["auto", "on", "off"] = "auto"
    no_mmap: bool = False


class ChatMessage(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str = Field(min_length=1, max_length=8_000)


class GenerateRequest(BaseModel):
    """Either a raw `prompt` (benchmarks: plain text completion, works for base models too) or
    chat `messages`, which the worker formats with the model's own chat template (arena)."""

    prompt: str | None = Field(None, min_length=1, max_length=32_000)
    messages: list[ChatMessage] | None = Field(None, min_length=1, max_length=20)
    n_predict: int = Field(128, ge=1, le=1024)
    temperature: float = Field(0.0, ge=0.0, le=2.0)
    seed: int = Field(42, ge=0, le=2**31 - 1)
    ignore_eos: bool = Field(True, description="always generate exactly n_predict tokens")

    @model_validator(mode="after")
    def _one_input(self):
        if (self.prompt is None) == (self.messages is None):
            raise ValueError("give exactly one of `prompt` or `messages`")
        return self


class TokenizeRequest(BaseModel):
    text: str = Field(min_length=1, max_length=200_000)


class MonitorStart(BaseModel):
    label: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$", max_length=64, examples=["t3.micro-exp1"])
