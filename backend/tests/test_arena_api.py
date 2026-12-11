"""Exercise tests for the arena endpoints (A1-A5).   pytest -k a2  (etc.)"""

import time

from test_runs_api import sse_events

from test_registry import sample

SMOL = {"model_id": "smollm2-135m", "quant": "Q4_K_M"}
SMOL8 = {"model_id": "smollm2-135m", "quant": "Q8_0"}
MATCH = {"prompt": "Name a planet.", "a": SMOL, "b": SMOL8}


def wait_done(client, match_id, timeout=5.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        m = client.get(f"/api/arena/matches/{match_id}").json()
        if m["state"] in ("done", "failed", "cancelled"):
            return m
        time.sleep(0.02)
    raise AssertionError(f"match still {m['state']}")


def setup_models(client):
    client.post("/api/models", json=sample())  # chat model, Q8_0 + Q4_K_M
    client.post("/api/models", json=sample("mamba-130m", name="Mamba-130M", family="SSM", chat=False))


def test_a2_start_match(client, fake_worker):
    setup_models(client)
    r = client.post("/api/arena/matches", json=MATCH)
    assert r.status_code == 202
    assert r.json()["state"] in ("queued", "running") and "id" in r.json()
    wait_done(client, r.json()["id"])
    assert [f for _, f in fake_worker.started] == [
        "SmolLM2-135M-Instruct-Q4_K_M.gguf",
        "SmolLM2-135M-Instruct-Q8_0.gguf",
    ]


def test_a2_validation(client):
    setup_models(client)
    missing = {**MATCH, "b": {"model_id": "nope", "quant": "Q8_0"}}
    assert client.post("/api/arena/matches", json=missing).status_code == 404
    base_model = {**MATCH, "b": {"model_id": "mamba-130m", "quant": "Q8_0"}}
    assert client.post("/api/arena/matches", json=base_model).status_code == 422  # not a chat model
    no_quant = {**MATCH, "b": {"model_id": "smollm2-135m", "quant": "F16"}}
    assert client.post("/api/arena/matches", json=no_quant).status_code == 422
    assert client.post("/api/arena/matches", json={**MATCH, "b": SMOL}).status_code == 422  # same both sides


def test_a3_match_is_blind_until_voted(client):
    setup_models(client)
    match_id = client.post("/api/arena/matches", json=MATCH).json()["id"]
    m = wait_done(client, match_id)
    assert m["id"] == match_id and m["prompt"] == "Name a planet."
    assert m["answers"]["a"]["text"] == "Hello world"
    assert m["answers"]["b"]["metrics"]["decode_tok_s"] == 100.0
    assert m["vote"] is None
    assert m["models"] is None  # hidden until the vote
    assert client.get("/api/arena/matches/000000000000000000000000").status_code == 404


def test_a3_events(client):
    setup_models(client)
    match_id = client.post("/api/arena/matches", json=MATCH).json()["id"]
    wait_done(client, match_id)
    r = client.get(f"/api/arena/matches/{match_id}/events")
    names = [e for e, _ in sse_events(r.text)]
    assert names.count("token") == 4 and names.count("side_done") == 2 and names[-1] == "done"
    assert client.get("/api/arena/matches/000000000000000000000000/events").status_code == 404


def test_a4_vote_reveals_models(client):
    setup_models(client)
    match_id = client.post("/api/arena/matches", json=MATCH).json()["id"]
    wait_done(client, match_id)
    assert client.post(f"/api/arena/matches/{match_id}/vote", json={"winner": "c"}).status_code == 422
    r = client.post(f"/api/arena/matches/{match_id}/vote", json={"winner": "b"})
    assert r.status_code == 200
    assert r.json()["models"] == {"a": SMOL, "b": SMOL8}
    m = client.get(f"/api/arena/matches/{match_id}").json()
    assert m["vote"] == "b" and m["models"]["b"] == SMOL8
    assert client.post(f"/api/arena/matches/{match_id}/vote", json={"winner": "a"}).status_code == 409  # once
    assert client.post("/api/arena/matches/000000000000000000000000/vote", json={"winner": "a"}).status_code == 404


def test_a4_cannot_vote_before_done(client, fake_worker):
    setup_models(client)
    fake_worker.delay_s = 0.3
    match_id = client.post("/api/arena/matches", json=MATCH).json()["id"]
    assert client.post(f"/api/arena/matches/{match_id}/vote", json={"winner": "a"}).status_code == 409
    wait_done(client, match_id)


def test_a5_leaderboard(client):
    setup_models(client)
    for winner in ("b", "b", "tie"):
        match_id = client.post("/api/arena/matches", json=MATCH).json()["id"]
        wait_done(client, match_id)
        client.post(f"/api/arena/matches/{match_id}/vote", json={"winner": winner})
    client.post("/api/arena/matches", json=MATCH)  # unvoted: not counted

    rows = client.get("/api/arena/leaderboard").json()
    assert [r["model"] for r in rows] == ["smollm2-135m/Q8_0", "smollm2-135m/Q4_K_M"]
    assert rows[0]["wins"] == 2 and rows[0]["ties"] == 1 and rows[0]["matches"] == 3
    assert rows[1]["losses"] == 2 and rows[0]["rating"] > 1000 > rows[1]["rating"]
