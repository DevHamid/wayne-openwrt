# OpenWrt on Xiaomi Mi 6X (wayne) — Technical Reference

> **Plain-English status:** [PROGRESS.md](PROGRESS.md) · **All project documentation:** [docs/README.md](docs/README.md) · **Reusable device bring-up:** [Porting guide](docs/guides/porting-new-device.md)

This is the maintained engineering reference for bringing up ImmortalWrt on the Xiaomi Mi 6X (codename **wayne**, Qualcomm SDM660). It is organized by system area, not as a dated investigation log. Older forensic records remain in [`docs/`](docs/README.md).

## Showcase — the WebUI on the phone (30 December 2026)

Nine screens captured from the phone's own LuCI WebUI (`http://192.168.1.1/`, dark theme, host `devhamid`, ImmortalWrt **25.12.1** testbuild, SIM 2 on TELKOMSEL). Click a tile for the full-resolution PNG; per-screen notes and the scope of what these do and do not prove are in [`docs/screenshots/README.md`](docs/screenshots/README.md). They show the running interface, not clean-flash or release acceptance.

| | | |
|---|---|---|
| [![Home — Today's Summary](docs/screenshots/01-home-summary.png)](docs/screenshots/01-home-summary.png) **Home — Today's Summary**<br>45 % battery ring, 39.8 °C, −541 mA, 1,826/2,949 mAh, 5 h 1 m uptime | [![Status & Data Usage](docs/screenshots/02-status-data-usage.png)](docs/screenshots/02-status-data-usage.png) **Status & Data Usage**<br>Cell month 16.35 MB of 30 GB, ↓11.7 / ↑4.7 MB, Wi-Fi 9.0 MB, live rmnet/wlan0 throughput | [![Cellular Modem & Radio](docs/screenshots/03-cellular-modem-radio.png)](docs/screenshots/03-cellular-modem-radio.png) **Cellular Modem & Radio**<br>TELKOMSEL / byu, SIM 2, rmnet_data0 10.130.123.18, RSRP −104 dBm, SINR 4.4 dB |
| [![Wi-Fi](docs/screenshots/04-wireless.png)](docs/screenshots/04-wireless.png) **Wi-Fi**<br>SSID ImmortalWrt, WPA2-PSK/CCMP, wlan0, BSSID 08:98:BC:9F:04:C0 | [![SMS Manager](docs/screenshots/05-sms-manager.png)](docs/screenshots/05-sms-manager.png) **Messages → SMS Manager**<br>Received / Send / USSD / AT / Configuration / Packages, storage SM / ME | [![Battery & Power](docs/screenshots/06-battery-power.png)](docs/screenshots/06-battery-power.png) **Battery & Power**<br>50 %, 3.531 V, 41.0 °C, 3 h 45 m estimate, stop-charge 90 %, shutdown ≤ 5 % |
| [![Storage, RAM & Partitions](docs/screenshots/07-storage-ram-partitions.png)](docs/screenshots/07-storage-ram-partitions.png) **Storage, RAM & Partitions**<br>3.2 GB / 102.1 GB root, /mnt/sdcard, /mnt/wayne-userdata, 3.6 GB RAM | [![System & Hardware](docs/screenshots/08-system-hardware.png)](docs/screenshots/08-system-hardware.png) **System & Hardware**<br>devhamid, SDM 660 + PM660 MTP, kernel 4.19.325-LKGeek-perf-devhamid, 25.12.1 | [![Thermal Telemetry](docs/screenshots/09-thermal-telemetry.png)](docs/screenshots/09-thermal-telemetry.png) **Thermal Telemetry**<br>/sys/class/thermal, global Normal 49.5 °C, CPU peak 49.5 °C, battery 40.5 °C |

## barbase22 recovery restore and first boot (21 December 2026)

After its OTA attempt, barbase22 had one reboot recorded as `HUNG` (bridge failures 0). OrangeFox identified the device as `wayne`; the matched `testbuild-25.12.1-barbase22` recovery ZIP was downloaded on the PC, CRC-checked, and its boot/rootfs hashes matched the published manifest. The recovery installer completed with `exit=0`, targeting only system (`mmcblk0p61`) and boot (`mmcblk0p58`); the boot partition readback hash matched the payload. The phone returned from its first post-install reboot at 31 s uptime, with modem connected and default route at 57 s, WLAN AP `ImmortalWrt` up, one procd-owned qmi-proxy and zero `Address in use`/heal messages at 113 s. This is a successful restore/boot, **not** proof the intermittent reboot fault is fixed: repeat reboot testing remains required. AP+STA/client association remains unverified. Evidence: [`docs/evidence/barbase22-recovery-reinstall-20261221.json`](docs/evidence/barbase22-recovery-reinstall-20261221.json).

The next connected-state reboot failed to restore SSH within the four-minute limit, with zero bridge failures. The PC saw Wayne's gadget re-enumerate, but ADB was empty and its ECM interface was `DOWN` with no IPv4. An already-running serial bridge log contained an OpenWrt root-shell banner; it was left running and not competed with. So this is a **management-path failure, not yet a proven kernel hang**. No second reboot or write was attempted. Evidence: [`docs/evidence/barbase22-reboot-series2.json`](docs/evidence/barbase22-reboot-series2.json).


## Reboot hang: not present on `wayne/bar-base` (20 December 2026; re-verified 22 December 2026)

`build.yml`'s default `kernel_ref` is now `wayne/bar-base`. The 22 Dec run on
`feat/le9uo-switch-zstd` hung on its first warm reboot; the same image rebuilt
on `wayne/bar-base` returned 28/28 connected-state reboots (8 + 20 soak),
96-112 s each, `peek_failures=0`, `heal_actions=0`. Provenance check:
`scripts/check-rom-provenance.py <rom.zip> --expect-rootfs 25.12.1
--expect-kernel-ref wayne/bar-base`.

Residual: 2 of 20 soak boots logged 12 `Address in use` lines from qmi-proxy
and still connected; the single-owner proxy fix reduced but does not eliminate
the stray-socket race.

32 connected-state reboots (modem `connected`, default route up) across barbase1
(6), barbase6 (8), barbase10 (5), barbase15 (3), barbase16 (10 in two series)
returned in 84–85 s with **zero hangs**, while the newer loop base (`beta26`) hung
on its first such reboot. Harness:
`scripts/reboot-hang-test.sh N TIMEOUT` with `WAIT_CONNECTED=1`. Full analysis,
including the discovery-latency data and what is still unproven:
`docs/evidence/wayne-hang-verdict-20261220.md`.

## Verbose boot console

The wayne defconfig carried `# CONFIG_VT is not set`, so there is no fbcon and no
console able to draw on the framebuffer: a boot that stalls before userspace is
indistinguishable from a dead phone, because the panel keeps LK's splash forever.

Two things were needed and only the second one matters:

1. `CONFIG_VT` in this tree is `bool "Virtual terminal" if EXPERT`, and kconfig
   evaluates each defconfig line against the symbol values applied **so far**.
   A dropped value produces no warning at all — `/proc/config.gz` then carries
   either no `CONFIG_VT` line or `# CONFIG_VT is not set`, while the build log
   looks clean. Writing `CONFIG_EXPERT=y` on the line immediately above
   `CONFIG_VT=y` is **not enough**: barbase9/10/11/12 all shipped with VT off
   that way, including one where `CONFIG_EXPERT=y` verifiably reached the kernel.
2. What actually works is three layers together:
   - `drivers/tty/Kconfig` in `wayne/bar-base` makes the VT prompt
     unconditional (`51c94c98d`), so the defconfig value sticks;
   - `build.yml` forces the symbols into the **generated** `out/.config`
     (`./scripts/config -e EXPERT -e VT -e VT_CONSOLE -e FRAMEBUFFER_CONSOLE
     -e FRAMEBUFFER_CONSOLE_DETECT_PRIMARY`) and then runs `olddefconfig`;
   - a hard gate immediately after **fails the build** with
     `::error::CONFIG_VT still not set` and prints the surrounding config lines,
     so a silent drop can never ship again.
   fbcon then binds to the already-built `CONFIG_FB_MSM` framebuffer. The
   ROM-side `kernel-config-fragment.txt` deliberately carries none of these
   lines (it would only add duplicate-symbol override warnings).

The cmdline half: `scripts/pack-boot.py` (25.12 hand-off path) and
`scripts/pack-boot-root.py` (24.10 path) both drop `quiet` and append
`console=tty0 loglevel=7 console=ttyGS0`, so the kernel log is drawn on the panel
and mirrored over the USB ACM gadget (`screen /dev/ttyACM0` on the host).
`PACK_KEEP_CMDLINE=1` reproduces the donor byte-for-byte and is used by the
`build.yml` donor-control gate, which asserts exactly that.

Note LK always prepends its own `quiet noirqdebug nodebugmon`; the trailing
`loglevel=7` is parsed after it and wins.

## Mid-way base (`wayne/bar-base`) — 6 connected-state reboots, 0 hangs (19 December 2026)

`wayne/bar-base` @ `0b3c9b543` = `build-all-rekernel` (`a1e6b3a`) + only our wayne patches
(`modem-boot.c` + `CONFIG_QCOM_MODEM_BOOT=m`, defconfig, Kconfig/Makefile wiring, `module_assert_mutex`,
WLED `_MODULE` guard). Kernel run `50511412816`, ROM `50515319389`, image `testbuild-25.12.1-barbase1`,
`wayne-sysupgrade.bin` sha256 `8ef242d55bbd9388d9a08dff16f65adbab4ba4228040f38166abea33f697c940`.

**Reboots issued only with the modem `connected` and a default route came back every time**: 6/6 on
`barbase1` and **8/8 on `barbase6`** (USB-ECM + SSH at ~84 s uptime), i.e. the condition that hangs the newer
base does not hang this one. Records: `docs/evidence/wayne-barbase6-reboot-test-20261219.md`. Open issue on this base: modem
bring-up is slow and not deterministic — `connected` at ~198 s uptime when it works, and one boot where
ModemManager produced no modem object inside 600 s (radio `online`, `qmi-proxy` up, no
`ipa2_deregister_intf` error). Records: `docs/evidence/wayne-barbase1-reboot-test-20261219.md`,
`docs/evidence/wayne-barbase1-bringup-20261219.md`.

### Where the ~240 s of bring-up goes (measured)

`docs/evidence/wayne-bringup-timeline-20261219.md`. The kernel and our QMI gate are not the cost: once the
modem answers, the gate's four `qmicli` reads return `rc=0` in milliseconds. The time is (a) the firmware
boot — the modem is not answerable over QMI until ~95 s uptime — and (b) netifd probing `wwan` from ~37 s,
i.e. before ModemManager even runs, with each failure putting the interface on a growing retry backoff
(`couldn't find the ModemManager process in the bus` → `couldn't find modem` → `stopping network`), so the
bearer lands at ~240 s. Only (b) is addressable: `wayne-modem-ready` now asks netifd for the interface at
the moment the paired modem is confirmed (`ubus call network.interface.wwan up`, idempotent, backoff kept
as fallback). `scripts/boot-timeline.sh` prints the stages in uptime seconds for the next image.

### Where the difference actually is (source-checked)

`build-all-rekernel` HEAD is `a1e6b3a`; the newer line (`feat/le9uo-switch-zstd` + `fix/ipa-ssr-panic`) is
182 commits ahead, and by touched path those commits are 68× `mm`, 46× `kernel/sched`, 31× wireguard,
20× `block`, 17× netfilter, 11× `net/ipv6` — **no commit touches `drivers/net/ipa`, `net/qrtr` or the
rmnet/mux drivers**. The IPA/QRTR/mux code is therefore identical on both bases, and the slow `mm-netport`
pairing seen on the older base is not a base-code difference; it comes from our own patch set (the newer base
additionally carries `ipa_reboot_notifier_call`, `ipa_q6_pre_shutdown_cleanup`, the IPA v2 open-path cleanup
and `qcom,force-warm-reboot`).

`bar-base` also carries our `3780d6ec` ("keep mux interface registration across parent close" — drops the
`ipa2_deregister_intf` call in `__ipa_wwan_close`, the exact call that logged `ipa2_deregister_intf failed -22`
and left data dead until reboot) as `2efa1f38f`, built in kernel run `50525437723` and shipped in
`testbuild-25.12.1-barbase6`.

Verified on `barbase6` (kernel `50525437723`, image sha256 `c4b6dbad0eb5cfaf74fd7e2757222c116be44652f18efa967a333044adc9b98c`):
`dmesg | grep -c "ipa2_deregister_intf failed"` is **0**, where `barbase1` logged it at 193 s right after
`dev(rmnet_data0) register to IPA`. The fix does what it claims. What still blocks data is upstream of the
phone: a capture on the WAN interface shows SYNs and ICMP echo requests leaving with no reply, while UDP/53
is answered with real `NXDOMAIN` for random names — i.e. DNS works, TCP/ICMP are dropped past the gateway.
Details and the correction about `qmicli` per-client bearer status: `docs/evidence/wayne-barbase6-muxfix-data-20261219.md`.

Measured on `barbase1` (which lacks that fix): modem `connected`, `rmnet_data0` `10.58.6.235/30`, correct
route and working DNS, but every outbound TCP attempt times out while TX counters climb and RX does not —
and `dmesg` shows `ipa_wwan_ioctl: dev(rmnet_data0) register to IPA` immediately followed by
`__ipa_wwan_close: [rmnet_ipa0]: ipa2_deregister_intf failed -22`. The mux is registered and then torn down by
the parent close, so the interface looks healthy and forwards nothing. `barbase6` is the image that should
close that hole; its acceptance test is "no `ipa2_deregister_intf failed` in `dmesg` and `curl http://8.8.8.8`
returns a code".

## Lean kernel (`wayne/lean-minimal`) — 3-reboot result (18 December 2026)

Kernel branch `DevHamid/LKGeek_sdm660:wayne/lean-minimal` @ `6843eed` = `build-all-rekernel` (`a1e6b3a`) + 6 ports
(`modem-boot.c`/`CONFIG_QCOM_MODEM_BOOT=m`, IPA v2 rmnet `SET_NETDEV_DEV`, `module_assert_mutex()`, WLED module
guard, Kconfig ordering), with **no** IPA reboot notifier / `ipa_q6_pre_shutdown_cleanup` / `qcom,force-warm-reboot`.
Built as `testbuild-25.12.1-lean1` (ROM run `50138213200`, kernel run `50133578253`,
`wayne-sysupgrade.bin` sha256 `779c6644f807204288569887d0b3e4ba266cfcdd295a77b716e658e5f6f53247`), OTA'd over the
air (`sysupgrade --test` rc=0, config kept).

Device result: **3/3 plain reboots returned cleanly** (~2 min to SSH/USB-ECM), modem `connected` each time,
default route on `rmnet_data0` each time, DNS resolving on boot 3 (ICMP filtered by carrier). Bring-up is slower
on this base — modem subsystem online at 27–117 s, MM reports the modem at ~300–450 s uptime after 4–5
`mm-netport` pairing retries, always recovering without a reboot.

Record: `docs/evidence/wayne-lean-kernel-reboot-test-20261218.md`. Next experiment: add back only
`ipa_reboot_notifier_call` + its `register_reboot_notifier()` and reboot 3× to confirm/deny it as the hang source.

## ModemManager QRTR peek loop — EAGAIN on the proxy (16 December 2026)

The modem boots to `online` and `qmicli -d qrtr://0` works (DMS/UIM/NAS, even 30-40
concurrent), but ModemManager 1.22.0 cannot register: every QMI op fails and reprobes:

```
qmi-proxy[18207]: sending request to device failed: Failed to send QRTR message: Resource temporarily unavailable
[modem6] port 'qrtr0' no longer controllable, reprobing
[modem4] SIM hot swap setup failed: Couldn't peek QMI port
```

Root cause (worker diagnosis): `-EAGAIN` from `sendto()` on an `AF_QIPCRTR` socket inside
`qmi-proxy`'s `qrtr_client_send()` (libqrtr-glib). The kernel QRTR SMD TX path is
flow-limited; the persistent proxy socket cannot enqueue. Direct qmicli (fresh sockets)
avoids it.

Two QRTR nameservers were observed running at once (`qrtr-ns -f` + `-v`) — a registry
conflict suspect. A known-good baseline exists (2026-12-08) where MM registered cleanly, so
this is a regression. Full detail: `docs/evidence/wayne-mm-qrtr-eagain-20261216.md`.

**Fix landed (2026-12-17, t_1500a4b5):** the EAGAIN is a boots QRTR TX
flow-control window hit on the proxy's persistent socket. `libqrtr-glib` 1.2.2
`qrtr_client_send()` is patched to poll(`POLLOUT`) and retry with a bounded backoff on
`EAGAIN`. The patched shared lib is built into both the 24.10 and 25.12 lanes and shadows
stock via the `wayne` override feed. See `docs/evidence/wayne-mm-qrtr-eagain-fix-20261217.md`.

### The peek loop came back as socket ownership (20 December 2026)

A second, unrelated mechanism produces the same `Couldn't peek QMI port` symptom, and
it was measured live on `barbase15`:

```
[modem165] SIM hot swap setup failed: Couldn't peek QMI port
... 170 failures, modem objects 165..232, 340 s ...
qmi-proxy[19293]: error: Error binding to address (GUnixSocketAddress): Address in use
```

The modem was fine the whole time — `pil-q6v5-mss` had it out of reset at 28 s and
`qmicli -d qrtr://0 --dms-get-ids` returned the IMEI. The fault was on the proxy side:

- `qmi-proxy` listens on the **abstract** unix socket `@qmi-proxy`, which has no
  filesystem entry, so a stray instance cannot be cleaned up by unlinking a file.
- One stray started without `--no-exit` held that socket. The heal's liveness check
  was `pgrep -f "qmi-proxy --no-exit"`, so it reported "not running" while the stray
  was alive, and its restart spawned an instance that died instantly with
  `Address in use` — 254 times.
- Restarting the service by hand was the only thing that recovered the boot (modem up
  110 s later), which is what identified the proxy, not the modem, as the failing side.

Fix (`barbase16`): the init script kills strays before procd opens the instance, so any
restart owns the socket exactly once, and `wayne-modem-heal` restarts the proxy
unconditionally on its **first** no-modem round instead of trusting a pgrep that matched
the wrong command line. Recovery is now bounded by the heal's 240 s start delay instead
of an unbounded wait.

### Measured after the fix: no dead boots, but discovery is slow (20 December 2026)

Five reboots on `barbase16` (`docs/evidence/barbase16-reboot-heal-test2.json`), each
recorded after waiting for the modem, not at the 84 s return:

| boot | connected_at | peek failures | bind failures | heal actions |
|---|---|---|---|---|
| 1 | 189 s | 39 | 11 | 0 |
| 2 | 320 s | 45 | 6 | 0 |
| 3 | none (probe timed out) | 46 | 0 | 3 |
| 4 | 365 s | 47 | 8 | 4 |
| 5 | 364 s | 46 | 0 | 0 |

All five returned in 84 s, so the no-hang tally is now 32/32 connected-state reboots.
Every boot connected eventually; boots 3 and 4 are the ones where the heal acted. Boot 5
is the useful one: `bind=0` yet still 46 failed peeks and a 364 s connect, so the socket
collision is not the only cause. `ModemManager`'s first QMI peek decides how long
discovery takes, so `barbase17` rebinds the proxy right before MM starts, after the modem
has already answered QMI in the `wayne-dpm-open` gate.

### MM debug pacing — `barbase19`, 5/5 clean reboots at ~102 s connect (20 December 2026)

Running `ModemManager` at `--log-level=DEBUG` (log to `/dev/null`) makes the QMI port
pair on the first try. Ten boots measured that way connected 16 s after MM start with
zero failed peeks; at INFO, 9 of 10 boots spent 44-46 failed peeks in the
`qrtr0 no longer controllable` storm. A plain 30 s delay before MM did not reproduce
the effect, so it is MM's own pacing. `scripts/patch-mm-startup.py` now ships it.

Five reboots on the shipped `barbase19` image (`docs/evidence/barbase19-reboot-series.json`):

| boot | returned | connected_at | peek | bind | heal |
|---|---|---|---|---|---|
| 1 | 86 s | 104 s | 0 | 0 | 0 |
| 2 | 84 s | 101 s | 0 | 0 | 0 |
| 3 | 84 s | 102 s | 0 | 0 | 0 |
| 4 | 85 s | 102 s | 0 | 0 | 0 |
| 5 | 84 s | 101 s | 0 | 0 | 0 |

Every boot had the modem connected with a default route by ~102 s uptime, with no
failed peeks and no heal actions. Tally: 37/37 connected-state reboots returned.

A 6-reboot series on `barbase21` added five more clean reboots (84 s return,
connected 77-210 s, zero peeks) and one that came up in the **bootloader
(fastboot)** instead of OpenWrt. It was recovered with `fastboot reboot` from
the PC and `/sys/fs/pstore` was empty afterwards, so no crash record survived.
That is the reboot-hang family in another shape: it is counted as a drop, not a
clean reboot (one occurrence in ~45 connected-state reboots).

### SIM switch keeps data — `barbase20` round trip (20 December 2026)

`tools/wayne-rmnet-managed.c` reserved the ingress pipe with a per-boot
`O_EXCL` marker (`/tmp/wayne-rmnet-ingress.once`). After a SIM switch or netifd
teardown the mux child `rmnet_data0` is gone but the marker and the programmed
pipe are not, so every later acquire failed with `Wayne IPA acquire failed:
File exists` until a reboot. Commit `9df24c20` (checked out by both workflows)
handles `EEXIST` by re-creating only the mux child, never redoing the ingress
format, and treating an already-registered mux channel as success.

Round trip on `barbase20` (`docs/evidence/barbase20-sim-switch-roundtrip.txt`):
slot 1 XL Axiata connected → switch → slot 2 TELKOMSEL connected with a route
(213 s) → switch back → slot 1 XL Axiata connected with a route (244 s).

### WLAN bring-up is supervised (21 December 2026)

`/etc/init.d/wayne-wlan` ran `wlan-load.sh` as a one-shot procd job: one
transient boot race (modem late, WLFW slow, PHY not up) left Wi-Fi down until
the next boot. It now runs `wlan-supervise.sh`, which retries only failed
attempts (60 s apart) and exits after the first success, so procd never
re-runs the native configuration on a healthy boot. Analysis and the
qualification plan: `docs/wifi-boot-reliability-analysis.md`.

### Airplane mode takes the modem down and restores it (20 December 2026)

`--disable` alone did not hold: netifd re-enables the modem while the `wwan`
interface is up, and MM cannot disable a modem that owns a connected bearer.
`dashboard.uc` now runs `ifdown wwan` → bearer disconnect → `mmcli --disable`
and reads the state back, refusing to report success otherwise. Restore brings
`wwan` up and only calls `connect` when the modem did not reconnect by itself,
so it never races the live bearer for the IPA ownership lock
(`Resource temporarily unavailable`).

Verified on shipped `barbase21` (`f5b0902`, dashboard.uc md5 `c8b2b774…`):
before connected/1 route → airplane on: modem `disabled`, 0 routes, Wi-Fi
radios/SSID/links untouched → airplane off: `connected`, route back.

**Device reachability:** the phone is reached as `root@192.168.1.1` through the PC's USB
bridge (`devhamid@100.86.22.114`). When the ECM link drops the PC shows no `usb0/ecm`
interface and no 192.168.1.x route; re-attach the USB data link and clean-boot to resume.
No partition/recovery writes are performed.

## SIM slot switching can take the modem down (15 December 2026)

Switching to SIM 2 on 25.12.1 beta13 left the phone with no operator and no
signal. The backend asked QMI for a `primary-gw-provisioning` session on slot 2
because the slot reported a card; the card's USIM application was in state
`detected`, never `ready`:

```
Slot [1]: Card state 'present'  USIM 'ready'     AID A0000000871002F230FF018907020000
Slot [2]: Card state 'present'  USIM 'detected'  AID A0000000871002FF86110489FFFFFFFF
```

QMI accepted the session, the card never initialised, ModemManager went to
`failed` (object churn Modem/2 → Modem/17), and the primary GW was left with no
session at all — `qmicli --uim-get-card-status` printed
`Primary GW: session doesn't exist`. Nothing re-armed the modem boot state
machine, so `/sys/class/modem-boot/modem0/state` stayed out of `online` and the
ModemManager wrapper's readiness gate kept the daemon down; a reboot was the only
way back.

`luci-app-wayne-modemmanager` 1.3.3-r1 (`390131f`) makes the switch verify and
roll back: it parses `Application state` per UIM application, polls up to 20 s for
`primary_gw_slot == target && usim_ready(target)`, restores the previous slot's
session when the target never comes up, and re-arms
`/etc/init.d/modem-boot-trigger` when the boot state has dropped out of `online`.
The failure is reported as `target_sim_not_ready` with the read-back slot. CI runs
`cargo test` and fails if the rollback disappears from the source.

### The SIM-slot capability had no writer (15 December 2026)

The switch guard was not the reason the control stayed unusable. `get_all`
reported `sim_slot: null` and `sim_switch: false` on a freshly booted device, so
the UI had no target slot to send and the button could never arm.

Cause: the capability was derived from `/var/run/wayne-radio/sim.json`, and
`sim_cache()` rejects any sample older than 180 s. Only `dashboard.uc` — the
retired page — ever wrote that file. A backend-only install therefore read a
missing or expired cache forever and reported "no slot" as if the modem had none.

`get_all` now samples `qmicli -d qrtr://<n> --uim-get-card-status` when the cache
is missing or stale, persists the result in the shape the dashboard used
(`primary_gw_slot`, `slots[].card_state`, `slots[].applications[].{type,aid,state}`,
`sample_uptime`), and derives the capability from that. The switch path always
sampled directly and is unchanged.

`1.3.4-r1` shipped the sample but passed `&None` into `qrtr_device()`, which
returns early on a missing modem pointer — the sample never ran and the result
was still null. `1.3.4-r2` threads the modem JSON from `get_all` into
`sample_uim()`, and a unit test pins the trap (`qrtr_device_needs_the_modem_json`).
Verified on device: cache deleted, one `get_all` call repopulates the file and
returns `sim_slot: 1`, `sim_switch: true`.

### SIM switch is now crash-safe and has a real recovery path (15 December 2026)

The owner report on testbuild-25.12.1-beta13 was more severe than a bad slot
guard: tapping "switch SIM" **crashed the modem permanently** (no modem object),
and a forced reboot to recover hung at the logo. Root cause, in two parts:

1. **The UIM change ran while ModemManager was polling.** `switch_sim_inner()`
   issued `qmicli --uim-change-provisioning-session` while MM was still running
   and still owned the qrtr device. MM polling the UIM while the primary-GW
   session moves is the trigger for the documented crash chain (firmware fatal →
   SSR → IPA use-after-free panic).
2. **Recovery called a script that does not exist.** `recover_modem()` ran
   `/etc/init.d/modem-boot-trigger restart`; that init script is not shipped in
   the ROM, so the call silently did nothing and the modem never came back.

This card fixes both, plus makes the crash survivable at boot:

- **Quiesce MM before the change.** The switch stops MM and verifies it is
  stopped (bounded) before touching the provisioning session; if MM cannot be
  quiesced the switch is refused with `mm_quiesce_failed`. The UIM change only
  happens while MM is off, then MM is restarted, re-enabled, and the bearer
  reconnected.
- **Verified recovery path.** `recover_modem()` now cold-boots the modem through
  `/sys/class/modem-boot/modem0/boot` (the same S97 point) and re-runs
  `wayne-dpm-open`. If no safe in-place restart is possible it returns
  `modem_needs_cold_reboot` — never a claimed success.
- **Crash guard on SYSTEM.** `wayne-modem-guard` persists a consecutive-failure
  counter (`/wayne-state/modem-fail-count`); after N=2 boots that never reached a
  usable modem, modem auto-bring-up is skipped so a crashing modem cannot hold
  the device at the logo. The counter clears once a stable paired modem is seen.
- **pstore persisted before `switch_root`.** `overlay-system/init` copies
  ramoops to `/wayne-last-crash` so the next hang is capturable, and preserves
  `/wayne-state` + `/wayne-last-crash` across OTA.

Full record: `docs/evidence/wayne-sim-switch-crash-fix-20261215.md`.

### Data-SIM switch survives reboot (17 December 2026)

The switch itself worked, but did not stick: the boot/recovery provisioning helper
`wayne-uim-activate` hardcoded slot 1 (compile-time `WAYNE_UIM_SLOT`), so any
reboot or background recovery re-activated slot 1 and silently undid the switch
(owner report 2026-12-17: switch said "moved to slot 2", then Primary GW was back
on slot 1 after recovery).

- The telemetry backend now persists the verified target to `/etc/wayne-sim-slot`
  (`slot=N` + `aid=<HEX>` lines) the moment Primary GW reads back on the target
  slot. A failed switch's rollback is persisted the same way.
- `wayne-uim-activate` reads that file (or explicit `--slot N --aid AA:BB:...`
  args override it); a fresh device with no state file still uses slot 1 + the
  default AID, so boot behaviour is unchanged.
- Net effect: switch to slot 2 → reboot → the boot gate re-activates slot 2 and
  the modem comes up on the new operator without touching the UI.
- Verified on device 18 Dec 2026 (`1.3.10-r1`): switch to slot 2 → reboot →
  `connected` on TELKOMSEL (slot 1 was XL Axiata). The in-place re-enable after
  a switch still fails (`modem_reenable_failed`); a reboot is the intended
  recovery, and `1.3.11-r1` says so in the message. Evidence:
  `docs/evidence/wayne-sim-slot-persistence-20261218.md`.
- `1.3.11-r2` adds a **Restart modem** action (`wayne.telemetry.restart_modem`
  writes `/sys/class/modem-boot/modem0/restart`) and raises the front-end RPC
  timeout to 300 s, because the SIM switch can outlive LuCI's 20 s default and
  used to surface as "no answer from wayne.telemetry". Verified on device 19 Dec
  2026: the restart brings the radio back in ~20 s without a reboot; it does not
  clear a wedged IPA, so a reboot is still required for data after a switch.
- `1.3.12-r1` adds an editable APN field to the Cellular tab. The write RPC validates the value, updates and commits `network.wwan.apn` and `wayne_dash.global.apn`, then verifies both by readback. The exact APK is pinned in the 25.12 assembler by immutable feed commit + SHA256; the 24.10 assembler version-gates its IPK. CI run `50961519946` passed source, frontend/backend tests, APK, and IPK jobs; no device install or APN change has been done yet.


## 24/25 user-facing app parity (12 December 2026)

The pinned 24.10.4 inventory contains 22 user-facing package identities and 19
app routes. The observed 25.12.1 beta7 rootfs is missing six packages:
Advanced, Guest WiFi, Mini Disk Manager, SMS Manager, iStore, and Tailscale
Community. The exact source inventories, route/ACL evidence, and image hashes
are recorded in [`docs/evidence/apk-app-parity.json`](docs/evidence/apk-app-parity.json);
that is a historical image audit, not proof about a newer build.

The 25.12.1 assembler now installs five data-only community apps as native
noarch APKs converted from checksum-pinned 24 IPKs. SMS Manager uses the existing
native APK port and is included in the same strict parity set. The real Tailscale
1.106.4-r1 APK is adapted only to remove the unavailable `kmod-tun` metadata
requirement for the reused vendor kernel; no foreign module is installed.

`check-app-parity.py` gates package identities, menu parents/routes, read ACLs,
and view/controller payloads. The offline fixture installed the APKs with the
actual APK solver against the pinned beta7 rootfs, with network, repositories,
and package scripts disabled; it passed all 22 package identities and 19 routes.
The five parity tests and all 17 existing 25.12 assembler tests pass. No ROM or
rootfs build, release, device action, or runtime-app claim was made. A new 25.12
image still needs its normal CI assembly before it can be said to ship this set.

## LTE boot readiness gate (8 December 2026)

**CI assembly passed on the first attempt:**
[split-ROM run 48038248296](https://github.com/DevHamid/wayne-openwrt/actions/runs/48038248296)
built fix commit `772414c50ca30c838d4cbe510be79b556398e0f4`, reusing kernel run
`44445539855` (`7b24eac854ce3d8d48ab76cc3b8ac0316ad27643`). Rootfs assembly,
boot packing, flashable ZIP checks and upload all passed. Actions artifact
`wayne-openwrt-2410-rom` is available under that run; no Release was published
and no image was installed. The artifact is CI evidence, not device qualification.

The ROM now gates **every supervised ModemManager launch**, including respawns,
not only the S98 DPM one-shot. Before any modem object exists, the worker requires
three consecutive successful DMS/NAS/UIM/WDA reads and a stable, driver-bound,
UP `rmnet_ipa0` ifindex. The wrapper reports the IPA net port immediately before
replaying unrelated cached events; its pairing guard sends only one accepted
synthetic add, rather than another add every second during initialization.

A non-respawning S99 procd worker encodes the runtime `mmcli --enable` recovery.
Native netifd uses the same exclusive lock and readiness helper instead of its
single early enable. A second check **after registration and saved-radio-policy
restore** re-enables only a disabled modem and requires fresh, stable paired
ports plus registered/connected state before native simple-connect. Enable writes
are capped at three per invocation; each MM/QMI request and the polling window
are bounded. Native netifd remains the sole bearer/IP/DNS owner. Autoconnect-off
skips the S99 fallback; other modem types retain their native protocol path.

Any `ipa2_deregister_intf failed` in this boot's kernel log latches a RAM-only
failure and refuses further guarded enable/connect attempts. Missing IPA binding,
a DOWN parent link, unknown/unpaired modem, or unreadable kernel health also
refuse readiness. There is no automatic modem restart, IPA reset, network restart,
or reboot. These checks establish necessary control-plane/binding conditions,
**not packet-flow proof or a repair of an already-corrupt IPA path**.

Source inspection found no configurable complete-port-set gate in the
[qcom-soc plugin](https://github.com/linux-mobile-broadband/ModemManager/blob/1.22.0/src/plugins/qcom-soc/mm-plugin-qcom-soc.c).
`creating modem with '2' ports` is not proof of missing net/QMI port names; this
gate tests service readiness as well. Do not treat radio-interface `9` alone as
fatal readiness: it is the DMS TD-SCDMA enum, and the
[MM mode converter](https://github.com/linux-mobile-broadband/ModemManager/blob/1.22.0/src/mm-modem-helpers-qmi.c)
can warn for it on an otherwise registered modem. The
[captured race/recovery](docs/evidence/wayne-lte-portpairing-rootcause-20261208.txt)
is retained unchanged. The historical supervised-proxy experiment is not shipped
as a proven fix by this change.

Offline shell/sysfs/QMI fixtures cover delayed and incomplete services, failed
and acknowledged-but-not-enabled requests, partial ports, poisoned/unbound IPA,
post-registration recovery, patch drift/idempotence, and fail-closed netifd hooks.
All image assembly is GitHub Actions-only (`build-2410-split-rom.yml`); the packed
rootfs gate requires the new worker, helper and rc.d link. **No phone or bridge
was contacted. Consecutive warm/cold boots and LTE traffic remain unqualified**
until the operator performs a clean recovery and authorizes a separate window.

## Live regression qualification (8 December 2026)

The running build marker was `4969544` (ImmortalWrt 24.10.4), but its backend
files already matched `af0766e` byte-for-byte. The installed `00_wayne.js` was
older: it still disabled Switch SIM and displayed the obsolete firmware warning.
Live `wayne.dashboard status` returned `sim_switch_supported:true`. The real
ubus control path moved Primary GW 1→2→1 with registration `home` and modem
`connected` after each request. The parser correctly uses slot 1's **USIM** AID
(`A0000000871002F230FF018907020000`), not its ISIM AID (`…1004…`).

Bluetooth has a `bt_power` rfkill platform controller, but no HCI adapter,
`bluetoothctl`, `hciconfig`, or BlueZ daemon; pairing/tethering is not shipped.
The existing ubus on/off path read back `soft=0` then `soft=1`, ending off.
The control now explicitly checks the soft-block state and permits an off request
even when hardware-blocked; a native ucode negative-control fixture reproduces
the previous refusal. The UI labels the operation **Bluetooth power** and separates
quick-action power state from the Radio page's opt-in durable band/mode policy.
Independent regulator readback also showed `pm660_l6`, `pm660_l9`, `pm660_l19`,
and `pm660l_bob_pin1` change from `0 disabled` to `1 enabled` and back to
`0 disabled` during the ubus round trip. This verifies removal of these power
votes; battery-current savings have not been measured.

The radio persistence check on the current installed helpers is recorded below;
CI-built full-image deployment and that image's controlled reboot proof remain
pending. Source and live-overlay observations do not certify a new OTA image.

## Status → Overview: stock System only

**Status → Overview** shows only the stock System details (hostname, model, SoC,
CPU, firmware/kernel, local time, uptime, load average). The Pocket-Modem
overview and battery-charge tiles were removed from the page; the modem controls
and battery/charge management remain on the dedicated **Wayne Modem** page. The
dashboard RPC (`wayne.dashboard`) is unchanged and still powers the modem page.
The ROM selects the installed **luci-theme-shadcn**.

- Battery percentage, charging status and temperature come from the phone's actual
  `/sys/class/power_supply/*` entry whose `type` is `Battery` (on Wayne:
  `/sys/class/power_supply/battery`). Missing/invalid readings are unavailable,
  never fabricated zeroes. Temperature is converted from tenths of a degree.
- LTE shows operator, state, RSRP/RSRQ/RSSI/SNR and measured active band. It reuses
  the existing Wayne radio cache for serving-cell/band data and makes one passive
  QMI NAS signal query; it never presents the allowed-band mask as an active band.
- Wi-Fi shows each configured AP's SSID, runtime channel and hostapd client count.
  A stopped AP's configured channel is explicitly distinguished from a live channel.
- Confirmed actions: airplane mode (cellular + Bluetooth), mobile data,
  Wi-Fi, Bluetooth radio power, separate **Front flashlight** and **Back flashlight**, restart and
  graceful power off. Airplane mode **leaves Wi-Fi running**: with cellular off the
  AP is this device's only uplink, so its clients keep their path. It saves the
  prior cellular/data/Bluetooth state in RAM for explicit restoration and records
  no Wi-Fi radios; a restore file written by an older build still parses, but its
  `radios[]` is ignored on restore. `status.airplane.verified` is true only when
  cellular is observed off **and** Wi-Fi is observed up (plus Bluetooth off when
  supported). The Wi-Fi control stays enabled while airplane mode is on; cellular
  and Bluetooth controls do not. The torch is a plain LED, not a radio, so it stays
  available in airplane mode. USB management is kept intact; radio toggles are
  temporary until reboot. Power-off requires the physical button to start the
  phone again.
- **Switch SIM is working and on-device verified.** MM's physical-slot API is
  unsupported by this modem, but the separate UIM Change Provisioning Session
  (0x0038) with the `primary-gw-provisioning` session type is honored. Moving that
  session to the other populated USIM switches the data card; verified both
  directions through the dashboard path, reversible, no reboot. Requires a present
  USIM with a readable AID in both slots. See
  [live evidence](docs/evidence/wayne-sim-switch-live-verified.txt).
  [SIM-switch investigation and exact historical evidence](docs/wayne-sim-switch-investigation.md).
  Bluetooth is radio power only,
  not a pairing/tethering implementation.

The narrow `wayne.dashboard` ubus object has read-only `status` and separately
write-ACLed `control`; there is no browser-granted arbitrary exec, sysfs write or
UCI access. The status include uses LuCI's existing poll loop, throttles its own
hardware reads to ten seconds and keeps focused controls mounted across refreshes.
Assembly and packed-rootfs CI gates require every dashboard file.

On-device verification includes live tiles plus data/Wi-Fi/airplane/Bluetooth
round trips and a flashlight on/off round trip through the real ubus control path,
which drove the rear PM660L torch LED to full scale and back to zero.
That airplane round trip predates the "Wi-Fi stays up" contract: the new behaviour
is verified offline with the native ucode fixture (fake hardware, real interpreter)
and a jsdom render of the modem page, not yet on hardware.
The front LED is also exposed: `led:torch_2` sets its current (90 mA), while
`led:switch_1` enables it. Front-only, back-only and simultaneous operation were
verified through live ubus requests and independent sysfs reads, ending with both
off and without rebooting. This is control/readback evidence, not an optical
measurement. See the [complete LED inventory and front/back evidence](docs/evidence/wayne-front-back-flashlight.md).
Restart/power-off confirmation dialogs were cancelled; their fixed command
scheduling is tested with isolated native ucode fixtures, not a claimed physical
power-cycle test. See [dashboard evidence and source references](docs/evidence/wayne-dashboard.md).

## Charge limit and automatic low-battery shutdown

The PM660 SMB2 charger supports **charge-current inhibition**, not qualified
battery-isolating USB bypass. `wayne.charge` and the Status overview charge form
provide an opt-in 50–100% ceiling with hysteresis (default disabled, recommended
80%, resume at 75%). The controller uses a separate Qualcomm restricted-FCC vote;
it never suspends USB input or disables thermal/JEITA protection. Enable at 100%
and release were verified through real ubus + independent sysfs readback.

The same supervised 30-second loop now has a separate clean-shutdown safeguard:
`shutdown_enabled` defaults to `1` and `shutdown_percent` defaults to `3`. It
requires two consecutive readings at or below the threshold, no USB presence, and
battery status `Discharging`; a charging or recovered sample resets the debounce.
The one-shot latch is persisted in `/var/run` before scheduling the existing
`/sbin/poweroff` graceful action, and status/LuCI expose the threshold, capacity,
USB state, debounce count and fired state. The offline ucode fixture covers the
threshold, charging safety, debounce recovery, disabled policy, validation and
once-only scheduling. No shutdown was triggered on the phone during verification.

Existing userdata `media/0` is available **read-write at `/mnt/sdcard`, `/sdcard`
and `/emulated/0`**. The S12 `wayne-sdcard` service mounts ext4 normally and
binds only the media directory; Android UID/GID and permissions are preserved.
Its `check` action verifies rw flags and create/read/remove access through all
views. LuCI's native mount inventory sees it. `/etc/config` remains on SYSTEM;
userdata is not an active overlay. No formatting, repair, raw partition writes
or SMB exposure is performed. Normal ext4 journal recovery is allowed.

See [charging/storage capability audit, controls, evidence and rollback](docs/wayne-power-storage-capabilities.md).
The new overlay code is live-tested and wired into assembly; a new ROM clean
flash and authenticated browser QA are not claimed.

## 1. Project overview and current status

The project runs an OpenWrt userspace on the phone's vendor Android Linux **4.19** kernel. ImmortalWrt **24.10.4** remains the production baseline. The parallel **25.12.1 TESTBUILD** reuses the same kernel/modules and split-ROM packaging; it is not a new kernel port and is not hardware-qualified.

| Area | Current result | Boundary |
|---|---|---|
| Boot | ImmortalWrt boots on the real phone. | Final clean-flash and release-image acceptance remain open. |
| SIM / LTE | SIM activation and LTE registration work; the phone has loaded a real HTTPS page over LTE. | The SIM's carrier plan/walled-garden restricts general public internet access. |
| Wi-Fi on the installed system | WPA2 AP works; boot-time exhausted netifd retries are re-armed after PHY readiness (see below). | Warm reboot verified with the fixed loader; cold boot and a clean flash of this fix remain unverified. One band at a time. |
| Wi-Fi client routing | AP → `br-lan` → DHCP → legacy iptables NAT → `rmnet_data0` works end-to-end on the tested installed system and survives reboot. | A carrier walled-garden may still deny specific destinations. |
| Radio status UI | **Network → Wayne Radio** displays signal, Cell ID, and active band. | This is a status surface; do not infer unverified write controls from it. |
| Fresh-flash Wi-Fi | **Open gate.** A clean flash does not register the Wi-Fi PHY. | Root cause is the kernel image lacking the QRTR service registry needed by the WLAN firmware handshake. A registry-bearing build is in progress. |
| Modem crash fixes | Source fixes address an IPA SSR notifier deadlock and a DIAG-drain under-read. | The current in-flight build and device behavior still require verification. |
| Final product | Not yet accepted. | Clean recovery install, radios, recovery/update behavior, and other final-image checks remain. |

The current fresh-flash candidate uses `debug/wayne-wlan-sfr-v2`, which includes QRTR registry commit [`3086e402`](https://github.com/DevHamid/LKGeek_sdm660/commit/3086e402). Build [47427041192](https://github.com/DevHamid/wayne-openwrt/actions/runs/47427041192) is in progress. Separately, the modem-restart notifier fix is kernel commit [`5e2b91dcae6c`](https://github.com/DevHamid/LKGeek_sdm660/commit/5e2b91dcae6c); the DIAG-drain buffer fix is repository commit [`0bad21e`](https://github.com/DevHamid/wayne-openwrt/commit/0bad21e). These are source/build facts, not evidence that the in-flight image has passed a fresh flash and hardware retest.

## 2. Hardware, kernel, and boot architecture

### Target platform

- Phone: Xiaomi Mi 6X, device name **wayne**.
- SoC: Qualcomm SDM660, ARM64.
- Kernel: vendor-derived Linux **4.19.325** tree (`LKGeek_sdm660`), carrying the board's device support and Qualcomm modem/WLAN drivers.
- Userspace: ImmortalWrt **24.10.4**.
- The modem and WLAN startup depend on Qualcomm's modem/QRTR/IPA and ICNSS/WLFW integration. A userspace version number does not make a foreign kernel module compatible with this device kernel.

### Split boot/system layout

The product image separates the kernel bootstrap from the full system:

```text
boot.img
  ├─ vendor kernel + device tree
  └─ tiny static BusyBox bootstrap
       └─ locates PARTNAME=system, mounts SYSTEM as ext4,
          validates /sbin/init, then switch_root → procd

SYSTEM (ext4)
  └─ ImmortalWrt root filesystem, services, packages, and firmware

userdata
  └─ existing media/0 exposed read-write at /mnt/sdcard (/sdcard, /emulated/0; not extroot)
```

The bootstrap locates partitions by their `PARTNAME` metadata rather than assuming a partition number. The full initramfs image is useful for tests but does not validate the product's SYSTEM-partition handoff. Live mount/fstab inspection confirms SYSTEM is currently the read-write root and config store; userdata is not mounted as `/overlay`. A future userdata extroot design must account for existing Android media and must not repurpose it without a backup. Comprehensive persistence and final recovery behavior remain acceptance items.

### Charger-insertion auto-boot

A Wayne-scoped kernel patch enables the PM660 USB-charger PON power-on source. That gives the PMIC a path to start the application processor on later USB insertion; SMB2's runtime `usbin-plugin` IRQ alone cannot wake a fully-off SoC. Whether the PMIC setting survives shutdown and whether vendor LK/aboot launches the OpenWrt kernel still require on-device validation. OpenWrt already enters procd normally when the kernel is launched, so no charger-mode reboot hook was added. See the [source audit and test gate](docs/charger-auto-boot-source-audit.md).

### Kernel and module matching

Build kernel modules from the exact same kernel artifact as `Image.gz-dtb`. Do not mix modules from another kernel build, generic ImmortalWrt `kmod` packages, or a foreign kernel release. Keep the resolved kernel configuration and source provenance with every image. The in-kernel QRTR service registry is required for the current clean-flash WLAN handshake; a kernel source branch or a green CI job alone is not enough—check the artifact metadata and then test on the phone.

## 3. Build and artifact flow

The build is split into a kernel artifact and a 24.10 recovery ROM:

1. **Build OpenWrt Wayne** (`.github/workflows/build.yml`) builds the selected vendor-kernel ref and uploads the kernel, matching modules, static tools, and source metadata as `wayne-openwrt`.
2. **Build Wayne 24.10 split ROM** (`.github/workflows/build-2410-split-rom.yml`) reuses a successful kernel run; it does not compile a second kernel. It assembles the pinned ImmortalWrt 24.10.4 rootfs with matching modules and Wayne overlays, then packages the split boot/SYSTEM image.
3. The ROM workflow produces `wayne-openwrt-rom.zip`, `rom-boot.img`, `rootfs.tar.gz`, a manifest, and the project's custom `wayne-sysupgrade.bin` bundle. Release assets and Actions artifacts are separate delivery paths; inspect the exact run and artifact you intend to install.

A manual split-ROM run accepts a required `source_run`, an optional `source_sha` to pin that run's commit, and an optional `release_tag`. The source run must have succeeded and contain the required kernel artifact. The assembled image records provenance in `/etc/wayne-build.json` (repository commit, source run, kernel/rootfs hashes, and package additions).

**Current WLAN build check:** the split-ROM workflow inspects `kernel-source.txt` for `qrtr_registry=present`, but currently emits a warning rather than failing the build when the registry is absent. For the clean-flash fix, inspect this metadata yourself and reject an absent registry even if the workflow is green. The active candidate is build [47427041192](https://github.com/DevHamid/wayne-openwrt/actions/runs/47427041192); its completion and on-device test are still pending.

Useful offline checks, also run by the ROM workflow, include:

```sh
python3 scripts/test-2410.py -v
python3 scripts/test-router.py -v
python3 scripts/test-wireless-uci.py -v
node scripts/test-wayne-radio.cjs
python3 scripts/test-upgrade.py -v
sh scripts/test-ota.sh
sh scripts/test-usb-gadget-bringup.sh
```

These validate source and packaging contracts. They do not replace recovery installation, cold boot, association, DHCP, LTE traffic, or other physical-device acceptance tests.

## 4. Flash and install

### First installation / clean baseline

The intended product installation is a **matched TWRP/OrangeFox recovery ZIP**. It installs the boot image and SYSTEM root filesystem as a pair; do not mix a development boot image with a rootfs from another build. The recovery ZIP is the project path for a PC-free install—fastboot is not the finish-line requirement.

The current image is not yet a finished release: a fresh flash was observed to boot LTE but not register the Wi-Fi PHY. Wait for the registry-bearing ROM and its clean recovery-flash test before treating the current release artifacts as the completed pocket router. Preserve a working recovery route and backups before any device write. Do not modify EFS, modem calibration, modemst, or other protected radio storage as a Wi-Fi troubleshooting shortcut.

### System updates

Wayne ships a working native `/sbin/sysupgrade` and LuCI manual firmware-upload path. `/lib/upgrade/platform.sh` is a Wayne-specific override that accepts ONLY the project's custom `WAYNEUP1` `wayne-sysupgrade.bin`, then delegates to `/usr/lib/wayne/wayne-sysupgrade` and `wayne-ota`; stock OpenWrt/sysupgrade and LuCI auto-upgrade images are rejected by magic. The bundle is distinct from the full recovery ZIP.

So the on-device update flow is: copy `wayne-sysupgrade.bin` to the phone, then `sysupgrade --test /path/wayne-sysupgrade.bin` to validate, and `sysupgrade -c /path/wayne-sysupgrade.bin` to install config-preserving (boot + system only, warm reboot, no recovery flash). `/usr/lib/wayne/wayne-sysupgrade <file>` remains the direct equivalent. LuCI → System → Custom Commands / firmware upload reaches the same hooks.

LuCI's *Flash image* page does not run `sysupgrade` inside the ubus request: rpcd SIGKILLs a `file.exec` child at its exec timeout (`uci get rpcd.@rpcd[0].timeout`, 30 s on Wayne) and waits for its pipes to close, which is shorter than a Wayne install and used to abort it silently after Continue. The page now calls `/usr/sbin/wayne-web-flash`, which validates the argument vector and the `WAYNEUP1` magic, moves its own stdio to `/tmp/wayne-web-flash.log`, and starts `sysupgrade` under `setsid` in a new session. If a web flash ever appears to stall, read that log over SSH before retrying — the install may simply be running detached.

The updater is not an A/B or atomic update path. Its checksum checks establish integrity, not authenticity; power-loss safety and rollback/interruption behavior have not been fully qualified. Never use `-F` on a foreign image, and note config carry-over is the bootstrap's `/etc/config` backup (so `-n` cannot suppress it). For the install format and audit limits, see [upgrade and release audit](docs/upgrade-release-audit.md).

### Release page: 24.10.4 + 25.12.1 TESTBUILD + USB (17 December 2026)

One page carries all three images, built in parallel from main @6b4cbb6:
<https://github.com/DevHamid/wayne-openwrt/releases/tag/wayne-24.10.4-25.12.1-usb-20261217>
(the lane pages stay as their source of record: `testbuild-24.10.4-beta22`,
`testbuild-25.12.1-beta22`).

| Lane | Flashable | OTA |
|---|---|---|
| 24.10.4 (opkg) | `immortalwrt-24.10.4-wayne-openwrt-rom.zip` | `immortalwrt-24.10.4-wayne-sysupgrade.bin` (sha256 `60b1376f…4952`) |
| 25.12.1 TESTBUILD (apk) | `immortalwrt-25.12.1-testbuild-wayne-openwrt-rom.zip` | `immortalwrt-25.12.1-testbuild-wayne-sysupgrade.bin` (sha256 `5d0c3187…38b61`) |
| USB rescue (EXPERIMENTAL) | `usb-boot-usb.img` + `usb-rootfs-usb.img.xz` | — |

Both ROM lanes install `luci-app-wayne-modemmanager` **1.3.8-r1** and reuse
kernel run **49979968106**, i.e. `DevHamid/LKGeek_sdm660` ref
`feat/le9uo-switch-zstd` @ `4ab331b` (`Image.gz-dtb` sha256 `ca27fe26…`,
`ipa_v2_rmnet_parent=ci-applied`, `qrtr_registry=absent` — userspace
`qrtr-ns` serves discovery). The QRTR EAGAIN fix (bounded POLLOUT retry in
`libqrtr-glib`) is rebuilt in both lanes.

Provenance ships inside each image: `/etc/wayne-kernel-source.txt` and
`kernel_source` in `/etc/wayne-build.json`.
`scripts/verify-release-artifact.py` opens a `wayne-sysupgrade.bin` and checks
the container digests, that file, the installed app version, `diag-reader`,
`wayne-modem-guard`, `wayne-modem-quiesce.sh`, `wayne-radio-boot`, and the
bundle strings; both beta22 lanes pass it. `scripts/publish-combined-release.py`
builds the combined page by copying each lane's assets under a lane prefix.

The app pin stays enforced: `assemble-2512.py` pins `WAYNE_APP_VERSION`/
`WAYNE_APP_SHA256`, and `assemble-2410.py` refuses to assemble if the feed
resolves anything other than `WAYNE_APP_PIN`.

Not verified: nothing on this page has been flashed or booted.

### One-command device run: `scripts/device-ota-run.sh` (15 December 2026)

The device window used to be a dozen remembered steps. It is now one command on
the owner's PC (the machine that can reach the phone over USB-ECM):

```sh
./scripts/device-ota-run.sh                 # 24.10.4 lane, validate only
./scripts/device-ota-run.sh --lane 2512 --install
```

It downloads the asset **to the PC** (never straight from the phone), checks the
sha256 against the release `SHA256SUMS`, copies it to `/tmp` on the phone,
re-checks the hash there, runs `sysupgrade --test`, and only installs when
`--install` is passed. `-c` (keep config) is the default; `-n` requires
`--clean`. After the install it waits for the management path to return and then
runs `scripts/verify-pocket-modem.sh`, writing the `CHECK|…` lines to
`docs/evidence/device-ota-<tag>-<lane>.txt` and exiting non-zero on any `FAIL`.

The wait loop never power-cycles, never re-runs the install and never unplugs:
a staged OTA legitimately shows ECM carrier=0 and a silent ACM console for
several minutes while the bootstrap backs up and extracts, and a second kick in
that window is how the phone ends up at the logo.

`scripts/test-device-ota-run.py` covers the guard rails offline with stubbed
`gh`/`scp`/`ssh`: a failed `--test` must abort before the copy, a sha256 mismatch
must never reach the phone, the default run must never install, `--clean` must
produce `-n`, and a `FAIL` line must make the run exit 1. It runs in the
`Modem menu and dashboard offline tests` workflow.

### Crash evidence survives the crash: `/etc/init.d/wayne-crashlog` (16 December 2026)

pstore on this device holds `console-ramoops-0`, `dmesg-ramoops-0` and
`dmesg-ramoops-1`. They live in reserved RAM: they survive a reboot, they do not
survive a battery pull, and the **next** crash overwrites them. Until now the
only copy was the bootstrap's `console-ramoops*` snapshot into
`/wayne-last-crash`, and the console record is empty whenever no serial console
was attached — which is exactly the interesting case, because the dmesg records
carry the backtrace.

`wayne-crashlog` runs at `START=10`, before `wayne-modem-guard` and before
anything else touches state. On the first boot after a crash it copies every
`/sys/fs/pstore/*` entry to `/wayne-state/crash/<UTC stamp>/`, writes `meta.txt`
(kernel, `/etc/wayne-build.json`, file list) and a greppable `summary.txt`
(`Kernel panic`, `Unable to handle kernel`, `PC is at`, `Call trace`,
`Task starvation`, `watchdog`), keeps the newest three captures, and only then
clears pstore so the next crash is unambiguous. Clearing is skipped if the copy
did not land, so a crash during capture loses nothing.

`scripts/test-crashlog.py` pins that behaviour offline (copy all three records,
clear after copy, keep three, no-op on an empty pstore, `START=10`), and
`verify-pocket-modem.sh` reports `crashlog-service`, `pstore-live`,
`crash-last` and `crash-summary` on the device.

### A shut-down Q6 is the "modem gone completely" state (16 December 2026)

After a failed SIM switch the modem reads as dead: `/sys/class/modem-boot/modem0/state`
is `online`, but every QMI service answers error 48/49, ModemManager is not
running, and the boot gate logs `enable readiness expired; no connect or restart
attempted`. The modem is not gone — it is **shut down**:

```text
qmicli -d qrtr://0 --dms-get-operating-mode
	Mode: 'shutting-down'
```

Nothing in the stack ever set it back. One command recovers it in place, with no
reboot and no power cycle:

```sh
qmicli -d qrtr://0 --dms-set-operating-mode=online
```

Observed on the device: mode `shutting-down` → `online`, then the readiness gate
passed (`stable DMS/NAS/UIM/WDA and bound UP IPA; allowing first MM probe`),
ModemManager started, and netifd reported
`modem available at /org/freedesktop/ModemManager1/Modem/2` with `rmnet_ipa0` UP.

Two related facts found on the same device:

- `echo 0 > /sys/class/modem-boot/modem0/boot` fails with `Invalid argument`; the
  node only accepts `1`. A power cycle therefore needs the separate write-only
  `restart` node. The backend used to write `0` and believe it had cycled the
  modem.
- `wayne-modem-ready` now calls `dms_revive` before it starts polling, so a boot
  that follows a crash no longer waits out the 180 s window and leaves MM down.

The UIM side is separate: with the Q6 shut down, the card stays in
`Application state: 'detected'` and the primary-GW activation is rejected
(`QMI error 3`). It came back only after the operating mode was restored.

### The SIM-activation AID must match the card in the slot (16 December 2026)

`wayne-uim-activate` sends the UIM `ChangeProvisioningSession (0x0038)` request
to open the primary-GW provisioning session. It used a hardcoded placeholder USIM
AID (`A0 00 00 00 87 10 02 F2 30 FF 01 89 07 02 00 00`) for slot 1. The slot-1
card's real USIM AID on the test phone is
`A0 00 00 00 87 10 02 FF 86 11 04 89 FF FF FF FF`. When they differ the modem
rejects the activation with `QMI error 3`, the primary-GW session never opens, and
`S98 wayne-dpm-open` refuses to start ModemManager (`UIM activation failed;
refusing MM probe`) — the modem then reads as "gone" for the whole boot.

Observed on the device (2026-12-16):

```text
Slot [1]: usim (2), state detected, Application ID A0:00:00:00:87:10:02:FF:86:11:04:89:FF:FF:FF:FF
Slot [2]: usim (2), state detected, placeholder/unknown-plug AID
```

The AID constant was updated to the slot-1 value. The header TODO stands: the AID
should be read dynamically from `GetCardStatus (0x002F)` so a SIM swap does not
need a rebuild.

## 5. Radio services

### LTE / built-in modem

The current modem path combines the Qualcomm modem services over QRTR with the IPA data interface and native OpenWrt networking:

```text
SIM activation → modem online/registered → managed data bearer
→ rmnet_data0 → netifd address/route/DNS → carrier network
```

The SIM activates with one command and registers on LTE. The phone itself has loaded a real HTTPS page over LTE. This confirms a working route to a permitted service; it does not mean every public site is reachable. The observed carrier walled-garden is a SIM/carrier-plan restriction, not evidence that the phone's software data path is broken.

`wayne-diagd` performs the DIAG driver's required mask handshake and drains `/dev/diag`; a bare `cat` does not satisfy that handshake on this kernel. A short-read bug in that daemon's buffer sizing was fixed in commit `0bad21e`. The kernel's IPA subsystem-restart notifier deadlock was addressed by moving the post-shutdown Q6 pipe reset out of the SSR notifier (kernel commit `5e2b91dcae6c`). Verify both fixes in the built image and on the device; do not equate merged source with a completed soak test.

Detailed point-in-time records: [LTE r24 startup/recovery contract](docs/lte-r24-startup-recovery.md), [historical crash analysis](docs/crash-analysis-20261126.md).

### Radio setting persistence across reboot

**Verified on the live 24.10.4 phone on 8 December 2026 with exactly one
controlled reboot:** the distinct mask `eutran-1|eutran-3|eutran-8` and mode
`allowed: 2g, 4g; preferred: 4g` matched before and after reboot. Boot ID changed
from `996716e9-949c-45b2-aa90-88adc09b8699` to
`b04459ea-53d1-4f9b-8a15-f3200ee1fc45`. At the post-boot observation the modem
was `connected`, registered `home` on LTE; WWAN had its native address/default
route and hostapd reported `ENABLED`, SSID `ImmortalWrt`, channel 36 / 5180 MHz.
The fresh boot outcome reported `ok=true`, `applied=true`, `verified=true`,
`Saved policy restored and registration verified`.

The earlier combined test failed because its hook ran during initial GSM
registration and exited before LTE. The installed fix now defers a validated
policy whose access technology is not ready, releases the shared lock between
readiness polls, and retries only an explicit no-write `retryable` result.
Failed/uncertain RF setters and active-bearer skips are terminal; the readiness
loop is bounded (90 iterations, with two-second sleeps plus command time).
This successful boot proves combined restore with the deferred implementation;
it does not prove that this boot traversed the GSM-defer branch.

After the test, the exact recorded everyday full-band mask and
`allowed: 2g, 3g, 4g; preferred: 4g` were restored, saved policy cleared, and
`reapply_boot=0` / `allow_changes=0` read back. LTE reconnected and Wi-Fi remained
`ENABLED` on the same post-test boot. No flash, recovery write, modem restart,
userdata operation or second reboot was performed. See the
[sanitized command evidence](docs/evidence/wayne-radio-single-reboot-20261208.json)
and [earlier failed test](docs/evidence/wayne-radio-persistence-20261208-fail.txt).
This qualifies the installed helpers, not a subsequently built clean-flash image
or modem NV persistence. Offline verification passed: `node scripts/test-wayne-radio.cjs`
reported **19 passed**; `python3 scripts/test-2410.py` ran **37 tests, one skipped**
with `OK`; shell syntax and `git diff --check` passed. The applied value is written to UCI
(`wayne-radio.policy`) **only after** verified modem readback; refused values
are never stored.

Restoring it is guarded (`wayne-radio.main.reapply_boot`), and since the
radio-gating fix it ships **enabled** (`'1'`): a saved policy is meant to survive
a reboot. The test below was run with it set to `0` by hand, so that run proves
the manual opt-in path, not the shipped default.

- `S99wayne-radio-boot` runs `/usr/lib/wayne/wayne-radio-boot`, which exits unless
  the owner enabled boot re-apply, waits for a registered modem (the DPM/UIM/MM
  bring-up stays the owner of modem start), and takes the same `flock` as the
  collector and the live control endpoint.
- `wayne-radio.uc boot_apply` skips instead of writing when the saved mode/band is
  no longer advertised, would exclude the currently registered serving band, or the
  modem has an active bearer. It sends one setter per setting, then requires
  **sustained** registration (not just an acknowledgement) before it re-arms the
  boot latch.
- If verified registration is lost, it restores the previous policy once, leaves
  boot re-apply disabled, and logs the outcome. No reset, MM restart, bearer
  disconnect, RF-setter retry loop or reboot is ever attempted. Readiness-only
  deferral does not consume the interruption latch or send an RF write.
- Exact EARFCN/PCI lock remains unqualified and is not persisted. SIM switching
  is a separate verified dashboard capability, not a saved band/mode policy.

### LTE boot reliability: open, not fixed

Repeated reboot investigation found the current kernel exposes a real
`rmnet_ipa` parent and MM already grabs **both** `qrtr0` and `rmnet_ipa0` before
failure. The observed repeated failure is a broken QMI-proxy connection followed
by QRTR reprobes, not a demonstrated wrong port pairing. Six boots were captured
under differing diagnostic setups; three showed real HTTPS traffic, but these
are not consecutive passes of one permanent fix. The next original-binary
control reboot lost USB-ECM carrier and did not answer serial probes. Root cause
and reliable-every-boot acceptance remain open; no speculative modem fix was
shipped. See [boot evidence, interference caveat and rollback inventory](docs/lte-boot-qmi-transport-investigation.md).

### Wi-Fi and client-to-LTE routing

#### Boot AP regression: late PHY and exhausted netifd retries

A real reboot reproduced the reported failure on the installed 24.10.4 image
(repository `4969544`, kernel source run `47671462352`). This is **not** the
historical missing-PHY failure described later: ICNSS reaches `WLAN FW is ready`
at about 66 seconds and `phy0`/`wlan0` exist, but the AP is down.

The native mac80211 handler runs earlier, cannot resolve the PHY, calls
`wireless_set_retry 0`, and leaves netifd with `retry_setup_failed=true`.
The later loader used `wifi reload`, which on the installed wifi-scripts is
only `ubus call network reload`. Unchanged wireless UCI does not clear this
exhausted-retry state. Even `network.wireless up` alone was a negative control;
wireless **down then up** cleared the latch and started hostapd.

`configure_wireless()` now calls native `wifi up` once at the existing
post-PHY handoff, instead of `wifi reload`. Its down/reload/up sequence re-arms
netifd with the now-present PHY, preserving the single native AP owner. This
is not a delayed restart watchdog: there is no new polling/restart loop,
modem restart, wpad restart, or SSID/encryption/network rewrite. Existing
user-disabled radios remain disabled by UCI; newly detected extra radios
retain the existing disabled-by-default policy.

The detector-clobber hypothesis was tested and rejected for this failure:
`default_radio0`, WPA2 settings and radio enablement survived boot and an
explicit `wifi config` byte-for-byte. The failed boot had `disabled=false`,
`autostart=true`, `up=false`, `retry_setup_failed=true`, and no hostapd BSS.
With the fixed loader, boot `9b40ec22-b2e5-4c59-a6e0-67850e08aa56`
reached hostapd `ENABLED`, SSID `ImmortalWrt`, channel 36 / 5180 MHz without
a manual radio toggle. Allow the existing late boot services to finish
(about two minutes on this device), not merely for SSH to become reachable.
Cold power-on and clean flashing an image containing this exact fix are
**still separate, unverified acceptance gates**. Earlier release claims below
must not be treated as evidence for this regression fix.


The WLAN chain depends on the modem-side QRTR services and the WLAN firmware handshake. “QMI connected” is an intermediate step, not proof of `FW_READY`, a registered PHY, or a working AP. With the registry-bearing kernel, the intended sequence proceeds through WLFW/ICNSS, firmware-ready notification, PHY registration, and AP start.

On the currently installed system, the WPA2 AP is manageable through native LuCI **Network → Wireless** and returns after reboot. Clients are served through:

```text
AP → br-lan (192.168.3.1/24) → DHCP → legacy iptables NAT/forward
   → rmnet_data0
```

This end-to-end client path is working and reboot-persistent on the tested installed system. The kernel includes legacy netfilter/iptables support but lacks nftables, so this image uses `firewall3`/legacy `iptables` rather than nftables-only `firewall4`.

A PHY that does not register is an earlier firmware/ICNSS bring-up failure, not a DHCP failure. The [source audit](docs/wifi-bringup-source-audit.md) traces the selected legacy ICNSS path, WLFW helper packaging and capability gates. QRTR registry presence alone is not a diagnosis: the current baseline can use userspace `qrtr-ns`, and an older missing-helper artifact is not proof of the current image's failure. Fresh-flash operation of each new image requires verification.

The supported configuration is one band at a time. Concurrent 2.4 GHz and 5 GHz operation is intentionally skipped because the qualified runtime reports no usable dual-band concurrency. See the [dual-band safety assessment](docs/wayne-dbs-safety-assessment.md) for its evidence and limits, and the [source bring-up audit](docs/wifi-bringup-source-audit.md) for ICNSS/WLFW, AP/STA routing, source fixes and the hardware verification matrix.

## 6. LuCI / WebUI

| Page | Purpose | Current status |
|---|---|---|
| **Network → Wireless** | Native OpenWrt wireless configuration: SSID, security, band/channel, enablement. | The tested AP uses WPA2 and is editable here. A clean-flash PHY failure still blocks the page from managing a working radio until the kernel fix is installed. |
| **Modem → Wayne Modem Manager** | One package (`luci-app-wayne-modemmanager` from the wayne feed), one menu entry, three tabs: **Dashboard** (live LTE signal, traffic, device vitals, quick actions), **Modem & bearer** (state, registration, connected bearer: interface, IPv4/IPv6, gateway, DNS, MTU, RX/TX, session; connect/disconnect/enable/disable, APN), **Radio** (operator, serving + neighbouring cells, active band/frequency, SIM slots; band-mask, network-mode and data-SIM controls). | Reads the **connected data bearer** (the one carrying `rmnet_data0`), not the empty default-attach EPS bearer, so data fields show live values. Radio writes are armed-gated (arm once, then live), validated against the modem's supported list and read back after apply; the write state is published by `radio-lib.uc` (`state_settable`), so an armed connected modem is settable while `connecting`/detached stay refused. A verified setting is saved to UCI and, with boot re-apply on by default, restored after registration (unadvertised values skipped, serving-band coverage checked, previous policy restored once on failure). Data-SIM switching runs the qualified UIM primary-GW path through the radio write endpoint. Exact EARFCN/PCI lock is **not offered**: stock MM/qmicli has no channel setter, so the page states the limitation as text instead of a dead input. The legacy `luci-app-wayne-modem` / `luci-app-wayne-radio` packages, menus, ACLs and views were removed from the ROM. |

### First in-place OTA, and the bundle it shipped (2026-12-15)

The `sysupgrade.bin` path finally ran end to end on hardware. Sequence proven:
`/sbin/sysupgrade --test` accepted the container (`rc=0`), then `/sbin/sysupgrade`
without `-n` saved the config, handed the payload to `wayne-ota`, which verified
both checksums, backed up `boot.prev`, wrote and read back the boot image, and
rebooted. The bootstrap then verified the archive, replaced the SYSTEM tree,
restored `/etc/config` and handed off.

Two things worth recording:

- **`console=` is absent from the donor cmdline**, so every `bootstrap:` line goes
  to a console nobody can see and `/dev/ttyACM0` stays silent during an install.
  A boot image with `console=ttyGS0,115200` appended to `extra_cmdline` makes the
  whole install observable and is now the diagnostic default for OTA work.
- **The install window looks like a dead phone.** ECM only comes up after
  `switch_root`, so for the several minutes the bootstrap spends backing up the
  old tree and extracting the new one, the host sees an enumerated gadget with
  `carrier=0`, no SSH and a silent ACM. Do not power-cycle it; wait for the link.

The image that resulted was correct in every respect except its frontend: see
"stale bundle" below.

### The SDK jobs packaged a stale frontend (2026-12-15)

`luci-app-wayne-modemmanager` 1.3.1-r1 installed a React bundle with no theme
controls in it, although the source and the harness both had them. Cause: the
`ipk`/`apk` jobs declared `needs: app` but never downloaded the payload that job
uploaded, so the SDK packaged `files/` exactly as committed in git — a bundle
from months earlier. Version bumps moved the number, not the code.

Fixed in the feed by installing the built `app.js` and `wayne.telemetry` into the
package tree before linking it into the SDK, and failing the job when the bundle
lacks the markers the current UI requires. Verified by unpacking the shipped
package, not by trusting the version string.

### Band/mode persistence control restored (1.3.5-r1, 2026-12-15)

The redesigned app had dropped the "keep band/mode after reboot" switch from the
legacy radio page. `1.3.5-r1` restores it on the Cellular page (network-mode
card), default ON. It writes `wayne-radio.main.reapply_boot` via a new
`set_radio_policy` ubus method (confirmation-tokened, with read-back) and
`get_all` exposes the flag as `cellular.reapply_boot`. UCI is the durable source
of intent; the boot helper re-applies the saved policy after the modem registers.
The modem's own NV persistence is unverified. The shipped ipk/apk bundles were
opened and verified to contain `set_radio_policy`, `confirm-radio-policy`,
"Keep band/mode after reboot", and the existing `fadeSlide`/`page-fade`/theme
markers.

### One page, six gates (2026-12-15)

Merging the three menu nodes into the single `wayne/dashboard` page left six
independent assertions still describing the old shape. They failed one build
cycle at a time, each only after a full assembly, so the fix was to sweep for
the family rather than chase the next red build:

| Stale assertion | Where | Fixed in |
|---|---|---|
| opkg/apk index resolver took the first matching entry (shipped 1.2.0-r2 in beta14) | `scripts/assemble-2410.py` | `453288a` |
| pin gate compared the pin against that same first entry | `scripts/check-wayne-app-pin.py` | `453288a` |
| rootfs gate required `wayne/modem` + `wayne/radio` menu nodes | `scripts/check-router-rootfs.py` | `a9b668e` |
| fixture staged three tab nodes | `scripts/test-dbus.py` | `ee47c5a` |
| fixture staged three tab nodes | `scripts/test-landing.py` | `900c32a` |
| 25.12 route snapshot listed both removed nodes | `docs/evidence/apk-app-parity.json` | `6a6920d` |

Both lanes now assert the same thing: one parent `admin/modem/wayne`, one view
`admin/modem/wayne/dashboard`, and any reappearance of the tab nodes fails the
rootfs gate loudly. Current green builds: 24.10 `testbuild-24.10.4-beta15`
(run `49428228174`) and 25.12 `testbuild-25.12.1-beta13` (run `49431369227`),
both installing `luci-app-wayne-modemmanager` **1.3.1-r1**; the parity gate
reports *19 app routes*.

Implementation and earlier offline-audit detail: [LuCI wireless integration](docs/luci-wireless.md), [native WLAN audit](docs/wifi-native-audit.md). Their dated device snapshots are not substitutes for the current clean-flash status above.

### Landing page: the router opens on the modem page (14 December 2026)

`http://192.168.1.1/` now lands on the merged modem page instead of
Status → Overview. LuCI 24.10 has **no default-page key**: `/etc/config/luci`
holds only `lang` / `mediaurlbase` / `resourcebase` / `ubuspath`, and the shipped
`/www/index.html` is a plain meta-refresh to `cgi-bin/luci/` (no JS, no
`index_page` in `/etc/config/uhttpd`). The landing page is whatever
`resolve_page()` → `resolve_firstchild()` in
`/usr/share/ucode/luci/dispatcher.uc` pick for an empty request path — the
lowest-`order` eligible child of `admin`. The override is therefore menu metadata
only: no patched dispatcher, no hand-written HTML, no extra CGI.

One package owns the whole group. `luci-app-wayne-modemmanager` (installed from
the wayne feed) ships the parent entry and the Dashboard view; this repo
contributes only the group's parent and the SMS Manager entry.

| File | Owner | Change | Why |
|---|---|---|---|
| `usr/share/luci/menu.d/wayne-modem-section.json` | ROM | `admin/modem` order `30 → 1`; the old `admin/modem/dashboard` entry removed | the Modem group outranks stock Status (order 10), so `/` resolves into it |
| `usr/share/luci/menu.d/luci-app-wayne-modemmanager.json` | package | `admin/modem/wayne` (order 5, `alias` → `admin/modem/wayne/dashboard`) + `dashboard` view (order 10) | one menu entry, one ACL object (`luci-app-wayne-modemmanager`) for every page |
| `usr/share/luci/menu.d/luci-app-sms-manager.json` | ROM | unchanged | shares the group without competing for the landing page (order 20+) |

**Viewport ownership (2026-12-15).** The dashboard view does not sit inside the
theme's chrome. On render it adds `body.wayne-fullbleed`, whose rules hide
`header`/`.card-header` and zero the padding, card radius and shadow on
`#maincontent`, `#main-wrapper` and `.content-card`; a `MutationObserver` removes
the class when the host node leaves the DOM, so every other LuCI page keeps the
normal header. The theme's own navigation is still reachable: the app's right
rail carries a **Menu** item below Thermal that clicks the theme's real control —
`#sidebar-hamburger` below 768px (opens `#sidebar[data-drawer-open]`),
`#sidebar-toggle-btn` on desktop (flips `#sidebar[data-collapsed]`) — rather than
drawing a second drawer, so shadcn keeps owning aria state, Escape handling and
the overlay. Verified against a shadcn-shaped harness at 1200px and 390px:
desktop click hits the toggle button and flips `data-collapsed`, narrow click
hits the hamburger and sets `data-drawer-open="true"`.

Fallback chain, all resolved by the dispatcher at request time (no redirect
loop, no 404):

1. Package installed → `admin` → `admin/modem` (firstchild) → `admin/modem/wayne`
   (alias) → `/cgi-bin/luci/admin/modem/wayne/dashboard` → the overhauled page.
2. Package absent → the Modem group has no eligible child, so `admin` falls
   through to stock **Status → Overview**. The ROM no longer ships a fallback
   modem view: a missing package must not silently present a second, divergent
   modem UI.

The legacy `luci-app-wayne-modem` / `luci-app-wayne-radio` menu files, ACLs and
views (`view/wayne-modem/{status,connection,radio}.js`, `dashboard.css`,
`modem-house.svg`) were **deleted** from the overlay; the package ships
`view/wayne/{dashboard,modem,radio}.js`, `modem.css` and `modem-house.svg`
instead. `scripts/test-2410.py` and `assemble-2512.py` both assert those paths
are absent, so a partial revert cannot ship two definitions of the same page.

The app is a **feed pin, not a vendored copy**. Both lanes install
`luci-app-wayne-modemmanager` **1.3.1-r1**: 24.10 resolves it from
`aarch64_generic/Packages(.gz)` by name, 25.12 from a commit+checksum pin in
`assemble-2512.py` (`WAYNE_APP_COMMIT`, `WAYNE_APP_SHA256` =
`5651add2825d…`, 396 500 B — the SDK build is byte-reproducible across
rebuilds). r2 is the first build whose `app.js` reads real ubus data; the r1
artifacts still carried the mock series and were withdrawn from both feed lanes,
so a stale pin would silently reinstall the old UI.
`scripts/check-wayne-app-pin.py` runs in the 25.12 assembly job and fails when
the pin, the 25.12 APK lane index or the 24.10 opkg index disagree about the
version or payload size. `check-router-rootfs.py` then asserts the assembled
image installs exactly one `luci-app-wayne*` package
(`opkg list-installed | grep wayne` / `apk list`) with no kmod dependency —
the vendor 4.19 kernel has no modules to offer, and r2 needs none.

Both lanes were assembled with this change and finished green — 24.10 in Actions
run 49325863352 (`wayne-sysupgrade.bin` 229 440 271 B), 25.12 in run 49323243540
(`wayne-sysupgrade.bin` 227 654 780 B) — so each gate above ran against the
package that build actually downloaded. Neither image has been booted.

To make Status → Overview the home page again, set `"order": 30` (any value
`>= 10`) on `admin/modem` in
`overlay-openwrt/usr/share/luci/menu.d/wayne-modem-section.json` and rebuild.
On a running device, edit `/usr/share/luci/menu.d/wayne-modem-section.json` in
place — the menu index cache is keyed on the file's inode/mtime/size, so no
`/tmp/luci-indexcache` cleanup is needed.

Offline verification: `scripts/test-landing.py` reimplements the dispatcher's
`build_pagetree` / `check_depends` / `node_weight` / `resolve_firstchild` plus
`alias` following, and asserts the package-present and package-absent outcomes
plus the revert recipe over the stock 24.10.4 menu set
(`scripts/fixtures/luci-2410-menu-base.json`, merged verbatim from the release
rootfs tarball), this repo's `menu.d` files and the package's menu contract;
`check-router-rootfs.py` asserts the same ordering in the assembled image,
against the **real** installed `luci-app-wayne-modemmanager.json`. The
25.12 lane uses the same overlay files and was checked against its own pinned
rootfs tarball (identical `/www/index.html`, dispatcher `node_weight`, and
`admin/*` orders). **Not verified on hardware** — this change was not flashed or
rebooted.

### Radio policy persistence (combined band/mode reboot test failed)

Applied band masks and allowed/preferred network modes now save readback-verified
intent to UCI. **Enable boot re-apply** opts into a guarded restore after native
netifd registration and before bearer connect; an S99 worker covers autoconnect-off
boots. Unsupported values, a mask excluding the serving band, or a mode excluding
the active access technology are skipped. Failed registration attempts the prior
policy once and disables future restore. Exact EARFCN/PCI locking remains
unqualified/disabled, not a setting silently claimed to persist. Native ucode
compilation/parser checks passed on the phone. **The combined band/mode reboot
test failed on 8 December:** verified bands `eutran-1|eutran-3` and mode
`3g|4g;4g` were saved, but the boot hook rejected the initially reported GSM RAT.
At uptime 130 seconds the modem was connected on LTE B1 with its full default
band mask and `2g|3g|4g;4g`, not the saved choices. Exactly one reboot was used;
the original mask/mode were verified, the test policy cleared, and boot re-apply
and radio writes disabled. The earlier band-only pass does not qualify this
case. [Exact before/after and hook logs](docs/evidence/wayne-radio-persistence-20261208-fail.txt);
[contract and recovery](docs/wayne-radio-persistence.md).

### Wireless login-loop fix (8 December 2026)

The loop was **not a missing Wireless ACL**. Browser capture showed the editor
calling `iwinfo.txpowerlist` for `radio0`; this terminates `rpcd`, whose respawn
loses all in-memory login sessions. The next RPC returns JSON-RPC `-32002`
Access denied and LuCI asks to log in again. Direct calls reproduced the PID
change for `radio0`, `phy0`, and `wlan0`; frequency/country queries were controls
that completed without a restart. The exact underlying native-library fault
inside TX-power enumeration has not been symbolized.

The overlay `tools/wayne-wireless.js` guards only the known ICNSS UCI path. The
assembler patches the installed native Wireless view to bypass that unsafe
optional query, preserve the configured power, and mark its selector read-only.
It does not broaden ACLs, fabricate power choices, change RF defaults, or
replace netifd. **Live browser verified:** Wireless Overview and Edit render;
SSID is editable, TX-power is read-only, the session stays valid, and a fresh
wireless-write permission RPC returns HTTP 200 / access=true. No RF change was
applied during this UI verification.

### Community package collector fix (8 December 2026)

The kenzok8 `luci-app-advanced` source is a normal LuCI package, not an
unbuildable meta-package. Its checked-out Makefile declares `PKG_NAME:=luci-app-advanced`,
installs the advanced settings/file-manager payload, and the SDK build produced
`luci-app-advanced_1.20-r1_all.ipk`. The failed community run dropped that file
only during collection: its multiline space-delimited allowlist did not match
names at line boundaries, including `luci-app-advanced`.

`.github/workflows/build-community-packages.yml` now collects exact package names
from a Bash array while preserving NUL-safe file traversal. The required package
gates remain unchanged, so a missing app still fails the job rather than being
silently omitted. Community run [47987897198](https://github.com/DevHamid/wayne-openwrt/actions/runs/47987897198)
passed and its artifact contains all five community LuCI packages, including
`luci-app-advanced_1.20-r1_all.ipk`, their ACLs and available native menus.

The first split-ROM injection check ([48004571047](https://github.com/DevHamid/wayne-openwrt/actions/runs/48004571047))
downloaded that artifact but failed on Tailscale's `kmod-tun` dependency. The
24.10 assembler now drops only `kmod-tun` from the real `tailscale` package's
record, because the matched phone kernel reports `CONFIG_TUN=y` and provides
`/dev/net/tun`. Other dependencies remain mandatory; no foreign module is added.
A rebuilt image and live menu/page checks remain separate acceptance gates.
The follow-up build also exposed `fdisk -> libncursesw6`, a virtual package
provided by `libncurses6`. The resolver now installs a unique feed provider
without inventing an opkg package record, and keeps the consumer's dependency
intact. Actual community/release index traversal resolves the seven app
packages without foreign kmods; this does not replace the image/device gates.


Eight apps were requested for the ImmortalWrt 24.10 image. Seven are selected by
the assembler; one is a documented blocker. **Selection is not installation:**
the 8 December live audit found none of these seven on the phone, whose base
image records commit `4969544590b49f2996c19cb4e4a4d00e95e2a47c`. The five source-only
apps require a successful community SDK artifact. See the verification section
below; package installation and navigation are checked independently.

| Package | Source | Status |
|---|---|---|
| `adguardhome` | official `packages` feed | ships (DNS ad-blocking, ~29 MiB) |
| `luci-app-dockerman` | official `luci` feed | ships — Docker host UI (see note) |
| `luci-app-guest-wifi` | kenzok8, built from source | ships (24.10 SDK build) |
| `luci-app-store` | kenzok8, built from source | ships (24.10 SDK build) |
| `luci-app-advanced` | kenzok8, built from source | ships (24.10 SDK build) |
| `luci-app-tailscale-community` | Tokisaki-Galaxy, built from source | ships (24.10 SDK build) |
| `luci-app-mini-diskmanager` | 4IceG, built from source | ships (24.10 SDK build) |
| `luci-app-lite-watchdog` | 4IceG | **NOT shipped — blocker below** |

**How the source-only apps are built.** Five of these are not in any official
24.10 feed, and their upstream repos publish either source only (kenzok8) or
newer releases that dropped the opkg `.ipk` for the APK format used by
ImmortalWrt 25.x. `.github/workflows/build-community-packages.yml` compiles them
against the **ImmortalWrt 24.10 SDK** (armsr/armv8) so the resulting `.ipk` match
the rootfs ABI and package format exactly, and uploads a
`community-packages-2410` artifact. `build-2410-split-rom.yml` takes a
`community_run` input; when set it downloads that artifact and points
`assemble-2410.py` at it via `WAYNE_COMMUNITY_FEED` as a local feed. On the 24.10
line, an empty input now resolves a successful community run or fails closed
instead of silently omitting the apps. The isolated 25 test line is unchanged.

**Docker host note.** `luci-app-dockerman` pulls `dockerd`, which hard-depends on
`kmod-veth`, `kmod-ipt-nat`, `kmod-ipt-nat6`, `kmod-ipt-physdev`, `kmod-nf-ipvs`,
`kmod-fs-btrfs`, plus `iptables`/`ip6tables` frontends that drag further kmods.
The armsr/armv8 target publishes **no** kmod packages, and this image runs the
vendor kernel whose features are built in (`=y`), so those kmods can never
resolve. The vendor kernel already builds the essential Docker plumbing in —
`VETH`, `BRIDGE`, `OVERLAY_FS`, `NAMESPACES`, `NET_NS`, cgroups, `NF_CONNTRACK`,
`NF_NAT`, `MASQUERADE`, `XT_MATCH_IPVS` (see `kernel-config-fragment.txt`) — so
`assemble-2410.py` installs the Docker stack by **stripping the unsatisfiable
kmod/iptables-frontend deps** from those control records. Docker works for
bridge/veth/overlay/NAT containers (the pocket-modem Docker-host use case).
Known gaps, because the kernel lacks the option: **btrfs storage driver**,
**IPv6 NAT**, **physdev match**. The added stack is ~300 MiB; the 6 GB system
partition absorbs it.

A live OTA of run `48005904979` confirmed all seven available requested apps
and SMS Manager installed, with eight real navigation links and rendered pages.
Dockerman additionally exposed a daemon blocker: removing `iptables-mod-extra`
also removed `libxt_addrtype.so`, despite `addrtype` being registered in the
vendor kernel. The image now retains that userspace extension package while
adapting only its foreign kmod dependency, and the overlay enables/starts the
existing Docker init service. AdGuard remains opt-in to avoid DNS changes.
[Build/device/browser evidence](docs/evidence/community-luci-navigation-20261208.md).

**lite-watchdog blocker.** Its watchdog scripts drive a USB-serial GSM modem via
`comgt` and hard-depend on `kmod-usb-serial` + `kmod-usb-serial-option`. The
vendor kernel has no USB-serial host driver (`CONFIG_USB_G_SERIAL` is unset and
there is no `option.ko`). Shipping a kmod-stripped copy would install a LuCI page
whose core function cannot run on this hardware — a broken package, not a
feature — so it is intentionally omitted. Closest alternative for "auto-restart a
hung modem": the built-in `wayne-modem` control (`Network → Wayne Modem` →
Restart) plus `luci-app-lite-watchdog` upstream, once a kernel with USB-serial
host support is built.

**VPNHide — assessed, not integrated.** [soranerai/vpnhide_next_backend] and
[vpnhide_next] were evaluated for packaging as an OpenWrt `.ipk` + LuCI app.
Verdict: **not cleanly feasible.** The backend's core is a custom **kernel**
component (interface/netlink/procfs/socket hiding per-app-UID) reached through a
`/dev/vpnhide_ctrl` ioctl ABI; its published modules target Android GKI 5.10–6.18,
not this vendor 4.19 kernel, and a userspace `.ipk` cannot supply a kernel
feature. The daemon exits immediately if it cannot open that control device, so
packaging it alone would install a nonfunctional service. The existing frontend
(`vpnhide_next`) is an Android Kotlin/LSPosed module requiring Android's
framework — OpenWrt has neither, so a LuCI page would be a from-scratch rewrite,
not a repackaging. Protection is also local to the device hosting the apps, so
running it on the router would not hide downstream phones' VPN flag. License is
a further blocker: the frontend is MIT but the backend has no repository-wide
license (only some GPL-2.0 kernel/policy files) — clarify before redistributing.
**Closest alternative:** terminate the VPN on the router so no phone runs a local
VPN transport — `openvpn-openssl` + `luci-app-openvpn` (needs TUN, which the
kernel builds in as `CONFIG_TUN=y`). Per-client policy routing (`pbr`) and
`sing-box` both declare kmod deps and are not automatically safe here.

### Dual build line: 24.10.4 production + 25.12.1 TESTBUILD

`build-2410-split-rom.yml` retains its dispatch/tag behavior and 24.10.4 default.
`build-2512-split-rom.yml` is a separate dispatch-only entrypoint; it calls the
same ROM job with `userland_release=25.12.1`. Both reuse a successful
`build.yml` kernel artifact (`Image.gz-dtb`, matching 4.19 modules, static
BusyBox/rmtfs); neither split-ROM build recompiles the kernel. The overlay,
bootstrap, Android boot packing, recovery ZIP and WAYNEUP1 container are shared.

25.12.1 **does** publish the required armsr/armv8 `rootfs.tar.gz` (pinned
SHA256 `55945c8ef456e1b1dfc0d9d3f5456e5ba65d653c47a1fcc24a8c028c81626f9c`).
Its package manager is **APK v3**, not opkg: use the release's
`packages/aarch64_generic/{base,packages,luci}/packages.adb` and target
`targets/armsr/armv8/packages/packages.adb`, not 24's `Packages.gz`/`.ipk`.
The new `scripts/assemble-2512.py` adapts APK installation while reusing the
unchanged 24 overlay assembler. Generic 6.12 kernel/kmods and nftables are
removed; the documented legacy-firewall/Docker built-in dependency adaptations
are recorded in `/etc/wayne-apk-adaptations.json`. The 25 adapter also applies
the same narrow vendor-kernel rule to the two assembly blockers found in the
first CI attempt: it keeps `libnetfilter-conntrack3` but strips its unavailable
`kmod-nf-conntrack-netlink` dependency, and keeps `shellsync` while stripping
`kmod-macvlan`. The real APK installed database remains authoritative; no
foreign kmod is installed and no opkg database is fabricated or shipped.

The managed IPA ModemManager source (1.22.0 plus the proven embedded/1,mux1
backend) is compiled **in Actions using the 25.12.1 GCC 14.3 SDK**, not copied
from a 24 SDK IPK. The SDK archive is checksum-pinned. A missing managed backend
is a build failure rather than silently shipping stock MM without Wayne LTE
support. All other userspace resolves from the 25 feeds. Vendor 4.19 modules
must still come from the exact reused kernel artifact.

**Self-hosted 25 themes:** native `noarch` APKs for Aurora 1.4.4, Aurora
Config 1.2.5 and shadcn 0.6.4 are mirrored in `DevHamid/wayne-opkg-feed` with
a signed `packages.adb`. The assembler pins feed commit
`4d01417c1c2f044952c4ad676fabdfbdc8eaf43a`, installs the feed public key and
requests exact versions. They were built with upstream's 25.12.5 SDK, contain
no ELF binaries, and depend only on `libc` and `luci-base`. No 24 IPKs are
converted or imported. The same shared `99-wayne-dashboard` first-boot default
selects **shadcn**, as on 24.10. Missing APK records or theme assets fail
assembly. Theme feed/version provenance is recorded in `wayne-build.json`.
The 24 feed has older theme revisions, so this matches the theme family/default,
not a claim of byte-identical assets or device/browser rendering validation.

**Remaining 25 omissions:** no `community-packages-2410` injection. The five
optional community apps (guest-wifi, store, advanced, tailscale-community,
mini-diskmanager) and the SMS LuCI app still have no matching 25 build wired
here and are omitted. Wayne Modem, Radio and dashboard overlays remain.
`sms-tool`, official AdGuard Home and Dockerman are requested from 25 feeds.
The managed `modemmanager=1.22.0-r2512` pin and backend checks remain intact.
`vendorUP.zip` remains a separate optional release asset, never bundled into
either ROM.

Dispatch examples (builds run **only in GitHub Actions**):

```sh
# Reuse a verified successful kernel run, optionally pin its head SHA.
gh workflow run build-2410-split-rom.yml --ref main \
  -f source_run=47922560756 -f source_sha=af0766e672178c6c867908f9965b2d9f6b898edb \
  -f release_tag=testbuild-24.10.4-dual-20261208-1
gh workflow run build-2512-split-rom.yml --ref main \
  -f source_run=47922560756 -f source_sha=af0766e672178c6c867908f9965b2d9f6b898edb \
  -f release_tag=testbuild-25.12.1-20261208-1
```

`source_sha` must be the head SHA of the `source_run` you pass. The workflow
default is a literal, not a lookup, so an omitted `source_sha` asserts against
the wrong commit and fails `Verify source run and kernel provenance`. Read it
back with `gh run view <source_run> --json headSha -q .headSha` and pass that.

25 permits only a `testbuild-25.12.1-*` release tag (or empty for artifact-only).
Its Actions artifact is `wayne-openwrt-25.12.1-testbuild-rom`; 24 keeps
`wayne-openwrt-2410-rom`. Each contains a matched `wayne-openwrt-rom.zip` and
`wayne-sysupgrade.bin`, plus boot/rootfs/manifest. Use the release label and
`/etc/wayne-build.json` to identify the userland; do not mix matching components
between releases. The 24.10.4 pair has been published at
[testbuild-24.10.4-dual-20261208-1](https://github.com/DevHamid/wayne-openwrt/releases/tag/testbuild-24.10.4-dual-20261208-1)
(recovery ZIP and custom sysupgrade bundle). In 25 run
[47990758248](https://github.com/DevHamid/wayne-openwrt/actions/runs/47990758248),
**the QRTR step passed**: `qrtr_registry=absent` is a shared 24/25 warning for
`adios-wayne`, whose service discovery uses the shipped userspace `qrtr-ns`.
There is no 25-specific in-kernel-registry assertion in either assembler.
The actual assembly failure was `25 SDK managed ModemManager backend absent`:
APK selected newer stock `1.24.0-r11` despite the local managed APK argument.
The adapter now requests exactly `modemmanager=1.22.0-r2512` and keeps the
installed-version and managed-backend checks fail-closed. Assembly retries run
the 25 isolation regression tests even when reusing an existing SDK artifact.
Retry [48004984159](https://github.com/DevHamid/wayne-openwrt/actions/runs/48004984159)
confirmed managed MM selection and its backend, then exposed the next APK
adapter bug: `dockerd.rusers` declares `docker:docker`, not fixed numeric IDs.
The offline account installer now supports OpenWrt's dynamic allocation from
32768, preserves existing accounts, adds group membership and shadow records,
and is idempotent. It never executes target postinst scripts on the host.
Retry [48005697285](https://github.com/DevHamid/wayne-openwrt/actions/runs/48005697285)
at `8bbb76a` completed the 25 assembler and structural router checks, including
managed-MM validation, then exposed an environment-isolation bug: host `sh`
could not source 25's `/usr/share/libubox/jshn.sh`. The native fixture now runs
the shipped BusyBox shell, odhcpd defaults, libraries and child tools under
**PRoot + qemu**, rooted at the target filesystem, with disposable `/etc/config`
and `/tmp` binds (no host auto-binds). Missing target libraries still fail the
gate. The 25 image also preseeds odhcpd's current `piodir`, `hostsdir` and
leasefile schema; the 24 overlay is unchanged. Byte-for-byte first-boot
preservation checks for network/DHCP/wireless/firewall remain enforced.
Host regression tests verify absolute-library resolution, disposable writes and
missing-library rejection. A smoke test using the checksum-pinned upstream
25.12.1 rootfs binaries also passes with the real BusyBox, jshn, UCI and odhcpd
script (no local image build). CI retry
[48012941333](https://github.com/DevHamid/wayne-openwrt/actions/runs/48012941333)
passed helper tests but stopped earlier in APK dependency resolution: main's
Docker extension change retained `iptables-mod-extra` without adding it to the
25 adapter list. It is now adapted like the other vendor-kernel packages: keep
the userspace extension and remove only its unavailable `kmod-ipt-extra` dependency.
**CI is now green:** [48013796572](https://github.com/DevHamid/wayne-openwrt/actions/runs/48013796572),
commit `26aaa5207b6d310140a7cc2bc968786e8e84138d`, passed the structural router
checks, the real first-boot preservation fixture, legacy iptables execution,
boot-image packing, recovery ZIP validation and release publication. It reused
kernel run `47922560756` / `af0766e672178c6c867908f9965b2d9f6b898edb`
and the 25 SDK managed-MM artifact from `47979341866`; no local ROM build ran.

Published prerelease: [testbuild-25.12.1-20261208-6](https://github.com/DevHamid/wayne-openwrt/releases/tag/testbuild-25.12.1-20261208-6).

- [Flashable recovery ROM ZIP](https://github.com/DevHamid/wayne-openwrt/releases/download/testbuild-25.12.1-20261208-6/wayne-openwrt-rom.zip)
  — SHA256 `a3a4df6ceff1935aa0e0109c93609ad5e87ee0cc8ca04c97b856a191d5a09238`.
- [Custom WAYNEUP1 sysupgrade bundle](https://github.com/DevHamid/wayne-openwrt/releases/download/testbuild-25.12.1-20261208-6/wayne-sysupgrade.bin)
  — SHA256 `99cbcc860c750bbefc02be3514a51edf1495f5701cd7ecb331701d9d77b9e6ed`.

Both canonical public downloads were fetched without authentication and matched
GitHub's asset digests; the ZIP also matches the CI packaging hash. ZIP CRC,
Android boot header, WAYNEUP1 lengths/checksums/EOF, matching boot/rootfs payloads,
25 APK provenance, managed-MM version, odhcpd/jshn files and addrtype extension
presence were verified from the published bytes. Boot/rootfs/MANIFEST are also
release assets. No 25 hardware qualification or flash is claimed;
`vendorUP.zip` remains separate and optional.

**Flashing either line:** back up boot, SYSTEM/userdata and configuration and
preserve a recovery route first. Install the chosen line's full
`wayne-openwrt-rom.zip` through TWRP/OrangeFox (or `adb sideload` while recovery
is explicitly waiting); the recovery installer wipes system + userdata.
25 is an opt-in test, not an automatic OTA upgrade from 24. For an existing
Wayne install, copy that release's `wayne-sysupgrade.bin` to the phone and run
`sysupgrade --test /path/to/wayne-sysupgrade.bin` (validate) then
`sysupgrade -c /path/to/wayne-sysupgrade.bin` (install config-preserving), or
`/usr/lib/wayne/wayne-sysupgrade /path/to/wayne-sysupgrade.bin` directly; both
reach the same Wayne platform hooks. Only pass this release's own bundle —
native `sysupgrade`/LuCI upload reject every non-WAYNEUP1 image by magic, which
is the intended guard, so do not use `-F` to bypass it. Cross-major configuration
migration, power-loss rollback, and 25 cold-boot/radio behavior are unqualified:
prefer the full recovery ZIP for switching lines, with independent backups and a
known-working 24 ZIP for returning. A green CI result is packaging evidence,
not a claim that 25 was flashed or its modem/Wi-Fi tested.

**Current pair — `testbuild-24.10.4-beta10` + `testbuild-25.12.1-beta10` (14 December 2026):**
both tags point at `166348079d2803baca9ae0054d5fe3304ede7069` and reuse the kernel
from source run `49224303026`, so the two lanes are the same tree and the same
kernel with different userspace. Each release carries `wayne-openwrt-rom.zip`,
`wayne-sysupgrade.bin`, `rootfs.tar.gz`, `rom-boot.img` and `MANIFEST`; the USB
rescue track (`boot-usb.img`, `rootfs-usb.img.xz`, `usb-initramfs.cpio.gz`,
`USB-BOOT.md`) is attached to the 24.10.4 tag only. Both release bodies open with
a two-lane table linking the other tag. Verified from the published bytes: asset
digests, ZIP CRC and members, and each ZIP's `boot/boot.img` / `system/rootfs.tar.gz`
hashing to that lane's published `rom-boot.img` / `rootfs.tar.gz`; the WAYNEUP1
header's embedded boot digest matches too. The extracted rootfs was checked for
this cycle's changes (menu landing order, hostname menu titles, radio
`state_settable`, guest Wi-Fi, status includes, airplane-mode rule, APK userspace
on 25). Evidence: [release note](docs/evidence/wayne-release-beta10-2410-2512-usb.md).
Nothing here was flashed or booted.

## 7. Troubleshooting by layer

### Wi-Fi PHY is absent after a fresh flash

1. Check the exact image's `/etc/wayne-build.json` and its source-run artifact; do not rely only on the kernel banner.
2. Inspect `kernel-source.txt` for `qrtr_registry=present`. An absent registry is the known clean-flash blocker; a green assembly run does not override it.
3. Run the bundled read-only `/root/wifi-diag.sh` and preserve its output and relevant `dmesg` entries for QRTR, WLFW, and ICNSS. Do not alter BDF, calibration, or firmware aliases speculatively.
4. Rebuild from the registry-bearing kernel branch, flash the matched recovery ZIP, and verify that the PHY appears before debugging bridge or DHCP behavior.

### AP reports ENABLED on channel 36, but another device cannot see it

**Determination: not an AP bug.** The default ch36/VHT80/CN AP is received by an independent 5 GHz client on three boots and four automatic scans at **−39 dBm** (excellent), with channels 36–48 showing no DFS/passive/no-IR on the AP side. A client that misses a beacon another 5 GHz radio receives at −39 dBm has a **client-side restriction on the 5 GHz low band (UNII-1, channels 36–48)** — typically a dual-band radio whose own regulatory/firmware policy does not use UNII-1, not a 2.4-GHz-only device. The AP cannot force such a client to scan a channel its policy forbids.

The user has confirmed the affected client is **dual-band**. The [7 December investigation](docs/wifi-ch36-visibility-20261207.md) documents the scans above plus a **reversible fix ladder** to run against the affected client, one variable at a time: confirm the client's 5 GHz channel list, then trial `htmode` VHT40 → HT20, then a legal UNII-3 channel (149), then the real deployment `country`. Each step has a paired `uci revert`. Bake in only a value confirmed against the affected client; the default is proven receivable, so no speculative RF default change is shipped.

A reversible VHT40 trial reached hostapd ENABLED/op_class 116, but a phone reboot interrupted it before a fresh external scan. Removing the AP country setting also reached ENABLED and fresh positive PC reception; the effective PHY country nevertheless remained CN, so this was **not** a CN→US/00 regulatory test. Both volatile trials were discarded on reboot; persisted wireless configuration is unchanged and reads back VHT80/CN. No speculative RF fix was shipped. The reported client's model, effective channel rules, and same-boot baseline/width scans plus association are still needed. Do not treat a reboot's early hostapd absence, an expired scan cache, no-IR, or inconsistent TX-power getters as an established RF cause.

### Nothing broadcasts — not even the primary SSID (guest BSS with a zero BSSID)

The radio looks healthy (`wlan0` type AP, right SSID, 34 dBm, bridged) but no
channel is set and no client sees any network. In the log:

```
netifd: wifi-scripts: Preparing interface: phy0-ap1 with MAC: 00:00:00:00:00:00
hostapd: Failed to set beacon parameters
hostapd: Interface initialization failed
```

`/var/run/hostapd-phy0.conf` then carries a second BSS with
`bssid=00:00:00:00:00:00` (the guest AP). hostapd cannot configure beacons for
that BSS and aborts the phy's whole BSS setup, so the primary SSID never beacons
either. Setting `guest_radio0.macaddr` does not propagate. Disable the guest AP
(`uci set wireless.guest_radio0.disabled=1; uci commit wireless; wifi reload`)
and the primary SSID returns — verify from a second radio, not from `iw` alone.
Details: [zero-BSSID evidence](docs/evidence/wayne-guest-bss-zero-mac-20261215.md).

**Fix (2026-12-15):** `wlan-load.sh` now pins a distinct, locally-administered
BSSID for the guest AP (`guest-mac.sh`, derived from the radio MAC before
netifd generates hostapd config), and the shipped config ships the guest AP
disabled with a single `option disabled '1'` (the previous duplicate
`disabled '0'` silently re-enabled it). The guest AP stays disabled by default
until a device run proves the SSID is visible from a second radio with the
primary still up. See
[guest-BSSID-fix decision](docs/evidence/wayne-guest-bss-fix-decision-20261215.md).

**Root cause corrected (2026-12-16):** live `iw phy` on beta18 reports
`#{ AP } <= 3`, so the driver does **not** cap AP vifs at 1 — the earlier
"single-VAP" claim was wrong. The second AP's vif is created and bridged; the
failure is SAP beacon start, gated by `policy_mgr_allow_sap_go_concurrency()`
(second same-band SAP needs the WMI dual-beacon-on-single-MAC service or DBS on
a different band). See
[single-vap-limit evidence](docs/evidence/wayne-guest-ap-single-vap-limit-20261216.md).

### AP is present but a client has no address

Check in order: client association and WPA2 handshake; AP interface membership in `br-lan`; `br-lan` address; DHCP scope/lease; then NAT/forwarding to `rmnet_data0`. The bridge hotplug helper accounts for the AP interface name observed at startup. If the PHY is absent, this is an earlier failure and bridge changes cannot fix it.

### LTE registers but a public destination fails

Separate SIM activation, LTE registration, data bearer, address, route/DNS, and carrier reachability. A successful HTTPS request to a permitted endpoint establishes the data path for that endpoint; it does not disprove a carrier walled-garden for other destinations. Do not change router software based only on a carrier-denied public test.

### ModemManager refuses a `connection.d` helper ("not owned by root")

Symptom: `netifd`'s `modemmanager` proto reports "modem available at
/org/freedesktop/ModemManager1/Modem/N" and then hangs until its timeout; the interface
ends up down with a stale address, the modem is left `disabled`, and
`logread` carries:

```
<wrn> [connection status report dispatcher] Cannot run connection status report
operation from /usr/lib/ModemManager/connection.d/10-report-down:
File '/usr/lib/ModemManager/connection.d/10-report-down' not owned by root
```

Cause: the managed ModemManager ipk is compiled by the SDK on a CI runner, so its payload
records the build user's ids (`1001:1001`) and `opkg` installs them verbatim. ModemManager
will not execute a `connection.d` helper it does not consider root-owned; the refused
connection-status report makes the bearer look not-connected, so the proto never completes
setup, times out and disables the modem. Check with
`find /usr/lib/ModemManager /usr/libexec/ModemManager -not -user root`.

Fix (in the build, not on the device): the rootfs is packed with
`--owner=0 --group=0 --numeric-owner`, and `scripts/check-archive-ownership.py` fails the
assembly if any archive entry is not `root:root`, so it cannot regress silently. A plain
`chown` in the assembler is not enough — CI runs as the runner user and cannot chown to root.

### LTE bearer is up but the data path carries nothing

`mmcli` reports `state: connected`, the bearer has an IPv4 address/gateway/MTU, `ip route`
has the default route and `iptables -t nat` shows MASQUERADE counters rising — yet
`curl http://1.1.1.1` times out. Compare the two counter planes before touching router
config: `mmcli -b N` reports `bytes rx/tx` at the QMI layer while
`/sys/class/net/rmnet_data0/statistics/{rx,tx}_packets` is the host side. On the 25.12.1
image the modem counted ~467 KB received while the host interface saw no new packets, which
places the loss in the IPA/rmnet path (endpoint/mux binding), not in routing, NAT or DNS.
Bringing the link up by hand with the bearer's own address and route reproduces the timeout,
so this is not a `netifd` addressing bug. ICMP alone is not evidence either way — this
carrier filters it; test TCP to an IP literal.



### Modem restarts or watchdog reports DIAG starvation

Confirm the image contains the current `wayne-diagd` buffer fix and kernel SSR notifier fix. Capture the modem/host logs and pstore evidence around the event. The fixes were made in source for the in-flight build; until tested on that image, treat repeat behavior as unresolved rather than claiming the device is stable.

### Update bundle is rejected or recovery is needed

Use the recovery ZIP for a full baseline install. The custom bundle is accepted only by the Wayne updater; native `/sbin/sysupgrade` and LuCI firmware upload are unsupported for it. See the [upgrade audit](docs/upgrade-release-audit.md) before relying on its rollback behavior.

### The device does not come back after an OTA (wrong release lane)

Both lanes are published from the same workflow, so the wrong asset is easy to grab: a `24.10.4` bundle and a `25.12.1` bundle look identical and both pass the container checks. Installing one over the other is a cross-release swap — the bootstrap carries `/etc/config` across verbatim, so a 25.12 tree ends up running a 24.10 `/etc` (or the reverse) and the system stops before the management link is configured. Observed signature: the USB gadget still enumerates (`Wayne M5`), the ECM interface has **carrier 0**, SSH times out, and the serial console prints nothing.

Prevention (in the ROM since this change): `platform_check_image` reads the lane from the image's own `etc/wayne-build.json` and refuses a container from a different lane before any write, on both `sysupgrade --test` and the real upgrade. Override with `WAYNE_ALLOW_CROSS_RELEASE=1` only for a deliberate lane migration.

Before flashing, confirm the asset matches the running lane:

```sh
grep rootfs /etc/wayne-build.json          # lane on the device
ls -l /tmp/wayne-*.bin                      # the file you staged
```

If it already happened, the phone needs physical access (power-cycle / replug); no software path reaches it.


## 8. Evidence and topic records

- [Current consumer status](PROGRESS.md)
- [Documentation map](docs/README.md)
- [LTE r24 startup/recovery evidence](docs/lte-r24-startup-recovery.md)
- [Crash and SSR analysis](docs/crash-analysis-20261126.md)
- [Warm-reboot hang: DWC3/ECM source analysis](docs/warm-reboot-hang-dwc3-ecm.md) ([patch](docs/warm-reboot-hang-dwc3-ecm.patch) · [Wayne hard-reset workaround](docs/warm-reboot-hang-wayne-hard-reset-workaround.patch))
- [LuCI Wireless design/evidence](docs/luci-wireless.md)
- [Default landing page (modem page as home)](docs/evidence/wayne-default-landing-t_ad952f12.md)
- [Wi-Fi native integration audit](docs/wifi-native-audit.md)
- [Dual-band safety assessment](docs/wayne-dbs-safety-assessment.md)
- [Upgrade/release audit](docs/upgrade-release-audit.md)
- [Parentless IPA ModemManager fix: built, never shipped](docs/evidence/wayne-lte-parentless-ipa-not-shipped-20261214.md)
- [Deployment diagram source](docs/data/deployment.json) · [rendered diagram](docs/diagrams/deploy.svg)
- [Generated roadmap](docs/diagrams/roadmap.svg) · [activity](docs/diagrams/activity.svg) · [release timeline](docs/diagrams/timeline.svg)
- [Orphaned pd-mapper source recovery snapshot](docs/archive/README-pd-mapper-orphan.md) (safety archive; not a build component — see note on the pending import-vs-submodule decision)

Dated investigations preserve what was observed at the time. Use this reference and `PROGRESS.md` for current status; retain the limits and scope stated by each evidence note.

## 9. Credits and upstreams

- Kernel/device support: [DevHamid/LKGeek_sdm660](https://github.com/DevHamid/LKGeek_sdm660)
- Userspace base: [ImmortalWrt 24.10.4](https://downloads.immortalwrt.org/releases/24.10.4/)
- Project: [DevHamid/wayne-openwrt](https://github.com/DevHamid/wayne-openwrt)
- Release assets: [GitHub Releases](https://github.com/DevHamid/wayne-openwrt/releases)



## ModemManager stuck at `sim-missing` (2026-12-16)

Symptom: modem boots online (qmicli `--dms-get-operating-mode` = online),
QRTR services present on node 0, but ModemManager ends at `failed /
sim-missing` and never reaches `registered`.

Root cause: the USIM provisioning session never opens. The fix is the raw
QMI UIM *ChangeProvisioningSession* (0x0038) with the real USIM AID of the
card in slot 1 (`wayne-uim-activate`). In 25.12.1-beta18 this helper shipped
as a 0-byte file, so provisioning never ran.

If a device is already in `sim-missing`, provision it once:
```
qmicli -d qrtr://0 --uim-change-provisioning-session="session-type=primary-gw-provisioning,activate=yes,slot=1,aid=A0000000871002FF86110489FFFFFFFF"
```
Verify: `qmicli -d qrtr://0 --uim-get-card-status` shows
`Primary GW: slot '1', application '1'` + USIM `ready`. Then restart
ModemManager; it will load the SIM and register.

Build note: the assemble stage and CI now refuse a 0-byte helper
(`test -s` / `st_size > 0`), so a failed build can't silently ship a dead
helper again.

## USB-ECM MAC is kernel-random every boot; the configfs store is a no-op (2026-12-21)

`overlay-common/usb-gadget.sh` writes `02:1a:11:11:55:00` /
`02:1a:11:11:55:01` to `functions/ecm.usb0/host_addr` and `dev_addr`. On the
vendor 4.19 tree those stores return `ENODEV`: the shell's `echo` still exits 0
because the error surfaces on `close()`, and the `2>/dev/null` in the helper
hides the message. The ECM function keeps the random locally-administered
addresses it generated at instance setup, so the host's `cdc_ether` netdev is
renamed every boot (`enxbe51…` → `enx420c…` → `enx4e73…`) and its DHCP address
changes with it.

Consequences to keep in mind when reading reboot evidence:

- A NetworkManager profile pinned to a previous interface name or MAC is
  ineligible for the new netdev, so the link can be up with no address and no
  SSH while the phone itself is healthy. "No SSH after reboot" alone does not
  prove a phone hang.
- `usb_gadget_up()` logs `already bound to <UDC>` on every later invocation, so
  the idempotent early-return path never re-attempts the MAC write.

Do not try to fix this by rewriting the netdev address after bind — the
interface descriptor has already been sent to the host. A stable descriptor MAC
needs the kernel store fixed, or a function whose MAC is settable. Until then,
pin the host side by USB identity (`1d6b:0104`, serial `deadbeef001155`).

Measurement and evidence:
[`docs/evidence/wayne-usb-ecm-random-mac-20261221.md`](docs/evidence/wayne-usb-ecm-random-mac-20261221.md).

Related tooling: the PC's USB console bridge must be pinned to
`/dev/serial/by-id/usb-Xiaomi_Wayne_M5_deadbeef001155-if00`, never to
`/dev/ttyACM<n>` — the number depends on enumeration order, and a wrong pin
produces a *silently empty* console log that reads as a phone hang.
`scripts/reboot-hang-test.sh` now records the host `enx*` link state and
NetworkManager device state alongside the captured console output for a failed
boot.



## ROM provenance gate: check the zip before installing (2026-12-21)

Two wrong installs in one day, both because the artifact looked right:

- `build.yml` published an ImmortalWrt 21.02.7 armvirt rootfs as
  `wayne-openwrt-rom.zip` (same name as the product zip from the split-ROM
  lanes). Removed from `build.yml`; the product image now comes only from
  `build-2410-split-rom.yml` / `build-2512-split-rom.yml`.
- The 25.12.1 image was built on `kernel_ref feat/le9uo-switch-zstd`. That
  branch is the documented hang-prone kernel (see
  `docs/evidence/wayne-warm-reboot-revert-20261219.md` and the 32/32 clean
  reboots on `wayne/bar-base`). Its first warm reboot hung at the logo.

`scripts/check-rom-provenance.py ROM.zip` reads the facts out of the zip:

```
$ python3 scripts/check-rom-provenance.py wayne-openwrt-rom.zip \
      --expect-rootfs 25.12.1 --expect-kernel-ref wayne/bar-base
openwrt_release 25.12.1
wayne-build.json rootfs=25.12.1 source_run=50843901103
kernel_ref      feat/le9uo-switch-zstd
FAIL: kernel_ref feat/le9uo-switch-zstd != expected wayne/bar-base
```

Run it before every install; CI runs `scripts/test-rom-provenance.py` (synthetic
zips: good / wrong kernel / 21.02.7 donor / no wayne-build.json).


## sysntpd crash loop: ujail capability mismatch on the 4.19 kernel (2026-12-21)

`logread` on 25.12.1: `Instance sysntpd::instance1 s in a crash loop 9 crashes, 0
seconds since last crash`. Not config, not DNS: the stock `sysntpd` still calls
`procd_add_jail` and passes `capabilities /etc/capabilities/ntpd.json`.

The 25.12 SDK builds `ujail` against newer uapi headers (`CAP_LAST_CAP =
CAP_CHECKPOINT_RESTORE = 40`) while the vendor 4.19 kernel's capability set stops
at `CAP_AUDIT_READ = 37`. procd's capability drop loop therefore calls
`prctl(PR_CAPBSET_DROP, 38)` -> `EINVAL`, ujail returns that errno and aborts
before `execve`, so `ntpd` never starts and procd respawns it every 5 s.

Same class already worked around for `dbus` (overlay) and `wpad`. The 25.12
assemble had no override, so `overlay-openwrt/etc/init.d/sysntpd` now ships the
stock script with only the jail/capabilities/user bundle removed (procd
supervision, triggers and peer parsing untouched), installed by
`assemble-2410.py:install_wayne_sysntpd`. Test:
`test_sysntpd_override_drops_the_jail_bundle`.

## Post-SIM-switch modem-disable and Wi-Fi report (2026-12-22)

The user reported that SIM 2 appeared to switch, then the modem showed disabled; Restart Modem displayed “no answer from wayne.telemetry”; Wi-Fi stopped being visible. A read-only probe confirmed Wayne identity and current image (`25.12.1`, rootfs commit `c6f18d8`, app `1.3.11-r2`). The filtered MM/netifd sequence shows QMI error 14 `CallFailed` / `pending-redial-call-cleanup`, followed by `wwan` down and an MM-requested disable. The modem boot subsystem still read `online`, but the netdev was down. A modem restart did occur (kernel sequence completed in ~2.1 s), despite the missing UI response; telemetry read calls later responded. Restart UI response cause is not yet identified.

Wi-Fi had `phy0`, `wlan0`, and hostapd `ENABLED`, but the WLFw helper was repeatedly failing capability negotiation (`IND_REGISTER OK, fw_status 0x5`, then `CAP: QMI error 90`). This is consistent with the reported loss of beacons but not proof of on-air state; an independent RF scan was not run. No modem, SIM, network, Wi-Fi or reboot action was issued by the agent. Do not claim SIM switching or AP service is currently healthy. Full sanitized snapshot and limits: `docs/evidence/wayne-post-sim-switch-20261222.md`.

## APN editor 1.3.12-r1 ROM artifacts (2026-12-22)

- 24.10 run `50963318194` published `testbuild-24.10.4-apn-1.3.12` (recovery ROM, `rootfs.tar.gz`, and `wayne-sysupgrade.bin`). Rootfs inspection found package version `1.3.12-r1` and APN backend marker.
- 25.12 run `50965954201` published `testbuild-25.12.1-apn-1.3.12-r2` (recovery ROM, `rootfs.tar.gz`, and `wayne-sysupgrade.bin`). Unpacked rootfs SHA256: `d7be1a43574ce7ec5dcc9565a0df5638cd22a78c527ce7577050a6bdb1bafe64`. APK DB reports `luci-app-wayne-modemmanager 1.3.12-r1`; both backend response and UI `Save APN` markers are present. Build provenance is repo commit `5680642e8e4a00187ef3e192558ab27425d15acb` using successful kernel/source run `50905103533`.

These are artifact-level checks only. Neither ROM has been installed on the phone; the phone remains on the older `c6f18d8` image with app `1.3.11-r2`. The app update does not address the observed SIM post-switch `CallFailed` or WLFW capability-negotiation failure.

### Root cause of the post-SIM-switch failure (2026-12-22, resolved by reboot + app fix)

The Restart-modem tap caused the Wi-Fi loss: `subsystem_restart(modem)` also powers down `wlan_pd` (a child of the modem root PD), then `icnss_qmi` logs `QMI Capability request rejected, result:1 error:90` (`QMI_PROTOCOL_ERROR_INCOMPATIBLE_STATE`) and WLAN FW never reports ready; `wayne-wlfw` loops on `IND_REGISTER OK, fw_status 0x5` / `CAP: QMI error 90`, `wlan0` has no channel (no beacon) while hostapd says `ENABLED`. Data could not re-establish either: after `mmcli --enable` (registered, LTE attached) the wwan connect failed with `Cannot enable multiplex support` (stuck IPA mux) and MM disabled the modem. A full reboot restored both: LTE connected with default route via `rmnet_data0`, and PC NetworkManager inventory listed `ImmortalWrt` on channel 1. Scan freshness was not recorded, so this is an inventory sighting rather than a verified fresh beacon measurement.

Fix in `wayne-opkg-feed` `eba6cea` (app `1.3.13-r1`): the UI button is now **Reboot device** (`power_action` reboot) and `wayne.telemetry.restart_modem` refuses with `restart_modem_breaks_wifi`. The SIM-switch callback error (`cm error: pending-redial-call-cleanup`) still relies on the existing recovery path. Full transcript: `docs/evidence/wayne-post-sim-switch-20261222.md`.

### SIM-switch reconnect retry (app 1.3.13-r1 + proto patch)

`scripts/patch-mm-startup.py` now patches `/lib/netifd/proto/modemmanager.sh` so the post-registration `mmcli --simple-connect` is retried up to 4 times, 8 s apart, when the modem answers `pending-redial-call-cleanup` (QMI `CallFailed` right after a UIM switch). Previously that transient failed the interface and netifd's teardown ran `mmcli --disable`, leaving the phone with no data until a reboot. Any other connect error still fails on the first try (`MM_CONNECT_FAILED` / forced restart path unchanged). Covered by `scripts/test-modem-startup.py` (transient-then-success and hard-failure behaviour) plus `test-lte-readiness.py`.

App `1.3.13-r1` is pinned in both assemblers (`23031c0eb9ea702894a18a838b780134e5058346`, APK SHA-256 `47116c6d75daf0be17a513a62e1321e331981fe6263f8406e802eccdfb186e4b`); 24.10 pins `1.3.13-r1` in the feed index. Not yet installed on the phone.


## OTA install of 1.3.13 and airplane-mode fix in 1.3.14 (2026-12-22)

- **1.3.14-r1 OTA verified end-to-end:** PC-staged sysupgrade passed `sysupgrade --test`; package DB updated. The OTA boot member (15,421,440 B, SHA-256 `2e80fc4a6618fcecacef04059609da00e8e73cbdb4d1ce9a323e0d7caa0c8d42`) matched a read-only p58 readback exactly.
- **Airplane mode cellular path passed:** cellular stayed disabled and `wwan` stayed down through 30 s; OFF restored LTE, `wwan` and the default route. Hostapd stayed configured/enabled throughout. PC NetworkManager inventory listed `ImmortalWrt`/BSSID during the cycle, but scan freshness was not established; a later explicit rescan was denied by NetworkManager, so AP beacon through the cycle is **unverified**, not a pass or fail. Evidence: `docs/evidence/wayne-1.3.14-ota-live-airplane-20261222.md`.
- One early test harness attempt aborted with exit 13 before reboot despite printing `state: connected`, `wwan up=true`, and an LTE route; its remote `grep -q`/SSH predicate gave a false negative. No reboot was sent. Subsequent checks matched captured modem output locally and four reboot samples passed.
- **Five controlled warm reboots:** USB-ECM returned in 30 s each time; modem, `wwan` and LTE default route returned 30–45 s after ECM. Reboots 2, 4 and 5 also showed procd-owned qmi-proxy, ModemManager and modem discovery, plus hostapd ENABLED on the AP interface. A 5/5 short sample does not close the intermittent reboot-hang issue; postboot beacon scan remains unverified. Evidence: `docs/evidence/wayne-warm-reboot-series-20261222.md`.
- **Restart-modem cannot keep Wi-Fi:** `wlan_pd` is a child of the modem root PD; the modem-subsystem restart powers WLAN down and the firmware then refuses WLFW CAP (QMI error 90). No option can keep Wi-Fi alive across that restart; 1.3.13 replaced the button with **Reboot device** and `restart_modem` refuses.
- Pins remain app `1.3.14-r1`; ROMs published as `testbuild-25.12.1-an-1.3.14` (`50996412664`) and `testbuild-24.10.4-an-1.3.14` (`50996418884`). 25.12 OTA installed and verified; cellular airplane gating/restoration live-verified. AP beacon through the toggle remains unverified because PC scan freshness is unavailable.
- **Charge-limit hold verified live:** at capacity 100% with limit 90/hysteresis 5 and USB present, two samples 5 s apart report `enabled`, `owned`, `inhibited: true`, `main_fcc_ua: 0`; sysfs shows `restrict_chg=1`, `restrict_cur=0`, `main/constant_charge_current_max=0`, `parallel/input_suspend=1`. Resume below 85% and low-battery shutdown are still unverified. Evidence: `docs/evidence/wayne-charge-limit-and-wlan-caps-20261222.md`.
- **WLAN combination constraint:** `iw list` advertises managed<=3, AP<=3, IBSS, P2P combinations separately — no rule mixes AP and managed on this driver/firmware. So AP+STA concurrency is not advertised; a STA test requires the AP down (or STA-only config). `iw dev` txpower read differently (38 vs 0 dBm) within seconds while hostapd was ENABLED, so hostapd status is the AP-state reference.
- **Live Wi-Fi AP client datapath (2026-12-22):** hostapd `ENABLED` (ImmortalWrt, BSSID `08:98:bc:9f:04:c0`, channel 1); connected Xiaomi-Pad-5 authenticated/associated/authorized in `hostapd.wlan0`; DHCP lease `192.168.3.241`; br-lan neighbor REACHABLE; router ping 2/2, 0% loss. This proves a real AP client datapath, beyond configured state; it does not verify fresh external beacon scan or STA mode. Evidence: `docs/evidence/wayne-wifi-ap-client-live-20261222.md`.
- **25.12 modem stack verified (card t_010eb96a):** dbus system bus up (`/run/dbus/system_bus_socket`, dbus-daemon --system --nofork), single ModemManager with modem 0 connected, `admin/modem/wayne` menu + ACL installed, ubus `wayne.charge`/`wayne.dashboard`/`wayne.telemetry` registered, zero qrtr0 "no longer controllable"/reprobe lines on this boot. Evidence: `docs/evidence/wayne-25-modem-stack-verified-20261222.md`.
- **WAYNEUP1 reader fix verified on device (card t_fcf3683d):** `/lib/upgrade/platform.sh` on the phone is byte-identical to the repo overlay (sha256 `f04fb06b…418f5f`) and contains the hexdump fallback plus unsigned mask; `od` is absent and `hexdump` present. A temp file with bytes `00 20 ED 00` prints `0 32 -19 0` yet `wayup_read_u32` returns `15540224` (correct 0x00ED2000). Build gate `scripts/wayne-upgrade.py` runs on the packed `rootfs.tar.gz` in every ROM build; `test-upgrade.py` 36 tests OK. Evidence: `docs/evidence/wayne-sysupgrade-hexdump-verify-20261222.md`.
- **Live LTE datapath / DNS:** direct-IP TCP fetch returned HTTP 204 and carrier DNS answered directly. During one bearer session (`10.4.81.132`) router dnsmasq forwarding timed out for public names while the daemon received and forwarded the query with no reply captured. A fixed-source-port `ucode` A/B then proved both non-EDNS and EDNS (UDPsize 1232) queries get replies from the carrier, so EDNS was ruled out; after the bearer re-established (`10.137.82.34`), loopback, phone and PC→`192.168.1.1` DNS all resolved and `curl` by hostname returned HTTP 204. The timeout was transient/session-bound; mechanism still open. See `docs/evidence/wayne-lte-dns-forwarding-20261222.md`.

### App pin 1.3.15-r1 (2026-12-22)

Both assemblers pin `luci-app-wayne-modemmanager` **1.3.15-r1**
(`02b5e27faf70276700b646f7d632dfd9f96bf604`, APK SHA-256
`777ab12a03052a67de9fe0f853221b101f10012f852179919fb944cce62ff0bf`). 24.10
resolves `1.3.15-r1` from the feed index (`WAYNE_APP_PIN`); 25.12 fetches the
APK from the pinned feed commit and verifies the hash. The change is the Wi-Fi
page charts: STA/client link metrics are plotted instead of AP zeros
(`3c34f63`). Local suites OK: test-2410, test-2512, test-modem-startup,
test-landing, test-dashboard, test-lte-readiness, test-app-parity.

### v1.0 shipped the wrong kernel — corrective v1.0.1 (2026-12-24)

`v1.0` was dispatched with the workflow's **stale defaults** (`source_run
47922560756` / `af0766e`, built 2026-12-07), not with the kernel the phone was
running. Proof from the two artifacts' `etc/wayne-build.json`:

| build | source_run | kernel tree | kernel sha256 |
| --- | --- | --- | --- |
| `testbuild-25.12.1-an-1.3.15-webfix` (booted) | 51121787361 (`60e84b6`, 2026-12-22) | `wayne/bar-base`, top `245dc879` "tty: give VT no prompt" | `fe1faf11…` |
| `v1.0` (hung on cold power-on) | 47922560756 (`af0766e`, 2026-12-07) | `adios-wayne`, top `f6721685` IPA parent | `e4e71250…` |

Different branches, five weeks apart, and the older tree lacks the VT/prompt fix
in `bar-base`. The phone hung after a shutdown and needed a forced reboot into
recovery to boot the system again.

- Workflow defaults now point at the kernel the device has booted
  (`51121787361` / `60e84b692a13…`), with a comment saying both values move
  together whenever a newer kernel is proven on hardware.
- Corrective release: `v1.0.1`, same tree as `v1.0` (app 1.3.21-r1, Wi-Fi
  cold-boot fix) with the `bar-base` kernel.

### App pin 1.3.21-r1 — rail icon fixes (2026-12-24)

Both assemblers now pin `luci-app-wayne-modemmanager` **1.3.21-r1** (feed commit
`09067bc`, apk sha256 `84fd1fff…`, 416 572 B; `check-wayne-app-pin.py` → `RESULT ok`).
The release fixes two navigation-rail defects found on the phone:

- the Wi-Fi glyph was drawn in the empty-track colour whenever no station RSSI
  existed, and this device's `wlan0` is an AP with no station signal of its own —
  so the indicator was invisible while Wi-Fi worked;
- the four signal dots sat on radius 31 at angles 126/108/90/72, which are not
  symmetric about 90°, so the row sat low-left and hugged the ring.

App README carries the detail; the phone test is a hard refresh after installing.

### Rail icon accepted by the owner (2026-12-25)

The owner signed off on the rail complication at app 1.3.28-r1 with a dark-mode
74 % screenshot: digits standing in a 44° opening at the top of the ring, arc caps
level with the digits' upper third, Wi-Fi glyph below, four signal dots riding the
bottom gap. The battery arc is anchored at the bottom-left and grows clockwise, so
the pale remainder always sits on the right, next to the dots — no build before
1.3.28 got that anchor right. Nothing in the icon is open any more.

### App pin 1.3.28-r1 — wider slot, larger digits (2026-12-25)

The owner's own 74 % shot puts the digits standing in the ring's opening, with the
arc caps level with the digits' upper third and daylight on both sides, so the top
slot widened from 27° to **44° a side** (left run `240°→316°`, right run
`44°→120°`) and the percentage grew to `fontSize 28` on baseline `27`. The digits'
corners stay ~18° from 12 o'clock at the inner radius, well inside the slot, so
nothing crosses the band even for a three-digit reading.

Pins: feed commit `7dc2d34`, apk sha256 `ddea775a…` (414 734 B);
`check-wayne-app-pin.py` → `RESULT ok` (pin, 25.12 index, 24.10 opkg index).

### App pin 1.3.27-r1 — percentage in the top slot (2026-12-25)

1.3.26 closed the top of the ring and floated the digits inside it; the owner
wants them between the two top ends, as in his mockup. The track is now split
into a left run `240°→333°` and a right run `27°→120°` (27° a side — at 50 px the
digits need daylight from the round caps), and the charge, still anchored at 240°
and growing clockwise, is clipped to those runs so it never paints across the
slot. At 85 % that leaves the right run lit `27°→84°` with the reference's own
36° pale sliver at `84°→120°`, next to the bottom gap. Percentage is
`fontSize 25` on baseline `29`.

Pins: feed commit `8197856`, apk sha256 `71419ba7…` (414 751 B);
`check-wayne-app-pin.py` → `RESULT ok` (pin, 25.12 index, 24.10 opkg index).

### App pin 1.3.26-r1 — icon ported to the owner's reference CSS (2026-12-25)

1.3.24 and 1.3.25 both anchored the battery fill at 12 o'clock, so they only moved
the pale remainder around; the owner's reference
([iPhone-Duo-New-Status-Icon](https://github.com/ovoowovo1/iPhone-Duo-New-Status-Icon))
plus five screenshots of its steps settle the geometry. The component now ports
that 1em coordinate system: ring `R 46.5` / stroke `7`, one 240° arc starting at
240° (bottom-left) with a 120° gap at the bottom, the fill growing clockwise as
`240 + pct × 2.4`, Wi-Fi arcs `R 30.5` / `R 17.9` with round caps as the cap dots,
and four `r 5` signal dots whose middle pair sits 5.5 units lower. The percentage
stays inside the ring (the reference has none). At 85 % the render's ink scan is
`236°→360°` + `0°→89°`, identical to a render of the reference page.

Pins: feed commit `8a31e14`, apk sha256 `fe7172e1…` (414 647 B);
`check-wayne-app-pin.py` → `RESULT ok` (pin, 25.12 index, 24.10 opkg index).

### App pin 1.3.25-r1 — the ring drains from the bottom (2026-12-25)

Both top-anchored fills were rejected on the phone: at 85 % the leftover percent
has to sit beside the number, and it read as a broken ring (top-left in 1.3.23,
top-right in 1.3.24). The owner picked the bottom-drain convention from a
three-way render ("B for sure"): the ring stays solid at the top at every level
and each lost percent widens the bottom gap around the four dots —
`gapHalf = 46 + (1 - pct/100) × 102`, green drawn as `[32, 180 - gapHalf]` and
`[180 + gapHalf, 328]`. At 100 % the whole track is lit, 85 % keeps 87° a side,
50 % keeps 51°, 0 % draws nothing.

Pins: feed commit `d3ebe8f`, apk sha256 `56ae1f36…` (414 776 B);
`check-wayne-app-pin.py` → `RESULT ok` (pin, 25.12 index, 24.10 opkg index).

### App pin 1.3.24-r1 — ring fill direction and dot clearance (2026-12-25)

1.3.23 matched the reference's geometry but two things were wrong on the device
and the owner circled them: an 85 % ring left its last 15 % at the **top-left**,
so the gauge looked like it never closed, and the four signal dots sat tight
against the ring's ends. 1.3.24 fixes both from measurements of the same
reference:

- fill now anchors at **12 o'clock and grows counter-clockwise** (down the left
  first). The reference's 50 % image has the dark arc on the left and the pale
  track on the right — the same angular ink scan that produced the gaps confirms
  it (dark 230–320° plus the top, pale 42–132°);
- bottom gap 42° → **46°**, dots **r 2.95 → 2.8**: ~9° clear of each ring end,
  ~12° between neighbours;
- the dot list is now `[31, 10, -10, -31]` — ascending angles ran **right to
  left** on screen, so with three bars lit the pale dot sat at the left.

Pins: feed commit `8ae7e71`, apk sha256 `1305f3d6…` (414 810 B);
`check-wayne-app-pin.py` → `RESULT ok` (pin, 25.12 index, 24.10 opkg index).

### App pin 1.3.23-r1 — rail icon rebuilt from the owner's reference (2026-12-25)

Both assemblers now pin `luci-app-wayne-modemmanager` **1.3.23-r1** (feed commit
`3aa4bfd`, apk sha256 `b1ecb2ea…`, 414 791 B; `check-wayne-app-pin.py` → `RESULT ok`).
1.3.22 tried to copy the owner's reference complication from screenshots and was
rejected on sight ("worse"); 1.3.23 measures the bitmap instead — connected
components, a Kåsa circle fit for the ring and ink coverage sampled by angle —
and converts those numbers into the 0–100 viewBox:

- ring is **two arcs**, centre (50, 51), R 28.9, stroke 5.5, with a 32° gap at the
  top for the percentage and a 42° gap at the bottom for the dots; the single
  264° arc ran under the dots and they merged with it;
- percentage: font-size 20, baseline 34.4 (cap height 14.5), inside the top gap;
- Wi-Fi glyph origin y 61.3, arcs r 10 / 17.4, wedge 5.9 — bigger and lower than
  a glyph centred on the ring;
- four dots r 2.95 on the ring's radius at ±10° and ±31° off straight down, inside
  the bottom gap; they stay data-driven (lit per cellular bar).

Rendered at 256 px the ink bbox is x 47–208 / y 50–210 against the reference's
47–206 / 51–210. The battery fill walks both segments clockwise from the top gap,
so the arc stays proportional although the track is broken in two.


### App pin 1.3.19-r1 and the `v1.0` release tag (2026-12-24)

Both assemblers pin `luci-app-wayne-modemmanager` **1.3.19-r1**
(`b110b651954e85cf0ea88af64b01c6e435d8a4e7`, APK SHA-256
`f013c76278f8830e1b5fb66df1a1056b5c6509a9644f54b3cc359f24a972c2ab`). Since
1.3.15 the app gained the DHCP lease join in the Wi-Fi client list, the vnstat
month fallback, the Messages rail shortcut and the SIM slot tiles.

Release tags now have two classes:

### Wi-Fi silent after a cold power-on (2026-12-24)

Symptom: phone powered off (battery empty or a normal shutdown), powered back on,
no SSID. `wlan0` exists and is `type AP`, hostapd runs, `iwinfo` shows
`Channel: 0 (unknown GHz)`, `Tx-Power: 0 dBm`. A reboot — or `wifi down/up radio0`
— brings it back.

Evidence from the phone (`devhamid`, 25.12.1, boot 08:14):

```
08:14:51 hostapd: wlan0: interface state UNINITIALIZED->COUNTRY_UPDATE
08:14:56 hostapd: Failed to set beacon parameters
08:14:56 hostapd: Interface initialization failed
08:14:56 hostapd: wlan0: AP-DISABLED          <- parked for good, nobody retries
09:21:10 hostapd: wlan0: AP-ENABLED           <- after a manual wifi down/up
```

`icnss: WLAN FW is ready` lands at t≈45.2 s on this boot, the wifi-scripts start
at t≈46 s, and the first beacon set fails at t≈51 s: the cold boot reloads the
WLAN firmware from scratch, so the SAP start races the driver's post-FW
initialisation. A warm reboot skips that window, which is why a reboot "fixes" it.

The existing supervisor (`wayne-wlan` → `wlan-supervise.sh` → `wlan-load.sh`)
could not catch it: its health check was `iw dev wlan0 info | grep 'type AP'`,
and a parked BSS still reports `type AP`. `force_ap_up()` therefore returned
success and the retry loop exited.

Fix (`overlay-openwrt/usr/lib/wayne/wlan-load.sh`):

- `bss_state()` reads the last `hostapd: <iface>: AP-(ENABLED|DISABLED)` line
  from the ring buffer (this image ships no `hostapd_cli`).
- `bss_events()` counts those lines so a retry waits for its own outcome instead
  of reading the previous cycle's verdict.
- `ap_live()` = interface is `type AP` **and** the BSS is not `AP-DISABLED`.
- `force_ap_up()` settles 12 s after the reload (hostapd parks a failed BSS ~5 s
  in), then judges; a disabled BSS triggers the radio cycle it already knew how
  to do, waiting for a fresh AP event between attempts (up to `MAX_ATTEMPTS`).

Verified on the phone: healthy run is a no-op (`AP wlan0 up (bss=enabled)`), a
parked BSS is detected and recovered in one cycle (~8 s,
`RESULT AP wlan0 live (bss=enabled)`), and the AP comes back with clients
reassociating.

- `testbuild-<base>-an-<appver>[-suffix]` — prerelease, the working line.
- `v<major>.<minor>` — stable release of the wayne port. The publish step maps
  `v[0-9]*` to `prerelease=false` and titles the page `wayne vX.Y — ImmortalWrt
  <base>`; the 25.12 lane's tag guard accepts exactly these two shapes.

The base image version lives in the release title, the notes and `MANIFEST`, not
in the tag, so `v1.1`, `v1.2` … stay sortable and one project version can be cut
from whichever base is current.
