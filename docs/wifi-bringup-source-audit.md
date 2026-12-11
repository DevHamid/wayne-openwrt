# Wayne Wi-Fi bring-up: source audit and offline repairs

Scope: card `t_d26d04c0`, ROM base `6a1879e`, plus main's subsequent
`7362c41` kernel-default change. **The phone was offline. No device connection,
flash, reboot, RF control, firmware replacement, or calibration write occurred.**
The changes fix userspace control/bridge defects, not unobserved radio capability.

## Capability verdict

| Scenario | Evidence and disposition |
| --- | --- |
| AP on 2.4 GHz **or** 5 GHz | One dual-band PHY, one `radio0`. Existing project observations describe single-band operation; this change has no new hardware result. Keep the shipped secured 5 GHz profile; 2.4 GHz uses the same netifd/LAN/DHCP path with `band=2g`, legal channel and `htmode=HT20`. |
| Simultaneous 2.4 GHz AP + 5 GHz AP | **Not qualified/supported on the previously measured stack.** Saved GET_FEATURES concurrency capability is zero. This is not proof that all SDM660 hardware, every firmware, or STA+AP is incapable. Do not duplicate `radio0` into two UCI wifi-device sections for the same PHY. |
| STA alone | Driver and shipped wpad have the userspace paths. No upstream SSID/credentials or hardware association result is supplied. The repaired loader no longer treats STA-only use as a failed AP requiring repeated radio resets. |
| STA + AP on one channel (SCC) | Driver implements STA+SAP combinations. **Hardware verification required**, independently of DBS. A zero DBS capability does not disprove SCC. Use separate virtual netdevs and routed STA networking, not a 3-address STA bridged into LAN. |
| STA + AP on different channels/bands (MCC/DBS) | Static two-channel combinations are insufficient. Firmware policy, service-ready capabilities, mode list and successful interface/START_AP operations must agree. MCC time-sharing is not DBS. No forced dual-MAC switch or capability override is shipped. |
| Two APs + STA | A separate three-role qualification; neither AP+AP nor AP+STA alone proves this combination. Not enabled by default. |

The previous [DBS assessment](wayne-dbs-safety-assessment.md) and
[raw saved observation](data/wayne-dbs-readonly-20261203.json) remain historical
evidence. The latter reports `DRV_DBS_CAPABILITY_DISABLED`, not a raw WMI bitmap,
and has incomplete source-to-loaded-module provenance. This audit does not
convert that old result into a fresh test of the current built-in driver.

## Source trace

### 1. Kernel selection: legacy ICNSS, not ICNSS2

Inspected kernel source: `DevHamid/LKGeek_sdm660`, `adios-wayne` at
`f6721685969a5ee5210ff8630821d9441a6e5be0`. Separately retrieved the current ROM
workflow's new default `feat/le9uo-switch-zstd` at
`fe24ac90973a66ee5c8034835e47c7f11491108f`: its Wayne defconfig also sets
`CONFIG_QCA_CLD_WLAN=y`, `CONFIG_ICNSS=y`, `CONFIG_ICNSS_QMI=y`.
These are source defconfigs, not a freshly resolved build config or phone dump.

`drivers/soc/qcom/Makefile` selects `msm_icnss.o` from `CONFIG_ICNSS` and
`icnss2/` separately from `CONFIG_ICNSS2`. Legacy
`drivers/soc/qcom/icnss.c:icnss_driver_event_server_arrive()` connects to WLFW,
registers indications, negotiates MSA memory/permissions, sends MSA_READY and
CAP, powers on, and awaits FW_READY. FW_READY and driver registration are
asynchronous; registration retains the probe callback until ready. A successful
module load, service 69 lookup, or historical log marker is not a current PHY.
Built-in qcacld must not be diagnosed as missing merely because no `wlan.ko`
exists; the loader already handles this from prior work.

ICNSS2's `qmi.c:icnss_get_bdf_file_name()` uses firmware-root names such as
`bdwlan.bin`, `bdwlan.bXX`, and `bdwlanHH.bLL` for larger board IDs. It has its
own in-kernel BDF transaction. This is **not** the selected legacy ICNSS path.
Do not transplant ICNSS2 filename rules or run its BDF exchange alongside the
legacy helper as a speculative fix. No ICNSS2 migration is made.

### 2. Firmware and userspace half of bring-up

`assemble-2410.py` stages `modem-firmware` into the image and invokes
`scripts/stage-wifi-fw.sh`, which validates nonempty authentic inputs and rejects
conflicting destinations before copying. It supplies lowercase and `bdwlan30.*`
aliases in `/lib/firmware/wlan/qca_cld`, without fabricating a MAC/calibration file.
The ROM additionally has runtime `wayne-wlan-fw` (S95) copying device firmware
from the read-only firmware partition into tqftpserv's compatibility paths.
`pd-mapper` and `tqftpserv` (S96) provide WLAN domain service/firmware access;
`modem-boot-trigger` (S97) and `wayne-wlfw` (S98) precede the late loader (S99).
Init order is not readiness; MPSS-disabled WLAN operation remains unqualified.

`tools/wayne-wlfw.c` tracks WLFW service 69 with QRTR NEW_LOOKUP. Its separate
client registers indications, reads CAP/board ID, sends optional REGDB, BDF,
CAL_REPORT and MAC, and serves calibration indications across PD restarts.
`pick_bdf()` uses a board-specific file if present, then the authentic base BDF;
board ID `0xff` selects the base. The final-segment MALFORMED_MSG compatibility
exception is restricted to the known CAP identity; other QMI errors remain
errors. `already FW_READY` preserves the active firmware. No protocol or BDF
changes were justified here; existing host QMI-peer regressions are retained.

The init service derives its helper MAC from existing host interfaces rather
than a fabricated file; that is not proof of a factory WLAN MAC or uniqueness
across USB and WLAN. Capture the actual per-interface addresses on hardware.
Calibration state is under `/var/lib/wlfw`; persistence across upgrades/reboots
and reuse after WLAN PD restart need a hardware check, not an invented NV fix.

The assembler requires the static ARM64 helper, and the 24.10 assembly entrypoints
build/check it. `stage-wifi-fw.sh` plus helper presence are image checks, not
FW_READY. The old main `build.yml` legacy RAM/21.02 staging paths are not equivalent
to the 24.10 split-ROM and still contain warn-and-continue firmware paths; do not
use a legacy artifact as proof of this split-ROM's completeness.

### 3. Driver mode, policy and concurrency

In the inspected qcacld-3.0 source:

- `core/hdd/src/wlan_hdd_cfg80211.c` defines AP+AP and STA+AP combinations,
  nl80211 callbacks and a two-channel advertisement. This is host implementation,
  not successful target concurrency.
- `components/cmn_services/policy_mgr/inc/wlan_policy_mgr_cfg.h` defines
  `gDualMacFeatureDisable` default **6**: DBS connections enabled, simultaneous
  upper-layer scanning restricted. It is not boolean and 6 does not disable DBS.
- `wlan_policy_mgr_get_set_utils.c` checks the firmware DBS WMI service and
  DBS hardware-mode entries as well as policy. `GET_FEATURES` translates the
  resulting usable hardware modes to concurrency capability; it does not expose
  the independent raw service-ready bits.
- `core/hdd/inc/wlan_hdd_misc.h` declares the external INI/MAC firmware paths;
  file-path declarations alone do not prove an external INI overrides this
  build's embedded INI. No arbitrary `WCNSS_qcom_cfg.ini` is added.
- `con_mode=0` is normal mission operation, not AP-only mode. FTM/monitor settings
  and the write-only `set_fw_mode_cfg` control are not safe DBS discovery probes.

No driver capability bit, country, TX power, NV, firmware, or thermal policy was
modified. Review the exact resolved config and driver/firmware provenance before
retesting a different kernel revision.

### 4. Native AP/STA owner and shipped configuration

`install_wifi()` supplies `iw`, `iwinfo`, `wpad-basic-mbedtls`, `wifi-scripts`, and
`wireless-regdb`, rejecting foreign kmod dependencies. Native netifd's mac80211
userspace handler uses nl80211 with qcacld; it does not require replacing the
vendor driver with a kernel mac80211 driver. Native ieee80211 hotplug detection
exists; newly detected open defaults are patched disabled by the assembler.

`install_wayne_wireless()` subsequently installs the secured, enabled `radio0`
profile and the Wayne `wpad` init override. That override keeps procd/global
control sockets for **both** hostapd and wpa_supplicant, but deliberately omits
this service's incompatible 4.19 ujail bundle and runs them as root. It is not a
second AP controller and not a claim that stock wpad jails work.

Shipped AP: one PHY path `platform/soc/18800000.qcom,icnss`, 5 GHz ch36/VHT80,
country CN, SSID `ImmortalWrt`, WPA2 key `test1234`, `ifname=wlan0`, network `lan`.
The known key and country are existing product defaults, not recommendations
for an unattended deployment. Set a private key and the actual legal deployment
country before use. No supported band/channel should be inferred from another
client's successful scan.

### 5. Bridge, DHCP, DNS and routing

`lan` uses `br-lan`, `192.168.3.1/24`, DHCP `.100` through `.249`; USB management
stays on `usb0`, `192.168.1.1/24`. The prior `dnsmasq.confdir` fix remains intact.
The fallback pool is consumed from `/tmp/etc/dnsmasq.d` and does not restrict the
instance to Wi-Fi (which would drop USB DHCP). Firewall3/legacy iptables handles
LAN/USB forwarding to the cellular `wwan`; that name is already ModemManager's
network and must not be reused as a Wi-Fi STA network.

## Repairs shipped in this change

1. **Preserve loader errors.** `configure_wireless || return 1` prevents a failed
   `wifi config`, MAC pin, or native `wifi up` being overwritten by later AP
   recovery. A native setup failure is no longer reported as success.
2. **Honor intent before AP recovery/MAC pinning.** An absent, disabled, or
   STA-only stock section is not required to become AP. If an enabled STA shares
   the radio and AP interface mode has not arrived, report failure instead of
   repeatedly cycling the radio and disrupting the STA. The initial native
   late-PHY `wifi up` still re-arms netifd; this is not a zero-disruption reload
   guarantee or a STA association-health checker.
3. **Do not bridge a STA based on its netdev name.** Remove fixed `wlan0` and
   `phy0-ap0` bridge ports. Netifd uses `wifi-iface.network=lan` for wireless
   membership. The vendor-kernel fallback now requires an enabled UCI AP on
   `lan` with the matching explicit `ifname`, including custom names. STA,
   disabled, guest/non-LAN and removal events cannot attach an uplink to LAN
   or install its fallback DHCP scope. Generated names without explicit
   `ifname` remain netifd-owned, not guessed by this fallback.
4. **Preserve station configuration in defaults.** The stock AP name migration
   checks `mode=ap` before rewriting the interface name.
5. **Correct evidence wording.** `iw ... type AP` is interface-mode evidence,
   not proof of hostapd ENABLED, beacons, DHCP or internet.

Rootfs gates and native UCI fixtures follow dynamic wireless bridge membership.
These are source/default fixes: an existing preserved `/etc/config/network`
containing static wireless ports is not automatically migrated. Inspect and
remove only those obsolete port list entries during a separately authorized
upgrade; do not replace a user's entire network config. The fallback still
assumes the shipped LAN subnet/pool. Custom LAN addresses, multiple dnsmasq
instances and custom DHCP pools require a separate UCI-driven fallback change.

## STA setup contract (not automatically enabled)

Create a separate native logical interface, e.g. `wifiwan`, with `proto=dhcp`,
no fixed Linux `device`, and a route metric chosen relative to cellular `wwan`.
Add `wifiwan` to the existing WAN firewall zone; do not add it to LAN. Configure
an encrypted `wifi-iface` with `mode=sta`, `network=wifiwan`, the real upstream
SSID/key and a distinct interface name if keeping an AP. Do not expose upstream
credentials in logs or commit them. The existing wpad supplies the supplicant;
no parallel `wpa_supplicant` process should be started manually.

For SCC, use the upstream's known legal, preferably non-DFS channel and align
the AP to it on the **same** wifi-device. Distinct virtual netdev names/BSSIDs
are mandatory; qcacld creation of a second named vif and netifd's address
allocation remain runtime gates. Do not pin both roles to `wlan0` or reuse the
stock AP's MAC for the STA. An unsupported second vif or channel operation must
fail without disabling USB management. A normal three-address STA is routed/NATed,
not a transparent bridge. DHCP acquired on `wifiwan` alone is not LAN internet:
verify forwarding, NAT, DNS and route priority too.

A dual-AP trial must likewise use separate wifi-iface sections/netdevs on the
actual PHY, not fake radios. OpenWrt's one wifi-device channel/band model is an
additional integration constraint for two simultaneous cross-band SAPs; the
source tables alone do not provide a tested netifd recipe. Preserve the working
single-band default until firmware support **and** native configuration are
qualified. No unsupported experimental profile is auto-enabled by this patch.

## Offline verification and remaining gates

Commands (run from the repository):

```sh
python3 scripts/test-wifi.py -v
WAYNE_TEST_UCI=/path/to/native/uci python3 scripts/test-wireless-uci.py -v
WAYNE_TEST_DNSMASQ=/path/to/native/dnsmasq python3 scripts/test-wifi-dhcp.py -v
python3 scripts/test-wlfw-protocol.py -v
python3 scripts/test-wlfw-package.py -v
python3 scripts/test-router.py -v
python3 scripts/test-2410.py -v
python3 scripts/test-2512.py -v
git diff --check
```

The final host verification ran **113 tests: 109 passed, 4 skipped; no failed
commands**. The skips were the real ARM64 helper artifact check (no supplied
binary), two proot filesystem-isolation tests (proot unavailable), and ARM64
BusyBox/emulator handoff. Native UCI was compiled from OpenWrt revision
`74f6277aabffc943d026f406df57c22595134c42`; dnsmasq parser was upstream v2.90
`b6769234bca9b0eabfe4768832b88d2cdb187092`. The optional full libubox/UCI CMake
build lacked json-c development files; compiling the actual UCI CLI/core directly
avoided that unrelated dependency. These host executables are not shipped ARM64
package provenance. Shell syntax and `git diff --check` passed. Full command
outputs are retained outside the repository at
`/opt/data/profiles/shifu/cache/scratch/wayne-wifi-audit-verification.json`.

The new negative controls reproduce swallowed errors, unwanted AP cycles and
STA-to-LAN attachment on the old implementation. Host shell/UCI tests and a
real dnsmasq `--test` parser are not target netifd/nl80211 execution. No new ROM
was assembled and no kernel was compiled here. ARM64 artifact/emulation tests
that lack a supplied artifact or emulator remain explicit skips, not passes.

When electricity/device access returns, use a separately authorized window:

1. Record image/kernel/firmware hashes and boot ID. Capture ICNSS/WLFW stages,
   selected board ID/BDF, current PHY and helper status, not just old FW_READY
   strings. Test fresh flash/cold boot and a late PHY; verify no duplicate QDF
   symbol/module regression. Do not infer MPSS-off support from the loader wait.
2. For each band independently: legal country/channel/width, hostapd ENABLED,
   fresh capable-client scan, WPA2 authorization, AP bridge membership, DHCP
   lease/gateway/DNS, LAN reachability and internet routing. Verify USB DHCP and
   management throughout. The removed static bridge ports make this AP regression
   check mandatory on the 4.19 vendor netifd path.
3. STA-only: association and upstream DHCP/DNS/routes; ensure wlan0 is not
   enslaved to br-lan and no AP-recovery cycle is logged. Test disabled-radio
   and disabled-iface policies and custom AP names after config preservation.
4. SCC STA+AP: separate vifs/BSSIDs, same channel, hostapd/supplicant states,
   upstream DHCP plus downstream client DHCP/internet, reconnect and upstream
   channel change. Verify a failed AP does not trigger repeated radio cycles.
5. Before any cross-band trial: fresh GET_FEATURES, exact interface combinations,
   raw WMI service-ready/hardware modes and effective dual-MAC policy if exposed.
   Capture the exact failing nl80211 operation/errno. Stop on unsupported modes;
   do not spoof services, write firmware-mode controls, change BDFs or NV.
6. If legitimately supported, separately qualify dual-AP and AP+AP+STA: concurrent
   external observations and client traffic on every role, LTE coexistence,
   reconnect/PD restart, thermal/power stability and repeated boot persistence.

## Pinned kernel references

All implementation paths above refer to this inspected source revision unless
explicitly labeled as the separately retrieved default defconfig:

- [Kernel Makefile](https://github.com/DevHamid/LKGeek_sdm660/blob/f6721685969a5ee5210ff8630821d9441a6e5be0/drivers/soc/qcom/Makefile)
- [Legacy ICNSS](https://github.com/DevHamid/LKGeek_sdm660/blob/f6721685969a5ee5210ff8630821d9441a6e5be0/drivers/soc/qcom/icnss.c)
- [ICNSS2 QMI (different path)](https://github.com/DevHamid/LKGeek_sdm660/blob/f6721685969a5ee5210ff8630821d9441a6e5be0/drivers/soc/qcom/icnss2/qmi.c)
- [cfg80211 combinations/capabilities](https://github.com/DevHamid/LKGeek_sdm660/blob/f6721685969a5ee5210ff8630821d9441a6e5be0/drivers/staging/qcacld-3.0/core/hdd/src/wlan_hdd_cfg80211.c)
- [Dual-MAC INI values](https://github.com/DevHamid/LKGeek_sdm660/blob/f6721685969a5ee5210ff8630821d9441a6e5be0/drivers/staging/qcacld-3.0/components/cmn_services/policy_mgr/inc/wlan_policy_mgr_cfg.h)
- [DBS policy gates](https://github.com/DevHamid/LKGeek_sdm660/blob/f6721685969a5ee5210ff8630821d9441a6e5be0/drivers/staging/qcacld-3.0/components/cmn_services/policy_mgr/src/wlan_policy_mgr_get_set_utils.c)
- [Current default defconfig](https://github.com/DevHamid/LKGeek_sdm660/blob/fe24ac90973a66ee5c8034835e47c7f11491108f/arch/arm64/configs/vendor/wayne-oss-perf_defconfig)
