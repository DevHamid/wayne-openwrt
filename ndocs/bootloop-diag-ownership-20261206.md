# Wayne DIAG ownership: AP-session lifecycle, not persistent modem ownership

Date: 2026-12-06. Follow-up to `bootloop-diag-starvation-20261205.md` (read first).

## Result and evidence boundary

**The modem task-starvation / SSR / AP panic chain is accepted. A persisted NV/EFS MD-session owner is ruled out by source. The historical conflicting PID has NOT been captured.** It would be dishonest to label an unknown process as the early claimant.

The evidence narrows the ownership problem to the **current AP-kernel lifetime**: a live claimant, an orphaned/inconsistent AP session, or DIAGD's own lifecycle. There are two newly established bugs in the supplied software path:

1. Current `tools/wayne-diagd.c` calls `LSM_DEINIT` immediately after open. On the matched kernel, that does not clear an old session. It schedules removal of **this newly opened client's registration** when a later read consumes `DEINIT_TYPE`.
2. Repeating `SWITCH_LOGGING(MD)` on an already owned peripheral is **not idempotent** in the vendor implementation. Its same-owner branch switches the overlapping bits to USB in the ownership map, while the outer mux request still selects MD. A successful retry can therefore break the map/mux invariant.

An extracted-code host harness reproduced both, plus creation of an MD map entry after the client was removed. Those are source-level sequential reproductions, **not proof that either was the initial failure on the earlier 0507d5f image**. In particular, `LSM_DEINIT` was committed later, in 7d91cc9, and cannot explain a first-switch conflict before any read on the earlier image.

### What was observed on the device today

The bridge was intermittent, but SSH eventually worked. `adb devices` reported serial `ed0cc268` in **recovery**. `adb shell uname -a` reported `4.19.259-Miku-gd0f131`, built October 24, 2022; OpenWrt SSH at 192.168.1.1 timed out. `/sys/fs/pstore` had no entries. This is not the failing OpenWrt kernel, so no ownership conclusion was drawn from recovery's DIAG state. No reboot, modem start, kernel build, flash, mount command, firmware write, or NV/EFS operation was performed.

## Source identity: patch the real tree, not a guessed kernel era

The relevant source is **Linux 4.19.325**, not an unmodified msm-3.10/3.18 driver:

- Kernel repository: `DevHamid/LKGeek_sdm660`.
- Audited ref: `debug/wayne-wlan-sfr-v2` at `d7504033b3ce71586fdeaeb19ceb44cea169456b`.
- Also fetched `adios-wayne` at `f6721685969a5ee5210ff8630821d9441a6e5be0`. `git diff FETCH_HEAD HEAD -- drivers/char/diag` was empty: these two snapshots have identical DIAG sources.
- `drivers/char/diag/diagchar_core.c` blob: `de2a572fc677033842a68be4881e871463d127c5`.
- `diag_masks.c`: `7e65bd9cd77843d05d0fa76d5be8101681dfad56`.
- `diag_dci.c`: `49594e5262e12290513d7e0e4088fde646b7f520`.
- `diagfwd.c`: `a0ee89c2163ab851bbc4cea2f2f9729e31ff3b89`.
- `diagfwd_socket.c`: `be3b34bbad165bd67f4a2ccf40e56d114425d1b5`.
- `diag_memorydevice.c`: `fcfaa42c1c131b1490e24df2dfd7558be6b4aa1b`.

These establish source identity, not the provenance of the kernel currently installed in the OpenWrt boot image; that still needs its artifact manifest / kernel build stamp.

Historical comparison: Google's `android-msm-marlin-3.18-nougat-dr1` has the same RAM-only initialization and asynchronous LSM deinitialization, but a scalar `md_session_map[]` rather than this tree's `[proc][slot]` layout. Older headers/structure sizes must not be copied into this 4.19 tree. The actual 24-byte logging ABI and 16-byte query ABI below are taken from the matched tree, not an msm-3.10 example.

## Ownership: exact grant, use and release mechanism

### Grant

`diagchar_core.c:2753-2760` copies a **24-byte** `struct diag_logging_mode_param_t` from userspace and serializes `diag_switch_logging()` with `diagchar_mutex`.

The correct userspace request remains:

```c
struct {
    uint32_t req_mode, peripheral_mask, pd_mask;
    uint8_t mode_param, diag_id, pd_val, reserved;
    int32_t peripheral, device_mask;
} __attribute__((packed)) mode = {
    .req_mode = 2,              /* MEMORY_DEVICE_MODE: userspace namespace */
    .peripheral_mask = 0x2,     /* DIAG_CON_MPSS */
    .pd_mask = 0,
    .peripheral = -1,
    .device_mask = 1,           /* bit for local AP processor */
};
_Static_assert(sizeof(mode) == 24, "DIAG logging ABI");
```

Do not confuse userspace logging constants with `DIAG_USB_MODE` / `DIAG_MEMORY_DEVICE_MODE` in `diag_mux.h`: those internal mux values are a different namespace. `diag_switch_logging()` translates the public mode and `DIAG_CON_MPSS=2` into internal `1 << PERIPHERAL_MODEM=1`. `DIAG_CON_APSS=1` is not the modem.

`diag_md_session_check()` tests `driver->md_session_mask[proc] & requested_internal_mask`. `diag_md_session_create()` allocates a session, records `current->tgid`, copies masks, and installs the same session pointer in every requested `md_session_map[proc][slot]`, setting the corresponding ownership bits. The only create call found in this DIAG tree is from `diag_md_session_check()`; the set-bit/map writers are in `diagchar_core.c`.

Consequences:

- A failed conflict check is an **AP-local ownership decision**; no modem RPC or EFS read is involved in that decision.
- Mere `/dev/diag` open does not grant MD ownership. It registers the client and initial notifications.
- DCI has a separate client table and mask/transport path. `diag_dci.c` does not create or write this MD-session ownership map. Registering a DCI client alone cannot explain an MD owner.
- A kernel thread forcibly claiming through this API would record that thread's TGID, not DIAGD's; hardcoding a preferred `comm` or bypassing the conflict check is not a safe ownership transfer.

### Use: map and mux must agree

`diag_switch_logging_proc()` subsequently programs the mux and records logging mode/mask. With only the modem in MD, **MULTI mode is expected**, because other peripherals remain assigned to USB. Do not require a global MEMORY_DEVICE_MODE value as the success criterion.

`diag_mux_write()` selects the MD or USB sink per internal peripheral bit. `diag_md_write()` looks up the owner for that peripheral and only wakes the corresponding registered PID. `diag_md_copy_to_user()` again checks ownership before copying its buffers to the caller. A running reader / open fd is not proof that the modem's data is delivered to that reader.

The transport completion is load-bearing: MD copies call the registered `write_done` callback; `diagfwd_write_done()` clears busy buffers, handles core/user-PD buffer relationships and calls `rpmsg_mark_buffers_free()`, then queues more reads. On sockets, `diag_socket_read()` receives and processes QRTR datagrams. A new sink must return these completions, not just return success and leave both receive buffers busy.

There is also a gate before buffer congestion: `diagfwd_mux_open()` opens DATA/CMD forwarding. Merely opening the character device does not do the same thing. The USB sink returns `-ENOTCONN` when disconnected, and the peripheral error path frees/requeues buffers. Thus the existing explanation 'all no-reader failures are necessarily full MD buffers' is too specific: channel-open state, notifications, routing and buffer completion each need observation.

### Release and persistence

`diagchar_close()` -> `diag_remove_client_entry()` -> `diag_close_logging_process(saved_open_pid)` -> `diag_md_session_close(pid)` removes matching map pointers/bits and frees masks/session, then restores the affected mux routing. The close path uses the saved opener PID rather than assuming the releasing task is the opener. Ordinary process death normally closes file references; SIGKILL alone is not evidence that `.release` was skipped. An inherited/duplicated live file reference can delay final release and needs an fd scan.

At every DIAG driver initialization, `diag_md_session_init()` explicitly sets all masks to zero, modes to NONE and every map entry to NULL (`diagchar_core.c:1282-1293`, called from `diagchar_init`). These are allocations in the new Linux kernel's RAM, not modem NV, EFS, SMEM session records or ramoops. Retained modem state may affect its own logging behavior, **but cannot restore this Linux PID/pointer ownership map**. Neither a warm reboot into a newly initialized kernel nor a cold boot requires an NV/EFS wipe to clear this owner.

An AP session can survive **modem SSR while Linux keeps running**. That is a distinct lifetime from an AP reboot and is not persistent storage ownership.

## The current userspace regressions in detail

### LSM_DEINIT is teardown, not reset-at-open

`diag_ioctl_lsm_deinit()` (`core:2043-2067`) sets `DEINIT_TYPE` in the current client's pending notification bits and returns 1. It does not close another PID's session, and does not synchronously clear even the current MD session.

When the read loop reaches the `DEINIT_TYPE` branch (`3783-3796`), it returns the four-byte notification and calls `diag_remove_client_entry(file)`. A busy USER_SPACE_DATA/HDLC notification can delay this branch; 'on first read' is not universally correct. Once consumed, the PID is no longer in the client map and the file's private client registration is cleared.

The next `read()` returns `-EINVAL` at 'Client PID not found in table' (`3712-3715`). Current DIAGD treats every EINVAL as a mask readiness signal and sends another `SWITCH_LOGGING` on the same fd. The ioctl dispatch has no equivalent client-presence gate. It can recreate an MD session pointing at the same PID even though that PID is no longer a registered DIAG client. A later close sees NULL private data and returns before normal ownership cleanup. This is a concrete mechanism for a **same-boot ghost owner with no remaining `/dev/diag` fd after the process exits**.

This new mechanism reconciles 'only DIAGD has an open fd' with session trouble; it does not identify the earlier image's original owner. Also, same-PID retries do not themselves take the 'another owner' branch: that branch requires an incompatible map/session state or a different TGID. Do not turn the reproduction into a claimed historical capture.

### Same-owner SWITCH retries can silently unmap the owner

In `diag_md_session_check()` (`1683-1694`), an existing owner is checked, then `diag_md_peripheral_switch(..., change_mask, DIAG_USB_MODE)` clears the overlapping session-map entries. There is no matching MD re-add in that branch. The outer mux call still ORs the requested mask into its MD route.

The host harness executes the extracted functions: fresh claim -> foreign caller rejected -> same caller repeats -> return 0 **but modem map NULL and ownership bit zero**. The included minimal candidate patch keeps already-owned requests idempotent while retaining rejection of a foreign owner. It is not a general transactional fix for adding new peripherals or unwinding failed mux switches.

### COMMAND_REG and mask-read evidence were misinterpreted

`DIAG_IOCTL_COMMAND_REG` expects the native `diag_cmd_reg_tbl_t` containing `sync_obj_name[32]`, count and a native pointer (48 bytes on aarch64); the current 16-byte array is not that structure. Its zero byte count is not established because the actual count field is beyond that array. This ioctl registers command dispatch entries, **not** session mask buffers; it should be removed from a discard-only daemon rather than populated with guessed bytes.

`diag_msg_mask_init()` calls `__diag_mask_init(..., APPS_BUF_SIZE)` and allocates the global client update buffer during driver initialization. MD session creation also allocates its copy. Successful initialization does not require masks to arrive from the modem first.

More importantly, `diagchar_read()` obtains the APPS_DATA mask session (not simply the current reader's session), writes its four-byte type header, calls `diag_copy_to_user_msg_mask()`, but only adds positive lengths to the return count. A negative helper result can produce a **positive four-byte read** and clear the notification. Therefore 'mask EINVAL messages went to zero', 'read returned positive', and 'initial masks were consumed' do not prove modem payloads are being drained. The log 'Unable to send msg masks ... -22' is the helper's insufficient-count path; its NULL-input path uses a different log. Do not infer which branch ran from errno alone.

`REMOTE_DEV` is an output query of a 16-bit remote-device mask, not a local modem-selection command. Initializing an int to zero before that query does not select the local modem.

## Decisive owner capture, without flashing or starting the modem

Keep the existing modem-off workaround until DIAG ownership can be tested in the correct OpenWrt runtime. Do not reboot out of the currently observed recovery without the operator selecting that transition.

### Query-only probe

`tools/wayne-diag-owner.c` only opens `/dev/diag`, issues query 40/41, and closes. It never switches logging, deinitializes a client, registers commands, reads DIAG traffic, starts the modem or touches NV/EFS. Compile with an **already available target userspace compiler**, copy as a separately named binary and run once before DIAGD and again at its failed claim. Do not run the host-architecture test binary on the phone.

```sh
$TARGET_CC -std=c11 -O2 -Wall -Wextra -Werror -static \
  -o wayne-diag-owner tools/wayne-diag-owner.c
# On OpenWrt, with modem still disabled:
/tmp/wayne-diag-owner
cat /sys/kernel/debug/diag/status
cat /sys/kernel/debug/diag/socketinfo
cat /sys/kernel/debug/diag/rpmsginfo
```

If debugfs is not mounted, mount it only for this diagnostic and record its prior state; do not mistake a missing debugfs path for a missing DIAG driver.

Query 41 uses this ABI:

```c
struct diag_query_pid_t {
    uint32_t peripheral_mask, pd_mask;
    int32_t pid, device_mask;
}; /* 16 bytes; {0x2, 0, 0, 1} queries the modem */
```

The syscall can return success while **payload `pid=-EINVAL`** means the requested mask did not equal the owner's entire mask. The probe enumerates bounded root-peripheral supersets containing MPSS. It deliberately excludes `DIAG_CON_ALL`: the vendor ALL aggregation can overwrite a mixed-owner error when its count condition holds. An ALL-peripheral owner or mixed root/PD session remains explicitly unresolved; use the kernel audit, not a guessed PID. Each ioctl is a separate snapshot, not an atomic history.

### Atomic in-driver audit when a query is insufficient

`patches/diag-md-session-audit.patch` adds printk records tagged `wayne_diag_md:` for the caller, ABI inputs, attached-client flag, create entry/success, requested internal mask, MD mode/mask and all installed owner slots while holding `md_session_lock`. It adds no stealing, clearing or policy change. The actual conflict diagnostics are `DIAG_LOG` messages in **IPC logging**, not ordinary printk/dmesg; grepping only dmesg without this patch can miss them. Existing IPC logs are under the mounted debugfs `ipc_logging/diag/` context where the running build exposes it.

Decision rule for the first failing claim:

| Observation | Conclusion / next change |
| --- | --- |
| `created` event with another live TGID and registered=1 precedes DIAGD | Actual boot-order competitor. Identify its `/proc/PID/status`, comm and fd; stop/serialize that service, not a blind sleep. Let exactly one intended consumer own MPSS. |
| Owner PID has no corresponding DIAG client (`registered=0`) | AP-lifecycle orphan. Correlate to the creator and LSM/read/close sequence; repair lifecycle and cleanup, not NV. |
| Owner is DIAGD's own TGID | This is not proof of a competing owner. Inspect self-retry/map changes and the actual failing branch. |
| `mdmask` has modem bit but its slot is NULL, or slot and session masks disagree | Inconsistent AP state / unwind or memory bug. Preserve the trace; do not clear a live map in place. |
| Map empty, fresh claim fails | Look at the actual ABI validation, mode, mux error and matched artifact. It is not an ownership-conflict diagnosis merely because errno is EINVAL. |
| Claim succeeds, map/mux agree, no MODEM_CNTL/DATA traffic | Ownership isn't the remaining blocker. Inspect socketinfo, feature exchange, receive queues and completions before altering masks again. |

The old note includes the live ioctl failure but no owner PID or timestamped atomic map dump. This investigation did not find a saved historical owner trace on the bridge. A current fd scan alone cannot reconstruct the earlier claimant.

## Ranked fix options

### 1. Repair DIAGD's lifecycle and establish one real owner (recommended first)

**Target:** `patches/diagd-session-lifecycle.patch`, applied to `tools/wayne-diagd.c` at repository baseline 7d91cc9.

Exact changes: remove LSM_DEINIT-at-open; remove both malformed COMMAND_REG calls; assert the 24-byte switch ABI; claim MPSS once per open; close and exit nonzero if the claim fails; on read EINVAL, close/exit so procd must open/register a fresh client before another claim. Preserve mask 0x2, device bit 1 and the large read buffer. No EFS operation and no kernel rebuild is required.

```sh
git apply --check patches/diagd-session-lifecycle.patch
git apply patches/diagd-session-lifecycle.patch
# Build the userspace daemon using the project's target-toolchain/CI path.
# Back up the installed daemon and replace just that executable, not rootfs.
```

This is a candidate, not automatically applied by this research commit. Keeping the production daemon unchanged until the diagnostic transition is deliberate. A nonzero exit is not itself a working drain: procd should report the failure, and modem boot must stay gated off until the intended PID owns MPSS. Once a foreign owner is identified, stop its specific init service or explicitly transfer via that owner's normal USB/close path. Do not run a second `wayne-diagd -v` beside the managed one.

Add a readiness gate to the **actual generated** modem-boot-trigger service (it is not a tracked `overlay-openwrt/etc/init.d/modem-boot-trigger` file in this checkout): prove DIAGD is registered and is the MPSS owner before loading/triggering modem boot; apply a bounded timeout that leaves modem boot disabled on failure. Payload traffic naturally starts after modem boot, so owner-before-boot and data-after-boot are separate gates. Never block the entire system boot waiting for modem output.

**Verification:** owner query / audit names DIAGD, no client-removal notification was requested, claim logs succeed, map remains installed across reads, and actual MODEM DATA payload/completion counters grow. Header-only mask/DCI frames do not count. Then manually enable the modem for a monitored run, without changing boot/rootfs or NV. Require >30 minutes stable, no starvation/SSR, followed by the LTE packet test below. Repeat daemon stop/start and later an explicitly authorized AP reboot. Effort low; risk low/moderate because a pre-existing foreign owner can still block it.

### 2. Fix kernel retry semantics and orphan cleanup only when the audit selects this lane

**Targets:** `drivers/char/diag/diagchar_core.c`, supplied `diag-md-session-idempotent.patch`, plus the diagnostic patch initially.

The included idempotence hunk, before the vendor self-owner toggle, is:

```c
if ((session_info->peripheral_mask[proc] &
     param->peripheral_mask) == param->peripheral_mask) {
    *change_mode = 1; /* re-assert mux routing if necessary */
    mutex_unlock(&driver->md_session_lock);
    return 0;
}
```

It preserves an already-owned subset and never transfers another PID's slot. The harness verifies the foreign-owner rejection remains intact. This patch alone does not fix LSM_DEINIT-at-open, allocation unwind, new-peripheral additions or the modem transport.

If a ghost is confirmed, add a registered-client check for SWITCH_LOGGING under the existing `diag_file_mutex -> diagchar_mutex` lifecycle lock order; reject a deinitialized fd with `-ENODEV` rather than allowing it to allocate another owner. Audit every release, saved-open-PID and process/fd lifetime. For recovery, use the normal queue/mux-close + `diag_close_logging_process(owner_pid)` teardown from a serialized context after proving that no live registered client/file owns it. **Do not simply zero `md_session_mask`, free a shared session under readers, or reap by `kill(pid,0)` alone** (PID reuse, inherited files and in-flight callbacks matter). A complete hardening patch needs PID/task lifetime handling, transactional map publication, mux-failure rollback and tests for partial multi-peripheral operations.

**Verification:** CI kernel compile only; harness self-retries keep slot/mask, another TGID remains rejected, and HIL tests exercise repeated claims, two clients, SIGTERM/SIGKILL, fork/dup references and modem SSR. Check map/mux consistency and buffer completions before the full LTE test. Effort medium; risk medium. No boot/rootfs flash is authorized by this plan.

### 3. Kernel discard sink: LTE with no userspace DIAGD, while keeping DIAG and dog_hb alive

This is the credible no-DIAGD design. It is **not** removing DIAG or disabling the watchdog.

**Exact implementation targets:** introduce a default-off Wayne-only `CONFIG_WAYNE_DIAG_DISCARD` / runtime gate in `drivers/char/diag/Kconfig`; preserve `CONFIG_DIAG_CHAR`, QRTR and the current gadget Kconfig dependencies. In `diagfwd.c` / `diagfwd_peripheral.c`, open existing modem forwarding via `diagfwd_open(PERIPHERAL_MODEM, TYPE_DATA)` and the needed CMD path after peripheral initialization, and re-arm on the normal late-open / SSR lifecycle. Do not add raw AP-initiated GLINK channel opens.

Implement a discard completion at `diagfwd_channel_read_done()` before DATA encoding/MD queuing, restricted to MPSS DATA when discard mode is explicitly selected and no real logger owns that channel. Locate the incoming buffer in `buf_1/2` using `data` versus `data_raw` according to `encode_hdlc`; preserve the actual buffer number. Increment transport/discard byte counters; complete through `diagfwd_write_done()` so busy flags, RPMSG credits and queued reads follow the existing machinery; balance wake-source accounting once. Keep CNTL feature/mask/diag-ID exchange and command/control handling operational. Serialize handover to/from a real logger; never silently discard a live session's data. Audit core/user-PD buffer accounting, SSR and receive-work lifetime before enabling this.

Using `diagfwd_reset_buffers()` alone is insufficient for a generic sink: it doesn't perform the full normal completion/credit path. Merely returning 0 from mux write leaks in-flight ownership; disabling CONFIG_DIAG_CHAR removes the service and recreates starvation.

This is an exact design/patch target, **not a completed/compiled kernel patch**. It bypasses the userspace MD-owner problem by avoiding MD sessions for discard traffic, but still requires the modem's DIAG transport to bind and flow. Effort high; risk medium/high. Verification: stop DIAGD deliberately, no `/dev/diag` opener, MPSS receive/discard/completion counters advance, heartbeat remains healthy across boot and SSR, then complete the same >30-minute LTE packet test. If no traffic arrives, fix the transport/feature handshake instead of declaring a sink successful.

### 4. Suppress the modem heartbeat fatal: not an established LTE fix

`dog_hb.c` in the modem SFR is **remote Qualcomm firmware code**, not `drivers/watchdog/` in the AP kernel. Public SDM660 ADSP reference source has the same `Task starvation: %s, ping: %d` format, a missed-ping threshold 3 (fatal at 4), `dog_hb_register/report/deregister`, and a debug-only `dog_hb_disable` variable. This is reference firmware evidence, **not matching MPSS symbols or a patchable binary address**.

Removing a client's monitor or fatal branch is theoretically a firmware change. It does not unblock the starved DIAG task or prove that its locks/buffers aren't needed by other modem tasks. No supported MPSS NV item, DIAG command, Linux Kconfig, sysfs toggle or byte offset for disabling that heartbeat on this firmware was established. Do not guess one or alter modemst/EFS. The reference `dog_hb_disable` is checked before the task's forever loop; even its debug comment is not proof that blindly flipping a late-running variable works. Signed production firmware and exact-image provenance are additional obstacles.

Changing AP subsystem restart level, ignoring modem error interrupts, disabling an AP hardware watchdog or suppressing the final AP panic changes the reaction to an **already fatal modem**. It may retain management access for diagnostics, but cannot resurrect its LTE stack. `allow_boot=0` likewise leaves LTE off. These get `makes_modem_work=false`; they are containment, not completion. Effort high/unbounded for genuine firmware surgery; risk high.

## LTE acceptance test: stopping reboots is not the goal

All candidate fixes above remain unverified on the failing OpenWrt runtime. A working modem is necessary but not sufficient for end-to-end LTE.

1. Record `/etc/wayne-build.json`, kernel build stamp, daemon hash and source/artifact refs. Preserve the bridge's raw logs outside phone tmpfs.
2. With the intended drain/sink selected, verify actual modem control + DATA traffic and completed/recycled receive buffers. Record modem fatal/starvation counters at start and >30 minutes later; require zero increments, not zero old pstore records.
3. Discover the real ModemManager modem path using `mmcli -L`; use the existing qcom-soc / IPA-v2 setup and known APN, not an invented `/Modem/0` or a new QMI implementation. Confirm USIM readiness, NAS registration, DPM/WDA and WDS setup on the real endpoint/mux.
4. With owner authorization for billed cellular traffic, establish the existing data-call path. Snapshot interface addresses/routes; remove stale trial addresses only on the cellular child, preserve the USB management route, and use the IP just assigned to this call.
5. Take before/after child RX/TX and WDS packet/byte counters on the same retained client/socket. Run a bounded `ping -I <actual-cellular-interface> -c 5 <approved-IP>`. Require counted replies and real downlink ICMP echo replies, not byte-identical echoed type-8 uplink frames, QMAP keepalives, a WDS handle, an assigned address or host TX alone. Verify DNS separately and a bounded outbound connection through the cellular route.
6. Restore the exact prior routes/addresses (connected/gateway reachability before default route), stop the owned test call/helper and check logs for SSR. Verify tethered-client traffic/NAT if the pocket-modem acceptance includes it.

The pre-existing downlink/IPA state is not proven working by this DIAG investigation; retain it as a separate acceptance gate rather than advertising 'everything else banked'.

## Build/deploy restrictions and exact CI route

No kernel was built locally. The host harnesses below only compile small extracted/mock userspace C programs.

The requested workflow really exists in **DevHamid/Kernel_Action**, not in the ROM or kernel-source repository. API discovery confirmed `.github/workflows/build-kernel.yml`, blob `3ded243bb5901ce655b7503079b144d5f386b832`, and the required input **KERNEL_SOURCE_BRANCH**. Example, after the operator chooses a reviewed kernel patch branch:

```sh
gh workflow run build-kernel.yml -R DevHamid/Kernel_Action \
  --ref Kernel_Action -f KERNEL_SOURCE_BRANCH='<reviewed-kernel-branch>' \
  -f CONFIG_KSU=n -f CONFIG_KSU_SUSFS=n -f CONFIG_KSU_SUSFS_SUS_MOUNT=n
```

Confirm the workflow's selected KERNEL_SOURCE and KERNEL_CONFIG actually target the intended OpenWrt-capable tree, then verify its resolved-config and logged resolved source SHA; a workflow ref is not a kernel SHA. The ROM assembler's separate `.github/workflows/build.yml` also builds kernels, but it was not substituted for the specifically requested build-kernel.yml route. No CI run was dispatched for these research/candidate patches. No kernel artifact is claimed.

Do not flash boot or rootfs, do not erase NV/EFS and do not autostart the modem as part of deploying a query tool. A later kernel trial must use an operator-agreed non-persistent boot path that preserves the matched rootfs and state; support for that path has not been established here.

## Reproducible verification of the delivered artifacts

Machine-readable source identity, recovery observations and actual host-test outputs are recorded in `ndocs/evidence/diag-ownership-20261206.json`. All verification groups passed; device ownership, kernel compilation and LTE remain unverified.

```sh
# Read-only source inputs; host-only compiled harnesses, no kernel build:
TMPDIR=/opt/data/profiles/shifu/cache/scratch \
  python3 scripts/test-diag-session-lifecycle.py <matched-kernel-source>
TMPDIR=/opt/data/profiles/shifu/cache/scratch \
  python3 scripts/test-diag-session-lifecycle.py <matched-kernel-source> --idempotent-patch
TMPDIR=/opt/data/profiles/shifu/cache/scratch python3 scripts/test-diag-owner.py
TMPDIR=/opt/data/profiles/shifu/cache/scratch python3 scripts/test-diagd-lifecycle-patch.py
git -C <matched-kernel-source> apply --check "$PWD/patches/diag-md-session-audit.patch"
git -C <matched-kernel-source> apply --check "$PWD/patches/diag-md-session-idempotent.patch"
git apply --check patches/diagd-session-lifecycle.patch
```

The original-source harness must reproduce the self-unmapping and LSM/ghost cases. The in-memory candidate-idempotence harness must preserve the owner/subset and still reject another TGID. Both deliberately continue reproducing the LSM lifecycle defect: an idempotence patch is not misreported as an LSM fix.

The owner probe's shim verifies no-owner, single owner, combined root mask and unresolved ALL-owner cases, and rejects any non-query ioctl. The daemon candidate's shim checks its 24-byte claim, one claim per open, refusal to read after claim failure, and exit/close on read EINVAL; it rejects COMMAND_REG and LSM_DEINIT. These tests establish host-side behavior only. No HIL stability or LTE result is implied.

## Primary references

- Matched source: https://github.com/DevHamid/LKGeek_sdm660/tree/d7504033b3ce71586fdeaeb19ceb44cea169456b/drivers/char/diag
- Public Qualcomm-derived multi-processor implementation: https://android.googlesource.com/kernel/msm.git/+/f16d53403fed1a26c5c37f068352b1fdf4d4ead7/drivers/char/diag/diagchar_core.c
- Historical 3.18 implementation: https://android.googlesource.com/kernel/msm/+/android-msm-marlin-3.18-nougat-dr1/drivers/char/diag/diagchar_core.c
- Qualcomm SDM660 ADSP heartbeat reference (not this phone's MPSS binary): https://github.com/David112x/android-firmware-qti-sdm660/blob/master/adsp_proc/core/debugtools/dog/src/dog_hb.c
- CI workflow: https://github.com/DevHamid/Kernel_Action/blob/Kernel_Action/.github/workflows/build-kernel.yml
- Original observations: `ndocs/bootloop-diag-starvation-20261205.md`, repository baseline `7d91cc9cc90aeada7952104e299a027812d43880`.
