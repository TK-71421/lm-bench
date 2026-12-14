"""Where the runner saves runs and results. The runner only knows this interface; how the
data is laid out in MongoDB is up to you (exercise R1 in backend/EXERCISES.md).
"""

from __future__ import annotations

from typing import Protocol

from bson import ObjectId
from fastapi import Depends
from pymongo.asynchronous.database import AsyncDatabase

from ..db import get_db
from .sweep import RunConfig


class RunStore(Protocol):
    async def run_started(self, run_id: str, total: int) -> None:
        """The run got the worker (it was "queued" until now) and is about to execute."""

    async def config_finished(self, run_id: str, config: RunConfig, samples: list[dict], summary: dict) -> None:
        """One configuration is fully measured.

        config   the RunConfig (config.model_dump() gives a plain dict)
        samples  the timed runs' metrics dicts (warmups excluded), each with a "flags" list
        summary  stats.summarize(samples, price) + "load" (load time, memory, model_info)
                 + "host" (instance type, CPU model, arch; see runner._host)
        """

    async def run_finished(self, run_id: str, state: str, done: int, error: str | None) -> None:
        """Final state: "done", "failed" or "cancelled". `done` = configurations completed."""


# EXERCISE R1. Study questions Q1 and Q2 are below the design.
#
# Document design (given):
#
#   runs     {_id: ObjectId, model_id, spec, state, total, done, error, created_at}
#   results  {_id: ObjectId, run_id: ObjectId  <- points at runs._id,
#             config_index, label, model_id, quant, config, samples: [...], summary: {...}}
#
#   indexes (created in db.connect): results(run_id, config_index), results(model_id)
#
# Q1. In Phase 1, a model's variants were *embedded* inside the model document. Why are
#     results kept in a *separate* collection here instead of in a list inside the run?
#     (Think: what does the dashboard query across, and how big can samples get?)
#     Your answer:
#
# Q2. Why does the first index start with run_id, and why add config_index after it?
#     Your answer:
#
class MongoRunStore:
    def __init__(self, db: AsyncDatabase):
        self.db = db

    async def run_started(self, run_id: str, total: int) -> None:
        # The run was "queued" until the runner got the worker lock.
        await self.db.runs.update_one({"_id": ObjectId(run_id)}, {"$set": {"state": "running"}})

    async def config_finished(self, run_id: str, config: RunConfig, samples: list[dict], summary: dict) -> None:
        await self.db.results.insert_one(
            {
                "run_id": ObjectId(run_id),  # stored as ObjectId so it matches runs._id exactly
                "config_index": config.index,
                "label": config.label,
                "model_id": config.model_id,
                "quant": config.quant,
                "host": summary.get("host") or {},  # top level, so results can be filtered by host
                "config": config.model_dump(),
                "samples": samples,
                "summary": summary,
            }
        )
        # $inc adds to a number in place: no read-modify-write, so no lost updates.
        await self.db.runs.update_one({"_id": ObjectId(run_id)}, {"$inc": {"done": 1}})

    async def run_finished(self, run_id: str, state: str, done: int, error: str | None) -> None:
        await self.db.runs.update_one(
            {"_id": ObjectId(run_id)}, {"$set": {"state": state, "done": done, "error": error}}
        )


def get_store(db: AsyncDatabase = Depends(get_db)) -> RunStore:
    """FastAPI dependency."""
    return MongoRunStore(db)
