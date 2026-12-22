# Guest AP second beacon — final verdict: firmware gate, no config fix

Date: 2026-12-17. Device live on `4.19.325-LKGeek-devhamid-remastered`
(kernel boot Dec 15 2026), qcacld `5.2.05.23C`, WCN3990 fw `1.0.1.0.538.1`
(reported in `docs/evidence/wayne-guest-ap-dbs-disproven-wmi158-probe-20261217.md`).

## Question
Can the guest AP broadcast a real 2nd beacon on this build? Which route exists:
DBS (different band), dual-beacon WMI 158 (same channel, single MAC), or none?

## Evidence chain

### 1. Interface combination is NOT the blocker (live)
`iw phy phy0 info` on the running device advertises:

```
* #{ AP } <= 3, total <= 3, #channels <= 2
* #{ managed } <= 2, #{ AP } <= 2, total <= 4, STA/AP BI must match
```

So cfg80211 allows two AP vifs. This contradicts the earlier
`wayne-guest-ap-single-vap-limit-20261216.md` claim (that doc's live snapshot was stale).
The single-vap-limit doc is superseded.

### 2. The second vif is created and bridged, then beacon start fails (live)
Reproduced on device (guest `ImmortalWrt-Guest` enabled on `radio0`, 5GHz ch36,
same channel as primary `ImmortalWrt`):

```
netifd: wifi-scripts: Preparing interface: phy0-ap1 with MAC: 8e:74:b2:45:f7:d2
kernel:  br-guest: port 1(phy0-ap1) entered blocking/forwarding state
hostapd: Failed to set beacon parameters
hostapd: nl80211: Failed to remove interface phy0-ap1 from bridge br-guest: No such device
hostapd: Interface initialization failed
```

Primary AP `wlan0` survives (returns to ENABLED on 5180 MHz via CSA). The failure
is at the SAP **beacon start** (`start_ap`), not at vif creation.

### 3. Source gate (lkgeek qcacld-3.0, `Sukisu` branch)
`wlan_hdd_cfg80211_start_ap()` (`core/hdd/src/wlan_hdd_hostapd.c` ~6258) calls
`policy_mgr_allow_concurrency()` → `policy_mgr_is_concurrency_allowed()` →
`policy_mgr_allow_sap_go_concurrency()` (`wlan_policy_mgr_get_set_utils.c` ~3741).

For a 2nd SAP the gate admits it only if one of:
1. `policy_mgr_dual_beacon_on_single_mac_mcc_capable()` → WMI service 159 — off, or
2. `policy_mgr_dual_beacon_on_single_mac_scc_capable()` (WMI service 158) **and**
   same channel — the only same-rad same-channel route; or
3. `policy_mgr_is_hw_dbs_capable()` and the two SAPs are on **different bands**.

Both guest and primary SAPs sit on `radio0` (the single WCN3990 radio) at 5GHz
ch36. So on a non-DBS or same-band path the 2nd beacon is rejected.

### 4. DBS route disproven live (prior probe)
Putting the guest on a **different band** (2.4GHz) while the primary stayed on
5GHz fails with the identical `Failed to set beacon parameters`. Because the gate
returns `false` whenever `!dbs` regardless of band, this proves
`policy_mgr_is_hw_dbs_capable() == false`. Corroborated by the read-only vendor
query (`GET_FEATURES`, concurrency capa = 0 = DRV_DBS_CAPABILITY_DISABLED) and by
WCN3990 being a single-MAC, non-DBS part (DBS requires two MAC/PHY pipes; WCN3990
has one). `gDualMacFeatureDisable` INI = 6 means DBS is *allowed by INI* — the
fail is at firmware/hw-mode/service level, not an INI toggle.

### 5. Dual-beacon WMI 158 same-channel route: proven off (live)
The gate's same-channel path returns `true` **only** when service 158
(scc_capable) is enabled. My live same-channel test (both APs on ch36) hit the
"reject" branch — otherwise the guest would have beaconed. Therefore the running
WCN3990 firmware does **not** advertise WMI service 158
(`WMI_SERVICE_DUAL_BEACON_ON_SINGLE_MAC_SCC_SUPPORT`). There is no config/INI/uci
knob that sets a firmware WMI service bit; it is a firmware capability.

## Verdict
WCN3990 firmware in this image exposes neither DBS (single-MAC hardware) nor
dual-beacon-on-single-MAC (service 158). The policy manager therefore refuses a
2nd SAP beacon. **The guest AP cannot broadcast on this driver/firmware build via
any rootfs/config fix.** The gate is a firmware capability limit, not OpenWrt
configuration.

## What would enable it (in order of preference)
- A qcacld/WCN3990 firmware build whose WMI service bitmap sets service 158
  (`DUAL_BEACON_ON_SINGLE_MAC_SCC_SUPPORT`) or a DBS-capable firmware/hardware
  mode. This is a driver/firmware change (kernel build + FW), not a config fix.
- A different WLAN firmware/driver generation with real multi-MAC DBS (e.g. the
  4IceG tree the user referenced, or a WCN3990 variant that advertises 158) —
  requires swap + on-device validation.

## Not the fix
- Tuning `iw phy` caps (already advertise 3 APs).
- `gbDualMacFeatureDisable` INI (already 6 = DBS allowed; still fails at hw/fw).
- The BSSID pin (`guest-mac.sh`) — correct and kept (removes the whole-phy
  failure), but does not enable the 2nd beacon by itself.

## Delivery note
The DBS-disproven evidence landed in
`docs/evidence/wayne-guest-ap-dbs-disproven-wmi158-probe-20261217.md`; this doc
adds the same-channel service-158 verdict from the live reproduction. A CI probe
kernel branch (`debug/wayne-dual-ap-probe-20261217`, `a5d91b351`) exists to read
the exact firmware WMI service bit from kernel logs if the device is reachable
again; it is not required to establish the verdict above.

## Device state
The guest AP was left disabled (`wireless.guest_radio0.disabled='1'`); primary AP
healthy. During live probing the phone's USB-ECM mgmt link went NO-CARRIER
(SSH/adb unreachable; USB gadget still enumerates). This is a device-access
blocker for further on-device steps, not a partition/recovery action.
