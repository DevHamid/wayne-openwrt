# QRTR EAGAIN boot race — root cause + fix (2026-12-17)

Board: wayne 25.12.1 beta19 (flashed 2026-12-17 `sysupgrade`, config kept).
Task: t_1500a4b5.

## Symptom

A clean boot is nondeterministic. On the same image:

- Boot A: `connected` (XL Axiata 51011), default route via `rmnet_data0`.
- Boot B: right after `wayne-modem: stable DMS/NAS/UIM/WDA ... allowing first MM probe`:

  ```
  qmi-proxy[9893]: sending request to device failed: Failed to send QRTR message: Resource temporarily unavailable
  procd: Instance wayne-qmi-proxy::instance1 s in a crash loop 6 crashes, 1 seconds since last crash
  mm-netport: both-port pairing not confirmed (x3) -> pairing failed -> wrapper kills MM -> no daemon
  ```

Live capture on this device confirms the burst: `qmi-proxy` emits the EAGAIN warning
repeatedly just before procd reports the crash loop. MM never finishes init, so no modem
object, no bearer, no route.

## Root cause (verified against kernel + userspace source)

`qmi-proxy` keeps ONE long-lived `AF_QIPCRTR` socket. MM's first probe burst fills the
QRTR TX flow-control window, and the kernel's `qrtr_tx_wait()` returns `-EAGAIN` when the
high watermark is hit:

- Kernel `net/qrtr/qrtr.c`: `QRTR_TX_FLOW_HIGH 10`, `QRTR_TX_FLOW_LOW 5`. In
  `qrtr_tx_wait()`, when `flow->pending >= HIGH` and the send is non-blocking
  (`timeo == 0`), it returns `-EAGAIN` immediately. The pending counter only drains when the
  remote acks (`QRTR_TYPE_RESUME_TX` → `wake_up_interruptible_all(&node->resume_tx)`).
- Userspace `libqrtr-glib 1.2.2` `qrtr_client_send()`: a single `sendto()` that on
  `EAGAIN` just `g_set_error(... "Failed to send QRTR message ...")` and returns FALSE.
- `qmi-proxy` treats that as fatal: `device_command_ready` → `g_warning("sending request to
  device failed: %s", ...)`. procd respawns, but a fresh proxy fights the old socket's
  `EADDRINUSE` (Address already in use), giving a permanent crash loop — unless the burst
  happens to fit and boot wins.

`qmicli` never hits this because it opens a fresh QRTR socket per command, so no single
socket ever sees a probe burst. This is the persistent-vs-fresh socket asymmetry.

## Fix (option a: EAGAIN retry in libqrtr-glib)

Patch `libqrtr-glib 1.2.2` `qrtr_client_send()`: on `EAGAIN`/`EWOULDBLOCK`, poll the
socket fd for `POLLOUT` and retry with a bounded, exponentially-growing backoff (1 ms →
50 ms cap, max 250 attempts ≈ 5 s worst case). Cancellation is honoured between attempts.

This is a 1-file change to the shared library that both `qmi-proxy` and MM link against
(`libqrtr-glib.so`). No libqmi / qmi-utils / ModemManager rebuild is needed — the proxy
resolves `libqrtr-glib.so` at runtime.

- Patch: `files/0001-qrtr-eagain-retry.patch` in `DevHamid/wayne-opkg-feed`.
- Logic validated by a standalone stub simulation: 3 transient EAGAINs are survived and the
  send succeeds; a >budget burst fails cleanly (same as pre-patch behaviour).

## Delivery

- 24.10 lane (opkg): `wayne` override feed is FIRST in `PKG_REPOS`, so a patched
  `libqrtr-glib_1.2.2-r4` .ipk shadows stock. `install_modem` walks `Depends` transitively
  from the merged index (first feed wins), so the patched lib is installed.
- 25.12 lane (APK): a patched `libqrtr-glib` APK is built with the 25.12 SDK and added to
  the local override set `locals_` in `assemble-2512.py`, so `apk add` installs it over the
  stock lib.
- Both are produced by the new `build-libqrtr-glib.yml` workflow (24.10 + 25.12 SDK lanes)
  and committed to the feed by the same run.
- procd `respawn 3600 5 5` is kept (NOT the zero-timeout variant — that was proven to cause
  an `EADDRINUSE` crash loop). No partition writes.

## Acceptance evidence (to be measured on device)

- 5 consecutive clean reboots, each reaching `state: connected` with a data route.
- No `Resource temporarily unavailable` burst killing the daemon; `wayne-qmi-proxy` alive.
- Per-boot: `logread` slice + `mmcli -K` + `ip route`; report failure count per boot and any
  residual EAGAIN warnings.
