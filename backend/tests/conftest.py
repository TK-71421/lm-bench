"""Test setup: a separate database (llmlab_test, wiped before each test) and a fake EC2
worker, so tests run without the SSH tunnel. MongoDB must be running (docker compose up -d)."""

import os

os.environ["MONGO_DB"] = "llmlab_test"  # must be set before the app is imported

import pytest
from fastapi.testclient import TestClient
from pymongo import MongoClient

from app import config
from app.main import app
from app.worker_client import get_worker


class FakeWorker:
    """Stands in for WorkerClient. Records what was asked of it.

    generate() and chat() stream two tokens ("Hello", " world") and a result at 100 tok/s.
    `steal_pct` fakes a throttled instance, `fail_on_generate` a worker error, and `delay_s`
    makes each generation take a while (to test queueing and cancelling)."""

    def __init__(self):
        self.started: list[tuple[str, str]] = []
        self.server_settings: list[dict] = []
        self.tokenized: list[str] = []
        self.generated: list[dict] = []
        self.chatted: list[list[dict]] = []
        self.stopped = 0
        self.steal_pct = 0.0
        self.delay_s = 0.0
        self.fail_on_generate: str | None = None
        # What GET /system reports under "host". Set to None to fake an old worker without host tagging.
        self.host: dict | None = {
            "instance_type": "t3.micro",
            "region": "us-east-2",
            "cpu_model": "Intel(R) Xeon(R) Platinum 8259CL CPU @ 2.50GHz",
            "arch": "x86_64",
            "vcpus": 2,
            "threads_per_core": 2,
        }

    async def system(self):
        info = {"cpus": 2, "mem_total_mb": 916}
        if self.host is not None:
            info["host"] = self.host
        return info

    async def start_server(self, model_id, file, **settings):
        self.started.append((model_id, file))
        self.server_settings.append(settings)
        return {"running": True, "load_time_s": 0.5, "memory_kb": {"VmRSS": 100_000}, "model_info": {"n_layer": "30"}}

    async def stop_server(self):
        self.stopped += 1
        return {"running": False}

    def chat(self, messages, **params):
        self.chatted.append(messages)
        return self.generate(messages[-1]["content"], **params)

    async def generate(self, prompt, **params):
        import asyncio

        self.generated.append({"prompt": prompt, **params})
        if self.delay_s:
            await asyncio.sleep(self.delay_s)
        if self.fail_on_generate:
            yield "error", {"detail": self.fail_on_generate}
            return
        yield "token", {"text": "Hello"}
        yield "token", {"text": " world"}
        n = params.get("n_predict", 128)
        yield (
            "result",
            {
                "ttft_ms": 50.0,
                "wall_ms": 50.0 + n * 10,
                "prompt_tokens": 60,
                "prompt_ms": 300.0,
                "prefill_tok_s": 200.0,
                "gen_tokens": n,
                "gen_ms": n * 10.0,
                "decode_tok_s": 100.0,
                "output_bytes": n * 4,
                "output_bytes_per_token": 4.0,
                "peak_rss_mb": 170.0,
                "peak_rss_is_per_run": True,
                "steal_pct": self.steal_pct,
                "cpu_user_pct": 95.0 - self.steal_pct,
                "cpu_system_pct": 3.0,
                "cpu_iowait_pct": 0.0,
                "cpu_idle_pct": 2.0,
                "major_faults": 0,
                "swap_used_mb": 40.0,
                "swap_delta_mb": 0.0,
            },
        )

    async def tokenize(self, text):
        self.tokenized.append(text)
        n_bytes = len(text.encode("utf-8"))
        # pretend every token is exactly 4 bytes
        return {"tokens": n_bytes // 4, "bytes": n_bytes, "chars": len(text), "bytes_per_token": 4.0}

    async def files(self):
        return []


@pytest.fixture
def fake_worker():
    return FakeWorker()


@pytest.fixture(scope="session")
def mongo():
    client = MongoClient(config.MONGO_URL, serverSelectionTimeoutMS=2000)
    try:
        client.admin.command("ping")
    except Exception:  # noqa: BLE001
        pytest.exit("MongoDB isn't reachable. Start Docker Desktop, then: docker compose up -d", returncode=2)
    return client


@pytest.fixture
def client(mongo, fake_worker):
    mongo.drop_database(config.MONGO_DB)
    app.dependency_overrides[get_worker] = lambda: fake_worker
    with TestClient(app) as c:  # `with` runs the lifespan (connects to MongoDB)
        yield c
    app.dependency_overrides.clear()
