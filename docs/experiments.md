# Experiments: predict, then measure

Each experiment has three parts:
1. **Mechanism:** what is going on inside the model.
2. **Prediction:** you fill this in *before* running anything. Write down a number or a ranking, plus one sentence on why.
3. **Measurement:** run it on EC2, then explain any gap between what you predicted and what you measured.

A wrong prediction you can explain is more valuable than a right guess. These notes become the **Findings page** (creative pool, 5 pts).

**Getting architecture numbers:** when you load a model through the worker (`POST /server/start`), the response includes `model_info`. This is what llama.cpp read from the GGUF file plus how it split up memory:

| field | meaning |
|---|---|
| `n_layer`, `n_embd` | depth (number of blocks) and width (hidden size) |
| `n_head`, `n_head_kv` | query heads vs. key/value heads. A list means the value differs by layer. A `0` marks a layer that isn't attention (SSM or convolution). |
| `n_vocab` | tokenizer vocabulary size |
| `kv_cache_mib`, `kv_cache_layers` | memory for the attention KV cache, and how many layers have one |
| `recurrent_state_mib` | fixed-size state of the SSM/convolution layers |
| `compute_buffer_mib` | scratch memory for intermediate results |

**Running these on EC2:**
1. Open the tunnel: `ssh -N -L 8001:127.0.0.1:8000 tkelley@<ec2-host>`.
2. Open http://localhost:8001/docs. That's the worker's own API page.
3. Use `POST /server/start` with a body like `{"model_id": "smollm2-360m", "file": "SmolLM2-360M-Instruct-Q4_K_M.gguf", "ctx_size": 2048}`.
4. Turn bench mode on first: `bash ~/bench/worker/setup/bench_mode.sh on`.

---

## Experiment 1: How much text is a token?

*Needs backend exercise 5, or `POST /tokenize` on the worker directly.*

**Mechanism.**

*What a token is.* A model never sees letters. It sees text chopped into pieces, the way a phrasebook might have one entry for "good morning" instead of two separate words. Each piece is a **token**, and the full list of pieces the model knows is its **vocabulary** (`n_vocab` entries).

*How the vocabulary gets built.* Before the model is trained, the tokenizer reads a big pile of text and builds its list. It starts with single characters, then repeatedly glues together whichever pair shows up most often: `t`+`h` → `th`, then `th`+`e` → `the`, then ` ` + `the` → ` the`, and so on. It stops once the list reaches the size the designers picked. This is called byte-pair encoding (BPE).

*Why vocabulary size matters.*
- **A bigger list means bigger pieces.** With 50k entries, the tokenizer can afford common words. With 100k+ entries, it has room for rarer whole words like `" acknowledged"`. So the same sentence breaks into fewer tokens, and each token covers more bytes.
- **Bigger pieces aren't free.** To generate the next token, the model gives a score to *every* entry in its vocabulary and picks one, like a multiple-choice question with `n_vocab` options. Scoring them is a matrix multiply of size `n_embd × n_vocab`, done for every token generated. Twice the options means twice that work.
- **The trade-off:** a big vocabulary means each step produces more text, but each step takes longer. Which effect wins depends on how big that scoring step is compared with the rest of the model. In a tiny model it can be a surprisingly large share.

*A catch to keep in mind.* Vocabulary size is a strong trend, not a law. The list is shaped by the text it was built from. A tokenizer built for many languages and code spends entries on those, so English may gain less than its size suggests.

**Predict** (write in the table before measuring):
^^ I'm naively ranking them according to n_vocab size, as we know that as vocabulary size grows (n_vocab), each token tends to cover more bytes causing bytes/token to increase, while each generation step gets slower. Qwen2.5-0.5B

| Model | n_vocab (from `model_info`) | Predicted rank, 1 = most bytes/token | Measured bytes/token |
|---|---|---|---|
| SmolLM2-135M | 49,152 | 5 | |
| Mamba-130M | 50,280 | 4 | |
| LFM2.5-350M | 65,536 | 3 | |
| Granite-4.0-H-350M | 100,352 | 2 | |
| Qwen2.5-0.5B | 151,936 (151,665 real tokens + padding, see note) | 1 | |

*Note on Qwen's vocabulary:* the tokenizer has 151,643 BPE tokens plus 22 control tokens (ids 151,643–151,664), for 151,665 real tokens ([tokenizer_config.json](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct/raw/main/tokenizer_config.json)). The model's embedding and output layers are padded to 151,936 rows (`vocab_size` in [config.json](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct/raw/main/config.json)), and llama.cpp usually keeps those padding rows. Use 151,936 for follow-up question 2, because padded rows still cost compute.

Follow-up questions:
1. Is bytes/token proportional to vocabulary size? Or does doubling the vocabulary buy much less than double?

2. Compute `n_embd × n_vocab` for Qwen2.5-0.5B, the size of its output layer in parameters. What fraction of its ~494M parameters is that?
```
896 * 151936 = 136134656
136134656 / 494000000 = 0.2755762
```
ie, ~27.6% of Qwen2.5-0.5B's parameters are dedicated to the output layer

3. In the baseline, Qwen decodes at about 18 tok/s and SmolLM2-360M at about 22 tok/s. Multiply each by its bytes/token to get **bytes/s**, the text rate. Does the ranking flip?

---

## Experiment 2: What does context length cost in memory?

**Mechanism.**

*What attention needs.* Before choosing the next token, an attention layer looks back over every earlier token and decides which ones matter right now. To do that, it keeps two short summaries of each earlier token:
- a **key (K)**: what the token is about, like the label on a folder;
- a **value (V)**: what the token contributes, like the folder's contents.

The new token compares itself with every label, then mixes together the contents of the folders that match best.

*Why it's cached.* Rebuilding every folder for the whole conversation at every step would be very wasteful. So the model builds each token's K and V once and keeps them. That store is the **KV cache**. It's like taking notes while you read, instead of re-reading from page 1 every time you start a new sentence.

*Why it grows.* Each new token adds one more set of notes in every attention layer. So the cache grows in a straight line with context length: double the context, double the cache. The full count:

```
KV bytes = 2 (K and V) × attention layers × ctx_size × n_head_kv × head_dim × bytes per number
```

`head_dim` is `n_embd_head_k`, and f16 uses 2 bytes per number.

**Checked on EC2:** SmolLM2-135M has 30 layers, 3 KV heads and head_dim 64. At ctx 2048 that gives 2 × 30 × 2048 × 3 × 64 × 2 B = **45.00 MiB**, and llama.cpp reported exactly 45.00 MiB.

*How the architectures differ, as note-taking strategies.* An attention layer has several "heads", each looking for something different, such as grammar or names.
- **MHA** (GPT-2): every head keeps its own notebook. It's the most flexible and the most memory.
- **GQA**: heads share notebooks in groups. SmolLM2-135M has 9 heads sharing 3 notebooks, so its cache is 3× smaller, with a small loss of flexibility.
- **SSMs** (Mamba): no notes per token at all. They keep one running summary that is updated after every token, like remembering the gist of a book rather than its pages. That summary is the same size at token 10 and token 10,000, but the model can't look back at exact earlier words.
- **Hybrids** (LFM2.5, Granite): only their few attention layers keep notebooks. The other layers keep a running summary or only look at nearby tokens.

**Predict** `kv_cache_mib` for each model at each context size. Use the formula with numbers from `model_info` at one size, then scale:

| Model | attention layers / total | ctx 512 | ctx 2048 | ctx 8192 | Measured at 8192 |
|---|---|---|---|---|---|
| SmolLM2-360M | 32/32 | 20 | 80 | 320 | 320 |
| Qwen2.5-0.5B | 24/24 | 6 | 24 | 96 | 96 |
| LFM2.5-350M | 6 / 16 | 6 | 24.00 (measured) | 96 | 96 |
| Granite-4.0-H-350M | 4 / 32 | 2 | 8.00 (measured) | 32 | 32 |
| Mamba-370M | 0 / 48 | 0 | 0 (since n_head_kv: 0 & n_embed_head_k: 0; kv_cache=0) | 0 | n/a |

^^ note: Mamba has no attention layers, so it has no KV cache, whatever the context size. 
What Mamba keeps instead is recurrent_state_mib: 7.12: the running summary from the mechanism notes. It has no ctx_size term in it, so it's the same at ctx 512 and at 8192. If you want to check that number too, it's two pieces per layer, stored as 4-byte floats:

SSM state: ssm_d_inner × ssm_d_state × 4 B = 2048 × 16 × 4 = 0.125 MiB
Conv state: the last 3 inputs, for a short convolution with window 4: 3 × ssm_d_inner × 4 B = 3 × 2048 × 4 ≈ 0.023 MiB That's (0.125 + 0.0234) × 48 layers = 7.125 MiB


Follow-up questions:
1. With 1 GiB of RAM and about 570 MB free, which model would run out of memory first if the context kept growing? At what context size?

- As we can see from the table, SmolLM2-360M would run out of memory first as we keep increasing context size (since it already has the largest KV_cache at 8192 tokens). Based on its model parameters the model will run out of memory at context size via the eqtn above:
```
KV bytes = 2 (K and V) × attention layers × ctx_size × n_head_kv × head_dim × bytes per number
= 570MB = 5.7e8 bytes = 2 × 30 × n_context × 3 × 64 × 2 B
n_context = 24739.58 -> context length of 24740 tokens will cause the machine to run out of memory. 
```

TODO: come back to this later if time; AI correction notes:
You used SmolLM2-135M's numbers (30 layers, 3 KV heads). The 360M has the numbers you used to get 80 MiB in your table. Redo it with those.

Not all 570 MB is free for the cache. The model's weights and the compute buffer are loaded first. Your Qwen response showed VmRSS ≈ 640 MB at ctx 2048, so check SmolLM2-360M's memory_kb too. The method:

cache budget = free memory − memory already used at a small ctx
KV cost per token = 2 × layers × KV heads × head_dim × 2 B
max ctx = budget ÷ cost per token
Also compare that answer with n_ctx_train. A model can run out of memory before it reaches its trained context length, or the other way round.

2. Load one model with `"cache_type_k": "q8_0", "cache_type_v": "q8_0"`. Predict the new `kv_cache_mib` first. What could this cost in output quality?

- Worked out from the q8_0 format (with AI help, after the sweep ran but before looking at the result): q8_0 stores each block of 32 numbers as 32 one-byte values plus one 2-byte scale, so 34 bytes per 32 numbers = 1.0625 bytes per number, vs. 2 for f16. The cache should shrink to 1.0625 / 2 = **0.53×**, e.g. SmolLM2-360M at ctx 2048: 80 → 42.5 MiB.
- **Measured:** 0.531× on every model, matching the format exactly. SmolLM2-360M's peak RAM dropped 402 → 366 MB, about the 37.5 MiB saved. Decode got slightly *slower* (20.7 → 19.9 tok/s): each stored K/V value now has to be unpacked, and at a short context reading the cache was never the bottleneck.
- **Quality cost:** each stored K and V value is rounded to 8 bits, so attention compares slightly blurred notes. At 8 bits the error is usually negligible; it matters more with 4-bit caches or very long contexts, where small errors add up over thousands of tokens.

3. Why would a model with 6 attention layers out of 16 be attractive on a phone or a t3.micro?

- on a machine with limited compute resources (smaller memory, CPU power, GPU, VRAM, etc), this hybrid attention layer paradigm can retain similar performance levels to other models whilst keeping the KV_cache size smaller to something that can be stored on a small device such as a phone. 

- Also, at ctx 8192, LFM2.5's cache is 96 MiB and SmolLM2-360M's is 320 MiB, at about the same parameter count. That's 3.3× less memory needed as a result of the hybrid attention layer architecture.
Each decode step also then reads less cache, which contributes to the speed difference seen in experiment 3b.
The real trade-off: fewer attention layers mean less exact recall of tokens far back in the context.

---

## Experiment 3: Explain the baseline

These results are already measured, in [results/ec2-baseline/](../results/ec2-baseline/). Write your own explanation of each one first, then open the hint.

**Mechanism: three ideas you need for all of 3a–3c.**

*Generation has two phases.*
- **Prefill (pp in llama-bench)** is reading the prompt. Every prompt token is known up front, so the model can process them together in big batches, like grading a whole stack of exams with one answer key. The limit is usually **arithmetic**: how fast the CPU can multiply.
- **Decode (tg)** is writing the answer one token at a time, because each new token depends on the one before it. Every step has to read *all* of the model's weights from memory to produce a single token, like walking the full length of a library to write one word. The limit is usually **memory speed** (bandwidth): how fast weights can be fetched.

*Quantization is compression for weights.* Q8_0 stores each weight in about 8 bits and Q4_K_M in about 4.5, against 16 for F16. That's like saving a photo as a smaller JPEG. Smaller files mean less to fetch from memory, but each weight has to be unpacked before it's used, and unpacking costs arithmetic. More aggressive compression means more unpacking work.

*The slowest part sets the speed.* A step is only as fast as its bottleneck. If memory is the bottleneck, shrinking the weights helps. If arithmetic is the bottleneck, extra unpacking work hurts. Ask which one applies to each result below.

**3a. Q8_0 was as fast as or faster than Q4_K_M for the small transformers** (SmolLM2-135M decode: Q8_0 58.4, Q4_K_M 53.6 tok/s).
Your explanation:

This means that weight quantization is not the bottleneck for the small transformer models, ie: memory is not the constraint in this scenario. It is likely the limited arithmetic/processing speed of the CPU. A more agressive quantization protocol (like Q4_K_M vs Q8_0) causes additional arithmetic demand on the CPU to unpack these weights once they've been fetched from memory.

<details><summary>Hint</summary>

Generating one token reads every weight once. For **large** models, decode speed is limited by memory bandwidth, so smaller weights mean faster decode. But a Q4_K_M weight needs more arithmetic to unpack. It's stored as 4-bit values grouped in nested blocks, each block with its own compressed scale factor, so unpacking takes several steps. A Q8_0 weight is just an 8-bit integer times one scale.

A 100–150 MB model may be small enough that memory isn't the limit. Then the unpacking arithmetic is, and Q8_0 wins. Check whether the picture changes at the largest size: Qwen Q4_K_M vs. Q8_0 came out nearly even. A model too big for this instance's RAM would probably flip the result.
</details>

**3b. At the same ~350M size, LFM2.5 decoded 1.7× faster than SmolLM2-360M.** Load both and compare `n_layer`, `n_embd`, and how many layers are attention.
Your explanation:

This is because LFM2.5 has far fewer attention layers than SmolLM2 (6 of 16 vs. 32 of 32), and half as many layers overall. Also, LFM has a hybrid attention layer scheme comprising of both convolutional layers and full attention that further expidites decode speed vs SmolLM2. Looking at how decode speed (measured as tok/s) compares across different (same sized) models with the same number of layers, decode speed still differes across these models (Granite is faster). This means that layer types have a stronger effect on decode speed than the amount of layers alone. However, it's worth noting that comparing one model against another changes a lot of model parameters under the hood at once (vocab size, layer count, attention heads, context size, etc) and thus these effects can be confounding upon the resulting metric and it can be difficult to attribute what specific model parameter is responsible/bottlenecking the model's performance. 

<details><summary>Hint</summary>

Two candidate causes; your job is to decide which the data supports:
- **Layer count:** every layer adds a fixed setup cost per token (getting threads in sync, launching many small operations). In a small model each layer's real work is small, so this setup cost is a big share of the time, like a 5-minute commute to a 10-minute job.
- **Layer type:** a short convolution layer does less work per token than an attention layer that reads the whole KV cache.

Plot decode tok/s against `n_layer` for all four ~350M models. Granite and SmolLM2-360M both have 32 layers, yet Granite is faster. What does that say about lay er count alone?
</details>

**3c. The pure Mamba models had the slowest prefill** (Mamba-370M: 55 tok/s vs. 70 for SmolLM2-360M), but decoded at about the same speed.
Your explanation:

The prefil operation for a transformer model (not mamba) consists of matmul's over the entire input prompt's tokens (C/GPU intensive arithmetic). Mamba is a state space model (SSM) instead updates its state sequentially token by token where each step depends on its last step. The important difference is that transformers can handle prefill (the entire forward pass) in parallel vs SSM models like mamba must do their calculations sequentially and can't be parallelized, resulting in typically slower prefill speeds than transformer models.

<details><summary>Hint</summary>

Prefill for a transformer is a few big matrix multiplies over all prompt tokens at once, which is what CPUs (and GPUs) do best. Mamba-1's selective scan updates its state one token at a time: step *t* needs the state from step *t−1*. At decode time everyone processes one token per step anyway, so the gap closes. Mamba-2 (inside Granite) restructures the scan to run in chunks.
</details>

---

## Coming with the benchmark runner

- **Experiment 4, threads:** decode with 1 vs. 2 threads. Predict the speedup first. Is it 2×? Why might it be much less on 2 vCPUs (one physical core with hyper-threading)?
  - *Intuition:* a t3.micro's two vCPUs are two "hyper-threads" on one physical core. Picture two cooks sharing one stove and one fridge. A second cook helps when the first is waiting around, but not when both need the stove. Recall from Experiment 3 what decode mostly waits on, and whether the two threads share it.
**TODO: Come back to this and revise this answer** (two threads barely help because each token depends on the previous one. But llama.cpp splits the work inside one token between the two threads, so that dependency isn't the cause. Section 1D's follow-up question points you back to it with a hint)
  a) In  decode, each new output token depends on the one before it, thus using 2 threads does not yield much of a speed gain as one might naively expect. This is because even though one thread can perform its processes while the other is idling, as a consequence of the output token decoding process either thread depends on the output of the other to generate its next token, meaning both threads are forced to operate ~sequentially anyways. Multi/hyperthreading here does not yield much performance improvement.

- **Experiment 5, CPU credits:** what happens to steal % and tok/s if the credit balance runs out mid-sweep?
  - *Intuition:* t3 instances run on CPU credits, like a battery for full speed. They earn 12 credits an hour, and full load spends about 2 a minute. When the battery is empty in "standard" mode, AWS holds the CPU at its baseline share, and the leftover time goes to other customers on the same machine. Steal % is how much time your VM wanted the CPU but had to wait for it. (In "unlimited" mode it doesn't slow down; the extra is billed instead. Check which mode yours uses.)
- **Experiment 6, prompt length vs. TTFT:** for each architecture, does TTFT grow linearly with prompt length?
  - *Intuition:* time to first token (TTFT) is mostly prefill. In attention, every prompt token compares itself with every earlier token, so the number of comparisons grows faster than the prompt does. An SSM does a fixed amount of work per token. Then ask which part of the work actually dominates at the prompt lengths you can test.

---

# CSE 5306 performance evaluation

> **TODO: predictions not written yet.** The EC2 runs finished before these predictions were done, and the
> results are already in `results/perf/` and `PerformanceReport.pdf`. To keep this a real predict-then-measure
> exercise, write each section's *minimum* below **before** opening those results, then compare and explain
> the gaps in the follow-up questions. See `TODO.md`.

Same rules as above: write each prediction **before** the run, then explain any gap. Exp 1 predictions (1A–1E) are due before Sunday's t3.micro run; Exp 2 (2A–2B) before the m7i run. The hosts:

| Host | vCPUs | RAM | $/hour | Notes |
|---|---|---|---|---|
| t3.micro | 2 (1 core, hyper-threaded) | 1 GiB | 0.0104 | Your baseline. Burstable: runs on CPU credits |
| t3.small | 2 (1 core, hyper-threaded) | 2 GiB | 0.0208 | Same CPU as the micro, 2× the RAM (stretch goal) |
| m7i-flex.large | 2 | 8 GiB | ~0.096 | Newer Intel generation and faster memory, ~9× the micro's price. No credits |

> **Quick mode (use this).**
> - A prediction is just **a number, a range or a direction, plus one sentence of why.**
> - Timebox about **10 minutes per section.**
> - The worked methods below are **optional reference**, not required steps.
> - The follow-up questions get answered **after** the runs, when you explain the gap between prediction and result.
> - Each section starts with its **minimum**. *Full effort* = one model, with a number. *Direction only* = one word plus one sentence.

---

## Experiment 1A: Decode speed on a faster machine

> **Minimum (full effort, LFM2.5 only):** an *r* range for the m7i, and the LFM2.5 decode tok/s it gives (its worked example is below). For the other four models: **faster / same / slower than LFM2.5**, meaning their m7i speedup compared with LFM2.5's.

**Mechanism.**

*What decode waits on.* From Experiment 3: each new token reads every weight once, like walking the whole library to write one word. The CPU does little arithmetic per byte it reads, so decode speed is mostly set by **memory bandwidth**: how many GB/s can travel from RAM to the CPU.

*What the m7i changes.* It's a newer CPU generation with faster memory. It does **not** add cores: it still has 2 vCPUs. Picture the same walker in a library with wider aisles. If the walking is the slow part, wider aisles help a lot. If reading each book is the slow part, they help less.

*Why it can't be "just 9×".* The price is ~9× higher, but price follows the machine's whole spec (RAM, no credit throttling, newer CPU), not decode speed.

**Numbers to use.**

*Your t3.micro baseline* (`llama-bench`, 2 threads, from `results/ec2-baseline/`). "Moved" = file size × tok/s: roughly how many GB of weights per second the machine actually streamed, since every token reads the whole file once.

| Model | Q4_K_M file | Q4_K_M decode | Moved at Q4_K_M | Q8_0 file | Q8_0 decode | Moved at Q8_0 |
|---|---|---|---|---|---|---|
| SmolLM2-360M | 270.6 MB | 21.8 tok/s | **5.9 GB/s** | 386 MB | 24.1 tok/s | **9.3 GB/s** |
| LFM2.5-350M | 229.3 MB | 36.5 tok/s | 8.37 GB/s | 379 MB | 26.7 tok/s | 10.12 GB/s |
| Granite-4.0-H-350M | 222.7 MB | 30.0 tok/s | 6.68 GB/s | 366 MB | 22.6 tok/s  | 8.27 GB/s |
| Mamba-370M | 232.8 MB | 22.3 tok/s | 5.19 GB/s | 403 MB | 18.0 tok/s | 7.254 GB/s |
| Qwen2.5-0.5B | 491.4 MB | 17.7 tok/s | 8.70 GB/s | 676 MB | 18.5 tok/s | 12.51 GB/s |

*Worked example (SmolLM2-360M):* 0.2706 GB × 21.8 tok/s = 5.9 GB/s at Q4_K_M, but 0.386 GB × 24.1 = 9.3 GB/s at Q8_0. The same machine moved weights 1.6× faster with the Q8_0 file, so at Q4_K_M it was **not** running at its memory limit: something else (unpacking arithmetic) held it back. Fill in the `?` cells. The largest "moved" value in the table is a lower bound on what the t3.micro's memory can deliver.

*The hardware* (AWS's instance pages; the worker records the exact CPU on Sunday):

| | t3.micro | m7i-flex.large |
|---|---|---|
| CPU generation | Intel Xeon Platinum 8000 (Skylake or Cascade Lake, 2017–19) | Intel Xeon 4th gen (Sapphire Rapids, 2023) |
| All-core clock | up to 3.1 GHz | up to 3.2 GHz |
| Memory | DDR4 | DDR5 (AWS quotes ~50% more bandwidth than DDR4) |
| vCPUs | 2 (1 core × 2 hyper-threads) | 2 (1 core × 2 hyper-threads; check `threads_per_core`) |

*How to turn that into a prediction:* a model that was memory-bound speeds up by about the memory ratio (~1.5×). A model held back by arithmetic speeds up by about the arithmetic ratio: the clock ratio 3.2 / 3.1 = 1.03× times whatever the newer core does per clock. Decide for each model which one it is, using your "moved" column.

*Method: which one is the bottleneck?* You need decode speed **and** file size (they give "moved"), plus a ceiling to compare against:

1. **GB/s moved** per file = file size × decode tok/s.
2. **The machine's ceiling** = the highest GB/s any file moved on it. On the t3.micro that's Qwen2.5-0.5B Q8_0: 0.676 GB × 18.5 = **12.5 GB/s**. It's a lower bound: the real ceiling could be higher.
3. **Compare:** close to the ceiling (≥ ~85%) means memory-bound. Well below means the file waits on arithmetic (mostly unpacking).

Example, LFM2.5:

| LFM2.5 | GB/s moved | Share of the 12.5 GB/s ceiling |
|---|---|---|
| Q8_0 | 0.379 × 26.7 = 10.1 | ~81%: close to memory-bound |
| Q4_K_M | 0.229 × 36.5 = 8.4 | ~67%: arithmetic-bound |

"Q8_0 moved more GB/s" tells you that **the Q4_K_M file** wasn't memory-bound, because the machine evidently could move more. It describes that file, not the whole model.

*Why the clock ratio alone isn't the answer:* arithmetic speed = clock × **work done per clock**. 1.03× covers only the clock, so it assumes the newer core is no better per clock: a lower bound, not an estimate. Most files are also a mix of both limits. The two jobs overlap, so the slower one sets the time:

```
time per token ≈ max(fetch time, arithmetic time)
```

*Worked example, LFM2.5 Q4_K_M:*
- Actual time per token: 1 ÷ 36.5 (Q_4_K_M decode speed)= **27.4 ms**.
- Fetch time at the ceiling: 229.3 MB (Q_4_K_M file size) ÷ 12.5 GB/s = **18.3 ms**. It's shorter, so arithmetic bound.
- So arithmetic ≈ **27.4 ms** per token.

On the m7i: fetch → 18.3 (Q_4_K_M fetch speed) ÷ 1.5 ≈ 12.2 ms (the ~1.5× memory figure). Arithmetic → 27.4 ÷ *r*, where *r* is the m7i's arithmetic speedup, which you predict:

| If *r* = | Arithmetic time | Slower job | Predicted tok/s |
|---|---|---|---|
| 1.03 (clock only) | 26.6 ms | arithmetic | ~38 (1.03×) |
| 1.3 | 21.1 ms | arithmetic | ~47 (1.3×) |
| 2.5 | 11.0 ms | **fetch** (12.2 ms) | ~82 (2.2×: memory is now the limit) |

The last row is the one to notice: if the new core is fast enough, the bottleneck **switches** to memory, and the speedup then follows the memory ratio, not *r*.

*Your turn:* pick an *r* you can defend (or a range, from 1.03 up to your best guess) and run the three steps for each model in the table. A file that was already near the ceiling on the t3.micro behaves differently from one far below it.

*Caveats for the report:* 12.5 GB/s is only the best your data shows; if the true ceiling is higher, more files are arithmetic-bound than this suggests. And `max()` is a simplification: the two jobs don't overlap perfectly, so real times land a bit above it.

**Predict** decode tok/s on each host (Q4_K_M, short prompt, 2 threads):
recall: ```time per token ≈ max(fetch time, arithmetic time) ```

note: here I naassume and r range in [1.03, 1.5]

| Model | t3.micro (creative project, `llama-bench`) | Predicted m7i-flex.large | Predicted t3.small | Measured m7i | Measured t3.small |
|---|---|---|---|---|---|
| SmolLM2-360M | 21.8 (arithmetic unpacking bound) | 21.8*[1.03,1.5]=22.45| | | |
| LFM2.5-350M | 36.5 (arithmetic unpacking bound) | 36.5*[1.03,1.5]=37.56| | | |
| Granite-4.0-H-350M | 30.0  | faster than LFM2.5 | slightly faster than LFM2.5 | | |
| Mamba-370M | 22.3 | faster decode speed on m7i; bc of SSM architecture not needing to scale | slightly faster decode speed for same reason | | |
| Qwen2.5-0.5B | 17.7 | slower decode speed than LFM2.5; has the largest model files | even slower than m7i variant & LFM2.5 because less memory bandwidth| | |

(for reference)
| Model | Q4_K_M file | Q4_K_M decode | Moved at Q4_K_M | Q8_0 file | Q8_0 decode | Moved at Q8_0 |
|---|---|---|---|---|---|---|
| SmolLM2-360M | 270.6 MB | 21.8 tok/s | **5.9 GB/s** | 386 MB | 24.1 tok/s | **9.3 GB/s** |
| LFM2.5-350M | 229.3 MB | 36.5 tok/s | 8.37 GB/s | 379 MB | 26.7 tok/s | 10.12 GB/s |
| Granite-4.0-H-350M | 222.7 MB | 30.0 tok/s | 6.68 GB/s | 366 MB | 22.6 tok/s  | 8.27 GB/s |
| Mamba-370M | 232.8 MB | 22.3 tok/s | 5.19 GB/s | 403 MB | 18.0 tok/s | 7.254 GB/s |
| Qwen2.5-0.5B | 491.4 MB | 17.7 tok/s | 8.70 GB/s | 676 MB | 18.5 tok/s | 12.51 GB/s |

One sentence on why:

Follow-up questions:
1. Is the m7i's speedup the same for every model? If not, which architecture gains most, and what does that say about which models were memory-bound?
- 
2. The t3.small has the same CPU as the t3.micro and 2× the RAM. Which of these models (if any) should get faster on it, and why?
- The model with the largest file size at the specified quantization should get faster with 2x RAM. 
  This is becuase the fetching speed should decrease drastically so no information is being read from EBS and the bottleneck becomes arithmetic unpacking or memory bandwidth.

---

## Experiment 1B: Is ~9× the price worth it?

> **Minimum (direction only):** which host is cheapest per token, and is a **9.2×** decode speedup on the m7i plausible (yes / no)?

**Mechanism.**

*Cost per token.* Renting an instance for an hour costs a fixed price, however busy it is. So the cost of 1M tokens is:

```
$ per 1M tokens = price per hour ÷ (tok/s × 3600) × 1,000,000
```

It's like a taxi charging by the minute: a faster taxi costs more per minute, but you also need fewer minutes. It only saves money if its speed advantage beats its price advantage.

*The break-even.* m7i-flex.large costs 0.096 ÷ 0.0104 ≈ 9.2× the t3.micro. For the same cost per token, it would have to decode 9.2× faster.

**Numbers to use.**

*Method:*

1. **Cost at full speed** = price per hour ÷ (tok/s × 3600) × 1,000,000.
2. **Compare hosts with a ratio,** without redoing the formula: m7i cost ÷ t3.micro cost = price ratio ÷ speed ratio = **9.2 ÷ s**, where *s* is the m7i's decode speedup from 1A. The m7i is cheaper per token only if *s* > 9.2.
3. **Correct for CPU credits.** Step 1 assumes the host runs at full speed all hour. A burstable t3 can't keep that up, so for long jobs, divide its speed by the share of full speed it can sustain.

*Worked example, step 1: SmolLM2-360M on the t3.micro* (0.0104 $/h, 21.8 tok/s):

```
tokens per hour = 21.8 × 3600 = 78,480
$ per 1M tokens = 0.0104 ÷ 78,480 × 1,000,000 = $0.133
```

*Step 2: the m7i at different speedups* (0.09576 $/h; *s* is the value you predict in 1A):

| If *s* = | m7i decode | m7i $ per 1M tokens | m7i ÷ t3.micro cost |
|---|---|---|---|
| 1.03 (clock only) | 22.5 tok/s | $1.18 | 8.9× |
| 1.5 | 32.7 tok/s | $0.81 | 6.1× |
| 2.2 | 48.0 tok/s | $0.55 | 4.2× |
| 9.2 (break-even) | 200.6 tok/s | $0.133 | 1.0× |

The row to notice is the last: the m7i would need to be **9.2×** faster to match the t3.micro's cost per token. Compare that with any speedup your 1A method allows.

*Step 3, worked on the t3.small* (a stretch host, so the t3.micro is left for you). AWS's numbers: it **earns** 24 credits per hour, its balance holds at most **576** (24 hours of earning), and both vCPUs flat out **spend** 2 per minute = 120 per hour:

```
hours at full speed from a full balance = 576 ÷ (120 − 24 earned) = 576 ÷ 96 = 6 h
share of full speed it can sustain after that = 24 ÷ 120 = 20%
cost at full speed, if it ran as fast as the micro: 0.0208 ÷ 78,480 × 1,000,000 = $0.265
sustained cost for a job that runs all day ≈ $0.265 ÷ 0.20 = $1.33
```

So for a 24/7 job, a burstable instance's real cost per token can be several times its "full speed" cost. *Your turn:* do the same for the t3.micro (earns **12**/hour, holds at most **288**). Then compare its sustained cost with the m7i, which has no credits and always runs at full speed.

*For the use-case part:* people read about 4 words a second, and an English word is about 1.3 tokens, so ~5–6 tok/s keeps up with a reader. Worked: a 300-token chat answer at 21.8 tok/s takes 300 ÷ 21.8 ≈ 14 s, plus TTFT (1C). Ask, per use case, which matters most:
- **Interactive chat:** time until the answer is finished (TTFT + decode).
- **Batch or offline jobs:** $ per 1M tokens at the speed that can be *sustained*.
- **Bigger models:** whether it fits in RAM at all (1E).

*Caveats for the report:* the prices are on-demand list prices for one region (re-check them in `config/instances.json`). The cost assumes the instance is busy the whole time it's paid for, and it leaves out the EBS volume.

**Predict:**
- Which host has the lowest $ per 1M tokens?
- For which use cases (if any) is the m7i still the better choice, even if it costs more per token?

Your prediction:

---

## Experiment 1C: Long-prompt TTFT across hosts

> **Minimum (direction only):** is the m7i's TTFT speedup **bigger or smaller** than its decode speedup from 1A?

**Mechanism.**

*TTFT is mostly prefill.* Time to first token is mostly reading the prompt. From Experiment 3, prefill is limited by **arithmetic**: all prompt tokens are known up front, so the CPU multiplies big batches at once, like grading a whole stack of exams with one answer key. So a faster calculator, not a faster walker, is what helps here.

*Why that differs from 1A.* The m7i improves arithmetic and memory speed by different amounts. If decode (1A) and TTFT (1C) speed up by different factors, that difference tells you which resource each phase waits on.

**Numbers to use.**

*Method:*

1. **TTFT ≈ prompt tokens ÷ prefill speed.** The first decoded token adds only one token's time (~50 ms), so ignore it.
2. **Check what prefill waits on.** Prefill handles the prompt in batches of up to 512 tokens and reads the weights once per batch, not once per token. So fetch time is tiny and nearly all of TTFT is arithmetic.
3. **So the TTFT speedup ≈ *r*,** the same arithmetic speedup you picked in 1A. There's no memory ceiling to cap it the way 1A's `max()` did for decode.

*Your t3.micro prefill speeds* (`llama-bench` pp512, 2 threads):

| Model | Prefill (tok/s) | TTFT for a ~512-token prompt |
|---|---|---|
| SmolLM2-360M | 70.5 | **512 ÷ 70.5 ≈ 7.3 s** |
| Mamba-370M | 55.4 | 512 ÷ 55.4 ≈ 9.2 s |
| Qwen2.5-0.5B | 65.2 | 512 ÷ 65.2 ≈ 7.9 s |
| LFM2.5-350M | 166.8 | 512 ÷ 166.8 ≈ 3.1 s |
| Granite-4.0-H-350M | 134.2 | 512 ÷ 134.2 ≈ 3.8 s |

*Worked example, SmolLM2-360M Q4_K_M:*
- TTFT on the t3.micro: 512 ÷ 70.5 = **7.26 s**.
- Fetch time for one batch: the 270.6 MB file read once at ~12.5 GB/s = **0.02 s**, about **0.3%** of the 7.26 s. Prefill is almost entirely arithmetic.
- So on the m7i, TTFT ≈ 7.26 ÷ *r*:

| If *r* = | m7i TTFT | TTFT speedup |
|---|---|---|
| 1.03 (clock only) | 7.05 s | 1.03× |
| 1.3 | 5.58 s | 1.3× |
| 2.5 | 2.90 s | 2.5× |

The row to notice is *r* = 2.5. In 1A's table, decode at *r* = 2.5 was capped by memory: LFM2.5's decode reached only 2.2×. TTFT has no such cap, so it keeps the full 2.5×. If you predict a large *r*, TTFT should speed up **more** than decode, and that gap is your evidence for the report that the two phases wait on different things.

*What sets r:*

```
arithmetic speedup r ≈ (clock ratio) × (work per clock ratio)
clock ratio = 3.2 GHz ÷ 3.1 GHz ≈ 1.03
```

Anything well beyond 1.03× has to come from the newer core doing more per clock (wider and more efficient vector units, bigger caches). The m7i's CPU also has **AMX**, matrix-multiply units that llama.cpp can use for some formats. Check the load log on Sunday for "AMX". If this build uses it for these files, *r* for prefill could be much larger than for decode. There's no number in your data to predict that from, so treat it as a bonus question.

*Your turn:* fill in the `?` TTFT cells, then predict the TTFT speedup per model from your *r*. One thing to think about for Mamba: from Experiment 3c, its prefill runs a scan that goes token by token instead of one big matrix multiply. Would a better vector unit speed that part up as much?

*Caveats:* the runner's long prompt is ~512 tokens, but the exact count depends on each model's tokenizer (`prompt_tokens` in the results has it). The runner's numbers also differed from `llama-bench` by up to ~12% in the creative project.

**Predict** the m7i's TTFT speedup over the t3.micro for the long prompt (~512 tokens):

| Model | Predicted TTFT speedup (t3.micro ÷ m7i) | Measured |
|---|---|---|
| SmolLM2-360M | | |
| Mamba-370M | | |
| Qwen2.5-0.5B | | |

One sentence on why:

Follow-up question:
1. Is the TTFT speedup bigger or smaller than the decode speedup from 1A? Explain the difference in terms of what each phase waits on.

---

## Experiment 1D: Threads 1 vs. 2 on new hardware

> **Minimum (direction only):** does the second thread help **more or less** on the m7i than on the t3.micro?

**Mechanism.**

This repeats **Experiment 4** on every host. On the t3.micro, 1→2 threads gave only 1.1–1.25×.

*How llama.cpp uses two threads.* It doesn't give token 1 to one thread and token 2 to the other. It splits **each matrix multiply** inside one token's step, so each thread does half the rows. Picture two cooks preparing the *same* dish, each chopping half the vegetables, not two cooks making two dishes.

*Hyper-threads.* On t3 types, the 2 vCPUs are two hyper-threads of one physical core: two cooks sharing one stove and one fridge. The worker now records `threads_per_core` for each host, so you can check whether that's also true on the m7i.

**Numbers to use.**

*Method:*

1. **Speedup S** = tok/s with 2 threads ÷ tok/s with 1 thread.
2. **Split each token's time** into a part two threads can share (arithmetic, fraction `p`) and a part they can't speed up because both wait on the same thing (memory, fraction `1 − p`). Then:

```
S = 1 ÷ ((1 − p) + p/2)        and, rearranged,        p = 2 × (1 − 1/S)
```

3. **Predict how `p` changes on the m7i:** memory gets ~1.5× faster and arithmetic gets *r*× faster (your 1A value). Shrink each part by its own speedup, then recompute `p`.

*How S depends on p:*

| `p` (share the threads can split) | S |
|---|---|
| 0.2 | 1.11× |
| 0.4 | 1.25× |
| 0.6 | 1.43× |
| 0.8 | 1.67× |
| 1.0 | 2.00× |

*Worked example, step 2:* your t3.micro measured up to 1.25×:

```
p = 2 × (1 − 1/1.25) = 2 × 0.2 = 0.4
```

So only ~40% of each token's time was work the second thread could take over. *Your turn:* do the low end, 1.1×.

*Worked example, step 3:* start from `p` = 0.4 on the t3.micro. On the m7i, the arithmetic part becomes 0.4 ÷ *r* and the memory part 0.6 ÷ 1.5 = 0.4:

| If *r* = | Arithmetic part | Memory part | New `p` | Predicted S |
|---|---|---|---|---|
| 1.03 | 0.39 | 0.40 | 0.49 | 1.33× |
| 1.3 | 0.31 | 0.40 | 0.43 | 1.28× |
| 2.5 | 0.16 | 0.40 | 0.29 | 1.17× |

The row to notice is *r* = 2.5. The faster the new core's arithmetic, the **smaller** the share a second thread can help with, so the threads matter *less* on a faster CPU, not more.

*Caveats:*
- This model adds the two parts, while 1A's `max()` overlaps them. Both are simplifications; this one is fine for direction (up or down), not exact values.
- The formula's 2× ceiling assumes two **full** cores. Hyper-threads share one core's execution units, so even pure arithmetic doesn't double. That's part of why `p` looks small on a t3, and it's the same on the m7i if `threads_per_core` = 2.

**Predict** the decode speedup from 1 → 2 threads:

| Host | Predicted speedup | Measured (median over the 5 models) |
|---|---|---|
| t3.micro | | |
| m7i-flex.large | | |

One sentence on why:

Follow-up question:
1. Re-read your Experiment 4 answer (a). If the two threads split *one* token's work, does "each token depends on the one before" explain the small speedup? What do the two threads both need at the same time? *Hint: Experiment 3's "slowest part sets the speed".*

---

## Experiment 1E: The capacity cliff (Qwen2.5-1.5B)

> **Minimum (full effort):** lower and upper bounds for Qwen2.5-1.5B's decode tok/s on the t3.micro, **with the real numbers** from the table below.

**Mechanism.**

*What happens when the weights don't fit.* Qwen2.5-1.5B's Q4_K_M file is **1117 MB**; a t3.micro has 1 GiB of RAM in total, and the OS and worker need part of it. llama.cpp *memory-maps* the file: Linux loads pages of it from disk when they're touched and drops the oldest pages when RAM runs out. Each decode step reads every weight, so pages that were dropped must be read back from the EBS disk (about 125 MB/s), which is far slower than RAM (several GB/s).

*Which CPU state shows it.* The worker records user, system, iowait, idle and steal % for each run. Think of which one counts "the CPU had nothing to do because a disk read hadn't come back yet".

**Numbers to use.**

| Number | Value | Where it comes from |
|---|---|---|
| Qwen2.5-1.5B Q4_K_M file | **1117 MB** | Hugging Face (`Qwen/Qwen2.5-1.5B-Instruct-GGUF`) |
| RAM free on the t3.micro, bench mode on | **~570 MB** | your Experiment 2 notes |
| KV cache at ctx 2048 | **56 MiB** | formula from Experiment 2: 2 × 28 layers × 2048 × 2 KV heads × 128 head_dim × 2 B |
| Compute buffer | a few hundred MB | check `compute_buffer_mib` for Qwen2.5-0.5B in `model_info`; the 1.5B is similar or larger |
| EBS disk read speed | **~125 MB/s** | gp3 volume baseline (check the volume type in the EC2 console) |
| RAM read speed | **6–12 GB/s** | your "moved" column in 1A |

*Method when it doesn't fit (t3.micro):*

1. **RAM left for the weights** = free RAM − KV cache − compute buffer.
2. **Bytes read from disk per token:** somewhere between "only the part that doesn't fit" (file − RAM left) and "the whole file".
3. **Time per token** ≈ disk bytes ÷ 125 MB/s. The RAM-resident part is ~100× faster, so ignore it. Then tok/s = 1 ÷ time.
4. **CPU state:** the share of time the CPU is busy ≈ arithmetic time ÷ total time. The rest is waiting on the disk.

*Worked example with made-up numbers:* a 900 MB file, 600 MB of RAM left for it, a 125 MB/s disk, and a host that moves 8.7 GB/s from RAM:

```
lower bound (only the part that doesn't fit is re-read):
   900 − 600 = 300 MB per token ÷ 125 MB/s = 2.4 s per token  →  0.42 tok/s
upper bound (the whole file is re-read every token):
   900 MB per token ÷ 125 MB/s = 7.2 s per token  →  0.14 tok/s
arithmetic, as if it were all in RAM: 0.9 GB ÷ 8.7 GB/s ≈ 0.10 s per token
CPU busy at the upper bound: 0.10 ÷ (7.2 + 0.10) ≈ 1.4%  →  ~99% of the time is waiting
```

*Your turn:* redo it with the real numbers. The KV cache and compute buffer come out of the ~570 MB first. Then use follow-up question 2 to decide which bound is closer.

*Method when it fits (t3.small, m7i):* use 1A backwards: **tok/s ≈ GB/s moved ÷ file size in GB.**
- Check: Qwen2.5-0.5B on the t3.micro: 8.7 GB/s ÷ 0.491 GB ≈ 17.7 tok/s, its measured speed. ✓
- Worked with a made-up file: a 1.0 GB file on a host that moves 8.7 GB/s → ~8.7 tok/s.
- For the t3.small, first check that it really fits: 1117 MB + KV cache + compute buffer vs. 2 GiB minus what the OS uses (on the t3.micro that was about 1 GiB − 570 MB ≈ 450 MB).

The row to notice: in the made-up example, fitting gives ~8.7 tok/s and not fitting gives ~0.14–0.42 tok/s, a **20–60× cliff** from a few hundred MB of RAM. That is the report's "largest model that fits" argument.

*Caveats:*
- 125 MB/s is the disk's baseline for large, sequential reads. Linux reads ahead in chunks when pages are touched in order, which helps, but scattered 4 KB reads would be much slower (gp3 also caps operations per second).
- With 2 vCPUs, the iowait column counts a vCPU only while *it* has a read pending, so the other may show up as idle instead. Look at iowait + idle together.

**Predict:**

| Host | RAM | Predicted decode tok/s | Predicted dominant CPU state | Measured tok/s | Measured CPU % (user / iowait) |
|---|---|---|---|---|---|
| t3.micro | 1 GiB | | | | |
| t3.small | 2 GiB | | | | |
| m7i-flex.large | 8 GiB | | | | |

Your prediction (draft from chat, 2026-12-12; decode estimate still to redo):

  a) If all of the model's weights can't fit in RAM, the utilization number I expect to increase will be iowait, since we'll have to wait for the remaining weights to be fetched from disk during decode before the next token can be generated. Decode speed will definitely decrease vs. a model that can completely sit in RAM; since we're bottlenecked by EBS read speed @125MB/s, 1 tok should take (depends on the vocab size of the model; don't know that number off the top of my head) 125MB / (# bytes per token for Qwen2.5-1.5B) = tok/s decode speed.

Follow-up questions:
1. Redo the decode estimate with **bytes of weights read from disk per token**, not the tokenizer's bytes per token. Give a lower and an upper bound: "only the part that doesn't fit is re-read" vs. "the whole file is re-read".
2. Linux drops the *least recently used* pages first. Each token reads the weights in the same order, start to finish. When the next token starts at the beginning again, are those first pages still in RAM? Which of your two bounds does that point to?
3. On the t3.small (2 GiB), does the cliff disappear completely? Check the file size against the RAM left after the OS.

---

## Experiment 2A: Speed vs. quantization level

> **Minimum (full effort, LFM2.5 only):** does Q8_0 vs. Q4_K_M **flip** on the m7i for LFM2.5 (yes / no)? On the t3.micro its Q8_0 ÷ Q4_K_M was 0.73. For the other four models: **faster / same / slower than LFM2.5**.

**Mechanism.**

*Two forces pull in opposite directions* (from Experiment 3a):
- **Fewer bits = less to fetch.** If decode is memory-bound, a smaller file is faster.
- **Fewer bits = more unpacking.** K-quants (Q6_K, Q5_K_M, Q4_K_M, Q3_K_M) pack weights in nested blocks with their own scales, so each weight takes more arithmetic to unpack. Q8_0 and Q4_0 are simple: a value times one scale.

It's like JPEG compression: a smaller file downloads faster, but takes longer to decode before you can see it. Which effect wins depends on whether the download or the decoding is the slow part, and the m7i has faster memory *and* faster arithmetic than the t3.micro.

*All files are ours.* Every level is made from the same F16 file with the same llama.cpp build, so the only difference between them is the quantization.

**Numbers to use.**

*Your t3.micro data for the same question* (`llama-bench` decode, tok/s). Ratio = Q8_0 ÷ Q4_K_M: above 1 means the bigger file was faster.

| Model | F16 | Q8_0 | Q4_K_M | Q4_0 | Q8_0 ÷ Q4_K_M |
|---|---|---|---|---|---|
| SmolLM2-360M | – | 24.1 | 21.8 | – | **24.1 ÷ 21.8 = 1.11** |
| LFM2.5-350M | – | 26.7 | 36.5 | 37.5 | 26.7 ÷ 36.5 = 0.73 |
| Granite-4.0-H-350M | – | 22.6 | 30.0 | – | 22.6 ÷ 30.0 = 0.75 |
| Mamba-370M | – | 18.0 | 22.3 | – | 18.0 ÷ 22.3 = 0.81 |
| Qwen2.5-0.5B | – | 18.5 | 17.7 | – | 18.5 ÷ 17.7 = 1.05 |
| *130M tier, for the F16 end:* SmolLM2-135M | 42.2 | 58.4 | 53.6 | – | 1.09 |
| Mamba-130M | 35.1 | 44.0 | 58.0 | – | 44.0 ÷ 58.0 = 0.76 |
| GPT-2 | 45.8 | 68.1 | 83.8 | – | 68.1 ÷ 83.8 = 0.81 |

*File sizes* (SmolLM2-360M; the others scale the same way): F16 725.6 MB, Q8_0 386 MB, Q4_K_M 270.6 MB. Q6_K, Q5_K_M, Q4_0 and Q3_K_M land in between, roughly in proportion to the bits-per-weight table in 2B. `llama-quantize` prints each exact size on Sunday.

*Method:* 1A's method, once per level.

1. **Fetch time** per level = file size ÷ ceiling (12.5 GB/s on the t3.micro).
2. **Arithmetic time** per level: if a file was arithmetic-bound on the t3.micro (actual time > fetch time), its actual time *is* its arithmetic time.
3. **On the m7i:** fetch ÷ 1.5, arithmetic ÷ *r*. Time per token = the larger of the two. tok/s = 1 ÷ time.

*Worked example, steps 1–2: SmolLM2-360M on the t3.micro:*

| Level | Fetch (size ÷ 12.5 GB/s) | Actual (1 ÷ tok/s) | Bound by |
|---|---|---|---|
| F16 | 725.6 MB → 58.0 ms | not measured | memory (see below) |
| Q8_0 | 386 MB → 30.9 ms | 1 ÷ 24.1 = 41.5 ms | arithmetic (41.5 > 30.9) |
| Q4_K_M | 270.6 MB → 21.6 ms | 1 ÷ 21.8 = 45.9 ms | arithmetic (45.9 > 21.6) |

Q4_K_M has fewer bytes, yet *more* arithmetic per token than Q8_0 (45.9 vs. 41.5 ms): that's the K-quant unpacking cost. For F16, the 135M tier shows the pattern: SmolLM2-135M F16 moved 0.271 GB × 42.2 = 11.4 GB/s, **91%** of the ceiling, so F16 is memory-bound.

*Step 3 on the m7i, at two values of r:*

| Level | m7i fetch | Arithmetic at *r* = 1.3 | tok/s at *r* = 1.3 | Arithmetic at *r* = 2.5 | tok/s at *r* = 2.5 |
|---|---|---|---|---|---|
| F16 | 38.7 ms | (below fetch) | **25.8** (memory) | (below fetch) | **25.8** (memory) |
| Q8_0 | 20.6 ms | 31.9 ms | **31.3** | 16.6 ms | **48.6** (memory) |
| Q4_K_M | 14.4 ms | 35.3 ms | **28.3** | 18.4 ms | **54.5** |
| Q8_0 ÷ Q4_K_M | | | **1.11** | | **0.89** |

The row to notice is the ratio. While both files are arithmetic-bound, they speed up by the same *r* and the ratio stays 1.11. Only when *r* is large enough for Q8_0 to hit the **memory** limit does the order flip and Q4_K_M win. So "is Q8_0 still faster on the m7i?" is really "is *r* bigger than the point where Q8_0 runs into memory?"

*Your turn:* pick your *r* from 1A and do steps 1–3 for each model. For the levels with no t3.micro data, assume the other K-quants (Q6_K, Q5_K_M, Q3_K_M) unpack at about Q4_K_M's cost per weight, and Q4_0 is cheap like Q8_0.

*Caveats:* the 12.5 GB/s ceiling is only the best your data shows. The ~1.5× memory figure is AWS's DDR5 vs. DDR4 claim. And a newer CPU can speed up some formats more than others (it has better 8-bit integer instructions, which suit Q8_0), so one *r* for every level is a simplification.

**Predict** decode tok/s on the m7i (long prompt). At minimum, rank the levels per model, fastest first:

| Model | Predicted fastest level | Q8_0 vs. Q4_K_M: which is faster? | Measured fastest | Measured Q8_0 / Q4_K_M |
|---|---|---|---|---|
| SmolLM2-360M | | | | |
| LFM2.5-350M | | | | |
| Granite-4.0-H-350M | | | | |
| Mamba-370M | | | | |
| Qwen2.5-0.5B | | | | |

*Context:* on the t3.micro, Q8_0 beat Q4_K_M for the SmolLM2 and Qwen transformers, but not for the others.

One sentence on why:

Follow-up question:
1. Where does F16 land? It has no unpacking at all, but it's the biggest file. What does its speed tell you about whether these models are memory-bound on the m7i?

---

## Experiment 2B: Quality vs. quantization level (perplexity)

> **Minimum (full effort, SmolLM2-360M):** **where the knee is**, i.e. which level perplexity starts rising fast below. LFM2.5 is out of this figure, and the worked example uses SmolLM2-135M, the same family.

**Mechanism.**

*Perplexity* measures how surprised a model is by real text (the same *Pride and Prejudice* passage for every file). Lower is better. A perplexity of 20 means the model was, on average, as unsure as if it were choosing between 20 equally likely next tokens.

*What quantization does to it.* Each weight is rounded to fewer bits, like rounding every price in a shop to the nearest dollar, then to the nearest $5. Small rounding barely changes the total; coarse rounding starts to add up. Compare only levels **of the same model**: perplexity is per token, and each tokenizer splits text differently.

| Level | ≈ bits per weight |
|---|---|
| F16 | 16 |
| Q8_0 | 8.5 |
| Q6_K | 6.6 |
| Q5_K_M | 5.7 |
| Q4_K_M | 4.9 |
| Q4_0 | 4.5 |
| Q3_K_M | 3.9 |

**Numbers to use.**

*Your creative-project perplexity* (`results/perplexity/`, published files, 24 chunks × 512 tokens). The `±` is llama.cpp's error estimate.

| Model | F16 | Q8_0 | Q4_K_M | % worse at Q4_K_M |
|---|---|---|---|---|
| SmolLM2-135M | 17.75 ± 0.60 | 17.83 | 18.35 | **+3.4% vs. F16** |
| Mamba-130M | 15.55 ± 0.51 | 15.95 | 24.54 | (24.54 − 15.55) ÷ 15.55 = +57.8% vs. F16 |
| GPT-2 | 36.51 ± 1.63 | 36.65 | 48.93 | (48.93 − 36.51) ÷ 36.51 = +34.0% vs. F16 |
| SmolLM2-360M | – | 13.68 ± 0.44 | 13.98 | (13.98 − 13.68) ÷ 13.68 = +2.2% vs. Q8_0 |
| Granite-4.0-H-350M | – | 25.82 ± 0.99 | 29.80 | (29.80 − 25.82) ÷ 25.82 = +15.4% vs. Q8_0 |
| Mamba-370M | – | 11.67 ± 0.36 | 15.15 | (15.15 − 11.67) ÷ 11.67 = +29.8% vs. Q8_0 |
| Qwen2.5-0.5B | – | 18.80 ± 0.64 | 19.31 | (19.31 − 18.80) ÷ 18.80 = +2.7% vs. Q8_0 |

*Method:*

1. **% worse** = (level − F16) ÷ F16 × 100.
2. **Is it real?** Compare the difference with the `±`. A difference smaller than the `±` isn't evidence of a loss.
3. **Find the slope:** % lost per bit removed between neighbouring levels, using the bits-per-weight table above. Where the slope jumps is the knee.
4. **Extrapolate** to the levels you haven't measured, assuming the slope stays at least as steep below the last point (it usually gets steeper).
5. **No F16 for a model?** Use Q8_0 as the baseline if Q8_0 ≈ F16 for similar models (check step 2 on the 130M tier).

*Worked example: SmolLM2-135M, all five steps:*

```
1. Q8_0:   (17.83 − 17.75) ÷ 17.75 = +0.45%
   Q4_K_M: (18.35 − 17.75) ÷ 17.75 = +3.4%
2. Q8_0 differs by 0.08, far inside ±0.60: no real loss.
   Q4_K_M differs by 0.60, about the size of the ±: a small, borderline loss.
3. slope F16 → Q8_0:    0.45% over 16 − 8.5 = 7.5 bits = 0.06% per bit
   slope Q8_0 → Q4_K_M: 2.95% over 8.5 − 4.9 = 3.6 bits = 0.8% per bit   (~13× steeper)
4. Q3_K_M is 1 bit below Q4_K_M:
   at the same slope:   3.4 + 0.8 ≈ +4.2%
   if the slope doubles: 3.4 + 1.6 ≈ +5.0%      → predict roughly +4–5%
5. For SmolLM2-135M, Q8_0 ≈ F16 (+0.45%, within error), so Q8_0 works as the
   baseline for SmolLM2-360M.
```

So for SmolLM2-135M the curve is flat down to Q8_0 and bends between Q8_0 and Q4_K_M: the knee is somewhere in Q6_K–Q4_K_M, and Sunday's extra levels will show where.

*Your turn:* fill in the `?` cells with step 1, run step 2 on each, and compare the **architectures**. A model that already lost a lot at Q4_K_M has its knee earlier (at more bits). Check step 5 for Mamba-130M before using Q8_0 as a baseline for Mamba-370M: is its Q8_0 loss inside the `±`?

*Caveats:*
- Those were published files, made by different people, some possibly with an importance matrix. Sunday's files are all made the same way from F16, so the numbers can shift. The ranking between architectures is the thing to predict.
- The `±` belongs to one measurement. Two files scored on the same text make correlated errors, so a real difference can be somewhat smaller than the `±`. Use it as a rough yardstick, not a strict test.

**Predict:** sketch perplexity against bits per weight for Granite-4.0-H-350M (or give % change vs. F16 at each level). Where is the *knee*, the level below which perplexity starts rising fast?

| Model | Predicted knee | Predicted % worse than F16 at Q4_K_M | Predicted % worse at Q3_K_M | Measured knee |
|---|---|---|---|---|
| Granite-4.0-H-350M | | | | |
| SmolLM2-360M | | | | |
| Mamba-370M | | | | |
| Qwen2.5-0.5B | | | | |

LFM2.5 is left out: its perplexity values were implausible in the creative project (see `results/perplexity/README.md`).

One sentence on why:

Follow-up questions:
1. Do small models (~350M) lose more from quantization than large ones would? *Hint: with fewer weights, does each one carry more of the model's knowledge?*
2. Combine 2A and 2B: which level would you deploy, per model? That answer goes straight into the report's recommendation.
