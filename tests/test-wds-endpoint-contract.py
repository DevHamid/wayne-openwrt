#!/usr/bin/env python3
"""Regression guard for the native IPA embedded endpoint contract."""
import pathlib
import re
p = pathlib.Path(__file__).resolve().parents[1]
s = (p / "tools/wayne-wds-refresh.c").read_text()
dpm = (p / "overlay-openwrt/etc/init.d/wayne-dpm-open").read_text()
assert "hw-data-ep-iface-number=1" in dpm
assert re.search(r"uint32_t ep\[2\] = \{ 4, 1 \}", s), "WDS bind must match DPM iface=1"
fmt = s[s.index("static int do_fmt(void) {"):]
assert "0x17" in fmt and "ep[2]" in fmt, "WDA must carry explicit endpoint information"
assert '"rmnet_data%u", mux' not in s, "child name is independent of mux ID"
print("PASS: DPM, WDA, WDS embedded iface=1; child name independent of mux")
