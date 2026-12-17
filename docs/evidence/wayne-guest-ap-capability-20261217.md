# Wayne guest AP capability gate — source/design decision

Date: 2026-12-17. Scope: source and rootfs design only. This phase did not contact the phone, change UCI, enable or disable a radio, reboot, flash, or write a partition.

## Decision

Do **not** ship a configuration that enables the guest AP or pretends that a second
band is available. The current rootfs keeps `wireless.guest_radio0.disabled=1`.
The previously recorded read-only QCA `GET_FEATURES` result reported
`QCA_WLAN_VENDOR_ATTR_CONCURRENCY_CAPA=0` (`DRV_DBS_CAPABILITY_DISABLED`), so DBS
is not presently an honest configuration fix. The raw WMI service-ready bitmap
still needs one device-window read to distinguish a missing service 158 from an
unusable DBS mode; neither result can be enabled by an OpenWrt UCI knob.

The concrete patch in this commit is therefore fail-closed: when an existing
configuration tries to enable the guest, `94-wifi-guest-disabled` records the
reason and forces it back off. It preserves the working primary AP. No kernel
rebuild is proposed or started.

## Source proof (LKGeek_sdm660, branch `Sukisu`, commit `1e1c11baf6e4470207eb40f7dde8c449b94b942c`)

The relevant WMI service IDs are explicit in
`drivers/staging/fw-api/fw/wmi_services.h`:

```c
WMI_SERVICE_DUAL_BEACON_ON_SINGLE_MAC_SCC_SUPPORT=158,
    /* Support dual beacon on same channel on single MAC */
WMI_SERVICE_DUAL_BEACON_ON_SINGLE_MAC_MCC_SUPPORT=159,
    /* Support dual beacon on different channel on single MAC */
```

`policy_mgr_dual_beacon_on_single_mac_scc_capable()` obtains the WMI handle and
returns true only when `wmi_service_enabled()` reports service 158. If the handle
is absent or service 158 is not in the firmware service bitmap, it returns false:

```c
if (wmi_service_enabled(wmi_handle,
        wmi_service_dual_beacon_on_single_mac_scc_support))
    return true;
return false;
```

The second-SAP gate in `policy_mgr_allow_sap_go_concurrency()` is concrete:

```c
if (policy_mgr_dual_beacon_on_single_mac_scc_capable(psoc) &&
    (channel == con_chan))
    return true;
if (!dbs)
    return false;
if (WLAN_REG_IS_SAME_BAND_CHANNELS(channel, con_chan))
    return false;
```

Therefore a same-band guest on the current `radio0`/5 GHz channel is allowed
only when service 158 is enabled. If service 158 is absent, DBS must be usable
and the two SAP channels must be in different bands. A second BSS created and
bridged successfully does not bypass this later beacon-start policy gate.

The driver does define an INI item `gDualMacFeatureDisable` in
`wlan_policy_mgr_cfg.h`; its default is `6`, documented as enabling DBS for
connections while limiting simultaneous upper-layer scanning. The embedded
`wlan_cfg_ini.h` does not override that key. This is not a switch for WMI service
158, and changing it cannot manufacture a firmware service or a hardware-mode
entry. An arbitrary external INI file is not a verified mechanism for this build.

## Existing live evidence used, not re-run in this phase

The recorded live evidence says:

- `iw phy phy0 info` advertises `#{ AP } <= 3`; the interface-count theory is
  rejected.
- Enabling the guest creates `phy0-ap1` and bridges it to `br-guest`, then
  hostapd fails at `Failed to set beacon parameters` / `Failed to add new bss`.
- The earlier read-only QCA `GET_FEATURES` vendor reply decoded concurrency
  capability attribute 9 as `0` (`DRV_DBS_CAPABILITY_DISABLED`). It was not a
  raw WMI bitmap, so it does not by itself prove whether service 158 is present.

The source path explains why those observations are compatible: interface
combination admission can succeed while SAP beacon-start admission rejects the
second same-band BSS.

## Patch and remaining device gate

`94-wifi-guest-disabled` now logs the exact capability boundary before enforcing
`disabled=1`. The BSSID derivation remains in place because a valid distinct
BSSID is necessary, but it is not sufficient to overcome the SAP policy gate.

A device window is still required for the final capability proof and any real
fix. The window must read the WMI service-ready bitmap or equivalent driver
service dump, then—only if a supported capability is present—test the guest with
the primary preserved. If service 158 is absent and the QCA concurrency result
remains disabled, the honest result is: **guest AP is unsupported on this loaded
WCN3990 firmware/driver combination; missing capability is usable DBS or WMI
`WMI_SERVICE_DUAL_BEACON_ON_SINGLE_MAC_SCC_SUPPORT` (service 158), depending on
the raw bitmap result.**
