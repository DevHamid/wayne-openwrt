# Wayne bootloop: modem DIAG starvation — root-cause dive (2026-12-05)

> Follow-up (2026-12-06): read [the ownership/lifecycle audit](bootloop-diag-ownership-20261206.md) before acting on the ownership hypotheses below. The MD owner map is AP RAM reset at driver init, not NV/EFS; LSM_DEINIT-at-open schedules removal of the new client, and same-fd SWITCH retries are not idempotent. The historical conflicting PID still requires capture.

## Symptom
Phone bootloops at a deterministic **~67–87 s** after boot:
```
dog_hb.c:266  Task starvation: diag, ping: 4
→ Fatal error on the modem
→ modem SSR → subsystem_restart panic → watchdog reboot
```
16 starvation SFRs in pstore every cycle.

## What was RULED OUT (all reproduced on known-good images)
Flashing is **not** the fix. Reproduced the bootloop on the EXACT matched combo that ran
6+ min stable the same morning (boot `2fcad24b` + rootfs `6eef1e50`, SHA-verified):
- ❌ kernel version (known-good `40b02e98` loops too)
- ❌ rootfs / WLFW package (morning-stable rootfs loops too)
- ❌ DIAGD missing (it runs: `wayne-diagd` pid present, has `/dev/diag` open)
- ❌ competing `/dev/diag` consumer (only ONE opener: DIAGD itself)

## CONFIRMED root cause (kernel source + live verbose ioctl log)
`wayne-diagd` opens `/dev/diag`, then must claim the modem's DIAG via
`ioctl(DIAG_IOCTL_SWITCH_LOGGING)` with `peripheral_mask = DIAG_CON_MPSS (0x2)`,
`req_mode = MEMORY_DEVICE_MODE`. **That ioctl fails with EINVAL every boot:**
```
wayne-diagd: ioctl DIAG_IOCTL_SWITCH_LOGGING failed: Invalid argument (errno=22) — continuing
```
Because the switch never succeeds, DIAGD "drains" a channel that was never routed to
deliver the MODEM's diag → modem diag task has no consumer → buffers fill → watchdog
starves → fatal. The drain is real; it's draining the wrong (empty/unclaimed) stream.

Kernel path (source: `drivers/char/diag/diagchar_core.c` @ wks):
- `diag_switch_logging()` → peripheral_mask ok, device_mask ok, pd_mask==0, mode valid
- → `diag_md_session_check(proc, curr_mode, MEMORY_DEVICE_MODE, param, &do_switch)`
- → `change_mask = driver->md_session_mask[proc] & param->peripheral_mask`
- → `if (change_mask) { "Another MD Session owns a requested peripheral"; return -EINVAL; }`

So at SWITCH time, `driver->md_session_mask[proc]` already has the modem bit set —
**something already owns the modem md_session** when DIAGD asks for it.

## The open question (next session's single target)
Only one userspace opener exists (DIAGD). Two candidate explanations:
1. **Stale session from DIAGD's own prior instance** that was killed (procd restart /
   bootloop panic) before `diagchar_close → diag_remove_client_entry →
   diag_close_logging_process(pid)` fully tore down its md_session. If that cleanup is
   incomplete (or the panic kills DIAGD before close runs), the kernel keeps the modem
   marked owned. Reboot *should* reset it — verify whether md_session survives the warm
   ramoops reset or something re-registers it early in boot.
2. **An early-boot claimant** (kernel diag client, or a userspace process via a different
   entry like DCI) that grabs the modem peripheral before DIAGD's init runs, then DIAGD's
   request collides with it.

### Decisive next diagnostic (one clean cold boot, capture DIAGD -v + dmesg together)
- Flash DIAGD with `-v` enabled by default (or run the single instance verbose).
- On a COLD boot (full power-off → on, NOT a warm reboot), capture from t=0:
  `dmesg | grep -iE "diag|md_session|Another MD"` alongside the diagd stderr.
- The exact `diag_md_session_check` branch that returns EINVAL (stale-own vs
  another-session vs mux error) names the owner.
- If stale-own: fix = make DIAGD force-clear its own prior session at open
  (LSM_DEINIT matches by current tgid only — won't clear a DEAD pid's session; need a
  kernel-side fix or a pre-open sweep), OR fix `diag_close_logging_process` to fully
  release md_session on close.
- If early-claimant: find who and delay/serialize DIAGD after it.

## Fixes already committed this session
- `0507d5f` — DIAGD re-runs handshake on EINVAL read (fixes the *mask* EINVAL that fired
  at 10 s; mask EINVAL count went 16 → 0). Necessary but NOT sufficient — the
  SWITCH_LOGGING EINVAL is the remaining blocker.
- (uncommitted) `LSM_DEINIT` at open — note: matches by current tgid, will NOT clear a
  dead instance's stale session. Keep or drop after the cold-boot diagnostic above.

## Bottom line
The pocket-modem finish line is blocked by ONE precise thing: DIAGD cannot acquire the
modem's DIAG session (`SWITCH_LOGGING` → EINVAL, "Another MD Session owns"). Everything
else (LTE path, Wi-Fi bring-up, WebUI) is built and banked. This is a bounded,
kernel-diag-driver investigation — not more flashing.
