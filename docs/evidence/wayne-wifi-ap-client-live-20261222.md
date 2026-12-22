# Wi-Fi AP client datapath evidence (2026-12-22)

Read-only live checks on ImmortalWrt 25.12.1 / app 1.3.14-r1, boot ID `d100f61a-77d2-4cae-bb40-da4f25784e24`; PC-side lock was acquired and USB identity observed as serial `deadbeef001155`, product `Wayne M5`. No Wi-Fi configuration changes or AP restart were performed.

## Observed AP and client

- `ubus call hostapd.wlan0 get_status`: status `ENABLED`, SSID `ImmortalWrt`, BSSID `08:98:bc:9f:04:c0`, channel 1.
- `ubus call hostapd.wlan0 get_clients`: client `4e:b0:51:3a:92:18` had `auth=true`, `assoc=true`, `authorized=true`; hostapd counters were non-zero (rx 22,275 / tx 95,018 at capture).
- `/tmp/dhcp.leases`: same MAC leased `192.168.3.241`, hostname `Xiaomi-Pad-5`.
- `ip neigh show dev br-lan`: `192.168.3.241 lladdr 4e:b0:51:3a:92:18 REACHABLE`.
- Router `ping -c 2 -W 2 -I br-lan 192.168.3.241`: 2/2 replies, 0% loss, RTT 4.543–90.423 ms, avg 47.483 ms.

This is positive evidence of actual AP association, client authorization, DHCP lease, bridge/L2 reachability, and bidirectional IP reachability. It is stronger than hostapd ENABLED alone, but does **not** independently prove fresh RF beacon visibility at a separate scanner or general Wi-Fi reliability/throughput.

## Still unverified

- STA-only association, DHCP/routing, DNS/internet, disconnect/reconnect recovery.
- STA+AP same-channel concurrency (SCC), and whether it works on this exact firmware/driver even though source contains the role combination.
- Dual-band AP/DBS, AP+AP+STA, LTE coexistence under traffic, range/throughput, and boot-persistence over a larger sample.

No source/config fix was indicated by this datapoint. Do not de-authenticate the currently connected user's tablet or reconfigure AP for STA-only without explicit permission and a known STA target network. A fresh independent scan also remains unavailable because PC NetworkManager denied rescan authorization.
