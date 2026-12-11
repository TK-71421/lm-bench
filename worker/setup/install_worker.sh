#!/usr/bin/env bash
# Installs the FastAPI benchmark worker on the instance and runs it as a systemd service.
# Run after setup_ec2.sh. Safe to re-run (e.g. after copying updated code).
#
#   1. find (or install) Python >= 3.11, which current FastAPI requires
#   2. create a virtual environment and install the pinned requirements
#   3. register a systemd service that starts the worker on boot, bound to 127.0.0.1:8000
set -euo pipefail

WORKER_DIR="$(cd "$(dirname "$0")/.." && pwd)"   # .../bench/worker
VENV="$WORKER_DIR/.venv"
BASE="${BASE:-$HOME/llm}"
PORT="${WORKER_PORT:-8000}"

log() { printf '\n==> %s\n' "$*"; }

py_ok() { "$1" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' 2>/dev/null; }

find_python() {
  for p in python3.13 python3.12 python3.11 python3; do
    if command -v "$p" >/dev/null && py_ok "$p"; then command -v "$p"; return 0; fi
  done
  return 1
}

log "Python >= 3.11"
PY="$(find_python || true)"
if [ -z "$PY" ] && command -v dnf >/dev/null; then
  # Amazon Linux 2023: system python3 is 3.9, but newer versions are packaged alongside it.
  sudo dnf install -y python3.12 || sudo dnf install -y python3.11 || true
  PY="$(find_python || true)"
fi
if [ -z "$PY" ]; then
  # Fallback: uv downloads a standalone Python build into ~/.local without touching the system one.
  echo "No Python >= 3.11 from the OS; installing one with uv."
  command -v uv >/dev/null || curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$PATH"
  uv python install 3.12
  PY="$(uv python find 3.12)"
fi
echo "Using $PY ($("$PY" --version))"

log "Virtual environment"
if command -v apt-get >/dev/null && ! "$PY" -c 'import ensurepip' 2>/dev/null; then
  sudo apt-get install -y "python3-venv" "$(basename "$PY")-venv" 2>/dev/null || sudo apt-get install -y python3-venv
fi
if [ -x "$VENV/bin/python" ] && ! py_ok "$VENV/bin/python"; then rm -rf "$VENV"; fi
[ -x "$VENV/bin/python" ] || "$PY" -m venv "$VENV"
"$VENV/bin/pip" install --quiet --upgrade pip
"$VENV/bin/pip" install --quiet -r "$WORKER_DIR/requirements.txt"
"$VENV/bin/pip" list 2>/dev/null | grep -iE '^(fastapi|uvicorn|httpx|pydantic) '

log "systemd service: llm-worker"
sudo tee /etc/systemd/system/llm-worker.service >/dev/null <<EOF
[Unit]
Description=LLM benchmark worker (FastAPI)
After=network.target

[Service]
User=$USER
WorkingDirectory=$WORKER_DIR
Environment=LLM_BASE=$BASE
ExecStart=$VENV/bin/uvicorn app.main:app --host 127.0.0.1 --port $PORT
Restart=on-failure
RestartSec=3

[Install]
WantedBy=multi-user.target
EOF
sudo systemctl daemon-reload
sudo systemctl enable llm-worker >/dev/null
sudo systemctl restart llm-worker

log "Health check"
for _ in $(seq 1 30); do
  if curl -fsS "http://127.0.0.1:$PORT/health"; then echo; break; fi
  sleep 1
done || true
systemctl --no-pager --lines=5 status llm-worker || true

cat <<EOF

Worker is listening on 127.0.0.1:$PORT (not reachable from the internet).
From your laptop, open the tunnel:
  ssh -i <key.pem> -N -L $PORT:127.0.0.1:$PORT <user>@<ec2-host>
then browse http://localhost:$PORT/docs

Logs:    journalctl -u llm-worker -f
         tail -f $BASE/logs/llama-server.log
Restart: sudo systemctl restart llm-worker
EOF
