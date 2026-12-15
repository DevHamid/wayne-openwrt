#!/bin/sh
# Hold ModemManager off the device for a UIM provisioning change, or release it.
#
# Usage: wayne-modem-quiesce.sh {on|off}
#
#   on  -> drop the WDS bearer, disable the modem, stop ModemManager, then
#          verify no ModemManager process remains. Prints
#          {"ok":true,"held":true} on success, or
#          {"ok":false,"error":"mm_quiesce_failed"} if MM could not be stopped.
#   off -> start ModemManager (if it is not running) and wait for it to report
#          running. Prints {"ok":true} or
#          {"ok":false,"error":"mm_start_failed"}.
#
# Every step is bounded and every write is reversible. Nothing here touches a
# partition or the bootloader. The UIM change is issued by the caller only
# after `on` confirms MM is stopped, so MM cannot poll UIM/qrtr while the
# primary-GW provisioning session is mid-flight (the crash chain: MM polling
# during the move -> modem firmware fatal -> SSR -> IPA use-after-free panic).

MM_INIT=/etc/init.d/modemmanager
MMCLI=/usr/bin/mmcli
UBUS=/sbin/ubus

pgrep_mm() {
    # busybox pgrep has no -a; -f matches the full command line and covers both
    # the ModemManager daemon and its procd wrapper.
    pgrep -f 'ModemManager' >/dev/null 2>&1
}

stop_mm_held() {
    local i=0
    pgrep_mm || return 0            # already stopped (nothing to quiesce)
    # Satisfy the patched MM init stop hook: netifd wwan down, then modem
    # disabled. Both are idempotent.
    [ -x "$UBUS" ] && "$UBUS" call network.interface.wwan down >/dev/null 2>&1
    [ -x "$MMCLI" ] && "$MMCLI" -m any --disable >/dev/null 2>&1
    "$MM_INIT" stop >/dev/null 2>&1
    # Bounded wait for the daemon to actually exit (procd may respawn it once).
    while pgrep_mm && [ "$i" -lt 10 ]; do
        sleep 1
        i=$((i + 1))
    done
    ! pgrep_mm
}

start_mm() {
    local i=0
    "$MM_INIT" running >/dev/null 2>&1 && return 0
    "$MM_INIT" start >/dev/null 2>&1
    while ! "$MM_INIT" running >/dev/null 2>&1 && [ "$i" -lt 20 ]; do
        sleep 1
        i=$((i + 1))
    done
    "$MM_INIT" running >/dev/null 2>&1
}

case "${1:-}" in
    on)
        if stop_mm_held; then
            printf '{"ok":true,"held":true}\n'
        else
            printf '{"ok":false,"error":"mm_quiesce_failed"}\n'
        fi
        ;;
    off)
        if start_mm; then
            printf '{"ok":true}\n'
        else
            printf '{"ok":false,"error":"mm_start_failed"}\n'
        fi
        ;;
    *)
        printf '{"ok":false,"error":"usage_on_or_off"}\n'
        ;;
esac
exit 0
