"""Settings, read from environment variables so tests can point at a separate database."""

import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

MONGO_URL = os.getenv("MONGO_URL", "mongodb://127.0.0.1:27017")
MONGO_DB = os.getenv("MONGO_DB", "llmlab")

# The EC2 worker, reached through:  ssh -N -L 8001:127.0.0.1:8000 <user>@<ec2-host>
# (local port 8001, because this backend itself uses 8000)
WORKER_URL = os.getenv("WORKER_URL", "http://127.0.0.1:8001")

MODELS_JSON = REPO_ROOT / "config" / "models.json"
INSTANCES_JSON = REPO_ROOT / "config" / "instances.json"
REFERENCE_TEXT = REPO_ROOT / "config" / "reference_text.txt"
