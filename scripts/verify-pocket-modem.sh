#!/bin/sh
# On-device verification for the pocket-modem finish line.
#
# Runs ON THE PHONE (busybox sh; no bash, no `timeout` applet, no `pgrep -a`).
# Every line is `CHECK|<name>|<PASS|FAIL|WARN|INFO>|<detail>` so the host side
# can grep for FAIL without parsing prose. Read-only: it never writes UCI,
# never toggles a radio, never reboots, never touches a partition.
#
# Usage (from the PC):  ssh root@192.168.1.1 'sh -s' < scripts/verify-pocket-modem.sh
# Or copy to /tmp and run: sh /tmp/verify-pocket-modem.sh

BUILD_JSON=/etc/wayne-build.json
APP_BUNDLE=/www/luci-static/resources/wayne-dash/app.js
RADIO_STATUS=/var/run/wayne-radio/status.json
LAST_CRASH=/wayne-last-crash
STATE_DIR=/wayne-state

out() { printf 'CHECK|%s|%s|%s\n' "$1" "$2" "$3"; }
have() { command -v "$1" >/dev/null 2>&1; }

# ---------------------------------------------------------------- identity
if [ -f "$BUILD_JSON" ]; then
    commit=$(sed -n 's/.*"repository_commit"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' "$BUILD_JSON" | head -1)
    runid=$(sed -n 's/.*"source_run"[^0-9]*\([0-9]*\).*/\1/p' "$BUILD_JSON" | head -1)
    out build-commit INFO "${commit:-unknown}"
    out build-source-run INFO "${runid:-unknown}"
else
    out build-commit WARN "no $BUILD_JSON on this image"
fi
out kernel INFO "$(uname -r) $(uname -v)"
out uptime-seconds INFO "$(cut -d' ' -f1 /proc/uptime)"

# ------------------------------------------------------------ app package
appver=$( (opkg list-installed 2>/dev/null | awk '/^luci-app-wayne-modemmanager /{print $3}') \
          || (apk info -e luci-app-wayne-modemmanager 2>/dev/null && apk list -I 2>/dev/null | awk '/wayne-modemmanager/{print $1}') )
out app-version INFO "${appver:-not-installed}"

if [ -f "$APP_BUNDLE" ]; then
    size=$(wc -c < "$APP_BUNDLE" 2>/dev/null)
    out app-bundle-size INFO "${size:-0} bytes"
    for token in fadeSlide page-fade hamburger reapply_boot "Power off"; do
        if grep -q -- "$token" "$APP_BUNDLE" 2>/dev/null; then
            out "app-token:$token" PASS present
        else
            out "app-token:$token" FAIL missing
        fi
    done
else
    out app-bundle FAIL "no $APP_BUNDLE"
fi

# ----------------------------------------------------------------- modem
mboot=$(cat /sys/class/modem-boot/modem0/state 2>/dev/null)
out modem-boot-state INFO "${mboot:-absent}"

if have mmcli; then
    mm=$(mmcli -m any -K --timeout=8 2>/dev/null)
    state=$(printf '%s\n' "$mm" | awk -F' *: *' '$1 ~ /modem\.generic\.state$/ {print $2; exit}')
    reg=$(printf '%s\n' "$mm" | awk -F' *: *' '$1 ~ /registration-state$/ {print $2; exit}')
    ports=$(printf '%s\n' "$mm" | awk -F' *: *' '$1 ~ /modem\.generic\.ports$/ {print $2; exit}')
    out modem-state INFO "${state:-none}"
    out modem-registration INFO "${reg:-none}"
    case "$ports" in
        *qrtr0*) out modem-port-qrtr PASS present ;;
        '')      out modem-port-qrtr WARN "mmcli returned no ports" ;;
        *)       out modem-port-qrtr FAIL "no qrtr0 in: $ports" ;;
    esac
    case "$state" in
        registered|connected) out modem-usable PASS "$state" ;;
        enabled|searching)    out modem-usable WARN "$state" ;;
        '')                   out modem-usable FAIL "no modem object" ;;
        *)                    out modem-usable FAIL "$state" ;;
    esac
else
    out modem-usable FAIL "mmcli not installed"
fi

# data path: the mux child must carry the carrier address, not just exist
if [ -d /sys/class/net/rmnet_data0 ]; then
    flags=$(cat /sys/class/net/rmnet_data0/flags 2>/dev/null)
    v4=$(ip -4 addr show rmnet_data0 2>/dev/null | awk '/inet /{print $2; exit}')
    out data-rmnet-data0 INFO "flags=${flags:-?} addr=${v4:-none}"
    case "$v4" in
        ''|none) out data-ip FAIL "rmnet_data0 has no IPv4" ;;
        *)       out data-ip PASS "$v4" ;;
    esac
else
    out data-rmnet-data0 FAIL "rmnet_data0 missing (no data path)"
fi
if have ping; then
    if ping -c2 -W3 -I rmnet_data0 1.1.1.1 >/dev/null 2>&1; then
        out data-egress PASS "icmp out via rmnet_data0"
    else
        out data-egress FAIL "no reply from 1.1.1.1 via rmnet_data0"
    fi
fi

# ------------------------------------------------------- crash signature
if have dmesg; then
    for pat in "Fatal error on the modem" "Task starvation" "ipa_q6_clnt_svc_arrive" "ipa2_deregister_intf" "subsystem_restart"; do
        n=$(dmesg 2>/dev/null | grep -c -- "$pat")
        if [ "${n:-0}" -eq 0 ]; then out "crash:$pat" PASS 0; else out "crash:$pat" FAIL "$n hit(s)"; fi
    done
fi
if [ -d "$LAST_CRASH" ]; then
    out last-crash-dir INFO "$(ls "$LAST_CRASH" 2>/dev/null | tr '\n' ' ')"
else
    out last-crash-dir WARN "absent (pstore not persisted this boot)"
fi
if [ -d /sys/fs/pstore ]; then
    n=$(ls /sys/fs/pstore 2>/dev/null | wc -l)
    out pstore-entries INFO "$n"
fi
if [ -d "$STATE_DIR" ]; then
    out modem-boot-state-dir INFO "$(ls "$STATE_DIR" 2>/dev/null | tr '\n' ' ')"
    out modem-boot-failures INFO "$(cat "$STATE_DIR/modem-fail-count" 2>/dev/null || echo 0)"
    if [ -f "$STATE_DIR/crash-sig.log" ]; then
        out crash-sig-bytes INFO "$(stat -c%s "$STATE_DIR/crash-sig.log" 2>/dev/null)"
    else
        out crash-sig-bytes WARN "no crash-sig.log"
    fi
fi
if [ -x /usr/lib/wayne/wayne-modem-guard ]; then
    out modem-guard PASS present
else
    out modem-guard FAIL missing
fi
if [ -x /usr/lib/wayne/wayne-modem-quiesce.sh ]; then
    out modem-quiesce PASS present
else
    out modem-quiesce FAIL missing
fi

# ------------------------------------------------------ radio persistence
out radio-reapply-boot INFO "$(uci -q get wayne-radio.main.reapply_boot 2>/dev/null || echo unset)"
out radio-saved-bands INFO "$(uci -q get wayne-radio.main.saved_bands 2>/dev/null || echo none)"
out radio-saved-modes INFO "$(uci -q get wayne-radio.main.saved_modes 2>/dev/null || echo none)"
if [ -f "$RADIO_STATUS" ]; then
    ss=$(sed -n 's/.*"state"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' "$RADIO_STATUS" | head -1)
    sb=$(sed -n 's/.*"state_settable"[[:space:]]*:[[:space:]]*\(true\|false\).*/\1/p' "$RADIO_STATUS" | head -1)
    out radio-collector INFO "state=${ss:-?} state_settable=${sb:-?}"
fi

# ------------------------------------------------------------------ wifi
if have iw; then
    out wifi-devices INFO "$(iw dev 2>/dev/null | awk '/Interface/{printf "%s ", $2}')"
    phys=$(iw dev 2>/dev/null | awk '/phy#/{gsub("#","",$1); print $1}' | head -1)
    if [ -n "$phys" ]; then
        combos=$(iw phy "$phys" info 2>/dev/null | grep -c 'Interface combination')
        out wifi-iface-combos INFO "${combos:-0} advertised"
    fi
else
    out wifi-devices WARN "iw not installed"
fi
hp=/var/run/hostapd-phy0.conf
if [ -f "$hp" ]; then
    total=$(grep -c '^bssid=' "$hp" 2>/dev/null)
    zero=$(grep -c '^bssid=00:00:00:00:00:00' "$hp" 2>/dev/null)
    out hostapd-bss-total INFO "${total:-0}"
    if [ "${zero:-0}" -eq 0 ]; then
        out hostapd-bss-zero-mac PASS "no all-zero BSSID"
    else
        out hostapd-bss-zero-mac FAIL "$zero BSS(es) with an all-zero MAC"
    fi
    ssids=$(grep -o 'ssid2="[^"]*"' "$hp" 2>/dev/null | tr '\n' ' ')
    out hostapd-ssids INFO "${ssids:-none}"
else
    out hostapd-conf WARN "$hp absent (hostapd not running?)"
fi

# -------------------------------------------------------- airplane state
ap=/var/run/wayne-dashboard-airplane.json
if [ -f "$ap" ]; then
    out airplane-journal INFO "$(tr -d '\n' < "$ap" | cut -c1-240)"
else
    out airplane-journal INFO "not engaged"
fi

# ------------------------------------------------------------- quick acts
if [ -f /usr/share/rpcd/acl.d/luci-app-wayne-modemmanager.json ]; then
    if grep -q 'power_action' /usr/share/rpcd/acl.d/luci-app-wayne-modemmanager.json 2>/dev/null; then
        out acl-power-action PASS granted
    else
        out acl-power-action FAIL "power_action not in the ACL (Quick Actions will be refused)"
    fi
else
    out acl-power-action WARN "package ACL file missing"
fi

# ------------------------------------------------------------- recovery
for p in /etc/init.d/wayne-modem-boot /etc/init.d/modem-boot-trigger \
         /usr/lib/wayne/wayne-modem-ready /usr/lib/wayne/wayne-radio-boot \
         /etc/init.d/diag-reader /usr/bin/wayne-diagd; do
    if [ -e "$p" ]; then out "present:${p##*/}" PASS "$p"; else out "present:${p##*/}" INFO absent; fi
done
# the diag drain must actually hold /dev/diag open, or the modem starves
holder=no
for d in /proc/[0-9]*; do
    if ls -l "$d/fd" 2>/dev/null | grep -q '/dev/diag'; then holder=yes; break; fi
done
out diag-reader-open INFO "$holder"
[ "$holder" = yes ] && out diag-drain PASS "a process holds /dev/diag" || out diag-drain FAIL "nobody holds /dev/diag"

# ---------------------------------------------------------- crash capture
# pstore only survives until the next crash, so the boot-time collector is the
# thing that decides whether a panic can be read at all.
if [ -x /etc/init.d/wayne-crashlog ]; then
    out crashlog-service PASS "/etc/init.d/wayne-crashlog"
else
    out crashlog-service FAIL "no pstore collector: a panic will be overwritten"
fi
if [ -d /sys/fs/pstore ]; then
    n=0
    for f in /sys/fs/pstore/*; do [ -e "$f" ] && n=$((n + 1)); done
    out pstore-live INFO "$n record(s) pending capture"
else
    out pstore-live WARN "no /sys/fs/pstore on this kernel"
fi
last=$(ls -1dt /wayne-state/crash/*/ 2>/dev/null | head -1)
if [ -n "$last" ]; then
    out crash-last INFO "${last%/}"
    if [ -s "${last}summary.txt" ]; then
        out crash-summary PASS "$(head -1 "${last}summary.txt")"
    else
        out crash-summary INFO "captured, no panic signature"
    fi
else
    out crash-last INFO "no crash captured yet"
fi

printf 'SUMMARY|done|%s\n' "$(date 2>/dev/null)"
