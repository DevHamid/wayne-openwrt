# Wayne Pocket Modem — Progress

**Plain-English status · 6 December 2026**

The goal is to turn a Xiaomi Mi 6X (wayne) into a pocket LTE modem and Wi-Fi router, using its vendor kernel and an OpenWrt-based system. This page is the short, current status; the [technical reference](README.md) holds implementation details and evidence.

## Where things stand

| Capability | Status |
|---|---|
| OpenWrt on the phone | **Working.** ImmortalWrt boots on the real phone. |
| SIM and LTE registration | **Working.** The SIM can be activated with one command and the modem registers on LTE. |
| Phone's own LTE data | **Working for carrier-permitted services.** The phone has loaded a real HTTPS page over LTE. The SIM's carrier walled-garden limits access to the wider public internet; that is not a router-software failure. |
| Wi-Fi access point | **Working on the currently installed/upgraded system.** It uses WPA2, can be changed in LuCI under **Network → Wireless**, and returns after reboot. Only one Wi-Fi band can be used at a time. |
| Wi-Fi clients routed over LTE | **Working on the currently installed system.** Clients join the AP, receive an address, and use the LTE connection through the bridge, DHCP, and legacy iptables NAT path. This path survives reboot. Public destinations remain subject to the SIM's carrier restrictions. |
| Wayne Radio page | **Working for status.** LuCI's **Network → Wayne Radio** page shows radio signal, Cell ID, and the active band. |
| Concurrent 2.4 GHz + 5 GHz Wi-Fi | **Not supported.** The project intentionally keeps the AP to one band at a time. |
| A clean recovery flash of the current Wi-Fi image | **Not working yet.** On a fresh flash, LTE starts but the Wi-Fi PHY does not register. The current investigation points to a missing in-kernel QRTR service registry in the kernel used for that image. |
| Final, ready-to-use release | **Not done.** The fresh-flash Wi-Fi gate and final recovery-image acceptance still need to pass. |

## The important distinction: running system vs. clean flash

An already-upgraded phone has demonstrated both radios together after reboot: LTE is connected, the WPA2 access point comes up, Wi-Fi clients receive DHCP addresses, and legacy iptables forwards client traffic to LTE. That is real device evidence for the running system.

A separate clean-install test exposed a gap that the upgrade test did not: the wireless PHY never appears after a fresh flash. Without the PHY, the AP and bridge cannot serve Wi-Fi clients. The suspected cause is that the image used a kernel without the QRTR service registry needed for the WLAN firmware handshake. The fix is being built from the registry-bearing `debug/wayne-wlan-sfr-v2` kernel branch; build **47427041192** is in progress. It must still finish, be checked for the expected registry, and pass a fresh recovery-flash test before this gate is closed.

Two modem-stability issues were also fixed in source during this work: a kernel deadlock in the IPA modem-restart notifier, and a short read in the DIAG drain that could let the modem watchdog starve. The in-flight image and phone still need verification; source changes alone are not proof of a stable flashed device.

## 6 December 2026 — bootloop and fresh-flash Wi-Fi root-caused

Two long-standing blockers were traced to their roots and fixed in source; a ROM carrying both is built and awaiting on-device verification.

- **Bootloop (modem diag starvation).** Root cause is *not* persistent modem state (NV/EFS) — it is two bugs in the userspace `wayne-diagd` daemon. It tore down its own freshly-registered DIAG client (`LSM_DEINIT` at open), and retrying an already-owned `SWITCH_LOGGING` silently unmapped the owner. A fixed daemon (one claim per open, exit-on-failure so the service supervisor reopens clean) shipped in commit `1c39aab`. The modem stays gated off until on-device ownership is proven, so this is a restoration candidate, not yet a verified LTE result.
- **Fresh-flash Wi-Fi: no IP on either band.** Root cause is a DHCP packaging defect: the bridge hotplug hook wrote its fallback address pool to a directory dnsmasq was never told to read, so no pool was served on any band. Fix (commit `1eec140`) points dnsmasq at that directory, keeps SSID `ImmortalWrt`, and sets the WPA2 key to `test1234`. Verified with 71 offline tests; a real client lease is still an open hardware gate.

A split-ROM carrying both fixes built successfully (run `47621018013`, artifact `wayne-openwrt-2410-rom`). Both are source-level fixes with offline verification; neither has yet been confirmed on the phone.

## What the router path actually does

```text
Wi-Fi client → access point → br-lan → DHCP → legacy iptables NAT
             → LTE data interface (rmnet_data0) → carrier network
```

The phone's kernel has the legacy iptables support used by this image, but not nftables. The image therefore uses the older firewall/NAT path rather than OpenWrt's nftables-based default. The path works on the tested installed system. A carrier walled-garden can still block particular destinations, even when the phone and router are forwarding correctly.

## What remains before calling it finished

1. Complete the in-flight build and confirm it really contains the QRTR service registry.
2. Install that matched image from TWRP/OrangeFox recovery on a clean baseline; verify the PHY, WPA2 AP, LuCI Wireless controls, and the Wayne Radio readout.
3. Recheck LTE and Wi-Fi client traffic together on that clean install, using a service the SIM permits; do not treat a green build as a hardware test.
4. Finish recovery-image, reboot, saved-configuration, and update/recovery checks. The custom update route exists, but interruption and rollback safety have not been fully qualified.

**The finish line is still the same:** a dependable pocket modem with its functions working as intended, installable from TWRP/OrangeFox recovery without a PC or fastboot. The current clean-flash Wi-Fi failure means that finish line has not been reached.

## More detail

- [Technical reference and troubleshooting](README.md)
- [Documentation index](docs/README.md)
- [Reusable guide for porting another phone](docs/guides/porting-new-device.md)
