"""Tests for the runner plumbing (stats, sweep expansion, event broker, run loop).
These pass from the start; they don't need MongoDB or your exercises."""

import asyncio

import pytest

from app.bench import pricing, runner
from app.bench.events import RunBroker
from app.bench.stats import percentile, sample_flags, summarize, usd_per_million
from app.bench.sweep import SweepSpec, expand_sweep

from conftest import FakeWorker

VARIANTS = [
    {"quant": "Q8_0", "file": "m-Q8_0.gguf", "size_mb": 145},
    {"quant": "Q4_K_M", "file": "m-Q4_K_M.gguf", "size_mb": 106},
]

# ----- stats -------------------------------------------------------------------------


def test_percentile_matches_numpy_linear():
    xs = [10, 20, 30, 40, 50]
    assert percentile(xs, 50) == 30
    assert percentile(xs, 95) == pytest.approx(48.0)  # numpy.percentile(xs, 95)
    assert percentile([7], 95) == 7
    assert percentile([], 50) is None
    assert percentile([3, None, 1], 50) == 2  # None values are ignored


def test_imputed_cost():
    # 0.0104 $/h at 36 tok/s: 36*3600 = 129,600 tok/h -> $0.0802 per 1M tokens
    assert usd_per_million(36, 0.0104) == pytest.approx(0.0802, abs=1e-4)
    assert usd_per_million(0, 0.0104) is None
    assert usd_per_million(None, 0.0104) is None
    assert usd_per_million(36, None) is None  # unknown instance: no price, so no cost


def test_price_per_host():
    assert pricing.price_per_hour("t3.micro") == 0.0104
    # The plan's "is ~10x the price worth it?" pair.
    assert 8 < pricing.price_per_hour("m7i-flex.large") / pricing.price_per_hour("t3.micro") < 10
    assert pricing.price_per_hour("x9.mystery") is None
    assert pricing.price_per_hour(None) is None


def test_flags():
    assert sample_flags({"steal_pct": 0.5, "major_faults": 3, "swap_delta_mb": 0}) == []
    assert sample_flags({"steal_pct": 12, "major_faults": 500, "swap_delta_mb": 4}) == [
        "throttled",
        "paging",
        "swapping",
    ]


def test_summarize():
    samples = [
        {"decode_tok_s": v, "prefill_tok_s": 200, "ttft_ms": 50, "text_bytes_s": v * 4, "steal_pct": s}
        for v, s in [(50, 0), (52, 0), (48, 0), (51, 9), (49, 0)]
    ]
    s = summarize(samples, price_per_hour=0.0104)
    assert s["n"] == 5
    assert s["metrics"]["decode_tok_s"]["median"] == 50
    assert s["metrics"]["decode_tok_s"]["min"] == 48
    assert s["flags"]["throttled"] == 1 and s["flagged"] is True
    assert s["cost"]["price_per_hour"] == 0.0104
    assert s["cost"]["usd_per_1m_tokens"] == usd_per_million(50, 0.0104)
    assert s["cost"]["usd_per_1m_bytes"] == usd_per_million(200, 0.0104)
    # The same speed on a ~9x pricier instance costs ~9x more per token.
    big = summarize(samples, price_per_hour=0.09576)
    assert big["cost"]["usd_per_1m_tokens"] / s["cost"]["usd_per_1m_tokens"] == pytest.approx(9.2, abs=0.05)
    assert summarize(samples)["cost"]["usd_per_1m_tokens"] is None


# ----- sweep expansion ---------------------------------------------------------------


def test_expand_no_sweep():
    [c] = expand_sweep(SweepSpec(model_id="m", quant="Q8_0"), VARIANTS)
    assert c.file == "m-Q8_0.gguf" and c.label == "base" and c.server.ctx_size == 2048


def test_expand_sweeps():
    spec = SweepSpec(model_id="m", quant="Q8_0", sweep={"param": "quant", "values": ["Q8_0", "Q4_K_M"]})
    assert [c.file for c in expand_sweep(spec, VARIANTS)] == ["m-Q8_0.gguf", "m-Q4_K_M.gguf"]

    spec = SweepSpec(model_id="m", quant="Q8_0", sweep={"param": "ctx_size", "values": [512, 2048]})
    cs = expand_sweep(spec, VARIANTS)
    assert [c.server.ctx_size for c in cs] == [512, 2048]
    assert cs[0].server_key() != cs[1].server_key()  # needs a reload

    spec = SweepSpec(model_id="m", quant="Q8_0", sweep={"param": "prompt", "values": ["short", "long"]})
    cs = expand_sweep(spec, VARIANTS)
    assert cs[0].server_key() == cs[1].server_key()  # same server, no reload

    spec = SweepSpec(model_id="m", quant="Q8_0", sweep={"param": "cache_type", "values": ["f16", "q8_0"]})
    assert expand_sweep(spec, VARIANTS)[1].server_args()["cache_type_v"] == "q8_0"


@pytest.mark.parametrize(
    "quant,sweep,msg",
    [
        ("F16", None, "no F16 file"),
        ("Q8_0", {"param": "quant", "values": ["Q8_0", "IQ2"]}, "no IQ2 file"),
        ("Q8_0", {"param": "ctx_size", "values": [512, 99999]}, "invalid sweep value"),
        ("Q8_0", {"param": "prompt", "values": ["short", "medium"]}, "invalid sweep value"),
        ("Q8_0", {"param": "threads", "values": [2, 2]}, "distinct"),
    ],
)
def test_expand_errors(quant, sweep, msg):
    with pytest.raises(ValueError, match=msg):
        expand_sweep(SweepSpec(model_id="m", quant=quant, sweep=sweep), VARIANTS)


# ----- broker ------------------------------------------------------------------------


def test_broker_replays_history_then_stops_at_done():
    async def go():
        b = RunBroker()
        b.publish("r", "status", {"state": "running"})
        b.publish("r", "done", {"state": "done"})
        return [e async for e in b.subscribe("r")]

    assert [e for e, _ in asyncio.run(go())] == ["status", "done"]


def test_broker_live_events():
    async def go():
        b = RunBroker()
        got = []

        async def listen():
            async for item in b.subscribe("r"):
                got.append(item[0])

        task = asyncio.create_task(listen())
        await asyncio.sleep(0)
        b.publish("r", "sample", {})
        b.publish("r", "error", {"detail": "x"})
        await asyncio.wait_for(task, 1)
        return got

    assert asyncio.run(go()) == ["sample", "error"]


# ----- run loop ----------------------------------------------------------------------


class MemoryStore:
    def __init__(self):
        self.started, self.configs, self.finished = [], [], []

    async def run_started(self, run_id, total):
        self.started.append((run_id, total))

    async def config_finished(self, run_id, config, samples, summary):
        self.configs.append((run_id, config, samples, summary))

    async def run_finished(self, run_id, state, done, error):
        self.finished.append((run_id, state, done, error))


def run_to_end(spec, worker=None, store=None, run_id="r1"):
    worker, store, broker = worker or FakeWorker(), store or MemoryStore(), RunBroker()

    async def go():
        configs = expand_sweep(spec, VARIANTS)
        runner.start_run(run_id, spec, configs, worker, store, broker)
        return [e async for e in broker.subscribe(run_id) if e is not None]

    events = asyncio.run(go())
    return worker, store, events


def test_run_loop_happy_path():
    spec = SweepSpec(
        model_id="m", quant="Q8_0", repeats=3, warmup=1, sweep={"param": "prompt", "values": ["short", "long"]}
    )
    worker, store, events = run_to_end(spec)
    names = [e for e, _ in events]

    assert names[-1] == "done" and events[-1][1] == {"state": "done"}
    assert names.count("sample") == 2 * (1 + 3)
    assert names.count("config_done") == 2
    assert worker.started == [("m", "m-Q8_0.gguf")]  # prompt sweep: loaded once
    assert worker.stopped == 1
    assert all(g["temperature"] == 0 and g["ignore_eos"] for g in worker.generated)

    warm = [d for e, d in events if e == "sample" and d["warmup"]]
    assert len(warm) == 2  # one per config, not stored
    assert store.started == [("r1", 2)]
    assert store.finished == [("r1", "done", 2, None)]
    _, cfg, samples, summary = store.configs[1]
    assert cfg.prompt == "long" and len(samples) == 3
    assert samples[0]["text_bytes_s"] == 400.0  # 4 bytes/token at 100 tok/s
    assert summary["metrics"]["decode_tok_s"]["median"] == 100.0
    assert summary["load"]["load_time_s"] == 0.5


def test_run_loop_tags_host_and_prices_by_it():
    spec = SweepSpec(model_id="m", quant="Q8_0", repeats=2, warmup=0)
    w = FakeWorker()
    w.host = {**w.host, "instance_type": "m7i-flex.large", "cpu_model": "Intel Xeon Platinum 8488C"}
    _, store, events = run_to_end(spec, worker=w)
    summary = store.configs[0][3]
    assert summary["host"]["instance_type"] == "m7i-flex.large"
    assert summary["cost"]["price_per_hour"] == pricing.price_per_hour("m7i-flex.large")
    # 100 tok/s on the fake worker: 0.09576 $/h / 360,000 tok/h * 1e6
    assert summary["cost"]["usd_per_1m_tokens"] == pytest.approx(0.266, abs=1e-3)
    assert summary["metrics"]["cpu_user_pct"]["median"] == 95.0
    done = next(d for e, d in events if e == "config_done")
    assert done["summary"]["host"]["instance_type"] == "m7i-flex.large"


def test_run_loop_old_worker_without_host():
    w = FakeWorker()
    w.host = None
    _, store, events = run_to_end(SweepSpec(model_id="m", quant="Q8_0", repeats=1, warmup=0), worker=w)
    summary = store.configs[0][3]
    assert events[-1] == ("done", {"state": "done"})
    assert summary["host"] == {} and summary["cost"]["usd_per_1m_tokens"] is None


def test_run_loop_reloads_only_when_server_settings_change():
    spec = SweepSpec(model_id="m", quant="Q8_0", repeats=1, warmup=0, sweep={"param": "threads", "values": [1, 2]})
    worker, _, _ = run_to_end(spec)
    assert [s["threads"] for s in worker.server_settings] == [1, 2]


def test_run_loop_flags_throttled_samples():
    w = FakeWorker()
    w.steal_pct = 20.0
    _, store, _ = run_to_end(SweepSpec(model_id="m", quant="Q8_0", repeats=2, warmup=0), worker=w)
    summary = store.configs[0][3]
    assert summary["flagged"] and summary["flags"]["throttled"] == 2
    assert store.configs[0][2][0]["flags"] == ["throttled"]


def test_run_loop_worker_error():
    w = FakeWorker()
    w.fail_on_generate = "model crashed"
    _, store, events = run_to_end(SweepSpec(model_id="m", quant="Q8_0"), worker=w)
    assert events[-1] == ("error", {"detail": "worker error 502: model crashed"})
    assert store.finished[0][1] == "failed"


def test_runs_queue_and_cancel():
    async def go():
        w, store, b = FakeWorker(), MemoryStore(), RunBroker()
        w.delay_s = 0.05
        spec = SweepSpec(model_id="m", quant="Q8_0", repeats=5, warmup=0)
        configs = expand_sweep(spec, VARIANTS)
        runner.start_run("a", spec, configs, w, store, b)
        await asyncio.sleep(0)
        runner.start_run("b", spec, configs, w, store, b)  # waits for "a"
        first_b = await anext(b.subscribe("b"))
        await asyncio.sleep(0.08)
        assert runner.cancel_run("a")
        b_events = [e async for e in b.subscribe("b") if e is not None]
        a_events = [e async for e in b.subscribe("a") if e is not None]
        return first_b, a_events, b_events, store

    first_b, a_events, b_events, store = asyncio.run(go())
    assert first_b[1]["state"] == "queued"
    assert a_events[-1] == ("done", {"state": "cancelled"})
    assert b_events[-1] == ("done", {"state": "done"})
    assert [f[1] for f in store.finished] == ["cancelled", "done"]
