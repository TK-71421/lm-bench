"""Instance-side measurements read straight from Linux's /proc files.

These are the numbers the laptop can't see: CPU steal (t3 credit throttling),
major page faults (reading from disk or swap), swap use, and the llama-server
process's peak resident memory.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

# Columns of the first ("cpu", all CPUs together) line of /proc/stat, in order. Each is a running
# count of clock ticks (USER_HZ, normally 1/100 s) spent in that state since boot.
CPU_FIELDS = ("user", "nice", "system", "idle", "iowait", "irq", "softirq", "steal")


@dataclass(frozen=True)
class Snapshot:
    cpu: dict[str, int]  # ticks per CPU_FIELDS state, summed over all vCPUs
    major_faults: int
    swap_used_kb: int

    @property
    def steal_ticks(self) -> int:
        return self.cpu["steal"]

    @property
    def total_ticks(self) -> int:
        return sum(self.cpu.values())


def parse_cpu_line(line: str) -> dict[str, int]:
    """'cpu  4705 150 1120 16250 520 0 30 12 0 0' -> {"user": 4705, ...}. Guest columns (9-10) are
    left out: the kernel already counts guest time inside user time."""
    vals = [int(v) for v in line.split()[1:]]
    vals += [0] * (len(CPU_FIELDS) - len(vals))  # very old kernels have fewer columns
    return dict(zip(CPU_FIELDS, vals[: len(CPU_FIELDS)], strict=True))


def _cpu_ticks() -> dict[str, int]:
    with open("/proc/stat") as f:
        return parse_cpu_line(f.readline())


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
    mem = meminfo()
    return Snapshot(_cpu_ticks(), _major_faults(), mem["SwapTotal"] - mem["SwapFree"])


def cpu_utilization(before: dict[str, int], after: dict[str, int]) -> dict[str, float]:
    """Share of all vCPU time between two snapshots spent in each state, in % (sums to ~100).

    Like `mpstat`'s all-CPU row: with 2 vCPUs, 100% user means both are fully busy running code.
      cpu_user_pct    running program code (llama.cpp's matrix maths), incl. niced processes
      cpu_system_pct  in the kernel for the program (syscalls, page-fault handling) + interrupts
      cpu_iowait_pct  idle *while* a disk read was outstanding: a sign of paging weights back in
      cpu_idle_pct    nothing to run
      cpu_steal_pct   ready to run, but the hypervisor gave the vCPU to someone else (t3 throttling)
    """
    d = {k: after[k] - before[k] for k in CPU_FIELDS}
    ticks = max(sum(d.values()), 1)

    def pct(*keys: str) -> float:
        return round(100 * sum(d[k] for k in keys) / ticks, 2)

    return {
        "cpu_user_pct": pct("user", "nice"),
        "cpu_system_pct": pct("system", "irq", "softirq"),
        "cpu_iowait_pct": pct("iowait"),
        "cpu_idle_pct": pct("idle"),
        "cpu_steal_pct": pct("steal"),
    }


def delta(before: Snapshot, after: Snapshot) -> dict[str, float]:
    cpu = cpu_utilization(before.cpu, after.cpu)
    return {
        "steal_pct": cpu["cpu_steal_pct"],  # the original name; the backend's throttle flag reads it
        **{k: v for k, v in cpu.items() if k != "cpu_steal_pct"},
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
