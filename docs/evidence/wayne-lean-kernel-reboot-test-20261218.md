# Lean kernel (`wayne/lean-minimal`) — 3-reboot device test

Date: 2026-12-17/18 (UTC) · Device: Mi 6X / wayne (sdm660, vendor 4.19) · Image: `testbuild-25.12.1-lean1`

## What was tested

Kernel branch `DevHamid/LKGeek_sdm660:wayne/lean-minimal` @ `6843eedc873fa960d2c8178bcf8a4ff340fd077b`
(6 commits off `build-all-rekernel` @ `a1e6b3a`), built into a 25.12.1 ROM:

- ROM workflow run `50138213200` — **success** (25.12.1 split ROM)
- Kernel artifact run `50133578253` (lean build; the worker's own first green run was `50133183450`, same branch)
- Image verified on device: `wayne-build.json` → `source_run: 50133578253`, `kernel_source: ref=wayne/lean-minimal`, `uname -r` =
  `4.19.325-LKGeek-perf-devhamid` (older base banner; current base prints `…-devhamid-remastered`)
- `wayne-sysupgrade.bin` sha256 `779c6644f807204288569887d0b3e4ba266cfcdd295a77b716e658e5f6f53247` (227,475,167 B)

Ported into the lean base: `modem-boot.c` + `CONFIG_QCOM_MODEM_BOOT=m`, IPA v2 rmnet `SET_NETDEV_DEV`,
`module_assert_mutex()`, WLED module guard, Kconfig source-order preservation.

Deliberately absent (the point of the experiment): `ipa_reboot_notifier_call` + its
`register_reboot_notifier()` (`ipa.c:2139` in current base), `ipa_q6_pre_shutdown_cleanup(true)`,
IPA v2 open-path cleanup (`rmnet_ipa.c:2376`), `qcom,force-warm-reboot` (`sdm660.dtsi:522`).

Install path: host download → phone `/tmp/wlean.bin` → `sysupgrade --test` rc=0 → `sysupgrade /tmp/wlean.bin`
(config kept). Device went down at 21:28 UTC and returned via USB-ECM with `source_run 50133578253`.

## Result: 3 plain software reboots, 3 clean returns

| # | Reboot issued (UTC) | USB-ECM + SSH back | uptime at check | mmcli state | default routes |
|---|---|---|---|---|---|
| 1 | 21:37:48 | ~21:39:50 | 113 s | `connected` (after ~7 min bring-up) | 1 |
| 2 | 21:45:48 | ~21:47:41 | 105 s | `connected` (Modem/166) | 1 |
| 3 | 22:12:43 | ~22:14:37 | 104 s | `connected` | 1 |

- **No hang on any of the three reboots.** Each returned the management link in ~2 minutes and the modem
  reached `modem.generic.state = connected` with a default route.
- Data path verified on boot 3: `rmnet_data0` got `10.96.169.9/30`, DNS resolved via the mobile path
  (`nslookup openwrt.org` returned an address). ICMP to 1.1.1.1 is 100% loss — carrier-side filtering, not a
  route failure (a `default` route via `rmnet_data0` exists).
- Modem bring-up is **slower** on the lean base than on the current base: modem subsystem online at ~27 s
  (boot 2) / ~117 s (boot 1), ModemManager reporting the modem at ~300–450 s uptime; `mm-netport` logged
  `both-port pairing not confirmed; retrying…` for 4–5 attempts before pairing. It always recovered without a
  reboot, so this is a latency difference, not a failure.

## What this means

The warm-reboot hang the owner reported (`Hung still persist`) **did not reproduce in 3/3 plain reboots on the
`build-all-rekernel`-derived lean kernel**, whereas it was reproduced repeatedly on the current base
(`feat/le9uo-switch-zstd` + `fix/ipa-ssr-panic`, i.e. the 182 later commits). That points the suspect at
something in the later base rather than at the old kernel, and it makes the excluded block
(`ipa_reboot_notifier_call` / `ipa_q6_pre_shutdown_cleanup` / `qcom,force-warm-reboot`) the prime candidate.

Caveat: 3 clean reboots is a small sample for an intermittent hang; it does not by itself prove the lean base is
hang-free, only that the hang failed to appear in this window.

## Next experiment suggested by this result

Take the lean branch and add back **only** `ipa_reboot_notifier_call` + its `register_reboot_notifier()` (one
commit), build and reboot 3+ times. If the hang reappears, that notifier is the cause and can be fixed or
removed in the current base instead of switching bases entirely.

## Follow-up: connected-state reboots and a control on the latest base

The first 3-reboot run rebooted right after boot (modem not yet up). A second pass
(`WAIT_CONNECTED=1`, script `scripts/reboot-hang-test.sh`) reboots only after
`modem.generic.state = connected` with a default route:

- `notif1` (lean + IPA reboot notifier), 3 reboots: **3/3 returned**, all clean
  (`pre-reboot N: modem=connected routes=1` before each).
- `beta26` (latest base, kernel `debug/reboot-memcg-nowb-e12` = `feat/le9uo-switch-zstd`
  @4ab331b + `2c84eeb9` + `3dd7f1a6` + `f5a080ed`), same test: **hung on reboot 1**
  (no SSH within 300 s, USB console silent, ECM `carrier=0`). The owner force-rebooted
  into recovery. No pstore/ramoops record survived the hang (`/sys/fs/pstore` empty
  after the forced reboot), so the hang leaves no log.

Tally: old base (`lean-minimal`/`notif1`) 9 reboots / 0 hangs; latest base 1 reboot / 1 hang.

The phone was then returned to `notif1` and the modem came up connected with a route.

Reading: the hang needs something that is in the latest base but not in the lean base.
The IPA reboot notifier alone is NOT sufficient (notif1 has it and never hung), so the
suspect is elsewhere among the ~176 later commits (or the memcg rung). A next bisect step
would build a kernel between the two bases, but the owner's preference is to keep the
lean base and not port the developer's newer commits.

## mux1: lean + notifier + mux-registration fix

Branch `wayne/lean-plus-notifier-mux` (772202ee + cherry-picked `3780d6ec`
"fix(ipa): keep mux interface registration across parent close"), kernel build
`50203397285` green, ROM `testbuild-25.12.1-mux1` (run `50207509975`),
`wayne-sysupgrade.bin` sha256
`085ba01be910a41fe2ceabae614b5556d26358515d6f9fe47640d062315f9e12`.

Device results:

- Modem reached `connected` with a default route at **uptime 241 s** on first
  boot (previous lean builds: ~300–450 s). Single sample, so this is a hint,
  not proof of an improvement.
- Connected-state reboot test: **3/3 returned**, reboot 2 even came back with
  the modem already `connected` and a route at 84 s uptime.

Tally for the old-base family (`lean-minimal`, `notif1`, `mux1`): **15 reboots,
0 hangs**. Latest base (`beta26`): 1 reboot, 1 hang.

## Tried and reverted: faster net-port re-reporting

Hypothesis: `mm-netport-replay` reports the rmnet_ipa0 add event only once per
60 s window, which could cost minutes. Changed it to re-report every 10 s
(backup kept on device). Result on `mux1`: **worse** -- two boots never paired
at all (modem absent at the 900 s cap, no route), vs 155-552 s before. The
original comment about a discovery storm was right. The file was restored from
the backup and the phone rebooted back to `connected` at 285 s uptime.

So the bring-up delay is NOT caused by the once-per-window report; leave that
pacing alone.

## Tried and reverted: require the qmi-proxy path in the boot gate

After seeing ModemManager cycle modem429..modem438 in a minute ("qrtr0 no longer
controllable", "Couldn't peek QMI port"), the gate was changed on-device to also
require `qmicli -p -d qrtr://0 --dms-get-operating-mode` (the same proxy path MM
uses) before releasing the first MM probe. Two boots: one still never paired
(917 s, no modem), one connected at 275 s. No measurable gain, so the change was
reverted from the backup.

## The real bring-up problem: intermittent total pairing failure

Across 9 measured boots on the lean base: 122, 155, 186, 187, 241, 275, 285,
552 s when it works, and 3 boots where the modem never paired at all within
900 s (a reboot fixes it). So it is not "slow bring-up" but "sometimes no
bring-up": roughly one boot in three.

## Follow-up samples: the slow/failed boots did not reproduce

With ModemManager running at debug level (log kept on the device, then removed)
six more boots connected at 63, 64, 78, 82, 82 and 96 s, with zero QMI peek
errors in the log. So bring-up is bimodal: usually ~1-1.5 min, occasionally
2-9 min or a failed pairing. No debug evidence of the failure was captured
because it did not happen in these six boots. Debug logging was reverted to the
stock wrapper afterwards.
