#!/bin/sh
# boot-timeline.sh — print when each modem bring-up stage happened, in uptime seconds.
#
# Run ON THE PHONE (root). Everything is derived from the kernel log and the
# system log, so no extra tooling is needed and nothing is modified.
#
# Why: "the modem is slow" is not actionable. This prints the deltas between the
# stages that can each be slow on their own:
#   PIL firmware  -> qrtr-ns -> ModemManager start -> qrtr port seen
#   -> rmnet_ipa0 net port seen -> bearer connected -> first default route
#
# Reading it: a big delta between two stages points at that stage, not at "the
# modem" in general. Example — a long gap before "MM start" means the system
# boot was slow, not the modem pairing.

set -u

uptime_s() {
    read up _rest < /proc/uptime
    echo "${up%.*}"
}

# dmesg prints "[   12.345678]"; turn that into an integer second count.
dmesg_uptime() {
    sed -n "s/^\[ *\([0-9]\+\)\..*${1}.*/\1/p" /tmp/.dmesg_cache 2>/dev/null | head -1
}

echo "uptime_now=$(uptime_s)"

# --- kernel log stage markers -------------------------------------------------
dmesg > /tmp/.dmesg_cache 2>/dev/null

mark() {
    label="$1"
    pattern="$2"
    t=$(dmesg_uptime "$pattern")
    [ -n "$t" ] && echo "stage $label at ${t}s"
}

mark "pil_firmware_start"  "subsys-pil.*sdm660.*Starting PIL for sdm660"
mark "pil_firmware_ready"  "subsys-pil.*sdm660: Brought out of reset"
mark "qrtr_ns_up"          "qrtr-ns"
mark "ipa_ready"           "ipa-wan.*register to IPA"
mark "ipa_teardown_error"  "ipa2_deregister_intf failed"

# --- user-space stage markers -------------------------------------------------
# logread lines carry "Tue Dec 19 19:53:40 2026" style stamps; the useful part is
# the message, and the ordering is enough to see which stage is late.
echo "--- user space (in log order) ---"
logread 2>/dev/null | grep -E "qrtr-ns|ModemManager|mm-netport|wayne-modem-boot|wayne-qmi-proxy|bearer|Simple.Connect|net port" \
    | awk '{ $1=""; $2=""; $3=""; $4=""; print }' | head -30

echo "--- current state ---"
echo "modem_state=$(mmcli -m any -K 2>/dev/null | sed -n 's/.*modem.generic.state *: //p' | head -1)"
echo "default_routes=$(ip route 2>/dev/null | grep -c '^default')"
echo "ipa_teardown_errors=$(dmesg 2>/dev/null | grep -c 'ipa2_deregister_intf failed')"
rm -f /tmp/.dmesg_cache
