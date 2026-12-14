# Radio page gating, SIM permission and defaults (t_1b8982d4)

Scope: `overlay-openwrt/www/luci-static/resources/view/wayne-modem/radio.js`,
`overlay-openwrt/usr/lib/wayne/radio-lib.uc`,
`overlay-openwrt/usr/lib/wayne/wayne-radio.uc`,
`overlay-openwrt/etc/config/wayne-radio`.

Everything below is either an offline test run, a read-only probe of the running
phone, or an execution of the new code on the phone's own `ucode` interpreter.
No flash, reboot, sysupgrade, band write, mode write or SIM switch was performed.

## 1. Band/mode gated on a state list the backend never emits

`radio.js` kept its own copy of the safe-state list:

```js
var safe = permitted && d.write_enabled && ['registered','enabled','searching'].indexOf(d.state) >= 0;
```

ModemManager reports `connected` for a registered modem with an active bearer,
which is the normal state of this pocket modem, so the band and mode buttons were
disabled in exactly the situation the page is meant to be used. `radio-lib.uc`
also refused the same state in `plan_change()`
(`die('Disconnect the active bearer before changing radio settings')`), so the
drift existed on both sides of the wire.

Fix: one predicate, in the backend, published to the view.

```uc
export function write_state(state) {
    return index(['registered', 'connected', 'enabled', 'searching'], state) >= 0;
};
```

`make_status()` now emits `state_settable: write_state(g.state)`; the view reads
`d.state_settable === true` and no longer contains a state list. `connecting`
(transient attach) and detached/locked states stay refused; `searching` stays
settable on purpose, because that is the only way to recover after a mask that
excluded the serving band. A cache written by an older collector has no
`state_settable` field, so the view fails closed until the collector refreshes
(at most one `poll_interval`, 60 s) - deliberate, and covered by a test.

## 2. SIM switch gated on a dashboard ACL the Radio page does not hold

`radio.js` required `d.dashboard_write_allowed === true`, derived from
`session.access('ubus','wayne.dashboard','control')`, and then called
`wayne.dashboard.control` directly. `luci-app-wayne-radio.json` grants only the
radio read/write file endpoints, so a session that holds the radio ACL and not
the dashboard ACL saw a permanently disabled SIM button.

Fix (the option the card preferred): the switch now runs through the radio write
endpoint, which the radio ACL already grants:

```js
fs.exec('/usr/lib/wayne/wayne-radio-ctl', ['sim', '', 'confirm-radio-change'])
```

`wayne-radio.uc control()` gained a `sim` action that forwards to the existing,
already-qualified Home dashboard path with its own confirmation token:

```uc
run(['/usr/bin/ubus','call','wayne.dashboard','control',
     '{"action":"sim","enabled":false,"confirmation":"confirm-sim-switch"}'])
```

No UIM logic is duplicated: `dashboard.uc switch_sim()` still does the fresh card
read, bearer disconnect, one provisioning request and read-back verification.
The dashboard ACL is **not** widened; `luci-app-wayne-radio.json` is unchanged.

Read-only probe of the phone confirms the ubus signature matches the message we
send (`enabled` is a Boolean):

```
'wayne.dashboard' @64628196
        "control":{"action":"String","enabled":"Boolean","confirmation":"String"}
```

`/etc/config/rpcd` on the device still has `list read '*'` / `list write '*'` for
`root`, and `root` is the only configured login, so the endpoint remains callable
for the current single-user device; the ACL change makes the *page* correct for a
restricted session instead of silently requiring a grant it never had.

Note on `session.access`: this rpcd build (`/sbin/rpcd`, ImmortalWrt 25.12.1)
declares `access` as `{ubus_rpc_session, scope, object, function}` and its scope
strings are only `ubus` (no `file`/`uci` scope), and LuCI's `fs.js` on the device
has no `access()` helper. A "check the radio file ACL from JS" gate is therefore
not implementable on this image; routing the action through the ACLed endpoint is
the only local check that actually holds. Direct `ubus call session access`
without `ubus_rpc_session` returns `Invalid argument` - recorded here so nobody
re-derives that dead end.

## 3. Defaults

`overlay-openwrt/etc/config/wayne-radio`:

- `reapply_boot '1'` (was `'0'`): boot re-apply of the last verified band/mode
  policy is on in the shipped config. `/lib/upgrade/keep.d/base-files` on the
  device contains `/etc/config/`, so the file (and any change the owner makes) is
  preserved by `sysupgrade -c`. Devices that already exist keep their own value;
  the running phone already reads `reapply_boot=1`.
- `allow_changes '0'` kept. Arming is the interlock that makes a wrong band mask
  survivable, and the card explicitly asked not to remove it. What changed is the
  UX around it: the arm button is disabled only by `present`, view permission or
  a busy page - never by a stale radio sample - and the flag is UCI-backed, so
  one click arms the page for the session and across reboots.

## 4. Exact EARFCN / PCI lock

The dead control (`<input disabled placeholder="EARFCN / PCI">`) is removed. The
section now renders the reason as text only:

> Not available on Wayne: stock ModemManager and qmicli expose no EARFCN or PCI
> setter (qmicli --nas-set-system-selection-preference only takes RAT and
> MCC/MNC). A band mask is the finest lock this page can apply.

`capabilities.channel_lock` stays `false` in the snapshot; no channel setter is
persisted because there is nothing safe to restore. The backend refuses a
`frequency` action with an explicit message instead of the old
"SIM and channel writes are disabled" text that is no longer true for SIM.

## Verification

### Offline suites (host)

```
node scripts/test-wayne-radio.cjs      -> TOTAL 25 passed
python3 scripts/test-2410.py -v        -> Ran 38 tests, OK (skipped=1, native ucode)
python3 scripts/test-dashboard.py -v   -> Ran 5 tests,  OK (skipped=1, native ucode)
```

New/updated assertions: `connected`/`searching`/`enabled` settable and
`connecting`/`disconnected`/`locked` refused; `make_status` publishes
`state_settable`; the SIM action reaches exactly one
`/usr/lib/wayne/wayne-radio-ctl sim` exec and never a `session.access` probe or a
`wayne.dashboard` rpc; a denied or unparsable exec is reported once and never
retried; the freshness/presence/capability/view-permission/busy gates still
disable the SIM button; no `E('input')` and no `EARFCN / PCI` string remains in
the shipped view; the shipped config has `reapply_boot '1'` and
`allow_changes '0'`.

### Native ucode on the phone (real interpreter, new library)

The new `radio-lib.uc`, `wayne-radio.uc` and `scripts/test-wayne-radio.uc` were
copied to `/tmp/wr` on the device (tmpfs, no config or partition touched) and run
with the device's own `ucode`:

```
PASS native ucode checks=24; sockets opened=0
```

Negative dispatch paths of the new backend, also run from `/tmp` with the real
UCI present (both fail before any modem or UCI write):

```
control frequency '' confirm-radio-change
 -> { "ok": false, "detail": "Unsupported action: exact EARFCN/PCI channel writes are disabled on Wayne" }
control sim '' nope
 -> { "ok": false, "detail": "Explicit confirmation required" }
```

### Real snapshot replayed through the old and new view

`/var/run/wayne-radio/status.json` was read from the phone (read-only) and fed to
both `git show HEAD:.../radio.js` and the working-tree `radio.js` in the same
Node render harness (`live-view-check.cjs`, kept in the task workspace, not in
the repo - it embeds a captured device snapshot). Snapshot: `state=registered`,
`write_enabled=true`, `reapply_boot=true`, `sim_switch=true`, two `present` USIM
slots. `A`-`C` are the old view, `D`-`E` the new one; "root" models the measured
`session.access -> true`, "radio-only" models a session holding only the radio
ACL; `connected` is the normal pocket-modem state.

```
A) old view, connected, root session:        arm en | band OFF | mode OFF | sim en   | 1 access probe | 1 dead input
B) old view, connected, radio-only session:  arm en | band OFF | mode OFF | sim OFF  | 1 access probe | 1 dead input
C) old view, registered, root session:       arm en | band en  | mode en  | sim en   | 1 access probe | 1 dead input
D) new view, connected, radio-only, old collector field: arm en | band OFF | mode OFF | sim en | 0 probes | 0 dead inputs
E) new view, connected, radio-only, post-deploy field:   arm en | band en  | mode en  | sim en | 0 probes | 0 dead inputs
```

A is the user's report reproduced from a real snapshot. C shows why it only bit
sometimes (it worked while the bearer was down). B is the second bug: a
radio-only session could never switch SIM. E is the fixed state.

## What is NOT verified

- No live browser render of the fixed page: the running image still carries the
  pre-fix `radio.js`/`radio-lib.uc` (md5 matched HEAD before this change), and
  this task is read-only on the device. No files were deployed.
- No real band or mode write, and no real SIM switch: both were only exercised
  against fixtures and against the negative paths on the device.
- No reboot, so "boot re-apply is on by default" is verified as config content
  plus the existing `boot_apply` tests, not as an observed post-boot restore.
- No `sysupgrade -c` run: "the config survives" rests on
  `/lib/upgrade/keep.d/base-files` containing `/etc/config/` on the device.
- CI has not run for this commit at the time of writing.
