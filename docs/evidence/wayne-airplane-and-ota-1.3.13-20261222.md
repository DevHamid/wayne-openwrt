# Wayne 1.3.13 OTA install + airplane-mode behaviour (2026-12-22)

## OTA install of testbuild-25.12.1-apn-1.3.13

- `sysupgrade --test /root/wayne-sysupgrade-1.3.13.bin` → `TEST_RC=0` (image copied to /tmp by sysupgrade).
- `sysupgrade /root/wayne-sysupgrade-1.3.13.bin` staged WAYNEUP1-v1 (`boot=/dev/mmcblk0p58 system=/dev/mmcblk0p61`), verified checksums, backed up boot, rebooted to install.
- Device returned with app `luci-app-wayne-modemmanager-1.3.13-r1`, `repository_commit 4057b7f7ce389255ac1fd477599143fcf8a42cdb`, rootfs 25.12.1.
- Post-flash: `mmcli` state `connected` (LTE), `network.interface.wwan` up=true, default route via `rmnet_data0`; `wayne-wlfw` init sequence done at 150 s; `hostapd.wlan0` ENABLED 2412 MHz. PC NetworkManager inventory listed `ImmortalWrt` on channel 1 (100%), but scan freshness/LastScan was not captured, so this is not independent fresh-beacon proof. The `iw dev wlan0 info` command on this driver does not print a channel line even when AP state is reported, so it is not a reliable beacon check.
- `lib/netifd/proto/modemmanager.sh` in the image contains the `pending-redial-call-cleanup` retry block (2 occurrences).
- Old `/root/wayne-sysupgrade-1.3.13.bin` left on the phone (harmless).

## Airplane mode: Wi-Fi untouched, cellular actually broke

Live toggle on the 1.3.13 image via `ubus call wayne.telemetry set_airplane {"state":true,...}`:

- Wi-Fi reported hostapd ENABLED and the PC NetworkManager inventory listed `ImmortalWrt` on channel 1 while airplane was on; no scan-freshness/LastScan record exists, so treat this as inventory evidence only, not proof of a fresh beacon.
- Bug found: modem/cellular did **not** stay off. Right after the call the modem was `registered` and `wwan` up=false, then it returned to `connected` with `wwan` up=true — netifd re-enables the modem because the `wwan` interface is still up. The telemetry `set_airplane` ON path only ran `mmcli --disable`. The old `dashboard.uc` airplane path already did the right sequence (`ifdown wwan` → modem disable) and its comment records exactly this netifd behaviour.
- Turning airplane off: `data_restored: false` in the reply, but the modem ended `connected`, `wwan` up=true with the same default route, so data did return (netifd reconnected on its own).

Fix queued as app `1.3.14-r1` (feed commit `84d866e`, CI `50994052237`): airplane ON now calls `ubus call network.interface.wwan down` (proto teardown disconnects bearer + disables modem), waits for `up=false`, and only falls back to `mmcli --disable` if the modem is not already disabled, then confirms the state is `disabled`. Restore brings `wwan` up via netifd and only falls back to the direct connect if the interface does not come up in 30 s. Wi-Fi is still never touched — the airplane ON branch still contains no `wireless_set(` call (unit test `airplane_on_never_disables_wifi`).

## Restart-modem and Wi-Fi

The modem-subsystem restart cannot keep Wi-Fi: `wlan_pd` is a child PD of the modem root PD, so `subsystem_restart(modem)` powers WLAN down with it and the WLAN firmware then refuses the WLFW capability request (QMI `INCOMPATIBLE_STATE`, error 90). There is no software flag that keeps Wi-Fi alive across a modem PD restart. That is why app 1.3.13 replaced the button with **Reboot device** and `wayne.telemetry.restart_modem` returns `restart_modem_breaks_wifi`.

## Host storage

Freed `/opt/data` from 93% to 80% by removing stale scratch build downloads (`b24`, `b39`, `branch-and-ntpd`, `wayne-apn-25`, `apn-release24`) before the OTA.
