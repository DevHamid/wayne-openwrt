# Upgrade and release audit

Audited baseline: `31bdd2746c9de7eb07b81afe94ff8770664d8dd3`.
This is a source/offline-fixture audit, not device, CI, or publication evidence.

## Native sysupgrade and LuCI firmware upload ARE implemented for Wayne

`/lib/upgrade/platform.sh` in the assembled ROM is a Wayne-specific override
(overlay: `overlay-openwrt/lib/upgrade/platform.sh`), not the stock armsr hooks.
The stock armsr `platform.sh` detects the upgrade device from the kernel's
`root=PARTUUID=` cmdline via `export_bootdevice()`. Wayne has no `root=` (the
static bootstrap `/init` mounts the system partition by PARTNAME), so
`export_bootdevice` failed and `platform_check_image` returned
"Unable to determine upgrade device" for EVERY image -- sysupgrade was dead.

The override replaces those hooks:

- `platform_check_image` accepts ONLY a structurally valid `WAYNEUP1` container
  (magic, version 1, reserved 0, payload sizes, exact container length). It is a
  pure header read: nothing is written during `--test`.
- `fwtool_check_signature` / `fwtool_check_image` are pass-throughs, because the
  container has no fwtool metadata trailer and would otherwise be marked
  "invalid unless --force" by `/usr/libexec/validate_firmware_image`.
- `platform_do_upgrade` re-checks the header and hands the container to
  `/usr/lib/wayne/wayne-sysupgrade` -> `/usr/sbin/wayne-ota`, which re-verifies
  both payload SHA256s on device, backs up boot to `boot.prev`, writes boot,
  stages the rootfs, leaves `install.flag` and reboots. The bootstrap `/init`
  then swaps the rootfs and restores the previous `/etc/config`.
- `platform_copy_config` is a no-op: `wayne-ota` reboots inside
  `platform_do_upgrade`, before `do_stage2` would call it. Configuration
  preservation is the bootstrap's job (see `overlay-system/init`, section 3b),
  and `-n` cannot suppress it.

Stock OpenWrt/sysupgrade and LuCI auto-upgrade images are rejected by magic.
The container is a checksummed update, not a signed A/B image; power-loss safety
and rollback/interruption behaviour are not qualified. Never bypass the check
with `-F` on a foreign image, and see the limits in this audit.

Offline coverage: `scripts/test-upgrade.py` (`PlatformHookTests`) drives the real
hook file against a generated container -- valid image passes, stock/truncated/
wrong-version/reserved images are rejected, `platform_do_upgrade` delegates the
container path unchanged and gates on the header first, the fwtool probes pass a
readable container, and `platform_copy_config` is a safe no-op.
`scripts/check-router-rootfs.py` additionally gates the assembled rootfs on the
shipped, verbatim, non-executable, syntax-valid hooks.

The checksum-pinned base rootfs was downloaded and inspected:

- URL: https://downloads.immortalwrt.org/releases/24.10.4/targets/armsr/armv8/immortalwrt-24.10.4-armsr-armv8-rootfs.tar.gz
- SHA256: `16e1cd7c5dfb4b944119024843612b39afc1e6980383c6114a5966cca1b77fc5`
- `/etc/openwrt_release` already contains `r33602-e717d133ed6d` upstream.
  That banner is **not** evidence of a wayne-openwrt repository commit.
- Its `/lib/upgrade/platform.sh` implements generic armsr EFI/disk upgrades:
  `export_bootdevice`, partition-table comparison, ESP updates, and potentially
  whole-disk writes. The assembler does not replace it with Wayne hooks.
- `/sbin/sysupgrade` uses the native validator/upgraded path, not the custom
  wrapper. Presence of the stock command is not Wayne upgrade support.

Own-build identity comes from `etc/wayne-build.json` (`repository_commit`,
`source_run`, kernel and base-rootfs hashes), checked against the exact artifact,
plus CI run/source metadata. No running-device identity was checked here.

## Actual release asset chain

### Kernel/input lane: `.github/workflows/build.yml`

Non-tag builds compile the selected kernel ref, currently defaulting to
`debug/wayne-wlan-sfr-v2`, and upload `wayne-openwrt`. Inputs reused by the 24.10
assembler include `Image.gz-dtb`, matching modules and `bin/busybox-static` in
`openwrt-initramfs.cpio.gz`, and `kernel-source.txt`.
This workflow also assembles legacy 21.02 artifacts; its `release` job is
explicitly disabled (`if: ${{ false }}`). It is **not** the active 24.10 release
publisher. Its 23.05/24.10 test jobs produce experimental artifacts only.

### Shipping lane: `.github/workflows/build-2410-split-rom.yml`

1. Dispatch reuses `source_run` (default `44445539855`), optionally checking
   `source_sha`. An external `v*` tag push resolves a successful main/push run of
   `build.yml` for that exact repository SHA. Neither route recompiles a kernel.
2. `assemble-2410.py` combines the hash-pinned 24.10.4 rootfs with the reused
   kernel's modules/static tools and current repository helpers/packages.
   Release CI builds diagd and UIM helpers before assembly; modem/WLAN firmware
   staging happens before archiving. No WiFi/modem packaging was changed here.
3. The static bootstrap comes from `overlay-system/init` and the USB helper.
   `pack-boot.py` preserves the donor boot-image header/cmdline and combines
   reused kernel + new bootstrap into `build/rom-boot.img`; size is gated below
   33554432 bytes. Donor URL is pinned to Kernel_Action commit
   `c947c2c04f1445437f507f2b138c34e918d3d54f`.
4. `build/rom/system/rootfs.tar.gz` is archived from the assembled tree.
   `build/wayne-openwrt-rom.zip` contains `boot/boot.img`,
   `system/rootfs.tar.gz`, and recovery scripts. `recovery/update-binary` formats
   system and writes boot; the current script does not format userdata.
5. `make-sysupgrade-bin.py` combines the SAME boot/rootfs into a 152-byte header
   (`<8sIIII64s64s`) plus the two payloads. `make-manifest.sh` hashes those SAME
   files and emits `version`, `boot_url`, `boot_sha256`, `rootfs_url`,
   `rootfs_sha256`. Online URLs target release assets `rom-boot.img` and
   `rootfs.tar.gz`; blank-tag manifests intentionally have empty URLs and must
   be localized before direct use with wayne-ota.
6. Actions artifact `wayne-openwrt-2410-rom` contains the ZIP, boot, MANIFEST,
   rootfs tarball, custom BIN, and bootstrap cpio. Release uploads contain the
   first five (not the bootstrap cpio).
7. External `v*` tag push: `docs.yml` creates/owns the release notes/body and
   CHANGELOG update; split-ROM attaches those five assets. Missing release after
   the bounded wait is now a failed job, not a false green publication.
8. Dispatch with nonempty release_tag: this patch makes the SAME run validate
   the tag's existing target, create a missing tag without force, generate notes,
   and publish/upload directly. Stable `v[0-9]*` is not prerelease; other tags
   are prereleases. This does NOT rely on a GITHUB_TOKEN tag push triggering
   another workflow (GitHub suppresses that event). This dispatch route does not
   commit CHANGELOG back to main. Empty-tag dispatch remains artifact/offline-only.

### Other workflows

- `nightly.yml`: clears previous nightly release/tag, then explicitly dispatches
  split-ROM on main with release_tag=nightly. Explicit workflow_dispatch is
  permitted with GITHUB_TOKEN; ordinary tag-push fanout is not.
- `build-2410.yml`: pinned kernel provenance, 24.10 RAM-debug artifact only.
- `build-2410-ujail.yml`: pinned kernel plus patched SDK-built ujail, RAM-debug
  artifact only; no GitHub Release publication.
- `repack-rom-handoff.yml`: pinned historical ROM/run, bootstrap-only repack,
  unchanged kernel/rootfs; uploads `wayne-rom-handoff-fix`, no publication.
- `docs.yml`: diagrams and external-v-tag release body/CHANGELOG owner; it does
  not build firmware.

GitHub event rule reference:
https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/trigger-a-workflow#triggering-a-workflow-from-a-workflow

## Regression-tested corrections

- Wrapper no longer requires a standalone `od` or shell substring extensions;
  it explicitly calls bundled static BusyBox and emits real key=value manifests.
  It retains temporary-file cleanup after the child returns and rejects wrong
  container version/reserved field/length/checksums before invoking OTA.
- Packer documentation now describes the actual 152-byte format and does not
  label it native OpenWrt sysupgrade.
- OTA rejects a rootfs missing the musl loader before any boot write, matching
  the bootstrap's minimum archive requirements.
- OTA saves the entire old boot partition, rather than truncating its backup
  based on the new image's length.
- Bootstrap reads install.flag as data, not root shell code. Its sync operations
  explicitly use static BusyBox because the bootstrap has no sync symlink.
- Split-ROM release regressions above are corrected and the new tests are CI
  gates. Existing OTA fixtures now isolate RAM temporary paths too.

## Remaining limitations / validation not performed

- Native sysupgrade / LuCI manual upload now works through the Wayne
  `platform.sh` override: it accepts only the WAYNEUP1 container and delegates
  to `wayne-sysupgrade` -> `wayne-ota`. This was verified OFFLINE only
  (`scripts/test-upgrade.py` `PlatformHookTests` plus the
  `check-router-rootfs.py` rootfs gate); no on-device `sysupgrade --test`,
  warm-reboot install, or LuCI upload was performed for this change. Native
  backup/restore semantics are limited: `-c`/`-o` overlays are not used (the ROM
  has no `/overlay`), and config carry-over is the bootstrap's `/etc/config`
  backup, which `-n` cannot suppress.
- OTA is not atomic/A-B or power-loss safe: boot is written before the rootfs
  install flag is committed; bootstrap removes the system tree before extracting
  the replacement. No interruption/recovery proof is claimed.
- Bootstrap rollback branches are asymmetric: extraction failure restores the
  rootfs but not boot; tree-verification failure tries both. Restore return codes
  are not comprehensively checked. RAM holds rootfs plus rollback archive; no
  measured target memory budget or OOM-failure proof exists.
- SHA256 checks are integrity checks, not signatures or authenticated release
  metadata. Custom offline payloads must be trusted; archive traversal/symlink
  hardening, board/model binding, and anti-rollback are not comprehensive.
- Settings/packages persistence is not native sysupgrade preservation. Current
  24.10 assembler disables automount in fstab; no userdata persistence was proven.
- Source-run pin is optional on dispatch; record/check exact source SHA and
  kernel provenance for each delivered build. Live package-feed contents remain
  build-time inputs. A green assembler is not hardware validation.
- Nightly still removes the previous release before the replacement succeeds;
  transient absence and concurrent-run races remain possible.
- No SSH, device writes, kernel builds, CI dispatch, push, tag, or release was
  executed during this audit. OTA happy path on physical boot/system partitions,
  reboot/install/rollback, USB recovery, configuration retention, modem/WiFi,
  watchdog/soak, and power interruption remain hardware gates.

Offline commands: `python3 scripts/test-upgrade.py -v`,
`python3 scripts/test-2410.py -v`, `sh scripts/test-ota.sh`,
`sh scripts/test-usb-gadget-bringup.sh`. `BB_HOST=/path/to/native/busybox.static`
also exercises the container wrapper under a real host BusyBox ash/od; it is
not ARM64 execution. The existing ARM64 PID test requires BB and QEMU in CI.
