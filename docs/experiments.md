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

- on a machine with limited compute resources (smaller memory, CPU power, GPU, VRAM, etc), this hybrid attention layer paradigm can retain similar performance levels to other models whilst keeping the KV_cache size smaller to something that can be stored on a small device such as a phone. Running a frontier model on these kind of devices is infeasible because of the massive memory and compute requirements needed as well as the compute speed users expect.

Also, at ctx 8192, LFM2.5's cache is 96 MiB and SmolLM2-360M's is 320 MiB, at about the same parameter count. That's 3.3× less memory.
Each decode step also reads less cache, which links to 3b's speed difference.
Remove "retain similar performance". We haven't shown that, and your own perplexity data marks LFM2.5 as suspect.
Remove the frontier-model sentence. It's off-topic.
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

  a) In  decode, each new output token depends on the one before it, thus using 2 threads does not yield much of a speed gain as one might naively expect. This is because even though one thread can perform its processes while the other is idling, as a consequence of the output token decoding process either thread depends on the output of the other to generate its next token, meaning both threads are forced to operate ~sequentially anyways. Multi/hyperthreading here does not yield much performance improvement.

- **Experiment 5, CPU credits:** what happens to steal % and tok/s if the credit balance runs out mid-sweep?
  - *Intuition:* t3 instances run on CPU credits, like a battery for full speed. They earn 12 credits an hour, and full load spends about 2 a minute. When the battery is empty in "standard" mode, AWS holds the CPU at its baseline share, and the leftover time goes to other customers on the same machine. Steal % is how much time your VM wanted the CPU but had to wait for it. (In "unlimited" mode it doesn't slow down; the extra is billed instead. Check which mode yours uses.)
- **Experiment 6, prompt length vs. TTFT:** for each architecture, does TTFT grow linearly with prompt length?
  - *Intuition:* time to first token (TTFT) is mostly prefill. In attention, every prompt token compares itself with every earlier token, so the number of comparisons grows faster than the prompt does. An SSM does a fixed amount of work per token. Then ask which part of the work actually dominates at the prompt lengths you can test.
