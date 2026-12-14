# Airplane mode leaves Wi-Fi running

Airplane mode now turns **cellular and Bluetooth** off and keeps the Wi-Fi AP up.
Wi-Fi is this device's only uplink once cellular is down, so taking the AP down
stranded every wireless client with no way to restore it except USB.

## Change

- `overlay-openwrt/usr/lib/wayne/dashboard.uc`
  - `airplane(true)`: no longer calls `set_wifi(false, w.radios)`. The restore file
    is now `{modem, data, wifi: false, bluetooth}` — `wifi: false` records that Wi-Fi
    was left alone, and the `radios[]` array is gone.
  - `airplane(false)`: no longer calls `set_wifi(true, saved.radios || [])`. A
    restore file from an older build still parses; its `radios[]` is ignored rather
    than replayed. Cellular (`modem`) and Bluetooth are restored as recorded.
  - `status()`: `airplane.verified` is now
    `r.enabled === false && w.enabled === true && (!b.supported || b.enabled === false)`
    — cellular off **and** Wi-Fi observed up. A dead hotspot can no longer read as a
    successful airplane mode.
  - `control()`: the "turn airplane mode off first" gate now covers `bluetooth` and
    `data` only, so Wi-Fi stays controllable while airplane mode is on.
- `overlay-openwrt/www/luci-static/resources/view/wayne-modem/status.js`
  - Wi-Fi button capability no longer includes `!air` (it stays enabled and its
    state stays readable during airplane mode). Cellular/Bluetooth keep the gate.
  - Airplane confirmation text: "Cellular and Bluetooth will change state; Wi-Fi
    stays on so your wireless clients keep their uplink."
- Tests: `scripts/fixtures/dashboard-assertions.uc` (backend), `scripts/test-netsync-dashboard.cjs`
  (rendered page), `scripts/test-dashboard.py` (source guards).
- `README.md`, `PROGRESS.md` updated to the new contract.

The deleted `status/include/00_wayne.js` is not part of this change (removed
earlier by the Status-page cleanup), so no UI copy remains there.

## Verified offline

Backend fixture, run through the **real ucode interpreter on the phone** (fake
hardware: stubbed `readfile`/`writefile`/`ubus`/`popen`, production functions
unmodified). No radio, sysfs or ubus write was performed; only a temp script under
`/tmp` was written:

```
python3 scripts/test-dashboard.py --emit-ucode > dashboard-tests.uc
... | ssh bridge 'ssh root@192.168.1.1 "cat > /tmp/dashboard-tests.uc && ucode /tmp/dashboard-tests.uc"'
TOTAL 59 backend checks passed   RC=0
```

Airplane-specific checks that passed:

- airplane mode verifies with cellular off and Wi-Fi still up
- airplane mode never takes the Wi-Fi radio down (no `network.wireless down` call)
- airplane mode still turns Bluetooth off
- restore file records cellular/Bluetooth state and no Wi-Fi radios to re-enable
- Wi-Fi stays controllable while airplane mode is on
- mobile data cannot be re-enabled while airplane mode is on
- Bluetooth cannot be re-enabled while airplane mode is on
- airplane mode is not verified if Wi-Fi goes down / verified again once it is back
- airplane restore brings cellular and Bluetooth back and leaves Wi-Fi alone
- airplane restore never asks netifd to bring a Wi-Fi radio up
- legacy restore file with Wi-Fi down is not verified under the new contract
- legacy `radios[]` is parsed and ignored, never restored

Rendered page (jsdom, `NODE_PATH` pointing at a local jsdom install):

```
node scripts/test-netsync-dashboard.cjs
PASS Modem rendering, real endpoint wiring, ... reboot reset   RC=0
```

with new assertions: Wi-Fi button enabled and showing `On` while
`airplane.enabled` is true, cellular button disabled, airplane confirmation text
contains "Wi-Fi stays on" and does not contain "Wi-Fi and Bluetooth".

Source guards (`python3 scripts/test-dashboard.py`, 6 tests pass, native-ucode test
skipped on this host because `ucode` is not installed there):

- `test_airplane_backend_never_touches_wifi` — no `set_wifi(` inside `airplane()`,
  no `radios: []` in the restore file, gate is `['bluetooth', 'data']`, verified uses
  `w.enabled === true`.
- `test_no_ui_copy_promises_wifi_turns_off_with_airplane` — no view line mentioning
  airplane may promise Wi-Fi turning off; the prompt must say "Wi-Fi stays on".

## NOT verified

- No hardware run of the new build: no flash, no reboot, no sysupgrade, no real
  airplane toggle. The old contract was the last on-device behaviour observed.
- No on-device `ubus call wayne.dashboard status` with the new `verified` rule.
- The rendered-page check runs in jsdom, not in a real browser on the device.
- `scripts/test-guest-wifi.py` fails on file mode (`93-wifi-guest` is committed
  `100644`, test expects `0755`) — pre-existing on `main`, unrelated to this change.
