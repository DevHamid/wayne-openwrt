# `barbase6` — mux fix verified, and what is actually blocking data

Date: 2026-12-19 (UTC) · Image `testbuild-25.12.1-barbase6`, run `50528637835`,
kernel `50525437723` (`wayne/bar-base` @ `2efa1f38f`), `wayne-sysupgrade.bin` sha256
`c4b6dbad0eb5cfaf74fd7e2757222c116be44652f18efa967a333044adc9b98c` (227,456,322 B).
Installed over `barbase1` by `sysupgrade` (`--test` rc=0); phone back at 19:53:40 UTC, uptime 115 s, no hang.

## 1. The mux-registration fix works

| | `barbase1` | `barbase6` |
|---|---|---|
| `dmesg \| grep -c "ipa2_deregister_intf failed"` | 1 (at 193.4 s, right after `dev(rmnet_data0) register to IPA`) | **0** |
| interface state | up, IP, route, DNS — no traffic | up, IP, route — no traffic |

`barbase6` logs `ipa-wan ipa_wwan_ioctl:1552 dev(rmnet_data0) register to IPA` at 229.9 s and the
`-22` teardown never follows. So `3780d6ec` does what it claims: the mux interface keeps its IPA
registration across the parent close.

## 2. What is still blocking data is not the kernel

With the modem `connected`, `rmnet_data0` at `10.11.103.153/30` and `default via 10.11.103.154 dev
rmnet_data0 proto static src 10.11.103.153`, a capture on the WAN interface while probing shows the
packets leaving the phone and nothing coming back:

```
03:46:20 IP 10.11.103.153.58628 > 8.8.8.8.80: Flags [S], seq 3795381510, win 64240, options [mss 1460,...]
03:46:21 IP 10.11.103.153.58628 > 8.8.8.8.80: Flags [S], ...      (retransmit)
03:46:23 IP 10.11.103.153.58628 > 8.8.8.8.80: Flags [S], ...      (retransmit)
03:46:25 IP 10.11.103.153 > 8.8.8.8: ICMP echo request, id 15572, seq 0
03:46:26 IP 10.11.103.153 > 8.8.8.8: ICMP echo request, id 15572, seq 1
```

No SYN-ACK, no echo reply. TCP to the carrier's own resolver (`112.215.203.246:53`) and to the
on-link gateway fails the same way. Meanwhile **UDP/53 is answered**: `nslookup q<epoch>zz.example`
against `112.215.203.246` *and* against `8.8.8.8` returns a real `NXDOMAIN` for a random name, which a
cache cannot fabricate.

So: DNS works, TCP and ICMP are dropped past the gateway. That is the signature of an operator-side
service restriction (DNS-only / not provisioned / quota exhausted), not of a broken IPA or rmnet path —
and it is not something a kernel change can fix. `tx-checksumming` is already `off`, `flow_offloading`
is `0`, no `nf_flow_table` modules are loaded, and the firewall's `zone_wan_output` accepts the packets
(42 pkts / 3060 B counted on `rmnet_data0`).

## 3. Correction to the earlier reading

`qmicli -d qrtr://0 --wds-get-packet-service-status` reports `disconnected` and
`--wds-get-current-settings` reports `OutOfCall` while ModemManager has the bearer up. Those two
requests are made by a **fresh QMI client that does not own the call**, so they are not proof the bearer
is down — the packet capture above shows the bearer carrying traffic. Do not use a separate qmicli
client to judge bearer state.

## 4. What to check next

1. Put the same SIM in a phone and try to browse — if it also fails, the SIM/plan is the blocker.
2. Check the SIM's data quota/status on the operator side.
3. If the SIM is fine, capture on the *other* side of the gateway (or try a second APN) before touching
   the kernel again — the device-side evidence says the phone is sending and the network is not answering.
