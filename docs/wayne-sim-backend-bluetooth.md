# SIM backend availability and Bluetooth power controls

## Scope and limits

Reviewed against `ae4fe74` without connecting to the phone or bridge. No local
firmware/runtime build, flash, reboot or device write is part of this change.
Historical switching evidence from `af0766e` concerns a different image and does
not qualify the user's currently running firmware. Its exact installed files,
qmicli build and modem response remain unobserved.

## SIM: the reported sentence is stale UI, not a modem capability result

`18321b8` introduced the literal Home-page sentence “Switch SIM is unavailable:
this firmware has no qualified data-slot switch.” It was static prose, not a
query response. `af0766e` removed it. It is absent from the `ae4fe74` checkout.
Seeing it now therefore establishes an older/mixed served asset (or browser
cache), not a genuinely absent modem mechanism. It does not establish which
other files are installed. Do not infer firmware provenance from a successful
prior test or force the capability true to hide the discrepancy.

The current repository already contains a backend:

- `overlay-openwrt/usr/lib/wayne/dashboard.uc`: `switch_sim()` reads the current
  USIM AIDs, disconnects an active data bearer using `wayne-modem-ctl.sh`, sends
  qmicli `--uim-change-provisioning-session` with
  `session-type=primary-gw-provisioning,activate=yes,slot=<other>,aid=<that-card>`,
  reads Primary GW back and reconnects through the same MM data controller.
- `radio-lib.uc`: `sim_can_switch()` checks two present USIMs with readable AIDs;
  inventory alone previously advertised switching even if the installed CLI
  could not send the provisioning request.
- `wayne-radio-status` is only a wrapper for `wayne-radio.uc cached`.
  `make_status()` supplies `capabilities.sim_switch` and `sim_switch_reason`.
- `radio.js load()` already uses `result[1] === true`, correctly consuming LuCI's
  unwrapped `expect: {access:false}` result. This is not the prior permission bug.
- `dashboard.uc radio()` returns `sim_switch_supported` at the top level of the
  `signal` RPC result. The **status** RPC nests that same object under `lte`,
  where `00_wayne.js` correctly reads it. There is no `status` property enclosing
  the raw status RPC result; the include's load/render wrapper is local JS only.

This fix checks local `qmicli --help-uim` for both Get Card Status and Change
Provisioning Session, plus presence of the MM data controller. These reads
perform no modem operation. Both status producers fail closed with “backend not
present” if the requirements are absent. The confirmed action repeats the
check **before querying the modem or disconnecting the bearer**. Presence of CLI
options means the userspace path exists, not that the modem accepts it. The
existing setter/readback still determines success; no slot/DDS fallback is added.

Home now displays the unavailable reason inline, not just on a disabled button's
hover title. Radio refresh now rebuilds the reason when capabilities or reason
change even if the inventory is unchanged. Neither stale data nor permission
denial is converted into backend support.

### What an image genuinely lacking the mechanism needs

Ship a qmicli/libqmi with UIM Change Provisioning Session (`0x0038`) over the
existing QRTR transport, the dynamic card-status/AID parser, the confirmed rpcd
handler and the MM bearer disconnect/reconnect controller together. Coordinate
exclusive modem writes, verify primary-GW mapping and reacquired MM SIM identity,
then qualify registration and data traffic **both directions** on that exact
image in a separately authorized maintenance window. Physical-slot mapping
(`0x0046`/`0x0047`, MM SetPrimarySimSlot) is different and its historical
NotSupported result does not disprove provisioning. If primary-GW migration is
insufficient on another modem image, a separately implemented and qualified
logical-subscription/default-data (e.g. DSD DDS) path with MM integration would
be required. Do not invoke the boot-only `wayne-uim-activate` as a switch: it
hardcodes slot 1 and a historical AID (`tools/wayne-uim-activate.c`). No generic
“set-data-slot” command or working DDS implementation is invented here.

## Bluetooth: ambiguous label, not a pairing implementation

`00_wayne.js` sent action `bluetooth` to `dashboard.uc control()`, whose
`set_bluetooth()` writes the Bluetooth rfkill device's `/soft` field and reads
it back. It does **not** change cellular transmit power, scan, pair, trust a
peer or configure a Bluetooth profile. There is no pairing action on that path.
The button is now labelled **Bluetooth radio power**. Confirmation and help text
remain explicit that it does not pair devices. Real pairing would require a
separate BlueZ service/adapter, authenticated agent, peer selection and bounded
pair/trust/profile operations; adding that is deliberately out of scope.

Radio power toggles being temporary across reboot remains separately tracked as
`t_7e688900`. No boot policy, auto-off timer or persistence behavior changes here.

## Verification

`test-radio-actions.cjs` exercises the production capability parser and Home
control tree without RPC. `test-wayne-radio.cjs` covers boolean access, denied
and stale controls, and capability/reason refresh. The real ucode backend fixture
checks missing qmicli provisioning support and missing MM controller; a confirmed
SIM action with missing backend must not disconnect data or query the modem.
Packaging tests check installed dashboard bytes and narrow ACLs. The dedicated
`Wayne radio offline regressions` workflow builds only its pinned host ucode test
runtime **in CI**, then runs these tests. Green is offline evidence, not a ROM
boot, pairing or live SIM-switch qualification.

The initial CI run (`48194751523`) passed UI and native radio parsers but found a
pre-existing metrics-only issue: `metrics()` uses `/\x00/g`, rejected by native
ucode as “Regular expression must not contain NUL”. The full dashboard fixture
is retained unchanged in scope and remains a known failing check with this
runtime. The radio CI explicitly selects packaging plus a new radio-action
fixture that executes the same production definitions and all radio/power
assertions, without calling metrics. This is a targeted radio gate, not a claim
that the full dashboard metrics suite or ROM-build workflow is green.
