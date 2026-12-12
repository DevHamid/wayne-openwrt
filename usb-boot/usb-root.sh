# Shared by init and host-side control-flow fixtures. No eval/source of cmdline.
usbroot_devfs() {
    mount -t devtmpfs devtmpfs /dev 2>/dev/null ||
        mount -t tmpfs -o mode=0755 tmpfs /dev
}
usbroot_defaults() {
    USBROOT_LABEL=WAYNE_ROOT
    USBROOT_DELAY=15
    USBROOT_TIMEOUT=180
    USBROOT_MODE=ro
}
usbroot_parse() {
    for arg in $1; do
        case "$arg" in
            usbroot.label=*) USBROOT_LABEL=${arg#*=} ;;
            usbroot.delay=*) USBROOT_DELAY=${arg#*=} ;;
            usbroot.timeout=*) USBROOT_TIMEOUT=${arg#*=} ;;
            usbroot.mode=*) USBROOT_MODE=${arg#*=} ;;
        esac
    done
    case "$USBROOT_LABEL" in ''|*[!A-Za-z0-9_-]*) return 1 ;; esac
    [ "${#USBROOT_LABEL}" -le 16 ] || return 1
    case "$USBROOT_DELAY:$USBROOT_TIMEOUT" in *[!0-9:]*|:*|*:) return 1 ;; esac
    [ "$USBROOT_DELAY" -le 120 ] && [ "$USBROOT_TIMEOUT" -ge 1 ] &&
        [ "$USBROOT_TIMEOUT" -le 600 ] || return 1
    case "$USBROOT_MODE" in ro|rw) ;; *) return 1 ;; esac
}
usbroot_host() {
    # Vendor 4.19 ABI (dwc3-msm.c mode_store), not mainline's usb_role ABI.
    mode=/sys/devices/platform/soc/a800000.ssusb/mode
    n=0
    while [ ! -w "$mode" ] && [ "$n" -lt 30 ]; do sleep 1; n=$((n + 1)); done
    [ -w "$mode" ] || return 1
    for udc in /sys/kernel/config/usb_gadget/*/UDC; do
        [ -f "$udc" ] || continue
        echo '' > "$udc" || return 1
    done
    echo host > "$mode" || return 1
    # Never unbind the DWC3 platform driver; that has panicked this vendor tree.
}
usbroot_find() {
    TARGET=
    for node in /sys/class/block/sd*; do
        [ -f "$node/partition" ] || continue
        resolved=$(readlink -f "$node") || continue
        # A SCSI disk is not necessarily USB. Require USB ancestry as well.
        case "$resolved" in */usb[0-9]*/*) ;; *) continue ;; esac
        dev=/dev/${node##*/}
        [ -b "$dev" ] || continue
        identity=$(blkid "$dev" 2>/dev/null)
        # BusyBox blkid has no util-linux -s/-o options. Match an exact field.
        case " $identity " in *" LABEL=\"$USBROOT_LABEL\" "*) ;; *) continue ;; esac
        [ -z "$TARGET" ] || { TARGET=; return 2; }
        TARGET=$dev
    done
    [ -n "$TARGET" ]
}
