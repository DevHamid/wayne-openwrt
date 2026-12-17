# Consumer progress page moved

The single current plain-English status page is [`PROGRESS.md`](../PROGRESS.md) at the repository root. This legacy path is retained so old links continue to work; it is not a second status document.

For engineering detail, see the [technical reference](../README.md). For the full navigation map, start at the [documentation index](README.md).

- **2026-12-17** — Guest Wi-Fi remains safely off. The phone can create the guest interface, but its Wi-Fi firmware rejects the second beacon; the main `ImmortalWrt` hotspot is kept working. A final device check must confirm the exact missing firmware capability before anyone enables it.

- **2026-12-17** — beta19 flashed: modem now provisions the SIM itself at boot (no manual step) and comes up **connected on XL Axiata**; data route up. Guest Wi-Fi off, primary Wi-Fi up.
- **2026-12-17** — Modem restart button is now refused by the backend: a ModemManager restart leaves the modem dead until reboot (root cause documented). Reboot is the supported recovery; the UIM/boot fix still brings the modem up connected on its own.