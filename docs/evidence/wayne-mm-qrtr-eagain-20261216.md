# ModemManager QRTR peek loop — worker diagnosis (EAGAIN) + known-good baseline

Date: 2026-12-16. Root-cause work by delegated worker (deleg_7c3ec794) on the live device (25.12.1-beta18), plus this author's device probes.

## Symptom
ModemManager 1.22.0 (qcom-soc) sees port `qrtr/qrtr0: qmi`, but every QMI op fails and loops:
```
qmi-proxy[18207]: sending request to device failed: Failed to send QRTR message: Resource temporarily unavailable
[modem6] port 'qrtr0' no longer controllable, reprobing
[modem4] SIM hot swap setup failed: Couldn't peek QMI port
```
`mmcli -L` → `No modems were found`. Direct `qmicli -d qrtr://0` works (DMS/UIM/NAS), even 30-40 concurrent.

## Worker's root cause (final, 2026-12-16)
The QMI failure is `-EAGAIN` from `sendto()` on an `AF_QIPCRTR` socket inside qmi-proxy's
`qrtr_client_send()` (libqrtr-glib): the kernel QRTR SMD TX path is flow-limited and the
persistent proxy socket cannot enqueue. MM opens `qrtr://0` with flags `version-info, proxy`;
the probe's internal proxy-open succeeds, but the first real service transaction
(SIM hot-swap peek → UIM/CTL allocate-client, DMS ops) hits the proxy's EAGAIN.
MM then flags the port 'no longer controllable' and reprobes modem0..N; each reprobe spawns
another qmi-proxy that fails to bind `@qmi-proxy` ('Address in use') → procd 'crash loop', so
MM never completes initialisation. qmicli uses a fresh short-lived QRTR socket per command and
never contends, so it works 100% even 40 concurrent. This is the persistent-vs-fresh socket
asymmetry.

**Direct-start test:** running ModemManager directly as root (bypassing the procd wrapper) does
NOT fix it — with no shared proxy and MM spawning its own proxy, the identical EAGAIN→reprobe
loop occurs. So the wrapper/seccomp/procd-uid is not the cause.

**Fix direction (unverified, on-device link dropped before clean validation):**
1. Upstream: make qmi-proxy's QRTR socket blocking or add an EAGAIN retry in
   `qrtr_client_send`/qmi-proxy so sendto waits for SMD TX space (rebuild libqrtr-glib/qmi-proxy).
2. Mitigation (no rebuild): serialize QRTR activity; ensure a single qmi-proxy (never let procd
   spawn multiple → Address-in-use crash-loop). Stops the compounding but does NOT clear EAGAIN itself.
3. Most reliable: bypass the proxy for QRTR — MM opens a fresh QRTR socket per transaction like
   qmicli (matches why qmicli always works).

## Author's corroborating observations
- Two QRTR nameservers active simultaneously: `qrtr-ns -f` (PID 3546, wayne) AND
  `qrtr-ns -v` (PID 11888). Two nameservers contending for the netlink service registry can
  corrupt/desynchronise service state → sends fail with EAGAIN.
- KNOWN-GOOD BASELINE (2026-12-08, docs/evidence/wayne-lte-race-20261208-safety-stop.json):
  MM registered the modem cleanly:
  ```
  [uim-activate] SUCCESS: modem accepted provisioning session activation
  dpm-open: DPM, UIM and radio ready; starting persistent procd ModemManager
  ModemManager[8606]: hotplug: interface 'wwan' set 'qcom-soc' state available
  netifd: wwan (10010): modem available at .../Modem/6
  ```
  So this is a regression since Dec 8, not an inherent unsupported config.

## Changed since the Dec-8 working baseline
S97 DMS-at-boot trigger, UIM AID fix, crash-guard booted action, DMS revive in
wayne-modem-ready prepare. One or more of these (or the double nameserver) changed the
QRTR timing/registration vs when MM probes.

## Device state left (worker)
- Phone unreachable at the end (USB-ECM link gone, PC has no usb0/ecm iface, no 192.168.1.x route).
- MM/QMI-proxy may have been left stopped by the worker's tests; needs a clean full boot to verify.
- Guest AP left disabled (safe); primary wlan0 was healthy.

## Open next steps
1. Reattach phone USB-ECM; clean boot; confirm the double-nameserver anomaly and kill the stale
   `qrtr-ns -v`.
2. Test whether removing the duplicate nameserver (or restarting qrtr-ns once) clears the EAGAIN.
3. If EAGAIN persists, the kernel QRTR SMD TX queue depth needs inspection/raising in
   DevHamid/LKGeek_sdm660 (QRTR_SMD / QRTR_MAX_QLEN) via GitHub Actions.
4. Compare against the Dec-8 image to isolate which change regressed it.

## Addendum (t_8073ec4a, 2026-12-16): the sim-missing half

The EAGAIN/proxy story above is the *transport* half. There is a second,
independent blocker that also keeps MM off `registered`: **the USIM
provisioning session never opens**. On 25.12.1-beta18 the
`wayne-uim-activate` helper (raw QMI UIM 0x0038) shipped as a **0-byte
file**, so provisioning never ran.

Evidence: `uim-get-card-status` shows `Primary GW: session doesn't exist`,
USIM app stuck at `detected` (never `ready`), PIN1 `not-initialized`, all
retry counters 0. MM then fails init with `SIM hot swap setup failed:
Couldn't peek QMI port` / `sim-missing` even when the proxy is healthy.

Verified fix on device:
```
qmicli -d qrtr://0 --uim-change-provisioning-session="session-type=primary-gw-provisioning,activate=yes,slot=1,aid=A0000000871002FF86110489FFFFFFFF"
```
Result: `Primary GW: slot '1', application '1'`, USIM `ready`, PIN1
`disabled` (retries 3/10), operator `XL Axiata` (51011) loaded by MM.
Session durable across reboots. This is the same 0x0038 call the helper
sends; qmicli 1.34 forwards it fine.

Repo fix: assemble stage + CI now refuse a 0-byte helper (`test -s` /
`st_size > 0`). Commit `52ad27a` on main (shifu@hermes.local).


---

## LIVE VERIFICATION (2026-12-16, device back, clean boot)

Re-attached USB-ECM; device up 14 min (clean boot). Both findings confirmed live:

### 1. UIM provisioning — VERIFIED (the durable fix)
- Running image still ships the **0-byte `wayne-uim-activate`** (`/usr/lib/wayne/wayne-uim-activate`, size 0) → the fixed build has NOT been flashed to this device yet.
- Manual provisioning (correct syntax) transitions slot-1 USIM `detected` → **`ready`**:
  `qmicli -d qrtr://0 --uim-change-provisioning-session="session-type=primary-gw-provisioning,activate=yes,slot=1,aid=A0:00:00:00:87:10:02:FF:86:11:04:89:FF:FF:FF:FF"`
  → `Primary GW: slot '1', application '1'`, USIM `ready`. **Live confirmed.**
- This is exactly what the 0-byte helper was supposed to do. The `test -s` CI gate (52ad27a) prevents it shipping broken again.

### 2. QRTR EAGAIN — REPRODUCED live (the transport issue)
- **At clean boot MM registers** (modem 15, `[QUALCOMM INCORPORATED] 0`).
- **Any MM/qmi-proxy restart triggers the full EAGAIN reprobe loop**:
  - `qmi-proxy[...]: sending request to device failed: Failed to send QRTR message: Resource temporarily unavailable` (repeated)
  - MM: `port 'qrtr0' no longer controllable, reprobing`; `SIM hot swap setup failed: Couldn't peek QMI port`
  - net result `mmcli -L` → `No modems were found`.
- So EAGAIN is a **daemon-restart / re-probe vulnerability**, not a boot-time blocker. At clean boot with one managed `--no-exit` proxy in the right order, MM works.
- Verified clean: single `qrtr-ns -f` (no stray `-v`), single `qmi-proxy --no-exit` on the managed path.

### 3. Guest wifi — safe state restored
- `uci set wireless.guest_radio0.disabled=1` applied; primary `wlan0` alive (`ImmortalWrt`, Mode Master). Guest never broadcast (beacon fails per 271df5f).

### Next
- The **0-byte-fix image (52ad27a) still needs to be flashed** to make UIM provisioning durable on boot (currently manual-only).
- EAGAIN restart-path mitigation still open (proxy bypass or EAGAIN-retry rebuild).


### FLASHED + VERIFIED: testbuild-25.12.1-beta19 (2026-12-17)

Installed `wayne-sysupgrade.bin` (sha256 8d283783dcb355ed170a0ca984b6913004704c422f292ebe4da956f26c213c2e,
build 49924594622 / 35b909f) via `sysupgrade` (config kept). No manual UIM step needed.

At first boot, from `logread`:
```
S98wayne-dpm-open: [uim-activate] sending ChangeProvisioningSession (0x0038) primary-gw activate=1 slot=1, txn=1
S98wayne-dpm-open: [uim-activate] SUCCESS: modem accepted provisioning session activation
uim-activate: UIM activation returned rc=0
```
Result (all tool-verified):
- `qmicli --uim-get-card-status`: `Primary GW: slot '1', application '1'`, USIM `ready`, PIN1 `disabled`
- `mmcli -L`: `Modem/12 [QUALCOMM INCORPORATED]`
- `mmcli -m 12`: state **connected**, access tech lte, signal 65%, operator **51011 XL Axiata**, registration home, packet service attached
- `ip route`: default via 10.115.71.165 dev rmnet_data0, src 10.115.71.164
- guest wifi `disabled=1`, primary wlan0 alive; modem-boot state `online`

Root cause chain closed: the 0-byte `wayne-uim-activate` (beta18) meant the S98 gate
logged "helper missing" and 0x0038 never ran. beta19 ships the 155208-byte helper and
the assembled-rootfs gate (`test -s usr/lib/wayne/wayne-uim-activate`) fails the build
if it is ever missing/empty again.

Still open: QRTR EAGAIN on `ModemManager`/`qmi-proxy` restart (not on clean boot).
