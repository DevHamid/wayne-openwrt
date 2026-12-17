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
