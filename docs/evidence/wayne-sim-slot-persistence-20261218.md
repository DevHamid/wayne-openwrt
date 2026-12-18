# Data-SIM switch: slot persistence verified on device (18 Dec 2026)

## What was broken

The switch moved the UIM primary-GW session and verified the provisioning
readback, but:
- ModemManager never came back in place (`modem_reenable_failed`), and
- the chosen slot was not remembered: the boot gate always activated slot 1,
  silently undoing a verified switch on the next reboot.

## Fix

`luci-app-wayne-modemmanager` 1.3.10-r1 (wayne-opkg-feed) writes
`/etc/wayne-sim-slot` (`slot=N`, `aid=<hex>`) after a verified switch, and after
a rollback writes the restored slot. The boot gate (`wayne-uim-activate`) reads
that file, so a reboot comes back on the chosen SIM. 1.3.11-r1 only corrects the
failure message (it no longer promises an in-place recovery that cannot happen).

## Device evidence (wayne, 25.12.1 `testbuild-25.12.1-sim1310`)

```
$ ubus call wayne.telemetry switch_sim '{"sim":2,"confirmation":"confirm-sim-switch"}'
{ "ok": false, "error": "modem_reenable_failed",
  "switch": { "ok": true, "verified": true, "from_slot": 1, "to_slot": 2, ... } }
$ cat /etc/wayne-sim-slot
slot=2
aid=A0000000871002F230FF018907020000
```

After the modem failed to come back, `reboot`, then:

```
[90s] modem.generic.state : connected   routes=1
operator-name : TELKOMSEL        # slot 1 was XL Axiata
```

So the switch itself and its persistence are proven; only the in-place
ModemManager re-enable still needs a reboot. ModemManager restart is not a
supported path on this device (it wedges), so the reboot is the intended
recovery.
