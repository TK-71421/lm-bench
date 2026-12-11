"""Benchmark runs: /api/runs  (exercises R2-R5 in backend/EXERCISES.md)

Building blocks you'll use (all already written):

    expand_sweep(spec, variants) -> list[RunConfig]      app/bench/sweep.py (ValueError if invalid)
    runner.start_run(run_id, spec, configs, worker, store, broker)    app/bench/runner.py
    runner.cancel_run(run_id) -> bool, runner.is_active(run_id) -> bool
    sse_response(broker, run_id), replay_finished(...), broker.has(run_id)   app/bench/events.py

and the dependencies get_db, get_worker, get_store, get_broker.
"""

from __future__ import annotations

from datetime import UTC, datetime

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Depends, HTTPException, status
from pymongo.asynchronous.database import AsyncDatabase

from ..bench import runner
from ..bench.events import RunBroker, get_broker, replay_finished, sse_response
from ..bench.store import RunStore, get_store
from ..bench.sweep import SweepSpec, expand_sweep
from ..db import get_db
from ..worker_client import WorkerClient, get_worker

router = APIRouter(prefix="/runs", tags=["runs"])


# ---------------------------------------------------------------------------
# Helpers (given). R3, R4 and R5 all need "turn the id string into a run document, or 404".
# ---------------------------------------------------------------------------
LIST_FIELDS = ("model_id", "state", "total", "done", "created_at")


async def find_run(db: AsyncDatabase, run_id: str) -> dict:
    """The run's document, or HTTP 404 if the id is malformed or unknown."""
    try:
        oid = ObjectId(run_id)
    except InvalidId:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Run '{run_id}' not found") from None
    doc = await db.runs.find_one({"_id": oid})
    if doc is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Run '{run_id}' not found")
    return doc


# EXERCISE R2: start a run.
#
# Think first: start_run() returns immediately and the sweep runs in a background task.
# Why can't this handler just `await` the whole sweep and return the results?
# (A real sweep takes minutes. What happens to the HTTP request, and the browser, meanwhile?)
@router.post("", status_code=status.HTTP_202_ACCEPTED)
async def create_run(
    spec: SweepSpec,
    db: AsyncDatabase = Depends(get_db),
    worker: WorkerClient = Depends(get_worker),
    store: RunStore = Depends(get_store),
    broker: RunBroker = Depends(get_broker),
):
    model = await db.models.find_one({"_id": spec.model_id})
    if model is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Model '{spec.model_id}' not found")

    try:
        configs = expand_sweep(spec, model["variants"])
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None  # valid JSON, bad values

    # Insert the run document BEFORE starting: the background task may call
    # store.run_started() as soon as start_run() returns, and that updates this document.
    result = await db.runs.insert_one(
        {
            "model_id": spec.model_id,
            "spec": spec.model_dump(),
            "state": "queued",
            "total": len(configs),
            "done": 0,
            "error": None,
            "created_at": datetime.now(UTC),
        }
    )
    run_id = str(result.inserted_id)  # the ObjectId MongoDB assigned

    state = runner.start_run(run_id, spec, configs, worker, store, broker)
    return {"id": run_id, "state": state, "total": len(configs)}


# EXERCISE R3 (written for you; read it). Read-check:
#   - Why sort by "_id" to get newest first? (What's inside an ObjectId?)
#   - get_run touches two collections. Which query uses the results(run_id, config_index) index?
#   - Why is "samples" left out of each result here?
@router.get("")
async def list_runs(db: AsyncDatabase = Depends(get_db)):
    cursor = db.runs.find({}, {field: 1 for field in LIST_FIELDS}).sort("_id", -1).limit(50)
    return [{"id": str(doc.pop("_id")), **doc} async for doc in cursor]


@router.get("/{run_id}")
async def get_run(run_id: str, db: AsyncDatabase = Depends(get_db)):
    doc = await find_run(db, run_id)
    results = db.results.find(
        {"run_id": doc["_id"]},
        {"_id": 0, "config_index": 1, "label": 1, "config": 1, "summary": 1},
    ).sort("config_index", 1)
    return {
        "id": str(doc["_id"]),
        **{field: doc[field] for field in LIST_FIELDS},
        "error": doc.get("error"),
        "spec": doc["spec"],
        "results": [r async for r in results],
    }


# EXERCISE R4: live progress (Server-Sent Events).
#   Live run: its events are in the in-memory broker, so stream them.
#   Finished run after a backend restart: the broker forgot it, so replay its final state from MongoDB.
# Question: why does a finished run need "replay" at all? What's lost when the backend restarts?
@router.get("/{run_id}/events")
async def run_events(run_id: str, db: AsyncDatabase = Depends(get_db), broker: RunBroker = Depends(get_broker)):
    if broker.has(run_id):
        return sse_response(broker, run_id)
    doc = await find_run(db, run_id)
    return replay_finished(run_id, doc["state"], doc["done"], doc["total"])


# EXERCISE R5 (written for you; read it). Read-check: why 409 and not 404 for a run that
# exists but has already finished? Who sets the state to "cancelled"? (runner.py, _execute)
@router.post("/{run_id}/cancel")
async def cancel(run_id: str, db: AsyncDatabase = Depends(get_db)):
    await find_run(db, run_id)
    if not runner.cancel_run(run_id):
        raise HTTPException(status.HTTP_409_CONFLICT, "Run is not queued or running")
    return {"id": run_id, "cancelled": True}
