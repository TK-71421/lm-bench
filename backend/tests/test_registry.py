"""Model registry tests.

pytest                  # everything
pytest -k example       # the worked examples (pass from the start)
pytest -k ex1           # just exercise 1
"""

import json

from app import config


def sample(model_id="smollm2-135m", **overrides):
    body = {
        "id": model_id,
        "name": "SmolLM2-135M-Instruct",
        "tier": "130M",
        "family": "GQA",
        "arch_notes": "Grouped-query attention, RoPE",
        "params_m": 135,
        "chat": True,
        "repo": "bartowski/SmolLM2-135M-Instruct-GGUF",
        "variants": [
            {"quant": "Q8_0", "file": "SmolLM2-135M-Instruct-Q8_0.gguf", "size_mb": 144.8},
            {"quant": "Q4_K_M", "file": "SmolLM2-135M-Instruct-Q4_K_M.gguf", "size_mb": 105.5},
        ],
    }
    body.update(overrides)
    return body


# ----- worked examples ---------------------------------------------------------------


def test_example_create_and_list(client):
    r = client.post("/api/models", json=sample())
    assert r.status_code == 201
    assert r.json()["id"] == "smollm2-135m"
    assert r.json()["tokenizer"] is None

    client.post("/api/models", json=sample("mamba-130m", name="Mamba-130M", family="SSM", chat=False))
    assert [m["id"] for m in client.get("/api/models").json()] == ["smollm2-135m", "mamba-130m"]
    assert [m["id"] for m in client.get("/api/models?family=SSM").json()] == ["mamba-130m"]
    assert [m["id"] for m in client.get("/api/models?chat=true").json()] == ["smollm2-135m"]


def test_example_validation(client):
    assert client.post("/api/models", json=sample()).status_code == 201
    assert client.post("/api/models", json=sample()).status_code == 409  # duplicate id
    assert client.post("/api/models", json=sample("x", family="RNN")).status_code == 422  # not a Family
    assert client.post("/api/models", json=sample("Bad Slug!")).status_code == 422
    assert client.get("/api/models?family=nope").status_code == 422


# ----- exercise 1: GET /api/models/{id} ----------------------------------------------


def test_ex1_get_one(client):
    client.post("/api/models", json=sample())
    r = client.get("/api/models/smollm2-135m")
    assert r.status_code == 200
    assert r.json()["name"] == "SmolLM2-135M-Instruct"
    assert client.get("/api/models/missing").status_code == 404


# ----- exercise 2: PATCH /api/models/{id} --------------------------------------------


def test_ex2_partial_update(client):
    client.post("/api/models", json=sample())
    r = client.patch("/api/models/smollm2-135m", json={"arch_notes": "GQA, 3 KV heads"})
    assert r.status_code == 200
    assert r.json()["arch_notes"] == "GQA, 3 KV heads"
    assert r.json()["params_m"] == 135  # untouched fields keep their values
    assert len(r.json()["variants"]) == 2


def test_ex2_update_errors(client):
    client.post("/api/models", json=sample())
    assert client.patch("/api/models/smollm2-135m", json={"family": "RNN"}).status_code == 422
    assert client.patch("/api/models/smollm2-135m", json={"params_m": 0}).status_code == 422
    assert client.patch("/api/models/smollm2-135m", json={}).status_code == 400  # nothing to update
    assert client.patch("/api/models/missing", json={"arch_notes": "x"}).status_code == 404


# ----- exercise 3: DELETE /api/models/{id} -------------------------------------------


def test_ex3_delete(client):
    client.post("/api/models", json=sample())
    r = client.delete("/api/models/smollm2-135m")
    assert r.status_code == 204
    assert r.content == b""
    assert client.get("/api/models").json() == []
    assert client.delete("/api/models/smollm2-135m").status_code == 404


# ----- exercise 4: POST /api/models/import -------------------------------------------


def test_ex4_import_is_idempotent(client, fake_worker):
    expected = json.loads(config.MODELS_JSON.read_text())["models"]

    r = client.post("/api/models/import")
    assert r.status_code == 200
    assert r.json() == {"imported": len(expected)}

    models = {m["id"]: m for m in client.get("/api/models").json()}
    assert set(models) == {m["id"] for m in expected}
    lfm = models["lfm2.5-350m"]
    assert lfm["family"] == "Hybrid"
    lfm_files = next(m["files"] for m in expected if m["id"] == "lfm2.5-350m")
    assert {v["quant"] for v in lfm["variants"]} == set(lfm_files)
    # The published files, plus the F16 source and the Experiment 2 levels (x-...).
    assert {"Q8_0", "Q4_K_M", "Q4_0", "QAD-Q4_0", "F16", "x-Q4_K_M"} <= set(lfm_files)

    # Pretend a tokenizer profile was measured, then import again:
    # nothing is duplicated and the measurement survives.
    from pymongo import MongoClient

    profile = {"tokens": 1, "bytes": 4, "bytes_per_token": 4.0, "measured_at": "2026-11-30T00:00:00Z"}
    MongoClient(config.MONGO_URL)[config.MONGO_DB].models.update_one(
        {"_id": "lfm2.5-350m"}, {"$set": {"tokenizer": profile}}
    )
    assert client.post("/api/models/import").json() == {"imported": len(expected)}
    assert len(client.get("/api/models").json()) == len(expected)
    assert client.get("/api/models?family=Hybrid").json()[0]["tokenizer"] is not None


# ----- exercise 5: POST /api/models/{id}/tokenizer -----------------------------------


def test_ex5_tokenizer_profile(client, fake_worker):
    client.post("/api/models", json=sample())
    r = client.post("/api/models/smollm2-135m/tokenizer")
    assert r.status_code == 200
    profile = r.json()["tokenizer"]
    ref = config.REFERENCE_TEXT.read_text(encoding="utf-8")
    assert profile["bytes"] == len(ref.encode("utf-8"))
    assert profile["bytes_per_token"] > 0
    assert "measured_at" in profile

    # It loaded the smallest file (same tokenizer in every quant, and it loads fastest)
    assert fake_worker.started == [("smollm2-135m", "SmolLM2-135M-Instruct-Q4_K_M.gguf")]
    assert fake_worker.tokenized == [ref]
    # and the profile was saved
    assert client.get("/api/models").json()[0]["tokenizer"]["bytes"] == profile["bytes"]


def test_ex5_errors(client):
    assert client.post("/api/models/missing/tokenizer").status_code == 404
    client.post("/api/models", json=sample("empty", variants=[]))
    assert client.post("/api/models/empty/tokenizer").status_code == 409  # no file to load


# ----- exercise 6: GET /api/models/stats/by-family -----------------------------------


def test_ex6_stats_by_family(client):
    client.post("/api/models", json=sample("a", family="GQA", params_m=100))
    client.post("/api/models", json=sample("b", family="GQA", params_m=300))
    client.post("/api/models", json=sample("c", family="SSM", params_m=130, chat=False))
    client.post("/api/models/c/tokenizer")  # needs exercise 5: gives "c" a profile (4.0 bytes/token)

    r = client.get("/api/models/stats/by-family")
    assert r.status_code == 200
    assert r.json() == [
        {"family": "GQA", "models": 2, "avg_params_m": 200.0, "avg_bytes_per_token": None},
        {"family": "SSM", "models": 1, "avg_params_m": 130.0, "avg_bytes_per_token": 4.0},
    ]
