"""EC2 benchmark worker: a small FastAPI app that runs next to llama-server.

It listens on 127.0.0.1 only, so the laptop reaches it through an SSH tunnel.
Run locally on the instance:  uvicorn app.main:app --host 127.0.0.1 --port 8000
"""

from __future__ import annotations

import asyncio
import json
import time
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.responses import PlainTextResponse, StreamingResponse

from . import procstats, settings
from .host import host_info
from .llama import LlamaServer
from .monitor import VmstatLogger
from .schemas import GenerateRequest, MonitorStart, ServerConfig, TokenizeRequest

server = LlamaServer()
vmstat = VmstatLogger()
# One operation at a time: two runs at once would compete for 2 vCPUs and spoil both measurements.
busy = asyncio.Lock()


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    await server.stop()  # don't leave llama-server running when the worker exits
    vmstat.stop()


app = FastAPI(title="LLM benchmark worker", lifespan=lifespan)


def _require_idle() -> None:
    if busy.locked():
        raise HTTPException(409, "Worker is busy with another operation")


def _require_model() -> None:
    if not server.running:
        raise HTTPException(409, "No model loaded; POST /server/start first")


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


@app.get("/health")
async def health():
    build_file = settings.LLAMA_DIR / "BUILD_INFO.txt"
    build = build_file.read_text().strip() if build_file.exists() else None
    return {"ok": True, "llama_build": build, "llama_server": server.status()}


@app.get("/system")
async def system():
    info = procstats.system_info()
    # The first call asks the EC2 metadata service (up to ~2 s); later calls hit the cache.
    info["host"] = await asyncio.to_thread(host_info)
    if server.pid:
        info["llama_server_mem_kb"] = procstats.process_memory_kb(server.pid)
    return info


# vmstat logging during a sweep. Not behind the `busy` lock: it has to run *while* benchmarks hold it.
@app.post("/monitor/start")
async def monitor_start(req: MonitorStart):
    try:
        return {"log": vmstat.start(req.label)}
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    except RuntimeError as e:
        raise HTTPException(409, str(e)) from e
    except FileNotFoundError as e:  # vmstat isn't installed (procps-ng provides it)
        raise HTTPException(500, f"vmstat not available: {e}") from e


@app.post("/monitor/stop")
async def monitor_stop():
    return {"log": vmstat.stop()}


@app.get("/monitor/logs/{name}", response_class=PlainTextResponse)
async def monitor_log(name: str):
    try:
        return vmstat.path(name).read_text()
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    except FileNotFoundError as e:
        raise HTTPException(404, f"No log {name}") from e


@app.get("/models")
async def models():
    """GGUF files actually on disk, grouped by model id folder."""
    found = []
    for path in sorted(settings.MODELS_DIR.glob("*/*.gguf")):
        found.append({"model_id": path.parent.name, "file": path.name, "size_mb": round(path.stat().st_size / 1e6, 1)})
    return found


@app.get("/server")
async def server_status():
    return server.status()


@app.post("/server/start")
async def server_start(cfg: ServerConfig):
    _require_idle()
    # Build the path from validated names and make sure it stays inside the models folder.
    path = (settings.MODELS_DIR / cfg.model_id / cfg.file).resolve()
    if settings.MODELS_DIR.resolve() not in path.parents or not path.is_file():
        raise HTTPException(404, f"Model file not found: {cfg.model_id}/{cfg.file}")
    async with busy:
        try:
            status = await server.start(cfg, path)
        except (RuntimeError, TimeoutError) as e:
            raise HTTPException(500, str(e)) from e
    status["memory_kb"] = procstats.process_memory_kb(server.pid)
    return status


@app.post("/server/stop")
async def server_stop():
    _require_idle()
    async with busy:
        await server.stop()
    return server.status()


@app.post("/tokenize")
async def tokenize(req: TokenizeRequest):
    """Tokenizer profile: how many bytes of text each token covers for the loaded model."""
    _require_model()
    async with httpx.AsyncClient() as client:
        r = await client.post(f"{settings.LLAMA_URL}/tokenize", json={"content": req.text}, timeout=60)
    r.raise_for_status()
    n_tokens = len(r.json()["tokens"])
    n_bytes = len(req.text.encode("utf-8"))
    return {
        "tokens": n_tokens,
        "bytes": n_bytes,
        "chars": len(req.text),
        "bytes_per_token": round(n_bytes / n_tokens, 4) if n_tokens else None,
    }


@app.post("/generate")
async def generate(req: GenerateRequest):
    """Run one timed completion and stream it back as Server-Sent Events.

    Events: `token` ({text}) for each piece of output, then one `result` with all
    metrics, or `error`.
    """
    _require_model()
    _require_idle()
    await busy.acquire()

    async def events():
        try:
            pid = server.pid
            peak_reset = procstats.reset_peak_rss(pid)
            prompt = req.prompt
            if req.messages is not None:
                # Format the chat with the model's own template (stored in the GGUF). Done before
                # the clock starts, so it isn't counted in TTFT.
                async with httpx.AsyncClient(timeout=30) as client:
                    tr = await client.post(
                        f"{settings.LLAMA_URL}/apply-template",
                        json={"messages": [m.model_dump() for m in req.messages]},
                    )
                if tr.status_code != 200:
                    yield _sse("error", {"status": tr.status_code, "detail": tr.text[:500]})
                    return
                prompt = tr.json()["prompt"]
            before = procstats.snapshot()
            body = {
                "prompt": prompt,
                "n_predict": req.n_predict,
                "temperature": req.temperature,
                "seed": req.seed,
                "ignore_eos": req.ignore_eos,
                "stream": True,
                # Without this, repeat runs reuse the cached prompt and prefill time drops to ~0.
                "cache_prompt": False,
            }
            pieces: list[str] = []
            timings: dict = {}
            ttft_ms = None
            t0 = time.perf_counter()
            async with httpx.AsyncClient(timeout=None) as client:
                async with client.stream("POST", f"{settings.LLAMA_URL}/completion", json=body) as r:
                    if r.status_code != 200:
                        detail = (await r.aread()).decode(errors="replace")[:500]
                        yield _sse("error", {"status": r.status_code, "detail": detail})
                        return
                    async for line in r.aiter_lines():
                        if not line.startswith("data: "):
                            continue
                        chunk = json.loads(line[6:])
                        piece = chunk.get("content", "")
                        if piece:
                            if ttft_ms is None:
                                ttft_ms = (time.perf_counter() - t0) * 1000
                            pieces.append(piece)
                            yield _sse("token", {"text": piece})
                        if chunk.get("stop"):
                            timings = chunk.get("timings", {})
                            break
            wall_ms = (time.perf_counter() - t0) * 1000
            after = procstats.snapshot()
            mem = procstats.process_memory_kb(pid)

            text = "".join(pieces)
            out_bytes = len(text.encode("utf-8"))
            gen_tokens = timings.get("predicted_n") or 0
            result = {
                "ttft_ms": round(ttft_ms, 2) if ttft_ms is not None else None,
                "wall_ms": round(wall_ms, 2),
                "prompt_tokens": timings.get("prompt_n"),
                "prompt_ms": timings.get("prompt_ms"),
                "prefill_tok_s": timings.get("prompt_per_second"),
                "gen_tokens": gen_tokens,
                "gen_ms": timings.get("predicted_ms"),
                "decode_tok_s": timings.get("predicted_per_second"),
                "output_bytes": out_bytes,
                "output_bytes_per_token": round(out_bytes / gen_tokens, 4) if gen_tokens else None,
                "peak_rss_mb": round(mem.get("VmHWM", 0) / 1024, 1),
                "peak_rss_is_per_run": peak_reset,
                **procstats.delta(before, after),
                "config": server.config.model_dump() if server.config else None,
                "request": req.model_dump(exclude={"prompt", "messages"}),
            }
            yield _sse("result", result)
        except httpx.HTTPError as e:
            yield _sse("error", {"detail": f"llama-server request failed: {e}"})
        finally:
            busy.release()

    return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})
