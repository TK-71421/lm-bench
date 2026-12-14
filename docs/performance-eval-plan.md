# CSE 5306 Performance Evaluation: plan

Builds on the LLM Architecture Benchmark Lab (the CSE 3300 creative project). The topic is already approved, so this plan maps the approved idea onto the assignment's grading items.

The approved topic is the two experiments in [`cse5306 performance eval.txt`](../cse5306%20performance%20eval.txt):

1. the same models on different hardware;
2. quantization compared across models.

## Agreed scope (2026-12-12)

**Due Mon 2026-12-14, 11:59 PM.** The full plan below was trimmed to fit. Where a section below lists more than this, this section wins.

| | In | Stretch (only if time allows) | Cut |
|---|---|---|---|
| **Hosts** | t3.micro, m7i-flex.large | t3.small (if its CPU credits allow), t4g.small (ARM: untested build) | c7i-flex.large (same CPU as m7i), laptop GPU and Colab (not comparable: `llama-bench` only, and the worker needs Linux) |
| **Models** | SmolLM2-360M, LFM2.5-350M, Granite-4.0-H-350M, Mamba-370M, Qwen2.5-0.5B | Qwen2.5-1.5B-Instruct Q4_K_M (~1.1 GB, verify): the capacity cliff | – |
| **Exp 1 settings** | Q4_K_M, 2 prompt lengths; threads 1 vs. 2 on every host | – | – |
| **Exp 2** | 7 levels (F16 … Q3_K_M), all on the m7i, quantized from F16 | Q2_K | Energy per token (laptop-only) |
| **Code** | Steps 1 (minus UI), 2, 3, 4, 5, 6, 7, 8 | – | Dashboard host filter (graphs come from CSV) |

Notes on the choices:

- **Exp 1 data types:** decode tok/s (throughput) and TTFT p95 (latency), the `ab`-style pair. $ per 1M tokens is computed *from* tok/s and the price, so a grader could count it as the same data. It becomes a 5th graph, not one of the two required types.
- **LFM2.5** stays in Exp 1 and in Exp 2's speed graph: it was the fastest decoder in the creative project. Only Exp 2's perplexity graph (Fig 4) leaves it out, because its perplexity values are implausible.
- **The 1.5B model** is the cleanest evidence for the RAM-capacity bottleneck and for the "largest model that fits" recommendation. On the t3.micro, paging or failing to load *is* the result. It is also what makes t3.small worth running: a model that pages on 1 GiB but fits in 2 GiB.
- **Threads 1 vs. 2** tests the creative project's hyper-thread explanation (1.1–1.25× on a t3.micro) on the newer CPU.
- **Files:** Exp 1 uses the same published Q4_K_M files on every host; Exp 2 uses files quantized from F16 on the m7i. Each experiment is consistent within itself, and no files are copied between instances.
- **One m7i launch** covers quantizing, perplexity, the Exp 2 sweep and Exp 1's m7i sweep: about 3–4 h, roughly $0.40 of free-plan credits.

**Schedule:** Sat 12/12 local code and predictions. Sun 12/13 EC2 runs (t3.micro, then m7i, then the stretch goals), CSV export, draft graphs. Mon 12/14 report and submission.

## How the topic fits the assignment

The assignment suggests lower-level server experiments (Apache, MySQL, MongoDB on different instance types). Our server is `llama-server`: an HTTP server whose "requests" are text generations. Present it that way in the report:

- **Server under test:** `llama-server` (llama.cpp b12600), driven by our worker on the same instance.
- **Load:** a fixed prompt set, 1 warmup and 5 timed requests per configuration. This is the `ab` equivalent: our runner plays the role of the load generator.
- **Linux tools from the reading** (`vmstat`, `mpstat`, `free`, `/proc`) back up the bottleneck discussion. Our worker already reads `/proc` for CPU steal, page faults, swap and peak RAM.

## Grading checklist

| Item | Pts | How we meet it |
|---|---:|---|
| Exp 1 setup explained | 5 | Instance table (type, vCPU, RAM, CPU model, arch, $/h), models and files, llama.cpp build, prompts, reps, thread count |
| Exp 1 multiple data points | 5 | 2–3 instance types × 5 models × 2 prompt lengths, plus threads 1 vs. 2 per host |
| Exp 1 two data types | 6 | Decode speed (tok/s, throughput) and TTFT p95 (latency). Cost and peak RAM as extras |
| Exp 1 two graphs | 4 | Fig 1: decode tok/s by instance, grouped by model. Fig 2: TTFT p95 (long prompt) by instance. Fig 5 (extra): $ per 1M tokens by instance |
| Exp 2 setup explained | 5 | Quantization levels, how each file was made (same build, from F16), instance used, perplexity method |
| Exp 2 multiple data points | 5 | 4–5 models × 7 quantization levels |
| Exp 2 two data types | 6 | Decode speed (tok/s) and output quality (perplexity). Peak RAM / file size as extras |
| Exp 2 two graphs | 4 | Fig 3: tok/s vs. bits per weight, one line per model. Fig 4: perplexity vs. bits per weight |
| Detailed discussion | 10 | Per-figure explanation that ties results to mechanisms (memory-bound decode, compute-bound prefill, unpacking cost) |
| Bottlenecks | 5 | See [Bottlenecks to look for](#bottlenecks-to-look-for) |
| Recommendation | 5 | Instance + quantization per use case, and the "is ~10× the price worth it" answer from Fig 5 |

The assignment asks for graphs, not tables, and four in total. Tables are fine for the setup.

## Experiment 1: the same models on different hardware

**Question:** how do decode speed, latency and cost per token change across instance types? Is an instance that costs about 9× more worth it?

**Hardware (verify each in the console first). Agreed: t3.micro and m7i-flex.large; t3.small and t4g.small are stretch goals, c7i-flex.large and the laptop are cut (see [Agreed scope](#agreed-scope-2026-12-12)):**

| Host | vCPU / RAM | Arch | On-demand $/h (us-east-1, verify) | Why include it |
|---|---|---|---:|---|
| t3.micro | 2 / 1 GiB | x86 | 0.0104 | Baseline we already have |
| t3.small | 2 / 2 GiB | x86 | 0.0208 | Same CPU, 2× RAM: isolates the memory-capacity effect |
| t4g.small | 2 / 2 GiB | ARM (Graviton2) | 0.0168 | Same size, different CPU architecture |
| c7i-flex.large | 2 / 4 GiB | x86 (newer Intel) | ~0.085 | Newer CPU, ~8× the price |
| m7i-flex.large | 2 / 8 GiB | x86 (newer Intel) | ~0.096 | ~9× the price: answers the "10×" question |
| Laptop GTX 1650 Ti | GPU | CUDA | n/a | Data already collected; CPU vs. GPU contrast |

- **Cost and free-plan check.** On AWS's newer free plan, the console's *Free tier eligible* filter has listed t3/t4g micro and small and the c7i-flex/m7i-flex large types, with usage paid from plan credits. Confirm that for this account before launching anything. Keep the zero-spend budget alert on.
- **Burstable CPUs.** These types run on CPU credits or a baseline CPU share. Record CPU steal on every sample, as now, and start each session with a full credit balance. Note in the report which types throttle.
- **Time on each paid type:** about 1–1.5 h (setup + downloads + sweep). Terminate each instance and delete its volume afterwards.

**Models (Q4_K_M, 2 threads, ctx 2048):** SmolLM2-360M (GQA), LFM2.5-350M (hybrid), Granite-4.0-H-350M (hybrid), Mamba-370M (SSM), Qwen2.5-0.5B (GQA). Stretch: Qwen2.5-1.5B-Instruct Q4_K_M, which does *not* fit on t3.micro, to show the capacity cliff.

**Thread scaling:** on every host, also run threads 1 vs. 2 (Q4_K_M, short prompt). Last time 1→2 threads gave only 1.1–1.25× on a t3.micro, because its 2 vCPUs are hyper-threads of one core. The worker now records `threads_per_core`, so the report can show whether the newer CPU behaves the same.

**Measured per configuration:** decode tok/s, prefill tok/s, TTFT median/p95, peak RAM, steal %, page faults, CPU user/system/iowait/idle %. The cost is computed from that instance's $/h.

**Expected (write predictions first, as in the creative project):** decode is memory-bandwidth-bound, so newer CPUs with faster memory should help decode more than vCPU count does. t3.small vs. t3.micro should differ only where t3.micro was paging (Qwen at long context). The cheapest $/1M tokens is likely still a small instance, even if the large ones are faster.

## Experiment 2: quantization across models

**Question:** how do speed, memory and output quality trade off as the weights shrink, and does the answer depend on the architecture?

- **Quantization levels:** F16, Q8_0, Q6_K, Q5_K_M, Q4_K_M, Q4_0, Q3_K_M (optional Q2_K).
- **Make every file ourselves** from each model's F16 with the same llama.cpp build (`llama-quantize`). Published files come from different quantizers and builds, some with importance matrices. That confound, and the broken Mamba Q8_0 file, are good reasons to control it. For a model whose repo has no F16 GGUF, convert it from the original weights with `convert_hf_to_gguf.py`.
- **Instance:** one instance with enough RAM for every F16 file (m7i-flex.large or c7i-flex.large). Perplexity is hardware-independent, so it can run on whichever is cheapest. Our existing `perplexity.sh` already does this.
- **Models:** the same 5 as Experiment 1, so the reports connect. LFM2.5 is in the speed graph (Fig 3) but not the perplexity graph (Fig 4).
- **Measured:** decode and prefill tok/s, file size, peak RAM, perplexity on the fixed reference text.
- **Cut: optional third data type,** energy per token on the laptop GPU. Sample `nvidia-smi --query-gpu=power.draw` during `llama-bench` and report joules per token. EC2 exposes no power counters, so this is laptop-only.

**Expected:** perplexity is flat from F16 to about Q5, then rises faster below Q4. Speed rises as bits drop, until unpacking arithmetic dominates. The creative project already saw Q8_0 beat Q4_K_M on small transformers. LFM2.5's perplexity was implausible last time, so test it early and drop it from Fig 4 if it still is.

## What to build on top of the current code

In order. Each step should keep the existing tests passing.

1. **Host tagging. Done 2026-12-12**, except the dashboard filter (cut).
   - `GET /system` on the worker adds instance type (from the instance metadata service), CPU model (from `/proc/cpuinfo`) and architecture.
   - The runner stores a `host` object on every run and results document.
   - ~~The dashboard gets a host filter.~~ `/api/results/summary?instance_type=` does this for the export.
2. **Price per host. Done 2026-12-12.**
   - Replace the `INSTANCE_PRICE_PER_HOUR` constant in `backend/app/bench/stats.py` with a lookup from a new `config/instances.json`.
   - Cost per 1M tokens then uses the price of the host that produced the run.
3. **Worker setup on new instances.**
   - `setup_ec2.sh` downloads the x64 release. On ARM (t4g) it needs the arm64 asset if the release has one; otherwise it falls back to the source build, which is fine with 2 GiB.
   - Add `download_models.py --only` lists for the experiment subset.
4. **Quantization. Done 2026-12-12,** without a new script: `download_models.py` already made local quants on the EBS disk. `config/models.json` now lists each model's 16-bit source and the levels as `x-Q8_0` … `x-Q3_K_M` (our own files, kept apart from the published ones Exp 1 uses). Granite publishes only BF16, so its F16 is converted locally. `download_models.py --exp2` selects them all: about 15 GB, so **launch the m7i with a ~25 GB volume.**
5. **CPU utilization. Done 2026-12-12; `vmstat` log done 2026-12-13.** `collect_sweeps.py` has the worker log `vmstat -t 1` (UTC) during each preset and saves it to `results/vmstat/` with each run's start/end time; `export_perf.py` averages it per run (`bi` = KiB/s read from disk, the paging evidence). `mpstat` is not used: its header prints the hostname, which contains the private IP. The worker already diffs `/proc/stat`. Add user/system/iowait % per sample. Optionally log `vmstat 1` and `mpstat 1` during a sweep for the bottleneck section.
6. **Sweep presets. Done 2026-12-12.** `tools/collect_sweeps.py --preset exp1|cliff|exp2|creative`, with a time/credit estimate. `exp1` includes threads 1 vs. 2 per model. `cliff` is Qwen2.5-1.5B (32 tokens, 3 repeats). `exp2` uses the long prompt, so one run gives decode and prefill. `--expect-host` stops if the tunnel reaches the wrong instance, or a worker without host tagging.
7. **Export for graphs. Done 2026-12-13.** `tools/export_perf.py` writes `results/perf/fig1…fig5_*.csv` (one per figure, a column per host or model, `nan` for gaps) plus supporting tables, from `/api/results/summary` (saved as `results_summary.json` so it can be rebuilt without MongoDB), the perplexity TSVs and the vmstat logs. Newest run wins; rows without a host are dropped.
8. **Report.** `reports/performance-eval/PerformanceReport.tex`, reusing the creative report's LaTeX setup: description of the app, metrics, setup, 4 graphs, discussion, bottlenecks, recommendation.

Single worker URL: keep one active instance at a time, and change `WORKER_URL` or the tunnel when switching. A multi-worker registry isn't needed for this report.

## Bottlenecks to look for

Each claim needs evidence from the data or a Linux tool:

- **Memory bandwidth** in decode: speed scales with file size and memory speed, not vCPU count.
- **Compute** in prefill: tracks CPU generation and quantization unpacking cost.
- **RAM capacity:** paging on t3.micro (major faults, Qwen at ctx 8192). Gone on larger instances.
- **CPU credits and steal** on burstable types: the steal % column and throttled flags.
- **Hyper-threads:** 2 vCPUs = 1 physical core, so 1→2 threads gave only 1.1–1.25× last time. Check whether this holds on the newer types.
- **Not a bottleneck:** the SSH tunnel. TTFT and timings are measured on the instance.

## Recommendation to give in the report

- Answer per use case: cheapest per token (batch or offline), lowest latency (interactive chat), and largest model that fits.
- Use Fig 2 for the cost question: compare $/1M tokens and tok/s per $ between t3.micro and m7i-flex.large (about 9× the price).
- Pair the instance with a quantization from Experiment 2: the lowest-bit level before perplexity rises noticeably, per architecture.

## Order of work

1. ~~Confirm the approved wording, the due date and the free-plan instance list.~~ Done 12/12: due 12/14, credit-based free plan.
2. ~~Build steps 1–2 and 5 (local, testable with the fake worker).~~ Done 12/12.
3. Sat 12/12–Sun 12/13: build step 7 and the vmstat log (done). Write predictions for both experiments. (Step 3's ARM fallback only matters for t4g.)
4. Sun 12/13: deploy the new worker to the t3.micro and run Exp 1 there (bench mode on, full credits).
5. Sun 12/13: one m7i-flex.large session: quantize, perplexity, Exp 2 speed sweep, Exp 1 sweep. Terminate it and delete its volume.
6. Sun 12/13, stretch: the 1.5B model, then t3.small. Export CSVs and draft the 5 graphs.
7. Mon 12/14: write the report and submit.
