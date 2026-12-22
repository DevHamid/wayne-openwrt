# Wayne radio policy persistence

## Latest acceptance: PASS (8 December 2026)

Exactly one newly authorized controlled reboot verified the installed deferred
restore implementation with **both** distinct settings: bands
`eutran-1|eutran-3|eutran-8` and
`allowed: 2g, 4g; preferred: 4g`. Live MM readback matched before and after;
the boot ID changed, native WWAN connected on home LTE, and the Wi-Fi AP was
`ENABLED`. The boot outcome was `ok=true`, `applied=true`, `verified=true`:
`Saved policy restored and registration verified`.

The helper now retries only explicit no-RF-write readiness deferrals, releasing
its shared lock between polls. It does not retry failed/uncertain setters or
active-bearer skips. The bound is 90 iterations with two-second sleeps plus
command time, not a strict 120-second wall-clock deadline. The GSM-defer branch
is covered by offline tests; the successful live boot did not log that branch.

Everyday full-band/default-mode settings were restored and verified connected
on LTE afterward; saved policy was cleared, automatic restore and live radio
writes were disarmed. No second reboot, flash, recovery or userdata write was
performed. [Sanitized before/after, policy, boot outcome and cleanup evidence](evidence/wayne-radio-single-reboot-20261208.json).
This is installed-helper qualification, not clean-flash or modem NV proof.

## Earlier acceptance: FAIL before the deferred readiness fix (8 December 2026)

The earlier combined band/mode case was **not reboot-qualified**. With verified live
bands `eutran-1|eutran-3`, mode `3g|4g;4g`, and `reapply_boot=1`, exactly one
controlled reboot preserved UCI but lost both live selections. The native
pre-connect hook ran and failed closed because initial registration reported
GSM: `Boot re-apply skipped: saved mode excludes current access technology or access is unknown`.
At uptime 130 seconds the modem was connected/home on LTE B1, using its full
default band mask and `allowed: 2g, 3g, 4g; preferred: 4g`. The earlier helper
did not make a second attempt when LTE became ready after the skipped
pre-connect hook.

Original live bands/mode were verified restored, the test policy cleared, and
`reapply_boot=0` / `allow_changes=0` read back. No second reboot, manual hook
retry, safety-guard bypass, or connected-bearer RF write was attempted.
The earlier band-only pass below is historical, not proof of this case.
[Exact before/after, changed boot IDs, saved policy and native logs](evidence/wayne-radio-persistence-20261208-fail.txt).

## Scope and root cause

The original `wayne-radio.uc` band/mode setter applied one ModemManager request
and checked readback, but committed only `main.allow_changes` (the permission
switch), not the selected bands or mode. There was no boot restore service.
In addition, the installed `/lib/netifd/proto/modemmanager.sh` sets the allowed
mode to `any` when no native `allowedmode` is configured, before registration
and `--simple-connect`. Saving UCI without ordering restore after this step
would still lose the selected mode.

Band masks and allowed/preferred modes are treated as potentially modem-volatile;
UCI is the durable source of intent, rather than relying on modem NV storage.
A controlled power-cycle comparison of the modem's own persistence remains
unverified. Do not describe every setting as inherently volatile without that
comparison.

Exact EARFCN/PCI/cell lock remains disabled: this tree has no qualified setter.
Band selection restricts a frequency range, not a particular carrier or cell.
There is therefore no supported exact-cell setting to save or replay. SIM
switching is a separate open qualification task and is not changed here.

## Implemented contract

- A successful live band/mode action commits its readback-verified value to
  `wayne-radio.policy.bands` or `.mode`, creating the named section on upgraded
  devices. A rejected/mismatched/uncertain request is not saved. Commit failure
  is returned to LuCI instead of reporting durable success.
- The Radio page shows saved intent, last boot outcome, **Enable/Disable boot
  re-apply**, and **Clear saved policy**. Restore is opt-in (`reapply_boot=0`
  initially); merely arming live writes does not enable unattended writes.
- ROM assembly patches native netifd immediately after its mode/registration
  steps and before bearer connect. The hook is synchronous and best effort;
  failure never prevents the native connection attempt. The patch is
  idempotent and rejects an unknown upstream anchor rather than guessing.
- The S99 `wayne-radio-boot` procd service is a non-respawning fallback when
  `network.wwan` autoconnect is off. It does not block global system startup.
  DPM/UIM/MM startup ordering and all Wi-Fi/thermal code remain unchanged.
- The helper shares the existing collector/live-control flock, waits for a
  registered modem, and never tears down a bearer. Already-matching settings
  require no setter; a connected modem needing changes is skipped.
- Before any restore, the modem must advertise the requested values, the mask
  must include the measured serving band, and the mode must retain the current
  access technology. Unknown RF/access information is fail-closed. These guards
  deliberately prefer connectivity over imposing an old lock after travel.
- Before RF writes, restore commits `reapply_boot=0` as an interruption latch.
  Allowed and preferred mode are one MM request, not two independent setters.
  The requested values and registration must then remain correct for five
  two-second samples. Only success re-arms restore.
- Failure attempts the captured previous policy once, in reverse order, and
  leaves restore disabled. No reset, MM restart, reconnect loop or reboot is
  used. Rollback acknowledgement is not presented as verified registration.

## Recovery

From USB SSH, `uci set wayne-radio.main.reapply_boot=0; uci commit wayne-radio`
disables automatic restoration without changing the current RF configuration.
The UI's Disable/Clear controls do the same intent-level recovery. Use the
existing explicit live controls to apply a known-safe policy while disconnected;
do not add automatic modem resets or repeated reboot producers.

## Verification (7 December 2026, on device)

The persistence and guarded boot re-apply path is **verified on the live phone**
across a real reboot.

- The committed helper (`wayne-radio-boot`), `wayne-radio.uc`, Radio page and the
  netifd pre-connect hook were installed on the running device (the CI image
  build was unavailable; see the assembly note below).
- A band policy retaining the measured serving band (`eutran-1`, Telkomsel B1)
  and dropping the non-serving `eutran-41` was stored in `wayne-radio.policy`
  with `reapply_boot=1`, then the device was rebooted once.
- After the reboot the modem re-registered on LTE band 1 (`registration: home`,
  operator TELKOMSEL) with the native data bearer up, and the live ModemManager
  band mask matched the saved policy: `eutran-41` was absent and `eutran-1`
  retained. `boot-apply.json` reported
  `{"ok": true, "applied": true, "verified": true, "detail": "Saved policy restored and registration verified"}`.
  `reapply_boot` re-armed to `1` only after sustained registration.
- The device was then returned to the shipped default (`reapply_boot=0`, saved
  policy cleared) so no standing band lock is left on the user's modem.

Two boot-race defects were found and fixed during this verification; both made
the restore silently do nothing at boot while leaving the source tests green:

1. **BusyBox `flock` has no `-w`.** The helper used `flock -w 30`, which on the
   device's BusyBox dies with a usage error before `boot_apply` runs. It now
   polls a non-blocking `flock -n` on a dedicated file descriptor for a bounded
   wait. Guarded by a regression test that rejects `flock -w`.
2. **`--nas-get-rf-band-info` returns an empty list early in boot.** The
   serving-band safety guard read no active band class in the first seconds
   after registration and failed closed, skipping the restore every boot. The
   query is now polled briefly so the guard decides on real RF information; a
   genuine QMI error still fails closed immediately.

The mechanism that survives the reboot is the UCI-backed intent plus the
guarded boot re-apply, not modem NV storage. Whether the modem itself retains a
band/mode across a controlled power-cycle remains unverified and is not claimed.

### Build note

The live device was verified by installing the committed helpers plus the netifd
pre-connect hook onto the running 24.10.4 image, because the CI image build was
failing for an unrelated reason (`Package not found in any feed: uci-firewall`
during rootfs assembly). That assembly break is separate from this fix and
blocks producing a flashable image containing this commit; the on-device result
above was obtained with the exact committed file contents (hashes matched after
transfer) and the device's native ucode compiler.
