# `barbase1` — modem bring-up timing on the mid-way base

Date: 2026-12-19 (UTC) · Image: `testbuild-25.12.1-barbase1` (kernel `50511412816`, ref `wayne/bar-base`)

## What was measured

Sampled `/proc/uptime`, `mmcli -m any -K | grep state` and the default-route count every ~20 s across
boots, on the image used for `wayne-barbase1-reboot-test-20261219.md`.

| uptime | modem state | default routes |
|---|---|---|
| 84 s | (no modem object yet) | 0 |
| 128 s | (no modem object yet) | 0 |
| 174 s | `registered` | 0 |
| 198 s | `connected` | 1 |

So a healthy boot on this base reaches `connected` with a data route at **~200 s uptime**. The management
link (USB-ECM + SSH) is up at ~84 s, i.e. the phone is reachable roughly two minutes before data works.

## The failure mode seen once

Reboot 5 of the series came back clean, but the modem did not reach `connected` within the 600 s gate the
test waits for (`pre-reboot 6: modem=couldn't find modem routes=0`). At that moment `mmcli -L` said
`No modems were found`, `/sys/class/modem-boot/modem0/state` was `online`, `qmi-proxy` was running, and
`dmesg` had **no** `ipa2_deregister_intf` failures — so this is not the IPA wedge; the modem object simply
never appeared. The test then rebooted anyway (the gate is a wait, not a hard stop), and the next boot came
up normally in ~200 s.

## Data path: the mux is registered, then torn down by the parent close

With the modem `connected`, `rmnet_data0` up as `10.58.6.235/30` and the route
`64.226.122.113 via 10.58.6.236 dev rmnet_data0 src 10.58.6.235`, DNS resolves
(`nslookup openwrt.org` → `64.226.122.113`) but every outbound TCP attempt times out
(`curl http://8.8.8.8` rc=28, `http://connectivitycheck.gstatic.com/generate_204` rc=28).

`ip -s link show rmnet_data0` before/after one attempt: TX packets 55 → 58 (the SYNs are handed to
the netdev), RX stays 14 (nothing comes back). `dmesg` shows the reason:

```
[  192.946370] ipa-wan ipa_wwan_ioctl:1552 dev(rmnet_data0) register to IPA
[  193.383549] ipa-wan __ipa_wwan_close:1016 [rmnet_ipa0]: ipa2_deregister_intf failed -22
```

The mux interface registers to IPA, then the **parent** `rmnet_ipa0` close path calls
`ipa2_deregister_intf` on it and fails with `-22`, leaving the mux registered-but-dead: the netdev
exists, routes look right, TX increments, nothing forwards. This is exactly the call our `3780d6ec`
("keep mux interface registration across parent close") removes, and it is the reason data cannot be
recovered in place after a SIM switch.

**Acceptance test for `barbase6`:** after a clean boot with the modem connected, (a) `dmesg` contains no
`ipa2_deregister_intf failed`, and (b) `curl -m 10 -o /dev/null -w '%{http_code}' http://8.8.8.8` returns a
code instead of timing out.

## Reading

- Bring-up is slower and less deterministic on this base than on the newer one: ~200 s when it works, and at
  least one boot where ModemManager never produced a modem object inside 10 minutes.
- Because the IPA wedge does not appear in these logs, the missing piece is in the modem-boot / QMI / netport
  hand-off, not in the data path teardown.
- `testbuild-25.12.1-barbase6` adds our own `3780d6ec` ("keep mux interface registration across parent
  close", the fix that removes the `ipa2_deregister_intf -22` teardown) and app `1.3.11-r2`; it is the next
  thing to measure with the same two probes.

## Caveat

One sample per condition. The bring-up latency figure (198 s) and the one 600 s miss are single observations,
not distributions; the next image must be measured with the same sampler before drawing conclusions.
