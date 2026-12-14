# LTE "no internet" — root cause found (2026-12-14, live 25-beta9)

Status: **partially fixed, verified on hardware.** Downlink is NOT dead. The WDI
"bad state 7" theory was wrong (proven separately, see
`wayne-lte-wdi-badstate7-t_e6270ef2.md`).

## What was actually broken

Two independent faults stacked:

### 1. Bearer failed — bogus APN auth

`mmcli -b 2` was reported "connected" in the earlier session, but on re-inspection:

```
connected: no
connection error message: Call failed: cm error: implicitly-detached
apn: internet
```

3GPP profile 4 ("internet") carried **Indosat credentials**:

```
[4] 3gpp - modem_def_prof
    APN: 'internet'
    Username: 'wap'
    Auth: 'pap, chap'
```

Telkomsel (MCC 510 / MNC 10, "T-SEL") requires **no auth**. The network detached the
PDP context. The live bearer was a `default-attach` on APN **"byu"** (walled garden),
which hands out an IP but routes nothing.

Fix applied:

```
qmicli -d qrtr://0 --wds-modify-profile="3gpp,4,apn=internet,pdp-type=IP,auth=NONE,username=,password="
mmcli -m 9 --simple-connect="apn=internet,ip-type=ipv4"
```

### 2. Stale addressing — an artifact of the manual test, not a ROM bug

After the new bearer came up:

- bearer /4 reported `address 10.130.121.12/26`, `gateway 10.130.121.13`
- but `rmnet_data0` still held `10.110.97.95/26` from the dead bearer

This mismatch is **expected**: the reconnect was issued with `mmcli --simple-connect`,
which bypasses netifd, so netifd never learned about the new bearer and kept the old
interface config. It is a test artifact, NOT a ROM defect. Manual re-apply was only
needed to finish the diagnostic:

```
ip addr flush dev rmnet_data0
ip addr add 10.130.121.12/26 dev rmnet_data0
ip route replace default via 10.130.121.13 dev rmnet_data0
```

In the original (netifd-driven) failure the interface IP **did** match the bearer
(`10.132.27.113/30` on both), so addressing was never the production fault.

## Proof the data path works

After the two fixes, **real bidirectional internet traffic**:

- `nslookup google.com 192.168.154.30` → resolves (and `8.8.8.8` → resolves)
- pcap on `rmnet_ipa0` shows the query leaving `10.130.121.12 → 192.168.154.30:53`
  **and the reply coming back**
- `rmnet_data0` RX counter increases with each DNS query

This is the first observed inbound packet from the internet in the whole
investigation. The modem, IPA sys-pipe and rmnet demux all work.

## Still open: TCP and ICMP fail

UDP to the internet works; TCP and ICMP do not.

- `curl http://8.8.8.8` → `Failed to connect ... Error`; `wget` → `Operation not permitted`
- ICMP echo: 100% loss, including to the gateway
- a TCP SYN to `8.8.8.8:53` produced **zero frames** on `rmnet_ipa0` — the SYN is
  dropped locally before egress
- NOT netfilter OUTPUT: inserting `-j ACCEPT` at the top of OUTPUT changed nothing;
  OUTPUT policy is ACCEPT, mangle is empty, no `nft` binary, no tc filters
- `tx-checksumming` is already off on both rmnet devices (not a checksum-offload fault)

Next step: capture with a bounded `tcpdump -c N` plus `/proc/net/snmp` Tcp counters
(OutSegs / AttemptFails / OutRsts) around a single connect, and check whether the SYN
is consumed by conntrack `--ctstate INVALID` in `zone_wan_dest_ACCEPT`.

## Environment notes

- Device observed **read-only apart from the two fixes above**; no flash, no reboot.
- Bridge PC (100.86.22.114) went offline during this investigation, so the remaining
  TCP diagnosis is pending bridge recovery.
- Interface is raw-IP: `ip neigh` is empty by design, and ARP is not used. Earlier
  "no ARP entry" observations were **not** evidence of a fault.
