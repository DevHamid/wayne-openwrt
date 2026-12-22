# Five warm reboots: LTE returns, AP beacon scan unavailable (2026-12-22)

## Test shape and safety

Three separate single-reboot checks were made with the PC lock held each time and USB serial `deadbeef001155` / product `Wayne M5` verified (plus a fourth sample appended below). Each started only from `connected` LTE with `wwan` up and a default route via `rmnet_data0`. No fastboot/adb commands, raw partition writes, modem-subsystem restarts, SIM changes, config changes or recovery actions were performed. After each reboot, ECM returned within 30 seconds and a lower uptime plus a new boot ID proved that the reboot happened.

## Aborted early preflight (not a device reboot failure)

An earlier harness invocation printed the preboot modem as `connected`, `wwan up=true`, and a default route, then incorrectly concluded `MODEM_NOT_CONNECTED_PREBOOT` and exited 13. It stopped before `PREBOOT_UPTIME` and before issuing reboot; there was no device reset in that attempt. The precondition used a remote `mmcli | grep -q` pipeline and treated the nested SSH exit status as modem state. The printed evidence contradicts the predicate result, so classify this as a harness/preflight false negative (exact shell/SSH pipeline behavior was not isolated), not a modem or boot failure. Subsequent controlled runs captured the modem line first, matched it locally, then rebooted; those are the three recorded reboot samples.

## Reboot 1

- Preboot uptime 3571 s; postboot uptime 37 s; boot ID `fd4958c3-dd00-4adb-aaba-b5c452a76781`.
- Modem connected on LTE, `wwan` up, default route via `rmnet_data0` by the first connected poll (~30 s after ECM).
- `wayne-wlfw` logged `CAL_REPORT OK` and `init sequence done, serving indications`.
- `iw dev wlan0 info` showed address/BSSID `08:98:bc:9f:04:c0`, SSID `ImmortalWrt`, type AP, txpower 38 dBm; hostapd status ENABLED, channel 1.
- An explicit PC NetworkManager rescan returned `not authorized`; no fresh RF-beacon proof. Full detail: `wayne-warm-reboot-1.3.14-20261222.md`.

## Reboot 2

- Preboot uptime 920 s; postboot uptime 37 s; boot ID `16a7b4e8-98fa-406a-8309-97fed80e46fc`.
- Modem connected on LTE and default route via `rmnet_data0` by the first connected poll (~30 s after ECM); `network.interface.wwan` up.
- `/usr/libexec/qmi-proxy --no-exit` was running, rc.d S97 link points to `../init.d/wayne-qmi-proxy`; ModemManager and its wrapper/monitor were present. `mmcli -L` listed modem 0.
- WLAN state: `wlan0` AP/SSID ImmortalWrt/BSSID `08:98:bc:9f:04:c0`; hostapd ENABLED at 2412 MHz/channel 1. `wayne-wlfw` reached CAL_REPORT and `init sequence done, serving indications`; no modem fatal, QMI CAP error-90 or task-starvation lines were found in the captured read window.
- The bridge NetworkManager does not authorize an explicit scan; the cached inventory omitted ImmortalWrt in a subsequent listing. Freshness was not proven. Beacon is therefore **unverified**, not failed.

## Reboot 3

- Preboot uptime 381 s; postboot uptime 37 s; boot ID `c9ec2d15-99c7-4596-b4a3-d0fdb082fa0e`.
- Modem returned `connected` with `wwan up=true` and default route via `rmnet_data0` by the first poll interval (~30 s after ECM); `mmcli -L` listed modem 0.
- `wayne-wlfw` logged `CAL_REPORT OK` and `init sequence done, serving indications`.
- No independent postboot RF scan was obtained; the fresh scan request remains blocked by PC NetworkManager authorization.

## Reboot 4

- Preboot uptime 3798 s; postboot uptime 37 s; boot ID `c5d70b52-ddca-4928-ac56-5fd7041adf29`.
- USB-ECM returned after 30 s; modem connected and default route via `rmnet_data0` (`10.128.131.206`) by poll +45 s after ECM; `wwan up=true`; `mmcli -L` listed modem 0.
- `/usr/libexec/qmi-proxy --no-exit` running; rc.d S97 link intact; ModemManager wrapper/monitor present.
- `iw dev wlan0 info`: addr `08:98:bc:9f:04:c0`, SSID ImmortalWrt, type AP; hostapd ENABLED ch1. `wayne-wlfw` reached CAL_REPORT and init sequence done. No modem fatal, error-90 or task-starvation lines captured.


## Reboot 5

- Preboot uptime 15758 s; postboot uptime 37 s; boot ID `d100f61a-77d2-4cae-bb40-da4f25784e24`.
- USB-ECM returned after 30 s; modem connected and default route via `rmnet_data0` (`10.128.137.171`) by poll +45 s after ECM; `wwan up=true`; `mmcli -L` listed modem 0.
- qmi-proxy (`--no-exit`), ModemManager wrapper/monitor present; rc.d S97 link intact.
- `iw dev wlan0 info`: addr `08:98:bc:9f:04:c0`, SSID ImmortalWrt, type AP; hostapd ENABLED ch1. `wayne-wlfw` reached CAL_REPORT and init sequence done; no fatal/error-90/task-starvation lines captured.

## Result

Five warm reboots returned USB-ECM, ModemManager modem discovery, LTE/wwan/default route within about 30–45 s after ECM. This is 5/5 in this short sample, not proof the previously observed intermittent hang is fixed. WLAN FW initialization and hostapd AP state were observed on the checked boots; external beacon verification after reboot remains open because the bridge PC's fresh scan is denied.
