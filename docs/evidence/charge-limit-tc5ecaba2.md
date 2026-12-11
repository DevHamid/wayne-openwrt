# Charge-limit enable regression — t_c5ecaba2

## Scope and history

Code-level work only. The device is offline: no SSH/device contact, flash,
reboot, charger write, or physical battery-cycle validation was attempted.

The earlier silent-disabled form fix **was committed** as
`2c8650b7af26d8c09a5b9b73d3ad8c567b6b24b7` and is an ancestor of
`origin/main`. Its pristine-field synchronization and draft preservation remain
present. The later revert `2557188` reverted the foreign-current release change
`2a4b019`, not that LuCI fix. No release-ownership safety change is reinstated.

## Reproduced remaining failure

The production view can still accept an old status request after an Apply:

1. A poll starts while the saved policy is disabled.
2. A confirmed enable succeeds and the form rebases to enabled.
3. The older poll finishes and renders disabled into both status and pristine
   checkbox.
4. Applying again sends `enabled=false` and releases the owned inhibition.

The real production JS, executed in its DOM/RPC fixture, failed the new test
with `false !== true` at “a pre-apply status read must not undo a successful
enable”. This is a deterministic code-level reproduction, not proof that the
unreachable device took that historical sequence.

## Changes

- Tag status loads with an Apply generation; advance it before control and
  after successful control, rejecting polls from before/during the write.
- Reject a successful-looking control reply whose enabled/limit/hysteresis
  differs from the request, preserving the user's unsaved enable edit rather
  than displaying “disabled; its vote was released” as an enable success.
- After committing UCI, read all three settings with a fresh cursor and refuse
  a mismatch; sample using that verified cursor. A simulated silently dropped
  enable setting is rejected before any sysfs vote is cast.
- Keep the existing default-off policy, audited SMB2 gating, zero-current vote,
  owned journal, rollback, external-current protection, and hysteresis unchanged.
- Extend native fixtures for explicit enable at exactly 80%, repeated daemon
  samples retaining both restriction votes and original journal, and retry after
  a failed persistence readback. Existing 79/76 hold, 75 release and 80 re-engage
  assertions remain in the same suite.

## Verification commands

```
node scripts/test-charge-ui.cjs
UCODE=<host-built-ucode>/ucode python3 scripts/test-power-storage.py -v
python3 scripts/test-2410.py -v
git diff --check
```

Results: LuCI fixture passed; power/storage suite **3 passed, 0 skipped**,
including **95 native charge assertions and zero hardware writes**; assembly
suite **36 passed, 1 skipped** (ARM64 BusyBox/emulator unavailable); shell syntax
and `git diff --check` passed.

The native charge suite runs the production policy functions against in-memory
sysfs/UCI fixtures, with zero hardware writes. A negative control disabling the
new UCI readback check exits 254 at the dropped-enable assertion. The UI test
was observed failing before its stale-poll guard was added.

A native host interpreter was built in profile scratch from ucode revision
`1a3c98b8e6e2be0f0a3f5e95a356a0347819ee57`, using json-c revision
`114482c954c66b7d421b9cf27684f84b72964c9a`. This is not a claim of target
runtime equivalence; the existing ROM CI also executes the emitted fixture
with the packaged target ucode under QEMU.

Device policy, daemon liveness, and real SMB2 vote holding remain unobserved in
this task. A natural physical 80/75% charge/discharge cycle still requires the
device to return online.
