# Data-SIM switch survives reboot — persist slot+AID

**Date:** 2026-12-17
**Owner report:** "Switch to SIM still broken" — the switch works but does not stick.

## Symptom (verified on device, beta24, MM alive)

1. `ubus call wayne.telemetry switch_sim '{"sim":2,"confirmation":"confirm-sim-switch"}'`
   returned `{ok:true, detail:"Data SIM moved to slot 2 (was slot 1)...", from_slot:1,
   to_slot:2, verified:true}` — but immediately after: `error: modem_reenable_failed`
   (single-shot `mmcli --enable` after the UIM move).
2. The background recovery re-ran the boot provisioning path, and
   `qmicli --uim-get-card-status` came back with `Primary GW: slot '1'` again —
   recovery silently undid the switch.

## Root cause (two independent defects)

- **A. Post-switch enable is single-shot.** `modem_enable()` ran once. Fixed
  separately in `wayne-opkg-feed` 1.3.9-r1 (commit `40a30fb`): `modem_enable_retry(8)`
  with DMS re-arm every 3 s, plus `ubus call network.interface.wwan up`. App build
  run `50100369718`.
- **B. Boot provisioning hardcodes slot 1.** `tools/wayne-uim-activate.c` used a
  compile-time `WAYNE_UIM_SLOT` (slot 1) and a fixed AID; `etc/init.d/wayne-uim-activate`
  calls it with no arguments. Any recovery or reboot re-activated slot 1 → the
  switch never survived a reboot. This card fixes (B).

## Fix (B)

### `wayne-openwrt` — `tools/wayne-uim-activate.c` + init + tests

- Binary now accepts `--slot N`, `--aid AA:BB:...`, `--state-file PATH`, and the
  existing `-q/--quiet`. Default (no args) = slot 1 + historical default AID, so a
  fresh device behaves exactly as before.
- If a state file exists (default `/etc/wayne-sim-slot`) it supplies slot+AID;
  explicit `--slot`/`--aid` override the state file.
- `read_sim_state()` parses `key=value` lines; `parse_aid_hex()` accepts both
  colon-separated and contiguous uppercase/lowercase hex.
- Host wire tests updated: default request still slot 1 + default AID; state-file
  drives slot 2; explicit flags override state file. All 11 pass locally.

### `wayne-opkg-feed` — Rust telemetry backend (`backend-rust/src/main.rs`)

- New `persist_sim_slot(slot, aid)` writes `/etc/wayne-sim-slot`
  (`slot=N\naid=<HEX>\n` — exact contract the C reader parses).
- Called from `switch_sim_inner()` only after `verify GW reads back on the target
  slot (before re-enabling the modem) — a success is never persisted early.
- Called from `restore_session()` so a failure rollback is persisted too.
- Unit test pins the serialized format. All 18 cargo tests pass.

## Verification

- Host-side: 11 C wire tests + 18 Rust tests green locally.
- CI: wayne-openwrt `build.yml` run on `fix/uim-sim-slot-persist` builds the
  static aarch64 `wayne-uim-activate` (staged for assemble). wayne-opkg-feed
  `build-wayne-app.yml` builds the app payload (ipk + apk).
- **On-device (requires orchestrator/flash):** switch to slot 2 → reboot → expect
  `Primary GW: slot '2'` and modem `connected` on the new operator without touching
  the UI. Not performed here per the no-flash-without-orchestrator constraint.

## Constraints honoured

- Static aarch64 helper built in GitHub Actions (never locally).
- Committed as `shifu <shifu@hermes.local>`.
- Guest radio kept disabled; no flashing performed.
- No-arg default identical to today's behaviour (fresh device = slot 1).
