# WLAN CAP error 90 analysis (delegated read-only review, 2026-12-22)

Independent read-only trace of `wayne-wlfw` and the pinned QMI sources; no files or
device state were changed by the analysis.

## What error 90 is

- `90` is `QMI_PROTOCOL_ERROR_INCOMPATIBLE_STATE`, defined in libqmi 1.34
  `src/libqmi-glib/qmi-errors.h:316` (pin `3f07d6e5b4677558543b3b4484ea88ad92257e92`,
  recorded in `docs/wayne-sim-switch-investigation.md:103-106`). The 25.12 SDK recipe
  selects libqmi 1.36.0 (`scripts/patch-qmi-proxy-sdk.sh:16-19`), but `wayne-wlfw`
  parses the raw QMI result itself, so `90` is the firmware's response error, not a
  libqmi diagnostic string.
- It is not a missing BDF, calibration file or unsupported CAP number.

## Where it fails

- `tools/wayne-wlfw.c:530-550` registers the indication and prints `fw_status`;
  `:637-639` sends CAP (`0x0024`) and stops bring-up on a failed result.
- BDF upload and CAL_REPORT are later (`:654-672`), so this trace does not implicate
  them.
- The helper retries the CAP failure every two seconds (`:728-740`).
- `fw_status 0x5` = `ALREADY_REGISTERED` (`0x1`) + `MSA_READY` (`0x4`) without
  `FW_READY` (`0x2`). The helper's comment attributes CAP-before-MSA to timing
  (`wayne-wlfw.c:728-731`), but `0x5` makes that a lead, not a confirmed cause. The
  exact state conflict is still unknown.

## Build / runtime integration

- Helper based on upstream `wlfwd` commit `0b507065d9a41d0b5f4d933cb652143764744176`
  (`tools/wayne-wlfw.c:14-18`), built static aarch64 by `scripts/build-wlfw.sh:23-27`,
  required as an ELF by `scripts/assemble-2410.py:1061-1071`, staged at
  `/usr/lib/wayne/wayne-wlfw` (`:1227-1230`), run by procd service
  `overlay-openwrt/etc/init.d/wayne-wlfw` (`START=98`, respawn, `:6-8,24-45`).
- The 25.12 split workflow reuses the 24.10 assembler
  (`.github/workflows/build-2512-split-rom.yml:120-129`).
- The 2026-12-22 snapshot (`docs/evidence/wayne-post-sim-switch-20261222.md:27-28`)
  shows `phy0`/`wlan0`/hostapd enabled with repeated CAP failures and no independent
  RF scan; correlation with the lost SSID is established, sole causation is not.

## Safest next read-only confirmation

Collect the live `wayne-wlfw` log plus timestamped ICNSS/WLFW dmesg and any already
exposed ICNSS CAP/FW-ready counters in one observation window
(`docs/wifi-native-audit.md:182-203`). No service restart or firmware change is needed
to get it.

## Context for the live phone

After the modem-subsystem restart on 2026-12-22 the CAP error 90 loop ran because the
restart powered down `wlan_pd`; one full reboot cleared it (AP back on air, PC scan
sees `ImmortalWrt` ch1). App `1.3.13-r1`/`1.3.14-r1` remove/refuse that restart path.
