"""What a benchmark run measures.

A `SweepSpec` (the request body for starting a run) names one model, a base configuration,
and optionally ONE setting to vary. `expand_sweep` turns it into the list of concrete
`RunConfig`s the runner executes, one per value:

    SweepSpec(model_id="smollm2-360m", quant="Q4_K_M", sweep={"param": "ctx_size", "values": [512, 2048, 8192]})
      -> 3 RunConfigs, identical except ctx_size

Changing one setting at a time is what makes the comparison controlled.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, ValidationError

from ..schemas import SLUG

CacheType = Literal["f16", "q8_0", "q4_0"]
PromptName = Literal["short", "long"]
SweepParam = Literal["quant", "ctx_size", "threads", "cache_type", "prompt", "n_predict"]


class ServerSettings(BaseModel):
    """Settings that require (re)loading llama-server."""

    ctx_size: int = Field(2048, ge=128, le=8192)
    threads: int = Field(2, ge=1, le=8)
    cache_type: CacheType = Field("f16", description="KV-cache type, applied to both K and V")
    flash_attn: Literal["auto", "on", "off"] = "auto"


class Sweep(BaseModel):
    param: SweepParam
    values: list[str | int] = Field(min_length=1, max_length=8)


class SweepSpec(BaseModel):
    model_config = {"protected_namespaces": ()}

    model_id: str = Field(pattern=SLUG, max_length=64, examples=["smollm2-135m"])
    quant: str = Field(pattern=r"^[A-Za-z0-9_-]{1,16}$", examples=["Q4_K_M"])
    settings: ServerSettings = ServerSettings()
    prompt: PromptName = "short"
    n_predict: int = Field(128, ge=1, le=512)
    repeats: int = Field(5, ge=1, le=20, description="timed runs per configuration")
    warmup: int = Field(1, ge=0, le=3, description="untimed runs first (load caches, page in weights)")
    sweep: Sweep | None = None


class RunConfig(BaseModel):
    """One concrete configuration to measure."""

    model_config = {"protected_namespaces": ()}

    index: int
    label: str
    model_id: str
    quant: str
    file: str
    server: ServerSettings
    prompt: PromptName
    n_predict: int

    def server_key(self) -> tuple:
        """Configs with the same key can share one loaded llama-server."""
        return (self.model_id, self.file, *self.server.model_dump().values())

    def server_args(self) -> dict:
        """Keyword arguments for WorkerClient.start_server."""
        s = self.server
        return {
            "ctx_size": s.ctx_size,
            "threads": s.threads,
            "cache_type_k": s.cache_type,
            "cache_type_v": s.cache_type,
            "flash_attn": s.flash_attn,
        }


def expand_sweep(spec: SweepSpec, variants: list[dict]) -> list[RunConfig]:
    """All configurations of a run. `variants` is the model's registry entry `variants` list
    ([{"quant", "file", ...}]). Raises ValueError with a readable message for a quant the model
    doesn't have or a sweep value that isn't valid for its setting."""
    files = {v["quant"]: v["file"] for v in variants}

    def file_for(quant: str) -> str:
        if quant not in files:
            raise ValueError(f"model '{spec.model_id}' has no {quant} file (has: {', '.join(files) or 'none'})")
        return files[quant]

    base = {
        "model_id": spec.model_id,
        "quant": spec.quant,
        "server": spec.settings.model_dump(),
        "prompt": spec.prompt,
        "n_predict": spec.n_predict,
    }
    if spec.sweep is None:
        changes = [({}, "base")]
    else:
        p = spec.sweep.param
        if len(set(map(str, spec.sweep.values))) != len(spec.sweep.values):
            raise ValueError("sweep values must be distinct")
        changes = []
        for value in spec.sweep.values:
            if p in ("quant", "prompt", "n_predict"):
                changes.append(({p: value}, f"{p}={value}"))
            else:
                changes.append(({"server": {**base["server"], p: value}}, f"{p}={value}"))

    configs = []
    for i, (change, label) in enumerate(changes):
        fields = {**base, **change}
        fields["quant"] = str(fields["quant"])
        try:
            configs.append(RunConfig(index=i, label=label, file=file_for(fields["quant"]), **fields))
        except ValidationError as e:
            err = e.errors()[0]
            raise ValueError(f"invalid sweep value for {label}: {err['msg']}") from None
    return configs
