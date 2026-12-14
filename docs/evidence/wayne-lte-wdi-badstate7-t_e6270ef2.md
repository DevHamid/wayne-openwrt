# LTE DL dead vs WDI "bad state 7" — root-cause call (t_e6270ef2)

Date: 2026-12-14
Kernel: feat/le9uo-switch-zstd, 4.19.325-LKGeek-devhamid-remastered (boot 2026-12-12)
Device: wayne, read-only over PC bridge (no flash, no reboot)

## Verdict

The `ipa2_enable_wdi_pipe:1314 WDI channel bad state 7` error is **NOT on the LTE data
path**. It is a WLAN (WCN3990/qcacld) artifact. Relaxing that guard cannot fix the
missing-internet downlink.

- The only in-tree caller of `ipa2_enable_wdi_pipe()` is the WLAN client
  `drivers/platform/msm/ipa/ipa_clients/ipa_wdi3.c` (`ipa_wdi_enable_pipes` →
  `ipa_enable_wdi_pipe` → `ipa2_enable_wdi_pipe`). Verified by exhaustive grep over
  the full `drivers/` sparse-checkout: no other `*.c` references it outside
  `ipa_uc_wdi.c` (definition), `ipa_utils.c` (dispatch table registration),
  `ipa_i.h` (proto), `ipa_api.c`/`ipa_wdi3.c` (WLAN wrapper).
- The LTE data plane is sys-pipe based, not WDI:
  - `rmnet_ipa.c` uses `ipa2_setup_sys_pipe()` for both UL (`apps_to_ipa_ep_cfg`,
    `IPA_CLIENT_APPS_LAN_WAN_PROD`) and DL (`ipa_to_apps_ep_cfg`,
    `IPA_CLIENT_APPS_WAN_CONS`, `apps_ipa_packet_receive_notify`).
  - `rmnet_ipa.c` has zero functional references to WDI / `uc_offload_state`
    (only a stats-struct field name `ipa_get_wdi_sap_stats`).
  - So the LTE DL data path and the WLAN WDI pipe are disjoint hardware paths.

## Timing correlation (live dmesg, boot 2026-12-12)

```
[ 28.602818] ipa ipa_uc_wdi_event_log_info_handler:313 WDI stats ofst=0x45138
[ 44.263626] ipa ipa2_connect_wdi_pipe:813 rdy_ring_rp_va is empty, wdi2.0(1)   <-- WLAN connect (gIPAConfig at 43.99s)
[244.945301] ipa ipa2_enable_wdi_pipe:1314 WDI channel bad state 7                <-- WLAN re-enable
[306.248602] ipa-wan ipa_wwan_ioctl:1550 dev(rmnet_data0) register to IPA        <-- LTE data call register (sys pipe)
[2298.768869] ipa ipa2_enable_wdi_pipe:1314 WDI channel bad state 7               <-- WLAN again
```

- The first enable error (244s) fires ~60 s **before** `rmnet_data0` registers to IPA
  (306s). It cannot be caused by the LTE bearer coming up.
- `wlan0` is UP as a `br-lan` member throughout; the connect error at 44s immediately
  follows `qcacld: cfg: "gIPAConfig" = "0x7d"` (WLAN firmware config). The path is WLAN.
- The second enable error (2298s) repeats with no LTE activity in the same window.

## State-machine read (from `ipa_uc_wdi.c`)

- `IPA_WDI_CONNECTED=BIT0=1`, `IPA_WDI_ENABLED=BIT1=2`, `IPA_WDI_RESUMED=BIT2=4`.
- Guard at line 1313 demands exactly `IPA_WDI_CONNECTED` (1); the WLAN pipe is already at
  CONNECTED|ENABLED|RESUMED (7) when qcacld re-enables. This is a WLAN-side idempotency
  violation (re-enable), not an LTE fault.

## What was NOT verified / not done

- No kernel patch produced. The WDI guard is not the LTE DL cause; per task constraints,
  do not invent a kernel patch when the fault is elsewhere.
- No flash, no reboot, no sysupgrade. Device observed read-only.
- The underlying reason the LTE DL sys pipe delivers no remote frames (rx frozen at 5174,
  ARP for gw 10.110.97.96 never resolves, no reply ever arrives) is still open; it is an
  LTE-plane problem, independent of the WDI errors.

## Files/commits inspected

- `drivers/platform/msm/ipa/ipa_v2/ipa_uc_wdi.c` — identical between
  `feat/le9uo-switch-zstd` and `adios-wayne` (byte-for-byte diff empty).
- `drivers/platform/msm/ipa/ipa_v2/rmnet_ipa.c` — feat vs adios differ only in the close
  path and a `SET_NETDEV_DEV` in probe (already known).
- Full-tree caller grep over `drivers/` for `ipa2_enable_wdi_pipe` / `ipa_enable_wdi_pipe`.
