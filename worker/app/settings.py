"""Paths and ports. Override with environment variables (set in the systemd unit)."""

import os
from pathlib import Path

BASE = Path(os.environ.get("LLM_BASE", Path.home() / "llm"))
MODELS_DIR = BASE / "models"
LLAMA_DIR = BASE / "llama.cpp"
LOG_DIR = BASE / "logs"

# llama-server listens on loopback only. The worker is the only thing that talks to it.
LLAMA_HOST = "127.0.0.1"
LLAMA_PORT = int(os.environ.get("LLAMA_PORT", "8081"))
LLAMA_URL = f"http://{LLAMA_HOST}:{LLAMA_PORT}"

# Loading a 0.5B model from a cold EBS volume can take a while on a t3.micro.
LOAD_TIMEOUT_S = float(os.environ.get("LOAD_TIMEOUT_S", "180"))
