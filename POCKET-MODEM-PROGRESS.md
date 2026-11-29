# Wayne as a Pocket Modem — Progress

Plain-language status of the "phone as a pocket modem" goal: plug the phone in
over USB, get an LTE data connection on your laptop, managed through
`mmcli`/LuCI — no special apps.

## Where we are — 🎉 ROM boots; modem now builds with BOTH halves; one software step left

**Milestones (2026-11-29):**

- **v0.12.0 ROM built by the GitHub Action, flashed from recovery, and boots
  cleanly into ImmortalWrt 24.10.4** — no bootloop. You can SSH in over the USB
  cable. The modem's firmware loads and the radio comes up. ✅
- **We were wrong about the control channel — good news.** We thought the modem
  needed a special kernel-made device called `qrtr0`. Testing on the live phone
  proved the modem software already builds that half from the phone's internal
  modem link on its own. **That half works now.** No kernel change needed for it. ✅
- **We found the real reason the modem wasn't showing up — a bug in our own
  build script, now fixed.** Our auto-generated rule had its comment glued onto
  the end of a line in a way the modem manager's built-in rule reader couldn't
  read, so the reader silently threw away the whole rule file. That's why the
  data port was never recognised. We fixed the formatting on the phone and in the
  build; the data port is now correctly tagged and joins the modem. ✅
- **The data port now carries a driver name — a kernel fix, done.** The phone's
  kernel was making the data port as a "bare" device with nothing for the modem
  manager to read. A small kernel change (already built and running on the phone)
  gives it a proper name and a proper place in the device tree. The modem manager
  now grabs **both halves** — control and data — together. That old blocker is
  closed. ✅

## The one gate left: the modem skips a setup step before it configures the data link

For a data connection, the modem manager has to do things in order. Before it
configures the data link, it must first **open a path inside the modem** that
connects the modem's traffic to the phone's data hardware.

Our data hardware uses an **unusual name** for its driver. The modem manager only
runs that "open the path" step for a couple of well-known driver names — and it
doesn't recognise ours. So it skips the step, and then the modem refuses to set
up the data connection. The modem manager ends up building the modem and throwing
it away, over and over.

**We proved this on the real phone.** Running that "open the path" step by hand
first makes the very next step — setting up the data link — succeed cleanly. So
we know exactly what's missing. This is a small **modem-manager software fix**,
not a kernel change.

## The fix (planned)

A small update to the modem manager that teaches it our data hardware's name, so
it runs the "open the path" step before configuring the data link. It ships as a
normal swappable package and **reuses a build method this project's CI already
proves works** — **no kernel rebuild, fully reversible.**

## Also on the list

- **Screen stays lit** after ~90s sometimes (the auto-blank guard usually works;
  it's intermittent).
- **OTA updates reboot-loop** right now. **Use recovery to update for now** —
  that path works. Making OTA work is a goal, and it likely shares the same
  root cause as the reboot instability.

## What is verified on hardware (v0.12.0 flash)

- ✅ Full ROM builds via GitHub Action and flashes from recovery.
- ✅ Boots cleanly into ImmortalWrt 24.10.4, no bootloop; SSH over USB works.
- ✅ Modem firmware loads; radio powers on with the SIM present.
- ✅ The data-port rule fix ships in the ROM and now parses correctly.
- ✅ The control half (`qrtr0`) is grabbed by the modem manager.
- ✅ **Data half (`rmnet_ipa0`) gets a driver name** and is grabbed with the
  control half — the modem builds with **both halves** now.
- 🔲 **Modem manager runs its "open the path" step for our data hardware** ← the
  current blocker (proven on the phone).
- 🔲 SIM/registration and an actual LTE data connection.

## Next step

Build the small modem-manager update that runs the "open the path" step for our
data hardware, then flash the next image and confirm the modem stops being thrown
away, registers, and brings up a data bearer. The kernel half is already done.
