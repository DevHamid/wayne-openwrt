# Wayne charging, thermal and internal-storage capabilities

## Evidence and scope

Inspected the running ImmortalWrt 24.10.4 device over USB-ECM on boot
`f8b51fa6-ed3c-4413-a461-83d0aecaa565`. Kernel banner:
`4.19.325-LKGeek-devhamid-remastered`, built 6 December 2026 16:15:59 UTC.
`/etc/wayne-build.json` identifies source run `47671462352`, repository commit
`4969544590b49f2996c19cb4e4a4d00e95e2a47c`, kernel SHA256
`e59e3f65370c2dd374883f415544b84feb71015db14b1366063b5b46e17c6784`.
This metadata is not a claim that every current kernel branch has identical code.
The source review below is pinned independently to kernel commit
[`d7504033b3ce71586fdeaeb19ceb44cea169456b`](https://github.com/DevHamid/LKGeek_sdm660/tree/d7504033b3ce71586fdeaeb19ceb44cea169456b).
Live config, DT and sysfs were checked rather than inferred from that branch.

## Charging: supported inhibition, not true battery bypass

The live DT model is `SDM 660 PM660 + PM660L MTP, Wayne`. The physical charger
is `qcom,qpnp-smb2` on PM660; the parallel supply identifies `smb1351`.
Resolved running config includes `CONFIG_POWER_SUPPLY=y`, `CONFIG_QPNP_SMB2=y`,
`CONFIG_SMB1351_USB_CHARGER=y`, `CONFIG_QPNP_FG_GEN3=y` and
`CONFIG_SMB138X_CHARGER=y`. SMB5/SMBLITE and generic QCOM_SMBB are disabled.

Important ABI distinctions:

| Node | Actual meaning | Policy |
|---|---|---|
| `battery/capacity` | Fuel-gauge percent | Read only; never fake SOC |
| `battery/charge_control_limit` | System thermal-mitigation level, currently 0 | **Not percent**; live permissions are 0444 |
| `battery/charge_control_limit_max` | Seven thermal levels | Not a 7% limit |
| `battery/constant_charge_current_max` | Battery-profile FCC, 3,000,000 µA in sample | Do not overwrite the safety/profile vote |
| `battery/charging_enabled` | Longcheer wrapper around input suspend | Not bypass; do not use |
| `battery/input_suspend` | Votes USB input current to zero, suspends DC | Would stop external input; do not use |
| `qcom-battery/restrict_cur` | Restricted FCC in µA | Set only 0 while this controller owns the restriction |
| `qcom-battery/restrict_chg` | Enables a separate FCC vote and disables parallel charging | Audited inhibition mechanism |

Source: [`qpnp-smb2.c`](https://github.com/DevHamid/LKGeek_sdm660/blob/d7504033b3ce71586fdeaeb19ceb44cea169456b/drivers/power/supply/qcom/qpnp-smb2.c)
`smb2_batt_get_prop/set_prop`, [`smb-lib.c`](https://github.com/DevHamid/LKGeek_sdm660/blob/d7504033b3ce71586fdeaeb19ceb44cea169456b/drivers/power/supply/qcom/smb-lib.c)
`lct_set_prop_input_suspend`, `smblib_set_prop_input_suspend`, and
[`battery.c`](https://github.com/DevHamid/LKGeek_sdm660/blob/d7504033b3ce71586fdeaeb19ceb44cea169456b/drivers/power/supply/qcom/battery.c)
`restrict_cur_store`, `restrict_chg_store`, `pl_fcc_vote_callback`,
`pl_fcc_main_vote_callback`. The restriction vote is separate from thermal,
JEITA and battery-profile votes. Releasing it does not defeat those protections.

The [SMB2 binding](https://github.com/DevHamid/LKGeek_sdm660/blob/d7504033b3ce71586fdeaeb19ceb44cea169456b/arch/arm64/boot/dts/vendor/bindings/power/supply/qcom/qpnp-smb2.txt)
documents `qcom,chg-inhibit-threshold-mv` as a **voltage-at-insertion** threshold
(50/100/200/300 mV), not a runtime percentage cutoff. That property and
`qcom,auto-recharge-soc` are absent from the live charger DT. No DT or kernel
change is needed for the implemented restriction path. No batteryless-platform,
ship mode, BATFET, raw PMIC register, float voltage, fast-charge override or
thermal/JEITA override is used.

### Implemented policy

`wayne.charge status` is read-only. `wayne.charge control` is separately
write-ACLed and accepts only a boolean `enabled`, integer `limit` 50–100,
integer `hysteresis` 2–10 and `confirmation=confirm-charge-limit`.
The Status overview includes a small native LuCI charge form; no arbitrary
exec/sysfs/UCI permission is granted to the browser. It uses existing theme/form
styles, a visible label for each input, native confirmation and explicit errors.

Default: **enabled at 90%**, hysteresis 5 percentage points (resume at 85%).
This shipped `/etc/config/wayne-charge` default applies to fresh flashes and
recovery-zip flashes, which rewrite the system. Already-flashed devices retain
their existing `/etc/config` across config-preserving sysupgrade; this change
does not overwrite their saved charge policy.

Assembly installs `S90wayne-charge`, which starts the procd charge loop. Its
first sample runs immediately, then every 30 seconds. Each `charge.uc tick`
reads UCI `enabled == '1'`, `limit`, and `hysteresis`; no control RPC or per-flash
setup is required for the shipped policy. The supported charger ABI, valid
capacity, USB presence and existing ownership checks still apply.
At or above the chosen limit it journals the
original restriction-current value in RAM, sets restricted FCC to zero, enables
the restriction, and checks main FCC=0, parallel suspended and battery input not
suspended. At or below `limit - hysteresis`, on USB detachment, invalid capacity,
disabling, or clean service stop it removes its own vote and restores the saved
restriction-current value. It refuses to take over an already-enabled external
restriction. Do not run another charge controller against the same pair.

```sh
ubus call wayne.charge status
ubus call wayne.charge control '{"enabled":true,"limit":80,"hysteresis":5,"confirmation":"confirm-charge-limit"}'
# 100% is supported too; it resumes at 95% with hysteresis=5.
ubus call wayne.charge control '{"enabled":false,"limit":80,"hysteresis":5,"confirmation":"confirm-charge-limit"}'
```

Native PMIC full-charge termination still applies when this policy is disabled.
A percentage sampler is not an overcharge safety system and is not instantaneous.
The kernel can keep reporting `Charging` at FCC=0; the UI reports the verified
restriction separately. A daemon crash may leave its last vote until procd
respawns or the device reboots; hardware safety stays in charge. A 100% ceiling
is less useful for wear reduction than 80%, and neither guarantees a fixed SOC
under load.

### Live verification

Through the actual ubus method, enable at 100% produced `inhibited:true`,
`main_fcc_ua:0`, restriction=1/current=0, parallel suspend=1,
`battery/input_suspend=0`, `usb/present=1`, `pc_port/online=1`. After one daemon
interval (35 seconds), this persisted on the same boot and USB-ECM stayed usable.
USB input current was 236,894 µA; battery current was about −29,296 µA.
Disabling restored restriction=0, restricted current=1,000,000 µA and main
FCC=3,000,000 µA. Invalid limit=101 was rejected with structured `ok:false`.
See [raw live verification](evidence/wayne-power-storage-live.txt).

This is real **charge-current inhibition**. The battery remains electrically
connected, may supply load transients/deficits, and small gauge current is not
proof of zero battery flow. True battery isolation/USB-only bypass is **not
exposed or qualified**. Do not advertise it as bypass or batteryless operation.

## Internal storage: writable Android emulated media

The read-only policy from the initial audit below is superseded by the owner's
explicit RW request. `wayne-sdcard` still discovers PARTNAME, protects existing
mounts by major:minor, refuses unsafe paths, and never formats or repairs data.
It mounts ext4 `rw,noatime,nodev,nosuid,noexec`, binds `media/0` at `/mnt/sdcard`,
and creates `/sdcard` and `/emulated/0` aliases to that view. Android media
UID/GID/modes stay unchanged. A normal ext4 mount can replay the journal; do not
use `noload` for the writable mount. Owned legacy RO mounts are released and
mounted normally, not promoted with a bind-only remount. F2FS/encrypted volumes
remain unsupported and are left untouched. `/etc/config/fstab` still disables
automount; S12 owns this mapping rather than a second fstab entry.

`/usr/lib/wayne/sdcard-mount check` requires both rw mount flags and real
create/read/remove probes through backing media and all three public paths.
`start` runs that gate and is idempotent. Root access was verified on the 25
running device; this does not grant non-root users broader Android-media access.
See [three-fix verification](cellular-storage-mesh.md) for the current evidence.

### Historical read-only audit (superseded mount policy)

Observed layout differs from old project assumptions:

- `/dev/mmcblk0p61`, PARTNAME `system`, ext4 label `wayne-system`, is `/` **rw**.
  Current `/etc/config` is on SYSTEM, not a userdata extroot.
- `/overlay` is just an empty directory. No active overlayfs/extroot mount.
- `/etc/config/fstab` disables anonymous/automatic mounts and swap. The assembler
  intentionally writes that policy. It does **not** mount userdata as `/overlay`.
- PARTNAME `userdata` is `/dev/mmcblk0p64`, ext4 label `wayne-root`, UUID
  `004bb47e-4c4a-4f21-9b17-7e3504b5a239`. It was unmounted before inspection.
  A no-journal-replay RO inspection found an existing `media/0`, not an OpenWrt
  root tree. No Android FUSE/emulated-storage service is running or needed.
- Firmware p56 is already mounted read-only. It is not user file storage.

`wayne-sdcard` at S12 discovers PARTNAME rather than hardcoding p64, requires
ext4, refuses any already-mounted userdata (major:minor mountinfo guard catches
aliases/extroot), refuses symlink/nonempty mountpoints, mounts at
`/mnt/wayne-userdata` using `ro,noload,nodev,nosuid,noexec`, and bind-mounts only
`media/0` at **`/mnt/sdcard`** with RO/nodev/nosuid/noexec enforced. No fstab change,
format, repair, partition write or journal replay. No `/data` or `/sdcard` global
symlink is needed. Encrypted/unrecognized/F2FS userdata fails closed rather than
attempting decryption or repair. Stop unmounts only mounts it owns.

Live `luci getMountPoints` reports `/mnt/sdcard` with size **51,717,160,960 bytes**,
available **50,853,560,320 bytes**. This is the entire backing filesystem's
capacity, not a separate quota or an additional disk. The stock LuCI Storage
include consumes that inventory, so it can graph the media mount without a new
probe. Both backing and bind views can appear; do not sum them. Verified
idempotent start, stop/start, actual mount flags and rejection of a dedicated
write probe. A read-only SMB share can point to `/mnt/sdcard`; no unauthenticated
SMB server/share was installed. Writable storage is deliberately deferred until
there is a verified userdata backup and an explicit RW policy. This exposes
existing files for reading, not a new writable file-server volume.

## Thermal, CPU, modem/Wi-Fi and opportunistic features

- Running config: THERMAL, THERMAL_OF, CPU_THERMAL, DEVFREQ_THERMAL,
  THERMAL_TSENS, QTI_THERMAL_LIMITS_DCVS, step-wise/user-space/low-limits
  governors and writable trips. Writable trips are capability, **not permission
  to weaken protection**. There are 31 thermal zones: PM660/PM660L, XO,
  quiet/board ADC, CPU clusters, GPU, video, modem core, camera, CDSP and battery/BMS.
  `backlight_therm=-40000` is a suspect/unconnected reading, not a useful cool sensor.
- Battery temperature was about 38 °C; thermal-zone values use millidegrees,
  battery power-supply `temp` uses tenths. `sw_jeita_enabled=1`; leave it enabled.
  DT maximum FCC is 2,900,000 µA and float 4,400,000 µV. Thermal FCC array:
  3,000,000 / 2,700,000 / 2,300,000 / 1,800,000 / 1,500,000 / 1,000,000 /
  500,000 µA; the driver adds its terminal disable level.
- Live cpufreq policies still used **reflex** at maximum 1,843,200 and
  2,208,000 kHz. Schedutil is compiled in. The installed governor does not prove
  the repository's cooler defaults were applied. Thermal tuning is a separate
  follow-up; no governor or thermal limit was changed here.
- Storage: eMMC/MMC_BLOCK/SDHCI_MSM, EXT4, F2FS, VFAT/MSDOS and OVERLAY_FS are
  built in. Ext4/F2FS encryption support does not provide missing Android keys.
  **SQUASHFS is disabled in the running config**, despite the repo fragment
  requesting it. UFS drivers are compiled but the actual storage is eMMC.
- USB storage/dual-role/configfs gadget support exists; the current cable is
  management + power via ECM/ACM. Do not switch to host mode to test storage,
  because it drops the management gadget and raises separate VBUS questions.
- Modem/WLAN remain firmware-bound QMI/QRTR + IPA and ICNSS/WLFW/qcacld paths.
  A generic kernel option is not proof of firmware features, a dual-band
  simultaneous AP, charger PD negotiation, wireless charging hardware, or safe
  batteryless use. `dc` (type Wireless) exists in the driver but no live input was
  present; its existence does not establish a wireless-charging coil.
- USB `online=0` with `pc_port/online=1` is intentional SMB2 classification for a
  PC/SDP supply. Use `usb/present` for this policy, not `usb/online` alone.

## Verification boundaries and rollback

Native ucode fixtures exercise the production controller against isolated fake
sysfs, including hysteresis, invalid readings, USB detach, external ownership,
short-count store/readback, and failed FCC rollback. Host fixtures verify byte-
exact assembly, service links, existing-mount refusal and LuCI validation/RPC
behavior. Real ubus + independent sysfs/mount readback verify the device actions.
The browser reached the actual LuCI login wall but no saved credential was
available: authenticated browser interaction/visual QA is **not claimed**.
No kernel/package was built locally. No kernel change, flash, reboot or new ROM
clean-install test was performed. The packed-rootfs gate requires the new files.

Live tests ended charge-limit **disabled** with original restriction values;
read-only media exposure and both boot services remain installed. To undo:

```sh
ubus call wayne.charge control '{"enabled":false,"limit":80,"hysteresis":5,"confirmation":"confirm-charge-limit"}'
/etc/init.d/wayne-charge stop
/etc/init.d/wayne-charge disable
/etc/init.d/wayne-sdcard stop
/etc/init.d/wayne-sdcard disable
```

Remove only the corresponding additive files/empty mountpoint directories if
uninstalling. Never remove `media/0`, format userdata or treat it as disposable
because an old diagram calls it an overlay.
