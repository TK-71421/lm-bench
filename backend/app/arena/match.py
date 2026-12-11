"""Playing an arena match as a background task.

With 1 GiB of RAM only one model fits, so side A is loaded and answers, then side B. Both
answers stream to the browser as they are generated. The match holds the same worker lock
as benchmark runs, so it queues behind a run that is in progress (and vice versa).

Events (published on the shared RunBroker under the match id; frontend/src/api/events.js
can subscribe with openEventStream and handlers for these names):

    status     {match_id, state, current_side}     state: queued | running | done | failed | cancelled
    token      {side, text}                        side: "a" | "b"
    side_done  {side, text, metrics}               metrics: ttft_ms, decode_tok_s, gen_tokens, ...
    done       {state}
    error      {detail}

The events deliberately say "a"/"b", never the model names, so the vote can be blind.
Revealing which model was which (after the vote) is up to the arena endpoints.
"""

from __future__ import annotations

import asyncio
import logging

from pydantic import BaseModel, Field, model_validator

from ..bench import runner
from ..bench.events import RunBroker
from ..bench.stats import text_bytes_per_s
from ..schemas import SLUG
from ..worker_client import WorkerClient, WorkerError, WorkerUnavailable
from .store import ArenaStore

log = logging.getLogger(__name__)

SIDES = ("a", "b")
ARENA_SERVER = {"ctx_size": 2048, "threads": 2}


class ArenaSide(BaseModel):
    model_config = {"protected_namespaces": ()}

    model_id: str = Field(pattern=SLUG, max_length=64)
    quant: str = Field(pattern=r"^[A-Za-z0-9_-]{1,16}$")


class MatchSpec(BaseModel):
    """Request body for starting a match."""

    prompt: str = Field(min_length=1, max_length=2000)
    system: str | None = Field(None, max_length=1000, description="optional system message for both models")
    a: ArenaSide
    b: ArenaSide
    n_predict: int = Field(256, ge=16, le=512, description="max tokens per answer (stops earlier at end of answer)")
    temperature: float = Field(0.7, ge=0.0, le=1.5)
    seed: int = Field(42, ge=0, le=2**31 - 1, description="same seed for both sides")

    @model_validator(mode="after")
    def _different_sides(self):
        if self.a == self.b:
            raise ValueError("side a and side b are the same model and quantization")
        return self

    def messages(self) -> list[dict]:
        msgs = [{"role": "system", "content": self.system}] if self.system else []
        return [*msgs, {"role": "user", "content": self.prompt}]


def start_match(
    match_id: str,
    spec: MatchSpec,
    files: dict[str, str],
    worker: WorkerClient,
    store: ArenaStore,
    broker: RunBroker,
) -> str:
    """Start the match in the background; returns its initial state ("running" or "queued").
    `files` maps "a"/"b" to the GGUF file name of that side's variant. Insert the match
    document before calling this."""
    initial = "queued" if runner.worker_lock().locked() else "running"
    broker.publish(match_id, "status", {"match_id": match_id, "state": initial, "current_side": None})
    runner.spawn(match_id, _play(match_id, spec, files, worker, store, broker))
    return initial


async def _answer(worker: WorkerClient, spec: MatchSpec, side: str, broker: RunBroker, match_id: str):
    pieces: list[str] = []
    gen = worker.chat(
        spec.messages(), n_predict=spec.n_predict, temperature=spec.temperature, seed=spec.seed, ignore_eos=False
    )
    async for event, data in gen:
        if event == "token":
            pieces.append(data["text"])
            broker.publish(match_id, "token", {"side": side, "text": data["text"]})
        elif event == "result":
            data["text_bytes_s"] = text_bytes_per_s(data)
            return "".join(pieces), data
        elif event == "error":
            raise WorkerError(502, data.get("detail") or str(data))
    raise WorkerError(502, "generation stream ended without a result")


async def _play(
    match_id: str,
    spec: MatchSpec,
    files: dict[str, str],
    worker: WorkerClient,
    store: ArenaStore,
    broker: RunBroker,
) -> None:
    state, error = "failed", None
    try:
        async with runner.worker_lock():
            for side in SIDES:
                broker.publish(match_id, "status", {"match_id": match_id, "state": "running", "current_side": side})
                await worker.start_server(getattr(spec, side).model_id, files[side], **ARENA_SERVER)
                text, metrics = await _answer(worker, spec, side, broker, match_id)
                await store.side_finished(match_id, side, text, metrics)
                broker.publish(match_id, "side_done", {"side": side, "text": text, "metrics": metrics})
            await worker.stop_server()
        state = "done"
    except asyncio.CancelledError:
        state = "cancelled"
    except WorkerUnavailable:
        error = "EC2 worker unreachable. Is the SSH tunnel open?"
    except WorkerError as e:
        error = f"worker error {e.status}: {e.detail}"
    except Exception as e:  # noqa: BLE001 - a background task must record its failure, not die silently
        log.exception("match %s failed", match_id)
        error = f"{type(e).__name__}: {e}"
    finally:
        try:
            await store.match_finished(match_id, state, error)
        except Exception:  # noqa: BLE001
            log.exception("match %s: could not save final state", match_id)
        broker.publish(match_id, "status", {"match_id": match_id, "state": state, "current_side": None})
        if error:
            broker.publish(match_id, "error", {"detail": error})
        else:
            broker.publish(match_id, "done", {"state": state})
