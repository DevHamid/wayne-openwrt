# qmi-proxy lifecycle and recovery

## Root cause

The normal proxy was procd-managed (`qmi-proxy --no-exit`, unlimited respawn), but three independent paths could mutate the same abstract `@qmi-proxy` socket: procd's respawn, modem-heal's round-1 kill/restart, and dpm-open's pre-ModemManager kill/restart. The service start hook also used an unconditional `killall`. These could overlap and remove a freshly respawned process or leave a non-managed proxy holding the abstract socket. The supplied barbase21 evidence (50 Address-in-use lines and one PPID-1 proxy without `--no-exit`, with the procd instance gone) fits that failure mode. The exact invocation that created the observed stray is not proven by repository evidence.

A second source is `qmicli --device-open-proxy`: when the abstract socket is absent, libqmi may start its own unmanaged qmi-proxy. The deployed overlay has exactly one such call site: `overlay-openwrt/etc/init.d/wayne-dpm-open`, in its `qmi_call` helper's final proxy-path probe. Its other `qmi_call` invocations use direct `-d qrtr://0`. Other overlay callers are direct QRTR too: `wayne-modem-ctl.sh` and `wayne-modem-ready` use `-d qrtr://0`; `wayne-radio.uc` and `dashboard.uc` use direct `qrtr://` devices. Modem-heal uses mmcli event reports, not qmicli. The repo's `scripts/datacall-qmicli.sh` and `scripts/collect-sim-switch-evidence.sh` also use direct QRTR devices. No other source-code call site uses `--device-open-proxy`.

## Mitigations preserved and updated

1. **Normal owner:** procd still launches `qmi-proxy --no-exit` with `respawn 3600 5 0`.
2. **Stray cleanup:** `start_service` now checks for a PPID-1 process with `--no-exit` first. If such a procd-shaped instance exists, it does not kill anything. Only when no such managed instance exists can it terminate the observed orphan signature: PPID 1 and no `--no-exit`. It no longer uses unconditional `killall`.
3. **dpm-open recovery:** the pre-ModemManager service restart is retained through `wayne-qmi-proxy-control restart`; it is no longer preceded by raw `killall`. The existing bounded proxy-path readiness wait remains. Every `--device-open-proxy` invocation is gated immediately by the control helper's managed-process-and-abstract-socket check. If readiness/probe fails for the bounded window, dpm-open refuses to start ModemManager.
4. **heal recovery:** the unconditional round-1 restart after no modem plus a present netdev is retained, and later rounds still restart if readiness is absent. Both go through the serialized service-control helper, never raw `killall`.
5. **Concurrent recoveries:** the helper serializes restart requests with a runtime mkdir lock, invokes `/etc/init.d/wayne-qmi-proxy restart`, and waits up to 30 seconds for the PPID-1 `--no-exit` process and `@qmi-proxy` socket before releasing the lock.

## Scope and verification

The helper is staged by `scripts/assemble-2410.py` and required by `scripts/check-2410.py`. Host-side tests and shell syntax checks exercise source contracts only. No phone/USB access or device boot test was performed, so the runtime process/socket checks and recovery behavior remain unverified on hardware.
