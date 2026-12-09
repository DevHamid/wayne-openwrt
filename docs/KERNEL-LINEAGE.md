# Wayne Kernel Lineage — which kernel base, and what's special for wayne-openwrt

Purpose: a single durable record of which kernel the wayne-openwrt ROM builds on,
what wayne-specific support it needs, and how debug variants relate — so kernel
provenance is never a guess.

Last verified: 2026-12-09 (traced from `.github/workflows/` at main `ae4fe74`).

## TL;DR
- **Kernel base (source of truth): `adios-wayne`** on `DevHamid/LKGeek_sdm660`.
- **Defconfig:** `vendor/wayne-oss-perf_defconfig`.
- **`wayne-openwrt` is NOT a kernel** — it is the CI artifact / output ROM zip
  (`build/wayne-openwrt-rom.zip`, artifact `name: wayne-openwrt`). Naming overlap
  with the kernel is what made provenance confusing; they are different layers.
- **Debug kernels** are one-off `kernel_ref` overrides on throwaway branches that
  build *from* adios-wayne with extra instrumentation, explicitly "without touching
  adios-wayne." They do not change the base of record.

## Where each layer lives
| Layer | Where | What it provides |
|---|---|---|
| Kernel source | `LKGeek_sdm660` branch `adios-wayne` | modem drivers, Wayne DTS (`sdm660-mtp-wayne.dts`), `module_assert_mutex`, WLED fix |
| Kernel build config | `vendor/wayne-oss-perf_defconfig` (+ `CONFIG_QCOM_MODEM_BOOT=m`) | base kernel features |
| OpenWrt-system config | `kernel-config-fragment.txt` (appended to defconfig at build) | devtmpfs, cgroups/namespaces, netfilter/NAT, bridge, **USB gadget ECM/NCM/RNDIS/ACM** (USB-ECM mgmt path), MMC/overlayfs/squashfs/ext4 |
| Wayne userspace fixes | repo overlay | persistent `/dev/diag` reader (diag-starvation modem fix), userspace `qrtr-ns` (service discovery) |

## Wayne-specific kernel requirements
1. **Wayne DTS present:** `arch/arm64/boot/dts/vendor/qcom/sdm660-mtp-wayne.dts`
   (build gate: `test -f`, "branch-native modem driver, build wiring, and wayne DTS present").
2. **Modem boot:** `CONFIG_QCOM_MODEM_BOOT=m` must be `=m` (gate at build.yml:280).
3. **Diag starvation:** adios-wayne + the persistent `/dev/diag` reader (repo commit
   `014b0572`) is the verified-stable modem path (35+ min, F=0 S=0, across reboot).
4. **QRTR service registry:** adios-wayne is **registry-absent BY DESIGN**; QRTR
   service discovery is served by userspace `qrtr-ns`. A "registry-bearing" kernel
   variant exists for a ~42s modem ERR_FATAL fix, but the release job REFUSES to
   publish from a registry-absent kernel unless the userspace reader is present
   (build.yml:1165). Which exact adios-wayne commit is baked in has varied — this is
   the artifact-cache drift to watch.

## Known drift / open issue (2026-12-09)
- `CONFIG_PSTORE*` is **NOT** in main's `kernel-config-fragment.txt` — it ships OFF.
  It was added only on branch `diag/ota-early-boot` (commit `964e0ce`) for pre-USB
  crash capture (no UART available).
- The split-ROM build **reuses a pre-built `wayne-openwrt` kernel artifact** (no
  recompile). A build whose fragment added pstore still shipped a kernel with
  `# CONFIG_PSTORE is not set`, because the reused artifact predated the fragment.
- The "Gate pre-USB diagnostics in the reused kernel" CI step is meant to fail on a
  pstore-less kernel but passed anyway — the gate read a config that did not match
  the actual boot kernel. Root cause + fix tracked on `diag/ota-early-boot`.

## Rule going forward
- The kernel base of record is **`adios-wayne`**. Any debug/instrumented kernel must
  be a throwaway `kernel_ref` override on a branch — never a change to `adios-wayne`.
- To change what's always-on (e.g. pstore), edit `kernel-config-fragment.txt` on
  **main**, and ensure the split-ROM build either rebuilds the kernel or its gate
  reads the TRUE boot-kernel `.config` (not a stale artifact).
