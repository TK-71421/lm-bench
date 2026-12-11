"""Reference-data parsing (results/ files). Passes from the start; no MongoDB needed."""

import json

from app.routers.reference import llama_bench_rows, perplexity_rows


def bench_line(fname, n_prompt, n_gen, ts):
    return json.dumps(
        {"model_filename": f"/x/{fname}", "n_prompt": n_prompt, "n_gen": n_gen, "avg_ts": ts, "stddev_ts": 1.0}
    )


def test_llama_bench_latest_wins(tmp_path):
    d = tmp_path / "ec2-baseline"
    d.mkdir()
    f = "SmolLM2-135M-Instruct-Q4_K_M.gguf"
    (d / "llama-bench-20261128.jsonl").write_text(bench_line(f, 512, 0, 100) + "\n" + bench_line(f, 0, 128, 50) + "\n")
    (d / "llama-bench-20261203.jsonl").write_text(bench_line(f, 0, 128, 55) + "\n")
    rows = {r["test"]: r for r in llama_bench_rows(tmp_path, "ec2")}
    assert rows["pp512"]["tok_s"] == 100 and rows["tg128"]["tok_s"] == 55
    assert rows["tg128"]["model_id"] == "smollm2-135m" and rows["tg128"]["family"] == "GQA"


def test_perplexity_joined_with_speed(tmp_path):
    (tmp_path / "ec2-baseline").mkdir()
    (tmp_path / "ec2-baseline" / "b.jsonl").write_text(bench_line("gpt2.Q8_0.gguf", 0, 128, 68.1) + "\n")
    (tmp_path / "perplexity").mkdir()
    (tmp_path / "perplexity" / "p.tsv").write_text(
        "file\tppl\tppl_err\tseconds\tsteal_pct\tstatus\n"
        "gpt2.Q8_0.gguf\t30.5\t0.9\t40\t0.0\tok\n"
        "gpt2.f16.gguf\t\t\t1\t0.0\tfailed\n"
    )
    [row] = perplexity_rows(tmp_path)
    assert row["model_id"] == "gpt2-124m" and row["quant"] == "Q8_0"
    assert row["ppl"] == 30.5 and row["decode_tok_s"] == 68.1
