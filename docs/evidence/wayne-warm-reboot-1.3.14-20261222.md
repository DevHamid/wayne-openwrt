# Single warm reboot: modem returns, AP beacon unverified (2026-12-22)

## Preflight and guard

- Used the PC route `devhamid@100.86.22.114` → USB-ECM `192.168.1.1` under the PC's `~/.wayne-device.lock`.
- PC USB device serial `deadbeef001155`, USB product `Wayne M5`; route selected `enxdefd4afd85b6`. No adb/fastboot commands were used.
- Preboot image: ImmortalWrt 25.12.1, app `luci-app-wayne-modemmanager-1.3.14-r1`, source run `50905103533`. Modem was connected on LTE, `wwan` up, and default route via `rmnet_data0`.
- This was one ordinary warm reboot only. No sysupgrade, partition, config, vendor, userdata, calibration, or recovery writes were made. No second reboot or recovery action was issued.

## Reboot and modem result

- Preboot uptime: 3571 seconds.
- After issuing `reboot`, USB-ECM/SSH returned in 30 seconds; new uptime was 37 seconds. This proves the reboot occurred and the management path returned within the safety window.
- Postboot boot ID: `fd4958c3-dd00-4adb-aaba-b5c452a76781`.
- App remained `1.3.14-r1` on ImmortalWrt 25.12.1. Modem was connected on LTE and the default route via `rmnet_data0` was present by the first connected polling interval after ECM returned (about 30 seconds). `network.interface.wwan` was up. `wayne-wlfw` logged successful CAL_REPORT and `init sequence done, serving indications` in the new boot.
- The control script had a quoting error in its final combined postboot collection, so the standalone follow-up readback was used for modem, interface, route and WLAN checks. This harness error is not a phone fault.

## Wi-Fi result and observation limit

- Postboot `iw dev wlan0 info` showed interface address/BSSID `08:98:bc:9f:04:c0`, SSID `ImmortalWrt`, type AP, txpower 38 dBm. Hostapd log contained `wlan0: AP-ENABLED`.
- These are AP configuration/driver-state observations, **not independent proof of beacon transmission**.
- The bridge PC's explicit NetworkManager rescan returned `org.freedesktop.NetworkManager.wifi.scan request failed: not authorized`. Its subsequent listed SSIDs did not contain ImmortalWrt, but that list is not proven fresh. Passwordless sudo was unavailable, so the bridge could not authorize a fresh scan. Do not classify this as an AP failure or a pass.
- Current disposition: modem detection, LTE route and ECM return passed for this single warm reboot. Postboot AP beacon verification is open until a fresh authorized scan from a nearby client is available. No STA association or throughput test was performed.
