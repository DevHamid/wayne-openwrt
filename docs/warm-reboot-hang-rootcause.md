# Wayne warm-reboot hang: root-cause analysis

## Scope and conclusion

This is source analysis of the vendor Linux 4.19.325 tree at
`origin/feat/le9uo-switch-zstd` (`73d29d4a8083`). No device, reboot, flash, or
kernel build was used.

**Conclusion: the root cause is not proven from source alone. The strongest
hypothesis is stale IPA/Q6/BAM state surviving the forced PMIC warm reset, with
IPA's next boot/reprobe entering a bad or blocked state.** The warm reset keeps
DRAM and more peripheral state alive by design; the normal modem SSR cleanup
path is not a system-reboot path. The primary candidate is therefore the
IPA/Q6 boundary, not `modem-boot.c`, and not the PS_HOLD write itself.

A minimal candidate patch is supplied in
`docs/warm-reboot-hang-fix.patch`. It registers an early reboot notifier in the
IPA v2 driver and runs the existing `ipa_q6_pre_shutdown_cleanup()` before the
warm reset. This is a **hypothesis test and minimal mitigation proposal**, not
a source-confirmed final fix: it must be validated with retained ramoops logs
and repeated warm/cold controls before release.

## Evidence already established

The following are treated as inputs, not re-litigated:

* `drivers/power/reset/msm-poweroff.c:471-500` computes the reset mode. The DT
  property is read at `:667-668`, and the Wayne DT sets it at
  `arch/arm64/boot/dts/vendor/qcom/sdm660.dtsi:513-522`. Therefore ordinary
  reboots select `PON_POWER_OFF_WARM_RESET` at `:497-498`, while a recovery
  hard reset is a useful cold-reset control.
* `drivers/power/reset/msm-poweroff.c:570-585` calls the SCM
  `SCM_IO_DEASSERT_PS_HOLD` operation when available and then falls back to a
  direct zero write. `do_msm_restart()` calls `msm_restart_prepare()` and then
  `deassert_ps_hold()` at `:587-602`; it does not contain a peripheral-specific
  warm-reset sequence.
* Warm boot reaches the kernel and enumerates the USB gadget/ACM function, but
  the ECM interface does not become usable and SSH does not return. Cold boot
  and a hard-reset recovery boot succeed. This places the failure downstream
  of reset selection and is consistent with a peripheral/remote-subsystem
  reinitialization failure rather than a total CPU reset failure.
* The failure predates OpenWrt and was observed on Android, which lowers the
  probability of an OpenWrt init-script-only cause.

The previous `modem-boot.c` patch is intentionally excluded. That file is
`CONFIG_QCOM_MODEM_BOOT=m` and is a user-requested diagnostic control module;
its optional reboot notifier cannot explain a failure on every default reboot
unless it was explicitly loaded and owned the modem reference. No source
finding here depends on that module.

## 1. PS_HOLD/SCM path: largely cleared as the primary cause

Relevant code:

* `drivers/power/reset/msm-poweroff.c:471-500` chooses warm versus hard PON
  reset and logs when `force_warm_reboot` is active.
* `drivers/power/reset/msm-poweroff.c:554-560` flushes the CPU cache after
  programming the restart reason.
* `drivers/power/reset/msm-poweroff.c:570-585` invokes the secure
  `SCM_IO_DEASSERT_PS_HOLD` call, then writes zero to the mapped PS_HOLD
  register if the call returns.
* `drivers/power/reset/msm-poweroff.c:587-605` performs the restart sequence;
  after PS_HOLD deassertion it only sleeps, so a return from the SCM call is
  not interpreted as a successful reset.

**Confirmed:** this code intentionally requests a PMIC warm reset and does not
perform a cold-style peripheral power cycle. That explains why warm boot can
expose retained state, but it is not evidence that `deassert_ps_hold()` wedges
USB or IPA. If PS_HOLD/SCM itself were the primary fault, the expected symptom
would be failure to reach the new kernel. The observed kernel start and ACM
enumeration show that the reset request completes far enough for the AP and
USB stack to run.

**Residual possibility:** a secure/PMIC warm reset may leave a peripheral rail
or remote subsystem asserted in a state not visible in this tree. This is a
platform fact that source inspection cannot disprove. It is lower-ranked than
the explicit missing software cleanup described below.

**Discriminator:** the first preserved boot log must show whether the new
kernel reaches `IPA Driver initialization started`, `IPA HW initialization
sequence completed`, `IPA driver initialization was successful`, and
`rmnet_ipa started/completed initialization`. A hang before any of those lines
would move suspicion back toward reset/clock/secure firmware; a timeout after
them points into IPA/Q6 or userspace gadget setup.

## 2. IPA/Q6: strongest hypothesis

### 2.1 The normal initialization does reset IPA, but not the whole boundary

`drivers/platform/msm/ipa/ipa_v2/ipa.c` documents the initialization sequence
at `:3818-3850`. The implementation:

* allocates the new software context at `:3869-3889`;
* registers with the MSM bus manager at `:3946-3961`;
* enables IPA clocks, maps the IPA registers, and calls `ipa_init_hw()` at
  `:3970-3997`;
* registers the IPA BAM with SPS at `:4037-4061`;
* creates IPA resource-manager and pipe state through `:4182-4303`.

`drivers/platform/msm/ipa/ipa_v2/ipa_utils.c:809-832` shows that
`ipa_init_hw()` does issue the IPA component software reset, writes the enable
configuration, and verifies the IPA version. That is evidence against the
simple claim that *no* IPA reset occurs on reprobe.

It is not a complete cold-reset equivalent. The code does not reset the modem
Q6 firmware, the remote Q6-side IPA configuration, or every SPS/BAM pipe as a
single atomic operation. The Wayne DT enables IPA v2.6L at
`arch/arm64/boot/dts/vendor/qcom/sdm660.dtsi:1524-1590`, and enables
`qcom,rmnet-ipa` with `qcom,rmnet-ipa-ssr` at `:1593-1600`.

### 2.2 The cleanup exists only on the modem SSR notification path

`drivers/platform/msm/ipa/ipa_v2/rmnet_ipa.c:2343-2410` registers the RMNET
platform driver and implements `ssr_notifier_cb()`:

* `SUBSYS_BEFORE_SHUTDOWN` at `:2370-2385` sends the before-shutdown message,
  marks SSR, calls `ipa_q6_pre_shutdown_cleanup()` at `:2376`, stops the RMNET
  queue, stops QMI work, stops polling, and unregisters the RMNET platform
  driver.
* `SUBSYS_AFTER_SHUTDOWN` at `:2387-2393` calls
  `ipa_q6_post_shutdown_cleanup()`.
* `SUBSYS_AFTER_POWERUP` at `:2394-2400` registers RMNET again.
* `SUBSYS_BEFORE_POWERUP` at `:2402-2409` exits the old QMI service and votes
  the proxy clock.

The source has no matching system reboot notifier in IPA v2, RMNET IPA, or
PIL. A normal warm reboot therefore does not traverse this SSR cleanup before
`msm_restart_prepare()` and PS_HOLD deassertion.

The cleanup itself is deliberately meaningful:

* `drivers/platform/msm/ipa/ipa_v2/ipa.c:2063-2111` disables Q6 HOLB
  monitoring, cleans Q6 tables, disables aggregation, and records a valid Q6
  proxy clock vote.
* `drivers/platform/msm/ipa/ipa_v2/ipa.c:2113-2155` avoids pipe reset when the
  IPA uC is not loaded, otherwise resets every Q6 producer/consumer pipe. It
  also calls `ipa_assert()` on reset failure.
* The tag command used by the cleanup is bounded at
  `drivers/platform/msm/ipa/ipa_v2/ipa.c:2045-2055` with a 150 ms timeout.
  The actual `ipa_tag_process()` can wait for a completion at
  `drivers/platform/msm/ipa/ipa_v2/ipa_utils.c:4646-4674`; a missing IPA/BAM
  response returns `-ETIME` and emits the timeout warning.

This is the most direct source evidence for a warm-only failure mechanism:
there is a detailed Q6/IPA teardown for SSR, but no equivalent teardown for the
system warm-reboot path that intentionally preserves hardware state.

### 2.3 The next boot has several failure/blocking points

`drivers/platform/msm/ipa/ipa_v2/ipa.c:4866-4960` performs probe. It first
delays on bus-manager readiness at `:4875-4903`, then calls `ipa_init()` at
`:4951-4956`. A retained bus/BAM/IPA state could therefore show up as
`fail to register with bus mgr`, `ipa_init failed`, a BAM registration failure,
or a later IPA command timeout.

`drivers/platform/msm/ipa/ipa_v2/rmnet_ipa.c:1992-2160` then initializes the
WWAN side. The relevant order is:

1. require `ipa2_is_ready()` at `:2010-2015`;
2. initialize Q6 shared memory at `:2020-2024`;
3. initialize QMI/default WAN tables at `:2039-2053`;
4. create the RMNET resource and Q6 dependency at `:2087-2126`;
5. register the netdev at `:2138-2159`.

A stale Q6 service, pipe, or IPA resource can prevent this sequence from
finishing or can leave the WWAN netdev unusable while the rest of early USB
userspace proceeds. That matches the observed split symptom better than a
CPU-wide warm-reset failure.

**Status:** strong hypothesis, not confirmed. The source proves the missing
reboot cleanup and the retained-state exposure; it does not prove which
register or completion is stuck on the target.

## 3. USB DWC3/ECM: plausible secondary suspect, not the leading cause

### 3.1 What the USB evidence does establish

The Wayne USB controller is the MSM DWC3 glue node in
`arch/arm64/boot/dts/vendor/qcom/sdm660-common.dtsi:132-190`, with the child
`snps,dwc3` node at `:180-205`. The controller uses the USB GDSC, multiple
clocks, a core reset, and the DBM/BAM block.

The generic DWC3 driver does perform a core/PHY software reset on probe:

* `drivers/usb/dwc3/core.c:192-270` resets and initializes the PHYs and sets
  `DWC3_DCTL_CSFTRST`, waiting up to 1000 microseconds for it to clear.
* `drivers/usb/dwc3/core.c:939-984` calls that reset from core initialization.
* `drivers/usb/dwc3/core.c:685-702` contains the complete core-exit power-off
  sequence, including PHY shutdown, clock disable, and reset assertion, but
  this is a driver-exit path—not a system reboot path.

The MSM glue's peripheral start path is more limited:

* `drivers/usb/dwc3/dwc3-msm.c:2218-2245` has `dwc3_msm_block_reset()`. With
  `core_reset=false`, it resets DBM but deliberately does not assert/deassert
  the DWC3 core reset.
* `drivers/usb/dwc3/dwc3-msm.c:3753-3965` probes the glue and child DWC3.
* `drivers/usb/dwc3/dwc3-msm.c:4510-4550` calls the DBM-only reset when turning
  on the peripheral; the comment explicitly says core reset is not required
  during peripheral start.
* A full MSM power-collapse reset is in
  `drivers/usb/dwc3/dwc3-msm.c:2249-2298`, but it is reached from the PM
  collapse flow, not from the warm reboot notifier path.

Thus a warm reset can leave the DWC3/DBM/PHY session without a normal software
shutdown, even though the new DWC3 child later executes its core soft reset.
This is a real warm-state risk.

### 3.2 Why ECM specifically is not yet a DWC3 root-cause proof

`drivers/usb/gadget/function/f_ecm.c:533-606` shows that ECM only becomes a
network link when the host selects data interface alternate setting 1. The
critical operation is `gether_connect()` at `:578-591`; control-interface
configuration alone does not bring the ECM link up.

ECM binding itself is ordinary at `drivers/usb/gadget/function/f_ecm.c:680-821`:
it registers the netdev at `:705-713`, allocates interface IDs and endpoints at
`:726-765`, and assigns descriptors at `:793-800`. There is no warm-reset
conditional or branch-specific ECM change in this tree.

Therefore ACM enumeration proves that at least the USB device/control path is
alive, but it does not prove that the host sent ECM's `SET_INTERFACE(1)` or
that DWC3 completed that request. The exact discriminator is a log around
`ecm_set_alt`, endpoint enable, and DWC3 setup/command events. Without that
log, DWC3 is a plausible secondary cause or a downstream manifestation of the
same incomplete peripheral reset, not a confirmed ECM bug.

## 4. PIL/modem SSR and WLAN: timeboxed review

### PIL/modem

`drivers/soc/qcom/pil-q6v5-mss.c:146-162` powers the modem with
`pil_boot()`. Its shutdown callback at `:105-143` can send the force-stop bit,
wait for the modem stop acknowledgement, and call `pil_shutdown()`.
`pil_subsys_init()` wires those callbacks into the SSR framework at
`:231-274`.

`drivers/soc/qcom/subsystem_restart.c:730-813` shows that the normal SSR path
notifies clients before shutdown, calls the modem shutdown callback, marks the
subsystem offline, then notifies after shutdown. `:834-925` performs the
corresponding powerup and after-powerup notifications. This explains why the
IPA cleanup is available during modem SSR.

`subsystem_restart_dev()` explicitly rejects a restart request once
`system_state` is `SYSTEM_RESTART` or `SYSTEM_POWER_OFF` at
`drivers/soc/qcom/subsystem_restart.c:1212-1240`. There is no generic system
reboot hook that converts the orderly reboot into this SSR sequence. This
supports the IPA retained-state hypothesis, but does not by itself identify a
PIL hang. The modem path remains a secondary suspect: a modem that remains
running through a warm AP reset could retain the exact Q6 state IPA expects to
tear down.

The optional `drivers/soc/qcom/modem-boot.c` module is not used as an
explanation or patch target here.

### WLAN/ICNSS

The requested source review found no branch commit in the target delta that
changes the IPA v2, DWC3, ECM, PIL, subsystem-restart, or PS_HOLD code. The
WLAN/ICNSS code is therefore timeboxed as a lower-ranked parallel remote-
subsystem state suspect. It could share modem/IPA resources, but it does not
explain the particularly strong USB ACM-present/ECM-not-configured signature
as directly as IPA/Q6 or DWC3.

## 5. Branch-history scan

The comparison base is the remote ref `origin/adios-wayne` (`f6721685969a`),
not a local `adios-wayne` ref. The relevant history in
`origin/adios-wayne..origin/feat/le9uo-switch-zstd` is:

* `8b2c4bf7c7de` — merge of CIP v4.19.325; it changes many upstream files,
  including generic USB gadget files, but does not change `f_ecm.c`, DWC3,
  IPA v2, PIL, subsystem restart, or `msm-poweroff.c`.
* `9f19ce805876` — merge of the Qualcomm SDM660 tag; the IPA changes are under
  `drivers/platform/msm/ipa/ipa_v3`, not the active IPA v2 path shown by the
  SDM660 DT (`CONFIG_IPA=y`).
* `76bad896eeb8` — CIP fixup, including unrelated gadget file cleanup; no
  active ECM/DWC3/IPA-v2/PIL/reset change.
* `d18a6a47de6a` — adds `qcom,force-warm-reboot` to
  `arch/arm64/boot/dts/vendor/qcom/sdm660.dtsi:513-522`. This is the decisive
  behavior change: it makes the previously hard reset path warm on every
  reboot, exposing retained peripheral state. It does not add a corresponding
  peripheral teardown.
* `e12cbb5a2538`, `072397d800c3`, `0765a7241d17`, `62329fca5e22`, and
  `73d29d4a8083` — zram/MGLRU/le9uo/vxlan changes; none touches the suspect
  runtime paths.

The history therefore identifies the force-warm DT change as the exposure
change, not an IPA/DWC3 implementation regression. It also provides no
commit-level reason to blame the CIP USB gadget changes for an ECM-only warm
failure.

## Ranked hypotheses

1. **IPA/Q6/BAM/SPS retained state (strongest; hypothesis, ~0.65).** Warm reset
   preserves state; the IPA v2 reboot path has no Q6 cleanup notifier, while
   the SSR path explicitly does. Predicted log: IPA tag/BAM/QMI/RMNET timeout,
   failed bus/BAM registration, or RMNET probe not reaching its completion
   line.
2. **DWC3/DBM/PHY session not fully torn down (~0.20).** ACM proves only part
   of the gadget path. Predicted log: no host ECM SET_INTERFACE, DWC3 setup or
   endpoint command timeout, `ecm_set_alt` failure, or DBM/DWC3 controller
   error during early gadget configuration.
3. **Modem PIL/Q6 remains alive across AP warm reset (~0.10).** This overlaps
   with #1 and is the likely remote-state enabler rather than an independent
   cause. Predicted log: PIL sees an unexpected modem state, fails to receive
   stop/error-ready, or IPA Q6 service arrival never completes.
4. **PS_HOLD/secure warm-reset peripheral rail behavior (~0.05).** Predicted
   failure before IPA/DWC3 init, or identical failures in a minimal kernel
   with the IPA and modem paths disabled. Current ACM evidence makes this
   lower-ranked.

## Minimal patch proposal

`docs/warm-reboot-hang-fix.patch` adds an early, high-priority reboot notifier
to `drivers/platform/msm/ipa/ipa_v2/ipa.c`. On restart, halt, or poweroff it
calls the existing bounded `ipa_q6_pre_shutdown_cleanup()` before PS_HOLD is
deasserted. It does not alter warm-reset selection, does not touch
`modem-boot.c`, and does not add a new hardware register sequence.

Why this is the smallest defensible candidate:

* it reuses the vendor's existing Q6 cleanup instead of duplicating register
  programming;
* it targets the only explicit gap found between SSR teardown and system
  reboot;
* it leaves cold boot and the normal warm-reset mechanism unchanged;
* it is easy to falsify: the retained ramoops log should show either cleanup
  success followed by a clean warm boot, or a cleanup/tag timeout/assert before
  the reset.

Caveat: the cleanup was designed for `SUBSYS_BEFORE_SHUTDOWN`, not for a reboot
notifier, and the modem may still be active when it runs. If validation shows
that the cleanup races active RMNET/QMI traffic, the next patch must coordinate
modem shutdown and IPA cleanup through a dedicated reboot-safe subsystem API;
do not ship this notifier blindly.

## Confirmation experiment and acceptance rule

Use one instrumented CI image only after choosing the build/flash round. Add
(or enable) narrow, rate-limited messages at:

* `msm_restart_prepare()` entry and `deassert_ps_hold()` return;
* IPA reboot-notifier entry/exit;
* `ipa_q6_pre_shutdown_cleanup()` entry, each cleanup return, and
  `ipa_tag_process()` timeout;
* `ipa_plat_drv_probe()` and `ipa_wwan_probe()` entry/completion;
* DWC3 controller error/reset events and `ecm_set_alt()` entry/return.

Keep the DT warm property enabled for the experiment. Read the next boot's
`console-ramoops-0`/`dmesg-ramoops-*` before any cleanup hook can erase them.
Use the existing hard-reset/recovery boot as the control.

Decision rule:

* **Patch supported:** repeated warm boots show cleanup completion before
  PS_HOLD and the next boot reaches IPA/RMNET completion and host ECM
  `set_alt(1)`, with no SSH loss; the hard-reset control remains good.
* **Patch rejected:** cleanup returns/errors but the next boot still fails, or
  the failure occurs before IPA cleanup/initialization. Then inspect the DWC3
  event and ECM set-alt evidence; do not add more speculative IPA changes.
* **DWC3 confirmed:** host sends ECM configuration but `ecm_set_alt()` or the
  DWC3 endpoint command fails only after warm reset. The minimal next patch is
  a reboot-time DWC3 MSM core/DBM shutdown/reset, not a change to ECM
  descriptors.
* **PS_HOLD/firmware promoted:** the kernel never reaches the first IPA/DWC3
  marker on warm boot while the hard-reset control does. Test the secure/PMIC
  reset behavior with a minimal driver set before changing Linux subsystem
  code.
