"""Arena plumbing tests (match loop, Elo). These pass from the start."""

import asyncio

import pytest
from pydantic import ValidationError

from app.arena.match import MatchSpec, start_match
from app.arena.ratings import leaderboard
from app.bench.events import RunBroker

from conftest import FakeWorker

SPEC = {
    "prompt": "Name a planet.",
    "a": {"model_id": "smollm2-360m", "quant": "Q4_K_M"},
    "b": {"model_id": "qwen2.5-0.5b", "quant": "Q4_K_M"},
}
FILES = {"a": "smol.gguf", "b": "qwen.gguf"}


class MemoryArenaStore:
    def __init__(self):
        self.sides, self.finished = [], []

    async def side_finished(self, match_id, side, text, metrics):
        self.sides.append((side, text, metrics))

    async def match_finished(self, match_id, state, error):
        self.finished.append((state, error))


def play(spec=SPEC, worker=None):
    worker, store, broker = worker or FakeWorker(), MemoryArenaStore(), RunBroker()

    async def go():
        start_match("m1", MatchSpec(**spec), FILES, worker, store, broker)
        return [e async for e in broker.subscribe("m1") if e is not None]

    return worker, store, asyncio.run(go())


def test_match_plays_both_sides_in_order():
    worker, store, events = play({**SPEC, "system": "Be brief."})
    assert worker.started == [("smollm2-360m", "smol.gguf"), ("qwen2.5-0.5b", "qwen.gguf")]
    assert worker.chatted[0] == [
        {"role": "system", "content": "Be brief."},
        {"role": "user", "content": "Name a planet."},
    ]
    assert all(g["ignore_eos"] is False and g["temperature"] == 0.7 for g in worker.generated)
    tokens = [d for e, d in events if e == "token"]
    assert [t["side"] for t in tokens] == ["a", "a", "b", "b"]
    side_done = [d for e, d in events if e == "side_done"]
    assert [d["side"] for d in side_done] == ["a", "b"]
    assert side_done[0]["text"] == "Hello world"
    assert "model_id" not in str(events)  # blind: events never name the models
    assert events[-1] == ("done", {"state": "done"})
    assert [s[0] for s in store.sides] == ["a", "b"] and store.finished == [("done", None)]


def test_match_error():
    w = FakeWorker()
    w.fail_on_generate = "out of memory"
    _, store, events = play(worker=w)
    assert events[-1][0] == "error" and "out of memory" in events[-1][1]["detail"]
    assert store.finished[0][0] == "failed"


def test_same_model_both_sides_rejected():
    with pytest.raises(ValidationError):
        MatchSpec(**{**SPEC, "b": SPEC["a"]})


def test_elo():
    rows = leaderboard([{"a": "x", "b": "y", "winner": "a"}])
    assert rows[0] == {"model": "x", "rating": 1016.0, "matches": 1, "wins": 1, "losses": 0, "ties": 0}
    assert rows[1]["rating"] == 984.0 and rows[1]["losses"] == 1

    # an upset (lower-rated model wins) moves more points than an expected win
    two_votes = [{"a": "x", "b": "y", "winner": "a"}, {"a": "x", "b": "y", "winner": "b"}]
    rows = {r["model"]: r for r in leaderboard(two_votes)}
    assert rows["y"]["rating"] > 1000 > rows["x"]["rating"]

    rows = leaderboard([{"a": "x", "b": "y", "winner": "tie"}])
    assert [r["rating"] for r in rows] == [1000.0, 1000.0] and rows[0]["ties"] == 1
    assert leaderboard([]) == []
