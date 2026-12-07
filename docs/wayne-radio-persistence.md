# Wayne radio policy persistence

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

## Verification boundary (7 December 2026)

The live phone was reached over the bridge's USB route and observed on boot
`4639cb8f-d9cf-4458-b37d-d5d9e5a491ba`, with modem `online`, MM `connected`,
registration `home`, LTE access, and `network.wwan.auto=1`. Its old UCI contained
only `enabled`, `poll_interval`, and `allow_changes`, consistent with never
saving radio intent. No live RF setter, disconnect or reboot was issued by this
worker because concurrent workers were editing the shared checkout and the
exclusive device test window was not confirmed.

The proposed backend was staged separately under
`/tmp/wayne-radio-persist-61451b8270/`, hashed after transfer, compiled by the
phone's native ucode, and its existing parser/planner test returned:

```
PASS native ucode checks=21; sockets opened=0
```

This is native-language/parser evidence, **not** a completed radio reboot test.
The final gate remains: reserve one device writer; back up the live files and
UCI; install the committed helpers plus netifd hook; select a mask retaining the
serving LTE band and a supported mode; enable restore; reboot exactly once;
compare the new boot ID, saved UCI and MM readback, and require registration plus
successful native data connection. Do not repeat a failed reboot automatically.
