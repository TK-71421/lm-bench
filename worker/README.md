# EC2 Benchmark Worker

Everything in this folder runs on the t3.micro: one-time setup scripts in `setup/`, and the worker service in `app/`. The worker is a small FastAPI app that loads models into `llama-server`, runs timed generations, and reports measurements only the instance can see (peak RAM, CPU steal, page faults, swap).

| Endpoint | Purpose |
|---|---|
| `GET /health`, `GET /system` | Status, llama.cpp build, memory and swap |
| `GET /models` | GGUF files on disk |
| `POST /server/start`, `POST /server/stop` | Load or unload a model with chosen settings (context, threads, KV-cache type) |
| `POST /tokenize` | Bytes-per-token profile for the loaded model |
| `POST /generate` | One timed run, streamed as Server-Sent Events, ending with a `result` event containing all metrics |

## 1. AWS console (do this once, before benchmarking)

- [ ] **Credit mode → standard:** EC2 → Instances → select instance → Actions → Instance settings → Change credit specification. Uncheck *Unlimited*. In "unlimited" mode, sustained CPU use is billed.
- [ ] **Zero-spend budget:** Billing → Budgets → Create budget → *Zero spend budget* template.
- [ ] **Security group:** inbound SSH (22) from *My IP* only, with no other inbound rules. The worker and `llama-server` are reached only through an SSH tunnel.
- [ ] **EBS volume:** the models need about 5 GB. If `df -h /` shows less than ~7 GB free, grow the volume (up to 30 GB stays in the free tier).
- [ ] **CPU credits:** CloudWatch → EC2 metrics → `CPUCreditBalance`. A t3.micro earns 12 credits/hour and holds at most 288. Running 2 vCPUs flat out uses about 2 credits/minute, which is roughly **2.4 hours of full-speed benchmarking per full balance**. Plan your runs around that.

## 2. Copy the scripts to the instance

From the repo root on your laptop (user is `ec2-user` on Amazon Linux, `ubuntu` on Ubuntu):

```bash
ssh -i <key.pem> <user>@<ec2-host> 'mkdir -p ~/bench'
scp -i <key.pem> -r worker config <user>@<ec2-host>:~/bench/
```

## 3. Run setup on the instance

```bash
cd ~/bench/worker/setup
bash setup_ec2.sh                      # OS info, 2 GB swap, pinned llama.cpp build
python3 download_models.py --dry-run   # list of files + disk check
python3 download_models.py             # ~4.9 GB; re-run to resume if interrupted
bash baseline_bench.sh                 # llama-bench on every model -> ~/llm/results/
bash install_worker.sh                 # Python 3.11+, venv, systemd service on 127.0.0.1:8000
```

To reach the worker from the laptop, open an SSH tunnel and leave it running:

```bash
ssh -i <key.pem> -N -L 8001:127.0.0.1:8000 <user>@<ec2-host>
# then open http://localhost:8001/docs
```

Local port 8001 is used because the laptop backend runs on 8000; the backend expects the worker at `http://127.0.0.1:8001` (override with `WORKER_URL`).

After copying updated worker code to the instance, restart it: `sudo systemctl restart llm-worker`.

The instance's public IP changes every time it is stopped and started, so get the current one from the EC2 console.

Try a short first run before the full baseline, to check that everything works:

```bash
MODEL_GLOB='*135M*Q4_K_M*' REPS=2 bash baseline_bench.sh
```

## 4. Bring the results back

```bash
mkdir -p results
scp -i <key.pem> '<user>@<ec2-host>:~/llm/results/*' results/
```

## Layout on the instance

```
~/llm/
  llama.cpp -> llama.cpp-b12600/   pinned build (llama-server, llama-bench, ...)
  models/<model id>/<file>.gguf    from config/models.json
  results/                         llama-bench JSONL + per-run meta (steal %, faults, swap)
```

## Still manual

- **GPT-2 124M:** convert `openai-community/gpt2` with the `ggml-org/gguf-my-repo` Hugging Face Space (Q8_0 and Q4_K_M), then fill in `repo` and `files` for `gpt2-124m` in `config/models.json`.
