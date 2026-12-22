#!/bin/sh
# derive_guest_mac <base-mac>
#
# Print a valid, distinct, locally-administered BSSID for the guest AP on the
# same radio as the primary AP. The vendor qcacld multi-VAP build supports up
# to 3 AP vifs per PHY (`iw phy phy0 info` -> "# { AP } <= 3"), but hostapd
# refuses a second BSS whose BSSID is all-zero: it logs "Failed to set beacon
# parameters" / "Interface initialization failed" and the WHOLE phy goes
# silent (primary + guest). UCI alone does not protect against this, so the
# loader pins a real MAC here before netifd's first AP reload.
#
# Base is the primary AP / radio MAC. We bump the last octet by 1 and set the
# locally-administered bit (0x02) of the first octet, keeping the address a
# valid unicast that cannot equal the primary.
#
# Sourced by wlan-load.sh; also runs standalone for offline verification:
#   sh guest-mac.sh fc:cb:b9:1a:37:ea   -> fe:cb:b9:1a:37:eb
derive_guest_mac() {
    local base="$1" a b c d e f v fnew
    case "$base" in
        [0-9a-fA-F][0-9a-fA-F]:[0-9a-fA-F][0-9a-fA-F]:[0-9a-fA-F][0-9a-fA-F]:[0-9a-fA-F][0-9a-fA-F]:[0-9a-fA-F][0-9a-fA-F]:[0-9a-fA-F][0-9a-fA-F]) ;;
        *) return 1 ;;
    esac
    IFS=: read -r a b c d e f <<EOF
$base
EOF
    v=$((0x$f + 1))
    [ "$v" -gt 255 ] && v=0
    fnew=$(printf '%02x' "$v")
    # Locally-administered AND unicast: set bit 1, keep bit 0 clear.
    a=$(printf '%02x' $((0x$a | 0x02)))
    printf '%s:%s:%s:%s:%s:%s' "$a" "$b" "$c" "$d" "$e" "$fnew"
}

if [ "$(basename "$0")" = "guest-mac.sh" ]; then
    case "${1:-}" in
        ''|-h|--help)
            echo "usage: guest-mac.sh <base-mac>" >&2
            exit 2
            ;;
    esac
    mac=$(derive_guest_mac "$1") || { echo "invalid base MAC: $1" >&2; exit 1; }
    case "$mac" in
        00:00:00:00:00:00) echo "derived zero MAC" >&2; exit 1 ;;
    esac
    printf '%s\n' "$mac"
fi
