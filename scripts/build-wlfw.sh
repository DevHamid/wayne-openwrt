#!/bin/bash
# Build the static aarch64 WLFW userspace half for downstream ICNSS v1.
# The kernel ICNSS path performs MSA/IND_REGISTER/CAP; this helper performs
# the userspace BDF/CAL/MAC phase that precedes the firmware FW_READY event.
set -euo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd)"
OUT_DIR="${1:-$REPO/build/wlfw-out}"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

DL() { wget -q -O "$1" "$2" 2>/dev/null || curl -fsSL -o "$1" "$2"; }

TC="$WORK/toolchain"
mkdir -p "$TC"
echo "[*] fetching musl aarch64 cross toolchain"
DL "$WORK/tc.tar.xz" \
  https://github.com/userdocs/qbt-musl-cross-make/releases/download/2646/x86_64-aarch64-linux-musl.tar.xz
tar -C "$TC" -xJf "$WORK/tc.tar.xz"
CC="$TC/aarch64-linux-musl/bin/aarch64-linux-musl-gcc"
"$CC" --version | head -1

mkdir -p "$OUT_DIR"
echo "[*] building static Wayne WLFW helper"
"$CC" -O2 -static -Wall -Wextra -Wconversion \
  -D_GNU_SOURCE -o "$OUT_DIR/wayne-wlfw" \
  "$REPO/tools/wayne-wlfw.c"

file "$OUT_DIR/wayne-wlfw" 2>/dev/null || true
ls -l "$OUT_DIR/wayne-wlfw"
