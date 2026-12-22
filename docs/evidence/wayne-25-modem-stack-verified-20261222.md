# 25.12 modem stack verified: dbus, ModemManager modem object, Modem menu (2026-12-22)

Read-only probe on the running phone (ImmortalWrt 25.12.1, app 1.3.14-r1, boot ID `d100f61a-77d2-4cae-bb40-da4f25784e24`), under the PC device lock (serial `deadbeef001155` / product `Wayne M5`).

## Bug 1 — dbus blocked by procd ujail: fixed on this image

- `/run/dbus/system_bus_socket` exists (srwxrwxrwx root root), created at boot 16:12.
- `ps w` shows `/usr/bin/dbus-daemon --system --nofork` (pid 2513), so the system bus is up under procd as before the ujail issue.

## Bug 2 — "Failed to find a net port in the QMI modem": gone

- Single ModemManager instance running (pid 6888, wrapper 6307 + monitor 6308), `mmcli -L` lists `/org/freedesktop/ModemManager1/Modem/0 [QUALCOMM INCORPORATED] 0`, modem connected on LTE.
- Earlier comment stands: the netport gap was a misdiagnosis (MM creates the 2-port modem once dbus runs).

## Bug 3 — missing Modem menu: fixed

- `/usr/share/luci/menu.d/luci-app-wayne-modemmanager.json` (429 B) and `/usr/share/rpcd/acl.d/luci-app-wayne-modemmanager.json` (2,069 B) are installed; the menu tree declares `admin/modem/wayne` and `admin/modem/wayne/dashboard`.
- ubus objects `wayne.charge`, `wayne.dashboard`, `wayne.telemetry` are registered.

## Bug 4 — qrtr0 control-port flap / MM reprobe loop: not observed on this boot

- `logread | grep -c "no longer controllable"` = 0; `grep -c reprobe /tmp/mm.log` = 0 (no /tmp/mm.log present at this point); MM pid 6888 is stable from boot.
- One benign warning in the log: `hotplug: Couldn't report kernel event: ... device net/p2p0 not found` (p2p interface, not the modem).
- Caveat: this is a single-boot observation; the flap may be timing-dependent, so keep watching across reboots/SSR.

Scripts: `scripts/test-2410.py` 40 tests (1 skip), `scripts/test-2512.py` 17 tests OK (ran earlier this session).
