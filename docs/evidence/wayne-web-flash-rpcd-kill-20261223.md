# LuCI "Flash image" aborted by rpcd: detached launcher fix (2026-12-23)

Report: after Continue on the LuCI *Flash image?* dialog (217.02 MiB, MD5
`379ff4c03608800ed7c6d9270d93907f`) the page stayed on *Flashing...* and a
refresh showed the old firmware. Nothing was written to boot or system.

## Root cause (measured on the device, not inferred)

LuCI's `view/system/flash.js` starts the install with
`fs.exec('/sbin/sysupgrade', args)` — an rpcd `file.exec` call. rpcd arms a
timer with `rpc_exec_timeout` and SIGKILLs the child when it fires
(`rpc_file_exec_timeout_cb`), and it also waits for the child's stdout/stderr
pipes to close before replying. On Wayne that timeout is 30 s
(`uci get rpcd.@rpcd[0].timeout` → `30`). A Wayne install — config backup,
64 MiB boot write, readback, `install.flag`, reboot — does not fit in 30 s, and
the kill lands before or during the boot write.

Baseline, run over the same ubus entrypoint the page uses (40 s job):

```
ubus call file exec '{"command":"/bin/sh","params":["-c",
  "echo started > /tmp/rpcd-exec-test; sleep 40; echo finished >> /tmp/rpcd-exec-test"]}'
→ Command failed ... (Request timed out)   rc=249, killed at 30 s
/tmp/rpcd-exec-test → "started"            (never reached "finished")
```

So the reported symptom is exactly right: the exec dies silently, the page's
`awaitReconnect` only sees a device that never rebooted.

## Fix

`overlay-openwrt/usr/sbin/wayne-web-flash` (0755) is a new launcher that:

- rebuilds the argument vector from a whitelist (`-n -u -k --force -c` plus
  exactly `/tmp/firmware.bin`) and refuses anything else, including
  `--test`, `--restore-backup` and arbitrary paths;
- requires the image's first 8 bytes to be `WAYNEUP1`, so a detached run never
  starts on a foreign image;
- redirects its own stdin/stdout/stderr to `/tmp/wayne-web-flash.log` before
  spawning, so no descendant can hold rpcd's request pipe open;
- runs `/sbin/sysupgrade` under `setsid` in a new session and returns at once.

`scripts/patch-luci-flash.py` rewrites the one racy call site in the shipped
`flash.js` to `/usr/sbin/wayne-web-flash` (leaving the synchronous `--test`,
`--list-backup` and `--restore-backup` calls on `/sbin/sysupgrade`) and adds the
exec grants to `luci-mod-system.json` — ten explicit vectors plus a
`/usr/sbin/wayne-web-flash *` glob. It is idempotent, has a `--check` mode, and
refuses to patch an unknown `flash.js` layout. `scripts/assemble-2410.py` runs it
after `wayne-upgrade.py`, and `scripts/check-router-rootfs.py` asserts the
launcher is shipped verbatim, executable, and that the racy call site is gone.

## Fix verified through the real rpcd entrypoint

Same ubus `file.exec` call, this time on the shipped launcher (paths substituted
to `/tmp` so the probe never touched a partition), fake `sysupgrade` sleeping
45 s — longer than the 30 s timeout that used to kill it:

```
t0=1797998120
{"code": 0}                    ← returned in 0 s (was rc=249 at 30 s)
ubus_rc=0 t1=1797998120
t+6  started=1797998120  session=18530   (own session, own process group)
t+6  web.log: wayne-web-flash: started, log at /tmp/wfp/web.log
              stdout-probe pid=18530 args=--force -u -k /tmp/wfp/firmware.bin
t+51 done=done
args=--force -u -k /tmp/wfp/firmware.bin
rpcd exec timeout=30
```

The install outlived the exact timeout that used to kill it, and its output went
to the log rather than to rpcd.

Offline: `scripts/test-upgrade.py` — 45 tests OK, 9 of them new
(`WebFlashLauncherTests`, `LuCIFlashPatchTests`): immediate return, detached
session/process group, log capture, argument whitelist, foreign-image refusal,
and patch idempotency/layout guards.

## Corrected: the `-k` claim from the first diagnosis was wrong

The first reply blamed `-k` (build the installed-packages list) for a second
failure, from reading upstream `tar.sh`. On the device it is fine:

```
/sbin/sysupgrade -k -b /tmp/webtest-k.tgz   → rc=0, archive written
tar -tzf /tmp/webtest-k.tgz                 → etc/backup/installed_packages.txt present
/sbin/sysupgrade    -b /tmp/webtest-nok.tgz → rc=0
```

`-k` is not a factor. The single defect is the rpcd kill.

## Install verified: the fix is on the phone

`testbuild-25.12.1-an-1.3.15-webfix` was flashed over SSH (the running image predates
the fix, so the web button could not be used for its own install):

- release asset `wayne-sysupgrade.bin` 227,570,005 bytes, sha256
  `2ba49d8cde7a0b581003870228dd95c33ba38eb4b83b86896c18a946c4a5c0e5` — identical
  on the release, on the PC and on the phone.
- `sysupgrade --test` rc=0, then `sysupgrade /tmp/wayne-sysupgrade.bin` (config
  kept). The install spent ~2.5 min in "Saving config files", then
  `wayne-sysupgrade` copied the rootfs payload with `dd bs=1` — a slow path, but
  it completed; the phone rebooted, the bootstrap installed, and the USB-ECM link
  was back with SSH in ~4 min.
- After boot: `/etc/wayne-build.json` carries `repository_commit 495c04ee`
  (this fix), `/usr/sbin/wayne-web-flash` is present and executable
  (sha256 `11326e84…f16890`), `flash.js` calls it once and the racy
  `fs.exec('/sbin/sysupgrade',args)` call site is gone, the ACL carries 11
  grants, app `1.3.15-r1` runs from the ROM. The launcher refuses a bad vector
  (`--force /etc/passwd` → rc=1, "no uploaded image").

Still untested: pressing *Continue* on the LuCI page itself, which needs the next
image uploaded through the browser. The exec path it uses is the one measured
above through the same ubus entrypoint.

## Not yet exercised

A full WAYNEUP1 install started from the LuCI page has not been run: it needs
the next build flashed first (the running image predates this change). Until
then the dependable path stays SSH: `sysupgrade --test <bin>` then
`sysupgrade <bin>`.
