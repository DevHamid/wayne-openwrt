# Wayne concurrent dual-band Wi-Fi: read-only safety assessment

Date: 2026-12-03. Verdict: **not-feasible on the currently qualified stack; SKIP forced DBS enablement.** This is not a finding that all SDM660 hardware is incapable of DBS.

Base documentation commit: `9d3b89936f669273554a9b8bce1b1ff4c0dec8c5`. This assessment was prepared on a separate documentation branch so unrelated router-configuration work remains untouched. The only deliverables are this report and the companion [device evidence](data/wayne-dbs-readonly-20261203.json).

## Decision and confidence

The live driver reports **DBS disabled or unsupported**, rather than an available 1x1 or 2x2 DBS configuration. That is stronger evidence than the generic two-channel interface-combination advertisement, but it does **not** identify which firmware/policy gate is false. There is no verified, safe configuration-only recipe for two simultaneous 2.4/5 GHz APs on this unit.

- High confidence: the present stack does not expose usable DBS through its capability query; the working single-band AP was preserved.
- Moderate confidence: the limiting boundary is target firmware/hardware-mode capability or its runtime dual-MAC policy, not merely a missing band in LuCI.
- Not established: that the WLAN binary physically lacks DBS code, that a specific NV setting disables it, or that the exact earlier hostapd failure was caused by DBS rather than interface initialization. Do not promote any of these to a proven root cause.

## Live evidence

Read-only access reached the intended phone through the PC's USB-network route. The running kernel is `4.19.325-LKGeek-devhamid-remastered`, built December 3 at 04:15:14 UTC. Driver version is `5.2.05.23C`; the exported WLAN firmware version is `1.0.1.0.538.1`, hardware version `40050000`.

1. `iw phy phy0 info` exposes both bands, 1-stream VHT capability, and an AP combination with up to three interfaces and two channels. These are advertisements, not a successful dual-AP test or a raw firmware-service bitmap. A single spatial stream also does not, by itself, prove that DBS is impossible.
2. A successful **read-only** QCA `GET_FEATURES` vendor query, OUI `0x001374`, subcommand `55`, returned:

   ```text
   06000700db080000080009000000000008000a000200000008000b0002000000
   ```

   Decoding the netlink attributes gives attribute 9 (`QCA_WLAN_VENDOR_ATTR_CONCURRENCY_CAPA`) = **0**, defined as `DRV_DBS_CAPABILITY_DISABLED` (unsupported or disabled), with attributes 10 and 11 each reporting two concurrent channels per band. The generic channel counts therefore coexist with **zero usable DBS capability** [1, 2].
3. `/sys/module/wlan/parameters` contains `con_mode=0`, `con_mode_ftm=0`, `country_code=(null)`, `enable_11d=-1`, `enable_dfs_chan_scan=-1`, empty `fwpath`, `prealloc_disabled=1`, and `timer_multiplier=1`. None is a DBS enable/disable parameter. There is no separate `/sys/module/qcacld*` directory; the loaded module is named `wlan`.
4. `/sys/kernel/debug` does not exist in this running environment. No debugfs was mounted. `/sys/kernel/wifi/set_fw_mode_cfg` exists but is **write-only** and was left untouched. It is a firmware-mode command path, not a read-only capability register [3].
5. The inspected firmware directories contain `wlanmdsp.mbn` and authentic `bdwlan.*` files, including the `wlan/qca_cld` staging aliases. No `qwlan*`/`wcnss*` alternative was found in those inspected directories. Staged `wlanmdsp.mbn` and base `bdwlan.bin` hashes equal the corresponding files in the already-mounted stock modem image. This proves matching file bytes, not firmware DBS support or acceptance of every calibration transaction.
6. Existing dmesg contains ICNSS FW_READY and a working WLAN registration. WLFW reports board ID `0xff`, chip ID `0x140`, and chip family `0x4002`. Its earlier final BDF segment had a malformed-message response treated as non-fatal by the existing helper; FW_READY followed. That response is not newly introduced here and does not establish a DBS-specific fault.
7. No raw WMI service-ready bitmap, raw hardware-mode list, or effective `dual_mac_cfg.cur_fw_mode_config` was exposed by these observations. **WMI DBS service 70 was not independently measured as present or absent.** The successful combined capability query is not an individual-bit measurement.
8. The previous second-hostapd failure (`nl80211 driver initialization failed`, then AP-DISABLED) and duplicate-radio collapse are supplied prior-test evidence. The retained logs available during this inspection did not expose its precise failing nl80211 operation/errno. No AP reconfiguration or new dual-AP reproduction was attempted.

The first ucode capability attempt used the unsupported `ifindex` property and returned an input error. A successful GET_INTERFACE control established that this installed binding uses `dev`; the corrected GET_FEATURES call succeeded without a driver error. The failed API-construction attempt is not evidence that the vendor command is unsupported.

## What the sources actually establish

Reviewed qcacld-3.0 source is pinned to `46db4f3909db252a87c1f87f6eb62a5c27c626c7` in the owner's kernel repository. It requires all of the following for usable DBS: enabled runtime/INI policy, the firmware's DBS WMI service, and a DBS entry in the firmware-provided hardware-mode list [1]. Its runtime policy check also inspects the current firmware-mode configuration. Thus the observed zero can arise at more than one gate.

The same tree defaults `gDualMacFeatureDisable` to **6**, which permits DBS connections while limiting upper-layer simultaneous scanning. Value 6 must not be mistaken for a blanket disable. The embedded INI has no override of that key, and runtime dmesg shows the embedded-INI loading path. An arbitrary external INI file is not a verified configuration mechanism for this build [4, 5]. The effective running policy was not independently dumped.

The qcacld-3.0 AP interface table statically advertises two channels. qcacld-2.0 likewise has a two-channel AP+AP table and a DBS WMI service definition. Those shared host-driver declarations do not prove target silicon, board RF routing, firmware, or this AP+AP scenario is supported [2, 6]. Multi-channel concurrency can also mean time-sharing; it must not be equated with two simultaneously active RF chains.

Qualcomm's Snapdragon 660 article describes platform-level DBS availability [7]. Its separate Dragonwing feature matrix lists both bands but no DBS capability for WCN3988 [8]. Neither establishes the exact RF part and board implementation of this phone. In particular, this matrix is not a Wayne-specific hardware diagnosis, and `wlanmdsp.mbn`/ICNSS naming is not proof of a particular WCN39xx SKU.

### Classification of the requested hypotheses

| Hypothesis | Assessment |
| --- | --- |
| (a) WLAN firmware lacks DBS | Plausible firmware/hardware-mode explanation; **not proven as absence of DBS code**. The stock-matching image currently exports no usable DBS through the combined driver query. |
| (b) Module/NV parameter disables DBS | No exposed module DBS disable was found. Reviewed INI defaults allow DBS connections. Runtime firmware-mode policy and uninspected device-specific NV remain unmeasured; no NV/calibration changes are justified. |
| (c) ICNSS firmware | ICNSS is the platform/QMI/power/recovery integration layer in this stack, not an independent DBS radio that can be enabled. FW_READY and a functioning AP show basic platform bring-up succeeds. They do not certify all DBS capability negotiation. |
| (d) Hostapd/driver knob | Hostapd cannot create an unadvertised RF capability. A source-level INI setting and a write-only dual-MAC control exist, but no safe Wayne-specific enablement path was validated. Returning a byte count from a sysfs write would not establish successful DBS. |

There is an additional provenance limit: `/etc/wayne-build.json` describes a December 2 kernel banner, while the running kernel reports December 3. The exact source inputs of the loaded `wlan.ko` were not cryptographically reconstructed. Source defaults are therefore supporting evidence, not a certified dump of every running policy value.

### Community search

Bounded searches covered 4IceG repositories, OpenStick/modem-stick projects, SDM660 DBS/hostapd examples, and both qcacld generations. 4IceG's modem-band package controls **cellular LTE/5G bands**, not 2.4/5 GHz WLAN DBS; its guest-Wi-Fi package manages logical APs and network isolation [9]. OpenStick's documented target is MSM8916, a different platform [10]. No matching, demonstrated Wayne dual-band AP enablement recipe was found. This is a bounded search result, not proof no such work exists anywhere.

## Critical safety verdict: SKIP

Do not write the dual-MAC sysfs control, spoof the WMI DBS service/hardware-mode list, use unit-test capability overrides, unload/rebind the working driver, replace radio firmware, cycle guessed BDF variants, modify EFS/persist/NV/calibration, raise TX power, disable thermal protection, or flash/reboot to pursue this feature in this task. None was done.

There is **no evidence that ordinary, supported DBS operation inherently damages this phone**. Conversely, no RF/thermal qualification exists for a forced mode on this board. An unsupported command or mismatched WLAN image can crash WLAN or the shared modem subsystem and interrupt LTE/AP service. Incorrect RF calibration or power-limit changes introduce RF compliance and potentially hardware risks; protected-storage or boot-image corruption can require recovery or make the device unbootable. A simple rejected runtime capability request is not the same thing as a permanent brick. These risk categories must not be conflated.

The existing UCI country is `CN`; this inspection did not establish the actual deployment country. No country or regulatory setting was changed. The reported AP TX-power value also differs from the per-channel PHY limit, so it is not a validated conducted-power measurement or permission to increase power.

Reconsideration requires board-specific DBS/RF support documentation, matched loaded-driver/firmware provenance, the genuine WMI service and hardware-mode evidence, and the original second-interface/START_AP failure errno. Gathering them must be a separately authorized, recoverable diagnostic exercise, not a speculative enablement patch. No such patch is offered here.

## Single-band default recommendation

Recommend **2.4 GHz, HT20** as the pocket-modem product default, with a locally legal, least-congested channel among 1/6/11 and the real deployment country. Its coverage/obstruction tolerance and legacy compatibility are useful for phone/laptop tethering. Its costs are lower throughput and more interference from nearby Wi-Fi and other 2.4 GHz devices [11]. This is a product choice, not a claim that 2.4 GHz always consumes less battery.

Retain **5 GHz channel 36/VHT80** as an optional, mutually exclusive high-throughput profile for nearby clients or congested 2.4 GHz environments. Prefer narrower 5 GHz width if local interference makes 80 MHz unreliable. The live 1-stream PHY advertises up to 433 Mbps VHT link rate; this is not a measured TCP or cellular rate. Congestion can make 5 GHz the better tether even when 2.4 GHz offers more nominal range [11].

**Do not switch the current AP as part of this assessment.** Final readback confirmed the same boot, SSID `ImmortalWrt`, hostapd ENABLED, 5180 MHz/channel 36. The wireless UCI file, WLAN init-script hashes, and loaded module-file hash matched the inspection baseline. There was no restart or reboot test; continued current-boot operation is not a boot-persistence certification.

## References

1. Owner's qcacld-3.0 policy gates, pinned revision, especially lines 910-1065 and 1175-1194: https://github.com/DevHamid/LKGeek_sdm660/blob/46db4f3909db252a87c1f87f6eb62a5c27c626c7/drivers/staging/qcacld-3.0/components/cmn_services/policy_mgr/src/wlan_policy_mgr_get_set_utils.c
2. Owner's cfg80211 AP combinations and GET_FEATURES reply, lines 638-664 and 3566-3704: https://github.com/DevHamid/LKGeek_sdm660/blob/46db4f3909db252a87c1f87f6eb62a5c27c626c7/drivers/staging/qcacld-3.0/core/hdd/src/wlan_hdd_cfg80211.c . Attribute 9 and DBS enum: https://github.com/DevHamid/LKGeek_sdm660/blob/46db4f3909db252a87c1f87f6eb62a5c27c626c7/drivers/staging/qca-wifi-host-cmn/os_if/linux/qca_vendor.h
3. Write-only firmware-mode control implementation: https://github.com/DevHamid/LKGeek_sdm660/blob/46db4f3909db252a87c1f87f6eb62a5c27c626c7/drivers/staging/qcacld-3.0/core/hdd/src/wlan_hdd_sysfs_set_fw_mode_cfg.c
4. INI dual-MAC values/default, lines 356-385: https://github.com/DevHamid/LKGeek_sdm660/blob/46db4f3909db252a87c1f87f6eb62a5c27c626c7/drivers/staging/qcacld-3.0/components/cmn_services/policy_mgr/inc/wlan_policy_mgr_cfg.h
5. Embedded INI: https://github.com/DevHamid/LKGeek_sdm660/blob/46db4f3909db252a87c1f87f6eb62a5c27c626c7/drivers/staging/qcacld-3.0/core/hdd/src/wlan_cfg_ini.h
6. Qualcomm/Linux Foundation qcacld-2.0 source hosted by Google: https://android.googlesource.com/kernel/msm/+/android-7.1.0_r0.2/drivers/staging/qcacld-2.0/CORE/HDD/src/wlan_hdd_cfg80211.c and https://android.googlesource.com/kernel/msm/+/android-7.1.0_r0.2/drivers/staging/qcacld-2.0/CORE/SERVICES/COMMON/wmi_services.h
7. Qualcomm, Snapdragon 660 Wi-Fi and DBS: https://www.qualcomm.com/news/onq/2017/05/high-performance-2x2-wi-fi-available-snapdragon-660
8. Qualcomm, Wi-Fi chipset/software feature matrix and DBS architecture: https://dragonwingdocs.qualcomm.com/Technologies/Wi-Fi/wi-fi-overview
9. Project-maintained 4IceG documentation: https://github.com/4IceG/luci-app-modemband and https://github.com/4IceG/luci-app-guest-wifi-js
10. OpenStick project scope: https://github.com/OpenStick/OpenStick
11. Intel, band/range/interference trade-offs: https://www.intel.com/content/www/us/en/products/docs/wireless/2-4-vs-5ghz.html and narrow-channel guidance: https://www.intel.com/content/www/us/en/support/articles/000058989/wireless.html

The read-only query used the installed ucode nl80211 binding, whose API uses `dev` and returns binary `vendor_data`: https://github.com/ucode-lang/ucode/blob/master/lib/nl80211.c . No diagnostic program or package was installed on the phone.
