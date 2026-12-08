# OTA early-boot offline comparison (2026-12-08)

## Scope and result

No phone command, flash, reboot or local build was performed. The bridge was
used only to read `~/wayne-ota-config-ae4fe74/boot.before.img`; the failing image
was downloaded from the existing public release. Full hashes and the repeatable
comparison are in [ota-earlyboot-comparison.json](ota-earlyboot-comparison.json).

**The differing kernel hypothesis is ruled out for these two artifacts.** The
kernel+DTB, decompressed kernel, embedded config, DTBs, cmdline, load addresses,
page size and boot-header version are identical. Only `/init` differs among the
35 ramdisk entries (content, mode and symlink target comparison). The static
BusyBox interpreter and gadget helper are identical. All 35 entries retain
uid/gid 0:0, mode and link count; inode number, mtime and archive device-major
metadata differ for all 35 (build-host/archive metadata, not new file payloads).
Both Android header IDs validate. The only differing header bytes are ramdisk
size (offsets 16–17) and its normal dependent SHA1 ID (576–595).

The old backup is a full 67,108,864-byte partition read, not a minimal image.
Both images' page-aligned payload ends are 15,540,224. The old backup has
9,727,859 nonzero trailing bytes after this offset (last at 25,298,896); no AVB0
or AVBf magic was found there. These are outside the declared v0 payload, not
additional loaded ramdisk. Their provenance is unknown; do not claim whole
partition equivalence from payload equivalence.

| Component | Known good | Failing 1be1d1e |
| --- | ---: | ---: |
| kernel+appended DTBs | 14,868,202 bytes | identical |
| decompressed kernel | 34,054,160 bytes | identical |
| appended DTBs | 683,290 bytes (341,551 + 341,739) | identical |
| compressed ramdisk | 664,233 bytes | 664,857 bytes (+624) |
| uncompressed newc | 1,133,056 bytes | 1,135,616 bytes (+2,560) |
| `/init` | 7,552 bytes | 10,038 bytes |

Failing provenance: ROM run [48121318987](https://github.com/DevHamid/wayne-openwrt/actions/runs/48121318987)
was built from ROM commit `1be1d1eca372b21eb3924ad06f213db0a02a59e0`,
reusing kernel run [47671462352](https://github.com/DevHamid/wayne-openwrt/actions/runs/47671462352)
at wrapper commit `4969544590b49f2996c19cb4e4a4d00e95e2a47c`.
The run's source metadata identifies `adios-wayne` at kernel commit
`f6721685969a5ee5210ff8630821d9441a6e5be0`, KernelSU
`516d3e87fbc986ccefdde2c2765f1700612441a9`, with the CI IPA-v2 parent patch.
The embedded kernel build string is 4.19.325-LKGeek-devhamid-remastered,
ZyC clang/LLD 16.0.6, built 2026-12-06 16:15:59 UTC. The good image's source
run is not independently established, but its kernel bytes prove equality.

## Ranked, falsifiable explanation

1. **Fatal early userspace console redirection (strongest).** The new init adds
   `exec 3<>/dev/console` before its first echo, proc/sys mounts and USB setup.
   The exact embedded config disables VT, SERIAL_MSM, SERIAL_MSM_GENI and
   PSTORE; SERIAL_MSM_HS and TTY_PRINTK do not register a console provider in
   this source. In kernel `drivers/tty/tty_io.c`, `tty_lookup_driver()` returns
   ENODEV for major 5/minor 1 if `console_device()` supplies no TTY driver.
   The old ordinary `echo > /dev/console` can fail and continue. A failed
   redirection on ash's special `exec` builtin instead terminates the shell;
   when that shell is PID 1 the kernel panics. This explains no gadget and no
   SYSTEM log. A missing-console injection reproduces the shell termination
   offline; it does NOT reproduce a physical ENODEV or prove the phone panic.
   The new branch removes that console dependency, retains a safe `/dev/null`
   fallback descriptor, and sends stage messages to `/dev/kmsg`.
2. **Another new `/init` fault before SYSTEM mount.** No persistent log is
   copied until SYSTEM is mounted. USB is configured before that. Therefore
   absence of `/wayne-bootstrap.log` does not prove the first line never ran.
   Configfs/UDC or proc/sys setup could fail before persistence, but their
   helper/interpreter/kernel bytes are unchanged. The first kmsg checkpoint
   and ramoops console discriminate this path from kernel-before-init failure.
3. **Boot container/ramdisk corruption or a bootloader-dependent layout edge.**
   Both gzip streams and Android IDs validate; every non-init ramdisk entry
   matches, and both logical payloads have the same aligned end. The ramdisk
   grows only 624 compressed bytes, not a plausible large memory regression.
   Header/cmdline/DTB or a different compiled kernel is not an explanatory
   difference here. Runtime bootloader modifications remain unobserved.

`CONFIG_PSTORE=n` is an observability defect in BOTH images, not a new cause
of the failing boot. Likewise both disable DEVTMPFS: the bootstrap's initial
mount was already best-effort, and it explicitly creates null/console nodes.

## Diagnostic implementation

- Enable built-in `PSTORE`, `PSTORE_RAM`, `PSTORE_CONSOLE`, `PSTORE_PMSG` in the
  ROM kernel fragment. No new memory address, DT layout or boot cmdline is
  invented. Both extracted DTBs already contain enabled
  `/reserved-memory/ramoops`, `compatible = "removed-dma-pool", "ramoops"`,
  no-map, `reg = <0 0xa0000000 0 0x400000>`, record and console sizes 0x80000,
  pmsg size 0x40000, max-reason 4. The exact kernel's `drivers/of/platform.c`
  explicitly creates reserved-memory ramoops devices; `fs/pstore/ram.c`
  matches the compatible. Reuse the existing reservation unchanged.
- Emit an init-entry `/dev/kmsg` marker before proc/sys and gadget setup;
  mirror later `bootstrap_log` messages into kmsg at priority 3 so the existing
  DT `quiet` does not suppress these diagnostic markers. PSTORE_CONSOLE captures
  console output without userspace opening `/dev/console`.
- Keep synchronous ACM+ECM at the first configfs-capable point after proc/sys
  and RAM tmpfs, before devpts, pstore filesystem mounting, partition lookup,
  SYSTEM mount, OTA inspection or extraction. It no longer has the fatal
  console `exec` in front of it. Do not bind g_serial alongside configfs.
- Mount pstore only to expose prior records; never unlink or clear them.
- Gate the **resolved** compile config, not merely the fragment. The split
  ROM workflow also rejects a reused kernel lacking the built-in options;
  reusing historical run 47671462352 would not enable pstore.
- Add missing-console regression and old-vs-new special-builtin negative
  control. CI runs these with host sh and static AArch64 BusyBox under QEMU.

## Non-UART recovery path (proposal; not executed)

After separate authorization for a future device trial, use a warm transition
to a recovery kernel that has built-in pstore/ramoops and the SAME reservation
and record layout. Via recovery adb, mount pstore if needed, list and **pull**
`/sys/fs/pstore/` immediately; do not delete records, intentionally panic,
automatically reboot or boot repeatedly first. Check `dmesg-ramoops-*` for
`Attempted to kill init` / `Requested init /init failed` and `console-ramoops-*`
for the init-entry checkpoint. Store the full files, not only grep output.

Recovery support/retention has not been checked. The known-good OpenWrt
kernel has pstore disabled and cannot serve as a pstore reader. A recovery
without the driver, with a changed record layout, or that reuses this RAM may
show nothing or destroy the evidence. A cold power cycle may lose it. A hard
lock before ramoops probe is not captured; even after probe a hard lock may
have only the last console tail, no panic record. DT `quiet` can suppress
routine console lines, while panic dmesg dumping can retain more of the ring.
USB cannot diagnose execution before the UDC driver starts.

A future minimal control should combine the same diagnostic kernel with a tiny
USB-shell initramfs that never mounts SYSTEM. **Do not use the existing
`debug-boot.img` unchanged as a clean control:** `overlay-debug/init` also has
an unconditional `exec >/dev/console` before USB, so it shares the suspected
failure mode. Remove that dependency before using it. An init-only repack
with the exact good kernel is a cleaner first bisect than changing kernel and
userspace together. Neither control was built locally or booted here.

## Reproduction and evidence limits

```
python3 scripts/inspect-boot-offline.py boot.before.img rom-boot.img
sh -n overlay-system/init
python3 scripts/test-bootstrap-diagnostics.py -v
sh scripts/test-ota.sh
python3 scripts/test-2410.py -v
python3 scripts/test-upgrade.py -v
sh scripts/test-usb-gadget-bringup.sh
```

The host missing-console regression was observed failing on 1be1d1e (exit 2,
no gadget marker) and passing after removal of the console dependency. These
are offline script contracts, not a device boot pass or a confirmed panic
trace. The implementation is diagnostic plus a targeted likely fix; the
physical root cause is not claimed as definitively observed.
