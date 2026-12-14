"""tools/export_perf.py: the CSVs behind the report's figures. Synthetic rows shaped like
GET /api/results/summary; no MongoDB or worker needed."""

import csv
import importlib.util

import pytest

from app import config

spec = importlib.util.spec_from_file_location("export_perf", config.REPO_ROOT / "tools" / "export_perf.py")
ex = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ex)

OLD, NEW = "6750a0000000000000000001", "6760b0000000000000000001"  # ObjectIds: NEW was created later


def row(model="smollm2-360m", quant="Q4_K_M", host="t3.micro", prompt="short", threads=2, run=NEW, **metrics):
    return {
        "run_id": run,
        "model_id": model,
        "quant": quant,
        "instance_type": host,
        "config": {"prompt": prompt, "server": {"threads": threads}, "n_predict": 128},
        "decode_tok_s": 20.0,
        "prefill_tok_s": 70.0,
        "ttft_ms_p95": 7300.0,
        "usd_per_1m_tokens": 0.14,
        "flagged": False,
        **metrics,
    }


def read(path):
    with open(path, encoding="utf-8") as f:
        return list(csv.reader(f))


def test_fig1_newest_run_wins_and_missing_is_nan():
    rows = [
        row(decode_tok_s=21.8, run=OLD),
        row(decode_tok_s=22.5, run=NEW),  # a re-run of the same configuration
        row(host="m7i-flex.large", decode_tok_s=30.0),
        row(threads=1, decode_tok_s=18.0),  # thread sweep: not in Fig 1
        row(prompt="long", decode_tok_s=19.0),  # long prompt: not in Fig 1
        row(quant="x-Q4_K_M", decode_tok_s=99.0),  # our own file (Exp 2): never in Exp 1
    ]
    table = ex.exp1_figure(rows, "short", lambda r: r["decode_tok_s"])
    assert table[0] == ["model", "label", "t3micro", "t3small", "m7iflexlarge"]
    smol = next(r for r in table if r[0] == "smollm2-360m")
    assert smol[2:] == ["22.5", "nan", "30"]
    assert next(r for r in table if r[0] == "mamba-370m")[2:] == ["nan", "nan", "nan"]


def test_rows_without_host_are_dropped():
    assert ex.with_host([row(), row(host=None)]) == [row()]


def test_threads_speedup():
    rows = [row(threads=1, decode_tok_s=20.0), row(threads=2, decode_tok_s=24.0)]
    table = ex.exp1_threads(rows)
    assert table[1] == ["t3.micro", "smollm2-360m", "20", "24", "1.2"]


def test_exp2_uses_only_f16_and_own_files_on_its_host():
    rows = [
        row(quant="F16", prompt="long", host="m7i-flex.large", decode_tok_s=25.0),
        row(quant="x-Q8_0", prompt="long", host="m7i-flex.large", decode_tok_s=31.0),
        row(quant="Q8_0", prompt="long", host="m7i-flex.large", decode_tok_s=99.0),  # published: not Exp 2
        row(quant="x-Q8_0", prompt="long", host="t3.micro", decode_tok_s=99.0),  # wrong host
    ]
    speed = ex.exp2_speed(rows, "m7i-flex.large")
    assert {k: v["decode_tok_s"] for k, v in speed.items()} == {
        ("smollm2-360m", "F16"): 25.0,
        ("smollm2-360m", "x-Q8_0"): 31.0,
    }


def test_read_perplexity_maps_files_and_newer_tsv_wins(tmp_path):
    header = "file\tppl\tppl_err\tseconds\tsteal_pct\tstatus\n"
    (tmp_path / "perplexity-20261213-100000.tsv").write_text(
        header
        + "smollm2-360m.x-Q4_K_M.gguf\t14.5\t0.5\t60\t0\tok\n"
        + "SmolLM2-360M-Instruct-f16.gguf\t13.6\t0.4\t60\t0\tok\n"
        + "unknown.gguf\t1\t1\t1\t0\tok\n",
        encoding="utf-8",
    )
    (tmp_path / "perplexity-20261213-120000.tsv").write_text(
        header + "smollm2-360m.x-Q4_K_M.gguf\t14.2\t0.5\t60\t0\tok\n", encoding="utf-8"
    )
    ppl = ex.read_perplexity(sorted(tmp_path.glob("*.tsv")))
    assert ppl[("smollm2-360m", "x-Q4_K_M")]["ppl"] == 14.2
    assert ppl[("smollm2-360m", "F16")]["ppl"] == 13.6
    assert len(ppl) == 2


VMSTAT_LOG = """procs -----------memory---------- ---swap-- -----io---- -system-- -------cpu------- -----timestamp-----
 r  b   swpd   free   buff  cache   si   so    bi    bo   in   cs us sy id wa st gu                 UTC
 1  0      0 412000   2000 300000    0    0   120    10  150  300  5  2 92  1  0  0 2026-12-13 15:00:00
 2  0      0 410000   2000 300100    0    0     0     4  900 1200 96  3  1  0  0  0 2026-12-13 15:00:01
 2  0      0 410000   2000 300100    0    0    10     4  900 1200 94  3  3  0  0  0 2026-12-13 15:00:02
 0  1      0 409000   2000 300100    0    0 90000     4  900 1200 10  5 15 70  0  0 2026-12-13 15:00:03
"""


def test_parse_vmstat_skips_since_boot_line():
    samples = ex.parse_vmstat(VMSTAT_LOG)
    assert len(samples) == 3  # the 15:00:00 line is the average since boot
    when, v = samples[0]
    assert str(when) == "2026-12-13 15:00:01"
    assert v["us"] == 96 and v["wa"] == 0 and v["gu"] == 0


def test_vmstat_averaged_per_run_window(tmp_path):
    log = tmp_path / "m7i-flex.large-exp1-20261213T150000Z.log"
    log.write_text(VMSTAT_LOG, encoding="utf-8")
    (tmp_path / "m7i-flex.large-exp1-20261213T150000Z.runs.tsv").write_text(
        "run_id\tmodel_id\tgroup\tstart_utc\tend_utc\tstate\n"
        "r1\tsmollm2-360m\tprompt\t2026-12-13 15:00:01\t2026-12-13 15:00:02\tdone\n"
        "r2\tqwen2.5-1.5b\tcliff\t2026-12-13 15:00:03\t2026-12-13 15:00:03\tdone\n",
        encoding="utf-8",
    )
    rows = ex.vmstat_by_run(log)
    names = ["host", "preset", "model", "group", "run_id", "seconds", *ex.VMSTAT_COLS]
    by_model = {r[2]: dict(zip(names, r, strict=True)) for r in rows}
    smol, cliff = by_model["smollm2-360m"], by_model["qwen2.5-1.5b"]
    assert smol["host"] == "m7i-flex.large" and smol["preset"] == "exp1" and smol["seconds"] == 2
    assert smol["us"] == "95" and smol["bi"] == "5"
    assert cliff["wa"] == "70" and cliff["bi"] == "90000"


def test_export_writes_every_figure(tmp_path):
    rows = [row(), row(prompt="long"), row(quant="F16", prompt="long", host="m7i-flex.large")]
    ex.export(rows, {("smollm2-360m", "F16"): {"ppl": 13.6, "ppl_err": 0.4}}, [], tmp_path, "m7i-flex.large")
    names = {p.name for p in tmp_path.glob("*.csv")}
    assert {f"fig{i}" for i in range(1, 6)} <= {n[:4] for n in names}
    fig4 = read(tmp_path / "fig4_exp2_ppl.csv")
    assert "lfm25350m" not in fig4[0]  # LFM2.5's perplexity is left out
    assert fig4[1][:3] == ["F16", "16.0", "13.6"]
    fig2 = read(tmp_path / "fig2_exp1_ttft.csv")
    assert fig2[1][2] == "7.3"  # TTFT p95 in seconds


@pytest.mark.parametrize("name", ["m7i-flex.large", "t3.micro"])
def test_col_names_are_pgfplots_safe(name):
    assert ex.col(name).isalnum()
