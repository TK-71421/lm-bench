"""Reference measurements stored as files in results/ (not in MongoDB): /api/reference

    GET /api/reference/llama-bench   llama.cpp's own benchmark, per hardware (EC2 CPU, laptop GPU)
    GET /api/reference/perplexity    quality per quantization, joined with decode speed

These come from command-line tools run on the instance (worker/setup/baseline_bench.sh,
worker/setup/perplexity.sh) and validate the runner's numbers. The newest measurement of
each file/test wins.
"""

from __future__ import annotations

import csv
import json
from functools import cache
from pathlib import Path

from fastapi import APIRouter, Query

from .. import config

router = APIRouter(prefix="/reference", tags=["reference"])

RESULTS = config.REPO_ROOT / "results"
HARDWARE_DIRS = {"ec2": "ec2-baseline", "laptop-gpu": "laptop-gpu"}
# Perplexity values that failed sanity checks (see results/perplexity/README.md).
SUSPECT_PERPLEXITY = {"lfm2.5-350m"}


@cache
def _file_index() -> dict[str, dict]:
    """GGUF file name -> {model_id, quant, family, tier} from config/models.json."""
    index = {}
    for m in json.loads(config.MODELS_JSON.read_text())["models"]:
        for quant, fname in m["files"].items():
            index[fname] = {"model_id": m["id"], "quant": quant, "family": m["family"], "tier": m["tier"]}
    return index


def _test_name(row: dict) -> str:
    return f"pp{row['n_prompt']}" if row["n_prompt"] else f"tg{row['n_gen']}"


def llama_bench_rows(results_dir: Path, hardware: str) -> list[dict]:
    folder = results_dir / HARDWARE_DIRS[hardware]
    latest: dict[tuple, dict] = {}
    for path in sorted(folder.glob("*.jsonl")):  # names start with a timestamp: later files win
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            fname = Path(r["model_filename"]).name
            meta = _file_index().get(fname, {"model_id": None, "quant": None, "family": None, "tier": None})
            row = {
                "hardware": hardware,
                "file": fname,
                **meta,
                "test": _test_name(r),
                "tok_s": round(r["avg_ts"], 2),
                "stddev": round(r["stddev_ts"], 2),
                "threads": r.get("n_threads"),
                "gpu_layers": r.get("n_gpu_layers"),
                "backend": r.get("backends"),
                "device": r.get("gpu_info") or r.get("cpu_info"),
                "measured_at": r.get("test_time"),
            }
            latest[(fname, row["test"])] = row
    return sorted(latest.values(), key=lambda r: (r["tier"] or "", r["model_id"] or "", r["quant"] or "", r["test"]))


def perplexity_rows(results_dir: Path) -> list[dict]:
    latest: dict[str, dict] = {}
    for path in sorted((results_dir / "perplexity").glob("*.tsv")):
        with path.open(encoding="utf-8") as fh:
            for r in csv.DictReader(fh, delimiter="\t"):
                if r["status"] != "ok" or not r["ppl"]:
                    continue
                latest[r["file"]] = {
                    "file": r["file"],
                    **_file_index().get(r["file"], {}),
                    "ppl": float(r["ppl"]),
                    "ppl_err": float(r["ppl_err"]),
                    "steal_pct": float(r["steal_pct"]),
                }
    decode = {r["file"]: r["tok_s"] for r in llama_bench_rows(results_dir, "ec2") if r["test"].startswith("tg")}
    rows = []
    for r in latest.values():
        r["decode_tok_s"] = decode.get(r["file"])
        r["suspect"] = r.get("model_id") in SUSPECT_PERPLEXITY
        rows.append(r)
    return sorted(rows, key=lambda r: (r.get("model_id") or "", r["ppl"]))


@router.get("/llama-bench")
async def llama_bench(hardware: str = Query("ec2", pattern="^(ec2|laptop-gpu)$")):
    """Rows: {hardware, file, model_id, quant, family, tier, test (pp64|pp512|tg128), tok_s, stddev, ...}"""
    return llama_bench_rows(RESULTS, hardware)


@router.get("/perplexity")
async def perplexity():
    """Rows: {file, model_id, quant, family, tier, ppl, ppl_err, steal_pct, decode_tok_s, suspect}.
    Compare ppl only between quantizations of the same model (tokenizers differ)."""
    return perplexity_rows(RESULTS)
