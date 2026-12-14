#!/usr/bin/env python3
"""Download the benchmark GGUF files listed in config/models.json.

Uses only the standard library so it runs on a bare instance without pip.
Files go to <dest>/<model id>/<filename>. Interrupted downloads resume.

Examples:
    python3 download_models.py --dry-run
    python3 download_models.py
    python3 download_models.py --only smollm2-135m mamba-130m --quant Q8_0 Q4_K_M

CSE 5306 performance evaluation (see docs/performance-eval-plan.md):
    EXP="smollm2-360m lfm2.5-350m granite-4.0-h-350m mamba-370m qwen2.5-0.5b"
    python3 download_models.py --only $EXP --quant Q4_K_M         # Experiment 1, every host
    python3 download_models.py --only $EXP --exp2                 # Experiment 2, m7i only (~15 GB)
    python3 download_models.py --only qwen2.5-1.5b                # capacity cliff (1.1 GB)

Keys starting with "x-" (x-Q4_K_M, ...) are files we quantize ourselves from F16; the key
without "x-" is the llama-quantize type. --exp2 selects the 16-bit sources and every x- level.
"""

import argparse
import json
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_MANIFEST = HERE.parent.parent / "config" / "models.json"
DEFAULT_DEST = Path.home() / "llm" / "models"
QUANTIZE = Path.home() / "llm" / "llama.cpp" / "llama-quantize"
MARGIN_BYTES = 1_000_000_000  # leave ~1 GB free for the OS, logs, and results
CHUNK = 1 << 20


def repo_sizes(repo: str) -> dict[str, int]:
    """Exact byte sizes of every file in a Hugging Face repo."""
    url = f"https://huggingface.co/api/models/{repo}/tree/main"
    with urllib.request.urlopen(url, timeout=30) as resp:
        return {f["path"]: f["size"] for f in json.load(resp)}


def download(url: str, target: Path, expected: int) -> None:
    part = target.with_suffix(target.suffix + ".part")
    have = part.stat().st_size if part.exists() else 0
    req = urllib.request.Request(url)
    if have:
        req.add_header("Range", f"bytes={have}-")
    with urllib.request.urlopen(req, timeout=60) as resp:
        if have and resp.status != 206:  # server ignored the range; start over
            have = 0
        mode = "ab" if have else "wb"
        done, last_pct = have, -1
        with open(part, mode) as out:
            while chunk := resp.read(CHUNK):
                out.write(chunk)
                done += len(chunk)
                pct = done * 100 // expected
                if pct >= last_pct + 10:
                    print(f"    {pct:3d}%  {done / 1e6:7.1f} / {expected / 1e6:.1f} MB", flush=True)
                    last_pct = pct
    if part.stat().st_size != expected:
        raise RuntimeError(f"size mismatch for {target.name}: got {part.stat().st_size}, expected {expected}")
    part.rename(target)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    ap.add_argument("--dest", type=Path, default=DEFAULT_DEST)
    ap.add_argument("--only", nargs="*", help="model ids to include (default: all)")
    ap.add_argument("--quant", nargs="*", help="quantizations to include (default: all listed)")
    ap.add_argument("--exp2", action="store_true", help="add the 16-bit sources and every Experiment 2 level")
    ap.add_argument("--dry-run", action="store_true", help="show the plan and disk check, download nothing")
    args = ap.parse_args()

    manifest = json.loads(args.manifest.read_text())
    if args.exp2:
        args.quant = [*(args.quant or []), "BF16", *manifest["exp2_levels"]]
    plan = []  # (model id, filename, url, size, target)
    derived = []  # (model id, quant, source file, target): quantized locally after downloading
    for m in manifest["models"]:
        if args.only and m["id"] not in args.only:
            continue
        if not m.get("repo"):
            print(f"skip {m['id']}: no GGUF repo yet. {m.get('todo', '')}")
            continue
        sizes = repo_sizes(m["repo"])
        local = m.get("local_quants", {})  # {quant: source quant}, made with llama-quantize
        for quant, fname in m["files"].items():
            if args.quant and quant not in args.quant:
                continue
            if quant in local:
                source = args.dest / m["id"] / m["files"][local[quant]]
                derived.append((m["id"], quant, source, args.dest / m["id"] / fname))
                continue
            if fname not in sizes:
                print(f"WARNING {m['id']}: {fname} not found in {m['repo']}", file=sys.stderr)
                continue
            target = args.dest / m["id"] / fname
            url = f"https://huggingface.co/{m['repo']}/resolve/main/{fname}"
            plan.append((m["id"], fname, url, sizes[fname], target))

    todo = [p for p in plan if not (p[4].exists() and p[4].stat().st_size == p[3])]
    need = sum(p[3] for p in todo)
    args.dest.mkdir(parents=True, exist_ok=True)
    free = shutil.disk_usage(args.dest).free

    print(f"\n{'model':22} {'file':42} {'MB':>8}  status")
    for mid, fname, _, size, target in plan:
        status = "have" if (target.exists() and target.stat().st_size == size) else "download"
        print(f"{mid:22} {fname:42} {size / 1e6:8.1f}  {status}")
    for mid, _, _, target in derived:
        status = "have" if target.exists() else "quantize locally"
        print(f"{mid:22} {target.name:42} {'':>8}  {status}")
    print(f"\nTo download: {need / 1e9:.2f} GB   Free disk: {free / 1e9:.2f} GB")

    if need + MARGIN_BYTES > free:
        print(
            "Not enough disk space (keeping ~1 GB margin). Grow the EBS volume (<=30 GB stays free tier) "
            "or use --only / --quant to download fewer files.",
            file=sys.stderr,
        )
        return 1
    if args.dry_run:
        return 0

    for mid, fname, url, size, target in todo:
        print(f"\n[{mid}] {fname}")
        target.parent.mkdir(parents=True, exist_ok=True)
        download(url, target, size)
    for mid, quant, source, target in derived:
        if target.exists():
            continue
        qtype = quant.removeprefix("x-")  # x-Q4_K_M = our own Q4_K_M
        print(f"\n[{mid}] {target.name}: llama-quantize {source.name} -> {qtype}")
        if not source.exists():
            print(f"  source {source.name} missing; download it first", file=sys.stderr)
            return 1
        part = target.with_suffix(".gguf.part")
        # Write to disk, not /tmp: on Amazon Linux /tmp is a ~450 MB RAM disk.
        subprocess.run(
            [str(QUANTIZE), str(source), str(part), qtype, "2"],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        part.rename(target)
    print("\nAll files present.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
