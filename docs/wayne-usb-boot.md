# Wayne USB-root rescue track

Kanban: `t_d8910cac`. **Experimental infrastructure, not a qualified device boot.**
Normal eMMC builds, installers and workflows are unchanged. Do not flash this
boot image to the phone, run the normal installer, or install `vendorUP.zip` to
try this track.

## Assessment and decision

The most robust available path is **existing stock Fastboot → RAM-loaded
`boot-usb.img` → cable swap to OTG → Linux USB mass storage → OpenWrt PID 1**.
It reuses the normal release's exact Wayne vendor kernel, appended DTBs, Android
header/cmdline and matching userspace/modules; only the bootstrap and a COPY of
the rootfs change. This avoids a new bootloader/DTB port and firmware mismatch.
It is a conditional rescue architecture, not Raspberry Pi-style firmware USB boot.

Read first: [prior feasibility investigation](https://github.com/DevHamid/wayne-openwrt/blob/docs/wayne-usb-boot-emmc-readonly-t_04f503d1/docs/wayne-usb-boot-feasibility.md).
That source was read before implementation; its boot-chain research is retained,
not replaced by an assumption that OrangeFox means storage is healthy.

### Resolved unknowns, and what remains empirical

| Question | Answer / evidence boundary |
| --- | --- |
| Can SDM660 ROM/ABL reach Fastboot without working eMMC? | Not with **all early reads unavailable**, by any demonstrated path here. PBL is ROM; the ordinary XBL/ABL/security chain still needs readable storage. EDL/Sahara is host-driven recovery, not a passive USB mass-storage boot selector. We have no source proving eMMC-free stock ABL operation on Wayne. |
| But this phone reaches OrangeFox? | User-reported recovery after a true cold boot implies some boot-chain/recovery reads survive. Failure to write or read OS partitions is different from unreadable XBL/ABL. Preserve a currently running recovery; do not reboot it merely to discover whether it survives. Lock/signature policy and `fastboot boot` must be established separately. |
| Does lk2nd remove that dependency? | No. It is loaded by the existing chain as a boot image. The archived SDM660 fork's `660-dirty` target is lavender, not Wayne; its `target_sdc_init()` asserts on failed MMC init and initialization reads the partition table. Upstream's documented USB boot is **Fastboot receive**, not USB host/storage boot. |
| Can Linux root on USB? | Yes, with USB core, DWC3 MSM + PHY/PMIC, xHCI, SCSI disk, USB_STORAGE, partition parser, ext4 and overlay built in (or modules already inside initramfs). Linux 4.19 `root=PARTUUID=... rootwait rootfstype=ext4` can mount a block root; filesystem LABEL/UUID normally needs userspace lookup. This track deliberately uses userspace instead. |
| What does rootwait do with /init? | Linux executes initramfs `/init`; that process owns discovery and handoff. Kernel `rootwait` is not a substitute for a wait in `/init`. Here `/init` ignores unrelated bootloader `root=` tokens, waits 15 seconds for the cable swap and polls USB partitions up to 180 seconds. No new `root=`, `rootdelay=` or `rootwait` is injected. |
| What kernel changes? | Reuse is gated against the **embedded IKCONFIG of the actual kernel**, not merely `kernel-config-fragment.txt`. `usb-boot/kernel.config` lists built-in pre-root requirements. If the gate fails, stop: rebuild a suitable kernel in a future USB-specific CI job, applying this fragment plus Wayne PHY/PMIC/VBUS support, and pair its modules. This workflow intentionally does not silently rebuild or modify the normal lane. |
| Which raw image layout? | 1024 MiB default whole-disk image, 512-byte sectors, MBR/DOS table, one type 0x83 ext4 partition at LBA 2048 (1 MiB), label `WAYNE_ROOT`. No EFI/FAT partition is required because Fastboot supplies kernel/initramfs from RAM. GPT would also work with its parser, but adds no benefit for this small single Linux partition. |
| Is OTG/VBUS proven? | No. The normal vendor build applies existing `vbus_dwc3-supply`, non-fatal VBUS and charger diagnostic patches; non-fatal VBUS can create xHCI **without power at the connector**. Repo experiments and the independent mainline OTG report do not qualify an external stick on this broken phone. Mainline 7.x role-switch evidence is not vendor 4.19 evidence. |

## Artifacts and build isolation

`.github/workflows/build-usb.yml` is independent of `build-2410-split-rom.yml`,
`build-2512-split-rom.yml` and `build.yml`. It **repackages a completed normal
release**, rather than invoking or editing those workflows. This is intentional:
one kernel/modules identity, no second compilation or package-resolution drift.
The source release must already contain `rom-boot.img`, `rootfs.tar.gz` and the
normal flashable ZIP, and GitHub SHA256 digests for the first two. Sources and
USB commit/run/tool revisions are written to `USB-PROVENANCE.json`.

**CI discovery:** the selected normal release's embedded config has
`CONFIG_DEVTMPFS` disabled even though the normal requested fragment says `=y`.
The USB bootstrap therefore mounts tmpfs `/dev` when devtmpfs is unavailable,
runs the shipped static BusyBox `mdev -s` after mounting sysfs and on every
USB discovery iteration, and CI requires that actual applet. No normal kernel
or fragment was changed to conceal this mismatch.

Outputs:

- `boot-usb.img`: Android boot image with the source kernel/DTBs/cmdline and a
  static BusyBox USB-only `/init`. Payload roundtrip and <32 MiB gates apply.
- `rootfs-usb.img.xz`: **XZ-compressed raw whole-disk image**; decompresses to
  the configured image size (1024 MiB by default) with one MBR/DOS partition.
  `mke2fs -d` populates ext4 without mounting a host block device. Ext4 features
  unsupported by vendor 4.19 are explicitly disabled. The normal rootfs archive
  is an input only and is not modified.
- `USB-SHA256SUMS`, `USB-PROVENANCE.json`, `USB-BOOT.md`,
  `rootfs-usb.layout.json`, `usb-kernel.config`, `usb-initramfs.cpio.gz`.

Run the workflow on this branch with `source_release` selecting an existing
normal release and `publish=false` for artifact-only CI. `image_size_mib` may
be 64..16384; too small for the selected rootfs fails at filesystem creation.
After reviewing CI, `publish=true` attaches the refreshed USB assets to that same
source release and removes any old `rootfs-usb.img` raw asset after the compressed
replacement has uploaded and verified. It does not create a tag/release, edit its
notes, or overwrite normal assets. Publication reads back asset sizes/digests; the
`.xz` is the only rootfs disk image retained on the release. The GitHub UI will
expose manual dispatch normally after this workflow reaches the default branch;
until then branch push CI runs automatically, and API/CLI branch dispatch
availability is a GitHub repository constraint, not a reason to merge untested
work.

No firmware compilation or real image creation should be run on the local
research host. CI runs the packer/real filesystem tests and creates both images.
Local syntax/unit fixtures are not device or image-build evidence.

## USB preparation (destroys only the selected USB stick)

1. Download **both USB images from the same source release**, plus
   `USB-SHA256SUMS`. Verify the checksums before writing. The rootfs image is
   `rootfs-usb.img.xz`; do not substitute normal `rom-boot.img`, installer
   images or a recovery ZIP.
2. EtchDroid, balenaEtcher, and Rufus can write the `.img.xz` directly and
   decompress it during flashing. In Rufus, use raw/DD writing, not ISO mode.
   Alternatively, on Linux/macOS with `xz` installed, stream-decompress with:

   ```sh
   xzcat rootfs-usb.img.xz | sudo dd of=/dev/sdX bs=4M status=progress conv=fsync
   ```

   Replace `/dev/sdX` with the **whole USB device** (not a partition), after
   verifying its model and capacity. This destroys the selected USB stick; never
   select any phone eMMC device.
3. Ignore Android/Windows prompts to format the resulting Linux partition.
   Those systems may not understand ext4. Do not accept their repair/format.
4. The image uses only its fixed partition size; extra stick capacity remains
   unused. There is no first-boot repartition/growfs. Resize offline only if
   wanted; never resize while it is the running root disk.

The layout is conventional raw Linux disk imaging like Armbian/RPi media, but
**Wayne's stock firmware cannot discover it as a standalone bootable stick**.
EtchDroid/Etcher/Rufus writing compatibility follows from the raw sector format;
their GUI paths have not been exercised in this task. Unlike a Pi, no firmware
files on a FAT partition supply the phone's early boot stages.

## RAM boot and cable swap

Prerequisites: recoverable/unlocked/compatible existing Fastboot policy, charged
battery, known-good low-power USB stick + OTG adapter (or electrically isolated
powered hub), and a real alternate console. Do not unlock/relock, erase, format,
flash bootloaders or install anything to discover those prerequisites. There
was **no device contact** in this implementation task.

When the phone is already safely in stock Fastboot, on the Fastboot host:

```sh
fastboot boot boot-usb.img
```

After Fastboot reports successful transfer/boot, disconnect the PC cable and
attach the imaged stick using the OTG adapter. Init waits 15 seconds before
requesting host mode, then up to 180 seconds for the root. A flash-drive LED or
stale Xiaomi/OrangeFox logo is not evidence that OpenWrt reached PID 1.

`/init` uses the vendor 4.19 `a800000.ssusb/mode` ABI; it does **not** unbind
DWC3. It selects matching labeled **partitions with USB sysfs ancestry**, not
just the first `/dev/sda1`, refuses duplicate matching disks, mounts ext4
`ro,noload` (no journal replay), overlays a 256 MiB tmpfs upper, moves the
mounts and `exec switch_root ... /sbin/init`. A missing device, wrong marker,
filesystem failure or timeout leaves a RAM shell on the existing console;
there is no eMMC fallback or automatic reboot. That shell is **not an ACM
console** and may be invisible without UART/display-console support. Stock
framebuffer logos are not automatically a functioning text console.

The conservative rescue root:

- Disables gadget startup at all shipped gadget entrypoints; the one port
  cannot simultaneously connect to the PC as ACM/ECM and host the root stick.
- Disables non-allowlisted init services, including modem/rmtfs/radio/WLAN
  autostart, internal storage automount and normal OTA/sysupgrade/reset paths.
- Replaces fstools `mount_root` and the root-mount preinit hook; clears fstab
  automount/swap rules so OpenWrt cannot replace USB root with internal overlay.
- Requests block read-only for currently present eMMC block nodes before USB
  handoff. This protects ordinary Linux block writes, **not bootloader activity,
  privileged raw commands, vendor firmware, kernel bugs or future device nodes**.

This trades automatic modem/AP parity for safer first-boot qualification.
Default changes live in RAM and disappear at shutdown. Do not assume the normal
USB management IP or Wi-Fi will be usable: USB ECM is deliberately absent and
Wi-Fi needs firmware/NV/services that are not qualified on failed storage.
Use UART, or prepare and independently verify a USB-Ethernet adapter on a hub
and its network config before relying on remote access. Do not enable modem
services just to obtain a first console.

For advanced persistent USB-root use, `/init` accepts `usbroot.mode=rw`,
`usbroot.label=NAME`, `usbroot.delay=0..120`, `usbroot.timeout=1..600` when
supplied in a correctly preserved Wayne command line by the loader. Defaults
are in `usb-boot/usb-root.sh`; changing its mode for a dedicated CI build is
another option. Do not replace the full donor command line with only these
parameters. `rw` enables writes/journal replay on the **USB** disk only; the
rescue service/OTA restrictions remain. A dirty ext4 volume in default mode
is not repaired automatically; repair it offline after confirming the target.

## lk2nd / U-Boot option (research, not a shipped second bootloader)

**lk2nd:** do not install the experimental lavender SDM660 image on Wayne.
Upstream Fastboot receive can theoretically chainload a compatible image, but
no Wayne port with dead-MMC-tolerant init and USB-host MSC backend is delivered.
Its extlinux-on-ext2 support is not USB-storage support.

**U-Boot:** the `sdm660-mainline/u-boot` `main-sdm660` fork and the independent
Wayne Debian project are credible development leads. A future Wayne-specific
RAM-loaded build should remove `setup_rootdev`/userdata blkmap MMC preboot,
use RAM/default environment (never `saveenv`), enable real DWC3/XHCI/PHY and
`CONFIG_USB_STORAGE`, partition/ext4 readers, and a USB boot target. A later
validated environment could use `usb start` and `bootflow scan -lb` with
`boot_targets=usb0`, or load this **Android** image via `ext4load usb 0:1
${loadaddr} /boot/boot-usb.img` then compatible `bootm`. Addresses/image support,
Wayne DTB, VBUS and handoff must be validated; these are not copy/paste-ready
commands or a proven loader. The shipped raw root image deliberately contains
no U-Boot/extlinux bootstrap. To pursue that path, add matching boot files and
an explicitly validated boot config to a separate candidate disk.

The fork's menu `ums 0 mmc 1` exports internal storage to a PC; it is the
opposite direction and must not be used as evidence of stick boot. RAM-loaded
U-Boot/lk2nd still needs an entry mechanism; neither bypasses a rejected stock
`fastboot boot` command or an unreadable early Qualcomm chain. Without a
persistent readable bootstrap, **repeat Fastboot RAM upload after every cold
boot/power loss**. A passive stick cannot send Fastboot commands.

## Acceptance gates and honest limits

1. CI must create the compressed artifact, decompress it, verify the MBR table,
   ext4 filesystem, and boot payload, then publish/read back exact digests before
   calling it a downloadable release asset.
2. Hardware gate: the exact `boot-usb.img` must be accepted by **this** unit's
   stock Fastboot without flash/unlock. Preserve recovery access.
3. A real external drive must enumerate and sustain filesystem reads. Measure
   VBUS/load, brownouts and charging/host coexistence; do not improvise a
   back-feeding Y cable. xHCI root hubs or `mode=host` alone do not pass.
4. Confirm `/sbin/init`/procd PID 1, `/tmp/usb-root-status`, `/proc/mounts`, the
   lower disk's USB sysfs ancestry, `/sys/block/mmcblk*/ro`, no internal mounts
   or swap, and USB host role over a bounded soak. Keep UART/log capture and
   artifact hashes. Test an unplug failure and cold restart separately.
5. Only then audit NV/persist/vendor/modem/WLAN access and add capabilities.
   Do not borrow another phone's private NV/EFS/calibration. Kernel remoteproc
   firmware loading or bootloader reads can still depend on eMMC, even with
   radio userspace disabled. This track claims no physical zero-write guarantee.

**My POV:** worthwhile for a write-failed or partly readable unit with working
RAM boot; not a sound plan for a wholly unreadable eMMC. The greatest
remaining risk is USB electrical/role behavior and absent alternate management,
not the `.img.xz` format. Bootloader porting is unnecessary before Linux USB-root
works. Repair/replacement or a separate signed EDL loader investigation is the
fallback when early-chain reads fail; no eMMC-free chain is established here.

## Sources checked

- Prior repo report linked above (boot-chain distinction, archived fork source,
  existing Wayne OTA/bootstrap design, and experimental host-mode evidence).
- [Linux initramfs responsibility](https://docs.kernel.org/filesystems/ramfs-rootfs-initramfs.html).
- [Linux 4.19 root= / PARTUUID / rootwait / rootdelay implementation](https://github.com/torvalds/linux/blob/v4.19/init/do_mounts.c).
- [Fastboot RAM boot vs flash](https://android.googlesource.com/platform/system/core/+/refs/heads/main/fastboot/README.md).
- [Experimental SDM660 lk2nd MMC init/assert](https://github.com/sdm660-mainline/lk2nd/blob/db4b1bae9deaf33c6b52edf96c1f61e601df553d/target/sdm660/init.c).
- [Upstream lk2nd documented boot methods](https://github.com/msm8916-mainline/lk2nd/blob/main/Documentation/boot.md).
- [SDM660 U-Boot default MMC preboot/UMS](https://github.com/sdm660-mainline/u-boot/blob/add1fff16b06c336a13f6fe9cf40ec33e54027ca/board/qualcomm/qcom-sdm660-phone.env).
- [U-Boot Qualcomm phones / temporary Fastboot entry](https://docs.u-boot.org/en/latest/board/qualcomm/phones.html).
- [Wayne OTG experiment: explicitly no external device](https://github.com/jakecommon/xiaomi-wayne-debian-sdm660/blob/main/experiments/README.md).
- [Selected vendor driver mode_store/VBUS](https://github.com/DevHamid/LKGeek_sdm660/blob/b614188025739bf2d2829d7f102136185f47762a/drivers/usb/dwc3/dwc3-msm.c).
- [OpenWrt preinit root-mount hook](https://github.com/openwrt/openwrt/blob/openwrt-24.10/package/base-files/files/lib/preinit/80_mount_root), [fstools mount_root](https://github.com/openwrt/fstools/blob/master/mount_root.c).
- [EtchDroid raw disk writing](https://etchdroid.app/) and [ext4/format warning FAQ](https://etchdroid.app/faq/).
- [Rufus raw/DD vs ISO FAQ](https://github.com/pbatard/rufus/wiki/FAQ).
- [Armbian image-writing convention](https://docs.armbian.com/User-Guide_Getting-Started/).
