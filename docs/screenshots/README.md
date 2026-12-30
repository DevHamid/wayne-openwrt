# WebUI showcase — screenshots from the phone

Nine screens captured on the Xiaomi Mi 6X (wayne) from its own LuCI WebUI at
`http://192.168.1.1/` on 30 December 2026.

**What they are:** a real capture of the interface the phone serves after boot,
dark theme, logged in as the default owner (`devhamid`), SIM 2 on TELKOMSEL.
The **System & Hardware** screen identifies the image the phone was running:
ImmortalWrt **25.12.1** (testbuild), kernel `4.19.325-LKGeek-perf-devhamid`,
board `qcom,sdm660-mtp`, app `luci-app-wayne-modemmanager` (repo pin 1.3.28-r1).

**What they are not:** clean-flash, radio, OTA or release acceptance. A screen
that renders a value is a rendering fact; it does not certify the underlying
subsystem beyond the dated evidence linked from the main
[technical reference](../../README.md) and [progress page](../../PROGRESS.md).

The main [README](../../README.md#showcase--the-webui-on-the-phone-30-december-2026)
shows the same nine images as a single grid.

---

## 1. Home — Today's Summary

[![Home — Today's Summary](01-home-summary.png)](01-home-summary.png)

Battery ring at 45 %, thermal 39.8 °C, current draw −541 mA, battery
1,826 / 2,949 mAh, uptime 5 h 1 m. Cards: **Today's Summary**, **Quick Action**,
**Cellular Network**. The top alert records that SIM 2 was requested and the
modem re-registers on that slot.

## 2. Status & Data Usage

[![Status & Data Usage](02-status-data-usage.png)](02-status-data-usage.png)

vnStat totals (`proc_net_dev`) plus live throughput: cellular this month
16.35 MB of a 30 GB cap (quota source unavailable), ↓ 11.7 MB / ↑ 4.7 MB,
Wi-Fi this month 9.0 MB, real-time bars for `rmnet*` and `wlan0`.

## 3. Cellular Modem & Radio

[![Cellular Modem & Radio](03-cellular-modem-radio.png)](03-cellular-modem-radio.png)

Qualcomm SDM 660, operator TELKOMSEL, APN `byu`,
**active SIM slot 2**, interface `rmnet_data0` at 10.130.123.18, gateway
10.130.123.17, modem state **connected**, RSRP −104 dBm, RSRQ −13 dB,
RSSI −72 dBm, SINR 4.4 dB.

## 4. Wi-Fi

[![Wi-Fi](04-wireless.png)](04-wireless.png)

Native LuCI wireless page (`wlan0`, Extended view): SSID **ImmortalWrt**,
WPA2-PSK / CCMP, BSSID 08:98:BC:9F:04:C0. One band at a time — concurrent
dual-band remains unqualified (see the
[dual-band safety assessment](../wayne-dbs-safety-assessment.md)).

## 5. Messages → SMS Manager

[![SMS Manager](05-sms-manager.png)](05-sms-manager.png)

`luci-app-sms-tool-js` under Modem: Received Messages, Send Messages, USSD
Codes, AT Commands, Configuration, Packages; message storage SM / ME. The page
shows the factory-default warning that no root password is set.

## 6. Battery & Power

[![Battery & Power](06-battery-power.png)](06-battery-power.png)

Charge 50 %, estimate 3 h 45 m left, 3.531 V, 41.0 °C, Li-poly, full-charge
capacity 2,949 mAh, charge cycles 9, charge counter 1,866 mAh. Charge policy on
this page: stop charging at 90 %, shutdown at or below 5 % (see
[charge limit and low-battery shutdown](../../README.md#charge-limit-and-automatic-low-battery-shutdown)).

## 7. Storage, RAM & Partitions

[![Storage, RAM & Partitions](07-storage-ram-partitions.png)](07-storage-ram-partitions.png)

Filesystem 3.2 GB / 102.1 GB, mounts `/`, `/mnt/sdcard`, `/mnt/wayne-userdata`;
memory 213.6 MB used of 3.6 GB physical (3.3 GB available), page cache
211.1 MB, zram swap. Recall userdata is mounted media, not extroot, and is
never written by installs (see [flash and install](../../README.md#4-flash-and-install)).

## 8. System & Hardware

[![System & Hardware](08-system-hardware.png)](08-system-hardware.png)

Hostname `devhamid`, model Qualcomm SDM 660 PM660 + PM660L MTP (Wayne), board
`qcom,sdm660-mtp`, kernel `4.19.325-LKGeek-perf-devhamid`, version **25.12.1**,
target `armsr/armv8`, revision `r37978-cd0a06bfd3fd`, uptime 4 h 57 m.

## 9. Thermal Telemetry

[![Thermal Telemetry](09-thermal-telemetry.png)](09-thermal-telemetry.png)

`wayne.telemetry` behind the page: `/sys/class/thermal`, global state
**Normal 49.5 °C**, CPU peak 49.5 °C over the `cpu*` / `cpuss*` zones, battery
sensor 40.5 °C, 8 reported CPU zones with a per-zone table.

---

## Re-capturing

Take the screens at 1600 px wide or larger on the phone, keep the dark theme,
use the same `devhamid` host, and overwrite the PNGs in place with the names
above. Screenshots are showpiece evidence only; the dated technical records in
`docs/evidence/` stay the source of truth for any claim.
