# Wayne pocket modem — beta run progress

**Plain-language run log · 11 December 2026**
This is the reader-friendly changelog for the current beta run. The [technical reference](README.md) and [project progress](PROGRESS.md) keep the engineering evidence and broader project status; this page is only about this run.

## Current status

The work is underway, not a finished beta. The project already has published 24.10 and 25.12 test images from earlier builds, but there is no new beta image or new release from this run yet. The phone is offline because electricity is down, so no current boot, modem, Wi-Fi, charging, installation, or reboot check can be performed.

| Work area | Status | In plain language |
|---|---|---|
| Kernel branch | **Changed; hardware check pending** | The build default now selects `feat/le9uo-switch-zstd` instead of `adios-wayne`. The change is on the repository's main branch. No kernel build or phone boot is evidence of this run yet. |
| Modem missing after reboot | **Source committed and backed up; device check pending** | The worker now starts one persistent QMI helper before ModemManager. Its three lifecycle checks pass, and the broader offline suite passes with one architecture-specific skip. It has not been installed or reboot-tested on the phone. |
| Charge limit | **Source committed and backed up; physical cycle pending** | The beta fix prevents an old status response from turning the form back off after a successful enable, and rejects settings that did not really save. The UI fixture passes. This is not battery bypass, and a real charge/discharge cycle is still untested. |
| Wi-Fi bring-up | **Source committed and backed up; device check pending** | The worker preserves disabled and station-only profiles while recovering only an enabled LAN access point and its bridge. Offline tests pass with one real-DHCP-parser skip; a new clean-install and client-data test still need the phone. |
| Dashboard redesign | **Offline layout work documented; device recheck pending** | Responsive layout checks and a previous 24.10 build are recorded in the technical docs. A beta image has not been built and checked on the phone. |
| Upgrade explanation | **Written and published on its worker branch** | The [comparison guide](https://github.com/DevHamid/wayne-openwrt/blob/docs/sysupgrade-stock-comparison-t-f850affb/docs/sysupgrade-stock-comparison.md) explains why Wayne's bundle differs from stock armsr. Neither the guide nor offline fixtures prove an actual phone upgrade. |
| lk2nd USB-boot research | **Written and backed up; hardware support unproven** | The [research note](https://github.com/DevHamid/wayne-openwrt/blob/docs/wayne-usb-boot-emmc-readonly-t_04f503d1/docs/wayne-usb-boot-feasibility.md) distinguishes a host-sent temporary boot image from booting a thumb drive. It recommends a conditional RAM-booted Linux route, not assuming lk2nd solves failed internal storage. It has not been tested on Wayne. |
| 24.10 + 25.12 releases | **Earlier test releases exist; beta refresh pending** | Both release lines have earlier published downloads. The 24.10 line remains the production baseline; 25.12 remains an unqualified test build. There is no new release from this beta run yet. |

## Beta-run changelog

- **11 Dec — switched the kernel build default.** Builds now select `feat/le9uo-switch-zstd` by default instead of `adios-wayne`. This updates what the build will request; it does not establish that the kernel compiled, the phone booted, or the warm-reboot issue was fixed.
- **11 Dec — compared Wayne's updater with stock armsr.** The guide records the different image formats and update paths, including the important limits: an offline image check does not prove installation safety, and the updater is not an A/B or power-loss-safe update system.
- **11 Dec — added the persistent modem helper candidate.** Its initial harness failures were corrected by the worker; lifecycle and broader offline checks now pass, with an architecture-specific skip kept explicit. The branch is backed up, but no build, installation or repeated-boot success is claimed.
- **11 Dec — protected charge-limit enablement.** An older status poll can no longer silently undo the form's successful enable result, and the backend reads saved settings back before changing the live charging policy. This is tested offline, not a new battery-cycle measurement.
- **11 Dec — preserved USB-boot research.** A temporary image sent by a PC is not the same as booting from a thumb drive; neither lk2nd support nor a working USB-storage boot is claimed for the phone.
- **11 Dec — kept Wi-Fi recovery separate from station mode.** The source change recovers an enabled access point without forcing a disabled or station-only profile into router mode. It is committed and backed up; real association, clean installation and routing remain device checks.
- **11 Dec — added a repeatable safety checkpoint.** The beta sweep publishes committed worker tips and checks their exact remote copies. All currently inventoried worker branches passed the checkpoint with no uncommitted work. It flags later uncommitted edits instead of pretending a previous commit includes them. This is a command to run at progress checkpoints, not an installed background backup service.
- **Earlier published builds retained as the baseline.** The [24.10.4 test release](https://github.com/DevHamid/wayne-openwrt/releases/tag/testbuild-24.10.4-dual-20261208-1) and [25.12.1 test release](https://github.com/DevHamid/wayne-openwrt/releases/tag/testbuild-25.12.1-20261208-6) have downloadable assets. Their existence is separate from a new beta build, installation, or device qualification.

## What happens next

1. Review the backed-up modem, charge-limit, Wi-Fi and dashboard candidates without treating them as installed or merging an unreviewed branch.
2. Keep the published comparison and USB-boot research linked to their tested limits.
3. Reconcile both progress documents after each new worker checkpoint and repeat the branch safety check after later edits.
4. Build and inspect matched 24.10 and 25.12 beta artifacts in GitHub Actions; verify the appropriate release assets before calling either published.
5. After electricity and device access return, schedule separate safe tests for boot, modem registration/data, Wi-Fi, charging behavior, and upgrade/recovery. Keep source, CI, installed-image, and live-device results distinct.

## Keep this log current

For every meaningful beta-run change, update this page and the dated beta section in `README.md` together in the same documentation checkpoint. State the result and what remains untested; never turn a branch, passing fixture, successful build, or published download into a hardware claim. Preserve all worker edits and commit/push feature branches; do not rewrite or force-push `main` history.
