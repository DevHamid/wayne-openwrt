# Wayne as a Pocket Modem — Progress

Plain-language status of the "phone as a pocket modem" goal: plug the phone in
over USB, get an LTE data connection on your laptop, managed through
`mmcli`/LuCI — no special apps.

## Where we are — 🎉 first full ROM flashed and boots; one gate left

**Big milestone (2026-11-29):** the first complete flashable ROM (**v0.12.0**)
was built by the GitHub Action, flashed from recovery, and **boots cleanly into
ImmortalWrt 24.10.4** — no bootloop. You can SSH in over the USB cable. The
modem's own firmware loads and the radio comes up.

**But the modem isn't showing up yet.** `mmcli -L` says *"No modems were
found."* The reason is a **new gate**, not the old one.

## What we fixed (and it's in the ROM)

The data port (`rmnet_ipa0`) is a *virtual* network device with **no driver
string**. ModemManager matched data ports by driver, so it never recognised this
one and kept throwing the modem away.

**The fix is one line** in a udev rule: match the port by its **name**
(`rmnet_ipa*`) instead of its missing driver. ModemManager has a built-in rule
reader, so this works on OpenWrt as-is — **no kernel rebuild**. We confirmed
this line is present in the flashed v0.12.0 ROM. ✅

## The new gate: the control channel (`qrtr0`) isn't appearing

For the modem to build, it needs **two** parts grabbed together:

- the **control channel** — a device called `qrtr0`
- the **data port** — `rmnet_ipa0`

On the phone's own test setup both appeared and the modem built. But on the
kernel that the automated build produces, **`qrtr0` is never created** — only
the data port shows up. The phone's modem firmware loads, the radio powers on,
and all the modem's internal services come alive, but that one control device
is missing, so ModemManager has nothing to grab as the control half.

This is a **kernel-side** difference between the test kernel (where it worked)
and the automated-build kernel. We're tracking down exactly which setting makes
`qrtr0` appear. **The one-line data-port fix is still correct** — it just needs
`qrtr0` to exist first.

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
- ✅ The one-line data-port rule fix is in the ROM.
- 🔲 **`qrtr0` control channel appears** ← the current blocker (kernel-side).
- 🔲 SIM/registration and an actual LTE data connection.

## Next step

Root-cause why the automated-build kernel doesn't create `qrtr0`, fix it in the
build, then flash the next `v*` image and confirm the modem builds with **both
ports**, registers, and brings up a data bearer.
