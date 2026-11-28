# Wayne as a Pocket Modem — Progress

Plain-language status of the "phone as a pocket modem" goal: plug the phone in
over USB, get an LTE data connection on your laptop, managed through
`mmcli`/LuCI — no special apps.

## Where we are — 🎉 ROM flashed & boots; we cracked two old mysteries; one gate left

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

## The one gate left: the data port has no driver name

For the modem to build, it needs **two** parts grabbed together:

- the **control half** — `qrtr0` → ✅ **working now**
- the **data half** — `rmnet_ipa0` → ⚠️ the last blocker

The data port `rmnet_ipa0` is a *virtual* network device with **no driver
name attached**. The modem manager can't read a driver for a device that
doesn't have one, so — even though our rule now tags it correctly and pulls it
into the modem's group — it still throws that one port away at the last step.
The phone's kernel made this port as a "bare" virtual device, so there's nothing
for the modem manager to read.

We're working out the smallest fix (a kernel tweak or a modem-manager tweak) so
this data port carries a driver name. **This is the only thing between us and a
modem that builds with both halves.**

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
- 🔲 **Data half (`rmnet_ipa0`) gets a driver name** ← the current blocker.
- 🔲 SIM/registration and an actual LTE data connection.

## Next step

Give the data port a driver name (smallest kernel or modem-manager change), then
flash the next `v*` image and confirm the modem builds with **both halves**,
registers, and brings up a data bearer.
