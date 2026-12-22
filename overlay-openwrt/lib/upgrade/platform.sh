#!/bin/sh
# Wayne (qcom,sdm660-mtp) platform hooks for OpenWrt /sbin/sysupgrade.
#
# Why this exists: the stock armsr /lib/upgrade/platform.sh detects the upgrade
# device with export_bootdevice()/export_partdevice(), which resolve the boot
# disk from the kernel's root= cmdline (PARTUUID). Wayne is an Android-style
# split ROM booted by a static bootstrap: there is no root= PARTUUID and no EFI
# disk layout, so export_bootdevice fails and sysupgrade refused EVERY image
# with "platform_check_image: Unable to determine upgrade device".
#
# This file replaces those hooks. Wayne's storage is eMMC mmcblk0 with
# PARTNAME-labelled partitions (boot=mmcblk0p4, system=mmcblk0p61); images are
# flashed by /usr/sbin/wayne-ota (boot + staged rootfs) and the rootfs swap is
# performed by the static bootstrap /init on the next boot. So:
#
#   platform_check_image  accept ONLY the project's custom WAYNEUP1 container
#                         (wayne-sysupgrade.bin) after an offline header check;
#   platform_do_upgrade   hand the container to /usr/lib/wayne/wayne-sysupgrade
#                         -> wayne-ota (re-verified on device, boot.prev kept);
#   platform_copy_config  no-op, because wayne-ota reboots inside
#                         platform_do_upgrade, before do_stage2 would call this.
#                         Configuration is preserved by the bootstrap /init,
#                         which saves the old /etc/config and restores it over
#                         the new tree (see overlay-system/init, section 3b).
#
# The generic armsr EFI/GPT paths are never reached, so no modem, fsg/fsc,
# modemst*, persist, misc, recovery, vendor or userdata partition is written.
# Scope is boot + a staging dir on the system partition only.
#
# Image contract (scripts/make-sysupgrade-bin.py):
#   <8s magic> <u32 version=1> <u32 boot_size> <u32 rootfs_size> <u32 reserved=0>
#   <64s boot_sha256> <64s rootfs_sha256> <boot data> <rootfs data>  (=152+N+M)
#
# Limits: the container is a checksummed update, not a signed A/B image; power
# loss during the bootstrap swap is not proven safe. See
# docs/upgrade-release-audit.md before relying on rollback.

WAYUP_MAGIC="WAYNEUP1"
# Provenance of the RUNNING system; the cross-release guard compares its lane
# against the image's. Overridable so the offline tests can point it elsewhere.
WAYNE_PROVENANCE="${WAYNE_PROVENANCE:-/etc/wayne-build.json}"
WAYUP_VERSION=1
WAYUP_HEADER=152
WAYUP_WRAPPER=/usr/lib/wayne/wayne-sysupgrade

# The WAYNEUP1 container carries no fwtool metadata trailer, so the generic
# fwtool signature/device tests in /usr/libexec/validate_firmware_image would
# mark every Wayne image "invalid unless --force". There is no signed metadata
# format to check against on this board, and platform_check_image below already
# binds the image to the only format the device accepts, so both tests become
# explicit pass-throughs instead of a silent forced flash. This file is sourced
# by validate_firmware_image too, so these definitions cover both entry points.
fwtool_check_signature() {
    [ "$#" -eq 1 ] && [ -r "$1" ]
}

fwtool_check_image() {
    [ "$#" -eq 1 ] && [ -r "$1" ]
}

wayup_error() {
    echo "platform_check_image: $*" >&2
    return 1
}

# wayup_image_lane <image> <boot_size>: read the ROM lane ("24.10", "25.12")
# from the rootfs payload's own etc/wayne-build.json. The lane is taken from the
# image contents, never from the filename, so a renamed container cannot slip
# past the cross-release guard. Prints nothing when the payload carries no
# manifest (hand-built fixtures, older images).
wayup_image_lane() {
    local payload out
    payload="+$(( WAYUP_HEADER + $2 + 1 ))"
    # The assembler stores rootfs members as './etc/...', so the bare name
    # matches nothing on a shipped image and the guard would silently degrade to
    # accept. Try the real layout first (one decompression pass), then the bare
    # name for hand-built payloads.
    out=$(tail -c "$payload" "$1" 2>/dev/null |
        tar -xzOf - ./etc/wayne-build.json 2>/dev/null)
    [ -n "$out" ] || out=$(tail -c "$payload" "$1" 2>/dev/null |
        tar -xzOf - etc/wayne-build.json 2>/dev/null)
    printf '%s\n' "$out" |
        sed -n 's/.*"rootfs"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' |
        head -n 1
}

# wayup_check_release_lane <image> <boot_size>: refuse a container built for a
# different ROM lane. Config is carried across the rootfs swap verbatim, so
# installing a 25.12 tree over a 24.10 /etc (or the reverse) leaves a system
# whose config no longer matches its rootfs and which does not come back. Both
# lanes are published from the same workflow, so the wrong asset is easy to
# grab; this is the guard that stops it before the boot partition is written.
# WAYNE_ALLOW_CROSS_RELEASE=1 overrides, for a deliberate lane migration.
wayup_check_release_lane() {
    local image="$1" boot_size="$2" running image_lane running_lane

    [ "${WAYNE_ALLOW_CROSS_RELEASE:-0}" = "1" ] && return 0
    [ -r "$WAYNE_PROVENANCE" ] || return 0

    running=$(sed -n 's/.*"rootfs"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' \
        "$WAYNE_PROVENANCE" 2>/dev/null | head -n 1)
    [ -n "$running" ] || return 0

    image_lane=$(wayup_image_lane "$image" "$boot_size")
    [ -n "$image_lane" ] || return 0

    running_lane=$(printf '%s\n' "$running" | cut -d. -f1-2)
    [ "$running_lane" = "$(printf '%s\n' "$image_lane" | cut -d. -f1-2)" ] && return 0

    wayup_error "image belongs to ROM lane $image_lane but this device runs $running; install the $running_lane asset (WAYNE_ALLOW_CROSS_RELEASE=1 only for a deliberate migration)"
    return 1
}

# wayup_read_u32 <file> <offset>: compose a little-endian u32 from decimal
# bytes, independent of host endianness. BusyBox applets vary by rootfs: Wayne
# ships hexdump but not od. This reader also runs inside validate_firmware_image,
# which sources these hooks; keep both validation entrypoints od-optional.
wayup_read_u32() {
    local bytes
    if command -v od >/dev/null 2>&1; then
        bytes=$(dd if="$1" bs=1 skip="$2" count=4 2>/dev/null | od -An -tu1) || return 1
    elif command -v hexdump >/dev/null 2>&1; then
        bytes=$(dd if="$1" bs=1 skip="$2" count=4 2>/dev/null | hexdump -v -e '1/1 "%d\n"') || return 1
    else
        wayup_error "need od or hexdump to read WAYNEUP1 header"
        return 1
    fi
    set -- $bytes
    [ "$#" -eq 4 ] || return 1
    # Normalize od's row to one byte per line; hexdump %d emits signed bytes.
    printf '%s\n' "$@" | awk 'BEGIN{v=0;s=0} {b=($1<0)?$1+256:$1; v+=b*2^s; s+=8} END{printf "%u\n", v}'
}

# wayup_check_image <image>: validate the WAYNEUP1 header WITHOUT writing
# anything. Returns 0 when the container is structurally sound and may be handed
# to platform_do_upgrade. Payload SHA256s are re-verified on device by
# wayne-sysupgrade before any boot write.
wayup_check_image() {
    local image="$1" magic version boot_size rootfs_size reserved total

    [ -n "$image" ] || { wayup_error "no image file given"; return 1; }
    [ -r "$image" ] || { wayup_error "cannot read $image"; return 1; }

    total=$(wc -c < "$image")
    [ "$total" -gt "$WAYUP_HEADER" ] || {
        wayup_error "$image is too small to be a WAYNEUP1 image"
        return 1
    }

    magic=$(dd if="$image" bs=1 count=8 2>/dev/null)
    [ "$magic" = "$WAYUP_MAGIC" ] || {
        wayup_error "bad magic '$magic', need '$WAYUP_MAGIC' (stock OpenWrt/sysupgrade and LuCI auto-upgrade images are NOT supported)"
        return 1
    }

    version=$(wayup_read_u32 "$image" 8)
    [ "$version" = "$WAYUP_VERSION" ] || {
        wayup_error "unsupported WAYNEUP1 version: $version"
        return 1
    }

    boot_size=$(wayup_read_u32 "$image" 12)
    rootfs_size=$(wayup_read_u32 "$image" 16)
    reserved=$(wayup_read_u32 "$image" 20)
    [ "$reserved" = "0" ] || { wayup_error "nonzero reserved header field: $reserved"; return 1; }
    [ "$boot_size" -gt 0 ] && [ "$rootfs_size" -gt 0 ] || {
        wayup_error "empty boot or rootfs payload"
        return 1
    }
    [ "$total" -eq "$((WAYUP_HEADER + boot_size + rootfs_size))" ] || {
        wayup_error "container length mismatch: $total bytes on disk, header declares $((WAYUP_HEADER + boot_size + rootfs_size))"
        return 1
    }

    # Last gate before any write: same ROM lane as the running system.
    wayup_check_release_lane "$image" "$boot_size" || return 1

    return 0
}

# sysupgrade calls this before any write (also for --test). Accept only a
# structurally valid WAYNEUP1 container. Board identity is not compared: Wayne
# ships a single ROM layout and the payload checksums bind the image contents.
platform_check_image() {
    [ "$#" -eq 1 ] || { wayup_error "expected exactly one image argument"; return 1; }
    wayup_check_image "$1"
}

# sysupgrade calls this after the check passed. wayne-sysupgrade re-validates
# the header, verifies both payload SHA256s and hands off to wayne-ota, which
# backs up boot to boot.prev, writes boot, stages the rootfs, leaves
# install.flag and reboots into the bootstrap for the rootfs swap. That reboot
# happens inside this hook, so it never returns to do_stage2.
platform_do_upgrade() {
    wayup_check_image "$1" || return 1
    [ -x "$WAYUP_WRAPPER" ] || {
        echo "platform_do_upgrade: $WAYUP_WRAPPER missing; this ROM cannot install a WAYNEUP1 image" >&2
        return 1
    }
    "$WAYUP_WRAPPER" "$1"
}

# do_stage2 calls this (with -c) AFTER platform_do_upgrade, to let the platform
# stash the config archive for the new system. wayne-ota has already rebooted by
# then, so nothing can run here; config preservation is the bootstrap's job.
platform_copy_config() {
    return 0
}
