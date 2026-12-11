"""Model registry: /api/models

The first two routes are worked examples; the rest are the exercises in backend/EXERCISES.md,
each with a test in tests/test_registry.py.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pymongo import ReturnDocument
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError

from .. import config
from ..db import get_db
from ..schemas import Family, ModelCreate, ModelOut, ModelUpdate, model_from_doc
from ..worker_client import WorkerClient, WorkerUnavailable, get_worker

router = APIRouter(prefix="/models", tags=["models"])


# ---------------------------------------------------------------------------
# Worked example 1: create
#
#   POST /api/models   body: ModelCreate (JSON)
#
# - FastAPI reads the JSON body into `body` and validates it against ModelCreate. A bad
#   body never reaches this function; the client gets a 422 listing what was wrong.
# - `db` comes from the get_db dependency (see db.py).
# - response_model=ModelOut makes FastAPI check and document what we return.
# ---------------------------------------------------------------------------
@router.post("", response_model=ModelOut, status_code=status.HTTP_201_CREATED)
async def create_model(body: ModelCreate, db: AsyncDatabase = Depends(get_db)):
    doc = body.model_dump()
    doc["_id"] = doc.pop("id")  # the slug is the primary key
    doc["tokenizer"] = None
    try:
        await db.models.insert_one(doc)
    except DuplicateKeyError:
        # _id is unique, so a second insert with the same slug fails here.
        raise HTTPException(status.HTTP_409_CONFLICT, f"Model '{body.id}' already exists") from None
    return model_from_doc(doc)


# ---------------------------------------------------------------------------
# Worked example 2: list, with optional filters
#
#   GET /api/models?family=SSM&chat=true
#
# - Query(...) parameters come from the URL query string, also validated
#   (family must be one of the Family values).
# - db.models.find(filter) returns a cursor; nothing is fetched until we iterate it.
#   `async for` pulls documents in batches.
# ---------------------------------------------------------------------------
@router.get("", response_model=list[ModelOut])
async def list_models(
    family: Family | None = Query(None),
    chat: bool | None = Query(None),
    db: AsyncDatabase = Depends(get_db),
):
    query: dict = {}
    if family is not None:
        query["family"] = family
    if chat is not None:
        query["chat"] = chat
    cursor = db.models.find(query).sort([("tier", 1), ("params_m", 1)])
    return [model_from_doc(doc) async for doc in cursor]


# ---------------------------------------------------------------------------
# Exercises
# ---------------------------------------------------------------------------


# EXERCISE 6: aggregation pipeline. Declared before /{model_id} only for readability;
# "/stats/by-family" has two path segments, so it can't collide with /{model_id} anyway.
@router.get("/stats/by-family")
async def stats_by_family(db: AsyncDatabase = Depends(get_db)):
    # Exercise 6. Each stage receives the documents the stage
    # above it produced, like a Unix pipe.
    pipeline = [
        # One output document per distinct family. Accumulators compute a value per group:
        #   {"$sum": 1} counts documents; {"$avg": "$field"} averages a field ("$" = "value of").
        {
            "$group": {
                "_id": "$family",
                "models": {"$sum": 1},
                "avg_params_m": {"$avg": "$params_m"},
                "avg_bytes_per_token": {"$avg": "$tokenizer.bytes_per_token"},  # dotted path into the embedded profile
            }
        },
        {"$sort": {"_id": 1}},
        # Rename _id to family and drop _id, to match the response shape in EXERCISES.md.
        {"$project": {"_id": 0, "family": "$_id", "models": 1, "avg_params_m": 1, "avg_bytes_per_token": 1}},
    ]
    cursor = await db.models.aggregate(pipeline)
    return [row async for row in cursor]


# EXERCISE 4: import config/models.json (idempotent upsert)
@router.post("/import")
async def import_models(db: AsyncDatabase = Depends(get_db), worker: WorkerClient = Depends(get_worker)):
    entries = json.loads(config.MODELS_JSON.read_text(encoding="utf-8"))["models"]
    # File sizes come from the EC2 instance itself. If the tunnel is down, import anyway
    # and leave size_mb empty; importing again later fills them in.
    try:
        sizes = {(f["model_id"], f["file"]): f["size_mb"] for f in await worker.files()}
    except WorkerUnavailable:
        sizes = {}
    for entry in entries:
        # 1. Reshape {"Q8_0": "x.gguf", ...} into [{"quant": "Q8_0", "file": "x.gguf", "size_mb": ...}, ...]
        variants = [
            {"quant": quant, "file": file, "size_mb": sizes.get((entry["id"], file))}
            for quant, file in entry["files"].items()
        ]

        # 2. Pydantic validates the config file for you. Keys ModelCreate doesn't declare
        #    (files, quant_notes, ...) are ignored.
        model = ModelCreate(**entry, variants=variants)
        doc = model.model_dump()
        model_id = doc.pop("id")

        # 3. Upsert: update if it exists, insert if it doesn't. $setOnInsert only applies on
        #    insert, so a tokenizer profile measured earlier survives a second import.
        await db.models.update_one(
            {"_id": model_id},
            {"$set": doc, "$setOnInsert": {"tokenizer": None}},
            upsert=True,
        )
    # Question: run the import twice. Why is the second run harmless? (That's "idempotent".)
    return {"imported": len(entries)}


# EXERCISE 1: get one model
@router.get("/{model_id}", response_model=ModelOut)
async def get_model(model_id: str, db: AsyncDatabase = Depends(get_db)):
    doc = await db.models.find_one({"_id": model_id})
    if doc is None:
        # no matching models found
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"No match was found for model ID: '{model_id}'")
    return model_from_doc(doc)


# EXERCISE 2: partial update
@router.patch("/{model_id}", response_model=ModelOut)
async def update_model(model_id: str, body: ModelUpdate, db: AsyncDatabase = Depends(get_db)):
    # exclude_unset: only the fields the client actually sent. A field sent as null is kept
    # (that's a deliberate "clear this"); exclude_none couldn't tell the two apart.
    changes = body.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Nothing to update")
    # Update and read back in one round trip (no gap where another request could change it).
    doc = await db.models.find_one_and_update(
        {"_id": model_id}, {"$set": changes}, return_document=ReturnDocument.AFTER
    )
    if doc is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Model '{model_id}' not found")
    return model_from_doc(doc)


# EXERCISE 3: delete
@router.delete("/{model_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_model(model_id: str, db: AsyncDatabase = Depends(get_db)):
    # Written for you (same lookup-or-404 pattern as exercise 1). Read-check: why does a 204
    # handler return nothing, and why check deleted_count instead of calling find_one first?
    result = await db.models.delete_one({"_id": model_id})
    if result.deleted_count == 0:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Model '{model_id}' not found")


# EXERCISE 5: tokenizer profile, measured on the EC2 worker
@router.post("/{model_id}/tokenizer", response_model=ModelOut)
async def measure_tokenizer(
    model_id: str,
    db: AsyncDatabase = Depends(get_db),
    worker: WorkerClient = Depends(get_worker),
):
    doc = await db.models.find_one({"_id": model_id})
    if doc is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Model '{model_id}' not found")
    if not doc["variants"]:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Model '{model_id}' has no files to load")

    # Every quant of a model shares one tokenizer, so load the smallest file. A missing
    # size_mb should sort last: use float("inf") for it.
    smallest = min(doc["variants"], key=lambda v: v.get("size_mb") or float("inf"))

    # Two calls to another service (the EC2 worker), through the injected client.
    await worker.start_server(model_id, smallest["file"])
    measured = await worker.tokenize(config.REFERENCE_TEXT.read_text(encoding="utf-8"))
    # measured = {"tokens", "bytes", "chars", "bytes_per_token"}

    profile = {
        "tokens": measured["tokens"],
        "bytes": measured["bytes"],
        "bytes_per_token": measured["bytes_per_token"],
        "measured_at": datetime.now(UTC),
    }
    # Same call as exercise 2: update and get the new document back in one round trip.
    updated = await db.models.find_one_and_update(
        {"_id": model_id}, {"$set": {"tokenizer": profile}}, return_document=ReturnDocument.AFTER
    )
    return model_from_doc(updated)
