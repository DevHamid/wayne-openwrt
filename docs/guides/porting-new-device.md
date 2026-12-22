# Porting OpenWrt to a New Android Phone

This guide describes a cautious, evidence-led way to turn an Android phone into an OpenWrt-based device. It generalizes the bring-up approach used for the Xiaomi Mi 6X (wayne); it is not a drop-in recipe. Boot chains, partition layouts, radio firmware, recovery support, kernel sources, and legal/regulatory constraints vary by device.

**Do not flash another device using Wayne partition names, images, addresses, firmware, or commands.** First establish that device's own recovery and partition map.

## Define the product before building

Write down the intended user experience and a test for each promise. Separate these capabilities because one does not prove another:

- kernel boots;
- a root filesystem starts and remains reachable;
- modem powers on, SIM initializes, and network registration succeeds;
- a data bearer receives address, route, and DNS;
- the phone can reach a permitted remote service;
- Wi-Fi firmware registers a PHY and an AP accepts a client;
- the client receives DHCP and can exchange traffic through WAN/NAT;
- a clean recovery install, reboot, configuration retention, recovery, and update path work.

Choose a baseline that the available vendor kernel and userspace can actually support. Record non-goals (for example, dual-band concurrency or mainline kernel work) instead of treating them as silent requirements.

## Phase 1 — Identify the exact device and preserve recovery

1. Record the commercial model, board codename, SoC, RAM/storage variants, region, modem/WLAN parts if known, Android build, bootloader state, and installed recovery.
2. Obtain the exact stock boot/recovery images and partition metadata for that model/variant. Read the device's partition labels, sizes, filesystem types, and slot/A-B layout from authoritative local or vendor evidence; do not copy partition numbers from a similar phone.
3. Confirm a working route back to stock or a known-good boot image **before** changing anything. Verify the recovery can restore the partitions the project will write.
4. Back up unique device data using an appropriate, verified method. Keep modem calibration, EFS/NV, security, and radio firmware partitions out of experimental write paths.
5. Capture hashes and provenance for source images. Treat a bootloader unlock, recovery, test image, or partition write as a separate risk decision.

**Gate:** a recovery path and the exact target variant are known before the first write. If either is unknown, stop at read-only research or RAM/temporary boot tests.

## Phase 2 — Inventory the vendor kernel and hardware interfaces

- Find the vendor kernel source, base revision, device tree, defconfig/fragments, toolchain, required firmware, and licensing obligations. Preserve a reproducible source ref and build configuration.
- Build or boot the least invasive diagnostic image first. Confirm the kernel is actually running on the target and collect console, USB, serial, and persistent crash-log evidence where available.
- Inventory drivers, buses, userspace interfaces, and kernel configuration for storage, USB gadget, display/power, Wi-Fi, modem, and networking. Distinguish built-in (`=y`) drivers from modules (`=m`) and disabled drivers (`n`).
- Build modules from the exact same kernel build as the image. Record kernel release, config hash, module vermagic, and artifact hashes. Do not install generic OpenWrt kernel modules over a vendor-kernel system.
- Check kernel feature gaps that affect userspace (netfilter/nftables, namespaces, cgroups, USB modes, filesystem support). Select firewall/services that match measured kernel capabilities rather than a distribution default.

A newer userspace can sometimes run over an older kernel, but every userspace feature that depends on a missing kernel API, netlink attribute, driver, or module is a separate compatibility test.

## Phase 3 — Establish a minimal boot and rootfs handoff

1. Prove the kernel's hardware boot with a minimal diagnostic userspace.
2. Prove a static early userspace can mount the intended system partition and execute its init. Prefer partition labels/UUIDs over assumed partition numbers when the platform supports reliable discovery.
3. Keep the early bootstrap small and auditable: mount required pseudo-filesystems, set up essential recovery/console access, validate the target rootfs, and perform a deliberate `switch_root`/handoff.
4. Test failure cases: missing partition, wrong filesystem, missing init, corrupt rootfs, and unavailable console. Failure should stop safely with useful diagnostics, not silently write another partition.
5. Separate RAM/debug images from the product image. A RAM image does not prove the persistent partition handoff or recovery installer.

Document which partitions the installer writes, formats, or leaves untouched. Keep boot and rootfs artifacts paired by a build identifier and hash. Do not use a cross-baseline tar overlay as a substitute for a clean install unless that update method is explicitly designed and tested.

## Phase 4 — Bring up modem and SIM in layers

Treat the cellular path as distinct gates:

1. Modem firmware loads and the modem subsystem stays alive.
2. Required transport/services appear (for example QRTR/QMI or the device's equivalent).
3. SIM is visible and its application/provisioning state is initialized.
4. Modem registers on a supported network.
5. A data call/bearer starts.
6. Linux receives the real interface, address, route, and DNS.
7. The phone reaches an actual service permitted by the carrier.
8. Restart, watchdog, and cold-boot behavior are tested.

Do not confuse “service connected,” “registered,” or “bearer connected” with a working IP data path. Verify the operating system's netdev and routing state, then test traffic. A carrier walled-garden, APN policy, quota, SIM entitlement, or destination filtering may look like a software fault; compare a known permitted service and retain the carrier-side uncertainty.

For vendor modems, identify the right userspace service stack and startup ordering from source and device evidence. If a DIAG channel requires an ioctl/mask handshake, a generic `cat` drain may not work. Exercise subsystem restarts and error paths before claiming modem stability.

## Phase 5 — Bring up Wi-Fi independently

Follow the actual device's bus and firmware sequence. On Wayne, WLAN firmware is coupled to modem-side QRTR services and ICNSS/WLFW; other phones may use a different architecture.

Recommended evidence order:

1. Firmware and dependent subsystem are available.
2. Service discovery/transport is working, including any required registry or service directory.
3. Firmware handshake reaches its final ready indication—not merely a connected QMI socket.
4. Driver registration produces a PHY/wiphy.
5. Userspace creates the AP interface and hostapd/netifd accepts the configuration.
6. A nearby client associates using the intended security mode.
7. DHCP, bridge membership, firewall/NAT, and client-to-WAN traffic work.
8. The complete path survives clean boot and repeated reboot.

Use the native router framework when it correctly supports the vendor driver. Keep firmware/BDF/calibration inputs authentic and board-specific; never generate placeholder MAC or calibration data. Query actual concurrency capabilities before promising multi-band operation. An advertised channel count or hostapd option alone does not prove simultaneous radios.

## Phase 6 — Build the client network and management UI

- Map AP interfaces to a logical LAN/bridge, choose a subnet that does not collide with the intended WAN/management network, and verify DHCP leases.
- Verify firewall/NAT against the actual kernel backend. Do not assume nftables is present just because a newer OpenWrt release normally uses it.
- Confirm the phone's own WAN path first, then verify AP-client traffic separately. A working phone WAN does not prove LAN forwarding; an associated client does not prove DHCP or NAT.
- Prefer native LuCI/OpenWrt configuration for ordinary network settings. For custom status pages, use narrow rpcd ACLs and read-only helpers where possible; keep write controls separate and disabled until their effect is tested on the device.
- Check management access and recovery reachability independently of the cellular/Wi-Fi path under test.

## Phase 7 — Make the build reproducible and attributable

Create one build pipeline with explicit inputs:

- source repository and pinned commit/ref;
- kernel source/ref, resolved config, toolchain, module manifest, and kernel artifact hash;
- rootfs distribution, release, package feeds, and rootfs hash;
- device variant and device tree;
- overlays, boot-image packing inputs, recovery package contents, and installer behavior;
- test results and final artifact hashes.

Build the recovery installer and update bundle as distinct products. Include checks that reject mismatched kernel/modules, wrong rootfs versions, missing init/services, unexpected partition writes, and incompatible firmware inputs. Keep a green build separate from an image install and from a physical radio test in status reporting.

## Phase 8 — Validate in ascending-risk steps

| Stage | Evidence to collect | What it does not prove |
|---|---|---|
| Static/source tests | parsers, unit/fixture tests, shell syntax, package manifests | hardware behavior |
| Image assembly | exact files, hashes, kernel/module match, partition layout | boot or runtime |
| Diagnostic/RAM boot | kernel, console, device discovery | persistent system handoff |
| Recovery install | installer logs, written partitions, boot return | radio operation or update safety |
| Runtime smoke test | init, access, storage, services | modem data or Wi-Fi client internet |
| Modem validation | SIM, registration, bearer, address/route/DNS, permitted service | Wi-Fi forwarding |
| Wi-Fi validation | PHY, secured association, DHCP, bridge, NAT, client traffic | clean-flash/reboot repeatability |
| Cold and clean boot | fresh recovery install plus repeated cold boots | interruption-safe updates unless tested |
| Update/recovery validation | exact update path, interruption tests, rollback readback, preserved config | untested hardware variants |

For every claim, label its evidence class: source-only, offline test, CI artifact, installed-image inspection, one live boot, cold reboot, fresh recovery flash, or repeated end-to-end use. Do not promote one class into another.

## Phase 9 — Troubleshoot at the first failed boundary

- **No boot:** compare a known-good donor/control image, boot logs, partition discovery, and handoff checkpoints before changing multiple variables.
- **No modem:** inspect firmware load, transport/services, startup order, SIM state, and crash evidence separately.
- **Registered but no data:** inspect bearer, interface, address, route, DNS, then a carrier-permitted endpoint; avoid treating registration as internet access.
- **Wi-Fi has no PHY:** investigate service discovery, firmware-ready, module/built-in configuration, and driver probe before editing hostapd or bridge settings.
- **Client connects but has no internet:** check association/security, DHCP, bridge, route, NAT/firewall, and carrier policy in that order.
- **Only upgraded images work:** compare clean recovery installation against the upgrade path and look for stale files/configuration that an overlay update might leave behind.
- **Repeated crash/reboot:** collect persistent logs and identify which subsystem resets first. Avoid speculative modem firmware, calibration, or protected-storage writes.

Keep a compact diagnostic packet per test: device/variant, boot image and rootfs hashes, kernel source/ref/config, build run, install method, boot ID/uptime, service states, modem/SIM status, Wi-Fi PHY/AP/client status, interface/route/firewall state, and exact test target/result.

## Wayne case study: what transfers and what does not

Wayne shows why the layers must be tested separately:

- The stable product direction is a vendor 4.19 kernel with ImmortalWrt 24.10.4 userspace; matching kernel modules are part of the same build artifact.
- The boot design is a small static bootstrap on the boot image and the full OpenWrt rootfs on a separate SYSTEM partition, installed as a matched TWRP/OrangeFox ZIP.
- The built-in LTE modem uses QRTR/IPA and requires specific startup ordering and DIAG handling.
- The WLAN firmware handshake depends on the QRTR service registry. The current fresh-flash failure was not exposed by a previously upgraded device; the registry-bearing kernel build is the current fix under test.
- The working client route is AP → `br-lan` → DHCP → legacy iptables → `rmnet_data0`; nftables is unavailable in the phone kernel.
- Single-band WPA2 Wi-Fi and the Wayne Radio status page are demonstrated on the installed system; concurrent dual-band Wi-Fi is not a supported product claim.

These are Wayne-specific observations, not assumptions for a new target. Use the index for the [Wayne technical reference](../../README.md), [current progress](../../PROGRESS.md), and detailed [topic evidence](../README.md).

## Porting completion checklist

- [ ] Exact model/variant and legal source/firmware inputs recorded.
- [ ] Recovery path, backups, and permitted partition writes documented.
- [ ] Vendor kernel boots; configuration and matching modules are attributable.
- [ ] Rootfs handoff and failure/rescue behavior are verified.
- [ ] Clean recovery install is reproducible and uses matched artifacts.
- [ ] Modem activation, registration, bearer, IP path, and carrier-permitted traffic are separately verified—or explicitly marked unsupported.
- [ ] Wi-Fi PHY, WPA2 association, DHCP, bridge/NAT, and client traffic are separately verified—or explicitly marked unsupported.
- [ ] Reboots and subsystem restarts are exercised; crash/watchdog behavior is recorded.
- [ ] Web UI configuration and access controls are checked on the device.
- [ ] Update, interruption, rollback, recovery, and configuration-retention claims match actual tests.
- [ ] Consumer status and technical reference agree; open limitations are visible before download/installation.
