"""Client for the EC2 benchmark worker (worker/app/main.py), reached through the SSH tunnel.

Every method raises WorkerUnavailable if the tunnel is down, or WorkerError if the worker
answered with an error. main.py turns those into 503 / 502 responses.
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator

import httpx

from . import config


class WorkerUnavailable(Exception):
    """The worker can't be reached (tunnel not open, or instance stopped)."""


class WorkerError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(f"worker returned {status}: {detail}")
        self.status = status
        self.detail = detail


class WorkerClient:
    def __init__(self, base_url: str = config.WORKER_URL):
        # Loading a model can take several seconds, so allow long reads.
        self._http = httpx.AsyncClient(base_url=base_url, timeout=httpx.Timeout(10, read=300))

    async def close(self) -> None:
        await self._http.aclose()

    async def _request(self, method: str, path: str, **kwargs) -> dict | list:
        try:
            r = await self._http.request(method, path, **kwargs)
        except httpx.TransportError as e:
            raise WorkerUnavailable(f"{config.WORKER_URL}: {e!r}") from e
        if r.status_code >= 400:
            raise WorkerError(r.status_code, r.text[:500])
        return r.json()

    async def health(self) -> dict:
        return await self._request("GET", "/health")

    async def system(self) -> dict:
        return await self._request("GET", "/system")

    async def files(self) -> list[dict]:
        """GGUF files on the instance: [{model_id, file, size_mb}, ...]"""
        return await self._request("GET", "/models")

    async def start_server(self, model_id: str, file: str, **settings) -> dict:
        """Load a model. settings: ctx_size, threads, cache_type_k, cache_type_v, flash_attn, no_mmap."""
        return await self._request("POST", "/server/start", json={"model_id": model_id, "file": file, **settings})

    async def stop_server(self) -> dict:
        return await self._request("POST", "/server/stop")

    async def server_status(self) -> dict:
        return await self._request("GET", "/server")

    async def tokenize(self, text: str) -> dict:
        """Returns {tokens, bytes, chars, bytes_per_token} for the loaded model."""
        return await self._request("POST", "/tokenize", json={"text": text})

    def generate(self, prompt: str, **params) -> AsyncIterator[tuple[str, dict]]:
        """Stream one timed run on a raw text prompt. Yields (event, data) pairs:
        ("token", {text}) ..., then ("result", {...metrics}) or ("error", {...})."""
        return self._stream({"prompt": prompt, **params})

    def chat(self, messages: list[dict], **params) -> AsyncIterator[tuple[str, dict]]:
        """Like generate, but `messages` ([{role, content}]) are formatted with the model's own
        chat template on the worker. For instruct models (the arena)."""
        return self._stream({"messages": messages, **params})

    async def _stream(self, body: dict) -> AsyncIterator[tuple[str, dict]]:
        try:
            async with self._http.stream("POST", "/generate", json=body, timeout=httpx.Timeout(10, read=None)) as r:
                if r.status_code >= 400:
                    raise WorkerError(r.status_code, (await r.aread()).decode(errors="replace")[:500])
                # Server-Sent Events: "event: <name>" line, "data: <json>" line, blank line.
                event = None
                async for line in r.aiter_lines():
                    if line.startswith("event: "):
                        event = line[len("event: ") :]
                    elif line.startswith("data: ") and event:
                        yield event, json.loads(line[len("data: ") :])
                        event = None
        except httpx.TransportError as e:
            raise WorkerUnavailable(f"{config.WORKER_URL}: {e!r}") from e


_worker: WorkerClient | None = None


def init() -> None:
    global _worker
    _worker = WorkerClient()


async def close() -> None:
    if _worker is not None:
        await _worker.close()


def get_worker() -> WorkerClient:
    """FastAPI dependency. Tests replace it with a fake via app.dependency_overrides."""
    assert _worker is not None, "worker_client.init() was not called"
    return _worker
