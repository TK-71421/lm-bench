# LLM Architecture Benchmark Lab — Creative Project Rubric

## Project Description

A web app for benchmarking small language models with different architectures on a CPU-only AWS **t3.micro** (2 vCPU, 1 GiB RAM, free tier). The models are grouped into size tiers (~130M, ~350M, ~0.5B parameters) so that a speed difference reflects architecture rather than size. The architectures covered are multi-head attention (MHA), grouped-query attention (GQA), state-space models (Mamba), and attention hybrids (LFM2.5, Granite-4.0-H).

The **React** frontend and **FastAPI** backend run locally and store data in **MongoDB**. A small Python worker on the EC2 instance manages `llama-server` (llama.cpp) and collects measurements on the instance itself. The local machine reaches the worker only through an SSH tunnel. Users can register models, run controlled benchmark sweeps, compare results by architecture, and compare models side by side in an arena.

The goal is to measure how architecture and inference settings (attention type, quantization, context length, threads, KV-cache type) affect latency, throughput, memory, and imputed cost on constrained hardware.

---

## Rubric (100 points)

### Rubric submitted on time and checked by a TA — 5 pts

### Languages / Frameworks — 30 pts
| Pts | Item |
|---:|---|
| 10 | Learned/used **FastAPI** (Python) backend |
| 10 | Learned/used **React** frontend |
| 10 | Learned/used **MongoDB** database |

### Functionality — 35 pts
| Pts | Item |
|---:|---|
| 5 | **Model registry:** users can create, edit, list, and delete models with architecture metadata (family, parameter count, quantization, file size). Each model also has a tokenizer profile: bytes-per-token on a fixed reference text, computed through llama-server's `/tokenize` endpoint. |
| 5 | **EC2 benchmark worker:** starts and stops `llama-server` for each model and configuration. It measures on the instance: model load time, peak RAM, page faults, and CPU steal time. It is reachable only through an SSH tunnel and validates all inputs with Pydantic. |
| 10 | **Benchmark runner:** users configure runs from the UI, including sweeps that change one setting at a time (quantization, context length, threads, KV-cache type). Each configuration gets a warmup run and N repeats, and the median and 95th percentile are stored. Progress streams live to the browser over SSE or WebSocket. |
| 10 | **Comparison dashboard:** charts group results by architecture and by setting. It shows time to first token (TTFT), prefill speed, raw tok/s, normalized bytes/s, and imputed $ per 1M tokens and per 1M bytes. |
| 5 | **Arena:** one prompt is sent to two instruct models, and their outputs stream side by side with live metrics. With 1 GiB of RAM the two models run one after the other. Users vote on the better answer, and a leaderboard tallies the votes. |

### Best Practices — 5 pts
| Pts | Item |
|---:|---|
| 3 | Code is readable and well formatted (ruff/black for Python, ESLint/Prettier for React) |
| 2 | All pages pass the HTML validator |

### Styling — 5 pts
| Pts | Item |
|---:|---|
| 3 | Responsive, mobile-friendly layout |
| 2 | Styles written in SCSS |

### Creative Portion — 20 pts max (optional pool)

**Scoring:** Creative Portion = min(20, sum of completed items). Every item below is optional, and an item that isn't finished costs nothing. The pool has more points than the cap so the category has slack, but the score never goes above 20.

| Pts | Optional item |
|---:|---|
| 5 | **Constraint-aware results:** runs affected by CPU throttling or swapping (detected from steal time and major page faults) are flagged and can be excluded from charts. |
| 5 | **Findings page:** explains the measured results by architecture: KV-cache growth under MHA vs. GQA, flat memory use for SSMs, the cost of a large vocabulary in the output layer, and the step-rate vs. text-rate trade-off. |
| 5 | **Quality vs. speed:** perplexity on a fixed text (`llama-perplexity`) for each quantization level, plotted against speed. Includes LFM2.5's standard Q4_0 vs. its quantization-aware-distilled (QAD) Q4_0. |
| 5 | **Speculative decoding:** SmolLM2-135M drafts tokens for SmolLM2-360M (same tokenizer). Measure the draft acceptance rate and the speedup, or slowdown, on 2 vCPUs. |
| 5 | **From-scratch attention layers:** minimal softmax attention vs. linear attention / SSM layer in PyTorch, run on free Colab/Kaggle. Time and memory vs. sequence length are plotted and imported into the dashboard. |
| 3 | **Second hardware data point:** run the same `llama-bench` sweep on a free Colab/Kaggle runtime and import the results for an EC2 vs. other-hardware comparison. |
| 3 | **RWKV data point:** convert `fla-hub/rwkv7-0.1B-g1` to GGUF and add it to the ~130M tier as an RNN-style architecture. |
| 2 | **Non-English tokenizer comparison:** bytes-per-token profiles on a non-English reference text, showing how much tokenizer efficiency varies by language. |

Pool total: 33 pts available, 20 pts max counted.

> **Note:** These creative features may change depending on time constraints and on complications that come up during implementation. Because the pool is larger than the 20-point cap, an item can be dropped or swapped without changing the rest of the rubric.

| Category | Points |
|---|---:|
| Rubric | 5 |
| Languages / Frameworks | 30 |
| Functionality | 35 |
| Best Practices | 5 |
| Styling | 5 |
| Creative Portion (capped) | 20 |
| **Total** | **100** |

> **User accounts:** left out on purpose, since this is a single-user local demo. If the TA requires them, 5 pts move from the dashboard to register/login/logout.

---

## Model Lineup

Every model runs as a GGUF file in llama.cpp. All files below are small enough for the 1 GiB instance. F16 is tested only on the ~130M tier.

| Tier | Model | Architecture | GGUF source | Files used (MB) | Chat? |
|---|---|---|---|---|---|
| ~130M | GPT-2 124M | MHA, learned absolute positions (1024-token context limit) | `openai-community/gpt2`, converted with ggml-org's `gguf-my-repo` | F16 / Q8_0 / Q4_K_M | Base |
| ~130M | SmolLM2-135M-Instruct | GQA, RoPE | `bartowski/SmolLM2-135M-Instruct-GGUF` | F16 271 · Q8_0 145 · Q4_K_M 106 | Instruct |
| ~130M | Mamba-130M | SSM (Mamba-1) | `QuantFactory/mamba-130m-hf-GGUF` | Q8_0 142 · Q4_K_M 90 | Base |
| ~350M | SmolLM2-360M-Instruct | GQA, RoPE | `bartowski/SmolLM2-360M-Instruct-GGUF` | Q8_0 386 · Q4_K_M 271 | Instruct |
| ~350M | Mamba-370M | SSM (Mamba-1) | `mradermacher/mamba-370m-hf-GGUF` | Q8_0 403 · Q4_K_M 233 | Base |
| ~350M | LFM2.5-350M | Hybrid: short convolutions + attention | `LiquidAI/LFM2.5-350M-GGUF` | Q8_0 379 · Q4_K_M 229 · Q4_0 219 · QAD-Q4_0 219 | Instruct |
| ~350M | Granite-4.0-H-350M | Hybrid: Mamba-2 + attention | `ibm-granite/granite-4.0-h-350m-GGUF` | Q8_0 366 · Q4_K_M 223 | Instruct |
| ~0.5B | Qwen2.5-0.5B-Instruct | GQA, RoPE, 151k-token vocabulary | `Qwen/Qwen2.5-0.5B-Instruct-GGUF` | Q8_0 676 · Q4_K_M 491 | Instruct |

Base models (GPT-2, Mamba) appear in benchmarks only, using plain text completion. The arena uses instruct models only.

**How repos were chosen:** official publisher first, then known quantizers (ggml-org, bartowski, mradermacher, QuantFactory). The model tree had to show "quantized from" the original model, not a third-party fine-tune. The repo also had to include the needed quantization levels at sizes that fit in RAM.

---

## System Architecture

```mermaid
flowchart LR
  subgraph Local["Local machine"]
    R["React UI"] <--> F["FastAPI backend"]
    F <--> M[("MongoDB")]
  end
  subgraph EC2["EC2 t3.micro (1 GiB)"]
    W["Benchmark worker (Python)"] --> L["llama-server (llama.cpp)"]
  end
  F <-- "SSH tunnel" --> W
```

- Only the worker and `llama-server` run on the t3.micro, so the models get as much of the 1 GiB as possible.
- The instance uses prebuilt llama.cpp release binaries, because compiling on 1 GiB tends to run out of memory.
- A 1–2 GB swap file is there only to prevent crashes. Any run that swaps is flagged.
- Neither the worker nor `llama-server` is exposed to the internet.

---

## Measurement Method

- **Controls:** temperature 0, fixed seed, fixed thread count, and the same prompt set for every model. Each output is a fixed 128 tokens (`n_predict` with `ignore_eos`). Model load time is recorded separately from inference.
- **Repeats:** 1 warmup run, then N ≥ 5 timed runs per configuration. The median and 95th percentile are reported.
- **Prompts:** a short prompt (~64 tokens) and a long prompt (~512 tokens) taken from a fixed public-domain reference text.
- **Validation:** results from the runner are checked against llama.cpp's own `llama-bench` tool.

| Metric | Definition |
|---|---|
| TTFT | Client-side time from sending the request to receiving the first streamed token. SSH tunnel latency is measured and reported separately. |
| Prefill rate | Prompt tokens ÷ prompt-processing time, from llama-server's timing data |
| Decode rate (step rate) | Generated tokens ÷ generation time. One forward pass produces one token, so this compares architectures directly. |
| Text rate | Decode rate × bytes-per-token: what a user actually sees, independent of the tokenizer |
| Peak RAM, page faults, steal % | Collected by the worker from `/proc` on the instance |
| Imputed cost | On-demand hourly price ÷ (rate × 3600) × 10⁶, reported per 1M tokens and per 1M bytes |

**Tokenizer normalization:** each tokenizer splits text into tokens of different sizes, so raw tok/s doesn't mean the same amount of text across models. Each model's tokenizer profile (bytes-per-token on the reference text) turns tok/s into bytes/s. The actual output's bytes-per-token is also recorded for each run, as a cross-check. Because every model receives the same prompt text, prefill time in seconds can be compared directly.

---

## Cost Guardrails ($0 budget)

- An AWS zero-spend budget alert is enabled.
- The t3 is set to **standard** CPU credit mode. The default "unlimited" mode can bill for extra CPU usage.
- The instance is stopped whenever it isn't benchmarking, and EBS storage stays at or under the 30 GB free tier.
- No larger or paid instance types are used. The remaining free-plan credits are kept for emergencies only.

---

## Timeline (due 12/7)

| Week | Dates | Milestone |
|---|---|---|
| 1 | 11/16 – 11/22 | Rubric approved by a TA. EC2 set up (llama.cpp binaries, swap, models). `llama-bench` baseline. Command-line benchmark script. |
| 2 | 11/23 – 11/29 | EC2 worker, FastAPI + MongoDB, model registry, benchmark runner and sweeps, live streaming |
| 3 | 11/30 – 12/6 | React dashboard, arena, SCSS/responsive styling, HTML validation, creative-pool items |

## Demo Plan (in-person grading)

A full sweep on a t3.micro takes too long for a live demo, so the demo uses stored sweep results plus:
1. One live short benchmark run, with progress streaming
2. One live arena match and vote
3. A walkthrough of the dashboard and the findings page
