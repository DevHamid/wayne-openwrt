# Wayne `sysupgrade.bin` vs stock armsr sysupgrade

## Verdict

**DIFFERENT.** Both use OpenWrt's `sysupgrade` command as an entry point, but the Wayne implementation is not the stock OpenWrt/ImmortalWrt armsr upgrade format or flashing method. Wayne replaces the armsr platform hooks and accepts only the project's custom `WAYNEUP1` bundle. Stock armsr images are deliberately rejected; a stock armsr image is not a substitute for a Wayne update.

The comparison below uses the `v24.10.4` armsr `platform.sh` from both OpenWrt and ImmortalWrt. The fetched files are identical. Wayne's assembled 24.10.4 image starts with the ImmortalWrt armsr rootfs, but `scripts/assemble-2410.py` installs the Wayne `platform.sh` override at `/lib/upgrade/platform.sh`.

## What is the same

- The user-facing command is OpenWrt's `/sbin/sysupgrade`; the normal platform hooks are its integration point.
- The intended operation is an in-place system upgrade, not the recovery ZIP's clean-install procedure.
- Image checking is supposed to reject unsuitable files before the update path writes flash.

Those similarities do not imply image-format, target-layout, backup, or flashing compatibility.

## What differs

| Area | Stock OpenWrt/ImmortalWrt armsr v24.10.4 | Wayne implementation |
|---|---|---|
| Upgrade-device discovery | Calls `export_bootdevice()` and `export_partdevice()` to identify a disk, then inspects its partition table. | Does not use the armsr disk/EFI path. Wayne's static `/init` finds `system` by `PARTNAME`; `wayne-ota` finds `boot` and `system` the same way. |
| Accepted image | Generic armsr disk image. The checker compares the image and live disk partition maps. | Only a `WAYNEUP1` version-1 container with a 152-byte header followed by `boot.img` and `rootfs.tar.gz`. The header has lengths and separate SHA-256 hex digests. |
| Upgrade action | Depending on partition layout and options, writes a whole disk or writes image partitions individually; includes special handling for the EFI System Partition and can update its boot files. | `platform_do_upgrade()` invokes `wayne-sysupgrade`, which verifies/extracts the container and invokes `wayne-ota`. That updater backs up and writes the boot partition, stages the new rootfs on SYSTEM, records an install flag, and reboots. The bootstrap `/init` verifies and swaps the SYSTEM tree on the next boot. |
| Configuration path | `platform_copy_config()` copies the sysupgrade backup to an available disk partition. | `platform_copy_config()` is a no-op because the updater reboots from inside `platform_do_upgrade()`. The bootstrap saves and restores `/etc/config` while replacing the SYSTEM tree; this is Wayne-specific and is not stock armsr backup behavior. |
| Firmware metadata | Uses the stock armsr sysupgrade image/checking path. | `WAYNEUP1` has no fwtool metadata trailer. Wayne's `fwtool_check_signature()` and `fwtool_check_image()` are readable-file pass-through checks; they do not establish a cryptographic signature. The payload SHA-256 values check integrity, not publisher authenticity. |
| Target assumptions | Generic armsr EFI/GPT disk and partition layout. | Wayne's Android-style split layout, boot and SYSTEM partitions, and its own bootstrap. Modem, EFS-related, recovery, vendor, and userdata partitions are outside the updater's declared write scope. |

The key stock blocker is in the armsr image check: stock `platform_check_image()` fails if `export_bootdevice()` / `export_partdevice()` cannot determine a disk and reports “Unable to determine upgrade device.” Wayne does not boot with the `root=PARTUUID=` argument these hooks use: its static bootstrap mounts SYSTEM by `PARTNAME`. Even if that check were bypassed, the stock armsr writer assumes a disk/EFI partition map that is not Wayne's layout. This is why the project supplies different hooks and a different installer rather than adapting the stock armsr writer to Wayne's partition table.

### What “native sysupgrade works” means here

The native command is the front end, not the image standard. Its Wayne-specific `platform.sh` validates the `WAYNEUP1` header and delegates to the project's updater. Consequently:

- The project's `wayne-sysupgrade.bin` is intended for Wayne's installed hooks, not stock OpenWrt/ImmortalWrt sysupgrade or attended-upgrade tooling.
- Stock armsr sysupgrade images are rejected by magic, and Wayne's custom bundle is not an armsr disk image.
- `sysupgrade --test` exercises the platform image check. That check verifies readable input, magic, version, reserved field, nonempty payload lengths, and exact total container length. It does **not** invoke `wayne-sysupgrade`, verify the embedded payload hashes, write partitions, or prove the subsequent reboot/install path.
- The wrapper rechecks the container and validates both payload SHA-256 values before handing files to `wayne-ota`. Those checks run during installation, not in the platform's `--test` hook.

## Other upgrade/install code in this repository

Wayne has multiple project-specific delivery paths; none makes the updater the stock armsr implementation:

1. **`wayne-ota` manifest path:** `/usr/sbin/wayne-ota` also accepts its own key/value manifest and can fetch local/file URLs or HTTPS payloads. The `WAYNEUP1` wrapper creates a temporary manifest and passes local extracted payloads into this existing OTA mechanism.
2. **Recovery ZIP:** `recovery/update-binary` is a clean-install/recovery route. It formats SYSTEM, extracts the ZIP's rootfs there, and flashes the boot image. It is not the same as an in-system sysupgrade and has different data-preservation consequences.
3. **Legacy `scripts/install-rom.sh`:** this is an older in-system tar-overwrite installer with fixed partition assumptions. It is not the current `WAYNEUP1` platform-hook path or the stock armsr implementation.

The current `WAYNEUP1` contract is implemented across `scripts/make-sysupgrade-bin.py`, `overlay-openwrt/lib/upgrade/platform.sh`, `overlay-openwrt/usr/lib/wayne/wayne-sysupgrade`, `overlay-openwrt/usr/sbin/wayne-ota`, and `overlay-system/init`.

## Evidence and what remains device-gated

Repository tests exercise generated bundles and updater/bootstrap fixtures on the host. They are offline software/fixture evidence only; they cannot prove the currently installed phone image has these hooks, that the phone's actual partition discovery matches the code, or that its storage and reboot behavior are safe. No device was contacted or flashed for this comparison.

On a Wayne device, with the exact matching and trusted Wayne bundle available, the remaining initial qualification is:

1. **Run `sysupgrade --test /path/to/wayne-sysupgrade.bin`.** Confirm the installed `/lib/upgrade/platform.sh` is the Wayne override and the command exits successfully. This is a no-flash platform/header check only; it does not establish payload-hash validity or installability. Stop if the command fails or the installed build/artifact provenance is uncertain.
2. **Only after the test passes and a recovery route and backups are ready, run `sysupgrade -c /path/to/wayne-sysupgrade.bin` as the separately approved installation step.** Observe the wrapper and OTA logs through boot backup, boot write/readback, rootfs staging, install-flag handling, and reboot. This is the first check of the on-device payload hashes, block-device/PARTNAME discovery, free-space and partition-size assumptions, actual writes, and bootstrap execution.
3. **After reboot, verify the installed build identity, both expected boot and SYSTEM contents, preserved `/etc/config`, and normal boot/management access.** Confirm the temporary OTA staging state is cleaned up and no unrelated partitions changed.
4. **Keep interruption and rollback as separate unqualified cases.** Source review and a successful normal update would not prove safety under power loss, a failed rootfs swap, a warm-reboot hang, or recovery/rollback edge cases. The updater is not an A/B or established power-loss-atomic mechanism.

Until those device steps are observed on the target, report the feature as source-implemented and offline-tested, not hardware-qualified. Do not treat the command examples as evidence that either command has already been run.

## Source references

- OpenWrt v24.10.4 armsr hooks: <https://raw.githubusercontent.com/openwrt/openwrt/v24.10.4/target/linux/armsr/base-files/lib/upgrade/platform.sh>
- ImmortalWrt v24.10.4 armsr hooks: <https://raw.githubusercontent.com/immortalwrt/immortalwrt/v24.10.4/target/linux/armsr/base-files/lib/upgrade/platform.sh>
- Wayne image assembly/override wiring: `scripts/assemble-2410.py`
- Wayne platform hooks: `overlay-openwrt/lib/upgrade/platform.sh`
- Wayne container builder: `scripts/make-sysupgrade-bin.py`
- Wayne bundle wrapper and OTA installer: `overlay-openwrt/usr/lib/wayne/wayne-sysupgrade`, `overlay-openwrt/usr/sbin/wayne-ota`
- Wayne bootstrap install/config-preservation path: `overlay-system/init`
- Recovery route: `recovery/update-binary`
- Offline platform-hook tests: `scripts/test-upgrade.py` (`PlatformHookTests`)
- Existing upgrade audit: `docs/upgrade-release-audit.md`
