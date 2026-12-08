# Community LuCI navigation qualification — 8 December 2026

## Build provenance

- Community SDK run: `47987897198`, successful, head `00faded782452ff8984b73515b8a5e856b7c8036`.
- Split-ROM run: `48005904979`, successful, head `e6563690eede8d171d79dad3b6ee757b0fcf8f5a`.
- Reused kernel run: `47671462352`, head `4969544590b49f2996c19cb4e4a4d00e95e2a47c`, matching the running phone baseline.
- The split-ROM run was dispatched with empty `community_run`. Its resolver selected `47987897198`; the download and assembly steps record that exact ID.
- Artifact `16141969805` (`wayne-openwrt-2410-rom`) reports SHA256 `9e46e3f4684dea8eb6468a2d604e75844db378631e50fef21565c10eca4515d8`.
- Inspected WAYNEUP1 file: 228347502 bytes, SHA256 `90dddca8f3bacf3e5c77443edb51413115ede62847908fb151c4c32d6af657ca`.

## Packaging findings

The old phone image (`69b1d74949121c0d41d11941a483e0f1b62fde03`) had only AdGuard Home and Dockerman from the seven requested community/official packages. The five source-built packages were not installed, so no amount of menu-cache refreshing could expose them.

The first injection build failed on `tailscale -> kmod-tun`; the running matched vendor kernel independently reports `CONFIG_TUN=y` and has `/dev/net/tun`. Only this dependency is adapted for Tailscale; its real userspace package is retained. The next build exposed `fdisk -> libncursesw6`, which the release's `libncurses6` genuinely provides. The resolver now installs a unique real feed provider without inventing a virtual package record.

The inspected built rootfs has `install ok installed` records for guest-wifi, store, advanced, tailscale-community, mini-diskmanager, dockerman, adguardhome and the additional SMS Manager app. Its native/overlay JSON has the expected routes, all referenced read ACLs, and the VPN parent. CI's `check-luci-apps.py` gate passes. Advanced also supplies a separate File Manager page.

Local verification: 35 assembly tests passed, with one optional ARM64-emulator test skipped. Actual release/community dependency closure resolved 56 added real packages without foreign kmods.

## Device/browser acceptance

The inspected image was installed through the existing WAYNEUP1 sysupgrade wrapper. Its boot write/readback passed. After USB re-enumeration, the phone reported build `e6563690eede8d171d79dad3b6ee757b0fcf8f5a`, source run `47671462352`, boot ID `d3b5ca82-a6e2-4113-9617-e06d1623134e`, and all eight checked packages installed.

Authenticated browser menu-click results are saved in `community-app-results.jsonl` with eight app-specific screenshots. All eight entries were found in the actual sidebar DOM and each target rendered without JavaScript errors:

| App | Actual navigation target | Observed content |
|---|---|---|
| Guest WiFi | `/admin/network/guest-wifi` | Guest WiFi Settings form, Add/Save controls |
| iStore | `/admin/services/istore` → `/admin/store/pages/installed` | iStore v0.2.1-r1 tabs |
| Advanced Settings | `/admin/system/advanced` | configuration editor tabs and warnings |
| Tailscale | `/admin/vpn/tailscale` | General/Account/Devices/Logs configuration |
| Disk Manager | `/admin/services/mini-diskmanager` | disk selector and partition action controls |
| Docker | `/admin/docker/overview` | overview rendered; daemon error investigated below |
| AdGuard Home | `/admin/services/adguardhome` | explicit disabled/opt-in service information |
| SMS Manager | `/admin/modem/luci-app-sms-manager` | SMS Messages/Received Messages table |

The initial browser spinner was not a package/menu failure: LuCI batches RPC using `requestAnimationFrame`, which does not run in the hidden automation tab. Bringing the tab to the foreground made Guest WiFi render without changing device code. A separate login-page `String.format` error was observed in shadcn's blank login shell; no such error occurred on the eight authenticated pages.

Docker's daemon failed because the previous dependency filter dropped the `iptables-mod-extra` userspace package and its `libxt_addrtype.so` extension. `/proc/net/ip_tables_matches` proves the vendor kernel already registers `addrtype`. The shipping fix retains the real userspace package, drops only its foreign `kmod-ipt-extra` dependency, and adds `98-wayne-dockerd` to enable/start the existing service. Final updated-image/daemon readback is pending.

Only browsing/inspection was used during app checks: no guest network changes, Tailscale enrollment, disk operations, Docker creation, AdGuard DNS changes or SMS sending. An off-device full boot backup matching the pre-upgrade phone SHA256 and a configuration backup are retained on the PC.

The original eighth requested package, lite-watchdog, remains intentionally excluded because it requires unsupported USB-serial host drivers. SMS Manager is the additional eighth app in this task's “+ any” slot; it must not be presented as lite-watchdog.
