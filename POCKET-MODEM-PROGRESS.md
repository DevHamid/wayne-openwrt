# Wayne as a Pocket Modem — Progress

Plain-language status of the "phone as a pocket modem" goal: plug the phone in
over USB, get an LTE data connection on your laptop, managed through
`mmcli`/LuCI — no special apps.

## Where we are — 🎉 the modem is ALIVE

**ModemManager now builds the full modem.** `mmcli -L` shows a real modem:

```
/org/freedesktop/ModemManager1/Modem/0 [QUALCOMM INCORPORATED] 0
  firmware: MPSS.AT.3.1-00777-SDM660_GEN_PACK   (the phone's own modem)
  ports: qrtr0 (qmi control) + rmnet_ipa0 (network data)
```

The two halves that were blocked for weeks — the **control channel** and the
**data port** — are now grabbed into **one** modem object. Verified on the
physical phone (2026-11-28).

## The breakthrough: how the data port was finally paired

The data port (`rmnet_ipa0`) is a *virtual* network device with **no driver
string**. ModemManager matched data ports by driver, so it never recognised this
one and kept throwing the modem away ("Failed to find a net port").

**The fix is one line** in a udev rule: match the port by its **name**
(`rmnet_ipa*`) instead of its missing driver. ModemManager has a built-in rule
reader (it doesn't need the `udev` daemon), so this works on OpenWrt as-is. It
ships in the ROM — **no kernel rebuild, fully reversible.**

With that line, ModemManager tags the port, pulls it into the same device as the
control port, and builds the modem with **both ports attached.**

## What still blocks the data connection

The modem builds, then reports **`state: failed — sim-missing`**. The SIM is
physically present and detected, but its internal "provisioning" state machine
never finishes initializing, so the modem won't register on the network yet.

**The fix is already built:** a small daemon, `wayne-uim-activate`, that sends
the one modem command that initializes the SIM (a command the standard `qmicli`
tool literally cannot send). It's built and wired into the ROM. **Flashing the
next test image is the step that exercises it.**

## What is verified on hardware

- ✅ The modem enumerates fully — all its services are live and visible.
- ✅ The radio is powered on with real signal; the SIM is present and readable.
- ✅ **The data port is grabbed — the modem is created with both ports** (new).
- 🔲 SIM/registration: the `wayne-uim-activate` daemon needs a flash to test.
- 🔲 Actual LTE data connection.

## Bottom line

The hardest, longest-standing blocker (pairing the data port) is **solved on
hardware**. One gate remains — SIM/registration — and its fix is already built
and in the ROM. The next flash tests it.

## Next step

Flash the next `v*` test image (it carries both the data-port fix and the
`wayne-uim-activate` daemon), then verify the modem registers and a data bearer
comes up.
