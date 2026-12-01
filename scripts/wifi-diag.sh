#!/bin/sh
# /root/wifi-diag.sh -- WCN3990 / qcacld bring-up diagnostic for the wayne
# (Mi 6X, SDM660) vendor 4.19 tree.
#
# WHY THIS EXISTS
# ---------------
# The WLAN domain is a SUBDOMAIN OF THE MODEM (wlan_pd). Wi-Fi has no channel
# of its own: it rides the same QRTR/QMI transport the modem uses. So Wi-Fi
# cannot come up unless, IN ORDER:
#
#   (A) the modem is UP and the QRTR transport works
#   (B) the in-kernel QRTR service registry delivers the WLFW service (id 69)
#   (C) icnss (built-in) completes the QMI handshake and receives FW_READY,
#       then calls the qcacld driver's probe registrant
#   (D) qcacld is either built into vmlinux or registered as wlan.ko
#   (E) qcacld probes -> a wiphy appears in /sys/class/ieee80211
#   (F) hostapd/wpad brings the AP up
#
# A QMI server connection is only the start of (C). When CONFIG_ICNSS_DEBUG is
# present, /sys/kernel/debug/icnss/stats records IND_REGISTER, MSA and CAP
# counters plus FW_READY/driver-probe event processing. This script only reads
# those files and logs; it never loads modules, writes debugfs, or changes UCI.
#
# icnss can retain an early qcacld registration until FW_READY, so a built-in
# driver with no wlan.ko is not itself a failure. The first missing transition
# must be established before diagnosing firmware, board data, or hardware.
echo "===== wifi-diag (wayne WCN3990 bring-up) ====="

echo "--- [A] modem QRTR transport ---"
echo -n "  modem state: "; cat /sys/bus/msm_subsys/devices/subsys0/state 2>/dev/null || echo "(no msm_subsys node)"
ls /dev/qrtr* 2>/dev/null || echo "  no /dev/qrtr* (the ns socket may not be open yet)"
dmesg 2>/dev/null | grep -aiE 'qcom_smd_qrtr|qrtr' | tail -8 || true

echo "--- [B] QRTR service registry + WLFW service arrival ---"
echo -n "  registry present? "; \
  { grep -aq 'qrtr_svc_record' /proc/kallsyms 2>/dev/null && echo yes || echo "NO (kernel lacks the in-kernel service registry)"; }
echo -n "  WLFW service (id 69) announced? "; \
  { dmesg 2>/dev/null | grep -aqiE 'WLFW server arrive|wlfw.*arrive|service[^[:alnum:]]+69' && echo yes || echo "NOT seen in dmesg"; }
dmesg 2>/dev/null | grep -aiE 'WLFW server arrive|wlfw.*arrive|service[^[:alnum:]]+69' | tail -10 || true

echo "--- [C] ICNSS state + QMI handshake evidence (read-only) ---"
if [ -r /sys/kernel/debug/icnss/stats ]; then
    echo "  /sys/kernel/debug/icnss/stats:"
    cat /sys/kernel/debug/icnss/stats
else
    echo "  ICNSS stats unavailable (debugfs not mounted or CONFIG_ICNSS_DEBUG is off)"
fi
if [ -r /sys/kernel/debug/icnss/fw_debug ]; then
    echo "  /sys/kernel/debug/icnss/fw_debug:"
    cat /sys/kernel/debug/icnss/fw_debug
fi
echo "  ICNSS/QMI transition log:"
dmesg 2>/dev/null | grep -aiE 'icnss_qmi|Sending (indication register|MSA|capability)|MSA (Mem|ready)|Capability|Received (FW Ready|MSA Ready)|Processing event: (SERVER_ARRIVE|FW_READY)|Calling driver probe|Driver probe failed|WLAN FW is ready' | tail -80 || true

echo "--- [D] qcacld registration contract ---"
if lsmod 2>/dev/null | grep -q '^wlan '; then
    echo "  wlan.ko: LOADED"; lsmod | grep -E '^wlan |^cfg80211|^mac80211|^compat'
else
    echo "  wlan.ko: NOT LOADED"
    ko=$(find /lib/modules -type f -name 'wlan.ko' -print -quit 2>/dev/null)
    builtin=no
    for manifest in /lib/modules/*/modules.builtin; do
        [ -f "$manifest" ] || continue
        if grep -qE '(^|/)wlan[.]ko$' "$manifest"; then
            builtin=yes
            break
        fi
    done
    if [ -d /sys/module/wlan ] && [ "$builtin" = yes ]; then
        echo "  wlan driver: BUILT-IN and registered (modules.builtin confirms it)"
    elif [ -d /sys/module/wlan ]; then
        echo "  wlan driver: REGISTERED (sysfs confirms it; built-in manifest unavailable)"
    elif [ -n "$ko" ]; then
        echo "  wlan driver: not registered; module shipped at $ko"
    else
        echo "  wlan driver: neither registered nor shipped as wlan.ko"
    fi
    dmesg 2>/dev/null | grep -aiE 'wlan_hdd_state|wlan major|qcacld|duplicate symbol|probe failed' | tail -20 || true
fi

echo "--- [E] wiphy / PHY ---"
if [ -d /sys/class/ieee80211 ] && [ -n "$(ls -A /sys/class/ieee80211 2>/dev/null)" ]; then
    for p in /sys/class/ieee80211/*/; do [ -d "$p" ] && echo "  PHY: $(basename "$p")"; done
else
    echo "  NO PHY (see B/C/D above for the first broken layer)"
fi

echo "--- [F] userspace (iw / hostapd) ---"
which iw >/dev/null 2>&1 && iw dev 2>&1 || echo "  iw not installed"
pgrep -a hostapd || pgrep -a wpad || echo "  hostapd/wpad not running"
uci -q show wireless 2>/dev/null | head -40 || echo "  no wireless config"
echo -n "  net ifaces (wlan*): "; ls /sys/class/net 2>/dev/null | grep -E '^wlan|^wlp' || echo "none"

echo "--- wlan firmware files (expected /lib/firmware/wlan/qca_cld/) ---"
ls -la /lib/firmware/wlan/qca_cld/ 2>/dev/null || echo "  MISSING: /lib/firmware/wlan/qca_cld/"
find /lib/firmware -maxdepth 3 \( -iname '*wlan*' -o -iname '*bdwlan*' \) 2>/dev/null | head -20

echo "READ TOP-DOWN -- use the first missing transition, not a guessed cause:"
echo "  stats unavailable       -> rerun with debugfs mounted or use a kernel with CONFIG_ICNSS_DEBUG"
echo "  QMI connected only     -> IND_REGISTER/MSA/CAP counters and event stats are required"
echo "  CAP success, no READY -> WLFW FW_READY indication is still unobserved; do not blame BDF yet"
echo "  FW READY, no PROBED    -> capture the ICNSS driver-probe return/error"
echo "  DRIVER PROBED, no PHY  -> capture qcacld wiphy/probe failure and requested BDF"
echo "  PHY present            -> continue with native wireless inventory and AP checks"

echo "=================================================="
