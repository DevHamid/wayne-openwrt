#!/bin/sh
# test-boot-gadget-bound.sh -- prove the ROM bootstrap cannot be wedged by the
# USB gadget build.
#
# Why this test exists: `echo $UDC > $G/UDC` is a kernel call, and on this
# dwc3-msm tree it can block. When the bootstrap ran usb_gadget_up in the
# foreground, that block stopped the whole boot (no mount, no switch_root, no
# network) and the phone sat on the Xiaomi logo. The bootstrap must therefore
# wait for the gadget with a hard bound and continue to the root handoff.
#
# The test extracts the real gadget section from overlay-system/init, points its
# absolute paths at a sandbox, and runs it with a usb_gadget_up that never
# returns. It must finish in about the bound (not hang), and it must print the
# "booting root anyway" warning.
set -u
REPO=${REPO:-$(cd "$(dirname "$0")/.." && pwd)}
INIT="$REPO/overlay-system/init"
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
fail=0
ok() { echo "PASS: $*"; }
no() { echo "FAIL: $*"; fail=$((fail + 1)); }

[ -f "$INIT" ] || { echo "FAIL: missing $INIT"; exit 1; }

# Slice out the gadget section: from the `/usb-gadget.sh` test up to (not
# including) the system-partition lookup.
awk '/^if \[ -r \/usb-gadget.sh \]/{on=1} /locating system partition/{on=0} on' "$INIT" > "$TMP/section.sh"
[ -s "$TMP/section.sh" ] || { echo "FAIL: could not extract the gadget section"; exit 1; }

# Sandbox the absolute paths and define a gadget builder that never finishes.
# The section is guarded by `[ -r /usb-gadget.sh ]`, so that path has to exist
# in the sandbox too, or the whole block is skipped and the test proves nothing.
: > "$TMP/usb-gadget.sh"
sed -e "s#/dev/console#$TMP/console#g" \
    -e "s#/dev/kmsg#$TMP/kmsg#g" \
    -e "s#/usb-gadget.sh#$TMP/usb-gadget.sh#g" \
    -e "s#/tmp/gadget.done#$TMP/gadget.done#g" \
    -e "s#/tmp/gadget.rc#$TMP/gadget.rc#g" \
    "$TMP/section.sh" > "$TMP/run.sh"
{
    echo 'usb_gadget_up() { sleep 120; return 0; }'
    echo 'rm -f ' "$TMP/gadget.done"
    cat "$TMP/run.sh"
} > "$TMP/test.sh"

start=$(date +%s)
sh "$TMP/test.sh" >/dev/null 2>&1
end=$(date +%s)
elapsed=$((end - start))

# The bound is 30 s. Allow slack for slow CI hosts but prove it did not wait
# for the never-returning builder.
if [ "$elapsed" -lt 45 ]; then
    ok "bounded wait returned in ${elapsed}s (builder sleeps 120s)"
else
    no "bounded wait took ${elapsed}s -- the bootstrap waited for the wedged builder"
fi

if grep -q 'booting root anyway' "$TMP/console" 2>/dev/null; then
    ok "console reports giving up on the gadget"
else
    no "no 'booting root anyway' warning on the console"
fi

if grep -q 'booting root anyway' "$TMP/kmsg" 2>/dev/null; then
    ok "the same warning reaches /dev/kmsg (survives a late-opened console)"
else
    no "the warning is missing from /dev/kmsg"
fi

if [ -e "$TMP/gadget.done" ]; then
    no "a completion marker appeared although the builder never returned"
else
    ok "no false completion marker"
fi

# And the normal path must still be recognised as complete.
rm -f "$TMP/console" "$TMP/kmsg" "$TMP/gadget.done"
{
    echo 'usb_gadget_up() { return 0; }'
    echo 'rm -f ' "$TMP/gadget.done"
    cat "$TMP/run.sh"
} > "$TMP/test-ok.sh"
sh "$TMP/test-ok.sh" >/dev/null 2>&1
if grep -q 'USB gadget setup complete' "$TMP/console" 2>/dev/null; then
    ok "a builder that returns is reported as complete"
else
    no "a builder that returns is not reported as complete"
fi
if grep -q 'booting root anyway' "$TMP/console" 2>/dev/null; then
    no "the give-up warning fired on a builder that returned"
fi

echo "---"
if [ "$fail" -eq 0 ]; then
    echo "all boot gadget-bound checks passed"
    exit 0
fi
echo "$fail check(s) failed"
exit 1
