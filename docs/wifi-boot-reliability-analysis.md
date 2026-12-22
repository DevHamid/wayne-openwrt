# Wayne Wi-Fi boot reliability audit

## Finding / root cause

The WLAN chain is asynchronous: modem online and QRTR/WLFW readiness precede ICNSS FW-ready, qcacld PHY registration, netifd configuration, then hostapd/wpa_supplicant setup. The current `wayne-wlan` procd instance runs `wlan-load.sh` once. That loader has bounded waits (45 s modem, 60 s FW-ready observation, 60 s PHY) and correctly returns nonzero when it cannot complete. Because the service has no failure retry policy, one transient late modem, delayed WLFW/PHY, or native interface setup miss ends WLAN startup for the remainder of that boot. A reboot can appear to “fix” the same configuration because it re-runs the one shot against a different timing sequence.

Patch: run the loader through `wlan-supervise.sh`, which retries only nonzero attempts after a 60-second cooldown and exits permanently after the first successful configuration. Do not use unconditional procd respawn: procd's time-based respawn also restarts a successful short-lived job and would repeat `wifi up`, potentially disrupting a working STA. Assembly now installs the supervisor in the ROM.

This closes a retry-policy gap, not the whole Wi-Fi qualification. AP + STA still depends on the actual firmware/kernel supporting the requested interface combination and on netifd/hostapd/supplicant successfully creating distinct VIFs. The loader's current AP check (`iw ... type AP`) is not beacon, association, DHCP, or routing evidence. The supervisor re-runs the native setup after any failure, so a persistent AP+STA failure can repeat `wifi up` every 60 seconds; this may interrupt a STA that is already associated. A future refinement should classify retryable readiness failures separately from post-configuration concurrency failures if device evidence shows that distinction is needed.

## Other audited causes excluded from this patch

- The source already orders WLAN after the modem services and checks the `name=modem` subsystem rather than an unrelated online subsystem.
- qcacld may be built in; the loader recognizes built-in/registered WLAN and does not require a `.ko` in that case.
- Firmware staging validates real WLANMDSP/BDF inputs and the base plus lowercase board aliases; no guessed calibration or synthetic MAC was added.
- Native `wifi config` / `wifi up` is the AP/STA owner; no parallel hostapd or wpa_supplicant process was introduced.
- The shipped UCI profile is an AP default. It does not provide upstream SSID/credentials or configure a STA uplink. Those are user-specific and must not be invented. Use a distinct STA `wifi-iface` and routed WAN interface, not a bridge into LAN.
- Previous guest-AP/dual-beacon work is unrelated; no guest BSS or DBS capability was enabled.

## Verification plan

### Host/offline (available without a device)

1. Run `sh -n` on `wayne-wlan`, `wlan-load.sh`, and `wlan-supervise.sh`.
2. Run `python3 scripts/test-wifi.py -v`; include retry-after-failure, stop-after-success, and packaged-supervisor assertions.
3. Run `python3 scripts/test-wireless-uci.py -v`, `python3 scripts/test-wifi-dhcp.py -v`, `python3 scripts/test-wlfw-protocol.py -v`, and `python3 scripts/test-wlfw-package.py -v`.
4. Run the assembler/rootfs checks available in the repo and `git diff --check`. Inspect a produced rootfs to confirm `/usr/lib/wayne/wlan-supervise.sh` exists executable and `/etc/init.d/wayne-wlan` points to it. No rootfs was built as part of this scratch patch.

### Target qualification (requires separately authorized device access; not performed)

1. Capture kernel/build provenance, boot ID, UCI, service status, modem subsystem state, ICNSS/WLFW transition evidence, PHY/netdev, and full supervisor/loader logs for at least 10 cold boots. Require a changed boot ID each run and record each attempt; do not infer a fix from a reused boot.
2. For every boot, require PHY, `iw dev` AP type/channel, hostapd `ENABLED`, and a fresh independent client scan/association. Verify the AP bridge, DHCP lease, gateway/DNS, and upstream route separately. Keep USB management available.
3. Test STA-only with real operator-provided credentials: association, upstream DHCP/DNS/routes, and no STA-to-LAN bridge attachment.
4. Test SCC AP+STA with distinct VIF names/BSSIDs on a common channel: both daemon states, stable association/reconnect, AP scan and client traffic, upstream and downstream DHCP/routing, and no repeated service retry after successful setup.
5. Test unsupported/late cases: modem and PHY delayed past initial loader waits, missing PHY, failed `wifi config`, failed `wifi up`, and AP+STA conflict. Confirm failed attempts retry at 60-second intervals, successful setup does not repeat, and persistent unsupported concurrency is reported rather than called “reliable.” Capture the effect of each retry on an associated STA.
6. If AP+STA needs different channels/bands, first collect fresh read-only capability/service-ready and hardware-mode evidence. Do not assume advertised combinations or two-channel limits prove DBS; stop if unsupported. No firmware/BDF/NV/capability overrides in this plan.

## Scope and status

Only the scratch checkout under `cache/scratch/child-wifi/repo` is modified. The source checkout's pre-existing local changes were left untouched. No phone, USB device, flash, reboot, or GitHub push was used. Offline checks can validate shell logic and assembly wiring only; they cannot establish WLAN firmware readiness, RF beaconing, concurrency support, or every-boot behavior on hardware.
