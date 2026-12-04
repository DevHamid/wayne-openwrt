# OpenWrt on Xiaomi Mi 6X (wayne)

**Booting a full [ImmortalWrt](https://downloads.immortalwrt.org/) (OpenWrt fork) on the Xiaomi Mi 6X (wayne, SDM660) — on the stock/vendor Linux 4.19 kernel tree.**

> 📱 **Plain-language progress page:** [PROGRESS.md](PROGRESS.md) — where the phone-as-pocket-modem goal stands, no kernel traces required.

**Vision / definition of done:** phone = pocket modem + services box, finished entirely on vendor kernel 4.19 + ImmortalWrt **24.10** (OpenWrt fork). **The finish line = a flashable OpenWrt ROM installable from TWRP/OrangeFox (recovery zip) — no PC, no fastboot.** Mainline kernel + OpenWrt 25/newest are a *future* track after v1.0 (mainline still buggy: partial modem, broken power management — moving now would break more than it fixes).

## Latest update (2026-12-04) — both radios verified together on a real cold boot; Wi-Fi bridge cold-boot fix baked in; fresh-flash WLAN registry gap found

**Cold-boot result (real hardware, on the upgraded device, no manual steps):** after a full reboot the phone comes back with **LTE connected** (`rmnet_data0` `10.129.60.218/30`, modem state `connected`) **and** the **Wi-Fi AP up** (`wayne-icnss-debug` on `wlan0`), the **LAN bridge `br-lan` at `192.168.3.1/24` with `wlan0` attached**, **DHCP serving `192.168.3.100–249`**, and the **legacy-NAT + FORWARD rules** covering `192.168.3.0/24 → rmnet_data0` (`ip_forward=1`).

**Fresh-flash result (same ROM, clean install): the Wi-Fi radio does NOT come up.** The modem does (LTE connected, `rmnet_data0` has a real IP, NAT rules present), but the wireless PHY never registers — `wifi-diag.sh` reports the kernel build **lacks the in-kernel QRTR service registry** (`qrtr_registry=absent`), so the WLAN firmware handshake stalls at the QMI-connected stage (no `IND_REGISTER`/`CAP`/`FW_READY`), and no AP/`wlan0`/`br-lan` ever appears → clients get "failed configuring IP". **Fix:** build the ROM from the registry-bearing kernel branch `debug/wayne-wlan-sfr-v2` (contains commit `3086e402`, `qrtr_svc_record` verified present) — the next built ROM will carry it, and a fresh-flash re-test is the final acceptance gate.

**Root cause of the "can't configure IP" cold-boot bug:** the bridge device `br_lan` was configured with only port `phy0-ap0`, but on a cold boot the AP interface that actually exists is `wlan0` (the `wlan-load.sh` debug-AP path). So the port never appeared in the bridge, the bridge stayed without the LAN address/DHCP scope, and clients got no IP. **Fix (commit `36d6fc0`):** (1) the `br_lan` device now lists **both** `phy0-ap0` and `wlan0` as candidate ports; (2) a new hotplug script `overlay-openwrt/etc/hotplug.d/net/20-br-lan-attach` attaches whichever AP interface appears to `br-lan`, seeds `192.168.3.1/24`, and provisions the dnsmasq `lan` DHCP scope (idempotent). Both ship via `assemble-2410.py`, so a fresh flash carries them. `scripts/test-2410.py` (25 tests) passes.

## Latest LTE recovery — managed r24 required; cold boot now verified

**Live result:** the phone is connected to TELKOMSEL LTE using native managed
ModemManager **1.22.0-r24**. `rmnet_data0` has `10.111.17.113/30`, default route
via `10.111.17.114`, and carrier DNS `192.168.144.30` supplied through native
netifd `wwan`. A real certificate-verified `https://www.byu.id/` request bound
to `rmnet_data0` returned **HTTP 200, 5,585 bytes** (curl exit 0). This is an
observed service-level result, **not** a cold-boot or unrestricted-internet claim.

**Root causes and required fixes:** DPM ordering alone did not repair the
missing vendor endpoint-sysfs contract. r24 contains the native IPA-v2
**embedded interface 1 / QMAP mux 1** backend, including WDS binding and DL
provisioning; r23 is not an equivalent substitute. A package reinstall also
restored the stock qcom-soc rule, losing `rmnet_ipa*` tagging. The no-udev net
event must be replayed early on every MM start, and the OpenWrt monitor must
accept UID `qcom-soc` when the QRTR modem has no physical sysfs control port.
Finally, MM reporting a connected bearer does not configure Linux address,
route or DNS: native netifd must apply the bearer settings.

**Durable changes:** the override feed now serves the exact r24 artifact from
CI run `47114692461` (feed commit `c20b546`), with regenerated SHA-256 indexes.
The ROM assembler requires r24, reapplies the IPA rule and startup patches,
and removes independent S70 MM / S99 UIM starts. The S98 gate performs
DPM-open (embedded/1, RX4/TX5), IPA link-up, synchronous UIM activation and DMS
radio-online **before** starting persistent procd-managed MM. Its wrapper
replays the real net event on each start; failure returns to procd's bounded
respawn policy. Repeated DPM reassertion is off by default. Existing native
`wwan` defaults use APN `internet`, IPv4, no authentication and auto-start.
No native sysupgrade, flash, modem-subsystem reset or device reboot was used.

**Working connection command:**
`mmcli -m any --simple-connect=apn=internet,allowed-auth=none,ip-type=ipv4`.
The initial EPS attach bearer cannot be explicitly connected; the separate
managed default bearer works. The live native `wwan` handover subsequently
reconnected it and applied its fresh IP/route/DNS. After restarting MM, that
handover needed the stale, formerly dynamic WAN recreated once; autonomous
restart recovery is not being claimed as verified.

**Remaining gates:** cold boot/fresh flash was not attempted without the owner
present. The exact required `http://byu.id/` port-80 probe did **not** return
200 (initial timeout; final connection failure), despite HTTPS 200; its cause
remains unproven. No Wi-Fi/LAN restart or configuration replacement was made;
wireless/DHCP/firewall hashes and legacy NAT/forward rules were unchanged.
In the acquired boot, `phy0-ap0` and `br-lan` were already absent, so Wi-Fi
client-to-LTE traffic is not re-certified by this recovery. See
[service receipt and startup contract](docs/lte-r24-startup-recovery.md).

## Latest update (2026-12-03, evening) — Wi-Fi client internet: LAN bridge + legacy NAT working + baked into the build; dual-band not supported; radio controls WebUI

**Current status:** Wi-Fi clients can now join the access point **and get an IP address** (the "failed configuring IP" bug is fixed), and the router runs a **working legacy-iptables NAT path** so a LAN client's traffic is translated out the LTE WAN and replies return (`conntrack`-proven). The phone's own LTE data path loads a real HTTPS page. The only remaining limit on open-internet reachability is the **carrier walled-garden** (public endpoints are reset even when the request originates on the phone itself) — not our software. A concurrent dual-band (2.4 GHz + 5 GHz at once) is **not supported**: a read-only Qualcomm `GET_FEATURES` capability query reports DBS concurrency capability `= 0` (unsupported/disabled) — single band at a time. All of the client-internet chain is now **baked into the ROM build**, and a new LuCI page exposes modem radio status/controls.

### Historical ordering-only attempt (2026-12-03; superseded by r24 recovery above)

**Confirmed boot order:** the installed ModemManager init script is enabled at `S70`, before the one-shot modem boot trigger (`S97`) and the DPM-open service (`S98`). The source change now omits the independent ModemManager boot link; `wayne-dpm-open` waits for QRTR control, opens DPM, waits and re-asserts the open, confirms QRTR again, and only then starts ModemManager. A bounded 90-second DPM re-assert guard runs during MM's first probe and exits early when MM reports paired `qrtr0` + `rmnet_ipa0` ports and an enabled/registered modem. The existing `S99` net-port replay remains after MM starts.

**Restart-level result: not fixed yet.** On the live device, the updated gate returned successful DPM-open replies, including all 45 bounded re-assertions, but MM continued to log WDA `InvalidArgument` (QMI 48) and reprobe; `mmcli -L` showed no modem and `rmnet_data0` had no IP/default route. The source-side ordering change is therefore not being reported as a verified fix. The Wi-Fi AP interface `phy0-ap0` remained `UP/LOWER_UP`; the bridge `br-lan` was present with `192.168.3.1/24` but reported `DOWN`. No Wi-Fi configuration was changed. No reboot or flash was performed; a cold-boot check remains recommended after the remaining MM/WDA failure is resolved.

### Wi-Fi client internet status

| Piece | State |
|---|---|
| LAN bridge + DHCP (`br-lan` 192.168.3.1/24, dnsmasq :67) | ✅ working — clients get an IP (was the "failed configuring IP" bug) |
| NAT (MASQUERADE 192.168.3.0/24 → rmnet_data0) + LAN↔LTE forwarding | ✅ working — legacy `iptables` (the kernel has legacy iptables built in but **no nftables**, so `firewall4` cannot run) |
| NAT persistence across reboot | ✅ `/usr/sbin/legacy-lte-nat` + enabled init + interface hotplug |
|| **Baked into the ROM build (fresh flash)** | ✅ `assemble-2410.py` now selects `firewall3`+`iptables` (legacy, not `firewall4`), ships the `br-lan`/DHCP/wireless/firewall defaults + the legacy-NAT init/hotplug + the `20-br-lan-attach` bridge-attach hotplug, and CI-verified the assembled rootfs comes up with br-lan + DHCP + NAT on first boot |
|| **Cold-boot self-heal of the bridge (both radio paths)** | ✅ **proven on a real cold reboot (Dec 4)** — the AP interface (`wlan0`) is auto-attached to `br-lan`, the bridge address + DHCP `lan` scope come up, and NAT/forward rules are present, with LTE connected, with zero manual steps |
| Client → Wi-Fi → LTE → carrier-permitted service | ✅ proven (simulated client DNS translated to WAN IP, replies `[ASSURED]`) |
| Client → open internet | ⏳ blocked by the **carrier walled-garden** (same limit as the phone's own public traffic) — a SIM/plan matter |
| Dual-band 2.4+5 GHz simultaneously | ❌ **not supported** — Qualcomm capability query reports DBS concurrency `= 0`; the generic `#channels <= 2` in `iw phy` is a driver advertisement, not proof of simultaneous RF. Skip (forced enablement risks WLAN/modem stability with no demonstrated RF/thermal qualification). Single band only. |

**Dual-band deep-dive (2026-12-03):** root cause is firmware/runtime policy, not a config mistake. A read-only Qualcomm `GET_FEATURES` (OUI `0x001374`, subcommand 55) concurrency-capability attribute returned `9 = 0`. No exposed DBS module param; the reviewed INI default `gDualMacFeatureDisable=6` *permits* DBS connections but effective runtime policy/firmware was not measured, so "the firmware image definitely lacks DBS" would overstate it. Verdict: **not feasible now / skip** — no safe Wayne-specific enablement recipe exists, and guessed BDF/NV/calibration changes carry real RF + recovery risk. Assessment: `docs/wayne-dbs-safety-assessment.md`. For a pocket modem, **2.4 GHz HT20** (channel from 1/6/11) is the recommended default band for range/obstruction tolerance and legacy-client compatibility; 5 GHz (current `ch36 VHT80`) remains a faster option for nearby clients. Band choice is a runtime setting, not a build change.

**Modem radio WebUI (2026-12-03):** new LuCI page **Network → Wayne Radio** (`/cgi-bin/luci/admin/network/wayne-radio`) backed by a procd passive collector over ModemManager/qmicli. Working now (read-only): **Cell ID** (GCI/PCI/TAC), active band/channel + EARFCN, derived DL/UL carrier frequencies, signal (RSRP/RSRQ/RSSI/SNR), allowed/preferred network-mode. Band-restriction and network-mode setters are implemented (capability-validated, confirmation-gated) but **disarmed** (`allow_changes=0`) pending live write testing; **exact EARFCN/PCI cell-lock and dual-SIM data switching are disabled** — the modem exposes two UIM cards (slot 1 ready, slot 2 detected) but MM reports no slot mapping and UIM slot-status is `NotSupported`, so switching needs firmware-specific qualification and is not safe to enable yet. On-device read verified: TELKOMSEL 51010, LTE Band 1, EARFCN 500, GCI 72996641 (0x459D721), PCI 44, TAC 7452.

**Why legacy iptables and not the default firewall:** this kernel was built with legacy netfilter (`MASQUERADE`/`SNAT`/`DNAT`, `nf_conntrack`) but **without nftables** (`nft add table` → "Not supported"; `modprobe nf_tables` fails; no nft modules). ImmortalWrt 24.10 ships `firewall4` (nft-only), which segfaults and cannot load. The fix on-device is legacy `iptables` + a custom init/hotplug; the permanent ROM fix — now **in the build** — is to ship `firewall3`/`iptables` (legacy) instead of `firewall4`.

## Previous update (2026-12-03) — Wi-Fi works and survives reboot with LuCI control; SIM and LTE registration solved; LTE data downlink proven

The current device and CI status below reflects the verified 2026-12-03 report. Builds, installation, observed radio behavior, traffic proof, and final-image acceptance are separate checkpoints.

### Phone state and independent radio gates

| Gate | Verified state | Remaining limit |
|---|---|---|
| Wi-Fi | `phy0`, `wlan0`, `p2p0`, enabled AP; visible from another PC; **auto-starts on every boot (cold-reboot proven)**; **editable via LuCI Network → Wireless** | Secure the AP (WPA) and verify Wi-Fi + LTE together on the matched image |
| SIM and registration | Primary-GW provisioning activated; modem reaches registered LTE, home, attached | SIM helper must activate and verify the session rather than only log success |
| LTE data traffic | Data call succeeds (real carrier IP/gateway/DNS assigned); QMAP child `rmnet_data0` created and configured | Modem/IPA downlink returns raw-IP uplink copies instead of genuine QMAP-framed replies — real ping not yet achieved |
| Updates | Custom `wayne-sysupgrade.bin` route; native `sysupgrade` cannot identify this board | Do not use native sysupgrade or LuCI upload for the custom bundle; see [update path](#upgrade-limitation-evidence-d) |

### LuCI modem WebUI (2026-12-03) — status + control page

The modem is now controllable from the web UI via **`luci-app-wayne-modem`** (menu **Modem → Wayne Modem**). It renders live status — modem state, access technology, signal-quality %, registration (operator/registration/packet-service), LTE signal detail (RSRP/RSRQ/RSSI/SNR), and the active bearer (interface, APN, IPv4 address/gateway/DNS/MTU, RX/TX bytes, session duration) — and exposes control actions: **Connect / Disconnect / Enable radio / Disable radio / Restart ModemManager**, plus an editable data APN persisted to `wayne-modem.main.apn`.

- **Backend is stateless, not a resident daemon.** The helpers `usr/lib/wayne/wayne-modem-status.sh` (read) and `wayne-modem-ctl.sh` (write) drive `mmcli --output-json` / simple-connect against the running ModemManager — MM already owns the live modem state, so the page polls it on demand (client-side, every 5 s) rather than duplicating it in a poller. Access is least-privilege: `acl.d/luci-app-wayne-modem.json` grants `file.exec` on exactly those two helpers and `uci` on `wayne-modem` only.
- **Verified on device (2026-12-03):** `wayne-modem-status.sh` emits valid single-line JSON through the real rpcd `file.exec` path the view uses; `wayne-modem-ctl.sh` connect/disconnect cycle drops and re-establishes the `rmnet_data0` bearer (APN `internet`, carrier IP reassigned, RX/TX counters advancing). The view JS and both menu/ACL JSONs are syntax-validated, the static view is served by uhttpd (HTTP 200), and the shipped-file set is gated in `scripts/check-2410.py`-style CI + `scripts/test-2410.py::LuCIAppTests`. Interactive rendering in a logged-in browser is the remaining operator-side confirmation.

### Build provenance and live kernel (evidence A)

- Wi-Fi FW_READY-delivery fix: kernel files `icnss.c` and `icnss_qmi.c`, commit [`517c164`](https://github.com/DevHamid/LKGeek_sdm660/commit/517c164) on `debug/icnss-fwready-delivery-20261202`, one commit off `351be857`. CI [run `46977945247`](https://github.com/DevHamid/LKGeek_sdm660/actions/runs/46977945247) is green; matched boot build [run `46978035950`](https://github.com/DevHamid/wayne-openwrt/actions/runs/46978035950).
- LTE receive-dispatch fix: `ipa_lan_rx_cb()` now routes `IPA_RECEIVE` through the WAN RX/QMAP path instead of a TX-completion-only callback. Commit [`2a5d2c3a`](https://github.com/DevHamid/LKGeek_sdm660/commit/2a5d2c3a) on `debug/wayne-ipa-rx-dispatch-20261203`; CI [run `47010982034`](https://github.com/DevHamid/LKGeek_sdm660/actions/runs/47010982034) is green. Matched split-ROM [run `47014139590`](https://github.com/DevHamid/wayne-openwrt/actions/runs/47014139590) is being installed for the traffic test.
- Earlier duplicate `INIT_DRIVER` suppression: dedupe guard commit [`e72ba86`](https://github.com/DevHamid/LKGeek_sdm660/commit/e72ba86) on `fix/wayne-qmi-new-server-dedupe`, CI [run `46963005064`](https://github.com/DevHamid/LKGeek_sdm660/actions/runs/46963005064); it removes the spurious `INIT_DRIVER rc=-110`.
- The live baseline was kernel [`351be857`](https://github.com/DevHamid/LKGeek_sdm660/commit/351be85781b46f612765875e00832287289c12ce), branch `debug/wayne-qrtr-gate-hello`, with ImmortalWrt 24.10.4. Keep the matched boot image and SYSTEM rootfs paired; a developer boot image from a different build is not interchangeable.

### On-device dmesg evidence (evidence B and C)

- **Wi-Fi (complete):** userspace `wlfw-bringup` performs DMON registration → BDF download → CAL_REPORT → genuine `FW_READY 0x21`, then `/sys/class/ieee80211/phy0`, `wlan0`, and `p2p0` appear and hostapd enables `wayne-icnss-debug` on channel 6. A **persistent init service (`wayne-wlan` S99 + `wlan-load.sh`) now runs the whole chain automatically after every boot — verified by a real cold reboot with no manual steps.** The AP is also registered as native `mac80211` UCI so it is editable on the LuCI **Network → Wireless** page (commit [`a2868ae`](https://github.com/DevHamid/wayne-openwrt/commit/a2868ae)). A separate PC sees the AP at strong signal.
- **LTE data (2026-12-03 — data path WORKS; remaining limit is carrier-side):** `--simple-connect` fails with `Unsupported QMI kernel driver rmnet_ipa`, so data setup uses a native managed bearer (patched ModemManager + `wayne-dpm-open`/`wayne-mm-netport` + a ported mux-1 DL route/header/filter provisioning). Layer by layer the bring-up is solved and device-verified: DPM endpoint opens with the corrected contract (`iface=1, rx=4, tx=5`, commit [`1c2c5b6`](https://github.com/DevHamid/wayne-openwrt/commit/1c2c5b6)); the `APPS_WAN_CONS` (EP5) downlink ingress pipe is armed on physical `rmnet_ipa0`; the IPA↔modem QMI handshake completes; the mux/endpoint contract is reconciled to embedded iface 1 / mux 1; and the mux-qualified DL provisioning is ported (the mux-0 trap and QMAP offsets are avoided/correct). A native managed connection comes up automatically (`default via <carrier-gw> dev rmnet_data0`) and **packet-capture + WDS-counter evidence proves the data path functional**: TCP return traffic arrives, carrier DNS-over-TCP returns valid records, and a **real HTTPS page loads end-to-end** (`www.byu.id:443` → TLS 1.3 → **HTTP 200, 5,585 bytes**, WDS RX +12,862 matching the capture). **The remaining limit is the carrier, not our software:** public HTTP/HTTPS destinations (example.com, 1.1.1.1, …) are selectively **reset** and **ICMP is dropped** (echoes egress, RX +0) — walled-garden behavior. Cause (data entitlement / quota / APN provisioning) is unverified and not fixable in our code; it needs a carrier-account/SIM-entitlement check then a public-HTTPS/ICMP retest. Do not flash the DL-filter-ack kernel candidate or alter the working DL rules on this evidence. Full gate-labeled receipts: `docs/managed-lte-carrier-verdict.md` and the `wayne-v1` cellular-gate receipt.

### Current rootfs inventory (evidence C)

Wi-Fi now survives reboot on its own: the matched init service (`wayne-wlan` + `wlan-load.sh`) ships the WLFW handshake, module-load, and hostapd start, and the AP is LuCI-manageable via native `mac80211` UCI. The SIM boot helper `S99wayne-uim-activate` activates the live card's Primary-GW session; it should verify the session result rather than only log success.

### Upgrade limitation (evidence D)

Native `/sbin/sysupgrade` cannot identify this board (`qcom,sdm660-mtp` → `Unable to determine upgrade device`) and must not be used, including with `-F`. The supported PC-free update route is the repo's custom **`WAYNEUP1` `wayne-sysupgrade.bin`** bundle: `scripts/make-sysupgrade-bin.py` packages a matched `boot.img` and `rootfs.tar.gz`; device-side `/usr/lib/wayne/wayne-sysupgrade` installs it. The in-system `wayne-ota` downloader stages and SHA-256-checks the bundle, backs up and swaps the rootfs through the bootstrap on reboot, with a rollback path. Do not submit this custom bundle to native sysupgrade or LuCI firmware upload. This is distinct from the TWRP/OrangeFox recovery ZIP used for a full recovery install.

### SIM correction (evidence E)

The USIM stuck at `detected` with “no Primary GW session” / ModemManager `sim-missing` was missing **Primary-GW subscription activation**, not a bad SIM. Use the live AID returned by `--uim-get-card-status`:

```sh
qmicli -d qrtr://0 --uim-change-provisioning-session="session-type=primary-gw-provisioning,activate=yes,slot=1,aid=<LIVE_AID>"
```

After Primary-GW activation, restart ModemManager, set DMS operating mode to online, replay the ModemManager network events, and run `--enable`; observed state is registered/LTE, 60–71% signal, home, attached. The historical `ChangeProvisioningSession 12288` was a uint16-LE TLV parser bug misreporting QMI 48. Modem registration is established; end-to-end LTE data traffic remains a separate gate.

### v1.0 acceptance gates

- **Product layout is unchanged:** TWRP/OrangeFox recovery ZIP; `rootfs.tar.gz` on **SYSTEM (ext4)**; only kernel + tiny bootstrap on **boot (32 MiB)**; persistent configuration/overlay on userdata via fstab.
- **Wi-Fi startup and reboot:** the AP auto-starts and is reboot-persistent and LuCI-manageable. Remaining: secure the AP with WPA and verify Wi-Fi + LTE traffic simultaneously on the matched image after a cold boot.
- **SIM and registration:** Primary-GW activation and registered LTE/home/attached state are proven. Fix `S99wayne-uim-activate` to activate the live AID and verify the provisioning session rather than logging success alone.
- **Cellular data:** the data call, IP/default route, and QMAP child are proven; what remains is genuine downlink delivery and a real traffic ping. Try a raw-IP data call or the IPA/modem WAN downlink routing (DPM-Open-Port); a CI-green kernel fix is not device traffic proof. Then verify LTE traffic with Wi-Fi enabled.
- **Final product and updates:** verify the final matched recovery ZIP, SYSTEM/bootstrap handoff, SSH, repeatable cold boot, saved settings, recovery, and update rollback/interruption behavior. Use the custom `wayne-sysupgrade.bin` route for PC-free updates; native sysupgrade and LuCI upload are unsupported for this bundle.

## Historical updates — newer corrections above take precedence

The entries below retain earlier observations and superseded diagnoses, not the current phone state. The verified December 3 update above takes precedence: Wi-Fi works on-device and is visible from another PC; Primary-GW SIM provisioning is solved and the modem registers on LTE; real LTE data traffic is still being verified. Earlier statements that no WLAN PHY or modem was present describe prior device states.

## Patched ModemManager 1.22.0-r21 — the MM userspace fix is now a built .ipk (2026-11-30)

**The MM C-level fix is DONE and shipped as a patched package**, complementing the `wayne-dpm-open` init script above. Built in CI ([wayne-opkg-feed](https://github.com/DevHamid/wayne-opkg-feed), `build-modemmanager.yml`) → `modemmanager_1.22.0-r21_aarch64_generic.ipk`, wired into the feed index so the ROM assembles with it.

- **Root cause (found by reading the actual MM 1.22.0 source):** `mm_port_net_driver_to_qmi_endpoint_type()` (`src/mm-modem-helpers-qmi.c`) maps `qmi_wwan`→HSUSB, `mhi_net`→PCIE, `ipa`→EMBEDDED, `bam-dmux`→BAM_DMUX — and everything else → `QMI_DATA_ENDPOINT_TYPE_UNKNOWN`. Our data netdev driver is **`rmnet_ipa`** (not `ipa`), so it falls through to UNKNOWN. The WDA Set/Get Data Format requests that carry the endpoint TLV are then rejected by modem firmware with `QMI_PROTOCOL_ERROR_INVALID_ARGUMENT` (**QMI error 48**) — the exact on-device symptom.
- **Why the obvious patch didn't apply:** the well-known justinr1234 / [MR !1452](https://gitlab.freedesktop.org/mobile-broadband/ModemManager/-/merge_requests/1452) patch (Qualcomm, Harsh Sharma) targets **MM main/newer** — its functions (`mm_port_qmi_setup_data_format_ready`, `setup_data_format_ready_ctx_new`, `MM_PORT_QMI_EP_TYPE_UNDEFINED`) **do not exist in 1.22.0**. Porting it verbatim was never going to apply.
- **The 1.22.0 fix (port of MR !1452's QRTR fallback):** in `internal_setup_data_format` (`src/mm-port-qmi.c`), on a QRTR control port whose `endpoint_type` is UNKNOWN/UNDEFINED, default to **EMBEDDED with interface number 0** — exactly the endpoint the verified on-device manual DPM-open used (`--dpm-open-port="ctrl-ep-type=embedded,ctrl-ep-iface-number=0,ctrl-port-name=rmnet_ipa0,hw-data-ep-type=embedded,hw-data-ep-iface-number=0,…"`, after which WDA get/set `ep-type=embedded,ep-iface-number=0` succeeded). Setting it on `self->priv` matters: the DPM-open step and `mm_port_qmi_get_endpoint_info()` both read `self->priv->endpoint_type`.
- **Robust build wiring (three CI bugs fixed en route):** (1) pinned the SDK runner to `ubuntu-24.04` — `ubuntu-latest`→26.04 false-negatives the SDK's `install` host-prereq and `FORCE=1` no longer bypasses it; (2) pinned the SDK feed's broken `libffi` Makefile (out-of-tree `fficonfig.h` glob that never matches) to the clean `openwrt-24.10` version; (3) apply the MM edit via **exact string replacement** (`files/wayne-mm-ep-fix.py`) and generate the quilt patch **on the fly against the exact git-tag 1.22.0 source** — a static patch failed because quilt's GNU-patch hunk-matching is stricter than `git apply` (Hunk#1 offset −1, Hunk#2 failed).

**Status:** patched MM built green ([build #46357846214](https://github.com/DevHamid/wayne-opkg-feed/actions)), feed index regenerated with `modemmanager 1.22.0-r21`, ROM `v0.14.0` building with it. **Defence in depth:** `wayne-dpm-open` (init script) opens the endpoint at boot; the patched MM now also does the right thing itself if it ever runs without the script.

## IPA data call — net-port pairing CLOSED; blocker is MM userspace (DPM-before-WDA), VERIFIED (2026-11-29, later)

**Supersedes the "Remaining gate" bullets below.** With the v2 kernel (`733ea7c2`, IPA netdev-parenting fix) on-device, the picture moved again — verified by live `mmcli`/`qmicli` on the phone:

1. **Net-port pairing is CLOSED (was the original `Failed to find a net port`).** The v2 kernel gives `rmnet_ipa0` a real parent device + driver (`device→/sys/devices/platform/soc/soc:qcom,rmnet-ipa`, `DRIVER=rmnet_ipa`). MM now builds the modem with **both** ports: `creating modem with plugin 'qcom-soc' and '2' ports` → `net/rmnet_ipa0` (data) + `qrtr/qrtr0` (qmi). All QMI services register (nas/wds/dms/uim/loc/pdc/voice/dsd/sar); DMS online; SIM present. The kernel side of the data port is **done and proven**.
2. **Boot-time event loss (the stale "cache only had `ttyHS0`" bullet) is root-caused + worked around.** ImmortalWrt runs **no udevd** and MM links **no libgudev**; net ports reach MM *only* via `/etc/hotplug.d/net/25-modemmanager-net` → `mm_report_event`. `rmnet_ipa0`'s add-uevent fired **before procd/MM were ready**, so it was never processed. `nudge ip link` didn't help because the event fires at modem-boot (S97), not at link up/down. Workaround proven: seed `events.cache` with `add,rmnet_ipa0,net,/sys/devices/platform/soc/soc:qcom,rmnet-ipa/net/rmnet_ipa0` — MM replays the cache on start → port pairing succeeds.
3. **The real remaining blocker is MM *userspace*, not kernel: MM skips DPM-Open-Port for `rmnet_ipa`.** This IPA firmware requires the **DPM-Open-Port** sequence **before** it will accept any WDA Get/Set Data Format call. Verified directly with `qmicli` (MM stopped):
   - `qmicli -d qrtr://0 --dpm-open-port="ctrl-ep-type=embedded,ctrl-ep-iface-number=0,ctrl-port-name=rmnet_ipa0,hw-data-ep-type=embedded,hw-data-ep-iface-number=0,hw-data-rx-id=1,hw-data-tx-id=1"` → **"Successfully opened the port"**; then `--wda-get-data-format="ep-type=embedded,ep-iface-number=0"` → **raw-ip**, and `--wda-set-data-format="link-layer-protocol=raw-ip,…,ep-type=embedded,ep-iface-number=0"` → **"Successfully set data format"**.
   - **Without** DPM-open: WDA fails `InvalidArgument`(48) / `NotSupported`(94) / `InvalidOperation`(70) on **every** endpoint variant (`embedded/0`, `pcie/0`, `pcie/4`, no-endpoint). MM therefore can't open the QMI port → `Couldn't get primary port` → disposes → **respawn loop** (`modem0`→`modem140`).
   - **Root cause:** MM's `qcom-soc` plugin only runs DPM-Open-Port when it recognises the net driver as `ipa` or `bam-dmux`. Ours is **`rmnet_ipa`** → unrecognised → DPM skipped → WDA rejected. So the earlier "no driver link" theory is **superseded** — the driver link exists (`rmnet_ipa`); the problem is MM not treating that driver as IPA.
4. **Fix IMPLEMENTED (userspace, no kernel, no MM C-patch needed) — `wayne-dpm-open` init script.** Rather than patching MM's `mm-port-qmi.c` (which needs the SDK MM source tree), we sidestep it: a rootfs procd service **`overlay-openwrt/etc/init.d/wayne-dpm-open`** (START=98, after modem-boot S97) waits for modem/qrtr up, then runs the **verified** `qmicli -d qrtr://0 --dpm-open-port="…embedded/0…"` (embedded-IPA endpoint, via the already-installed `qmi-utils`). This opens the IPA data endpoint at the modem level; MM's retry then finds it open and WDA Set-Data-Format succeeds. **Safe/reversible:** qmicli DPM-open only OPENS the endpoint (the step MM was supposed to do) — no EFS/calibration writes, no-op if already open. Registered in `assemble-2410.py` (file-map + S98 service order). Commit `14a3fdf`.

**Status:** control port ✅, net-port pairing ✅, DPM-before-WDA ✅ root cause locked. **Fix `wayne-dpm-open` committed to main (`14a3fdf`) — build `46319363189` running → download + reflash to verify.** Kanban card `t_7924cc10`.

## Modem gate status — control port SOLVED (QRTR socket); IPA data port is the remaining gate (2026-11-29)

**Update 2026-11-29 (v0.12.0 CI ROM flashed, live on-device debugging):** two long-standing wrong assumptions were **retracted**, and the real picture is now established:

1. **The `qrtr0` "kernel netdev" was a red herring.** MM 1.22's `qcom-soc` plugin builds the control port straight from the **QRTR socket** via libqrtr-glib — **no kernel netdev needed**. MM debug log: `[qrtr] created new node 0` → all modem services enumerated (DMS/UIM/WDS/NAS/IPA-control on node 0) → `Creating QMI device from QRTR node... port is QMI-capable` → **`modem0 port 'qrtr/qrtr0' grabbed`**. `qrtr0` is libqrtr-glib's name for the QRTR *node*, not a netdev. So the whole "the kernel must instantiate a `qrtr0` netdev" theory (below, now historical) was **wrong** — retracted. `libqrtr-glib.so.0` ships and works. **Fix path #1 (no kernel rebuild for the control port) is viable.**

2. **The real root cause was OUR OWN build-time udev rule patch being malformed.** `patch_qcom_soc_rule()` glued its comment inline after a comma: `ACTION!="add|change|move|bind", # sdm660 IPA data netdev...`. MM (built `-Dudev=false`) parses udev rules itself and does **not** honour a mid-line `#`, so it read the comment as a rule token → `Invalid rule item, missing operator` → **the entire rule file aborted** → `rmnet_ipa0` was never tagged → never joined the device → MM discarded the modem with **"Failed to find a net port in the QMI modem."** That — not the driver-less match itself — was the actual "no modem" cause.

**Fix applied on-device + in the build (verified live 2026-11-29):** the rule head is now emitted with the comment on **standalone lines** and the `ACTION!=` opener intact, with the `KERNEL=="rmnet_ipa*"` match at the top of the rule set. Result — parse error gone, and reporting `rmnet_ipa0` to MM now shows the full correct chain: `ID_MM_QCOM_SOC=1` + `ID_MM_PHYSDEV_UID=qcom-soc` + `ID_MM_CANDIDATE=1` → `port allowed: allowlisted by plugin (tag)` → **`port rmnet_ipa0 is first in device qcom-soc`** (joins the `qrtr0` control-port device). Commit `4bc43d5`.

**Remaining gate (IPA data port, userspace/kernel-only, no control-port work left):**
- **Plugin driver check:** the `qcom-soc` plugin still drops the port with `port rmnet_ipa0 filtered as couldn't retrieve drivers` → `fully ignoring port rmnet_ipa0`. MM "not able to attach to virtual ports, because they have no associated driver." The udev tag admits `rmnet_ipa0` to the device, but the plugin's own driver check can't read a driver for it because `rmnet_ipa0` is a **bare virtual netdev with no sysfs `device`→`driver` link** (`/sys/devices/virtual/net/rmnet_ipa0`; upstream `rmnet_ipa.c` does `alloc_netdev` + `register_netdev` with **no parent device**, so no driver link exists). Under root-cause investigation (kernel IPA fix or MM-side plugin tweak) — delegated.
- **Boot-time event loss:** `rmnet_ipa0` is created by `modem-boot-trigger` (S97) **before** MM starts; MM's no-udev net discovery (`/etc/hotplug.d/net/25-modemmanager-net` → `events.cache`) misses that add-event (cache only had `ttyHS0`). Even after the driver issue is fixed, `rmnet_ipa0`'s add-event must reach MM (re-report after MM is up, or fix ordering). Nudging `ip link` down/up did **not** regenerate a hotplug add-event.



### Historical: net-port gate SOLVED on the adios kernel (2026-11-28)

The longest-standing blocker was **closed on hardware** (adios kernel): ModemManager builds the full qcom-soc modem with **both** the QRTR control port and the IPA data port. `mmcli -L` returns a real modem:

```
/org/freedesktop/ModemManager1/Modem/0 [QUALCOMM INCORPORATED] 0
  firmware: MPSS.AT.3.1-00777-SDM660_GEN_PACK   (sdm660 = wayne)
  ports: qrtr0 (qmi), rmnet_ipa0 (net)
  state: failed / sim-missing   ← hands off to the UIM gate below
```

**Root cause (device-confirmed):** the shipped `/lib/udev/rules.d/77-mm-qcom-soc.rules` routes SoC ports to `mm_qcom_soc_process` (which sets `ID_MM_QCOM_SOC=1` + `ID_MM_PHYSDEV_UID=qcom-soc`) by matching `SUBSYSTEM=="net", DRIVERS=="ipa"`. But `rmnet_ipa0` is a **driver-less virtual netdev** (`/sys/devices/virtual/net/rmnet_ipa0`, no driver link), so `DRIVERS=="ipa"` never matches → the tag is never set → the qcom-soc plugin's driver check filters the port → *"Failed to find a net port in the QMI modem"*.

**Fix (one line, ships in the ROM, no kernel rebuild):** `scripts/assemble-2410.py::patch_qcom_soc_rule()` adds a KERNEL-based match before the rule's fallthrough:
```
SUBSYSTEM=="net", KERNEL=="rmnet_ipa*", GOTO="mm_qcom_soc_process"
```
MM is built `-Dudev=false` but **parses udev rules itself**, so this makes MM tag `rmnet_ipa0`, which **both** allowlists it past the port filter (`port allowed: device is allowlisted by plugin (tag)`) **and** binds it (`ID_MM_PHYSDEV_UID=qcom-soc`) into the same device as the QRTR control port. At boot the cached hotplug event is replayed into MM's device-completion window, and the modem is created with **2 ports** (`net/rmnet_ipa0: net (data)`, `qrtr/qrtr0: qmi`). No `eudev`/`udevd` needed, and no `MM_FILTER_RULE_VIRTUAL` env var — the tag alone does the filter allowlist and the grouping.

**eudev is NOT required (supersedes the earlier Path A plan):** earlier analysis assumed the `ID_MM_QCOM_SOC` tag required a running `udevd` (and eudev isn't in any ImmortalWrt feed). Device testing proved MM's built-in rule parser applies the rule without udevd, so the KERNEL-match line is the whole fix. `scripts/build-uim-activate.sh` + the KERNEL-match rule patch together are the complete modem bring-up.

## `qrtr0` gate — RETRACTED (2026-11-29, superseded — see header above)

> **This section is HISTORICAL and its premise is WRONG.** It assumed `qrtr0` was a kernel netdev that the CI kernel failed to create. On-device debugging proved `qrtr0` is libqrtr-glib's name for the QRTR **node**, built from the QRTR **socket** — no kernel netdev. The control port **works** (`modem0 port 'qrtr/qrtr0' grabbed`). The real blockers are the malformed-rule bug (now fixed, commit `4bc43d5`) and the IPA data-port driver link. Kept for the record only; do not act on the "kernel netdev" framing below.

**Symptom (as originally recorded):** on the v0.12.0 CI ROM, `mmcli -L` → *"No modems were found"*. The net-port rule fix (above) landed and is correct, but ModemManager can't build a modem because the **`qrtr0` qmi control netdev is never created** by the CI-built kernel.

**Device evidence (v0.12.0 flash, kernel `4.19.325-LKGeek-devhamid-remastered`):**
- Modem subsystem comes **online** (`modem-boot modem0: modem subsystem online (fw "modem")`), `qcom_smd_qrtr_probe: SMD QRTR driver probed`, QMI services connect (sysmon-qmi SSCTL, service-notifier 180, `QMI_IPA_INIT_MODEM_DRIVER_REQ`). IPA uC loads. So the modem + SMD-QRTR transport are alive — but no `qrtr0` netdev results.
- `ls /sys/class/net` → `rmnet_ipa0` present, **no `qrtr0`**; no `/dev/ipc_router` nodes either.
- Kernel config: `CONFIG_QRTR=y`, `CONFIG_QRTR_SMD=y` (both built-in), `CONFIG_IPA=y`, `CONFIG_IPA3=y`, `CONFIG_RMNET=y`, `CONFIG_RMNET_IPA=y`; `# CONFIG_QRTR_FIFO/TUN/USB not set`, `# CONFIG_QCOM_IPCC not set`, `# CONFIG_RMNET_IPA3 not set`.
- `qrtr-ns` (`/usr/lib/wayne/radio/qrtr-ns -f`) and `rmtfs` are **running** (procd); restarting `qrtr-ns` does not create the netdev.

**Root-cause direction:** the earlier working result was on the **adios test kernel** (where `qrtr0` DID appear and MM built a 2-port modem). The `build.yml` default `KERNEL_REF` is `adios-wayne`, but `build-2410` *resolves* a kernel from a source run and the flashed banner is `LKGeek-devhamid-remastered` — so the CI kernel may not use the adios defconfig where `qrtr0` worked. On SDM660 the modem QRTR normally rides the **IPC-router**, not the legacy `qcom_smd_qrtr`; the netdev instantiation path differs. Under active root-cause investigation (config diff adios-defconfig vs CI-defconfig + the `qrtr0` netdev creation mechanism in 4.19 CAF).

**Note:** ramoops/pstore **is** wired in the CI kernel (`ramoops: attached 0x400000@0xa0000000`), so the next panic/reboot will leave a readable trace in `/sys/fs/pstore` — this is the tool to catch the OTA-bootloop and the intermittent post-boot instability.

## Registration gate — historical UIM helper plan (2026-11-28, corrected 2026-12-01)

Registration — not the net-port — is now the **true gate** on any data connection: a bearer can't exist until the modem registers, and it can't register while the UIM is uninitialized.

**Earlier device observations (not proof that the activation helper resolves registration):**
- Radio power was `shutting-down` → **fixed** (now `online`, GSM signal present). SIM is detected.
- The SIM USIM application reaches `detected` but the **UIM provisioning state machine never initializes**: `uim-get-card-status` → `Primary GW: session doesn't exist`; `nas-get-home-network` → `UimUninitialized (37)`; `nas-get-serving-system` → `not-registered-searching`.
- **Correction:** upstream qmicli 1.34.0 sends Change Provisioning Session directly; there is no SIM power-off preamble in that path. The earlier attribution of the failure to a bundled power-off was wrong. The reported reset/power-cycle attempts did not establish a provisioning session.
- **Candidate activation path:** raw QMI UIM **Change Provisioning Session (`0x0038`)**. Sending this message changes provisioning state; successful activation and subsequent registration remain unverified with the corrected helper.

**Helper: `tools/wayne-uim-activate.c` (originally PR #8).** A **static musl aarch64** helper using raw `libqrtr`, sending `0x0038` over QRTR. The corrected wire format follows libqmi 1.34.0: each TLV has a uint8 type and uint16 little-endian length; TLV `0x01` is `{session_type=0x00 primary-gw, activate=0x01}`, and TLV `0x10` is `{slot=1, aid_len, aid bytes}`. The AID is currently hard-coded from a historical card, not dynamically verified for the inserted SIM. Host tests validate encoding/decoding, not modem acceptance.

**Historical build evidence (before the TLV correction):** the original helper compiled and linked as a static AArch64 binary. This is not a new ARM64 build result for the corrected helper; current verification is the host wire-format regression suite listed above.

**ROM integration wired (mirrors `wayne-diagd`):** `scripts/build-uim-activate.sh` (+ a CI step in `build-2410-split-rom.yml` that builds it before assemble); one-shot init `etc/init.d/wayne-uim-activate` at `START=98` (after modem-boot S97, before wayne-wlan S99); `assemble-2410.py` stages the binary (optional) + init + `S98` rc.d.

**Remaining:** build an image with the corrected helper, confirm the inserted SIM's AID, then verify on-device `uim-get-card-status` (Primary GW leaves "session doesn't exist"), `nas-get-home-network` (clears `UimUninitialized`), and `nas-get-serving-system` (registration progresses). No new build, flash, or device result is claimed here.

**Safety boundary:** this is a provisioning-state mutation, not a read-only diagnostic. It does not patch the kernel or modem firmware, but its effect on activation/registration still needs a device test.

> Supersedes the eudev idea: installing eudev live was moot (no internet to `opkg install`, and root-causing shows MM's exclusion is daemon/kernel-side, not a udev-tagging problem).


## LTE data call (pocket modem) — net-port blocker (2026-11-28, ROOT CAUSE COMPLETE — fix is KERNEL-side)

Control channel is up and verified: MM builds the `qrtr/qrtr0` control port and
enumerates the full bus (qrtr-ns + `WITH_QRTR`, both on-device). The modem is
then disposed on the **net port**: `Failed to find a net port in the QMI modem`
(raised at `mm-broadband-modem.c constructed()`, lines 1610-1615, when the QMI
modem has zero admitted NET ports).

Complete cause chain (closed 2026-11-28, supersedes every earlier theory below):
`rmnet_ipa0` **exists** but is a **driver-less VIRTUAL netdev** — it lives under
`/sys/devices/virtual/net/` with **no `device` symlink** and therefore no driver
string. MM 1.22's port filter rejects it outright with
`port filtered: virtual device` (the filter keys off the sysfs path, not the
name), so the IPA data branch is never entered. Three escape hatches were each
ruled out on device:
1. **udev rules can't save it** — `77-mm-qcom-soc.rules` (which matches
   `DRIVERS=="ipa"`) never applies because **no `udevd`/`udevadm` is installed**
   in the ROM, so nothing replays the driver tag onto the virtual netdev.
2. **`mmcli --report-kernel-event` can't save it** — its whitelist is
   `action,name,subsystem,uid` only; there is no field that carries a driver.
3. **No `ID_MM_` udev property lifts the virtual filter** — the virtual check is
   derived from the sysfs path, so no userspace property overrides it.

**Fix is KERNEL-side:** the IPA netdev must be made **non-virtual** (carry a
real device/driver parent) so it stops matching MM's virtual-device filter.
That is a **ROM rebuild**, not a swappable package. Traceable on Kanban
t_7236fbfd (net-port) and t_9e47eef9 (registration gate).

## Current status (updated 2026-11-28, latest — ROM VALIDATED via recovery flash; MM net-port root cause CLOSED, fix is kernel-side; registration is the new gate)

- **2026-11-28 — the flashable ROM is VALIDATED end-to-end from a clean recovery flash.**
  `wayne-openwrt-rom.zip` installed via **OrangeFox recovery** boots clean to
  **ImmortalWrt 24.10.4** on kernel **`4.19.325-LKGeek-devhamid-remastered`**, with
  **SSH over USB-ECM up**. This is the clean-baseline proof: recovery flash (boot +
  system written together) is the validated install path.

- **2026-11-28 — WEDGE RE-ATTRIBUTED: the boot-hang was a CROSS-BASELINE OTA, not the
  adios-kernel + 24.10 combination.** The earlier "adios-k+24.10 WEDGE" claim is **withdrawn**.
  Root cause: `install-rom.sh` **tar-overwrites the live root in place**, so running it onto a
  *different* baseline leaves a **mixed rootfs** (new archive members layered over a foreign
  tree) — that mixed state is what hung, and it is an installer/OTA defect, not a kernel+rootfs
  incompatibility. The OTA install tar overlay does **not** delete files absent from the archive,
  so stale `rc.d` symlinks survive and must be removed explicitly. **New rule: the baseline is
  established by recovery flash ONLY**; OTA is only for updating within an already-matching
  baseline. This corrects the board/memory wedge matrix.

- **2026-11-28 — MM net-port root cause is now COMPLETE, and the fix is KERNEL-side (ROM rebuild),
  not the build-side `patch_ipa_netport` patch recorded below.** `rmnet_ipa0` exists but is a
  **driver-less virtual netdev** (`/sys/devices/virtual/net/`, no `device` symlink, no driver
  string); MM 1.22 rejects it with **`port filtered: virtual device`** and never enters the IPA
  data branch, so the `qcom-soc` plugin aborts with `Failed to find a net port in the QMI modem`.
  All three userspace escape hatches were ruled out on device: `77-mm-qcom-soc.rules`
  (`DRIVERS=="ipa"`) never applies (**no `udevd`/`udevadm` installed**); `mmcli
  --report-kernel-event` whitelist is `action,name,subsystem,uid` only (no driver field); and no
  `ID_MM_` property lifts the virtual filter (it is derived from the sysfs path). The build-side
  `patch_ipa_netport()` mux-allowlist theory below is therefore **superseded** — the mux filter was
  not the operative gate, the virtual-device filter is. **Fix:** make the IPA netdev non-virtual in
  the kernel so it carries a real device/driver parent → **ROM rebuild**. Card **`t_7236fbfd`**.

- **2026-11-28 — REGISTRATION is now the gate (was: net-port only).** The modem DMS was found in
  **`shutting-down`**; forcing it **online** brings up GSM signal (**`-94 dBm`**), but the modem
  stays stuck **`not-registered-searching`**, the SIM app stays at **`detected`** (never
  `initialized`), and **no provisioning session** is established. So even with the net-port
  unblocked, the modem will not register until this is resolved. Card **`t_9e47eef9`**.

## Current status (updated 2026-11-27, latest — DIAG DRAIN FIXED, verified on device)

- **The modem DIAG-starvation defect (the original ~90 s ERR_FATAL crash loop) is FIXED and verified on
  hardware.** `wayne-diagd` now ships in the ROM and is actively draining `/dev/diag` under procd.
  Root cause of why it never worked: the **split-ROM workflow** (`build-2410-split-rom.yml` — the only
  one that produces the flashable ROM) never ran `build-diagd.sh`, so the binary was authored
  (`a6babfe`) but never shipped. `assemble-2410.py` treats the copy as optional, so `diag-reader`
  silently fell back to `cat /dev/diag` — which can never satisfy the kernel DIAG msg-mask handshake
  (`diag_copy_to_user_msg_mask ... err: -22`). A second bug: the daemon's `SWITCH_LOGGING` payload sent
  zeroed peripheral/device masks, which the driver rejects outright (EINVAL). Fixes (commit `0bcd2f1`):
  added a build-diagd step to the split-ROM workflow **before** assemble, and corrected the daemon's
  payload to the packed `diag_logging_mode_param_t` with `peripheral_mask`/`device_mask` bit0 set.
  Two stale tests asserting the pre-`8b2db33` background/wait gadget design also surfaced en route and
  were fixed (`77337a2`, `4968296`). Built with `release_tag` → published to GitHub Releases
  (`wayne-24.10-diagd-20261127-1418`), pulled to the bridge, OTA'd to the device.
  **On-device verification (uptime 19+ min):** `diag-reader` service `running: true`; procd runs
  `/usr/lib/wayne/wayne-diagd` (pid alive), NOT the `cat` fallback; `dmesg | grep -ic 'dog_hb|starvation'`
  = **0** (previously flooded after ~5 min). Board card **`t_089e0a03` closed**.

## Current status (updated 2026-11-27, later — BOOTLOOP FIXED, verified on device)

- **The bootloop / USB-SSH failure is FIXED and verified on hardware.** Root cause: `/init` ran the USB
  gadget builder in a **background subshell**, then `exec switch_root` — which killed the builder
  mid-build on cold boots, leaving the gadget enumerated but half-configured (carrier=0, no DHCP, no
  SSH, locked picocom port). Fix (commit `8b2db33`): run `usb_gadget_up` **foreground** so it completes
  before the PID-1 handoff, and drop the now-redundant 15s UDC wait block. Flashed to the device from
  OrangeFox recovery (build `8b2db33`, CI `45970126301`): clean mke2fs install, rootfs verified, boot
  flashed. **On-device result: booted to ImmortalWrt 24.10.4, SSH over USB-ECM reachable within 90 s,
  uptime 474 s+ (8 min) stable with carrier=1 and no power-cycle** — previous builds died at ~90 s.
  `usb-gadget` log confirms `UDC=a800000.dwc3`, `ttyGS0 ready`, `usb0 link: carrier=1 state=up`,
  IP `192.168.1.1/24`, dropbear listening. Board card **`t_31b6f242` closed**.
- **Two pre-existing issues surfaced on this boot (owned by other cards, not regressions):**
  1. `diag-reader` procd instance exits rc=1 (`cat /dev/diag` fails) — the modem DIAG drain isn't
     running. No starvation yet (474 s uptime, zero `dog_hb` / `Fatal error on the modem`), so the
     modem is not crashing on this boot, but the reader needs a look. **New follow-up.**
  2. Modem not registering: `mmcli -L` → "No modems were found", only `rmnet_ctrl` + `wwan_ioctl`
     nodes, no qmi/wwan netdev — the known IPA net-port blocker, card **`t_7236fbfd`**.
  3. WLAN still down: `__qdf_defer_func` still owned by vmlinux (`T`, no module column) — this build
     still ships qcacld built-in `=y`. Expected; the module fix needs the
     `debug/wayne-wlan-sfr-v2` kernel, card **`t_922f2215`**.

- **Deeper probe (uptime 860 s, build 8b2db33) — two root causes nailed.**
  **(a) diag-reader: the drain is the wrong implementation.** `cat /dev/diag` returns
  `cat: read error: Bad address` (rc=1); busybox hexdump reads exactly 4 bytes then faults. Kernel
  spams every ~5 s: `diag: In diag_copy_to_user_msg_mask Unable to send msg masks to user space
  clients, err: -22` (EINVAL). `/dev/diag` (major 237) is registered and the diag char server is up,
  but `diag_copy_to_user_msg_mask` rejects the copy because the client never performed the DIAG
  **ioctl msg-mask handshake**. A bare `cat` does no ioctl — it just read()s, which the driver refuses
  until masks are exchanged. So the current `cat /dev/diag > /dev/null` drain can never work; the fix
  is a reader that opens `/dev/diag`, performs the DIAG ioctl handshake (the sequence `tools/wayne-data.c`
  already knows), then drains. Block-retry alone will not fix it. Card **`t_089e0a03`**.
  **(b) modem: hardware is UP; the gap is purely the MM plugin.** On the same boot the modem subsystem
  powers up cleanly — `IPA AFTER_POWERUP handling is complete`, `QMI_IPA_INIT_MODEM_DRIVER_REQ_V01`
  sent + response received, `IPA uC loaded`, `wlan_pd` indication ACKed — yet `mmcli -L` still reports
  "No modems were found" and only `rmnet_ctrl` + `wwan_ioctl` char nodes exist (no qmi/wwan netdev).
  This confirms the blocker is exactly the stock MM 1.22 `qcom-soc` IPA-netport gap (no DPM Open Port
  → no netdev created for MM to bind), not a modem-power or firmware problem. Card **`t_7236fbfd`**.
  The two are independent bugs — do not couple the fixes.
  **(c) Reachability note:** after the bootloop fix the phone runs OpenWrt (no adb in normal boot);
  it is reached via **SSH over USB-ECM (192.168.1.1)**, not adb/tailnet. One worker probe wrongly
  concluded the device was offline by checking adb only.

## Current status (updated 2026-11-28)

- **2026-11-28 — Modem data-call root cause FOUND and FIXED (build side): OpenWrt's own mux-noise filter
  was swallowing the IPA netdev. Not a plugin gap, not a kernel bug.** The `qcom-soc` plugin aborts with
  `Failed to find a net port in the QMI modem`, leaving the modem unpaired and the SIM's UIM app never
  initializing. Root cause traced to OpenWrt's `modemmanager.common` → `mm_report_event()`: OpenWrt ships
  MM with `-Dudev=false` and no `77-mm-qcom-soc.rules`, so port events reach MM only via `mm_report_event()`.
  That helper suppresses *virtual* netdevs (sysfspath containing `/virtual/`) except a fixed allowlist
  (`qmapmux*`/`qmimux*`/`mbimmux*`), returning 1 for everything else. `rmnet_ipa0` lives at
  `/sys/devices/virtual/net/rmnet_ipa0`, so the mux filter swallowed the IPA data port and MM never saw it.
  **Disproves the earlier "MM 1.22 has no IPA support" theory** — MM 1.20 NEWS added "QRTR+IPA" + "DPM Open
  Port on IPA setups", so 1.22 supports it; the netdev just never reached the plugin.
  **Fix (commit-level, build side):** new `patch_ipa_netport()` in `scripts/assemble-2410.py` patches
  `modemmanager.common` during ROM assembly to add `rmnet_ipa*` to the allowlist, so the IPA netdev is
  reported and the plugin pairs control+net into one modem object (running the IPA DPM Open Port TX/RX
  binding). Verified against a synthetic `modemmanager.common`: `rmnet_ipa0` now hits the new
  `"rmnet_ipa"*)` case (logged + reported), all other noise still hits `*) return 1`, and the patch is
  idempotent. **On-device verification still pending** (device pending): `mmcli -L` showing a modem object,
  UIM app `detected`→`initialized`, NAS `registered` home, bearer up on `rmnet_ipa0`.

- **WLAN status:** qcacld built into vmlinux (=y) on the locked v2 baseline; wlan.ko never loads due to duplicate symbol "__qdf_defer_func". The corrected kernel `debug/wayne-wlan-sfr-v2` (CONFIG_QCA_CLD_WLAN=m) is ready in CI run 45796829337 but not yet flashed. Wi-Fi pending that flash + modem data-call unblock (t_7236fbfd).
- **Modem:** Registered (CS=PS=serving), SIM readable. ModemManager in ROM, LuCI page present. Data-call root cause now found — OpenWrt's `modemmanager.common` mux filter suppressed the IPA netdev `rmnet_ipa0`; fixed in `scripts/assemble-2410.py` (`patch_ipa_netport`). Awaiting on-device verify.
- **Progress:** Build 45885729188 green; release m9-2410-complete-87ef463 published; device in recovery awaiting user re-plug. Board review complete: t_31b6f242 (bootloop investigation, priority 40, ready), t_922f2215 (wifi module registration, ready), t_7236fbfd (modem data call, blocked on IPA netdev), t_ab8e0a26 + t_8d35d152 (WebUI, gated on modem data).
## Current status (updated 2026-11-26)

- **WLAN status:** qcacld built into vmlinux (=y) on the locked v2 baseline; wlan.ko never loads due to duplicate symbol "__qdf_defer_func". The corrected kernel `debug/wayne-wlan-sfr-v2` (CONFIG_QCA_CLD_WLAN=m) is ready in CI run 45796829337 but not yet flashed. Wi-Fi pending that flash + modem data-call unblock (t_7236fbfd).
- **Modem:** Registered (CS=PS=serving), SIM readable. ModemManager in ROM, LuCI page present. Data-call blocked by MM `qcom-soc` plugin: `Failed to find a net port in the QMI modem` — no IPA netdev support, rmnet_ipa0 has no parent QMI device. Next: patch plugin or replicate DPM open from tools/wayne-data.c.
- **Progress:** Build 45885729188 green; release m9-2410-complete-87ef463 published; device in recovery awaiting user re-plug. Board review complete: t_31b6f242 (bootloop investigation, priority 40, ready), t_922f2215 (wifi module registration, ready), t_7236fbfd (modem data call, blocked on IPA netdev), t_ab8e0a26 + t_8d35d152 (WebUI, gated on modem data).
## Current status (updated 2026-11-26)

- **2026-11-26 — Wi-Fi blocker identified: a build-config artifact, not a modem bug. qcacld is linked into
  vmlinux, so the shipped module can never load.** The trace kernel (`debug/wayne-icnss-handshake-v1`,
  built 05:43 UTC) booted the 24.10.4 rootfs and produced the first complete WLFW trace:
  `ARRIVE enter state=0x180` → `CONNECT rc=0 port=91` (`QMI Server Connected 0x980`) → `IND_REGISTER rc=0
  valid=1` → `MSA_INFO rc=0` → `MSA_PERM rc=0` → `MSA_READY rc=0` (`0xd81`) → `CAP rc=0` (122 ms) →
  `HW_POWER rc=0` → **`ARRIVE exit rc=0 state=0xd83`**. Every stage succeeds: the icnss handshake
  hypothesis is closed, and no qrtr-ns / FW-ready gate sits in the failure path. On the same boot the real
  blocker is explicit — `[0.499951] wlan: Loading driver v5.2.05.23C`,
  `[0.500577] wlan_hdd_state wlan major(502) initialized`, then
  `[123.637215] wlan: exports duplicate symbol __qdf_defer_func (owned by kernel)` on all 3 attempts.
  `grep -w __qdf_defer_func /proc/kallsyms` returns `T` **with no module column** = vmlinux owns it. The
  built-in driver also started at 0.5 s, before the modem appeared at 51 s. That timing alone does not
  prove a lost probe: ICNSS retains asynchronous registration for later FW-ready. The rootfs `wlan.ko`
  has matching vermagic but is rejected on the duplicate symbol.
  `/sys/class/ieee80211/` and `iw dev` stay empty.
  **Cause is a branch offset, not a Kconfig edit:** `debug/wayne-icnss-handshake-v1` is `behind_by: 10`
  against `debug/wayne-wlan-sfr-v2` and carries `CONFIG_QCA_CLD_WLAN=y` (defconfig line 666); only sfr-v2
  has `=m` plus the qdf initcall fixes (`ebe6f4b5f`, `933f59b31`, `46db4f390`) and `c1590db1f` merging the
  icnss diagnostics onto the module base. **Fix built in CI:** `build.yml` on `main`,
  `kernel_ref=debug/wayne-wlan-sfr-v2`, run **45796829337**. Board: `t_6d5ac1e6`.
  Two evidence traps now recorded so they are not repeated: `/proc/config.gz` on this image is a foreign
  blob (`CONFIG_LOCALVERSION="-perf"` while the running kernel is `-LKGeek-devhamid-remastered`) and claims
  `# CONFIG_QCA_CLD_WLAN is not set` even though the driver is demonstrably built in — never cite it; and
  `wlan-load.sh`'s readiness grep is a false negative on trace kernels (`icnss_fw_ready: no (60s)` while the
  handshake had already completed, because it looks for `WLAN FW is ready` / `stage=FW_READY`).

- **2026-11-25 — the "USB bug" (90-second AP death) is FIXED at the source.** The recurring
  kernel panic was `smsm` (shared-memory state driver) blindly writing state into a **disabled**
  SMSM host; on this device the audio DSP host is not enabled, so every round the AP wrote
  SMSM_STATE into it and died ~90 s after boot (taking SSH/USB-ECM/picocom with it — exactly the
  user-visible symptom). Fix (commit `4503a1c7`): the smsm probe/IRQ handler now refuses to update
  or write a host whose `enabled` bit is clear, plus defensive NULL-op handling. Result on the
  device: **uptime > 25 min with zero `Fatal error on the modem` and zero `Task starvation`
  events**, diag-reader alive, USB-ECM carrier up the whole time — previous builds died at ~90 s.
  This unblocked everything: MM 1.22 + dbus are running, SIM identity reads back (IMEI/IMSI/ICCID),
  the modem is **registered** (CS=serving, PS=serving). Remaining gap: **MM cannot create the
  modem object** — the `qcom-soc` plugin aborts with `Failed to find a net port in the QMI modem`.
  Stock MM 1.22 has no IPA netdev support (no `ipa` strings in the binary) and `rmnet_ipa0` is a
  virtual netdev with no parent QMI device, so MM has nothing to grab; and without a net port the
  plugin never runs its DPM `Open Port` step, which is what actually binds the IPA TX/RX endpoints
  (that is also why raw WDS `Start Network` returns QMI error 70 / InvalidOperation, and WDS
  `Bind Mux Data Port` returns err 3). Next: teach MM the IPA endpoint (patch the `qcom-soc`
  plugin to accept `rmnet_ipa0` + run DPM Open Port), or replicate that DPM open sequence from
  `tools/wayne-data.c`. ROM now ships `qmi-utils` (qmicli + qrtr-ns) for client-side debugging
  (CI `45517551850` green); OrangeFox recovery is the install path.

## Current status (updated 2026-11-24)

- **2026-11-24 (night) — clean-install failure root-caused: overlay inits were present but never ENABLED.**
  A fresh install of the ModemManager ROM booted (ramdisk `/init` built the USB gadget) but the
  AP userspace died: no SSH, no ECM carrier, silent console. Root cause: the assembler copied
  `etc/init.d/diag-reader` into the rootfs but **no `/etc/rc.d/S99diag-reader` enable symlink** —
  on the earlier in-place install the link already existed on the live root, masking the gap.
  Without the reader the modem starves and takes the AP down with it. Fixes:
  assembler now creates the rc.d enable links (`S99diag-reader`, `S95modemmanager`) and CI asserts
  both in the packaged rootfs (commit `7feb9db`, build 45505540500 green); the release asset was
  replaced with the corrected zip (sha `21927461…`). On-device recovery (symlink via recovery adb)
  is prepared as `~/wayne-staging/fix-rcd.sh` on the bridge; the test phone still needs a power
  cycle/recovery to become reachable again.

## Current status (updated 2026-11-24)

- **2026-11-24 (late) — ModemManager ROM built and released; on-device install in progress, installer rewritten for the live-root layout.**
  The 24.10 ROM now ships **ModemManager + `luci-proto-modemmanager`** (LuCI page) on top of the
  diag-reader fix; released as **`m9-2410-modemmanager-48e7bbc`** (rom zip sha
  `e50381cf…`, 2107 rootfs members, contrast-checked roadmap SVG + `docs.yml` CI added).
  Two device lessons landed the same day:
  1. **The running root IS the system partition** (`/dev/mmcblk0p61` mounted at `/`), so a
     recovery-style reformat of the live root is impossible. `scripts/install-rom.sh` v2 now
     extracts the new rootfs to tmpfs, verifies the modem pieces, backs up `/etc/config`,
     tar-overlays the new rootfs over the live root, restores config, flashes boot (hash-verified)
     and reboots. Committed as `0bd1a18`.
  2. **The packaged rootfs was missing `etc/init.d/diag-reader`** — the fix would not have survived
     a fresh install. The assembler now copies it into every rootfs and CI asserts its presence
     (commit `2e227fa`, rebuild run 45488900153 green).
  The first v2 install applied cleanly (new rootfs verified in place, boot flashed and
  hash-matched) but the phone did not come back on the USB-ECM link after the install reboot —
  the AP stopped answering (stale USB enumeration, no new device number), most likely a reboot
  that never completed. Recovery is running autonomously: a bridge-side watcher re-installs the
  corrected ROM (with diag-reader in the rootfs) as soon as the phone reappears; a power cycle
  also works. **Nothing outside boot/system was touched.**

- **2026-11-24 — modem diag-starvation root-caused (kernel exonerated) and fixed; modem now stable AND registered.**
  The remaining `dog_hb.c:266 Task starvation: diag` loop was **not** a kernel problem. A side-by-side
  comparison of a working (Android) unit and the OpenWrt unit showed identical kernel configs, diag
  kernel threads, rpmsg/glink channels and device tree — and the clean `adios-wayne` kernel
  crash-loops on OpenWrt while the same kernel family runs fine on Android. Root cause:
  **nothing on OpenWrt reads `/dev/diag`**, so the modem's diagnostic stream backlogs until the
  modem watchdog kills it (on stock Android `qcrild` holds `/dev/diag` open for the whole boot).
  Separately: AP-initiated glink channel opens for DIAG make the modem assert
  `glink_channel_migration.c:602` — **do not retry client-open**.
  **Fix (verified on device):** flash the clean **`adios-wayne`** kernel (CI run #205, sha `626586ed…`)
  and add a persistent `/dev/diag` reader as a boot service —
  `overlay-openwrt/etc/init.d/diag-reader`, commit `014b0572`. Result: **35+ min stable, 0 fatals,
  0 starvation**, and the modem is **registered** (`reg_state=2`, `ps=serving`). A dependency-free
  QMI-over-QRTR probe (`scripts`/`qmi-probe.c`) reads IMEI, capabilities and registration straight
  from OpenWrt. Gotchas recorded: QRTR ctrl types are `NEW_SERVER=4`/`NEW_LOOKUP=10`, and the
  modem's QMI services sit on **node 0** (AP = node 1) with ports that change per boot.
  **Next:** ModemManager (**`qcom-soc`** plugin: QMI over QRTR + IPA "DPM Open Port") is being
  assembled into the 24.10 ROM (`a4546f5b`) to bring up the LTE data call and the LuCI modem page.
  **ImmortalWrt 24.10 is the mandatory baseline** — the assembler now asserts it and refuses a
  21.02-era build (operator directive).

- **2026-11-23 — 24.10 promoted to the main flashable ROM; a second bootstrap defect (PID 1) found and fixed.**
  ImmortalWrt **24.10.4** is now the production line. The 24.10 rootfs gained the full radio stack
  (`pd-mapper`, `qrtr-ns`, `tqftpserv`, `locator-query`, `qrtr-lookup` + `MODEMR.JSN`/`MODEMUW.JSN`),
  the modem firmware PIL aliases, and the WLAN loader (`S99wayne-wlan` + `wlan-load.sh`); modem
  auto-boot is re-enabled (`allow_boot=1`, safe after the IPA fix). It is packaged as a real
  recovery zip (`boot/boot.img` + `system/rootfs.tar.gz`) with hard CI gates — run **#183** green,
  released publicly as **`m9-2410-complete-87ef463`**. Bring-up also surfaced a bootstrap regression:
  an earlier edit had dropped `exec` from the `switch_root` handoff, which BusyBox requires to keep
  PID 1 alive across the handoff; restored in `overlay-system/init` and covered by a process-level
  test. On the device, the phone booted **24.10.4 from the SYSTEM partition** (`/dev/mmcblk0p61`) and
  passed full component verification (radio stack, `wlan.ko`, provenance `87ef4634`), but the USB link
  then became unstable. **Open item: re-verify stable boot + modem + Wi-Fi on 24.10 on the device.**

- **2026-11-22 (later) — boot-loop root-caused and fixed: AP kernel panic in the IPA QMI driver.**
  The device reboot-looped on the registry image. `pstore`/ramoops captured **6 identical fatal
  crashes** across boots: on every modem boot the modem's IPA QMI service arrives and
  `ipa_q6_clnt_svc_arrive()` → `ipa_qmi_send_req_wait()` → `qmi_txn_cancel()` locked a mutex inside a
  **freed vmalloc page** (`Unable to handle kernel paging request`, `pte=0`) → `Kernel panic - not
  syncing: Fatal exception` → `Causing a watchdog bite!` → reboot. Cause: `ipa_qmi_service.c` freed the
  **singleton** QMI client handle (`vfree(ipa_q6_clnt)`) on the modem-SSR error path while in-flight
  transactions (`txn->handle`) and the delayed service work still referenced it. The modem coming up is
  the *fix working* — it just exposed this latent vendor-driver bug.
  **Fix:** kernel commit `f997eb3` on `debug/wayne-wlan-sfr-v2` — do not free the singleton there;
  release it only in `ipa_qmi_service_exit_worker()`, and let a later service event retry the handshake.
  Built in CI run **#170** (all jobs green). Artifact confirmed: `ref=debug/wayne-wlan-sfr-v2 @ f997eb3`,
  `qrtr_registry=present`. Full captured crash log: `wayne-crash.log`.

- **2026-11-22 — the ~42 s modem ERR_FATAL loop is root-caused and fixed (verified on device, reboot-persistent).**
  The loop was service starvation, not kernel/firmware breakage: this 4.19 CAF qrtr has no in-kernel
  nameserver and forwards control packets to remote nodes only, so a freshly booted modem incarnation
  learns the AP-side services it needs (rmtfs 14, servreg/pd-mapper 64, tqftp 4096) solely from
  NEW_SERVER announcements that arrive AFTER its boot. Daemons that announce once at their own start
  starve every later modem boot -> EFS/servreg/`server_check.txt` never answer -> ERR_FATAL every
  ~41.8 s (117 crashes in one night). The build ships the radio stack (`modem/radio-bin`:
  pd-mapper, qrtr-ns, tqftpserv, locator-query, qrtr-lookup + `modem/pd-maps/MODEMR.JSN`/`MODEMUW.JSN`),
  verified inside the flashable ROM.
  The fix mechanism is now the **in-kernel QRTR service registry** (`net/qrtr/qrtr.c`, kernel commit
  `3086e402` plus follow-ups on `debug/wayne-wlan-sfr-v2`): it answers lookups and pushes the service
  table to a node at HELLO. `wayne-qrefresh` was **dropped** (`e7a1324`) — its per-boot daemon restarts
  break the kernel servloc<->pd-mapper link and stall the WLAN probe chain.
  Device-verified across a reboot (2026-11-22): services auto-start, modem booted via the sysfs `boot`
  attribute, and the modem ran 300+ s with **0 fatals** (was 41.8 s cadence), actively using rmtfs and
  writing `server_check.txt` through tqftp. Diagnostics that pinned it down:
  an SMEM reason scan at fatal time (no reason string exists on this firmware), a full modem ramdump
  (all zeros — the firmware scrubs its memory), and a QRTR probe daemon proving local services never
  receive lookups on this kernel.
- **2026-11-22 — ROM content verified from CI, and a release-gate added.** Inspecting run #165
  (`e0d2a09`) `wayne-openwrt-rom.zip` -> `system/rootfs.tar.gz` confirms every radio binary, PD map,
  `pd-mapper`/`qrtr-ns`/`tqftpserv`/`wayne-wlan-fw` init service (with `S*` rc.d links), `rmtfs`,
  `modem-boot-trigger`, and the WLAN firmware (`/lib/firmware/wlan/qca_cld/*` + uppercase copies).
  **The registry lives only on `debug/wayne-wlan-sfr-v2`; the default `adios-wayne` kernel lacks it, so
  a plain push build (run #164) would regress the modem fix.** `build.yml` now records
  `qrtr_registry=present|absent` in `build/kernel-source.txt`, warns on `absent`, and the `release` job
  refuses to publish a ROM that lacks it.
- **2026-11-22 — Wi-Fi root cause found (source-verified) and the missing step fixed.** Wi-Fi has no
  channel of its own: `wlan_pd` is a **subdomain of the modem**, so the WCN3990 rides the same QRTR/QMI
  transport. `icnss` is built-in and pends `FW is not ready yet` until the **WLFW service (id 69)**
  arrives on the QRTR bus — `drivers/soc/qcom/icnss_qmi.c` does
  `qmi_add_lookup(&priv->qmi, WLFW_SERVICE_ID_V01, ...)` and has an `icnss_wlfw_server_arrive`
  handler; arrival sets `ICNSS_FW_READY` and calls `icnss_call_driver_probe`. That arrival is delivered
  by the **same in-kernel QRTR service registry** the modem fix needs, so a pre-registry kernel
  dead-ends the WLAN bring-up silently (no PHY, no error). Second gap: `debug/wayne-wlan-sfr-v2` builds
  qcacld as a **module** (`CONFIG_QCA_CLD_WLAN=m`, commit `6f446442d "wayne: build qcacld as a module"`,
  plus the `qdf` initcall fixes a modular qcacld needs) precisely so it can load *after* the modem is
  up. **Correction:** built-in registration before FW-ready is not inherently unrecoverable; ICNSS
  retains a callback for later probing. At the time of this entry nothing in the rootfs loaded `wlan.ko`.
  **Fix:** new `init.d/wayne-wlan` (START=99, after `modem-boot-trigger`@97) + `usr/lib/wayne/wlan-load.sh`
  wait for the modem PD and `ICNSS_FW_READY`, then `modprobe wlan` (retry on `-EPROBE_DEFER`, log to
  `/root/wlan-load.log`). `root/wifi-diag.sh` now prints the whole chain top-down
  (A modem/QRTR → B service registry → C icnss FW-ready → D `wlan.ko` → E wiphy → F hostapd) so the
  first broken layer is unambiguous. The in-tree module is `wlan.ko` (`MODNAME := wlan`,
  `obj-$(CONFIG_QCA_CLD_WLAN) += wlan.o` in `drivers/staging/qcacld-3.0/Kbuild`). *Still open:* boot
  the registry ROM (run #168) on device to confirm PHY + AP, then native cellular data — a device window.
## Current status (2026-11-19)

The work is now **structure-first**. We are not treating the full-initramfs image as the product; it remains a RAM/test vehicle. The product path is:

```text
OrangeFox/TWRP recovery zip
  ├─ boot.img              = kernel + tiny static system-bootstrap initramfs
  ├─ system/                = ext4 OpenWrt rootfs (rootfs.tar.gz extracted here)
  └─ userdata/              = persistent config/overlay, selected by rootfs fstab
```

- **Latest CI:** run `44397558231`, commit `d266292`, passed. It built the capability-compatible `procd-ujail` package through the pinned 24.10 SDK feed.
- **Last successful runtime:** `9d06ed8` split-ROM boot reached OpenWrt and SSH on the device on 2026-11-19. The PC bridge subsequently dropped, so Wi-Fi/modem state was not re-read after that boot.
- **Current Wi-Fi evidence:** the vendor WLAN/ICNSS driver probes during kernel boot, but `/sys/class/ieee80211` is empty and no Wi-Fi PHY exists. The repeated `PR_CAPBSET_DROP(38)` error is real on this image (`cap_last_cap=37`), but the ujail deployment must be tested before using the userspace failure as a Wi-Fi conclusion.
- **Split-ROM handoff: VERIFIED ON DEVICE.** The `9d06ed8` boot image mounted `PARTNAME=system` (`/dev/mmcblk0p61`), executed PID 1, and reached OpenWrt's procd; SSH came up at `192.168.1.1`. This closes the PID-1 portion of M8-S3.
- **24.10 split ROM now built on request.** Baseline for the persistent ROM moves from 21.02.7 to ImmortalWrt 24.10.4 (armsr/armv8). `build-2410-split-rom.yml` reuses the device-proven kernel, assembles the 24.10.4 rootfs with `scripts/assemble-2410.py`, adds the persistent USB helper, stages modem/WLAN firmware, packs the corrected PID-1 bootstrap, and emits the same recovery-flashable `wayne-openwrt-rom.zip` layout (boot+system+installer). **Device-verified 2026-11-19:** the 24.10.4 ROM boots on Wayne (`r33602-e717d133ed6d`), SSH works on `192.168.1.1`, screen-off holds.
- **In-system OTA (`wayne-ota`) added.** The running system downloads a boot image and rootfs archive, checks their SHA-256 integrity (not signatures or authenticated release metadata), backs up the current boot, writes `PARTNAME=boot`, stages the archive under `/wayne-ota`, and reboots. The bootstrap verifies the archive in RAM and attempts installation/rollback; the limitations in the OTA section below apply. Only `boot` and `system` are targeted. `scripts/test-ota.sh` covers the valid, checksum-mismatch, and incomplete-archive paths offline.
- **Debug kernel lane.** `debug/icnss-verbose` branches off `adios-wayne` (which stays untouched) and enables `DEBUG_FS` + `ICNSS_DEBUG`; `build.yml` takes a `kernel_ref` input so instrumented kernels build without moving the stable branch.

- **Screen guard false failure: fixed in source.** The guard runs and the panel turns off, but BusyBox `printf '0\n' > brightness` performs two writes; sysfs rejects the second, so the helper logged `brightness write failed` every 20 s even though brightness 0 applied. On-device: `printf '0'` failed 0/10, newline-only failed 10/10, `echo 0` failed 0/20. `screen.sh` now uses single-write `echo` for brightness and framebuffer blank. A regression test fails on the old form and passes on the fix.
- **Screen-off is working**, but userdata persistence is still absent: the ROM rootfs has no `/etc/config/fstab`. Persistence remains the open M8-S4/M9 gate.
- **Safety boundary:** the current checks changed nothing on the phone. No EFS/calibration data, partition, or boot image is touched by the debugging path.

## Roadmap (interactive blueprint)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/diagrams/roadmap-dark.svg">
  <img src="docs/diagrams/roadmap.svg" width="960" alt="Roadmap board: 9 milestones closed, M8 active with Wi-Fi working and LTE data verification in progress, 4 queued">
</picture>

Activity and tagged builds are rendered from this repo's own history by `.github/workflows/docs.yml` — same source of truth, no hand-maintained numbers:

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/diagrams/activity-dark.svg">
  <img src="docs/diagrams/activity.svg" width="960" alt="Commit activity per day over the last 26 weeks">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/diagrams/timeline-dark.svg">
  <img src="docs/diagrams/timeline.svg" width="960" alt="Release milestones from v0.9.12 to v0.9.16">
</picture>

**Overall state:** M1–M7 remain closed. M8 is active: Wi-Fi works on the live phone and the Primary-GW SIM session/modem LTE registration are proven; the matched kernel fix for LTE receive traffic is CI-green and its split-ROM is being tested on-device. M9/v1.0 still requires real LTE traffic, automatic Wi-Fi startup after reboot, both radios working together, final-image cold boots, persistence, and recovery/update acceptance. [Current device and CI status](#phone-state-and-independent-radio-gates).

```
YOU ARE HERE
    ▼
[M1✅][M2✅][M3✅][M4✅][M5✅][M6✅][M7✅][M8▶ ][M9★ ][FUT ]
 kernel  RAM   root  boot  SSH   host  dock✗ structure  ROM  mainline
                                                  = finish: v1.0
```

### ✅ Done

| # | Milestone | State |
|---|---|---|
| M1 | Kernel boots + serial console | 100% |
| M2 | Full userspace in RAM (switch_root → procd) | 100% |
| M3 | Persistent rootfs on eMMC p64 (v0.9.4, 2026-10-14) | 100% |
| M4 | Standalone boot, no PC (p58 flashed) | 100% |
| M5 | USB gadget ethernet + serial → SSH (v0.9.6, 2026-10-15) | 95% |
| M6 | USB OTG **host** mode — VBUS 5V + real device enumeration (2026-10-17) | 100% |
| M7 | Docker feasibility probe on 4.19 (v0.9.10, real device, 2026-10-17) | 100% — answer: **NO** |

- **M5:** ONE configfs gadget (`g1`) = ACM serial (`ttyGS0`↔`ttyACM0`) + RNDIS ethernet (`usb0`↔PC). DHCP + dropbear → `ssh root@192.168.42.1`. Dropbear duplicate-`Interface` bug fixed (normalize to single `usb0` each boot). *Closeout:* flash v0.9.6 installer-boot → zero-touch SSH; re-test on a good USB port (PC port 3-1.2 is a bad Acer hub, not the phone).

### 🔜 Next — LTE traffic, Wi-Fi boot integration, then final-image acceptance

1. **Prove LTE data traffic.** Install the matched split-ROM with the IPA RX/QMAP fix; verify WDS bearer setup, IP/default route, and a real ping. Do not treat the green CI run as on-device traffic proof. [Data-call status](#on-device-dmesg-evidence-evidence-b-and-c).
2. **Make Wi-Fi automatic.** Ship the WLFW handshake helper, `insmod` sequence, and FW_READY-delivery kernel in the matched rootfs; verify PHY/AP startup and secured Wi-Fi traffic after a cold boot. The live AP and external PC scan already prove current-session Wi-Fi operation. [Wi-Fi evidence](#on-device-dmesg-evidence-evidence-b-and-c).
3. **Verify both radios together.** With LTE traffic working, test cellular data and secured Wi-Fi concurrently, and confirm modem registration remains stable.
4. **Recheck the final recovery image.** Verify matched boot/SYSTEM installation, bootstrap handoff, SSH, repeatable cold boot, saved settings on userdata, recovery, and update rollback/interruption behavior. [Product layout and gates](#v10-acceptance-gates).


#### Historical closeout notes

- **M6 — USB OTG host mode (pocket modem). ✅ CLOSED 2026-10-17.** dwc3 as HOST: tethered phone USB → Wayne WAN → NAT. **PROVEN:** PC unplugged → `reg75=enabled`, `extcon4 USB-HOST=1`, xHCI → hub (1a40:0801) → SanDisk Ultra (0781:5590) as `sda` with `sda1 sda2` FAT parsed + Logitech receiver as HID mouse. **ROOT CAUSE:** external VBUS (`VOLTAGE_NOW=5019531`) back-feeds the port; PM660 `BOOST_BACK_WA` (`wa_flags=0x72`) refuses to boost → `softstart TIMEOUT rc=-22` on all 4 currents. Unplug → first-try success. Kernel correct as-is (`mode_store` already sets `vbus_active=false` + ID-ground); v0.9.7 DT supply + v0.9.8 non-fatal were both required. **Rule: host mode is standalone-only** — PC console and source role cannot share the port. Remaining work is M6b (below), not the core. Historical investigation: Single UDC = device XOR host; tear the gadget down cleanly; NEVER unbind dwc3 (panics this kernel).
  - **Lever (found 2026-10-15):** `/sys/devices/platform/soc/a800000.ssusb/mode` = the role switch (`peripheral`|`host`). No `usb_role_switch` class on 4.19; extcon0..4 exist but are read-only notifications. PD phy extcon `USB=1` confirms cable presence.
  - **Test harness:** `scripts/m6-roleswitch.sh` — `status` (read-only), `host` (guarded flip + 60s auto-rollback), `hold` (300s window, continuous device logging; `HOLD_S=600` to extend), `peripheral` (manual early return). Must run **detached** (`>/dev/null 2>&1 &`) because the flip kills both SSH and the ttyGS0 console. Log → `/root/m6.log`.
  - **Shipped in the image (v0.9.9):** `build.yml` installs `scripts/m6-roleswitch.sh` → `/root/m6.sh` and `scripts/vbus-host-test.sh` → `/root/vbus-host-test.sh`; `overlay-installer/init` re-copies both every boot (idempotent, same as `screen.sh`). No more retyping the harness over a serial console after a reflash.
  - **VBUS / OTG power investigation (2026-10-16):** host mode comes up (xHCI bus1+bus2) but with a real device seated on an OTG hub the port shows ZERO enumeration - dmesg never sees a plug event. Evidence: `extcon3 (qpnp-smb2): USB=0 USB-HOST=0` while host is up (charger never notified of host role) and `regulator.75 smb2-vbus state=disabled` (port not sourcing 5V). `scripts/vbus-probe.sh` flips to host, dumps extcon/regulator/power_supply state, attempts `smb2-vbus` enable, auto-rolls back. Log -> `/root/vbus.log`. HARDENED v2 (2026-10-16): a host-mode dump can HANG on a sysfs read (port electrically dead to PC, dwc3 mid-transition); v1 hung, never rolled back, UDC left empty -> BOTH ssh and ttyGS0 dead -> reboot required. v2 adds an INDEPENDENT watchdog that forces peripheral at T+25s even if the main body hangs, drops `find /sys`, and bounds every sysfs read with `timeout`. RULE: never touch the USB cable during a host-mode test. LATEST (2026-10-16): `regulator.75/state` is 0444 -> NOT writable from userspace, root or not; the enable path must be in-kernel. A writable gate `/sys/module/policy_engine/parameters/pd_vbus_ctrl` (rw; `echo 1` accepted 0->1) was tested with `scripts/vbus-host-test.sh` (pd_vbus_ctrl=1 + host flip, logs extcon3/extcon4/regulator.75/BOOST_CURRENT every 5s for 120s, watchdog rollback) -- RESULT: it changed NOTHING. For 120s in host mode `extcon3 (qpnp-smb2)` stayed USB=0/USB-HOST=0, `regulator.75 smb2-vbus` stayed disabled, BOOST_CURRENT=0, and only the two root hubs appeared (no downstream device). So pd_vbus_ctrl is NOT the lever. ROOT CAUSE FOUND (source-verified in DevHamid/LKGeek_sdm660@build-all-rekernel): `dwc3_otg_start_host()` (drivers/usb/dwc3/dwc3-msm.c) raises the OTG 5V boost ONLY through `devm_regulator_get_optional(dev, "vbus_dwc3")` and then `regulator_enable()`; the stock `ssusb@a800000` DT node (sdm660-common.dtsi) declares `USB3_GDSC-supply` + `dpdm-supply` but NO `vbus_dwc3-supply`, so get_optional returns NULL and enable is silently skipped -> smb2-vbus never rises -> nothing enumerates. Android hides this because its userspace USB HAL enables smb2-vbus itself; OpenWrt has no such HAL. STATUS (v0.9.7 on-device, 2026-10-16): the DT fix landed but host mode REGRESSED -- dmesg shows `unable to enable vbus_reg` then `unable to start host`, and usb_devs was EMPTY the whole run (v0.9.6 at least brought up the xHCI root hubs). Reason: with the supply now valid, regulator_enable() actually runs; when the charger refuses it, dwc3_otg_start_host() returned BEFORE dwc3_host_init() -> no xHCI at all. v0.9.8 fixes this two ways (patches/dwc3-vbus-nonfatal.sh + patches/charger-vbus-diag.sh): (1) a VBUS failure is now NON-FATAL -- log rc, continue -> host mode always comes up (as in v0.9.6) and we finally SEE the charger rc; (2) smb-lib.c compiled out ALL its error logging (#ifdef DEBUG; the Makefile never defines it) -> unconditional pr_err at every enable-path branch (ENTER / votable NULL / OTG_CFG write fail / boost softstart TIMEOUT / EXIT FAILED rc=N). The `M6 diag ...` dmesg lines from the next flash pinpoint the exact failure. Next: rebuild+flash, seat an OTG device, read the `M6 diag` line, confirm reg75=enabled and a `1-1:` device appears.
  - **CORE PROVEN (2026-10-16, real device):** clean teardown → `mode=host` → xHCI up on BOTH buses (USB2 `1d6b:0002` + USB3 SuperSpeed `1d6b:0003`, 1 port each) → auto-rollback restores `mode=peripheral` + UDC bound, SSH/serial returned. Remaining: downstream device enumeration (needs a real USB device on OTG — PC is a host, invisible to host mode) and VBUS power if a bus-powered device stays dark.
  - *Done when:* a client gets internet THROUGH Wayne via NAT.
- **M7 — Docker feasibility probe on 4.19. ✅ ANSWERED 2026-10-17: `M7=NO`, and CONFIRMED BY COMPILE 2026-10-18.** MEMCG was re-tested properly in v0.9.11 (commit fe7bb8a, run 39044591879): the vendor kernel **does not compile** with it — `mm/vmscan.c:210,227,237,239,609,659,665: error: use of undeclared identifier 'shrinker_rwsem'` (10 errors, `make[2]: *** [mm/vmscan.o] Error 1` → `make[1]: *** [kernel/Makefile:1227: mm] Error 2`). The original bisect was misleading — it captured an interactive menuconfig session, not a compile — so this build is the first true proof. MEMCG reverted (15db500); the answer is final, not a to-do. (v0.9.10 `/root/m7.sh` on the real device; log `/root/m7.log`). ONE real blocker: `CONFIG_MEMCG` off — vendor `mm/` refused to compile with it (bisect f6613d1 → 3f840e6 kept the build green), so dockerd dies with "kernel does not support memory limit capabilities". Everything else Docker needs PASSED: overlayfs mount + copy-up write on the ext4 p64 rootfs, veth pair, bridge, MASQUERADE, net/mnt/pid/uts/ipc namespaces, and freezer/pids/devices controllers — proof the v0.9.10 fragment additions landed and run. Two of the probe's three `fatal`s decoded as false negatives: `memory cgroup mount failed` = same MEMCG root cause (double-counted); `unshare -n rejected` = busybox built WITHOUT the `unshare` applet (`rc=127`, not a kernel gap — `CONFIG_NET_NS=y` and the net namespace PASS). CEILING even after a MEMCG build = DEGRADED only: `CONFIG_SECCOMP` off (dockerd would need `--security-opt seccomp=unconfined`, no syscall sandbox) and LKGeek dropped `br_netfilter` (published-port DNAT across docker0 depends on the userland proxy). **DECISION (2026-10-17): accept NO — v1.0 runs services native (procd + Hermes), matching the Orange Pi reference minus Docker. Docker revisited on the mainline track.** Cheap prep whenever wanted: enable the busybox `unshare` applet (userspace-only, zero kernel risk).
  - **Kernel audit 2026-10-17 (v0.9.10).** The vendor defconfig already had `CGROUPS`, `CGROUP_SCHED`, `CGROUP_CPUACCT`, `NAMESPACES`, `NET_NS`, `OVERLAY_FS`, `BRIDGE`, `NF_NAT`, `NETFILTER_XT_TARGET_MASQUERADE`. Missing and now added to the fragment: `MEMCG`, `MEMCG_SWAP`, `CGROUP_DEVICE`, `CGROUP_FREEZER`, `CGROUP_PIDS`, `VETH`, `BRIDGE_NETFILTER`. Without `MEMCG` dockerd aborts with "kernel does not support memory limit capabilities"; without `VETH` containers get no network. `USER_NS` stays OFF (vendor default) — dockerd does not need it, only rootless mode does.
  - **Probe shipped (v0.9.10):** `scripts/m7-docker-probe.sh` → `/root/m7.sh`. One line: `sh /root/m7.sh`. It reads `/proc/cgroups`, mounts memory/freezer/pids/devices, opens a fresh net namespace (`unshare -n`), does a REAL overlay mount with copy-up write on the actual root filesystem, creates a veth pair + bridge, and pushes a MASQUERADE rule. Verdict line: `M7=YES` / `M7=DEGRADED` / `M7=NO`. Log: `/root/m7.log`. Read-only apart from temp objects it deletes; touches no USB, display or partition.
  - **Still unknown until booted:** whether `overlay2` works on this f2fs/ext4 rootfs, whether dockerd starts under 4.19 without a seccomp profile fight, and real memory headroom (3 GB RAM, OpenWrt base is ~50 MB). Those are answered by the probe, not by reading config.
- **M8 — Full OpenWrt experience (active, split-ROM product path).** Wi-Fi works on the live phone, Primary-GW SIM provisioning is solved, and the modem registers on LTE. The remaining radio proof is real LTE data traffic; the receive-path fix is CI-green and its matched split-ROM is being installed. Automatic Wi-Fi startup after reboot and final product acceptance remain. [Current device and CI status](#phone-state-and-independent-radio-gates).
  - **M8-S0 — Base runtime. ✅ Boots on-device / ⏳ final-image repeatability.** ImmortalWrt 24.10.4 runs on the phone. Repeat SSH and cold-boot checks on the final product image.
  - **M8-S1 — ujail compatibility. ✅ CI / ⏳ final-image readback.** Run `44397558231` built `procd-ujail` from the pinned 24.10 SDK. Check the installed package version and `/sbin/ujail` hash on the final image; do not reuse an older phone-version snapshot as current evidence.
  - **M8-S2 — Split boot/system product structure. ✅ Matched build complete.** Use the paired boot image and SYSTEM rootfs. The product layout remains kernel + tiny bootstrap on boot (32 MiB), `rootfs.tar.gz` on SYSTEM ext4 and persistent config/overlay on userdata. Do not substitute a standalone dev boot image.
  - **M8-S3 — Runtime handoff. ✅ Phone boots / ⏳ final-image repeatability.** Repeat SYSTEM discovery, ext4 mount, `/sbin/init`, `switch_root`, SSH and cold-boot acceptance on the final paired image.
  - **M8-S4 — Wi-Fi. ✅ Live PHY and externally visible AP / ⏳ automatic startup.** The phone exposes a Wi-Fi radio and broadcasts an AP visible to a nearby PC. Integrate the WLFW handshake and driver-load steps into the matched ROM, then verify automatic startup after reboot and secured traffic.
  - **M8-S5 — Cellular/SIM. ✅ SIM activation and LTE registration / ⏳ data traffic.** Primary-GW provisioning is activated and the modem reaches registered LTE/home/attached. Verify the matched IPA receive-path fix with a real ping and then test traffic with Wi-Fi enabled.
  - **M8-S6 — Services and polish. ⏳ Pending.** LuCI, firewall/NAT zones, native services, feeds, and reboot-persistent configuration. Docker remains out of v1.0 because M7 is closed NO.
  *Done when:* the matched split ROM boots from recovery-installed SYSTEM, SSH and native services survive reboot, and cellular traffic plus secured Wi-Fi work together.
- **M9★ — Polish + recovery-flashable ROM → v1.0.** Wi-Fi operation, SIM provisioning and LTE registration are established, but the data path and final product acceptance are not. Keep rootfs on **SYSTEM (ext4)**, only kernel + tiny bootstrap on **boot (32 MiB)** and configuration/overlay on userdata. *Done when:* the final paired ZIP installs from TWRP/OrangeFox without a PC, survives cold boots, starts Wi-Fi automatically, carries verified cellular traffic and secured Wi-Fi together, preserves settings, passes recovery and update rollback/interruption tests, and `v1.0` is published. Use the custom `wayne-sysupgrade.bin` updater for OTA; native sysupgrade and LuCI upload do not support this bundle. [Current evidence](#phone-state-and-independent-radio-gates), [update path](#upgrade-limitation-evidence-d).

### 🔮 Future track (parked, post-v1.0)

**Mainline SDM660 (pmOS) + OpenWrt 25/newest.** Not abandoned — sequenced after the finish. Re-run the M1–M5 gauntlet as acceptance.

### 🧭 Guide rules

- Milestones gated (M6 needs M5 closed; M7 probe before any Docker promise).
- Every flash: verified boot backup and recovery path ready; preserve OrangeFox on p59. The recovery ZIP writes boot and system; never treat it as a system-only write or touch modem calibration/EFS.
- Evidence over optimism: live sysfs + PC dmesg + CI gates, not assumptions.
- Stack frozen for v1.0: vendor 4.19 + ImmortalWrt 24.10. Mainline/OpenWrt 25+ remain a later track.

### ⚠️ Top risks

1. **M6 single-port exclusivity** — gadget vs host can't coexist; design the switch deliberately.
2. ~~**M7 Docker-on-4.19 odds**~~ — ANSWERED 2026-10-17: NO (MEMCG + seccomp absent; everything else green). v1.0 already scoped native, so the schedule is untouched.
3. **Modem/Wi-Fi integration** — require real cellular traffic and secured Wi-Fi on the same kernel; a passing build, working USB link or loader fix cannot close those radio gates.

## How it works

```
┌────────────────────────────── boot.img ──────────────────────────────┐
│  kernel + DTB  │  tiny static bootstrap /init                        │
└──────────────────────────────────────────────────────────────────────┘
                 │ finds PARTNAME=system
                 ▼
┌──────────────────────────── system (ext4) ──────────────────────────┐
│  complete OpenWrt rootfs: /sbin/init, procd, services, firmware      │
└──────────────────────────────────────────────────────────────────────┘
                 │ mount userdata and apply the rootfs fstab policy
                 ▼
        bootstrap validates /sbin/init → switch_root → procd
```

The full-initramfs image follows the same userspace after unpacking, but it
does **not** exercise the product's system-partition handoff and is therefore
only a test/control image.

Where each artifact actually runs — partitions, versions, and the two links that
matter (the `switch_root` handoff and the USB-ECM management path):

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/diagrams/deploy-dark.svg">
  <img src="docs/diagrams/deploy.svg" width="960" alt="Deployment: kernel and bootstrap on boot p58, OpenWrt rootfs on system p64, config on userdata, modem read-only, bridge PC and upstream router over USB ECM">
</picture>

Author the source, not the picture: `docs/data/deployment.json`.

Build and diagnostic image roles:

| Image | Contents | Purpose |
|---|---|---|
| `debug-boot.img` | kernel + tiny busybox shell (~1 MB ramdisk) | Proves the kernel itself boots on wayne. Dumps device tree, partitions, USB state to a serial console. |
| `openwrt-boot.img` | kernel + full OpenWrt rootfs in RAM | RAM-only control image. It does not test the system-partition mount or recovery installation path. |
| `donor-control.img` | PINNED donor kernel + PINNED donor Android ramdisk | **The control.** Known-good payload repacked through OUR packer. If this boots, our packer is fine; if it bootloops, our image assembly is the bug. |
| `bisect-kernel.img` | OUR kernel + DONOR's Android ramdisk | Splits kernel vs initramfs faults: boots Android → kernel fine; loops → kernel at fault. |
| `bisect-initramfs.img` | DONOR kernel + OUR debug initramfs | Splits the other way: loops → initramfs at fault; stuck-on-logo → PID 1 alive but invisible. |
| `installer-boot.img` | kernel + installer ramdisk | Legacy/test installer path. It is not the v1.0 product path and must not be confused with the recovery zip. |
| `rom-boot.img` | kernel + tiny system-bootstrap ramdisk | **The ROM's product boot image.** Bootstrap mounts `PARTNAME=system` as ext4, validates `/sbin/init`, and `switch_root`s into the installed OpenWrt. No `root=` on the cmdline. |

**Release artifact: `wayne-openwrt-rom.zip`** — the TWRP/OrangeFox flashable ROM (M9 structure): `boot/boot.img` = `rom-boot.img`, `system/rootfs.tar.gz` = the OpenWrt rootfs, and `META-INF` `update-binary` formats/extracts `system` and writes `boot.img`. Built by CI on every run and attached to tag releases. The recovery log and first-boot serial markers are required to close the handoff gate.

## Boot failure troubleshooting

This kernel has no framebuffer console (`CONFIG_VT=n`), so a working boot can look like "stuck on Mi logo". Distinguish failure modes:

| Symptom | Meaning | Next step |
|---|---|---|
| Bootloop (logo reappears) | Reset observed — kernel panic, watchdog, or bootloader rejection. NOT proven to be a panic. | Try the donor-control image |
| No host `/dev/ttyACM0` at 30 seconds | Inconclusive. Bootstrap may wait up to 60 seconds for a UDC; absence does not prove kernel death or failed rootfs handoff. | Capture from power-on through startup; use kernel/serial logs if available |
| `openwrt-boot.img` fails | Does not exercise the system-partition rootfs install/mount path | Diagnose its kernel + initramfs independently |

## Build

Every push to `main` runs the workflow. Or run it manually: **Actions → Build OpenWrt Wayne → Run workflow**. Every `v*` tag builds AND publishes a GitHub Release with images attached (public assets — no auth needed to download).

Artifacts land under **Actions → <your run> → wayne-openwrt**.

## Boot (safe, from RAM only)

```bash
# connect phone in fastboot mode
fastboot boot debug-boot.img      # kernel diagnostic shell
fastboot boot openwrt-boot.img    # full OpenWrt
```

`fastboot boot` loads the image into RAM and starts it **without writing anything**. If it fails, the phone simply reboots back to Android.

Flash (persistent, boot partition only — userdata/rootfs untouched):

```bash
fastboot flash boot installer-boot-v0.9.6.img   # then: boot, follow on-device installer
# rollback:
fastboot flash boot boot-backup.img
```

## Access after install (M5)

- **SSH:** plug USB-C into PC → PC gets a DHCP lease (`192.168.42.x`) → `ssh root@192.168.42.1` (root password set via `passwd`).
- **Serial console:** `/dev/ttyACM0` (Linux) or `COM5` (Windows) at 115200 — `screen /dev/ttyACM0 115200` or `picocom -b 115200 /dev/ttyACM0`.
- **Addresses:** phone `usb0 = 192.168.42.1/24`, dropbear LISTEN `192.168.42.1:22`, dnsmasq DHCP range `.100–.149`.
- **Known gotcha:** dropbear `active with no instances` → `uci delete dropbear.@dropbear[0].Interface; uci add_list dropbear.@dropbear[0].Interface='usb0'; uci commit dropbear; /etc/init.d/dropbear restart`.

## First install (recovery required)

The **first** installation of a new baseline must be via OrangeFox recovery flash:
push the latest `wayne-openwrt-rom.zip` to the device and install it in recovery.
This establishes the boot image and the system rootfs together. No OTA exists for
this initial bootstrap.

## OTA updates (after baseline installed)

**Current board limitation:** native `/sbin/sysupgrade` cannot identify `qcom,sdm660-mtp` (`Unable to determine upgrade device`). Use the repo's custom PC-free update path instead: the `WAYNEUP1` `wayne-sysupgrade.bin` bundle contains a matched `boot.img` and `rootfs.tar.gz`; `/usr/lib/wayne/wayne-sysupgrade` installs it. The in-system `wayne-ota` downloader stages the bundle, verifies SHA-256 hashes, backs up the current system and hands the rootfs swap to the bootstrap on reboot, with a rollback path. Do not pass the custom bundle to native sysupgrade or LuCI firmware upload, and never use `-F`. Keep the full recovery ZIP as the initial install and recovery route. [Update limitation and supported path](#upgrade-limitation-evidence-d).

Example downloader usage:

```sh
wayne-ota <release-manifest-or-local-manifest>
```

The update path and its safety limits are distinct: use only a matched boot/rootfs pair, and do not claim power-loss safety or proven rollback until those behaviors have passed live tests.

- Writes `PARTNAME=boot` and `PARTNAME=system`; staging lives in `/wayne-ota` on SYSTEM.
- Verifies SHA-256 hashes and required archive entries, including the musl loader, before writing boot. These checks establish integrity, not authenticity.
- Backs up the complete old boot partition and keeps a compressed old-rootfs copy in RAM during bootstrap installation. Tree-verification failure attempts to restore both; extraction failure restores rootfs but not boot. Restore errors and target RAM capacity are not comprehensively validated.
- Not atomic/A-B or power-loss safe: boot is written before the install flag is committed, and bootstrap removes the old system tree before extracting the replacement. Recovery, rollback, and configuration retention still need live tests for the current changes.
- `MANIFEST` is generated by `scripts/make-manifest.sh <version> <tag> <boot.img> <rootfs.tar.gz>`.
- The manifest argument also accepts `file:///path` or a bare absolute path, so a manifest + payload pushed over USB can be installed without upstream network on the phone.
- `wayne-sysupgrade.bin` is a custom `WAYNEUP1` bundle consumed only by `/usr/lib/wayne/wayne-sysupgrade`; it is not supported by native `/sbin/sysupgrade` or LuCI firmware upload. Do not use native sysupgrade's `-F` override with it.

### Prerequisites for OTA

1. Install the matching baseline through recovery before using the in-system update path.
2. Each release publishes the recovery ZIP, matched boot image and rootfs archive, and manifest; create the custom bundle with `scripts/make-sysupgrade-bin.py`.
3. The on-device `wayne-ota` binary must support `file://` URLs (added in commit 2c7ac8c). Check with:
   ```sh
   grep -q 'file://' /usr/sbin/wayne-ota && echo ok || echo needs-update
   ```
   If it reports `needs-update`, install the latest matching recovery ROM to update the binary.

## Files in this repo

```
.github/workflows/build.yml         the entire build, runs on GitHub Actions (with M5 gate)
kernel-config-fragment.txt          extra kernel options appended to wayne defconfig
overlay-openwrt/init                /init wrapper: kernel → procd handoff
overlay-openwrt/usb-gadget.init     M5: configfs gadget + UCI usb0/dhcp + dropbear normalize
overlay-debug/init                  /init for the debug shell (kernel diagnostics)
overlay-common/usb-gadget.sh        gadget helper (60s UDC wait, logging)
scripts/pack-boot.py                boot.img packer (donor header + cmdline integrity)
scripts/check-pack.py               regression test: repack → unpack → byte-compare
README.md                           this file (roadmap + approach)
CHANGELOG.md                        version history
TERMS-OF-DELIVERY.md                what this delivers (and what it does not)
TERMUX-PUSH-COMMANDS.md             your exact Termux git commands
```

## Credits

- Kernel: [LKGeek_sdm660](https://github.com/DevHamid/LKGeek_sdm660) (Linux 4.19.325, wayne DTS included)
- Userspace: [ImmortalWrt](https://github.com/immortalwrt/immortalwrt) 24.10 for v1.0; earlier experiments used 21.02.7 armvirt/64
- Build recipe derived from [Kernel_Action](https://github.com/DevHamid/Kernel_Action)

## Changelog & Releases

Version history lives in [CHANGELOG.md](CHANGELOG.md) and on the [Releases page](https://github.com/DevHamid/wayne-openwrt/releases).

---
**Repo maintenance rule:** on every push, update this README's roadmap/status first — this file is the project's source of truth for progress.

**Knowledge Notes:** plain-language + technical explainers of the build live in `docs/knowledge-notes/` (mirrored to the Telegram group topic). They exist so the journey is readable over morning coffee, not only as diffs.
### Screen / burn-in protection (userspace, no kernel change)
Vendor kernel already ships the display stack (`CONFIG_FB_MSM_MDSS=y`,
`CONFIG_BACKLIGHT_QCOM_SPMI_WLED=y`). Userspace control:
- panel: `/sys/class/graphics/fb0/blank` (0=on, 1=blank, 4=power-down). `fb1`/`fb2`
  are MDSS **writeback** outputs, not the panel — use `fb0`. NOTE: on this vendor
  kernel `fb0/blank` READS BACK EMPTY (4096 B, writable, show() is a stub) and
  the bootloader runs `Continuous splash enabled`, so the DSI path is bootloader-
  owned at handoff. Backlight is therefore the reliable actuator: brightness 0
  is what actually darkens the panel.
- backlight: **`/sys/class/backlight/backlight/brightness`** (type=raw,
  0..`max_brightness`=4095). NOT `/sys/class/leds/lcd-backlight/` — that node
  exists and accepts writes with clean readback, but it is a STUB: the panel
  never changes. Found 2026-10-17 (screen stayed lit at brightness=0);
  verified `/sys/class/backlight/backlight/` drives the real WLED string
  (echo 0 -> dark, echo 4095 -> lit). `screen.sh` now auto-detects the first
  writable `/sys/class/backlight/*` and only falls back to the LED path.
- build-time auto-guard: `overlay-openwrt/etc/init.d/burnin-guard` (START=99) runs
  `screen.sh guard 90` at every boot, so the panel goes dark 90s after boot and
  STAYS dark (no more lit logo burning in). The build now installs
  `/root/screen.sh` + the init script into the image itself (v0.9.7) - earlier
  builds shipped them only in the repo, so nothing auto-ran and offdelay had to
  be primed by a manual off/on first. `guard` re-asserts the blank every 20s,
  winning the race against the panel driver coming up late. Override:
  `/etc/init.d/burnin-guard stop`, or `sh /root/screen.sh on` (kills the loop
  instantly). Will be replaced by the M8 on-panel stats display later.
- helper: `scripts/screen.sh` — `status` | `off` | `on` | `set <n>` |
  `offdelay [s]` (one-shot) | `guard [s] [r]` (off after s, re-assert every r;
  DEFAULT at boot) | `toggle [s]` | `stop`. Detached-safe:
  `sh screen.sh guard 90 20 >/dev/null 2>&1 &`.
  Kill-path bug fixed (2026-10-16): the daemons trap HUP/INT/TERM to survive a
  closed session, so the old `kill` (SIGTERM) was IGNORED - the guard kept
  re-blanking right after a manual `on`. That is the real cause of "offdelay
  only works after I run status/off/on first". kill_prev now uses SIGKILL with
  a cmdline check (pid-reuse safe), so `on`/`stop` always win.
  Second bug (v0.9.7): the daemons wrote `$$` (the parent pid, already dead)
  to the pidfile instead of `$!` (the real backgrounded subshell), so the
  daemon could never be killed and `status` lied. Fixed in all three modes.
  v0.9.8: burnin-guard now runs the guard under PROCD (`USE_PROCD=1`,
  `screen.sh guardfg 90`, respawn) instead of backgrounding it from start()
  -- procd reaped the backgrounded child, so the screen never went off.
  `on` now drops a VETO flag (/tmp/.screen.on, tmpfs = cleared by reboot)
  that the guard honours, so a manual `on` STAYS on; `off`/`guard`/`stop`
  clear it.
  v0.9.9: the guard DID run and DID set brightness 0, yet the panel stayed lit —
  because it was writing the stub LED node. Backlight target corrected to
  `/sys/class/backlight/*` (auto-detect); this is the actual fix for "screen
  doesn't turn off automatically".
- later (M8): a console on fb0 (`/dev/tty1` + `con2fbmap`) can show uptime / net /
  IP stats on the panel.


