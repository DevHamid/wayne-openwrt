#!/bin/sh
# Fetch Alpine's static aarch64 BusyBox into $1 (default: tc/busybox).
#
# Why this is a script and not a pinned URL: Alpine prunes superseded package
# revisions from its CDN, so a hard version pin rots. The v3.22 pin
# busybox-static-1.37.0-r20.apk 404'd on a GitHub runner (wget exit 8) while
# r21 was the only revision in the published index, which killed every
# Build OpenWrt Wayne run at "Download busybox-static" (2026-12-14).
# Resolve the current revision from the signed package index instead.
#
# The index (APKINDEX.tar.gz) is authoritative and complete; a directory
# listing is not guaranteed to be, so it is only a fallback.
set -eu

OUT=${1:-tc/busybox}
REPO=v3.22/main/aarch64
BASE=https://dl-cdn.alpinelinux.org/alpine/$REPO
# Last known-good pin, used only if the index cannot be read.
FALLBACK=1.37.0-r21

TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT

resolve_from_index() {
	curl -fsSL --retry 3 -o "$TMP/APKINDEX.tar.gz" "$BASE/APKINDEX.tar.gz" || return 1
	tar -xzOf "$TMP/APKINDEX.tar.gz" APKINDEX 2>/dev/null \
		| awk -F: '/^P:busybox-static$/ { found=1 } found && /^V:/ { print substr($0, 3); exit }'
}

resolve_from_listing() {
	curl -fsSL --retry 3 "$BASE/" \
		| grep -o 'busybox-static-[0-9][0-9A-Za-z._-]*\.apk' \
		| sed 's/\.apk$//' | sort -V | tail -1
}

VER=$(resolve_from_index || true)
[ -n "${VER:-}" ] || VER=$(resolve_from_listing || true)
if [ -z "${VER:-}" ]; then
	echo "::warning::could not resolve busybox-static from $BASE; using pinned $FALLBACK"
	VER=$FALLBACK
fi

PKG=busybox-static-$VER
echo "Downloading $PKG from $BASE"
if ! curl -fsSL --retry 3 -o "$TMP/busybox.apk" "$BASE/$PKG.apk"; then
	echo "::warning::$PKG.apk missing at $BASE; trying pinned $FALLBACK"
	PKG=busybox-static-$FALLBACK
	curl -fsSL --retry 3 -o "$TMP/busybox.apk" "$BASE/$PKG.apk"
fi

# .apk is a tar.gz holding bin/busybox.static
tar -xzf "$TMP/busybox.apk" -C "$TMP" bin/busybox.static
mkdir -p "$(dirname "$OUT")"
mv "$TMP/bin/busybox.static" "$OUT"
chmod +x "$OUT"

# The runner is x86_64: this AArch64 binary must never execute here, only
# its ELF header may be inspected.
readelf -h "$OUT" | grep -q 'Machine:.*AArch64' || {
	echo "::error::$OUT is not an AArch64 ELF"
	exit 1
}
echo "$PKG -> $OUT ($(stat -c%s "$OUT") bytes)"
