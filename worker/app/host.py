"""Which machine is this? Tags every benchmark with its hardware so runs from different
instance types can be told apart (and priced) later.

- instance type and region: from the EC2 instance metadata service (IMDS), a link-local HTTP
  endpoint that only the instance itself can reach. IMDSv2 needs a session token first.
- CPU model and architecture: from /proc/cpuinfo and the kernel.

Deliberately NOT collected: instance ID, hostname, IP addresses (they identify the account's
machine and must never end up in the repo or the report).
"""

from __future__ import annotations

import functools
import os
import platform
import urllib.error
import urllib.request

IMDS = "http://169.254.169.254/latest"
IMDS_TIMEOUT_S = 1.0  # off EC2 (a laptop) nothing answers; don't hang


def _imds(path: str, token: str) -> str | None:
    req = urllib.request.Request(f"{IMDS}/{path}", headers={"X-aws-ec2-metadata-token": token})
    try:
        with urllib.request.urlopen(req, timeout=IMDS_TIMEOUT_S) as r:
            return r.read().decode().strip()
    except (urllib.error.URLError, OSError):
        return None


def _imds_token() -> str | None:
    req = urllib.request.Request(
        f"{IMDS}/api/token", method="PUT", headers={"X-aws-ec2-metadata-token-ttl-seconds": "60"}
    )
    try:
        with urllib.request.urlopen(req, timeout=IMDS_TIMEOUT_S) as r:
            return r.read().decode().strip()
    except (urllib.error.URLError, OSError):
        return None


def parse_cpuinfo(text: str) -> str | None:
    """CPU model name. x86 has a 'model name' line. ARM (Graviton) has none: it has
    'CPU implementer' / 'CPU part' codes, where 0x41 = Arm Ltd and 0xd0c = Neoverse-N1 (Graviton2)."""
    fields: dict[str, str] = {}
    for line in text.splitlines():
        if ":" in line:
            key, value = line.split(":", 1)
            fields.setdefault(key.strip(), value.strip())
    if "model name" in fields:
        return fields["model name"]
    arm_parts = {
        "0xd0c": "Neoverse-N1 (Graviton2)",
        "0xd40": "Neoverse-V1 (Graviton3)",
        "0xd4f": "Neoverse-V2 (Graviton4)",
    }
    if "CPU part" in fields:
        return arm_parts.get(fields["CPU part"], f"ARM part {fields['CPU part']}")
    return None


def _cpu_model() -> str | None:
    try:
        with open("/proc/cpuinfo") as f:
            return parse_cpuinfo(f.read())
    except OSError:
        return None


def _threads_per_core() -> int | None:
    """2 means the vCPUs are hyper-threads (two vCPUs share one physical core)."""
    try:
        with open("/sys/devices/system/cpu/cpu0/topology/thread_siblings_list") as f:
            siblings = f.read().strip()  # e.g. "0-1" or "0,1" (two threads) or "0" (one)
    except OSError:
        return None
    if "-" in siblings:
        lo, hi = siblings.split("-")
        return int(hi) - int(lo) + 1
    return len(siblings.split(","))


@functools.cache
def host_info() -> dict:
    """Computed once per worker process: the hardware doesn't change while it runs
    (resizing an instance means stopping it, which restarts the worker)."""
    token = _imds_token()
    instance_type = _imds("meta-data/instance-type", token) if token else None
    region = _imds("meta-data/placement/region", token) if token else None
    return {
        "instance_type": instance_type,  # None when not on EC2
        "region": region,
        "cpu_model": _cpu_model(),
        "arch": platform.machine(),  # x86_64 or aarch64
        "vcpus": os.cpu_count(),
        "threads_per_core": _threads_per_core(),
    }
