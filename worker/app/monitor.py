"""System-wide `vmstat` log during a sweep, for the report's bottleneck section.

The worker already measures each run (CPU %, steal, page faults). vmstat adds a second-by-second
view of the whole machine, including two things the per-run numbers don't show:
  bi      blocks (KiB) read from disk per second: weights being paged back in from EBS
  si, so  swap in / out per second
  r, b    processes running / blocked waiting on I/O

`mpstat` is deliberately not used: its header line prints the hostname, which on EC2 contains
the private IP address, and these logs get copied into the repo.

Timestamps are UTC (vmstat -t with TZ=UTC), so the laptop can line them up with its run times.
"""

from __future__ import annotations

import os
import re
import subprocess
from datetime import UTC, datetime
from pathlib import Path

from . import settings

LABEL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
LOG_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,100}\.log$")  # label + "-<UTC time>.log"
LOG_DIR = settings.LOG_DIR / "vmstat"


class VmstatLogger:
    def __init__(self, log_dir: Path = LOG_DIR):
        self.log_dir = log_dir
        self.proc: subprocess.Popen | None = None
        self.name: str | None = None
        self._file = None

    @property
    def running(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def start(self, label: str) -> str:
        """Start `vmstat -t -n 1` into <label>-<UTC time>.log. Returns the log name."""
        if not LABEL.match(label):
            raise ValueError("label: letters, digits, '.', '_' and '-' only")
        if self.running:
            raise RuntimeError(f"already logging to {self.name}")
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.name = f"{label}-{datetime.now(UTC):%Y%m%dT%H%M%SZ}.log"
        self._file = open(self.log_dir / self.name, "wb")
        self.proc = subprocess.Popen(
            ["vmstat", "-t", "-n", "1"],  # -t timestamp per line, -n header once, every 1 s
            stdout=self._file,
            stderr=subprocess.STDOUT,
            env={**os.environ, "TZ": "UTC"},
        )
        return self.name

    def stop(self) -> str | None:
        """Stop logging. Returns the log name (None if nothing was running)."""
        if self.proc is not None:
            if self.proc.poll() is None:
                self.proc.terminate()
                try:
                    self.proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    self.proc.kill()
            self.proc = None
        if self._file is not None:
            self._file.close()
            self._file = None
        return self.name

    def path(self, name: str) -> Path:
        """Path of a finished or running log, refusing anything outside the log folder."""
        if not LOG_NAME.match(name):
            raise ValueError("not a log name")
        path = (self.log_dir / name).resolve()
        if path.parent != self.log_dir.resolve() or not path.is_file():
            raise FileNotFoundError(name)
        return path
