# Warm-reboot hang confirmation — t_5d90c78f (17 Dec 2026)

**Task:** t_5d90c78f — verify warm-reboot boot-logo hang on `build-all-rekernel`, root-cause if it persists.

**Status of premise:** MOOT. Parent t_942d0328 was closed SUPERSEDED — the audit proved
`DevHamid/LKGeek_sdm660 build-all-rekernel @a1e6b3a` is a stale ancestor of the base wayne already runs
(compare a1e6b3a...4ab331b: ahead 182, behind 0); it lacks `drivers/soc/qcom/modem-boot.c` and the IPA
warm-reset cleanup. No rebase, no build, no partition writes occurred. There is **no new kernel artifact** to
verify. The kernel actually flashed and under test is the current base lineage (the `c60c27e` non-fatal reboot
cleanup, CI run 49626975796).

## Device state observed (this run, 04:25–04:29 UTC)

The phone was found already in the documented warm-reboot-hang signature:

- USB composite gadget enumerated: `2-1.2.1` "Wayne M5 / Xiaomi" (1d6b:0104), bConfigurationValue=1,
  interfaces 0–3 bound (`cdc_acm` ×2, `cdc_ether` ×2).
- ACM console `/dev/ttyACM0` present but silent (EAGAIN/0 bytes read) throughout.
- ECM interface `enx6e5a06c3eb5b` bound but **carrier=0, operstate=down** (NO-CARRIER).
- SSH to `root@192.168.1.1` via ECM: `Connection timed out` every probe.
- No alternative control path reachable (LAN responder 192.168.8.206 pings but refuses SSH/HTTP; no
  tailscale route to phone).

This matches the prior device test's attempt-2 HANG exactly (see `wayne-warm-reboot-device-test-20261216.md`).

## Prior device test on the same fix kernel (evidence commit 4ee18fd, 04:22Z)

The c60c27e fix kernel was hardware warm-reboot tested on 16–17 Dec:
- Attempt 1: PASS (ECM re-enum t+34s, fresh boot reachable t+48s).
- Attempt 2: **HANG** — ECM drop t+24s, re-enum t+37s, never reachable; poller RESULT=HANG elapsed=245s;
  device left hung, required manual operator power-cycle recovery. Console silent post-gadget-enum.
- Conclusion on record: the warm-reboot hang **persists on the fix build — 1 of 2 attempts failed**, so the
  3/3 pass bar is not met. The non-fatal notifier fires cleanly on warm reset (`system reboot: cleaning Q6
  IPA state before warm reset` → `PMIC@SID2: configuring PON for reset`), so the hang is downstream in warm-state
  reinitialization — the ECM-half-configures signature points at DWC3/DBM/PHY gadget session teardown, not the
  IPA Q6 notifier.

## This run's conclusion

- The device is **currently hung** in the warm-reboot state and is unreachable >16 min (hard-stop threshold
  is ~4 min). Operator physical power-cycle recovery is required before any further device testing.
- The warm-reboot verification on the currently-flashed fix kernel is already on record: **1/2 HANG, not
  3/3**. The premise of testing `build-all-rekernel` is void (superseded parent; no artifact).
- Pstore/crashlog (`/wayne-state/crash/`, `/wayne-last-crash/`) cannot be captured from this host because the
  device is unreachable; capture requires the device to come back up (operator recovery) and is not possible
  from the bridge while it is hung.
- No recovery writes, no second reboot, no reflash were performed. Device left as found.
