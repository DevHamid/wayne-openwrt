# Wayne modem-SSR panic + warm-reset hang: kernel patch, CI build and symbol audit

**Status:** OPEN — warm-reboot hang **persists** on the fix kernel (confirm run
t_5d90c78f, 17 Dec 2026, device hung at write time). Source fix committed
(`fix/ipa-ssr-panic` @ `c60c27e`) and CI-built (run **49626975796**, success,
artifact `wayne-openwrt`). Device warm-reboot test on 16 Dec 2026: attempt 2
HANG (see `docs/evidence/wayne-warm-reboot-device-test-20261216.md`). Fix is
non-fatal reboot cleanup, **not** a proven cure; the hang persists in warm-state
reinitialization (DWC3/DBM/PHY gadget session hypothesis).

## What ships, and what was targeted

The ROM lanes (`.github/workflows/build-2410-split-rom.yml`,
`build-2512-split-rom.yml`) do not compile a kernel: they download the
`wayne-openwrt` artifact of a green `build.yml` run (`source_run`) and refuse a
run whose `conclusion != success`. `build.yml` in turn clones the kernel from
`https://github.com/DevHamid/LKGeek_sdm660.git --branch $KERNEL_REF`, default
`feat/le9uo-switch-zstd`.

Two different facts matter here, and they are not the same run:

1. **The ROM build that exists today** — latest 24.10 split-ROM run
   **49475791128** (15 Dec 06:01Z, success) was dispatched with
   `SOURCE_RUN=44445539855`. That kernel run is from 19 Nov, before `build.yml`
   gained the `ref=` line, and its artifact `build/kernel-source.txt` is:
   ```
   69c9f62ead02894c003049d3b69fe8579d056685 docs: make README user-focused
    516d3e87fbc986ccefdde2c2765f1700612441a9 KernelSU (v4.2.0-rc3-86-g516d3e87)
   ```
   So the shipped ROM kernel is `69c9f62…`, which no longer resolves in the
   kernel repo (branch rewritten since). Audit of that artifact's Image
   (`sha256 7794c421…`) confirms it is the same IPA v2 code lineage but
   **without** the Q6 reboot cleanup (`failed to register IPA reboot notifier`
   and `IPA uC ZIP engine error` are MISSING, `IPA received MPSS BEFORE_SHUTDOWN`
   is present). The ROM workflow default input is still the stale
   `44445539855`.
2. **The newest green source run** — **49616966886** (15 Dec 18:36Z, success,
   wayne-openwrt `main` @ `2746dba197…`). Its artifact
   `build/kernel-source.txt` is:
   ```
   ref=feat/le9uo-switch-zstd
   4ab331b371ca0ddf40b27948af6300a6f127deef Merge pull request #7 ... enable USB charger PON on Wayne
   ipa_v2_rmnet_parent=ci-applied
   qrtr_registry=absent
   ```

**Target of this work: `DevHamid/LKGeek_sdm660 @ feat/le9uo-switch-zstd =
4ab331b371ca0ddf40b27948af6300a6f127deef`** — the kernel the next ROM build
picks up when it is dispatched against run 49616966886 or a newer one.
`Kernel_Action` is only the toolchain-recipe reference; `linux-sdm660` is not
used by these lanes. The two commits here are based on `4ab331b`; the ROM does
not need to be re-dispatched for this note, only for the next flash.


## Fault path 1 — the fatal oops: QMI client handle use-after-free

pstore symbols are trace names, not functions. Real call chain in the shipping
tree (`4ab331b`, `drivers/platform/msm/ipa/ipa_v2/`):

| pstore symbol | real code |
|---|---|
| `ipa_q6_clnt_svc_arrive` | `ipa_qmi_service.c:778` — the `work_svc_arrive` worker |
| `ipa_qmi_send_req_wait` | `ipa_qmi_service.c:270` — `qmi_txn_init` :278, `qmi_send_request` :285, `qmi_txn_cancel` :294 |
| `qmi_txn_cancel` → `mutex_lock` | `drivers/soc/qcom/qmi_interface.c:368` — `mutex_lock(&qmi->txn_lock)` on `txn->qmi` |
| `subsystem_restart_wq_func` | `drivers/soc/qcom/subsystem_restart.c` (SSR worker) → `ssr_notifier_cb`, `rmnet_ipa.c:2366` |

Mechanism, in the shipping code:

1. `ssr_notifier_cb()` (`rmnet_ipa.c:2366`) on `SUBSYS_BEFORE_SHUTDOWN` calls
   `ipa_qmi_stop_workqueues()` (`rmnet_ipa.c:2379`), which only does
   `cancel_delayed_work()` (`ipa_qmi_service.c:1098`). That does **not** wait for
   a worker that is already running.
2. On `SUBSYS_BEFORE_POWERUP` it calls `ipa_qmi_service_exit()`
   (`rmnet_ipa.c:2406`), which did `qmi_handle_release(ipa_q6_clnt)` then
   `vfree(ipa_q6_clnt)` back to back (`ipa_qmi_service.c:1068-1076`).
3. The arrive worker dereferenced the global `ipa_q6_clnt` with no NULL check and
   no lifetime guarantee (`ipa_qmi_service.c:783`, `:407`). `qmi_handle_release()`
   sets `qmi->sock = NULL` (`qmi_interface.c:715`), so the worker's send returns
   `-EPIPE`, takes the error branch, and calls `qmi_txn_cancel()` on a handle
   whose memory was already `vfree()`d — `mutex_lock()` on freed memory, exactly
   the `ffffff80122050e8` oops in the pstore.
4. Second hole: the `-ENETRESET` path `vfree(ipa_q6_clnt); ipa_q6_clnt = NULL;`
   (`ipa_qmi_service.c:800-801`) did not detach atomically, so the worker and the
   exit path could free the same handle twice.

**Patch** (`6efddef`): release the QMI handle before anything is freed (so a
worker blocked in `qmi_txn_wait()` is woken by the release's `-ENETRESET`
completion instead of waiting out the 60 s `QMI_SEND_REQ_TIMEOUT_MS`),
`cancel_delayed_work_sync()` both QMI works and destroy the workqueue before the
free, detach the handle with `atomic_xchg()` so only one path frees it, and bail
out of the worker when teardown has started. Cold-boot and healthy-SSR paths are
unchanged; the drain only waits when a handshake is actually in flight.

**What this does not claim:** the modem firmware's own `dog_hb.c:266
Task starvation: diag` is a firmware condition; this patch removes the kernel
panic that followed it, it does not fix the starvation.

## Fault path 2 — `qcom_smem_get` WARNING during teardown

Real code: `microdump_modem_notifier_nb()` in
`drivers/soc/qcom/microdump_collector.c:31` reads `SMEM_SSR_REASON_MSS0` (421,
`:45`) and `SMEM_SSR_DATA_MSS0` (611, `:57`). Both results are already
`IS_ERR_OR_NULL()`-checked and the function bails (`:48`, `:60`). The WARNING
comes from inside the smem driver, `qcom_smem_get_global()`
`drivers/soc/qcom/smem.c:525`: the modem-owned TOC entry for 611 is allocated but
its offset+size exceeds the smem region during teardown, so the driver warns and
returns `-EINVAL`, and microdump skips the dump.

**Deliberately not patched.** The guard the earlier analysis asked for already
exists (`IS_ERR_OR_NULL`), the pstore fatal oops is in the IPA thread on the other
CPU (the WARN is not what panicked the box), and a "minimal" guard that avoided
the smem WARN would have to re-validate the smem TOC bounds in the caller —
duplicating the smem driver's own consistency check. With fault path 1 fixed the
box should survive the SSR; the WARN remains as noise from a bad modem-side TOC
entry until the firmware side is fixed.

## Fault path 3 — warm-reset boot hang

`msm_restart_prepare()` (`drivers/power/reset/msm-poweroff.c:471`) selects
`PON_POWER_OFF_WARM_RESET` when `force_warm_reboot` is set (`:497-498`), which the
Wayne DT does (`qcom,force-warm-reboot`, read at `:667`). DRAM and peripheral
state survive, and IPA's Q6 teardown exists only on the SSR notifier path
(`rmnet_ipa.c:2376`), never on the system-reboot path.

The notifier from the earlier hypothesis (`docs/warm-reboot-hang-fix.patch`) is
**already committed upstream as `a6b1b95e`** and is therefore in `4ab331b`:
`ipa_reboot_notifier_call()` at `ipa.c:2120`, registered at `ipa.c:4397`.

That patch had a real defect: it called `ipa_q6_pre_shutdown_cleanup()`, whose
every failure path ends in `ipa_assert()` → `BUG()` (`drivers/platform/msm/ipa/ipa_api.c:3459`). On a
reboot requested while the modem/uC is dead — the exact case a warm reboot is
likely to hit — the notifier would panic inside the reboot chain and abort the
reset it exists to prepare. **Patch** (`c60c27e`): `@fatal` flag on
`ipa_q6_pre_shutdown_cleanup()`; the SSR caller keeps `true` (unchanged
contract), the reboot notifier passes `false`, logs each failed step, runs the
remaining steps and returns `-EIO` so the reset continues.

**Still a hypothesis.** Source proves the missing teardown and the retained-state
exposure; it does not prove which register or completion wedges on the device.
This needs a hardware warm-reboot test (see "Unverified").

## Build and symbol audit

- kernel branch pushed: `fix/ipa-ssr-panic` @
  `c60c27e1fc18ce025c6ffdd364401cd6ea276c74`
  (`6efddef` QMI lifetime fix, `c60c27e` non-fatal reboot cleanup), based on
  `4ab331b`:
  <https://github.com/DevHamid/LKGeek_sdm660/tree/fix/ipa-ssr-panic>
- CI: wayne-openwrt `build.yml` `workflow_dispatch` with
  `kernel_ref=fix/ipa-ssr-panic`, run **49626975796** — **success**
  (2026-12-15T19:25Z → 19:40Z, wayne-openwrt `main` @ `2fbb86d`).
- Artifact `wayne-openwrt` (id 16921967632), member
  `kernel/out/arch/arm64/boot/Image.gz-dtb`:
  <https://github.com/DevHamid/wayne-openwrt/actions/runs/49626975796/artifacts/16921967632>
- Artifact member `build/kernel-source.txt`:
  ```
  ref=fix/ipa-ssr-panic
  c60c27e1fc18ce025c6ffdd364401cd6ea276c74 ipa: make the reboot-time Q6 cleanup non-fatal
  ipa_v2_rmnet_parent=ci-applied
  qrtr_registry=absent
  ```

Symbol/string audit of the produced `Image.gz-dtb` (gzip stream split from the
appended DTB, plain `gzip.decompress()` cannot be used):

```
file=Image.gz-dtb size=14873205 sha256=86ab6759f11c023e9878de6bdbf08457a36ec77de800fb074b25cda0edbf0661
gzip_stream_bytes=14189805 image_bytes=34054160 image_sha256=820f690c8c50fbab5f193e825592a69cea7aa0b28d40bda4e78b1deb53f5d1e2
dtb_offset=14189805 dtb_size=341814 model=Qualcomm Technologies, Inc. SDM 660 PM660 + PM660L MTP, Wayne
marker 'Q6 service arrived during teardown': FOUND count=1 offsets=['0x199fa2c']
marker 'teardown started during Q6 handshake': FOUND count=1 offsets=['0x199f354']
marker 'system reboot: Q6 IPA cleanup failed, continuing reset': FOUND count=1 offsets=['0x19a0c53']
marker 'IPA uC ZIP engine error': FOUND count=1 offsets=['0x19b6c38']
marker 'system reboot: cleaning Q6 IPA state': FOUND count=1 offsets=['0x19a0c0f']
```

Controls in the same Image: IPA v2 is the active driver and is linked —
`IPA driver initialization was successful.` @0x1a59ffe,
`rmnet_ipa started initialization` @0x19c008e,
`IPA received MPSS BEFORE_SHUTDOWN` @0x1a4a6eb. The new markers are each
present exactly once and none of them exist in any `.c` file, so they can only
come from the compiled `ipa_qmi_service.c`/`ipa.c` of `c60c27e`; the kernel
build step is the same recipe that produced the shipping `4ab331b` artifact.
The strings are static (`IPAERR`), so they also show the new code paths were not
optimised out; the static helpers themselves may be inlined and carry no symbol.


## Reproduce

```sh
# source, without a full clone (~44 MB with this filter)
git clone --depth 1 --filter=blob:none --sparse \
  --branch fix/ipa-ssr-panic https://github.com/DevHamid/LKGeek_sdm660.git ks
cd ks && git sparse-checkout set drivers/platform/msm/ipa/ipa_v2 \
  drivers/soc/qcom drivers/power/reset include/linux

# the one artifact member that matters, by HTTP range request (no 250 MB zip)
python3 scripts/gh-artifact-member.py DevHamid/wayne-openwrt 49626975796 \
  wayne-openwrt kernel/out/arch/arm64/boot/Image.gz-dtb Image.gz-dtb

# split gzip + appended DTB, then grep the decompressed Image
python3 scripts/audit-kernel-image.py Image.gz-dtb \
  "Q6 service arrived during teardown" "teardown started during Q6 handshake" \
  "system reboot: Q6 IPA cleanup failed, continuing reset" "IPA uC ZIP engine error" \
  "system reboot: cleaning Q6 IPA state"
```

## Proven / hypothesis / unverified

**Proven (source + CI artifact):**
- Kernel refs: the existing ROM's kernel is `69c9f62…` (run 44445539855, no
  reboot cleanup in its Image); the newest green source run builds
  `feat/le9uo-switch-zstd` @ `4ab331b`, and both are read from artifact
  `build/kernel-source.txt` plus a string audit of the produced Image.
- The QMI client handle is freed while the service-arrive worker may still use it;
  the pstore oops matches that path (`qmi_txn_cancel` → `mutex_lock` on freed
  memory), and the `-ENETRESET` path could double-free.
- The patches compile in the real vendor tree and the new code is present in the
  produced `Image.gz-dtb` (see "Build and symbol audit").
- The reboot notifier could panic instead of rebooting on cleanup failure
  (`ipa_assert` → `BUG()`, `drivers/platform/msm/ipa/ipa_api.c:3459`), which
  `c60c27e` removes.

**Hypothesis:** stale IPA/Q6 state across a forced warm reset causes the
boot-logo hang; the non-fatal reboot cleanup reduces it. Not confirmed. Note the
shipped ROM kernel (`69c9f62…`) does not even contain the notifier, so the
boot-hang mitigation only exists from the `4ab331b` lineage onward.

**Unverified — needs hardware, cannot be done from here:**
- No flash, no boot, no warm-reboot test: the phone is unreachable. **The
  boot-hang fix still needs a hardware warm-reboot test** (warm reboot with
  retained `console-ramoops-0`, then the hard-reset control; accept only if the
  next boot reaches IPA/RMNET completion and host ECM `set_alt(1)`).
- Whether the modem `diag` starvation still occurs (firmware side).
- Whether the SSR path now survives repeated modem crashes in a soak.
- The `qcom_smem_get` WARNING during SSR teardown is expected to remain; not
  re-tested.
