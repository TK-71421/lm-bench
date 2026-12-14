#!/usr/bin/env bash
# Quality vs. speed: perplexity of every GGUF on the same held-out text.
#
# Perplexity = how surprised the model is by real text (lower is better). Comparing the
# quantizations of ONE model shows how much quality each compression level costs. Values
# are not comparable across models with different tokenizers (per-token, not per-byte).
#
# Text: Pride and Prejudice (Project Gutenberg #1342, public domain), ~80 KB from after the
# opening chapter used as the benchmark prompt. Fixed: CHUNKS x CTX tokens per model.
#
# Usage: bash perplexity.sh                      # all models
#        MODEL_GLOB='*Q8_0*' bash perplexity.sh  # some
# Output: ~/llm/results/perplexity-<stamp>.tsv
set -euo pipefail

BASE="${BASE:-$HOME/llm}"
LLAMA="$BASE/llama.cpp"
MODEL_GLOB="${MODEL_GLOB:-*.gguf}"
CTX="${CTX:-512}"
CHUNKS="${CHUNKS:-24}"
THREADS="${THREADS:-2}"
# Tokens per batch; 2048 = 4 chunks of 512 scored side by side (llama-perplexity's default).
# The result is the same either way. Mamba-1 crashes with 2048 on b12600 (m7i), so use BATCH=512.
BATCH="${BATCH:-2048}"
TEXT="$BASE/data/eval-pride-and-prejudice.txt"
OUT="$BASE/results/perplexity-$(date +%Y%m%d-%H%M%S).tsv"

mkdir -p "$BASE/data" "$BASE/results" "$BASE/logs"
if [ ! -s "$TEXT" ]; then
  echo "Downloading evaluation text (Project Gutenberg #1342)"
  curl -fsSL https://www.gutenberg.org/cache/epub/1342/pg1342.txt -o "$BASE/data/pg1342.txt"
  python3 - "$BASE/data/pg1342.txt" "$TEXT" <<'EOF'
import sys
raw = open(sys.argv[1], encoding="utf-8-sig").read()
body = raw.split("*** START", 1)[1].split("\n", 1)[1].split("*** END", 1)[0]
start = body.index("Chapter 2") if "Chapter 2" in body else body.upper().index("CHAPTER II")
open(sys.argv[2], "w", encoding="utf-8").write(body[start:start + 80_000])
EOF
fi
echo "Text: $(wc -c < "$TEXT") bytes; ctx=$CTX chunks=$CHUNKS threads=$THREADS batch=$BATCH"

steal_total() { awk '/^cpu /{print $9, $2+$3+$4+$5+$6+$7+$8+$9}' /proc/stat; }

printf 'file\tppl\tppl_err\tseconds\tsteal_pct\tstatus\n' > "$OUT"
for f in $(find "$BASE/models" -name "$MODEL_GLOB" -name '*.gguf' | sort); do
  name="$(basename "$f")"
  echo "==> $name"
  read -r s0 t0 < <(steal_total); start=$(date +%s)
  log="$BASE/logs/perplexity-$name.log"
  if "$LLAMA/llama-perplexity" -m "$f" -f "$TEXT" -c "$CTX" --chunks "$CHUNKS" -t "$THREADS" -b "$BATCH" > "$log" 2>&1; then
    status=ok
  else
    status=failed
  fi
  read -r s1 t1 < <(steal_total); secs=$(( $(date +%s) - start ))
  steal=$(awk -v a="$s0" -v b="$s1" -v c="$t0" -v d="$t1" 'BEGIN{ if (d>c) printf "%.1f", 100*(b-a)/(d-c); else print 0 }')
  # "Final estimate: PPL = 12.3456 +/- 0.12345"
  read -r ppl err < <(grep -oE 'Final estimate: PPL = [0-9.]+ \+/- [0-9.]+' "$log" | awk '{print $5, $7}') || true  # no estimate (crash): empty
  printf '%s\t%s\t%s\t%s\t%s\t%s\n' "$name" "${ppl:-}" "${err:-}" "$secs" "$steal" "$status" | tee -a "$OUT"
done
echo "Results: $OUT"
