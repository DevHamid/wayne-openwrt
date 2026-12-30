# Wayne Pocket Modem — Progress

**Latest verified update · 30 December 2026**

## The interface, in nine screenshots (30 Dec)

We added a showcase of the WebUI as it runs on the phone: the home summary
(battery ring, temperature, current draw), data usage, cellular modem and
radio, Wi-Fi, SMS Manager, battery and power, storage and RAM, system and
hardware, and thermal telemetry. The README gallery links each picture at full
size; the phone was on the 25.12.1 testbuild with SIM 2 on TELKOMSEL. These
pictures show the interface, not a new test result.


## Rail icon signed off (25 Dec)

The owner approved the icon on his phone (dark mode, 74 %): percentage standing in
the top opening, arc ends beside it, Wi-Fi glyph below, four signal dots in the
bottom gap. Accepted at app 1.3.28-r1.

## Wider top opening, bigger percentage (25 Dec)

The percentage now stands in a 44-degree opening cut into the top of the ring,
with the arc ends beside it and real daylight on both sides — the layout of the
owner's own 74 % shot. Installed as app 1.3.28-r1 and pinned into both builds.

## Percentage back in the top slot (25 Dec)

The number now sits between the two ends of the ring again, in a slot cut out of
the top, while the arc keeps the reference geometry (starts bottom-left, grows
clockwise). Installed as app 1.3.27-r1 and pinned into both image builds.

## Icon matched to the owner's reference CSS (25 Dec)

The rail icon now uses the reference's own geometry: the battery arc starts at
the bottom-left and grows clockwise around a 240-degree ring with a gap at the
bottom for the dots, the Wi-Fi glyph has proper cap dots, and the four signal
dots follow the ring's curve. The percentage stays in the middle. Installed as
app 1.3.26-r1 and pinned into both image builds.

## Ring now drains from the bottom (25 Dec)

The green now stays solid at the top of the ring and shrinks from the bottom
around the dots, so 85 % shows a nearly full ring with no pale notch beside the
number. Installed as app 1.3.25-r1 and pinned into both image builds.

## Ring fills from the top, dots have room (25 Dec)

Two details were still off on the phone and are now fixed: the ring's colour
starts at 12 o'clock and runs down the left side, so a nearly full battery looks
closed instead of leaving a pale notch at the top-left; and the four signal dots
have visible space around them. Installed as app 1.3.24-r1 and pinned into both
image builds.

## The battery ring icon now matches the reference (25 Dec)

The rail icon was rebuilt twice: the first attempt copied the reference picture
by eye and came out worse, so the second one measures the picture instead —
every position and size in the icon now comes from the reference image's own
pixels.

- Battery percentage sits in the gap at the top of the ring.
- Wi-Fi symbol sits in the middle, larger than before.
- The ring is two arcs with a second gap at the bottom, so the four signal dots
  sit **inside that gap** instead of merging with the ring.
- Installed on the phone as app 1.3.23-r1 and pinned into both image builds.

## v1.0 shipped an old kernel — v1.0.1 fixes it (24 Dec)

`v1.0` installed fine but the phone hung on the next cold power-on and only came
back after a forced reboot into recovery. The cause was not the ROM payload: the
build was dispatched with the workflow's stale default kernel pin, so it carried
the 7 December `adios-wayne` kernel instead of the 22 December `bar-base` kernel
the phone had been booting for a day.

- Defaults now pin the kernel the device has actually run; the comment says to
  move both values together.
- `v1.0.1` rebuilds the same tree with the right kernel. **Do not flash `v1.0`
  again** — use `v1.0.1`.

## Rail icon fixes: Wi-Fi glyph and dot alignment (24 Dec)

Two small but visible bugs in the phone's navigation rail, both reported from a
screenshot:

- The Wi-Fi symbol inside the battery ring stayed pale grey whether Wi-Fi was on
  or off. The device is an access point, so it has no signal strength of its own,
  and the icon was waiting for a number that never comes. It now lights whenever
  Wi-Fi is on.
- The four signal dots were not centred — they drifted down-left and touched the
  ring. They are now a straight row in the middle.

Shipped as app 1.3.21-r1 (install: one `apk add`, then a hard refresh). Both
assemblers now pin it, so the next ROM image carries it.

## Wi-Fi stayed silent after a cold boot — fixed (24 Dec)

Power the phone off (battery empty or a normal shutdown), power it on, and there
was no Wi-Fi at all: the interface existed but hostapd had parked it at
`AP-DISABLED` ("Failed to set beacon parameters") because the cold boot reloads
the WLAN firmware and the AP start raced it. A reboot hid the bug.

`wlan-load.sh` now checks the BSS state, not just the interface mode, and retries
the radio cycle it already used by hand. Verified on the phone: healthy boot does
nothing, a parked BSS recovers in one cycle (~8 s).

## v1.0 cut: pin 1.3.19-r1, stable release tag (24 Dec)

The ROM stops being a series of `testbuild-*` prereleases. `v1.0` is the first
stable image: pins moved 1.3.15-r1 → 1.3.19-r1, and the publish step now treats a
`v<major>.<minor>` tag as a real release (`prerelease=false`, title
"wayne v1.0 — ImmortalWrt 25.12.1") while `testbuild-*` keeps the old behaviour.

The app pin gate ran against the live feed before dispatch: apk sha256 matches,
and both the 25.12 APK index and the 24.10 opkg index list 1.3.19-r1.

## Web flashing fix: flashed and verified on the phone (24 Dec)

`testbuild-25.12.1-an-1.3.15-webfix` is installed. The image matches its release
sha256 on every hop, `--test` passed, and the install completed with settings
kept; the phone came back on USB with SSH in about four minutes.

The running system now carries the fix: `/usr/sbin/wayne-web-flash` is present
and executable, the LuCI flash page calls it instead of handing `sysupgrade`
straight to `rpcd`, and the access rules for it are in place. App `1.3.15-r1`
runs from the ROM.

What that changes for you: the *Flash image* button no longer hands the install
to a 30-second-limited job, so Continue → flash → reboot should work from the
browser. That last click is the one thing still untested — it needs the next
image uploaded through the page.

## Web flashing bug: fixed in source, next build carries it (23 Dec)

Pressing **Continue** on LuCI's *Flash image* page did nothing: the dialog went to
"Flashing…", the page refreshed, and the phone came back on the old firmware.

Cause, measured on the phone: LuCI hands the install to `rpcd`, and `rpcd` kills
that job after its 30-second limit. A Wayne install (config backup, 64 MiB boot
write, readback, reboot) needs longer, so it was being killed part-way and the
browser was left waiting for a reboot that never came. Not a bad firmware file —
the image itself passed `--test`.

Fix: the page now starts the install through a small launcher
(`/usr/sbin/wayne-web-flash`) that detaches it into its own session and returns
immediately, with output in `/tmp/wayne-web-flash.log`. Verified through the same
`rpcd` entrypoint the page uses: the call now returns in **0 s** instead of dying
at 30 s, and a 45-second install ran to completion.

Until the next build is flashed, flashing over SSH still works:
`sysupgrade --test <file>` then `sysupgrade <file>`.

Detail: [evidence note](docs/evidence/wayne-web-flash-rpcd-kill-20261223.md).

## Full ROM flashed: 1.3.15-r1 on device (23 Dec)

The sysupgrade.bin for `testbuild-25.12.1-an-1.3.15` was staged and installed over the air
to the phone. `sysupgrade --test` rc=0, config preserved, `/wayne-ota` cleaned up.

Device now runs `luci-app-wayne-modemmanager-1.3.15-r1` natively from the ROM:
- `get_all` repopulates `/var/run/wayne-radio/sim.json` from its own qmicli sample:
  `sim_cache_age_s: 154 s`, `sim_slot: 2`, `sim_switch: true`
- Modem connected on slot 2, TELKOMSEL 51010, LTE, 63% signal
- Data path active on `rmnet_data0` (fresh IPv4 lease after boot)
- Wi-Fi AP active on 2.4 GHz channel 1, hostapd ENABLED

The SIM-slot capability bug (null on fresh boot, "switching not available") is fixed
and verified end-to-end on the device.


## App 1.3.15-r1 pinned, both ROMs rebuilding (22 Dec)

The Wi-Fi page was charting zeros for an access-point-only interface; it now
charts the real client/STA link numbers. That is app `1.3.15-r1`, published to
the feed. Both assemblers pin it, and the 24.10 and 25.12 images are being
rebuilt from the same bar-base kernel that has now rebooted cleanly 28 times in
a row, so the ROM carries the fixed app out of the box.


## The reboot hang is gone on the bar-base image — 8/8 reboots clean

The phone has been rebooting itself all evening and coming back every time. On
the new image (`testbuild-25.12.1-barbase-c6f18d8`, kernel `wayne/bar-base`):

- **8 of 8 connected-state reboots returned** — 96–124 s each, every one a fresh
  uptime, modem `connected` with a default route, and zero failed QMI peeks,
  zero proxy bind failures, zero heal actions.
- **Boot is fast and quiet**: SSH answers in 29 s, the USB gadget completes in
  under 2 s, the modem connects ~105 s after boot.
- **`Resource temporarily unavailable` lines: 0** (was 16, with MM cycling
  through 15 modem objects before pairing).
- **`sysntpd` crash loop: 0** (was 9 crashes and a 5 s respawn loop).

This is the first image today built on the kernel branch the project's own
evidence names as hang-free. The earlier image tonight was built on
`feat/le9uo-switch-zstd` by mistake and hung on its first warm reboot — that
is what the new provenance check (`scripts/check-rom-provenance.py`) now
prevents.

Published:
- `testbuild-25.12.1-barbase-c6f18d8` — `wayne-sysupgrade.bin` (OTA), `wayne-openwrt-rom.zip` (recovery), `rom-boot.img`
- `testbuild-24.10.4-barbase-3330972` — same kernel, same fixes, 24.10.4 rootfs (provenance checked: `kernel_ref wayne/bar-base`, `source_run 50905103533`)

Wi-Fi radio verified receive-capable: a scan from the phone sees five neighbouring
networks, including two of the owner's (`Dev Hamid`, `Rumah06 wifi`). AP mode is
proven on air; **STA (client) connect is not yet tested** — it needs an AP to
join with credentials. **20-reboot soak finished: 20/20 clean.** Combined with the first series that is 28 connected-state reboots in a row with no hang, every one returning in 96-112 s (one at 152 s), modem `connected` with a default route, zero failed QMI peeks, zero heal actions. Two of the 20 boots logged 12 `Address in use` lines from qmi-proxy but still connected normally — a residual, not a failure.

The default kernel branch of `build.yml` is now `wayne/bar-base` (it was `feat/le9uo-switch-zstd`, the branch that hangs). Overriding it is still possible for instrumented work, with a comment warning what to expect.

**Latest verified update · 21 December 2026 (night)**

**The reboot hang was my build mistake, not a new bug.** The image installed tonight hung on its first warm reboot exactly like the ones before it. The build's own provenance file said which kernel it carried: `kernel_ref feat/le9uo-switch-zstd`. That is the kernel branch this project's own evidence identifies as the hang-prone one — the branch is the documented reason the phone hangs at the logo on reboot. The images that survived 19/19 and 32/32 reboots were built on `wayne/bar-base`. So: wrong kernel branch, same class of mistake as the wrong rootfs earlier today.

Two guards are now in place so this cannot happen silently again:

- `scripts/check-rom-provenance.py` reads a ROM zip and prints what is really inside — `openwrt_release`, `wayne-build.json`, `kernel_ref`, `kernel_sha256` — and fails when the rootfs is the 21.02.7 donor or the kernel branch is not the one expected. It is run before any install and wired into CI (`scripts/test-rom-provenance.py`, 4 checks).
- `build.yml` no longer builds or publishes a 21.02.7 image under the product ROM name.

A new ROM is building from `wayne/bar-base` (build `50905103533`, kernel ref verified in the artifact) and the 25.12.1 split-ROM is assembling from it.

**Also fixed: the time service was crash-looping every boot.** `sysntpd` logged `in a crash loop 9 crashes, 0 seconds since last crash`. Cause: the stock script still asks procd to run `ntpd` inside a jailed (ujail) sandbox with a capability list, and on this 4.19 kernel the sandbox helper aborts before `ntpd` ever starts — the 25.12 toolchain assumes a newer kernel capability set than this kernel has. The image now ships the same script with only the sandbox bundle removed (supervision kept), the same workaround already used for `dbus` and `wpad`.

**Latest verified update · 21 December 2026**

The phone is back on `barbase22` and boots ImmortalWrt 25.12.1. On a good boot everything the goal needs is real, not assumed: the modem connects with a default route, and the PC's own Wi-Fi card scanned and saw the `ImmortalWrt` access point at 100% signal on channel 1 (hostapd `ENABLED`, `wlan0` inside `br-lan`). Wi-Fi is therefore working on this image.

Two problems remain, and one of them turned out to be misdiagnosed:

- **The LTE modem still fails to appear on some boots.** After a reboot, `mmcli -L` answered `No modems were found` and `mm-netport` retried port pairing until it gave up; no data route. This is the open `modem-not-detected-after-reboot` item, reproduced today.
- **The "dead phone after reboot" may not be a phone hang at all.** The phone's USB Ethernet port gets a **new random MAC address on every boot** (`.243` → `.168`, and a different interface name each time) even though the image asks for a fixed one. Measured on the running phone: writing that setting reports success but the kernel rejects it (`No such device`) and keeps its own random value — so the PC sees a brand-new network device each boot, and a saved network profile for the old name never applies. The link can then sit "up" with no address and no SSH while the phone is perfectly healthy.
- **The hang is now located, not guessed.** While the phone was actually stuck, the PC showed the USB gadget enumerated with the Ethernet link `DOWN` and no carrier, SSH timed out, and the console printed nothing — and typing into the console got **no reply at all**. A rescue shell would have answered, so the boot process is stuck inside a kernel call, not waiting for input. The culprit is the line that binds the USB controller (`echo $UDC > $G/UDC`): it runs the gadget's pull-up, and when it blocks the phone never reaches the root filesystem. Fixed in `cf608cb`: that step now has a 30-second limit and the phone boots anyway if it is exceeded, so the worst case is losing USB for that boot (Wi-Fi and the modem still come up) instead of a dead phone. Awaiting a device reboot series to call it verified.
- **The console log we used to judge "hung" was also unreliable.** It was pinned to a fixed `/dev/ttyACM1`, which changes depending on USB enumeration order, so a boot where the phone landed on `ttyACM0` looked silent. It is now pinned to the phone's USB identity instead, and a failed boot records the PC-side link state next to the console text, so the next failure says which side broke.

Details: [`ECM random MAC evidence`](docs/evidence/wayne-usb-ecm-random-mac-20261221.md), [`barbase22 reboot evidence`](docs/evidence/barbase22-reboot-series2.json).

**Plain-English status · 20 December 2026 (evening)**

## The hang is gone on our base — 32 connected reboots, zero hangs (20 Dec)

- **Thirty-two reboots with the modem connected and data up, none of them hung.**
  Across five builds of the same kernel base: six on `barbase1`, eight on
  `barbase6`, five on `barbase10`, three on `barbase15`, ten on `barbase16`. Every
  one came back in 84–85 seconds. That is the exact condition that killed the
  newest kernel base on its very first reboot, so the difference is now clear and
  repeatable: the hang lives in the newer kernel work that our base deliberately
  leaves out.
- **The modem now comes up fast and reliably.** On the shipped `barbase19` image
  five reboots in a row came back in 84-86 seconds and the modem was connected
  with a working data route about 102 seconds after boot, with no failed
  connection attempts at all. Before, the same hardware took 200-600 seconds and
  the recovery helper had to act on the worst boots.
- **Wi-Fi now retries itself if it fails to start.** The Wi-Fi loader used to
  run once per boot: if a transient race hit it, Wi-Fi stayed down until you
  rebooted. A small supervisor now retries only failed attempts (60 s apart)
  and stops as soon as one succeeds, so a healthy boot is never touched again.
- **Airplane mode now really switches the radios off and back on.** Turning it
  on takes the modem down (Wi-Fi deliberately stays up, it is the only uplink
  left), and turning it off brings data back. Before, the modem quietly came
  back up while "airplane mode" claimed to be on, and the restore step failed
  with an IPA error because it tried to connect a modem that was already
  connected.
- **SIM switching now keeps data working.** A round trip slot 1 -> 2 -> 1 on
  the latest image reconnected on TELKOMSEL after the first switch and back on
  XL Axiata after the second, each with a working data route, without a reboot.
  The previous image dead-ended on "IPA acquire failed: File exists" because the
  data pipe was treated as a one-shot per boot while the interface it fed could
  disappear; the fix reuses the existing pipe and only re-creates the interface.
- **"SIM not detected" had a concrete cause, and it was the helper, not the SIM.**
  On a bad boot the modem manager retried the same failing step 170 times over
  five and a half minutes — it could not open the control channel because the
  helper that owns that channel had left a stray copy holding its socket. The
  modem itself was healthy the whole time: it was out of reset at 28 seconds and
  answered the IMEI query directly. Restarting the helper brought the modem up
  110 seconds later. The fix makes that restart happen by itself on the first
  failed round, and stops a stray copy from ever holding the socket again.
- **The panel boot log is still not on the screen, and I am parking it.** The
  kernel does compile the console code (a 123 KB object exists in the build), yet
  the image that ships still reports the console as off — three separate runs
  produced images of exactly the same size with the console absent. Something
  between compiling and linking drops it, and it is not what stands between us
  and a working pocket modem, so it goes behind the modem work.
- **The helper crash claim was wrong, and the correction matters.** It is not
  crashing: it fails to start because the socket is already taken, then the
  service manager starts another copy that fails the same way. That is the same
  bug as above, seen from the other side.
- **The modem still takes too long to appear — sometimes 7–10 minutes.** On a
  good boot it is connected in 84–97 seconds; on a bad one the modem object does
  not exist for 400–600 seconds. The heal now has a recovery that does not need a
  reboot (restart the control-channel helper, then the modem subsystem itself),
  so a bad boot should end in a connected modem rather than a dead phone.


## Verbose boot, a rescue that backfired, and the proxy that dies (20 Dec)

- **The phone can now show its boot log instead of a frozen Xiaomi logo.** The
  kernel had no text console at all (VT was switched off), so a stall before
  Android/OpenWrt started was invisible — the panel just kept the bootloader's
  splash forever. Turning the text console back on and printing the full kernel
  log puts the real boot progress on the screen, and the same log also streams
  over the USB cable to a PC.
- **My own rescue change made things worse, and it is reverted.** I moved the
  "modem did not appear, try again" helper earlier in the boot. Both boots on
  that build ended with no modem at all (one of them logged 76 port resets),
  while a later boot of the same build connected normally. The helper now starts
  late again and only acts on a boot that is genuinely stuck.
- **A helper process has been crashing on every boot and nobody noticed.** The
  small program that shares the modem's control channel dies with a crash
  (or a plain error exit) and the service manager gave up restarting it after
  five tries, so it stayed dead for the rest of the boot. A boot that connected
  fine did so with that process already dead, so it is not what makes the modem
  appear — but it now restarts without limit instead of dying permanently.
- **The screen now stays on for a minute** instead of 30 seconds, and the modem
  page's telemetry is answering (all four readings in under a second).

## Mid-way kernel base, app restart button, and what is still open (19 Dec)

- **The hang is not fixed yet.** On the newest kernel base the phone hangs on
  the first reboot taken with the modem connected (silent console, no USB-ECM,
  nothing in pstore). On the older lean base it survived 30+ such reboots with
  zero hangs. Two suspects were removed by test and one more by source reading;
  the hang lives in kernel work the lean base does not carry.
- **The middle base passed its reboot test twice over.** It is "build-all-rekernel"
  with only our own wayne patches on top (modem boot driver, IPA/WAN, defconfig,
  mutex assert). Fourteen reboots in total were issued only after the modem was
  connected with a data route — exactly the condition that hangs the newest base
  — and every one came back with the USB link in about 84 seconds. No hang, and
  the latest image did eight of them in a row.
- **The mux fix is in and verified.** The next image logged zero IPA teardown errors, where the
  previous one logged one right after the interface registered. So the "interface looks fine but
  nothing forwards" bug is gone at the kernel level.
- **The slow modem start has a measured cause, and part of it is ours.** About 95 seconds of it is
  the modem firmware itself coming up, which nothing can shorten. The rest was the network service
  probing the mobile interface before the modem manager was even running, then backing off further and
  further. The fix asks for the connection the moment the modem is confirmed paired, and the next image
  is measured with the same probe.
- **What is still wrong is not on the phone.** Probing the mobile interface with a packet capture
  shows our SYN packets and pings leaving with no answer at all, while DNS still answers with real
  replies. That is the operator allowing DNS only — usually no data quota or an unprovisioned SIM.
  The next step is to check the SIM's data plan, not to change the kernel.
- **What is still wrong on it: the modem is slow and not always reliable.**
  A good boot reaches "connected" with data at about 200 seconds, but on one
  boot ModemManager never produced a modem at all inside ten minutes (radio
  "online", qmi-proxy running, no IPA error). Next image adds our own
  mux-registration fix that removes the IPA teardown error, and gets measured
  with the same probe.
- **Restart modem button** (app `1.3.11-r2`): one tap writes the modem-boot
  restart, and the radio is back in about 20 seconds without rebooting the
  phone. The SIM-switch call also no longer dies at LuCI's 20-second timeout.
- **Still true:** after a SIM switch the data path (IPA) cannot be recovered in
  place — a reboot is required. The app now says that instead of timing out.


## Wi-Fi now broadcasts on 2.4 GHz, and the SIM-switch findings (18 Dec)

- **Wi-Fi**: the access point was running on 5 GHz channel 36, so 2.4-only
  phones could not see it. It now runs 2.4 GHz, channel 1, HT20, country ID
  (verified live on the device: txpower 38 dBm, clients can see it).
- **Guest AP**: dropped. The Wi-Fi chip firmware cannot run a second AP at the
  same time, so there is nothing to fix.
- **SIM switch**: the modem-manager stop guard was refusing every switch; that
  is fixed. The chosen slot is now remembered: the app (1.3.10-r1) writes
  `/etc/wayne-sim-slot` and the boot config re-activates it, verified on device
  (switch to slot 2, reboot, modem came up connected on TELKOMSEL). The modem
  still does not come back *in place* after a switch, so a reboot is required to
  use the new SIM.
- **One release page**: published as `wayne-pocket-modem-20261218` with the
  24.10.4 and 25.12.1 ROMs plus the USB rescue image and a SHA256SUMS file.

## Reboot hang: gone on the older kernel, reproduced on the newest (18 Dec)

Reboot testing, counting how many times the phone came back cleanly:

- **Older kernel base** (`build-all-rekernel` + only our wayne patches):
  **15 reboots, 0 hangs.**
- **Newest kernel base** (`beta26`): **hung on the first reboot** with the modem
  connected (screen/console silent, USB link dead). That is the hang you saw.

So the hang comes from something in the newer kernel work, not from our wayne
patches. The phone now runs the older base with the mux-registration fix
(`testbuild-25.12.1-mux1`), and the modem connects in about 4 minutes.

## Reboot hang did not appear on the older (`build-all-rekernel`) kernel (18 Dec)

The phone was flashed with a ROM built on the **lean kernel** — an older kernel
base (`build-all-rekernel`) with only the small handful of patches wayne needs,
and deliberately **without** the warm-reboot cleanup code. Then it was rebooted
three times in a row:

- all 3 reboots came back normally (about 2 minutes each, no hang)
- the modem came up **connected** every time and data worked (DNS over the
  mobile link resolved; the carrier blocks ping)

So the hang did not show up on the old kernel base in this window. That makes
the warm-reboot cleanup code in the newer base the main suspect. Next step is to
add only that one piece back to the lean kernel and reboot again — if the hang
returns, we've found it. Full numbers:
`docs/evidence/wayne-lean-kernel-reboot-test-20261218.md`.

Image used: `testbuild-25.12.1-lean1` on the releases page.

## Data-SIM switch now survives reboot (17 Dec)

The SIM switch worked but did not stick: a reboot re-activated slot 1. Fixed
both ends — the app now saves your chosen data-SIM slot, and the boot config
re-applies it, so slot 2 is still active after a reboot. (Technical details in
README.)

The goal is to turn a Xiaomi Mi 6X (wayne) into a pocket LTE modem and Wi-Fi router, using its vendor kernel and an OpenWrt-based system. This page is the short, current status; the [technical reference](README.md) holds implementation details and evidence.

## One page, three images — 24.10.4, 25.12.1 and USB (17 Dec)

All three images are on a single page:
<https://github.com/DevHamid/wayne-openwrt/releases/tag/wayne-24.10.4-25.12.1-usb-20261217>

- **ImmortalWrt 24.10.4 (opkg)** — the stable line. Recovery/sideload file
  `immortalwrt-24.10.4-wayne-openwrt-rom.zip`, over-the-air file
  `immortalwrt-24.10.4-wayne-sysupgrade.bin`.
- **ImmortalWrt 25.12.1 TESTBUILD (apk)** — same vendor kernel, newer userspace.
  `immortalwrt-25.12.1-testbuild-wayne-openwrt-rom.zip` and
  `…-wayne-sysupgrade.bin`. Still a testbuild: no community apps, no third-party
  themes, and not hardware-qualified.
- **USB rescue (experimental)** — `usb-boot-usb.img` +
  `usb-rootfs-usb.img.xz`. Boots from USB with a throwaway overlay and no
  persisted config; it has never been booted on the phone.

Both ROM images now carry app **1.3.8-r1** and the **QRTR EAGAIN fix**: the
modem's control connection used to fail on a busy boot (`Resource temporarily
unavailable` → crash loop → no modem), and now retries cleanly. Both were built
in parallel from the same commit, reuse the same kernel run (49979968106, ref
`feat/le9uo-switch-zstd`), and were verified inside the image.

I opened both `wayne-sysupgrade.bin` files and checked what is inside them: app
version 1.3.8-r1, kernel `feat/le9uo-switch-zstd`, the diag reader, the modem
crash guard, the modem quiesce helper, the radio boot re-apply, and the new page
bundle (fade animation + the band/mode persistence strings).

**The modem is healthy but the manager can't control it.** The modem boots online and
`qmicli` works, but ModemManager keeps failing with `Failed to send QRTR message: Resource
temporarily unavailable` (EAGAIN on the QMI proxy's QRTR socket) and can't register the
modem. A worker confirmed the root cause on the device and left detailed notes in
`docs/evidence/wayne-mm-qrtr-eagain-20261216.md`. The phone's USB link dropped again, so the
next step is to plug it back in and verify the fix.

**The SIM card was being activated with the wrong fingerprint.** The phone sends a
provisioning "activate" command to the SIM before it starts the modem service,
and it was using a placeholder ID. The real SIM in the slot has a different ID,
so the modem rejected the activation and refused to start the service — which is
why the modem looked dead. The activation now uses the ID the card actually
reports, and the modem accepted it (verified on the device).

**The modem was never gone — it was switched off.** When the SIM switch went
wrong, the modem's own control channel was left in a "shutting-down" state. The
phone then looked dead: the boot check waited three minutes, gave up, and never
started the modem service at all — so the only way back was a power cycle, which
is exactly what you were doing. One command puts the modem back online in place.
That is now part of the boot path and of every retry the app makes, so a failed
switch no longer costs you a reboot.

**Crash logs now survive the crash.** The phone keeps the kernel's last words in
a small reserved memory area, but the next crash overwrites them and the old copy
only held the console output — which is empty when nothing is plugged into the
serial port. A new boot-time service now copies every crash record to
`/wayne-state/crash/<timestamp>/`, writes a one-line summary of the panic, keeps
the last three, and clears the area so the next crash is clean. When the modem
dies again, the reason is on disk instead of gone.

**Not done, on purpose:** nothing here was flashed or booted. The update path is
the same as before — copy the sysupgrade file to the phone, `sysupgrade --test`
first, then `sysupgrade -c` to keep your settings. Your call when to do it.

**Updating is now one command on your PC.** `scripts/device-ota-run.sh` downloads
the file to the PC, checks it against the release checksum, copies it to the
phone, runs the safety test, installs only if you asked for it, waits for the
phone to come back, and then runs the full read-only check-up and saves the
result. It refuses to install when the checksum is wrong or the safety test
fails, and it will not power-cycle the phone while the update is still working —
that wait is normal, not a hang. `--install` is the only thing that touches the
phone; without it the run just validates the image.

## Guest Wi-Fi: DBS route disproven live; dual-beacon WMI 158 probe in CI (17 Dec)

Live test (17 Dec) disproved the DBS route: with the primary 5G AP up, a guest
2.4G vif (`phy0-ap0`, freq 2437) was created concurrently (`iw dev` showed both
APs), but its beacon start failed with the exact same `Failed to set beacon
parameters` as the same-band case. In `policy_mgr_allow_sap_go_concurrency()`,
a 2nd SAP is rejected whenever DBS is not hw-capable, regardless of band — so the
cross-band failure proves `policy_mgr_is_hw_dbs_capable()==false`. This agrees
with the 12-03 read-only vendor query (`DRV_DBS_CAPABILITY_DISABLED`). INI
`gDualMacFeatureDisable`=6 already permits DBS by INI, so the block is at the
FW/hw-mode/service level.

The remaining route is WMI dual-beacon service 158 (same-channel) / 159
(different-channel). No runtime service-bit read is exposed on this build, so an
instrumented kernel (`debug/wayne-dual-ap-probe-20261217`, a5d91b351) logs the
service bits and the gate verdict at SAP-start. CI run 49973089298. Once the
artifact is built, flash OTA and read `dmesg | grep qcacld-probe`. If 158=1 →
same-band guest is the route; if 158=159=0 and dbs=0 → no route on this firmware.

Evidence: `docs/evidence/wayne-guest-ap-dbs-disproven-wmi158-probe-20261217.md`.
The guest stays off by default; primary `wlan0` verified alive after every probe.


Live re-check on 25.12.1-beta18 overturned the earlier "driver caps APs at 1"
premise. `iw phy phy0 info` reports `#{ AP } <= 3` (and a `STA + 2×AP`
combo), so the interface-combination layer is fine — the second AP's **vif is
created and bridged**. The failure is in SAP beacon start (`hostapd: Failed to
set beacon parameters`), gated by `policy_mgr_allow_sap_go_concurrency()` in
qcacld-3.0: a second same-band SAP is only allowed if the firmware exposes the
WMI dual-beacon-on-single-MAC service
(`WMI_SERVICE_DUAL_BEACON_ON_SINGLE_MAC_SCC_SUPPORT`, service 158) or DBS with
a different band. Both SAPs share `radio0`/5GHz, so this is a driver/FW
capability gate, not a config knob and not the 4IceG LuCI tree. Evidence:
`docs/evidence/wayne-guest-ap-single-vap-limit-20261216.md`. The BSSID pin
stays; the guest remains off by default. Note: the live verification probe left
the phone's USB-ECM mgmt link down (SoC alive); safe restore (guest disabled) is
pending device return.

## Guest Wi-Fi: real fix landed, still off by default (15 Dec)

The guest network was left off because its second access point was created with
an invalid hardware address (`00:00:00:00:00:00`), which made the whole radio
fail and took the main network off air. That cause is now fixed in the code:
before the Wi-Fi starts, the loader gives the guest AP its own valid, distinct
address derived from the radio's real MAC. The guest network is **still off by
default** — it only gets re-enabled once a device run proves you can see the
guest network from a second phone while the main one stays up.

## Band/mode persistence control restored (15 Dec)

The redesigned Cellular page lost the "keep band/mode after reboot" switch that
the legacy radio page had. It is back, inside the Cellular → network-mode card,
and it is on by default: "Apply a band or mode, store one policy, save it to
UCI, re-apply at boot after registration." The switch writes the UCI flag
`wayne-radio.main.reapply_boot`; the boot helper restores the saved policy after
the modem registers. What is guaranteed is UCI as the durable record of intent —
the modem's own NV persistence is not verified and is not claimed.

## SIM 2: guard shipped, and the real fault found on the phone (15 Dec)

Trying to switch to SIM 2 had left the phone with no operator and no signal at
all, and it took a reboot to get service back. The app now checks that the target
card is actually usable before it accepts a switch, waits up to 20 seconds, and
puts the old SIM back automatically if the new one never comes up — reporting
"target SIM not ready" instead of leaving you without a signal.

That version (`1.3.3-r1`) is out, and the phone is running it: the update
installed over the air, kept the settings, and came back with the modem healthy —
TELKOMSEL, LTE, 62% signal, data connected.

Checking it on the phone then turned up the real reason the SIM control never
worked. The app decided "which slot is active" from a small status file that only
the old dashboard page ever wrote. With that page gone, the file was never
written, so the app honestly answered "no slot" and "switching not available" —
and the button had nothing valid to send. The app now reads the SIM status itself
whenever that file is missing or more than three minutes old (`1.3.4`).

While verifying that fix, a second fault surfaced: the new code handed "no modem"
to the routine that locates the modem, so it quietly did nothing and the answer
stayed "no slot". Version `1.3.4-r2` passes the real modem value, and a test now
guards the mistake.

## SIM switch is crash-safe, and recovery is real (15 Dec)

A fresh owner report on the 25.12.1 beta13 image was worse than a slot guard:
tapping "switch SIM" crashed the modem permanently (it disappeared), and a forced
reboot to recover hung at the logo. Root cause was that the SIM change ran while
ModemManager was still actively watching the modem, and the "recovery" step
called a helper that is not actually installed — so once the modem crashed there
was no way back except a reboot, which then hung.

This is now fixed in software (no kernel change):

- **The switch holds ModemManager off first.** It stops ModemManager and checks
  it is really stopped before changing the SIM; if it cannot be stopped, the
  switch is refused instead of risking a crash. Then it restarts ModemManager
  and reconnects.
- **Recovery uses commands that actually exist**, and if a safe in-place restart
  is impossible it says so plainly ("needs a cold reboot") instead of pretending
  it recovered.
- **A boot guard** remembers if the modem kept failing to come up; after two
  such boots it skips auto-starting the modem, so a bad modem can no longer stop
  the phone from booting all the way to the router page.
- **Crash logs are saved before the handover to the main system**, so the next
  hang can be captured instead of guessed at.

Full technical record: `docs/evidence/wayne-sim-switch-crash-fix-20261215.md`.

What is still open: whether the card in slot 2 can actually be brought up. The
modem sees it but never finishes reading it, which points at the card or the tray
contact as much as at software. That test is next, and it is the one that can
leave the phone without service until it is power-cycled.

## Two builds, one download page — 14 Dec (beta12)
Both current builds are published on the project's Releases page, and each page
links to the other:

- **[24.10.4 build](https://github.com/DevHamid/wayne-openwrt/releases/tag/testbuild-24.10.4-beta12)** — the
  normal one, uses the older `opkg` package manager.
- **[25.12.1 TESTBUILD](https://github.com/DevHamid/wayne-openwrt/releases/tag/testbuild-25.12.1-beta12)** — the
  newer system, uses `apk`. Still a test build.

Each page has the flashable `wayne-openwrt-rom.zip` (for recovery), the
`wayne-sysupgrade.bin` update image (for a phone that already runs Wayne),
`rootfs.tar.gz` and `rom-boot.img`.

| Build | File | Size | SHA256 |
|---|---|---|---|
| 24.10.4 | `wayne-sysupgrade.bin` | 229436664 | `50ddf2915296e4977659ff6041cc938593c4dcb3d3439a13f707b84e47c071c1` |
| 24.10.4 | `rootfs.tar.gz` | 213888096 | `2f5f08642a1bbe214cedf72a484ad5023529bdb3b899ef9edd1dc19765aa1e7a` |
| 25.12.1 | `wayne-sysupgrade.bin` | 227653573 | not re-downloaded this round |
| 25.12.1 | `rootfs.tar.gz` | 213889690 | `5137508c7ec923827c0b8143787ea60d377c62b347da56b8f3b4dafe5ae832a0` |

The 24.10 update image was downloaded back and its checksum matched the release
exactly; the 25.12 numbers above come from that release's own `MANIFEST`, not
from a local re-download.

**One more thing both builds now enforce:** the update refuses to install a
bundle from the *other* system. Before this change a 24.10 image would install
happily onto a 25.12 phone, which mixes a 25.12 configuration with a 24.10
system and leaves a device that does not come back. That is exactly what
happened on 14 December (see "Where things actually stand" below).


## One app for modem, radio and dashboard — 14 Dec

The modem screens are now one installable app, `luci-app-wayne-modemmanager`,
and both builds download it from the project's own package feed instead of
carrying their own copy. So the sidebar has one row (`<hostname>'s Modem`) with
three tabs — Dashboard, Modem, Radio — instead of separate Modem and Radio
entries that could drift apart. The old `luci-app-wayne-modem` and
`luci-app-wayne-radio` files are gone from the build.

Both builds install version **1.3.1-r1**, the build that also gives the
dashboard the whole screen and puts the navigation Menu in our own rail. Earlier
builds stay published as history; 1.2.0-r2 was the last one before the chrome
change. Two
automatic checks now stop a mistake like that: one compares the pinned download
with what the feed actually publishes (for both the 24.10 and 25.12 builds), and
one confirms the finished image has exactly one Wayne app installed and no
leftover copies of the old pages. In plain terms: the build fails instead of
shipping a screen full of fake data.

Both images were rebuilt with this change and finished green: 24.10 in Actions
run 49335768491 and 25.12 in run 49335778625. Each assembly ran those two checks
against the package it had just downloaded, so the app really is inside the
images that were produced.

**Build-time checks only** — nothing above is a device result.

## Where things actually stand — 14 Dec

- **Wi-Fi broadcasts again — after finding a serious bug.** The radio itself was fine; the *guest* access point was being created with an invalid hardware address (`00:00:00:00:00:00`), which made the Wi-Fi daemon fail for the whole radio and take the main network off air with it. With the guest network switched off, `ImmortalWrt` is visible from a second radio at full strength on channel 36. The guest network stays off until the address problem is properly fixed.
- **Cellular still does not carry data.** The modem connects, `rmnet_data0` now comes up with a carrier address and a default route, and the modem driver registers the interface — but not one packet gets through (0 received, requests time out). The remaining fault is inside the modem's data engine, not routing or DNS.
- **The update that broke it was recovered.** The phone would not boot after an update from the wrong release line. It was reachable in recovery, so the correct 25.12 image was reinstalled from there: the system partition was rebuilt, the boot image was rewritten and hash-checked against the release, and the phone booted normally with your configuration intact.
- **Lesson now enforced in the build** instead of in a note: an update from the other system is refused before anything is written.

## Opening the router now takes you to the modem page — 14 Dec

Type `192.168.1.1` into a browser and you land on the **Pocket Modem** page, not on
Status → Overview. That is the page you actually open this box for: signal, data
bearer, and the connect/disconnect controls.

Nothing was hacked to do it. LuCI (the router's web UI) has no "home page"
setting, so the page you land on is simply the first item in its own menu. We
moved the Modem section to the front of that menu, which makes it both the first
tab and the landing page. The order of the tabs is now: **Modem, Status, System,
…**, and Modem now has **one** entry — the new app — instead of the old jumble of
separate modem, radio and dashboard pages.

That one app has three tabs of its own: **Dashboard** (signal, traffic, device
vitals, quick actions), **Modem & bearer** (connection state, addresses, DNS,
connect/disconnect, APN) and **Radio** (operator, cells, band, SIM slots, plus the
band/mode/SIM controls). One package, one menu entry, one permission set — so the
radio controls no longer need a different login permission from the modem page.
It degrades safely:

- If the new app is installed, you land on its Dashboard.
- If it is not installed, you get the plain stock Status → Overview page — no dead
  link, no error page, no redirect loop. The old Wayne Modem / Wayne Radio pages
  were removed on purpose: a half-installed system should not quietly show you a
  second, different modem page that behaves differently.

You can undo it: set the Modem menu order back to 30 in
`/usr/share/luci/menu.d/wayne-modem-section.json` (or in the repo's
`overlay-openwrt/usr/share/luci/menu.d/wayne-modem-section.json` before building)
and the landing page returns to Status → Overview.

Verified offline: a new test (`scripts/test-landing.py`) copies how LuCI 24.10
picks that first menu entry — including the menu alias the new app uses — and
checks the installed and not-installed cases plus the undo recipe against the real
stock menu files from the ImmortalWrt 24.10.4 release image; the image gate that
inspects a built rootfs checks the same ordering against the app's real installed
menu file. The 25.12 test build uses the same files and was checked against its own
pinned image. **Not yet verified on the phone** — this needs a build containing the
change, and no flash or reboot was done for it.

## Airplane mode no longer kills your Wi-Fi — 14 Dec

Turning airplane mode on now switches off **cellular and Bluetooth only**. The
Wi-Fi hotspot stays up, so anything already connected — laptop, TV, another phone
— keeps its link and keeps reaching the modem. Before this change the hotspot went
dark the moment you tapped the button, which left the device with no uplink at all.

Turning airplane mode off brings cellular back (and Bluetooth, if it was on).
Wi-Fi was never interrupted, so nothing is dropped and nothing needs re-enabling.
The Wi-Fi button on the modem page also stays usable while airplane mode is on:
you can still stop or start the hotspot yourself, while the cellular and Bluetooth
buttons stay locked until airplane mode is off.

The status endpoint now reports airplane mode as "verified" only when it can see
cellular off **and** Wi-Fi still up, so a claim of success can no longer hide a
dead hotspot.

Verified offline: the dashboard backend ran through the real ucode interpreter
against fake hardware (59 checks), and the modem page was rendered in a headless
browser to confirm the Wi-Fi button stays enabled and the confirmation dialog tells
the truth. **Not yet verified on the phone** — that needs a build containing this
change.
## Radio page controls are no longer greyed out — merged to main (14 Dec)

On **Network → Wayne Radio**, three things were locked for no good reason and
one control was a lie:

- **Band and network-mode selection** greyed out whenever the modem was
  *connected* — which is the normal state of a pocket modem. The page kept its
  own list of "safe" states that could never contain the real one. The backend
  now publishes that decision (`state_settable`) and the page just reads it, so
  one source of truth. A connected modem is settable: applying a mask drops the
  data bearer and the modem re-registers by itself. `connecting` stays refused
  (wait a few seconds); `searching` stays settable on purpose, because that is
  how you recover after a mask that excluded the serving band.
- **Switch to other SIM** needed a *dashboard* permission that the Radio page's
  own permission set never grants. The switch now runs through the radio write
  endpoint (`wayne-radio-ctl sim`), which reuses the already-qualified UIM
  primary-GW path, so the Radio page needs only its own write permission.
- **Arming is one click.** The arm button no longer waits for a fresh radio
  sample, and once armed the controls stay live (the arm flag is saved in UCI).
  The arm interlock itself was kept on purpose: it is what makes a wrong band
  mask survivable, so the shipped default is still "not armed".
- **Exact EARFCN / PCI lock**: the disabled `EARFCN / PCI` input is gone. Stock
  ModemManager and qmicli simply have no channel setter, so the page now says so
  in words instead of showing a permanently disabled box.
- **Boot re-apply of a saved band/mode policy is ON by default** in the shipped
  config (it survives `sysupgrade -c`; `/etc/config/` is in the keep list).

Verified offline (`node scripts/test-wayne-radio.cjs`, 25 passed;
`python3 scripts/test-2410.py`, 38 tests; `python3 scripts/test-dashboard.py`, 5
tests) and on the phone's own `ucode` with the new library (24 native checks,
no QRTR/QMI socket opened). A real captured radio snapshot replayed through both
the old and the new view shows the exact before/after: old view + connected modem
= band/mode disabled; new view = enabled, and the SIM button no longer asks the
dashboard for permission. **Not** verified: a live browser render, a real band
write, a real SIM switch, or a reboot with the new ROM — the running image still
carries the old view. [Evidence note](docs/evidence/wayne-radio-gating-20261214.md).

## Automatic low-battery shutdown — merged to main (12 Dec)

The supervised `wayne-charge` loop now defaults to a **clean poweroff at 3%**.
It requires two consecutive 30-second samples at or below the configured
`shutdown_percent`, with USB absent and battery status exactly `Discharging`;
charging, invalid, or recovered readings cannot trigger it. `shutdown_enabled`
and `shutdown_percent` are persisted in UCI and editable in the Status charge
panel. The status RPC reports the live capacity, USB presence, debounce count and
one-shot latch. The latch is written before `/sbin/poweroff` is scheduled, so a
service respawn cannot enqueue duplicate shutdowns during the same boot.

Offline native ucode and LuCI fixtures pass, including threshold firing,
charging safety, debounce reset, disabled policy, threshold validation, form
hydration and once-only scheduling. The beta7 phone was probed read-only:
capacity `100`, USB present `1`, battery status `Charging`, installed loop
present, and the existing charge status path returned `ok:true`; no poweroff,
flash, reboot, build or release action was performed.

## Charger-insertion auto-boot — PM660 PON path prepared; device gate open (12 Dec)

The kernel source exposes a USB-charger PON power-on trigger. A Wayne-only
kernel change enables it at PON probe time, so PM660 can be tested as the
off-state wake source after a future matched image boots once. The SMB2
`usbin-plugin` interrupt is only a runtime charger event and cannot wake a fully
powered-off SoC by itself. OpenWrt already reaches procd normally once LK launches
the kernel; no Android-style charger reboot hook was added.

The vendor LK/aboot source is not in the checked `LKGeek_sdm660` kernel branch,
so charger-mode selection and whether the bootloader proceeds to the kernel are
unknown. The current plug-in behavior is not confirmed by the available source;
the device bridge was reported unreachable, and no build, flash or reboot was
performed. See [source evidence and the pending device test](docs/charger-auto-boot-source-audit.md).

## 25.12 app-set parity — offline install gate (12 Dec)

The 24.10.4 inventory has 22 user-facing package identities and 19 app routes.
The observed 25.12.1 beta7 rootfs lacked Advanced, Guest WiFi, Mini Disk Manager,
SMS Manager, iStore, and Tailscale Community; the evidence and pinned image
inventories are in [`docs/evidence/apk-app-parity.json`](docs/evidence/apk-app-parity.json).

The 25.12.1 assembler now includes five native noarch APK ports from pinned 24
community IPKs, plus the existing native SMS Manager APK. The parity gate checks
installed package identities, menu routes/parents, ACLs, and real views. A real
offline APK install fixture passed on the pinned beta7 rootfs (22 package
identities, 19 routes); five parity tests and 17 assembler tests passed. Tailscale
1.106.4-r1 is repacked with only its incompatible `kmod-tun` dependency removed.

No ROM/rootfs build, release, or device action was performed. This verifies the
APK installation and app surfaces in the fixture, not a rebuilt or flashed 25.12
image; normal CI assembly remains the next image-level check.

## Modem restart teardown — root cause and fix prepared (12 Dec)

Read-only logs captured an active LTE bearer at teardown. netifd connected `rmnet_data0`; 0.5 s later the IPA parent close on `rmnet_ipa0` tried to deregister that different name and got `-EINVAL`. On service stop, ModemManager received TERM before netifd attempted to disconnect; netifd then could not reach MM's ObjectManager or retrieve the bearer path. Source confirms the return is a lookup miss: the IPA table stores mux-channel names, while `__ipa_wwan_close()` passed the parent netdev name.

The kernel fix removes that invalid close-time deregistration and preserves the named mux entry until existing driver-removal cleanup. The OpenWrt startup patch now drains the active `wwan` bearer before procd kills MM and refuses the stop if netifd/MM cannot confirm teardown. The existing fail-closed `ipa-failed` latch is unchanged. Details and the captured sequence: [restart-stability evidence](docs/evidence/wayne-ipa-restart-stability-t_2791da59.md).

Offline regression tests pass. Kernel fix is merged into `feat/le9uo-switch-zstd` (Kernel PR #6, Kernel_Action [run 48932070604](https://github.com/DevHamid/Kernel_Action/actions/runs/48932070604) green on the correct source commit, resolved config proving KSU/SusFS disabled). The OpenWrt userspace bearer-stop-ordering fix is merged to `main` (PR #35). The existing fail-closed `ipa-failed` latch is unchanged. No image was flashed and no reboot was issued by the fix work; on-device restart recovery (matched 25.12.1 deployment + two restart-to-registered cycles) is the remaining hardware gate and is the reason this change now ships in the next build for the user to verify.

## Warm-reboot hang — root cause of the missing crash logs pinned (10 Dec)

Three controlled reproductions on the new warm-reboot kernel (`feat/le9uo-switch-zstd`, run
48339914941) confirm the "reboot → stuck on logo" bug and, more importantly, **why the crash
logs always vanish**:

- The warm-reboot DTB flag (`qcom,force-warm-reboot`) **is** present in the running device tree,
  but a warm reboot **still hangs** — USB gadget enumerates, yet the ECM network never comes up
  (same fingerprint every time).
- The hang happens **before userspace init**. The `pstore`-to-disk hook cannot help, because it
  only runs once the system reaches init — an early hang leaves nothing on disk.
- Reviving the phone via a **recovery force-reboot takes a HARD reset** (PMIC reports
  "Triggered from Hard Reset"), which **power-cycles DRAM and wipes the in-memory `ramoops`** —
  the only copy of the hang's console. That is the trap: the reboot that revives the phone is
  the same one that erases the evidence.

**Conclusion:** the recovery-reboot capture loop cannot work as structured. Capturing this hang
needs either a source-level fix to the warm reset path, or a `pstore` backend that survives a
hard reset (e.g. a dedicated MTD/PMEM `pstore` partition instead of DRAM). This is tracked on
the board; see the technical reference for the full evidence.

## Warm-reboot hang — DWC3/ECM source analysis supersedes the IPA theory (10 Dec)

A source-level review of the warm-reboot USB path (kernel `feat/le9uo-switch-zstd` @
`a6b1b95e`, OpenWrt @ `6a1879e`) replaces the earlier IPA-first explanation. The device
experiment had already built, flashed and tested the IPA-v2 cleanup notifier and it did
**not** restore ECM, so no repeat IPA experiment is proposed.

- The analysis identifies a concrete **ECM error-handling defect** and several ways for the
  ACM serial port to enumerate while the ECM network stays unusable. It does **not** prove a
  single warm-only root cause: no observed register value, USB trace or blocked stack selects
  one, and "DWC3 never resets on the new boot" is contradicted by the vendor init sequence.
- Most targeted proposal: [`warm-reboot-hang-dwc3-ecm.patch`](docs/warm-reboot-hang-dwc3-ecm.patch)
  — check the previously ignored ECM notification-endpoint enable result, report data-endpoint
  activation failures, and log interface/alt-setting transitions. This is a small
  **diagnostic/correctness patch, not a verified warm-reboot repair**.
- An independent Wayne-only workaround,
  [`warm-reboot-hang-wayne-hard-reset-workaround.patch`](docs/warm-reboot-hang-wayne-hard-reset-workaround.patch),
  drops the forced-warm property for this board so ordinary reboots take the hard-reset path.
  That avoids the suspect reset class but **does not repair warm reboot** and sacrifices
  ordinary-reboot `ramoops` retention.

No device was contacted and no kernel was built, flashed or rebooted for this analysis.
Full evidence and limits: [DWC3/ECM source analysis](docs/warm-reboot-hang-dwc3-ecm.md).

## sysupgrade.bin support — platform hooks added (10 Dec)

`sysupgrade` previously refused every image with
`platform_check_image: Unable to determine upgrade device`, because Wayne has no `root=` PARTUUID
for the stock armsr hooks to detect. Added `overlay-openwrt/lib/upgrade/platform.sh`, which
accepts only the project's checksummed `WAYNEUP1` container (`wayne-sysupgrade.bin`), hands it to
`wayne-ota` (boot backed up to `boot.prev`, boot written, rootfs staged, bootstrap swaps on next
boot), and touches no modem/vendor/userdata partition. 22 offline tests pass.

## LTE boot race — CI-green guarded ROM fix, device qualification pending

**GitHub Actions passed first attempt:**
[run 48038248296](https://github.com/DevHamid/wayne-openwrt/actions/runs/48038248296)
assembled fix `772414c` into the 24.10.4 rootfs, packed/checked the boot image and
ROM ZIP, and uploaded `wayne-openwrt-2410-rom`. The existing verified kernel was
reused; no local image build ran. This is an Actions artifact, not a published
Release or an installation.

The ROM now waits for stable DMS/NAS/UIM/WDA service responses and a bound,
UP IPA parent **before each ModemManager launch**, and stops repeatedly injecting
the same net-port event during discovery. A supervised, non-respawning boot worker
and native netifd share an enable-retry guard. Native connect must pass another
paired-port/state/IPA check after registration and saved radio-policy restore.
Enable is read back, not assumed from a successful command. IPA deregistration
errors fail closed for the boot; no reset/restart/reboot loop attempts recovery.
See [implementation and limits](README.md#lte-boot-readiness-gate-8-december-2026).

The offline CI command set passed locally: 125 Python tests passed and 14
architecture/tool-dependent tests skipped; Node and shell checks passed. The seven
new readiness tests passed without skips. No local image build ran.

The new regression fixtures are offline; ROM assembly runs only in GitHub Actions.
**The phone and PC bridge were not contacted, and nothing was flashed.** This is
not yet an every-boot LTE claim: operator clean reboot/recovery, consecutive warm
and cold boots, bearer IP and permitted HTTPS traffic still need separate device
qualification. Card `t_901db358` must retain that outstanding acceptance gate.

## Adaptive dashboard on small screens

The existing shadcn-style dashboard now uses compact, fluid spacing and type
instead of desktop-sized cards on a phone. At 390px, the offline fixture's
battery card measures about 198px high instead of 305px; card padding is 12px
instead of 20px. CPU cores and signal readings reflow instead of squeezing
four/two columns into a narrow card. Wide screens retain their three-column
layout, original theme tokens and 24px card padding.

Chromium checks passed at 360/390/430px in both themes across loading, populated,
long-text and error states, with no horizontal overflow or undersized controls.
Tablet/desktop and breakpoint-edge geometry checks also passed. The dashboard
packaging test passes (native ucode is not installed here, so its backend test
is explicitly skipped). This is offline layout evidence, not a live-device
visual sign-off; screenshot analysis was unavailable (provider HTTP 403).
**CI-only 24.10 split-ROM build passed:**
[run 48039217853](https://github.com/DevHamid/wayne-openwrt/actions/runs/48039217853)
at code commit `653a173` completed helper tests, rootfs assembly, packed boot/ROM
checks and artifact upload. Details and the artifact digest are in the
[responsive evidence](docs/evidence/wayne-dashboard-responsive.md).
No local ROM build, device contact or flash was performed. Card `t_6d9dc2d0`.

## 25.12.1 assembly diagnosis — 8 December 2026

Run [47990758248](https://github.com/DevHamid/wayne-openwrt/actions/runs/47990758248)
did **not** fail its QRTR check: that shared 24/25 step succeeded with a warning.
The reused `adios-wayne` kernel records `qrtr_registry=absent`; the shipped
userspace `qrtr-ns` supplies discovery. No QRTR safety check was disabled.
The actual failure was the managed-ModemManager check: APK picked stock
`1.24.0-r11` rather than the supplied managed `1.22.0-r2512` APK. The 25 adapter
now pins that exact managed version and still rejects a wrong installed version
or missing embedded/1 backend. The regression suite also runs on assembly-only
retries. Retry [48004984159](https://github.com/DevHamid/wayne-openwrt/actions/runs/48004984159)
confirmed the managed package/backend, then found an independent account-parser
failure: Docker's real APK declares `docker:docker` without fixed IDs. The
adapter now allocates dynamic IDs like OpenWrt, preserves existing accounts,
and writes group membership/shadow entries without running target postinsts.
**Retry [48005697285](https://github.com/DevHamid/wayne-openwrt/actions/runs/48005697285)
at `8bbb76a` passed rootfs assembly and structural router checks**, then failed
because the host shell could not source the target's `jshn.sh`. The fixture now
runs the shipped shell, libraries and first-boot scripts in a PRoot + qemu target
root, with disposable config and temporary-directory binds. No odhcpd check is
skipped; missing target libraries still fail. The 25 image preseeds odhcpd's new
path schema, while 24's overlay remains unchanged and config-preservation checks
stay byte-for-byte. Host isolation regressions and a smoke test with the real,
checksum-pinned upstream 25 shell/jshn/UCI/odhcpd binaries pass (no local ROM
build). CI retry [48012941333](https://github.com/DevHamid/wayne-openwrt/actions/runs/48012941333)
passed helper tests but stopped before the native gate: the new Docker
`iptables-mod-extra` dependency needed the existing vendor-kernel APK adaptation.
That package is now in the adapter list, preserving its userspace extensions.

**25.12.1 is now CI-green and published:**
[run 48013796572](https://github.com/DevHamid/wayne-openwrt/actions/runs/48013796572)
at `26aaa5207b6d310140a7cc2bc968786e8e84138d` passed the real native first-boot
fixture, boot packing, recovery ZIP checks and publication. All ROM assembly
ran in Actions, reusing the pinned kernel and successful 25 SDK managed-MM build.
The [testbuild-25.12.1-20261208-6 prerelease](https://github.com/DevHamid/wayne-openwrt/releases/tag/testbuild-25.12.1-20261208-6)
contains the [flashable ROM ZIP](https://github.com/DevHamid/wayne-openwrt/releases/download/testbuild-25.12.1-20261208-6/wayne-openwrt-rom.zip)
and [custom sysupgrade bundle](https://github.com/DevHamid/wayne-openwrt/releases/download/testbuild-25.12.1-20261208-6/wayne-sysupgrade.bin),
plus boot/rootfs/MANIFEST and separate optional vendor firmware. Public downloads
matched their published SHA256 digests; archive/container integrity, matching
payloads, APK provenance and shipped odhcpd/jshn were verified. Hashes and
technical details are in [README.md](README.md#dual-build-line-24104-production--25121-testbuild).
25 remains an unflashed, hardware-unqualified TESTBUILD, not production.
Do not give WAYNEUP1 to native OpenWrt `sysupgrade` or LuCI upload.

## Charge limit and Android media (8 December 2026)

**Live verified:** the PM660 charger can inhibit battery charge current while
keeping USB input and USB management active. A new optional charge-limit form
on Status overview calls the narrow `wayne.charge` ubus object. Default is off;
80% with a five-point resume gap is recommended, and 100% is supported. Native
thermal/JEITA safeguards remain untouched. This is **not true battery bypass**:
the battery stays connected and may still supply the device under load.

Through real ubus calls at 100%, main charge current limit became 0 µA without
suspending USB; after a daemon interval it remained inhibited. Disabling restored
the exact original restriction settings. The test ended disabled. Tests cover
hysteresis, missing/invalid readings, external ownership and failed readback.

Existing Android `media/0` is exposed **read-only at `/mnt/sdcard`**, visible in
LuCI's native mount inventory. Start/stop/restart and write rejection passed.
No userdata format, repair, journal replay or RW mount was used. A writable share
is deferred until userdata has a verified backup. Live inspection corrected an
old assumption: configuration currently lives on the read-write SYSTEM root,
not a userdata overlay. Charging, thermal, CPU and storage capabilities/limits
are in the [capability audit](docs/wayne-power-storage-capabilities.md).

All scripts, services, method ACL, assembly wiring and packed-rootfs presence
checks are included. No kernel change/build, flash or reboot was needed.
Authenticated browser QA remains unavailable at the login wall; native LuCI
fixture tests and real ubus/device tests are separate evidence.

## Dashboard regression check (8 December 2026)

The phone had a mixture of old dashboard files and newer modem controls. Its
old screen still said SIM switching was unavailable, even though the live modem
successfully switched to the other card and back, restoring mobile data each time.
A complete updated image is being prepared so the screen and backend agree.

Bluetooth pairing is not installed. The button is now clearly named **Bluetooth
power**; its off action blocks the controller rather than pretending to disconnect
a paired device. The live power control was exercised on and off and left off.
This is not a measured battery-life claim. The dashboard also distinguishes its
on/off buttons from saved band and network-mode choices, which have a separate
optional restore-at-startup setting. Exact cell locking remains unsupported.
The new image still needs qualification. The separately installed radio
persistence helpers passed their single-reboot test below.

## SIM switching — WORKING and on-device verified

**Switch SIM is now functional.** The modem rejects the physical-slot-mapping API
used by ModemManager (`--uim-get-slot-status` → QMI NotSupported 94), but a
*separate* Qualcomm UIM operation — **Change Provisioning Session (0x0038)** with
the `primary-gw-provisioning` session type — is honored by this firmware. Moving
that session to the other populated USIM slot switches which physical card carries
the data subscription.

Verified live on 7 December 2026, both directions, through the real dashboard
control path: slot 2 → slot 1, provisioning read back, mobile data reconnected and
registered home; then reverted slot 1 → slot 2 the same way. Reversible, no reboot.
The only requirement is a present USIM with a readable AID in both slots; the
dashboard enables Switch SIM only when that holds. [Live evidence and exact
outputs](docs/evidence/wayne-sim-switch-live-verified.txt); [background
investigation](docs/wayne-sim-switch-investigation.md).

The **Wayne Radio** page offers the same switch through its own "Switch to other
SIM" button, which calls the identical confirmed dashboard control. That button
appeared permanently greyed on the running device: the installed Radio view read
the session grant as `result[1].access` after LuCI's `rpc.declare` had already
unwrapped it to a boolean, so a *granted* permission collapsed to
`dashboard_write_allowed=false`. The ACL was never the cause. Fixed in
`4fc8755`, covered by `scripts/test-wayne-radio.cjs`, and the corrected
`radio.js`/`radio-lib.uc` are deployed to the running device (no reflash).
[Root cause, UX decision and on-device deployment](docs/wayne-radio-sim-permission.md).

## LTE boot reliability investigation — not yet fixed

Six rebooted phone boots were captured. The current modem already has the right
control and data ports together; its repeated startup failure is the QMI
connection dropping and being reprobed. A separately managed proxy looked
promising on one boot, but that is not a verified every-boot fix, and a competing
modem-restart shell contaminated one baseline test. Three diagnostic boots
passed a real, TLS-verified HTTPS download over LTE; public ping failures alone
did not mean the LTE path was dead.

The next reboot, restoring the original proxy binary as a control, lost USB
network carrier and did not answer serial-console probes. The PC remains
reachable, but the phone needs recovery before testing can continue. **No
permanent LTE fix has been shipped and reliable startup remains open.** Wi-Fi
and thermal code were not changed by this investigation. See the [evidence and
remaining diagnostic rollback](docs/lte-boot-qmi-transport-investigation.md).

## Modem page now shows live data-connection details (7 December 2026)

The **Network → Wayne Modem** page had the right labels for the data connection
— interface, IP address, gateway, DNS, MTU, data received/sent, session time —
but every one of them stayed blank. The cause: the modem always keeps two
bearers. One is the "default attach" bearer the network registers the SIM on,
which reports "connected" but has no interface and no IP. The other is the real
data bearer that actually carries traffic on `rmnet_data0`. The page was reading
the first one.

The page now picks the connected bearer that also has a real interface, so those
fields fill in. Verified on the real phone: interface `rmnet_data0`, IPv4
`10.104.107.151/28`, its gateway and DNS, MTU 1500, and received/sent byte
counts that climb while data flows. An IPv6 address row was added; it shows `--`
when the carrier hands out no IPv6, as it did during this test. The LTE signal
numbers (RSRP/RSRQ/RSSI/SNR) were already live and are unchanged.

## Radio choices across reboot — combined band/mode restore VERIFIED (8 December 2026)

**Band selection and network-mode preference survived one controlled reboot.**
A distinct three-band LTE mask and a 2G/4G mode with 4G preferred matched on
both sides of the reboot. The startup restore reported success after checking
registration; mobile data connected on LTE and the Wi-Fi access point came up
without intervention. This verifies the updated helpers installed on the
working phone, not a new clean-flash image or every possible startup condition.

The phone was then returned to its recorded everyday full-band settings and
normal 2G/3G/4G mode with 4G preferred. The saved test policy was cleared,
automatic restore and radio-write permission were turned off, and LTE plus
Wi-Fi were checked again. No second reboot, flashing, recovery write or userdata
operation was performed. [Technical evidence](README.md#radio-setting-persistence-across-reboot).

### Earlier combined test — failed before the startup-timing fix

One earlier controlled reboot lost **both** distinct live choices: bands
`eutran-1|eutran-3` and mode `3g|4g;4g`. Both remained saved in UCI, but the
pre-connect hook ran while registration initially reported GSM and skipped with
"saved mode excludes current access technology or access is unknown". At uptime
130 seconds the phone was connected/home on LTE B1, with the full default band
mask and `2g|3g|4g;4g`. This is a failed restore, not a missing hook or a pass.
The original mask and mode were verified afterward; the saved test policy was
cleared and boot re-apply/radio writes returned to off. No second reboot or
late RF write was attempted in that earlier test. Its startup-timing blocker is
resolved by the deferred readiness fix and the separately authorized successful
test above; the failure record is retained rather than relabeled as a pass.
[Exact observations and native hook logs](docs/evidence/wayne-radio-persistence-20261208-fail.txt).

### Earlier band-only result (7 December 2026; does not qualify combined persistence)

The old Radio page never saved selected bands or network-mode preference. Native
network startup also reset modes before connecting. The backend now commits
verified choices to UCI, and an opt-in restore runs after registration but before
the data connection. It refuses unsafe/stale choices and disables itself if the
restored policy cannot retain registration, with one previous-policy recovery
attempt. Wi-Fi and thermal startup are untouched. Exact cell/channel lock is
still unqualified and is not replayed.

**Verified with a real reboot on the live phone.** With a saved band mask that
retains the measured serving band (`eutran-1`) and drops non-serving
`eutran-41`, and `reapply_boot=1`, one reboot produced a new boot id and
`boot-apply.json` reported `ok/applied/verified` all true ("Saved policy
restored and registration verified"). After the reboot the modem registered home
on TELKOMSEL LTE band 1 with the native data bearer up, and the live
ModemManager band mask matched the saved policy — `eutran-41` absent, `eutran-1`
retained. The device was returned to the `reapply_boot=0` shipped default with
the test policy cleared, so no standing band lock is left behind.

The reboot test surfaced two boot-race bugs that had silently disabled the
restore while the source tests stayed green, both fixed in `2035afe`:
BusyBox `flock` has no `-w` (the helper now polls `flock -n`), and
`qmicli --nas-get-rf-band-info` returns an empty active-band list in the first
seconds after registration (the serving-band guard now polls briefly, still
failing closed on a genuine QMI error). Exact cell/channel lock remains
unqualified and is not replayed. [Full writeup](docs/wayne-radio-persistence.md).

## Radio page controls — what works and what is deliberately off (7 December 2026)

The **Network → Wayne Radio** page exposes real, supported controls and does not
fake the rest:

- **Band selection and network-mode preference work.** Both are checked against
  the list this modem actually advertises, are behind an explicit "arm" step,
  and are read back from the modem after applying so the page never claims a
  change that did not take. They refuse to run while the data connection is up —
  disconnect first.
- **Exact cell/frequency lock remains disabled.** It has no qualified stock-tool
  setter. Band masks limit a frequency *range*, which is different from locking a
  channel. Switch SIM, previously blocked, is now working via UIM provisioning-session
  control (see the SIM switching section above). Each disabled control says why, on
  the page.

**Now exercised on the live modem:** distinct band and mode changes, verified
readback, one controlled reboot with both choices restored, and return to the
everyday defaults. The connected-bearer safety guard remains: live changes need
the data connection taken down first. See the combined persistence result above.

### Should Modem and Radio be one page? (recommendation)

Keep them separate. They read from different places — Modem polls the live
bearer on demand, Radio reads a cached radio snapshot with its own freshness
window — and they carry very different risk: Modem's connect/disconnect is
routine and reversible, while Radio's band/mode writes can drop service and are
armed-gated for that reason. Merging them would put a "safe to tap" panel and a
"proceed carefully" panel on one screen and blur that line. Two focused pages
under Network is the clearer UX.

### Does the modem need an IP-refresh script? (recommendation)

No. OpenWrt's modem manager integration already sets the address, route and DNS
on `rmnet_data0` when the bearer comes up, and ModemManager owns the bearer
lifecycle. A separate refresher would race both of them. If the address ever
goes stale, the correct recovery is a disconnect/reconnect, which the Modem
page's Connect and Disconnect buttons already do.

## Boot-time Wi-Fi fix — 7 December 2026

The reported “Wi-Fi disappears after reboot until I disable/enable it” bug
was reproduced on the phone. The saved access-point settings were intact.
OpenWrt tried starting Wi-Fi before the phone's wireless hardware was ready,
gave up, and did not retry when the hardware finally appeared. Reloading the
unchanged settings did not reset that failure.

The loader now asks OpenWrt to bring Wi-Fi up at the point the hardware is
ready, using its normal down/up path, and then **verifies the access point isactually in AP mode**. If OpenWrt's earlier give-up is still latched and the
interface is stuck as a client-mode device, the loader runs a single
disable/enable cycle on that radio — the same thing the manual LuCI toggle
does — so the AP is recreated and starts beaconing. This check runs once during
the existing Wi-Fi load and does nothing when the AP already came up, so it is
not a repeating restart job. It does not change the password, force
user-disabled Wi-Fi on, or restart the modem.

Verified on the real phone with the combined fix: both a cold reboot and a warm
reboot brought up `ImmortalWrt` on 5 GHz channel 36 automatically — `wlan0` in
`type AP` mode with hostapd reporting `AP-ENABLED` — with no manual Wi-Fi
toggle. Startup can take about two minutes because other existing late boot
services finish first. The WPA2 key remains `test1234`.

**Still to verify:** a clean flash of an image carrying this exact fix.
Historical clean-flash claims below are not proof that this newly reproduced
boot bug is closed on every boot path.
LTE also needs a separate healthy-boot check: one reboot during this work
showed the existing ModemManager port-pairing retry problem; no modem code or
configuration was changed for the Wi-Fi fix.

## Home dashboard delivered (7 December 2026)

The existing **LuCI Status → Overview home page** now opens with battery,
LTE signal and Wi-Fi tiles plus a shadcn-styled Android-style quick-action panel.
Live readings were verified on the real phone: actual battery sysfs, Telkomsel
LTE signal and Band 1, and the `ImmortalWrt` AP on channel 36 with hostapd client
count. Missing/stale data is identified rather than invented.

Mobile data, Wi-Fi, airplane mode and Bluetooth radio-power toggles were each
exercised off/on in the browser, with state read back and previous settings restored.
The layout was checked at 390px and 1440px in light/dark mode, with no dashboard
overflow, 44px-or-larger tap targets and measured text contrast above 4.5:1.
The existing Wayne Modem and Wayne Radio pages are unchanged.

**Limits:** Switch SIM requires a present USIM with a readable AID in both slots
and drops mobile data momentarily while it re-registers. Restart/power-off confirmations were checked and
cancelled; an actual shutdown/restart was not used as a UI test. Bluetooth toggles
radio power only. The initial device reboot/modem-unavailable interval is recorded,
not hidden. The installed shadcn header also emits an existing LuCI `String.format`
startup error, outside the dashboard module; the dashboard and actions still run.

Code, ROM assembly wiring, ACLs and regression fixtures are included together.
[Verification details and upstream references](docs/evidence/wayne-dashboard.md).

## Flashlight button restored to the home dashboard (7 December 2026)

The home dashboard's quick actions had no **Flashlight** control. Git history
shows one was never committed, so this is a new control rather than a revert.

On the real phone the rear camera torch is the Qualcomm PM660L flash LED,
driver `qcom,qpnp-flash-led-v2`, exposed at `/sys/class/leds/flashlight`
(brightness 0–255). A brief on-device write test confirmed the node drives the
real LED and returns to 0 cleanly (no stuck-on state).

The dashboard now reads that node in `status` (`flashlight.supported`, `enabled`,
`max`) and adds a `flashlight` toggle to the confirmed `control` action. It writes
full scale for on and 0 for off, then reads the brightness back before reporting
success. The torch is **not** a radio, so it stays usable in airplane mode and is
not gated by it. Verified on-device through the real `ubus call
wayne.dashboard control` path: on lit the LED (brightness 255) and off returned it
to 0, both reporting `ok:true, verified:true`. The backend ucode fixture grew from
25 to 32 checks, covering the sysfs read, on/off readback, confirmation/boolean
rejection and airplane-mode independence.

## Front and back flashlight controls (7 December 2026)

The working rear flashlight remains; the dashboard now has separate **Back
flashlight** and **Front flashlight** buttons. The phone exposes a distinct front
channel: `/sys/class/leds/led:torch_2` at the device-tree operational current of
90 mA, gated by `/sys/class/leds/led:switch_1`. The live camera device-tree
phandles and front sensor position establish the mapping. A current preset
alone is not an on state; the switch must also be enabled.

All 16 LED nodes were inventoried. Brief live ubus trials verified front-only,
back-only and both together, with independent sysfs reads. Both ended off on
the same boot; no reboot or flash was performed. Native ucode fixtures passed
39 checks. LuCI renders both controls with working confirmation dialogs, no
dashboard overflow at 390/1440px in either theme and targets at least 44px.
The existing method-scoped write ACL covers both fixed actions unchanged.
Optical confirmation of the front light is still unavailable; sysfs readback
is not a light measurement. No new ROM build/clean flash is claimed.
[Inventory, mappings, test values and limits](docs/evidence/wayne-front-back-flashlight.md).

## Community LuCI live navigation — 8 December 2026

Run `48005904979` passed with automatic community artifact resolution and was
deployed through WAYNEUP1/sysupgrade OTA. The phone reports its exact build SHA
and all seven available requested packages plus SMS Manager installed. Browser
menu-click captures show all eight entries/pages with no JavaScript errors.
The original lite-watchdog remains unsupported, not silently substituted.
Dockerman's page revealed a missing `addrtype` userspace iptables extension;
the kernel's match is present. The assembler now retains `iptables-mod-extra`
without its foreign kmod, and the overlay starts/enables the existing daemon.
The final image/device daemon result is recorded in the
[navigation evidence](docs/evidence/community-luci-navigation-20261208.md).

## Community package collector fix — 8 December 2026

The upstream advanced-settings source is buildable and produces its intended
LuCI package. The earlier SDK run created the package, but the collection script
missed it because a multiline allowlist was matched as though every name had a
space on both sides. The workflow now matches exact package names from an array,
so all requested community packages are either collected or the build fails
closed. Community SDK run `47987897198` passed; its downloaded artifact contains
all five community app packages plus their read ACLs and native menu files
(where supplied by upstream). Split-ROM run `48004571047` proved the artifact
is downloaded and injected, then exposed a separate `tailscale -> kmod-tun`
assembly blocker. The assembler now adapts only that built-in dependency:
`CONFIG_TUN=y` and `/dev/net/tun` were read on the actual phone. It retains the
Tailscale userspace package and all other dependencies. A regression verifies
that other packages and unrelated kmods are not exempted. Installation and
browser menu/open evidence require the subsequent successful image/OTA.
Run `48005158161` successfully auto-resolved/downloaded the community artifact,
then revealed `fdisk`'s virtual `libncursesw6` dependency. `libncurses6` genuinely
provides it; the resolver now follows a unique feed provider, stores only its
real opkg record, and preserves the consumer dependency. The full actual feed
closure resolves 56 added real packages with no foreign kmod reached. The
35-test assembly suite passes (one optional ARM64 emulator test skipped locally).


Added the requested LuCI apps to the ImmortalWrt 24.10 image and assessed VPNHide.

**Assembly selection (7 of 8; not proof of device installation).** `adguardhome` and `luci-app-dockerman` come from the official
24.10 feeds. `luci-app-guest-wifi`, `luci-app-store`, `luci-app-advanced` (kenzok8),
`luci-app-tailscale-community` (Tokisaki-Galaxy) and `luci-app-mini-diskmanager`
(4IceG) are not in any official feed, so a new
`.github/workflows/build-community-packages.yml` compiles them against the
**ImmortalWrt 24.10 SDK** (armsr/armv8) and uploads a `community-packages-2410`
artifact; `build-2410-split-rom.yml` takes a `community_run` input and injects it
as a local feed via `WAYNE_COMMUNITY_FEED`. All install through `assemble-2410.py`
into the opkg database (real, listable packages), not a bare tar overwrite.

**Docker host.** `luci-app-dockerman` pulls `dockerd`, whose kmod deps
(`kmod-veth`, `kmod-ipt-nat`, `kmod-ipt-nat6`, `kmod-ipt-physdev`, `kmod-nf-ipvs`,
`kmod-fs-btrfs`) and iptables/ip6tables frontends can never resolve — the armsr
target publishes no kmods. The vendor kernel already builds the essential Docker
plumbing in (`VETH`, `BRIDGE`, `OVERLAY_FS`, namespaces, cgroups, `NF_CONNTRACK`,
`NF_NAT`, `MASQUERADE`), so `assemble-2410.py` strips the unsatisfiable kmod +
frontend deps from the docker-chain control records and installs the stack. A
feed-closure probe confirmed the full engine (`dockerd`, `docker`, `docker-compose`,
`containerd`, `tini`) resolves with **no kmod reached** (~303 MiB; the 6 GB system
partition absorbs it). Gaps: btrfs storage driver, IPv6 NAT, physdev match.

**lite-watchdog — blocker, not shipped.** Needs `kmod-usb-serial` +
`kmod-usb-serial-option` (USB-serial GSM watchdog via `comgt`); the vendor kernel
has no USB-serial host driver (`CONFIG_USB_G_SERIAL` unset, no `option.ko`). A
kmod-stripped copy would be a LuCI page whose function cannot run — omitted.

**VPNHide — assessed, not integrated (not cleanly feasible).** Its backend core is
a custom **kernel** component (`/dev/vpnhide_ctrl` ioctl ABI, per-app-UID
interface/netlink/procfs/socket hiding); published modules target Android GKI
5.10–6.18, not this vendor 4.19 kernel, and a userspace `.ipk` cannot supply a
kernel feature — the daemon exits if it cannot open that device, so packaging it
alone installs a nonfunctional service. The frontend is an Android Kotlin/LSPosed
module (needs Android's framework), so a LuCI page would be a from-scratch
rewrite. Protection is local to the device hosting the apps, so a router-side
install would not hide downstream phones. Backend license is also unresolved (no
repository-wide LICENSE; some GPL-2.0 kernel files). Closest alternative: terminate
the VPN on the router (`openvpn-openssl` + `luci-app-openvpn`; `CONFIG_TUN=y` is
built in).

**25 test line — parallel build in Actions.** The new
`build-2512-split-rom.yml` targets **25.12.1**, which does provide the required
root filesystem. It reuses the same phone kernel and matching modules as 24;
a separate 25 kernel is not required. Its APK packages are handled separately,
and the Wayne-specific ModemManager is rebuilt with the 25 SDK rather than
mixing 24 packages into 25. Optional community apps, third-party themes and the
SMS LuCI app are omitted for this first test image; the normal Bootstrap theme
and Wayne pages remain. `vendorUP.zip` is still separate and optional.

**24.10.4 artifacts are published** at [testbuild-24.10.4-dual-20261208-1](https://github.com/DevHamid/wayne-openwrt/releases/tag/testbuild-24.10.4-dual-20261208-1): it includes both the recovery ZIP and `wayne-sysupgrade.bin`. The first 25 attempt is [47979341866](https://github.com/DevHamid/wayne-openwrt/actions/runs/47979341866); its SDK job passed, but assembly exposed two 25 APK metadata dependencies that the reused vendor 4.19 kernel cannot provide: `kmod-nf-conntrack-netlink` via `libnetfilter-conntrack3` and `kmod-macvlan` via `shellsync`. The adapter now strips only those dependencies from their real APK payload metadata, matching the existing 24 vendor-kernel filtering policy; the base library and shellsync utility remain installed. A new Actions run and artifact read-back are required before claiming the 25 line green. 24.10.4 remains production.

See [the dual-build technical and flashing guide](README.md#dual-build-line-24104-production--25121-testbuild).

## 8 December 2026 — LuCI Wireless login loop and missing apps

- Reproduced Wireless Edit in the browser. `iwinfo.txpowerlist(radio0)` restarts
  rpcd; subsequent authenticated RPCs return JSON-RPC -32002 and LuCI displays
  Session expired. A session access check had already granted wireless write.
  Direct radio0/wlan0/phy0 calls each reproduced the restart; freqlist and
  countrylist completed. This is session loss caused by an unsafe native query,
  not an ACL denial fixed by granting root more permission.
- Deployed the overlay ICNSS-only guard into the native Wireless page. Edit now
  renders the real SSID/security/channel form, preserves RF settings, and makes
  only TX-power read-only. Browser session/write-access check passes. The native
  library fault remains un-symbolized; the unsafe optional UI query is avoided.
- The phone was running base image commit 4969544590b49f2996c19cb4e4a4d00e95e2a47c
  and had none of the requested seven packages, menu files, or ACL files. The
  claim that installed apps were merely hidden was disproved for this device.
- The first real community CI attempt failed before producing any package: SDK
  feeds were not initialized. Source inspection also found nested standalone
  package roots, missing iStore dependency collection, an unexported OUT path,
  no per-package artifact gate, and a missing slash in the local-feed URL.
  Fixes are in the workflow/assembler; 24.10 now resolves a successful community
  artifact or fails instead of silently shipping without it. AdGuard Home is a
  daemon-only package upstream, so a narrow overlay landing page explains its
  own UI and opt-in DNS setup. iStore gets a Services alias to its real legacy
  controller; other overrides retain their existing package ACL groups.

## Where things stand

| Capability | Status |
|---|---|
| OpenWrt on the phone | **Working.** ImmortalWrt boots on the real phone. |
| SIM and LTE registration | **Working.** The SIM can be activated with one command and the modem registers on LTE. |
| Phone's own LTE data | **Working — verified on-device (6 Dec).** The modem registers on LTE (Telkomsel), the bearer connects, and real IPv4 data flows over `rmnet_data0` (bounded ping 4/4, 0% loss). |
| Wi-Fi access point | **Working — verified on-device (6 Dec).** `wlan0` comes up as a `type AP` broadcasting SSID `ImmortalWrt` on 5 GHz ch36, confirmed visible to a client. Uses WPA2 key `test1234`; changeable in LuCI under **Network → Wireless**. One band at a time. |
| Wi-Fi clients routed over LTE | **Working on the currently installed system.** Clients join the AP, receive an address, and use the LTE connection through the bridge, DHCP, and legacy iptables NAT path. This path survives reboot. Public destinations remain subject to the SIM's carrier restrictions. |
| Wayne Radio page | **Working for status.** LuCI's **Network → Wayne Radio** page shows radio signal, Cell ID, and the active band. |
| Concurrent 2.4 GHz + 5 GHz Wi-Fi | **Not supported.** The project intentionally keeps the AP to one band at a time. |
| Wi-Fi after a clean recovery flash | **Verified on-device (6 Dec, v0.14.10).** Clean sideload of v0.14.10 brought up `wlan0` AP (`ImmortalWrt`, hostapd ENABLED) automatically — zero manual steps. The three overlay fixes (`ifname=wlan0`, pinned AP MAC, no-ujail wpad) are baked in (commit `2238456`). |
| Final, ready-to-use release | **Reached (6 Dec).** v0.14.10 delivers the pocket modem from a clean flash: bootloop dead, LTE data flows, Wi-Fi AP auto-up, DHCP serves leases — all verified on-device. Release: `v0.14.10`. |
| Vendor firmware package | **Published as a separate, optional download.** The vendor/RF firmware update (`vendorUP.zip`, ~286 MB — modem, BT, DSP, xbl/abl, tz/keymaster, splash, vendor partition) ships alongside every `v*` release as its own asset, kept **out of** the flashable ROM so the ROM zip stays small. Flash it manually via recovery only when you specifically need a vendor refresh; the OpenWrt build never bundles it. Baseline: `vendor-firmware` release. |

## 7 December 2026 — fresh channel-36 reception verified; affected-client cause open

**Root cause determined: not an AP bug.** The default ch36/VHT80/CN AP is proven receivable (−39 dBm, four automatic scans, three boots, no DFS/passive/no-IR on 36–48 AP-side), so a client that misses it has a **client-side restriction on the 5 GHz low band (UNII-1, channels 36–48)** — a dual-band radio whose own policy does not use UNII-1. A reversible fix ladder (client channel list → VHT40 → HT20 → legal UNII-3 → real country) is documented to run against the affected client; bake in only a value confirmed against it. See the [investigation](docs/wifi-ch36-visibility-20261207.md).

The user confirmed the affected client supports **2.4 and 5 GHz**. The earlier possible 2.4-GHz-only explanation is ruled out. Its exact model and own scan results are still unavailable.

Fresh NetworkManager **automatic** scans now detect the exact `ImmortalWrt` AP BSSID on channel 36 from the independent dual-band bridge PC. A kernel scan dump measured −39 dBm and captured an 80 MHz VHT Operation IE. The PC's US/no-IR channel policy does not prevent reception of the current VHT80/CN AP; a universal channel-36 invisibility claim is disproved, not the affected client's report.

A temporary VHT40 test reached ENABLED/op_class 116, but a phone reboot interrupted the trial before the next external scan. A separate country-unset trial remained ENABLED and was received by the PC, but the PHY stayed CN; it did not test an actual regulatory-domain change. Repeated reboots also occurred outside the trials. Their cause is unknown; early-boot hostapd absence must not be mistaken for an RF failure.

**No permanent fix was applied.** Both tests used uncommitted UCI changes; reboot discarded them, and readback verified VHT80/CN, zero pending wireless changes, and the unchanged persisted config hash. LTE, firmware/calibration, the merged Wi-Fi startup fix, and the PC connection were untouched. The remaining gate is a fresh baseline/VHT40 comparison and join test on the **affected client** during one stable phone boot. See the [findings, timestamps, and exact continuation tests](docs/wifi-ch36-visibility-20261207.md).

## The important distinction: running system vs. clean flash

An already-upgraded phone has demonstrated both radios together after reboot: LTE is connected, the WPA2 access point comes up, Wi-Fi clients receive DHCP addresses, and legacy iptables forwards client traffic to LTE. That is real device evidence for the running system.

A separate clean-install test exposed a gap that the upgrade test did not: the wireless PHY never appears after a fresh flash. Without the PHY, the AP and bridge cannot serve Wi-Fi clients. The suspected cause is that the image used a kernel without the QRTR service registry needed for the WLAN firmware handshake. The fix is being built from the registry-bearing `debug/wayne-wlan-sfr-v2` kernel branch; build **47427041192** is in progress. It must still finish, be checked for the expected registry, and pass a fresh recovery-flash test before this gate is closed.

Two modem-stability issues were also fixed in source during this work: a kernel deadlock in the IPA modem-restart notifier, and a short read in the DIAG drain that could let the modem watchdog starve. The in-flight image and phone still need verification; source changes alone are not proof of a stable flashed device.

## 6 December 2026 — bootloop and fresh-flash Wi-Fi root-caused

Two long-standing blockers were traced to their roots and fixed in source; a ROM carrying both is built and awaiting on-device verification.

- **Bootloop (modem diag starvation).** Root cause is *not* persistent modem state (NV/EFS) — it is two bugs in the userspace `wayne-diagd` daemon. It tore down its own freshly-registered DIAG client (`LSM_DEINIT` at open), and retrying an already-owned `SWITCH_LOGGING` silently unmapped the owner. A fixed daemon (one claim per open, exit-on-failure so the service supervisor reopens clean) shipped in commit `1c39aab`. The modem stays gated off until on-device ownership is proven, so this is a restoration candidate, not yet a verified LTE result.
- **Fresh-flash Wi-Fi: no IP on either band.** Root cause is a DHCP packaging defect: the bridge hotplug hook wrote its fallback address pool to a directory dnsmasq was never told to read, so no pool was served on any band. Fix (commit `1eec140`) points dnsmasq at that directory, keeps SSID `ImmortalWrt`, and sets the WPA2 key to `test1234`. Verified with 71 offline tests; a real client lease is still an open hardware gate.

A split-ROM carrying both fixes built successfully (run `47621018013`, artifact `wayne-openwrt-2410-rom`). Both are source-level fixes with offline verification; neither has yet been confirmed on the phone.

## 6 December 2026 — LTE data + Wi-Fi AP verified ON-DEVICE (core milestone reached)

The flashed split-ROM (`1c39aab`, run `47621018013`) was verified on the real phone. **The bootloop is dead and both radios now work end-to-end for the first time.**

- **Bootloop fixed.** Phone boots stable 4181s+ with zero `Task starvation`. The DIAGD lifecycle fix works.
- **LTE data flows.** Modem registers on Telkomsel (51010), bearer connects on `rmnet_data0` (10.108.44.44/29), and a bounded ping returned **4/4 packets, 0% loss** (RTT 75–592 ms). An earlier "0/4" was a test bug — pinging the unaddressed IPA parent `rmnet_ipa0` instead of the child `rmnet_data0`.
- **Wi-Fi AP is up.** Root cause of the earlier "no PHY" gate: the ROM omitted `/usr/lib/wayne/wayne-wlfw` (assembly silently skipped the missing binary), and once present the WLFW BDF download's *final* segment returns `error 1` (`QMI_ERR_MALFORMED_MSG`) which is benign — Android's cnss-daemon ignores it and continues, but our helper aborted before `FW_READY`. Fixed in `wayne-wlfw` (commits `1b5921c`, `d1e3881`). Result: `wlan0` as `type AP`, SSID `ImmortalWrt`, ch36/5180, confirmed visible to a client.
- **DHCP fix confirmed live** (dnsmasq on `:67`, `conf-dir=/tmp/etc/dnsmasq.d`, a real client lease was served).

Both fixes are merged to `main` (`f0c2838`). A hardened split-ROM carrying them built green (run `47634456281`, artifact `wayne-openwrt-2410-rom`).

**Remaining hardening (not blockers):** the Wi-Fi runtime changes (`ifname=wlan0`, pinned AP MAC, dropping hostapd's ujail — the 4.19 kernel lacks user namespaces) are currently runtime-only and must be ported into the ROM overlay for the next build so a clean reflash reproduces the working AP without manual steps.

## What the router path actually does

```text
Wi-Fi client → access point → br-lan → DHCP → legacy iptables NAT
             → LTE data interface (rmnet_data0) → carrier network
```

The phone's kernel has the legacy iptables support used by this image, but not nftables. The image therefore uses the older firewall/NAT path rather than OpenWrt's nftables-based default. The path works on the tested installed system. A carrier walled-garden can still block particular destinations, even when the phone and router are forwarding correctly.

## What remains before calling it finished

1. Complete the in-flight build and confirm it really contains the QRTR service registry.
2. Install that matched image from TWRP/OrangeFox recovery on a clean baseline; verify the PHY, WPA2 AP, LuCI Wireless controls, and the Wayne Radio readout.
3. Recheck LTE and Wi-Fi client traffic together on that clean install, using a service the SIM permits; do not treat a green build as a hardware test.
4. Finish recovery-image, reboot, saved-configuration, and update/recovery checks. The custom update route exists, but interruption and rollback safety have not been fully qualified.

**The finish line is still the same:** a dependable pocket modem with its functions working as intended, installable from TWRP/OrangeFox recovery without a PC or fastboot. The current clean-flash Wi-Fi failure means that finish line has not been reached.

## More detail

- [Technical reference and troubleshooting](README.md)
- [Documentation index](docs/README.md)
- [Reusable guide for porting another phone](docs/guides/porting-new-device.md)


---

# Beta polish cycle (2026-12-12)

We reached the original goal — wayne boots OpenWrt as a pocket modem. This cycle is polish, optimization, and bug-fixing, tracked on the `wayne-openwrt-beta` board.

## What landed in the beta7 builds

Both 24.10.4 and 25.12.1 now carry:

- **Modem can start again.** The real blocker was the system D-Bus being blocked by a security sandbox (procd ujail), so ModemManager could never start. We now run D-Bus un-jailed. With D-Bus up, ModemManager reaches the modem.
- **Wayne Modem menu is back.** It had no parent menu so LuCI hid it; it now sits under the network section.
- **sysupgrade OTA works.** Fixed the image header reader (it mis-read bytes on the phone) and the config-preserving upgrade path, so future updates can be installed over SSH without the recovery zip.
- **Config is preserved.** Recovery flashes back up `/etc/config` and restore it; the new sysupgrade path stages and restores config too.

## What we're fixing right now (polish cycle)

1. **Modem still crash-loops at startup.** D-Bus is fixed, and manually nudging the modem's data port makes it work — so the hardware and kernel are fine. The bug is in the *startup ordering*: the data-port event isn't reaching ModemManager in time during a normal boot. Root-causing and fixing that now.
2. **Modem menu polish** — keep a dedicated modem menu (Wayne Modem, Wayne Radio, SMS Manager), restore the missing SMS Manager, and make the dashboard **interactive/animated** again (it renders static right now).
3. **AdGuard Home + Docker** — both installed but not actually running on 25. Getting them started and reachable.
4. **Package parity (24 vs 25)** — everything that installed fine on 24 should work on 25.
5. **Cellular menu, SD-card/emulated storage read-write, wireless mesh (802.11s).**
6. **USB-boot track** — boot a wayne with a broken (read-only) eMMC from a USB flash drive: a special `boot-usb.img` + a flashable `rootfs-usb.img`, built in parallel.

## Honest status

- **Wi-Fi works** on the running test image: the radio registers, `wlan0` broadcasts
  the `ImmortalWrt` AP and passes traffic (verified live on the device today).
- **Cellular still has a data-path bug.** The modem attaches, gets an LTE bearer and
  a carrier IP (Telkomsel, `10.128.249.x`), the default route and NAT are correct —
  but no reply traffic comes back, so nothing on the internet loads. The modem side
  receives ~467 KB downlink while the host interface sees none, so the loss is in the
  IPA/rmnet path, not in routing or DNS.
- **Fixed today:** a packaging defect that made ModemManager refuse one of its own
  helper scripts (`10-report-down` was owned by the build user, not root). That refusal
  made the data connection look failed to the system, which then tore the modem down.
  The build now restores root ownership and fails if any packaged file is not root-owned.
- **Known rough edge:** after `ifdown/ifup` the connection can end up down with a stale
  IP and the modem left disabled; a reboot recovers it. This is next on the list.
- Everything else is in active polish. We publish both a 24 and a 25 build with a
  flashable zip **and** a sysupgrade image on every release.

## Housekeeping (2026-12-12): saved an at-risk source snapshot

We found some modem-mapper source code (`pd-mapper.c`) sitting in a folder that
was never hooked into the build and had nowhere safe to be saved — its history
was corrupted and it pointed at a dead folder, so the edits could have been lost.
Nothing in the router build uses this code, so this is purely a backup, not a
feature. We copied the exact files and the uncommitted changes into
`docs/archive/` and pushed them to GitHub so they can't disappear. No router
behaviour changes. Whether to properly fold this code into the project (or wire
it up as a real submodule) is still an open decision.

## The dashboard now looks like an app, not a page inside a page (2026-12-15)

Until now the router's own blue top bar sat above our dashboard, so the screen
looked like our app was pasted into someone else's window. It isn't any more:
opening Wayne Modem Manager hides the router's top bar and lets our dashboard
use the whole screen — our own header, clock, status ring and rail are the only
chrome you see.

You don't lose the way around the router. The rail on the right now ends with a
**Menu** button (three lines, under Thermal). Tap it on a phone and the router's
navigation drawer slides in from the side, exactly as the theme normally does;
on a wide screen it collapses or expands the router's sidebar. We drive the
theme's own button instead of building a second menu, so closing with Escape,
the dimmed backdrop and the "which page am I on" highlighting all still work.

Leaving our page puts the normal top bar back, so every other LuCI page is
unchanged. Shipped as package 1.3.1-r1.

## Both builds finally agree on what the app is (2026-12-15)

The merge to one page left six checks elsewhere in the build still expecting
the old three-tab layout. Each one only complained after a complete build, so
the last few rounds looked like whack-a-mole: a green build that quietly
installed the *older* app, then a check that the old menu tabs still existed,
then the test fixtures, then the 25.12 route snapshot.

That's over. The build now refuses the old layout in one place and every other
check agrees with it, so a page that drifts back can't ship unnoticed. Both
releases are rebuilt and green, both install app **1.3.1-r1**:

- 24.10.4 — `testbuild-24.10.4-beta15`, `wayne-sysupgrade.bin` 229 MB
- 25.12.1 — `testbuild-25.12.1-beta13`, `wayne-sysupgrade.bin` 228 MB

Beta14 is void: it was green but carried the 1.2.0 app. Use beta15 or beta13.

## The first update without a cable — and the surprise inside it (2026-12-15)

Today the phone took a full system update over its own USB link, the way a router
normally updates: the installer checked the file, saved the boot image for
rollback, wrote the new one, rebooted, and rebuilt itself from the update. No
cable to a recovery, no flashing tool, settings kept.

There was one nasty surprise. The dashboard app that came out of it had none of
the new interface work — no full-width layout, no Menu button. The update itself
was fine; the build was lying. Two halves of the build process were handing each
other work through a slot nobody ever picked up, so it kept packing the same old
app while the version number went up. Everything looked green.

That's fixed now, and the build refuses to publish an app that doesn't contain
the new interface. The phone is still on the old-looking app until the next
update lands; nothing is broken, it just isn't the new UI yet.


## ModemManager registra / UIM provisioning (2026-12-16)

Live-device blocker t_8073ec4a: modem boots PIL online, qmicli works,
but ModemManager ends at `sim-missing` (never reaches `registered`).

Root cause: the USIM provisioning session never opens. `uim-get-card-status`
showed `Primary GW: session doesn't exist`, USIM app stuck at `detected`
(never `ready`), PIN1 `not-initialized`, all retry counters 0. The
`wayne-uim-activate` helper (sends raw QMI UIM 0x0038) shipped as a
0-byte file in 25.12.1-beta18, so provisioning never ran.

Verified fix on device: `qmicli -d qrtr://0 --uim-change-provisioning-session`
with the real slot-1 USIM AID
(`A0000000871002FF86110489FFFFFFFF`) transitions the card to
`Primary GW: slot '1', application '1'`, USIM `ready`, PIN1 `disabled`
(retries 3/10). ModemManager then reached SIM-ready and loaded operator
`XL Axiata` (MCC/MNC 51011). Session is durable across reboots.

Repo hardening: the assemble stage and every CI step now require a
non-empty `wayne-uim-activate` (`test -s` / `st_size > 0`) so a failed
build cannot silently ship a dead 0-byte helper.


## QRTR EAGAIN boot race — root cause + fix (2026-12-17)

Boot is nondeterministic: same image boots `connected` once, then crash-loops on
`qmi-proxy: Failed to send QRTR message: Resource temporarily unavailable` (EAGAIN)
the next reboot.

Cause: `qmi-proxy` keeps one persistent QRTR socket; MM's first probe burst hits the
kernel QRTR TX flow-control high watermark (10 in-flight) and `sendto()` returns EAGAIN.
libqrtr-glib treated that as fatal, procd respawned into an EADDRINUSE crash loop, MM
never initialized. qmicli never hit it because it opens a fresh socket per command.

Fix: patch libqrtr-glib 1.2.2 `qrtr_client_send()` to poll(POLLOUT) and retry on
EAGAIN with a bounded backoff. Built into both lanes (24.10 .ipk + 25.12 APK), shipped
via the `wayne` override feed. No libqmi/qmi-utils/MM rebuild required — the proxy links
the shared lib at runtime. Logic validated by simulation (transient EAGAIN survived;
budget-exceeded fails cleanly).

Code: `DevHamid/wayne-opkg-feed` (patch + `build-libqrtr-glib.yml`, run 49970500426).
Docs: `docs/evidence/wayne-mm-qrtr-eagain-fix-20261217.md`.

Remaining: flash the built image and measure the 5-clean-reboot acceptance.


## QRTR EAGAIN fix — built, flashed, acceptance blocked by device ECM instability (2026-12-17)

The bounded EAGAIN retry in libqrtr-glib (`qrtr_client_send` poll/POLLOUT+backoff)
is merged, built in both 24.10 and 25.12 lanes (feed artifacts on
DevHamid/wayne-opkg-feed master), applied by the ROM build's `patch-qmi-proxy-sdk.sh`,
and flashed to the device as 25.12.1 beta22. Post-flash the device runs the patched
`libqrtr-glib-1.2.2-r2512`, the `wayne-uim-activate` helper is now staged by the fixed
25.12 assembly, and ModemManager reaches the bus (modem 26) with a default data route
even though transient EAGAIN warnings still appear during bring-up.

The 5-consecutive-clean-reboot acceptance is BLOCKED by a pre-existing device
instability: a ~27-minute periodic USB re-enumeration / ECM-loss cycle where the
USB-ECM management link frequently does not come up on a given boot (carrier stuck 0,
phone unreachable via ECM and Wi-Fi LAN). This is independent of the EAGAIN fix.
Reboot-testing was stopped per the safety rule (stop cold if ECM does not return in
~3-4 min). Requires a physical USB re-seat / a boot that brings ECM up to finish the
5/5 acceptance. See docs/evidence/wayne-mm-qrtr-eagain-fix-verify-20261217.md.

## 22 Dec 2026 — APN editor package + ROM pin

Implemented and pushed app `1.3.12-r1` to `wayne-opkg-feed` (`0d4d1a3`); refreshed the missing Alpine static APK tool pin (`f2ced70`). Workflow `50961519946` passed source/backend/frontend gates, 24.10 IPK packaging, and 25.12 APK packaging. Verified fetched IPK is 411,022 bytes (SHA256 `d85cc033f6c8bbb0c6b9ec54ad055acde95c8776ac2c0a3e1cb403f19bdedbc3`) and APK is 410,852 bytes (SHA256 `9c57d8f8f1f96367b35097da1b3db4804c8414247d7971b3df6da7969d692884`).

Updated both ROM assemblers to consume app 1.3.12-r1. The 25.12 path pins immutable feed commit `4d493a246c90a6675ab553d26b16f9dcf870d800` and verifies APK SHA256. The first 25.12 attempt `50963313496` failed because it referenced the APK before package publication; corrected pin was pushed as `5680642`, and rerun `50965954201` completed successfully and published `testbuild-25.12.1-apn-1.3.12-r2`. 24.10 run `50963318194` also completed and published `testbuild-24.10.4-apn-1.3.12`. Unpacked 25.12 rootfs hash `d7be1a43574ce7ec5dcc9565a0df5638cd22a78c527ce7577050a6bdb1bafe64`; APK DB says app `1.3.12-r1` and backend/frontend APN editor markers are present. Image is verified, not installed. APN has not been changed on device.

## 22 Dec 2026 — after SIM switch: data failure and Wi-Fi not visible

The owner reported that switching to SIM 2 appeared to work briefly, then the modem showed disabled; Restart Modem returned “no answer from wayne.telemetry”; Wi-Fi stopped broadcasting. I verified the PC lock and Wayne gadget identity (`deadbeef001155` / Wayne M5) and only ran read-only checks. The phone is still on 25.12.1, rootfs `c6f18d8`, app `1.3.11-r2`.

The logs show QMI `CallFailed` / `pending-redial-call-cleanup`, netifd bringing `wwan` down, then ModemManager reaching `disabled`. Kernel logs prove a modem restart did happen and completed in about 2.1 seconds, despite the missing UI answer; a later read-only UBUS check showed telemetry responding. Current modem object remains disabled, `wwan` is down and `rmnet_ipa0` flags are `0x0`. Wi-Fi `phy0` and hostapd are present/enabled, but `wayne-wlfw` repeatedly fails capability negotiation with QMI error 90 after `fw_status 0x5`; no independent RF beacon scan was done.

This is not a successful pocket-modem state. No SIM, modem, Wi-Fi, network or reboot action was issued by the agent. Next isolate the exact installed SIM recovery and restart RPC paths, then diagnose the WLAN capability error from source and a safe read-only RF scan; do not ask the owner to repeat a switch or restart until the failure path is understood. Evidence: `docs/evidence/wayne-post-sim-switch-20261222.md`.

### 22 Dec 2026 — root cause and recovery

Wi-Fi loss was caused by the Restart-modem tap: the modem-subsystem restart also powers down `wlan_pd`; `icnss_qmi` then logs `QMI Capability request rejected, result:1 error:90` (QMI INCOMPATIBLE_STATE), WLAN FW never reports ready, `wayne-wlfw` loops on CAP error 90, and `wlan0` gets no channel while hostapd says ENABLED. Data also could not re-establish (`mmcli --enable` gave registered+attached, then wwan connect failed `Cannot enable multiplex support` and MM disabled the modem).

Recovery: one full `reboot` restored modem connected on LTE, default route via `rmnet_data0`, and `wwan` up. PC NetworkManager inventory listed `ImmortalWrt` on channel 1, but scan freshness was not documented, so AP beacon remained unverified.

Fix queued: app `1.3.13-r1` (`wayne-opkg-feed` `eba6cea`, CI `50974957418`) replaces the UI Restart-modem action with **Reboot device** and makes `wayne.telemetry.restart_modem` refuse with `restart_modem_breaks_wifi`. Remaining work: make the SIM-switch reconnect tolerate `cm error: pending-redial-call-cleanup` instead of leaving the modem disabled. Evidence: `docs/evidence/wayne-post-sim-switch-20261222.md`.

### 22 Dec 2026 — SIM-switch reconnect retry + 1.3.13-r1 pins

Added a retry in the netifd modemmanager proto patch (`scripts/patch-mm-startup.py`): the post-registration `mmcli --simple-connect` is retried up to 4 times, 8 s apart, only when the error is `pending-redial-call-cleanup`; other errors fail immediately as before. This keeps netifd's teardown from running `mmcli --disable` on the transient. Tests: `test-modem-startup.py` (transient then success; hard failure still notifies `MM_CONNECT_FAILED`), `test-lte-readiness.py`, `test-2410.py` 40 OK, `test-2512.py` 17 OK.

Pinned app `1.3.13-r1` in both assemblers (feed commit `23031c0eb9ea702894a18a838b780134e5058346`, APK SHA-256 `47116c6d75daf0be17a513a62e1321e331981fe6263f8406e802eccdfb186e4b`, IPK 410,970 B). Both 24.10/25.12 ROM builds still to dispatch; phone remains on `c6f18d8` / app 1.3.11-r2 and healthy (LTE + Wi-Fi on air).


### 22 Dec 2026 — app 1.3.14 OTA + airplane-mode test

- Installed 25.12.1 `1.3.14-r1` via PC-staged `sysupgrade.bin` OTA. USB identity `deadbeef001155` was present and lock held; PC/phone file SHA-256 matched `9afc240d015f3071911882e575a4f50b4dd73913a7632267a2031b2df087b709`; `sysupgrade --test` rc=0; device returned and APK DB shows `1.3.14-r1`.
- Verified airplane ON/OFF live: before test modem connected, wwan up, default route present. ON returned ok; at 15 s and 30 s modem `disabled`, packet service `detached`, wwan down. OFF returned ok/data_restored=true; after 30 s modem connected, wwan up, default route restored. Hostapd remained `ENABLED`, SSID `ImmortalWrt`, channel 1 throughout.
- **Airplane cellular gating passed, Wi-Fi beacon unverified:** ON held modem `disabled` and `wwan` down; OFF restored connected LTE and the default route. Hostapd reported AP enabled; PC NetworkManager inventory listed the SSID, but a later explicit rescan was denied and scan freshness is unknown. Do not call the SSID listing a fresh beacon proof.
- Current ICNSS log reports FW ready `0xd87`; helper reaches CAL_REPORT and serves indications. This is different from the earlier CAP/QMI error 90 loop after modem-subsystem restart.
- Boot verification: OTA boot member SHA-256 `2e80fc4a6618fcecacef04059609da00e8e73cbdb4d1ce9a323e0d7caa0c8d42` (15,421,440 bytes) exactly matched a read-only hash of `/dev/mmcblk0p58`; the new boot member is installed. `/etc/wayne-build.json` records kernel provenance `source_run=50905103533`, `kernel_sha256=873496…`, and `qrtr_registry=absent`; that is selected-kernel metadata, not an OTA mismatch. Current ICNSS reaches FW-ready; AP beacon remains unverified due to scan authorization/freshness.
- Evidence: `docs/evidence/wayne-1.3.14-ota-live-airplane-20261222.md`.
- **Five controlled warm reboots:** USB-ECM returned in 30 s for all 5; modem, `wwan` and LTE default route returned within about 30–45 s after ECM for all 5. On reboots 2, 4 and 5, qmi-proxy, ModemManager and modem discovery were present. This is only a short 5/5 sample, not a stability result. Hostapd/AP interface is configured, but fresh beacon scan remains unavailable because NetworkManager denied the bridge PC's rescan. No partition/config writes. Evidence: `docs/evidence/wayne-warm-reboot-series-20261222.md`.
- **DNS-forwarding timeout narrowed, EDNS ruled out:** during bearer `10.4.81.132`, LTE TCP (HTTP 204) and direct carrier DNS worked, but router dnsmasq queries timed out; capture showed dnsmasq forwarding with no reply. Fixed-port `ucode` probe proved both no-EDNS and EDNS (1232) queries get carrier replies. After bearer changed to `10.137.82.34`, loopback/phone/PC→`192.168.1.1` DNS resolved and hostname `curl` returned 204. Failure was transient/session-bound; mechanism not proven. Evidence: `docs/evidence/wayne-lte-dns-forwarding-20261222.md`.
- **Charge limit hold (2026-12-22):** at 100% with enabled limit 90, two `wayne.charge status` samples show `inhibited=true`, `owned=true`, `main_fcc_ua=0`; sysfs `restrict_chg=1`, `restrict_cur=0`, main FCC max 0. Resume below 85% and 3% shutdown unverified. **WLAN caps:** `iw list` has no AP+managed combination, so AP+STA concurrency is not advertised; STA test needs AP down. Evidence: `docs/evidence/wayne-charge-limit-and-wlan-caps-20261222.md`.
- **Wi-Fi AP datapath live evidence (2026-12-22):** connected and authorized Xiaomi-Pad-5; DHCP `192.168.3.241`; br-lan neighbor REACHABLE; router ping 2/2. This is real AP + client L2/L3 evidence, not just hostapd state. STA-only, STA+AP SCC, dual-band AP and throughput still unverified. Evidence: `docs/evidence/wayne-wifi-ap-client-live-20261222.md`.
- **25.12 modem stack verified (card t_010eb96a):** dbus socket present + dbus-daemon --system running; ModemManager single instance with modem 0 LTE-connected; Modem menu (admin/modem/wayne) and ACL installed; ubus wayne.charge/wayne.dashboard/wayne.telemetry up; 0 qrtr0 reprobe lines on this boot. Evidence: `docs/evidence/wayne-25-modem-stack-verified-20261222.md`.
- **sysupgrade WAYNEUP1 hexdump fix verified (card t_fcf3683d):** device `/lib/upgrade/platform.sh` sha256 matches repo overlay `f04fb06b…418f5f`; contains hexdump fallback + unsigned mask; `od` absent, `hexdump` present. Device unit probe: bytes `0 32 -19 0` → `wayup_read_u32` = `15540224` (0x00ED2000). Packed-archive gate (`scripts/wayne-upgrade.py`) runs in every ROM build; 36 `test-upgrade.py` tests OK. Evidence: `docs/evidence/wayne-sysupgrade-hexdump-verify-20261222.md`.
- Still open: more warm-reboot stability samples; authorized postboot AP beacon scan; STA association/throughput; dnsmasq timeout mechanism across bearers; charge-limit resume/hysteresis and shutdown threshold.
- An earlier harness attempt aborted before issuing reboot: its printed preboot state was `connected`, `wwan up=true`, and a default route, but a nested remote `mmcli | grep -q` predicate returned nonzero and mislabeled the state. Classify it as a preflight/harness false negative, not a phone failure; subsequent checks capture the line then match locally.

- Scan access: bridge PC cannot authorize `nmcli device wifi rescan` (`not authorized`, no passwordless sudo); cached results are not valid beacon proof.
