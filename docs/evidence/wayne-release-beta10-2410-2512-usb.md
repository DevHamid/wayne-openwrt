# Release evidence — testbuild-24.10.4-beta10 + testbuild-25.12.1-beta10 + USB track

**Date:** 2026-12-14
**Source commit (both lanes and the USB track):** `166348079d2803baca9ae0054d5fe3304ede7069`
(`fix(ci): resolve busybox-static from the Alpine index instead of a rotting pin`, main tip, contains every
fix from this board: `0d1bafb`, `7b4cd3d`, `bb2450f/9e6452a/0e1e3e8/47e1b07`, `bcd02b8`, `7f91c42`, `c703078/4d1cb2f`)
**Kernel source run reused by all three builds:** [`49224303026`](https://github.com/DevHamid/wayne-openwrt/actions/runs/49224303026) (`Build OpenWrt Wayne`, success, head = 1663480)

## Runs (all green)

| Lane | Run | Duration | Result |
|---|---|---|---|
| 24.10.4 (opkg) | [`49226599323`](https://github.com/DevHamid/wayne-openwrt/actions/runs/49226599323) | 4m10s | success |
| 25.12.1 TESTBUILD (apk) | [`49226603093`](https://github.com/DevHamid/wayne-openwrt/actions/runs/49226603093) — `rom` job `151445320642` calls `build-2410-split-rom.yml@1663480` | 14m51s | success |
| USB rescue track | [`49227435785`](https://github.com/DevHamid/wayne-openwrt/actions/runs/49227435785) | 2m35s | success |

Provenance asserted by the workflow, read back from the job logs (not inferred):

- 24 lane: `SOURCE_RUN: 49224303026`, `SOURCE_SHA: 166348079d2803baca9ae0054d5fe3304ede7069`, `RELEASE_TAG: testbuild-24.10.4-beta10`.
- 25 lane (rom job): `SOURCE_RUN: 49224303026`, `SOURCE_SHA: 166348079d2803baca9ae0054d5fe3304ede7069`, `RELEASE_TAG: testbuild-25.12.1-beta10`. The explicit `source_sha` input was passed, so the stale `af0766e672...` default never applied.
- `Verify source run and kernel provenance` passed in both lanes; the kernel artifact (`Image.gz-dtb`) is downloaded from source run 49224303026.
- GitHub reports both releases' `target_commitish` as `166348079d2803baca9ae0054d5fe3304ede7069`.

## Release assets — verified by listing the release, not the run status

### testbuild-24.10.4-beta10
<https://github.com/DevHamid/wayne-openwrt/releases/tag/testbuild-24.10.4-beta10>

| Asset | Bytes | sha256 |
|---|---|---|
| wayne-openwrt-rom.zip (flashable) | 226801592 | `492d362434335c710af6b030a8dd0e0bd08d92e17fd994a1b9937774cfde0751` |
| wayne-sysupgrade.bin (OTA) | 228382428 | `2b79262d5738bd939737ed7e4005e6ceca0f7f18dfd88522e5906c749782797e` |
| rootfs.tar.gz | 212833860 | `2dd6bb422bb4243db860029060522b36b24bb0136729b0a9ba28817e353a0335` |
| rom-boot.img | 15548416 | `2f7b1f949b9f9c350ead41707cce85ee578c852697d10222215cc654b19bfefe` |
| boot-usb.img (USB track) | 15544320 | `348b254ac3962fa4da376bb2811988d59e8b92fb52d2f10cac101af765beb243` |
| rootfs-usb.img.xz (USB track) | 111092992 | `049a5d92c3ee4eab5791bb71e9d2ccdfe9b15672f42a8cb533a3cf62ab43a7e1` |
| vendorUP.zip (optional, separate) | 299766533 | `6841ac72130b14e4380fa7df4cc9eebf590920804fe84d0f7067937664cb0039` |

### testbuild-25.12.1-beta10
<https://github.com/DevHamid/wayne-openwrt/releases/tag/testbuild-25.12.1-beta10>

| Asset | Bytes | sha256 |
|---|---|---|
| wayne-openwrt-rom.zip (flashable) | 225315037 | `45de63d465c47bc96815d0faa7b4bc818f579dace09d7770f39c0a5869e5a49d` |
| wayne-sysupgrade.bin (OTA) | 226597821 | `729cb98eccd201d5c429be87cf91e45f2207c5bc3f3f424776effa57a303559b` |
| rootfs.tar.gz | 211049253 | `e8e32a2ee1d83734f3b56fc8137080922ca0e904b4a4314a803a55ec139d09cd` |
| rom-boot.img | 15548416 | `69067678cb07ca7c6c66b32fd4506021a2c1a3d2067dc509499b52b51fc32477` |
| vendorUP.zip (optional, separate) | 299766533 | `6841ac72130b14e4380fa7df4cc9eebf590920804fe84d0f7067937664cb0039` |

All sha256 values above are the server-side `digest` values returned by the GitHub Releases API for the uploaded
assets, and the four downloaded payloads (both `rootfs.tar.gz`, both `wayne-openwrt-rom.zip`) re-hashed locally to the
same values.

Both release bodies now start with a "Two lanes, one release page" table that links the two tags, so either page
reaches the other lane and the USB track is named on both.

## Content verification of the published payloads (offline, on the host)

Downloaded and opened on the host (never on the phone):

- `rootfs.tar.gz` (both lanes) — sha256 matches `MANIFEST`. Extracted and checked for this board's fixes:
  - `admin/modem` menu `order=1`, dashboard `order=20`, `wayne-modem` `order=5` (landing-page change `c703078`).
  - `usr/lib/wayne/wayne-menu-title.uc` + `etc/init.d/wayne-menu-title` + `etc/uci-defaults/99-wayne-menu-title` +
    `etc/hotplug.d/uci/11-wayne-menu-title` (hostname menu titles, `bb2450f`).
  - `radio-lib.uc` exports `state_settable`; `radio.js` gates on `d.state_settable === true` and still drives
    `persist_on`/`persist_off` (`7f91c42`).
  - `etc/config/wireless` carries `wifi-iface 'guest_radio0'`, `etc/config/network` the `br-guest` bridge,
    `etc/uci-defaults/93-wifi-guest` present (`bcd02b8`).
  - `www/luci-static/resources/view/status/include/` contains `10_system.js` and no `00_wayne.js` / `01_wayne_charge.js` (`0d1bafb`).
  - `dashboard.uc` `airplane()` has no `set_wifi()` call and `verified` requires modem down + wifi up (`7b4cd3d`).
  - 25 lane additionally ships APK userspace (`usr/bin/apk`, `etc/apk/world`, `lib/apk/db`) with no `opkg` binary.
- `wayne-openwrt-rom.zip` (both lanes) — sha256 matches the API digest; `zipfile.testzip()` returns no bad member;
  contains `boot/boot.img`, `system/rootfs.tar.gz`, `META-INF/com/google/android/{update-binary,updater-script}`.
  The members' sha256 equal the lane's published `rom-boot.img` and `rootfs.tar.gz` byte for byte.
- `wayne-sysupgrade.bin` (both lanes) — header magic `WAYNEUP1`; the boot digest embedded at offset 24 equals the
  lane's `rom-boot.img` sha256 (24: `2f7b1f94…`, 25: `69067678…`), so the OTA image points at the same kernel as the
  release asset.
- `USB-PROVENANCE.json` — `usb_commit 166348079d…`, `run_id 49227435785`, source assets match the 24.10.4
  `rom-boot.img` / `rootfs.tar.gz` digests; `USB-SHA256SUMS` matches the uploaded USB assets.

## Offline tests on main (1663480)

`scripts/test-2410.py`, `test-2512.py`, `test-app-parity.py`, `test-landing.py`, `test-menu-title.py`,
`test-guest-wifi.py` — all OK on the release commit.

## NOT verified

- **No flash, no boot, no sysupgrade.** Nothing was run on the phone for this task; the builds are unqualified on
  hardware.
- The USB rescue track is still experimental and has never been device tested.
- The landing page, radio gating, guest Wi-Fi, airplane-mode and hostname-title behaviour are only verified offline
  and by rootfs content inspection here; no rendered page, no live band/mode write, no live SIM switch, no reboot.
