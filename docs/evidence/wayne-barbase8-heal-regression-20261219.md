# barbase8 — the S20 heal regression, and what qmi-proxy actually does

Date: 2026-12-19/20 UTC. Image: `barbase8` (`d45528a1e86f114e717e47821c7deb97045b250e25d3431b04dffe535ee21dee`,
227,466,734 B, kernel `source_run 50525437723`, i.e. the same kernel as `barbase7`).
`barbase8` changed userspace only: `wayne-modem-heal` moved from `S99` to `S20`, plus
`BOOT_IDLE 30 → 60`.

## Result: the S20 heal is worse than no heal

| boot | uptime sampled | modem object | notes |
|---|---|---|---|
| 1 | 126 → 650 s | none | heal ran all 6 rounds; `peek QMI port failures: 0` |
| 2 | 35 → 497 s | none | 76 × `port 'qrtr0' no longer controllable, reprobing` |
| 3 | 31 → 286 s | **connected**, 1 default route | same image, no code change |

Boot 3 connected **with the qmi-proxy dead** (`running: false`, `exit_code 1`) and 13 ×
`SIM hot swap setup failed: Couldn't peek QMI port`. So MM reaches the modem over QRTR
on its own; the proxy is not on the critical path for discovery.

Boots 1 and 2 differ from boot 3 only by the heal firing at ~130 s. The re-report asks MM
to probe a net port before MM's own probe window has settled; MM then builds a modem
object, fails the QMI peek, tears the port down ("no longer controllable") and loops.
Once it is in that loop the modem never appears again in that boot, and no later
re-report recovers it (boot 1: 6 rounds, all accepted, no modem).

Reverted in `aabdf18`: `START=99` again, `HEAL_START=240`. A late worker that only acts
on a genuinely stuck boot cannot corrupt a healthy one.

## qmi-proxy: it dies, and it is allowed to

- procd instance after death: `running: false`, `exit_code 139` (SIGSEGV) on one boot,
  `exit_code 1` on another.
- Run by hand on the device: `Segmentation fault`, no output at all.
- `/proc/net/qrtr/ns` and `/var/run/qrtr*` do not exist on this image, so a proxy that
  expects a namespace file has nothing to attach to.
- The stock init used `respawn 3600 5 5`: five retries inside the window, then procd
  stops respawning and the service stays dead for the rest of the boot.

Changed in `12d23d3`: `respawn 3600 5 0` (retry 0 = unlimited) and the heal now
restarts a dead proxy each round. Neither can rescue a proxy that segfaults on every
start, which is why discovery must not depend on it — boot 3 shows it does not.

## Not yet explained

Why the proxy exits 1 on some boots and 139 on others, and whether MM's 2-second
`[modemNNN] SIM hot swap setup failed` loop (IDs 226→233 in one sample) is a symptom of
the dead proxy or of the kernel event replay. Boot 3 proves the loop can end on its own.
