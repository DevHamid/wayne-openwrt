# Wayne AP on LuCI Network -> Wireless

## Integration shipped by the next image

`overlay-openwrt/etc/config/wireless` registers `radio0` as a native
`mac80211`-type wifi-device, with `phy0` and the device-read path
`platform/soc/18800000.qcom,icnss`. Its `default_radio0` wifi-iface uses
`wlan0`, AP mode, SSID `wayne-icnss-debug`, 2.4 GHz channel 6, and NOHT.
The type selects OpenWrt's userspace nl80211 handler; it does not change
qcacld into the kernel mac80211 driver or require a foreign mac80211 module.

The radio deliberately ships **disabled**, retaining the existing image's
opt-in policy rather than automatically exposing an unencrypted AP. In LuCI,
set the local regulatory country and WPA2-PSK/CCMP security and key, then enable
and Save & Apply. The initial encryption is `none` only to match the debug
profile; no shared/default password or fabricated MAC/calibration is shipped.
The radio and AP configuration are present even before firmware registers the
PHY. Missing hardware is not disguised as an operational radio.

`92-wifi-network` adds an unbound logical `network.wlan` at `192.168.2.1/24`,
DHCP, and appends **the UCI network name** `wlan` to the firewall zone named
`lan`. Netifd attaches the AP device via the wifi-iface; there is no hard-coded
network device binding. This ROM's `90-usb0-lan` removes `network.lan` and
retains standalone USB management, so simply copying a generic AP's
`option network 'lan'` would leave it without a usable logical network.
No USB address, USB DHCP settings, bridge, existing zone member, or existing
`network.wlan` is replaced. Custom wireless network selections are untouched;
conflicting DHCP sections or a missing LAN zone fail before any write.
Choose another AP subnet if 192.168.2.0/24 overlaps an intended deployment.
This is a trusted management AP, not a guest-isolated network. Internet access
still requires a functioning WAN and appropriate existing firewall forwarding.

The split-ROM assembler explicitly installs the UCI file and executable
first-boot defaults after installing wifi-scripts. The packed-image checker
requires them. The existing `wayne-wlan` loader remains responsible for waiting
for the late PHY, running native `wifi config`, and reloading netifd. The native
detector recognizes the preseeded PHY/path and does not need to invent a second
radio. No polling daemon, parallel hostapd controller, custom LuCI page, or
firmware/modem-control change is added.

## What is editable, and what is not yet proven

| Surface | Scope |
| --- | --- |
| LuCI Wireless inventory and configuration | Native wifi-device/wifi-iface, not a read-only status panel. Installed LuCI enumerates these UCI sections even with empty runtime radio status. |
| SSID, enable/disable, fixed channel, security/key, network assignment | Editable through native LuCI/UCI; Save & Apply is routed to netifd's mac80211/nl80211 + hostapd implementation. No translation to a second manual config file is needed. Applying these operations on this vendor driver remains a device acceptance test, not an observed pass. |
| Channel/band/regulatory/HT options | Constrained by actual driver/firmware capabilities and regulation. Conservative initial profile is 2.4 GHz, channel 6, NOHT. ACS, DFS, 5 GHz, wider channels, WPA3, multi-BSS, STA/mesh, antenna and distance controls are not qualified by this change. |
| Runtime signal, frequency, rate, station telemetry | Read-only status. During this audit iwinfo returned unknown values for several fields despite an AP-mode netdev. Adding UCI does not repair missing vendor telemetry. |
| WLFW/ICNSS firmware handshake and PHY availability | Still prerequisites outside this change. LuCI cannot create working hardware or replace the bring-up handshake. |

The native handler was chosen because the installed
`/lib/netifd/wireless/mac80211.sh` accepts both `phy` and `path`, honors the
configured AP `ifname`, generates hostapd configuration, and registers VIFs
with netifd. Its `find_phy()` accepts an existing `phy0`, with the iwinfo path
lookup as a fallback. The detector's `radio_exists()` matches either identity.
The inspected LKGeek kernel source (revision
`f6721685969a5ee5210ff8630821d9441a6e5be0`,
`drivers/staging/qcacld-3.0/core/hdd/src/wlan_hdd_cfg80211.c`) registers
add/delete/change interface, start/stop AP, beacon, key, and station cfg80211
callbacks. These are grounds to use the native path, **not proof that every
modern netifd/hostapd operation works on the running kernel**. No observed
native setup error justifies a fallback wrapper yet.

Do not run a manually launched debug hostapd on `wlan0` concurrently with
netifd ownership. This change does not stop or replace the active device's
manual daemon. A future authorized device test must hand ownership over first.

## Read-only device evidence (2026-12-03)

Access used the supplied bridge SSH connection followed by SSH to
`root@192.168.1.1`; no config write, reload, Wi-Fi restart, flash, or reboot
was performed. The device changed during the audit while other workers owned
it, so the two observations must not be conflated:

1. Initial read: `/etc/config/wireless` existed but was empty;
   `uci -q show wireless` printed nothing; `ubus call network.wireless status`
   and `wifi status` returned `{}`. `/sys/class/ieee80211` was empty,
   `iw phy phy0 info` failed with `No such file or directory (-2)`, and no
   hostapd process appeared.
2. Later reads (PHY/process snapshot by 04:22 UTC): `iw dev` reported `phy#0`,
   `wlan0` type AP with SSID `wayne-icnss-debug`, and `p2p0`.
   `ps w` showed `/usr/sbin/hostapd -s /etc/hostapd/wayne.conf`.
   Both netifd wireless status commands still returned `{}`. UCI by then
   contained a disabled generic 5 GHz `radio0` with the ICNSS path and an
   `ImmortalWrt` AP assigned to nonexistent `lan`, not the raw debug AP's
   effective settings. Thus the active AP was not owned by netifd.

Additional exact reads:

```text
opkg status luci-mod-network
  Version: 25.300.72106~0418b54
uname -r
  4.19.325-LKGeek-devhamid-remastered
readlink -f /sys/class/ieee80211/phy0/device
  /sys/devices/platform/soc/18800000.qcom,icnss
iwinfo nl80211 phyname 'path=platform/soc/18800000.qcom,icnss'
  phy0
selected lines from /etc/hostapd/wayne.conf
  interface=wlan0
  driver=nl80211
  ssid=wayne-icnss-debug
  hw_mode=g
  channel=6
  wpa=0
```

`iw phy phy0 info` advertised AP mode and 2437 MHz [6]. `iwinfo` identified
`wlan0` as nl80211/Master but reported unknown ESSID/channel and several other
metrics. `/etc/config/network` had loopback and standalone `usb0`, not `lan`;
the LAN firewall zone contained UCI network `usb0`.

The installed `/usr/share/luci/menu.d/luci-mod-network.json` gates
`admin/network/wireless` on `wireless.@wifi-device`. The installed
`/www/luci-static/resources/network.js` implements `getWifiDevices()` by
iterating `uci.sections('wireless','wifi-device')` and instantiating each radio
with `_state.radios[devname] || {}`. Its `getWifiNetworks()` similarly enumerates
`wifi-iface` sections. These reads support preseeded inventory even while the
runtime radio is unavailable; no browser-rendered or live-apply pass is claimed.

## Offline verification

Run from the repository root:

```sh
WAYNE_TEST_UCI=/path/to/native/uci python3 scripts/test-wireless-uci.py -v
python3 scripts/test-wifi.py -v
python3 scripts/test-2410.py -v
git diff --check
```

The new suite executes actual OpenWrt UCI parsing and the first-boot script in
isolated host directories. It checks packaging/file modes, the LuCI inventory
prerequisite, AP identity, subnet/DHCP wiring, zone-name lookup, preservation of
USB and existing configuration, idempotence, and conflict refusal. The parser
used for this audit was built from upstream OpenWrt UCI revision
`74f6277aabffc943d026f406df57c22595134c42`. Without a native UCI executable,
the parser tests explicitly skip instead of substituting a fake parser.

No full ROM build, packed-image check execution, browser rendering, RF/client
association, DHCP exchange, encryption negotiation, or native LuCI apply on the
phone was performed. Those remain acceptance checks for an authorized device
window. No kernel-driver limitation or success is inferred solely from a
passing parser test.
