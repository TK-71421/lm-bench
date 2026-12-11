#!/usr/bin/env bash
# Reference throughput for every downloaded GGUF, using llama.cpp's own llama-bench.
# The project's runner is later checked against these numbers.
#
# For each model it also records CPU steal time, major page faults, and swap use,
# so runs hit by t3 CPU-credit throttling or swapping can be spotted.
#
# Usage: ./baseline_bench.sh                 # all models
#        MODEL_GLOB='*Q4_K_M*' ./baseline_bench.sh
#        THREADS=1 REPS=3 ./baseline_bench.sh
set -euo pipefail

BASE="${BASE:-$HOME/llm}"
BENCH="$BASE/llama.cpp/llama-bench"
THREADS="${THREADS:-2}"
REPS="${REPS:-5}"
MODEL_GLOB="${MODEL_GLOB:-*.gguf}"
STAMP="$(date +%Y%m%d-%H%M%S)"
OUT="$BASE/results/llama-bench-$STAMP.jsonl"
META="$BASE/results/llama-bench-$STAMP.meta.tsv"
HZ="$(getconf CLK_TCK)"
NCPU="$(nproc)"

steal_ticks() { awk '/^cpu /{print $9}' /proc/stat; }
major_faults() { awk '/^pgmajfault/{print $2}' /proc/vmstat; }
swap_used_mb() { free -m | awk '/^Swap/{print $3}'; }

[ -x "$BENCH" ] || { echo "llama-bench not found at $BENCH; run setup_ec2.sh first." >&2; exit 1; }
mkdir -p "$BASE/results"

mapfile -t MODELS < <(find "$BASE/models" -type f -name "$MODEL_GLOB" ! -name '*.part' | sort)
[ "${#MODELS[@]}" -gt 0 ] || { echo "No models matching $MODEL_GLOB in $BASE/models" >&2; exit 1; }

echo "Benchmarking ${#MODELS[@]} files: threads=$THREADS reps=$REPS"
echo "Reminder: check CPUCreditBalance in CloudWatch first. A full run at 100% on 2 vCPUs burns ~2 credits/min."
printf 'file\tseconds\tsteal_pct\tmajor_faults\tswap_used_mb\tstatus\n' > "$META"

for m in "${MODELS[@]}"; do
  name="$(basename "$m")"
  echo "==> $name"
  s0="$(steal_ticks)"; f0="$(major_faults)"; t0="$(date +%s)"
  status=ok
  "$BENCH" -m "$m" -p 64,512 -n 128 -t "$THREADS" -r "$REPS" -o jsonl >> "$OUT" || status=failed
  t1="$(date +%s)"; s1="$(steal_ticks)"; f1="$(major_faults)"
  secs=$(( t1 - t0 > 0 ? t1 - t0 : 1 ))
  steal_pct="$(awk -v d=$(( s1 - s0 )) -v s="$secs" -v hz="$HZ" -v n="$NCPU" 'BEGIN{printf "%.1f", 100*d/(s*hz*n)}')"
  faults=$(( f1 - f0 ))
  swap="$(swap_used_mb)"
  printf '%s\t%s\t%s\t%s\t%s\t%s\n' "$name" "$secs" "$steal_pct" "$faults" "$swap" "$status" >> "$META"
  echo "    ${secs}s  steal=${steal_pct}%  major_faults=${faults}  swap_used=${swap}MB  $status"
  if awk -v p="$steal_pct" 'BEGIN{exit !(p > 5)}'; then
    echo "    WARNING: high steal time; the instance is likely throttled (out of CPU credits)."
  fi
done

echo
echo "Results:  $OUT"
echo "Run meta: $META"
column -t -s $'\t' "$META" 2>/dev/null || cat "$META"
