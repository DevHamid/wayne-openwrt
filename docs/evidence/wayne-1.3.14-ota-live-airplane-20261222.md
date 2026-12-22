# 1.3.14 OTA and airplane-mode live check (2026-12-22)

## Deployment

- Verified PC device lock was held; USB device serial `deadbeef001155` found at `/sys/bus/usb/devices/4-1.2.1`. PC route to `192.168.1.1` used USB interface `enx86012662b06f`, source `192.168.1.152`.
- Fetched published `testbuild-25.12.1-an-1.3.14` `wayne-sysupgrade.bin` on agent host; SHA-256 `9afc240d015f3071911882e575a4f50b4dd73913a7632267a2031b2df087b709`, size 227,550,885 bytes. Served locally with HTTP Range and downloaded on the PC; PC hash and size matched exactly.
- Copied to phone over the PC USB SSH path. Phone hash matched; `sysupgrade --test` returned `TEST_RC=0`.
- Issued `sysupgrade /root/wayne-sysupgrade-1.3.14.bin`; device re-enumerated and returned with package `luci-app-wayne-modemmanager-1.3.14-r1` installed, uptime ~2 minutes.

## OTA image and boot verification

`/etc/wayne-build.json` after OTA reports `source_run=50905103533`, kernel hash `8734964370fb184c5c62b65789adf9f95f878712a2d920c73e2281580bc2aadc`, `qrtr_registry=absent`, and `repository_commit=290755507e857e6a11deac739855db8e3bf8c0d5` (the ROM assembly commit). The OTA container's boot member is 15,421,440 bytes with SHA-256 `2e80fc4a6618fcecacef04059609da00e8e73cbdb4d1ce9a323e0d7caa0c8d42`; a read-only PC→phone hash of the first 15,421,440 bytes of `/dev/mmcblk0p58` matched exactly. Therefore this OTA did install its boot member as well as the new rootfs; the earlier concern that boot stayed old was disproven. The metadata says this boot's kernel provenance is source run 50905103533 and `qrtr_registry=absent`—that is a property of the selected kernel, not an OTA mismatch. Despite that marker, current ICNSS reaches FW-ready; this is not proof of beacons, and postboot beacon freshness remains unverified.

## Airplane ON/OFF test

With the PC device lock held, executed the authenticated telemetry RPCs (no manual `mmcli`, service restart or raw partition writes):

- Baseline: modem `connected`, `wwan up=true`, default route via `rmnet_data0`; hostapd `ENABLED`, SSID `ImmortalWrt`, channel 1.
- Airplane ON returned `ok=true`. At +15 s and +30 s: modem `disabled`, packet service `detached`, `wwan up=false`; hostapd remained `ENABLED` with configured SSID `ImmortalWrt` / channel 1. PC NetworkManager inventory listed the exact BSSID during two `--rescan yes` calls and once after OFF, but freshness was not proven. A later explicit `nmcli device wifi rescan` returned `not authorized`, and no LastScan timestamp was available. Treat those entries as inventory sightings, not proof of a fresh RF beacon. Cellular-off/netifd behavior passed; AP beacon across this cycle remains unverified.
- Airplane OFF returned `ok=true`, `data_restored=true`. At +30 s modem was `connected`, `wwan up=true`, default route restored via `rmnet_data0`; hostapd remained `ENABLED`, SSID `ImmortalWrt`, channel 1. NetworkManager inventory listed `08:98:BC:9F:04:C0:ImmortalWrt:100:1` after OFF, but because a later explicit scan request was denied and no freshness timestamp was available, this is not independent beacon proof. The first scan omission and later inventory sightings do not settle RF state; a fresh authorized scan is still needed.

## Wi-Fi log state

Current kernel log shows `icnss_qmi: QMI Server Connected: state: 0x980`, then `icnss: WLAN FW is ready: 0xd87`; `wayne-wlfw` completed INIT/CAL_REPORT and is serving indications. This is distinct from the earlier modem-subsystem-restart failure where CAP returned QMI error 90. Wi-Fi firmware readiness is observed; beacons are not established by that alone.
