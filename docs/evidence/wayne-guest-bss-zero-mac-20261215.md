# The guest AP takes the whole radio off air (zero BSSID)

Date: 2026-12-15 · observed on device, image `testbuild-25.12.1-beta12`
(rootfs 25.12.1, commit `1b6f62d`)

## Symptom

Wi-Fi configured and "up" but **nothing broadcasts** — not the guest SSID, not
the primary one. `wlan0` reports `type AP`, `ssid ImmortalWrt`, `txpower 34 dBm`,
but no channel; `br-lan` is up with `wlan0` as port 1. A client in the room sees
no network at all.

## Evidence (device log)

```
netifd: wifi-scripts: Preparing interface: wlan0 with MAC: fc:cb:b9:1a:37:ea
netifd: wifi-scripts: Preparing interface: phy0-ap1 with MAC: 00:00:00:00:00:00
hostapd: Failed to set beacon parameters
hostapd: nl80211: Failed to remove interface phy0-ap1 from bridge br-guest: No such device
hostapd: Interface initialization failed
```

Generated `/var/run/hostapd-phy0.conf` carried two BSS stanzas:

```
bssid=fc:cb:b9:1a:37:ea   ssid2="ImmortalWrt"
bssid=00:00:00:00:00:00   ssid2="ImmortalWrt-Guest"
```

## Root cause

The second BSS (`phy0-ap1`, the guest AP) is prepared with an **all-zero MAC**.
hostapd cannot set beacon parameters for a BSS with no valid BSSID and reports
`Interface initialization failed`. Because the failure happens while configuring
the phy's BSS set, hostapd never completes beacon setup for the primary BSS
either — the radio is left configured but silent. A missing `br-guest` at that
moment is a second, related complaint in the same log line (`No such device`).

Regulatory domain was ruled out: `iw reg get` = `country CN`, and
`iw phy phy0 info` lists `5180 MHz [36] (23.0 dBm)` as usable. The channel, the
country, the SSID and the driver are all fine.

## Confirmed on device

1. Setting `wireless.guest_radio0.macaddr` did **not** propagate — the generated
   config still contained `bssid=00:00:00:00:00:00`, so UCI cannot paper over it.
2. Disabling the guest AP (`wireless.guest_radio0.disabled=1`) and reloading
   left one BSS in the config (`bssid=fc:cb:b9:1a:37:ea`) and **restored the
   primary SSID**: an independent radio (the bridge PC) then reported
   `ImmortalWrt` at **100 % signal on channel 36**, repeatable across reloads.

## State of the fix

- `overlay-openwrt/etc/config/wireless` now ships `guest_radio0.disabled='1'`
  with this evidence in a comment, so a fresh install cannot lose its Wi-Fi to
  the guest BSS. `scripts/test-guest-wifi.py` already accepts `disabled` 0 or 1.
- **Open:** the real fix is to give the second BSS a valid BSSID (derive it from
  the radio MAC with an offset, or assign it explicitly at the netifd/wifi-scripts
  layer) and to make a failing secondary BSS not abort the primary one. Neither
  is done, and neither is verified on device. Re-enable the guest AP only after
  that fix is proven with the same two-step check: one BSS in
  `hostapd-phy0.conf`, and the SSID visible from a second radio.
