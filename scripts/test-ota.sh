#!/bin/sh
# Functional test for the bootstrap's staged-OTA block.
#
# It extracts the OTA section from overlay-system/init, runs it against fake
# directories (no block devices, no boot partition), and asserts:
#   1. a valid staged update replaces the tree and clears wayne-ota
#   2. a checksum mismatch aborts with the OLD tree still intact
#   3. an archive missing /sbin/init aborts with the OLD tree still intact
#   4. user config overrides new defaults, retaining metadata and new files
#   5. config backup failure aborts before deletion; restore failure rolls back
#   6. extraction and tree-validation rollback both restore the complete config
set -eu
cd "$(dirname "$0")/.."

WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
FAIL=0
ok()   { echo "ok   - $*"; }
bad()  { echo "FAIL - $*"; FAIL=1; }

# Extract the OTA block: from the section marker up to the /sbin/init check.
awk '/--- 3b\. Staged OTA install/{p=1} /^\[ -x "\$MNT\/sbin\/init" \]/{p=0} p' \
    overlay-system/init > "$WORK/ota-block.sh"
[ -s "$WORK/ota-block.sh" ] || { echo "FAIL - could not extract OTA block"; exit 1; }
# /dev/console is root-only on the build host; the block only logs to it.
mkdir -p "$WORK/ram"
sed -i -e "s#/tmp/#$WORK/ram/#g" \
    -e "s#/dev/console#$WORK/console.log#g" \
    -e 's#/bin/busybox-static sync#sync#g' \
    -e 's#/bin/busybox-static chroot#ota_chroot#g' "$WORK/ota-block.sh"

make_rootfs() {   # $1 = dir, $2 = marker text
    mkdir -p "$1/sbin" "$1/etc" "$1/lib" "$1/usr/bin"
    printf '#!/bin/sh\n' > "$1/sbin/init"; chmod +x "$1/sbin/init"
    printf '{"rootfs":"%s"}\n' "$2" > "$1/etc/wayne-build.json"
    : > "$1/lib/ld-musl-aarch64.so.1"
    printf '%s\n' "$2" > "$1/usr/bin/marker"
}

stage() {  # $1 = mnt dir, $2 = tarball, $3 = correct sha or "bad"
    mkdir -p "$1/wayne-ota"
    cp "$2" "$1/wayne-ota/rootfs.tar.gz"
    sha=$( [ "$3" = bad ] && echo deadbeef || sha256sum "$2" | cut -d' ' -f1 )
    printf 'version=test\nrootfs_sha256=%s\nboot_sha256=x\n' "$sha" \
        > "$1/wayne-ota/install.flag"
    : > "$1/wayne-ota/boot.prev"
}

run_block() { # $1 = mnt dir ; runs the block with MNT bound, no reboot
    MNT="$1" sh -c '
        set -eu
        BOOT_LOG="$MNT/../ota-ram.log"
        bootstrap_log() { echo "bootstrap: $*"; }
        # Fixture init/loader files are not ARM ELF binaries. Inject only this
        # target-execution seam; published binaries are exercised in CI.
        ota_chroot() { [ "${OTA_FAIL_MODE:-}" != loader ]; }
        bootstrap_fatal() { echo "FATAL: $*" >&2; exit 3; }
        # Faults affect only the chosen archive operation; rollback uses real tar.
        tar() {
            case "${OTA_FAIL_MODE:-}:$1:$2" in
                backup:-czf:*/config.prev.tar.gz) return 1 ;;
                extract:-xzf:*/rootfs.tar.gz) command tar "$@"; return 1 ;;
                restore:-xzpf:*/config.prev.tar.gz) return 1 ;;
                rollback:-xzf:*/rootfs.tar.gz|rollback:-xzpf:*/prev-rootfs.tar.gz) return 1 ;;
            esac
            command tar "$@"
        }
        . "$1"
    ' _ "$WORK/ota-block.sh" 2>"$WORK/err"
}

# --- case 1: valid update -------------------------------------------------
NEW="$WORK/new"; make_rootfs "$NEW" "new-version"
tar -czf "$WORK/new.tar.gz" -C "$NEW" .
M1="$WORK/mnt1"; make_rootfs "$M1" "old-version"
# User settings must win over shipped defaults, including hidden/nested files
# and restrictive permissions. New config files should still be available.
mkdir -p "$M1/etc/config/nested" "$NEW/etc/config"
printf 'user-charge-limit=80\n' > "$M1/etc/config/wayne-charge"
printf 'user-radio-policy\n' > "$M1/etc/config/.radio"
printf 'user-wifi-key\n' > "$M1/etc/config/nested/wifi"
chmod 600 "$M1/etc/config/nested/wifi"
ln -s wayne-charge "$M1/etc/config/charge-link"
cp -a "$M1/etc/config" "$WORK/expected-config"
printf 'factory-charge-limit=100\n' > "$NEW/etc/config/wayne-charge"
printf 'new-default\n' > "$NEW/etc/config/new-service"
tar -czf "$WORK/new.tar.gz" -C "$NEW" .
stage "$M1" "$WORK/new.tar.gz" good
if run_block "$M1"; then
    for entry in wayne-charge .radio nested/wifi; do
        cmp -s "$WORK/expected-config/$entry" "$M1/etc/config/$entry" \
            && ok "user config preserved: $entry" || bad "user config lost: $entry"
    done
    [ "$(stat -c %a "$M1/etc/config/nested/wifi" 2>/dev/null)" = 600 ] \
        && ok "config permissions preserved" || bad "config permissions lost"
    [ "$(readlink "$M1/etc/config/charge-link")" = wayne-charge ] \
        && ok "config symlink preserved" || bad "config symlink lost"
    [ -f "$M1/etc/config/new-service" ] && ok "new config defaults retained" \
        || bad "new config defaults missing"
    [ "$(cat "$M1/usr/bin/marker")" = "new-version" ] && ok "valid update installed" \
        || bad "valid update did not replace tree"
    [ ! -e "$M1/wayne-ota" ] && ok "staging dir removed" || bad "staging dir left behind"
else
    bad "valid update aborted: $(cat "$WORK/err")"
fi

# --- case 2: checksum mismatch --------------------------------------------
M2="$WORK/mnt2"; make_rootfs "$M2" "old-version"
stage "$M2" "$WORK/new.tar.gz" bad
if run_block "$M2"; then
    bad "corrupt checksum was accepted"
else
    grep -q 'checksum mismatch' "$WORK/err" && ok "checksum mismatch rejected" \
        || bad "wrong error for checksum case: $(cat "$WORK/err")"
    [ "$(cat "$M2/usr/bin/marker")" = "old-version" ] && ok "old tree intact after checksum failure" \
        || bad "old tree damaged after checksum failure"
fi

# --- case 3: archive without /sbin/init -----------------------------------
BAD="$WORK/bad"; mkdir -p "$BAD/etc"; echo '{}' > "$BAD/etc/wayne-build.json"
tar -czf "$WORK/bad.tar.gz" -C "$BAD" .
M3="$WORK/mnt3"; make_rootfs "$M3" "old-version"
stage "$M3" "$WORK/bad.tar.gz" good
if run_block "$M3"; then
    bad "archive without /sbin/init accepted"
else
    grep -q 'missing ./sbin/init' "$WORK/err" && ok "incomplete archive rejected" \
        || bad "wrong error for incomplete archive: $(cat "$WORK/err")"
    [ "$(cat "$M3/usr/bin/marker")" = "old-version" ] && ok "old tree intact after incomplete archive" \
        || bad "old tree damaged after incomplete archive"
fi

# --- cases 4-6: backup failure and rollback after partial extraction/restore -
for fault in backup extract restore loader; do
    M="$WORK/mnt-$fault"; make_rootfs "$M" "old-version"
    cp -a "$WORK/expected-config" "$M/etc/config"
    stage "$M" "$WORK/new.tar.gz" good
    # No block devices may be touched, even if the verification path changes.
    rm -f "$M/wayne-ota/boot.prev"
    if OTA_FAIL_MODE="$fault" run_block "$M"; then
        bad "$fault failure accepted"
    else
        case "$fault" in
            backup) expected='config backup failed' ;;
            loader) expected='OTA tree invalid' ;;
            *) expected='previous system restored' ;;
        esac
        grep -q "$expected" "$WORK/err" && ok "$fault failure rejected" \
            || bad "wrong error for $fault: $(cat "$WORK/err")"
        [ "$(cat "$M/usr/bin/marker")" = old-version ] \
            && ok "$fault: old rootfs restored/intact" || bad "$fault: old rootfs lost"
        diff -r "$WORK/expected-config" "$M/etc/config" >/dev/null \
            && ok "$fault: complete config restored/intact" || bad "$fault: config lost"
        [ "$(stat -c %a "$M/etc/config/nested/wifi")" = 600 ] \
            && ok "$fault: config permissions intact" || bad "$fault: config permissions lost"
    fi
done

# --- case 7: extracted tree fails executable validation --------------------
INVALID="$WORK/invalid"; cp -a "$NEW" "$INVALID"
chmod -x "$INVALID/sbin/init"
tar -czf "$WORK/invalid.tar.gz" -C "$INVALID" .
M7="$WORK/mnt7"; make_rootfs "$M7" "old-version"
cp -a "$WORK/expected-config" "$M7/etc/config"
stage "$M7" "$WORK/invalid.tar.gz" good
rm -f "$M7/wayne-ota/boot.prev"
# Discard the previous fixture's RAM boot backup to avoid hardware access.
rm -f "$WORK/ram/boot.prev"
if run_block "$M7"; then
    bad "non-executable init accepted"
else
    grep -q 'OTA tree invalid' "$WORK/err" && ok "invalid tree rejected" \
        || bad "wrong error for invalid tree: $(cat "$WORK/err")"
    [ "$(cat "$M7/usr/bin/marker")" = old-version ] \
        && ok "invalid tree: old rootfs restored" || bad "invalid tree: old rootfs lost"
    diff -r "$WORK/expected-config" "$M7/etc/config" >/dev/null \
        && ok "invalid tree: config restored" || bad "invalid tree: config lost"
fi

# --- case 8: no previous config (do not reuse a stale RAM config archive) ---
M8="$WORK/mnt8"; make_rootfs "$M8" "old-version"
stage "$M8" "$WORK/new.tar.gz" good
if run_block "$M8"; then
    grep -q factory-charge-limit "$M8/etc/config/wayne-charge" \
        && ok "absent old config keeps shipped defaults" || bad "stale config restored"
    [ ! -e "$WORK/ram/config.prev.tar.gz" ] \
        && ok "RAM config backup cleaned" || bad "RAM config backup left behind"
else
    bad "update without previous config aborted: $(cat "$WORK/err")"
fi

# A failed rollback must not be reported as a restored system.
MR="$WORK/mnt-rollback"; make_rootfs "$MR" "old-version"
stage "$MR" "$WORK/new.tar.gz" good
rm -f "$MR/wayne-ota/boot.prev" "$WORK/ram/boot.prev"
if OTA_FAIL_MODE=rollback run_block "$MR"; then
    bad "failed rollback accepted"
else
    grep -q 'previous rootfs restore FAILED' "$WORK/err" \
        && ok "failed rollback reported honestly" || bad "rollback falsely reported restored"
fi

[ "$FAIL" = 0 ] && { echo "PASS: staged OTA block"; exit 0; }
echo "FAILURES PRESENT"; exit 1