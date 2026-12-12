# Wayne charger-insertion auto-boot source audit

## Result

A Wayne-scoped kernel change now asks the PM660 PON driver to enable its USB-charger power-on source. This is the first software layer able to arm the PMIC for a later USB insertion while Linux is still running. It does not itself prove that the phone will power the application processor from a fully-off state, or that the vendor bootloader will continue into the OpenWrt boot image. Those outcomes require a device test.

## Evidence reviewed

The source pin was `DevHamid/LKGeek_sdm660` branch `feat/le9uo-switch-zstd` at commit `2b96c98e3bd3df7b9d3c67a8a4af2d7d35fae756`.

- `LKGeek_sdm660` is a Linux 4.19 kernel tree; the checked branch contains no LK/aboot source. It cannot establish the vendor bootloader's power-on policy or justify an LK patch.
- The Wayne board DTS is `arch/arm64/boot/dts/vendor/qcom/sdm660-mtp-wayne.dts`, which includes `xiaomi/wayne.dtsi`; the Wayne include chain uses the PM660/PM660L device-tree support.
- `drivers/input/misc/qpnp-power-on.c` exposes `qpnp_pon_trigger_config(PON_USB_CHG, true)`. Its comment explicitly describes this as enabling a PON source so that it can act as a power-on source. The driver maps the PMIC PON reason for USB charger insertion to a distinct reason string (`Triggered from USB (USB Charger Insertion)`).
- The PM660 SMB2 node separately exposes a runtime `usbin-plugin` interrupt. That charger interrupt is not a CPU wake mechanism by itself: it is serviced by the kernel only after the SoC has booted. The PON USB-charger source is the relevant off-state mechanism.
- The existing Wayne PON configuration did not opt into USB-charger PON. The patch adds a Wayne-only device-tree property and has the PON driver enable that source at probe. A failed register write is logged but does not prevent the rest of the system from booting.
- OpenWrt's `/init`/`overlay-system/init` already continues through the normal SYSTEM mount and `switch_root` to procd whenever the bootloader launches the kernel. The boot packer preserves the donor command line; it does not synthesize `androidboot.mode=charger`. The kernel checks for that token in two touchscreen drivers, where it skips touchscreen initialization; no OpenWrt init path implements an Android-style charger-only mode or needs a reboot-to-normal hook.

## What the source cannot establish

No checked source shows how Wayne's proprietary LK/aboot interprets the PMIC USB PON reason, whether it launches the selected boot image or stays in a bootloader charging screen, or whether it appends `androidboot.mode=charger`. If the bootloader does launch the OpenWrt kernel, this rootfs proceeds into the full OpenWrt system regardless of that token (apart from the touchscreen driver's special case). If the bootloader withholds the kernel, an OpenWrt early-boot hook cannot run; a compatible bootloader/firmware change would then be required.

The project README notes that a powered-off phone normally needs the physical power button to start again, but that note does not distinguish charger insertion from other starts. The exact present-day charger/PC-USB behavior is therefore unknown from the available source. The phone/PC bridge was reported unreachable for this task, so no on-device observation was made.

## Feasibility and remaining acceptance

The source supports a plausible PMIC-layer solution: arm the PM660 USB-charger PON source while Linux is running, then let the PMIC start the AP on a later USB insertion. This is not a software-only OpenWrt wake-up and not an SMB2 interrupt handler. The implementation is deliberately Wayne-scoped. No evidence reviewed proves a silicon limitation, but the register's off-state retention, PC-USB versus wall-charger behavior, and bootloader response remain unverified.

After a future authorized matched kernel/ROM build and installation, validate separately with a wall charger and a powered PC USB port: shut down cleanly, disconnect USB, reconnect, then confirm that the SoC starts, the kernel logs the USB PON reason, OpenWrt reaches procd, and the expected management interface appears. Read `/proc/cmdline` to record any charger-mode token. If the PMIC reports USB PON but the kernel does not start, investigate the bootloader path; if the source does not survive shutdown or no USB PON reason is recorded, investigate PMIC configuration/retention. No build, release, flash, or reboot was performed for this change.
