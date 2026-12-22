# Wayne guest Wi-Fi: multi-VAP evidence + shipped design

Scope: card `t_527c00a4`. Adds a second isolated AP on the single 5 GHz
`radio0` PHY (with `guest` network/DHCP/firewall) plus vendored LUCI guest
management UI.

## Hardware evidence: second VAP is available

Command (run on the device through the PC bridge, 2026-12-14):

```
iw phy phy0 info
```

The PHY advertises, under `valid interface combinations`:

```
 * #{ AP } <= 3,
       total <= 3, #channels <= 2
```

So the vendor qcacld build supports **up to 3 simultaneous AP interfaces on
the same PHY** (multi-BSSID/multi-VAP). A second AP on `radio0` is therefore
supported by this driver build. The device currently runs exactly one
interface in `AP` mode (`wlan0`, SSID `ImmortalWrt`), which is consistent with
`#{ managed } <= 3` / `#{ AP } <= 3` families.

`iw dev` also confirms the active interface set:

```
Interface wlan0
        type AP
        ssid ImmortalWrt
```

The stock radio is 5 GHz ch36/VHT80, country CN. A second BSSID on the same
radio stays on the same channel/band because qcacld treats it as an extra
vif on the same PHY (`#channels <= 2` constraint is unaffected by a same-radio
second AP).

**Status:** multi-VAP verified on hardware (read-only `iw phy`). Second AP's
actual beacon/client reachability was NOT exercised in this task (device config
is not mutated here).

## What is shipped

All of this is source-only; it is wired into the overlay that both the
24.10 (opkg) and 25.12 (APK) lanes assemble.

1. `overlay-openwrt/etc/config/wireless`: new section
   `wifi-iface guest_radio0` — `device=radio0`, `mode=ap`, `network=guest`,
   ssid `ImmortalWrt-Guest`, `encryption=psk2` key `guest1234`, `isolate=1`.
   The shipped default AP (`default_radio0`) is untouched.
2. `overlay-openwrt/etc/config/network`: `guest` interface on a new `br-guest`
   bridge, `172.16.16.1/24` (disjoint from lan `192.168.3.1/24` and USB
   mgmt `192.168.1.1/24`).
3. `overlay-openwrt/etc/config/dhcp`: `dhcp.guest` pool `.100–.159`.
4. `overlay-openwrt/etc/config/firewall`: `zone guest` (`input REJECT`,
   `output ACCEPT`, `forward REJECT`), forwarding guest→wan, and ACCEPT rules
   for guest DHCP (67-68) and DNS (53). No guest→lan forwarding exists.
5. `overlay-openwrt/etc/uci-defaults/93-wifi-guest`: idempotent first-boot
   script that creates the above only when absent. Guarded on the two shipped
   wifi-iface sections; commits network/dhcp/firewall once.
6. `scripts/assemble-2410.py` and `scripts/assemble-2512.py` both pick up the
   guest defaults via `install_wayne_wireless()` (shared code path). The 25
   lane calls the same 2410 assembler, so it inherits the switch.
7. `openwrt-packages/luci-app-guest-wifi-js/` — vendored 4IceG LuCI JS app
   (pinned commit `f890b41`, v1.0.7, GPLv3). Provides a GUI to add/manage
   guest networks on top of the shipped native UCI defaults. Vendored with the
   upstream `LICENSE` as `LICENSE.upstream` and this attribution note (see
   below). Its view only writes UCI zones/forwarding/rules, which is compatible
   with this image's legacy firewall3 stack; however its upstream `Makefile`
   declares `LUCI_DEPENDS:=+luci-base +firewall4 +dnsmasq`, so it is **not**
   hooked into the community build/feed here (that would pull firewall4 into a
   firewall3 image). It ships as pinned source for reference/fallback; the
   working guest network comes from the native UCI defaults above.

## What is verified

- Offline config-model tests: `scripts/test-guest-wifi.py` (12 tests) verifies
  the second AP, guest network/bridge subnet disjointness, guest DHCP pool,
  firewall zone input/forward REJECT, guest→wan-only forwarding, no guest→lan
  forwarding, and DHCP/DNS ACCEPT rules. All pass.
- Shell behavior of the uci-defaults script was exercised against a stub `uci`
  (set/commit trace) to confirm idempotent creation of all sections.
- Hardware multi-VAP availability (above). This is a read-only observation; it
  does not assert the guest AP broadcasts, authenticates, or passes traffic.

## What is NOT verified (open gates)

- The guest AP's over-the-air beacon, client association, and DHCP/DNS/internet
  path were not exercised (this task does not mutate live device config, and no
  flash/reboot was performed).
- Firewall forwarding behavior is asserted at the config model level only; a
  live fw3 reload with both APs up is an on-device gate.
- The 4IceG LuCI app was not UI-tested on the device; it is shipped as a
  management convenience. The working guest network comes from the native UCI
  defaults above regardless of that app.

## Third-party attribution

`openwrt-packages/luci-app-guest-wifi-js` is vendored from
https://github.com/4IceG/luci-app-guest-wifi-js at commit `f890b417` ("Up to
1.0.7", 2026-10-24), upstream GPLv3 (license preserved as `LICENSE.upstream`).
Author: Rafał Wabik (4IceG). No unpinned remote feed was added; the feed model
for the 24 lane remains the local SHA256-pinned community feed
(`build-community-packages.yml`), and the 25 lane consumes checksum-pinned APKs
from `packages/apk/25.12/community.json`.
