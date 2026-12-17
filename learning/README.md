# Learning plan: how LLM mechanisms shape hardware needs

Main course: Karpathy's Neural Networks: Zero to Hero + minbpe. After each lecture, a short "hardware lens"
exercise ties the mechanism to its hardware cost and to lm-bench's data.
Each lecture gets `learning/NN-topic/` with my notebook(s) and `notes.md` (prediction, result, one-sentence
explanation, open questions).

Rhythm: 2 h = 60–90 min video + typing, ~20 min lens, 2-line journal. 1 h = video only. 3 h = catch up or read.
If behind: L1–L8 first. Lens exercises can move to weekends. L9 and the extra reading are optional.

## Week 1
- [ ] L1 micrograd (`01-micrograd/`)
- [ ] L2 makemore: bigrams (`02-bigrams/`)
- [ ] L3 makemore: MLP (`03-mlp/`)
- [ ] Lens: MLP parameters + FLOPs per example by hand
- [ ] Lens: CPU vs. GPU training time at several batch sizes (why prefill suits GPUs)
- [ ] Lens: embedding/output-layer size vs. vocabulary (Qwen2.5-0.5B's output layer ≈ 27% of its weights)
- [ ] Mock exam 1

## Week 2
- [ ] L4 activations, gradients, BatchNorm (`04-batchnorm/`)
- [ ] L5 backprop ninja (`05-backprop-ninja/`)
- [ ] L6 WaveNet (`06-wavenet/`)
- [ ] Lens: quantize my MLP to int8 / int4, per-tensor vs. per-32-block scales, loss each time; weight histograms + outliers
- [ ] Mock exam 2

## Week 3
- [ ] Warm-up: 3Blue1Brown NN series ch. 5–7
- [ ] L7 Let's build GPT (`07-gpt/`)
- [ ] L8 GPT tokenizer + minbpe (`08-tokenizer/`)
- [ ] Lens A: KV cache in my GPT: decode speed + memory vs. context length, with and without
- [ ] Lens B: minbpe at 4 vocab sizes: bytes per token vs. vocab size
- [ ] Lens C: attention forward time vs. prompt length (TTFT growth)
- [ ] Check: why 2 threads barely help (hyper-threads share one core, not "tokens are sequential")
- [ ] Mock exam 3

## Week 4
- [ ] Read: Transformer Inference Arithmetic (kipply)
- [ ] Read: Making Deep Learning Go Brrrr (Horace He)
- [ ] Optional: roofline chapter, How to Scale Your Model
- [ ] Optional: Grootendorst's visual guides to Quantization and Mamba
- [ ] Optional: L9 reproduce GPT-2 124M, speed-up sections (Colab)
- [ ] Lens: arithmetic per byte for decode vs. prefill (roofline)
- [ ] Lens: predict GPT-2 124M decode tok/s on the t3.micro from ~12.5 GB/s, then measure (`gpt2-124m`)
- [ ] Lens: llama2.c: predict stories-model decode tok/s from file size ÷ bandwidth; measure run (fp32) vs. runq (Q8_0) on laptop and t3.micro
- [ ] Explain-the-result exercises from `TODO.md` (1A–1E, 2A–2B)
- [ ] Mock exam 4

## Reference code (read after building my own)
- nanochat `nanochat/engine.py`: KV-cache inference engine (after week 3 Lens A)
- llm.c `train_gpt2.c`: GPT-2 forward/backward as explicit C loops (after L5)

## Progress log
| Date | Lecture | Hours | Takeaway |
|---|---|---|---|
| 2026-12-17 | Setup | — | Plan, CLAUDE.md, `.venv` (torch 2.14.1+cu126, GPU OK). Next: L1 micrograd; write GPU-vs-CPU batch-32 prediction before L3. |
