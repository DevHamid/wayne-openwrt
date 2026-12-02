# Wayne Pocket Modem — Progress

**Project:** turn an old Xiaomi Mi 6X phone into a **pocket LTE modem + Wi-Fi router** running OpenWrt.
This page is the plain-English progress report. The technical details and evidence links live in the [main README](README.md).

---

## ✅ What works right now

| Area | Status |
|---|---|
| OpenWrt boots on the phone | ✅ Recovered and stable on the v0.14.5 release boot (ImmortalWrt 24.10.4, Linux 4.19.325) |
| Remote access over the USB cable | ✅ SSH reachable |
| **Modem hardware and SIM** | ✅ Hardware and inserted SIM readiness are proven |
| SIM provisioning / cellular service | 🟡 A separate SIM-activation step remains unresolved; mobile internet is not proven |
| Direct modem control from OpenWrt | ✅ Working |
| Wi-Fi | 🛠️ Root cause found; reversible safeguard built; matched-image phone test pending |
| Candidate recovery image | 🔄 The paired boot + system image is being built; it is not ready to flash yet |
| v1.0 readiness | ⏳ Both-radio operation, saved settings, and recovery/rollback still need proof |

**The headline:** the phone is back and stable on its known-good release, and the modem hardware and SIM are proven. Wi-Fi's crash cause is now understood and a reversible fix has built successfully. The safe, matched recovery image is still being assembled; neither Wi-Fi nor mobile internet has passed its final phone test.

---

## 🆕 Latest update (December 2, 2026, late) — stable baseline restored; matched Wi-Fi fix is building

- **The phone is recovered and stable on its [v0.14.5 release boot](https://github.com/DevHamid/wayne-openwrt/releases/tag/v0.14.5).** It runs ImmortalWrt 24.10.4 with Linux 4.19.325, and SSH is reachable. The release includes the fixed serial-console login path. These are on-phone checks of the safe baseline, not a test of the new Wi-Fi kernel.
- **The modem hardware and SIM are proven, but SIM provisioning is a separate open problem.** The phone can see and use the SIM hardware, but the SIM's modem activation/provisioning step has not completed. That issue is independent of the Wi-Fi crash and still blocks a proven cellular connection. Details and the device result are in the [technical README's device-status section](README.md#phone-state-and-independent-radio-gates).
- **We found why Wi-Fi was crashing the modem.** During startup the kernel was sending the modem an unsolicited full list of services. That startup message crashes this modem. The new fix turns off only that automatic message by default while keeping service lookups available; it can be turned back on for a controlled comparison. This is a reversible software safeguard, not yet a demonstrated Wi-Fi result.
- **The new kernel passed its build** ([build run `46818085386`](https://github.com/DevHamid/Kernel_Action/actions/runs/46818085386)), but it is not a phone-ready image by itself. The checked boot image contains the kernel, but the kernel is built into it and its small startup system must match the OpenWrt system on the phone. Using a standalone developer boot image on a different system has led to recovery or a broken login console. The safe path is one recovery package built with the matched boot and system parts.
- **That paired recovery image is now being built** ([matched build run `46941668624`](https://github.com/DevHamid/wayne-openwrt/actions/runs/46941668624)). It has not completed and has not been flashed, so there is no claim yet that the new kernel keeps the modem alive or brings up Wi-Fi. The [technical README](README.md) links the candidate kernel source and build recipe.

### What is proven — and what is not

The successful kernel build proves the candidate compiled and its boot artifact passed checks. It does not prove that the matched recovery package is complete, that the phone boots it, that Wi-Fi starts, or that cellular internet works. The recovered v0.14.5 boot proves a stable rollback baseline, not success of the candidate.

**Next gates to v1.0:**

1. Finish and inspect the matched recovery package. Do not flash a standalone boot image onto the installed OpenWrt system.
2. With a backup ready, test the pair on the phone: normal boot and SSH, no modem crash, Wi-Fi discovery, radio appearance, scan, and a secured Wi-Fi client connection; then repeat after a cold boot.
3. Separately resolve SIM provisioning, then prove cellular registration, an internet connection and real traffic. Confirm Wi-Fi and cellular work together.
4. Verify settings survive reboot and test recovery/rollback and interrupted-update behavior. The product layout remains a recovery ZIP with the rootfs on SYSTEM (ext4), only kernel + tiny startup system on the 32 MiB boot partition, and saved settings on userdata.

---

## Previous live update (Dec 1) — v0.14.5 booted; modem registered, data and Wi-Fi blocked

That earlier session saw cellular registration, but no working internet connection or Wi-Fi.
Later device checks supersede its SIM and radio state: the SIM is ready, while the radio is currently
off. The computer-run checks recorded then were software checks, not proof of mobile traffic,
working Wi-Fi or recovery after an interrupted update.

**Limits remain:** install a new baseline through recovery first. Updates are only for the same
baseline, and are not proven safe against power loss. The normal LuCI firmware-upload page is not a
supported installer for this phone's custom update package.

---

## Earlier updates

These dated entries preserve the project's history, not the phone's current state. References to
builds running or the phone being offline describe those earlier sessions. The latest update and
status table above take precedence over earlier diagnoses and predictions.

## 🆕 Previous update (Nov 30) — patched modem software built; phone test still needed

**The short version:** a modem-software fix was built as a package and added to the ROM recipe.
It selects the data-hardware setting that had worked in a manual phone test. At the time of this
update, a new ROM (**v0.14.0**) was building; that was not proof of a working mobile-data connection.

**What changed:**
- We found the *exact* line of code responsible. The modem software has a list of known data-hardware
  types, and the phone's data hardware ("rmnet_ipa") wasn't on it — so the software picked the wrong
  setting, and the modem rejected every attempt to set up the data link (the "error 48" we kept hitting).
- We patched it to pick the **correct setting** (the same one we proved works by hand on the live phone).
  The patched package and the boot-time workaround provide two setup paths. Their presence does
  not prove the complete connection works on the phone.
- Getting it built took fixing **three separate build-system bugs** along the way (a runner that broke the
  build tools, a broken library recipe, and a patch format the build didn't like). All resolved.

**What remained:** test the assembled ROM on the phone, including registration, an internet address
and real traffic. No end-to-end mobile-data result was recorded in this update.

---

## 🆕 Previous update (Nov 29) — data port joins the modem; missing setup step identified

**The short version:** the data half of the modem now has a proper name and joins the modem (a kernel
fix already built and running on the phone). Testing also identified a **setup step the modem software
skips** for our data hardware. Completing that step alone did not prove internet access.

**What we proved on the live phone:**
- The modem now builds with **both halves** — control and data — together. The old "can't find the data
  port" error is gone. ✅
- Before it configures the data link, the modem software must **open a path inside the modem** that
  connects the modem's traffic to the phone's data hardware. Our data hardware uses an **unusual driver
  name**, so the software doesn't recognise it and **skips that step** — then the modem rejects the data
  setup and gets thrown away, over and over.
- **We proved it directly:** running that "open the path" step by hand first makes the very next step
  succeed cleanly. So we know exactly what's missing.

**Correction to the original plan:** a kernel driver rename was proposed, but it is not the current
required fix. The later boot-time helper and patched modem-software package address the setup path
without relying on that rename. They still need an end-to-end phone test.

---

## 🆕 Previous update (Nov 28, newest) — we found the *real* wall, and wrote the tool to break through it

**The short version:** the phone gets signal, the SIM is detected — but it never actually *registers* on the network. That registration step turns out to be the real thing stopping any internet connection (no registration = no data, no matter what else works).

**What was observed, and what we corrected later:**
- Resetting the SIM did not complete activation in the reported phone tests.
- We originally blamed an extra shutdown step in the standard tool. Source inspection later showed
  that step is not part of its activation command, so that explanation was wrong.
- A custom activation helper was built, but its message-format and reply-decoding bugs were only
  corrected in the latest update. We have not proved it resolves registration.

**What we built then:** a small, self-contained SIM activation helper that can be included in the
phone's system without extra libraries. Building it did not prove the modem accepted its message.

**Where it stood then:** the original helper and its startup integration were prepared in
[PR #8](https://github.com/DevHamid/wayne-openwrt/pull/8). Its corrected message handling is now
merged, but successful SIM activation and registration still need a phone test.

**What it changes:** this helper asks the modem to change SIM activation state; it is not a read-only
check. It does not replace the kernel or modem firmware. Its real effect still needs testing.

---

## 🆕 Previous update (Nov 28, later) — the ROM installs cleanly, and we know exactly what's blocking the modem

**The good news first: the flashable image now installs the right way and boots.** We put it on the
phone through its recovery mode (the same way you'd install a custom system on any old Android phone)
and it came up cleanly — the router system started, and we could reach it over the USB cable. That
clean install is now our **reference baseline**: it's the known-good starting point for everything else.

**We also cleared up an old misunderstanding.** For a while we thought a certain combination of
phone software and router version caused the phone to hang on startup. It didn't. The hangs happened
because our **over-the-air updater was layering a new system on top of a *different* one**, leaving a
half-and-half mix that couldn't boot. That's an updater bug, not a compatibility wall. The rule now:
the first install of a new baseline always goes through recovery; the over-the-air updater is only for
updating a phone that already runs that same baseline.

**On the modem's data connection, we now have the complete answer — and it's a harder one.** The
standard Linux modem software still won't set up the modem's data side (the part that carries internet
traffic). We traced every escape route and each one is closed:

- The modem's data port is created in a way Linux treats as a **"phantom" network device with no real
  hardware behind it**, and the software **refuses to use phantom devices** on principle.
- Normally a set of helper rules would tag the port as real, but **those helpers aren't installed** on
  the phone, so the tagging never happens.
- The software's own manual-reporting tool **can't carry the needed label** (it only accepts a short
  list of fields), and **no settings flag can override** the phantom-device refusal.

**What this means:** the fix isn't a settings tweak or a config file — the modem's data port has to be
set up properly at the **low-level kernel** layer, which means **building a new flashable image**.
That's more work than we'd hoped, but it's a known, buildable path rather than a mystery.

**One more thing to solve: the modem isn't finishing its connection to the network.** The modem's
control side was stuck shutting down; when we forced it awake, it found a **cell signal** but then sat
**"searching"** without ever connecting, and the SIM never finished activating. So registration is now
its own blocker, separate from the data-port issue above. We're tracking both.

**Honest status:** the clean-install baseline is **proven on the real phone**. The data-port root cause
is **fully diagnosed** but the fix is **not built yet** (it needs a kernel change and a rebuild). The
registration problem is **reproduced and measured** but **not yet solved**.

---

## 🆕 Previous update (Nov 28) — we found and fixed the thing blocking the LTE data connection

**Where we are:** the phone's modem already boots, stays stable, and registers on the cellular network.
The one thing left before it works as a real pocket modem is the **LTE data connection** — the link that
carries actual traffic. We've been stuck on that, and this week we finally found *why*.

**What was wrong:** the standard Linux modem software (ModemManager) couldn't finish setting up the
modem because it never saw the modem's **data port** — the piece that carries internet traffic.
It kept saying "can't find a data port" and gave up.

**The surprising cause:** it wasn't the modem, and it wasn't the kernel. It was a safety filter inside
the standard Linux software itself. That filter is meant to ignore ordinary network "noise" that this
kind of phone doesn't use — but the modem's real data port looked enough like that noise that the
software **silently threw it away** before the modem ever got a chance to use it.

**The fix:** we taught the software to recognize this phone's modem data port and let it through.
The change is now part of how the flashable image is built, so every future build includes it.

**What this means:** if it holds up on the phone, the modem software should finally pair the modem's
control and data sides together — the step it's been failing — and the SIM's identity and the LTE
link can come up. That's the difference between "modem registered" and "modem works as a hotspot."

**Honest status:** the fix is written, built into the image recipe, and **verified against a test copy**
of the software's config. It is **not yet confirmed on the real phone** — the phone wasn't reachable
during this session. The moment it's plugged in, the test is simple: does the modem software now show
a modem object, does the SIM finish activating, and does the data link come up. We'll report the result
either way.

---

## 🆕 Previous update (Nov 27, latest) — the modem's diagnostic-drain service is now actually running

The modem-crash fix had one loose end. We'd written a small service (`wayne-diagd`) whose whole job is
to keep the modem's diagnostic stream drained so the modem never chokes on it — but when we checked
the running phone, that service **wasn't actually on the device**. It had been written and built, but
the build recipe that produces the flashable ROM never included it, so the phone silently fell back to
a simpler method that can't work on this hardware.

**We found two problems and fixed both:**
- **The service was never packaged into the ROM.** The ROM-building recipe skipped the step that
  compiles it. Now that step runs before the ROM is assembled, so the service ships every time.
- **Even if it had shipped, it would have failed to start.** The service has to perform a short
  "handshake" with the modem's diagnostic hardware before it can read from it. Our first version sent
  the wrong settings, which the hardware rejects. We corrected the settings to match what the hardware
  requires.

**Proven on the real phone:** we published the fixed ROM, the phone fetched it over the air and
rebooted into it. The diagnostic-drain service is now confirmed **running** (the system reports it as
up, and it's the real service, not the broken fallback). The phone has stayed up **19+ minutes with
zero crash or starvation events** — the failure mode that used to appear within ~5 minutes is gone.

---


## 🆕 Previous update (Nov 27, later #2) — two root causes found

We probed the phone again while it was running (it stayed up 14+ minutes this time). Two clear findings:

- **The diagnostic-drain service is written wrong.** It uses a simple `cat` to read the modem's
  diagnostic stream, but that stream needs a proper "handshake" before it will talk. Without the
  handshake the read fails (`Bad address`), so the service never actually drains anything. The good
  news: the fix is to make the drain do the handshake the way our existing modem tool already knows
  how — a small, contained change. (It hasn't caused a crash yet, but it's a landmine, so we'll fix it.)
- **The modem hardware is fine — the software just isn't wiring it up.** On this boot the modem's
  power-up, its firmware loading, and its internal driver all completed successfully. But the phone
  still reported "no modem found." That pins the problem squarely on the connection-manager support
  we already knew was missing (it doesn't know how to talk to this modem's network hardware), not on
  broken hardware. That's the next thing to fix.

We also learned the phone is now reached over the USB network link (SSH), since a normal OpenWrt boot
has no adb — one of our automated checks mistakenly thought the phone was offline for that reason.

---

## 🆕 Previous update (Nov 27, later) — the boot/reconnect bug is FIXED

**We broke through the biggest day-to-day blocker.** Every time we flashed a new build, the phone
would come back up but the USB connection would be dead — no SSH, no serial console, and we'd have to
power-cycle into recovery to reach it again. That made every test slow and risky.

**We found why, and fixed it.** During startup the phone was setting up its USB connection in the
background, and the moment it switched to the main system that background job got cut off halfway.
The fix: set up the USB connection in the foreground so it finishes before the handover.

**Proven on the real phone:** we flashed the fixed build from recovery and it came back up clean —
SSH over the USB cable connected within 90 seconds, and it stayed up for 8+ minutes (the old builds
died at ~90 seconds). No power-cycle needed between flashes any more. This makes every future test
faster and safer.

**Still on the to-do list (separate items, not new problems):**
- **Wi-Fi** still blocked — the phone's Wi-Fi driver is built into the kernel instead of loading
  separately; needs the corrected kernel build (tracked on the board).
- **Cellular data** still blocked — the phone's modem isn't creating the network device the
  connection manager needs (tracked on the board).
- One housekeeping item: the small service that keeps the modem's diagnostic stream drained isn't
  starting cleanly. It isn't causing crashes right now, but we'll tidy it up.

---

## 🆕 Previous update (Nov 27, earlier) — recovery access and Wi-Fi work still pending

- The phone was in recovery after a failed boot, so remote access was unavailable in that session.
- We traced the USB reconnect failure to startup work being cut off during the system handover.
  The fix was to finish USB setup before handing over; the later November 27 entry records its phone test.
- The Wi-Fi build needed the intended loadable driver, and the modem software still could not pair
  the control and data sides. These were separate gates; the latest update records which are now closed.
- The image build had passed, but installation and radio testing were still pending. Build evidence
  and the original investigation are retained in the [technical README](README.md).

## 🆕 Previous update (Nov 26) — why Wi-Fi still refuses, and the real fix

**Status then: the corrected build had completed.** It used the intended kernel branch with a
separately loadable Wi-Fi driver. An earlier published image had used a different kernel, which
explained why the separate driver could not load. This was a build correction, not a working-radio result.

**Later correction (December 2):** that was not the whole Wi-Fi problem. The loader fix now ships,
but the December 1 integrated image lacks service discovery. The latest update explains the
separate startup exchange that crashes the registry-bearing kernel and the candidate fix being tested.
Exact kernel versions and build records remain in the [technical README](README.md).

For a while we believed Wi-Fi was stuck in the modem firmware: the theory was that the phone never
handed the Wi-Fi service over to the system, and that a timing fix would unlock it.

To settle it we built a **diagnostic kernel that logs every step of that handover** and ran it on the
phone. The result closed the question: **the handover is perfect.** Modem boots, the Wi-Fi service is
announced, and every stage of the handshake completes cleanly. Nothing in the radio chain is broken.

The actual cause is a build mistake, and a simple one:

- The Wi-Fi driver was compiled **into** the kernel instead of being built as a separate loadable
  piece. It started about **half a second after boot**, long before the modem appeared at ~51 s.
  The earlier conclusion that this meant it could never try again was too strong: the driver can
  remain registered while it waits for the radio firmware. The latest loader fix preserves that wait.
- The separate driver file shipped in the ROM is then refused by the kernel, because the kernel
  already contains an identical copy of it. Two copies of the same driver cannot coexist.

The intended loadable-driver build completed in CI, but that did not prove working Wi-Fi on the
phone. The later missing-directory and modem-startup findings supersede the expectation that
this build correction alone would make the radio appear.

**What this means:** the scary theory (broken firmware, broken modem) is off the table. What is left
is ordinary engineering.

---

## 🆕 Previous update (late Nov 24, #2)

- The corrected ROM is **built, verified and published** (release
  `m9-2410-modemmanager-48e7bbc`, build 45505540500): ModemManager + modem web page +
  the modem-stability fix, with a new CI check that **fails the build** if the fix isn't
  enabled in the packaged image.
- A real device lesson from today's install: a freshly installed image had the fix *present*
  but not *enabled* (a missing boot symlink), which kept the modem from staying up. Caught,
  root-caused and fixed at the build level — plus a one-line on-device fix for the current unit.
- The test phone is currently unresponsive (a previous install wedged it; it's in a state where
  only a power cycle/recovery brings it back). The user has been pinged; the moment it's back,
  the verified installer runs automatically from the bridge.

## 🆕 Previous update (late Nov 24)

- The modem software suite (**ModemManager** + a modem page in the router web UI) is **built into
  the ROM** and published as a release.
- Installing it on the test phone taught us two things, both now fixed:
  1. The phone runs OpenWrt **directly from the same flash partition the ROM installs to**, so the
     installer was rewritten to upgrade "in place" instead of wiping the running system.
  2. The modem-stability fix almost didn't make it into the packaged ROM — now the build
     **fails on purpose** if that piece is missing, so it can never happen again.
- The first in-place upgrade is applied and verified on the flash, but the phone hasn't come back
  on its USB link yet after the switch — recovery is automated and will finish the job as soon as
  the phone reappears (a power cycle works too).

## 🔧 What we did to get here

1. **Made the phone reachable** — a reliable network link over the USB cable, plus a serial console.
2. **Fixed one modem-crash cause** — the modem needs its diagnostic output read continuously.
   We added a small reader that starts with the system. The later Wi-Fi-related startup crash
   is a separate issue, described in the latest update.
3. **Separated healthy hardware from software faults** — the modem hardware and SIM are now proven
   working. That does not clear every kernel path: the Wi-Fi investigation found a specific startup
   exchange that crashes the modem, and the candidate fix targets that exchange.
4. **Got full modem control** — we can now talk to the modem directly (signal, registration, SIM,
   capabilities) from OpenWrt.
5. **Chose the modem software stack** — ModemManager with its `qcom-soc` plugin, which is made
   exactly for built-in Qualcomm modems like this one, and is already packaged for OpenWrt.

---

## 🔜 What's next

1. **Finish and verify the matched recovery image.** The candidate build is in progress; check that the boot image and SYSTEM rootfs are a pair before installation.
2. **Test the pair on the recovered phone.** With a verified backup, install through TWRP/OrangeFox; check normal boot, SSH, and a cold restart. Keep the known-good v0.14.5 recovery route.
3. **Prove Wi-Fi without crashing the modem.** Check that the modem stays alive, the phone finds its Wi-Fi radio, and a secured Wi-Fi network accepts a client.
4. **Resolve the separate SIM-provisioning issue.** Then verify network registration, an internet address, and real traffic; repeat while Wi-Fi is operating.
5. **Close v1.0 gates.** Confirm settings survive reboot and test recovery/rollback and interrupted-update behavior. The product remains a recovery ZIP with the rootfs on SYSTEM (ext4), only kernel + tiny startup system on the 32 MiB boot partition, and settings on userdata.

---

## 📦 Try it / flash it

- **Existing downloads:** the [v0.14.6 stable release](https://github.com/DevHamid/wayne-openwrt/releases/tag/v0.14.6) and experimental nightly are development images, not proof that the new Wi-Fi fix works on the phone. The phone's current known-good baseline is v0.14.5.
- **Candidate image:** the matched recovery ROM is still building; wait for its completion and verification before flashing it.
- **Install:** use the full recovery ZIP from TWRP/OrangeFox. Never flash a standalone Kernel_Action/developer `boot.img` onto the installed OpenWrt rootfs—the built-in kernel and system bootstrap must match the SYSTEM rootfs.
- **Safety:** keep a verified boot backup and recovery route. The installer targets boot and SYSTEM, not modem identity or calibration. The normal web-interface firmware-upload page is not a supported installer for this custom package; update interruption/rollback safety is not yet proven.

---

## 🧭 Where the work is tracked

- Technical details, build steps and troubleshooting: [README.md](README.md)
- Board state and open items: the project Kanban board
- This progress page is regenerated/updated as milestones land.
