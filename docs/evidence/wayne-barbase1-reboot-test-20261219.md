# Mid-way kernel base (`wayne/bar-base`) — 6 connected-state reboots

Date: 2026-12-19 (UTC) · Device: Mi 6X / wayne (sdm660, vendor 4.19) · Image: `testbuild-25.12.1-barbase1`

## What was tested

Kernel branch `DevHamid/LKGeek_sdm660:wayne/bar-base` @ `0b3c9b543` = `build-all-rekernel` (`a1e6b3a`)
plus only our own wayne patches (modem-boot driver + `CONFIG_QCOM_MODEM_BOOT=m`, defconfig,
Kconfig/Makefile wiring, `module_assert_mutex`, WLED `_MODULE` guard). Nothing from the newer
`feat/le9uo-switch-zstd` line is present.

- Kernel run `50511412816` — success; ROM assembly run `50515319389` — success
- `wayne-sysupgrade.bin` sha256 `8ef242d55bbd9388d9a08dff16f65adbab4ba4228040f38166abea33f697c940` (227,451,370 B)
- Verified inside the running image: `source_run: 50511412816`, `kernel_source ref=wayne/bar-base`,
  `uname -r` = `4.19.325-LKGeek-perf-devhamid` (older-base banner)
- Install path: host → PC → phone `/tmp/barb3.bin` (sha matched) → `sysupgrade --test` rc=0 →
  `sysupgrade` (config kept). Down 18:55:32, USB-ECM + SSH back 18:57:32.

## Result: 6 plain reboots, 6 clean returns, 0 hangs

Each reboot was gated on `modem.generic.state = connected` **and** a default route before it was issued
(`scripts/reboot-hang-test.sh 6 900` with `WAIT_CONNECTED=1`), i.e. the condition the hang appeared under
on the newer base.

| # | Reboot issued (UTC) | USB-ECM + SSH back | pre-reboot modem / routes |
|---|---|---|---|
| 1 | 18:59:21 | uptime 84 s | connected / 1 |
| 2 | 19:03:04 | uptime 84 s | connected / 1 |
| 3 | 19:06:49 | uptime 84 s | connected / 1 |
| 4 | 19:09:05 | uptime 84 s | connected / 1 |
| 5 | 19:12:48 | uptime 84 s | connected / 1 |
| 6 | 19:15:xx | uptime 84 s | couldn't find modem / 0 |

Raw JSON: `docs/evidence/barbase1-reboot-hang-test.json`.

## What this proves and what it does not

- **Proves:** the hang does not appear on this base in 6/6 connected-state reboots, including the reboot
  taken straight after a full install. Combined with the lean base's 30+ clean reboots, the hang tracks the
  newer base's extra work, not anything in our patch set.
- **Does not prove:** the base is hang-free in general (6 is still a small sample), and it says nothing about
  the modem *data* path.
- **New signal:** after reboot 5 the modem did not reach `connected` inside the 600 s gate — the script then
  rebooted anyway, so reboot 6 was issued with the modem not up. Bring-up latency on this base is the open
  problem, not the hang. Measured separately in `wayne-barbase1-bringup-20261219.md`.
