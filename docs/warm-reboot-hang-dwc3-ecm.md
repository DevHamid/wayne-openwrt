# Wayne warm reboot: DWC3, composite gadget and ECM source analysis

## Result and evidence limit

**The warm-only root cause is not proven.** Source inspection identifies a concrete ECM error-handling defect and several ways for ACM enumeration to coexist with unusable ECM, but no observed register value, USB control trace or blocked stack selects one of them. In particular, **“DWC3 never resets on the new boot” is contradicted by the vendor initialization sequence.** A retained endpoint/PHY/session problem remains plausible despite those resets; claiming a specific stale RUN bit would go beyond the evidence.

The most targeted proposal is [warm-reboot-hang-dwc3-ecm.patch](warm-reboot-hang-dwc3-ecm.patch): check the previously ignored ECM notification-endpoint enable result, report data-endpoint activation failures, and log the interface/alternate-setting transitions. It is a small **diagnostic/correctness patch, not a verified warm-reboot repair**. An independent, Wayne-only [hard-reset workaround](warm-reboot-hang-wayne-hard-reset-workaround.patch) removes the forced-warm property for this board. That avoids the suspect reset class for ordinary reboots; it does not repair warm reboot and sacrifices ordinary-reboot ramoops retention.

The earlier `warm-reboot-hang-rootcause.md` IPA-first ranking is superseded for this investigation: the supplied device experiment already built, flashed and tested the IPA-v2 cleanup notifier and it did **not** restore ECM. No repeat IPA experiment is proposed.

### Source identity and scope

* Kernel: `DevHamid/LKGeek_sdm660`, `feat/le9uo-switch-zstd`, pinned to **`a6b1b95e5a79e8f434bbd93f595b9af75fb7b992`**, the branch tip retrieved during this investigation. Its subject is `ipa: clean Q6 IPA state on system reboot to survive warm reset`.
* OpenWrt: `DevHamid/wayne-openwrt`, remote HEAD **`6a1879ebe3c0c43f6693b486737e09964cd552bd`**. The helper, system bootstrap and S95 service were fetched at that SHA and their SHA256 values match the corresponding local files.
* The existing kernel directory is a sparse, shallow checkout on a different debug branch, not the requested live tip. It was used only for available history/tree metadata. Runtime source and patch bases were read from the GitHub Contents API at the pinned SHA, not inferred from that checkout.
* Source snapshot and host-only verification inputs: `/opt/data/profiles/shifu/cache/scratch/wayne-warm-usb-source/`. Scratch files are not durable deliverables.
* All kernel `file:line` references below refer to the pinned kernel; overlay references refer to the pinned OpenWrt revision. Pinned source URL prefixes are [kernel](https://github.com/DevHamid/LKGeek_sdm660/tree/a6b1b95e5a79e8f434bbd93f595b9af75fb7b992) and [OpenWrt](https://github.com/DevHamid/wayne-openwrt/tree/6a1879ebe3c0c43f6693b486737e09964cd552bd).
* The five requested tracks were bounded to their relevant source paths, call sites and baseline deltas. No device was contacted; no USB host was queried; no kernel was built, flashed or rebooted; no commit or push was made.

### Accepted observations, not new measurements

Warm reboot reaches the new kernel and the host has `/dev/ttyACM0`, but ECM remains DOWN and SSH times out at T+130 s; cold boot works. The DT forces PMIC warm reset. The IPA cleanup experiment failed. These are supplied observations, not independently reproduced here.

“DOWN” needs careful interpretation: an absent netdevice, administrative `IFF_UP=0`, gadget-side carrier off, host-side carrier off, and an IP/DHCP/SSH failure are different failure points. Neither a tty node nor an SSH timeout identifies which one occurred. A tty node also does not prove serial I/O succeeds. The analysis below does not silently promote these observations into working ACM traffic or a known ECM alternate setting.

## 1. DWC3 warm-state and reset audit

### Actual hardware ownership

`arch/arm64/boot/dts/vendor/qcom/sdm660-common.dtsi:132-199` defines the MSM glue at `ssusb@a800000`, its GDSC/clocks, `GCC_USB_30_BCR` reset named `core_reset`, and the child `dwc3@a800000` (`snps,dwc3`, OTG). The reset belongs to the **parent glue**, not a child reset property. The child becomes the `a800000.dwc3` UDC. The Wayne DTS includes the common platform and board overrides at `arch/arm64/boot/dts/vendor/qcom/sdm660-mtp-wayne.dts:16-18,33`.

The generic child's optional shared reset at `drivers/usb/dwc3/core.c:1513-1543` is therefore not a reason to conclude that no hardware block reset occurs: the MSM parent owns the relevant reset separately.

### New-boot sequence: a real reset exists

1. The child probe allocates endpoints and publishes the UDC through `dwc3_gadget_init()` / `usb_add_gadget_udc()` (`drivers/usb/dwc3/core.c:1570-1577`; `drivers/usb/dwc3/gadget.c:4412-4423`). It does **not** call `dwc3_core_init()` inline at this point. This vendor tree differs materially from a generic upstream probe outline.
2. The MSM probe deliberately initializes software as power-collapsed: `lpm_flags = MDWC3_POWER_COLLAPSE | MDWC3_SS_PHY_SUSPEND`, `in_lpm = 1`. Its comment says clocks/regulators are deferred until first runtime resume to avoid disturbing charger line state (`drivers/usb/dwc3/dwc3-msm.c:4032-4040`).
3. The OTG state machine resumes the parent before peripheral start (`drivers/usb/dwc3/dwc3-msm.c:4708-4764`). In `dwc3_msm_resume()`, the initial power-collapse flag selects GDSC enable and **assert/deassert of `core_reset`**, with the vendor delay (`:2767-2781`).
4. The same resume calls `dwc3_msm_power_collapse_por()` before clearing the collapse flag (`drivers/usb/dwc3/dwc3-msm.c:2850-2859`). POR calls `dwc3_core_init()` (`:2249-2272`). Core initialization calls `dwc3_core_soft_reset()` (`drivers/usb/dwc3/core.c:939-964`), which resets/initializes PHYs, sets `DCTL.CSFTRST`, and polls for completion (`:196-273`).
5. `dwc3_otg_start_peripheral()` does a **DBM-only** reset and sets peripheral role before `usb_gadget_vbus_connect()` (`drivers/usb/dwc3/dwc3-msm.c:4513-4545`). That is not the only reset on the boot path: the parent resume reset above precedes it.
6. A non-deferred gadget pull-up additionally calls `dwc3_device_core_soft_reset()` before `dwc3_gadget_run_stop_util()` (`drivers/usb/dwc3/gadget.c:2454-2474,2504-2528`). This helper polls device soft reset and waits for PHY synchronization (`:2250-2281`).

**Consequence:** there is no source basis for adding an unconditional full core reset to every peripheral start merely because that function currently resets only DBM. Such a change would duplicate an existing first-resume reset and might destroy already-established endpoint/event state during later role transitions.

### RUN state, endpoint resources and retained-state assumptions

`drivers/usb/dwc3/gadget.c:2286-2375` programs RUN_STOP, stops active transfers on disconnect, acknowledges pending events and polls `DSTS.DEVCTRLHLT`. Its normal start path sets up event buffers and starts EP0. The transfer-resource design explicitly assumes resource assignments persist only until core reset/hibernation and initializes them from EP0 (`:600-657`). `SET_CONFIGURATION` resets non-EP0 TX FIFO allocation when resizing is enabled (`drivers/usb/dwc3/ep0.c:662-699`). Endpoint enabling then configures the individual endpoint (`drivers/usb/dwc3/gadget.c:746-769`).

Those are reinitialization mechanisms, not evidence of a captured stale RUN bit. Both soft-reset helpers read-modify-write DCTL when asserting CSFTRST; neither first explicitly clears RUN_STOP (`drivers/usb/dwc3/core.c:247-257`; `drivers/usb/dwc3/gadget.c:2255-2265`). That is an inspection point if hardware captures show an inherited running core, **not proof that CSFTRST leaves it running**, and it must be weighed against the parent block reset. No undocumented register sequence is proposed.

`dwc3_core_exit()` shuts down PHYs, clocks and the optional child reset (`drivers/usb/dwc3/core.c:685-702`). Generic suspend/resume code has corresponding teardown/reinit (`:1680-1752`), but child probe selects `pm_runtime_no_callbacks()` (`:1549-1557`); active vendor parent PM behavior is the important path here. Neither platform-driver initializer supplies `.shutdown` (`drivers/usb/dwc3/core.c:1976-1986`; `drivers/usb/dwc3/dwc3-msm.c:4994-5003`). This absence is a teardown risk, not proof that adding a shutdown callback fixes the next boot or that no other layer disconnects the gadget.

### Concrete error-propagation gaps, not yet observed failures

* `dwc3_msm_power_collapse_por()` logs a failed `dwc3_core_init()` but returns `void`; resume continues, clears the collapse flag, marks the controller out of LPM and eventually returns zero (`drivers/usb/dwc3/dwc3-msm.c:2269-2272,2850-2859,2899-2902`).
* `dwc3_gadget_pullup()` ignores `dwc3_device_core_soft_reset()`'s return (`drivers/usb/dwc3/gadget.c:2512-2513`).
* `dwc3_gadget_run_stop()` ignores `__dwc3_gadget_start()`'s result (`drivers/usb/dwc3/gadget.c:2302-2303`).

A reset/EP0 setup failure can therefore be obscured by later progress. These gaps merit observation, but initial controller failure alone explains a **freshly functioning composite ACM** less well than an ECM-specific later endpoint or notification failure. Converting parent PM error handling is not a tiny safe fix: it needs correct clock/regulator/IRQ unwind, so it is not bundled into the ECM patch.

## 2. ECM registration, alternate settings and Ethernet state

The implementation in this tree is `drivers/usb/gadget/function/f_ecm.c`, not `drivers/usb/function/f_ecm.c`. The shared Ethernet framework is `drivers/usb/gadget/function/u_ether.c`; the legacy combined gadget is `drivers/usb/gadget/legacy/ether.c`, not a separate active `ecm.c` configfs driver.

### Bind is not activation

`ecm_bind()` registers the gadget netdevice (`drivers/usb/gadget/function/f_ecm.c:705-713`), allocates the control/data interface numbers and the bulk-IN, bulk-OUT and interrupt-notification endpoints (`:726-765`), then assigns descriptors (`:793-811`). `gether_register_netdev()` initially sets carrier **off** (`drivers/usb/gadget/function/u_ether.c:838-864`). Thus `usb0` can exist before the host configures or activates data transfer.

ECM data alt 0 deliberately has zero endpoints; alt 1 has two (`drivers/usb/gadget/function/f_ecm.c:158-179`). Composite `SET_CONFIGURATION` calls each interface's `set_alt(..., 0)` (`drivers/usb/gadget/composite.c:976-1015`). It does **not** activate ECM bulk data. The host must subsequently issue `SET_INTERFACE` for the ECM data interface, alt 1, which composite dispatches at `:1926-1953`.

Exact data-enable chain:

```text
DWC3 EP0 -> gadget setup -> composite_setup(SET_INTERFACE)
  -> ecm_set_alt(data_id, 1)
  -> config_ep_by_speed(IN and OUT)
  -> gether_connect()
  -> usb_ep_enable(IN), usb_ep_enable(OUT), alloc_requests()
  -> port_usb installed; open/close callback selected by netif_running()
  -> netif_carrier_on(gadget usb0)
  -> eth_start() only if gadget netdevice is administratively open
```

Citations: `drivers/usb/dwc3/ep0.c:637-644`; `drivers/usb/gadget/composite.c:1926-1953`; `drivers/usb/gadget/function/f_ecm.c:533-606`; `drivers/usb/gadget/function/u_ether.c:1046-1110`.

Bulk endpoint enable/allocation failure returns an error before gadget carrier-on. Errors can include endpoint command failure or allocation failure; source alone does not say which happened. DWC3 already logs endpoint command timeouts and requests session restart (`drivers/usb/dwc3/gadget.c:448-495`).

### A second gate: CDC carrier notifications

ECM host carrier is not equivalent to gadget carrier. `gether_connect()` calls `ecm_open()` or `ecm_close()` according to `netif_running()`; those set `ecm->is_open` and request notification (`drivers/usb/gadget/function/u_ether.c:1085-1098`; `drivers/usb/gadget/function/f_ecm.c:658-675`). A later gadget-side `ip link set usb0 up` reaches `eth_open()` and the open callback (`drivers/usb/gadget/function/u_ether.c:596-611`).

`ecm_do_notify()` encodes `is_open` as CDC `NETWORK_CONNECTION` and queues it on the interrupt endpoint (`drivers/usb/gadget/function/f_ecm.c:375-429`). Queueing failure only produces a debug message; an in-flight request suppresses another notification until completion (`:383-385,424-429,443-465`). Consequently:

* Gadget `usb0` still administratively down can report connection=false even if data alt 1 succeeded.
* A dead notification endpoint can leave the host without a connection=true event despite enabled ECM bulk endpoints.
* A lost interrupt-request completion could hold `notify_count` nonzero within this boot; this is a hypothesis requiring request/event evidence, not a found warm-persistent C variable.

The **concrete defect** is `usb_ep_enable(ecm->notify)` with its result discarded at `drivers/usb/gadget/function/f_ecm.c:543-550`. Unlike the bulk-enable results, failure here does not fail `ecm_set_alt()`. Composite can therefore acknowledge successful configuration while ECM notification delivery is impossible. The supplied primary patch propagates that error instead of pretending success. It does not claim to repair the controller failure that might trigger it.

For Linux host reference behavior, this same source revision's `drivers/net/usb/cdc_ether.c:421-424` maps NETWORK_CONNECTION into link-change handling. `drivers/net/usb/usbnet.c:93-152` chooses the bulk-capable alternate setting and calls `usb_set_interface()`; `:907-915` starts interrupt status handling during netdevice open. These files explain the protocol, **not the deployed host kernel**, which was not inspected.

### No surviving ECM software object found

The ECM options are newly `kzalloc()`ed on configfs instance creation and the function is newly `kzalloc()`ed on allocation (`drivers/usb/gadget/function/f_ecm.c:871-885,922-946`). That initializes `bound`, `is_open`, `notify_state` and `notify_count` for the new boot. Preserved physical DRAM is not equivalent to preserving the previous kernel's live heap objects or configfs tree.

Same-kernel disable disconnects bulk endpoints, clears descriptors and disables notify (`drivers/usb/gadget/function/f_ecm.c:620-636`); notification shutdown completion resets the counter/state (`:449-457`); unbind dequeues outstanding notification work (`:905-919`). `gether_disconnect()` turns carrier off and discards link pointers/request state (`drivers/usb/gadget/function/u_ether.c:1126-1177`). No source evidence supports a previous boot's `ecm_opts->bound` or `notify_count` simply surviving into a new function instance.

## 3. Configfs registration and OpenWrt timing

Writing `g1/UDC` takes the gadget lock and calls `usb_gadget_probe_driver()` (`drivers/usb/gadget/configfs.c:313-354`). UDC core takes `udc_lock`, calls composite bind, then UDC start, then connect-control (`drivers/usb/gadget/udc/core.c:1381-1455`). Configfs binds all functions in sequence and rolls back on a failed function bind (`drivers/usb/gadget/configfs.c:1385-1436`). Endpoint autoconfiguration is reset on bind/unbind (`:1421-1429,1510-1517`).

Therefore a current, correctly constructed ACM+ECM gadget cannot normally finish host enumeration while its **initial synchronous ECM bind is still blocked**. `ecm_bind()` netdevice registration precedes hardware connect. A hang later in activation/notification or post-bind shell work fits better. Alternative explanations would require a partial gadget construction, a stale host observation, or another gadget image; none is established here.

There is an intentional readiness split: UDC visibility precedes active hardware resume. The DWC3 `udc_start` callback only stores `gadget_driver`, explicitly deferring device initialization until device mode is active (`drivers/usb/dwc3/gadget.c:2756-2787`); pull-up defers if VBUS or the driver is absent (`:2461-2473`), and the later VBUS-session callback runs the state machine (`:2630-2652`). This is a designed handshake, **not on its own a discovered early-bind race**. Parent/child probes are marked synchronous (`drivers/usb/dwc3/core.c:1984`; `drivers/usb/dwc3/dwc3-msm.c:5001`), although OTG work remains asynchronous.

### Actual script ordering

* `overlay-system/init:18-49` mounts essential filesystems and runs `usb_gadget_up` **synchronously**, before locating/mounting the real system partition (`:55-75`). The comment records an earlier background-helper/switch-root failure, but the current code is foreground. Do not propose fixing an already-removed `&`.
* `overlay-common/usb-gadget.sh:35-47` waits for a UDC node, up to 60 seconds; it does not poll PHY-ready or host-configured state.
* The helper creates ACM and ECM and links both into the **same `configs/c.1`** (`overlay-common/usb-gadget.sh:61-85`) before the single UDC write (`:87-95`).
* After binding it waits for `/dev/ttyGS0` and `usb0`, then calls `usb0_link_up` (`overlay-common/usb-gadget.sh:97-104`). That function administratively opens `usb0` and assigns its static address (`:17-21`). Administrative opening and successful host carrier notification remain essential.
* The already-bound fast path also calls `usb0_link_up` (`overlay-common/usb-gadget.sh:49-58`). The persistent-root service is `START=95`; it calls the same helper, opens `usb0`, and establishes UCI/IP/DHCP/Dropbear configuration (`overlay-openwrt/usb-gadget.init:16-18,64-87`).

This explains why ACM can appear **before real-root OpenWrt `/sbin/init` and SSH**. ACM presence does not establish that the early helper completed its post-bind network work or that the system reached the real init. A literal failure before any userspace executes would need a different gadget-creation source; this configfs helper itself runs in bootstrap userspace.

Secondary script weaknesses, not demonstrated root causes: the builder does not fail on every mkdir/symlink/attribute error; network commands are best-effort; the `if ! echo ...` failure log prints the negated condition's `$?`, not the underlying write errno (`overlay-common/usb-gadget.sh:19-20,75-89`). S95's advertised “rebuild” simply calls the idempotent helper again and does not explicitly unbind an existing gadget (`overlay-openwrt/usb-gadget.init:75-80`; helper `:49-58`). None is a proven warm-only regression, and no overlay code is changed here.

## 4. What ACM-present / ECM-DOWN really narrows

It lowers the probability of a wholly dead DWC3 core and, for a fresh enumeration of this composite configuration, of an initial configfs bind that never returned. It **does not clear** DWC3: ACM and ECM use different bulk and notification endpoints, and ECM alone needs a non-default data alternate setting plus CDC carrier notifications. EP0 request handling, a later ECM endpoint command, its interrupt endpoint, or a PM transition can fail while ACM's registered tty remains visible.

The decisive split is:

1. No ECM function/interface in descriptors: construction/descriptor problem, not an ECM alt-1 failure.
2. ECM descriptors present, no successful data `SET_INTERFACE(1)`: host selection or EP0/control path.
3. `ecm_set_alt(data,1)` entered but fails: speed configuration, bulk endpoint enable or request allocation.
4. Data activation succeeds and gadget carrier is on, but host carrier is off: gadget administrative-open state, CDC notification path, or host status/open state.
5. Both carriers are on: move outside USB activation to IP/DHCP/firewall/SSH or a later bulk datapath failure.

A failure at one stage must not be diagnosed from evidence for another.

## 5. History versus a comparison baseline

The available baseline is remote `adios-wayne`, **`f6721685969a5ee5210ff8630821d9441a6e5be0`**. It is a comparison baseline from the existing project history, **not a newly verified known-good warm-boot image**. The branches diverge; their merge base is `33647babe2a652c201fb9f87639363ef7cf28cf2`. GitHub reports 41 head-side commits. Its compare endpoint stops the file listing at 300, so absence from that list was not used as proof.

Read-only local history (`git log origin/adios-wayne..origin/feat/le9uo-switch-zstd -- drivers/usb/dwc3 drivers/usb/gadget`) exposes `8b2c4bf7c7de` (CIP merge) and `76bad896eeb8` (MIDI conflict resolution). Local remote-tracking refs are older than live HEAD. To cover that limitation and the API cap, **exact Contents API blob identities** were compared between the live pinned target and the baseline:

| Scope | Exact baseline/target result |
| --- | --- |
| `drivers/usb/dwc3/` | All returned directory-entry names and SHAs identical, including core, gadget, EP0 and MSM glue |
| `drivers/usb/gadget/function/f_ecm.c` | Identical, `ffe2486fce71c95956a21b2c921cf84a247ada02` |
| `drivers/usb/gadget/function/u_ether.c` | Identical, `3d71ed861a84b71817696df8cefc173e3e13e7ac` |
| `drivers/usb/gadget/configfs.c` | Identical, `7e89dd17b28943b30eae0006dcf56085534a5741` |
| `drivers/usb/gadget/udc/core.c` | Identical, `6670ec63d064c8161f6a4a90d48b4c1b35eb3f97` |
| `drivers/usb/gadget/composite.c` | One small net difference: `list_first_entry` becomes `list_first_entry_or_null`, with formatting, in GET_DESCRIPTOR / `USB_DT_OTG` (`:1869-1882`) |

That composite change guards an empty configuration list; it does not change SET_CONFIGURATION, SET_INTERFACE, ECM bulk enable or notifications. With this constructed nonempty configuration, no source-supported warm-only mechanism follows from it.

Older history includes ECM atomic notification tracking (`e3ed79d11b27`) and DWC3 descriptor-request fix/revert (`1598b7cb7ab9` / `709389d2c9aa`). They are not new net changes between these endpoints. Their age or subject alone is not a reason to revert them.

The relevant exposure change is **`d18a6a47de6a`**, adding the forced-warm property and its ramoops-retention comment (`arch/arm64/boot/dts/vendor/qcom/sdm660.dtsi:511-522`). Reset selection is explicit in `drivers/power/reset/msm-poweroff.c:482-500`: forcing warm bypasses the ordinary hard-reset choice. This changes reset conditions without changing DWC3/ECM implementation. It is a plausible trigger exposing an old platform/driver/host interaction, not proof of a newly introduced ECM-code regression. The last kernel commit, `a6b1b95e5a79`, is the failed IPA experiment supplied in the brief, not evidence that IPA remains the leading cause.

## Ranked hypotheses and refuting observations

These weights are rough investigation priorities, not measured probabilities; controller, host and notification mechanisms can overlap. Confidence in any exact root cause remains **low**.

| Priority | Hypothesis and source support | Single observation that would substantially refute it |
| --- | --- | --- |
| 1 — about 45%, low-to-moderate | DWC3/PHY/PM session or individual endpoint state after warm reset breaks ECM endpoint setup or notification transfer. Partial ACM success is compatible; ignored reset/notification errors can hide it. Existing block/device resets are substantial counterevidence to the simplest retained-RUN story. | Successful ECM alt 1, both bulk endpoints transferring and repeated successful connection=true notification completion, with no intervening DWC3/PM errors on the failed boot. Read at `ecm_set_alt`, `gether_connect`, `ecm_notify_complete`, and DWC3 command/event trace. |
| 2 — about 30%, low | Host ECM probe/alternate-setting selection or host status/open state fails after the warm USB session transition. ACM is separately probed and does not establish host ECM success. | A host control trace shows successful data SET_INTERFACE(1), host ECM interface open, and received connection=true. Inspect the actual host's trace/version, not the reference source alone. |
| 3 — about 20%, low | Early bootstrap reaches gadget bind but never finishes opening gadget `usb0` or reaching real-root init; ECM stays administratively closed or reports connection=false. The helper opens networking only after bind. | Failed-boot gadget state shows `IFF_UP`, `netif_running=1`, `ecm->is_open=1` and helper END/real-init progression. Read early helper log and netdevice/function state. |
| 4 — about 5%, low | Configfs-to-OTG readiness handshake fails on warm boot. UDC is published before full hardware resume, but driver deferral and serialization are intended to handle it. | Fresh enumeration plus completion of configfs bind, parent initial resume/reset, VBUS activation and pull-up before the ECM-only failure. Read bind/PM/VBUS trace ordering. |

The already-tested IPA-v2 notifier is excluded as the primary proposed fix. Merely finding missing reboot cleanup elsewhere is not a new causal result.

## Minimal patch proposals and reversibility

### A. ECM failure signal and correctness: primary proposal

`warm-reboot-hang-dwc3-ecm.patch` changes only `drivers/usb/gadget/function/f_ecm.c`:

* logs entry to `ecm_set_alt` at info level, including interface and alt;
* checks notification-endpoint enable and returns its actual negative errno;
* reports `gether_connect()` failure at error level;
* reports successful data activation with gadget netdevice running/carrier state.

Successful endpoint operation keeps the same control/data sequence. No register writes, new delays, allocations, retries, warm-reset selection changes or endpoint-order changes are introduced. A failed notification enable now correctly fails configuration instead of advertising success; that may cause the **whole composite configuration to fail**, including ACM, on the failing boot. This is intentional failure exposure, and is why the patch is not advertised as guaranteed to preserve serial rescue during the fault. Revert the single patch to restore the previous behavior.

What it establishes in a future authorized run: whether data alt 1 is reached, whether a notification-enable error was hidden, and whether bulk connect succeeds. It does not fully trace notification queue/completion; if successful activation still leaves host carrier off, use the existing notification debug points and host trace before adding another reset workaround. Early logs must be retained through a usable logging path; log preparation is not log capture.

### B. Independent ordinary-reboot workaround, not a warm fix

`warm-reboot-hang-wayne-hard-reset-workaround.patch` adds a Wayne-only `&soc` override after the board include, deleting `qcom,force-warm-reboot` from `restart@10ac000`. It does not remove the property globally from SDM660 boards. Ordinary restart then follows the existing hard-reset branch when `need_warm_reset`, download/panic conditions and explicit restart commands do not require warm reset (`drivers/power/reset/msm-poweroff.c:482-505`).

This is a defensible availability fallback given the supplied successful cold boots, not proof that every PMIC hard reset is electrically identical to a full cold power cycle. Panic/download/command-driven warm cases can remain affected. It loses the very ordinary-reboot DRAM/ramoops preservation that motivated the property. Apply **instead of** a warm-path investigation if availability is the priority; do not combine it with A and claim A fixed warm reboot. Revert this independent patch to restore the property inheritance.

### Verification and next evidence boundary

The verification scope is source-only: unified-diff applicability against the pinned API snapshot, kernel checkpatch, and a host-compiled fault-injection harness executing the **exact extracted `ecm_set_alt()` bodies** before/after the proposal. The harness replaces USB/network operations with stubs; it can verify propagation/branch behavior, not USB timing, real endpoint resets, ARM64 compilation or device recovery. The unchanged kernel working tree and the pre-existing unrelated OpenWrt submodule modification are kept separate from these new documentation artifacts.

Observed verification results for this proposal:

* Both unified diffs passed `git apply --check` against the pinned source snapshot; neither was applied to the kernel checkout.
* Kernel `scripts/checkpatch.pl --no-tree --no-signoff` reported **0 errors, 0 warnings** for each proposal (36 primary-patch lines and 10 workaround lines checked). Its optional `spelling.txt` and `const_structs.checkpatch` data files were absent from the partial snapshot, so those two optional checks were unavailable.
* Both exact-function harnesses compiled with host `cc -std=gnu11 -Wall -Wextra -Werror`. Each passed **9** injected branch/error checks. Original source returned success on injected notification-enable `-EIO`; proposed source returned `-EIO`. This demonstrates the error-propagation defect, not the physical warm-boot trigger.
* Full `file:line` citations were range-checked against 18 referenced source paths; both report patch links resolve. The test harness bodies were checked against the complete source-extracted functions.
* The kernel checkout remains clean. OpenWrt has only these three new documentation/proposal artifacts in addition to the pre-existing `modem/registry/mapper/source` submodule modification, which was not changed here.
* No full kernel/ARM64 build or DT compilation was performed; `dtc` was not available locally. Patch applicability, checkpatch and host stub execution must not be called device verification.

No warm fix is accepted from these checks. A future hardware decision needs actual failed-boot stage evidence, followed by repeated warm/cold controls on one isolated change; those actions were explicitly outside this task. If KGDB/JTAG and matching `vmlinux` are already available, an executor can use a GDB DAP adapter to stop at `ecm_set_alt`, `gether_connect`, `dwc3_send_gadget_ep_cmd` and `ecm_notify_complete`, read interface/alt, endpoint flags, command status, `notify_count`, `is_open` and netdevice flags, and inspect the calling IRQ/workqueue stack. Avoid hardware-register watchpoints or intrusive register reads without a platform-safe plan. Otherwise retained trace/logs plus a host control trace are the practical fallback; neither was captured here.
