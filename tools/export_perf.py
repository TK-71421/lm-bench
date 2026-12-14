"""Export the performance-evaluation data as CSV files for the report's pgfplots figures.

    python tools/export_perf.py                       # from the running backend (MongoDB)
    python tools/export_perf.py --rows results/perf/results_summary.json   # offline, from a snapshot

Reads three sources and writes results/perf/:
  1. GET /api/results/summary: one row per measured configuration (saved as results_summary.json,
     so the CSVs can be rebuilt later without MongoDB).
  2. results/perplexity/**/*.tsv from worker/setup/perplexity.sh (copy the m7i's TSVs there).
  3. results/vmstat/*.log + .runs.tsv from tools/collect_sweeps.py.

Figures (docs/performance-eval-plan.md):
  fig1_exp1_decode.csv   decode tok/s, Q4_K_M, short prompt, 2 threads: one row per model, a column per host
  fig2_exp1_ttft.csv     TTFT p95 in seconds, long prompt
  fig3_exp2_speed.csv    decode tok/s per quantization level (one row per level, a column per model)
  fig4_exp2_ppl.csv      perplexity per level (LFM2.5 left out: implausible values)
  fig5_exp1_cost.csv     $ per 1M tokens, short prompt
Supporting tables: exp1_long.csv (every Exp 1 number), exp1_threads.csv, exp1_cliff.csv,
exp2_long.csv (speed + prefill + perplexity per level), vmstat_by_run.csv.

Rules that keep the figures honest:
  - Exp 1 uses only the published Q4_K_M files; Exp 2 only F16 and our own x- files.
  - If a configuration was measured more than once on a host, the newest run counts.
  - Rows without a host (runs from an old worker) are left out, with a warning.
  - A missing value is written as nan, which pgfplots skips.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import statistics
import sys
import urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API = "http://127.0.0.1:8000/api"
OUT = ROOT / "results" / "perf"
MANIFEST = json.loads((ROOT / "config" / "models.json").read_text(encoding="utf-8"))
MODELS = {m["id"]: m for m in MANIFEST["models"]}

EXP_MODELS = ["smollm2-360m", "lfm2.5-350m", "granite-4.0-h-350m", "mamba-370m", "qwen2.5-0.5b"]
CLIFF_MODEL = "qwen2.5-1.5b"
HOSTS = ["t3.micro", "t3.small", "m7i-flex.large"]  # column order in the Exp 1 figures
EXP2_LEVELS = MANIFEST["exp2_levels"]
NO_PERPLEXITY = {"lfm2.5-350m"}  # values implausible, see results/perplexity/README.md
# Nominal bits per weight, for the x axis of Figs 3-4 (same table as docs/experiments.md, 2B).
BPW = {"F16": 16.0, "Q8_0": 8.5, "Q6_K": 6.6, "Q5_K_M": 5.7, "Q4_K_M": 4.9, "Q4_0": 4.5, "Q3_K_M": 3.9}


def col(name: str) -> str:
    """A column name pgfplots can use: m7i-flex.large -> m7iflexlarge."""
    return re.sub(r"[^A-Za-z0-9]", "", name)


def num(x) -> str:
    return "nan" if x is None else f"{x:.6g}"


# ----- 1. benchmark rows ----------------------------------------------------------------


def threads(row: dict) -> int | None:
    return ((row.get("config") or {}).get("server") or {}).get("threads")


def prompt(row: dict) -> str | None:
    return (row.get("config") or {}).get("prompt")


def latest(rows: list[dict], key) -> dict:
    """{key(row): newest row}. A run_id is a MongoDB ObjectId, whose first 8 hex digits are its
    creation time, so the larger id is the newer run."""
    out: dict = {}
    for r in rows:
        k = key(r)
        if k is not None and (k not in out or r["run_id"] > out[k]["run_id"]):
            out[k] = r
    return out


def with_host(rows: list[dict]) -> list[dict]:
    kept = [r for r in rows if r.get("instance_type")]
    if len(kept) < len(rows):
        print(f"Note: {len(rows) - len(kept)} result(s) have no host (old worker) and are left out.", file=sys.stderr)
    return kept


def exp1_rows(rows: list[dict]) -> list[dict]:
    return [r for r in rows if r["model_id"] in EXP_MODELS and r["quant"] == "Q4_K_M"]


def exp1_figure(rows: list[dict], want_prompt: str, value) -> list[list]:
    """One row per model, one column per host: value(row) for Q4_K_M, 2 threads, `want_prompt`."""
    pick = latest(
        [r for r in exp1_rows(rows) if prompt(r) == want_prompt and threads(r) == 2],
        lambda r: (r["model_id"], r["instance_type"]),
    )
    table = [["model", "label", *[col(h) for h in HOSTS]]]
    for mid in EXP_MODELS:
        cells = [value(pick[(mid, h)]) if (mid, h) in pick else None for h in HOSTS]
        table.append([mid, MODELS[mid]["name"], *map(num, cells)])
    return table


def exp1_long(rows: list[dict]) -> list[list]:
    cols = ["decode_tok_s", "prefill_tok_s", "ttft_ms", "ttft_ms_p95", "peak_rss_mb", "usd_per_1m_tokens",
            "cpu_user_pct", "cpu_system_pct", "cpu_iowait_pct", "steal_pct", "major_faults"]  # fmt: skip
    pick = latest(
        [r for r in rows if r["model_id"] in [*EXP_MODELS, CLIFF_MODEL] and r["quant"] == "Q4_K_M"],
        lambda r: (r["model_id"], r["instance_type"], prompt(r), threads(r)),
    )
    table = [["host", "model", "prompt", "threads", *cols, "flagged", "run_id"]]
    for (mid, host, pr, th), r in sorted(pick.items(), key=lambda kv: tuple(map(str, kv[0]))):
        table.append([host, mid, pr, th, *(num(r.get(c)) for c in cols), int(bool(r.get("flagged"))), r["run_id"]])
    return table


def exp1_threads(rows: list[dict]) -> list[list]:
    pick = latest(
        [r for r in exp1_rows(rows) if prompt(r) == "short" and threads(r) in (1, 2)],
        lambda r: (r["model_id"], r["instance_type"], threads(r)),
    )
    table = [["host", "model", "tok_s_1thread", "tok_s_2threads", "speedup"]]
    for host in HOSTS:
        for mid in EXP_MODELS:
            one, two = pick.get((mid, host, 1)), pick.get((mid, host, 2))
            if not (one or two):
                continue
            a = one and one.get("decode_tok_s")
            b = two and two.get("decode_tok_s")
            table.append([host, mid, num(a), num(b), num(b / a if a and b else None)])
    return table


def exp1_cliff(rows: list[dict]) -> list[list]:
    pick = latest([r for r in rows if r["model_id"] == CLIFF_MODEL], lambda r: r["instance_type"])
    cols = ["decode_tok_s", "ttft_ms", "peak_rss_mb", "cpu_user_pct", "cpu_iowait_pct", "cpu_idle_pct", "major_faults"]
    table = [["host", *cols, "flagged"]]
    for host in HOSTS:
        if host in pick:
            r = pick[host]
            table.append([col(host), *(num(r.get(c)) for c in cols), int(bool(r.get("flagged")))])
    return table


def exp2_speed(rows: list[dict], host: str) -> dict:
    """{(model, level): row} for Exp 2's files on `host` (long prompt)."""
    return latest(
        [
            r
            for r in rows
            if r["model_id"] in EXP_MODELS and r["quant"] in EXP2_LEVELS and r["instance_type"] == host
            if prompt(r) == "long"
        ],
        lambda r: (r["model_id"], r["quant"]),
    )


def level(quant: str) -> str:
    return quant.removeprefix("x-")


# ----- 2. perplexity ---------------------------------------------------------------------


def read_perplexity(paths: list[Path]) -> dict:
    """{(model, quant): {ppl, ppl_err}} from perplexity.sh TSVs. Files are matched to (model, quant)
    through config/models.json; a newer TSV (by its timestamped name) overrides an older one."""
    by_file = {f: (mid, q) for mid, m in MODELS.items() for q, f in m["files"].items()}
    out: dict = {}
    for path in sorted(paths, key=lambda p: p.name):
        with open(path, encoding="utf-8") as f:
            for row in csv.DictReader(f, delimiter="\t"):
                if row.get("status") != "ok" or row["file"] not in by_file:
                    continue
                out[by_file[row["file"]]] = {"ppl": float(row["ppl"]), "ppl_err": float(row["ppl_err"])}
    return out


# ----- 3. vmstat -------------------------------------------------------------------------

VMSTAT_COLS = ["r", "b", "free", "si", "so", "bi", "bo", "us", "sy", "id", "wa", "st"]


def parse_vmstat(text: str) -> list[tuple[datetime, dict]]:
    """Lines of `vmstat -t -n 1` -> [(UTC time, {column: value})]. Column names come from the
    header (newer procps adds a 'gu' column); the first data line is the average since boot, so
    it is skipped."""
    names: list[str] | None = None
    samples = []
    for line in text.splitlines():
        parts = line.split()
        if not parts or line.startswith("procs"):
            continue
        if parts[0] == "r":  # the column-name header; its last word is the time zone
            names = parts[:-1]
            continue
        if names is None or not parts[0].isdigit() or len(parts) < len(names) + 2:
            continue
        values = dict(zip(names, map(int, parts[: len(names)]), strict=True))
        when = datetime.strptime(f"{parts[-2]} {parts[-1]}", "%Y-%m-%d %H:%M:%S")
        samples.append((when, values))
    return samples[1:]


def vmstat_by_run(log: Path) -> list[list]:
    """Average each vmstat column over every run window listed in the log's .runs.tsv."""
    runs_tsv = log.with_name(log.name.replace(".log", ".runs.tsv"))
    if not runs_tsv.exists():
        return []
    stem = re.sub(r"-\d{8}T\d{6}Z$", "", log.stem)  # <host>-<preset>
    host, _, preset = stem.rpartition("-")
    samples = parse_vmstat(log.read_text(encoding="utf-8"))
    rows = []
    with open(runs_tsv, encoding="utf-8") as f:
        for run in csv.DictReader(f, delimiter="\t"):
            start = datetime.strptime(run["start_utc"], "%Y-%m-%d %H:%M:%S")
            end = datetime.strptime(run["end_utc"], "%Y-%m-%d %H:%M:%S")
            inside = [v for t, v in samples if start <= t <= end]
            means = [num(statistics.fmean(v[c] for v in inside)) if inside else "nan" for c in VMSTAT_COLS]
            rows.append([host, preset, run["model_id"], run["group"], run["run_id"], len(inside), *means])
    return rows


# ----- output ----------------------------------------------------------------------------


def write(name: str, table: list[list], out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    with open(out / name, "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows(table)
    print(f"  {name}: {len(table) - 1} rows")


def export(rows: list[dict], ppl: dict, vmstat_logs: list[Path], out: Path, exp2_host: str) -> None:
    rows = with_host(rows)
    write("fig1_exp1_decode.csv", exp1_figure(rows, "short", lambda r: r.get("decode_tok_s")), out)
    ttft_s = lambda r: r["ttft_ms_p95"] / 1000 if r.get("ttft_ms_p95") is not None else None  # noqa: E731
    write("fig2_exp1_ttft.csv", exp1_figure(rows, "long", ttft_s), out)
    write("fig5_exp1_cost.csv", exp1_figure(rows, "short", lambda r: r.get("usd_per_1m_tokens")), out)
    write("exp1_long.csv", exp1_long(rows), out)
    write("exp1_threads.csv", exp1_threads(rows), out)
    write("exp1_cliff.csv", exp1_cliff(rows), out)

    speed = exp2_speed(rows, exp2_host)
    fig3 = [["level", "bpw", *[col(m) for m in EXP_MODELS]]]
    fig4 = [["level", "bpw", *[col(m) for m in EXP_MODELS if m not in NO_PERPLEXITY]]]
    long = [
        ["model", "level", "bpw", "decode_tok_s", "prefill_tok_s", "peak_rss_mb", "ppl", "ppl_err", "ppl_pct_vs_f16"]
    ]
    for q in EXP2_LEVELS:
        lv = level(q)
        fig3.append(
            [lv, BPW[lv], *(num(speed[(m, q)].get("decode_tok_s")) if (m, q) in speed else "nan" for m in EXP_MODELS)]
        )
        fig4.append([lv, BPW[lv], *(num(ppl.get((m, q), {}).get("ppl")) for m in EXP_MODELS if m not in NO_PERPLEXITY)])
        for m in EXP_MODELS:
            s, p, base = speed.get((m, q), {}), ppl.get((m, q), {}), ppl.get((m, "F16"), {}).get("ppl")
            pct = 100 * (p["ppl"] - base) / base if p and base and m not in NO_PERPLEXITY else None
            long.append([m, lv, BPW[lv], num(s.get("decode_tok_s")), num(s.get("prefill_tok_s")),
                         num(s.get("peak_rss_mb")), num(p.get("ppl")), num(p.get("ppl_err")), num(pct)])  # fmt: skip
    write("fig3_exp2_speed.csv", fig3, out)
    write("fig4_exp2_ppl.csv", fig4, out)
    write("exp2_long.csv", long, out)

    vm = [["host", "preset", "model", "group", "run_id", "seconds", *VMSTAT_COLS]]
    for log in sorted(vmstat_logs):
        vm += vmstat_by_run(log)
    write("vmstat_by_run.csv", vm, out)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rows", type=Path, help="a saved /api/results/summary JSON instead of the live backend")
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--exp2-host", default="m7i-flex.large", help="the instance Experiment 2 ran on")
    args = ap.parse_args()

    if args.rows:
        rows = json.loads(args.rows.read_text(encoding="utf-8"))
    else:
        with urllib.request.urlopen(f"{API}/results/summary", timeout=30) as r:
            rows = json.load(r)
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / "results_summary.json").write_text(json.dumps(rows, indent=1, default=str), encoding="utf-8")
        print(f"Saved a snapshot of {len(rows)} results to {args.out / 'results_summary.json'}")

    ppl = read_perplexity(sorted((ROOT / "results" / "perplexity").rglob("*.tsv")))
    logs = sorted((ROOT / "results" / "vmstat").glob("*.log"))
    print(f"Writing {args.out}:")
    export(rows, ppl, logs, args.out, args.exp2_host)
    return 0


if __name__ == "__main__":
    sys.exit(main())
