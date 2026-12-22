#!/bin/bash
# build-uim-activate.sh — cross-compile a static aarch64 `wayne-uim-activate`
# for the OpenWrt (musl) rootfs. Same toolchain + raw-libqrtr recipe as
# build-rmtfs.sh / build-diagd.sh (static musl, zero runtime deps).
#
# wayne-uim-activate sends the raw QMI UIM 'Change Provisioning Session'
# (0x0038) over QRTR to initialize the UIM provisioning state machine, which
# is the fix for the wayne 'not-registered-searching' blocker (qmicli cannot
# send 0x0038 — see tools/wayne-uim-activate.c header for the full root cause).
#
# It uses raw libqrtr (linux-msm/qrtr @ 29e36ae) — the same static lib rmtfs
# uses — NOT libqmi-glib, so it stays static and glib-free.
#
# Output: $OUT_DIR/wayne-uim-activate   (static aarch64 binary, no runtime deps)
#
# Usage: build-uim-activate.sh [OUT_DIR]   (default: ./build/uim-activate-out)

set -euo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd)"
OUT_DIR="${1:-$REPO/build/uim-activate-out}"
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
AR="$TC/aarch64-linux-musl/bin/aarch64-linux-musl-ar"
"$CC" --version | head -1

mkdir -p "$OUT_DIR"

echo "[*] fetching + building raw libqrtr (static aarch64)"
QR="$WORK/qrtr"
mkdir -p "$QR"
DL "$WORK/qrtr.tgz" \
	https://codeload.github.com/linux-msm/qrtr/tar.gz/29e36ae164389580a0f8ea7a7fdb728140ae978d
tar -C "$QR" -xzf "$WORK/qrtr.tgz"
QR_SRC="$QR/qrtr-29e36ae164389580a0f8ea7a7fdb728140ae978d"
(cd "$WORK" && "$CC" -O2 -fPIC -c \
	"$QR_SRC/lib/logging.c" "$QR_SRC/lib/qmi.c" "$QR_SRC/lib/qrtr.c" \
	-I"$QR_SRC/include")
"$AR" rcs "$OUT_DIR/libqrtr.a" "$WORK"/logging.o "$WORK"/qmi.o "$WORK"/qrtr.o
cp "$QR_SRC/include/libqrtr.h" "$OUT_DIR/"

echo "[*] building wayne-uim-activate (static aarch64)"
# -Wall so a wire-format struct typo fails the build rather than shipping a
# daemon that silently cannot talk to the UIM service.
"$CC" -O2 -static -Wall -o "$OUT_DIR/wayne-uim-activate" \
	"$REPO/tools/wayne-uim-activate.c" \
	-I"$OUT_DIR" -L"$OUT_DIR" \
	-lqrtr \
	-D_GNU_SOURCE

echo "[*] done"
ls -l "$OUT_DIR/wayne-uim-activate"
file "$OUT_DIR/wayne-uim-activate" 2>/dev/null || true
