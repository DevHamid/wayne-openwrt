# Wayne SIM-switch crash + recovery — fix record (2026-12-15)

Card: t_5c9fd4bf — "Data-SIM switch kills the modem permanently, and the force
reboot hangs at the logo". Image under test: testbuild-25.12.1-beta13.

## Owner report (recap)

1. Tapping "switch SIM" in the Cellular/Radio UI crashes the modem — the modem
   object disappears completely (no data, no registration, no modem).
2. The modem does not come back on its own.
3. A forced reboot to recover hangs at the logo (kernel never reaches
   userspace), repeatedly.

## Root cause (two concrete, verified defects)

### A. The switch ran while ModemManager was still polling UIM/qrtr
The old `switch_sim_inner()` issued `qmicli --uim-change-provisioning-session`
while ModemManager was **running and still owned the qrtr device**. The crash
chain documented in `docs/crash-analysis-20261126.md` is: modem firmware fatal
(`dog_hb.c:266 Task starvation: diag`) -> `subsystem_restart` ->
`microdump_modem_notifier_nb` (`qcom_smem_get` on absent smem) and in parallel
`ipa_q6_clnt_svc_arrive` -> `ipa_qmi_send_req_wait` -> `qmi_txn_cancel` ->
`mutex_lock` on freed memory -> `Kernel panic`. The UIM move is the trigger
that puts the modem in the fatal state while MM is concurrently polling.

### B. Recovery called an init script that does not exist
`recover_modem()` ran `/etc/init.d/modem-boot-trigger restart`. That script is
not shipped in the ROM (the repo ships `wayne-modem-boot`, `wayne-dpm-open`,
`wayne-uim-activate`, `wayne-mm-netport`, `wayne-radio`)
— so the recovery call silently did nothing, which is why "the modem can't go
back anymore".

## Fixes (this card, software only — no kernel patch)

### 1. Quiesce ModemManager before the UIM change (feed backend)
`wayne-opkg-feed/packages/luci-app-wayne-modemmanager/backend-rust/src/main.rs`,
`switch_sim_inner()`:

- Drop the bearer first (unchanged).
- **Stop ModemManager and verify it stopped** (`modemmanager_running()` loop,
  bounded 15s) before issuing the UIM provisioning change.
- If MM cannot be quiesced, the switch is **refused** with
  `{"ok":false,"error":"mm_quiesce_failed"}` — never risk the crash.
- The UIM change is issued only while MM is stopped.
- On success (target slot reports a ready USIM), restart MM, re-enable, and
  reconnect the bearer.
- On failure (target slot never ready), restore the previous provisioning
  session, then recover the modem through the new verified recovery path.

### 2. Real recovery path replacing the dead `/etc/init.d/modem-boot-trigger restart`
`recover_modem()` now:

1. Cold-boots the modem via the **modem-boot sysfs node**
   (`/sys/class/modem-boot/modem0/boot` → `subsystem_get("modem")`) if not
   online (bounded 60s). This is the same single cold-boot point the S97
   `modem-boot-trigger` service uses.
2. Re-runs `wayne-dpm-open` (DPM/IPA + UIM + MM start, the proven boot
   sequence) when it exists; otherwise starts MM directly.
3. Waits (bounded) for MM to expose a modem object.
Each prerequisite is existence-checked. If no safe in-place restart is possible
(no modem-boot node, no rmtfs), the switch returns
`modem_needs_cold_reboot` **and never claims success**.

### 3. Crash guard on SYSTEM (ROM)
New `/usr/lib/wayne/wayne-modem-guard`:

- Persists `/wayne-state/modem-fail-count` (consecutive boots that never
  reached a usable modem) and a size-capped (32 KiB) `/wayne-state/crash-sig.log`
  of crash-signature dmesg lines (`Fatal error on the modem`, `Task starvation`,
  `subsystem_restart`, `ipa_q6_*`, `ipa2_*`, `dog_hb`).
- `count` is called at boot (S97 `modem-boot-trigger`) before modem bring-up:
  increments the counter; once it crosses N=2, bring-up is **skipped** so a
  crashing modem can never hold the device at the logo.
- `online` is called by `wayne-modem-ready` when a stable paired modem is
  observed — it clears the counter.

### 4. pstore persisted before `switch_root` (ROM bootstrap)
`overlay-system/init` now mounts `/sys/fs/pstore` and copies
`console-ramoops*`/`dmesg-ramoops*` to `/wayne-last-crash` on the SYSTEM
partition before `switch_root`, then clears the RAM source — so the NEXT hang is
capturable. `/wayne-state` and `/wayne-last-crash` are preserved across OTA
updates in the bootstrap OTA block.

## Files changed

Feed (`wayne-opkg-feed`, branch `dbg-modem/t_5c9fd4bf`):
- `packages/luci-app-wayne-modemmanager/backend-rust/src/main.rs`
  (switch quiesce + recovery + guard decision logic + unit tests)

ROM (`wayne-openwrt`, branch `dbg-modem/t_5c9fd4bf`):
- `overlay-system/init` — pstore persist + OTA preservation of crash state
- `overlay-openwrt/usr/lib/wayne/wayne-modem-guard` (new)
- `overlay-openwrt/usr/lib/wayne/wayne-modem-quiesce.sh` (new)
- `overlay-openwrt/usr/lib/wayne/wayne-modem-ready` — clear guard on success
- `scripts/modem-boot-trigger.init` — guard count + skip + signature capture
- `scripts/assemble-2410.py` — install the two new helpers
- `scripts/verify-pocket-modem.sh` — verify new guard/quiesce/pstore paths
- `scripts/test-wayne-modem-guard.py` (new) + added to CI test list
- `.github/workflows/build-2410-split-rom.yml` — run the new ROM test

## Offline verification

- Feed: `cargo test --offline` → 12 passed (incl. `mm_quiesce_failed` refusal
  and `modem_needs_cold_reboot` decision tests).
- ROM: `python3 scripts/test-wayne-modem-guard.py -v` → 5 passed (count/skip/
  clear/sig-cap/status). All shell scripts pass `sh -n`.

## Still required: device verification (PC offline right now)

The PC (tailscale peer) is unreachable, so no on-device run was possible. The
exact on-device verification commands are in the kanban card; summary:

```
# 1. state files present
ls -la /wayne-state /wayne-last-crash
cat /wayne-state/modem-fail-count
# 2. guard/quiesce helpers present and executable
ls -l /usr/lib/wayne/wayne-modem-guard /usr/lib/wayne/wayne-modem-quiesce.sh
# 3. switch refused when MM cannot quiesce (inject a bound MM and try)
# 4. real switch: confirm quiesce-while-stopped, then restart
# 5. pstore persistence: after a warm reboot, /wayne-last-crash has ramoops
```

Do not flash or sysupgrade without the orchestrator's explicit go-ahead.
