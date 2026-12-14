"""Aggregated results for the dashboard: /api/results  (exercise R6 in backend/EXERCISES.md)"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from pymongo.asynchronous.database import AsyncDatabase

from ..db import get_db

router = APIRouter(prefix="/results", tags=["results"])


# EXERCISE R6 (scaffolded): one row per measured configuration, joined with the model's
# architecture.
#
# A `results` document looks like (see bench/store.py and stats.summarize):
#   {run_id, model_id, quant, label, config, samples: [...],
#    summary: {n, flagged: bool, metrics: {decode_tok_s: {median, p95, min, max}, ...},
#              cost: {usd_per_1m_tokens, usd_per_1m_bytes}, load: {...}}}
#
# Predict before running: why filter on `flagged` BEFORE the $lookup, but on `family` AFTER it?
@router.get("/summary")
async def results_summary(
    family: str | None = Query(None),
    exclude_flagged: bool = Query(False),
    instance_type: str | None = Query(None, description="only results measured on this EC2 type, e.g. t3.micro"),
    db: AsyncDatabase = Depends(get_db),
):
    pipeline: list[dict] = []

    # Stage 1: drop flagged configurations (only when asked). Dotted paths reach into summary.
    if exclude_flagged:
        pipeline.append({"$match": {"summary.flagged": False}})
    if instance_type is not None:
        pipeline.append({"$match": {"host.instance_type": instance_type}})

    # Stage 2: the join. For each result, find models whose _id equals this result's model_id.
    # The matches land in a new array field (name it "model").
    pipeline.append({"$lookup": {"from": "models", "localField": "model_id", "foreignField": "_id", "as": "model"}})

    # Stage 3: $lookup always produces an array; $unwind turns [model] into model.
    # Question: what happens to a result whose model was deleted?
    pipeline.append({"$unwind": "$model"})

    # Stage 4: filter by architecture. The field only exists after the join.
    if family is not None:
        pipeline.append({"$match": {"model.family": family}})

    # Stage 5: reshape into the flat row the dashboard wants.
    #   1 = keep the field as is; "$a.b" = copy the value from that path.
    pipeline.append(
        {
            "$project": {
                "_id": 0,
                "run_id": {"$toString": "$run_id"},  # ObjectId -> string for JSON
                "model_id": 1,
                "family": "$model.family",
                "tier": "$model.tier",
                "quant": 1,
                "instance_type": "$host.instance_type",  # null for runs from before host tagging
                "cpu_model": "$host.cpu_model",
                "label": 1,
                "config": 1,
                "decode_tok_s": "$summary.metrics.decode_tok_s.median",
                "prefill_tok_s": "$summary.metrics.prefill_tok_s.median",
                "ttft_ms": "$summary.metrics.ttft_ms.median",
                "ttft_ms_p95": "$summary.metrics.ttft_ms.p95",  # the latency tail
                "text_bytes_s": "$summary.metrics.text_bytes_s.median",
                "peak_rss_mb": "$summary.metrics.peak_rss_mb.median",
                "cpu_user_pct": "$summary.metrics.cpu_user_pct.median",
                "cpu_system_pct": "$summary.metrics.cpu_system_pct.median",
                "cpu_iowait_pct": "$summary.metrics.cpu_iowait_pct.median",
                "cpu_idle_pct": "$summary.metrics.cpu_idle_pct.median",
                "steal_pct": "$summary.metrics.steal_pct.median",
                "major_faults": "$summary.metrics.major_faults.median",
                "n": "$summary.n",
                "flags": "$summary.flags",  # how many of the n samples were throttled / paging / swapping
                "price_per_hour": "$summary.cost.price_per_hour",
                "usd_per_1m_tokens": "$summary.cost.usd_per_1m_tokens",
                "usd_per_1m_bytes": "$summary.cost.usd_per_1m_bytes",
                "flagged": "$summary.flagged",
            }
        }
    )

    cursor = await db.results.aggregate(pipeline)
    return [row async for row in cursor]
