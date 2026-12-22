# `barbase6` — 8 connected-state reboots, 0 hangs

Date: 2026-12-19 (UTC) · image `testbuild-25.12.1-barbase6`, run `50528637835`,
kernel `50525437723` (`wayne/bar-base` @ `2efa1f38f`), sha256 `c4b6dbad0eb5cfaf74fd7e2757222c116be44652f18efa967a333044adc9b98c`.
Machine record: `barbase6-reboot-hang-test.json` (this directory).

## Result

Eight reboots, each issued **only after the phone reported `connected` with a default route** — the exact
condition that hangs the newest base — and every one came back:

| # | pre-reboot | result |
|---|---|---|
| 1 | connected, 1 route | returned, uptime 84 s |
| 2 | connected, 1 route | returned, uptime 84 s (modem `registered` by then) |
| 3 | connected, 1 route | returned, uptime 84 s — modem **`connected` with route at 84 s** |
| 4 | connected, 1 route | returned, uptime 84 s |
| 5 | connected, 1 route | returned, uptime 84 s |
| 6 | connected, 1 route | returned, uptime 84 s |
| 7 | connected, 1 route | returned, uptime 84 s (modem `connected` again) |
| 8 | connected, 1 route | returned, uptime 84 s |

**8/8 returned, 0 hangs.** With the install reboot that is **9 consecutive boots with no hang** on this
image, and 15 consecutive clean boots on the base family counting the `barbase1` series (6/6).

## What it also shows

Bring-up is not inherently slow on this base: reboot 3 was already `connected` with a default route at
84 s uptime, and reboot 7 repeated it. The ~240 s case is the discovery race (netifd probing `wwan` before
MM exists, then backoff), not the kernel and not the firmware alone — see
`wayne-bringup-timeline-20261219.md`. Several boots here came back with no modem object yet at 84 s and
were recovered by the next attempt; that is the failure mode `wayne-modem-heal` now addresses in `barbase7`.

## Caveat

The pre-reboot gate makes every reboot a "modem was working, then rebooted" case, which is the case that
used to hang — but 8 is still a sample, and the owner has previously seen a hang after 9 clean reboots.
`barbase7` carries two behavioural changes (pairing-time `ifup`, the heal worker) and therefore needs its
own series; this record does not transfer to it.
