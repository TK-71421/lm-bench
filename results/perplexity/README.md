# Perplexity per quantization (quality vs. speed)

`worker/setup/perplexity.sh` on the EC2 t3.micro: llama.cpp b12600 `llama-perplexity`, 24 chunks × 512 tokens
of *Pride and Prejudice* (Project Gutenberg #1342, from Chapter II on, ~80 KB), 2 threads. Lower is better.

**Compare only quantizations of the same model.** Perplexity is per token, and each tokenizer splits the text
differently, so values are not comparable across models.

## LFM2.5-350M: results are suspect, excluded

All four LFM2.5 files score 380-2900, far above every other model (12-50), and Q8_0 scores *worse* than the
QAD-Q4_0 file, which is the opposite of what quantization should do. The same files generate coherent text
through llama-server. Checks done (2026-12-04), none changed the picture:

| Check | Q8_0 result |
|---|---|
| batch 2048 (4 sequences in parallel) vs. 512 (1 sequence), 4 chunks | 792.7 both |
| micro-batch 64 vs. 1 (token by token), 2 chunks | 605.5 vs. 610.9 |

So it is not a batching problem in the hybrid convolution layers. Most likely LFM2.5 is incompatible with how
`llama-perplexity` scores raw text (for example BOS / chat-format expectations of this instruct model). The
API marks these rows `suspect: true`.
