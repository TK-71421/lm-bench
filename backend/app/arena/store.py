"""Where a match's answers are saved. As with runs, the document design is yours (exercise A1)."""

from __future__ import annotations

from typing import Protocol

from bson import ObjectId
from fastapi import Depends
from pymongo.asynchronous.database import AsyncDatabase

from ..db import get_db


class ArenaStore(Protocol):
    async def side_finished(self, match_id: str, side: str, text: str, metrics: dict) -> None:
        """One side ("a" or "b") finished answering. `metrics` as in a benchmark sample."""

    async def match_finished(self, match_id: str, state: str, error: str | None) -> None:
        """Final state: "done", "failed" or "cancelled"."""


# EXERCISE A1 (written for you; read it). One document per match:
#
#   matches {_id: ObjectId, prompt, spec: {a: {model_id, quant}, b: {...}, ...},
#            state, answers: {a: {text, metrics} | null, b: ...}, vote: "a"|"b"|"tie"|null,
#            voted_at, error, created_at}
#
# Read-check: here everything about a match lives in ONE document, while runs split their
# results into a second collection. What's different about a match that makes embedding fine?
class MongoArenaStore:
    def __init__(self, db: AsyncDatabase):
        self.db = db

    async def side_finished(self, match_id: str, side: str, text: str, metrics: dict) -> None:
        # A dotted path in $set writes one nested field and leaves the other side untouched.
        await self.db.matches.update_one(
            {"_id": ObjectId(match_id)},
            {"$set": {f"answers.{side}": {"text": text, "metrics": metrics}, "state": "running"}},
        )

    async def match_finished(self, match_id: str, state: str, error: str | None) -> None:
        await self.db.matches.update_one({"_id": ObjectId(match_id)}, {"$set": {"state": state, "error": error}})


def get_arena_store(db: AsyncDatabase = Depends(get_db)) -> ArenaStore:
    """FastAPI dependency."""
    return MongoArenaStore(db)
