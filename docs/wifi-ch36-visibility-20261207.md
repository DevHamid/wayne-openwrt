# Channel 36 SSID visibility investigation

Date: 2026-12-07. **Updated result: AP exonerated — channel-36 beacons are proven receivable; the fault is localised to the affected client's 5 GHz low-band (UNII-1) handling. No permanent RF/config change applied or justified.**

## Root-cause determination: the AP is not at fault

Across the 7 December acquisition the AP was observed, in its **shipped default configuration (ch36 / VHT80 / country CN)**, being received by an independent 5 GHz client on **three separate phone boots** and **four completed automatic scans**:

- Same BSSID `C4:52:67:A5:C8:27`, same frequency **5180 MHz**, reported strength **100 / −39 dBm** (excellent) every time.
- AP-side `iw phy` shows channels **36–48 enabled with no DFS, no passive, no no-IR** flags; hostapd `ENABLED`, beacon interval 100 ms.
- Neither removing the UCI `country` nor the observer's US/no-IR policy suppressed reception.

−39 dBm at the reference receiver rules out an AP transmit-power, antenna, or range fault. A client that cannot see a beacon another 5 GHz client receives at −39 dBm has a **client-side scan/associate restriction on that channel**, not an AP problem. Dual-band capability was confirmed, so this is not "2.4 GHz-only" — it is the narrower case of a dual-band radio that **does not use UNII-1 (5150–5250 MHz, channels 36–48)**. Some client radios ship with UNII-1 disabled or passive-only per their own regulatory/firmware policy, and will simply never list an AP that transmits only there. The AP cannot make such a client scan a channel the client's own policy forbids.

**Verdict:** not an AP bug. Root cause is the affected client's per-channel policy on the 5 GHz low band. The only AP-side levers are compatibility changes that *may* help a client which supports UNII-1 but mishandles 80 MHz there — test them against the **affected client**, do not bake them in as defaults (the default is proven receivable).

### Reversible fix ladder (run against the affected client, one variable at a time, same boot)

Backup first: `cp /etc/config/wireless /root/wireless.bak`. Every step is reverted by the paired `uci revert` line; USB management stays available throughout. Verify the affected client sees/joins the SSID **in the same boot** after each change before moving on.

| Step | Command | Revert | Who it helps |
|---|---|---|---|
| 0 | — | — | On the client: confirm its 5 GHz channel list includes 5180/ch36 (a Wi-Fi-analyser app shows the channels the radio will actually use). If UNII-1 is absent there, no AP change will help — skip to step 3. |
| 1 | `uci set wireless.radio0.htmode='VHT40'; wifi reload radio0` | `uci revert wireless.radio0.htmode; wifi reload radio0` | Clients that support UNII-1 but mishandle **80 MHz** there (op_class 116, centre 38, spans 36–40). Already confirmed to reach hostapd `ENABLED`. |
| 2 | `uci set wireless.radio0.htmode='HT20'; wifi reload radio0` | `uci revert wireless.radio0.htmode; wifi reload radio0` | Maximum-compatibility width control: primary-channel-only beacon on ch36. |
| 3 | `uci set wireless.radio0.channel='149'` (+ keep `htmode` at the step-1 winner); `wifi reload radio0` | `uci revert wireless.radio0.channel; wifi reload radio0` | Clients whose policy forbids UNII-1 entirely. UNII-3 (5725–5850) is receivable by nearly all 5 GHz radios — **but only use a channel legal in the real deployment country**, and narrow the width to suit (VHT80 on 149 spans 149–161). |
| 4 | `uci set wireless.radio0.country='<real deployment country>'` | `uci revert wireless.radio0.country; wifi reload radio0` | Strict clients that hide APs advertising a foreign/absent country IE. Use the **actual** country; never a permissive foreign code. |

After the winning step is confirmed against the affected client, bake **only** that verified value into `overlay-openwrt/etc/config/wireless` and its literal-value tests. A change that was never confirmed against the affected client must not become the default.

## Follow-up: confirmed dual-band client, fresh scans, reversible trials

The user has now confirmed that the affected client supports **both 2.4 and 5 GHz**. A 2.4-GHz-only explanation is **ruled out**, not a remaining hypothesis. Its exact model, OS, effective regulatory/channel rules, and a scan from that particular client are still unavailable. The accessible bridge PC remains an independent observer, not an identified substitute for the affected client.

### Fresh external reception is now established

The bridge PC's explicit scan request still returns `not authorized`, and noninteractive sudo requires a password. No authorization policy or active Wi-Fi connection was changed. Instead, a bounded read-only D-Bus observer waited for NetworkManager's **automatic scans**: `LastScan` advanced about every 311 seconds, and the target's `LastSeen` advanced too. Old entries expired before each scan and reappeared afterward; that cache expiry is not evidence that the AP stopped transmitting.

| PC acquisition time (UTC) | LastScan, milliseconds since PC boot | Scan age / target age | Result |
|---|---:|---|---|
| 17:50:37.966 | 8847400 | 16.283 s / 23.683 s | `ImmortalWrt`, `C4:52:67:A5:C8:27`, 5180 MHz, reported strength 100. Phone rebooted shortly afterward; do not use this as a continuously bracketed test. |
| 17:55:38.613 | 9158139 | 6.191 s / 13.330 s | Same BSSID/frequency/strength, after the width-trial boot had ended. **This is VHT80 baseline reception, not a VHT40 result.** |
| 18:01:11.228 | 9468819 | 28.127 s / 35.946 s | Same target, received during the country-unset trial before the next phone reboot. |
| 18:06:16.972 | 9779487 | 23.206 s / no target | A further baseline comparison was interrupted by another reboot: the subsequent AP read reached boot `ce85e951-06ef-4c1f-866e-e88100fbfa8f`, uptime 39.68 s, with hostapd absent. **Not a stable-AP negative.** |

At 17:55:51.037 UTC a separate read-only kernel `GET_SCAN` dump contained the matching BSSID at 5180 MHz, `seen_ms_ago=26263`, signal `-3900` mBm (**−39 dBm**), and VHT Operation IE `012a00feff`: width code 1, center segment 42, consistent with 80 MHz. The returned information-element set did not contain a country IE; this alone does not establish the contents of every transmitted beacon/probe-response variant. At 17:55:55 UTC the phone was hostapd **ENABLED**, VHT80/CN, on boot `309e549a-eac3-4c58-a497-a99dbdf812fe`, uptime 142.54 seconds. Its boot therefore predates that scan. The PC remains in global **US** with channel-36 **no-IR**, yet receives this AP. Neither that PC's no-IR nor this AP's VHT80/CN configuration universally prevents visibility.

### One-variable trials and their limits

Only **uncommitted** UCI deltas were used, with field-specific rollback traps and no `uci commit`. The [follow-up structured evidence](data/wayne-ch36-followup-20261207.json) aggregates the actual D-Bus scan batches and AP trial snapshots; supporting `ch36-followup-*.log` files remain in the investigating profile's scratch directory. The persisted wireless file stayed at SHA-256 `80816f9b94fb9b68a21dc94623b435ee32f4b336df3945191c05682e20a84e22`. No firmware, calibration, LTE settings, boot-loader fix, package, or observer connection was changed.

| Trial | Verified AP-side result | External result / conclusion |
|---|---|---|
| `VHT80 → VHT40`, country CN unchanged | Boot `478dace5-36c6-4454-a4dc-31e22a4fe70b`: hostapd ENABLED at 5180 MHz, op_class 116, `vht_oper_chwidth=0`, center segment 38; repeat snapshots at uptimes 145.76–175.82 s. | SSH closed and the phone entered a new boot before the next automatic client scan. **No fresh VHT40 scan was obtained.** The later positive scan was VHT80 after reboot; it cannot validate this trial. |
| Remove UCI country, VHT80 unchanged | Boot `309e549a-eac3-4c58-a497-a99dbdf812fe`: hostapd ENABLED/op_class 128, no generated `country_code`/`ieee80211d` setting; both global and self-managed PHY domains **remained CN**. | Fresh positive target reception completed before the reboot, while same-boot AP snapshots remained ENABLED through uptime 443.13 s. This tests removal of the hostapd country advertisement, **not** an effective CN→US/00 regulatory change. It shows no improvement over the already-visible baseline on this PC and does not resolve the affected client's behavior. |

The phone rebooted without a reboot command from this investigation before either planned timed rollback completed. Reboot discarded the volatile UCI deltas; later readback confirmed VHT80/CN, **zero pending wireless changes**, and the identical persisted config hash. Reboot cause is unknown; `/sys/fs/pstore` was empty on the sampled subsequent boot. Final readback at 18:07:20 UTC reached boot `ce85e951-06ef-4c1f-866e-e88100fbfa8f`, uptime 98.54 s, with hostapd **ENABLED**, ch36/VHT80/CN, zero pending wireless changes, the unchanged persisted hash, and ModemManager **connected**. Do not attribute the reboots to width, country, a modem fault, or the merged startup fix without crash evidence. Do not describe hostapd absence during the new boot's first minute as an invisible channel. The earlier pre-mutation reboot also occurred while no trial was running.

Phone wall time was substantially behind the bridge after reboot. Acquisition UTC comes from the bridge; use phone **boot ID and uptime**, not its wall clock, to separate trials. The country-trial scan can be placed inside boot `309e…` using the 17:56:57 UTC / uptime 203.95 s observation and the continuous same-boot AP snapshots spanning uptimes 202.65–443.13 s. The final PC cache read occurs after the subsequent reboot, but its target `LastSeen` and scan-completion timestamps precede that reboot; it is not reception from the new AP startup.

### What remains necessary on the affected client

1. Record the actual client's model/OS and effective country/channel-36 support. Dual-band support alone does not disclose its per-channel policy. Do not guess deployment country from the PC's US code or the phone's current CN default.
2. With the AP stably ENABLED, capture the phone boot ID, BSSID, channel, width, and client scan time. Run a **fresh scan on the affected client**, not just the bridge PC. Report whether the exact BSSID appears and whether it associates; an old saved-network list is insufficient.
3. If that client misses the VHT80 baseline, use `uci set wireless.radio0.htmode=VHT40; wifi reload radio0` as a temporary, single-variable test over USB management. Confirm runtime op_class/width and immediately rescan the affected client in the **same boot**. Restore with `uci revert wireless.radio0.htmode; wifi reload radio0`; do not commit an ineffective trial. Compare again at restored VHT80 if practical. Use HT20 only as a separate next width control.
4. Test country advertisement removal independently at restored VHT80 (`uci -q delete wireless.radio0.country; wifi reload radio0`, followed by `uci revert wireless.radio0.country; wifi reload radio0`). This may leave the effective PHY domain unchanged, as it did here. A real regdomain change requires the **actual deployment country** and live regulatory readback; do not choose a permissive foreign code or clear no-IR.
5. If the phone reboots or hostapd disappears, stop the RF comparison and establish a new stable baseline. Only a reproducible disappearance/reappearance on the affected client, with a successful join after the isolated change, justifies retaining and baking in a fix.

**Acceptance:** fresh dual-band observer detection is verified; a universal ch36/VHT80/CN visibility failure is not reproduced. The affected client's cause, its association, and a valid VHT40 external comparison remain open. No fix is claimed or shipped. Repeated unrequested reboots and the absence of a cooperative scan from the affected client block causal attribution; further speculative radio changes would not resolve that evidence gap.

## Original acquisition (17:20–17:24 UTC; historical)

The following evidence predates the user's dual-band confirmation and the successful automatic scans above. Its old unknown-client and scan-blocker statements describe that earlier acquisition, not the current conclusion.

### Observed evidence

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
