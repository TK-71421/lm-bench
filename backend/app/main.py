"""Backend API (runs on the laptop).

cd backend
.venv/Scripts/uvicorn app.main:app --reload      # http://localhost:8000/docs
"""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from . import db, worker_client
from .bench import runner
from .routers import arena, models, reference, results, runs
from .worker_client import WorkerError, WorkerUnavailable


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Code before `yield` runs once at startup, code after it once at shutdown.
    await db.connect()
    worker_client.init()
    yield
    await runner.shutdown()  # cancel runs in progress; they record state "cancelled"
    await worker_client.close()
    await db.close()


app = FastAPI(title="LLM Architecture Benchmark Lab", lifespan=lifespan)
app.include_router(models.router, prefix="/api")
app.include_router(runs.router, prefix="/api")
app.include_router(results.router, prefix="/api")
app.include_router(arena.router, prefix="/api")
app.include_router(reference.router, prefix="/api")


# Exception handlers turn worker failures into clear HTTP errors, wherever they happen.
@app.exception_handler(WorkerUnavailable)
async def worker_unavailable(request: Request, exc: WorkerUnavailable):
    return JSONResponse(
        status_code=503,
        content={"detail": "EC2 worker unreachable. Is the SSH tunnel open? (ssh -N -L 8001:127.0.0.1:8000 ...)"},
    )


@app.exception_handler(WorkerError)
async def worker_error(request: Request, exc: WorkerError):
    return JSONResponse(status_code=502, content={"detail": f"EC2 worker error {exc.status}: {exc.detail}"})


@app.get("/api/health")
async def health():
    """Backend status, plus whether MongoDB and the EC2 worker are reachable."""
    out = {"backend": "ok"}
    try:
        await db.get_db().command("ping")
        out["mongo"] = "ok"
    except Exception as e:  # noqa: BLE001 - health check reports any failure
        out["mongo"] = f"error: {e}"
    try:
        worker = worker_client.get_worker()
        out["worker"] = await worker.health()
        # Which machine the tunnel reaches: {instance_type, cpu_model, ...}, or None for an old worker.
        out["host"] = (await worker.system()).get("host")
    except (WorkerUnavailable, WorkerError) as e:
        out["worker"] = f"unreachable: {e}"
    return out
