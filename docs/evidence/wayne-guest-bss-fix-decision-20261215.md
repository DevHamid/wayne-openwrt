# Guest AP fix decision: derive a distinct BSSID before hostapd starts

Date: 2026-12-15 · offline decision + code; device run still pending (PC link down).

## Question
Does the qcacld driver build in this ROM support more than one AP vdev on the
same phy, and can the guest AP be made safe to enable?

## Verdict
**Yes to both, with a code fix that is not yet proven on device.** The guest AP
remains disabled by default until a device run proves the SSID is visible from a
second radio.

### Why multi-VAP is supported (hardware evidence)
`iw phy phy0 info` on the device lists, under valid interface combinations:

```
 * #{ AP } <= 3,
       total <= 3, #channels <= 2
```

The single radio0 PHY supports up to 3 concurrent AP interfaces
([multi-VAP evidence](wayne-guest-wifi-multivap.md)), so a second BSSID on the
same radio is supported by this driver build.

### Why the guest AP failed (root cause)
With the guest AP enabled, wifi-scripts prepared the second BSS with an
**all-zero MAC**:

```
netifd: wifi-scripts: Preparing interface: phy0-ap1 with MAC: 00:00:00:00:00:00
hostapd: Failed to set beacon parameters
hostapd: nl80211: Failed to remove interface phy0-ap1 from bridge br-guest: No such device
hostapd: Interface initialization failed
```

hostapd cannot set beacon parameters for a BSS with no valid BSSID. Because the
failure occurs while configuring the phy's BSS set, hostapd never completes
beacon setup for the primary BSS either: the whole radio goes silent. Setting
`wireless.guest_radio0.macaddr` in UCI did not propagate (the generated config
still carried the all-zero BSSID), so UCI alone cannot paper over it.

## The fix
`overlay-openwrt/usr/lib/wayne/guest-mac.sh` derives a **valid, distinct,
locally-administered, unicast** BSSID from the radio/primary MAC:

- read the primary MAC (already-pinned `wireless.default_radio0.macaddr`, or
  fall back to `/sys/class/net/wlan0/address`);
- set the locally-administered bit (0x02) of the first octet, keep unicast
  (bit 0 clear);
- increment the last octet so it can never equal the primary.

`wlan-load.sh` gains `pin_guest_mac()` (sourced at the top), called before the
native `wifi config` step runs, so hostapd's generated config always carries a
real BSSID for the guest BSS.

## Why the guest AP is still off by default
The shipping `overlay-openwrt/etc/config/wireless` keeps
`wireless.guest_radio0.disabled='1'` (and now a single `disabled` option — the
previous duplicate `disabled '0'` would silently re-enable it). The loader's
pin is code, verified offline only. It must be proven on device before the guest
network is re-enabled: a second radio must see `ImmortalWrt-Guest` **and** the
primary `ImmortalWrt` must stay up simultaneously.

## Verification steps (device run, to be executed later)
The PC bridge is down (tailscale peer unreachable) — do not loop retries. When
it is back:

1. SSH to the phone via the PC bridge
   (`ssh devhamid@100.86.22.114`, then `ssh root@192.168.1.1`; USB-ECM mgmt).
2. Ensure the fix is in the RUNNING image (do not reboot-test an unflashed fix).
3. Inspect the pinned config:
   `uci get wireless.guest_radio0.macaddr` → non-zero, locally-administered.
4. Enable the guest AP and reload:
   `uci set wireless.guest_radio0.disabled=0; uci commit wireless; wifi reload`.
5. Check `grep -c '^bssid=00:00:00:00:00:00' /var/run/hostapd-phy0.conf`
   → must be `0`.
6. From a second radio (the bridge PC), scan:
   - `ImmortalWrt-Guest` is visible;
   - `ImmortalWrt` (primary) is STILL visible — if the primary vanished, the
     fix is incomplete; disable the guest again.
7. Verify the guest DHCP/zone works: associate a client to the guest SSID,
   confirm it gets a `172.16.16.x` address and can reach the WAN but not LAN.
8. Leave either state per the owner's preference, but do not ship the guest
   enabled until step 6 passes from a second radio.
