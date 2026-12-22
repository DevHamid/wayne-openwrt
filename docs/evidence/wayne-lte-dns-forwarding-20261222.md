# LTE data vs router DNS forwarding check (2026-12-22)

## Scope and identity

Read-only runtime probe from the authorized PC `100.86.22.114`, with `~/.wayne-device.lock` held, Wayne USB serial `deadbeef001155` and product `Wayne M5` verified. No service, firewall, UCI, network, SIM, or partition state was changed.

## Observations

- ImmortalWrt 25.12.1 is running with app `luci-app-wayne-modemmanager-1.3.14-r1`.
- ModemManager reports modem connected on LTE, registered/home, packet service attached. `wwan` is up on `rmnet_data0`.
- At the snapshot, bearer/interface values matched: `rmnet_data0` address `10.4.81.132/29`, default gateway `10.4.81.133`, carrier DNS `112.215.203.246` and `112.215.203.247`.
- **TCP datapath works:** from the phone, `curl -4 --interface rmnet_data0 --resolve connectivitycheck.gstatic.com:80:142.251.150.120 ... http://connectivitycheck.gstatic.com/generate_204` returned HTTP 204 in 0.223 s. This bypassed DNS intentionally and provides a positive LTE TCP control.
- **The router's local DNS forwarding did not work in the probe window:** `nslookup connectivitycheck.gstatic.com 127.0.0.1`, `.1`, and the PC query to `192.168.1.1` timed out for public names. A local `*.lan` query to dnsmasq did return NXDOMAIN, proving the listener answered locally.
- Direct phone query to carrier DNS `112.215.203.246` succeeded and returned A/AAAA records. So carrier DNS is reachable from the phone.
- A bounded `tcpdump -ni any -nn -vv udp port 53` during a PC query showed the request arrive on USB (`192.168.1.219 -> 192.168.1.1:53`), then dnsmasq forward via rmnet to both carrier DNS addresses. No matching DNS response arrived in that capture window. In a separate capture, a direct phone `nslookup` produced outgoing and returning UDP packets on rmnet.
- dnsmasq process is running under `ujail`; generated config points to `/tmp/resolv.conf.d/resolv.conf.auto`, whose two carrier nameservers were present inside the dnsmasq process root. The LAN input firewall counters increased for the PC query; no blanket input rejection explained the missing answer. `dnsmasq` is bound on loopback, USB, LAN and rmnet addresses.

## Interpretation / next discriminator

The evidence localizes the issue past local dnsmasq reception and upstream of its missing response: dnsmasq-generated queries leave on rmnet but did not receive replies, even though direct DNS queries and TCP over LTE succeeded. This is a real resolver-path problem, distinct from modem registration or LTE TCP reachability. Root cause is **not yet proven**. The forwarded queries included an EDNS OPT (`UDPsize=1232`), while BusyBox `nslookup` direct queries did not. That makes upstream handling of dnsmasq's EDNS query shape one falsifiable lead, but not a conclusion. Other possibilities include a response-path/conntrack/source-port difference or dnsmasq forward policy.

Next safe probe: capture one dnsmasq query and one direct query with full headers on `rmnet_data0`, compare DNS transaction ID, source port, EDNS OPT, and inbound response. Then, if needed, run a temporary local dnsmasq test on an alternate loopback port with a controlled EDNS setting, without editing UCI or restarting the production resolver. Only after the discriminator identifies the cause should a persistent change be considered. Continue treating PC scans without authorized fresh scan as inconclusive; the AP beacon post-reboot remains unverified.
