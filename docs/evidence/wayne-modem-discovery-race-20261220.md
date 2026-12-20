# Modem discovery: a race, not a slow modem (20 December 2026)

Evidence for why the modem takes 100-590 s to come up after boot, and what has
been ruled out. All numbers were measured on the phone (`barbase16`/`barbase17`/
`barbase18`, 25.12.1, kernel `wayne/bar-base`).

## The two shapes

Good boot (`/var/log/mm.log`, MM debug, saved at `scratch/mm-debug.log`):

```
[qrtr0/qmi] Opening device with flags: version-info, proxy...
[modem0] port 'net/rmnet_ipa0' grabbed
[modem0] port 'qrtr/qrtr0' grabbed
[modem0] SIM hot swap setup succeeded
[modem0] state changed (unknown -> disabled)
...
[modem0/bearer1] connected
```

One `modem0`, paired 5 s after MM start, connected 16 s after MM start, zero
failed peeks.

Bad boot (`logread`):

```
[modem171] port 'qrtr0' no longer controllable, reprobing
[modem169] unhandled QMI radio interface '9'
[modem172] net/rmnet_ipa0: net (data)
[modem172] qrtr/qrtr0: qmi
[modem172] port 'qrtr0' no longer controllable, reprobing
[modem172] SIM hot swap setup failed: Couldn't peek QMI port
```

MM keeps building modem objects (`modem165`..`modem233`), each losing control of
`qrtr0` and being reprobed, until one finally sticks.

## Measured connect times (`connected_at`, seconds of uptime)

| image | boot | connected_at | peek fails | bind fails | heal actions |
|---|---|---|---|---|---|
| barbase16 | 1 | 189 | 39 | 11 | 0 |
| barbase16 | 2 | 320 | 45 | 6 | 0 |
| barbase16 | 3 | none in 600 s (probe timeout) | 46 | 0 | 3 |
| barbase16 | 4 | 365 | 47 | 8 | 4 |
| barbase16 | 5 | 364 | 46 | 0 | 0 |
| barbase17 | post-flash | 590 | 46 | 0 | 7 |
| barbase17 | debug boot | ~110 (16 s after MM start) | 0 | 0 | 0 |
| barbase17 | 1 | 301 | 44 | 9 | 0 |
| barbase17 | 2 | 235 | 46 | 0 | 0 |
| barbase17 | 3 | 323 | 45 | 8 | 0 |
| barbase18 | post-flash | 213 | 24 | 0 | 0 |

Every boot that returned did so in 84-85 s: 32/32 connected-state reboots with
zero hangs.

## Ruled out

- **Kernel base.** `feat/le9uo-switch-zstd` (beta26's base) differs from
  `build-all-rekernel` in 756 files, but only two modem-path files
  (`rmnet_map_data.c` checksum offset, `qrtr.c` CIP136 hardening hunks), both
  from the CIP136 merge. See `wayne-base-modem-path-diff-20261220.md`.
- **Stray qmi-proxy holding @qmi-proxy.** The init script now kills strays
  before procd opens the instance. Boots with `bind=0` are still slow (barbase16
  boot 5: 46 peeks, 364 s), so this was a real but not the only cause.
- **Proxy state at MM start.** `barbase17` rebinds qmi-proxy right before MM
  starts; the next boot was the slowest measured (590 s).
- **Proxy path readiness at the gate.** `barbase18` probes with
  `qmicli --device-open-proxy` (the path MM uses) and waits until it answers.
  On its first boot the gate waited 0 s, i.e. the proxy path answered
  immediately, yet MM still failed 24 peeks and connected at 213 s.
- **The proxy path and the modem during MM's failure window.** A witness loop
  ran `qmicli --device-open-proxy -d qrtr://0 --dms-get-ids` every 2 s from
  uptime 100 s to 297 s while MM was probing: **90 of 91 calls succeeded** while
  MM's peek failures climbed **26 -> 52** in the same window. The modem and
  `@qmi-proxy` answer fine; the failure is inside MM's own port handling. The
  same probe showed the `qmi-proxy` pid changing on every sample, i.e. proxies
  are being spawned and exiting per client instead of one instance serving all.
- **A plain delay before MM.** 30 s of delay (injected in `/etc` on the device,
  no rebuild) gave connected_at 390 s with 46 peeks, no better than baseline.

## The workaround that holds: MM at debug level

With MM started at `--log-level=DEBUG` (log file `/dev/null`) pairing succeeds on
the first try: **10 boots out of 10** connected 16 s after MM start with zero
failed peeks. At INFO, 9 of 10 boots showed 44-46 failed peeks and connected at
200-600 s. A plain 30 s delay before MM does not reproduce this, so it is MM's
own pacing, not the start time. `scripts/patch-mm-startup.py` now ships that
configuration and the log goes to `/dev/null` so nothing accumulates on tmpfs.

## SIM switch: provisioning moves, data does not follow

Measured on `barbase17` with both slots populated (slot 1 `ready`, slot 2
`detected`), through the real UI path (`wayne.dashboard control action=sim`,
radio writes armed):

- The switch itself reports `ok: true, verified: true` and the UIM read-back
  confirms slot 2 `ready`, slot 1 `detected`.
- The modem then registers on the new card (TELKOMSEL, LTE, signal 62).
- Connecting fails with `Wayne IPA acquire failed: File exists` and keeps
  failing after a full reboot; `/tmp/wayne-managed-ipa.lock` exists but removing
  it does not change the error, so the conflict is the QMAP mux/header the
  previous bearer registered, not the lock file.
- The UI's "Mobile data is reconnecting on the new SIM" is not true: nothing
  reconnects it.
- Switching back to slot 1 also leaves data down until a reboot; after the
  reboot the modem is connected again on XL Axiata.

So the switch is half-working: correct provisioning move, broken data handover.
The fix belongs in the Wayne managed-bearer IPA acquire path (release or reuse
the mux instead of failing with EEXIST), not in the SIM switch itself.

## Still open

The reason behind `port 'qrtr0' no longer controllable` is still unknown. It is
only logged at MM debug level, and debug logging itself suppresses the storm
(10/10 good boots), so a bad-boot debug capture is not obtainable that way. The
remaining route is to reason from MM's source or to instrument without changing
its pacing.

`unhandled QMI radio interface '9'` appears in good and bad boots alike and is
not by itself the cause.
