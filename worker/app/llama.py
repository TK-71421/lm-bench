"""Starts, stops, and watches the single llama-server process.

Only one model is loaded at a time: with 1 GiB of RAM there's no room for two.
"""

from __future__ import annotations

import asyncio
import re
import subprocess
import time
from pathlib import Path

import httpx

from . import settings
from .schemas import ServerConfig

LOG_FILE = settings.LOG_DIR / "llama-server.log"


def _log_tail(lines: int = 15) -> str:
    try:
        return "\n".join(LOG_FILE.read_text(errors="replace").splitlines()[-lines:])
    except FileNotFoundError:
        return ""


_INFO_KEYS = (
    "arch",
    "n_embd",
    "n_layer",
    "n_head",
    "n_head_kv",
    "n_embd_head_k",
    "n_vocab",
    "n_ctx_train",
    "model params",
    "file type",
    "ssm_d_inner",
    "ssm_d_state",
)
_INFO_RE = re.compile(r"print_info: (" + "|".join(_INFO_KEYS) + r")\s+= (.+)$")
_MEM_RE = re.compile(r"(llama_kv_cache|llama_memory_recurrent): size =\s+([\d.]+) MiB \(\s*(\d+) cells,\s+(\d+) layers")
_COMPUTE_RE = re.compile(r"CPU compute buffer size =\s+([\d.]+) MiB")


def model_info() -> dict:
    """Architecture numbers and memory split that llama-server prints while loading (needs -lv 4).

    kv_cache_mib grows with ctx_size for attention layers; recurrent_state_mib is the fixed-size
    state of SSM / convolution layers.
    """
    info: dict = {}
    try:
        lines = LOG_FILE.read_text(errors="replace").splitlines()
    except FileNotFoundError:
        return info
    for line in lines:
        if m := _INFO_RE.search(line):
            info.setdefault(m.group(1).replace(" ", "_"), m.group(2).strip())
        elif m := _MEM_RE.search(line):
            key = "kv_cache" if m.group(1) == "llama_kv_cache" else "recurrent_state"
            info[f"{key}_mib"] = float(m.group(2))
            info[f"{key}_layers"] = int(m.group(4))
        elif m := _COMPUTE_RE.search(line):
            info["compute_buffer_mib"] = float(m.group(1))
    return info


class LlamaServer:
    def __init__(self) -> None:
        self.proc: subprocess.Popen | None = None
        self.config: ServerConfig | None = None
        self.load_time_s: float | None = None
        self.model_info: dict = {}
        self._log = None

    @property
    def running(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    @property
    def pid(self) -> int | None:
        return self.proc.pid if self.running else None

    def status(self) -> dict:
        return {
            "running": self.running,
            "pid": self.pid,
            "config": self.config.model_dump() if self.running and self.config else None,
            "load_time_s": self.load_time_s if self.running else None,
            "model_info": self.model_info if self.running else None,
        }

    def _command(self, cfg: ServerConfig, model_path: Path) -> list[str]:
        flags = {
            "--model": str(model_path),
            "--host": settings.LLAMA_HOST,
            "--port": str(settings.LLAMA_PORT),
            "--ctx-size": str(cfg.ctx_size),
            "--threads": str(cfg.threads),
            "--parallel": "1",  # one request slot, so all of the context goes to one run
            "--cache-type-k": cfg.cache_type_k,
            "--cache-type-v": cfg.cache_type_v,
            "--flash-attn": cfg.flash_attn,
            # Measurement controls (llama.cpp defaults that would skew results on a 1 GiB box):
            "--fit": "off",  # don't let llama.cpp silently change settings to fit in memory
            "--cache-ram": "0",  # no server-side prompt cache (default up to 8 GiB of RAM)
            "-lv": "4",  # log architecture + memory breakdown, parsed by model_info()
        }
        cmd = [str(settings.LLAMA_DIR / "llama-server")]
        for flag, value in flags.items():
            cmd += [flag, value]
        if cfg.no_mmap:
            cmd.append("--no-mmap")
        return cmd

    async def start(self, cfg: ServerConfig, model_path: Path) -> dict:
        await self.stop()
        settings.LOG_DIR.mkdir(parents=True, exist_ok=True)
        self._log = open(LOG_FILE, "wb")  # fresh log per model load
        t0 = time.perf_counter()
        self.proc = subprocess.Popen(self._command(cfg, model_path), stdout=self._log, stderr=subprocess.STDOUT)
        self.config = cfg

        # llama-server answers /health with 503 while loading and 200 once ready.
        async with httpx.AsyncClient() as client:
            while True:
                if self.proc.poll() is not None:
                    code = self.proc.returncode
                    await self.stop()
                    raise RuntimeError(f"llama-server exited with code {code}:\n{_log_tail()}")
                try:
                    r = await client.get(f"{settings.LLAMA_URL}/health", timeout=2)
                    if r.status_code == 200:
                        break
                except httpx.TransportError:
                    pass  # not listening yet
                if time.perf_counter() - t0 > settings.LOAD_TIMEOUT_S:
                    await self.stop()
                    raise TimeoutError(f"model did not load within {settings.LOAD_TIMEOUT_S:.0f}s")
                await asyncio.sleep(0.1)

        self.load_time_s = round(time.perf_counter() - t0, 3)
        self.model_info = model_info()
        return self.status()

    async def stop(self) -> None:
        if self.proc is not None:
            if self.proc.poll() is None:
                self.proc.terminate()
                try:
                    await asyncio.to_thread(self.proc.wait, 10)
                except subprocess.TimeoutExpired:
                    self.proc.kill()
                    await asyncio.to_thread(self.proc.wait)
            self.proc = None
        if self._log is not None:
            self._log.close()
            self._log = None
        self.config = None
        self.load_time_s = None
        self.model_info = {}
