"""Exercise tests for runs and results (R1-R6). They go through the HTTP API only, so your
MongoDB document design is up to you.

    pytest -k r2        # etc.
"""

import time

from app.bench.events import RunBroker, get_broker
from app.main import app

from test_registry import sample

SPEC = {"model_id": "smollm2-135m", "quant": "Q4_K_M", "repeats": 3, "warmup": 1}


def wait_for(client, run_id, states=("done", "failed", "cancelled"), timeout=5.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        run = client.get(f"/api/runs/{run_id}").json()
        if run["state"] in states:
            return run
        time.sleep(0.02)
    raise AssertionError(f"run {run_id} still {run['state']} after {timeout}s")


def sse_events(text):
    """Parse a Server-Sent Events body into [(event, data_json_text), ...]."""
    out = []
    for block in text.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines() if not line.startswith(":"))
        if "event" in lines:
            out.append((lines["event"], lines.get("data")))
    return out


# ----- R1 + R2: start a run, results get saved -------------------------------------


def test_r2_start_run(client, fake_worker):
    client.post("/api/models", json=sample())
    r = client.post("/api/runs", json={**SPEC, "sweep": {"param": "quant", "values": ["Q8_0", "Q4_K_M"]}})
    assert r.status_code == 202
    body = r.json()
    assert set(body) >= {"id", "state", "total"}
    assert body["state"] in ("queued", "running") and body["total"] == 2

    run = wait_for(client, body["id"])
    assert run["state"] == "done", run
    assert fake_worker.started == [
        ("smollm2-135m", "SmolLM2-135M-Instruct-Q8_0.gguf"),
        ("smollm2-135m", "SmolLM2-135M-Instruct-Q4_K_M.gguf"),
    ]


def test_r2_validation(client):
    client.post("/api/models", json=sample())
    assert client.post("/api/runs", json={**SPEC, "model_id": "missing"}).status_code == 404
    assert client.post("/api/runs", json={**SPEC, "quant": "F16"}).status_code == 422  # model has no F16
    bad_sweep = {**SPEC, "sweep": {"param": "ctx_size", "values": [512, 100000]}}
    assert client.post("/api/runs", json=bad_sweep).status_code == 422
    assert client.post("/api/runs", json={**SPEC, "repeats": 0}).status_code == 422


# ----- R3: read runs back ----------------------------------------------------------


def test_r3_get_run_with_results(client):
    client.post("/api/models", json=sample())
    run_id = client.post("/api/runs", json={**SPEC, "sweep": {"param": "prompt", "values": ["short", "long"]}}).json()[
        "id"
    ]
    run = wait_for(client, run_id)

    assert run["id"] == run_id
    assert run["model_id"] == "smollm2-135m"
    assert run["total"] == 2 and run["done"] == 2
    assert run["error"] is None
    assert "created_at" in run
    assert [res["config_index"] for res in run["results"]] == [0, 1]
    first = run["results"][0]
    assert first["config"]["prompt"] == "short"
    assert first["summary"]["metrics"]["decode_tok_s"]["median"] == 100.0
    assert first["summary"]["n"] == 3
    assert client.get("/api/runs/000000000000000000000000").status_code == 404


def test_r3_list_runs_newest_first(client):
    client.post("/api/models", json=sample())
    ids = [client.post("/api/runs", json=SPEC).json()["id"] for _ in range(2)]
    for i in ids:
        wait_for(client, i)
    runs = client.get("/api/runs").json()
    assert [r["id"] for r in runs] == ids[::-1]
    assert set(runs[0]) >= {"id", "model_id", "state", "total", "done", "created_at"}


# ----- R4: live events -------------------------------------------------------------


def test_r4_events_stream(client):
    client.post("/api/models", json=sample())
    run_id = client.post("/api/runs", json=SPEC).json()["id"]
    wait_for(client, run_id)
    r = client.get(f"/api/runs/{run_id}/events")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/event-stream")
    names = [e for e, _ in sse_events(r.text)]
    assert names[0] == "status" and names[-1] == "done"
    assert names.count("sample") == 1 + 3 and names.count("config_done") == 1


def test_r4_events_after_restart_and_unknown(client):
    client.post("/api/models", json=sample())
    run_id = client.post("/api/runs", json=SPEC).json()["id"]
    wait_for(client, run_id)
    app.dependency_overrides[get_broker] = lambda: RunBroker()  # as if the backend restarted
    names = [e for e, _ in sse_events(client.get(f"/api/runs/{run_id}/events").text)]
    assert names == ["status", "done"]
    assert client.get("/api/runs/000000000000000000000000/events").status_code == 404


# ----- R5: cancel ------------------------------------------------------------------


def test_r5_cancel(client, fake_worker):
    client.post("/api/models", json=sample())
    fake_worker.delay_s = 0.05
    run_id = client.post("/api/runs", json={**SPEC, "repeats": 20}).json()["id"]
    time.sleep(0.1)
    assert client.post(f"/api/runs/{run_id}/cancel").status_code == 200
    assert wait_for(client, run_id)["state"] == "cancelled"
    assert client.post(f"/api/runs/{run_id}/cancel").status_code == 409  # not running any more
    assert client.post("/api/runs/000000000000000000000000/cancel").status_code == 404


# ----- R6: dashboard summary -------------------------------------------------------


def test_r6_results_summary(client, fake_worker):
    client.post("/api/models", json=sample())
    client.post("/api/models", json=sample("mamba-130m", name="Mamba-130M", family="SSM", chat=False))
    wait_for(client, client.post("/api/runs", json=SPEC).json()["id"])
    fake_worker.steal_pct = 30.0  # the next run gets throttled
    wait_for(client, client.post("/api/runs", json={**SPEC, "model_id": "mamba-130m"}).json()["id"])

    rows = client.get("/api/results/summary").json()
    assert len(rows) == 2
    row = next(r for r in rows if r["model_id"] == "smollm2-135m")
    assert row["family"] == "GQA" and row["tier"] == "130M" and row["quant"] == "Q4_K_M"
    assert row["decode_tok_s"] == 100.0 and row["prefill_tok_s"] == 200.0
    assert row["ttft_ms_p95"] == 50.0
    assert row["text_bytes_s"] == 400.0
    assert row["usd_per_1m_tokens"] > 0 and row["flagged"] is False
    assert row["instance_type"] == "t3.micro" and row["price_per_hour"] == 0.0104
    assert row["cpu_user_pct"] == 95.0
    assert set(row) >= {"run_id", "label", "config", "ttft_ms", "peak_rss_mb", "usd_per_1m_bytes"}

    assert [r["model_id"] for r in client.get("/api/results/summary?family=SSM").json()] == ["mamba-130m"]
    assert [r["model_id"] for r in client.get("/api/results/summary?exclude_flagged=true").json()] == ["smollm2-135m"]
    assert len(client.get("/api/results/summary?instance_type=t3.micro").json()) == 2
    assert client.get("/api/results/summary?instance_type=m7i-flex.large").json() == []
