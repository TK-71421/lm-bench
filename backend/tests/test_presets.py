"""The sweep presets (tools/collect_sweeps.py) and the model manifest (config/models.json) must
agree with the backend's own validation, so a preset can't fail on the instance mid-session.
No MongoDB or worker needed."""

import importlib.util
import json

import pytest

from app import config
from app.bench.sweep import SweepSpec, expand_sweep
from app.schemas import ModelCreate

spec = importlib.util.spec_from_file_location("collect_sweeps", config.REPO_ROOT / "tools" / "collect_sweeps.py")
collect_sweeps = importlib.util.module_from_spec(spec)
spec.loader.exec_module(collect_sweeps)

MANIFEST = json.loads(config.MODELS_JSON.read_text(encoding="utf-8"))
MODELS = {m["id"]: m for m in MANIFEST["models"]}
# llama-quantize types used by the manifest's locally made files.
QUANTIZE_TYPES = {"F16", "Q8_0", "Q6_K", "Q5_K_M", "Q4_K_M", "Q4_0", "Q3_K_M"}


def variants(model_id: str) -> list[dict]:
    return [{"quant": q, "file": f} for q, f in MODELS[model_id]["files"].items()]


@pytest.mark.parametrize("preset", list(collect_sweeps.PRESETS))
def test_every_preset_run_expands(preset):
    runs = collect_sweeps.PRESETS[preset]()
    assert runs
    for _, body in runs:
        configs = expand_sweep(SweepSpec(**body), variants(body["model_id"]))
        assert configs and all(c.file.endswith(".gguf") for c in configs)


def test_manifest_entries_are_valid_models():
    for m in MANIFEST["models"]:
        ModelCreate(**m, variants=variants(m["id"]))


def test_exp2_files_are_made_from_f16():
    for mid in collect_sweeps.EXP_MODELS:
        m = MODELS[mid]
        local = m.get("local_quants", {})
        assert set(MANIFEST["exp2_levels"]) <= set(m["files"]), mid
        for quant, source in local.items():
            assert source in m["files"], (mid, quant)  # the source is downloaded or made first
            assert list(m["files"]).index(source) < list(m["files"]).index(quant), (mid, quant)
            assert quant.removeprefix("x-") in QUANTIZE_TYPES, (mid, quant)
        assert all(local.get(level) == "F16" for level in MANIFEST["exp2_levels"][1:]), mid


def test_exp1_uses_published_files_and_exp2_its_own():
    exp1 = [b for _, b in collect_sweeps.exp1_plan()]
    exp2 = [b for _, b in collect_sweeps.exp2_plan()]
    assert {b["model_id"] for b in exp1} == set(collect_sweeps.EXP_MODELS)
    assert all(b["quant"] == "Q4_K_M" for b in exp1)
    for b in exp2:
        assert all(v == "F16" or v.startswith("x-") for v in b["sweep"]["values"])


def test_creative_preset_unchanged_by_new_files():
    quants = {b["model_id"]: b["sweep"]["values"] for g, b in collect_sweeps.creative_plan() if g == "quant"}
    assert collect_sweeps.CLIFF_MODEL not in quants
    assert quants["smollm2-360m"] == ["Q8_0", "Q4_K_M"]
    assert quants["granite-4.0-h-350m"] == ["Q8_0", "Q4_K_M"]
    assert quants["smollm2-135m"] == ["F16", "Q8_0", "Q4_K_M"]
