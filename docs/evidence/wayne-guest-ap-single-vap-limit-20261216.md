# Guest AP root cause: NOT a "max 1 AP" interface cap — SCC dual-beacon / WMI service gate

Date: 2026-12-16 · verified live on 25.12.1-beta18 (`fix/ipa-ssr-panic`, `c60c27e1`); source: qcacld-3.0 in `DevHamid/LKGeek_sdm660`.

## Correction to the earlier premise

The previous evidence claimed `iw phy phy0 info` caps APs at 1 (`#{ AP } <= 1`).
**That is not what the live device reports.** On the running beta18 image:

```
# iw phy phy0 info  (valid interface combinations, live)
  * #{ managed } <= 3, total <= 3, #channels <= 2
  * #{ AP } <= 3, total <= 3, #channels <= 2
  * #{ managed } <= 2, #{ AP } <= 2, total <= 4, #channels <= 2, STA/AP BI must match
  * #{ managed } <= 2, #{ P2P-GO } <= 1, #{ AP } <= 1, total <= 4, ...
  ...
```

The driver **does** advertise up to 3 AP vifs (and a STA+2×AP combo). The
"caps concurrent APs at 1" premise does not match this build.

## What actually fails (live)

The second AP's **vif is created and bridged** — the interface-combination check passes:

```
hostapd: Add bss phy0-ap1 on phy phy0
kernel:   br-guest: port 1(phy0-ap1) entered blocking/forwarding state
```

Then SAP **beacon start** fails:

```
hostapd: Failed to set beacon parameters
hostapd: Failed to add new bss phy0-ap1 on phy phy0
hostapd: Restart interface for phy phy0
```

So this is not an interface-cap rejection. It is the policy-manager concurrency gate for a second same-band SAP.

## Root cause (driver source, LKGeek qcacld-3.0)

`policy_mgr_allow_sap_go_concurrency()` (`wlan_policy_mgr_get_set_utils.c`, ~line 3741)
allows a 2nd SAP only if one of:

1. `policy_mgr_dual_beacon_on_single_mac_mcc_capable()` → WMI service
   `WMI_SERVICE_DUAL_BEACON_ON_SINGLE_MAC_MCC_SUPPORT` — no,
2. `policy_mgr_dual_beacon_on_single_mac_scc_capable()` **and** same channel
   (SCC) → WMI service `WMI_SERVICE_DUAL_BEACON_ON_SINGLE_MAC_SCC_SUPPORT` — the gate; or
3. DBS capable and the two SAPs are on **different bands** (`WLAN_REG_IS_SAME_BAND_CHANNELS`).

Both guest SAPs are on the same radio (`radio0`, 5GHz ch36/80 MHz), so on a
non-DBS or same-band path the 2nd SAP is rejected. The interface *combination*
is advertised (max 3 AP), but the *policy* layer refuses the second same-band
beacon unless the WCN3990 firmware/INI exposes the dual-beacon-on-single-MAC
service.

Constants in this build:
- `QDF_MAX_NO_OF_SAP_MODE = 2`, `SAP_MAX_OBSS_STA_CNT = 1` (`core/sap/inc/sap_api.h`)
- `wlan_hdd_ap_iface_limit.max = QDF_MAX_NO_OF_SAP_MODE + SAP_MAX_OBSS_STA_CNT = 3`
- `gAdvertiseConcurrentOperation` INI default = 1 (`hdd_config.h:1246`)
- `gDualMacFeatureDisable` default = 6 (DBS for connection; `wlan_policy_mgr_cfg.h`)
- `wmi_service_dual_beacon_on_single_mac_scc_support = 158` (`fw/wmi_services.h`)

## What this means for the fix

This is a **driver/firmware capability** issue, not an OpenWrt config knob and
not the 4IceG package tree (4IceG's repos are LuCI/OpenWrt admin apps — no
qcacld kernel source). Changing `iw phy` integer caps is not the lever; the
lever is the WMI dual-beacon capability / SAP concurrency policy.

Concrete paths:
- **Preferred:** confirm whether WCN3990 firmware advertises service 158
  (`WMI_SERVICE_DUAL_BEACON_ON_SINGLE_MAC_SCC_SUPPORT`). If the firmware/FW
  config exposes it, the second SAP works. This is a driver/FW capability
  gate, not a config toggle.
- **Alternative:** place the guest AP on a **different band/channel** so DBS
  concurrency permits it (currently both SAPs share radio0/5GHz).
- **Not the fix:** rebuilding a "multi-VAP-capable" qcacld branch — the source
  already supports 3 APs; swapping trees won't set the WMI SCC service bit.

## BSSID pin stays

`guest-mac.sh` + `pin_guest_mac()` (removes the all-zero-MAC whole-phy failure)
remains correct and should stay. It does not enable the 2nd AP by itself.

## Device state / probe side-effect

While verifying live, a `wifi reload` (guest enable) left the device's
USB-ECM mgmt link NO-CARRIER; SSH/adb unreachable, USB gadget still enumerates
(SoC alive). Safe restore (`guest_radio0.disabled=1`) is pending device return.
No partition/recovery writes were performed.
