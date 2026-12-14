"""Statistics, imputed cost, and quality flags for benchmark samples.

A *sample* is the metrics dict from one timed /generate run on the worker (see
worker/app/main.py), plus `text_bytes_s` added by the runner. A *summary* aggregates
the timed (non-warmup) samples of one configuration.
"""

from __future__ import annotations

import math
from collections.abc import Iterable

# A run is flagged when the instance itself distorted the measurement.
STEAL_PCT_MAX = 5.0  # CPU steal above this: the t3 was throttled (out of CPU credits) or a noisy neighbour
MAJOR_FAULTS_MAX = 100  # pages read from disk during the run: model weights were evicted from RAM
SWAP_DELTA_MB_MAX = 1.0  # swap grew during the run: the system was out of RAM

# Metrics summarized per configuration (median, p95, ...).
METRICS = (
    "ttft_ms",
    "wall_ms",
    "prefill_tok_s",
    "decode_tok_s",
    "text_bytes_s",
    "peak_rss_mb",
    "steal_pct",
    "major_faults",
    "swap_delta_mb",
    # Where the CPU time went during the run (all vCPUs together, % of time). See worker procstats.
    "cpu_user_pct",
    "cpu_system_pct",
    "cpu_iowait_pct",
    "cpu_idle_pct",
)


def percentile(values: Iterable[float], q: float) -> float | None:
    """q-th percentile (0-100) with linear interpolation between closest ranks (same as numpy's default)."""
    xs = sorted(v for v in values if v is not None)
    if not xs:
        return None
    if len(xs) == 1:
        return float(xs[0])
    pos = (len(xs) - 1) * q / 100
    lo, hi = math.floor(pos), math.ceil(pos)
    return xs[lo] + (xs[hi] - xs[lo]) * (pos - lo)


def median(values: Iterable[float]) -> float | None:
    return percentile(values, 50)


def describe(values: Iterable[float]) -> dict:
    xs = [v for v in values if v is not None]
    if not xs:
        return {"n": 0, "median": None, "p95": None, "min": None, "max": None}
    return {
        "n": len(xs),
        "median": round(median(xs), 3),
        "p95": round(percentile(xs, 95), 3),
        "min": round(min(xs), 3),
        "max": round(max(xs), 3),
    }


def usd_per_million(rate_per_s: float | None, price_per_hour: float | None) -> float | None:
    """Imputed cost of producing 1M units (tokens or bytes) at `rate_per_s` on a dedicated instance:
    price/hour ÷ (units/s × 3600 s/hour) × 1e6. The price is the instance's on-demand $/hour
    (bench/pricing.py); None if the instance type is unknown."""
    if not rate_per_s or price_per_hour is None:
        return None
    return round(price_per_hour / (rate_per_s * 3600) * 1e6, 4)


def sample_flags(sample: dict) -> list[str]:
    """Reasons this one run can't be trusted as a measurement of the model."""
    flags = []
    if (sample.get("steal_pct") or 0) > STEAL_PCT_MAX:
        flags.append("throttled")
    if (sample.get("major_faults") or 0) > MAJOR_FAULTS_MAX:
        flags.append("paging")
    if (sample.get("swap_delta_mb") or 0) > SWAP_DELTA_MB_MAX:
        flags.append("swapping")
    return flags


def text_bytes_per_s(sample: dict) -> float | None:
    """Text rate: output bytes per second of decoding. Tokenizer-independent, unlike tok/s."""
    gen_ms = sample.get("gen_ms")
    if not gen_ms or sample.get("output_bytes") is None:
        return None
    return round(sample["output_bytes"] / (gen_ms / 1000), 3)


def summarize(samples: list[dict], price_per_hour: float | None = None) -> dict:
    """Summary of one configuration's timed samples.

    {
      "n": 5,
      "metrics": {"decode_tok_s": {"n", "median", "p95", "min", "max"}, ...},
      "flags": {"throttled": 0, "paging": 1, "swapping": 0},
      "flagged": true,                       # any sample flagged
      "cost": {"price_per_hour", "usd_per_1m_tokens", "usd_per_1m_bytes", "usd_per_1m_prompt_tokens"},
    }

    `price_per_hour` is the $/hour of the instance the samples ran on; without it the costs are None.

    p95 of a *time* (ttft_ms) is the slow tail; p95 of a *rate* (tok/s) is the fast tail.
    The dashboard should show p95 latency, and median rates.
    """
    metrics = {m: describe(s.get(m) for s in samples) for m in METRICS}
    flag_counts = {"throttled": 0, "paging": 0, "swapping": 0}
    for s in samples:
        for f in sample_flags(s):
            flag_counts[f] += 1
    return {
        "n": len(samples),
        "metrics": metrics,
        "flags": flag_counts,
        "flagged": any(flag_counts.values()),
        "cost": {
            "price_per_hour": price_per_hour,
            "usd_per_1m_tokens": usd_per_million(metrics["decode_tok_s"]["median"], price_per_hour),
            "usd_per_1m_bytes": usd_per_million(metrics["text_bytes_s"]["median"], price_per_hour),
            "usd_per_1m_prompt_tokens": usd_per_million(metrics["prefill_tok_s"]["median"], price_per_hour),
        },
    }
