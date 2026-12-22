#!/bin/sh
# Read-only collection. Never switches slots, provisions, powers, or disconnects.
set -u
umask 077
if [ "$#" -ne 2 ] || [ "$1" != '--confirmed-running-openwrt' ]; then
    printf '%s\n' 'Usage: sh collect-sim-switch-evidence.sh --confirmed-running-openwrt NEW_PRIVATE_DIRECTORY' >&2
    printf '%s\n' 'Run on the phone only AFTER the operator confirms recovery is complete. No SSH/reboot is performed.' >&2
    exit 2
fi
out=$2
case "$out" in
    /*) ;;
    *) printf '%s\n' 'Output directory must be absolute and new.' >&2; exit 2 ;;
esac
for required in timeout mmcli qmicli; do
    command -v "$required" >/dev/null 2>&1 || {
        printf 'Required command missing: %s\n' "$required" >&2
        exit 2
    }
done
[ -r /etc/openwrt_release ] && [ -d /sys/class/net ] || {
    printf '%s\n' 'Not a running OpenWrt system; no probe sent.' >&2
    exit 2
}
mkdir -m 700 "$out" || exit 2
report=$out/transcript.txt
# Explicit mode as well as umask: some host/filesystem adapters ignore umask.
: >"$report" || exit 2
chmod 600 "$report" || exit 2
exec >"$report" 2>&1
printf '%s\n' 'Wayne SIM-switch read-only evidence; contains private SIM/modem identifiers. Do not publish unredacted.'
printf '%s\n' 'Operator confirmed running OpenWrt. No slot/provisioning/power/bearer setter is included.'
run() {
    printf '\nCOMMAND:'
    for arg in "$@"; do printf ' %s' "$arg"; done
    printf '\n'
    timeout 20 "$@"
    rc=$?
    printf '\nEXIT: %s\n' "$rc"
}
boot_before=$(cat /proc/sys/kernel/random/boot_id)
printf '\nBOOT_BEFORE: %s\n' "$boot_before"
run cat /proc/uptime
run cat /etc/openwrt_release
run opkg status modemmanager libqmi qmi-utils
run mmcli --version
run qmicli --version
run mmcli -m any -K
run qmicli --help-all
run qmicli -p -d qrtr://0 --uim-get-supported-messages
# Get Card Status returns the array of cards/applications for BOTH slots.
# It has no per-slot input; do not invent --uim-get-card-status=2.
run qmicli -p -d qrtr://0 --uim-get-card-status
run qmicli -p -d qrtr://0 --uim-get-slot-status
run qmicli -p -d qrtr://0 --dms-get-capabilities
run qmicli -p -d qrtr://0 --nas-get-system-selection-preference
printf '\nCONTROL_PORT_INVENTORY (names only; no AT command sent):\n'
for port in /dev/smd* /dev/ttyHS* /dev/ttyUSB* /dev/ttyACM* /dev/wwan*; do
    [ ! -e "$port" ] || printf '%s\n' "$port"
done
run mmcli -m any -K
run cat /proc/uptime
boot_after=$(cat /proc/sys/kernel/random/boot_id)
printf '\nBOOT_AFTER: %s\n' "$boot_after"
if [ "$boot_before" != "$boot_after" ]; then
    printf '%s\n' 'INVALID: boot changed during collection. Do not combine these observations.'
    exit 1
fi
printf '%s\n' 'Collection finished; individual EXIT lines, not this script exit, determine query success.'
printf '%s\n' 'This is read-only evidence, NOT proof that SIM switching works or is impossible.'
