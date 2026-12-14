"""The run loop: executes a run's configurations on the EC2 worker as a background task.

    start_run(run_id, spec, configs, worker, store, broker)   # returns immediately

For each configuration: (re)load llama-server only if a server setting changed, do the
warmup run(s), then the timed repeats. Every generation is published as a `sample` event,
every finished configuration as `config_done` and handed to the RunStore for saving.

Runs execute one at a time (a module-level lock): the worker has one model slot and two
vCPUs, and two runs at once would spoil each other's measurements. A run started while
another is going reports state "queued" until the lock frees up.
"""

from __future__ import annotations

import asyncio
import logging

from ..worker_client import WorkerClient, WorkerError, WorkerUnavailable
from . import pricing, prompts
from .events import RunBroker
from .stats import sample_flags, summarize, text_bytes_per_s
from .store import RunStore
from .sweep import RunConfig, SweepSpec

log = logging.getLogger(__name__)

_locks: dict[asyncio.AbstractEventLoop, asyncio.Lock] = {}
_tasks: dict[str, asyncio.Task] = {}


def worker_lock() -> asyncio.Lock:
    """The EC2 worker does one thing at a time: benchmark runs and arena matches both hold this.
    One lock per event loop (the app has one loop; tests start a fresh loop per test)."""
    loop = asyncio.get_running_loop()
    if loop not in _locks:
        _locks.clear()
        _locks[loop] = asyncio.Lock()
    return _locks[loop]


# Fixed generation controls: greedy decoding, so every model does the same amount of work.
GENERATION = {"temperature": 0.0, "seed": 42, "ignore_eos": True}


def start_run(
    run_id: str,
    spec: SweepSpec,
    configs: list[RunConfig],
    worker: WorkerClient,
    store: RunStore,
    broker: RunBroker,
) -> str:
    """Schedule the run in the background and return right away, with its initial state:
    "running", or "queued" if another run has the worker. Insert the run's document first:
    the store's run_started() may be called as soon as this returns."""
    initial = "queued" if worker_lock().locked() else "running"
    broker.publish(run_id, "status", _status(run_id, initial, 0, len(configs)))
    spawn(run_id, _execute(run_id, spec, configs, worker, store, broker))
    return initial


def spawn(task_id: str, coro) -> None:
    """Run `coro` as a tracked background task (cancellable by id, cancelled on shutdown)."""
    task = asyncio.create_task(coro, name=f"bg-{task_id}")
    _tasks[task_id] = task
    task.add_done_callback(lambda _: _tasks.pop(task_id, None))


def is_active(run_id: str) -> bool:
    return run_id in _tasks


def cancel_run(run_id: str) -> bool:
    """Ask a queued or running run to stop. Returns False if it isn't active."""
    task = _tasks.get(run_id)
    if task is None:
        return False
    task.cancel()
    return True


async def shutdown() -> None:
    """Cancel all runs (app shutdown) and wait for them to record their state."""
    tasks = list(_tasks.values())
    for t in tasks:
        t.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)


def _status(run_id: str, state: str, done: int, total: int, current: str | None = None) -> dict:
    return {"run_id": run_id, "state": state, "done": done, "total": total, "current": current}


async def _host(worker: WorkerClient) -> dict:
    """The hardware this run measures, as the worker reports it in GET /system:
    {instance_type, region, cpu_model, arch, vcpus, threads_per_core}.
    An older worker without host tagging gives {}: the run still works, but has no price."""
    info = await worker.system()
    return info.get("host") or {}


async def _generate_once(worker: WorkerClient, prompt: str, n_predict: int) -> dict:
    async for event, data in worker.generate(prompt, n_predict=n_predict, **GENERATION):
        if event == "result":
            return data
        if event == "error":
            raise WorkerError(502, data.get("detail") or str(data))
    raise WorkerError(502, "generation stream ended without a result")


async def _execute(
    run_id: str,
    spec: SweepSpec,
    configs: list[RunConfig],
    worker: WorkerClient,
    store: RunStore,
    broker: RunBroker,
) -> None:
    total, done = len(configs), 0
    state, error = "failed", None
    try:
        async with worker_lock():
            await store.run_started(run_id, total)
            host = await _host(worker)
            price = pricing.price_per_hour(host.get("instance_type"))
            broker.publish(run_id, "status", _status(run_id, "running", 0, total))
            loaded_key, load = None, {}
            for cfg in configs:
                broker.publish(run_id, "status", _status(run_id, "running", done, total, cfg.label))
                if cfg.server_key() != loaded_key:
                    status = await worker.start_server(cfg.model_id, cfg.file, **cfg.server_args())
                    loaded_key = cfg.server_key()
                    load = {
                        "load_time_s": status.get("load_time_s"),
                        "memory_kb": status.get("memory_kb"),
                        "model_info": status.get("model_info"),
                    }
                prompt = prompts.prompts()[cfg.prompt]
                samples = []
                for i in range(spec.warmup + spec.repeats):
                    warmup = i < spec.warmup
                    metrics = await _generate_once(worker, prompt, cfg.n_predict)
                    metrics["text_bytes_s"] = text_bytes_per_s(metrics)
                    metrics["flags"] = sample_flags(metrics)
                    repeat = i if warmup else i - spec.warmup
                    broker.publish(
                        run_id,
                        "sample",
                        {"config_index": cfg.index, "repeat": repeat, "warmup": warmup, "metrics": metrics},
                    )
                    if not warmup:
                        samples.append(metrics)
                summary = summarize(samples, price)
                summary["load"] = load
                summary["host"] = host
                await store.config_finished(run_id, cfg, samples, summary)
                done += 1
                broker.publish(
                    run_id, "config_done", {"config_index": cfg.index, "config": cfg.model_dump(), "summary": summary}
                )
            await worker.stop_server()  # free the RAM for whatever comes next
        state = "done"
    except asyncio.CancelledError:
        state = "cancelled"
    except WorkerUnavailable:
        error = "EC2 worker unreachable. Is the SSH tunnel open?"
    except WorkerError as e:
        error = f"worker error {e.status}: {e.detail}"
    except Exception as e:  # noqa: BLE001 - a background task must record its failure, not die silently
        log.exception("run %s failed", run_id)
        error = f"{type(e).__name__}: {e}"
    finally:
        try:
            await store.run_finished(run_id, state, done, error)
        except Exception:  # noqa: BLE001
            log.exception("run %s: could not save final state", run_id)
        broker.publish(run_id, "status", _status(run_id, state, done, total))
        if error:
            broker.publish(run_id, "error", {"detail": error})
        else:
            broker.publish(run_id, "done", {"state": state})
