# AI Log: CSE 3300 Creative Project

Conversation with Claude Code (Anthropic), exported from the local transcripts by
`tools/export_ai_log.py`. Prompts and written replies only; tool calls, file edits and
command output are omitted (the resulting code is in the git history).


## 2026-11-16

### Prompt (12:16)

use these directions for this assignment:
https://classes.engineering.wustl.edu/cse330/index.php?title=Module_7

these are articles listed as additional reading for suppplementary information:
https://classes.engineering.wustl.edu/cse330/index.php?title=Web_Frameworks
https://classes.engineering.wustl.edu/cse330/index.php?title=Choosing_a_Platform
---
I need help brainstorming an idea and forming that into a rubric that I can get approved by a TA.
I want to work with different LLMs (ideally of different architectures) to help compare and measure their performance on the EC2 instance (free tier) I have. I'm on a zero cost budget. Ideally, this assignment will help me learn about how LLM architecture works to see if there can be performance gains (measured in output metrics like $/tok, TTFT latency, etc) based on different architecture/attention/etc schemes in a hardware constrained environment. Can you interview and question me to help determine how/if we can make this possible on a zero cost AWS budget?

**Claude (12:17):**

I'll read the assignment pages first so my questions fit the actual requirements.

**Claude (12:41):**

Written for: the TA who will approve your rubric. The notes around it are for you.

**What we settled**
- **Stack:** FastAPI + React + MongoDB, worth 30 framework points.
- **Architecture:** llama.cpp's `llama-server` runs on EC2 and does the inference. Your FastAPI app can run on EC2 or on your laptop, since a local demo is fine. The server returns its own prefill and decode timings with each response. You can compare those with what the client measures and separate out network latency.
- **Models that fit 1 GB, each quantized to about 4 bits:**
  - GPT-2 124M: classic multi-head attention
  - SmolLM2-135M/360M and Qwen2.5-0.5B: grouped-query attention
  - Mamba-130M: state-space model
  - RWKV small: RNN-style
  - LFM2-350M: hybrid of convolution and attention

  Check that a GGUF file exists on Hugging Face for each before committing to it. A bigger instance would let you add 1–3B models and a small mixture-of-experts model.
- **On 1 GB, the arena runs the two models one after the other, not at the same time.** Say so in the demo. It's an honest hardware-constraint result.
- **Stretch goal:** your own attention vs. linear-attention/SSM layer, run on Colab or Kaggle. It sits outside the graded points, so cutting it can't cost you.

**Keeping it at $0:** turn on a zero-spend budget alert. If the instance is a t3, switch it to "standard" credit mode. Stop the instance when you aren't using it. Keep storage at 30 GB or less. Never expose `llama-server` to the internet; reach it through an SSH tunnel or a security group restricted to your IP.

---

## Draft rubric: LLM Architecture Benchmark Lab

**Rubric submitted on time: 5 pts**

**Languages/Frameworks: 30 pts**
- 10: Learned/used **FastAPI** (Python) backend
- 10: Learned/used **React** frontend
- 10: Learned/used **MongoDB** database

**Functionality: 45 pts**
- 5: Model registry. Users can add, edit, list and delete models with architecture metadata (family: MHA / GQA / SSM / RNN / hybrid, parameter count, quantization, file size), stored in MongoDB.
- 10: Benchmark runner. Users configure a run in the UI (model, prompt set, max tokens, context length, threads). The backend runs it against llama.cpp on EC2 and records TTFT, prefill tok/s, decode tok/s, total latency, and peak RAM. Results are stored per run.
- 5: Controlled sweeps. One run can vary a single setting while holding the others fixed: quantization (Q8/Q4), context length, thread count, or KV-cache type.
- 5: Live progress and token output stream to the browser over SSE or WebSocket.
- 10: Comparison dashboard. Charts compare runs grouped by architecture family and by setting (for example, decode tok/s vs. context length per model). It also shows imputed $/1M tokens, calculated from the instance's on-demand hourly price.
- 10: Arena. One prompt goes to two models, and their outputs stream side by side with live metrics. Users vote for the better answer, and a leaderboard tallies the votes.

**Best Practices: 5 pts**
- 3: Code is readable and well formatted (ruff/black for Python, ESLint/Prettier for React).
- 2: All pages pass the HTML validator.

**Styling: 5 pts**
- 3: Responsive, mobile-friendly layout.
- 2: Styles written in SCSS.

**Creative Portion: 10 pts**
- 5: Throttle-aware benchmarking. Each run records CPU steal time and the CPU credit balance. Runs taken while the burstable instance was throttled are flagged and can be excluded from charts.
- 5: Findings page. It explains the measured results in terms of architecture: KV-cache growth under multi-head vs. grouped-query attention, constant-memory decoding for SSM/RNN models, and the effect of quantization.

**Total: 100 pts**

---

**Rough timeline, with the project due 12/7:**
- **Week 1:** Get the rubric approved. Build llama.cpp on EC2, download the models, and write a command-line script that collects the metrics. If the models don't run, you find out here instead of in week 3.
- **Week 2:** FastAPI, MongoDB, the runner, sweeps, and streaming.
- **Week 3:** React dashboard, arena, styling, and the findings page.

**Still open:** your instance type. Once you run the check commands, tell me the result. If it's 1 GB, the model list above holds. If it's bigger, we can add larger models.

I can put this rubric into [README.md](README.md), where its commit timestamp will count for the on-time points. Also remember that the course wants this conversation copied into [CSE_3300_AI_LOG.md](CSE_3300_AI_LOG.md).

### Prompt (13:09)

ec2 instance is a t3.micro, and I have $94.01 credits remaining as an emergency. 
it looks like we can use the ggml-org/gguf-my-repo tool to convert/quantize your model weights into GGUF weights
I used this URL to find the gguf files for the following models: https://huggingface.co/models?library=gguf
https://huggingface.co/LiquidAI/LFM2.5-350M-GGUF
https://huggingface.co/reaperdoesntknow/SMOLM2Prover-GGUF
https://huggingface.co/QuantFactory/mamba-130m-hf-GGUF
https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF
https://huggingface.co/ysn-rfd/gpt2-xl-conversational-GGUF
(I sorted by most downloads, was not sure how to rank/compare the differing results on HF; compare or find alternatives of those ones won't work)

**Claude (13:09):**

A t3.micro has 2 vCPUs and 1 GiB of RAM, so file size matters a lot. I'll check each of your five repos and look for size-matched alternatives at the same time.

**Claude (13:11):**

Your instinct was right: sorting by downloads gave you one model that won't fit and one that's someone's fine-tune. The others work.

## Your five picks

| Your pick | Verdict | Why |
|---|---|---|
| **LiquidAI/LFM2.5-350M** | ✅ Keep | Official repo with the full set of precision levels (F16 712 MB, Q8_0 379, Q4_K_M 229). It also has two Q4_0 files: standard post-training quantization and "QAD" (quantization-aware distillation). That gives you a free extra comparison. It's a convolution + attention hybrid. |
| **reaperdoesntknow/SMOLM2Prover** | 🔁 Swap | An individual's math fine-tune of SmolLM2-360M with no Q8_0 file. Fine-tuning doesn't change speed, but a TA will ask why you used it. Use **bartowski/SmolLM2-360M-Instruct-GGUF** instead: same size files plus Q8_0. |
| **QuantFactory/mamba-130m-hf** | ✅ Keep | A state-space model (SSM) with a full set of quantizations (Q8_0 142 MB, Q4_K_M 90 MB). It's a *base* model, so it can't chat. Use it for benchmarks only, not the arena. |
| **Qwen/Qwen2.5-0.5B-Instruct** | ✅ Keep, with limits | Q4_K_M is 491 MB and Q8_0 is 676 MB, which is tight on your RAM. F16 (1.27 GB) won't fit. Even Q2_K is 415 MB, because the 151k-token vocabulary is a large share of the weights. That's worth a paragraph on your findings page. |
| **ysn-rfd/gpt2-xl-conversational** | ❌ Drop | This is the 1.5B GPT-2, not the 124M one. The smallest file (927 MB) is bigger than the memory you can actually use. No GGUF of the 124M **openai-community/gpt2** exists, so convert it yourself with gguf-my-repo (as you suggested), or with llama.cpp's converter on Colab if you also want an F16 file. |

## Lineup in size-matched tiers

Grouping models by parameter count means a speed difference reflects architecture, not size:

| Tier | Attention: all heads (MHA) | Attention: shared key/value heads (GQA) | State-space (SSM) | Hybrid |
|---|---|---|---|---|
| ~130M | GPT-2 124M *(convert)* | SmolLM2-135M-Instruct (bartowski) | Mamba-130M (QuantFactory) | — |
| ~350M | — | SmolLM2-360M-Instruct (bartowski) | Mamba-370M (mradermacher, Q8_0 403 MB) | LFM2.5-350M (Liquid) · Granite-4.0-H-350M (IBM, Mamba-2 + attention) |
| ~0.5B | — | Qwen2.5-0.5B-Instruct | — | — |

- **Granite-4.0-H-350M is optional but worth including.** It's an official IBM repo, and pairing it with LFM2.5 lets you compare two hybrid designs at the same size.
- **I dropped RWKV.** No GGUF under 1.5B exists, and converting one is a side project you don't have time for before 12/7.
- **The F16 vs. Q8 vs. Q4 comparison runs on the ~130M tier.** Those F16 files are about 270 MB. The ~350M tier compares Q8_0 against Q4_K_M only, since its F16 files are about 700 MB.
- **The arena uses instruct models only.** GPT-2 and Mamba appear in benchmarks with plain text completion: fixed prompt, fixed output length.

## What 1 GiB changes in the plan

- **Run only `llama-server` on the t3.micro.** Put FastAPI and MongoDB on your laptop, or use MongoDB Atlas's free tier. MongoDB alone would take a few hundred MB from the models.
- **Use the prebuilt Linux binaries from llama.cpp's GitHub releases.** Compiling on 1 GB tends to run out of memory. Get a recent release, since LFM2.5 and Granite-H are newer architectures.
- **Add a 1–2 GB swap file as a crash guard only.** Record page faults for each run and flag any run that swapped. This fits the throttle-aware creative portion.
- **Check your numbers against `llama-bench`.** It ships with llama.cpp and reports prefill and generation tok/s. If your own measurements match it, you have something solid to show the TA.
- **Tokens aren't the same size across models.** GPT-2, SmolLM2, and Qwen use different tokenizers, so 10 tok/s doesn't mean the same amount of text for each. Also report characters per second on a fixed text.

## About the $94.01 in credits

Having credits suggests you're on the newer credits-based free plan. Starting from $100, about $6 spent matches a t3.micro running around 3–4 weeks. That means **the instance may be drawing down your credits**. Check Billing → Credits, and stop the instance when you aren't benchmarking. If it does draw credits, a few hours on a larger instance (m7i-flex.large, 8 GB) for one comparison would cost only a few dollars of credits. That's optional, and you don't need it for the rubric.

## Picking GGUF repos in the future

1. **Publisher:** official org first, then ggml-org, then known quantizers (bartowski, unsloth, mradermacher, QuantFactory), then individuals.
2. **Model tree** (right sidebar): it should say "Quantized from" the *original* model, not someone's fine-tune.
3. **Files tab:** the precision levels you need exist and fit your RAM.
4. **Base vs. instruct:** matches how you'll use the model.
5. **Downloads:** popularity only. That sort is what surfaced gpt2-xl.

The rubric doesn't need to change apart from noting that FastAPI and MongoDB run off the instance. Should I put the rubric and this model lineup into [README.md](README.md) so you can commit it before meeting the TA?

### Prompt (13:21)

assuming you've made the swaps for the right model ggufs, things look good. would we be able to "normalize" or standardize token length to make tok/s metrics comparable across different tokenizers?

what else is missing for the rubric proposal?

**Claude (13:22):**

I haven't edited any files yet. The model swaps and the rubric only exist in this chat so far. Both answers are below.

## 1. Making tok/s comparable across tokenizers

Yes. Keep two rates, because they measure different things:

| Metric | What it measures | How |
|---|---|---|
| **Step rate** (tok/s) | Compute per forward pass, which is the architecture cost. One decode step produces one token whatever the tokenizer, so raw tok/s is the right unit for comparing architectures. | What llama-server reports |
| **Text rate** (bytes/s) | How fast readable text actually appears for the user | tok/s × bytes-per-token |

How to get bytes-per-token:
1. **Tokenizer profile per model.** Choose a fixed reference text, such as a few thousand words of public-domain English. Run it through each model's `/tokenize` endpoint on llama-server. UTF-8 bytes ÷ token count gives that tokenizer's bytes-per-token (its "fertility"). Store it in the model's MongoDB document.
2. **Actual-output ratio.** For each run, also count the UTF-8 bytes of the text the model generated. Base models like GPT-2 and Mamba often generate repetitive text, which can skew this number. Showing it next to the reference-corpus value lets you spot that.
3. **Prefill needs no normalization.** Send every model the *same prompt text* and report prompt-processing time in seconds. That's already a like-for-like comparison, even though the token counts differ.
4. **Report cost the same way:** imputed $ per 1M tokens *and* per 1M bytes of output.

This also gives you a findings-page point. Vocabulary size changes the compute per step: the final layer that scores each candidate token costs roughly hidden size × vocabulary size. With Qwen's 151k-token vocabulary, that layer is a large share of a 0.5B model's work. Qwen's bigger vocabulary also packs more text into each token. The two-metric view shows whether that trade pays off.

Optional: a small non-English sample as one more setting to vary. Fertility differs a lot between tokenizers outside English.

## 2. What the rubric was missing

1. **A one-paragraph project description** at the top, saying what the site is and how the pieces connect.
2. **The EC2-side worker.** I'd skipped this real piece of design. Peak RAM, page faults, CPU steal time, and model load time can only be measured *on the instance*. Something also has to start and stop llama-server whenever the model or settings change, because llama-server loads one model at a time. That means a small Python worker on EC2 that the laptop backend calls through an SSH tunnel. It's real code you write, so it earns points.
3. **Measurement method.** Without it the TA can't trust the numbers: a warmup run, then N repeats per configuration, reporting median and 95th percentile. Use temperature 0, a fixed seed, and a fixed thread count.
4. **Normalized metrics** from section 1, added to the dashboard line.
5. **Security.** The course stresses this. llama-server and the worker are reachable only through the SSH tunnel, and run settings are validated with bounds (Pydantic models in FastAPI).
6. **A demo plan.** A full sweep on a t3.micro takes far too long for in-person grading. Show stored results plus one short live run.
7. **The stretch goal stated as ungraded,** so cutting it costs nothing.

Not needed: user accounts. Your local demo is single-user, so login would cost points elsewhere without adding much. If the TA asks for it, take 5 points from the dashboard to cover it.

---

Written for: the TA reviewing your rubric.

## LLM Architecture Benchmark Lab: rubric proposal

**Description:** A web app for benchmarking small language models with different internal designs, measured on a CPU-only AWS t3.micro (2 vCPU, 1 GiB RAM). The models come in three size tiers (~130M, ~350M, ~0.5B parameters) so comparisons are like-for-like. The architectures are standard attention (MHA), grouped-query attention (GQA), state-space models (Mamba), and hybrids (LFM2.5, Granite-4.0-H). The React frontend and FastAPI backend run locally with MongoDB. A small Python worker on EC2 manages llama.cpp and collects metrics on the instance. Laptop and EC2 connect only through an SSH tunnel. Users run controlled benchmark sweeps, compare results by architecture, and compare models side by side in an arena.

**Rubric submitted on time and checked by a TA: 5**

**Languages/Frameworks: 30**
- 10: FastAPI backend (new)
- 10: React frontend (new)
- 10: MongoDB database (new)

**Functionality: 45**
- 5: Model registry (create, edit, delete) with architecture metadata and a tokenizer profile (bytes-per-token on a fixed reference text, computed through llama-server's `/tokenize`).
- 10: EC2 benchmark worker. It starts and stops llama-server for each model and configuration. It measures on the instance: model load time, peak RAM, page faults, and CPU steal time. It is reachable only through an SSH tunnel, and all inputs are validated.
- 10: Benchmark runner. Users configure runs and one-setting sweeps (precision level, context length, threads, KV-cache type) from the UI. Each configuration gets a warmup run and N repeats, with median and 95th percentile stored. Progress streams live to the browser.
- 10: Comparison dashboard. Charts group runs by architecture and by setting. It shows time to first token, prompt-processing speed, raw tok/s, normalized bytes/s, and imputed $ per 1M tokens and per 1M bytes.
- 10: Arena. One prompt goes to two instruct models, and outputs stream side by side with live metrics. On 1 GiB the two models run one after the other. Users vote, and a leaderboard tallies the votes.

**Best Practices: 5**
- 3: Readable, formatted code (ruff/black, ESLint/Prettier)
- 2: All pages pass the HTML validator

**Styling: 5**
- 3: Responsive, mobile-friendly layout
- 2: Styles written in SCSS

**Creative Portion: 10**
- 5: Constraint-aware results. Runs affected by CPU throttling or swapping (detected from steal time and page faults) are flagged and can be excluded from charts.
- 5: Findings page explaining the results by architecture: KV-cache growth under MHA vs. GQA, flat memory for SSMs, the cost of a large vocabulary, and post-training vs. quantization-aware Q4 (LFM2.5).

**Total: 100**

*Ungraded stretch goal:* a from-scratch softmax attention layer vs. linear-attention/SSM layer in PyTorch on Colab, with its scaling curves shown on the dashboard.

*Demo plan:* stored sweep results, plus one live short run and one live arena match.

---

Do you want accounts in or out? Once you decide, I can write the description, rubric, and model lineup into [README.md](README.md) for you to commit before meeting the TA.

### Prompt (13:27)

add any stretch goals/extras as additional buffer to the creative portion where if they are missed I won't loose points, but there are more points to be earned than total for that category, but can only add up to the total for that category (items are "optional" here)

combine this all into a .md file  that can be staged to go on the repo

**Claude (13:28):**

I'll put it in a new `RUBRIC.md` so the AI-reflection template in your README stays as it is. User accounts stay out, with a fallback noted in case the TA asks for them.

**Claude (13:29):**

I put everything into [RUBRIC.md](RUBRIC.md), written for the TA reviewing your proposal. It isn't staged or committed yet, so you can read it first.

**Creative Portion as an optional pool:** the category is capped at 10 points, scored as min(10, sum of finished items). Nothing in the pool is required, and an unfinished item costs nothing. There are 33 points available:

| Pts | Optional item |
|---:|---|
| 5 | Flag runs affected by CPU throttling or swapping |
| 5 | Findings page explaining the results |
| 5 | Quality vs. speed: perplexity for each quantization level, including LFM2.5's standard vs. quantization-aware Q4_0 |
| 5 | Speculative decoding: SmolLM2-135M drafts for SmolLM2-360M, which share a tokenizer |
| 5 | Your from-scratch attention vs. linear-attention/SSM layer, on Colab |
| 3 | Same `llama-bench` sweep on a free Colab/Kaggle runtime, as a second hardware data point |
| 3 | Convert RWKV-7 0.1B to GGUF and add it as an RNN-style model |
| 2 | Tokenizer comparison on a non-English text |

**What else is in the file:**
- The project description and the full rubric, totaling 100 points.
- The model lineup with the swapped-in repos and their file sizes.
- An architecture diagram in Mermaid, which GitHub draws on the page.
- The measurement method, including how tok/s is turned into bytes/s across tokenizers.
- $0 guardrails, the timeline to 12/7, and a demo plan.

**Decisions I made that you should check:**
- **User accounts are left out.** A note in the rubric moves 5 points to login if the TA wants it.
- **The rubric is in its own file.** Your [README.md](README.md) keeps the AI-reflection template; you could add a one-line link to RUBRIC.md if you like.
- **Credits:** the guardrails promise no larger or paid instance types and keep your credits for emergencies. Check Billing → Credits to see whether the t3.micro itself is using them. If it is, stopping it between sessions matters more.

When you're ready, run:
```bash
git add RUBRIC.md
git commit -m "Add creative project rubric"
git push
```
The on-time points depend on the commit timestamp, and a TA still has to check the rubric with you before it counts as submitted. The course also wants this conversation copied into [CSE_3300_AI_LOG.md](CSE_3300_AI_LOG.md).

### Prompt (13:42)

make the creative portion 20 pts and take those points from functionality. add a note under the creative portion features to say that these ideas are subject to change based on time constrains and potential unforseen complications during implementation

**Claude (13:42):**

I updated [RUBRIC.md](RUBRIC.md). The total is still 100.

**Creative Portion is now 20 points.** The score is min(20, sum of finished items), and the optional pool still has 33 points. That leaves 13 points of slack instead of 23. I also added the note you asked for: these features may change because of time constraints or problems found during implementation, and since the pool is bigger than the cap, an item can be dropped or swapped without touching the rest of the rubric.

**Functionality went from 45 to 35.** I took the 10 points from these two items:
- **EC2 benchmark worker: 10 → 5.** Its measurements mainly feed the runner and the dashboard, which keep their 10 points each.
- **Arena: 10 → 5.** It's the least related to your architecture-comparison goal.

The model registry stays at 5. If you'd rather weight it differently, a simple alternative is to drop the dashboard to 5 and keep the worker at 10. The "user accounts" fallback still works, since it takes 5 points from the dashboard, which is still at 10.

The summary table now reads 5 / 30 / 35 / 5 / 5 / 20. The course allows 0–20 for the Creative Portion, so 20 is at the top of the allowed range.

### Prompt (13:48)

remove the items listed in the creative portion, just say that this section is intentionally left blank and will be filled out on completion of the project.

it is used as a "point buffer" incase any items on the functionality or other sections go awry and can't be fixed in time. Once this rubric is approved it is set in stone. the creative portion is the flexibility to reclaim points or additional features that come up during implementation

**Claude (13:49):**

I've updated the Creative Portion in [RUBRIC.md](RUBRIC.md):

- **Header:** now "Creative Portion — 20 pts".
- **Items and scoring:** the eight optional items, the min(20, …) scoring rule, and the pool total are removed.
- **Replacement text:** the section now says it is intentionally left blank and will be filled out when the project is complete. It also says:
  - it is a point buffer, and every other section is fixed once the rubric is approved;
  - it is where points can be earned back if items in other sections go wrong and can't be fixed in time;
  - it gives credit for extra features that come up during implementation;
  - those features may change because of time constraints or unforeseen complications.
- **Other sections:** the demo plan used to promise a walkthrough of the "findings page", which was one of the removed items. It now says "any Creative Portion features". The timeline's week 3 entry now says "Creative Portion features" instead of "creative-pool items".

The blank section matches the course's example rubric, which lists its Creative Portion as just "10 points" with no description. Still, mention when you meet the TA that you're using it as a buffer.

The removed ideas are only in this conversation now. If you want them for later, add them to [CSE_3300_AI_LOG.md](CSE_3300_AI_LOG.md) when you copy the conversation in. Those were: run flagging, findings page, perplexity vs. speed, speculative decoding, from-scratch attention layers, a Colab hardware comparison, RWKV, and non-English tokenizers.


## 2026-11-20

### Prompt (18:26)

lets perform some of the necessary setup steps for this according to the plan we have. use personal_plan.md for this, rubric.md is simply what the grader will go off of when reviewing this submission. What steps can we perform to take care of this?

**Claude (18:27):**

The rubric is approved, and you're in week 1 (11/16–11/22). I'll start by getting exact model filenames from Hugging Face, so the setup script can download them without guessing.

**Claude (18:27):**

The model filenames all check out. llama.cpp's latest release is tagged `v1.0.0`, which is a different naming scheme from what I expected, so I'll look at what binaries it ships.

**Claude (18:30):**

I'll test what can be tested from here: the download plan against Hugging Face's live data, a real download of the smallest file, and a syntax check of both shell scripts.

**Claude (18:30):**

I've written the week 1 setup scripts for your instance, but none of them have run on it yet: I can't reach your EC2 from here. Locally, the model downloader worked against Hugging Face's live data, and both shell scripts pass a syntax check. Nothing is committed.

**What I added:**
- **[config/models.json](config/models.json):** the model list, with the exact filenames for each quantization, checked against Hugging Face today. It also pins the llama.cpp version every result will use.
- **[worker/setup/setup_ec2.sh](worker/setup/setup_ec2.sh):** prints the OS, glibc, CPU, RAM and disk; adds a 2 GB swap file; and installs llama.cpp build `b12600`.
  - llama.cpp's "latest" release on GitHub is only a nightly marker with no binaries, so the build has to be pinned.
  - If the prebuilt binary won't run on your OS (likely on Amazon Linux), the script builds llama.cpp from source instead. That's slow on a t3.micro.
- **[worker/setup/download_models.py](worker/setup/download_models.py):** downloads the model files using only Python's standard library. It checks disk space first, resumes interrupted downloads, and verifies each file's size. The full set is 4.85 GB. A test download of the 90 MB Mamba file came through exactly the right size.
- **[worker/setup/baseline_bench.sh](worker/setup/baseline_bench.sh):** runs llama.cpp's own benchmark tool on every model (prompts of 64 and 512 tokens, 128 generated tokens, 5 repeats). For each model it also records CPU steal time, page faults and swap use, and warns when the instance looks throttled.
- **[worker/README.md](worker/README.md):** the AWS console checklist and the exact commands to copy the scripts to the instance and run them.
- **[.gitignore](.gitignore) and [.gitattributes](.gitattributes):** keep model files out of git, and keep the scripts' line endings Linux-style so they still run after a Windows checkout.

**What only you can do (the checklist is in the worker README):**
1. **Switch the t3 to "standard" credit mode and set up a zero-spend budget alert.** Do this before any benchmarking.
2. **Watch your CPU credits.** A full balance gives about 2.4 hours of full-speed benchmarking on 2 vCPUs, and the instance earns it back at 12 credits/hour. Check `CPUCreditBalance` in CloudWatch before long runs. That limit will shape your sweep schedule all project.
3. **Check free disk space.** Many default root volumes are 8 GB, and the models need about 5 GB.
4. **Copy the scripts to the instance and run them.** Do the short first run in the README before the full baseline.
5. **Convert GPT-2 124M with gguf-my-repo,** then fill in its entry in `models.json`.

The baseline script works on any Linux machine with llama.cpp, so it can also run on Colab for your CSE 5306 hardware-comparison experiment.

Once you've run `setup_ec2.sh`, send me its output, especially the OS line and whether the prebuilt binary worked. After that, the next step is the benchmark script that calls `llama-server` directly to measure time to first token, read the server's timing data and build each tokenizer's profile. It turns into the EC2 worker in week 2.


## 2026-11-28

### Prompt (17:32)

can you briefly summarize where in the plan we are, what design desicions if any need to be done/have been made; and next steps are?

**Claude (17:32):**

## Where we are

It's 11/28, the end of week 2 in the plan, and the repo is about a week behind:

- **Done:** the rubric is approved and committed. The setup files (`config/models.json`, the scripts in `worker/setup/`, `.gitignore`, `.gitattributes`) are written and tested where they could be tested locally.
- **Not done yet:**
  - The setup files above aren't committed. Git shows them as untracked.
  - There are no benchmark results in the repo, so the EC2 setup and baseline either haven't run or their output wasn't copied back.
  - GPT-2 hasn't been converted; its entry in `models.json` still has no repo.
  - Nothing from week 2 exists yet: no worker service, no FastAPI backend, no MongoDB setup.

That leaves 9 days to 12/7 for the week 1 leftovers and most of weeks 2 and 3.

## Design decisions already made
- **Stack:** FastAPI, React, MongoDB.
- **Where things run:** the web app and database run on your laptop. Only the worker and `llama-server` run on the t3.micro, reached through an SSH tunnel.
- **Models:** the size-matched lineup in `config/models.json`, with llama.cpp pinned to build `b12600`.
- **Measurement method:** temperature 0, fixed seed, a warmup run then at least 5 repeats, reporting median and 95th percentile, with output fixed at 128 tokens.
- **Metrics:** raw tok/s for comparing architectures and bytes/s for comparing across tokenizers. Runs affected by throttling or swapping get flagged.
- **No user accounts.** The Creative Portion stays as the point buffer.

## Decisions still open (my recommendation first)
1. **MongoDB:** run it locally in Docker, which you already have installed, or use Atlas's free tier. Docker needs no account and has no network dependency at the demo.
2. **How the backend talks to the worker:** make the worker a small FastAPI app on EC2 that the backend calls through the tunnel, or have the backend run commands over SSH. The FastAPI worker reuses what you're already learning.
3. **Streaming to the browser:** Server-Sent Events (SSE) or WebSocket. SSE is enough, since data only flows from server to browser.
4. **Frontend tooling:** React with Vite, in JavaScript, plus Recharts for charts, or the TypeScript version. JavaScript is less to learn in 9 days.
5. **What to cut if time runs short:** the arena (5 points) goes first. The Creative Portion covers the gap.

## Next steps, in order
1. **Commit the setup files** so your progress shows in the repo history.
2. **On EC2:** set credit mode to standard and create the zero-spend budget, then run `setup_ec2.sh`, `download_models.py` and `baseline_bench.sh`, and copy the results back. This is the riskiest step, so do it first. Send me the setup output.
3. **Convert GPT-2** with gguf-my-repo. It's 10 minutes and you can do it alongside step 2.
4. **11/29–12/2:** the worker service, then the FastAPI backend with MongoDB, the model registry and the runner, with progress streaming.
5. **12/3–12/6:** React dashboard, SCSS and responsive styling, HTML validation, the arena if time allows, and Creative Portion items.
6. **Before 12/7:** fill in the Creative Portion and copy the AI log into [CSE_3300_AI_LOG.md](CSE_3300_AI_LOG.md).

Confirm or change the four recommended defaults (decisions 1–4) and I'll start on the worker and backend scaffold.

### Prompt (17:43)

files have been committed; docker desktop is running locally, ec2 is running standard credit mode with zero spend budget.

lets have the worker a small fastAPI app on EC2 per your recommendation; help me prepare the setup steps

### Prompt (17:43)

[Request interrupted by user]

### Prompt (17:43)

also explain each step and what is going into it

**Claude (17:44):**

I'll check what's on the repo now and the current package versions on PyPI, so I can pin exact versions for the worker.

**Claude (17:45):**

Next is the installer. It finds or installs Python 3.11+, creates the virtual environment, and registers the worker as a systemd service.

**Claude (17:45):**

Now I'll test the worker end to end in a Docker container capped like a t3.micro (Ubuntu 24.04, 1 GiB RAM, 2 CPUs). The test uses the real llama.cpp `b12600` build and real models.

### Prompt (17:46)

[Request interrupted by user for tool use]

### Prompt (17:47)

also, if the ec2 instance does not work; I am open o considering other options like running the LLM locally (1650ti gpu on board; or use google TPU via google collab; i recall them saying it was free?)

**Claude (17:48):**

The test container I started is still running in the background. You interrupted it, so I'm stopping it. It was started with `--rm`, so Docker deletes it once stopped.

**Claude (17:48):**

The test container is stopped and gone. The worker code is written but **untested**, because I stopped the Docker test before it finished. Below is what each piece does, then your fallback options.

## The worker: what each piece does

The worker is a small FastAPI web service that runs on EC2 next to `llama-server`. The backend on your laptop calls it through the SSH tunnel. It loads models, runs timed generations, and takes the measurements only the instance can see.

**Code in [worker/app/](worker/app/):**

| File | What goes into it |
|---|---|
| [settings.py](worker/app/settings.py) | Folder paths (`~/llm/models` and so on), ports, and how long to wait for a model to load. Each can be overridden with an environment variable. |
| [schemas.py](worker/app/schemas.py) | Pydantic definitions for each request body: model file, context size, threads, KV-cache type, prompt, token count. Out-of-range input is rejected with a 422 error. Model names must match a safe pattern, so a request can't reach files outside the models folder. |
| [procstats.py](worker/app/procstats.py) | Reads Linux's `/proc` files for: **CPU steal %** (a sign of t3 credit throttling), **major page faults** (data read from disk or swap), **swap use**, and the model's **peak memory**. Peak memory is reset before each run, so every run gets its own peak. |
| [llama.py](worker/app/llama.py) | Starts and stops `llama-server` with the chosen settings. It polls the server's `/health` until the model is ready and records that as the **load time**. If the model fails to load, the error includes the end of llama.cpp's log, for example "unknown architecture". |
| [main.py](worker/app/main.py) | The endpoints, listed below. |

**Endpoints in `main.py`:**
- `GET /health` and `GET /system`: status checks.
- `GET /models`: the model files on disk.
- `POST /server/start` and `POST /server/stop`: load or unload a model.
- `POST /tokenize`: bytes-per-token for the loaded model's tokenizer.
- `POST /generate`: runs one timed completion. It streams the tokens back, then sends one final result with every metric.

**Measurement details built into `/generate`:**
- **Prompt caching is turned off** (`cache_prompt: false`). Otherwise llama-server reuses the cached prompt on repeat runs, and prefill time drops to nearly zero.
- **Only one operation at a time.** A second request gets a 409 error, because two runs sharing 2 vCPUs would spoil both measurements.
- **Time to first token is measured on the instance,** so tunnel latency doesn't leak into it.

**Setup on the instance:**
1. **`setup_ec2.sh`** (from before): swap, llama.cpp, folders.
2. **`download_models.py`:** the model files.
3. **[install_worker.sh](worker/setup/install_worker.sh)** (new):
   - **Python 3.11 or newer**, which current FastAPI requires. Amazon Linux's default Python is 3.9, so the script installs 3.12 with `dnf`. If that fails, it falls back to `uv`, a tool that downloads a standalone Python.
   - **A virtual environment** with the pinned [requirements.txt](worker/requirements.txt): fastapi 0.165.0, uvicorn 0.55.0, httpx 0.29.0.
   - **A systemd service** (`llm-worker`) that starts the worker on boot, bound to `127.0.0.1:8000`, and restarts it if it crashes. You stop and start the instance a lot, so this saves you relaunching it by hand. Stopping the service also stops `llama-server`.
4. **From your laptop:** `ssh -i key.pem -N -L 8000:127.0.0.1:8000 user@host`, then open `http://localhost:8000/docs`. FastAPI generates that interactive page, so you can try every endpoint before the backend exists.

## If EC2 doesn't work out

- **Laptop GTX 1650 Ti: a strong option.**
  - It has 4 GB of VRAM, and the largest model is 676 MB, so everything fits.
  - llama.cpp has CUDA builds for this GPU.
  - `/proc` only exists on Linux. Running the worker in **WSL2** (Linux inside Windows, with CUDA support) keeps it unchanged, or I can add a Windows path using `psutil`.
  - It gives you a CPU vs. GPU comparison, and `nvidia-smi` reports GPU power draw, which helps your CSE 5306 power experiment.
  - Plug the laptop in while benchmarking; laptops slow down on battery and when hot.
- **Colab TPU: won't work for this.** llama.cpp has no TPU support. TPUs run JAX or PyTorch/XLA code, not GGUF models. The free tier did offer TPUs, but I can't confirm what's available today.
- **Colab's free T4 GPU: batch runs only.** Sessions disconnect when idle and have usage caps, and the free tier restricts remote-access setups like a tunnel. It works for running `baseline_bench.sh` and downloading the results, or for the stretch attention-layer experiment in PyTorch. It can't host the worker.

My recommendation is to keep EC2 as the main target, since the hardware constraint is the point of the project, and treat the laptop GPU as both a fallback and a second hardware data point. Colab stays a source of extra batch data.

The Docker test checks the worker against a real model with a 1 GiB memory cap before you spend CPU credits on EC2. It takes a few minutes and downloads about 220 MB. Should I re-run it, or would you rather go straight to the instance?

### Prompt (17:52)

lets keep ec2 as the main target; with local gpu as fallback; continue with the docker test

**Claude (17:54):**

The tightened pattern still accepts every real model name and file, and rejects `.`, `..`, hidden names and slashes. Last, I'll add the worker install step to the instance guide.

**Claude (17:55):**

The worker passed the Docker test. The container ran Ubuntu 24.04 with 1 GiB RAM, 2 CPUs and the same llama.cpp build `b12600` the instance will use. Both models I tried (SmolLM2-135M and Mamba-130M) loaded, tokenized and streamed a generation.

**What the test confirmed:**
- **Every endpoint works,** and the safety checks fire. Generating with no model loaded returns 409. A `..` model name was blocked by the resolved-path check (404). I then tightened the name pattern so names starting with a dot are rejected up front with a 422 error; I checked the new pattern against every real model name, but didn't re-run the container after that change.
- **Mamba runs on this llama.cpp build,** so the state-space models aren't blocked.
- **The metrics come back complete:**

  | Model | Time to first token | Decode speed | Peak RAM | Bytes per token |
  |---|---|---|---|---|
  | SmolLM2-135M | 61 ms | 70 tok/s | 182 MB | 5.47 |
  | Mamba-130M | 55 ms | 84 tok/s | 190 MB | 5.20 |

  Bytes per token is from `/tokenize` on the same sentence. The final result also includes steal %, page faults and swap.
- **Prompt caching stays off,** so each run does its full prefill.

**Caveats:**
- These speeds came from your laptop's CPU, so don't use them as results.
- In Docker, `/system` reports the Docker VM (8 CPUs, 3.8 GB), not the 1 GiB cap. The per-process peak RAM is accurate. On EC2, `/system` will show the real instance. The same caveat would apply to your laptop fallback under WSL2.
- `install_worker.sh` and the systemd service aren't tested, because Docker containers don't run systemd. The first real test of that script will be on EC2.

I also updated [worker/README.md](worker/README.md) with the endpoint table, the install step and the SSH tunnel command. Nothing is committed yet.

**Your next steps on EC2:**
1. Commit, then copy the folders to the instance: `scp -r worker config <user>@<host>:~/bench/`
2. On the instance:
   - `bash setup_ec2.sh`
   - `python3 download_models.py`
   - a short `baseline_bench.sh` first run
   - `bash install_worker.sh`
3. Open the tunnel and try the endpoints at `http://localhost:8000/docs`.

Send me the output of `setup_ec2.sh` and `install_worker.sh`, especially the OS line and which Python it picked. Meanwhile, I can start the FastAPI backend on your laptop with MongoDB in Docker: the model registry, then the runner that calls this worker.

### Prompt (18:01)

can you configure ec2 for me? 


> *(pasted)*
> Tengis@LAPTOP-8KFFP9NL MINGW64 ~/CSE5306/module7/cse3300fall2026-creative-project-tk-71421 (main)
> $ cat ~/.bashrc
> alias ll='ls -la'
> alias claude='winpty claude.exe'
> alias aws='ssh tkelley@<ec2-host>'
> 
> cd /c/Users/Tengis

**Claude (18:01):**

Yes. I'll use the same SSH connection as your `aws` alias. First, a read-only check of the instance: OS, disk, memory, Python, and whether `sudo` works without a password prompt, which the scripts need.

### Prompt (18:01)

[Request interrupted by user]

### Prompt (18:01)

keys are under ~/.ssh

**Claude (18:05):**

llama.cpp `b12600` is installed and runs on the instance. The worker code is copied to `~/bench`. Three things need your decision or your hands before I can continue:

**Claude (18:07):**

I'll do the parts that don't need sudo. To write the "benchmark mode" on/off commands, I first need to know how your Node apps were started.

**Claude (18:08):**

I've done the parts that don't need `sudo`, and changed nothing about your existing apps:
- **Project files** are copied to `~/bench`.
- **llama.cpp `b12600`** is installed in `~/llm` and runs, using the standard prebuilt binary. My local test showed it works on Amazon Linux 2023, so nothing has to be compiled on the instance.
- **`bench_mode.sh`** is added to `~/bench/worker/setup/` and its status check works there. It pauses Apache/PHP, MariaDB and your two Node apps before a benchmark session and brings them back afterwards. Pausing them frees roughly 300 MB of the 913 MB of RAM.

### What you need to do

**1. Grow the disk (EC2 console).** Go to EC2 → Elastic Block Store → Volumes, and select the 8 GiB volume attached to this instance. Choose Actions → Modify volume, set the size to **20**, and confirm. You can continue once its state shows *optimizing* or *completed*, usually within a few minutes.

**2. Run the steps that need `sudo` (about 5 minutes).** Use your `aws` alias, then:
```bash
sudo growpart /dev/nvme0n1 1        # extend the partition to the new 20 GB
sudo xfs_growfs -d /                # extend the filesystem into it
df -h /                             # should now show ~20G
bash ~/bench/worker/setup/setup_ec2.sh       # 2 GB swap; skips llama.cpp, already installed
bash ~/bench/worker/setup/install_worker.sh  # Python 3.12, venv, llm-worker service
```
`sudo` will ask for your password, after which it's remembered for a few minutes. `install_worker.sh` is the one script that hasn't been tested yet, because Docker can't run systemd services. If it errors, paste me the output.

**3. Tell me when it's done.** I'll then:
- download the model files, about 4.9 GB
- check the worker through an SSH tunnel
- run a short first benchmark

Before any real benchmarking, run `bash ~/bench/worker/setup/bench_mode.sh on` and check `CPUCreditBalance` in CloudWatch. Run `bench_mode.sh off` afterwards. Your Node apps will come back writing output to log files in their own folders instead of the terminals they're attached to now.

**Security note:** MariaDB (port 3306) and both Node apps (3456/3457) listen on all network interfaces. If your security group allows those ports from anywhere, they're reachable from the internet. That's worth checking, separately from this project.

### Prompt (18:14)

> *(pasted)*
> Tengis@LAPTOP-8KFFP9NL MINGW64 ~/CSE5306/module7/cse3300fall2026-creative-project-tk-71421 (main)
> $ aws
> Updates Information Summary: available
>     5 Security notice(s)
>         5 Important Security notice(s)
> Security: kernel6.18-1:6.18.54-121.166.amzn2023.x86_64 is an installed security update
> Security: kernel6.18-1:6.18.44-99.149.amzn2023.x86_64 is the currently running version
> 
>    ,     #_
>    ~\_  ####_        Amazon Linux 2023
>   ~~  \_#####\
>   ~~     \###|
>   ~~       \#/ ___   https://aws.amazon.com/linux/amazon-linux-2023
>    ~~       V~' '->
>     ~~~         /
>       ~~._.   _/
>          _/ _/
>        _/m/'
> Last login: Mon Nov  2 02:36:46 2026 from <ip-address>
> [tkelley@ip-172-31-23-186 ~]$ sudo growpart /dev/nvme0n1 1
> [sudo] password for tkelley:
> NOCHANGE: partition 1 is size 16752607. it cannot be grown
> [tkelley@ip-172-31-23-186 ~]$ sudo xfs_growfs -d /
> meta-data=/dev/nvme0n1p1         isize=512    agcount=2, agsize=1047040 blks
>          =                       sectsz=4096  attr=2, projid32bit=1
>          =                       crc=1        finobt=1, sparse=1, rmapbt=0
>          =                       reflink=1    bigtime=1 inobtcount=1 nrext64=0
>          =                       exchange=0
> data     =                       bsize=4096   blocks=2094075, imaxpct=25
>          =                       sunit=128    swidth=128 blks
> naming   =version 2              bsize=16384  ascii-ci=0, ftype=1, parent=0
> log      =internal log           bsize=4096   blocks=16384, version=2
>          =                       sectsz=4096  sunit=4 blks, lazy-count=1
> realtime =none                   extsz=4096   blocks=0, rtextents=0
> data size unchanged, skipping
> [tkelley@ip-172-31-23-186 ~]$ sudo xfs_growfs -d /                # extend the filesystem into it
> df -h /
> meta-data=/dev/nvme0n1p1         isize=512    agcount=2, agsize=1047040 blks
>          =                       sectsz=4096  attr=2, projid32bit=1
>          =                       crc=1        finobt=1, sparse=1, rmapbt=0
>          =                       reflink=1    bigtime=1 inobtcount=1 nrext64=0
>          =                       exchange=0
> data     =                       bsize=4096   blocks=2094075, imaxpct=25
>          =                       sunit=128    swidth=128 blks
> naming   =version 2              bsize=16384  ascii-ci=0, ftype=1, parent=0
> log      =internal log           bsize=4096   blocks=16384, version=2
>          =                       sectsz=4096  sunit=4 blks, lazy-count=1
> realtime =none                   extsz=4096   blocks=0, rtextents=0
> data size unchanged, skipping
> Filesystem      Size  Used Avail Use% Mounted on
> /dev/nvme0n1p1  8.0G  4.6G  3.4G  58% /
> [tkelley@ip-172-31-23-186 ~]$ bash ~/bench/worker/setup/setup_ec2.sh
> 
> ==> System
> OS:    Amazon Linux 2023.12.20261021
> glibc: ldd (GNU libc) 2.34
> CPU:   2 vCPU, Intel(R) Xeon(R) Platinum 8175M CPU @ 2.50GHz
>                total        used        free      shared  buff/cache   available
> Mem:             913         389         191          12         332         281
> Swap:              0           0           0
> Filesystem      Size  Used Avail Use% Mounted on
> /dev/nvme0n1p1  8.0G  4.6G  3.4G  58% /
> 
> ==> Packages
> Last metadata expiration check: 1 day, 8:04:53 ago on Fri Nov 27 10:08:32 2026.
> Package tar-2:1.34-1.amzn2023.0.4.x86_64 is already installed.
> Package python3-3.9.25-1.amzn2023.0.9.x86_64 is already installed.
> Package libgomp-14.2.1-7.amzn2023.0.2.x86_64 is already installed.
> Dependencies resolved.
> Nothing to do.
> Complete!
> 
> ==> Swap (2 GB, crash guard only)
> Setting up swapspace version 1, size = 2 GiB (2147479552 bytes)
> no label, UUID=80639699-7e70-43a6-8fa9-48084eaaa0ee
> /swapfile none swap sw 0 0
> NAME      TYPE SIZE USED PRIO
> /swapfile file   2G   0B   -2
> 
> ==> llama.cpp b12600
> version: 1.0.0-dev (build 12600, commit 29b52d398)
> built with GNU 11.4.0 for Linux x86_64
> 
> ==> Done
> llama.cpp: /home/tkelley/llm/llama.cpp
> Models:    /home/tkelley/llm/models
> Results:   /home/tkelley/llm/results
> 
> Next:
>   python3 download_models.py --dry-run     # check sizes and disk space
>   python3 download_models.py               # download benchmark GGUFs
>   ./baseline_bench.sh                      # llama-bench reference numbers
> [tkelley@ip-172-31-23-186 ~]$ bash ~/bench/worker/setup/install_worker.sh
> 
> ==> Python >= 3.11
> Last metadata expiration check: 1 day, 8:05:02 ago on Fri Nov 27 10:08:32 2026.
> Dependencies resolved.
> ======================================================================================================
>  Package                      Architecture   Version                        Repository           Size
> ======================================================================================================
> Installing:
>  python3.12                   x86_64         3.12.14-2.amzn2023.0.1         amazonlinux          27 k
> Installing dependencies:
>  mpdecimal                    x86_64         2.5.1-3.amzn2023.0.3           amazonlinux         101 k
>  python3.12-libs              x86_64         3.12.14-2.amzn2023.0.1         amazonlinux         9.2 M
>  python3.12-pip-wheel         noarch         23.2.1-4.amzn2023.0.12         amazonlinux         1.5 M
> 
> Transaction Summary
> ======================================================================================================
> Install  4 Packages
> 
> Total download size: 11 M
> Installed size: 44 M
> Downloading Packages:
> (1/4): python3.12-3.12.14-2.amzn2023.0.1.x86_64.rpm                   1.1 MB/s |  27 kB     00:00
> (2/4): mpdecimal-2.5.1-3.amzn2023.0.3.x86_64.rpm                      2.8 MB/s | 101 kB     00:00
> (3/4): python3.12-pip-wheel-23.2.1-4.amzn2023.0.12.noarch.rpm          27 MB/s | 1.5 MB     00:00
> (4/4): python3.12-libs-3.12.14-2.amzn2023.0.1.x86_64.rpm               66 MB/s | 9.2 MB     00:00
> ------------------------------------------------------------------------------------------------------
> Total                                                                  52 MB/s |  11 MB     00:00
> Running transaction check
> Transaction check succeeded.
> Running transaction test
> Transaction test succeeded.
> Running transaction
>   Preparing        :                                                                              1/1
>   Installing       : python3.12-pip-wheel-23.2.1-4.amzn2023.0.12.noarch                           1/4
>   Installing       : mpdecimal-2.5.1-3.amzn2023.0.3.x86_64                                        2/4
>   Installing       : python3.12-3.12.14-2.amzn2023.0.1.x86_64                                     3/4
>   Installing       : python3.12-libs-3.12.14-2.amzn2023.0.1.x86_64                                4/4
>   Running scriptlet: python3.12-libs-3.12.14-2.amzn2023.0.1.x86_64                                4/4
>   Verifying        : mpdecimal-2.5.1-3.amzn2023.0.3.x86_64                                        1/4
>   Verifying        : python3.12-3.12.14-2.amzn2023.0.1.x86_64                                     2/4
>   Verifying        : python3.12-libs-3.12.14-2.amzn2023.0.1.x86_64                                3/4
>   Verifying        : python3.12-pip-wheel-23.2.1-4.amzn2023.0.12.noarch                           4/4
> ======================================================================================================
> WARNING:
>   A newer release of "Amazon Linux" is available.
> 
>   Available Versions:
> 
>   Version 2023.12.20261026:
>     Run the following command to upgrade to 2023.12.20261026:
> 
>       dnf upgrade --releasever=2023.12.20261026
> 
>     Release notes:
>      https://docs.aws.amazon.com/linux/al2023/release-notes/relnotes-2023.12.20261026.html
> 
>   Version 2023.12.20261028:
>     Run the following command to upgrade to 2023.12.20261028:
> 
>       dnf upgrade --releasever=2023.12.20261028
> 
>     Release notes:
>      https://docs.aws.amazon.com/linux/al2023/release-notes/relnotes-2023.12.20261028.html
> 
>   Version 2023.12.20261029:
>     Run the following command to upgrade to 2023.12.20261029:
> 
>       dnf upgrade --releasever=2023.12.20261029
> 
>     Release notes:
>      https://docs.aws.amazon.com/linux/al2023/release-notes/relnotes-2023.12.20261029.html
> 
>   Version 2023.12.20261102:
>     Run the following command to upgrade to 2023.12.20261102:
> 
>       dnf upgrade --releasever=2023.12.20261102
> 
>     Release notes:
>      https://docs.aws.amazon.com/linux/al2023/release-notes/relnotes-2023.12.20261102.html
> 
>   Version 2023.12.20261109:
>     Run the following command to upgrade to 2023.12.20261109:
> 
>       dnf upgrade --releasever=2023.12.20261109
> 
>     Release notes:
>      https://docs.aws.amazon.com/linux/al2023/release-notes/relnotes-2023.12.20261109.html
> 
>   Version 2023.12.20261112:
>     Run the following command to upgrade to 2023.12.20261112:
> 
>       dnf upgrade --releasever=2023.12.20261112
> 
>     Release notes:
>      https://docs.aws.amazon.com/linux/al2023/release-notes/relnotes-2023.12.20261112.html
> 
>   Version 2023.12.20261117:
>     Run the following command to upgrade to 2023.12.20261117:
> 
>       dnf upgrade --releasever=2023.12.20261117
> 
>     Release notes:
>      https://docs.aws.amazon.com/linux/al2023/release-notes/relnotes-2023.12.20261117.html
> 
>   Version 2023.12.20261118:
>     Run the following command to upgrade to 2023.12.20261118:
> 
>       dnf upgrade --releasever=2023.12.20261118
> 
>     Release notes:
>      https://docs.aws.amazon.com/linux/al2023/release-notes/relnotes-2023.12.20261118.html
> 
>   Version 2023.12.20261119:
>     Run the following command to upgrade to 2023.12.20261119:
> 
>       dnf upgrade --releasever=2023.12.20261119
> 
>     Release notes:
>      https://docs.aws.amazon.com/linux/al2023/release-notes/relnotes-2023.12.20261119.html
> 
>   Version 2023.12.20261120:
>     Run the following command to upgrade to 2023.12.20261120:
> 
>       dnf upgrade --releasever=2023.12.20261120
> 
>     Release notes:
>      https://docs.aws.amazon.com/linux/al2023/release-notes/relnotes-2023.12.20261120.html
> 
>   Version 2023.12.20261127:
>     Run the following command to upgrade to 2023.12.20261127:
> 
>       dnf upgrade --releasever=2023.12.20261127
> 
>     Release notes:
>      https://docs.aws.amazon.com/linux/al2023/release-notes/relnotes-2023.12.20261127.html
> 
> ======================================================================================================
> 
> Installed:
>   mpdecimal-2.5.1-3.amzn2023.0.3.x86_64           python3.12-3.12.14-2.amzn2023.0.1.x86_64
>   python3.12-libs-3.12.14-2.amzn2023.0.1.x86_64   python3.12-pip-wheel-23.2.1-4.amzn2023.0.12.noarch
> 
> Complete!
> Using /usr/bin/python3.12 (Python 3.12.14)
> 
> ==> Virtual environment
> fastapi           0.165.0
> httpx             0.29.0
> pydantic          2.14.4
> uvicorn           0.55.0
> 
> ==> systemd service: llm-worker
> Created symlink /etc/systemd/system/multi-user.target.wants/llm-worker.service → /etc/systemd/system/llm-worker.service.
> 
> ==> Health check
> curl: (7) Failed to connect to 127.0.0.1:8000 after 0 ms: Could not connect to server
> {"ok":true,"llama_build":"version: 1.0.0-dev (build 12600, commit 29b52d398)\nbuilt with GNU 11.4.0 for Linux x86_64","llama_server":{"running":false,"pid":null,"config":null,"load_time_s":null}}
> ● llm-worker.service - LLM benchmark worker (FastAPI)
>      Loaded: loaded (/etc/systemd/system/llm-worker.service; enabled; preset: disabled)
>      Active: active (running) since Sat 2026-11-28 18:13:54 CST; 1s ago
>    Main PID: 1911616 (uvicorn)
>       Tasks: 1 (limit: 1059)
>      Memory: 33.5M
>         CPU: 625ms
>      CGroup: /system.slice/llm-worker.service
>              └─1911616 /home/tkelley/bench/worker/.venv/bin/python3.12 /home/tkelley/bench/worker/.ve…
> 
> Worker is listening on 127.0.0.1:8000 (not reachable from the internet).
> From your laptop, open the tunnel:
>   ssh -i <key.pem> -N -L 8000:127.0.0.1:8000 <user>@<ec2-host>
> then browse http://localhost:8000/docs
> 
> Logs:    journalctl -u llm-worker -f
>          tail -f /home/tkelley/llm/logs/llama-server.log
> Restart: sudo systemctl restart llm-worker
> [tkelley@ip-172-31-23-186 ~]$

**Claude (18:14):**

Most of it worked. Python 3.12 is installed, the worker is running as a service, and its health check passed on the second try. The "Failed to connect" line is just the worker still starting up on the first try. The 2 GB swap file is active too.

The disk is the problem: `growpart` reported `NOCHANGE`, so the instance still sees an 8 GB disk. I'll check where things stand.

**Claude (18:15):**

The whole path works on the real instance: your laptop reaches the worker through the SSH tunnel, and the worker loads the model in `llama-server`, runs a timed generation and returns every metric. Your first real t3.micro measurement, SmolLM2-135M Q4_K_M with 48 generated tokens:

| Metric | Value |
|---|---|
| Model load time | 0.83 s |
| Time to first token | 103 ms |
| Prefill speed | 129 tok/s |
| Decode speed | **49 tok/s** |
| Peak RAM | 170 MB |
| CPU steal | 0% (not throttled) |
| Swap used | ~1 MB |

This ran with your CSE 330 apps still up, so treat it as a smoke test, not a result. One small change from before: `install_worker.sh` is now tested, since it ran successfully on the instance.

### The disk is still 8 GB
The instance sees `nvme0n1` as 8 GB, so the volume itself hasn't been resized yet.
1. In the EC2 console, go to Volumes, select the instance's volume, and check the **Size** column. If it still says 8, use Actions → Modify volume → **20** → Modify, then wait for the state to show *optimizing*.
2. Then, over SSH:
   ```bash
   lsblk                          # nvme0n1 should now say 20G
   sudo growpart /dev/nvme0n1 1
   sudo xfs_growfs -d /
   df -h /                        # ~20G total
   ```

Once `df` shows about 20 GB, tell me and I'll download the other 4.75 GB of models and run the first short baseline. Before that baseline, run `bash ~/bench/worker/setup/bench_mode.sh on`.

**Before you reboot:** the login message shows a pending kernel security update, which needs a reboot to apply. A reboot also stops your two Node apps, because they were started by hand. Afterwards, `bash ~/bench/worker/setup/bench_mode.sh off` restarts them. The worker service comes back on its own.

### Prompt (18:18)

> *(pasted)*
> [tkelley@ip-172-31-23-186 ~]$ lsblk
> NAME          MAJ:MIN RM SIZE RO TYPE MOUNTPOINTS
> nvme0n1       259:0    0  20G  0 disk
> ├─nvme0n1p1   259:1    0   8G  0 part /
> ├─nvme0n1p127 259:2    0   1M  0 part
> └─nvme0n1p128 259:3    0  10M  0 part /boot/efi
> [tkelley@ip-172-31-23-186 ~]$ sudo growpart /dev/nvme0n1 1
> CHANGED: partition=1 start=24576 old: size=16752607 end=16777183 new: size=41918431 end=41943007
> [tkelley@ip-172-31-23-186 ~]$ sudo xfs_growfs -d /
> df -h /
> meta-data=/dev/nvme0n1p1         isize=512    agcount=2, agsize=1047040 blks
>          =                       sectsz=4096  attr=2, projid32bit=1
>          =                       crc=1        finobt=1, sparse=1, rmapbt=0
>          =                       reflink=1    bigtime=1 inobtcount=1 nrext64=0
>          =                       exchange=0
> data     =                       bsize=4096   blocks=2094075, imaxpct=25
>          =                       sunit=128    swidth=128 blks
> naming   =version 2              bsize=16384  ascii-ci=0, ftype=1, parent=0
> log      =internal log           bsize=4096   blocks=16384, version=2
>          =                       sectsz=4096  sunit=4 blks, lazy-count=1
> realtime =none                   extsz=4096   blocks=0, rtextents=0
> data blocks changed from 2094075 to 5239803
> Filesystem      Size  Used Avail Use% Mounted on
> /dev/nvme0n1p1   20G  6.9G   14G  35% /
> [tkelley@ip-172-31-23-186 ~]$

**Claude (18:18):**

The disk is now 20 GB with 14 GB free. I'll download the remaining models, about 4.75 GB.

**Claude (18:20):**

All seven architectures load and generate on the instance. Let me check which files still need committing.

**Claude (18:20):**

The instance is set up. Every model is downloaded, and all seven architectures load and generate under the worker.

**What's on the instance now:**
- **Disk:** 20 GB, with 8.7 GB still free.
- **Swap:** a 2 GB file.
- **llama.cpp:** build `b12600`.
- **Python:** 3.12, used only by the worker.
- **Worker:** running as the `llm-worker` service on `127.0.0.1:8000`, and reachable from your laptop through the SSH tunnel.
- **Models:** all 17 files, each checked against the size Hugging Face lists.

**Architecture check.** Each model's Q4_K_M file generated 8 tokens:

| Model | Load time | Peak RAM | Decode speed | Output |
|---|---|---|---|---|
| SmolLM2-135M (GQA) | 0.67 s | 170 MB | 52.1 tok/s | "Paris. Paris is a city…" |
| Mamba-130M (SSM) | 0.68 s | 177 MB | 54.9 tok/s | "now part of the city of…" |
| SmolLM2-360M (GQA) | 1.61 s | 358 MB | 21.6 tok/s | "Paris, and it is located…" |
| Mamba-370M (SSM) | 1.60 s | 442 MB | 21.8 tok/s | "the capital of the French Republic…" |
| LFM2.5-350M (hybrid) | 1.47 s | 404 MB | **36.4 tok/s** | "Paris. One day…" |
| Granite-4.0-H-350M (hybrid) | 1.49 s | 439 MB | 28.9 tok/s | "Paris. The capital of France…" |
| Qwen2.5-0.5B (GQA) | 5.03 s | 465 MB | 17.2 tok/s | "Paris. It is the largest city…" |

These numbers aren't results yet: each run was 8 tokens with no repeats. Two things already show, though:
- **The hybrids are fastest at ~350M.** LFM2.5 decoded about 1.7× faster than SmolLM2-360M at the same size.
- **Memory is already tight.** Swap use rose to 98 MB during the check, because your CSE 330 apps were still running. That's why `bench_mode.sh on` matters before the real baseline.

**What's next:**
1. **Commit:** `worker/app/`, `requirements.txt`, `bench_mode.sh`, `install_worker.sh`, and the README changes are still uncommitted.
2. **Before the baseline:** check `CPUCreditBalance` in CloudWatch, then SSH in and run `bash ~/bench/worker/setup/bench_mode.sh on`.
   - That needs your sudo password, so you have to run it yourself.
   - A full baseline of 17 files × 5 repeats takes roughly 30–45 minutes at full CPU, about 60–90 credits. Running it with about 150 or more credits in hand leaves a safe margin.
3. **Then tell me,** and I'll run `baseline_bench.sh` and copy the results to `results/` in the repo. Run `bench_mode.sh off` afterwards.
4. **In parallel:** I can start the FastAPI backend on your laptop, with MongoDB in Docker: the model registry, then the runner that calls this worker. That's the week 2 work for the rubric.
5. **When you have 10 minutes:** convert GPT-2 with gguf-my-repo. It's the only model still missing.

### Prompt (20:06)

make the commut and perform the steps you've mentioned one by one

**Claude (20:07):**

Committed as `fe206ed`. Next, credits and bench mode. I'll check whether I can read the credit balance from here, and look at the current state on the instance:

**Claude (20:07):**

I've committed the worker as `fe206ed` and stopped at the step that needs you: switching the instance into bench mode.

**Your part (about 2 minutes):**
1. **Check credits:** in CloudWatch, open EC2, then Per-Instance Metrics, then `CPUCreditBalance`. I can't read it from here because the laptop has no AWS CLI; your `aws` is just an SSH alias. The instance has been idle (load average 0.00), so the balance should be near the 288 maximum. Anything around 150 or more is enough.
2. **Turn bench mode on.** It asks for your sudo password:
   ```bash
   aws
   bash ~/bench/worker/setup/bench_mode.sh on
   ```
   Apache, PHP-FPM, MariaDB and both Node apps are all still running right now. Only 423 MB of the 913 MB of RAM is available, and the larger models need about 470 MB. That's why the old apps have to stop first.

Reply "on" with the credit number and I'll take it from there:
- a short test run (SmolLM2-135M, 2 repeats) to check the pipeline
- the full baseline, all 17 files × 5 repeats, about 30–45 minutes
- copy the results into `results/` and commit them
- remind you to run `bench_mode.sh off` so your CSE 330 apps come back

The laptop backend and the GPT-2 conversion come after that.

### Prompt (20:12)

on:


> *(pasted)*
> [tkelley@ip-172-31-23-186 ~]$ bash ~/bench/worker/setup/bench_mode.sh on
> [sudo] password for tkelley:
> stopped node app.js
> stopped node chat-server.js
> httpd        inactive
> php-fpm      inactive
> mariadb      inactive
> node app.js  stopped
> node chat-server.js stopped
>                total        used        free      shared  buff/cache   available
> Mem:             913         219         185           0         508         556
> [tkelley@ip-172-31-23-186 ~]$

**Claude (20:12):**

Bench mode is on, with 556 MB available. First I'll unload any model the worker still has loaded from the arch check, then run the short test:

**Claude (20:12):**

The test works: prefill runs at about 185–189 tok/s and decode at 53.5 tok/s, with 0% steal. Next is the full baseline of 17 files × 5 repeats, run in the background:

**Claude (20:12):**

The full baseline is running in the background on the instance: 17 files × 5 repeats. I'll be notified when it finishes, probably in 15–30 minutes, since the bigger Q8_0 and Qwen files are slower.

**Short test (SmolLM2-135M Q4_K_M, 2 repeats):**

| Test | tok/s |
|---|---|
| Prefill, 64-token prompt | 184.4 ± 8.4 |
| Prefill, 512-token prompt | 188.8 ± 0.2 |
| Decode, 128 tokens | 53.5 |

CPU steal was 0%, so the instance isn't being throttled. Swap use is 36 MB, left over from before; it isn't growing.

You didn't paste the credit balance. Steal stays at 0% until credits run out, and the script prints a warning on any file where steal goes over 5%, so I'll see it in the results if the balance drops too low.

When it finishes, I'll copy the results into `results/`, summarize them by model and quantization, and commit them. You should leave the SSH session alone in the meantime, and keep bench mode on until I tell you to run `bench_mode.sh off`.

### Prompt (20:29)

can you do a check and summarize where we are?

**Claude (20:29):**

The run has finished. One file failed in 1 second (`mamba-130m Q8_0`), so I'll check why:

**Claude (20:29):**

That GGUF is broken: the QuantFactory upload quantized a 48-wide tensor into Q8_0 blocks of 32, which current llama.cpp rejects. I'll copy the results back into the repo now:

**Claude (20:30):**

The full baseline is finished and committed (`103e238`): 16 of the 17 files ran, and the raw data is in [results/ec2-baseline/](results/ec2-baseline/). The one failure is a broken model file, not the instance.

**Main results** (decode tokens/s / prefill tokens/s at 512 tokens, 2 threads, 5 repeats):

| Size | Model | Q4_K_M | Q8_0 |
|---|---|---|---|
| ~130M | SmolLM2-135M (GQA) | 53.6 / 188 | **58.4 / 205** (f16: 42.2 / 189) |
| | Mamba-130M (SSM) | **58.5** / 157 | failed (see below) |
| ~350M | **LFM2.5-350M (conv hybrid)** | **36.5 / 167** | 26.7 / 91 |
| | Granite-4.0-H-350M (Mamba-2 hybrid) | 30.0 / 134 | 22.6 / 79 |
| | SmolLM2-360M (GQA) | 21.8 / 71 | 24.1 / 76 |
| | Mamba-370M (SSM) | 22.3 / 55 | 18.0 / 42 |
| ~0.5B | Qwen2.5-0.5B (GQA) | 17.7 / 65 | 18.5 / 64 |

**What stands out so far:**
- **The hybrids are clearly fastest at ~350M.** LFM2.5 decodes about 1.7× faster than SmolLM2-360M and prefills about 2.4× faster. Granite comes second.
- **Pure Mamba prefills slowest at the same size.** It processes the prompt token by token, while attention handles the whole prompt in one pass. At decode it's level with or ahead of the transformer.
- **Smaller quantization isn't always faster here.** For the plain transformers, Q8_0 beat Q4_K_M. These models are too small to be limited by memory bandwidth, so the extra unpacking work in Q4_K_M costs more than it saves. This is good material for the quantization experiment.
- **Qwen Q8_0 ran out of RAM.** It had 5,179 major page faults and swap rose by 10 MB, so the 913 MB of RAM is close to its limit.
- **CPU credits held up.** Steal never went above 1.8%, so the instance wasn't throttled, and the whole run took about 17 minutes.

**Failed file:** the QuantFactory `mamba-130m-hf.Q8_0.gguf` is malformed. It quantized a tensor whose rows don't fit Q8_0's block size, and llama.cpp b12600 refuses to load it. The fix is to convert our own copy or use another repo, or to keep Mamba-130M at Q4_K_M only.

**Where we are against the plan:**
- ✅ Rubric approved
- ✅ EC2 set up
- ✅ Worker deployed and committed (`fe206ed`)
- ✅ Baseline data committed
- ⏳ Mamba-130M Q8_0 fix and GPT-2 conversion
- ⏳ Laptop backend (FastAPI + MongoDB): model registry, then a runner that calls the worker. That's the next big piece, due 12/7.
- ⏳ React dashboard, arena, SCSS, HTML validation, Creative Portion write-up

**Your step now:** benchmarking is done for this session, so bring your CSE 330 apps back:
```bash
bash ~/bench/worker/setup/bench_mode.sh off
```

After that, I'd start the laptop backend: FastAPI with MongoDB in Docker, model registry endpoints, and a runner that does sweeps through the SSH tunnel.

### Prompt (20:32)

make a check point here; im ending the session

**Claude (20:33):**

I've saved a checkpoint, and nothing is left uncommitted: the worker is in `fe206ed` and the baseline results are in `103e238`. I haven't pushed either commit; push them when you're ready.

The checkpoint is a project note that loads automatically in your next Claude Code session here. It records:
- what's done
- how the instance is set up
- the headline baseline results
- the open items: the broken Mamba-130M Q8_0 file, the GPT-2 conversion, and the laptop backend, which is next

**Before you log off:** bench mode is still on unless you've already turned it off. Run this on the instance to bring your CSE 330 apps back:
```bash
bash ~/bench/worker/setup/bench_mode.sh off
```
Next session I'll check that the apps are back, then start the laptop backend.


## 2026-11-30

### Prompt (11:56)

<task-notification>
<task-id>bjquy5sku</task-id>
<tool-use-id>toolu_01Y2AtiUUD3QdVE9E8JnJQVX</tool-use-id>
<status>stopped</status>
<summary>Background shell command didn't finish before the previous session ended</summary>
<note>No completion record was found for it in the previous session. It may have been stopped (via the UI, Monitor timeout, or agent teardown — these leave no transcript marker), or it may have been running when the previous Claude Code process exited. Check the output file for partial results before assuming it completed.</note>
</task-notification>

### Prompt (12:03)

lets continue where we left off. 

also please provide me the opportinity to learn & implement portions that involve the new framework as well as any opportunities to understand what affects the models (not necessarily code)

**Claude (12:07):**

Next, the router: two worked endpoints and the exercise stubs.

**Claude (12:08):**

Next, a fixed reference text for the tokenizer exercise: the public-domain opening of *Pride and Prejudice*. Then the tests.

**Claude (12:09):**

Next I'll set up the venv and MongoDB, then check the worked examples pass:

**Claude (12:13):**

All 8 exercise tests pass against my private reference solutions, so every exercise can be solved. Next I'll add tool config, the exercise guide, and the experiments worksheet:

**Claude (12:13):**

Now the exercise guide:

**Claude (12:14):**

Before writing the experiments worksheet, I'll check which architecture lines llama-server actually prints in its log, so the instructions point at real lines:

**Claude (12:14):**

Model metadata is hidden at the log's default verbosity. I'll check which llama-server flags control it, and the new "fit" behavior, which could quietly shrink the context:

**Claude (12:15):**

Both formats parse cleanly. LFM2.5 is a nice example: only 6 of its 16 layers have a KV cache. Here's the worker update:

**Claude (12:16):**

Next I'll deploy the worker change and test it with a temporary second worker on port 8002, so the running service isn't touched:

**Claude (12:16):**

Cleanup is done: only the systemd worker is running, and it's still on the old code until restarted. Next, the predict-then-measure worksheet:

**Claude (12:17):**

I'll verify one claim in the worksheet (SmolLM2-360M's layer count) rather than leave it from memory:

**Claude (12:17):**

The layer count is confirmed (32), so I'll firm up that sentence and tidy the remaining pieces:

**Claude (12:18):**

The backend skeleton is ready for you, and nothing is committed yet. The two worked examples pass, and your 8 exercise tests fail with "501 not implemented" until you write them. Before handing it over, I solved all 6 exercises privately to confirm they can pass; none of that code is in your repo.

**Start here:** [backend/EXERCISES.md](backend/EXERCISES.md). MongoDB is already running in Docker, and the venv is set up.

**What I wrote (plumbing):**
- [app/main.py](backend/app/main.py): starts the app, connects to MongoDB on startup, and turns "tunnel not open" into a clear error.
- [app/db.py](backend/app/db.py): one shared MongoDB connection, handed to each route.
- [app/worker_client.py](backend/app/worker_client.py): talks to the EC2 worker through the tunnel. It already reads the streamed output, which the runner will need later.
- [app/schemas.py](backend/app/schemas.py): the model document's shape. Each model is one document with its quantized files stored inside it, and the slug is the primary key.
- Two worked endpoints, create and list, commented line by line.
- [tests/](backend/tests/): tests that use a throwaway database and a fake worker, so they run without EC2.

**Your exercises**, each with a concept explanation, hints and a test (`pytest -k ex1`):

| # | Endpoint | What it teaches |
|---|---|---|
| 1 | `GET /models/{id}` | URL parameters, returning 404 |
| 2 | `PATCH /models/{id}` | updating only the fields sent, `$set` |
| 3 | `DELETE /models/{id}` | 204 "no content" responses |
| 4 | `POST /models/import` | importing twice without duplicating (upsert) |
| 5 | `POST /models/{id}/tokenizer` | calling the EC2 worker from a route |
| 6 | `GET /models/stats/by-family` | MongoDB's version of GROUP BY (aggregation) |

**Model concepts:** [docs/experiments.md](docs/experiments.md) has three experiments to start with. You write a prediction in each table before measuring.
- **How much text is a token?** Vocabulary size against bytes per token.
- **What does context length cost in memory?** The KV-cache formula. I checked it against llama.cpp's own number and it matched exactly (45.00 MiB).
- **Explain the baseline.** Three surprises from the baseline run, with the hints hidden until you've written your own explanation.

**Worker fixes (deployed, but not running yet):**
- **Two measurement problems, now fixed:**
  - llama-server was keeping a hidden prompt cache in RAM, allowed to grow up to 8 GB.
  - Its new auto-fit feature could change settings we don't set ourselves.
- **New on load:** loading a model now also returns its architecture numbers (layers, KV heads, vocabulary, KV-cache size).
- **Tested:** on a temporary second worker; the running service wasn't touched. Granite, for example, shows only 4 attention layers out of 32.

**Changed ports:** the backend uses port 8000, so the tunnel now goes to laptop port **8001**:
```bash
ssh -N -L 8001:127.0.0.1:8000 tkelley@<ec2-host>
```

**Your to-dos:**
1. On EC2, run `sudo systemctl restart llm-worker` so the running service picks up the worker fixes.
2. Bench mode is still on, which is fine for the experiments. Run `bench_mode.sh off` when you want your CSE 330 apps back.
3. Work through exercises 1–6 and tell me when you want a review. Experiment 1 becomes possible after exercise 5.

Should I commit the skeleton now? I'd use one commit, along the lines of "backend skeleton + exercises + experiments worksheet". Your exercise work then shows up as separate commits after it.


## 2026-12-03

### Prompt (17:32)

please implement the non learning parts for this:


> *(pasted)*
> Commit the skeleton I just wrote: backend, exercises, experiments worksheet and the worker fixes. It's still uncommitted, so the main session needs your OK.
> EC2 and the worker: lint cleanup, and fixing or replacing the broken Mamba-130M Q8_0 file.
> Runner plumbing: the background sweep task, the SSE relay, the median/p95 and cost math, throttling and swap flags, and a fake-worker test setup. Your endpoints and MongoDB document design get left as exercises.
> Frontend setup: the Vite project, ESLint and Prettier, the dev proxy, the SCSS base layout, a small client for the live progress stream, and one worked React page. The other pages get left as exercises.
> Housekeeping: HTML validator setup and keeping the AI log up to date.
> Experiments: run the measurements once you've written your predictions.

how do I confirm CPU credit balance and bench mode is on?

**Claude (17:35):**

The test run hung because Docker Desktop is off, so MongoDB wasn't running. I'll start Docker, and make the tests fail fast with a clear message when that happens:

**Claude (17:35):**

Docker is starting. I'll commit the skeleton now, since you've OK'd it:

**Claude (17:35):**

Committed as `58ca970`.

Next, the frontend setup goes to a background agent. It lives in its own `frontend/` folder, so it won't collide with the runner work I'm doing in `backend/`.

**Claude (17:36):**

While that runs, I'll look for a working Mamba-130M Q8_0 file to replace the broken one:

**Claude (17:37):**

That one's my fault: piping into `head` killed `llama-quantize` before it finished writing the file. I'll rerun it with the output going to a log instead:

**Claude (17:37):**

An iostream write error at 75 MB means `/tmp` filled up. On Amazon Linux, `/tmp` lives in RAM and is only about 450 MB. I'll move the work to disk:

**Claude (17:38):**

Mamba-130M now has three working files: F16, Q8_0 and Q4_K_M. Bench mode is still on, so I'll benchmark the three in the background while I build the runner:

**Claude (17:38):**

Next, worker lint cleanup. I'll give `worker/` the same ruff config as the backend, so it's checked by the same rules:

**Claude (17:38):**

The formatter ignored my "don't format" marker because of the extra text after it. A cleaner fix is to build the command from a dict of flag → value:

**Claude (17:39):**

Worker lint is clean. Next I'll make the reference text always check out with LF line endings, deploy the worker update, then start the runner:

**Claude (17:39):**

Now the runner plumbing, starting with the stats and cost math:

**Claude (17:39):**

Next, sweep expansion and the event broker that relays live progress:

**Claude (17:40):**

Next, the run loop itself and the storage interface the runner calls. You'll fill in that interface when you design the MongoDB documents:

**Claude (17:41):**

Now the run endpoints as exercise stubs, wired into the app:

**Claude (17:41):**

Next, the tests. First the fake worker gets a streaming `generate`:

**Claude (17:42):**

The module-level `asyncio.Lock` would break across event loops: each test and the app run their own loop. I'll make it per-loop:

**Claude (17:42):**

All 18 runner tests pass. Next, the exercise tests for the run endpoints. They test only the API contract, so your MongoDB document design is free:

**Claude (17:42):**

Next, a private reference solution for R1–R6 in the scratchpad, to prove these tests can pass:

**Claude (17:43):**

All 36 tests pass against the reference solution. One API rough edge showed up while writing it: the endpoint needs the run's starting state. I'll have `start_run` return it:

**Claude (17:44):**

The state is as intended: the 20 plumbing and worked-example tests pass, and the 16 exercise tests fail until you write them. Next, the Phase 2 section of the exercise guide:

**Claude (17:44):**

The heredoc tripped over shell quoting, so I'll use the Edit tool instead:

**Claude (17:45):**

Next, an end-to-end check of the runner plumbing against the real EC2 worker: the real worker client, the real stats, and an in-memory store. First I'll open a tunnel:

**Claude (17:45):**

The frontend agent finished, and everything it set up passes its checks. I'll verify that myself before reporting. First, the AI-log exporter:

**Claude (17:46):**

The log has 26 prompts. It leaves out tool calls and system text, and contains no personal email. Now I'll check the frontend agent's work myself:

**Claude (17:46):**

Lint, formatting, build and HTML validation all pass. Next I'll read the stream client, since it has to match the backend's event contract exactly:

**Claude (17:46):**

One gap: if a caller doesn't pass a `done` handler, the stream never closes, and the browser keeps reconnecting and replaying. I'll make it always close on `done`:

**Claude (17:46):**

Next, an integration check: the real backend and the Vite dev server together, going through the proxy:

**Claude (17:46):**

The whole chain works: browser → Vite → FastAPI → MongoDB, and FastAPI → tunnel → EC2 worker. I'll clean up the test model and the processes I started:

**Claude (17:47):**

All the non-learning parts on your list are built and checked. Only the skeleton is committed (`58ca970`); everything since is uncommitted, waiting for your OK. The only item not done is running the experiments: `docs/experiments.md` has no predictions yet, so I didn't run them.

## Checking credits and bench mode

**Bench mode:** on EC2, run
```bash
bash ~/bench/worker/setup/bench_mode.sh status
```
"On" means httpd, php-fpm and mariadb all show `inactive` and both Node apps show `stopped`. I checked a few minutes ago and it's **still on**.

**CPU credit balance:** the instance can't read this itself, so use the AWS console:
1. Open CloudWatch, then Metrics, then All metrics.
2. Go to EC2, then Per-Instance Metrics.
3. Search for your instance ID and tick `CPUCreditBalance`.
4. On the Graphed metrics tab, set Statistic to Maximum and Period to 5 min, then read the latest point. The maximum is 288, and about 150 or more is comfortable for a session.

A shortcut is the EC2 console: select the instance, open the Monitoring tab, and look at the "CPU credit balance" graph. While a run is going, the steal % on each result is a live check: if it rises above 5%, the credits are gone, and the runner flags those samples as "throttled".

## What was built

**EC2 and worker**
- **Mamba-130M fixed.** Every published Q8_0 file is broken: it was made by an older llama.cpp. I downloaded a working F16 and made Q8_0 from it with the current llama.cpp. Mamba-130M now has F16, Q8_0 and Q4_K_M, all benchmarked and added to `results/`.
- **A result worth predicting before you look:** for Mamba, Q4_K_M was the fastest of the three. For SmolLM2 it was the other way round.
- **Download script:** it now makes locally quantized files itself, via a new `local_quants` field in `config/models.json`.
- **Worker lint:** clean. The worker now has the same ruff config as the backend.

**Runner plumbing** (`backend/app/bench/`)
- **Sweeps:** one run varies one setting (quantization, context size, threads, KV-cache type, prompt or output length).
- **Background runs:** they queue one at a time, can be cancelled, and reload the model only when a setting requires it.
- **Statistics:** median and p95, imputed $ per 1M tokens and per 1M bytes, and throttled/paging/swapping flags.
- **Live progress:** sent to the browser over SSE. A browser that connects late gets the history first.
- **Tests:** 18, all passing, using a fake worker that can be made slow, failing or throttled.
- **Real run on EC2:** I ran a 2-config sweep against the real worker through the tunnel, and it worked end to end.

**Your next exercises** are in [backend/EXERCISES.md](backend/EXERCISES.md), Phase 2:
- **R1:** design the `runs` and `results` documents.
- **R2–R5:** the run endpoints.
- **R6:** the dashboard aggregation.

There are 8 tests for them. I solved them all privately to confirm they can pass (36/36).

**Frontend** (`frontend/`)
- **Setup:** Vite + React in JavaScript, ESLint, Prettier, the dev proxy, and an SCSS layout that turns into a menu button on phones.
- **Plumbing:** an API client and the live-progress client, `useEventStream`.
- **Worked page:** the Models page, heavily commented.
- **Exercises:** F1–F4 in [frontend/EXERCISES.md](frontend/EXERCISES.md).
- **Checks:** lint, formatting, build and `npm run validate:html` all pass.
- **One fix:** I changed the progress client to close on `done` even without a handler. Before, it would reconnect and replay the whole run.

**Housekeeping**
- **AI log:** `python tools/export_ai_log.py` rebuilds [CSE_3300_AI_LOG.md](CSE_3300_AI_LOG.md) from this project's conversations. It keeps your prompts and my replies, and leaves out tool output. Re-run it before you submit.
- **HTML validation:** for the rubric's validator, follow `frontend/README.md`: paste each rendered page into the W3C validator.

## Waiting on you
1. Run `sudo systemctl restart llm-worker` on EC2. Until you do, the new worker code (architecture info, no prompt cache) isn't active.
2. Write your predictions in [docs/experiments.md](docs/experiments.md) before I run anything.
3. Do exercises 1–6, then R1–R6, then F1–F4. R2 and later need exercise 4's import to try against the real models.
4. Run `bench_mode.sh off` whenever you want your CSE 330 apps back.

Should I commit the current work? I'd split it into about 4 commits so your own exercise commits stay separate:
- worker and Mamba fix, with the new results
- runner plumbing and tests
- frontend scaffold
- AI log and tools


## 2026-12-04

### Prompt (22:02)

what else is remaining for this project to be finished?

**Claude (22:03):**

Most of the remaining work is your exercises, plus one piece of plumbing I haven't built: the arena's backend. Here's where each rubric item stands, against 3 days to the 12/7 deadline.

I checked first:
- **Your exercises:** not started yet. `models.py` and `docs/experiments.md` are unchanged.
- **Uncommitted work:** everything from yesterday is still uncommitted. Commit timestamps count for grading, so this one matters.
- **Docker Desktop** is off again. The backend tests that need MongoDB can't run until you start it.

## By rubric item

| Rubric item | Pts | Done | Remaining |
|---|---:|---|---|
| Rubric on time | 5 | ✅ approved | Submit on time |
| FastAPI / React / MongoDB | 30 | Scaffolds, tooling, worked examples | Comes from your exercises below |
| **Model registry** | 5 | 2 worked endpoints | **Ex 1–6** (backend) + **F1** (create/edit/delete form) |
| **EC2 worker** | 5 | ✅ built and deployed | `sudo systemctl restart llm-worker` to activate the new code |
| **Benchmark runner** | 10 | Run loop, stats, live stream, tests | **R1–R5** (backend) + **F2** (runs page with live progress) |
| **Dashboard** | 10 | Cost/flag math, Recharts installed | **R6** (aggregation) + **F3** (charts) + **real sweep data** collected on EC2 |
| **Arena** | 5 | ⚠️ nothing yet | Backend plumbing (mine, not built), endpoints + **F4** page (yours) |
| Best practices | 5 | ruff, ESLint, Prettier, html-validate set up | Keep lint clean; W3C-validate each rendered page at the end |
| Styling | 5 | Responsive SCSS shell + Models page | Your F1–F4 pages need SCSS that works on phones |
| Creative portion | 20 | Several items partly done | Pick items, finish them, write the section into RUBRIC.md |

## Not on the rubric, but still needed
1. **GPT-2 conversion (yours, ~10 min with gguf-my-repo).** It's the only MHA model in the lineup. Without it, the KV-cache comparison (MHA vs GQA vs SSM) is missing its main reference point.
2. **Collecting real data (me, after R1–R5 work).** Sweeps on EC2 for the dashboard and the demo. A full credit balance covers about 2.4 hours at full CPU, so it needs to be planned. Plan on 1–2 sessions.
3. **Experiment predictions (yours, ~20 min).** Write them before I run anything. They also feed the Findings page.
4. **Demo prep:** stored sweep results, one live short run, one arena match.
5. **README:**
   - how to run the project, which I can write
   - the AI reflection questions, which only you can answer
   - re-run `tools/export_ai_log.py` just before you submit

## Creative portion: the cheapest route to 20

| Item | Pts | Status |
|---|---:|---|
| Constraint-aware results | 5 | Flags and `exclude_flagged` already built; R6 + a toggle in F3 finishes it |
| Findings page | 5 | Experiment notes, written up as one page |
| Quality vs. speed (perplexity) | 5 | Mostly a measurement I can run with `llama-perplexity`, plus a chart |
| Second hardware data point | 3 | Same llama-bench run on your GTX 1650 Ti, using WSL |
| Non-English tokenizer | 2 | Same tokenizer endpoint, different reference text |

That's 20 exactly, with the speculative-decoding item as a backup.

## Workload
This is about 13 exercises plus 4 React pages in 3 days, which is tight. Suggested order, so the most points land first if time runs out:
1. **Today:** Ex 1–6 and R1–R5. Restart the worker, convert GPT-2, write your predictions.
2. **12/5:** R6, F1, F2. I collect the sweep data and run the experiments.
3. **12/6:** F3, F4, the Findings page, styling, HTML validation, the creative write-up, README.
4. **12/7:** buffer and submit.

If you fall behind, tell me which exercises you'd rather hand to me. Any you've finished yourself are enough to show you learned each framework.

Two things I can do right now:
1. **Commit the pending work** in 4 logical commits.
2. **Build the arena backend plumbing.** It's the same split as the runner: it would play two models one after the other, stream both outputs, and provide the vote and leaderboard logic, leaving the endpoints and the page to you.

Shall I go ahead with both?

### Prompt (22:14)

commit the work we have so far to the repo to save progress. Group related files accordingly into their own commits. Then begin work on the remaining portions that don't take away from my learning

**Claude (22:15):**

GPT-2 works in all three quantizations. Next, the full baseline for those 3 files runs in the background while I build the arena plumbing:

**Claude (22:16):**

Next, the backend's worker client gets a matching `chat()` method:

**Claude (22:16):**

Now a shared worker lock, so arena matches and benchmark runs queue behind each other on the single worker:

**Claude (22:16):**

Next, the arena package: the match loop, the vote ratings math, and the store interface:

**Claude (22:17):**

That exception handling came out messy. `CancelledError` is a `BaseException`, so the first branch could never catch it. I'll rewrite it to mirror the runner's:

**Claude (22:17):**

Next, the arena endpoints as exercise stubs:

**Claude (22:17):**

Next, the arena tests: plumbing tests that pass now, and exercise tests that pass once you've written A1–A5:

**Claude (22:18):**

Now a reference solution for A1–A5 in the scratchpad, to confirm the exercise tests can pass. Docker needs to be running for MongoDB:

**Claude (22:20):**

Clean. Next, the GPT-2 baseline results:

**Claude (22:20):**

GPT-2 (MHA) is the fastest model so far: 409 tok/s prefill and 84 tok/s decode at Q4_K_M, with 0% steal. Next, the arena exercises go into the guide:

**Claude (22:20):**

F4 says `openEventStream` works for any event name, but the code only listens for the five run events. I'll make it listen for whatever handlers it's given:

**Claude (22:21):**

I'll also point F3 (the dashboard) at the exact R6 response shape:

**Claude (22:21):**

The suite is where it should be: 24 plumbing and worked-example tests pass, and 23 exercise tests are left for you. I'll commit this batch in groups:

**Claude (22:22):**

Next, a creative-pool item that's pure measurement: **quality vs. speed**, using perplexity per quantization. I'll write a reusable script:

**Claude (22:22):**

The smoke test passed. Next, the full perplexity run: all 23 files × 24 chunks, roughly 30–45 minutes, in the background:

**Claude (22:23):**

The plan is 34 runs: about 39 minutes and 78 CPU credits, which fits comfortably in one full credit balance. Next, the project README:

**Claude (22:23):**

I'll insert a project section between your name line and the reflection template. The reflection questions stay untouched, since those are yours to answer:

**Claude (22:24):**

The reference endpoint parses all 63 baseline rows, and every file maps to a model. I'll add it to the dashboard exercise as optional charts:

**Claude (22:25):**

Perplexity is still running on EC2, and the laptop GPU downloads are still going, so I'm waiting on both. Ten commits are saved so far:

| Commit | What it adds |
|---|---|
| `80e4183` | Mamba-130M Q8_0 fix and worker lint config |
| `5a0f359` | Benchmark runner plumbing, with exercises R1–R6 |
| `1c915a2` | React frontend scaffold, with the worked Models page |
| `1b28a14` | AI log exporter and the current log |
| `da94605` | **GPT-2 added**: 3 quantizations plus their baseline (fastest model so far: 84 tok/s decode) |
| `445594e` | **Arena plumbing** (details below), with exercises **A1–A5** in `backend/EXERCISES.md` |
| `e8464a2` | Progress client accepts any event name; F3/F4 now name the exact backend responses |
| `3fec3ba` | Project README, sweep-collection script, perplexity script |
| `e7a30b0` | Reference endpoints that serve the file-based results to the dashboard |
| `58ca970` | (earlier) backend skeleton, from your first commit request |

**GPT-2:** you no longer need to convert it yourself; a ready-made conversion of the official model was available.

**Arena plumbing:**
- **Chat formatting:** the worker formats prompts with each model's own chat template. I tested it on EC2 against SmolLM2-360M.
- **Blind matches:** both answers stream, and the events never name the models.
- **Ratings:** Elo leaderboard math.

**README:** it now covers how to run the project and the repo layout. Your reflection questions are untouched.

**Sweep collection:** `tools/collect_sweeps.py` is the 34-run data plan (about 39 minutes, about 78 CPU credits). It runs through *your* runs API, so it works once R1–R3 are done.

**Tests:** 24 plumbing and worked-example tests pass. 23 exercise tests are waiting for you; I confirmed all 47 can pass using private reference solutions.

**Still running:**
- **Perplexity on EC2:** all 23 files, for the quality-vs-speed chart. The smoke test worked.
- **Laptop GPU:** downloading the llama.cpp CUDA build and the models, about 5 GB in total, into `C:\Users\Tengis\llm-local`. Your C: drive is 94% full, so delete that folder once the GPU numbers are saved.

When both finish, I'll copy the results into `results/`, run the GPU benchmark, and commit.

**Still yours:**
- Exercises 1–6, R1–R6, A1–A5, and F1–F4
- Predictions in `docs/experiments.md`
- `sudo systemctl restart llm-worker` on EC2. **The arena needs this** to use the new chat formatting.

### Prompt (22:28)

<task-notification>
<task-id>bvdt253h6</task-id>
<tool-use-id>toolu_016KCysYgcBKNWyqhQs5owRC</tool-use-id>
<output-file>C:\Users\Tengis\AppData\Local\Temp\claude\9f87f899bd8ce569\68580f09-4f65-4667-986b-d348dc6781b0\tasks\bvdt253h6.output</output-file>
<status>completed</status>
<summary>Background command "Download llama.cpp CUDA build and models to laptop" completed (exit code 0)</summary>
</task-notification>

**Claude (22:28):**

All the files are downloaded (5.4 GB). Before the full GPU run, I'll check that CUDA actually works with one model:

**Claude (22:32):**

A tiny model should take seconds, not 3 minutes. I'll check whether it's stuck or doing first-run CUDA kernel compilation:

**Claude (22:32):**

It works, but the first run compiled CUDA kernels on the fly (that's the 104 MB ComputeCache), and that slowed it down. I'll run again now that the cache is warm:

**Claude (22:32):**

The GPU sweep (15 files) and the EC2 perplexity sweep are both running in the background. I'll collect and commit both results when they finish.

### Prompt (22:36)

<task-notification>
<task-id>bcqa93k9v</task-id>
<tool-use-id>toolu_01AgvCUEs8QiJGwJTUmnFsBC</tool-use-id>
<output-file>C:\Users\Tengis\AppData\Local\Temp\claude\9f87f899bd8ce569\68580f09-4f65-4667-986b-d348dc6781b0\tasks\bcqa93k9v.output</output-file>
<status>completed</status>
<summary>Background command "Run full llama-bench on laptop GPU" completed (exit code 0)</summary>
</task-notification>

**Claude (22:37):**

The laptop GPU data point is committed as `4edb32c`. You can delete `C:\Users\Tengis\llm-local` (5.4 GB) whenever you like; the results are in the repo.

At 512 prompt tokens, the GTX 1650 Ti prefills about **10–35× faster** than EC2 and decodes about **5–9× faster**. One pattern is worth noting for Experiment 3a: on the GPU, Q4_K_M decodes faster than Q8_0 for every model. On EC2's CPU it didn't for SmolLM2 or GPT-2. That fits memory bandwidth being the limit on the GPU but not on the CPU.

The EC2 perplexity sweep is still running. I'll copy and commit its results when it finishes.

### Prompt (23:37)

<task-notification>
<task-id>bkwwjatx2</task-id>
<tool-use-id>toolu_01QUDpuNvExZ95D2ApWH7Uvm</tool-use-id>
<output-file>C:\Users\Tengis\AppData\Local\Temp\claude\9f87f899bd8ce569\68580f09-4f65-4667-986b-d348dc6781b0\tasks\bkwwjatx2.output</output-file>
<status>failed</status>
<summary>Background command "Run full perplexity sweep on EC2" failed with exit code 255</summary>
</task-notification>

**Claude (23:37):**

The SSH session dropped (exit 255). I'll check how far the perplexity sweep got on the instance:

**Claude (23:41):**

All the non-learning work I can do before your exercises is finished and committed. The latest commit is `d502070`, and the working tree is clean. Everything left now depends on your exercises and predictions.

**Measurement data now in the repo:**
- **EC2 baseline** for all 21 model files. GPT-2 is now included: I added a ready-made conversion of the official model, so you don't need to convert it.
- **Laptop GPU data point (GTX 1650 Ti).** Prefill is about 10–35× faster than EC2, and decode about 5–9× faster.
- **Perplexity for every quantization, run on EC2.**
  - Most models lose very little quality from F16 to Q8_0. GPT-2: 36.5 → 36.6. SmolLM2-135M: 17.8 → 17.8.
  - The drop to Q4_K_M is larger. GPT-2 goes to 48.9; Mamba-130M goes from 15.9 to 24.5.
  - LFM2.5's scores are not believable (in the thousands, and its Q8_0 scores worse than its Q4 files). I ruled out batching as the cause, flagged its rows `suspect: true`, and wrote down what I checked in `results/perplexity/README.md`.

**Plumbing, all with tests:** the benchmark runner, the arena, and two endpoints that serve the file-based data above to the dashboard (`/api/reference/llama-bench` and `/api/reference/perplexity`). The dashboard exercise (F3) now describes optional charts for quality vs. speed and EC2 vs. GPU.

**Creative portion:** two items now have their data collected, the second hardware data point (3 pts) and quality vs. speed (5 pts). Each still needs a chart in your dashboard (F3) and a line in the Creative Portion write-up.

**Still yours:**
1. On EC2, run `sudo systemctl restart llm-worker`. The arena won't work until you do.
2. Write your predictions in `docs/experiments.md`.
3. Exercises, in this order:
   - **Ex 1–6:** model registry
   - **R1–R6:** runs and results
   - **A1–A5:** arena backend
   - **F1–F4:** React pages
4. Once R1–R3 work, tell me and I'll run `tools/collect_sweeps.py` for the dashboard data. It needs the tunnel open, bench mode on, and about 78 CPU credits.
5. Answer the reflection questions in the README, and write the Creative Portion section in RUBRIC.md.
6. You can delete `C:\Users\Tengis\llm-local` (5.4 GB) now. Run `bench_mode.sh off` whenever you're done benchmarking for the day.


## 2026-12-05

### Prompt (18:57)

since this repo has forking disabled, add a reminder once this project is submitted to port these files into my own personal repo on github so I can pick this back up later in the future should I want to revisit this

**Claude (18:57):**

I'll also update the out-of-date description line for the checkpoint in the memory index:

**Claude (18:57):**

I've saved the reminder to my memory for this project. In the first session after you submit (12/7), I'll bring it up before anything else. It's also set off if you tell me the project is submitted.

When the time comes, the plan is a **mirror copy**, which keeps every commit and its timestamp:

1. On GitHub, create a new **empty, private** repo. Don't add a README, license or .gitignore, or the push will clash.
2. Then run:
   ```bash
   git clone --mirror <class-repo-url> cse330-llm-bench.git
   cd cse330-llm-bench.git
   git push --mirror <your-personal-repo-url>
   ```
3. Clone the personal repo wherever you want to keep working.

**What comes along:** all the code, `results/`, the AI log, and the docs. The model files don't, because they're excluded from git; re-download them with `worker/setup/download_models.py`. Nothing secret goes along either: `.pem` and `.env` files are excluded from git too.

I won't push anything to GitHub without your go-ahead at that point.

### Prompt (18:59)

can you give step by step directions for how I should approach the portions that I need to complete for my learning and where I should first reference if I get stuck

**Claude (19:00):**

None of the exercises are started yet (all 17 backend stubs still return 501), and the deadline is 12/7. So below is the order that gets the most points first, then where to look when you're stuck.

## Before you start (15 min, once)

1. **Start Docker Desktop**, then run `docker compose up -d` from the repo root. Without MongoDB, the tests stop straight away with a message.
2. **On EC2:** run `sudo systemctl restart llm-worker` and `bash ~/bench/worker/setup/bench_mode.sh on`.
3. **Start the backend:** `cd backend` then `.venv/Scripts/uvicorn app.main:app --reload`. Keep `http://localhost:8000/docs` open in a tab; it updates as you write endpoints.
4. **Write your predictions** in [docs/experiments.md](docs/experiments.md), Experiments 1–3, before you see any results. It takes about 20 minutes.

## The loop for every exercise

1. Read the exercise in `EXERCISES.md`, including its **Concepts** line.
2. Read the matching worked example (`create_model` / `list_models`, or `ModelsPage.jsx`) and find the pattern you need.
3. Write the code. Run `pytest -q -k ex1` (or r2, a3, and so on) until it passes.
4. Try it once by hand in `/docs`, or in the browser for React.
5. Run `ruff check . && ruff format .`, or `npm run lint && npm run format` for React.
6. **Commit** with a message like `feat: ex1 get model`. Small commits show your progress in the timestamps.

## Order of work

| # | Work | Rubric points it unlocks | Time box |
|---|---|---|---|
| 1 | **Ex 1–4** (get, patch, delete, import) | Registry, and real models in the DB for everything after | 1.5 h |
| 2 | **R1 → R2 → R3** (store, start run, read runs) | Runner (10 pts). Lets me run `collect_sweeps.py` for real data. **Tell me when these pass.** | 2 h |
| 3 | **Ex 5–6** (tokenizer profile, stats) | Registry tokenizer profile; Experiment 1 | 1 h |
| 4 | **R4–R6** (events, cancel, summary) | Live progress, the dashboard's data | 1.5 h |
| 5 | **F2** (Runs page with live progress) | Runner "from the UI" | 2 h |
| 6 | **F3** (Dashboard charts) | Dashboard (10 pts), plus two creative items whose data is ready | 2–3 h |
| 7 | **F1** (model form) | Registry "create/edit/delete" from the UI | 1 h |
| 8 | **A1–A5, then F4** (arena) | Arena (5 pts) | 3 h |
| 9 | Findings page, Creative Portion write-up, README reflection, W3C validation, `python tools/export_ai_log.py` | Creative (20), Best Practices, AI log | 2 h |

Do steps 1–6 first: they carry most of the points. If you're behind by the evening of 12/6, the arena is the cheapest item to drop (5 pts). The Creative Portion buffer exists for exactly that.

## When you're stuck, look in this order

1. **The failing test's message.** It names the exact status code or field it expected. Read the test itself in `backend/tests/test_*_api.py` or `test_registry.py`; it's the spec.
2. **The exercise's hints in `EXERCISES.md`.** They name the exact function to use (`find_one_and_update`, `$lookup`, `openEventStream`, and so on).
3. **The worked example in the same file.** `create_model` and `list_models` cover routing, validation, dependencies and cursors. `ModelsPage.jsx` covers state, effects, fetching, errors and lists.
4. **The plumbing's docstrings.** Each file says what it expects and returns: `app/bench/store.py` for the store interface, `app/bench/events.py` for event shapes, and `app/arena/match.py` for arena events.
5. **The official docs:**
   - **FastAPI:** [tutorial](https://fastapi.tiangolo.com/tutorial/), especially "Path Parameters", "Body – Updates" (PATCH) and "Handling Errors"
   - **PyMongo async:** [tutorial](https://pymongo.readthedocs.io/en/stable/async-tutorial.html). For aggregation, [MongoDB `$group`/`$lookup`](https://www.mongodb.com/docs/manual/aggregation/).
   - **React:** [react.dev/learn](https://react.dev/learn), especially "Synchronizing with Effects" and "Updating Arrays in State"
   - **Recharts:** [recharts.org examples](https://recharts.org/en-US/examples)
6. **Debug it live:** add a `print()` or `console.log`, use `/docs` "Try it out", look in the browser's DevTools Network tab, or check the uvicorn terminal for tracebacks.
7. **Ask me, and say how you want help:** a hint, a code review, or "explain this concept". Paste the error and your code. I'll point at the problem rather than rewrite it, unless you ask me to.

Stuck for more than about 20 minutes on one exercise? Skip it, move to the next one, and come back. Most exercises don't depend on each other. The exceptions:
- Ex 6 needs Ex 5.
- R2–R6 need R1.
- F2, F3 and F4 need their backend endpoints.

**Two checkpoints with me:** tell me when R1–R3 pass, so I can collect the sweep data while you keep going. And tell me before the final submission, for a review pass and HTML validation.

### Prompt (20:03)

can you edit the mehcanism desrcription for experiment 1 to explain in simpler terms using intuitive concepts? my understanding of the prediction task so far is to rank the models of largest to smollest bytes/tok as they each have varying n_vocab amounts (is this a model parameter?) Based on my limited understanding, as vocab size increases, each token tends to cover more bytes of text, thus bytes/tok increases abiet each step is slower? is this correct?

**Claude (20:04):**

I rewrote the Mechanism section for Experiment 1 in [docs/experiments.md](docs/experiments.md#L33). It now walks through a phrasebook comparison, an example of how pieces get glued together, and a multiple-choice comparison for the scoring step. I didn't commit it.

**Is `n_vocab` a model parameter?** Not quite. In ML, "parameters" usually means the learned weights, the numbers training adjusts. `n_vocab` is a **design setting** (a hyperparameter). The designers pick it, and it's fixed once the tokenizer is built. It does decide the size of two weight tables:
- the **embedding table**, which turns each token into a vector: `n_vocab × n_embd` weights
- the **output layer**, which scores every possible next token: `n_embd × n_vocab` weights

So it's a setting that controls how many parameters the model has. Follow-up question 2 asks you to work out how big that share is for Qwen.

**Your understanding is correct.** As vocabulary grows, each token tends to cover more bytes, so bytes/token goes up, and each generation step gets slower. Two refinements will help with your predictions:

1. **"Tends to" matters.** The ranking roughly follows `n_vocab`, but not exactly. The vocabulary is built from training text, so a tokenizer made for many languages and code spends entries on those, not on longer English words. If you rank purely by vocabulary size, also write down which model you think might break the pattern, and why.
2. **The slowdown varies with model size.** The scoring step costs the same whether the rest of the model is small or large. In a tiny model it can be a big share of the total work; in a large one it barely registers. That's why follow-up question 3, the bytes/s comparison, is interesting.

The `?` for Qwen's `n_vocab` is on purpose. You'll read it from `model_info` when you load the model. You can still predict its rank: Qwen's tokenizer was built to handle many languages and code.

### Prompt (20:19)

a quick google search reports that Qwen2.5-0.5B's vocabulary size is "The vocabulary size of Qwen2.5-0.5B is 151,665 tokens, which includes 22 control tokens under Qwen2.5's unified vocabulary." via  /goto?url=CAESewHEIkXXVZ7LzQ3nod5ZtCJQslm1ckXQJ6xsEClgsjs6AnDWgr1GycCK74bonrtEhbgxAzntni92bGldTkDfk1fnyLqQ1Xzm01elFUKdAypRW1cHAqKh2EziKXvx3z6nGYSUPl004sDDMMkj7_d_HaEEedQrlj24fFjf0w

can you verify this from trusted online sources and input the most confident value in the experiment 1 table for me?

**Claude (20:20):**

The Google figure of 151,665 is correct, and I put it in the Experiment 1 table. I didn't commit the change. I checked it against Qwen's official files on Hugging Face and their docs:

| Source | What it says |
|---|---|
| Qwen docs (concepts page) | 151,643 tokens from BPE |
| [tokenizer_config.json](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct/raw/main/tokenizer_config.json) | 22 control tokens added, ids 151,643 to 151,664, for 151,665 tokens in total |
| [config.json](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct/raw/main/config.json) | `vocab_size: 151936` |

**Why there are two numbers.** The tokenizer has 151,665 real tokens. The model's embedding and output layers are padded with empty rows up to 151,936, which is a multiple of 128 and runs faster on hardware.

**What `model_info` will probably show.** Most likely 151,936, because llama.cpp usually keeps the padding when it converts a model to GGUF. I didn't check the GGUF file itself, so the table entry says "may show 151,936". I also added a short note under the table with the sources.

**For follow-up question 2, use 151,936.** The padded rows still get scored on every token, so they cost compute even though they're never picked.

**Your ranking matches vocabulary size order exactly.** That's a reasonable starting prediction. Before you measure, consider whether Qwen's many-language, code-heavy vocabulary turns its 3× size advantage over SmolLM2 into 3× more bytes per token on English text. Writing your reasoning in a sentence next to the rank will make the Findings page stronger, whichever way the numbers come out.

### Prompt (20:36)

can you perform the same mechanism explanation change for the rest of the experiments?

**Claude (20:36):**

I'll also replace two pieces of jargon in the 3a and 3b hints, "super-blocks" and "amortize".

**Claude (20:37):**

I rewrote the mechanism explanations for the rest of the experiments in [docs/experiments.md](docs/experiments.md) in the same plain style as Experiment 1. Nothing is committed.

- **Experiment 2 (KV cache):** keys and values are explained as folder labels and folder contents, and the cache as notes taken while reading. The ways each architecture handles them become note-taking strategies:
  - MHA: every head keeps its own notebook.
  - GQA: heads share notebooks in groups.
  - SSM: one running summary instead of per-token notes.
  - Hybrid: only a few layers keep notebooks.

  The formula and the 45.00 MiB check on EC2 are still there.
- **Experiment 3 (baseline):** this had no mechanism section, so I added one before 3a. It covers three ideas you need to explain 3a–3c:
  - prefill vs. decode (grading a stack of exams vs. walking a library for every word)
  - quantization as compression that has to be unpacked before use
  - "the slowest part sets the speed"

  I also replaced the jargon in the 3a and 3b hints ("super-blocks", "amortize").
- **Experiments 4–6:** each now has a one-line intuition:
  - two cooks sharing one stove (threads)
  - credits as a battery for full speed (CPU credits)
  - attention comparisons growing faster than the prompt does (TTFT)

  Each ends with a question, so the answer is still yours to work out.

Your predictions table and ranking weren't touched.

Writing the Experiment 5 note brought up something you should check: **t3 instances launch in "unlimited" credit mode by default.** In that mode an empty credit balance doesn't slow the instance down. It gets billed instead, even on the free tier. The planned sweep (about 78 credits) fits in a full balance (288 max), so it's likely fine. To check which mode you're in, go to the EC2 console, select the instance, then Actions → Instance settings → Change credit specification. Switching to "standard" makes running out of credits slow the instance down instead of costing money.

### Prompt (20:49)

can you point me to where model_info is or where I can find the numbers I need for each model for exercise 2?

**Claude (20:49):**

`model_info` isn't saved anywhere in the repo. The worker builds it on EC2 each time it loads a model: it reads llama-server's startup log and returns the numbers in the response to `POST /server/start`. The parsing code is in [worker/app/llama.py:48](worker/app/llama.py#L48). To get the numbers for Experiment 2, load each model once and copy them out.

## Steps

1. **On EC2**, restart the worker so it has the `model_info` code, and turn on bench mode:
   ```bash
   sudo systemctl restart llm-worker
   bash ~/bench/worker/setup/bench_mode.sh on
   ```
2. **On your laptop**, open the SSH tunnel:
   ```
   ssh -N -L 8001:127.0.0.1:8000 tkelley@<ec2-host>
   ```
3. Go to **http://localhost:8001/docs**, open `POST /server/start`, click "Try it out", and send one body per model. Loading a new model replaces the previous one.

   ```json
   {"model_id": "smollm2-360m",       "file": "SmolLM2-360M-Instruct-Q8_0.gguf",  "ctx_size": 2048}
   {"model_id": "qwen2.5-0.5b",       "file": "qwen2.5-0.5b-instruct-q8_0.gguf",  "ctx_size": 2048}
   {"model_id": "lfm2.5-350m",        "file": "LFM2.5-350M-Q8_0.gguf",            "ctx_size": 2048}
   {"model_id": "granite-4.0-h-350m", "file": "granite-4.0-h-350m-Q8_0.gguf",     "ctx_size": 2048}
   {"model_id": "mamba-370m",         "file": "mamba-370m-hf.Q8_0.gguf",          "ctx_size": 2048}
   ```
   Which quantization you load doesn't matter here. The KV cache is stored in f16 whatever the weight format.
4. In each response, find `"model_info"` and copy these fields:

   | field | use in the formula |
   |---|---|
   | `n_layer` | total layers (right side of "attention layers / total") |
   | `kv_cache_layers` | attention layers (left side) |
   | `n_head_kv` | KV heads. A list means it varies by layer; the `0`s are non-attention layers. |
   | `n_embd_head_k` | `head_dim` |
   | `kv_cache_mib` | the real answer at ctx 2048, to check your formula against |
   | `recurrent_state_mib` | Mamba and the hybrids: their fixed-size memory |
   | `n_vocab` | also fills Experiment 1's table |

5. Work out your ctx 512 and 8192 predictions with the formula. Only after that, load one model again with `"ctx_size": 8192` to fill the "Measured at 8192" column.

If you lose the response, `GET /server/status` shows `model_info` again for whichever model is loaded. When you're done, call `POST /server/stop` and turn bench mode off.

## Without EC2

The same architecture numbers are on each model's Hugging Face page, in `config.json`. For example, see the Qwen file we just checked:
- `num_hidden_layers` → `n_layer`
- `num_key_value_heads` → `n_head_kv`
- `hidden_size / num_attention_heads` → `head_dim`

This works well for SmolLM2 and Qwen. For the hybrids it's harder, because you'd have to work out from the config which layers are attention. That's why loading through the worker is easier there. Either way, the measured `kv_cache_mib` values have to come from EC2.

### Prompt (21:19)

can you double check my formulas for the qwen and mamba models for experiment 2? this is what I used 


> *(pasted)*
> > 2*24*2048*2*64*2
> [1] 25165824
> > 9.53674e-7 * 25165824
> [1] 23.99999
> > 2*48*2048*2
> [1] 393216
> > 9.53674e-7 * 393216
> [1] 0.3749999
> >

from the following responses from benchmark:


> *(pasted)*
> {
>   "running": true,
>   "pid": 2257418,
>   "config": {
>     "model_id": "mamba-370m",
>     "file": "mamba-370m-hf.Q8_0.gguf",
>     "ctx_size": 2048,
>     "threads": 2,
>     "cache_type_k": "f16",
>     "cache_type_v": "f16",
>     "flash_attn": "auto",
>     "no_mmap": false
>   },
>   "load_time_s": 2.631,
>   "model_info": {
>     "file_type": "Q8_0",
>     "arch": "mamba",
>     "n_ctx_train": "1048576",
>     "n_embd": "1024",
>     "n_layer": "48",
>     "n_head": "0",
>     "n_head_kv": "0",
>     "n_embd_head_k": "0",
>     "ssm_d_inner": "2048",
>     "ssm_d_state": "16",
>     "model_params": "371.52 M",
>     "n_vocab": "50280",
>     "recurrent_state_mib": 7.12,
>     "recurrent_state_layers": 48,
>     "compute_buffer_mib": 30.16
>   },
>   "memory_kb": {
>     "VmHWM": 436220,
>     "VmRSS": 436220
>   }
> }


> *(pasted)*
> {
>   "running": true,
>   "pid": 2257550,
>   "config": {
>     "model_id": "qwen2.5-0.5b",
>     "file": "qwen2.5-0.5b-instruct-q8_0.gguf",
>     "ctx_size": 2048,
>     "threads": 2,
>     "cache_type_k": "f16",
>     "cache_type_v": "f16",
>     "flash_attn": "auto",
>     "no_mmap": false
>   },
>   "load_time_s": 5.514,
>   "model_info": {
>     "file_type": "Q8_0",
>     "arch": "qwen2",
>     "n_ctx_train": "32768",
>     "n_embd": "896",
>     "n_layer": "24",
>     "n_head": "14",
>     "n_head_kv": "2",
>     "n_embd_head_k": "64",
>     "model_params": "630.17 M",
>     "n_vocab": "151936",
>     "kv_cache_mib": 24,
>     "kv_cache_layers": 24,
>     "compute_buffer_mib": 39.27
>   },
>   "memory_kb": {
>     "VmHWM": 653980,
>     "VmRSS": 642296
>   }
> }

**Claude (21:19):**

Your Qwen formula is correct. The Mamba one isn't: Mamba has no KV cache, so its `kv_cache_mib` is 0 at every context size.

## Qwen2.5-0.5B: correct

`2 × 24 × 2048 × 2 × 64 × 2 = 25,165,824 bytes = 24 MiB`, and llama.cpp reported `kv_cache_mib: 24` exactly. Each number is in the right place:
- 2 for K and V
- 24 attention layers, from `kv_cache_layers`
- 2048 ctx
- 2 KV heads
- 64 head_dim
- 2 bytes per f16 number

One small tip: divide by `1024^2` (or `2^20`) instead of multiplying by `9.53674e-7`. That constant is rounded, which is why you got 23.99999 instead of exactly 24.

## Mamba-370M: should be 0

The response shows `n_head_kv: 0` and `n_embd_head_k: 0`, and has no `kv_cache_mib` field at all. Mamba has no attention layers, so it has no KV cache, whatever the context size. Your formula `2 × 48 × 2048 × 2` dropped the two zero terms. Put them back (`× 0 heads × 0 head_dim`) and the result is 0.

What Mamba keeps instead is `recurrent_state_mib: 7.12`: the running summary from the mechanism notes. It has no `ctx_size` term in it, so it's the same at ctx 512 and at 8192. If you want to check that number too, it's two pieces per layer, stored as 4-byte floats:
- **SSM state:** `ssm_d_inner × ssm_d_state × 4 B` = 2048 × 16 × 4 = 0.125 MiB
- **Conv state:** the last 3 inputs, for a short convolution with window 4: `3 × ssm_d_inner × 4 B` = 3 × 2048 × 4 ≈ 0.023 MiB

That's (0.125 + 0.0234) × 48 layers = **7.125 MiB**, which matches llama.cpp. Your 0.375 doesn't correspond to anything real.

So for the Experiment 2 table, put 0 for Mamba in all three ctx columns. It's worth adding a note that it carries a fixed 7.12 MiB of state instead. That contrast with Qwen growing from 6 to 96 MiB is the main point of the experiment, and it's a good answer to follow-up question 1.

**One more thing:** the Qwen response confirms `n_vocab: 151936`. So I updated your Experiment 1 table entry from "may show" to 151,936, with the 151,665 real tokens noted.

### Prompt (21:43)

where did I go wrong in the lfm model calculations?


> *(pasted)*
> > 2*16*512*8*64*2
> [1] 16777216
> > a*16777216
> [1] 15.99999


> *(pasted)*
> {
>   "running": true,
>   "pid": 2258209,
>   "config": {
>     "model_id": "lfm2.5-350m",
>     "file": "LFM2.5-350M-Q8_0.gguf",
>     "ctx_size": 512,
>     "threads": 2,
>     "cache_type_k": "f16",
>     "cache_type_v": "f16",
>     "flash_attn": "auto",
>     "no_mmap": false
>   },
>   "load_time_s": 2.294,
>   "model_info": {
>     "file_type": "Q8_0",
>     "arch": "lfm2",
>     "n_ctx_train": "128000",
>     "n_embd": "1024",
>     "n_layer": "16",
>     "n_head": "16",
>     "n_head_kv": "[0, 0, 8, 0, 0, 8, 0, 0, 8, 0, 8, 0, 8, 0, 8, 0]",
>     "n_embd_head_k": "64",
>     "model_params": "354.48 M",
>     "n_vocab": "65536",
>     "kv_cache_mib": 6,
>     "kv_cache_layers": 6,
>     "recurrent_state_mib": 0.08,
>     "recurrent_state_layers": 16,
>     "compute_buffer_mib": 37.52
>   },
>   "memory_kb": {
>     "VmHWM": 416756,
>     "VmRSS": 416756
>   }
> }

what to do for the n_head_kv number was unclear to me, should I have juyst used the number of non zero heads (6)? this still doesnt give the anticipated number (6MiB?)

**Claude (21:43):**

You put the total layer count where the attention layer count goes. The KV-head number of 8 was right.

## How to read the list

`n_head_kv` gives one entry per layer, 16 in total:

```
[0, 0, 8, 0, 0, 8, 0, 0, 8, 0, 8, 0, 8, 0, 8, 0]
       ↑        ↑        ↑     ↑     ↑     ↑
```

The list answers two separate questions:

| Question | How to read it | LFM2.5 |
|---|---|---|
| **How many attention layers?** | count the non-zero entries | **6** (matches `kv_cache_layers: 6`) |
| **How many KV heads per attention layer?** | the value of a non-zero entry | **8** |

The 0 entries are the convolution layers. They store no K/V, so they add nothing to the KV cache.

## Corrected calculation

```
2 × 6 × 512 × 8 × 64 × 2 = 6,291,456 bytes = 6 MiB
    ↑ attention layers (not 16)
```

That matches `kv_cache_mib: 6`. It also scales cleanly: 24 MiB at ctx 2048, the value already in your table, and 96 MiB at 8192.

## What went wrong in each version

- **Your original** (layers = 16, heads = 8): this counts K/V for all 16 layers, including 10 that don't have any. It gives 16 MiB.
- **Your guess** (heads = 6, layers still 16): the 6 went into the heads slot, not the layers slot. That gives 2 × 16 × 512 × 6 × 64 × 2 = 12 MiB.

## For Granite

Use the same rule for Granite. The table already says 4 of its 32 layers are attention. Take 4 as the layer count, and read the KV-head value from a non-zero entry in Granite's own `n_head_kv` list.

### Prompt (21:51)

ok can you check the table for experiment 2? I filled in the last column since this should be the reported  kv_cache_mib field?

should I do the follow up questions now or after the experiments are ran? (are they part of the predictions?)

**Claude (21:52):**

Your table checks out. Every prediction is right, and all four measured values match exactly:

| Model | Check | Result |
|---|---|---|
| SmolLM2-360M | 2 × 32 layers × 2048 × 5 KV heads × 64 × 2 B = 80 MiB | ✓ |
| Qwen2.5-0.5B | 24 MiB at 2048, from your earlier calculation | ✓ |
| LFM2.5-350M | 6 attention layers × 8 KV heads | ✓ |
| Granite-4.0-H-350M | 4 attention layers, 8 MiB at 2048 | ✓ |
| Mamba-370M | 0 at every size | ✓ |

All of them scale exactly 4× per step (512 → 2048 → 8192), because the cache grows in a straight line with context length.

Three things to tidy up:
1. **Fill in the "attention layers / total" column** for SmolLM2-360M (32 / 32) and Qwen (24 / 24). Both are pure transformers, so every layer is attention.
2. **The last column has to come from loading each model with `"ctx_size": 8192`** and reading `kv_cache_mib` from that response. If that's what you did, you're done. If you copied your predictions across, run the loads; that column is what makes it a measurement. For Mamba, put 0 or "n/a". At 8192 the response won't include `kv_cache_mib` at all.
3. **The note under the table is my wording pasted in.** That's fine as working notes. For the Findings page, rewrite it in your own words: graders look for your understanding, and the AI log already records what came from me.

## When to answer the follow-up questions

| Question | When | Why |
|---|---|---|
| **Exp 2 Q1:** which model runs out of memory first, and at what ctx? | **Now** | It's a prediction you can work out from your formula and the free-memory figure. |
| **Exp 2 Q2:** q8_0 cache | **Predict now, measure later** | It says "predict first". Write your number before you load the model. |
| **Exp 2 Q3:** why 6 of 16 attention layers is attractive | **Now** | Pure reasoning. Your table already has the evidence. |
| **Exp 1 Q2:** output layer size for Qwen | **Now** | Arithmetic from `n_embd` and `n_vocab`. You have both: 896 and 151,936. |
| **Exp 1 Q1 and Q3:** proportional? bytes/s ranking? | **After measuring** | Both need measured bytes/token. |

The general rule: if a question asks you to predict, or can be worked out from numbers you already have, answer it now. If it asks what happened, wait until you've measured.

For Exp 1 Q2, compare your answer against `model_params` in Qwen's response: 630.17 M, not the ~494M the question assumes. The gap is a clue about what llama.cpp counts that Hugging Face doesn't.


## 2026-12-06

### Prompt (19:28)

i've answered the follow up questions, please review my answers for correctness to see if I'm headed in the right direction. 

i'm also beginning the exercises from exercises.md I will do my best to complete all portions that contribute to my learning (have been valuable so far, but I'm slow). To help this, can you help provide more scaffolding so these portions can go by faster? prioritize the most valuable parts to my learning while making sure I take away the most important concepts from this

**Claude (19:29):**

Checking your follow-up answers and the exercise stubs. Next I'll tier the exercises by learning value and add scaffolding to the code.

**Claude (19:29):**

The answers are reviewed. Now I'll write the scaffolding, starting with the indexes and the R1 store.

**Claude (19:30):**

Next, runs.py: R2 scaffold, R3 and R5 complete, R4 steps.

**Claude (19:30):**

Next is R6, the join pipeline, with its stages laid out for you to fill in.

**Claude (19:30):**

Now the arena (A1–A5), written for you with read-check questions.

**Claude (19:31):**

Now the registry: Ex2 steps, Ex3 written, Ex4–6 scaffolds. I'm not touching your Ex1 code.

**Claude (19:31):**

Now I'll run the tests to confirm the written parts pass and the scaffolds fail cleanly.

**Claude (19:33):**

With the blanks filled in a throwaway copy, 47/49 tests pass. The only two failures are Ex2, which is entirely yours. Last, I'll add a fast-track guide to the top of EXERCISES.md.

**Claude (19:33):**

Your answers are on the right track, with two fixes needed in Exp 2 Q1. I've also added scaffolding to the backend exercises, and nothing is committed yet.

## Your follow-up answers

**Exp 1 Q2 (output layer): correct.** 896 × 151,936 = 136.1M, which is 27.6% of 494M. One extra step: llama.cpp reported `model_params: 630.17 M`, and 630 − 494 ≈ 136, exactly one more copy of that layer. Qwen uses the same table to read tokens in and to score tokens out. Hugging Face counts that table once; llama.cpp counts it twice. Either way, more than a quarter of the model exists just to handle the vocabulary. That's the cost side of Experiment 1.

**Exp 2 Q1 (which model runs out of memory first): right model, two mistakes in the arithmetic.**
1. You used SmolLM2-**135M**'s numbers (30 layers, 3 KV heads). The 360M has the numbers you used to get 80 MiB in your table. Redo it with those.
2. Not all 570 MB is free for the cache. The model's weights and the compute buffer are loaded first. Your Qwen response showed VmRSS ≈ 640 MB at ctx 2048, so check SmolLM2-360M's `memory_kb` too. The method:
   - cache budget = free memory − memory already used at a small ctx
   - KV cost per token = 2 × layers × KV heads × head_dim × 2 B
   - max ctx = budget ÷ cost per token

   Also compare that answer with `n_ctx_train`. A model can run out of memory before it reaches its trained context length, or the other way round.

**Exp 2 Q3 (why 6 attention layers out of 16 helps): right direction; make it specific with your own numbers.**
- At ctx 8192, LFM2.5's cache is 96 MiB and SmolLM2-360M's is 320 MiB, at about the same parameter count. That's 3.3× less memory.
- Each decode step also reads less cache, which links to 3b's speed difference.
- Remove "retain similar performance". We haven't shown that, and your own perplexity data marks LFM2.5 as suspect.
- Remove the frontier-model sentence. It's off-topic.
- The real trade-off: fewer attention layers mean less exact recall of tokens far back in the context.

**Still to do:**
- **Exp 2 Q2 (q8_0 cache):** predict now. Hint: q8_0 stores each block of 32 numbers as 32 one-byte values plus one 2-byte scale. Bytes per number?
- **Exp 1 Q1 and Q3:** these wait for measured bytes/token.
- Your prediction note ends with a stray "Qwen2.5-0.5B". Turn that into the sentence about which model might break the ranking.

## Scaffolding (backend)

The exercises are now in three tiers, explained in a new "Fast track" section at the top of [backend/EXERCISES.md](backend/EXERCISES.md). It also lists the 6 concepts to take away.

| Tier | Exercises | What's in the code |
|---|---|---|
| **You write** | Ex1 (in progress, untouched), Ex2, R4 | numbered steps in comments. `ModelUpdate` has 2 of its 8 fields done as a pattern. |
| **Fill in `___`** | Ex4, Ex5, Ex6, R1, R2, R6 | the structure is written; you replace 2–6 blanks each. R1 gives you the document design and asks you to explain it (Q1, Q2). |
| **Read** | Ex3, R3, R5, A1–A5 | written and passing, with a "Read-check" question in each |

I checked the scaffolds: with the blanks filled in a throwaway copy, 47/49 tests pass. The 2 failures are Ex2, which is entirely yours. In your real repo, 35 pass now, including all of the arena. Every remaining failure is an unfilled `___` or your own exercise.

The one plumbing change: I added the `results` and `matches` indexes in [db.py](backend/app/db.py).

**Order:** Ex1 → Ex2 → Ex4 → Ex5 → Ex6 → R1 → R2 → R4 → R6. Tell me when R1 and R2 pass. Then I can collect the sweep data on EC2 while you do R4/R6 and start the frontend.

**Frontend, when you get there:** F2 (live Runs page) and F3 (dashboard charts) are the most valuable, so I'll scaffold those as fill-ins. F1 (forms) and F4 (arena page) mostly repeat patterns, so I'll write them for you to read.

### Prompt (20:10)

can you please help with ex1? this is what I have so far (forgot the rest)

**Claude (20:10):**

You're close. The structure is right: look the model up, return a 404 if it's missing, convert it otherwise. Two lines need fixing, and one is worth making clearer.

**1. Line 135: `isinstance(doc, None)` raises a TypeError.**
`isinstance` needs a type as its second argument, like `isinstance(x, dict)`, and `None` is a value, not a type. To check for "nothing found", use Python's identity check:
```python
if doc is None:
```
Use `is` rather than `==` with `None`: there's only one `None` object, so the check asks "is this that object?"

**2. Line 137: `status.HTTP_404` doesn't exist.**
FastAPI's constants include the reason phrase, like `HTTP_409_CONFLICT` in `create_model`. The 404 one is `status.HTTP_404_NOT_FOUND`. Your editor's autocomplete on `status.HTTP_4` will list them.

**3. Line 134: write the filter as a dict.**
`find_one(model_id)` happens to work, because PyMongo treats a bare value as "match `_id`". But every other query you'll write in these exercises is a filter dict, and `create_model` stores the slug as `_id`. So write it the explicit way:
```python
doc = await db.models.find_one({"_id": model_id})
```

**Small cleanup:** the `raise` is indented 12 spaces, where the rest of the file uses 4 per level. Python accepts it, and `ruff format` will fix it. The blank line right after the `def` will also go.

Then check it:
```bash
.venv/Scripts/python -m pytest -q -k ex1
```

Before moving to Ex2, try `GET /api/models/does-not-exist` in `/docs` and look at the response body. You'll see your 404 message, which FastAPI turned into JSON for you.

### Prompt (20:16)

for some reason autocomplete is not working right now, can you show me how to fix this?
also not seeing the 404 message or how to find the GET /api/models/does-not-exist endpoint in UI

**Claude (20:16):**

Your Ex1 already works. Your server is running, and I called the endpoint just now:

```
GET http://localhost:8000/api/models/does-not-exist
→ HTTP 404  {"detail":"No match was found for Model 'does-not-exist'"}
```

## Finding it in `/docs`

The URL in my last message was the address you'd call, not the label `/docs` shows. Swagger lists routes by their pattern, so:

1. Open **http://localhost:8000/docs**.
2. Under **models**, click the row **`GET /api/models/{model_id}` Get Model**.
3. Click **Try it out** (top right of that panel).
4. Type `does-not-exist` in the **model_id** box, then click **Execute**.
5. Scroll down to **Server response**. You'll see code **404** and your message as JSON.

Or paste http://localhost:8000/api/models/does-not-exist straight into the browser's address bar. A GET is just visiting a URL.

## Fixing autocomplete

Pylance (the Python language extension) is installed. It most likely can't see your virtual environment, so it doesn't know what `fastapi` or `status` contain. The venv is in `backend/.venv`, one folder down from where you opened VS Code, so VS Code didn't find it on its own.

1. Press **Ctrl+Shift+P** and run **Python: Select Interpreter**.
2. Pick the entry showing **`.\backend\.venv\Scripts\python.exe`**. If it isn't listed, choose **Enter interpreter path…** and paste:
   ```
   C:\Users\Tengis\CSE5306\module7\cse3300fall2026-creative-project-tk-71421\backend\.venv\Scripts\python.exe
   ```
3. Wait a few seconds while Pylance re-indexes; the status bar at the bottom shows it working. Then type `status.HTTP_4` in a file to check that suggestions appear.

If it still doesn't work, press **Ctrl+Space** to ask for suggestions manually, or run **Developer: Reload Window** from Ctrl+Shift+P.

Then run `pytest -q -k ex1`, and on to Ex2.

### Prompt (20:54)

ultimately this project will need to be demo-ed in 5 mins to my professor and they will ask me various technical questions about the server architecture, the components that went into it, results, etc to make sure that I have a good understanding of what I did (essentially the items on the rubric/personal plan).

if I don't write the exercises and remaining parts by hand (taking far too long) what can I do to make sure that I am taking away the knowledge that this project is supposed to give me? The question and answer style I did for the experiment predictions was useful but apart from that I am open to ideas. lets brainstorm this

**Claude (20:55):**

Since you'll be graded on explaining the work rather than typing it, the goal is to be able to **explain, predict, and change** each part. The predictions worked because they made you commit to an answer before seeing it. Here are ideas built on that, roughly ordered by how much they help in a Q&A.

## Ideas

**1. Mock oral exam (highest value).** I play your professor. I ask rubric-based questions one at a time, follow up on weak spots ("why not just embed the results?", "what happens if the SSH tunnel drops mid-run?"), then grade your answer and fill gaps. We'd do several short rounds, and repeat the questions you missed in a later round. This is the closest thing to the real test.

**2. Trace one request end to end.** Follow a single benchmark run all the way through:
- React click → `POST /api/runs`
- FastAPI validates it → Mongo insert → 202
- background task → worker over the SSH tunnel → llama-server
- samples → `summarize` → results collection
- SSE events → the browser
- the dashboard's `$lookup`

You draw the diagram; I check it. That one trace covers most architecture questions, and the diagram also works as your opening demo slide.

**3. Teach-back for each component.** After I write a piece of code, you explain it in 3–5 sentences in your own words: what it does, why it's built that way, and one alternative. I mark what's missing or wrong. This is the Read-check questions, done in writing.

**4. Predict, then break it.** Before running a test or endpoint, predict the status code or output. Then break one thing on purpose and predict what fails:
- remove `$setOnInsert` and import twice
- make the run handler `await` the whole sweep
- delete an index
- flip the Elo vote order

This tests understanding in a way reading can't.

**5. "How would you change it?" drills.** Professors often ask this to check you didn't just copy the code. For example:
- "Add a filter by quant to the dashboard."
- "Store runs per user."
- "What breaks with two EC2 workers?"

You describe the change and which files it touches. No need to implement it.

**6. You own the results story.** The experiments and findings are the most personal part, and the most likely target of "what did you learn?" questions. Keep doing those by hand, the way you have been.

**7. Write and rehearse a timed demo script.** Five minutes goes fast. Write your own script: the problem, the architecture, a live run, the dashboard, one surprising finding. Then time a run-through. I can play the audience and interrupt with questions.

## How I'd combine them

With about a day left:

1. **I finish the remaining code** (scaffold blanks, R4, the frontend), so you spend your time understanding it rather than typing. Ex1 is done and you can still do Ex2. One hand-written PATCH is worth it.
2. **You draw the request trace (#2)** while I code. About 30 minutes, then I review it.
3. **Teach-back (#3) as each piece lands**, about 5 minutes each.
4. **Predict-and-break (#4) for 3–4 core ideas:** upsert, embed vs. reference, 202 + background task, SSE replay.
5. **Write up your experiment results (#6)** once the sweep data is in.
6. **Two or three mock exam rounds (#1)**, then a timed rehearsal (#7) the night before.

**On honesty:** the AI log records which code I wrote. If your professor asks, say so directly, then show you understand it, for example: "the runner plumbing was AI-written; here's how it works and why." That answer usually lands better than claiming you wrote everything, and these exercises are exactly what prepares you to give it.

Which of these appeal to you? Do you want to change the mix, or should I start finishing the code while you draw the trace?

### Prompt (20:58)

lets do ideas 1, 2 5, with 6 and 4 saved as optional if we still have time. 
turn this into a small plan and take care of the portions I don't need to worry about while I take a short break. Interview me if questions

**Claude (20:58):**

Starting the backend now, with the frontend in parallel. First I'll check what's available.

**Claude (20:58):**

The frontend is running in the background. Now I'll fill in the backend blanks plus Ex2 and R4.

**Claude (20:59):**

All 49 backend tests pass and lint is clean. Next I'll import the model lineup into your real database, since the running server has reloaded with the new code.

**Claude (21:00):**

The backend is finished. The frontend is still being written in the background; I'll report on it when it's done. Here's the plan for while you're on break and after.

## Plan

| # | What | Who | Status |
|---|---|---|---|
| 0 | Finish all code | me | **Backend done**: 49/49 tests pass, lint clean, your 8 models imported into the database. **Frontend** (all four pages): in progress. |
| 1 | **Request trace** (idea 2) | you, then I review | when you're back, about 30 min |
| 2 | **Collect sweep data** on EC2 | me, after one step from you | needs the tunnel. Can run while you do #1. |
| 3 | **Mock exam, round 1** (idea 1): architecture and components | together | about 30 min |
| 4 | **"How would you change it?" drills** (idea 5) | together | about 20 min |
| 5 | **Mock exam, round 2**: results and findings, plus the questions you missed in round 1 | together | after the data is in |
| 6 | *Optional:* write the findings yourself (idea 6), predict-and-break labs (idea 4) | you | if time allows |
| 7 | Wrap-up: README reflection, Creative Portion in RUBRIC.md, regenerate AI log, commit, bench mode off | you and me | evening |

## When you're back

**Step 1: start the sweep (2 minutes).** The tunnel is down, so I can't reach EC2. In a terminal:
```
ssh -N -L 8001:127.0.0.1:8000 tkelley@<ec2-host>
```
On EC2, check the credit balance is above about 80, then tell me. The collection takes about 40 minutes and runs on its own while you do step 2.

**Step 2: draw the request trace.** On paper or in any diagram tool, follow one benchmark run from the button click to the dashboard chart. For each arrow, write:
- **what moves**: HTTP request, a MongoDB document, SSE event, process launch
- **the protocol or port**: for example `:5173 → :8000`, or the SSH tunnel to `:8001`
- **which file handles it**

Start at the Runs page's "Start" button. End at a bar on the dashboard. You should pass through about 8 boxes. Don't look anything up for the first pass; then check yourself against the code and mark what you got wrong. Those marks show where to focus in the mock exam.

## Questions for you

1. **Commits:** about 530 lines of backend changes plus your experiment answers aren't committed yet. Should I commit them in grouped commits now, or wait until the frontend lands so it all goes in together?
2. **Mock exam format:** one question at a time where you answer before seeing the next one (closer to the real thing), or batches of 5 that you answer together (faster)?
3. **Your demo's highlight:** do you already know which result you want to show off, or should we pick it once the sweep data is in?

### Prompt (21:05)

<task-notification>
<task-id>af84e2a3cfb7f1281</task-id>
<tool-use-id>toolu_018CiNtRRFXiZnYyYpmRPRMN</tool-use-id>
<output-file>C:\Users\Tengis\AppData\Local\Temp\claude\9f87f899bd8ce569\68580f09-4f65-4667-986b-d348dc6781b0\tasks\af84e2a3cfb7f1281.output</output-file>
<status>completed</status>
<summary>Agent "Implement frontend F1–F4" finished</summary>
<note>A task-notification fires each time this agent stops with no live background children of its own. The user can send it another message and resume it, so the same task-id may notify more than once.</note>
<result>Frontend F1–F4 are done. Lint, Prettier check, `npm run build` and `npm run validate:html` all pass. Nothing committed, and nothing touched under `backend/` or `docs/`.

**Created:**
- `src/hooks/useApi.js`: ModelsPage's fetch pattern (effect, AbortController, `ignore` flag, derived `loading`) as a reusable hook with `reload()`.
- `src/components/ModelForm.jsx` (F1): controlled create/edit form. PATCH sends only the changed fields.
- `src/pages/RunsPage.module.scss`, `DashboardPage.module.scss`, `ArenaPage.module.scss`.
- `src/styles/_ui.scss`: shared global classes for panels, form fields, alerts, data tables and state badges.

**Changed:**
- `src/pages/ModelsPage.jsx` and `.module.scss` (F1): Add/Edit/Delete. The form is keyed with `key={editing?.id ?? 'new'}`, and `reloadCount` triggers the refetch.
- `src/pages/RunsPage.jsx` (F2):
  - sweep form that builds the `SweepSpec` body
  - live progress through `useEventStream`, with a progress bar and the current config
  - samples table with warm-ups greyed and flagged rows highlighted
  - Cancel button, stored per-config medians, and a past-runs list with a View button
- `src/pages/DashboardPage.jsx` (F3):
  - family filter and "Hide throttled/paging/swapping" toggle, both sent as query parameters
  - four charts from your runs: decode by model × quant, TTFT median vs p95, tok/s vs bytes/s, cost
  - two reference charts: perplexity vs speed (suspect rows skipped) and EC2 vs laptop GPU for tg128
  - each chart is a `&lt;figure&gt;` with a caption and a numbers table inside `&lt;details&gt;`
- `src/pages/ArenaPage.jsx` (F4):
  - prompt form with two pickers (chat models only)
  - one SSE stream feeding two `ResponsePane`s
  - optimistic vote with rollback, reveal after the vote, and a leaderboard refetched after each vote
- `src/styles/_tokens.scss`: added `--color-series-1..4` and `--color-warn-bg`, with light and dark values.
- `src/styles/main.scss`: now uses `ui`.

**Assumptions about the backend:**
- **Sample flags:** I used the flags the runner already attaches to each sample (`metrics.flags`), not separate thresholds in the frontend. The UI and the stored summaries therefore use the same rule.
- **Refetch after a run finishes:** the page requests `GET /runs/{id}?view=&lt;state&gt;`. The extra query parameter, which FastAPI ignores, just makes the request key change when the run ends, so the stored summaries are fetched once they exist.
- **Repeated measurements:** when a model/quant has been measured more than once, the dashboard plots the median of those configurations' medians.
- **Timestamps:** Mongo returns `created_at` without a time zone, so the Runs page adds `Z` before formatting it.
- **Live endpoints:** `/api/models`, `/api/runs`, `/api/results/summary` and `/api/arena/leaderboard` all return 200 on :8000.

**Not done or not verified:**
- I haven't clicked through any of this in a real browser.
- HTML validation covered the server-rendered initial state of each page only. The open ModelForm, the loaded charts and the live run/match views weren't validated.
- The build warns that the bundle is over 500 kB, mostly Recharts. It still builds. Lazy-loading the Dashboard route would remove the warning.</result>
<usage><subagent_tokens>230036</subagent_tokens><tool_uses>28</tool_uses><duration_ms>382955</duration_ms></usage>
</task-notification>

**Claude (21:05):**

The frontend is done too, so all the code for the project is now written. I checked it again myself: lint, formatting and the build all pass. The only warning is a large bundle, which is harmless (Recharts is big). Nothing is committed yet.

What was added:
- **Models page:** you can add, edit and delete models. Edit sends only the fields you changed.
- **Runs page:** start a sweep, see a live progress bar and samples, cancel a run, and browse past runs.
- **Dashboard:**
  - a family filter and a "hide throttled/paging/swapping" toggle
  - charts for decode speed, TTFT median vs. p95, tok/s vs. bytes/s, and cost
  - two charts from the reference data: perplexity vs. speed, and EC2 vs. laptop GPU
- **Arena:** blind side-by-side answers, voting, the reveal after the vote, and the leaderboard.

**Not checked yet:** nobody has clicked through the pages in a real browser, and the HTML validator only checked each page's initial state. Your dev server isn't running right now. Once you start it (`npm run dev` in `frontend/`), we'll do a quick click-through. Doing that together is also good demo practice.

Next steps are as in the plan: open the tunnel so I can start the sweep, then draw the request trace. The three questions from my last message are still open: commit now or later, the mock exam format, and your demo highlight.

### Prompt (23:26)

ssh tunnel is up; do I need to check ec2 credits in AWS console or can I do this on the EC2 machine itself?

make the grouped commits now; lets do questions in batches of 5 and determine the demo highlight once the sweep data lands.

dev server is running locally
how should I draw the request trace? on paper by hand or is there a better way to accomplish this?

**Claude (23:26):**

The tunnel works and the worker answers. Making the grouped commits now.

**Claude (23:26):**

I made 10 grouped commits: experiments docs, three backend feature commits (registry, runs, arena), an EXERCISES note, and five frontend commits (shared pieces plus one per page). Nothing is pushed; say when you want that.

## Checking credits: use the AWS console

The credit balance is tracked by AWS outside your instance. The machine itself can't see it unless the AWS CLI is set up with credentials, and it isn't. To check:

1. Open the **EC2 console** → **Instances** → select your instance.
2. Open the **Monitoring** tab and find the **CPU credit balance** graph. The newest point can be 5–10 minutes behind.
3. If you can't see it, open **CloudWatch** → Metrics → EC2 → Per-Instance Metrics, and look for `CPUCreditBalance` for your instance ID.

**Rule of thumb:** above about 80 is enough for the full sweep (~78 credits). Between about 40 and 80, I can run a shorter plan. While you're there, check the **credit specification** I mentioned before: Actions → Instance settings → Change credit specification. If it says "unlimited", running out costs money instead of slowing the instance down.

Tell me the number and I'll start the sweep. Bench mode should still be on from before.

## Drawing the request trace

**Do the first pass by hand on paper.** Drawing from memory is the point, because recalling it is what makes it stick, and paper is fastest for boxes and arrows. When you're done, **take a photo and paste it here**; I can read images.

For each arrow, label three things:
1. **what moves**: an HTTP request, a MongoDB document, an SSE event, a process launch
2. **where it goes**: a port or link, like `:5173 → :8000` or the SSH tunnel
3. **which file handles it**

After I review it, I'll turn your corrected version into a clean diagram (Mermaid) for the README and the demo. The content stays yours.

**Optional demo check while the sweep runs:** the Runs page at http://localhost:5173 will show the sweep's progress live. That's a good first click-through of the new frontend.

### Prompt (23:47)

CPU credit balance for the instance is at 288 currently; credit specification for the instance is standard (via Instance summary for <instance-id> (CSE5306)  )

how doI go through the sweep's progress live?

**Claude (23:47):**

288 credits is a full balance, and the "standard" setting means it can't cost money. Starting the sweep now.

**Claude (23:47):**

The sweep is running: 34 runs, about 40 minutes, about 78 of your 288 credits. The first run (GPT-2, comparing quantizations) has already started. I'll tell you when it's finished.

## Watching it live

**In the app:**
1. Open **http://localhost:5173** and click **Runs** in the navigation.
2. The current run is at the top of the list of past runs, with state `running`. Click its **View** button.
3. You'll see a progress bar, the configuration being measured, and a samples table that fills in one row per generation. Warm-up rows are greyed out, and throttled rows would be highlighted.
4. Each run lasts 30 seconds to 2.5 minutes, then the script starts the next one. Click **View** on the newest run to follow along.

**See the event stream itself (useful for the demo Q&A):** open DevTools (F12) → **Network** tab → click the request ending in `/events` → open the **EventStream** sub-tab. Each `status`, `sample` and `config_done` message appears as the server pushes it. That's Server-Sent Events: one HTTP response kept open, with the server writing to it whenever there's news.

**Or in a terminal**, raw:
```
curl -N http://localhost:8000/api/runs/<run id>/events
```
Get the id from the Runs page, or from http://localhost:8000/api/runs.

## Write two predictions before you look

The sweep also measures two experiments that don't have predictions yet. Write these before you look at those runs or the dashboard:
- **Exp 2 Q2:** what `kv_cache_mib` will be with a `q8_0` cache. The hint from before: 32 values stored in 34 bytes.
- **Exp 4:** the decode speedup from 1 thread to 2. The cache and thread runs come last in the sweep, about 30 minutes from now, so you have time.

Meanwhile, work on the request trace on paper and paste a photo when it's ready.


## 2026-12-07

### Prompt (00:23)

can you give me more step by step directions for someone new to this for the request trace? am I using the mermaid diagram of the system architecture from the rubric to see what goes where? I don't know the port numbers or filenames that are responsible for what yet; so a primer or summary/explanation for this is appreciated

**Claude (00:24):**

Yes, start from that diagram in [RUBRIC.md](RUBRIC.md#L90). Its four boxes (React UI, FastAPI, MongoDB, and worker + llama-server on EC2) are the main stops. Your trace adds detail: the order things happen in, what travels along each arrow, and which file does the work. Below is a primer, then step-by-step drawing instructions.

## Primer: the pieces

**Four networking ideas first:**
- **Port:** a numbered door on a machine. One machine runs several servers, each listening on its own port, so `localhost:8000` and `localhost:5173` are different programs on your laptop.
- **localhost / 127.0.0.1:** "this same machine". A server bound to 127.0.0.1 accepts connections only from its own machine, never from the internet. That's why the EC2 worker is safe.
- **Proxy:** a middleman that forwards requests. The React dev server forwards anything starting with `/api` to FastAPI, so the browser only ever talks to one address.
- **SSH tunnel:** your `ssh -N -L 8001:127.0.0.1:8000 ...` command. Anything sent to port 8001 on your laptop travels encrypted over SSH and comes out at port 8000 on EC2, as if it were a local call there. The backend thinks the worker is on your laptop.

**The boxes**, from your browser to the model:

| # | Box | Where | Port | Job |
|---|---|---|---|---|
| 1 | **Browser** (React app) | laptop | n/a | shows the pages, sends requests |
| 2 | **Vite dev server** | laptop | **5173** | serves the React files; proxies `/api/*` to 8000 |
| 3 | **FastAPI backend** (uvicorn) | laptop | **8000** | validates requests, talks to MongoDB, runs benchmarks in the background |
| 4 | **MongoDB** (Docker) | laptop | **27017** | stores models, runs, results, matches |
| 5 | **SSH tunnel** | laptop → EC2 | laptop **8001** → EC2 **8000** | carries backend ↔ worker traffic |
| 6 | **Worker** (FastAPI) | EC2 | **8000** (127.0.0.1 only) | starts and stops llama-server, times each generation, reads memory and CPU stats |
| 7 | **llama-server** (llama.cpp) | EC2 | **8081** (127.0.0.1 only) | loads the GGUF file and generates tokens |

**Files you'll label arrows with:**

| Where | File | Role in the trace |
|---|---|---|
| frontend | [src/pages/RunsPage.jsx](frontend/src/pages/RunsPage.jsx) | the Start button and the live progress view |
| | [src/api/client.js](frontend/src/api/client.js) | `api.post(...)`: sends the HTTP request |
| | [src/api/events.js](frontend/src/api/events.js) | `useEventStream`: listens for live events |
| | [vite.config.js](frontend/vite.config.js) | the `/api` proxy rule |
| | [src/pages/DashboardPage.jsx](frontend/src/pages/DashboardPage.jsx) | fetches the summary and draws the charts |
| backend | [app/routers/runs.py](backend/app/routers/runs.py) | `POST /api/runs`, `GET /api/runs/{id}/events` |
| | [app/bench/sweep.py](backend/app/bench/sweep.py) | `expand_sweep`: one request becomes N configurations |
| | [app/bench/runner.py](backend/app/bench/runner.py) | the background task that executes the configurations |
| | [app/worker_client.py](backend/app/worker_client.py) | the backend's "phone" to the worker, via port 8001 |
| | [app/bench/stats.py](backend/app/bench/stats.py) | samples → median, p95, flags, cost |
| | [app/bench/store.py](backend/app/bench/store.py) | writes `runs` and `results` documents to MongoDB |
| | [app/bench/events.py](backend/app/bench/events.py) | the broker that pushes events to the browser (SSE) |
| | [app/routers/results.py](backend/app/routers/results.py) | the `$lookup` summary the dashboard reads |
| EC2 | [worker/app/main.py](worker/app/main.py) | worker routes: `/server/start`, `/generate` |
| | [worker/app/llama.py](worker/app/llama.py) | launches the llama-server process with its flags |

## Drawing it, step by step

**1. Set up the page (2 min).** Draw two large regions: **Laptop** on the left and **EC2** on the right. Put boxes 1–4 in Laptop and boxes 6–7 in EC2. Draw the tunnel (5) as a pipe crossing between them. Write the port number in the corner of each box.

**2. Draw the story in four phases.** Number your arrows 1, 2, 3, … in order. Label each one with: **what moves → which file handles it.** Here's the story in plain words; your job is to turn each sentence into arrows using the tables above.

- **Phase A, starting a run** (about 5 arrows): You click Start. The browser sends a request to the dev server, which passes it to the backend. The backend checks the model exists, splits the sweep into configurations, saves a "queued" run document, hands the work to a background task, and *immediately* replies "202 Accepted, here's your run id".
  - *Think about:* why does the reply come back before any measuring happens?
- **Phase B, measuring** (about 6 arrows, in a loop): The background task asks the worker, through the tunnel, to start llama-server with the right model file. Then it asks for generations, one warm-up and five timed. The worker relays each to llama-server and streams tokens back with timings. After each configuration, the backend computes statistics and saves a result document.
  - *Think about:* which arrows repeat, and how many times per configuration?
- **Phase C, live progress** (about 3 arrows): While Phase B runs, the Runs page opens a long-lived connection to the backend's events endpoint. Every time the runner finishes a sample, the server pushes an event down that open connection, and the progress bar moves.
  - *Think about:* this arrow points the *opposite* way from normal requests. Who starts the connection, and who sends the data?
- **Phase D, the dashboard** (about 3 arrows): The dashboard requests the summary. The backend runs an aggregation that joins results with models, and returns rows. React turns them into charts.
  - *Think about:* does Phase D touch EC2 at all?

**3. Check yourself against the live system (15 min).** This is the best part, because you can watch your arrows happen:
- **Browser DevTools → Network tab** on the Runs page and the dashboard: each row is one of your browser → backend arrows. Click one to see its URL, status code (look for the 202) and response.
- **The terminal running uvicorn**: each `POST /api/runs` and `GET /api/...` line is a request arriving at the backend.
- **The terminal running the sweep script**: it's a client too, doing Phase A in a loop. Is it a browser? Does that matter to the backend?

Then mark in a different colour whatever you got wrong or missed. Those marks are our first mock exam topics.

Aim for about 15–20 arrows. It doesn't have to be neat. When you're done, paste a photo and I'll review it.

### Prompt (00:29)

<task-notification>
<task-id>bnsl2plof</task-id>
<tool-use-id>toolu_01U5qALeFf7oeks55Dd9jUnh</tool-use-id>
<output-file>C:\Users\Tengis\AppData\Local\Temp\claude\9f87f899bd8ce569\68580f09-4f65-4667-986b-d348dc6781b0\tasks\bnsl2plof.output</output-file>
<status>completed</status>
<summary>Background command "cd "c:/Users/Tengis/CSE5306/module7/cse3300fall2026-creative-project-tk-71421" &amp;&amp; backend/.venv/Scripts/python -u tools/collect_sweeps.py &gt; "C:/Users/Tengis/AppData/Local/Temp/claude/9f87f899bd8ce569/68580f09-4f65-4667-986b-d348dc6781b0/scratchpad/sweep.log" 2&gt;&amp;1" completed (exit code 0)</summary>
</task-notification>

**Claude (00:29):**

The sweep finished: 34/34 runs, 80 configurations measured. But 27 of the 80 are flagged, which is more than expected, so I'm checking why before you rely on them.

**Claude (00:30):**

All 34 runs finished: 80 configurations measured, with no errors and no failed runs. The data is in MongoDB and the dashboard can show it now.

The 27 flagged configurations aren't a problem with the data. I checked them:

- **Each one has exactly one bad sample out of five.** That's because a configuration is flagged if *any* of its samples is flagged, which is deliberately strict.
- **The bad sample is spread across positions 0–4**, so it isn't a warm-up effect. The causes:
  - "throttled" (14): the hypervisor took CPU time away, up to 15% steal.
  - "paging" (12): model weights were evicted from RAM and had to be re-read from disk. That's the 1 GiB limit at work.
  - "swapping" (1).

  It isn't credit throttling: you had a full balance in standard mode.
- **The flags caught real slowdowns.** The flagged samples were up to 33% slower than their configuration's median, which is what the flags are meant to detect.
- **The medians are still trustworthy.** The median of five values ignores one outlier completely, which is exactly why we report medians.

This is a good **demo and Q&A point**: on a shared 1 GiB instance, about 1 in 30 samples gets disturbed by a neighbour or by memory pressure. The system detects that, and reporting the median absorbs it. Try the dashboard's "Hide throttled/paging/swapping" toggle and you'll see a third of the configurations disappear. That raises a question worth having an answer to: is "flag the whole configuration if one sample is bad" the right rule, or should it be "2 or more out of 5"?

**Two predictions to write before you open the dashboard**, since that data now exists:
- **Exp 2 Q2:** `kv_cache_mib` with a q8_0 cache
- **Exp 4:** the decode speedup from 1 to 2 threads

After that, carry on with the request trace and paste a photo when it's ready. Then we start mock exam batch 1.

**Don't turn bench mode off yet:** we still want to try an arena match during the click-through.

### Prompt (01:14)

lets try an arena match and then mock exam batch 1

**Claude (01:14):**

I'll run one quick match through the API first, so your attempt in the UI doesn't hit a surprise.

**Claude (01:14):**

The arena works end to end on EC2. My test match was SmolLM2-135M vs Qwen2.5-0.5B, asked "why is the sky blue?" in one sentence:
- **A (SmolLM2-135M):** a correct answer about scattering, but cut off at the 64-token limit I set.
- **B (Qwen2.5-0.5B):** "it reflects sunlight", which is wrong, from the model nearly 4× bigger.

Size isn't everything; that's a nice anecdote for the demo. I left that match unvoted so it doesn't skew your leaderboard.

## Your arena match

1. Open **http://localhost:5173**, then go to **Arena**.
2. Write a prompt. Something with a checkable answer works best, like a short reasoning question or "explain X in two sentences".
3. Pick two models. Only chat models are offered. A fair pairing: **SmolLM2-360M vs LFM2.5-350M**, the same size but different architectures (pure attention vs. hybrid).
4. Click start. Watch **side A answer first, then side B**. Keep the answers' metrics in mind for later.
5. Vote, then look at the **reveal** and the **leaderboard** below it.

While it runs, think about this; it may come up in a later batch: **why do the sides answer one after the other instead of at the same time?**

---

## Mock exam: batch 1 (architecture and components)

Answer all five in your own words, as you would out loud to your professor. Aim for 2–4 sentences each, and don't look at the code first. If you don't know, write your best guess and mark it "guess". That's useful to me too.

1. **Walk me through it:** what happens between clicking **Start** on the Runs page and the first sample appearing on screen? Name the components the request passes through.

2. `POST /api/runs` returns **202 Accepted** right away instead of waiting and returning the results. **Why?** What would go wrong if the handler waited for the whole sweep to finish?

3. The worker on EC2 only listens on **127.0.0.1**. **Why that choice, and how does your laptop reach it anyway?**

4. In MongoDB, a model's variants are **embedded** inside the model document, but benchmark results are in a **separate `results` collection**. **Why the different choice?**

5. While a run is going, the Runs page updates live. **How does the browser get those updates, and why not just have React ask `GET /api/runs/{id}` every second?**

After you answer, I'll grade each one (solid / partial / missing), fill any gaps, and add the weak spots to batch 2.

### Prompt (01:37)

in terms of work to be done for the rubric, are we at atleast 100 points as is?

**Claude (01:37):**

No, not as it stands. I'd estimate about **70–75 points are secure right now**. Reaching 100 is realistic today: most of the gap is one write-up plus a few hours of fixes I can make.

## Where each section stands

| Section | Pts | Status |
|---|---:|---|
| Rubric | 5 | ✅ approved |
| Frameworks (FastAPI, React, MongoDB) | 30 | ✅ all used. This is where the Q&A matters most. |
| **Registry** | 5 | ⚠️ ~3. Create/edit/list/delete works, but **file sizes are empty** (the import skipped them) and **no tokenizer profiles have been measured yet**. There's also no button in the UI to trigger the measurement. |
| Worker | 5 | ✅ |
| Runner | 10 | ✅ sweeps from the UI, warm-up + 5 repeats, median and p95, live SSE |
| **Dashboard** | 10 | ⚠️ ~6–7. The rubric says it "groups results by architecture **and by setting**" and shows "**prefill speed**". Prefill has no chart, and there are no charts for the context, thread or KV-cache sweeps, although that data exists. |
| Arena | 5 | ✅ verified end to end on EC2 |
| Best Practices: formatting | 3 | ✅ ruff, ESLint and Prettier are clean |
| **Best Practices: HTML validator** | 2 | ⚠️ only the empty page shell has been validated, not the pages as rendered with data |
| Styling | 5 | ✅ probably. SCSS throughout and responsive, but no one has looked at it at phone width yet. |
| **Creative Portion** | 20 | ❌ **0 until it's written.** The section in RUBRIC.md is still blank. |

## The Creative Portion: you already built enough

These are all done and working. They just need to be listed in RUBRIC.md with point values (capped at 20 total). The values are my suggestion:

| Feature | Suggested pts |
|---|---:|
| **Quality vs. speed:** perplexity per quantization, charted against decode speed | 5 |
| **Validation against llama-bench:** baseline for all 21 model files, shown as reference charts | 4 |
| **Constraint-aware results:** throttled/paging/swapping flags with a "hide flagged" filter | 3 |
| **Laptop GPU vs. EC2 CPU** comparison | 3 |
| **Elo ratings** in the arena (beyond a simple vote count) | 2 |
| **Predict-then-measure findings** (your experiments write-ups) | 3–5 |

That adds up to 20–22. The findings item is stronger if it's visible in the app. A simple Findings page showing your predictions next to the measured results would take me about 30 minutes.

## My suggested order (about 2.5 hours of my time, in parallel with your exam prep)

1. **Registry:** fill in file sizes from EC2, add a "Measure tokenizer" button, and measure all 8 models. About 20 min, plus about 5 min of EC2 time.
2. **Dashboard:** add a prefill chart and "by setting" charts for context length, threads and KV cache. About 45 min.
3. **HTML validation** of every page as rendered with data, plus a check at phone width. About 20 min.
4. **Creative Portion:** I draft the table above into RUBRIC.md, and you edit it so it's yours. About 15 min.
5. *Optional:* the Findings page. About 30 min.

Shall I start on 1–4 now, while you do the arena match and mock exam batch 1? Also tell me whether you want the Findings page (5).

### Prompt (01:39)

complete 1-4 and also include a findings page as well

**Claude (01:40):**

Starting now. The dashboard and the Findings page are independent frontend work, so I'll hand each to a background agent and do the registry myself.

**Claude (01:40):**

Both agents are running. Now the registry: file sizes first.

**Claude (01:40):**

File sizes are filled in. Now measuring the tokenizer profiles on EC2, one model at a time.

**Claude (01:41):**

All 8 tokenizer profiles are measured. Next, a "Measure" button on the Models page.

**Claude (01:41):**

The dashboard is done. Checking which file Prettier flagged:

**Claude (01:41):**

That one is the Findings agent's file, which it's still working on. While it finishes, I'll draft the Creative Portion in RUBRIC.md.

**Claude (01:42):**

I'm preparing the rendered-page validation: headless Edge loads each page with real data, then the HTML is checked.

**Claude (01:43):**

All four rendered pages pass `html-validate` with live data. Now checking the layout at phone width with screenshots:

**Claude (01:45):**

The charts draw correctly, and no page scrolls sideways at iPhone width. Last check: validate all five pages as rendered, after their data has loaded.

**Claude (01:46):**

All five items are done, and every gap from my rubric estimate is closed except the Creative wording, which still needs your edit. I checked everything after the changes: 49/49 backend tests pass, lint, formatting and the build are clean, and all five pages pass the HTML validator after their data has loaded. Nothing from this round is committed yet.

| # | Item | What changed |
|---|---|---|
| 1 | **Registry** | Import now fills in file sizes from EC2. All 8 models have a measured tokenizer profile. Each row on the Models page has a **Measure / Re-measure** button. |
| 2 | **Dashboard** | Added three things: a **by-architecture** chart (decode, prefill and bytes/s per family), a **prefill speed** chart, and a **setting explorer**. The explorer charts any metric (peak RAM, decode, prefill, TTFT, bytes/s) against one setting (context length, threads, KV cache, quantization or prompt), with one line or bar group per model. It opens on peak RAM vs. context length. |
| 3 | **HTML and responsive** | All five pages pass `html-validate` after loading real data, and none scrolls sideways at iPhone width (the nav becomes a Menu button). I also checked that the charts actually draw. Bonus: the app switches to a light theme when the phone prefers light. |
| 4 | **Creative Portion** | Drafted in [RUBRIC.md](RUBRIC.md#L47): six items totalling 22 points against the 20 cap, so 2 points of buffer. |
| 5 | **Findings page** | `/findings` shows each experiment's mechanism, your prediction and the measured value side by side, pulled live from the database. |

## What you need to do

1. **Write your two pending predictions before opening the Findings page.** These are Exp 2 Q2 (the q8_0 cache) and Exp 4 (threads). The page now shows both measured values, so it would spoil them. Put them in `docs/experiments.md` and in [frontend/src/data/findings.js](frontend/src/data/findings.js), where they're `null` and show "Prediction pending".
2. **Fill in each "What I learned" entry** in the same file. They currently say "To be written". This is the part graders will see as yours, and it doubles as practice for the Q&A.
3. **Edit the Creative Portion** in RUBRIC.md so it reads in your words.

## Two results worth knowing before the Q&A

- **Experiment 1 went your way, with a twist.** With ties counted, your ranking was right. But Qwen's 152k vocabulary measured exactly the same bytes/token as Granite's 100k (4.21), and SmolLM2 and Mamba tied at 3.81. Ask yourself why a much bigger vocabulary bought nothing extra on this text.
- **Experiment 2 matched your formula exactly**, for all 15 predictions. Peak RAM grew less than the KV cache did for some models; that's a good "why?" question for batch 2.

**Commit:** should I commit this round as grouped commits now? I'd do three: registry, dashboard, and the Findings page plus the RUBRIC draft.

Mock exam batch 1 (five questions) is in my earlier message, whenever you're ready.

### Prompt (01:51)

1) clicking start initiates a request that is sent to the backend, validates the model exists, then queues a run to be sent to the benchmark worker over ssh tunnel/proxy. A run ID is returned in the meantime and the run completes in the backround as the benchmark worker queries the llama-server for results that are sent back via ssh tunnel and metrics are then stored in mongoDB and aggregated to then be rendered as plots in the dashboard

2) POST apo/runs returns accepted immediately so the UI doesn't hang on waiting for the results to come back in the foreground. Sending this to a background process lets the UI operate async so the user can still use the app as they like. If the handler had to wait the whole time the app would be frozen until the entire sweep finished

3) The worker only listens on local host as a security measure so EC2 only listens to ports originating from itself (localhost). my local laptop accomplishes communication with the EC2 by ssh tunneling/proxying from port 8001 to the EC2's port 8000 mimicing local traffic that came from within EC2

4) this normalized data schema helps reduce duplication and allows for a smaller footprint in the docker container. It also allows for easier aggregation and joins for populating the dashboard (guess?)

5) The browser gets these updates by the server posting a new value to the events endpoint via a persistent connection. Everytime a sample finishes in the runner, the server pushes a new event that the runs page in the browser consumes and updates accordingly. This is more efficient than just querying every second to limit network traffic only when strictly necessary which keeps the app more lightweight (partial guess)

**Claude (01:52):**

Good first round. Two answers are solid, two are partial, and one needs rework. Here's each with a grade, what to add, and a model answer you could say out loud.

## Grades

**1. The path from Start to the first sample: partial.**
You have the big picture: background run, run id returned, worker, tunnel, MongoDB. Three corrections:
- **You skipped the actual question.** It asked how the *first sample appears on screen*, and that's SSE, not the dashboard. The dashboard is a separate request, made later.
- **"SSH tunnel/proxy" mixes up two different things.** The **Vite proxy** carries browser → backend traffic, on your laptop (:5173 → :8000). The **SSH tunnel** carries backend → worker traffic (:8001 → EC2 :8000).
- **Missing steps:** the sweep is split into configurations (`expand_sweep`), and a `queued` run document is inserted *before* the background task starts.

> *Model answer:* "The Runs page POSTs to `/api/runs`. Vite's proxy forwards it to FastAPI on :8000. FastAPI validates the body, checks the model exists, expands the sweep into configurations, inserts a queued run document in MongoDB, starts a background task, and returns 202 with the run id. The page then opens an SSE connection to `/api/runs/{id}/events`. The background task calls the worker through the SSH tunnel, the worker starts llama-server with the right file, and each timed generation's metrics come back. The runner publishes a `sample` event, and it arrives on the open SSE connection. That's when the row appears."

**2. 202 Accepted: solid.**
One refinement. The browser tab wouldn't actually freeze, because `fetch` is async. The real problems are these:
- **The HTTP request would stay open for about 40 minutes.** Proxies and browsers time out long before that.
- **Closing the tab would abandon the request.**
- **You'd see no progress at all until the very end.**

202 means "accepted for processing, not done yet; here's an id to track it."

**3. Listening on localhost: solid.**
To sharpen it:
- The worker is bound to 127.0.0.1, so it only accepts connections from its own machine. The only port open to the internet is SSH (22).
- SSH brings key-based login and encryption for free.
- llama-server is locked down the same way, on 127.0.0.1:8081. Only the worker talks to it.

**4. Embedded variants vs. a separate `results` collection: needs rework.**
Storage footprint isn't the reason; the samples are stored either way. The rule of thumb:
- **Embed** when the data is small, has a bounded size, and is always read together with its parent.
- **Reference** (a separate collection) when it can grow without limit, or gets queried on its own.

Applying it:
- **Variants:** 2–4 per model, tiny, never shown without their model. So embed.
- **Results:** each holds every timed sample, and a run can have many configurations. A MongoDB document is capped at **16 MB**. The dashboard queries results across *all* runs, which is easy with a collection plus an index. Each result is also inserted as soon as its configuration finishes, rather than rewriting a growing run document. So reference.

**5. Live updates: partial, leaning solid.**
The idea is right, but the direction is backwards. The server doesn't "post to the events endpoint". The **browser** opens `GET /api/runs/{id}/events` (with `EventSource`). The server keeps that one response open and writes `text/event-stream` messages into it. That's Server-Sent Events.

Why not poll every second?
- Polling adds up to a second of delay.
- It makes requests and database reads even when nothing changed.

Why SSE rather than WebSockets? Updates only flow one way, server to browser. SSE is plain HTTP and passes through the Vite proxy unchanged.

**Weak spots carried into batch 2:** proxy vs. tunnel, embed vs. reference, and what happens on the React side when events arrive.

---

## Batch 2

1. Your setup has two forwarders: the **Vite proxy** and the **SSH tunnel**. What does each one connect, and why do you need both?
2. An arena match is stored as **one document**, with both answers embedded. Using the embed/reference rule, why is embedding fine there when it wasn't for benchmark results?
3. On the Runs page, an SSE `sample` event arrives. What happens in React from there: what is **state**, and why does the table update? And what does the **effect cleanup** do if you navigate to another page mid-run?
4. On the t3.micro, **Q8_0 decoded as fast as or faster than Q4_K_M** for the small models, even though Q4_K_M files are smaller. Explain why. (Experiment 3a; you read the hint, so this time put it in your own words.)
5. Why does the system report the **median and p95** instead of the mean? Using what we found in the sweep, what did the flags tell you about the 27 flagged configurations?

Also, should I commit this round (registry, dashboard, the Findings page plus RUBRIC draft) as three grouped commits?

### Prompt (01:55)

commit grouped files and push when ready

**Claude (01:55):**

Four commits are made. Your branch is now 14 commits ahead of GitHub, counting the 10 from earlier. Pushing:

**Claude (01:55):**

I committed the four groups and pushed everything to GitHub: `main` is up to date with `origin`. That covers 14 commits in total, the 10 from earlier plus these four:
- registry: file sizes on import and the tokenizer Measure button
- dashboard: architecture, prefill and setting-explorer charts
- Findings page
- the Creative Portion draft in RUBRIC.md

As before, no AI attribution lines were added to the commit messages.

Before you submit, these are still left:
1. The two pending predictions and the "What I learned" notes in [findings.js](frontend/src/data/findings.js) and `docs/experiments.md`. Write the predictions before you open the Findings page.
2. Rewrite the Creative Portion in your own words, plus the README reflection.
3. Regenerate the AI log (`python tools/export_ai_log.py`), commit it and push. I'll do that once you're done with the rest, so it includes everything.
4. Turn bench mode off on EC2 after the demo.

Mock exam batch 2 is in my last message, whenever you're ready.

### Prompt (02:08)

add a todo reminder to help me prepare a list of talking points for this demo. I anticipate it will largely be led by me and a few questions will be asked at the end

**Claude (02:09):**

I saved the reminder to my project notes, so it will carry over even if this conversation gets summarised or you start a new session.

The plan is to build the talking points right after mock exam batch 2, so they cover the spots you were unsure about in batch 1:
- the Vite proxy vs. the SSH tunnel
- when to embed data vs. reference it
- which way SSE flows

Since you'll be leading for about 5 minutes and taking a few questions at the end, I'll set it up as:
1. **A timed outline of the walkthrough**, roughly: the problem → architecture → a live run → dashboard → one surprising finding → the Creative items.
2. **A map from each rubric item to the moment in the demo that shows it**, so nothing worth points gets skipped.
3. **A short list of likely end questions**, with one-line answers in your own words.

Batch 2's five questions are in my earlier message whenever you want to start.

### Prompt (02:12)

also remind me what all is remaning to be finished for this repo before it is submission ready?

**Claude (02:12):**

All the code is finished and pushed. What's left is your written work, the AI log, and demo prep. In priority order:

## Required for submission (your writing)

| # | Item | Where | Time |
|---|---|---|---|
| 1 | **Two pending predictions**: Exp 2 Q2 (q8_0 cache) and Exp 4 (threads). Write them **before** opening the Findings page. | `docs/experiments.md` and [findings.js](frontend/src/data/findings.js) (`prediction: null`, lines 78 and 110) | 10 min |
| 2 | **"What I learned" notes**: 7 entries, 2–4 sentences each, in your words. The Findings page (5 creative pts) depends on these. | [findings.js](frontend/src/data/findings.js) (`learned: null`) | 45 min |
| 3 | **Experiment 3 explanations** (3a, 3b, 3c are still "Your explanation:" blanks), plus the follow-ups that the data now answers: Exp 1 Q1 and Q3, and the fix to Exp 2 Q1. | `docs/experiments.md`; copy the gist into findings.js | 30 min |
| 4 | **README AI Reflection**: all three sections (Before / During / After) are unanswered, about 11 questions. | [README.md](README.md#L62) | 30–45 min |
| 5 | **Creative Portion in your own words**: edit my draft. | [RUBRIC.md](RUBRIC.md#L47) | 10 min |

## Final steps (me, once 1–5 are done)

6. **Regenerate the AI log** (last generated 12/4), so it covers this whole session.
7. **Final commit and push**, then a last check: tests, lint, build, HTML validation.

## Demo prep (together)

8. Mock exam batch 2 (it's waiting for your answers), then the **talking points** we just saved as a to-do.
9. **A start-up checklist for demo day**, so nothing fails live:
   - Docker (MongoDB)
   - uvicorn
   - `npm run dev`
   - the SSH tunnel
   - bench mode on

   Plus one timed rehearsal.

## After the demo

10. Turn bench mode off on EC2, and consider **stopping the instance** so it stops using free-tier hours.
11. Mirror the repo to your personal GitHub. I have a reminder saved for after 12/7.

Items 1–5 take about 2.5 hours of writing, and they're also the best Q&A practice you can do, because you'll be explaining the results in your own words. A good order: 1 → 3 → 2, since the explanations feed the "learned" notes. Then 4 and 5, then batch 2 and the talking points.

### Prompt (10:44)

can you help me with answering exp2 q2? 
also please impute the explanations for experiment 3

I dont have the relevant numbers on hand or remember how to make sense of this. Also if you could summarize findings to help me recall and put them into words for the what I learned section.

**Claude (10:44):**

I'll pull the measured numbers first, so everything I write is based on your real data.

**Claude (10:45):**

Next I'll draft the "What I learned" entries. I'll write them in first person, using your measured numbers, for you to reword.

**Claude (10:46):**

I filled in Exp 2 Q2, fixed the "more/less?" in your 3b explanation, and drafted "What I learned" for Experiments 1, 2, the q8_0 cache, and 3a–3c in [findings.js](frontend/src/data/findings.js), using your measured numbers. Reword the drafts in your own voice; that's also good Q&A practice. I left only Experiment 4 blank: its prediction should come from you first. Nothing is committed yet.

One note on Exp 2 Q2: I labelled it in `experiments.md` as worked out with AI help after the sweep ran, so it isn't presented as a blind prediction. Keep or change that wording as you see fit.

## Your findings, for recall

**Experiment 1: how much text is a token?**
- Measured bytes/token:

  | Model | Bytes/token |
  |---|---|
  | SmolLM2-135M | 3.81 |
  | Mamba-130M | 3.81 |
  | GPT-2 | 3.82 |
  | LFM2.5 | 4.00 |
  | Granite | 4.21 |
  | Qwen | 4.21 |

- **Your ranking was right**, counting ties. But tripling the vocabulary only bought about 10% more text per token. Granite's 100k vocabulary and Qwen's 152k tied: the extra entries go to other languages and code.
- **Q1 (proportional?):** no; diminishing returns.
- **Q3 (does bytes/s flip the ranking?):** no. Qwen gets about 72 B/s and SmolLM2-360M about 79 B/s, so the bigger vocabulary doesn't make up for Qwen's slower steps.
- **Line for your demo:** "a bigger vocabulary is a small win on English and a big cost in parameters (27% of Qwen)."

**Experiment 2: memory vs. context length**
- **Your formula matched all 15 measured values exactly.**
- Peak RAM growth from ctx 512 to 8192:

  | Model | Growth |
  |---|---|
  | SmolLM2-360M | +295 MB |
  | LFM2.5 | +97 MB |
  | Granite | +34 MB |
  | Mamba | +0 MB |

- **q8_0 cache:** 0.531× the f16 size. It saves RAM and is slightly slower.
- **The odd one:** Qwen's RAM grew less than its cache did, and it was flagged for paging at 8192. It was near the 1 GiB limit, so the OS evicted parts of its weights.
- **Fix your Q1 answer:** you used SmolLM2-135M's numbers. SmolLM2-360M costs **40 KiB per token** (2 × 32 × 5 × 64 × 2 bytes). It started at about 342 MB at ctx 512, and it actually *ran* at 8192 with 637 MB peak. That's above the "570 MB free" figure, because part of the weights' memory can be reclaimed and re-read from disk. So the simple budget estimate is too pessimistic, and the paging flags show the cost.

**Experiment 3: explaining the baseline**
- **3a (Q8_0 vs. Q4_K_M):** the twist. Q8_0 ≥ Q4_K_M held **only for SmolLM2 and Qwen**. GPT-2, Mamba and both hybrids were clearly faster at Q4_K_M (LFM2.5: 36.5 vs. 26.7). Answer for Q&A: "which one wins depends on the model's layer shapes and kernels, so you measure it." That's a strong answer.
- **3b (why LFM2.5 is faster):** both causes count.
  - Granite vs. SmolLM2-360M: both 32 layers, but Granite is 1.4× faster, so layer *type* matters.
  - LFM2.5 has half the layers, mostly cheap convolutions, and is fastest at 1.7×, so layer *count* matters too.
- **3c (slow Mamba prefill):**
  - Mamba-370M prefills at 55 tok/s vs. 70 for SmolLM2-360M, but both decode at about 22.
  - The reason: transformers prefill in parallel, while Mamba-1's scan goes token by token.
  - Granite's Mamba-2 prefills at 134, because Mamba-2 runs the scan in parallel chunks.

**Experiment 4: threads. Read this only after writing your prediction.**

<details><summary>Spoiler</summary>

Going from 1 to 2 threads sped up decode by only **1.10–1.25×**:

| Model | Speedup |
|---|---|
| SmolLM2-135M | 1.10× |
| SmolLM2-360M | 1.14× |
| Mamba-370M | 1.18× |
| LFM2.5 | 1.25× |

The two vCPUs are two hyper-threads on **one physical core**. They share its arithmetic units and memory bandwidth, so the second thread mainly fills idle moments. That's the two cooks sharing one stove.
</details>

Next: write your Exp 4 prediction and its "learned" note in `findings.js`, reword my drafts, then tell me to commit.

### Prompt (11:09)

findings are writted, please make sure the creative portion and the rubric as is matches whatr we've built to put myself in the best spot to score all points. 

let me know if things look good then we can commit & push

**Claude (11:09):**

I'll check every claim in RUBRIC.md against the code and data, starting with the measurement-method details.

**Claude (11:10):**

Next I'll test it with a real match through the actual page, checking the live counter mid-stream:

**Claude (11:13):**

The bars render, but the 21 file labels overlap the legend in a half-width panel. I'll make the chart full width and give the axis room:

**Claude (11:13):**

The chart now reads cleanly. Next, the RUBRIC.md text fixes: model sources, file sizes, prompt lengths, how TTFT and text rate are actually measured, and the perplexity exclusion.

**Claude (11:14):**

Everything looks good now. I checked every line of RUBRIC.md against the code and data, fixed two places where the app fell short of what the rubric promises, and corrected the descriptive text. Backend tests (49/49), lint, build and the HTML validation all pass after the changes.

## Two fixes to the app

1. **Arena "live metrics".** The approved rubric says answers stream "with live metrics", but each side's metrics only appeared once it finished. Each answer now shows a running token count and tok/s while it's being written, then switches to the server-measured numbers. I tested this with a real match through the page: it counted 4 → 13 → 22 → 31 tokens at about 18 tok/s, then showed the final numbers.
2. **The Creative item "Validation against llama-bench".** It claimed the baseline was "charted next to the runner's own results", but no chart did that. I added a **Runner vs. llama-bench** chart at the top of the dashboard's reference section. Your runner lands **within about 12% of llama-bench on all 21 files**, usually slightly lower, and the gap is largest for the fastest models. That's a strong Q&A point: "my measurements agree with llama.cpp's own tool, and I can explain the small difference."

## Text in RUBRIC.md that didn't match the project

| Where | Was | Now |
|---|---|---|
| GPT-2 source | `openai-community/gpt2` via gguf-my-repo, no sizes | `mradermacher/gpt2-GGUF`, F16 330 · Q8_0 178 · Q4_K_M 113 |
| Mamba-130M source | QuantFactory, Q8_0/Q4_K_M only | mradermacher, with F16 added. Also notes that the Q8_0 was re-quantized on the instance because the published file fails to load. |
| Prompts | ~64 / ~512 tokens | ~60 / ~450–500 tokens |
| TTFT | "tunnel latency measured separately" (it isn't) | measured by the worker on the instance, so the tunnel isn't included |
| Text rate | decode × profile bytes/token | actual generated bytes ÷ time, which is what the code does |
| Perplexity item | claimed every quantization | notes that LFM2.5 is excluded as suspect |

**Checked and accurate as written:** all five Functionality items, including the registry's file sizes and tokenizer profiles; Pydantic validation on the worker; the 2 GB swap file (confirmed live on EC2); standard credit mode; 1 warm-up + 5 repeats with median and p95; and the demo plan.

## Points as they stand

All 100 are covered: every Functionality item is met as worded, and the Creative Portion lists 22 points of built features against the 20 cap.

Two things only you can make true:
- The **Cost Guardrails** section says a zero-spend budget alert is enabled and that the instance is stopped when not benchmarking. Make sure both are actually the case, and stop the instance after the demo.
- The **README AI Reflection** is still unanswered. It's not a rubric line, but the assignment asks for it.

Your findings are all filled in. Ready to commit and push when you give the word. I'd do three commits:
1. arena live metrics
2. the runner vs. llama-bench validation chart
3. the findings and experiments write-ups, plus the RUBRIC.md updates

### Prompt (11:19)

make commits and push.
then lets make a brief outline of talking points for this demo. please also explain what is being ran during each benchmark for a model? a preset task?

**Claude (11:20):**

All three commits are made and pushed, and `main` is level with GitHub.

## What runs during each benchmark

There's no quiz or task with a right answer. Every benchmark is **plain text continuation**: the model is given a passage and keeps writing.

- **The input:** the opening of *Pride and Prejudice* ("It is a truth universally acknowledged…"), from [config/reference_text.txt](config/reference_text.txt). It's public domain, and it's the same text for every model.
  - **Short prompt:** the first two paragraphs, about 60 tokens.
  - **Long prompt:** the whole excerpt, about 450–500 tokens.
- **The output:** exactly **128 new tokens**. `ignore_eos` means the model can't stop early, so every run does the same amount of work.
- **Controls:** temperature 0 and a fixed seed (42), so every run takes the same path. The prompt is sent raw, without a chat template, so base models (GPT-2, Mamba) and instruct models are treated identically.
- **For each configuration:** load the model on EC2 (load time and RAM are recorded separately), then 1 warm-up generation, which is discarded, then 5 timed ones.
- **Measured for each generation:**
  - TTFT
  - prefill tok/s (reading the prompt)
  - decode tok/s (writing)
  - bytes of text produced
  - peak RAM
  - page faults
  - CPU steal
- **Summarised as:** median and p95 for each metric, plus flags and the imputed cost.

**What it doesn't measure is answer quality.** That's deliberate: the benchmark isolates speed and memory. Quality comes from two other places, perplexity (how well each quantization predicts text) and the arena (human votes).

**Line for your demo:** "Every model continues the same Austen passage for exactly 128 tokens under identical settings, so any difference in speed comes from the architecture and settings, not the task."

---

## Demo talking points (5 minutes, you lead)

**0:00–0:40 | The question**
- "Does architecture matter for speed and memory when you run small language models on cheap hardware?"
- Eight models in three size tiers on a free-tier t3.micro (2 vCPUs, 1 GiB RAM, no GPU): classic attention (GPT-2), grouped-query attention (SmolLM2, Qwen), state-space models (Mamba), and hybrids (LFM2.5, Granite).
- Size tiers mean that a speed difference reflects architecture, not size.

**0:40–1:40 | Architecture**, shown with the diagram in RUBRIC.md
- React (Vite, :5173) → proxy → FastAPI (:8000) → MongoDB (:27017), all on the laptop.
- FastAPI → **SSH tunnel** (:8001 → EC2 :8000) → worker → llama-server (:8081). EC2 exposes nothing but SSH.
- **Frameworks:** FastAPI (async routes, Pydantic validation, background tasks, Server-Sent Events), MongoDB (embedded variants vs. a separate results collection, plus aggregation joins), React (state, effects, a live event stream, Recharts).

**1:40–2:40 | Live run** (Runs page: one model, a short sweep)
- Start a run and point out the **202 response with a run id**: the work happens in the background.
- Progress streams live over SSE. You can show the EventStream tab in DevTools.
- Each configuration gets a warm-up plus 5 timed runs, and the median and p95 are saved.

**2:40–3:50 | Dashboard and findings**: pick **two** of these
- **Memory vs. context:** SmolLM2-360M's RAM grows about 295 MB from ctx 512 to 8192, LFM2.5's about 97 MB, Mamba's not at all. "My KV-cache formula predicted all 15 values exactly."
- **Validation:** "my runner lands within about 12% of llama.cpp's own llama-bench on all 21 files."
- **Bigger vocabulary ≠ faster text:** tripling the vocabulary bought only about 10% more text per token.
- **Constraint-aware results:** about 1 sample in 30 was disturbed by the shared host. It gets flagged, and the median absorbs it.

**3:50–4:30 | Arena**
- Start a match: two models answer one after the other, because 1 GiB can't hold both at once. Live token count and tok/s show as they write.
- Vote blind → the models are revealed → the Elo leaderboard updates.
- If you have it, use the "sky is blue" anecdote: the bigger model gave the wrong answer.

**4:30–5:00 | Creative and wrap-up**
- Findings page (predict-then-measure), quality vs. speed (perplexity), llama-bench validation, laptop GPU comparison, Elo.
- "The biggest surprise for me was ___." Fill this in yourself; it's the line that sounds most like you.

**Rubric points shown along the way:**

| Rubric item | Where it shows up |
|---|---|
| Registry | Models page, briefly at the start of the live run |
| Worker | the architecture section and the live run |
| Runner | the live run |
| Dashboard | dashboard and findings |
| Arena | arena |
| Styling | resize the browser once to show the mobile layout |
| Creative | the last 30 seconds |

**Likely end questions**, each with a one-line answer:
1. **Why 202 instead of waiting?** A sweep takes minutes, so the request would time out. 202 hands back an id, and SSE delivers progress.
2. **Why SSE and not polling or WebSockets?** Updates only flow one way, server to browser. SSE is plain HTTP and pushes only when something changes.
3. **Why a separate results collection?** Results grow without limit and are queried across all runs. Variants are small, have a bounded count, and are always read with their model.
4. **How is the worker secured?** It's bound to 127.0.0.1, so it's reachable only through the key-authenticated, encrypted SSH tunnel. llama-server is locked down the same way.
5. **Why do hybrids matter?** Only a few layers keep a KV cache, so memory grows slowly with context, and they still keep some exact recall.
6. **How do you know your numbers are right?** The formula predictions matched exactly, the runner is within 12% of llama-bench, flags catch noisy samples, and medians absorb outliers.
7. **What was AI-written?** Be honest: the plumbing and most of the code. You designed the project, ran the experiments, wrote the predictions and findings, and can explain every part. The AI log records it.

**Demo-day checklist:**
1. Start Docker, so MongoDB is up.
2. Start the backend: `uvicorn` in `backend/`.
3. Start the frontend: `npm run dev` in `frontend/`.
4. Open the SSH tunnel.
5. Check bench mode is on.
6. Start the EC2 instance first if you stopped it, and leave it about 2 minutes.
7. Pre-open the tabs: Models, Runs, Dashboard, Arena, Findings.
8. Pick the demo sweep in advance, for example SmolLM2-135M with a thread sweep, about 40 seconds.

**Claude (11:20):**

I've also updated my project notes to show the talking points are done.

What's left before you submit:
1. **README AI Reflection** (yours).
2. **Regenerate the AI log** (mine, last), then push.
3. **After the demo:** turn bench mode off and stop the EC2 instance.

If you'd like, we can do a quick practice run: you talk me through the outline and I interrupt with the likely questions.

### Prompt (11:41)

can you give me batch questions for the framework questions so I understand how they work together

**Claude (11:41):**

Here's a batch on how **FastAPI, MongoDB and React fit together**. Each question crosses at least two of them, which is where professors like to probe. Answer in 2–4 sentences each, in your own words. Mark any guesses "guess", and I'll grade and fill gaps as before.

## Batch 2: frameworks working together

1. **Follow one record through all three.** You click **Edit** on a model in React, change its parameter count, and save. Trace it:
   - What does React send? Which HTTP method, and what's in the body?
   - What does FastAPI do with the body before your code even runs?
   - Which MongoDB operation stores it?
   - How does the table on screen end up showing the new value?

2. **Validation at each layer.** A user types `0` as the parameter count. Where is it caught: in React, in FastAPI (Pydantic), or in MongoDB? What does the user see? Then the harder part: **MongoDB has no schema, so what stops bad data getting into the database?**

3. **Turning a database document into JSON and back.** In MongoDB a run's id is an `ObjectId`, but React only ever sees a string like `"6b16486703b78295c89b027a"`. Where does the conversion happen in each direction, and what does the backend do if someone requests `/api/runs/not-a-real-id`?

4. **Async on both ends.** FastAPI handlers are `async def` and use `await db.runs.find_one(...)`. React fetches inside `useEffect` and updates state when the response arrives.
   - What does `await` let the **server** do while it waits on MongoDB?
   - What does the **effect cleanup** (the abort and `ignore` flag) protect against on the **React** side?
   - Bonus: why do both sides need to deal with "waiting" at all?

5. **Who computes the dashboard numbers?** The dashboard shows median decode speed per model and architecture family. The data passes through MongoDB (`$lookup` aggregation), FastAPI (the `/api/results/summary` endpoint) and React (grouping rows for charts). **Which part of the work happens in each layer, and why split it that way** rather than doing everything in one place?

When you're done, paste your answers and I'll grade each one (solid, partial or missing) with a model answer. Then we can do one more mixed batch, or a timed rehearsal of the demo outline.

### Prompt (11:51)

1) react sends a request to the Fast API endpoint api/models/{model_id} via PATCH method. FastAPI then validates the body to make sure it is in the right json format before the code is ran to make sure it is a valid request.
dont know what mongdb operation stores it or specifically how the table on screen shows the new value, but that an aggregation query is ran on the mongodb to join the results by model to read these rows back into the table

2) 0 as a parameter count is caught in pydantic/fastAPI (the validation checker?) The user sees a corresponding HTTP error returned from the FastAPI endpoint (unsure what type or code)
Fast API's validation checker (pydantic) is primarily responsible for checking and validating data to prevent bad data from getting into mongoDB

3) requesting a not real ID returns 404,  not sure on the rest

**Claude (11:52):**

You got the first half of each answer right. The gaps are all in the same place: **what happens after FastAPI validates the request**, meaning the MongoDB call and how React refreshes. Here's each graded, with a model answer to learn from.

## 1. Following one edit through all three: partial

**Correct:** PATCH to `/api/models/{model_id}`, with FastAPI validating the body before your code runs.

**One misconception to drop:** no aggregation is involved here. Aggregation (`$lookup`) is only used by the dashboard. The Models page reads with a plain `find`.

> **Model answer:**
> 1. **React** sends `PATCH /api/models/smollm2-135m` with only the changed fields, for example `{"params_m": 140}`. The form compares against the original and sends just the difference.
> 2. **FastAPI** parses that JSON into the Pydantic `ModelUpdate` class. That checks the types and rules (such as `params_m ≥ 1`) and returns **422** if anything is wrong, so my handler never runs on bad input.
> 3. **The handler** calls `body.model_dump(exclude_unset=True)`, which gives only the fields actually sent. Then **MongoDB's `find_one_and_update`** applies `{"$set": {"params_m": 140}}` and returns the updated document in the same round trip.
> 4. **The backend** converts that document to JSON (`_id` becomes `id`) and sends it back.
> 5. **Back in React**, the form calls `onSaved`, which bumps the `reloadCount` state. The page's `useEffect` depends on `reloadCount`, so it runs again and re-fetches `GET /api/models`. The new data goes into state, and React re-renders the table.

**The key idea:** in React, you never update the screen yourself. You update **state**, and React redraws from it.

## 2. Validation at each layer: partial, nearly solid

**Correct:** Pydantic in FastAPI catches it, and it's the main guard for MongoDB.

**Fill-ins:**
- **The status code is 422** ("Unprocessable Content"). The JSON itself was fine, but a value broke a rule.
- **What the user sees:** the API client turns FastAPI's error list into readable text, for example `params_m: Input should be greater than or equal to 1`. It appears in a red alert above the form.
- **React doesn't block it.** The number input has no `min` attribute, so the browser happily sends 0. The server is the real gate, which is the right design: a browser can always be bypassed (curl, `/docs`, scripts), so validation that matters has to live on the server.
- **The "harder part":** MongoDB will store anything. Pydantic only protects writes that go *through the API*. Someone using `mongosh` or a script could still insert bad data.
  - Good "how would you change it?" answer: add a MongoDB **`$jsonSchema` validator** on the collection as a second line of defence.

## 3. ObjectId ↔ string: partial

**Correct:** an invalid id gives 404.

> **Model answer:** JSON has no ObjectId type, so the backend converts at the boundary in both directions.
> - **Going out:** `str(doc["_id"])` in the runs routes, and `{"$toString": "$run_id"}` inside the dashboard aggregation, turn it into a 24-character hex string.
> - **Coming in:** `ObjectId(run_id)` turns the string back before querying. In `find_run`, an invalid string raises `InvalidId`, which I catch and turn into a **404**. A well-formed id that matches nothing is also a 404.
> - **Bonus:** an ObjectId starts with its creation timestamp, so sorting by `_id` descending lists the newest runs first for free.

**Pattern to remember:** convert database-specific types at the edge of the API. The frontend only ever deals in plain JSON.

## 4 and 5: not answered

Have a go at these two before I give the answers; they're the most "how the frameworks fit together" of the batch. Hints:
- **Q4:** while one request is waiting on MongoDB, what can the *same* server process be doing? On the React side, what happens if you switch the family filter twice quickly and the first, slower response arrives *last*?
- **Q5:** think about *where the data lives*. Joining 80 results with 8 models is easiest where both collections are. Turning rows into chart shapes is a display concern.

**Batch 2 summary:** the request side is solid. Make the second half of the round trip a habit: **database operation → response → state change → re-render**. That's the part a professor will probe with "and then what happens?"

### Prompt (12:14)

if I wanted to add a new model, eg this repo: https://huggingface.co/PrunaAI/gpt2-GGUF-smashed
how would I do this?

**Claude (12:15):**

Short version: add an entry to `config/models.json`, download the files to EC2, then import and benchmark it through the app. One thing to decide first, though.

## Is this a new model?

[PrunaAI/gpt2-GGUF-smashed](https://huggingface.co/PrunaAI/gpt2-GGUF-smashed) is the **same GPT-2** you already have, quantized by a different publisher.
- Its `Q4_K_M` (112.9 MB) is byte-for-byte the same size as your current mradermacher file, so those files are likely identical.
- What's new is the **extra quantization levels**: Q2_K, Q3_K_S/M/L, Q4_0/1, Q5_0/1, Q5_K_S/M, Q6_K.
- Its `fp16` is a `.bin`, not a GGUF, so the worker would reject it.

That makes it a good **quantization-ladder experiment**: speed and quality from 2-bit to 8-bit on one model.

It doesn't fit the rubric's own repo rule, though: official publisher or a known quantizer, with the model tree showing "quantized from". I'd keep it as an extra rather than part of the graded lineup, and **not add it before today's demo**.

## How to add it

**1. Add an entry to [config/models.json](config/models.json).** Give it its own id, because the filenames clash with your existing GPT-2 (`gpt2.Q4_K_M.gguf`):
```json
{
  "id": "gpt2-124m-pruna",
  "name": "GPT-2 124M (PrunaAI quants)",
  "tier": "130M",
  "family": "MHA",
  "arch_notes": "Same weights as gpt2-124m; extra quantization levels from PrunaAI",
  "params_m": 124,
  "chat": false,
  "repo": "PrunaAI/gpt2-GGUF-smashed",
  "files": {
    "Q2_K": "gpt2.Q2_K.gguf",
    "Q3_K_M": "gpt2.Q3_K_M.gguf",
    "Q5_K_M": "gpt2.Q5_K_M.gguf",
    "Q6_K": "gpt2.Q6_K.gguf"
  }
}
```
Pydantic checks this when you import: the `family` and `tier` values must be from the allowed lists, and each file must end in `.gguf`.

**2. Download the files to EC2.** Get the updated `models.json` onto the instance, either with `git pull` in `~/bench` if it's a clone, or by copying it with `scp`. Then:
```bash
python3 ~/bench/worker/setup/download_models.py --only gpt2-124m-pruna
```
They go to `~/llm/models/gpt2-124m-pruna/`. The script resumes interrupted downloads and refuses if the disk would get within 1 GB of full. The four files are about 440 MB in total.

**3. Register it.** Open `/docs` and call `POST /api/models/import`. It's safe to run again, because it upserts: existing models are updated, not duplicated. It also fills in the file sizes from EC2. Don't use the Models page's "Add a model" form for this: it doesn't take a list of files.

**4. Measure the tokenizer.** Press **Measure** on its row. It should come out at 3.82 bytes/token, the same as your current GPT-2, since it's the same tokenizer. That's a nice sanity check.

**5. Benchmark it.** On the Runs page, start a quantization sweep across its files. Then combine the results with your existing F16/Q8_0/Q4_K_M runs on the dashboard.

**6. Optional: measure quality too.** Run `worker/setup/perplexity.sh` for the new files to extend your "quality vs. speed" chart down to 2-bit. That's where quality usually falls off a cliff.

**How this answers "how would you extend it?" in the Q&A:** adding a model is a config change, not a code change. The registry, runner, dashboard and arena all work from the data, so the new model shows up everywhere automatically.

### Prompt (12:19)

demo finished, I'm just trying to test the add model functionality. How does one do this eg if a new model dropped on HF and add it to the app step by step? also are the models fetched each time on the EC2 or are they pre loaded?  how does this work

**Claude (12:19):**

The models are **pre-loaded**: each file is downloaded to EC2's disk once and stays there. Nothing is fetched from Hugging Face during a benchmark.

## How models live on EC2

```
Hugging Face ──(once, by download_models.py)──► EC2 disk: ~/llm/models/<model id>/<file>.gguf
                                                    │
                     each benchmark configuration:  ▼
              worker starts llama-server with that file ──► weights loaded into RAM
```

- **Download (once, by you):** `worker/setup/download_models.py` copies the files from Hugging Face to the instance's disk, which is its EBS volume. They survive stopping and restarting the instance. The worker itself never downloads anything.
- **Load (every configuration):** the runner tells the worker "start llama-server with this file and these settings". llama-server reads the GGUF from disk into memory. It maps the file rather than copying it, which is why the "paging" flag exists: under memory pressure, Linux drops pages of the weights and re-reads them from disk.
- **Load time** is recorded separately from the timed runs, so it doesn't distort the speed numbers. Only one model fits in 1 GiB at a time, so switching models means restarting llama-server.

You can see what's on disk with `GET /models` on the worker: http://localhost:8001/docs. The backend's import calls this to fill in file sizes.

## Adding a newly released model, step by step

**1. Check it will work at all.**
- **Format:** it needs a **GGUF** release. Look for an official `-GGUF` repo, or one from a known quantizer like bartowski, mradermacher or ggml-org.
- **Architecture support:** your llama.cpp build (b12600) has to understand the model's architecture. A brand-new architecture often needs a newer llama.cpp. If it won't load, the worker's start call fails with llama-server's error.
- **Size:** files need to be **under about 700 MB** to fit in 1 GiB alongside the OS, worker and KV cache.

**2. Describe it in [config/models.json](config/models.json).** Give it a new `id`, plus `name`, `tier`, `family` (one of MHA/GQA/SSM/Hybrid), `params_m`, `chat`, `repo`, and `files` mapping each quantization to its exact filename.

**3. Download it to EC2.** Get the updated `models.json` onto the instance, then:
```bash
python3 ~/bench/worker/setup/download_models.py --only <new-id> --dry-run   # sizes and disk check
python3 ~/bench/worker/setup/download_models.py --only <new-id>
```

**4. Register it in the app.** With the tunnel open, call `POST /api/models/import` from http://localhost:8000/docs. It upserts every entry in `models.json`, adds file sizes from EC2, and keeps any tokenizer profiles already measured. The new model then appears on the **Models** page.

**5. Measure its tokenizer.** Press **Measure** on its row. This is also your first real test that llama.cpp can load it.

**6. Benchmark it.** On the Runs page, pick the model and a sweep. It then appears on the dashboard. If it's a chat model, it's also available in the arena.

## A gap you'll hit when testing "Add a model"

The **Add a model** form on the Models page creates the registry entry with **no files** (`variants: []`). A model added that way shows up in the list, but it can't be measured or benchmarked until it has files. Today the only ways to add them are the import above, or a `PATCH` with a `variants` list from `/docs`.

I can add a small "files" editor to the form: one row per quantization, with a filename and an optional size. Then you could add a model completely from the UI, as long as the file is already on EC2. That's about 20 minutes of work. Want it?

**When you're done testing:** turn bench mode off (`bash ~/bench/worker/setup/bench_mode.sh off`), **stop the EC2 instance** in the console, and close the tunnel. I'll also remind you to mirror this repo to your personal GitHub once it's submitted.

### Prompt (12:28)

what else needs to be in the repo for today?

**Claude (12:28):**

The code and the rubric are done and pushed. Three things are left for today, plus one decision.

## Required

**1. README AI Reflection (you).** All 11 questions in [README.md](README.md#L62) are still blank: Before Coding (3), During Development (4), After Completion (4). The assignment asks for these explicitly, so it's the main thing left.

To speed it up, I can pull the raw material from our sessions for you to write from:
- a shortlist of your most useful prompts
- the AI mistakes you caught, for example:
  - the event-loop lock bug
  - the broken Mamba Q8_0 file
  - `/tmp` filling up
  - the arena's missing live metrics
  - the rubric claims that didn't match the code
- the testing we did: pytest, html-validate, Playwright screenshots, the llama-bench cross-check

The answers themselves should be in your words.

**2. Regenerate the AI log (me, last).** [CSE_3300_AI_LOG.md](CSE_3300_AI_LOG.md) was last generated on 12/4, so it's missing everything since: the exercises, the sweep, the Findings page and the rubric fixes. Run it after the reflection is written so it captures everything, then do the final commit and push.

**3. A small README update (done, not yet committed).** The repository layout table didn't list the Findings page. It'll go in with the final commit.

## A decision for you

**`cse5306 performance eval.txt` is committed in this repo.** It's your planning notes for a *different course* (CSE 5306, "need 2 experiments…"), so graders will see it. Unless it's there on purpose, I'd remove it from the repo with `git rm --cached` in the final commit. That keeps the file on your laptop. Should I?

`personal_plan.md` (your original plan) is fine to keep; it shows where the rubric came from.

## After submitting

- Turn bench mode off, **stop the EC2 instance**, and close the tunnel.
- Mirror the repo to your personal GitHub. I'll remind you once it's submitted.
- Optional: the "files" editor for the Add a model form, if you want UI-only model adding to work fully.

Do you want the reflection material pulled together now?

### Prompt (12:34)

regenerate the AI log, include the Readme update and make sure the rubric is consistent with this
can you fill in the remaining portions of the AI reflection

**Claude (12:34):**

I'll write the reflection in first person, from what actually happened in our sessions. Read it before submitting and change anything that doesn't sound like you.

**Claude (12:35):**

README and RUBRIC are consistent. Committing the README, then regenerating the AI log so it includes everything up to now:

**Claude (12:35):**

The log now runs through today: 66 prompts. Before committing, I'll scan it for anything that shouldn't be public, like hostnames, IP addresses or key files:

**Claude (12:35):**

My scripted edit didn't apply because of an escaping mismatch, so the file is unchanged. The lint messages are older issues in that script, not from my change. I'll make the edit directly:
