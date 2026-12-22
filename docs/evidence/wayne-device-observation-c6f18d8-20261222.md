# Device observation on c6f18d8 (25.12.1, wayne/bar-base) — 22 Dec 2026

Phone `ed0cc268`, image `testbuild-25.12.1-barbase-c6f18d8`, uptime ~1100 s after
the 20-reboot soak. Read-only probes.

## Dashboard / APIs

```
ubus list | grep wayne   ->  wayne.charge  wayne.dashboard  wayne.telemetry
ubus call wayne.dashboard status
  ok: true, lte.state: connected, lte.operator: "XL Axiata", lte.data: true,
  battery.percent: 100, battery.status: "Charging"
```

LuCI menu entries present on 25.12.1:
`luci-app-sms-manager.json`, `luci-app-wayne-modemmanager.json`,
`luci-proto-modemmanager.json`, `wayne-modem-section.json`,
`zz-wayne-community.json` under `/usr/share/luci/menu.d/`.

## Charge limit (t_c5ecaba2) — first device observation

`ubus call wayne.charge status`:

```
ok: true, supported: true, enabled: true, limit: 90, hysteresis: 5,
capacity: 100, inhibited: true, owned: true, main_fcc_ua: 0,
usb_present: true, battery_status: "Charging"
```

sysfs: `battery/capacity=100`, `battery/status=Charging`,
`battery/current_now=-37109` (µA, i.e. ~37 mA still flowing into the pack),
`usb/voltage_now=4843750`.

Reading: the policy vote is cast (`inhibited: true`, `main_fcc_ua: 0`) and the
service is enabled with limit 90, but the pack sits at 100 % and a small
charge current remains. That is consistent with either (a) the inhibition
holding charge current at the charger IC's termination floor after the pack
arrived full, or (b) the vote not reaching the SMB2 fcc path. **Not
distinguishable from one snapshot.** The ticket itself was code-level only
("device policy, daemon liveness, and real SMB2 vote holding remain
unobserved"), so the next check is a discharge below 85 % (hysteresis band)
and a recharge to see whether charge stops at 90 %.

## Wi-Fi

`iw dev wlan0 scan` sees 5 neighbours (`Raudah&Rifqi`, `Rumah06 wifi`,
`Dev Hamid`, `Raudahiki 5G`, `5G Dev Hamid`) — receive path works; AP mode
verified on air earlier (PC scan saw `ImmortalWrt` ch1 100 %). STA connect
still untested (needs an AP + credentials).
