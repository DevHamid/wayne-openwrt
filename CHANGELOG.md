# Changelog

All notable changes to this project. This is the human-readable history; the
same content is published on the [Releases page](https://github.com/DevHamid/wayne-openwrt/releases),
where each release also carries the built boot images as downloadable assets.

The format loosely follows [Keep a Changelog](https://keepachangelog.com/).

## Unreleased

### 📖 Documentation

- 🖼️ **showcase:** nine WebUI screenshots from the phone (home summary, data usage, cellular radio, Wi-Fi, SMS Manager, battery, storage, system, thermal) added to the README gallery and `docs/screenshots/`

### 🐛 Bug fixes

- 🐛 **sysupgrade:** LuCI *Flash image* no longer aborts after Continue — the page starts `/usr/sbin/wayne-web-flash`, which detaches `sysupgrade` into its own session so rpcd's 30 s `file.exec` timeout and pipe teardown cannot kill it mid-install ([evidence](docs/evidence/wayne-web-flash-rpcd-kill-20261223.md))

## v0.14.11

**2026-12-06** · [compare changes](https://github.com/DevHamid/wayne-openwrt/compare/nightly...v0.14.11)

### 📖 Documentation

- 🏷️ **progress:** clean-flash Wi-Fi AP verified on-device from v0.14.10 sideload — pocket modem works from a clean flash ([`95329db`](https://github.com/DevHamid/wayne-openwrt/commit/95329dbfedbfb195c26aa27ffeb5748d9714ae12))

### 🧩 Other

- 🏷️ **thermal:** schedutil governor + cap big cluster for cooler idle (pocket modem) ([`4969544`](https://github.com/DevHamid/wayne-openwrt/commit/4969544590b49f2996c19cb4e4a4d00e95e2a47c))

### ❤️ Contributors

- Ahmad Syarwan Hamid

## v0.14.10

**2026-12-06** · [compare changes](https://github.com/DevHamid/wayne-openwrt/compare/v0.14.9...v0.14.10)

### 🩹 Fixes

- 📶 **wifi:** persist clean-flash AP interface, MAC and no-jail startup ([`2238456`](https://github.com/DevHamid/wayne-openwrt/commit/2238456957a17173e3ce3b6a2961281a3a165f98))

### ❤️ Contributors

- Ahmad Syarwan Hamid

## v0.14.9

**2026-12-06** · [compare changes](https://github.com/DevHamid/wayne-openwrt/compare/nightly...v0.14.9)

### 🩹 Fixes

- 🏷️ **diagd:** re-run DIAG mask handshake on EINVAL read ([`0507d5f`](https://github.com/DevHamid/wayne-openwrt/commit/0507d5fc5bc00c3d901ab055a5dd71e8519561d0))
- 📶 **wlan:** require WLFW helper in every 24.10 assembly path ([`1b5921c`](https://github.com/DevHamid/wayne-openwrt/commit/1b5921ca7d2610fb95630f094e4ea023e7fe7531))
- 🏷️ **diagd:** apply session-lifecycle patch — one claim per open, exit on failure, drop malformed ioctls ([`1c39aab`](https://github.com/DevHamid/wayne-openwrt/commit/1c39aabfb68b47513f531bdbd3493f3af7803d7d))
- 📶 **wifi:** include late-AP DHCP fallback in dnsmasq ([`1eec140`](https://github.com/DevHamid/wayne-openwrt/commit/1eec140c23c403f7910b8af256809103c0289ea2))
- 📡 **modem:** verify parentless IPA-v2 driver before MM pairing ([`87fda84`](https://github.com/DevHamid/wayne-openwrt/commit/87fda84ae76ac2e63e3a3f348274fe455c5d8b55))
- 🏷️ **wlfw:** treat matched Wayne final-BDF MALFORMED_MSG as non-fatal ([`d1e3881`](https://github.com/DevHamid/wayne-openwrt/commit/d1e3881c7323477653edd7fd35508c14ef478646))

### 📖 Documentation

- 🏷️ **progress:** 2026-12-06 — bootloop (DIAGD lifecycle) + fresh-flash Wi-Fi (DHCP confdir) root-caused and built ([`4bcb28e`](https://github.com/DevHamid/wayne-openwrt/commit/4bcb28e21fe696150f8082de825db434a0e27d4c))
- 🏷️ **progress:** 6 Dec — LTE data + Wi-Fi AP verified on-device; core milestone reached; hardened split-ROM built (47634456281) ([`ec91e90`](https://github.com/DevHamid/wayne-openwrt/commit/ec91e90da2502b5614dcfb93322a92dd9d7aa74a))

### 📦 Build

- 🏷️ **diag:** LSM_DEINIT at open + document DIAG starvation root cause ([`7d91cc9`](https://github.com/DevHamid/wayne-openwrt/commit/7d91cc9cc90aeada7952104e299a027812d43880))

### ❤️ Contributors

- Ahmad Syarwan Hamid

## v0.14.5

**2026-12-01** · [compare changes](https://github.com/DevHamid/wayne-openwrt/compare/v0.14.4...v0.14.5)

### 🩹 Fixes

- 🏷️ **init:** dispatch modem boot one-shots through rc.common ([`fe37892`](https://github.com/DevHamid/wayne-openwrt/commit/fe37892d2ac463e545b382ffa8682928797f643e))

### 📖 Documentation

- update README and PROGRESS for merged fixes ([`5be9f82`](https://github.com/DevHamid/wayne-openwrt/commit/5be9f82cf51bdd51a55ca0dde7c7b1681575e376))

### ❤️ Contributors

- shifu

## v0.14.4

**2026-12-01** · [compare changes](https://github.com/DevHamid/wayne-openwrt/compare/nightly...v0.14.4)

### 🩹 Fixes

- ⬆️ **ota:** repair custom bundle handoff and release dispatch contracts ([`36633bf`](https://github.com/DevHamid/wayne-openwrt/commit/36633bf32c9744615063741fb90893c35684d2e9))
- 📡 **modem:** encode and decode UIM TLVs with 16-bit lengths ([`77dc4c8`](https://github.com/DevHamid/wayne-openwrt/commit/77dc4c81963ecdc74be6af7df7ccc77edc3760bb))
- 📶 **wifi:** retain async registration and safe native LuCI defaults ([`a101023`](https://github.com/DevHamid/wayne-openwrt/commit/a1010236e58f4685f135be47b2834608e9eeb15b))

### ❤️ Contributors

- shifu

## v0.14.1

**2026-11-30** · [compare changes](https://github.com/DevHamid/wayne-openwrt/compare/v0.14.0...v0.14.1)

### 📦 Build

- incremental 24.10 ROM build off v0.14.0 (USIM AID activation + IPA net-port replay) ([`2eb079b`](https://github.com/DevHamid/wayne-openwrt/commit/2eb079b0cdd93582c2025a79e087502abc966b4e))

### ❤️ Contributors

- shifu
## v0.14.2

**2026-11-30** · [compare changes](https://github.com/DevHamid/wayne-openwrt/compare/v0.14.1...v0.14.2)

### 📦 Build

- 🏷️ **assemble:** install wayne-mm-netport init + rc.d S72 ordering ([`d7e5854`](https://github.com/DevHamid/wayne-openwrt/commit/d7e5854a9b61d01da50d08ac684fecdcb10149dc))
- ship wayne-uim-activate binary in the 2410 ROM ([`f5b4dd1`](https://github.com/DevHamid/wayne-openwrt/commit/f5b4dd106bd75fcb7ba8ca0e00da26eecd0d3035))

### ❤️ Contributors

- shifu
## v0.14.3

**2026-11-30** · [compare changes](https://github.com/DevHamid/wayne-openwrt/compare/v0.14.2...v0.14.3)

### 📦 Build

- 🏷️ **assemble:** netport S72->S98, dpm-open/uim-activate 98->99 ([`2401831`](https://github.com/DevHamid/wayne-openwrt/commit/2401831755dab066546d14c9684057c0cc646548))

### ❤️ Contributors

- shifu

## v0.14.0

**2026-11-30** · [compare changes](https://github.com/DevHamid/wayne-openwrt/compare/v0.13.0...v0.14.0)

### 🩹 Fixes

- 📡 **modem:** run IPA DPM-Open-Port before ModemManager WDA data-format ([`14a3fdf`](https://github.com/DevHamid/wayne-openwrt/commit/14a3fdf3a4aa7cc985fa4dec8d9e01b02aadf83e))

### 📖 Documentation

- record wayne-dpm-open fix (DPM-before-WDA) in README, root cause locked ([`b008f0a`](https://github.com/DevHamid/wayne-openwrt/commit/b008f0a0a7dd2f6e7f96da83a556f5f3e533f817))

### 🧩 Other

- 🏷️ **wayne-dpm-open:** add gate-1 IPA net-port report loop ([`915bf48`](https://github.com/DevHamid/wayne-openwrt/commit/915bf48fbb431e64d352c7a6e291b4982d2c664c))
- 🏷️ **assemble:** prefer wayne feed first so patched ModemManager shadows stock ([`d5cd92a`](https://github.com/DevHamid/wayne-openwrt/commit/d5cd92a23086c276f765d7a32969fbd95c0e9b9a))

### ❤️ Contributors

- shifu
- shifu-agent

## v0.12.0

**2026-11-28** · [compare changes](https://github.com/DevHamid/wayne-openwrt/compare/v0.11.0...v0.12.0)

### 🩹 Fixes

- 🤖 **ci:** build-2410 provenance guard pins the v2 (sfr-v2) baseline, not v0.9.16 adios ([`6926748`](https://github.com/DevHamid/wayne-openwrt/commit/6926748e0158fb5064ba79bf128aee1317ed38a0))
- 🏷️ **release:** accept unbracketed changelog heading in release-note extractor ([`723e4d4`](https://github.com/DevHamid/wayne-openwrt/commit/723e4d43c3fe5fe95392a5d22024efe405f9bf96))
- 🤖 **ci:** revert build-2410 guard to adios baseline (v2 kernel exceeds 32MiB boot) ([`e745c48`](https://github.com/DevHamid/wayne-openwrt/commit/e745c4817a32dbd8962792b99640cb9a0a6e557c))
- 📡 **modem:** tag driver-less rmnet_ipa0 via KERNEL match in 77-mm-qcom-soc.rules ([`ee73b50`](https://github.com/DevHamid/wayne-openwrt/commit/ee73b500b07dbb6acf2cf04b82eacb003eaa91fe))

### 📖 Documentation

- net-port gate SOLVED — qcom-soc modem ALIVE with both ports ([`f77ea6f`](https://github.com/DevHamid/wayne-openwrt/commit/f77ea6fbeb38451bbf9dcc53334be6b9d91f7e15))

### 🧩 Other

- 🏷️ **Switch:** wayne-uim-activate to static raw-libqrtr; wire into ROM build ([`9089130`](https://github.com/DevHamid/wayne-openwrt/commit/90891307eea469edcc3b749e211ca0714dc88a34))

### ❤️ Contributors

- hermes
- shifu

## v0.11.1-test

**2026-11-28** · [compare changes](https://github.com/DevHamid/wayne-openwrt/compare/v0.11.0...v0.11.1-test)

### 🩹 Fixes

- 🤖 **ci:** build-2410 provenance guard pins the v2 (sfr-v2) baseline, not v0.9.16 adios ([`6926748`](https://github.com/DevHamid/wayne-openwrt/commit/6926748e0158fb5064ba79bf128aee1317ed38a0))
- 🏷️ **release:** accept unbracketed changelog heading in release-note extractor ([`723e4d4`](https://github.com/DevHamid/wayne-openwrt/commit/723e4d43c3fe5fe95392a5d22024efe405f9bf96))
- 🤖 **ci:** revert build-2410 guard to adios baseline (v2 kernel exceeds 32MiB boot) ([`e745c48`](https://github.com/DevHamid/wayne-openwrt/commit/e745c4817a32dbd8962792b99640cb9a0a6e557c))

### ❤️ Contributors

- shifu

## v0.11.0

**2026-11-28** · [compare changes](https://github.com/DevHamid/wayne-openwrt/compare/wayne-24.10-diagd-20261127-1418...v0.11.0)

### 🩹 Fixes

- 🤖 **ci:** changelog commit-back checks out fresh main, not the tag ([`2131721`](https://github.com/DevHamid/wayne-openwrt/commit/21317215eecd9f2126b4415336ecc3a2ccbfcb9d))
- 🤖 **ci:** grant changelog job workflows:write for commit-back on moving main ([`5f8f6a9`](https://github.com/DevHamid/wayne-openwrt/commit/5f8f6a9d95daed00743f5eb80c2edcc077f67696))
- 🤖 **ci:** patch_ipa_netport anchors on mbimmux arm, not return form ([`68f7348`](https://github.com/DevHamid/wayne-openwrt/commit/68f7348c87ad124e47afb0d9b567ef12dfd7b1cf))
- 📡 **modem:** report IPA netdev rmnet_ipa0 to ModemManager hotplug ([`6aa66f2`](https://github.com/DevHamid/wayne-openwrt/commit/6aa66f2453ee8034368b674faf2923597f3a8cc7))
- 🤖 **ci:** split tag trigger so v* tag pushes actually run docs ([`7b39076`](https://github.com/DevHamid/wayne-openwrt/commit/7b39076e8ab31ad08bb17f54b66aa689c9dd4af6))
- 🤖 **ci:** make patch_ipa_netport tolerant of MM release quoting/indent variants ([`d974f02`](https://github.com/DevHamid/wayne-openwrt/commit/d974f02650f7746ab84a44313056b26384dfc8d7))

### 📖 Documentation

- modem DIAG drain fixed and verified on device (t_089e0a03 closed) ([`0f0d318`](https://github.com/DevHamid/wayne-openwrt/commit/0f0d318c917e704c62cafe1df854f45e6ed7b326))
- add pocket-modem progress + technical net-port blocker ([`8176df0`](https://github.com/DevHamid/wayne-openwrt/commit/8176df07e6c6664a6dc4b5f238125ad033a4d742))
- radio power-state fix + registration bottleneck (consumer progress) ([`a345c2d`](https://github.com/DevHamid/wayne-openwrt/commit/a345c2d2a2e8d73cef32feb2eab6fa74c08e0c6e))

### ❤️ Contributors

- shifu

## [v0.9.10] — M7 probe script

`scripts/m7-docker-probe.sh` → `/root/m7.sh` (installed by `build.yml`, re-copied
by `overlay-installer/init`). Answers M7 with the running kernel:

- `/proc/cgroups` listing + a real memcg mount that must ACCEPT
  `memory.limit_in_bytes` (listing alone is not proof).
- freezer / pids / devices cgroup mounts.
- `unshare -n` (a net namespace must open, not merely exist).
- overlay mount with copy-up write on the real root filesystem — the exact
  thing `overlay2` needs.
- veth pair + bridge creation, MASQUERADE rule insert/delete.
- RAM/disk headroom and whether a `docker` binary exists.

Verdict: `M7=YES` / `M7=DEGRADED` / `M7=NO`, written to `/root/m7.log`.
Read-only apart from temporary objects it removes.

## [v0.9.10] — 2026-10-17 — M7 prep: container kernel enablers

Kernel config audit for the Docker probe. Vendor defconfig already carried
`CGROUPS`, `CGROUP_SCHED`, `CGROUP_CPUACCT`, `NAMESPACES`, `NET_NS`,
`OVERLAY_FS`, `BRIDGE`, `NF_NAT`, `NETFILTER_XT_TARGET_MASQUERADE`.

Added to `kernel-config-fragment.txt` (pure enablers, no behaviour change):

```
CONFIG_MEMCG=y  CONFIG_MEMCG_SWAP=y   <- withheld (see bisect note below)
CONFIG_CGROUP_DEVICE=y  CONFIG_CGROUP_FREEZER=y  CONFIG_CGROUP_PIDS=y
CONFIG_VETH=y  CONFIG_BRIDGE_NETFILTER=y
```

**Resolved 2026-10-17:** the build failure was `CONFIG_BRIDGE_NETFILTER=y`.
`net/bridge/br_netlink.c` references `nf_call_iptables` / `nf_call_ip6tables` /
`nf_call_arptables`, members that this vendor `br_private.h` does not have
(LKGeek removed br_netfilter). Symbol dropped; `VETH` + `BRIDGE` +
`CGROUP_DEVICE/FREEZER/PIDS` all compiled. Docker's userland proxy covers the
missing bridged-frame filtering for published ports.

**Bisect note:** the first commit carrying all of these (`f6613d1`) failed the
kernel-build step, so this entry describes the *intended* set. The shipped
order is cgroup-device/freezer/pids + veth + bridge-netfilter first; `MEMCG*`
is re-added in a separate commit so a failure there is unambiguously its fault.
Job logs need repo admin (403), so the split is the only way to attribute the
break.

- No `MEMCG` → dockerd exits with *"kernel does not support memory limit
  capabilities"*.
- No `VETH` → containers start but have no network.
- `USER_NS` deliberately left OFF (vendor default). Only rootless Docker needs
  it; root dockerd does not.
- `overlay2` on f2fs/ext4 and real RAM headroom remain probe questions, not
  config questions.

## [v0.9.9] — 2026-10-17 — M6 proven working + screen backlight node fixed

### M6 — USB OTG host mode: WORKS (no kernel patch needed)

Decisive test with the **PC unplugged** (external VBUS was the only blocker):

```
[16:53:20] pre: mode=host udc=a800000.dwc3
[16:53:20] extcon4=USB=0 USB-HOST=1 DP=0
[16:53:20] reg75=enabled TYPEC_MODE=Powered cable w/ sink
[16:53:20] usb_devs=1-0:1.0 1-1 1-1.1 1-1.1:1.0 1-1.2 1-1.2:1.0 1-1:1.0 2-0:1.0 usb1 usb2
```

Real drivers bound downstream:

```
usb 1-1:   idVendor=1a40 idProduct=0801  "USB 2.0 Hub"        (4 ports)
usb 1-1.1: idVendor=0781 idProduct=5590  SanDisk "Ultra"      + usb-storage -> scsi host0 -> sda1 sda2 (FAT parsed)
usb 1-1.2: idVendor=046d idProduct=c542  Logitech Wireless Receiver -> USB HID Mouse input5
```

**Root cause, closed:** with the PC attached, `/sys/class/power_supply/usb`
reports `VOLTAGE_NOW=5019531` — an external 5V is being driven *into* the port.
The PM660 refuses to start its own boost under back-feeding, which is exactly
what `wa_flags=0x72` (`BOOST_BACK_WA`) encodes; all four softstart currents
returned `TIMEOUT rc=-22`. Unplugging the PC removes the back-feed and the same
path softstarts first try.

- The kernel was never wrong: `mode_store` already does the right thing
  (`vbus_active=false` + `dwc3_id_start_peripheral`, `vbus_dwc3` supply wired
  in v0.9.7). **No new driver patch.**
- The v0.9.8 non-fatal patch is what kept this debuggable: on v0.9.7 the VBUS
  refusal aborted before `dwc3_host_init()` and xHCI never appeared.
- Operational rule: host mode is standalone-only. The PC (console) and the
  phone's own source role cannot share the port — observe detached logs
  (`/root/vbus.log` + `dmesg`) or use the serial console during host runs.
- Clean teardown confirmed on PC replug: `Nothing attached`, `reg75=disabled`,
  `usb_devs=` empty, xhci buses deregistered.

### Build: M6 harness is now part of the image

`/root/m6.sh` (role switch + 60s auto-rollback) and `/root/vbus-host-test.sh`
(detached VBUS/enumeration probe) are installed by `build.yml` and re-copied to
the target rootfs by `overlay-installer/init` on every boot, exactly like
`screen.sh`. Previously they only existed in the repo, so every reflash meant
retyping them one line at a time over the serial console.

### Screen: the guard ran but wrote a stub

`screen.sh off` set `brightness 0` and the panel stayed lit. The guard was
alive (`guardfg 90` pid 4398, armed) and doing its job — it was pointed at the
wrong node.

- `/sys/class/leds/lcd-backlight/brightness` — accepts writes, readback is
  clean, **panel never changes** (stub).
- `/sys/class/backlight/backlight/brightness` — `type=raw`, max 4095, verified
  on-device: `0` = panel dark, `4095` = panel lit.
- `/sys/class/graphics/fb0/blank` — exists (4096 B, writable) but reads back
  EMPTY; with `Continuous splash enabled` the DSI path is bootloader-owned, so
  backlight is the actuator to rely on.
- `scripts/screen.sh` now auto-selects the first writable `/sys/class/backlight/*`
  and falls back to the LED node only if none exists.

## [v0.9.8] — 2026-10-16 — M6 on-device follow-up (host regression) + screen guard under procd

### M6: v0.9.7 regression — host mode lost entirely

v0.9.7's DT fix (`vbus_dwc3-supply`) is correct wiring, but on-device the charger's
`smblib_vbus_regulator_enable()` FAILED and `dwc3_otg_start_host()` bailed before
`dwc3_host_init()` — `usb_devs` empty for the whole run (worse than v0.9.6, which at
least brought the xHCI root hubs up). Log: `unable to enable vbus_reg` then
`unable to start host`.

- **`patches/dwc3-vbus-nonfatal.sh`**: log the rc and CONTINUE — host mode always
  comes up; also make the disable path non-fatal (a failed disable skipped all host
  teardown and wedged the next start).
- **`patches/charger-vbus-diag.sh`**: `smb-lib.c` gates every `smblib_err()` behind
  `#ifdef DEBUG`, which the Makefile never defines, so the charger printed NOTHING.
  Adds unconditional `pr_err()` at ENTER / votable-NULL / OTG_CFG-write / boost
  softstart TIMEOUT / EXIT `rc=N`, so the next flash names the failure.

### Screen: guard supervised by procd + `on` veto

- **`overlay-openwrt/etc/init.d/burnin-guard`**: `USE_PROCD=1` + `screen.sh guardfg 90`
  (respawn 3600 5 5). v0.9.7 backgrounded the daemon from `start()`, and procd reaped
  that child on return — so the screen never went off.
- **`scripts/screen.sh`**: new `guardfg` (foreground twin of `guard`); `on` drops a
  VETO flag (`/tmp/.screen.on`, tmpfs — cleared by reboot) that the guard honours, so
  a manual `on` STAYS on. `off`/`guard`/`stop` clear it. v0.9.7 pidfile bug
  (`$$` vs `$!`) also fixed in all modes.

## [v0.9.7] — 2026-10-16 — M6 VBUS root-cause DT fix + in-image screen/burn-in automation

Two fixes in one build. Neither needs a p64 reformat: flash the installer-boot
image (`fastboot flash boot`) and the new boot/rootfs drop in.

### M6 — OTG host 5V (VBUS) root cause + fix

`scripts/vbus-host-test.sh` proved the writable knob
`/sys/module/policy_engine/parameters/pd_vbus_ctrl` does NOTHING: with
`pd_vbus_ctrl=1` and `mode=host` held 120s, `extcon3 (qpnp-smb2)` stayed
`USB=0 USB-HOST=0`, `regulator.75 smb2-vbus` stayed `disabled`, `BOOST_CURRENT=0`,
and only the two xHCI root hubs appeared (no downstream device). Root cause is
in the kernel/DT, not userspace.

Source-verified (DevHamid/LKGeek_sdm660@build-all-rekernel): `dwc3_otg_start_host()`
(`drivers/usb/dwc3/dwc3-msm.c`) raises the OTG 5V boost ONLY through
`devm_regulator_get_optional(dev, "vbus_dwc3")` + `regulator_enable()`. The stock
`ssusb@a800000` DT node (`sdm660-common.dtsi`) declares `USB3_GDSC-supply` +
`dpdm-supply` but **no** `vbus_dwc3-supply`, so `get_optional` returns NULL and the
enable is silently skipped → `smb2-vbus` never rises → nothing enumerates. Android
masks this because its userspace USB HAL enables `smb2-vbus` itself; OpenWrt has no
such HAL.

- **`patches/usb3-vbus-dwc3-supply.sh`**: idempotently adds
  `vbus_dwc3-supply = <&smb2_vbus>;` to the `ssusb@a800000` node.
- **`.github/workflows/build.yml`**: new step "Apply M6 VBUS DT fix" runs the patch
  before compile and greps the tree to confirm it landed.

Next: flash, seat an OTG device, expect `regulator.75 = enabled` and a `1-1:` device.

### Screen / burn-in automation now IN THE IMAGE

`scripts/screen.sh` + `overlay-openwrt/etc/init.d/burnin-guard` were committed but
**never installed** by the build — so the panel stayed lit on the logo and the
user had to run `screen.sh` by hand. Fixed:

- **build.yml** installs `/root/screen.sh` + `/etc/init.d/burnin-guard` and the
  `S99burnin-guard` rc.d link into the image.
- **overlay-installer/init** re-installs both every boot (outside the
  install-once marker), so an already-provisioned p64 picks them up too.
- **`screen.sh` new `guard` mode**: blank after N s, then RE-ASSERT the blank every
  R s. A one-shot `offdelay` can be silently undone by the panel driver coming up
  late — re-asserting wins that race. `burnin-guard` now calls `screen.sh guard 90`.
- **kill-path bug fixed**: the daemons trap HUP/INT/TERM to survive a closed
  session, so the old `kill` (SIGTERM) was IGNORED and the guard kept re-blanking
  right after a manual `on`. `kill_prev` now uses SIGKILL with a `/proc` cmdline
  check (pid-reuse safe). This is the real cause of "offdelay only works after I
  run status/off/on first".

Manual override is unchanged and instant: `sh /root/screen.sh on`, or
`/etc/init.d/burnin-guard stop`.

## [v0.9.6] — 2026-10-15 — M5 persistence: usb0 as real UCI interface (DHCP + dropbear)

M5 hardware verified 2026-10-15: single configfs gadget brings up `acm.usb0`
(`/dev/ttyGS0` serial console) + `rndis.usb0` (USB ethernet). On the PC:
`/dev/ttyACM0` + `rndis_host` NIC. Device: `ttyGS0` + `usb0` @ 192.168.42.1.

**Post-M5 bug:** dropbear never listened on the gadget at boot.

Root cause: `usb-gadget.init` fallback did `ip addr add 192.168.42.1/24 dev usb0`
— a raw address invisible to netifd. dnsmasq (no UCI dhcp.usb0) served no DHCP,
and dropbear refused with `interface usb0 usb0 has no physdev or physdev has no
suitable ip`. The PC then had no IPv4 on the RNDIS NIC at all (link-local only),
so `ssh root@192.168.42.1` = connection refused. dropbear only listened after a
manual `uci delete dropbear.@dropbear[0].Interface` + restart.

- **`overlay-openwrt/usb-gadget.init`**: fallback now creates a real UCI interface
  — `network.usb0` (static 192.168.42.1/24) + `dhcp.usb0` (dnsmasq, lease .100+)
  — and adds `usb0` to dropbear's Interface list only when that list exists. Result:
  plug phone into PC -> DHCP lease -> `ssh root@192.168.42.1`, no manual steps.
  The br-lan path (DHCP @ 192.168.1.1) is unchanged and preferred when it works.

Flashing: `wayne-installer-boot-v0.9.6.img` via `fastboot flash boot` only — the
existing rootfs/config on p64 is kept; no userdata reformat.

## [v0.9.5] — 2026-10-15 — M5: USB gadget ethernet + serial console from ONE gadget

**Path R (runtime UDC steal) is DEAD.** Unbinding the `dwc3` platform device to
free the UDC for a configfs gadget **panics this vendor kernel** — twice, two
independent scripts, both times the phone dropped and rebooted. Console dies at
`echo a800000.dwc3 > /sys/bus/platform/drivers/dwc3/unbind`, log truncates at
`unbind rc=0`, no further output ever reaches disk. Not recoverable at runtime.

**Root cause of the whole M5 blocker:** `CONFIG_USB_G_SERIAL=y` made the legacy
`g_serial` gadget bind the single UDC (`a800000.dwc3`) automatically at boot.
Nothing else can then claim the UDC — every configfs gadget fails with
`ash: write error: Resource busy`.

Changes:

- **`kernel-config-fragment.txt`**: `CONFIG_USB_G_SERIAL` is now **not set**.
  `USB_CONFIGFS_ACM`/`_RNDIS`/`_NCM`/`LIBCOMPOSITE` stay on.
- **New `overlay-common/usb-gadget.sh`**: `usb_gadget_up()` builds ONE configfs
  composite gadget `g1` — `acm.usb0` → `/dev/ttyGS0` (console) + `rndis.usb0` →
  `usb0` (ethernet). Idempotent (safe to call twice).
- **`overlay-openwrt/init`, `overlay-debug/init`, `overlay-installer/init`**:
  replace the old "wait for g_serial" logic with a call to `usb_gadget_up`.
- **New `overlay-openwrt/usb-gadget.init`** (`/etc/init.d/usb-gadget`, `START=95`):
  the persistent p64 rootfs boots procd, not our `/init`, so this service builds
  the gadget there and bridges `usb0` into `br-lan` (fallback: static
  `192.168.42.1/24` + dropbear Interface `usb0`).
- **`overlay-installer/init`**: installs the service + script into the target
  **outside** the install-once guard, so an already-installed p64 also gets it.
- **`build.yml`**: ships `usb-gadget.sh` into all three images and the init.d
  service into the OpenWrt/installer images.

NOT yet built or flashed. Requires CI unfreeze (one kernel rebuild).

## [v0.9.4] — 2026-10-14 — debug installer (robust /init)

Root cause confirmed: the installer `/init` died at **runtime**, silently. Prime
suspect: v0.9's `exec >/dev/console` (line 39) — if that redirect fails, a
non-interactive POSIX shell **exits**, PID 1 dies, the vendor kernel panics, and
the phone reboots to Android with zero output. The working `openwrt` `/init`
never performs that redirect.

Changes (install logic + all 5 guards **unchanged**):

- **No `exec >/dev/console`** anywhere. All output is *mirrored* to
  `/dev/console`, `/dev/ttyGS0`, and `/tmp/installer.log`.
- **Timestamped** `say()` at every step, so the last line printed is the exact
  failure point.
- **`EXIT`/`INT`/`TERM` trap** → no path can kill PID 1; any failure respawns a
  rescue shell on USB serial instead of panicking.
- **Rescue shell from the first seconds**, on `ttyGS0`, respawning forever.
- **configfs `f_acm` fallback** if legacy `g_serial` never binds a `ttyGS0`.
- **3 s "plug in now" pause** before any work.
- CI now prints the installer `/init` sha256 and asserts the `exec >/dev/console`
  line is gone.

## [v0.9.3] — 2026-10-14 — installer-boot.img root-cause investigation

- Symptom: `fastboot boot installer-boot.img` → stuck at Mi logo, no `ttyACM0`,
  phone reboots to Android. `openwrt-boot.img` and `donor-control.img` boot to
  `ttyACM0` fine.
- Evidence gathered from CI run #12 logs (steps 8/9/15/16/17/18/19/20):
  - Step 18: installer uses the plain `pack-boot.py` + donor cmdline verbatim
    (312 chars, **no `root=`**) — the old `root=` theory is dead.
  - `check-pack.py` PASS: kernel + ramdisk byte-identical after re-pack, cmdline
    preserved (312 chars), image 21,348,352 bytes.
  - Ramdisk sizes: `openwrt-boot.img` 6,907,814 B (WORKS) vs `installer-boot.img`
    6,908,450 B (FAILS) — a 636 B delta ≈ the init-script size difference. Kernel
    bytes identical, same rootfs.
  - Kernel config + OTG hard gate (steps 15/20): all green — no kernel-side
    gadget problem.
- Conclusion: **the only functional difference between the working and failing
  image is `/init` itself.** The installer `/init` is clean on disk (`sh -n` OK,
  no CRLF, no non-ASCII), so the failure is at *runtime*: it dies early on-device,
  before it can bring up / use the serial gadget — and when PID 1 dies, the vendor
  kernel panics and reboots (matches: Mi logo → Android).
- Note: local repo `origin/main` ref was stale (pointed at v0.7) — the
  "8 commits ahead" was just an un-fetched remote, not divergence.
- Next: v0.9.4 **debug installer** (see above).

## [v0.9.3] — eMMC persistent rootfs installer + OTG hard gate

- `installer-boot.img`: formats `/dev/mmcblk0p64` (userdata, 49 GiB) as ext4 and
  copies the live OpenWrt rootfs onto it, so the phone can later boot a
  persistent system without a PC.
- OTG hard gate: the build now **fails red** if `CONFIG_EXTCON` /
  `CONFIG_USB_DWC3_DUAL_ROLE` / `CONFIG_USB_XHCI_HCD` / `CONFIG_USB_STORAGE` /
  `CONFIG_BLK_DEV_SD` / `CONFIG_EXT4_FS` did not resolve to `=y`, so a silently
  non-OTG kernel can never ship as a green build.
