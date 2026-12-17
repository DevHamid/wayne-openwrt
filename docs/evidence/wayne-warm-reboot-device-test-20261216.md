# Wayne warm-reboot hang: on-device verification of the c60c27e fix kernel

**Date:** 17 Dec 2026 · **Device:** Mi 6X ("wayne") via devhamid PC bridge, USB-ECM management path.
**Kernel under test:** `4.19.325-LKGeek-devhamid-remastered` built **Tue Dec 15 19:30:07 UTC 2026**
(`ref=fix/ipa-ssr-panic` @ `c60c27e` = the non-fatal reboot Q6 cleanup; CI run 49626975796; kernel_sha256
86ab6759f11c023e9878de6bdbf08457a36ec77de800fb074b25cda0edbf0661). Confirmed from the on-device banner
(matches the CI build stamp) and from the persisted `meta.txt` of the previous boots.

**Method:** controlled warm `reboot` from the running system (not power cycle). A bridge-hosted poller sampled
the PC-side ECM interface (`/sys/class/net/enx*`) and attempted SSH to `root@192.168.1.1` every 5 s.
Pass = fresh boot (resetting uptime) with ECM carrier up and SSH reachable within 240 s.
Hard stop if ECM does not return within ~4 min; no recovery writes, no second reboot.

## Timeline (UTC)

| attempt | trigger | ECM drop | ECM re-enum | fresh boot reachable | verdict |
|---|---|---|---|---|---|
| 1 | 2026-12-17T04:12:34Z | – | t+34s (enx6a8b73583270 → enx2206e29cc25c) | t+48s uptime=23s, banner OK | **PASS** |
| 2 | 2026-12-17T04:15:52Z | t+24s | t+37s (enx2206e29cc25c → enx6e5a06c3eb5b) | never; carrier 0/down, SSH timeout | **HANG** |

Attempt 2 poller final: `RESULT=HANG elapsed=245s`. Post-window re-probe (still > window): ECM `enx6e5a06c3eb5b`
carrier=0 operstate=down; SSH to `192.168.1.1` `Connection timed out`. Device remained hung and required manual
operator power-cycle recovery. ACM console (/dev/ttyACM0) returned EAGAIN (silent) throughout the hang — the hung
boot prints nothing post-gadget-enumeration.

## Conclusion

**The warm-reboot hang persists on the fix build.** It is not 3/3 clean; it reproduced on 1 of 2 completed
attempts (attempt 2). The `c60c27e` non-fatal reboot notifier did **not** eliminate the warm boot-logo/ECM hang.
Attempt 3 was not run because the device was left hung by attempt 2 and per the hard-stop rule must be recovered
by the operator (physical power-cycle), not re-rebooted by the agent.

## Discriminating detail already on record

- The fix notifier is live and fires cleanly on warm reset: pre-reset console on all three earlier 16-Dec captures
  shows `ipa ipa_reboot_notifier_call:2149 system reboot: cleaning Q6 IPA state before warm reset` followed by
  `PMIC@SID2: configuring PON for reset`. So the reset path runs; the hang is downstream in the warm-state
  reinitialization, consistent with the earlier source hypothesis (stale IPA/Q6/BAM or DWC3/DBM/PHY session) —
  the notifier cleans Q6 but does not tear down the DWC3/DBM gadget session the hang signature points at.
- Separate, non-hang residual: a runtime IPA QMI handshake timeout (`qmi_init_modem_send_sync_msg:437 QMI send
  Req 33 failed rc=-110`) in `ipa_q6_clnt_svc_arrive` during a modem PD crash still panics via `ipa_assert` →
  `Kernel BUG` (`pc: ipa_assert+0x14/0x20`, `Workqueue: clnt_req ipa_q6_clnt_svc_arrive`) — captured in
  `/wayne-last-crash/dmesg-ramoops-0` and `/wayne-state/crash/*` from 16-Dec boots. This is a *distinct* fault
  path (modem SSR/diag, not the warm-reboot hang) and was NOT re-tested here.

## Status

- Evidence file `wayne-ipa-ssr-panic-and-warm-reset-20261215.md` updated to reflect the device test.
- Device left hung by attempt 2 → **operator recovery required** (physical power-cycle). No recovery writes made.
- Accept/reject: the fix does not meet the 3/3 warm-reboot pass bar. Recommend re-scoping the warm-reboot
  root/cause toward the DWC3/DBM/PHY gadget session teardown (the ECM-half-configures signature) rather than the
  (already-implemented) IPA Q6 notifier.
