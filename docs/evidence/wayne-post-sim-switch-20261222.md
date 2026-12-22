# Wayne post-SIM-switch failure snapshot — 2026-12-22

Read-only snapshot taken 2026-12-22 04:05 UTC after the user reported that switching to SIM 2 appeared to work briefly, then the UI reported the modem disabled, Restart Modem returned “no answer from wayne.telemetry”, and Wi-Fi stopped being visible.

## Identity and image

- PC device lock: acquired.
- USB gadget serial: `deadbeef001155`; USB product: `Wayne M5` (Wayne, not Cheip).
- USB management route reached `192.168.1.1` over the interface whose USB ancestry maps to that Wayne serial.
- Running rootfs: ImmortalWrt 25.12.1 `r37978-cd0a06bfd3fd`.
- `/etc/wayne-build.json`: repository commit `c6f18d8592010629abd3f9c56360901cad82b2ac`, kernel SHA256 `8734964370fb184c5c62b65789adf9f95f878712a2d920c73e2281580bc2aadc`.
- Installed app: `luci-app-wayne-modemmanager-1.3.11-r2`; the newly built 1.3.12-r1 is not installed.

## Modem and data path

- Current ModemManager object state: `disabled`.
- `/sys/class/modem-boot/modem0/state`: `online`.
- `network.interface.wwan`: `up=false`, `pending=false`; `rmnet_ipa0` flags `0x0`.
- Filtered `/tmp/mm.log` sequence: modem reached registered and packet service attached; a simple-connect then failed on QMI error 14 `CallFailed` / `pending-redial-call-cleanup`; packet service detached; MM logged “processing user request to disable modem” and reached `disabled`.
- netifd separately logged its connection attempt failing with `Call failed: cm error: pending-redial-call-cleanup`, then brought `wwan` down.
- The app's synchronous `restart_modem()` implementation writes `1` to `/sys/class/modem-boot/modem0/restart`. Kernel log readback shows a modem restart requested at uptime 10273.816 s and completed at 10275.931 s. Thus a restart did occur even though the UI reported no RPC answer; this does not prove the UI received the result or that data recovered.
- Read-only `ubus` calls to `wayne.telemetry.get_power_policy` and `get_all` returned, so the telemetry service was responsive during the later probe. Exact cause of the earlier no-answer UI response remains unresolved.
- UIM/card diagnostic output showed one USIM application `ready` and another only `detected`; physical slot mapping was not inferred from that output. No SIM change, DMS/UIM command, MM restart or reboot was issued by the agent.

## Wi-Fi

- `phy0` and `wlan0` existed. `hostapd.wlan0` reported `ENABLED`, SSID `ImmortalWrt`, 2.4 GHz channel 1. This software status alone does not prove a beacon is on air.
- `wayne-wlfw` log repeatedly reported `IND_REGISTER OK, fw_status 0x5` followed by `CAP: QMI error 90` and retried bring-up. This is a concrete WLAN firmware/capability negotiation failure correlated with the user's lost-beacon observation, not yet a proven sole cause. No RF scan from another client was run.

## Interpretation and next step

The immediate data failure is beyond the SIM selection acknowledgement: the target-side call failed, netifd dropped `wwan`, and the modem ended disabled while its boot subsystem still reported online. This matches the known post-SIM-switch bearer/IPA recovery risk, but this snapshot does not establish whether the root trigger was retained mux state, a modem-side call cleanup, or a userspace disable request. The Wi-Fi radio is not simply missing from the image: PHY and hostapd are present, while WLFW capability negotiation is failing. Keep the phone untouched for now; next correlate the switch/recovery transaction in the exact installed backend and capture an independent WLAN scan/firmware-ready result in a separately owned, read-only window. No boot, modem, SIM, network configuration, or Wi-Fi setting was changed during this probe.
