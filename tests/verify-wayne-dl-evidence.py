#!/usr/bin/env python3
"""Validate the committed live evidence without issuing device traffic."""
import hashlib
import ipaddress
import json
import pathlib
import re
import struct

ROOT = pathlib.Path(__file__).resolve().parents[1]
log = (ROOT / "docs/wayne-dl-trial2.log").read_text()
ping = (ROOT / "docs/wayne-dl-trial1.log").read_text()
assert "ENDPOINT_CONTRACT embedded_type=4 iface=1 mux=1" in log
assert "source_route_pinned=yes" in log
assert "index=8" in log and "header=dmux_hdr_v4_1" in log
assert "DL_SEND device=/dev/wwan_ioctl ioctl=0xc0086900 rules=1 rc=0 errno=0" in log
assert "stop_confirmed=yes" in log and "cleanup_status=0" in log
assert "ADDR_RESTORED_STATUS=0" in log and "ROUTES_RESTORED_STATUS=0" in log
counts = []
for phase, txp, rxp, txb, rxb in re.findall(
    r"WDS_DELTA phase=(\w+) tx_packets=(\d+) rx_packets=(\d+) tx_bytes=(\d+) rx_bytes=(\d+)", log
):
    counts.append(dict(phase=phase, tx_packets=int(txp), rx_packets=int(rxp),
                       tx_bytes=int(txb), rx_bytes=int(rxb)))
assert len(counts) == 2
assert all(c["rx_packets"] == 1 and c["rx_bytes"] == 89 for c in counts)
assert ping.count("4 packets transmitted, 0 packets received, 100% packet loss") == 2

raw = (ROOT / "docs/wayne-dl-trial2.pcap").read_bytes()
assert raw[:4] == b"\xd4\xc3\xb2\xa1"
assert struct.unpack_from("<I", raw, 20)[0] == 113  # Linux cooked v1
p = 24
records = []
while p < len(raw):
    sec, usec, size, original = struct.unpack_from("<IIII", raw, p)
    p += 16
    frame = raw[p:p+size]
    assert len(frame) == size
    p += size
    direction = struct.unpack_from("!H", frame)[0]
    qmap = frame[16:]
    assert len(qmap) >= 4
    mux = qmap[1]
    length = struct.unpack_from("!H", qmap, 2)[0]
    payload = qmap[4:4+length]
    if not payload or payload[0] >> 4 != 4:
        continue
    ihl = (payload[0] & 15) * 4
    if payload[9] != 17:
        continue
    source = str(ipaddress.IPv4Address(payload[12:16]))
    dest = str(ipaddress.IPv4Address(payload[16:20]))
    sport, dport, udplen, checksum = struct.unpack_from("!HHHH", payload, ihl)
    if 53 not in (sport, dport):
        continue
    dns = payload[ihl+8:ihl+udplen]
    transaction, flags, questions, answers = struct.unpack_from("!HHHH", dns)
    records.append(dict(direction=direction, mux=mux, source=source, destination=dest,
                        source_port=sport, destination_port=dport,
                        transaction=transaction, response=bool(flags & 0x8000),
                        rcode=flags & 15, answers=answers, ip_bytes=len(payload)))
assert p == len(raw)
replies = [r for r in records if r["direction"] == 0 and r["response"]]
assert len(replies) == 2
for reply in replies:
    assert reply["source"] == "192.168.144.30"
    assert reply["destination"] == "10.108.4.242"
    assert reply["mux"] == 1 and reply["rcode"] == 0 and reply["answers"] == 2
    assert reply["ip_bytes"] == 89
    assert any(not q["response"] and q["transaction"] == reply["transaction"]
               and q["source"] == reply["destination"]
               and q["source_port"] == reply["destination_port"] for q in records)
print(json.dumps(dict(
    result="PASS", wds_deltas=counts, dns_response_packets=replies,
    pcap_md5=hashlib.md5(raw).hexdigest(),
    total_rx_packets=sum(c["rx_packets"] for c in counts),
    total_rx_bytes=sum(c["rx_bytes"] for c in counts),
    ping_sent=8, ping_received=0,
    causality="DNS worked before WAN filter send; do not attribute success solely to sender"
), indent=2))
