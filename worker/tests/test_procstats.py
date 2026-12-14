"""Unit tests for the /proc parsing. They use made-up file contents, so they run anywhere
(no Linux, no EC2):  cd worker && python -m pytest -q"""

import pytest

from app import host, procstats

# Two /proc/stat "cpu" lines 1 s apart on a 2-vCPU machine (USER_HZ = 100, so 200 ticks in all).
BEFORE = procstats.parse_cpu_line("cpu  1000 10 200 5000 40 0 5 20 0 0")
AFTER = procstats.parse_cpu_line("cpu  1170 10 210 5010 44 0 6 30 0 0")


def test_parse_cpu_line():
    assert BEFORE == {
        "user": 1000,
        "nice": 10,
        "system": 200,
        "idle": 5000,
        "iowait": 40,
        "irq": 0,
        "softirq": 5,
        "steal": 20,
    }
    # Guest columns are dropped; a short line (old kernel) is padded with zeros.
    assert procstats.parse_cpu_line("cpu 1 2 3 4")["steal"] == 0


def test_cpu_utilization():
    u = procstats.cpu_utilization(BEFORE, AFTER)
    # deltas: user 170, system 10 + softirq 1, idle 10, iowait 4, steal 10 -> 205 ticks
    assert u["cpu_user_pct"] == pytest.approx(100 * 170 / 205, abs=0.01)
    assert u["cpu_system_pct"] == pytest.approx(100 * 11 / 205, abs=0.01)
    assert u["cpu_iowait_pct"] == pytest.approx(100 * 4 / 205, abs=0.01)
    assert u["cpu_steal_pct"] == pytest.approx(100 * 10 / 205, abs=0.01)
    assert sum(u.values()) == pytest.approx(100, abs=0.05)


def test_cpu_utilization_no_time_passed():
    assert procstats.cpu_utilization(BEFORE, BEFORE)["cpu_user_pct"] == 0


def test_delta_keeps_steal_pct_for_the_backend():
    before = procstats.Snapshot(BEFORE, major_faults=7, swap_used_kb=0)
    after = procstats.Snapshot(AFTER, major_faults=9, swap_used_kb=2048)
    d = procstats.delta(before, after)
    assert d["steal_pct"] == pytest.approx(4.88, abs=0.01)  # the backend's throttle flag reads this name
    assert "cpu_steal_pct" not in d  # not duplicated
    assert d["major_faults"] == 2 and d["swap_delta_mb"] == 2.0


X86_CPUINFO = """processor\t: 0
vendor_id\t: GenuineIntel
model name\t: Intel(R) Xeon(R) Platinum 8259CL CPU @ 2.50GHz
flags\t\t: fpu vme

processor\t: 1
model name\t: Intel(R) Xeon(R) Platinum 8259CL CPU @ 2.50GHz
"""

GRAVITON2_CPUINFO = """processor\t: 0
BogoMIPS\t: 243.75
CPU implementer\t: 0x41
CPU part\t: 0xd0c
"""


def test_parse_cpuinfo():
    assert host.parse_cpuinfo(X86_CPUINFO) == "Intel(R) Xeon(R) Platinum 8259CL CPU @ 2.50GHz"
    assert host.parse_cpuinfo(GRAVITON2_CPUINFO) == "Neoverse-N1 (Graviton2)"
    assert host.parse_cpuinfo("") is None


def test_host_info_off_ec2(monkeypatch):
    """Off EC2 the metadata service doesn't answer: instance_type is None, nothing raises."""
    monkeypatch.setattr(host, "_imds_token", lambda: None)
    host.host_info.cache_clear()
    info = host.host_info()
    host.host_info.cache_clear()
    assert info["instance_type"] is None and info["region"] is None
    assert info["vcpus"] >= 1
    assert set(info) == {"instance_type", "region", "cpu_model", "arch", "vcpus", "threads_per_core"}
