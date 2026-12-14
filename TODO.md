# TODO

## CSE 5306 performance evaluation: write the predictions

The experiments ran (2026-12-13/14) and the report is done (`PerformanceReport.pdf`), but the
predict-then-measure predictions in [docs/experiments.md](docs/experiments.md) were never written.
Do them **before** looking at `results/perf/` or the report, so the comparison still means something.

Quick mode (see the note at the top of the CSE 5306 part): one number, range or direction plus one
sentence of why; about 10 minutes per section.

- [ ] **1A** Decode speed on the m7i-flex.large: an *r* range and LFM2.5's tok/s; the other models
      faster / same / slower than LFM2.5.
- [ ] **1B** Cost: which host is cheapest per token; is a 9.2x decode speedup plausible?
- [ ] **1C** TTFT: is the m7i's TTFT speedup bigger or smaller than its decode speedup?
- [ ] **1D** Threads: does the second thread help more or less on the m7i than on the t3.micro?
- [ ] **1E** Capacity cliff: lower and upper bounds for Qwen2.5-1.5B on the t3.micro, with the real numbers.
- [ ] **2A** Quantization speed: does Q8_0 vs. Q4_K_M flip on the m7i for LFM2.5? Others relative to LFM2.5.
- [ ] **2B** Quantization quality: where is SmolLM2-360M's knee?
- [ ] Then compare each prediction with the measurements and answer the follow-up questions.
