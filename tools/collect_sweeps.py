"""Collect benchmark data by starting runs through the backend API, one preset at a time.

Needs: backend running (uvicorn on :8000), models imported (POST /api/models/import), SSH
tunnel to the worker open. On a t3: bench mode on and a full CPU-credit balance.

    python tools/collect_sweeps.py --preset exp1 --dry-run     # the plan and a time estimate
    python tools/collect_sweeps.py --preset exp1 --expect-host t3.micro
    python tools/collect_sweeps.py --preset exp2 --expect-host m7i-flex.large
    python tools/collect_sweeps.py --preset exp1 --only threads   # one group of a preset

Presets (docs/performance-eval-plan.md):
    exp1      Experiment 1, run once per host: every model at Q4_K_M with the short and long
              prompt (decode tok/s and TTFT), then threads 1 vs. 2 (the hyper-thread test).
    cliff     Qwen2.5-1.5B Q4_K_M, which doesn't fit in a t3.micro's RAM. Short output (32
              tokens, 3 repeats): on a t3.micro it pages, and each token can take seconds.
    exp2      Experiment 2, on the m7i only: every quantization level we made from F16, long
              prompt, so one run gives decode (memory-bound) and prefill (compute-bound) speed.
    creative  The CSE 3300 creative project's sweeps (quant, prompt, ctx, cache, threads).

Each sweep changes ONE setting; everything else stays at the defaults (Q4_K_M, ctx 2048,
2 threads, f16 KV cache, short prompt, 128 tokens, 1 warmup + 5 repeats).

Before starting, the tool asks the backend which machine the tunnel reaches and stops if the
worker doesn't report one (an old worker: no host tag, no cost) or if it isn't --expect-host.

While a preset runs, the worker logs `vmstat` every second. At the end, the log is downloaded to
results/vmstat/<host>-<preset>-<time>.log, next to a .runs.tsv with each run's start and end
time (UTC), so tools/export_perf.py can average the vmstat lines per run. --no-vmstat skips it.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

# The backend. BENCH_API lets a second backend drive a second instance at the same time
# (e.g. BENCH_API=http://127.0.0.1:8010/api with WORKER_URL=http://127.0.0.1:8002).
API = os.environ.get("BENCH_API", "http://127.0.0.1:8000/api")
# The worker itself, through the SSH tunnel (for vmstat logging; benchmarks go through the backend).
WORKER = os.environ.get("WORKER_URL", "http://127.0.0.1:8001")
VMSTAT_DIR = Path(__file__).resolve().parents[1] / "results" / "vmstat"
MODELS = json.loads((Path(__file__).resolve().parents[1] / "config" / "models.json").read_text())["models"]

EXP2_LEVELS = json.loads((Path(__file__).resolve().parents[1] / "config" / "models.json").read_text())["exp2_levels"]

# The CSE 5306 lineup (both experiments), and the capacity-cliff model.
EXP_MODELS = ["smollm2-360m", "lfm2.5-350m", "granite-4.0-h-350m", "mamba-370m", "qwen2.5-0.5b"]
CLIFF_MODEL = "qwen2.5-1.5b"

# Rough seconds per timed generation of 128 tokens on a t3.micro at Q4_K_M, by tier (from the
# llama-bench baseline). Faster hosts take less. 1.5B assumes it fits in RAM; on a t3.micro it
# pages and can be 10x slower or worse.
SECONDS_PER_GEN = {"130M": 3, "350M": 6, "0.5B": 8, "1.5B": 20}
# Decode reads every weight once per token, so time scales roughly with file size vs. Q4_K_M.
QUANT_FACTOR = {"F16": 3.0, "BF16": 3.0, "Q8_0": 1.6, "Q6_K": 1.3, "Q5_K_M": 1.15, "Q4_0": 0.95, "Q3_K_M": 0.9}
LONG_PROMPT_EXTRA_S = 3  # ~512-token prefill on a t3.micro
CREDITS_PER_MIN = 2  # t3.micro, both vCPUs busy


def exp1_plan() -> list[tuple[str, dict]]:
    runs = []
    for mid in EXP_MODELS:
        runs.append(
            ("prompt", {"model_id": mid, "quant": "Q4_K_M", "sweep": {"param": "prompt", "values": ["short", "long"]}})
        )
    for mid in EXP_MODELS:
        runs.append(("threads", {"model_id": mid, "quant": "Q4_K_M", "sweep": {"param": "threads", "values": [1, 2]}}))
    return runs


def cliff_plan() -> list[tuple[str, dict]]:
    return [("cliff", {"model_id": CLIFF_MODEL, "quant": "Q4_K_M", "n_predict": 32, "repeats": 3})]


def exp2_plan() -> list[tuple[str, dict]]:
    return [
        (
            "quant",
            {
                "model_id": mid,
                "quant": "x-Q4_K_M",
                "prompt": "long",
                "sweep": {"param": "quant", "values": EXP2_LEVELS},
            },
        )
        for mid in EXP_MODELS
    ]


def creative_quants(m: dict) -> list[str]:
    """The creative project's files only: not the Experiment 2 files (x-...) or the 16-bit
    sources added for them (that project tested F16 on the 130M tier only)."""
    return [q for q in m["files"] if not q.startswith("x-") and (m["tier"] == "130M" or q not in ("F16", "BF16"))]


def creative_plan() -> list[tuple[str, dict]]:
    """(group, SweepSpec body) for every run of the CSE 3300 creative project."""
    runs = []
    models = [m for m in MODELS if m["id"] != CLIFF_MODEL]
    attention = [m for m in models if m["family"] != "SSM"]
    for m in models:
        quants = creative_quants(m)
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
    for m in models:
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


PRESETS = {"exp1": exp1_plan, "cliff": cliff_plan, "exp2": exp2_plan, "creative": creative_plan}


def estimate(spec: dict) -> float:
    """Rough seconds on a t3.micro."""
    tier = next(m["tier"] for m in MODELS if m["id"] == spec["model_id"])
    sweep = spec.get("sweep") or {"param": None, "values": [None]}
    per_gen_tokens = SECONDS_PER_GEN[tier] * spec.get("n_predict", 128) / 128
    gens_per_config = spec.get("warmup", 1) + spec.get("repeats", 5)
    total = 0.0
    for value in sweep["values"]:
        quant = value if sweep["param"] == "quant" else spec["quant"]
        prompt = value if sweep["param"] == "prompt" else spec.get("prompt", "short")
        per_gen = per_gen_tokens * QUANT_FACTOR.get(quant.removeprefix("x-"), 1.0)
        if prompt == "long":
            per_gen += LONG_PROMPT_EXTRA_S
        total += gens_per_config * per_gen + 3  # + model load
    return total


def describe(spec: dict) -> str:
    sweep = spec.get("sweep")
    if sweep:
        return f"{sweep['param']}={sweep['values']}"
    return f"{spec['quant']}, n_predict={spec.get('n_predict', 128)}"


def call(method: str, path: str, body: dict | None = None, base: str = API) -> dict:
    req = urllib.request.Request(
        base + path,
        method=method,
        data=json.dumps(body).encode() if body else None,
        headers={"content-type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def check_host(expect: str | None) -> dict | None:
    """Ask the backend which machine the tunnel reaches. None (and why) if it is the wrong one,
    or a worker too old to report its host: those runs would get no host tag and no cost."""
    try:
        health = call("GET", "/health")
    except (urllib.error.URLError, OSError) as e:
        print(f"Backend not reachable at {API}: {e}", file=sys.stderr)
        return None
    host = health.get("host")
    if not host:
        print(f"Worker reports no host: {health.get('worker')}", file=sys.stderr)
        print("Is the tunnel open, and is the new worker deployed (GET /system has a 'host')?", file=sys.stderr)
        return None
    print(f"Host: {host.get('instance_type')}, {host.get('cpu_model')}, {host.get('vcpus')} vCPUs")
    if expect and host.get("instance_type") != expect:
        print(f"Expected {expect}; stopping. Check which instance the tunnel points at.", file=sys.stderr)
        return None
    return host


def now_utc() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S")


def start_vmstat(label: str) -> str | None:
    try:
        name = call("POST", "/monitor/start", {"label": label}, base=WORKER)["log"]
    except (urllib.error.URLError, OSError, KeyError) as e:
        print(f"vmstat log not started ({e}); continuing without it.", file=sys.stderr)
        return None
    print(f"vmstat logging on the worker: {name}")
    return name


def save_vmstat(name: str, windows: list[dict]) -> None:
    """Stop the log, download it, and write the run windows next to it."""
    try:
        call("POST", "/monitor/stop", base=WORKER)
        with urllib.request.urlopen(f"{WORKER}/monitor/logs/{name}", timeout=60) as r:
            text = r.read().decode()
    except (urllib.error.URLError, OSError) as e:
        print(f"Could not download vmstat log {name}: {e}. It is still on the instance.", file=sys.stderr)
        return
    VMSTAT_DIR.mkdir(parents=True, exist_ok=True)
    (VMSTAT_DIR / name).write_text(text, encoding="utf-8")
    cols = ("run_id", "model_id", "group", "start", "end", "state")
    lines = ["run_id\tmodel_id\tgroup\tstart_utc\tend_utc\tstate"]
    lines += ["\t".join(str(w[c]) for c in cols) for w in windows]
    (VMSTAT_DIR / name.replace(".log", ".runs.tsv")).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Saved results/vmstat/{name} and its .runs.tsv")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--preset", choices=list(PRESETS), required=True)
    ap.add_argument("--only", nargs="*", help="groups of the preset to run (shown by --dry-run)")
    ap.add_argument("--expect-host", help="stop unless the worker is this instance type, e.g. m7i-flex.large")
    ap.add_argument("--no-vmstat", action="store_true", help="don't log vmstat on the worker during the sweep")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    runs = [(g, s) for g, s in PRESETS[args.preset]() if not args.only or g in args.only]
    total_s = sum(estimate(s) for _, s in runs)
    print(
        f"{len(runs)} runs, about {total_s / 60:.0f} min on a t3.micro "
        f"(~{total_s / 60 * CREDITS_PER_MIN:.0f} CPU credits on a t3; faster hosts take less)"
    )
    for g, s in runs:
        print(f"  {g:8} {s['model_id']:20} {describe(s)}  ~{estimate(s):.0f}s")
    if any(s["model_id"] == CLIFF_MODEL for _, s in runs):
        print(f"  Note: {CLIFF_MODEL} doesn't fit in a t3.micro's RAM. There it pages, and may take 10-30 min.")
    if args.dry_run:
        return 0
    host = check_host(args.expect_host)
    if host is None:
        return 1

    log = None if args.no_vmstat else start_vmstat(f"{host.get('instance_type') or 'unknown'}-{args.preset}")
    windows: list[dict] = []
    try:
        for i, (g, spec) in enumerate(runs, 1):
            start = now_utc()
            try:
                run = call("POST", "/runs", spec)
            except urllib.error.HTTPError as e:
                detail = e.read().decode()[:200]
                print(f"[{i}/{len(runs)}] {spec['model_id']} {g}: HTTP {e.code} {detail}", file=sys.stderr)
                continue
            while run["state"] in ("queued", "running"):
                time.sleep(5)
                run = call("GET", f"/runs/{run['id']}")
            window = {"run_id": run["id"], "model_id": spec["model_id"], "group": g, "start": start}
            windows.append({**window, "end": now_utc(), "state": run["state"]})
            print(f"[{i}/{len(runs)}] {spec['model_id']} {g}: {run['state']} {run.get('error') or ''}")
            if run["state"] == "failed" and "unreachable" in (run.get("error") or ""):
                print("Worker unreachable; stopping. Reopen the tunnel and re-run (finished runs are kept).")
                return 1
        return 0
    finally:
        if log:
            save_vmstat(log, windows)


if __name__ == "__main__":
    sys.exit(main())
