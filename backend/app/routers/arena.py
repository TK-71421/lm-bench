"""Arena: /api/arena  (exercises A1-A5 in backend/EXERCISES.md)

Building blocks (already written):

    MatchSpec, start_match(match_id, spec, files, worker, store, broker)   app/arena/match.py
    leaderboard(votes) -> rows                                             app/arena/ratings.py
    sse_response(broker, id), replay_finished(...), broker.has(id)         app/bench/events.py
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from pymongo.asynchronous.database import AsyncDatabase

from ..arena.match import MatchSpec, start_match
from ..arena.ratings import leaderboard
from ..arena.store import ArenaStore, get_arena_store
from ..bench.events import RunBroker, get_broker, replay_finished, sse_response
from ..db import get_db
from ..worker_client import WorkerClient, get_worker

router = APIRouter(prefix="/arena", tags=["arena"])


class Vote(BaseModel):
    winner: Literal["a", "b", "tie"]


# The arena repeats patterns you already wrote in the registry and the runner, so it's
# written for you. Each route has a read-check question; answer them for yourself.


async def find_match(db: AsyncDatabase, match_id: str) -> dict:
    """The match's document, or HTTP 404 if the id is malformed or unknown."""
    try:
        oid = ObjectId(match_id)
    except InvalidId:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Match '{match_id}' not found") from None
    doc = await db.matches.find_one({"_id": oid})
    if doc is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Match '{match_id}' not found")
    return doc


def revealed(doc: dict) -> dict:
    """Which model played each side. Only shown once the match has a vote."""
    return {side: doc["spec"][side] for side in ("a", "b")}


# EXERCISE A2. Read-check: same shape as R2 (validate -> insert -> start in the background
# -> 202). Why is "not a chat model" a 422 while "model doesn't exist" is a 404?
@router.post("/matches", status_code=status.HTTP_202_ACCEPTED)
async def create_match(
    spec: MatchSpec,
    db: AsyncDatabase = Depends(get_db),
    worker: WorkerClient = Depends(get_worker),
    store: ArenaStore = Depends(get_arena_store),
    broker: RunBroker = Depends(get_broker),
):
    files: dict[str, str] = {}
    for side in ("a", "b"):
        chosen = getattr(spec, side)
        model = await db.models.find_one({"_id": chosen.model_id})
        if model is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"Model '{chosen.model_id}' not found")
        if not model["chat"]:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"'{chosen.model_id}' is not a chat model")
        by_quant = {v["quant"]: v["file"] for v in model["variants"]}
        if chosen.quant not in by_quant:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT, f"'{chosen.model_id}' has no {chosen.quant} file"
            )
        files[side] = by_quant[chosen.quant]

    result = await db.matches.insert_one(
        {
            "prompt": spec.prompt,
            "spec": spec.model_dump(),
            "state": "queued",
            "answers": {"a": None, "b": None},
            "vote": None,
            "error": None,
            "created_at": datetime.now(UTC),
        }
    )
    match_id = str(result.inserted_id)
    state = start_match(match_id, spec, files, worker, store, broker)
    return {"id": match_id, "state": state}


# EXERCISE A3. Read-check: the server knows which model is which the whole time. Where is
# the "blind" part actually enforced, and why must it be here rather than in React?
@router.get("/matches/{match_id}")
async def get_match(match_id: str, db: AsyncDatabase = Depends(get_db)):
    doc = await find_match(db, match_id)
    return {
        "id": match_id,
        "state": doc["state"],
        "prompt": doc["prompt"],
        "answers": doc["answers"],
        "vote": doc["vote"],
        "models": revealed(doc) if doc["vote"] else None,
    }


# EXERCISE A3: same pattern as your R4.
@router.get("/matches/{match_id}/events")
async def match_events(match_id: str, db: AsyncDatabase = Depends(get_db), broker: RunBroker = Depends(get_broker)):
    if broker.has(match_id):
        return sse_response(broker, match_id)
    doc = await find_match(db, match_id)
    return replay_finished(match_id, doc["state"], 0, 0)


# EXERCISE A4. Read-check: two people vote on the same match at the same moment. Both
# requests read vote=None, both pass the check, both write. How would putting
# {"vote": None, "state": "done"} into the update_one *filter* fix that race?
@router.post("/matches/{match_id}/vote")
async def vote(match_id: str, body: Vote, db: AsyncDatabase = Depends(get_db)):
    doc = await find_match(db, match_id)
    if doc["state"] != "done" or doc["vote"] is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Match is not finished, or already voted on")
    await db.matches.update_one(
        {"_id": doc["_id"]},
        {"$set": {"vote": body.winner, "voted_at": datetime.now(UTC)}},
    )
    return {"winner": body.winner, "models": revealed(doc)}


# EXERCISE A5. Read-check (from EXERCISES.md): what changes if you replay the same votes
# newest first? Try it: flip the sort to -1 and compare the ratings.
@router.get("/leaderboard")
async def get_leaderboard(db: AsyncDatabase = Depends(get_db)):
    def name(side: dict) -> str:
        return f"{side['model_id']}/{side['quant']}"

    cursor = db.matches.find({"vote": {"$ne": None}}).sort("voted_at", 1)
    votes = [{"a": name(d["spec"]["a"]), "b": name(d["spec"]["b"]), "winner": d["vote"]} async for d in cursor]
    return leaderboard(votes)
