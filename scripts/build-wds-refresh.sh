#!/bin/bash
# build-wds-refresh.sh — cross-compile a static aarch64 `wayne-wds-refresh`
# for the OpenWrt (musl) rootfs. Same musl toolchain as build-rmtfs.sh /
# build-diagd.sh / build-uim-activate.sh (static musl, zero runtime deps).
#
# wayne-wds-refresh brings up the LTE data call over ONE QRTR socket:
# WDS Bind Mux Data Port (0x00A2) -> Start Network (0x0020) ->
# Get Current Settings (0x002d) -> configure rmnet_data<mux> (addr+route).
# This is the workaround for the wayne MM/qmicli blocker where Bind does not
# carry to Start across separate sockets (qmicli) or separate WDS clients (MM).
#
# It uses RAW AF_QIPCRTR sockets (linux/qrtr.h), NOT libqrtr / libqmi-glib,
# so it stays fully static and dependency-free.
#
# Output: $OUT_DIR/wayne-wds-refresh   (static aarch64 binary)
#
# Usage: build-wds-refresh.sh [OUT_DIR]   (default: ./build/wds-refresh-out)

set -euo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd)"
OUT_DIR="${1:-$REPO/build/wds-refresh-out}"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

DL(){ wget -q -O "$1" "$2" 2>/dev/null || curl -fsSL -o "$1" "$2"; }

echo "[*] fetching musl aarch64 cross toolchain"
TC="$WORK/toolchain"
mkdir -p "$TC"
# GitHub-hosted (musl.cc is unreachable from GH Actions runners).
DL "$WORK/tc.tar.xz" \
	https://github.com/userdocs/qbt-musl-cross-make/releases/download/2646/x86_64-aarch64-linux-musl.tar.xz
tar -C "$TC" -xJf "$WORK/tc.tar.xz"
CC="$TC/aarch64-linux-musl/bin/aarch64-linux-musl-gcc"
"$CC" --version | head -1

mkdir -p "$OUT_DIR"

echo "[*] building wayne-wds-refresh (static aarch64, raw AF_QIPCRTR)"
# -Wall so a wire-format struct typo fails the build rather than shipping a
# helper that silently cannot talk to the WDS service.
"$CC" -O2 -static -Wall -o "$OUT_DIR/wayne-wds-refresh" \
	"$REPO/tools/wayne-wds-refresh.c" \
	-D_GNU_SOURCE

echo "[*] done"
ls -l "$OUT_DIR/wayne-wds-refresh"
file "$OUT_DIR/wayne-wds-refresh" 2>/dev/null || true
