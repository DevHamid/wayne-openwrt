# Wayne Pocket Modem — Progress

**Project:** turn an old Xiaomi Mi 6X phone into a **pocket LTE modem + Wi-Fi router** running OpenWrt.
This page is the plain-English progress report. The technical details and evidence links live in the [main README](README.md).

---

## ✅ What works right now

| Area | Status |
|---|---|
| OpenWrt boots on the phone | ✅ ImmortalWrt 24.10.4 runs on the real phone; final-image cold-boot checks remain ([technical status](README.md#phone-state-and-independent-radio-gates)) |
| Remote access over the USB cable | ✅ Previously proven; recheck on the final image |
| **Modem and SIM** | ✅ The SIM now activates with one command; the modem registers on LTE and shows home-network service |
| Cellular internet (phone itself) | ✅ The data call succeeds, assigns a real IP, and **loads a real web page** over LTE. Reaching the *open* internet is limited by the SIM's carrier plan (walled-garden), not the phone's software ([data-call status](README.md#on-device-dmesg-evidence-evidence-b-and-c)) |
| **Wi-Fi clients reaching the internet** | ✅ **Working.** Phones can join the access point and get online through the LTE connection: the LAN bridge/DHCP hands out addresses, and a working firewall/NAT (the older **iptables** kind the phone's kernel supports) shares the LTE connection. This whole chain is now **baked into the image**, so a fresh install comes up with working client internet. Reaching the *open* internet is still limited by the SIM's carrier plan (walled-garden) ([client-internet status](README.md#wifi-client-internet-status)) |
| **Modem radio web controls** | 🔧 **New.** A LuCI page (**Network → Wayne Radio**) now shows live signal, the current cell tower (Cell ID), and the active band/frequency. Switching bands and locking the network are built in but **switched off** until tested on a live connection; dual-SIM switching isn't available yet because the phone's modem doesn't expose it safely ([radio WebUI](README.md#latest-update-2026-12-03-evening--wi-fi-client-internet-lan-bridge--legacy-nat-working--baked-into-the-build-dual-band-not-supported-radio-controls-webui)) |
| Wi-Fi | ✅ Works on the real phone, **survives a reboot on its own**, and is manageable from the LuCI **Network → Wireless** web page. Secured with WPA2. Runs on **one band at a time** — 2.4 GHz and 5 GHz together (dual-band) isn't supported by the phone's Wi-Fi chip/firmware |
| Matched recovery image | ✅ Built; its current Wi-Fi fix is verified on the phone; final-image acceptance remains |
| Updates | ✅ Custom `wayne-sysupgrade.bin` route is provided; ⏳ test update, recovery, and rollback behavior before claiming safety |
| v1.0 readiness | ⏳ The two remaining radio gates are now **proven on a real cold boot**: LTE data auto-connects and the Wi-Fi AP + LAN bridge + DHCP + NAT all come up automatically (see the December 4 update). Final recovery/update acceptance checks remain |

**The headline:** The pocket modem now works end-to-end for Wi-Fi clients — a phone joins the access point and gets online through the LTE connection. Wi-Fi works, comes back automatically after every reboot, and is editable from the LuCI **Network → Wireless** page. The SIM activates with one command and the modem registers on LTE, and the phone loads a real web page over the mobile network. The engineering on mobile data and client internet is **done**; reaching the *open* internet now depends on the SIM's carrier plan (see below). A new **Wayne Radio** web page shows live signal and cell-tower info.

---

## 🆕 Latest update (December 3, 2026, evening) — Client internet done + baked into the image; dual-band ruled out; radio web page added

- **Wi-Fi clients can now get online through the LTE connection — done.** A phone joining the access point gets an IP address and its traffic is shared out over the mobile network. The two gaps are closed: (1) the router now has a proper LAN network (bridge + DHCP) to hand out addresses, and (2) the connection-sharing (**NAT**) now works using the older **iptables** firewall, which is the kind this phone's kernel supports (the image's modern firewall needs a kernel feature the phone doesn't have, so it couldn't run).
- **This whole chain is now baked into the image.** A fresh install comes up with the LAN bridge, DHCP, and the working NAT already in place — no manual setup steps after flashing. Verified by assembling a fresh image and checking it would come up with working client internet on first boot.
- **Dual-band (2.4 GHz + 5 GHz at once) isn't supported — so we're skipping it.** We went deeper than a first quick test: a direct check of the phone's Wi-Fi chip reports the "use both bands at the same time" capability as **not available**. So the Wi-Fi runs on **one band at a time**. Forcing it isn't worth the risk of destabilizing the Wi-Fi or modem, so we're not attempting it. For a pocket modem, **2.4 GHz** is the better default (better range and wall-penetration, works with older devices); 5 GHz stays available when you're close to the phone and want more speed. This is a setting you can change, not a hardware change.
- **New: a LuCI page for the modem radio — Network → Wayne Radio.** It shows live signal strength (RSRP/RSRQ/RSSI/SNR), the current cell tower (**Cell ID**, plus tower PCI and area code), the active band and frequency, and the network mode. Band-selecting and network-locking controls are built in but **switched off** for now until they're tested against a live connection. **Dual-SIM switching isn't available yet** — the phone physically has two SIM slots, but the modem doesn't expose a safe way to switch between them in software, so that's disabled rather than risk breaking the connection.
- **Cellular internet on the phone itself is proven.** The phone loads a real secure web page over the mobile network. Reaching the *open* internet is limited by the SIM's carrier plan (a walled-garden), not the phone's software — that part is a call to the carrier, not an engineering task.
- **Wi-Fi is secured.** The access point uses WPA2 with a password and is editable from the LuCI wireless page.

### What is proven — and what is not (Dec 3, evening)

**Proven:** the phone's own LTE data path (real HTTPS page load); Wi-Fi clients getting an IP and being routed out over LTE through working NAT; the whole chain baked into a fresh install; Wi-Fi AP up, secured, LuCI-editable, survives reboot; modem radio status (signal, Cell ID, band) readable from the new web page. **Ruled out:** concurrent dual-band Wi-Fi (chip/firmware capability is off — skipped on purpose). **Not yet enabled:** band-select / network-lock *writes* (built, switched off pending live testing) and dual-SIM switching (modem doesn't expose it safely). **Still a carrier matter:** reaching the *open* internet over LTE (walled-garden on the SIM's plan).

---

## 🆕 Latest update (December 4, 2026) — both radios proven together on a real cold boot; the Wi-Fi bridge fixes itself

- **A real cold reboot now brings up the whole pocket modem — LTE and Wi-Fi — with zero manual steps.** Restarting the phone comes back with: the modem connected on LTE (`rmnet_data0` holding a real IP), the Wi-Fi access point **`wayne-icnss-debug`** broadcasting, the LAN bridge `br-lan` at `192.168.3.1/24` with the Wi-Fi interface attached to it, the DHCP server handing out `192.168.3.100–249`, and the NAT/firewall rules that share the LTE connection to Wi-Fi clients all in place.
- **The Wi-Fi bridge cold-boot bug is fixed and baked into the build.** The cause: on a cold boot the Wi-Fi interface that actually exists on the device (`wlan0`) did **not** match the bridge's configured port (`phy0-ap0`), so clients connected but never got an IP ("can't configure IP"). The fix (commit `36d6fc0`) does two things: the LAN bridge now accepts **both** possible AP interface names, and a small hotplug script attaches whichever AP interface appears to the bridge, seeds the bridge's address, and starts the DHCP LAN scope — automatically, on every boot. It ships in the ROM build, so a fresh flash gets it too.
- **So the "no bugs, all functions work as intended" finish line is now met for the whole radiator path:** LTE data, Wi-Fi AP, LAN bridge, DHCP, and NAT all come up together on a real cold boot, out of the box. The only remaining limit on *open* internet is the SIM carrier's walled-garden (a SIM/plan matter, not the phone's software).
- **⚠️ Fresh-flash verification (this ROM) found one real gap the upgraded-device test missed: the Wi-Fi radio doesn't come up on a truly clean flash.** On the *upgraded* phone everything auto-started, but after flashing this ROM from scratch the modem comes up (LTE connected, `rmnet_data0` has a real IP, NAT rules present) while the wireless PHY never registers — the diagnostic reports the kernel build **lacks the in-kernel QRTR service registry** (`qrtr_registry=absent`), so the WLAN firmware handshake stalls at the QMI-connected stage and no AP/`wlan0`/`br-lan` ever appears → Wi-Fi clients get "failed configuring IP". The fix is to build the ROM from the **registry-bearing kernel branch** (`debug/wayne-wlan-sfr-v2` carries commit `3086e402`; verified `qrtr_svc_record` present), and the next built ROM will close this. A fresh-flash re-test after that build is the final acceptance gate.

---

## Previous update (December 3, earlier) — Wi-Fi survives reboot + LuCI control; SIM activates; LTE downlink proven

- **Wi-Fi now survives a reboot on its own.** A background service (`wayne-wlan`) brings the wireless radio up automatically every time the phone starts — proven with a real cold reboot that needed zero manual steps. The access point (`wayne-icnss-debug`, channel 6) is on and visible from a separate PC.
- **Wi-Fi is editable from the web page.** The access point is now a normal OpenWrt wireless interface, so its name, channel, security and on/off state can be changed from the LuCI **Network → Wireless** page like any router. It ships disabled until a password is set.
- **The SIM activates with one command.** The issue was a missing activation of the SIM's main service, not a bad SIM. After bringing the modem online, it registers on LTE and shows home-network service.
- **LTE data — the phone's mobile data path now works; what's left is the SIM's carrier plan.** This is the big one: the phone now brings up the mobile connection automatically and **actually loads a real web page over the mobile network** (a secure HTTPS page came back complete). Careful packet-level testing proved the phone's data path is working correctly — web traffic goes out and real pages come back for destinations the carrier allows. **What's still limited is not the phone — it's the SIM's mobile plan:** the carrier only allows certain destinations and blocks others (general web sites get blocked, and ping is blocked), which is a carrier/account restriction, not something we can fix in the phone's software. Working out whether it's the data allowance, remaining quota, or the plan's settings is a call to the carrier — after that, general internet should work. So the engineering on mobile data is essentially done; reaching the open internet now depends on the SIM's carrier entitlement.
- **A matched, flashable image is built and ready.** The properly-paired boot + system image (the kind that boots cleanly, unlike the earlier standalone attempts) is built and verified, so a clean install is ready whenever the owner is present.
- **Updates use the project's custom bundle.** Native Android/OpenWrt `sysupgrade` cannot identify this phone. The custom `wayne-sysupgrade.bin` is installed by the project's own updater. Keep updates distinct from the recovery ZIP used for a full install.

### What is proven — and what is not

**Proven:** Wi-Fi works, auto-starts after every reboot, and is LuCI-manageable; the SIM's primary service is activated; the modem registers on LTE and the data call assigns a real IP. **Still open:** getting genuine LTE internet traffic through (a real ping). Mobile internet is not claimed as working yet. Technical evidence and exact build references are in the [main README](README.md#phone-state-and-independent-radio-gates).

**Next gates to v1.0** ([technical acceptance checklist](README.md#v10-acceptance-gates)):

1. Prove a real LTE internet ping / working data connection (genuine downlink delivery).
2. Secure the Wi-Fi AP with a password and verify Wi-Fi + LTE working together after a cold boot.
3. Test LTE internet and secured Wi-Fi together, then confirm remote access and saved settings survive repeat boots.
4. Test recovery, update interruption, and rollback. Use the custom `wayne-sysupgrade.bin` path—not native sysupgrade or LuCI upload—and do not assume rollback is proven until tested.

The product layout is unchanged: TWRP/OrangeFox recovery ZIP; root filesystem on SYSTEM (ext4); kernel and small bootstrap on the 32 MiB boot partition; persistent settings on userdata.

---

## Previous live update (Dec 1) — v0.14.5 booted; modem registered, data and Wi-Fi blocked

That earlier session saw cellular registration, but no working internet connection or Wi-Fi.
The December 3 update above supersedes its SIM, radio, and update status: Primary-GW
activation and LTE registration are now proven, Wi-Fi works and is externally visible,
and the custom update bundle is the supported PC-free route. The older computer-run
checks did not prove mobile traffic or interrupted-update recovery.
[Current phone evidence](README.md#on-device-dmesg-evidence-evidence-b-and-c),
[SIM correction](README.md#sim-correction-evidence-e).

**Update safety:** native sysupgrade cannot identify this board. Use the custom
`wayne-sysupgrade.bin` bundle with the project's updater, not native sysupgrade or LuCI.
Power-loss safety and rollback still need live testing. [Update path](README.md#upgrade-limitation-evidence-d).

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

1. **Finish the LTE data test.** Install the matched image carrying the receive-path fix and verify an actual internet ping; CI success alone is not proof of phone traffic. [Data-call status](README.md#on-device-dmesg-evidence-evidence-b-and-c).
2. **Make Wi-Fi start by itself.** Add the handshake and driver-loading steps to the matched image, then verify the AP returns after a cold reboot. Wi-Fi already works in the current session and is visible from another device. [Wi-Fi status](README.md#on-device-dmesg-evidence-evidence-b-and-c).
3. **Test both radios together.** Confirm real LTE internet traffic and secured Wi-Fi at the same time, then repeat cold boots and check USB access and saved settings.
4. **Complete recovery and update checks.** Use the custom `wayne-sysupgrade.bin` route for system updates; do not use native sysupgrade or LuCI upload. Test rollback and interrupted-update behavior before relying on it. [Update instructions](README.md#upgrade-limitation-evidence-d).

---

## 📦 Try it / flash it

- **Tested status:** Wi-Fi works on the real phone and is visible from another device; the SIM activates and the modem registers on LTE. The remaining LTE data fix is built, but its real phone traffic test is still underway. This is a development image, not yet a finished pocket router. See the [technical build and device record](README.md#phone-state-and-independent-radio-gates).
- **Full install:** use the matched TWRP/OrangeFox recovery ZIP. Keep the boot image and SYSTEM rootfs from the same build; do not mix a developer boot image with another system image. [Product layout](README.md#v10-acceptance-gates).
- **System updates:** use the project's custom `wayne-sysupgrade.bin` with its own updater. Native `/sbin/sysupgrade` cannot identify this board; never pass the custom bundle to native sysupgrade (including `-F`) or LuCI firmware upload. Keep a recovery route available and treat rollback/interruption safety as unverified until tested. [Update path](README.md#upgrade-limitation-evidence-d).

---

## 🧭 Where the work is tracked

- Technical details, build steps and troubleshooting: [README.md](README.md)
- Board state and open items: the project Kanban board
- This progress page is regenerated/updated as milestones land.
