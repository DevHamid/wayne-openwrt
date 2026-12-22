# luci-app-guest-wifi-js (vendored, 4IceG)

Vendored from https://github.com/4IceG/luci-app-guest-wifi-js
at commit `f890b417` ("Up to 1.0.7", 2026-10-24).

Upstream author: Rafał Wabik (4IceG). License: GPLv3
(preserved as `LICENSE.upstream`).

## Status

Reference / fallback LuCI JS UI for managing isolated guest Wi-Fi networks.
It is **not** hooked into the build/feed: its upstream `Makefile` declares
`LUCI_DEPENDS:=+luci-base +firewall4 +dnsmasq`, which would pull firewall4
into this image's legacy firewall3 stack.

The working guest network on Wayne is shipped as native UCI defaults
(see `overlay-openwrt/etc/config/{wireless,network,dhcp,firewall}` and
`overlay-openwrt/etc/uci-defaults/93-wifi-guest`). That native path is
firewall3-compatible and requires no third-party package.
