# Radio-page SIM switch permission regression (t_f2b6fb4d)

## Root cause and UX decision

Keep the Radio page's **Switch to other SIM** button. It already uses the
qualified Home dashboard backend and its `confirm-sim-switch` confirmation;
there is no reason to remove a working secondary entry point or widen ACLs.

The dashboard ACL already grants `wayne.dashboard.control` in its write group.
Read-only inspection of the running device also found an authenticated root
session with both the dashboard write group and `control` in its ubus grants.
This is not the earlier rpcd restart/login-loop problem, and no rpcd restart,
ACL change, modem control, reboot or flash is needed for the fix.

LuCI's installed `rpc.js` extracts the named key in `expect: { access: false }`.
Thus `dashboardCanWrite()` resolves to the boolean `true`, not `{access:true}`.
Radio's `load()` incorrectly read `result[1].access`, converting a granted
permission into `dashboard_write_allowed=false`. The Home dashboard correctly
consumes the boolean and is unchanged.

The fix checks `result[1] === true` and returns boolean `false` on rejection.
The shared capability reason now describes both entry points instead of the
obsolete claim that Radio only shows the active slot. Restricted sessions still
need the dashboard write grant; radio-only permissions are not expanded.

Radio already creates its controls and calls `updateButtons()` before returning
its first rendered root. Unlike the charge include's first-render bug, no
initial-render restructuring is required. Polls preserve the permission grant.

## Regression coverage

`node scripts/test-wayne-radio.cjs` exercises `load()` through first render,
polling and the confirmed `wayne.dashboard.control('sim', false,
'confirm-sim-switch')` call. The new regression failed on the old code at
`boolean session.access grant must enable dashboard writes`, then passed with
the boolean fix (22 tests total). Denied, rejected and malformed grants remain
fail-closed; freshness, presence, capability, view-write and busy gates remain
active. Backend calls in this offline test are fixtures, not live SIM changes.

`python3 scripts/test-dashboard.py -v`: four packaging/runtime-contract tests
passed; one native-ucode backend fixture was skipped because the host has no
ucode executable. No local ROM or kernel build was run.

Browser and exact-head split-ROM CI evidence are reported separately in the task
handoff. The Home dashboard renderer, control backend and ACL are unchanged;
its previously verified two-direction switching is not repeated by this fix.
