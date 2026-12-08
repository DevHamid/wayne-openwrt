# ae4fe74 OTA boot hang: offline findings

## Evidence boundary

No phone access, reboot, flash, or local firmware build was performed. The
reported USB descriptor establishes that the bootstrap reached gadget binding;
it does **not** identify the last bootstrap instruction. The same composite
helper is used by OpenWrt, so the descriptor alone does not prove that
`switch_root` was never attempted. There is no failing-boot console or stage log.

Published release: `testbuild-24.10.4-ota-config-ae4fe74`.
CI: https://github.com/DevHamid/wayne-openwrt/actions/runs/48086979381

- Repository head: `ae4fe74e41876da1b19c058e19938bccf6f4ab36`.
- Reused kernel run: `47671462352`, SHA
  `4969544590b49f2996c19cb4e4a4d00e95e2a47c` (from the run log).
- Community package run: `47987897198` (from the run log).
- Published boot SHA256:
  `c6c8af6642291fbb3b2097195c07dffdefe6fbec6bdf4ed3c0512f6cf3cdb126`.
- Published rootfs SHA256:
  `1aff23823718482621f6da81b058f4d3239b44158e7c6ec47588ebeb866ad3a0`.
- Android boot header and gzip/newc parsing found the embedded `/init`
  byte-identical to `overlay-system/init` at ae4fe74.
- The tar contains a regular executable `./sbin/init` (65801 bytes), a regular
  executable `./sbin/procd`, and the relative loader symlink
  `./lib/ld-musl-aarch64.so.1 -> libc.so` with executable `./lib/libc.so`.
  Thus the proposed absolute-init-symlink failure is not this artifact's issue.

## Ranked hypotheses (not a uniquely identified device cause)

All line references in this section are **ae4fe74**, not this branch's edited file.

1. An OTA operation fails and PID 1 intentionally remains in serial rescue,
   which does not provide DHCP/SSH. Lines 89-114 can abort before deletion;
   lines 118-124 and 128-142 can restore the old tree then intentionally stop.
   This is consistent with recovery by restoring only the previous boot image,
   but that observation cannot distinguish pre-delete failure from rollback.
   The missing artifact is the failed boot's console/stage output.
2. The whole-tree rollback backup at line 102 compresses **all** of SYSTEM,
   including `/wayne-ota/rootfs.tar.gz` (212822628 published bytes), the new boot
   image, and the full 64 MiB previous-boot backup. These are already staged
   separately. That adds avoidable compression time and tmpfs consumption before
   deletion. Resource exhaustion or a long backup is plausible, not measured.
3. A move or PID 1 handoff failure is effectively invisible to management.
   Line 156 moves `/dev`, while lines 157-161 still use old `/dev` paths.
   `bootstrap_fatal` at lines 23-30 also uses `/dev/console` and `/dev/ttyGS0`.
   After the move these paths no longer address devtmpfs; later fatal messages
   and the intended ACM rescue become unavailable. Line 165 replaces PID 1
   with BusyBox: an internal `switch_root` failure cannot return to that shell.
   The executable/existence checks at lines 128 and 150 do not test ELF loader
   dependencies. These are confirmed code defects, not proof they triggered.

The existing harness uses a shell-script init and an empty loader and extracts
only the staged-OTA block. Its success proves config preservation and injected
rollback behavior, not ARM ELF execution, mount moves, or actual `switch_root`.
The original extraction/verification rollback tar commands also ignore errors
(lines 122 and 131), so their messages can falsely claim restoration.

## Branch changes

- Preserve an open console descriptor across `/dev` relocation and select the
  relocated ACM node for serial rescue.
- Keep a RAM stage/error log and checkpoint it to SYSTEM's
  `/wayne-bootstrap.log`, including backup, extraction, validation and each
  mount move. Mirror again after tree replacement so deletion cannot discard
  the RAM history. Sync checkpoints before proceeding.
- Exclude staging from the rollback rootfs archive; the rootfs payload and old
  boot are already copied to RAM. This also avoids re-staging a failed OTA on
  rollback. Do not report a failed rollback tar or boot write as success.
- Execute only musl's `--list /sbin/init` inside a static-BusyBox chroot before
  accepting the new tree and again before handoff; this resolves dependencies
  without starting procd or mutating a running phone.
- Add failure-injection tests for rescue after `/dev` moves, persistent logging,
  loader rejection and rollback failure. Keep the PID-preserving exec test.
- CI uses the actual ARM64 bootstrap BusyBox to parse shell syntax and extract
  the real tarball, then QEMU/proot runs the real musl dependency check.

## Remaining safety boundary

This is instrumentation and hardening, **not a demonstrated device boot fix**.
RAM rollback remains vulnerable to power loss. Successful extraction removes
rollback archives before mount moves, as in the prior design. Serial rescue
is not ECM networking. Internal BusyBox `switch_root` failure and a successfully
exec'd init that later crashes still have no supervisor; shell `exec ... ||`
cannot solve that while preserving PID 1. A complete fail-open design needs a
reviewed static PID 1 handoff implementation or target-root trampoline, plus
specific boot tests. No such guarantee is made here. Do not deploy this branch
without explicit permission and a separate hardware qualification window.
