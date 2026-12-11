# Wayne USB boot with failed eMMC: feasibility and recommendation

Research date: 2026-12-11. Kanban: `t_04f503d1`.

**Scope:** separate broken-eMMC Mi 6X; offline source research only. No ADB, Fastboot, SSH, USB, reboot, flash, or other device contact was performed. No boot image was built or hardware-tested.

## Verdict

**Conditionally feasible: run OpenWrt with its root filesystem on a USB flash drive, provided the existing eMMC can still supply the early boot chain and stock Fastboot accepts a RAM boot image.**

**Not an established option: power-on directly from a passive USB flash drive with no readable eMMC boot chain.** The documented PBL fallback is host-driven EDL/Sahara, not USB-host filesystem boot.[17]

The recommended path is **stock Fastboot → RAM-loaded Wayne kernel + initramfs → unplug PC → attach OTG flash drive → mount USB rootfs → `switch_root` to OpenWrt**. Fastboot explicitly distinguishes downloading into memory and booting that image from flashing a partition.[24] Linux initramfs is designed to locate/mount a real root and hand over to it.[23]

This is a rescue/reuse architecture, **not an autonomous cold-boot solution** when no persistent bootstrap can be installed. A PC or other active Fastboot host must send the RAM image again after power loss. A passive flash drive cannot perform that transaction.[24]

### Resolve the eMMC ambiguity first

The supplied observation is **“powers on and reaches OrangeFox; cannot write eMMC.”** Treat that as user-reported, not independently verified here. If OrangeFox starts from a cold boot using the on-device recovery image, at least some eMMC boot reads still work; it does not prove all reads work. “Cannot write” is not equivalent to “cannot read.”

| State | Consequence |
|---|---|
| Writes fail; early boot and Fastboot still work | Best candidate for RAM boot + USB rootfs; no intentional eMMC writes needed. |
| XBL/ABL/required firmware reads work; boot/system/userdata reads fail | RAM boot may still work because the OS payload comes from the host rather than those partitions. |
| Only an already-running OrangeFox session survives | Preserve it; a reboot may lose the sole execution environment. Recovery userspace may allow a limited USB-rootfs test without reboot. |
| Early boot reads fail and neither recovery nor Fastboot starts | lk2nd, U-Boot, and initramfs cannot help until another mechanism loads executable code. EDL is a separate research/recovery path, not proven USB-stick boot. |

**Terminology correction:** Wayne is SDM660; MSM8998 is a different SoC, not an interchangeable image target. Wayne’s device metadata names SDM660, and Qualcomm’s USB bindings list SDM660 and MSM8998 separately.[16][31] Similar boot-chain concepts do not make register maps, firmware, or boot images interchangeable.

## 1. What lk2nd does—and what “USB boot” means

lk2nd is a Qualcomm CAF/Little-Kernel-derived secondary bootloader, packaged as an Android boot image and loaded by the existing stock bootloader.[1][2]

It does **not** replace the ROM, XBL, or the signed early boot chain.[2][17]

Its normal boot-partition scheme places the real OS image **512 KiB after lk2nd**, so flashing an OS through lk2nd’s Fastboot does not overwrite lk2nd itself.[1][3]

It can also load kernel/initramfs/DTB files using a rudimentary `extlinux.conf` on ext2, and it implements `fastboot boot boot.img`.[3]

These are two distinct meanings of USB:

- **Fastboot receive:** PC is USB host; phone is USB device; host downloads a boot image into RAM and requests execution.[24]
- **USB-storage boot:** phone is USB host; it must power/enumerate a flash drive, speak mass-storage/SCSI, expose a block device, and read a filesystem. lk2nd’s documented Fastboot operation does not provide this.[3][22]

The inspected experimental lk2nd block-device initialization registers the MMC wrapper and optional SDHCI devices; the wrapper reads using `mmc_read()`.[27][28]

The upstream SDHCI backend obtains its device with `target_get_sd_mmc()`, again demonstrating SD/MMC rather than a USB flash-drive backend.[26]

The inspected block-device build rules add no USB-storage backend.[22]

A complete, non-truncated GitHub tree inspection of both upstream `main` and the SDM660 experimental branch found no XHCI/EHCI/USB-storage-named implementation files. This supports **“no implemented/documented SDM660 USB-mass-storage boot path found,”** not a universal claim that Little Kernel can never be extended.

### A real experimental SDM660 lk2nd port exists

Do not conclude otherwise from the default branch alone:

| Repository/ref inspected | Commit | Finding |
|---|---|---|
| `msm8916-mainline/lk2nd`, `main` | `14de0e39a0347a3040369654a3a42fc92df00139` | Normal upstream starting point. |
| `sdm660-mainline/lk2nd`, `main` | `41ad334da581f501ae5d29e2dad4f55bc054b928` | Default supported-device list does not list SDM660/Wayne.[4] |
| `sdm660-mainline/lk2nd`, `660-dirty` | `db4b1bae9deaf33c6b52edf96c1f61e601df553d` | Adds `project/lk2nd-sdm660.mk`, SDM660 platform/target code, and a lavender DTS.[19][20][21] |
| `sdm660-mainline/lk2nd`, `660-dirty-scm-stuff` | `f9cdc3d975b1baf5acf4205497d77abc499c3357` | Same experimental port plus a debugging commit; not a Wayne validation result. |

The fork is archived; its name and default README are not proof that a particular experimental board works.[5]

The visible device DTS targets **Redmi Note 7/lavender**, not Mi 6X/Wayne.[20]

More importantly for failed storage, `target_init()` initializes MMC and reads the partition table, and `target_sdc_init()` asserts if MMC initialization fails.[21]

Thus even RAM-loading this experimental lk2nd can encounter an extra dead-eMMC dependency before it becomes useful. Adapting it for Wayne and storage failure is separate work from adding USB-host/MSC support.

**Assessment:** the secondary-bootloader concept applies, and SDM660 work exists, but lk2nd is a poor first implementation for this rescue goal. It adds a porting/storage layer without removing the early Qualcomm boot dependency.

## 2. U-Boot is a stronger bootloader lead, not a ROM bypass

The SDM660 U-Boot fork was inspected at `main-sdm660`, commit `add1fff16b06c336a13f6fe9cf40ec33e54027ca`.[6]

Its phone fragment enables SDM660 clock support and Android boot-image support; its generic config enables USB/XHCI/DWC3 and the USB command.[7][8]

Its tree includes a Mi A2/jasmine DTS and SDM660 SoC description.[11][12]

Wayne-specific Linux work includes a DTS that inherits jasmine and changes the compatible to `xiaomi,wayne`; this is a useful porting lead, not permission to flash Mi A2 firmware.[25]

There is also **Wayne-specific reported U-Boot use already**: an independent Wayne Debian project says its fixed U-Boot `boot.img` starts an extlinux-based system from internal userdata.[13]

That is community project evidence, not a boot test performed in this task, and it is not USB-storage boot evidence.

Three concrete gaps prevent calling the fork a ready USB rescue image:

1. Its default SDM660 environment sets `boot_targets=mmc1 mmc2`, rescans MMC, and maps internal `userdata` during `preboot`.[9]
2. The menu item **“USB Mass Storage mode” runs `ums 0 mmc 1`**: it exports internal eMMC to a PC. It does not read a flash drive.[9]
3. `CONFIG_CMD_USB_MASS_STORAGE` and gadget Fastboot are not themselves proof of USB-host MSC support; inspect the generated configuration for `CONFIG_USB_STORAGE`, host DWC3/XHCI, PHY support, and filesystem/partition drivers.[7][8]

A rescue build should avoid internal-MMC scanning/mapping, configure Wayne’s USB host/VBUS/PHY behavior, provide a USB boot target, and keep its environment in RAM/defaults rather than `saveenv` to failed eMMC. U-Boot’s standard bootflow machinery can scan and boot a selected device once the board/controller path actually works.[18]

U-Boot’s phone guide explicitly warns about early probe failures and recommends getting Linux booting first; it documents temporary `fastboot boot u-boot.img` as a development path.[10]

**Crucial limit:** if stock Fastboot rejects the **boot command itself** or enforces an incompatible signature policy, wrapping U-Boot in another Android boot image does not bypass it. U-Boot is useful when image-specific Linux bring-up is the problem, not when the RAM-entry mechanism is unavailable.[10][24]

## 3. Ranked options for the reported write-failed unit

Ranking favors no intentional internal-storage writes, reuse of known Wayne software, and the shortest path to OpenWrt—not bootloader novelty.

| Rank | Option | Feasibility and limits |
|---:|---|---|
| 1 | **Stock `fastboot boot` of kernel + initramfs, Linux mounts USB rootfs** | Best conditional route. Requires working early boot reads, accepted image/unlock policy, and actual USB host/storage support. PC needed each cold boot; flash drive becomes the OS disk only after Linux starts.[23][24] |
| 2 | **Use the already-booted OrangeFox kernel to mount/chroot USB OpenWrt userspace** | Potentially the least disruptive diagnostic if recovery already has OTG, storage, shell, and compatible arm64/kernel support. A chroot is not a new kernel boot or a clean OpenWrt PID-1 system. No evidence was retrieved for this unit’s OrangeFox build; do not promise it. |
| 3 | **RAM-load Wayne-adapted U-Boot, then load kernel/initramfs/DTB from USB** | Credible longer-term second-stage solution using existing SDM660 and Wayne leads, but host mode, USB boot targets, and no-MMC preboot behavior still need validation.[6][9][13] Same PC/early-chain dependency as rank 1. |
| 4 | **Existing readable boot/recovery → initramfs mounting USB rootfs** | Best autonomous architecture *if already installed*, or if one safe write becomes possible after repair. It cannot be newly installed when every eMMC write fails. Existing OrangeFox would need an already-supported script/exec hook; installing a ZIP normally writes partitions and is not a RAM-boot substitute. |
| 5 | **Adapt experimental SDM660 lk2nd and implement USB host/MSC block boot** | Possible development project, low value for this rescue. Existing lavender target is not Wayne-tested, MMC initialization may assert, and no USB block backend was found.[20][21][22] |
| 6 | **EDL/Sahara RAM research or hardware storage repair** | Fallback if earlier stages fail. EDL can receive an accepted signed programmer without normal Android boot, but a Firehose programmer is not automatically a Linux loader. An eMMC-free chain would need exact-device authentication, DDR/security/firmware initialization, and a proven payload handoff; none was established here.[17] |
| 7 | **Passive USB drive directly selected by stock ROM/bootloader** | No documented Wayne/SDM660 mass-storage boot selector found. Neither Fastboot nor EDL demonstrates this capability.[17][24] Do not plan around it. |

### Why the Linux route is plausible, not yet proven

This repository already has a small `overlay-system/init` that locates eMMC `system`, mounts ext4, and performs `switch_root`.[30]

Its config fragment requests dual-role DWC3, XHCI, `USB_STORAGE`, SCSI, `BLK_DEV_SD`, ext4, and overlayfs.[29]

Those are **source requests**, not proof of the effective configuration or a working flash drive on the broken unit.

The independent Wayne OTG experiment reports host/device switching, xHCI root-hub creation, and PM660 VBUS enablement, but explicitly says **no external USB device was connected and voltage/load were not measured**.[14][15]

Its stable default remains peripheral/gadget mode.[14][15]

Therefore: a real flash-drive read/write test remains an acceptance gate, even though hardware OTG capability and host-mode code are credible leads.[14][16]

## 4. Proposed implementation and later acceptance gates

**Everything below is future work, not executed or authorized device contact in this research task.**

### A. Entry and preservation

- Establish whether recovery survives a true cold boot, whether stock Fastboot is reachable, whether it accepts a known-good RAM boot, and the existing lock/signature state. OrangeFox presence alone does not prove current unlock or `fastboot boot` support.
- Preserve any surviving recovery and required boot-chain reads. Do not unlock/relock, erase, format, repartition, install a recovery ZIP, write boot-control metadata, or flash XBL/ABL as an exploratory step.
- Distinguish the unit’s hardware revision, Wayne image format, DTB and reserved memory from jasmine/MSM8998. Reuse the repository’s Wayne image packaging and kernel ABI rather than combining random mainline DTBs with its vendor kernel.

### B. RAM bootstrap

Use a Wayne-compatible kernel and a small static BusyBox initramfs. Adapt—not simply reuse—the current eMMC bootstrap: remove its internal `system` scan and OTA/write/rollback path, and add USB selection and root handoff.[30]

Keep all pre-root drivers built in or included in the initramfs: USB core, DWC3 Qualcomm glue, host XHCI, correct USB PHY, role/extcon/PMIC/VBUS controls, SCSI disk and USB-storage, the chosen partition parser and ext4; include module dependencies before USB root is available.[29]

Mount `/dev`, `/proc`, `/sys`, and RAM scratch; wait with a finite timeout for a USB partition identified by UUID/PARTUUID/label, not a hard-coded assumption that it is always `/dev/sda1`. A timeout must leave a RAM rescue shell, not fall back to formatting or writing eMMC.

Mount the USB root and use the existing move-mount/`switch_root ... /sbin/init` pattern; initramfs is the appropriate place to locate removable root devices.[23][30]

For a clean stick ext4 can be writable; a read-only image plus RAM overlay is safer for initial tests. If mounting a previously used ext4 volume as strictly read-only, also prevent journal replay rather than assuming `ro` means zero media writes. USB preparation is a separate explicitly scoped operation on the host, never on the phone’s eMMC.

### C. One-port constraint and power

**Phone USB host mode and PC-facing ACM/ECM/Fastboot cannot operate simultaneously on the same port.** “Dual role” means selectable roles, not two roles at once; the cited Wayne experiment switches device → host → device.[14]

After Fastboot has transferred the image into RAM, it can continue executing while the operator disconnects the PC and attaches an OTG adapter/drive. The initramfs must allow time for that change. Unbind any gadget before host-mode takeover, and ensure ordinary OpenWrt gadget startup does not switch the root disk’s port back to device mode.[14][30]

Use display/UART or separately established Wi-Fi for logging after the swap, not the now-disconnected USB gadget. A normal USB hub does not make the phone a host and peripheral simultaneously. If there is no alternate console, prearrange clear display/error markers and a bounded RAM fallback.

Use a charged battery and a known-good, low-power stick or correctly isolated powered hub. Verify VBUS, connector role, real device enumeration, throughput, brownout behavior, and any charge-through arrangement; do not improvise back-feeding Y cables. Host-mode power/charging coexistence is not established by the cited role-switch test.[14][15]

### D. OpenWrt scope and success criteria

The first deliverable should be a shell/procd running on USB with no deliberate eMMC writes—not modem parity. Copy only appropriately licensed runtime firmware to the USB/initramfs where required; do not assume all services can run without readable vendor/persist/modem data. Early security/RPM firmware loaded before Linux remains a separate dependency.[17]

Disable internal-disk mounts, swap, automatic fsck, OTA/sysupgrade installers, and firmware services that write internal calibration/state until individually audited. Do not copy NV/EFS/private calibration from a different unit.

A later proof-of-concept passes only when:

1. The exact image boots from RAM without an intentional flash/unlock operation.
2. A real OTG flash drive enumerates, its root filesystem mounts, and `/sbin/init`/procd starts.
3. Mounts and write paths confirm USB/RAM usage rather than silently using internal `system`/`userdata`.
4. USB remains in host mode throughout operation; removing the drive fails safely.
5. Logs, image/kernel/config/DTB hashes, and test hardware are recorded. Recovery access is preserved.

Power-loss recovery must be tested separately: **without an already-installed suitable bootstrap, expect to resend the RAM image each cold boot**. No software uploaded now remains installed just because its root filesystem is on USB.[24]

## 5. Evidence boundary and final decision

This report establishes source-backed architecture and development leads, not a working image or verified boot on the failed unit. Branches/configuration, community reports, and our own inference are distinguished above. In particular, no source here proves a passive USB drive boots Wayne directly, or that an ordinary Firehose can launch an eMMC-free OpenWrt chain.

**Proceed with rank 1 only if early reads and RAM boot work.** The observation that OrangeFox starts makes read-only/partially readable eMMC more plausible than a completely unreadable chip, but that remains a condition to establish later.

**If early eMMC reads no longer work, the requested stock-bootloader-to-passive-USB trick has no demonstrated path.** EDL-assisted arbitrary RAM chainloading is a separate, potentially substantial research project; repair/replacement is the practical fallback, not a claim of universal physical impossibility.[17]

## Sources

[1] https://github.com/msm8916-mainline/lk2nd
[2] https://raw.githubusercontent.com/sdm660-mainline/lk2nd/main/README.md
[3] https://raw.githubusercontent.com/sdm660-mainline/lk2nd/main/Documentation/boot.md
[4] https://raw.githubusercontent.com/sdm660-mainline/lk2nd/main/Documentation/devices.md
[5] https://github.com/sdm660-mainline/lk2nd
[6] https://github.com/sdm660-mainline/u-boot/tree/main-sdm660
[7] https://raw.githubusercontent.com/sdm660-mainline/u-boot/main-sdm660/configs/qcom_defconfig
[8] https://raw.githubusercontent.com/sdm660-mainline/u-boot/main-sdm660/board/qualcomm/qcom-sdm660-phone.config
[9] https://raw.githubusercontent.com/sdm660-mainline/u-boot/main-sdm660/board/qualcomm/qcom-sdm660-phone.env
[10] https://docs.u-boot-project.org/en/latest/board/qualcomm/phones.html
[11] https://raw.githubusercontent.com/sdm660-mainline/u-boot/main-sdm660/arch/arm/dts/qcom/sdm660-xiaomi-jasmine.dts
[12] https://raw.githubusercontent.com/sdm660-mainline/u-boot/main-sdm660/arch/arm/dts/qcom/sdm660.dtsi
[13] https://github.com/jakecommon/xiaomi-wayne-debian-sdm660
[14] https://raw.githubusercontent.com/jakecommon/xiaomi-wayne-debian-sdm660/main/experiments/README.md
[15] https://raw.githubusercontent.com/jakecommon/xiaomi-wayne-debian-sdm660/main/KNOWN_ISSUES.md
[16] https://github.com/LineageOS/lineage_wiki/blob/main/_data/devices/wayne.yml
[17] https://alephsecurity.com/2018/01/22/qualcomm-edl-1
[18] https://docs.u-boot.org/en/stable/usage/cmd/bootflow.html
[19] https://raw.githubusercontent.com/sdm660-mainline/lk2nd/660-dirty/project/lk2nd-sdm660.mk
[20] https://raw.githubusercontent.com/sdm660-mainline/lk2nd/660-dirty/lk2nd/device/dts/sdm660/sdm660-xiaomi-lavender.dts
[21] https://raw.githubusercontent.com/sdm660-mainline/lk2nd/660-dirty/target/sdm660/init.c
[22] https://raw.githubusercontent.com/sdm660-mainline/lk2nd/660-dirty/lk2nd/hw/bdev/rules.mk
[23] https://docs.kernel.org/filesystems/ramfs-rootfs-initramfs.html
[24] https://android.googlesource.com/platform/system/core/+/refs/heads/main/fastboot/README.md
[25] https://raw.githubusercontent.com/jakecommon/linux-sdm660-xiaomi-wayne/main/arch/arm64/boot/dts/qcom/sdm660-xiaomi-wayne.dts
[26] https://raw.githubusercontent.com/msm8916-mainline/lk2nd/main/lk2nd/hw/bdev/mmc_sdhci.c
[27] https://raw.githubusercontent.com/sdm660-mainline/lk2nd/660-dirty/lk2nd/hw/bdev/bdev.c
[28] https://raw.githubusercontent.com/sdm660-mainline/lk2nd/660-dirty/lk2nd/hw/bdev/wrapper.c
[29] https://github.com/DevHamid/wayne-openwrt/blob/7362c41aefedbddca3e63ba285b6ce0043b039e6/kernel-config-fragment.txt
[30] https://github.com/DevHamid/wayne-openwrt/blob/7362c41aefedbddca3e63ba285b6ce0043b039e6/overlay-system/init
[31] https://www.kernel.org/doc/Documentation/devicetree/bindings/usb/qcom%2Csnps-dwc3.yaml
