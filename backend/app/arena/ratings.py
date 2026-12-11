"""Leaderboard math: win/loss/tie tallies and Elo ratings from a list of votes.

Elo (the chess rating system): every model starts at 1000. After each vote, the winner
takes points from the loser; beating a higher-rated model moves more points than beating
a lower-rated one. Votes must be processed in the order they were cast.

    expected_a = 1 / (1 + 10 ** ((rating_b - rating_a) / 400))
    rating_a  += K * (score_a - expected_a)        score: win 1, tie 0.5, loss 0
"""

from __future__ import annotations

from collections.abc import Iterable

START = 1000.0
K = 32.0


def expected(r_a: float, r_b: float) -> float:
    return 1 / (1 + 10 ** ((r_b - r_a) / 400))


def leaderboard(votes: Iterable[dict], k: float = K, start: float = START) -> list[dict]:
    """votes: [{"a": "<model key>", "b": "<model key>", "winner": "a" | "b" | "tie"}, ...] oldest first.
    A model key is whatever identifies a contestant, e.g. "smollm2-360m/Q4_K_M".

    Returns [{"model", "rating", "matches", "wins", "losses", "ties"}, ...], best rating first.
    """
    rows: dict[str, dict] = {}

    def row(key: str) -> dict:
        return rows.setdefault(key, {"model": key, "rating": start, "matches": 0, "wins": 0, "losses": 0, "ties": 0})

    for v in votes:
        a, b = row(v["a"]), row(v["b"])
        score_a = {"a": 1.0, "b": 0.0, "tie": 0.5}[v["winner"]]
        e_a = expected(a["rating"], b["rating"])
        a["rating"] += k * (score_a - e_a)
        b["rating"] += k * ((1 - score_a) - (1 - e_a))
        for r in (a, b):
            r["matches"] += 1
        if v["winner"] == "tie":
            a["ties"] += 1
            b["ties"] += 1
        else:
            winner, loser = (a, b) if v["winner"] == "a" else (b, a)
            winner["wins"] += 1
            loser["losses"] += 1

    out = sorted(rows.values(), key=lambda r: (-r["rating"], r["model"]))
    for r in out:
        r["rating"] = round(r["rating"], 1)
    return out
