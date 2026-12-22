# Consumer progress page moved

The single current plain-English status page is [`PROGRESS.md`](../PROGRESS.md) at the repository root. This legacy path is retained so old links continue to work; it is not a second status document.

For engineering detail, see the [technical reference](../README.md). For the full navigation map, start at the [documentation index](README.md).

- **2026-12-17** — New images published: `testbuild-24.10.4-beta22` and `testbuild-25.12.1-beta22`, each with `wayne-sysupgrade.bin`. Both carry app 1.3.8-r1 and the **QRTR EAGAIN fix** (the modem's control connection no longer dies on a busy boot). Verified inside both images. One combined page: `wayne-24.10.4-25.12.1-usb-20261217`.
- **2026-12-17** — beta19 flashed: modem now provisions the SIM itself at boot (no manual step) and comes up **connected on XL Axiata**; data route up. Guest Wi-Fi off, primary Wi-Fi up.
- **2026-12-17** — Modem restart button is now refused by the backend: a ModemManager restart leaves the modem dead until reboot (root cause documented). Reboot is the supported recovery; the UIM/boot fix still brings the modem up connected on its own.
- **2026-12-17** — Fixed "no internet after airplane mode": the modem gate now raises the IPA network device itself, so data comes back in ~12s instead of needing a reboot. Verified on the device.

- **2026-12-17** — New images published: `testbuild-24.10.4-beta21` and `testbuild-25.12.1-beta21`, each with `wayne-sysupgrade.bin`. Both verified *inside the image* to carry the data-recovery fix and the non-empty SIM helper.

- **2026-12-17** — Guest Wi-Fi verdict: **not possible on this hardware/firmware.** Proven live and in source: this WCN3990 is single-MAC with no DBS and its firmware does not expose dual-beacon (WMI service 158), so a second AP cannot beacon. No config or INI change can fix it; it would need a different driver/firmware. The guest control stays off so it cannot be mistaken for a working feature.

- **2026-12-17** — Modem could stay dead for a whole boot because one IPA log line made the start gate refuse ModemManager. The gate now treats that line as advise-only; verified on device: MM started and reached **connected** without a reboot.
