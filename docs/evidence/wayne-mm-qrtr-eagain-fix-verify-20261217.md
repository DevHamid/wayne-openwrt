# QRTR EAGAIN fix — build + flash + device verification (2026-12-17)

Card: t_c45a1e9d. Supersedes/extends wayne-mm-qrtr-eagain-fix-20261217.md.

## Fix implemented (merged)
- `libqrtr-glib` `qrtr_client_send()`: bounded poll(POLLOUT)+backoff retry on
  EAGAIN/EWOULDBLOCK (max 250 attempts, 1ms->50ms backoff, cancellation honoured).
  Patch: `patches/libqrtr-glib-0001-retry-eagain.patch`, applied to the SDK via
  `scripts/patch-qmi-proxy-sdk.sh` in both 24.10 and 25.12 ROM builds, AND built
  as feed artifacts (24.10 ipk + 25.12 apk on DevHamid/wayne-opkg-feed master).
- Wrapper fatal netport fail-fast fixed: `patch-mm-startup.py` now retries the
  net-port pairing while MM stays alive (bounded), instead of killing MM on the
  first not-confirmed.

## What was verified
1. Patch applies cleanly to libqrtr-glib 1.2.2 (GNU patch, 2 hunks) and
   compiles; the built `libqrtr-glib.so.0.0.0` contains the retry code
   ("Failed to poll QRTR socket: %s").
2. Feed CI (build-libqrtr-glib.yml) now builds BOTH lanes green:
   - 24.10 `libqrtr-glib_1.2.2_aarch64_generic.ipk`
   - 25.12 `libqrtr-glib-1.2.2.apk`  (on feed master)
   Fixed: Apply-step cwd bug, malformed YAML (printf `%h\n` split), malformed
   patch hunk counts (regenerated clean), libffi Makefile pin for 25.12 lane,
   and the two-lane push race (dedicated branches, then merged to master).
3. ROM build (25.12.1 beta22, run 49987364397) succeeded; managed-mm job log
   confirms "staged QRTR retry for 25.12 in .../libqrtr-glib/patches".
4. Fixed a 25.12 assembly bug that blocked the ROM: `assemble-2512.py`'s
   `modem()` did not stage `wayne-uim-activate` (the S98 gate is a silent no-op
   without it). Added staging (commit 5d08422).
5. Flashed beta22 to the device (`sysupgrade -c`, config preserved, sha256
   4688c887... verified on phone). Post-flash device state:
   - `libqrtr-glib-1.2.2-r2512` (patched) installed
   - `wayne-uim-activate` present + executable (staged by the fix)
   - new kernel banner (built 2026-12-17 05:08 UTC)
   - ModemManager on bus (modem 26), default data route via rmnet_data0 up
   - EAGAIN warnings still appear transiently during bring-up but the modem
     still reaches the bus and data comes up (vs beta19 where the same EAGAIN
     sometimes killed MM -> "both-port pairing not confirmed" -> MM kill).

## Acceptance status: BLOCKED by device instability
The 5-consecutive-clean-reboot acceptance could not be completed because the
device exhibits a pre-existing ~27-minute periodic USB re-enumeration /
ECM-loss cycle. Since the flash, the USB-ECM management link frequently does
not come up on a given boot (carrier stuck 0, phone unreachable via both ECM
and Wi-Fi LAN). This is independent of the EAGAIN fix and matches the known
post-boot ECM instability. Per the wayne safety rules (no churn; stop cold if
ECM does not return in ~3-4 min), the reboot-testing was stopped.

To finish acceptance: physically re-attach / re-seat the USB management link
(or a boot that brings ECM up), then run 5 clean reboots and capture per-boot
`logread` slices + MM state + residual EAGAIN counts.
