"""Live progress relay: the runner publishes events, browsers subscribe over Server-Sent Events.

The broker keeps every event of a run in memory, so a browser that connects (or reconnects)
halfway through first gets the history, then live events. A run's stream ends with `done`
or `error`.

Event names and payloads (frontend/src/api/events.js expects exactly these):

    status       {run_id, state, done, total, current}
                 state: "queued" | "running" | "done" | "failed" | "cancelled"
    sample       {config_index, repeat, warmup, metrics}
    config_done  {config_index, config, summary}
    done         {state}
    error        {detail}

History lives only in this process. For a run that finished before the backend restarted,
the events endpoint should answer from the database instead (see `replay_finished`).
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator

from fastapi.responses import StreamingResponse

TERMINAL_EVENTS = ("done", "error")
KEEPALIVE_S = 15  # comment line so proxies don't close an idle connection during a slow model load


class RunBroker:
    def __init__(self) -> None:
        self._history: dict[str, list[tuple[str, dict]]] = {}
        self._subscribers: dict[str, set[asyncio.Queue]] = {}

    def has(self, run_id: str) -> bool:
        return run_id in self._history

    def publish(self, run_id: str, event: str, data: dict) -> None:
        self._history.setdefault(run_id, []).append((event, data))
        for q in self._subscribers.get(run_id, ()):
            q.put_nowait((event, data))

    async def subscribe(self, run_id: str) -> AsyncIterator[tuple[str, dict] | None]:
        """History, then live events, until the run's terminal event. Yields None as a keep-alive
        tick when nothing happened for KEEPALIVE_S seconds."""
        q: asyncio.Queue = asyncio.Queue()
        self._subscribers.setdefault(run_id, set()).add(q)
        try:
            for item in list(self._history.get(run_id, [])):
                yield item
                if item[0] in TERMINAL_EVENTS:
                    return
            while True:
                try:
                    item = await asyncio.wait_for(q.get(), KEEPALIVE_S)
                except TimeoutError:
                    yield None
                    continue
                yield item
                if item[0] in TERMINAL_EVENTS:
                    return
        finally:
            self._subscribers[run_id].discard(q)

    def forget(self, run_id: str) -> None:
        self._history.pop(run_id, None)


def sse_format(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, default=str)}\n\n"


def sse_response(broker: RunBroker, run_id: str) -> StreamingResponse:
    """StreamingResponse relaying a run's events as Server-Sent Events."""

    async def stream():
        async for item in broker.subscribe(run_id):
            yield ": keep-alive\n\n" if item is None else sse_format(*item)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


def replay_finished(run_id: str, state: str, done: int, total: int) -> StreamingResponse:
    """Stream for a run that isn't in the broker (finished before a restart): one status + done."""

    async def stream():
        yield sse_format("status", {"run_id": run_id, "state": state, "done": done, "total": total, "current": None})
        yield sse_format("done", {"state": state})

    return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


broker = RunBroker()


def get_broker() -> RunBroker:
    """FastAPI dependency (tests can override it)."""
    return broker
