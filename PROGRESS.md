# Wayne Pocket Modem — Progress

**Project:** turn an old Xiaomi Mi 6X phone into a **pocket LTE modem + Wi-Fi router** running OpenWrt.
This page is the plain-English progress report. The technical details and evidence links live in the [main README](README.md).

---

## ✅ What works right now

| Area | Status |
|---|---|
| OpenWrt boots on the phone | ✅ The fixed kernel is running on the real phone with ImmortalWrt 24.10.4 ([build and phone record](README.md#build-provenance-and-live-kernel-evidence-a)) |
| Remote access over the USB cable | ✅ Previously proven; recheck on the final image |
| **Modem hardware and SIM** | ✅ Hardware previously proven; fresh reads show the SIM is ready and provisioned, with the PIN check disabled ([SIM checks](README.md#sim-correction-evidence-e)) |
| Cellular service | ⏳ The modem processor is not coming up on the current system; mobile internet is not proven ([phone result](README.md#on-device-dmesg-evidence-evidence-b-and-c)) |
| Direct modem control from OpenWrt | ⏳ Previously proven, but blocked on the current system until modem startup works ([current blocker](README.md#current-rootfs-inventory-evidence-c)) |
| Wi-Fi | ✅ Startup crash FIXED on the phone; ⏳ usable Wi-Fi still waits for modem startup ([phone result](README.md#on-device-dmesg-evidence-evidence-b-and-c)) |
| Matched recovery image | ✅ Built; its fixed kernel is live on the phone ([build record](README.md#build-provenance-and-live-kernel-evidence-a)) |
| v1.0 readiness | ⏳ Working radios together, saved settings and safe recovery still need proof ([remaining gates](README.md#v10-acceptance-gates)) |

**The headline:** the crash that blocked Wi-Fi is **FIXED**, and the fix is running on the **real phone**. What remains is bringing the modem processor up from the installed system software—a startup/setup problem, not an untested Wi-Fi crash fix. Neither usable Wi-Fi nor mobile internet is claimed yet. [Phone evidence](README.md#on-device-dmesg-evidence-evidence-b-and-c), [missing startup pieces](README.md#current-rootfs-inventory-evidence-c).

---

## 🆕 Latest update (December 2, 2026, late evening) — Wi-Fi crash fixed on the phone; modem startup remains

- **The matched image is built, and the phone runs the fix.** This is no longer a build-in-progress or software-only claim. [Build and running-system record](README.md#build-provenance-and-live-kernel-evidence-a).
- **The Wi-Fi startup crash is gone.** The phone's internal service directory is running, Wi-Fi's initial registration succeeds, and the modem does not crash in the verified test. That confirms the low-level Wi-Fi fix, not a working wireless connection yet. [Phone result](README.md#on-device-dmesg-evidence-evidence-b-and-c).
- **The remaining problem is starting the modem processor.** Its setup request times out, so the system still sees neither a usable Wi-Fi radio nor a modem. The installed system has the modem software and firmware files, but is missing the startup scripts that bring the radios up. Restoring that wiring and testing startup is next; it does not mean the crash fix failed. [Timeout evidence](README.md#on-device-dmesg-evidence-evidence-b-and-c), [system inventory](README.md#current-rootfs-inventory-evidence-c).
- **The SIM is healthy.** Fresh checks show it is present, ready and provisioned, with the PIN check disabled. The earlier apparent rejection was almost certainly a reply-decoding bug in an old tool, not evidence of a current SIM fault. Mobile-network registration and real traffic still need testing after modem startup works. [SIM evidence and correction](README.md#sim-correction-evidence-e).
- **The standard updater cannot update this board.** The automatic update route still needs wiring and testing. Full system replacements currently need recovery, or the developer's computer-assisted flashing route; the normal web upload is not supported. [Observed update limitation](README.md#upgrade-limitation-evidence-d).

### What is proven — and what is not

**Proven:** the matched build completed, its fixed kernel boots the phone, and the crash that blocked Wi-Fi is fixed. **Not proven:** complete modem startup, usable Wi-Fi, mobile internet, or safe interrupted updates. [Build evidence](README.md#build-provenance-and-live-kernel-evidence-a), [phone evidence](README.md#on-device-dmesg-evidence-evidence-b-and-c), [update limits](README.md#upgrade-limitation-evidence-d).

**Next gates to v1.0** ([technical acceptance checklist](README.md#v10-acceptance-gates)):

1. Restore the missing system startup pieces and prove the modem processor starts normally.
2. Make the Wi-Fi radio appear, scan, and carry real traffic over a secured connection; prove cellular registration and internet traffic, then use both radios together.
3. Repeat on the final recovery-installed image after a cold restart; verify remote access and saved settings survive reboot.
4. Test recovery/rollback and interrupted-update behavior. Keep the PC-free recovery install goal; do not promise a working automatic updater or power-loss safety yet.

The product layout is unchanged: install through recovery, keep the main system on its own partition, and store saved settings separately on userdata.

---

## Previous live update (Dec 1) — v0.14.5 booted; modem registered, data and Wi-Fi blocked

That earlier session saw cellular registration, but no working internet connection or Wi-Fi.
The December 2 late-evening checks supersede its SIM and radio state: the SIM is healthy,
but the modem processor is not coming up on the current system. The computer-run checks
recorded then were not proof of mobile traffic, working Wi-Fi or interrupted-update recovery.
[Current phone evidence](README.md#on-device-dmesg-evidence-evidence-b-and-c),
[SIM correction](README.md#sim-correction-evidence-e).

**Current update limit:** the standard updater cannot identify this board; automatic updates
need wiring and testing. Use recovery for full system replacements (or the developer's
computer-assisted flashing route). The normal web upload is unsupported, and power-loss
safety is not proven. [Observed limit](README.md#upgrade-limitation-evidence-d).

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

**Later correction (December 2, late evening):** the driver build was not the whole Wi-Fi problem.
The startup crash is now fixed and confirmed on the phone. The current system still lacks radio
startup scripts, and the modem processor is not coming up. [Phone result](README.md#on-device-dmesg-evidence-evidence-b-and-c),
[missing startup pieces](README.md#current-rootfs-inventory-evidence-c).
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
3. **Separated healthy hardware from software faults** — fresh checks show a healthy SIM. The
   Wi-Fi startup-crash fix now runs on the phone; finishing modem startup is the remaining blocker.
   [Phone result](README.md#on-device-dmesg-evidence-evidence-b-and-c), [SIM checks](README.md#sim-correction-evidence-e).
4. **Proved direct modem control in earlier sessions** — the current system must bring the modem
   processor up again before that control can be used. [Current blocker](README.md#current-rootfs-inventory-evidence-c).
5. **Chose the modem software stack** — ModemManager with its `qcom-soc` plugin, which is made
   exactly for built-in Qualcomm modems like this one, and is already packaged for OpenWrt.

---

## 🔜 What's next

1. **Finish modem startup.** Restore the missing system startup scripts and test that the modem processor comes up. [System inventory](README.md#current-rootfs-inventory-evidence-c).
2. **Prove both radios work.** The crash fix has passed its phone test; still check Wi-Fi discovery, a secured connection and real traffic, plus cellular registration and internet traffic. Then run both together. [Phone evidence](README.md#on-device-dmesg-evidence-evidence-b-and-c), [healthy SIM](README.md#sim-correction-evidence-e).
3. **Repeat on the final image.** Check recovery installation, cold restart, remote access and saved settings. The fixed kernel's live boot is established, not full product acceptance. [Build and phone record](README.md#build-provenance-and-live-kernel-evidence-a).
4. **Close recovery and update gates.** Test recovery/rollback and interrupted updates; wire and validate automatic updates before promising them. Keep recovery as the PC-free installation goal. [Observed update limit](README.md#upgrade-limitation-evidence-d).

---

## 📦 Try it / flash it

- **Tested build:** the matched recovery image is complete, and its fixed kernel runs on the phone. The modem-startup blocker means it is still a development image, not a finished pocket router. Find the exact tested artifact in the [technical build record](README.md#build-provenance-and-live-kernel-evidence-a); do not assume an older release or a nightly contains it.
- **Install:** use the full matched recovery package from TWRP/OrangeFox. Do not mix a standalone developer boot image with a different system image. [Pairing rule](README.md#build-provenance-and-live-kernel-evidence-a).
- **Updates and safety:** keep a verified boot backup and recovery route. Full system swaps currently need recovery or the developer's computer-assisted flashing route; the standard updater and web upload are unsupported. The installer targets boot and the system partition, not modem identity or calibration; interruption/rollback safety is not yet proven. [Observed update limit](README.md#upgrade-limitation-evidence-d).

---

## 🧭 Where the work is tracked

- Technical details, build steps and troubleshooting: [README.md](README.md)
- Board state and open items: the project Kanban board
- This progress page is regenerated/updated as milestones land.
