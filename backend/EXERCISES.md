# Backend exercises: FastAPI + MongoDB

These exercises build the **model registry**, worth 5 points under Functionality. The code is in [app/routers/models.py](app/routers/models.py). Each exercise is a stub that returns `501` until you write it, and each has a test in [tests/test_registry.py](tests/test_registry.py) that passes once you're done.

## Fast track (read this first)

To fit the deadline, all backend exercises are now implemented (Ex1 by you, the rest by Claude; see the AI log). They're for study now: each route has a comment explaining its design choice, and several have a **Read-check** question. Use them to prepare for the demo Q&A.

**The 6 ideas to take away**, one per row (if you can explain these, you've got the backend):

| Idea | Where you practice it |
|---|---|
| Routes, path parameters, status codes (404/409/422/202/204) | Ex1, Ex2, R2 |
| Partial updates: `exclude_unset` + `$set`, and `find_one_and_update` | Ex2, Ex5 |
| Idempotent writes with upsert and `$setOnInsert` | Ex4 |
| Aggregation pipelines: `$group`, then `$lookup` (a join) | Ex6, R6 |
| Document design: embed vs. a separate collection, plus indexes | R1 (Q1, Q2) |
| Background work + streaming: 202 Accepted, then Server-Sent Events | R2, R4 |

## Setup (once)

```bash
docker compose up -d                 # from the repo root: MongoDB on 127.0.0.1:27017
cd backend
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt     # Windows (Linux/macOS: .venv/bin/pip)
.venv/Scripts/python -m pytest -q                 # 2 pass (worked examples), 8 fail (your exercises)
```

Run the API and try it in the browser:

```bash
.venv/Scripts/uvicorn app.main:app --reload       # then open http://localhost:8000/docs
```

`/docs` is generated from your code: route decorators, type hints, and Pydantic models. Every endpoint you write appears there automatically, and you can call it with "Try it out".

Check one exercise at a time with `-k`:

```bash
.venv/Scripts/python -m pytest -q -k ex1
```

## Read these first (10 min)

The worked examples in `models.py` (`create_model`, `list_models`) show every pattern you need. While reading, find these four ideas:

| Idea | Where in the code | What it does |
|---|---|---|
| **Path operation** | `@router.post("")`, `@router.get("")` | Connects an HTTP method + URL to an `async def` function. The router adds the `/api/models` prefix. |
| **Request validation** | `body: ModelCreate` | FastAPI parses the JSON body and validates it with the Pydantic model. If validation fails, the client gets a 422 and your function never runs. |
| **Dependency injection** | `db: AsyncDatabase = Depends(get_db)` | FastAPI calls `get_db()` for you and passes in the result. The tests use the same mechanism to swap the real EC2 worker for a fake one (`app.dependency_overrides` in `tests/conftest.py`). |
| **Async I/O** | `await db.models.insert_one(...)`, `async for doc in cursor` | While this request waits on MongoDB, the server can handle other requests. Every call to the database goes through `await`. |

MongoDB basics used throughout:
- **Collection:** `db.models` holds the models. It's created automatically on the first insert.
- **Document:** one model, stored as a Python dict. The `_id` field is the primary key, and here it is the slug (for example `"smollm2-135m"`).
- **Filter:** the dict passed to `find`, `find_one`, `update_one` or `delete_one`. For example, `{"_id": "x"}` or `{"family": "SSM", "chat": True}` (all conditions must match).
- **Update operators:** `{"$set": {...}}` changes only the fields listed. Without `$set`, you'd replace the whole document.

Reference: [FastAPI tutorial](https://fastapi.tiangolo.com/tutorial/) · [PyMongo async tutorial](https://pymongo.readthedocs.io/en/stable/async-tutorial.html) · [MongoDB CRUD](https://www.mongodb.com/docs/manual/crud/)

---

## Exercise 1: get one model (`GET /api/models/{model_id}`)

**Concepts:** path parameters, 404 handling, `find_one`

- `{model_id}` in the route path becomes the `model_id: str` argument of your function.
- `await db.models.find_one(filter)` returns one document as a dict, or `None` if nothing matches.
- If nothing matches, return a 404. Look at how `create_model` raises its 409.
- If it does match, convert the document with `model_from_doc(doc)`, which renames `_id` to `id`.

Test: `pytest -k ex1`

## Exercise 2: partial update (`PATCH /api/models/{model_id}`)

**Concepts:** PATCH semantics, optional Pydantic fields, `$set`, getting the updated document back in one round trip

1. **Write `ModelUpdate` in [app/schemas.py](app/schemas.py).**
   - Give it the same fields as `ModelBase`, but make each one optional (`X | None = None`) and keep each field's validation rules. For example, `params_m` must still be `ge=1`.
   - Leave out `id`, because the primary key doesn't change.
2. **Write the handler.**
   - Use `body.model_dump(exclude_unset=True)` to get only the fields the client actually sent. This is what makes PATCH different from PUT, which replaces the whole document.
   - If that dict is empty, return **400** ("nothing to update").
   - Use `db.models.find_one_and_update(filter, {"$set": changes}, return_document=ReturnDocument.AFTER)`. It returns the document as it looks after the update, or `None` if nothing matched (return 404 in that case).
   - `ReturnDocument` comes from `pymongo`.

Question to think about: why `exclude_unset` and not `exclude_none`? What would happen if a client wanted to set `repo` to `null` on purpose?

Test: `pytest -k ex2`

## Exercise 3: delete (`DELETE /api/models/{model_id}`)

**Concepts:** status codes with no response body, write results

- `await db.models.delete_one(filter)` returns a result whose `.deleted_count` is 0 or 1.
- If the count is 0, return 404.
- Otherwise return nothing. The decorator already sets `status_code=204`, which means "success, no content".

Test: `pytest -k ex3`

## Exercise 4: import from `config/models.json` (`POST /api/models/import`)

**Concepts:** idempotency, upsert, `$setOnInsert`, reshaping data

This turns the model lineup into registry entries, so you don't have to type in 8 models by hand.

1. Read [config/models.json](../config/models.json) using `config.MODELS_JSON` with `json.loads(path.read_text())`.
2. Each entry has `"files": {"Q8_0": "x.gguf", ...}`, but the registry stores `variants: [{"quant": "Q8_0", "file": "x.gguf"}, ...]`. Convert between the two shapes.
3. Build a `ModelCreate(...)` from each entry. Pydantic then validates the config file for you: a typo in `family` would raise an error here instead of saving bad data.
4. Write each model with `update_one({"_id": ...}, {...}, upsert=True)`.
   - `upsert=True` means "update if it exists, insert if it doesn't".
   - Use `$set` for the fields from the file, and `"$setOnInsert": {"tokenizer": None}` so a tokenizer profile measured earlier isn't erased when you import again.
5. Return `{"imported": <number of entries>}`.

**Idempotent** means running the import twice gives the same result as running it once. The test checks this.

Bonus (not tested): fill in `size_mb` for each variant from `await worker.files()`, which lists the files on the EC2 instance. Add a `worker: WorkerClient = Depends(get_worker)` parameter the same way exercise 5 does.

Test: `pytest -k ex4`

## Exercise 5: tokenizer profile (`POST /api/models/{model_id}/tokenizer`)

**Concepts:** calling another service from an endpoint, dependency injection of a client, embedded subdocuments, timestamps

The worker on EC2 does the measuring. You talk to it through `worker`, which is the [WorkerClient](app/worker_client.py) passed in by `Depends`. In tests it's the `FakeWorker` from `conftest.py`.

1. Look up the model. Return 404 if it doesn't exist, or **409** if it has no variants, since there's no file to load.
2. Pick the variant with the smallest `size_mb`; treat a missing size as infinitely large. Every quantization of a model uses the same tokenizer, so the smallest file gives the same answer and loads fastest. Tip: `min(..., key=...)`.
3. Call `await worker.start_server(model_id, file)`, then `await worker.tokenize(text)`, where `text` is [config/reference_text.txt](../config/reference_text.txt) (`config.REFERENCE_TEXT`, read with `encoding="utf-8"`).
4. Save `{"tokens", "bytes", "bytes_per_token", "measured_at"}` into the model's `tokenizer` field with `$set`.
   - Use the `bytes_per_token` value the worker returns.
   - Set `measured_at` to `datetime.now(timezone.utc)`. MongoDB stores it as a real date type.
5. Return the updated model.

You don't need to handle the case where the worker is unreachable. `main.py` already turns `WorkerUnavailable` into a 503 for every route. Look at how `@app.exception_handler` does that.

Test: `pytest -k ex5`. After that, try it for real: open the tunnel and call it from `/docs`. This feeds **Experiment 1** in [docs/experiments.md](../docs/experiments.md).

## Exercise 6: aggregation (`GET /api/models/stats/by-family`)

**Concepts:** aggregation pipelines, the MongoDB equivalent of SQL `GROUP BY`

The dashboard uses this pattern a lot later: medians and p95 by architecture are all aggregations. This exercise is the small first version.

An aggregation is a list of stages. Each stage transforms the stream of documents coming out of the stage before it:

```python
pipeline = [
    {"$group": {"_id": "$family", ...}},   # one output doc per family; "$field" means "the value of field"
    {"$sort": {"_id": 1}},                  # alphabetical
    {"$project": {...}},                    # rename/hide fields to match the response shape
]
cursor = await db.models.aggregate(pipeline)   # note: aggregate itself is awaited, then iterated
```

Return a list of objects shaped like this:

```json
{"family": "GQA", "models": 2, "avg_params_m": 200.0, "avg_bytes_per_token": null}
```

Use the accumulators `$sum` and `$avg`. You can reach into an embedded document with a dotted path: `"$tokenizer.bytes_per_token"`. Note that `$avg` skips missing and `null` values. If no model in a family has been profiled yet, what does it return?

Test: `pytest -k ex6` (requires exercise 5)

---

## When you're done with Phase 1

1. `pytest -q -k "example or ex"` passes, and `ruff check .` and `ruff format --check .` are both clean.
2. Tell me, and I'll review your code. I'll look for correctness, edge cases, and anything the tests don't cover.

---

# Phase 2: benchmark runner (R1–R6)

This phase is the **benchmark runner** (10 pts) and feeds the **dashboard** (10 pts). The measurement machinery is already written and tested (`pytest -q tests/test_bench.py`, 18 tests). You design how runs and results are stored, and write the endpoints.

## What's already built (read these first, 15 min)

| File | What it does | Look for |
|---|---|---|
| [app/bench/sweep.py](app/bench/sweep.py) | `SweepSpec` is the request body for starting a run. `expand_sweep(spec, variants)` turns it into `RunConfig`s, one per sweep value. | One setting varies at a time, which keeps the comparison controlled. Invalid values raise `ValueError` with a readable message. |
| [app/bench/runner.py](app/bench/runner.py) | `start_run(...)` runs a sweep as a **background task** and returns immediately. Runs queue behind a lock. `cancel_run(id)` stops one. | `asyncio.create_task`: why can't the HTTP request just `await` the whole sweep? |
| [app/bench/stats.py](app/bench/stats.py) | `summarize(samples)` computes median, p95, min and max per metric, plus quality flags (throttled, paging, swapping) and imputed $ per 1M tokens and bytes. | The summary shape in the docstring. You'll store it and query into it. |
| [app/bench/events.py](app/bench/events.py) | `RunBroker` stores events in memory and fans them out to subscribers. `sse_response(broker, run_id)` streams them as Server-Sent Events. | The event names and payloads at the top. The React exercises consume exactly these. |
| [app/bench/store.py](app/bench/store.py) | The `RunStore` interface: the three moments when the runner hands you data to save. | Your exercise R1. |

**How a run flows:**

```
POST /api/runs -> your handler: look up model, expand_sweep, insert run doc, runner.start_run -> 202 {id}
                                                                          | (background task)
   worker.start_server -> warmup + repeats via worker.generate -> summarize -> store.config_finished
                                    | every step: broker.publish(...)
GET /api/runs/{id}/events <---------+ (SSE to the browser)
```

## R1: design the documents and implement `MongoRunStore` ([app/bench/store.py](app/bench/store.py))

**Concepts:** document modelling (embed or reference), ObjectIds, `$inc`, indexes

Decide what goes in a `runs` document and what goes in a `results` document. Write the design down as a comment at the top of `store.py`. A few questions to settle first:
- Should a run's per-configuration results be **embedded** in the run document, or kept in a separate `results` collection that references the run (`run_id`)?
  - Consider: a MongoDB document is capped at 16 MB.
  - The dashboard queries results across *all* runs (R6).
  - Each result holds every timed sample. In Phase 1, the variants were embedded. Why was that the right call there, and is this case different?
- Which `_id` should a run get? MongoDB's default `ObjectId` sorts roughly by creation time, which R3 can use. The API sends it to the browser as `str(oid)`, and turns it back with `ObjectId(run_id)` from `bson`. An invalid string raises `bson.errors.InvalidId`; treat that as a 404.
- Which **indexes** will your queries need? Results are looked up by run, and filtered by model. Create them in `db.connect()` with `create_index`.

Then implement the three methods:

| Method | When the runner calls it | What to save |
|---|---|---|
| `run_started` | the run got the worker | state `running` |
| `config_finished` | one configuration is fully measured | the config, the samples and the summary. Also bump the run's `done` count (`$inc`). |
| `run_finished` | always, at the end | final `state`, `done`, `error` |

No dedicated test; R2–R6 test it through the API.

## R2: `POST /api/runs`

**Concepts:** 202 Accepted (the work happens after the response), background tasks, mapping errors to status codes

1. Look up `spec.model_id` in `models`. Return 404 if it doesn't exist.
2. Call `configs = expand_sweep(spec, model["variants"])`. If it raises `ValueError`, return **422** with the message.
3. **Insert the run document first**, with state `queued`, `total = len(configs)`, `done = 0`, the spec (`spec.model_dump()`) and `created_at`. The runner can call your store as soon as you start it.
4. Call `state = runner.start_run(str(run_id), spec, configs, worker, store, broker)`.
5. Return `{"id": str, "state": state, "total": int}`.

Test: `pytest -k r2`

## R3: `GET /api/runs` and `GET /api/runs/{id}`

**Concepts:** sorting, projection, combining two collections

- **The list** returns the newest run first, as `[{"id", "model_id", "state", "total", "done", "created_at"}, ...]`. Add a limit too, say 50.
- **One run** returns the same fields plus `"error"`, `"spec"`, and `"results"`, sorted by `config_index`. Each entry in `results` is `[{"config_index", "label", "config", "summary"}, ...]`, without the raw samples, to keep it light.
- Return 404 for an unknown or invalid id.

Test: `pytest -k r3`

## R4: `GET /api/runs/{id}/events`

**Concepts:** streaming responses, Server-Sent Events, what lives in memory vs. in the database

- If `broker.has(run_id)`, return `sse_response(broker, run_id)`. That's all the live case needs.
- Otherwise the run isn't in memory: either it finished before the backend restarted, or it doesn't exist.
  - If the run document exists, return `replay_finished(run_id, state, done, total)`.
  - If it doesn't, return 404.
- Try it with curl while a real run is going: `curl -N http://localhost:8000/api/runs/<id>/events`. The `-N` flag turns off curl's buffering.

Test: `pytest -k r4`

## R5: `POST /api/runs/{id}/cancel`

- 404 if the run doesn't exist.
- **409** if `runner.cancel_run(run_id)` returns `False`, because the run has already finished.
- Otherwise return `{"id": ..., "cancelled": true}`. The runner records the state `cancelled` itself.

Test: `pytest -k r5`

## R6: `GET /api/results/summary`: the dashboard's data

**Concepts:** `$lookup` (a join), `$unwind`, `$project` into nested fields, filtering before and after a join

Return one flat row per measured configuration, joined with the model's architecture:

```json
{"run_id": "...", "model_id": "smollm2-135m", "family": "GQA", "tier": "130M", "quant": "Q4_K_M",
 "label": "ctx_size=512", "config": {},
 "decode_tok_s": 53.6, "prefill_tok_s": 188.0, "ttft_ms": 61.0, "ttft_ms_p95": 70.2,
 "text_bytes_s": 214.4, "peak_rss_mb": 170.1,
 "usd_per_1m_tokens": 0.0539, "usd_per_1m_bytes": 0.0135, "flagged": false}
```

The rates and `ttft_ms` are medians from the summary. `ttft_ms_p95` is the latency tail.

| Query parameter | Effect |
|---|---|
| `?family=SSM` | only that architecture |
| `?exclude_flagged=true` | drop configurations with throttled, paging or swapping samples. This is the creative-pool item "constraint-aware results". |

Pipeline sketch: `$match` (flagged) → `$lookup` `models` on `model_id` = `_id` → `$unwind` → `$match` (family) → `$project`. Dotted paths reach into the summary: `"$summary.metrics.decode_tok_s.median"`.

Test: `pytest -k r6`

## Try it for real

1. Open the tunnel: `ssh -N -L 8001:127.0.0.1:8000 tkelley@<ec2-host>`.
2. Turn on bench mode on EC2.
3. Start the backend, then `POST /api/models/import` (needs exercise 4).
4. Start a short run from `/docs`: `{"model_id": "smollm2-135m", "quant": "Q4_K_M", "repeats": 3, "sweep": {"param": "threads", "values": [1, 2]}}`
5. Watch it with `curl -N http://localhost:8000/api/runs/<id>/events`. That's Experiment 4 in [docs/experiments.md](../docs/experiments.md); write your prediction first.

---

# Phase 3: arena (A1–A5)

This phase is the **arena** (5 pts). One prompt goes to two instruct models, their answers stream side by side, and the user votes. The voting is **blind**: the page shows "A" and "B", and reveals which model was which only after the vote, so the votes measure the answers rather than the reputations. Tests: `tests/test_arena_api.py`. The plumbing tests are in `tests/test_arena.py` (4, passing).

## What's already built

| File | What it does |
|---|---|
| [app/arena/match.py](app/arena/match.py) | `MatchSpec` is the request body: prompt, optional system message, sides `a` and `b` (`{model_id, quant}`), plus `n_predict`, `temperature` and `seed`. `start_match(...)` plays the match in the background. With 1 GiB of RAM, side A loads and answers, then side B. It shares the worker lock with benchmark runs. The events and their payloads are listed in the docstring. |
| [app/arena/ratings.py](app/arena/ratings.py) | `leaderboard(votes)` turns a list of votes into win/loss/tie counts and **Elo** ratings. The docstring explains the formula. |
| [app/arena/store.py](app/arena/store.py) | The `ArenaStore` interface: `side_finished`, `match_finished`. |
| worker `/generate` with `messages` | The instruct models are prompted through their own **chat template**, the special tokens each model was fine-tuned with. The worker applies it with llama-server's `/apply-template`. |

## A1: the `matches` documents and `MongoArenaStore`

One document per match should be enough. Think about what's needed:
- to show the answers: `answers.a`, `answers.b`, each with text and metrics
- for the blind reveal: which model and quant each side was
- for the leaderboard: the vote, and when it was cast, because Elo processes votes in order

`side_finished` can write into the nested field directly: `{"$set": {f"answers.{side}": {...}}}`.

## A2: `POST /api/arena/matches`

- Look up both models. Return 404 if either is missing.
- Return **422** if either model isn't a chat model (`chat: false`), or doesn't have the requested quant. `MatchSpec` already rejects the same model and quant on both sides.
- Resolve each side's file name from the model's variants.
- Insert the match document, then call `state = start_match(id, spec, {"a": file_a, "b": file_b}, worker, store, broker)`.
- Return 202 `{"id", "state"}`.

## A3: `GET /api/arena/matches/{id}` and `/events`

The match response:

```json
{"id": "...", "state": "done", "prompt": "...",
 "answers": {"a": {"text": "...", "metrics": {}}, "b": null},
 "vote": null,
 "models": null}
```

- `models` is `null` until there's a vote. After that it's `{"a": {"model_id", "quant"}, "b": {...}}`.
- `/events` is the same pattern as R4: `sse_response` if `broker.has(id)`, `replay_finished` if the match exists, and 404 otherwise.

## A4: `POST /api/arena/matches/{id}/vote`

- The body is `{"winner": "a" | "b" | "tie"}`; the `Vote` model already validates it.
- Return **409** if the match isn't `done` or already has a vote, and 404 if it doesn't exist.
- Save the vote with a timestamp, and return `{"winner", "models"}`. That's the reveal.

## A5: `GET /api/arena/leaderboard`

- Fetch the voted matches, oldest vote first. Turn each into `{"a": "model_id/quant", "b": "...", "winner": ...}`, and return `leaderboard(votes)`.
- Question: what changes in the ratings if you process the same votes newest first, and why does Elo care about order?
