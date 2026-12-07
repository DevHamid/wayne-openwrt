# Channel 36 SSID visibility investigation

Date: 2026-12-07. **Result: inconclusive; no configuration change applied.**

The user reports that another device cannot see the Wayne AP. That is not yet a reproduced RF failure, and the other device's model, 5 GHz capability, and regulatory domain are unknown. Do not label it a 2.4-GHz-only client without identifying it. A separate, accessible PC has a confirmed 5 GHz adapter, but its cached scan is not a fresh visibility test.

## Observed evidence

The companion [structured evidence](data/wayne-ch36-visibility-20261207.json) retains the relevant values without wireless credentials or nearby SSIDs. Local acquisition logs are `wayne-ch36-20261207T172008Z.log`, `wayne-ch36-observer-20261207T172143Z.log`, `wayne-ch36-netlink-20261207T172300Z.log`, and `wayne-ch36-final-20261207T172352Z.log` in the investigating profile's scratch directory; they are temporary supporting logs, not repository assets.

### Phone: AP configured and enabled on the initial boot

Read-only SSH through the PC reached the phone on the **first attempt**, after verifying that the PC route to the phone used a USB network interface and its sysfs parent was USB. The lossy relay did not block this capture.

- Running kernel: `4.19.325-LKGeek-devhamid-remastered`; initial uptime: `156.39` seconds.
- Build manifest reports repository commit `4969544590b49f2996c19cb4e4a4d00e95e2a47c` and source run `47671462352`. This is manifest provenance, not a new cryptographic reconstruction of all loaded components.
- `ubus call hostapd.wlan0 get_status`: `ENABLED`, SSID `ImmortalWrt`, `freq=5180`, `channel=36`, `op_class=128`, beacon interval `100`; DFS CAC inactive.
- UCI: `band=5g`, `channel=36`, `htmode=VHT80`, `country=CN`.
- `iw reg get`: both global and self-managed PHY domains are `CN`; 5170–5250 MHz allows 80 MHz.
- Complete PHY output: channels 36/40/44/48 enabled at a per-channel maximum of 23 dBm, **without** radar, passive/no-IR, or disabled flags. DFS flags begin at channel 52, outside this 80 MHz block.
- TX-power telemetry is inconsistent: the first `iw dev` reports 34 dBm, `iwinfo` reports 0 dBm, and a later `iw dev` reports 0 dBm. These values do not establish actual conducted power or justify raising it. `iwinfo` also reports `NOHT` despite UCI VHT80 and hostapd op_class 128; treat this userspace/driver telemetry discrepancy as unresolved.
- The hostapd ubus reply does **not** include a country field. Country above comes from UCI and the kernel's regulatory query, not from an invented hostapd value.

This rules out an **AP-side channel-36 DFS/CAC/no-IR restriction in that snapshot**. Hostapd ENABLED alone does not prove that a client received a beacon.

### Independent PC: capable observer, but no authorized fresh scan

The bridge PC's Qualcomm Atheros AR9462 (`ath9k`) advertises both 2.4 and 5 GHz in NetworkManager and is already associated to another AP at 5785 MHz/channel 157. It is not a 2.4-GHz-only observer.

The PC has no `iw` installed. A read-only standard-library generic-netlink query obtained the kernel's `GET_REG` and `GET_WIPHY` data without installing packages or changing regulatory settings:

- Global country: `US`.
- Channels 36/40/44/48: enabled, no radar, **no-IR set**.
- Channels 149 and 157 likewise have no-IR set; the PC remains associated at channel 157.
- The global 5150–5250 MHz rule permits 80 MHz. A country-code difference alone therefore does not establish that channel 36 is unavailable to this observer.

**No-IR is a transmission restriction, not a receiver mute.** Linux defines it as disallowing initiation of radiation, including probe requests and AP beaconing (`NL80211_FREQUENCY_ATTR_NO_IR` in `include/uapi/linux/nl80211.h`). A client can still passively receive beacons. The flag is a reason to check passive-scan behavior, not proof of this fault or permission to clear regulatory restrictions.

A directed NetworkManager scan request failed with `not authorized`; a noninteractive privileged retry reported `sudo: a password is required`. No password was requested, no policy was changed, and no client connection was disturbed. An initially requested unsupported `LAST-SEEN` nmcli column was replaced by a read-only D-Bus query for the actual scan timestamp.

At `17:23:00.495737 UTC`, NetworkManager's last scan was **223.089 seconds old**, predating the initial phone AP snapshot. Its cache contained no `ImmortalWrt` entry. That is **not** a fresh negative scan, and it cannot demonstrate that the enabled AP was invisible.

### Boot changed during the investigation

A final phone read at approximately `17:23:52 UTC` reached a **different boot**:

- Initial boot ID: `dca5f4b8-92ea-49dd-bb24-6a01727eee16`.
- Later boot ID: `9b40ec22-b2e5-4c59-a6e0-67850e08aa56`; uptime `75.70` seconds.
- `ubus call hostapd.wlan0 get_status` then returned `Command failed: Not found`; no hostapd runtime configuration was present at the inspected paths.

This investigation issued no reboot, Wi-Fi reload, service restart, modem command, or UCI write. The reboot cause was not determined. The absent hostapd object is a **different startup state**, not proof that channel 36 caused a failure. Do not combine observations across these boots into one RF test or claim the initial AP remained enabled at closeout.

## Ranked hypotheses and remaining gates

| Hypothesis | What this investigation establishes | Remaining test |
|---|---|---|
| Reported client is 2.4-GHz-only | Still unknown. Only the independent PC is confirmed dual-band. | Identify the actual client's model/radio before changing the AP. |
| Regulatory mismatch | Phone is CN; observer global country is US. Both expose channel 36; mismatch alone does not prove rejection. | Establish the real deployment country and the actual client's effective per-PHY channel rules. Do not guess country from carrier, language, or SSID. |
| DFS/passive/no-IR | No such AP-side restriction on channels 36–48 in the initial boot. Observer has no-IR but can passively receive. | Fresh authorized scan during the same stable AP boot; capture target BSSID/frequency and timestamp. |
| VHT80 compatibility | Configured VHT80; op_class 128 is consistent with 80 MHz. No width comparison was made. | Only after confirming a 5 GHz client and reproducing absence, test VHT40 as a single-variable diagnostic and restore it if ineffective. Legacy-width capability alone is not proof a client cannot receive primary-channel beacons. |
| TX power / operating class | Power queries disagree; no actual low-power condition established. Class 128 is consistent with the configuration. | Confirm over-the-air reception first; do not increase power based on these getters. |

## Safe continuation and acceptance

1. Obtain the actual client model and establish its 5 GHz capability. If it is 2.4-GHz-only, channel 36 cannot serve it; offer a mutually exclusive, locally legal 2.4 GHz/HT20 profile rather than claim a 5 GHz RF fix.
2. Coordinate with the other ongoing Wi-Fi work and wait for a stable boot with `hostapd.wlan0` present. Capture boot ID and AP BSSID with each client scan.
3. Have an authorized local operator initiate the PC scan, or supply a confirmed capable client with an accessible fresh scan result. Preserve the client's effective country/channel flags and scan timestamp.
4. Only if a config cause is supported, back up `/etc/config/wireless`, ensure USB management remains available, and change **one** UCI value at a time. Use the real deployment country; a legal upper-band channel is a test only if both sides support it. Channel 165 requires a suitable narrow width, not a blind carry-over of VHT80.
5. Require a fresh matching-BSSID/SSID result from a 5 GHz client after the change, plus AP readback on the same boot. Roll back an ineffective trial. Bake a verified default fix into the ROM overlay and its literal-value tests; do not ship a speculative default change.

**Acceptance remains open:** root cause and the reported client's band limitation were not identified; no capable-client fresh visibility result was obtained; no RF/config fix was applied. This report satisfies the findings/documentation part only. LTE, firmware, calibration, AP settings, and the observer's active connection were left unchanged by this investigation.
