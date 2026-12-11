/**
 * Your predictions and conclusions for the Findings page.
 *
 * EDIT THIS FILE: it's the written half of the page. The measured half is fetched live from
 * the backend. Your text was copied from docs/experiments.md.
 *   - `prediction: null` shows "Prediction pending". Fill it in BEFORE you look at the data.
 *   - `learned: null` shows "To be written". Write 2-4 sentences in your own words: what the
 *     numbers showed, and why (or why your prediction missed).
 */

// Experiment 1: how much text is a token?
export const exp1 = {
  prediction:
    "I'm naively ranking them according to n_vocab size, as we know that as vocabulary size grows (n_vocab), each token tends to cover more bytes causing bytes/token to increase, while each generation step gets slower.",
  // n_vocab from model_info; predictedRank: 1 = most bytes per token.
  rows: [
    { modelId: 'smollm2-135m', name: 'SmolLM2-135M', nVocab: 49152, predictedRank: 5 },
    { modelId: 'mamba-130m', name: 'Mamba-130M', nVocab: 50280, predictedRank: 4 },
    { modelId: 'lfm2.5-350m', name: 'LFM2.5-350M', nVocab: 65536, predictedRank: 3 },
    {
      modelId: 'granite-4.0-h-350m',
      name: 'Granite-4.0-H-350M',
      nVocab: 100352,
      predictedRank: 2,
    },
    { modelId: 'qwen2.5-0.5b', name: 'Qwen2.5-0.5B', nVocab: 151936, predictedRank: 1 },
  ],
  // Follow-up question 2, your answer.
  outputLayer:
    "896 × 151,936 = 136,134,656 parameters; 136,134,656 / 494,000,000 ≈ 0.276, ie ~27.6% of Qwen2.5-0.5B's parameters are dedicated to the output layer.",
  learned:
    "My ranking held, but the gains were much smaller than the vocabulary sizes suggest: tripling the vocabulary (49k → 152k) bought only about 10% more text per token (3.81 → 4.21 bytes). Granite's 100k vocabulary and Qwen's 152k tied exactly, so Qwen's extra entries go to other languages and code, not English. The cost is real though: Qwen's output layer is about 27% of its parameters, and in bytes per second SmolLM2-360M still beats Qwen (about 79 vs. 72 B/s), so the bigger vocabulary doesn't make up for the slower steps.",
};

// Experiment 2: what does context length cost in memory? Predicted kv_cache_mib per ctx size.
export const exp2 = {
  prediction:
    'KV bytes = 2 (K and V) × attention layers × ctx_size × n_head_kv × head_dim × bytes per number, using the numbers from model_info at one size, then scaling with ctx_size.',
  rows: [
    {
      modelId: 'smollm2-360m',
      name: 'SmolLM2-360M',
      layers: '32 / 32',
      predicted: { 512: 20, 2048: 80, 8192: 320 },
    },
    {
      modelId: 'qwen2.5-0.5b',
      name: 'Qwen2.5-0.5B',
      layers: '24 / 24',
      predicted: { 512: 6, 2048: 24, 8192: 96 },
    },
    {
      modelId: 'lfm2.5-350m',
      name: 'LFM2.5-350M',
      layers: '6 / 16',
      predicted: { 512: 6, 2048: 24, 8192: 96 },
    },
    {
      modelId: 'granite-4.0-h-350m',
      name: 'Granite-4.0-H-350M',
      layers: '4 / 32',
      predicted: { 512: 2, 2048: 8, 8192: 32 },
    },
    {
      modelId: 'mamba-370m',
      name: 'Mamba-370M',
      layers: '0 / 48',
      predicted: { 512: 0, 2048: 0, 8192: 0 },
    },
  ],
  // Follow-up question 3, your answer.
  hybridAnswer:
    'on a machine with limited compute resources (smaller memory, CPU power, GPU, VRAM, etc), this hybrid attention layer paradigm can retain similar performance levels to other models whilst keeping the KV_cache size smaller to something that can be stored on a small device such as a phone.',
  learned:
    "The KV-cache formula predicted every measured value exactly, and the architecture decides how fast memory grows: from ctx 512 to 8192, SmolLM2-360M's peak RAM grew by about 295 MB, LFM2.5 by about 97 MB, Granite by about 34 MB, and the Mamba models not at all. Hybrids get most of the benefit of an SSM while keeping a few attention layers for exact recall. Qwen grew less than its cache did and got flagged for paging at 8192: it was already close to the 1 GiB limit, so the OS evicted parts of its weights instead.",
};

// Experiment 2, follow-up 2: kv_cache_mib with a q8_0 cache instead of f16 (at ctx 2048).
export const exp2q8 = {
  prediction:
    'Worked out from the q8_0 format: 32 one-byte values plus a 2-byte scale = 34 bytes per 32 numbers = 1.0625 bytes per number vs. 2 for f16, so the cache should shrink to about 0.53× (SmolLM2-360M at ctx 2048: 80 → 42.5 MiB). Cost: each stored K/V value is rounded to 8 bits, a small loss of precision in attention.',
  learned:
    "The q8_0 cache measured exactly 0.531× the f16 size on every model, as the block format predicts, and it saved real RAM (SmolLM2-360M: 402 → 366 MB). It made decode slightly slower, because each value has to be unpacked again and reading the cache wasn't the bottleneck at short contexts. It's a memory trade, not a speed win: worth it when you need a longer context to fit.",
};

// Experiment 3: explain the baseline (llama-bench on EC2). Your explanations, verbatim.
export const exp3 = [
  {
    id: '3a',
    title: 'Q8_0 was as fast as or faster than Q4_K_M for the small transformers',
    explanation:
      "This means that weight quantization is not the bottleneck for the small transformer models, ie: memory is not the constraint in this scenario. It is likely the limited arithmetic/processing speed of the CPU. A more agressive quantization protocol (like Q4_K_M vs Q8_0) causes additional arithmetic demand on the CPU to unpack these weights once they've been fetched from memory.",
    learned:
      "This only held for the SmolLM2 and Qwen transformers. GPT-2, Mamba and both hybrids decoded clearly faster at Q4_K_M (e.g. LFM2.5: 36.5 vs. 26.7 tok/s), which fits memory-bound decode. So 'small models are compute-bound' isn't the full story: which quantization wins depends on the model's layer shapes and which compute kernels llama.cpp runs for them, so it has to be measured per model.",
  },
  {
    id: '3b',
    title: 'At the same ~350M size, LFM2.5 decoded much faster than SmolLM2-360M',
    explanation:
      'This is because LFM2.5 has far fewer attention layers than SmolLM2 (6 of 16 vs. 32 of 32), and half as many layers overall. Also, LFM has a hybrid attention layer scheme comprising of both convolutional layers and full attention that further expidites decode speed vs SmolLM2. Looking at how decode speed (measured as tok/s) compares across different (same sized) models with the same number of layers, decode speed still differes across these models (Granite is faster). This means that layer types have a stronger effect on decode speed than the amount of layers alone.',
    learned:
      'The data supports both causes. Granite and SmolLM2-360M both have 32 layers, but Granite decodes about 1.4× faster because most of its layers are Mamba-2 rather than attention, so layer type matters. LFM2.5 has half as many layers, mostly cheap convolutions, and is the fastest at about 1.7×, so layer count matters too. Since models differ in many ways at once, I can only say which explanation the data is consistent with, not prove one cause.',
  },
  {
    id: '3c',
    title:
      'The pure Mamba models had the slowest prefill, but decoded at about the same speed',
    explanation:
      "The prefil operation for a transformer model (not mamba) consists of matmul's over the entire input prompt's tokens (C/GPU intensive arithmetic). Mamba is a state space model (SSM) instead updates its state sequentially token by token where each step depends on its last step. The important difference is that transformers can handle prefill (the entire forward pass) in parallel vs SSM models like mamba must do their calculations sequentially and can't be parallelized, resulting in typically slower prefill speeds than transformer models.",
    learned:
      "Measured: Mamba-370M prefilled at 55 tok/s vs. 70 for SmolLM2-360M, but both decoded at about 22 tok/s. Prefill is where transformers' parallel matrix multiplies shine, while Mamba-1's scan has to go token by token; at decode everyone goes one token at a time, so the gap disappears. Granite's Mamba-2 layers prefilled much faster (134 tok/s), because Mamba-2 reworks the scan into chunks that can run in parallel.",
  },
];

// Experiment 4: decode speed with 1 vs 2 threads. Predict the speedup (e.g. "1.2×") first.
export const exp4 = {
  prediction: "The EC2 t3.micro instance these models are running on are quite small and have limited compute. Perhaps using additional threads might be able to increase decode speed significantly to help squeeze out more performance on this machine.",
  learned: "As we saw from the runs results going from 1 to 2 threads only sped up decode by 1.1 - 1.25x for each model. This is surprising coming from my naive understanding, however on further reading during the decode stage, each new output token depends on the one before it, thus I predict that using 2 threads does not yield much of a speed gain as one might naively expect. This is because even though one thread can perform its processes while the other is idling, as a consequence of the output token decoding process either thread depends on the output of the other to generate its next token, meaning both threads are forced to operate ~sequentially anyways. Multi/hyperthreading here does not yield much performance improvement.",
};

// In decode, each new output token depends on the one before it, thus I predict that using 2 threads does not yield much of a speed gain as one might naively expect. This is because even though one thread can perform its processes while the other is idling, as a consequence of the output token decoding process either thread depends on the output of the other to generate its next token, meaning both threads are forced to operate ~sequentially anyways. Multi/hyperthreading here does not yield much performance improvement.