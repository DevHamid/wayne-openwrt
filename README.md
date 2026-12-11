# OpenWrt on Xiaomi Mi 6X (wayne) — Technical Reference

> **Plain-English status:** [PROGRESS.md](PROGRESS.md) · [beta run log](BETA-PROGRESS.md) · **All project documentation:** [docs/README.md](docs/README.md) · **Reusable device bring-up:** [Porting guide](docs/guides/porting-new-device.md)

This is the maintained engineering reference for bringing up ImmortalWrt on the Xiaomi Mi 6X (codename **wayne**, Qualcomm SDM660). It is organized by system area, not as a dated investigation log. Older forensic records remain in [`docs/`](docs/README.md).

## Beta run changelog (11 December 2026)

This beta run is being kept as a safe, branch-first checkpoint because the phone is currently offline while electricity is down. The source and documentation work can be backed up, but no new build, flash, reboot, modem, Wi-Fi, charging, or upgrade result can be claimed from the device until power returns.

- **Kernel selection:** commit [`7362c41`](https://github.com/DevHamid/wayne-openwrt/commit/7362c41aefedbddca3e63ba285b6ce0043b039e6) changes the build default from `adios-wayne`/the previous WLAN ref to `feat/le9uo-switch-zstd`. This is a build-input change, not kernel or warm-reboot qualification.
- **QMI-proxy lifecycle:** [`17675f1`](https://github.com/DevHamid/wayne-openwrt/commit/17675f184c38cabfcac722e5a07396c550582110), on `fix/modem-boot-qmi-persistence`, owns a persistent proxy under procd before ModemManager probes. The three lifecycle tests pass; `test-2410.py` reports 37 passed and one ARM64-specific skip. Earlier intermediate harness failures were corrected by the worker. This is offline source evidence, not a proven fix for every reboot.
- **Charge limit:** [`b53ea74`](https://github.com/DevHamid/wayne-openwrt/commit/b53ea748318a8334fdcd3601692538e304a7ef77) on `fix/charge-limit-enable` rejects stale status polls after Apply and verifies persisted UCI settings with a fresh cursor before changing the live vote. The production-JS fixture passes; the worker records 95 native in-memory charge assertions in [its evidence](https://github.com/DevHamid/wayne-openwrt/blob/fix/charge-limit-enable/docs/evidence/charge-limit-tc5ecaba2.md). Native ucode is not on the default host PATH, so this checkpoint's default power/storage invocation passes two tests and skips that native fixture. Physical 80/75% charging behavior is still unobserved.
- **Wi-Fi:** [`eb8d426`](https://github.com/DevHamid/wayne-openwrt/commit/eb8d426c5e16426444a01283160365be146fe29b) is committed and pushed on `fix/wayne-wifi-bringup-audit`. It narrows AP/bridge recovery to enabled LAN access points, preserving disabled/STA profiles and custom interface names. Offline checks pass 22 Wi-Fi tests and seven DHCP tests, with one real-dnsmasq parser skip. The [worker's source audit](https://github.com/DevHamid/wayne-openwrt/blob/fix/wayne-wifi-bringup-audit/docs/wifi-bringup-source-audit.md) retains the selected legacy ICNSS path, rejects speculative ICNSS2 alias changes, and keeps clean-install/client/concurrency gates open.
- **Dashboard:** responsive layout and earlier ROM CI evidence remain in the sections below. The additional thermal/GPU redesign is backed up on `feat/wayne-dashboard-thermal-panels` at [`2f6950f`](https://github.com/DevHamid/wayne-openwrt/commit/2f6950f85a93bfde9dd50bb772543ecb6c741a3a), not merged into this docs checkpoint or device-qualified.
- **Sysupgrade comparison:** [`7e70436`](https://github.com/DevHamid/wayne-openwrt/commit/7e70436870c36419c5e50d48963339bc3b66bae4) publishes the [Wayne-vs-stock armsr guide](https://github.com/DevHamid/wayne-openwrt/blob/docs/sysupgrade-stock-comparison-t-f850affb/docs/sysupgrade-stock-comparison.md) on its worker branch. The native command is shared; the `WAYNEUP1` format and updater differ. `sysupgrade --test` checks the header, not payload hashes or reboot/install safety; updates are not A/B or power-loss atomic.
- **lk2nd USB boot:** [`c3c574a`](https://github.com/DevHamid/wayne-openwrt/commit/c3c574a153c0f05424715961d281e625a138f129) backs up [offline feasibility research](https://github.com/DevHamid/wayne-openwrt/blob/docs/wayne-usb-boot-emmc-readonly-t_04f503d1/docs/wayne-usb-boot-feasibility.md). It distinguishes host-sent `fastboot boot` from booting a USB thumb drive; no ready-made SDM660/Wayne lk2nd USB-storage boot or working hardware path is claimed.
- **Dual releases:** GitHub readback confirms earlier 24.10.4 and 25.12.1 prereleases contain both recovery ZIP and custom update bundle. Those are baselines, not new beta-run artifacts; 24.10.4 remains the production baseline and 25.12.1 remains hardware-unqualified.

### Upgrade guidance: use the newest hooks contract

Historical entries below predate the Wayne platform override. A Wayne image
containing that override can accept the custom bundle through the native
command; a stock armsr image or an older Wayne installation without it cannot.
The offline check is not installation or power-loss-safety evidence. Follow the
[new comparison](https://github.com/DevHamid/wayne-openwrt/blob/docs/sysupgrade-stock-comparison-t-f850affb/docs/sysupgrade-stock-comparison.md)
and README rather than treating an older blanket warning as current guidance.

### Beta checkpoint discipline

At each progress checkpoint, update this technical changelog/roadmap and
[BETA-PROGRESS.md](BETA-PROGRESS.md) together. Preserve the established broader
`PROGRESS.md` history. Fetch the current default branch before a docs update;
never replace newer entries with an old worker copy. Put exact evidence here,
plain-language outcomes there, and distinguish source, offline tests, CI,
publication, installation and live hardware behavior.

Set **repository-local** commit identity to `shifu <shifu@hermes.local>` before
committing; do not use a real GitHub profile or rewrite old published authors.
Stage explicit project files only, excluding secrets, raw private modem logs,
images and scratch. Commit coherent milestones and push promptly to the named
worker branch without force. WIP backups must say which checks remain open;
pushing is not merge approval. Never force-push `main`.

Run `python3 scripts/beta-safety.py --push` for a repeatable beta-branch sweep.
It pushes existing committed tips without staging, committing, merging or
force; reads back exact remote SHAs; and fails if any registered beta worker
still has uncommitted files. Rerun after a new worker commit, not as an idle
polling loop. Add any newly named beta worker branch to its explicit inventory.
This is a manual checkpoint, not an installed background watcher or automatic
future-commit capture. Unfinished concurrent edits are not backed up by pushing
only their previous commit. At the 11 December checkpoint, all eight inventoried
worker tips were read back at matching GitHub SHAs and their registered worktrees
were clean. Later edits invalidate that snapshot until the sweep runs again.
No device contact is permitted during this outage.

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

## Home/status pocket-modem dashboard

**Status → Overview** now starts with live Battery, LTE signal and Wi-Fi tiles,
followed by Android-style quick actions. This is the existing LuCI home page, not
another modem page; all original status sections and Wayne Modem/Radio views remain.
The ROM selects the installed **luci-theme-shadcn**, and the component inherits its
light/dark tokens, typography and corner radii.

The layout is mobile-first: tiles/resources stack below 768px, use two columns
from 768px and restore the original weighted three-column desktop layout at
1200px. Below 480px, signal readings become compact label/value rows; CPU cores
use two columns below 768px, and one at 320px or narrower. Card padding scales
from 12px to 24px with `clamp()`, alongside smaller mobile values, charts and
battery graphics. Existing theme tokens and control behavior are unchanged.
The battery is a fluid CSS graphic (not an SVG); chart SVGs retain their existing
`viewBox` and fill the available width without fixed pixel widths.

Offline Chromium geometry checks cover 360/390/430px in both themes and loading,
populated, long-text and error states, plus tablet/desktop and breakpoint edges.
Generate the no-device fixture with
`python3 scripts/dashboard-layout-fixture.py > "$TMPDIR/dashboard.html"`, open it
in a browser, resize the viewport, then call `auditDashboardLayout()` in the
console. `setFixtureState('long')` exercises long operator/SSID strings;
`setFixtureState('loading')` and `setFixtureState('error')` exercise missing data.
The fixture uses production markup and synthetic telemetry, with RPC forbidden.
See [responsive verification](docs/evidence/wayne-dashboard-responsive.md).

- Battery percentage, charging status and temperature come from the phone's actual
  `/sys/class/power_supply/*` entry whose `type` is `Battery` (on Wayne:
  `/sys/class/power_supply/battery`). Missing/invalid readings are unavailable,
  never fabricated zeroes. Temperature is converted from tenths of a degree.
- LTE shows operator, state, RSRP/RSRQ/RSSI/SNR and measured active band. It reuses
  the existing Wayne radio cache for serving-cell/band data and makes one passive
  QMI NAS signal query; it never presents the allowed-band mask as an active band.
- Wi-Fi shows each configured AP's SSID, runtime channel and hostapd client count.
  A stopped AP's configured channel is explicitly distinguished from a live channel.
- Confirmed actions: airplane mode (cellular, Wi-Fi, Bluetooth), mobile data,
  Wi-Fi, Bluetooth radio power, separate **Front flashlight** and **Back flashlight**, restart and
  graceful power off. Airplane mode saves prior radio/data states in RAM for
  explicit restoration. The torch is a plain LED, not a radio, so it stays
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
The front LED is also exposed: `led:torch_2` sets its current (90 mA), while
`led:switch_1` enables it. Front-only, back-only and simultaneous operation were
verified through live ubus requests and independent sysfs reads, ending with both
off and without rebooting. This is control/readback evidence, not an optical
measurement. See the [complete LED inventory and front/back evidence](docs/evidence/wayne-front-back-flashlight.md).
Restart/power-off confirmation dialogs were cancelled; their fixed command
scheduling is tested with isolated native ucode fixtures, not a claimed physical
power-cycle test. See [dashboard evidence and source references](docs/evidence/wayne-dashboard.md).

## Charge limit and internal Android storage

The PM660 SMB2 charger supports **charge-current inhibition**, not qualified
battery-isolating USB bypass. `wayne.charge` and the Status overview charge form
provide an opt-in 50–100% ceiling with hysteresis (default disabled, recommended
80%, resume at 75%). The controller uses a separate Qualcomm restricted-FCC vote;
it never suspends USB input or disables thermal/JEITA protection. Enable at 100%
and release were verified through real ubus + independent sysfs readback.

Existing userdata `media/0` is now available **read-only at `/mnt/sdcard`**,
without journal replay. LuCI's native mount inventory sees it. Contrary to old
layout assumptions, this device currently stores `/etc/config` on read-write
SYSTEM; userdata is not its active overlay. No userdata format, repair, raw write,
RW mount or SMB exposure was performed. Writable storage requires a verified
backup and a separate policy decision.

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
  └─ existing media/0 exposed read-only at /mnt/sdcard (not active extroot)
```

The bootstrap locates partitions by their `PARTNAME` metadata rather than assuming a partition number. The full initramfs image is useful for tests but does not validate the product's SYSTEM-partition handoff. Live mount/fstab inspection confirms SYSTEM is currently the read-write root and config store; userdata is not mounted as `/overlay`. A future userdata extroot design must account for existing Android media and must not repurpose it without a backup. Comprehensive persistence and final recovery behavior remain acceptance items.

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

Wayne supplies native `/sbin/sysupgrade` and LuCI manual firmware-upload integration in source, verified by offline fixtures; the installed-device path is not qualified by this beta run. `/lib/upgrade/platform.sh` is a Wayne-specific override that accepts ONLY the project's custom `WAYNEUP1` `wayne-sysupgrade.bin`, then delegates to `/usr/lib/wayne/wayne-sysupgrade` and `wayne-ota`; stock armsr and attended-upgrade images are rejected by magic. The bundle is distinct from the full recovery ZIP.

So the on-device update flow is: copy `wayne-sysupgrade.bin` to the phone, then `sysupgrade --test /path/wayne-sysupgrade.bin` to validate, and `sysupgrade -c /path/wayne-sysupgrade.bin` to install config-preserving (boot + system only, warm reboot, no recovery flash). `/usr/lib/wayne/wayne-sysupgrade <file>` remains the direct equivalent. LuCI → System → Custom Commands / firmware upload reaches the same hooks.

The updater is not an A/B or atomic update path. Its checksum checks establish integrity, not authenticity; power-loss safety and rollback/interruption behavior have not been fully qualified. Never use `-F` on a foreign image, and note config carry-over is the bootstrap's `/etc/config` backup (so `-n` cannot suppress it). For the install format and audit limits, see [upgrade and release audit](docs/upgrade-release-audit.md).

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

Restoring it is opt-in and guarded (`wayne-radio.main.reapply_boot`, default `0`):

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

A **fresh flash currently fails earlier**: its WLAN PHY never registers because the image's kernel lacks the in-kernel QRTR service registry. In that state, no AP interface, LAN bridge, or Wi-Fi DHCP service can appear. The fix is to build from `debug/wayne-wlan-sfr-v2` with registry commit `3086e402`, inspect the reused kernel artifact for `qrtr_registry=present`, then re-flash and retest.

The supported configuration is one band at a time. Concurrent 2.4 GHz and 5 GHz operation is intentionally skipped because the qualified runtime reports no usable dual-band concurrency. See the [dual-band safety assessment](docs/wayne-dbs-safety-assessment.md) for its evidence and limits.

## 6. LuCI / WebUI

| Page | Purpose | Current status |
|---|---|---|
| **Network → Wireless** | Native OpenWrt wireless configuration: SSID, security, band/channel, enablement. | The tested AP uses WPA2 and is editable here. A clean-flash PHY failure still blocks the page from managing a working radio until the kernel fix is installed. |
| **Network → Wayne Modem** | Live modem status and control: state, registration, LTE RSRP/RSRQ/RSSI/SNR, and the connected data bearer (interface, IPv4/IPv6 address, gateway, DNS, MTU, RX/TX bytes, session duration). Connect/Disconnect/Enable/Disable and APN are here. | Reads the **connected data bearer** (the bearer carrying `rmnet_data0`), not the empty default-attach EPS bearer, so the data fields show live values. Verified on device: `rmnet_data0`, `10.104.107.151/28`, gateway, DNS, MTU 1500, growing RX/TX. IPv6 shows `--` when the carrier assigns none. |
| **Network → Wayne Radio** | Radio readout (operator, serving + neighboring cells, active RF band/frequency, SIM slots) plus band-mask and network-mode controls. | Band-mask and network-mode controls are armed-gated, validated against the modem's supported list, and read back after apply; they refuse to run while a bearer is connected. A verified setting is saved to UCI and, when the owner enables **boot re-apply**, restored after the modem registers (best effort: unadvertised values are skipped, serving-band coverage is checked, registration must hold or the previous policy is restored once). SIM switching is disabled pending provisioning/DDS qualification (not proven hardware impossibility); the captured UIM Get Slot Status read returns NotSupported. Exact EARFCN/PCI lock is also disabled because stock MM/qmicli has no qualified channel setter — neither unsupported control is persisted, since there is nothing safe to restore. |

Implementation and earlier offline-audit detail: [LuCI wireless integration](docs/luci-wireless.md), [native WLAN audit](docs/wifi-native-audit.md). Their dated device snapshots are not substitutes for the current clean-flash status above.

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

**Deliberate 25 omissions:** no `community-packages-2410` injection. The five
optional community apps (guest-wifi, store, advanced, tailscale-community,
mini-diskmanager), Aurora/shadcn themes and the SMS LuCI app have no matching
25 build wired here and are omitted. LuCI keeps its stock Bootstrap theme;
Wayne Modem, Radio and dashboard overlays remain. `sms-tool`, official
AdGuard Home and Dockerman are requested from 25 feeds. This is not an ABI
compatibility claim for any 24 IPK. `vendorUP.zip` remains a separate optional
release asset, never bundled into either ROM.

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
is explicitly waiting); the current recovery installer formats SYSTEM and
writes boot, not userdata. Preserve independent backups in all cases.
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

### AP is present but a client has no address

Check in order: client association and WPA2 handshake; AP interface membership in `br-lan`; `br-lan` address; DHCP scope/lease; then NAT/forwarding to `rmnet_data0`. The bridge hotplug helper accounts for the AP interface name observed at startup. If the PHY is absent, this is an earlier failure and bridge changes cannot fix it.

### LTE registers but a public destination fails

Separate SIM activation, LTE registration, data bearer, address, route/DNS, and carrier reachability. A successful HTTPS request to a permitted endpoint establishes the data path for that endpoint; it does not disprove a carrier walled-garden for other destinations. Do not change router software based only on a carrier-denied public test.

### Modem restarts or watchdog reports DIAG starvation

Confirm the image contains the current `wayne-diagd` buffer fix and kernel SSR notifier fix. Capture the modem/host logs and pstore evidence around the event. The fixes were made in source for the in-flight build; until tested on that image, treat repeat behavior as unresolved rather than claiming the device is stable.

### Update bundle is rejected or recovery is needed

Use the recovery ZIP for a full baseline install. The custom bundle requires Wayne's updater; native `/sbin/sysupgrade` and LuCI manual upload can delegate to it only when the image includes the Wayne-specific platform override. Stock armsr and older Wayne hooks cannot install it. This integration is offline-tested, not an on-device upgrade or rollback qualification. See the [upgrade audit](docs/upgrade-release-audit.md).

## 8. Evidence and topic records

- [Current consumer status](PROGRESS.md)
- [Documentation map](docs/README.md)
- [LTE r24 startup/recovery evidence](docs/lte-r24-startup-recovery.md)
- [Crash and SSR analysis](docs/crash-analysis-20261126.md)
- [LuCI Wireless design/evidence](docs/luci-wireless.md)
- [Wi-Fi native integration audit](docs/wifi-native-audit.md)
- [Dual-band safety assessment](docs/wayne-dbs-safety-assessment.md)
- [Upgrade/release audit](docs/upgrade-release-audit.md)
- [Deployment diagram source](docs/data/deployment.json) · [rendered diagram](docs/diagrams/deploy.svg)
- [Generated roadmap](docs/diagrams/roadmap.svg) · [activity](docs/diagrams/activity.svg) · [release timeline](docs/diagrams/timeline.svg)

Dated investigations preserve what was observed at the time. Use this reference and `PROGRESS.md` for current status; retain the limits and scope stated by each evidence note.

## 9. Credits and upstreams

- Kernel/device support: [DevHamid/LKGeek_sdm660](https://github.com/DevHamid/LKGeek_sdm660)
- Userspace base: [ImmortalWrt 24.10.4](https://downloads.immortalwrt.org/releases/24.10.4/)
- Project: [DevHamid/wayne-openwrt](https://github.com/DevHamid/wayne-openwrt)
- Release assets: [GitHub Releases](https://github.com/DevHamid/wayne-openwrt/releases)


