#!/bin/sh
# Load WLAN after the modem services; retain a registered driver while ICNSS
# completes asynchronously. A successful modprobe is not proof of a PHY.
# Only module registration and native wireless configuration are changed here;
# no partition, calibration, electrical control or modem restart is performed.
LOG=/root/wlan-load.log
WAIT_MODEM=45
WAIT_FW=60
WAIT_PHY=60
MAX_ATTEMPTS=3
WLFW_HELPER=/usr/lib/wayne/wayne-wlfw
WLFW_FW_DIR=/lib/firmware/wlan/qca_cld
# POSIX shells EXIT on '.' of a missing file even with '|| true' (the shell
# leaves before the list operator runs), so the optional helper must be
# existence-checked: an unguarded source aborted wlan-load.sh before it pinned
# any BSSID on any image or harness that lacks the file.
if [ -f /usr/lib/wayne/guest-mac.sh ]; then
    . /usr/lib/wayne/guest-mac.sh
fi

say() { echo "$(date '+%H:%M:%S') $*"; }
phy_present() { [ -n "$(ls /sys/class/ieee80211 2>/dev/null)" ]; }
fw_ready() { dmesg 2>/dev/null | grep -qE 'WLAN FW is ready|stage=FW_READY'; }
wlan_module_file() {
    find /lib/modules -type f -name 'wlan.ko' -print -quit 2>/dev/null
}
wlan_builtin() {
    for manifest in /lib/modules/*/modules.builtin; do
        [ -f "$manifest" ] || continue
        grep -qE '(^|/)wlan[.]ko$' "$manifest" && return 0
    done
    return 1
}
wlan_driver_state() {
    # Built-in drivers have no loadable .ko. A module already registered in
    # sysfs also needs no second modprobe; both states must wait for ICNSS.
    if [ -d /sys/module/wlan ]; then
        if wlan_builtin; then
            echo builtin
        else
            echo registered
        fi
        return 0
    fi
    if [ -n "$(wlan_module_file)" ]; then
        echo module
        return 0
    fi
    return 1
}
modem_up() {
    for dir in /sys/bus/msm_subsys/devices/*; do
        [ "$(cat "$dir/name" 2>/dev/null)" = modem ] || continue
        case "$(cat "$dir/state" 2>/dev/null)" in ONLINE|RUNNING) return 0 ;; esac
    done
    return 1
}
modload() {
    modprobe wlan 2>&1 && return 0
    ko=$(wlan_module_file)
    [ -n "$ko" ] && insmod "$ko" 2>&1
}
wifi_devices() {
    uci -q show wireless | sed -n 's/^wireless\.\([^.=]*\)=wifi-device$/\1/p'
}
ap_iface() {
    local iface
    iface=$(uci -q get wireless.default_radio0.ifname)
    printf '%s' "${iface:-wlan0}"
}
ap_radio() {
    local radio
    radio=$(uci -q get wireless.default_radio0.device)
    printf '%s' "${radio:-radio0}"
}
ap_live() {
    # Interface mode AND a BSS hostapd did not park. See bss_state().
    ap_up || return 1
    [ "$(bss_state "$(ap_iface)")" != disabled ]
}
ap_up() {
    # A running hostapd is not proof of a broadcasting AP. The qcacld driver
    # creates wlan0 as a MANAGED (STA) vif at registration; netifd/hostapd
    # must still reclaim it as an AP. 'type AP' proves interface mode only,
    # not hostapd ENABLED, an over-the-air beacon, or client connectivity.
    local iface
    iface=$(ap_iface)
    iw dev "$iface" info 2>/dev/null | grep -q 'type AP'
}
bss_state() {
    # #### Explanation: 'type AP' only proves the netdev mode. On a cold boot the
    # WLAN firmware finishes ~45 s in and netifd starts the AP right behind it, so
    # the first beacon set can land before qcacld accepts it: hostapd logs
    # "Failed to set beacon parameters" and parks the BSS at AP-DISABLED while
    # wlan0 stays type AP. Nothing retries, so the phone powers on with no SSID
    # until someone runs wifi down/up by hand. This image has no hostapd_cli, so
    # the last AP-* event in the ring buffer is the only BSS state available.
    local iface="$1" line
    line=$(logread 2>/dev/null | grep -E "hostapd: ${iface}: AP-(ENABLED|DISABLED)" | tail -1)
    case "$line" in
        *AP-ENABLED) echo enabled ;;
        *AP-DISABLED) echo disabled ;;
        *) echo unknown ;;
    esac
}
bss_events() {
    # #### Explanation: bss_state() reports the LAST event, which is stale right
    # after 'wifi down' (it still says disabled until the new BSS reports in).
    # Counting events lets a retry wait for its OWN outcome instead of reading
    # the previous cycle's failure and tearing the radio down again.
    logread 2>/dev/null | grep -cE "hostapd: ${1}: AP-(ENABLED|DISABLED)"
}
stock_ap_enabled() {
    [ "$(uci -q get wireless.default_radio0)" = wifi-iface ] || return 1
    [ "$(uci -q get wireless.default_radio0.mode)" = ap ] || return 1
    [ "$(uci -q get wireless.default_radio0.disabled)" != 1 ] || return 1
    local radio
    radio=$(uci -q get wireless.default_radio0.device)
    [ -n "$radio" ] || return 1
    [ "$(uci -q get "wireless.$radio.disabled")" != 1 ]
}
radio_has_sta() {
    local section radio="$1"
    for section in $(uci -q show wireless | sed -n 's/^wireless\.\([^.=]*\)=wifi-iface$/\1/p'); do
        [ "$(uci -q get "wireless.$section.device")" = "$radio" ] || continue
        [ "$(uci -q get "wireless.$section.disabled")" != 1 ] || continue
        [ "$(uci -q get "wireless.$section.mode")" = sta ] && return 0
    done
    return 1
}
force_ap_up() {
    # The recovery is for the stock AP only, never an implicit STA controller.
    stock_ap_enabled || { say 'stock AP absent/disabled/non-AP; skipping AP recovery'; return 0; }
    # netifd probes radio0 during early boot, long before ICNSS registers the
    # PHY (~65s). It exhausts its retry budget ("setup failed, retry=0") and
    # marks the radio down for good; it never revisits a PHY that appears
    # later, and a latched retry_setup_failed can survive a plain 'wifi up'.
    # The working manual fix is a full disable/enable cycle on the radio,
    # which drops the stuck managed netdev and lets hostapd recreate it as an
    # AP. Replicate that deterministically here, only when the AP is not
    # already up.
    local radio iface i=0 state
    radio=$(ap_radio)
    iface=$(ap_iface)
    while [ "$i" -lt 15 ] && ! ap_up; do sleep 1; i=$((i+1)); done
    # The ring buffer still holds the PREVIOUS verdict until hostapd speaks, and
    # the reload above restarts the BSS on its own. Settle first, then judge: a
    # BSS that failed to set its beacon never leaves AP-DISABLED, so netdev mode
    # alone would report a false success.
    sleep 12
    state=$(bss_state "$iface")
    if ap_up && [ "$state" != disabled ]; then
        say "AP $iface up (bss=$state); beacon/client checks remain external"
        return 0
    fi
    say "AP $iface parked at AP-DISABLED (beacon set failed on this boot); forcing radio cycle"
    if radio_has_sta "$radio"; then
        say "RESULT AP $iface not ready; preserving configured STA on $radio instead of forcing radio cycles"
        return 1
    fi
    local attempt=0 n=0
    while [ "$attempt" -lt "$MAX_ATTEMPTS" ] && ! ap_live "$iface"; do
        attempt=$((attempt+1))
        say "wifi down/up $radio (attempt $attempt)"
        wifi down "$radio" 2>/dev/null
        sleep 2
        wifi up "$radio" 2>&1 | while IFS= read -r line; do say "wifi up: $line"; done
        # One cycle needs its own settle window: hostapd parks the BSS a few
        # seconds after the interface appears, so a fast check re-cycles a phy
        # that was about to succeed.
        n=0
        want=$(( $(bss_events "$iface") + 1 ))
        while [ "$n" -lt 25 ]; do
            [ "$(bss_events "$iface")" -ge "$want" ] && break
            sleep 1; n=$((n+1))
        done
    done
    if ap_live "$iface"; then
        say "RESULT AP $iface live (bss=$(bss_state "$iface")); beacon/client checks remain external"
        return 0
    fi
    say 'RESULT AP bring-up failed; run /root/wifi-diag.sh'
    return 1
}
pin_ap_mac() {
    local mac i=0
    stock_ap_enabled || return 0
    # qcacld already owns wlan0. Avoid netifd inventing a different BSSID;
    # capture the real netdev address only once and preserve user-set pins.
    [ "$(uci -q get wireless.default_radio0.device)" = radio0 ] || return 0
    [ "$(uci -q get wireless.default_radio0.mode)" = ap ] || return 0
    [ "$(uci -q get wireless.default_radio0.ifname)" = wlan0 ] || return 0
    [ -z "$(uci -q get wireless.default_radio0.macaddr)" ] || return 0
    while [ "$i" -lt 10 ]; do
        mac=$(cat /sys/class/net/wlan0/address 2>/dev/null)
        if printf '%s\n' "$mac" | grep -Eq '^([[:xdigit:]]{2}:){5}[[:xdigit:]]{2}$'; then
            case "$mac" in
                00:00:00:00:00:00) ;;
                ?[02468aAcCeE]:*)
                    uci -q set "wireless.default_radio0.macaddr=$mac" || return 1
                    uci -q commit wireless || return 1
                    say "pinned stock AP BSSID to wlan0 address $mac"
                    return 0
                    ;;
            esac
        fi
        sleep 1
        i=$((i+1))
    done
    say 'stock AP MAC unavailable/invalid; refusing an invented BSSID'
    return 1
}
pin_guest_mac() {
    local base mac i=0
    # The guest AP is a second BSS on the same radio. If it has no explicit
    # BSSID, hostapd gets an all-zero one, fails beacon setup, and takes the
    # whole phy off air (primary included). Pin a distinct derived BSSID the
    # same way the stock AP is pinned, before netifd generates hostapd config.
    [ "$(uci -q get wireless.guest_radio0.device)" = radio0 ] || return 0
    [ "$(uci -q get wireless.guest_radio0)" = wifi-iface ] || return 0
    [ -z "$(uci -q get wireless.guest_radio0.macaddr)" ] || return 0
    # Prefer the already-pinned primary MAC (it is the radio's real address).
    base=$(uci -q get wireless.default_radio0.macaddr)
    case "$base" in
        [0-9a-fA-F][0-9a-fA-F]:*) ;;
        *)
            while [ "$i" -lt 10 ]; do
                base=$(cat /sys/class/net/wlan0/address 2>/dev/null)
                printf '%s\n' "$base" | grep -Eq '^([[:xdigit:]]{2}:){5}[[:xdigit:]]{2}$' && break
                sleep 1
                i=$((i+1))
            done
            ;;
    esac
    case "$base" in
        00:00:00:00:00:00|'') say 'guest BSSID base unavailable; leaving guest AP disabled'; return 1 ;;
    esac
    mac=$(derive_guest_mac "$base") || return 1
    case "$mac" in
        00:00:00:00:00:00) return 1 ;;
    esac
    uci -q set "wireless.guest_radio0.macaddr=$mac" || return 1
    uci -q commit wireless || return 1
    say "pinned guest AP BSSID to $mac (from $base)"
    return 0
}
configure_wireless() {
    local before after radio added=0
    pin_ap_mac || return 1
    pin_guest_mac || true
    # Use the installed detector's PHY paths/capabilities, not a fabricated
    # radio0. LuCI's native Wireless menu requires a wifi-device UCI section.
    before=" $(wifi_devices | tr '\n' ' ') "
    wifi config || { say 'native wifi config failed'; return 1; }
    after=$(wifi_devices)
    [ -n "$after" ] || { say 'native detector produced no wifi-device'; return 1; }
    for radio in $after; do
        case " $before " in
            *" $radio "*) continue ;;
        esac
        # ImmortalWrt's detector can emit enabled/open AP defaults. Disable
        # only newly detected radios BEFORE netifd sees them. Never rewrite
        # existing SSIDs, encryption, LAN/firewall membership or user choices.
        uci -q set "wireless.$radio.disabled=1" || return 1
        added=1
    done
    [ "$added" = 0 ] || uci -q commit wireless || return 1
    # Early netifd setup sees no PHY and the mac80211 handler sets retry=0.
    # Reloading unchanged UCI leaves retry_setup_failed latched. Native wifi
    # up performs down/reload/up here, after PHY readiness, to re-arm setup
    # while honoring disabled radios and preserving the AP configuration.
    wifi up || { say 'native wifi up failed'; return 1; }
    say 'native wireless inventory refreshed; setup re-armed after PHY readiness'
}

main() {
    say '=== wayne-wlan load start ==='
    if ! phy_present; then
        if [ ! -x "$WLFW_HELPER" ]; then
            say 'RESULT phy=none: WLFW userspace helper is missing from the ROM'
            return 1
        fi
        if [ ! -r "$WLFW_FW_DIR/bdwlan.bin" ] && [ ! -r "$WLFW_FW_DIR/bdwlan30.bin" ]; then
            say 'RESULT phy=none: authentic WLAN BDF is missing'
            return 1
        fi
        say 'WLFW userspace helper is packaged; wayne-wlfw service must complete BDF/CAL/MAC before FW_READY'
        driver=$(wlan_driver_state || true)
        if [ -z "$driver" ]; then
            say 'RESULT phy=none: WLAN driver is neither registered nor shipped as wlan.ko'
            return 1
        fi
        say "wlan_driver_state: $driver"
        i=0
        while [ "$i" -lt "$WAIT_MODEM" ] && ! modem_up; do sleep 1; i=$((i+1)); done
        say "modem_online_observed: $(modem_up && echo yes || echo no) (${i}s)"
        j=0
        while [ "$j" -lt "$WAIT_FW" ] && ! fw_ready; do sleep 1; j=$((j+1)); done
        # dmesg is historical, not a current ICNSS-state API. Continue with
        # registration even without the marker; ICNSS can probe on FW-ready.
        say "icnss_fw_ready_marker_seen: $(fw_ready && echo yes || echo no) (${j}s)"
        if [ "$driver" = module ]; then
            n=0
            while [ "$n" -lt "$MAX_ATTEMPTS" ]; do
                say "modprobe wlan (attempt $((n+1)))"
                modload && break
                n=$((n+1))
                [ "$n" -lt "$MAX_ATTEMPTS" ] && sleep 1
            done
            if [ "$n" -eq "$MAX_ATTEMPTS" ]; then
                say 'RESULT phy=none: module registration failed'
                return 1
            fi
        else
            say 'WLAN driver already registered; no module insertion attempted'
        fi
        # Registration may succeed before FW-ready. Do not unregister the
        # callback merely because an asynchronous probe needs more time.
        k=0
        while [ "$k" -lt "$WAIT_PHY" ] && ! phy_present; do sleep 1; k=$((k+1)); done
    fi
    if ! phy_present; then
        say 'RESULT phy=none: timed out; driver retained for late ICNSS probe (run /root/wifi-diag.sh)'
        return 1
    fi
    say "RESULT phy=$(ls /sys/class/ieee80211)"
    configure_wireless || return 1
    # Retry only the enabled stock AP after successful native configuration.
    force_ap_up
}

{
    main
    result=$?
    say '--- dmesg tail (qrtr/icnss/wlfw/wlan) ---'
    dmesg 2>/dev/null | grep -aiE 'qrtr|icnss|wlfw|qcacld|wlan' | tail -60
    say "=== wayne-wlan load end (status=$result) ==="
    exit "$result"
} >>"$LOG" 2>&1