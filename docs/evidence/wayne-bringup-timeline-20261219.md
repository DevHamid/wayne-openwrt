# Modem bring-up timeline on `barbase6` — where the ~240 s actually goes

Date: 2026-12-19 (UTC, device local 20 Dec 03:35) · image `testbuild-25.12.1-barbase6`

## Measured stages (one boot, from `logread`)

| device time | uptime | event |
|---|---|---|
| 03:35:37 | ~75 s | `netifd: wwan: error: couldn't find the ModemManager process in the bus` → `Device not managed by ModemManager` (repeated 4× in 2 s) |
| 03:35:53 | ~91 s | first `ModemManager[...]: hotplug: add network interface …` — MM is running |
| 03:36:03 | ~101 s | `wayne-modem: stable DMS/NAS/UIM/WDA and bound UP IPA; allowing first MM probe` (gate passed) |
| 03:37:00 | ~158 s | `netifd: wwan: error: couldn't find modem` → `stopping network` (interface cycles down again) |
| ~03:37:50 | ~210 s | bearer up, `connected` with a default route |

So the 240 s is **not** the kernel and **not** our QMI gate doing slow work: once the modem answers, the
gate's four `qmicli` reads return `rc=0` in milliseconds (verified on device:
`--dms-get-operating-mode`, `--nas-get-serving-system`, `--uim-get-card-status`,
`--wda-get-data-format=ep-type=embedded,ep-iface-number=1` — all `rc=0`, sub-second).

The time goes to two waits that stack:

1. **The modem is not answerable over QMI until ~95 s uptime** (PIL firmware load + QRTR + QMI services).
   Nothing in user space can shorten that; it is the firmware boot.
2. **netifd starts probing the wwan interface at ~37 s**, long before that, and every failure puts the
   interface on a growing retry backoff. MM is not even running for the first attempts, so the first four
   errors are `couldn't find the ModemManager process in the bus`, then `couldn't find modem`, then the
   interface cycles `stopping network`. The bearer only lands when a retry happens to fall after MM has
   discovered the paired modem.

## Change made

`overlay-openwrt/usr/lib/wayne/wayne-modem-ready`: at the exact moment the `enable`/`preconnect` phase
confirms a stable paired modem, ask netifd for the interface once —
`ubus call network.interface.wwan up`. This is idempotent (a no-op while netifd already owns a live
attempt) and it does not remove the backoff fallback: if the call fails, netifd keeps retrying as today.
Expected effect: the interface comes up on the pairing event instead of after a backoff, i.e. bring-up
should land near the ~95-110 s firmware limit rather than ~240 s.

## How to verify (next image)

On the phone, after a clean boot:

```
logread | grep -E "wayne-modem|netifd: wwan" | cut -c1-120
```

Acceptance: `stable paired modem` and the bearer/`connected` line appear within the same few seconds,
with no `stopping network` cycle in between, and total time to `connected` is materially below 240 s.
`scripts/boot-timeline.sh` prints the same stages in uptime seconds for comparison across images.

## Caveat

Single boot, one image. The firmware-boot floor (~95 s) is the part that cannot be tuned; only the
netifd backoff is addressable, and it needs the next image to be measured.
