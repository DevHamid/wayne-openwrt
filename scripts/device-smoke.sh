#!/bin/sh
# Read-only post-flash smoke check for a wayne pocket-modem image.
#
# Runs entirely on the device: no writes to modem, radio or power nodes, no
# reboots, no network configuration changes. Prints one PASS/FAIL line per layer
# so a failing layer is obvious without reading the whole dump.
#
# Usage:  sh device-smoke.sh [host-to-test]
# BusyBox notes: no timeout applet, no pgrep -a, no nc -z. Bound every probe by
# hand and never trust `nc` exit codes on this image.

HOST=${1:-1.1.1.1}
fail=0

say() { printf '%-28s %s\n' "$1" "$2"; }
ok() { say "$1" "PASS $2"; }
bad() { say "$1" "FAIL $2"; fail=$((fail + 1)); }
skip() { say "$1" "SKIP $2"; }

echo "== image =="
cat /etc/wayne-build.json 2>/dev/null | grep -E '"(rootfs|repository_commit|kernel_banner)"' | cut -c1-120

echo "== ownership =="
# ModemManager refuses connection.d helpers it does not consider root-owned, and
# the managed ipk carries the CI build user's ids unless the archive is packed
# with --owner=0. A non-root file here silently kills the bearer.
off=$(find /usr/lib/ModemManager /usr/libexec/ModemManager -not -user root 2>/dev/null | head -5)
[ -z "$off" ] && ok ownership "ModemManager tree is root-owned" \
    || bad ownership "non-root: $(echo "$off" | tr '\n' ' ')"

echo "== wifi =="
if [ -d /sys/class/ieee80211/phy0 ]; then
    ok wifi-phy "phy0 registered"
    if iw dev wlan0 info >/dev/null 2>&1; then
        ok wifi-iface "wlan0 $(iw dev wlan0 info | awk '/ssid/{print $2}')"
    else
        bad wifi-iface "wlan0 missing"
    fi
else
    bad wifi-phy "no PHY registered (Network->Wireless will be empty)"
fi

echo "== modem =="
mmcli -L 2>/dev/null | grep -q Modem && ok mm-detect "modem object present" \
    || bad mm-detect "no modem object"
state=$(mmcli -m any 2>/dev/null | awk -F': ' '/state:/{print $2; exit}')
[ -n "$state" ] && ok mm-state "$state" || bad mm-state "unreadable"
bearer=$(mmcli -m any 2>/dev/null | awk -F'paths: ' '/Bearer.*paths/{print $2; exit}')
echo "   bearer: ${bearer:-none}"

echo "== data path =="
if ip -br addr show rmnet_data0 2>/dev/null | grep -q 'inet '; then
    ok rmnet-addr "$(ip -br addr show rmnet_data0 | awk '{print $3}')"
    gw=$(ip route 2>/dev/null | awk '/^default/{print $3; exit}')
    [ -n "$gw" ] && ok default-route "$gw" || bad default-route "no default route"
    # TCP by IP literal: ICMP is filtered by this carrier, so ping proves nothing.
    code=$(curl -s -m 12 -o /dev/null -w '%{http_code}' "http://$HOST" 2>/dev/null)
    case "$code" in 000|"") bad tcp-egress "no reply from $HOST (code=$code)";;
        *) ok tcp-egress "http://$HOST -> $code";; esac
    # QMI-plane vs host-plane counters: a big gap means the IPA path is one-way.
    qmi=$(mmcli -b "${bearer##*/}" 2>/dev/null | awk -F': ' '/bytes rx/{print $2; exit}')
    host=$(cat /sys/class/net/rmnet_data0/statistics/rx_packets 2>/dev/null)
    echo "   qmi-rx=${qmi:-?} host-rx-packets=${host:-?}"
else
    bad rmnet-addr "rmnet_data0 has no address (proto setup did not complete)"
fi

echo "== dns =="
if nslookup openwrt.org 127.0.0.1 >/dev/null 2>&1; then
    ok dns "127.0.0.1 answers"
else
    bad dns "dnsmasq on 127.0.0.1 did not answer"
fi

echo
[ "$fail" -eq 0 ] && echo "RESULT: all checks passed" || echo "RESULT: $fail check(s) failed"
