# Modem restart teardown investigation — t_2791da59

## Result

Root cause is a kernel lifecycle/name mismatch, compounded by service shutdown ordering. The recorded `-22` is not evidence that WDI/system-pipe teardown failed: the failing call is `ipa2_deregister_intf()` from the rmnet WWAN netdev close path.

## Device evidence (read-only capture, 12 Dec 2026)

The modem was registered and the LTE bearer was active immediately before service shutdown:

- At 08:42:40, netifd logged `starting connection`, the kernel logged `ipa_wwan_ioctl ... dev(rmnet_data0) register to IPA`, and netifd reported the modem connected, IPv4 address/route/DNS configured, and `Interface 'wwan' is now up`. Both `rmnet_ipa0` and `rmnet_data0` were logged link-up.
- At 08:42:41, while that bearer was up, the kernel logged `__ipa_wwan_close ... [rmnet_ipa0]: ipa2_deregister_intf failed -22`.
- At 08:44:45, ModemManager wrapper/monitor received TERM first. The kernel logged the same close error; netifd then logged `stopping network`, failed to reach ModemManager's D-Bus ObjectManager, could not load the bearer path, and said it was disconnecting anyway. Both links and `wwan` then went down. qmi-proxy subsequently logged a peer reset.
- Afterward `/var/run/wayne-modem/ipa-failed` existed, `mmcli -L` could not find the daemon on D-Bus, `wwan` was down/NO_DEVICE, and `rmnet_ipa0` was down. No service restart or latch clear was attempted during this investigation.

Thus the bearer was active at the first close and still active when the service-stop sequence began. The second failure was followed by netifd teardown after MM had already been killed.

## Source trace

At the tested kernel ref `feat/le9uo-switch-zstd` (`b614188`), `rmnet_ipa.c` registers the logical IPA interface with `mux_channel[index].vchannel_name` (`rmnet_data0`). `__ipa_wwan_close()` instead calls `ipa2_deregister_intf(dev->name)` on the parent device (`rmnet_ipa0`). `ipa2_deregister_intf()` in `ipa_intf.c` initializes its return to `-EINVAL` and leaves it unchanged when the name is absent from the interface list. This exactly explains the logged return. The driver already cleans the named mux-channel entries in `ipa_wwan_remove()`.

The relevant code in `feat/le9uo-switch-zstd` is otherwise identical to `adios-wayne`; the only IPA-v2 change in that comparison is `SET_NETDEV_DEV()` for QMI port pairing. OpenWrt `772414c` fixes startup readiness/replay and `0f9a8ee3` records CI evidence; neither changes the kernel close path. The requested `ipa2_teardown_sys_cb` symbol is absent from this exact source tree; the tree's system-pipe API is `ipa2_teardown_sys_pipe()`, a different path. `ipa2_disconnect_wdi_pipe()` is WDI offload (WLAN) code, not the rmnet close call that emitted this error.

## Changes prepared

- Kernel: remove the incorrect parent-name deregistration from `__ipa_wwan_close()` and keep logical mux registration until `ipa_wwan_remove()` performs its existing named cleanup. The per-boot failure latch stays fail-closed; no evidence supports clearing it on an unverified re-init.
- Userspace: patch the packaged ModemManager init script so `stop_service()` asks netifd to take `wwan` down while MM's bus is still available, waits for `up=false`, and confirms the modem reports `disabled` before procd kills MM. If teardown cannot be verified, the hook exits before the default `procd_kill` path.

## Verification and remaining gate

The kernel source-contract fixture failed before the kernel edit and passes afterward. Offline OpenWrt checks pass: `test-modem-startup.py` (4), `test-lte-readiness.py` (8), `test-2410.py` (38, one existing ARM64/emulator skip), `test-2512.py` (17), and `test-mm-parentless-ipa.py`; shell syntax and `git diff --check` pass. No local kernel build was run.

Kernel_Action run `48930764512` is in progress; its job log must still confirm it cloned `fix/wayne-rmnet-ipa-close`. Source PR [#6](https://github.com/DevHamid/LKGeek_sdm660/pull/6) and OpenWrt PR [#35](https://github.com/DevHamid/wayne-openwrt/pull/35) are open; PR #35's offline-modem check passed. Neither PR is merged. The live device is still in its pre-existing failed-latch state. Applying a matched 25.12.1 image with the kernel change requires a boot/rootfs update and reboot; this is not authorized by the current device-operation limit. Do not merge until an authorized matched-image deployment is followed by two successful ModemManager restart cycles to registered, with no new `ipa2_deregister_intf -22` and `mmcli -L` successful each time.
