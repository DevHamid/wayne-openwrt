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

## Observed browser and CI evidence

- The live LuCI login page was reachable through the bridge HTTP tunnel, but the
  browser vault had no saved login. Authenticated live-page execution therefore
  remains unverified; no password was guessed and no device file was replaced.
- An offline real-browser fixture combined the unmodified `rpc.js` fetched from
  that device with the committed Radio view. It reproduced the previous
  disabled button (`legacyDisabled=true`) and passed the fixed first-render,
  polling, permission extraction and confirmed-action paths. Backend replies were
  fixtures; no live modem request was sent. Screenshot and fixture were retained
  under the active profile's scratch/browser workspace, not shipped in the ROM.
- Split-ROM workflow [48047132422](https://github.com/DevHamid/wayne-openwrt/actions/runs/48047132422)
  completed successfully for code commit
  `4fc87554177ae7f644639713ccc86f03aa45178d`. It reused kernel run `47671462352`
  (`4969544590b49f2996c19cb4e4a4d00e95e2a47c`) and community run `47987897198`.
- Actions artifact `wayne-openwrt-2410-rom`, ID `16160024516`, digest
  `sha256:d617b77d710d96eec3e33e2af4631e2a7e60d769c757be7c8520f629b55bde82`.
  This is a CI artifact, not a published release or an installed firmware image.

The Home dashboard renderer, control backend and ACL are unchanged; its
previously verified two-direction switching was not repeated. No reboot, flash,
live SIM change or rpcd restart was performed. The documentation-only evidence
update does not change the inputs verified by the code-commit CI run.
