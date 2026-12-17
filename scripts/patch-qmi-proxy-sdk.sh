#!/bin/sh
# Stage the bounded QRTR send retry into the SDK's libqrtr-glib package.
set -eu
SDK=${1:?usage: patch-qmi-proxy-sdk.sh SDK-DIR RELEASE}
RELEASE=${2:?usage: patch-qmi-proxy-sdk.sh SDK-DIR 24.10|25.12}
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
QRTR="$SDK/package/feeds/packages/libqrtr-glib/Makefile"
QMI="$SDK/package/feeds/packages/libqmi/Makefile"
[ -f "$QRTR" ] || { echo 'libqrtr-glib recipe missing from SDK' >&2; exit 1; }
[ -f "$QMI" ] || { echo 'libqmi recipe missing from SDK' >&2; exit 1; }
case "$RELEASE" in
  24.10)
    grep -qx 'PKG_VERSION:=1.2.2' "$QRTR"
    grep -qx 'PKG_VERSION:=1.34.0' "$QMI"
    ;;
  25.12)
    grep -qx 'PKG_VERSION:=1.2.2' "$QRTR"
    grep -qx 'PKG_VERSION:=1.36.0' "$QMI"
    ;;
  *) echo "unsupported release: $RELEASE" >&2; exit 1 ;;
esac
for recipe in "$QRTR" "$QMI"; do
  case "$RELEASE" in
    25.12) PKG_RELEASE=2512 ;;
    *) PKG_RELEASE=wayne1 ;;
  esac
  sed -i "s/^PKG_RELEASE:=.*/PKG_RELEASE:=$PKG_RELEASE/" "$recipe"
  grep -qx "PKG_RELEASE:=$PKG_RELEASE" "$recipe" || {
    echo "failed to set patched release in $recipe" >&2; exit 1;
  }
done
PATCHDIR=$(dirname "$QRTR")/patches
mkdir -p "$PATCHDIR"
cp "$ROOT/patches/libqrtr-glib-0001-retry-eagain.patch" \
   "$PATCHDIR/950-wayne-retry-eagain.patch"
test -s "$PATCHDIR/950-wayne-retry-eagain.patch"
printf '%s\n' "staged QRTR retry for $RELEASE in $PATCHDIR"
