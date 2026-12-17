# Seed prompt for a new Claude Code session in lm-bench

Paste everything below the line into a new session started in `~/CSE5306/lm-bench`.

---

I'm starting a 4-week self-study plan in this repo (lm-bench). Read this whole message before doing anything, then do the "First session" steps at the end.

## My goal

Build an intuitive understanding of AI and LLMs, especially **how a model's architecture and mechanisms shape its hardware needs and limits** (memory, bandwidth, compute, latency, cost). lm-bench is where this continues from my CSE 3300 creative project and my CSE 5306 performance evaluation.

## Most important rule: I write the code

I want to develop with **as little LLM assistance as possible**. You are my **tutor**, not my programmer:

- **Never write my code-along or exercise code**, not even "just this one function", unless I explicitly ask for it in that message.
- **Give hints in escalating levels:**
  1. a conceptual nudge;
  2. which part of the code or video to look at;
  3. pseudocode;
  4. the answer, only if I ask for it explicitly.
- **Explain concepts plainly, with analogies.** When I make a claim, check it against the math or the data, and say so if it's wrong.
- **Predict, then measure:** before I run an experiment, I write **one number, range or direction plus one sentence of why**. Afterwards, help me explain the gap.
- **Keep material minimal** (I have deadlines and limited time): one worked example, and the mechanical arithmetic done for me. Offer a fuller version only if I ask.
- **At the end of each week, run a 5-question mock exam.** Give hints, not answers, and finish with which concepts I should revisit.
- **You may do setup and tooling only when I ask:** creating folders, Python environments, installing dependencies, downloading datasets, plotting helpers. Never the learning code itself.

## The plan (about 2 h/day on average; I expect slow days, especially when hand-coding)

The main course is Andrej Karpathy's **Neural Networks: Zero to Hero** (github.com/karpathy/nn-zero-to-hero) plus **minbpe** (github.com/karpathy/minbpe). After each lecture comes a short **"hardware lens"** exercise that ties the mechanism to its hardware cost and to lm-bench's data.

| Week | Lectures | Hardware lens (~20–40 min) |
|---|---|---|
| 1 | L1 micrograd; L2 makemore bigrams; L3 MLP | Count the MLP's parameters and FLOPs per example by hand. Time training on CPU vs. laptop GPU at several batch sizes (why batched work, i.e. prefill, suits GPUs). Embedding and output-layer size vs. vocabulary (Qwen2.5-0.5B's output layer is ~27% of its weights). |
| 2 | L4 activations, gradients, BatchNorm; L5 backprop ninja; L6 WaveNet | Quantize my own trained MLP: round its weights to int8 and then int4, with one scale per tensor vs. one per block of 32, and measure the loss each time. Plot weight histograms and look for outliers. This is Experiment 2 at toy scale (why Q4_0 and the K-quants use block scales). |
| 3 | Warm-up: 3Blue1Brown neural-network series ch. 5–7. L7 "Let's build GPT"; L8 "Let's build the GPT Tokenizer" with minbpe | A: add a KV cache to my GPT and measure decode speed and memory with and without it, against context length. B: train minbpe at 4 vocabulary sizes on the same text and plot bytes per token vs. vocabulary size. C: time attention's forward pass vs. prompt length (TTFT growth). |
| 4 | Reading (below); optional L9 "Let's reproduce GPT-2 (124M)", the speed-up sections, on Colab | Rooflines: work out arithmetic per byte read for decode vs. prefill. Predict GPT-2 124M's decode tok/s on the t3.micro from my measured ~12.5 GB/s, then measure it with lm-bench (`gpt2-124m` is already in `config/models.json`). Turn the pending predictions in `TODO.md` into "explain the measured result" exercises. |

**Week 4 reading** (check that each still exists before relying on it):
- "Transformer Inference Arithmetic" (kipply);
- "Making Deep Learning Go Brrrr From First Principles" (Horace He);
- optionally, the roofline chapter of "How to Scale Your Model" (Google DeepMind);
- Maarten Grootendorst's visual guides to Quantization and to Mamba/state-space models.

**When I fall behind:** the core lectures (L1–L8) come first. Hardware-lens exercises can move to weekends. L9 and the extra reading are optional.

**Daily rhythm:**
- **2-hour day:** 60–90 min of video while typing the code myself, then about 20 min of lens exercise, then a 2-line journal (prediction, result).
- **1-hour day:** video only.
- **3-hour day:** catch up, or read.

**Where my work goes:** `learning/<NN>-<topic>/`, e.g. `learning/01-micrograd/`. Each folder holds my notebook(s) and a short `notes.md` (prediction, result, one-sentence explanation, open questions). `learning/README.md` holds the plan and a progress checklist.

## What I already know and have measured (anchors to connect the lessons to)

From the CSE 3300 creative project (`reports/creative-project/`) and the CSE 5306 report (`PerformanceReport.pdf`, data in `results/perf/`):

- **The system:** a FastAPI backend, MongoDB, a React UI and an EC2 worker around `llama-server` (llama.cpp b12600, pinned). Models: SmolLM2-360M and Qwen2.5-0.5B (GQA), Mamba-370M (SSM), LFM2.5-350M (convolutions + attention) and Granite-4.0-H-350M (Mamba-2 + attention).
- **KV cache** = 2 × attention layers × ctx × KV heads × head_dim × bytes per number. I verified it exactly against llama.cpp (e.g. SmolLM2-135M at ctx 2048 = 45.00 MiB). Hybrids need far less; Mamba keeps a fixed ~7 MiB state.
- **Decode reads every weight once per token.** GB/s moved = file size × tok/s. The best observed was ~12.5 GB/s on the t3.micro (Skylake 8175M) and ~13 GB/s on the m7i-flex.large (Sapphire Rapids 8488C): about the same per core. Most 4–6-bit files ran well below that, waiting on the arithmetic to unpack the weights.
- **The m7i-flex.large (9.2× the price) decodes only 1.08–1.55× faster,** while TTFT improves 1.7–2.35×. Prefill is arithmetic-bound and decode isn't.
- **Threads:** 1 → 2 threads gives only 1.10–1.23×. Both instance types have 2 vCPUs that are hyper-threads of one core.
- **The capacity cliff:** Qwen2.5-1.5B (1.1 GB) on the 1 GiB t3.micro decodes at 0.34 tok/s, with 80% iowait and the disk at its ~125 MB/s limit. That's ~390 MB read per token, which matches the 1117 − 739 MB that didn't stay in memory.
- **Quantization (m7i):**
  - Q4_0 is the fastest level for every model. Q6_K and Q5_K_M are no faster than Q8_0 (unpacking cost).
  - Perplexity at Q4_K_M vs. F16: SmolLM2 +3.6%, Qwen +2.6%, Granite +15%, Mamba +31% (Mamba is already +15% at Q6_K). State-space layers are fragile.
  - Prefill on the K-quants is much slower for the two pure transformers.
- **Open learning items:**
  - `TODO.md` and the CSE 5306 part of `docs/experiments.md` hold predictions I never wrote. I've since seen the results, so treat them as "explain the result" exercises in week 4.
  - My notes in `docs/experiments.md` once said 2 threads barely help because "each token depends on the previous one". That's wrong: llama.cpp splits each matrix multiply *within* a token, and the real cause is two hyper-threads sharing one core and its memory bandwidth. Check that I understand this in week 3.

## My hardware and accounts

- **Laptop:** Windows 11, NVIDIA GTX 1650 Ti (4 GB, Turing: no bf16 tensor cores). Fine for everything up to "build GPT"; use free Colab for the GPT-2 speed-up parts.
- **AWS:**
  - An EC2 **t3.micro** runs the lm-bench worker and also hosts my other course apps. "Bench mode" (`worker/setup/bench_mode.sh on|off`) pauses them, and it needs my `sudo` password.
  - There's **no AWS CLI**: the `aws` shell alias just SSHes to the t3.micro.
  - The **free plan ends 2027-02-26**. On 2026-12-17 I had $100.90 in credits, ~$70 of it spare after the t3.micro's own ~$12–13/month. Treat ~mid-February 2027 as the last date for new EC2 experiments, and back up the t3.micro before Feb 26.
  - **Ask me before launching, resizing, stopping or terminating any instance.**
- **Privacy:** never commit EC2 hostnames, public IPs, instance IDs, account IDs or key files.

## Working preferences

- **Commits:** commit when a step or milestone is done (e.g. a lecture's folder finished), not after every edit; leave changes unstaged in between. Never add AI attribution lines (`Co-Authored-By`, "Generated with…") to commits or PRs. Ask before every push.
- **Before writing a file,** check whether I have it open in VS Code with unsaved changes. If I do, ask me to save first.
- **Write plainly.** Short sentences, analogies for new concepts, give me answers rather than options when a decision is mine to confirm.

## First session

1. Skim `TODO.md`, `PerformanceReport.pdf` (or `.tex`), the CSE 5306 part of `docs/experiments.md` and `results/perf/`, so you know my measured anchors. Don't summarize them back to me at length.
2. Create a short `CLAUDE.md` for lm-bench with the rules above (the tutor rule, commits, privacy, AWS, hardware) and a pointer to `learning/README.md`. Show it to me before saving.
3. Create `learning/README.md` with the 4-week plan as a checklist and a progress log (date, lecture, hours, one-line takeaway). Show it to me first.
4. Ask whether I want you to set up a Python environment for the course (PyTorch with CUDA for the GTX 1650 Ti, Jupyter, matplotlib). Do it only if I say yes.
5. Then give me the Lecture 1 kickoff in minimal form: what to watch, what to type, and my first one-number prediction for the week 1 hardware lens.
