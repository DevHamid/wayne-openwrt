# Wayne sysupgrade OTA correction

## Provenance: beta6 overlay report

The published `testbuild-25.12.1-beta6/rootfs.tar.gz` was downloaded and
`./lib/upgrade/platform.sh` compared byte-for-byte with the tag's overlay source.
They match, and both contain the `command -v hexdump` fallback. The archive's
`etc/wayne-build.json` reports repository commit
`276348584e841b69e28ca5902d3d9f5f0b1c9291`, kernel source run `47922560756`.
The downloaded platform SHA256 is
`29b8861ac6f384134a9a0a41b0acdd1c580d6568a65ef9a5286dfc5143fe5762`.

Thus an assembly omission/overwrite is **not reproduced in the published
beta6 archive**. The device's reported od-only file has different provenance;
which earlier install or runtime modification supplied it is unresolved.
Do not identify that mismatch as an established assembler regression.

The shared assembler now reapplies all three OTA overrides after package
installation, and both split-ROM lanes validate the installed files plus the
actual packed rootfs archive. Stale/od-only/missing files fail the gate.
`assemble-2512.py` invokes the shared `assemble-2410.py` main function and the
25 workflow reuses the 24 split-ROM workflow, so these gates cover both lanes.

## Corrections

* Normalize all four decoder bytes to one byte per line, then mask signed
  hexdump bytes with awk before little-endian composition. `od -An -tu1`
  stays first choice. BusyBox `%d` reproduces 0xED as -19 under QEMU.
* Keep the upstream sysupgrade parser, image validator, `--test`, backup and
  confirmation flow. `-c` enumerates live `/etc` rather than `/overlay/upper`.
  Standard keep.d/sysupgrade.conf entries remain included. Runtime package
  database and generated-file exclusions remain in place. `-o` explicitly
  refuses with a `use -c` message rather than pretending an overlay exists.
* After successful validation/backup (and after the `--test` exit), exec the
  existing Wayne installer while SYSTEM is still mounted. Generic procd stage2
  would pivot/unmount SYSTEM and omit Wayne OTA tools, so merely removing the
  `/overlay` guard would not make a real flash work.
* Pass the archive and save-config policy through the existing wrapper to
  wayne-ota, stage a mode-0600 config archive before the boot write, and include
  its SHA256 in install.flag. The new boot bootstrap verifies/copies it to RAM
  before deleting SYSTEM, restores it after extraction, and uses the existing
  rollback branch on restore failure. `-n` suppresses old-UCI preservation.
  Direct wayne-ota invocations retain their previous default UCI preservation.

## Offline evidence and remaining acceptance

`test-upgrade.py`, `test-wayne-sysupgrade.py`, `test-ota.sh` exercise signed bytes,
backup content/permissions/symlinks, pure test mode, installed gate negative
controls, config staging/checksums and bootstrap restore/rollback.

`test-upgrade-native.py` runs the actual distro sysupgrade, validator, shell,
and hexdump in PRoot/QEMU with beta6 payload lengths. Both `--test` and
`-c --test` return 0 without `/overlay`, on patched 24.10.4 and 25.12.1 rootfs
copies. These sparse images test structural validation, not payload hashing.
The full 25 router-rootfs gate, native UCI and shipped D-Bus socket gate pass
on the beta6 filesystem with the final OTA installer applied.

No phone was flashed by this change. Fresh-built artifact install, a real
`sysupgrade -c` boot/system write, reboot, and post-boot config/management checks
remain a human hardware gate. Back up boot and configuration off-device before
that test. Do not mark the Kanban card hardware-complete on offline evidence.
