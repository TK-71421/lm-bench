#!/usr/bin/env bash
# One-time setup for the t3.micro benchmark instance. Safe to re-run.
#   - prints the hardware/OS facts the benchmarks depend on
#   - adds a swap file (crash guard only; runs that swap get flagged later)
#   - installs a pinned llama.cpp CPU build (prebuilt, or built from source if the
#     prebuilt binary can't run on this OS)
set -euo pipefail

LLAMA_BUILD="${LLAMA_BUILD:-b12600}"   # pinned so every result uses the same build
BASE="${BASE:-$HOME/llm}"
SWAP_SIZE_GB="${SWAP_SIZE_GB:-2}"

log() { printf '\n==> %s\n' "$*"; }

log "System"
. /etc/os-release
echo "OS:    $PRETTY_NAME"
echo "glibc: $(ldd --version | head -1)"
echo "CPU:   $(nproc) vCPU,$(grep -m1 'model name' /proc/cpuinfo | cut -d: -f2)"
free -m
df -h /

mkdir -p "$BASE"/{models,results,src}

log "Packages"
if command -v apt-get >/dev/null; then
  sudo apt-get update -y
  sudo apt-get install -y curl tar python3 libgomp1
elif command -v dnf >/dev/null; then
  # Amazon Linux 2023 ships curl-minimal; installing full curl conflicts with it.
  sudo dnf install -y tar python3 libgomp
else
  echo "Unknown package manager; install curl, tar, python3, libgomp manually." >&2
fi

log "Swap (${SWAP_SIZE_GB} GB, crash guard only)"
if swapon --show | grep -q '/swapfile'; then
  echo "Swap already enabled."
else
  sudo fallocate -l "${SWAP_SIZE_GB}G" /swapfile \
    || sudo dd if=/dev/zero of=/swapfile bs=1M count=$((SWAP_SIZE_GB * 1024))
  sudo chmod 600 /swapfile
  sudo mkswap /swapfile
  sudo swapon /swapfile
  grep -q '^/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
fi
# Prefer RAM; only swap under real memory pressure.
echo 'vm.swappiness=10' | sudo tee /etc/sysctl.d/99-llm-bench.conf >/dev/null
sudo sysctl -q -p /etc/sysctl.d/99-llm-bench.conf
swapon --show

log "llama.cpp $LLAMA_BUILD"
DEST="$BASE/llama.cpp-$LLAMA_BUILD"
mkdir -p "$DEST"
if [ ! -x "$DEST/llama-bench" ]; then
  tmp="$(mktemp -d)"
  url="https://github.com/ggml-org/llama.cpp/releases/download/$LLAMA_BUILD/llama-$LLAMA_BUILD-bin-ubuntu-x64.tar.gz"
  echo "Downloading $url"
  curl -fL --retry 3 "$url" -o "$tmp/llama.tar.gz"
  mkdir -p "$tmp/x"
  tar -xzf "$tmp/llama.tar.gz" -C "$tmp/x"
  bindir="$(dirname "$(find "$tmp/x" -type f -name llama-bench | head -1)")"
  cp -a "$bindir"/. "$DEST"/
  rm -rf "$tmp"
fi

if ! "$DEST/llama-server" --version >/dev/null 2>&1; then
  echo "Prebuilt binary does not run on this OS (usually a glibc mismatch)."
  echo "Building from source with one job; this takes a while on a t3.micro."
  if command -v apt-get >/dev/null; then
    sudo apt-get install -y git cmake build-essential
  else
    sudo dnf install -y git cmake gcc gcc-c++ make
  fi
  src="$BASE/src/llama.cpp"
  [ -d "$src" ] || git clone --depth 1 --branch "$LLAMA_BUILD" https://github.com/ggml-org/llama.cpp "$src"
  cmake -S "$src" -B "$src/build" -DCMAKE_BUILD_TYPE=Release -DLLAMA_CURL=OFF
  cmake --build "$src/build" -j1 --target llama-server llama-bench llama-cli
  rm -rf "$DEST" && mkdir -p "$DEST"
  cp -a "$src/build/bin"/. "$DEST"/
fi

ln -sfn "$DEST" "$BASE/llama.cpp"
"$BASE/llama.cpp/llama-server" --version 2>&1 | tee "$BASE/llama.cpp/BUILD_INFO.txt"

log "Done"
cat <<EOF
llama.cpp: $BASE/llama.cpp
Models:    $BASE/models
Results:   $BASE/results

Next:
  python3 download_models.py --dry-run     # check sizes and disk space
  python3 download_models.py               # download benchmark GGUFs
  ./baseline_bench.sh                      # llama-bench reference numbers
EOF
