# Radio bootstrap links lost after config-preserving OTA

## Cause

The live beta8 boot (`616f9cd9-665d-4acd-9dbb-a0e56ffe62a6`) had the init
scripts but no radio-chain start links. Its UCI was not inhibiting boot:

- `wayne-modem.main.allow_boot=1`;
- `wayne-radio.main.enabled=1`, `allow_changes=0`, `reapply_boot=0`;
- no `/etc/config/wayne-wlan`, therefore no `main.autoload=0` override;
- no `armed`/`autoload` option in either modem or radio config.

`assemble-2410.py` created **only S links** for the bootstrap services; the 25
assembler calls this same assembly path. Each affected script also declares
`STOP`. The shipped `/etc/rc.common` `enabled()` requires both START and STOP
links. All 15 affected services in the released beta8 rootfs consequently
returned 1 from that exact predicate, despite having S links.

The shipped `/sbin/sysupgrade` `create_backup_archive()` calls `service enabled`
and appends `service disable` for failures to a generated
`/etc/uci-defaults/10_disable_services` member. Preserving `/etc` with `-c`
therefore preserves an erroneous *disable instruction*, not just the old rc.d
contents. Bootstrap extracts the new rootfs then the config archive. S10boot
sources the restored defaults; `disable()` removes both S/K links, and the
successfully applied defaults file is deleted. Merely restoring a sparse rc.d
archive would not delete extra packaged links.

The original consumed `10_disable_services` file was no longer available on the
live boot. Its production/removal path is verified from the actual shipped
scripts and reproduced offline, not claimed as a recovered historical file.
No repository uci-defaults script prunes these radio links; the only init UCI
gates are modem `allow_boot`, radio `enabled` and WLAN `autoload` (plus the
separate opt-in radio-policy boot restore). None removes rc.d links.

## Fix

- After all shared assembly/package steps, complete existing S-link enablement
  with each init script's declared K/STOP link. Do not enable services with no
  S link; in particular do not independently boot-enable ModemManager or UIM.
- Ship `11-wayne-radio-bootstrap`, after the legacy generated disable script,
  to enable the required radio/WLAN infrastructure once when the new image
  first boots. This also repairs upgrades from an already-broken beta8, whose
  outgoing backup will again mark missing-link services disabled. It does not
  start services, alter UCI, or run in the USB-rescue profile.
- Require complete enablement and the migration in the shared rootfs gate;
  run regressions in PR CI and shared 24/25 ROM assembly CI.

The migration deliberately restores infrastructure enablement for the listed
services rather than preserving their old `init.d ... disable` state. Use the
existing `allow_boot=0`, WLAN `autoload=0`, radio `enabled=0` and
`reapply_boot=0` gates for explicit opt-outs; their values are not overwritten.
DPM startup gating, declared shutdown order and bearer teardown are untouched.

## Verification boundary

`docs/evidence/radio-bootstrap-beta8.json` records a local repack of the actual
released beta8 rootfs with the shared assembler fix: 15 services, 30 S/K links,
all enabled predicates passing, and recovery after legacy disable actions.
The replay uses the released `rc.common` enable/disable/enabled functions
verbatim, executed by host POSIX sh with metadata from the released scripts;
it does not dispatch service start/procd or emulate a phone boot.
UCI bytes remain identical and independent ModemManager boot remains absent.
This is not a full newly assembled ROM/CI artifact or on-device qualification.
The phone was read only; no flash, reboot, service start or configuration write
was performed. The existing live boot remains broken until an authorized
recovery/deployment occurs.
