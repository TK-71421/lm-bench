"""Hourly price per EC2 instance type, from config/instances.json.

Imputed cost needs the price of the machine that produced the run: the same 30 tok/s costs
about 9x more per token on an m7i-flex.large than on a t3.micro.
"""

from __future__ import annotations

import functools
import json
from pathlib import Path

from .. import config


@functools.cache
def _table(path: Path = config.INSTANCES_JSON) -> dict:
    return json.loads(path.read_text())


def price_per_hour(instance_type: str | None) -> float | None:
    """On-demand $/hour, or None if the type is unknown (e.g. a worker that isn't on EC2, or an
    old worker that doesn't report its host). No price means no cost figure, never a wrong one."""
    if not instance_type:
        return None
    entry = _table()["instances"].get(instance_type)
    return entry["usd_per_hour"] if entry else None
