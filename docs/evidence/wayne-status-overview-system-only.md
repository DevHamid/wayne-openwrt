# Status → Overview: stock System only

Removes every Pocket-Modem overview widget from the LuCI Status page, keeping the
stock System section. Dashboard RPC and modem-page controls are untouched.

## Change

- Deleted `overlay-openwrt/www/luci-static/resources/view/status/include/00_wayne.js`
  (Pocket Modem overview) and `01_wayne_charge.js` (battery-charge tile).
- `scripts/assemble-2410.py`: dropped both includes from the copy lists
  (`install_wayne_dashboard`, `install_wayne_power_storage`); kept
  `10_system.js`.
- `.github/workflows/build-2410-split-rom.yml`: rootfs gate now asserts
  `10_system.js` present and no `00_wayne.js` / `01_wayne_charge.js`.
- `scripts/check-router-rootfs.py`: `check_power_storage` no longer requires the
  charge UI include; a new gate in `check()` asserts the include dir is
  System-only. The 25 lane reuses the same 2410 assembler, so it loses the
  includes too.
- Tests: removed `00_wayne.js` expectations from `scripts/test-dashboard.py`;
  deleted `scripts/dashboard-layout-fixture.py` and `scripts/test-charge-ui.cjs`
  (their subjects no longer ship) and their workflow invocations.
- `README.md` home/status section rewritten to document System-only Overview.

## How registration works (verified against upstream LuCI)

Stock `luci-mod-status` `view/status/index.js` calls
`fs.list('/www/view/status/include')` and `require()`s **every** `*.js` in the
directory (sorted). There is no registration list outside the directory; dropping
the files from the rootfs is sufficient. Because only `10_system.js` remains,
Status/Overview renders just the System section.

## Offline verification (this environment)

- `python3 scripts/test-dashboard.py -v` — OK (5 ran, 1 skipped ucode)
- `python3 scripts/test-power-storage.py -v` — OK (charge runtime, not UI)
- `python3 scripts/test-2410.py -v` — OK (38 ran)
- `python3 scripts/test-2512.py -v` — OK (17 ran)
- `python3 scripts/test-app-parity.py -v` — OK (5 ran)
- Temp rootfs built via `install_wayne_power_storage` + `install_wayne_dashboard`:
  include dir contains only `10_system.js`; `wayne.charge` and
  `wayne.dashboard` RPC binaries/config still shipped.
- No dangling `require`/RPC: the deleted includes were referenced only by the
  files updated/deleted above; `status.js` (modem page) keeps its own charge and
  airplane UI/RPCs.

## Not verified

- No hardware build or device boot performed (task forbids flashing/reboot).
  The rootfs gate changes are asserted offline; the on-device render is
  unqualified until a build runs and someone opens Status → Overview.
- Charge UI now lives only on the modem page (Wayne Modem → status.js), which
  already hosted charge limit + low-battery shutdown controls; capability not
  dropped.
