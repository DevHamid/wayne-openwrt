# MM restart wedges the modem — live findings (2026-12-17)

Board: wayne 25.12.1 beta19 (flashed 2026-12-17, `sysupgrade`, config kept).

## What was tested
`/etc/init.d/modemmanager restart`, `service`-level restarts, proxy restarts and a
clean kill+start, on a modem that was `connected` (XL Axiata 51011) on beta19.

## Verified observations
1. Clean boot + beta19 is healthy: the S98 gate runs `wayne-uim-activate`, 0x0038 is
   accepted (`rc=0`), UIM `Primary GW slot 1 / USIM ready`, MM `Modem/12`,
   `state: connected`, LTE, default via `rmnet_data0`.
2. **A plain `modemmanager restart` does not recover.** After it:
   - `mmcli` reports the modem object `state: disabled`, packet service `detached`;
   - the data route disappears;
   - `qmi-proxy` logs a burst of `Failed to send QRTR message: Resource temporarily
     unavailable` (EAGAIN) and procd reports
     `Instance wayne-qmi-proxy::instance1 s in a crash loop 6 crashes, 0 seconds since last crash`.
3. **The first hard blocker is the prepare gate, not EAGAIN.** The MM init
   `stop_service` tears wwan down, which clears IFF_UP on `rmnet_ipa0`:
   `cat /sys/class/net/rmnet_ipa0/flags` -> `0x0`. `wayne-modem-ready prepare`
   requires that netdev UP, so it loops to expiry
   (`prepare readiness expired; no connect or restart attempted`), the daemon is
   never launched, and `ModemManager-monitor` spins on
   `ModemManager not yet available (count=50..)`.
   Manual proof: `ip link set rmnet_ipa0 up` -> `flags 0x1` ->
   `wayne-modem-ready prepare` returns 0 in 16 s.
4. **With the gate passing, MM starts but `mm-netport-replay` fails** while the proxy
   is in its EAGAIN crash loop:
   `mm-netport: both-port pairing not confirmed; bounded startup retry required` ->
   `pairing failed; returning failure to bounded procd respawn` -> wrapper kills MM ->
   procd counts 6 crashes -> `modemmanager::service in a crash loop` -> no daemon.
5. **Manual recovery works** (proven twice): `ip link set rmnet_ipa0 up`; ensure a
   live `qmi-proxy --no-exit`; start MM; `mmcli -m <n> --enable`;
   `ubus call network.interface.wwan up` -> `state: connected`, operator XL Axiata,
   default route back on `rmnet_data0` within ~2 min.

## Root cause shape
Restart is not a supported path: four components each hold one piece
(gate requires IPA UP, proxy has a persistent QRTR socket that saturates, netport
replay requires a live proxy, procd's bounded respawn gives up). Boot works because
`wayne-modem-boot` (S99) plus netifd drive the sequence once, in order.

## Repo work (branch `fix/mm-restart-recovery`, NOT verified end-to-end)
- `usr/lib/wayne/wayne-mm-recover` (new): raise `rmnet_ipa0` if down, wait for the
  modem object, `--enable` (max 3), nudge `network.interface.wwan up`, settle on
  `registered|connected`.
- `wayne-modem-ready`: `ipa_up_hint()` before the prepare poll loop.
- `wayne-qmi-proxy`: `respawn 3600 0 5` so an EAGAIN storm cannot permanently kill it.
- `wayne-modem-ctl.sh restart-mm`: fresh proxy, restart, hard fallback, detached recovery.
- `patch-mm-startup.py`: launch `wayne-mm-recover` after `mm_report_events_from_cache`.

## Device state at hand-off (2026-12-17 ~09:5x PC time)
After issuing `reboot` to restore a good state, the phone did not return:
`lsusb` shows `1d6b:0104` and `dmesg` shows the gadget re-binding
(`cdc_acm ttyACM0` + `cdc_ether enxfedbd9b39105`), but the ECM interface has
`carrier=0`, `192.168.1.1` does not answer, and `/dev/ttyACM0` is silent.
No further reboots, flashes or recovery writes were attempted (standing rule).
Operator action required: unplug/re-plug the phone's USB cable, then long-press
power if it does not come back.

## UPDATE (same day, after operator replug + two reboots)

The restart path was exercised until the device needed a reboot; it is back and
`connected` again (Modem/21, XL Axiata 51011, default via `rmnet_data0`), so the
boot path is intact. What the live run added:

1. **Boot itself is timing-sensitive.** One boot logged
   `wayne-qmi-proxy::instance1 s in a crash loop 6 crashes, 1 seconds since last crash`
   plus `Failed to send QRTR message: Resource temporarily unavailable` right after
   `stable DMS/NAS/UIM/WDA ... allowing first MM probe`, then
   `mm-netport: both-port pairing not confirmed` x3 -> no daemon. Another boot from
   the identical image came up `connected`. So MM's first probe burst can saturate
   the proxy's QRTR send queue; whether boot wins is luck.
2. **`respawn 3600 0 5` is wrong.** A zero respawn timeout restarts the proxy
   immediately after each exit and it fights its own previous socket
   (Address already in use), turning a transient EAGAIN into a permanent crash loop.
   Reverted on device to the shipped `3600 5 5`; do not ship the zero-timeout variant.
3. **`mm-netport-replay` blocks** when invoked by hand against a live daemon, and the
   wrapper treats "pairing not confirmed" as fatal (kills MM). With a dead proxy the
   pairing can never be confirmed, so the wrapper's fail-fast guarantees the daemon
   dies in exactly the case that needs it alive.
4. Manual `setsid ModemManager` with a healthy unmanaged proxy produced no modem
   object at all within 120 s, so bypassing the wrapper is not a workaround either.

## Conclusion for the next iteration
Do not ship a "restart ModemManager" path built from restarts of the current
components. Either (a) own the sequence in one supervisor that: brings `rmnet_ipa0`
up, replaces the proxy socket, starts MM, waits for the object, enables it, drives
`network.interface.wwan up`, and retries with backoff while nothing kills MM; or
(b) treat restart as unsupported and remove/gate the `restart-mm` control so the UI
cannot wedge a working pocket modem. Option (b) matches what is verified today.

## FIX SHIPPED: raise the bound IPA netdev in the readiness gate

Hardware-verified 2026-12-17: after an airplane-mode cycle the modem was
`registered` but netifd never connected (`MM_WAYNE_NOT_READY`). Cause:
`rmnet_ipa0` had `flags 0x0` (IFF_UP cleared) because the bearer had been torn
down, and `wayne-modem-ready` requires that netdev UP in every phase, so every
poll failed and the gate exited 1.

Manual proof:

```
before: flags=0x0 state=registered
ip link set rmnet_ipa0 up   -> flags=0x1
wayne-modem-ready enable    -> gate_rc=0
ubus call network.interface.wwan up
t=12s state=connected defaults=1
route: default via 10.91.207.84 dev rmnet_data0
```

`ipa_up_hint` now runs for prepare, enable and preconnect (no-op when the netdev
is already up). This is the same first domino that wedged the ModemManager
restart path, so the change is a prerequisite for any future restart support.
Regression test: `scripts/test-modem-startup.py::test_gate_raises_a_bound_ipa_netdev_for_every_phase`.
