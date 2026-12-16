# Guest AP root cause: this qcacld build cannot run two concurrent APs

Date: 2026-12-16 · verified on the live device (25.12.1-beta18).

## Previous verdict (2026-12-15) said BSSID fix would suffice
`docs/evidence/wayne-guest-bss-fix-decision-20261215.md` claimed `iw phy phy0 info`
showed `#{ AP } <= 3`, so the only blocker was the all-zero BSSID hostapd got
from wifi-scripts. `guest-mac.sh` + `pin_guest_mac()` fixed that.

## What the live device shows now (2026-12-16)
1. With the guest AP pinned to a valid, distinct, locally-administered BSSID
   (`8e:74:b2:45:f7:d2`), enabling it still fails the same way:

   ```text
   hostapd: Failed to set beacon parameters
   hostapd: nl80211: Failed to remove interface phy0-ap1 from bridge br-guest: No such device
   hostapd: Interface initialization failed
   ```

   So the zero-MAC theory was **wrong**: a real BSSID does not make the second
   BSS come up.

2. `iw phy phy0 info` valid interface combinations (full output) cap APs at 1:

   ```text
   * #{ managed } <= 2, #{ P2P-client, P2P-GO } <= 2, total <= 4, ...
   * #{ managed } <= 2, #{ P2P-GO } <= 1, #{ AP } <= 1, total <= 4, ...
   * #{ managed } <= 1, #{ P2P-client, P2P-GO } <= 1, #{ AP } <= 1, total <= 3, ...
   * #{ managed } <= 1, #{ P2P-client, P2P-GO } <= 2, total <= 3, ...
   * #{ monitor } <= 3, total <= 3, ...
   ```

   There is **no combination with `AP` count allowed to reach 2**. The driver
   build (qcacld = WCN3990) does not support two concurrent AP vifs on phy0.
   The earlier `#{ AP } <= 3` reading was from a stale/different `iw` snapshot
   and does not hold for this running image.

3. Primary AP `ImmortalWrt` (wlan0) survives the failed guest reload, so the
   old "whole phy goes silent" behavior is gone — but the guest never broadcasts.

## Conclusion
Guest AP cannot work on the *current* driver build via config. The BSSID pin
is still correct and should stay (it removes the older whole-phy failure mode),
but enabling the guest AP requires a **kernel/driver change**: a qcacld build
where `iw phy` allows ≥2 APs (or a switch to a multi-VAP-capable driver/firmware
release, e.g. the 4IceG tree the user referenced).

## State left on device
`wireless.guest_radio0.disabled='1'` (safe), primary AP healthy. No partition /
recovery writes performed.
