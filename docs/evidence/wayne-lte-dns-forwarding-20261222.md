# LTE data vs router DNS forwarding check (2026-12-22)

## Scope and identity

Read-only runtime probe from the authorized PC `100.86.22.114`, with `~/.wayne-device.lock` held, Wayne USB serial `deadbeef001155` and product `Wayne M5` verified. No service, firewall, UCI, network, SIM, or partition state was changed. The only device file writes were temporary probe scripts in `/tmp`, removed afterwards.

## First observation window — DNS forwarding failed

- ImmortalWrt 25.12.1 with app `luci-app-wayne-modemmanager-1.3.14-r1`.
- ModemManager reported connected on LTE, registered/home, packet service attached; `wwan` up on `rmnet_data0` at `10.4.81.132/29`, gateway `10.4.81.133`, carrier DNS `112.215.203.246` / `.247`.
- **TCP datapath worked:** explicit-IP `curl -4 --interface rmnet_data0 --resolve connectivitycheck.gstatic.com:80:142.251.150.120 http://connectivitycheck.gstatic.com/generate_204` returned HTTP 204 in 0.223 s (DNS deliberately bypassed).
- **Router dnsmasq forwarding failed in this window:** `nslookup connectivitycheck.gstatic.com 127.0.0.1`, `.1` and the PC query to `192.168.1.1` timed out for public names. Local `*.lan` returned NXDOMAIN, so the listener answered.
- Direct phone query to `112.215.203.246` succeeded (A/AAAA).
- `tcpdump -ni any udp port 53` during a PC query showed the request on USB and dnsmasq forwarding from `10.4.81.132:49875` to both carrier servers with EDNS OPT `UDPsize=1232`; no reply arrived in that capture. A direct `nslookup` capture did show both request and reply.
- dnsmasq runs under `ujail`, sees `/tmp/resolv.conf.d/resolv.conf.auto` inside its root, is bound on loopback/USB/LAN/rmnet; LAN input counters increased, so no blanket firewall drop explained it.

## Discriminating test — EDNS hypothesis falsified

Built a tiny DNS A query with the phone's own `ucode` + `socket` module, bound to a fixed source port (`40123`) and sent twice from the same socket, same `rmnet_data0` address (`10.137.82.34` in the new bearer), same carrier server:

- Query without EDNS OPT: reply received (63 bytes, A `142.251.150.120`).
- Query with EDNS OPT `UDPsize=1232`: reply received (74 bytes, A `142.251.150.120`).
- `tcpdump -ni rmnet_data0 udp port 53` showed both queries and both replies.

So EDNS OPT, the high source port, and carrier DNS reachability are **not** the failure mechanism on this bearer. The earlier "EDNS" lead is ruled out.

## Current state — forwarding works; the earlier timeout did not persist

A re-test on the current bearer (`rmnet_data0` `10.137.82.34/30`, gateway `10.137.82.33`) showed:

- `nslookup connectivitycheck.gstatic.com 127.0.0.1` (phone loopback) → A/AAAA.
- `nslookup connectivitycheck.gstatic.com` on the phone (default resolver) → resolves.
- `nslookup connectivitycheck.gstatic.com 192.168.1.1` from the PC over USB → resolves.
- Phone `curl -4 http://connectivitycheck.gstatic.com/generate_204` (DNS + TCP) → HTTP 204 in 0.278 s.

The failing window belonged to the previous bearer (`10.4.81.132`); the address changed (bearer re-established) before re-testing. Therefore the observed DNS-forwarding failure was transient and tied to that bearer session's state; its exact mechanism is not established and stays open with the key observation that both EDNS and non-EDNS probes succeed on a working bearer.

## Follow-up

Keep watching for recurrence across bearers/reboots: if dnsmasq forwarding times out again while direct carrier DNS answers, run the same fixed-port ucode A/B and capture the full `rmnet_data0` conversation before any config change. Do not add a workaround (e.g. disabling EDNS) on the strength of the resolved hypothesis.
