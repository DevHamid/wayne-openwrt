# Guest AP: DBS route disproven on live device; dual-beacon WMI 158 probe

Date: 2026-12-17. Device live on `4.19.325-LKGeek-devhamid-remastered`
(boot, Dec 15 2026), qcacld `5.2.05.23C`, WCN3990 FW `1.0.1.0.538.1`.

## Task
Make the guest AP produce a real 2nd beacon. The failing gate is
`policy_mgr_allow_sap_go_concurrency()` (`wlan_policy_mgr_get_set_utils.c`,
~3741): a 2nd SAP is admitted only if one of
1. `dual_beacon_on_single_mac_mcc_capable` (WMI service 159), or
2. `dual_beacon_on_single_mac_scc_capable` (WMI service 158) **and** same channel, or
3. DBS capable and the two SAPs are on different bands.

Two routes were to be proven: DBS (different band) or dual-beacon WMI 158.

## Route 1 — DBS: DISPROVEN (live device)
Reproduced the gate twice, cleanly, with the primary 5 GHz AP up and a guest
2.4 GHz vif created concurrently:

- vif creation succeeds: `iw dev` shows both `wlan0` (5G, AP) and
  `phy0-ap0` (2.4G, AP) alive at the same time (combo `#{AP} <= 3` passes).
- guest SAP beacon start fails:
  ```
  hostapd: phy0-ap0: interface state UNINITIALIZED->COUNTRY_UPDATE
  hostapd: Failed to set beacon parameters
  hostapd: Interface initialization failed
  hostapd: phy0-ap0: interface state COUNTRY_UPDATE->DISABLED
  ```
  Exactly the same failure as the same-band case. Whenever `dbs == false`
  the policy gate rejects a 2nd SAP regardless of band, so this cross-band
  failure proves `policy_mgr_is_hw_dbs_capable() == false`.

Corroboration: the earlier read-only vendor query (OUI 0x001374, subcmd 55,
`GET_FEATURES`) returned `QCA_WLAN_VENDOR_ATTR_CONCURRENCY_CAPA = 0`
(`DRV_DBS_CAPABILITY_DISABLED`) — see `docs/wayne-dbs-safety-assessment.md`
(2026-12-03). `gDualMacFeatureDisable` INI default is 6 (DBS *allowed* by INI),
so the fail is at the firmware/hw-mode/service level, not the INI toggle.

## Route 2 — dual-beacon WMI 158: probe in CI
No runtime read of the firmware WMI service bitmap is exposed on this build
(no debugfs mount, no sysfs service bitmap node). An instrumented kernel branch
was built via CI (the only permitted build path) to log, at the SAP-concurrency
gate:

- `wmi_service_enabled(..., WMI_SERVICE_DUAL_BEACON_ON_SINGLE_MAC_SCC_SUPPORT)` (158)
- `wmi_service_enabled(..., WMI_SERVICE_DUAL_BEACON_ON_SINGLE_MAC_MCC_SUPPORT)` (159)
- `policy_mgr_find_if_fw_supports_dbs()`, `policy_mgr_find_if_hwlist_has_dbs()`,
  `policy_mgr_is_dbs_enable()` (the three DBS sub-gates)
- the `allow_sap_go` verdict

Branch: `debug/wayne-dual-ap-probe-20261217` (a5d91b351) on
`DevHamid/LKGeek_sdm660`, built by `wayne-openwrt` `build.yml` with
`kernel_ref=debug/wayne-dual-ap-probe-20261217`
(workflow run 49973089298).

## Result format (CI artifact kernel log, to be read off after boot)
```
qcacld-probe: allow_sap_go mode=... channel=... vdev=...
qcacld-probe: scc_capable: svc_158_enabled=<0|1> svc_159_enabled=<0|1>
qcacld-probe: dbs_fw_supports=<0|1> dbs_hwlist_has=<0|1> dbs_ini_enabled=<0|1>
qcacld-probe: allow_sap_go -> ALLOW (DBS=<0|1>)
```

## Decision table
| svc 158 | svc 159 | dbs | Outcome |
| --- | --- | --- | --- |
| 0 | * | 0 | No route to 2nd beacon on this firmware. Guest AP needs a different driver/firmware; document honestly. |
| 1 | * | * | Same-channel dual-beacon available → enable guest on same band as primary; verify beacon. |
| 0 | 0 | 1 | Cross-band DBS available (contradicts live test) → re-test; likely firmware/INI mismatch. |
| 0 | 1 | * | Different-channel dual-beacon on single MAC → guest on different channel, same band; verify. |

## Safety
Guest AP was kept disabled (`wireless.guest_radio0.disabled='1'`) throughout;
the primary `wlan0` (5G, `ImmortalWrt`) was verified alive after every probe.
No partition/write operations. Guest vif removed after each test.
