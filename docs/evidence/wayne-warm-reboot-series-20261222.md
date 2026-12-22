# Two warm reboots: LTE returns, AP beacon scan unavailable (2026-12-22)

## Test shape and safety

Two separate single-reboot checks were made with the PC lock held each time and USB serial `deadbeef001155` / product `Wayne M5` verified. Both started only from `connected` LTE with `wwan` up and a default route via `rmnet_data0`. No fastboot/adb commands, raw partition writes, modem-subsystem restarts, SIM changes, config changes or recovery actions were performed. After each reboot, ECM returned within 30 seconds and a new boot ID/low uptime proved the reboot actually happened.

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
- The bridge NetworkManager does not authorize an explicit scan and its inventory omitted ImmortalWrt in the latest subsequent scan listing. Freshness was not proven. Beacon is therefore **unverified**, not failed.

## Result

Two warm reboots returned USB-ECM, ModemManager modem discovery, LTE/wwan/default route within about 30 seconds after ECM. This is encouraging but only 2/2; do not call the intermittent reboot-hang issue fixed. WLAN FW initialization and AP configuration succeeded on both readbacks, but external beacon verification after these boots is still open because the available scan client cannot perform a confirmed fresh scan. STA association/throughput and sustained stability remain untested.
