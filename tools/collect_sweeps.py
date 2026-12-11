"""Collect the benchmark data for the dashboard by starting runs through the backend API.

Needs: backend running (uvicorn on :8000), models imported (exercise 4), runs endpoints
working (exercises R1-R3), SSH tunnel to the worker open, bench mode on, CPU credits.

    python tools/collect_sweeps.py --dry-run          # the plan and a time / CPU-credit estimate
    python tools/collect_sweeps.py                    # everything, one run at a time
    python tools/collect_sweeps.py --only quant       # one group (quant, prompt, ctx, cache, threads)

Each sweep changes ONE setting; everything else stays at the defaults (Q4_K_M, ctx 2048,
2 threads, f16 KV cache, short prompt, 128 tokens, 1 warmup + 5 repeats).
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

API = "http://127.0.0.1:8000/api"
MODELS = json.loads((Path(__file__).resolve().parents[1] / "config" / "models.json").read_text())["models"]

# Rough seconds per timed generation of 128 tokens, by tier (from the llama-bench baseline).
SECONDS_PER_GEN = {"130M": 3, "350M": 6, "0.5B": 8}
CREDITS_PER_MIN = 2  # t3.micro, both vCPUs busy


def plan() -> list[tuple[str, dict]]:
    """(group, SweepSpec body) for every run."""
    runs = []
    attention = [m for m in MODELS if m["family"] != "SSM"]
    for m in MODELS:
        quants = list(m["files"])
        if len(quants) > 1:
            runs.append(
                ("quant", {"model_id": m["id"], "quant": quants[-1], "sweep": {"param": "quant", "values": quants}})
            )
        runs.append(
            (
                "prompt",
                {"model_id": m["id"], "quant": "Q4_K_M", "sweep": {"param": "prompt", "values": ["short", "long"]}},
            )
        )
    for m in MODELS:
        # GPT-2 was trained with a 1024-token context (learned positions).
        values = [512, 1024] if m["id"] == "gpt2-124m" else [512, 2048, 8192]
        runs.append(
            (
                "ctx",
                {
                    "model_id": m["id"],
                    "quant": "Q4_K_M",
                    "repeats": 3,
                    "sweep": {"param": "ctx_size", "values": values},
                },
            )
        )
    for m in attention:
        runs.append(
            (
                "cache",
                {
                    "model_id": m["id"],
                    "quant": "Q4_K_M",
                    "repeats": 3,
                    "sweep": {"param": "cache_type", "values": ["f16", "q8_0"]},
                },
            )
        )
    for mid in ("smollm2-135m", "smollm2-360m", "lfm2.5-350m", "mamba-370m"):
        runs.append(("threads", {"model_id": mid, "quant": "Q4_K_M", "sweep": {"param": "threads", "values": [1, 2]}}))
    return runs


def estimate(spec: dict) -> float:
    tier = next(m["tier"] for m in MODELS if m["id"] == spec["model_id"])
    configs = len(spec["sweep"]["values"]) if spec.get("sweep") else 1
    gens = configs * (spec.get("warmup", 1) + spec.get("repeats", 5))
    return gens * SECONDS_PER_GEN[tier] + configs * 3  # + model loads


def call(method: str, path: str, body: dict | None = None) -> dict:
    req = urllib.request.Request(
        API + path,
        method=method,
        data=json.dumps(body).encode() if body else None,
        headers={"content-type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--only", nargs="*", choices=["quant", "prompt", "ctx", "cache", "threads"])
    args = ap.parse_args()

    runs = [(g, s) for g, s in plan() if not args.only or g in args.only]
    total_s = sum(estimate(s) for _, s in runs)
    print(f"{len(runs)} runs, about {total_s / 60:.0f} min, about {total_s / 60 * CREDITS_PER_MIN:.0f} CPU credits")
    for g, s in runs:
        sweep = s["sweep"]
        print(f"  {g:8} {s['model_id']:20} {sweep['param']}={sweep['values']}  ~{estimate(s):.0f}s")
    if args.dry_run:
        return 0

    for i, (g, spec) in enumerate(runs, 1):
        try:
            run = call("POST", "/runs", spec)
        except urllib.error.HTTPError as e:
            print(f"[{i}/{len(runs)}] {spec['model_id']} {g}: HTTP {e.code} {e.read().decode()[:200]}", file=sys.stderr)
            continue
        while run["state"] in ("queued", "running"):
            time.sleep(5)
            run = call("GET", f"/runs/{run['id']}")
        print(f"[{i}/{len(runs)}] {spec['model_id']} {g}: {run['state']} {run.get('error') or ''}")
        if run["state"] == "failed" and "unreachable" in (run.get("error") or ""):
            print("Worker unreachable; stopping. Reopen the tunnel and re-run (finished runs are kept).")
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
