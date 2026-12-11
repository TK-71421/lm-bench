"""Instance-side measurements read straight from Linux's /proc files.

These are the numbers the laptop can't see: CPU steal (t3 credit throttling),
major page faults (reading from disk or swap), swap use, and the llama-server
process's peak resident memory.
"""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Snapshot:
    steal_ticks: int
    total_ticks: int
    major_faults: int
    swap_used_kb: int


def _cpu_ticks() -> tuple[int, int]:
    # First line of /proc/stat: cpu user nice system idle iowait irq softirq steal guest guest_nice
    with open("/proc/stat") as f:
        vals = [int(v) for v in f.readline().split()[1:]]
    steal = vals[7] if len(vals) > 7 else 0
    return steal, sum(vals[:8])  # guest time is already counted inside user time


def _major_faults() -> int:
    with open("/proc/vmstat") as f:
        for line in f:
            if line.startswith("pgmajfault "):
                return int(line.split()[1])
    return 0


def meminfo() -> dict[str, int]:
    """Selected /proc/meminfo fields, in kB."""
    wanted = {"MemTotal", "MemAvailable", "SwapTotal", "SwapFree"}
    out: dict[str, int] = {}
    with open("/proc/meminfo") as f:
        for line in f:
            key, rest = line.split(":", 1)
            if key in wanted:
                out[key] = int(rest.split()[0])
    return out


def snapshot() -> Snapshot:
    steal, total = _cpu_ticks()
    mem = meminfo()
    return Snapshot(steal, total, _major_faults(), mem["SwapTotal"] - mem["SwapFree"])


def delta(before: Snapshot, after: Snapshot) -> dict[str, float]:
    ticks = max(after.total_ticks - before.total_ticks, 1)
    return {
        "steal_pct": round(100 * (after.steal_ticks - before.steal_ticks) / ticks, 2),
        "major_faults": after.major_faults - before.major_faults,
        "swap_used_mb": round(after.swap_used_kb / 1024, 1),
        "swap_delta_mb": round((after.swap_used_kb - before.swap_used_kb) / 1024, 1),
    }


def process_memory_kb(pid: int) -> dict[str, int]:
    """VmRSS = resident memory now; VmHWM = peak resident memory ("high-water mark")."""
    out: dict[str, int] = {}
    try:
        with open(f"/proc/{pid}/status") as f:
            for line in f:
                key, rest = line.split(":", 1)
                if key in ("VmRSS", "VmHWM"):
                    out[key] = int(rest.split()[0])
    except FileNotFoundError:
        pass
    return out


def reset_peak_rss(pid: int) -> bool:
    """Reset VmHWM so the next reading is the peak for this run only (Linux >= 4.0)."""
    try:
        with open(f"/proc/{pid}/clear_refs", "w") as f:
            f.write("5")
        return True
    except OSError:
        return False


def system_info() -> dict:
    mem = meminfo()
    return {
        "cpus": os.cpu_count(),
        "load_avg": os.getloadavg(),
        "mem_total_mb": round(mem["MemTotal"] / 1024),
        "mem_available_mb": round(mem["MemAvailable"] / 1024),
        "swap_total_mb": round(mem["SwapTotal"] / 1024),
        "swap_used_mb": round((mem["SwapTotal"] - mem["SwapFree"]) / 1024),
    }
