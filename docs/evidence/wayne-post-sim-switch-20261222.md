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

## Root cause confirmed and recovery (2026-12-22, later probe and fix)

### Wi-Fi loss was caused by the **Restart modem** tap, not by the SIM switch

After the switch the owner tapped Restart modem. The RPC was not answered in the UI, but the kernel did run the restart:

```
[10273.816251] subsys-restart: subsystem_restart_dev(): Restart sequence requested for modem, restart_level = SYSTEM.
[10273.997829] icnss: PD service down, pd_state: 4, state: 0x24d8f, cause: Root PD shutdown
[10274.200245] icnss: WLAN FW Service Disconnected: 0x124f8b
[10275.931059] subsys-restart: ... Restart sequence for modem completed.
[10276.561078] icnss_qmi: QMI Server Connected: state: 0x20f8a
[10276.627171] icnss_qmi: fatal: QMI Capability request rejected, result:1 error:90
```

`wlan_pd` is a child of the modem root PD on this vendor kernel, so a modem-subsystem restart shuts WLAN down too. On reconnect the WLAN firmware rejects the WLFW CAP request with QMI error 90 = `QMI_PROTOCOL_ERROR_INCOMPATIBLE_STATE` (libqmi 1.34 `src/libqmi-glib/qmi-errors.h:316`), so `icnss` never reports FW ready. The userspace helper then loops forever:

```
IND_REGISTER OK, fw_status 0x5
CAP: QMI error 90
bring-up failed (try N), retrying in 2 s      (15+ tries)
```

Result: `phy0`/`wlan0` exist and hostapd reports `ENABLED` on 2412 MHz, but `wlan0` has no channel, so no beacon goes out. An independent scan from the bridge PC (nmcli on wlp3s0, plus an authorized rescan after recovery) did **not** list `ImmortalWrt` while the loop was active. No BDF/calibration, regulator or hostapd-config change is involved or was attempted.

### Data could not be re-established in that state either

- `mmcli -m 1 --enable` succeeded: the modem came back `registered`, `access tech: lte`, `packet service: attached`.
- `ubus call network.interface.wwan up` then failed: `couldn't connect the modem: ... Cannot enable multiplex support` (MM `bearer2`: `launching connection with QMI port (qrtr0) and data port (rmnet_ipa0) (multiplex required)`), after which ModemManager disabled the modem again. This is the wedged IPA/mux state the rebuild docs already describe: a modem-subsystem restart does not clear it.

### Recovery that worked: a full reboot

`sync; reboot` on the phone (lock held, identity checked over USB `deadbeef001155` / `Wayne M5`) returned the management path; fresh uptime confirmed the reboot. After it:

- Modem `state: connected`, `access tech: lte`, `wwan` `up=true` with default route `via 10.132.63.145 dev rmnet_data0`.
- `wayne-wlfw` log shows the normal boot sequence (`init sequence done, serving indications` at 43 s uptime); `hostapd.wlan0` `ENABLED`, freq 2412; a PC rescan lists `ImmortalWrt` on channel 1 (signal 100).

### Fix applied for the Restart-modem trap

`wayne-opkg-feed` commit `eba6cea` (app `1.3.13-r1`, CI `50974957418`): the Cellular page's "Restart modem" button now calls `power_action` reboot (label "Reboot device" with the reason in the note), and `wayne.telemetry.restart_modem` returns `restart_modem_breaks_wifi` explaining why a modem-subsystem restart cannot be used on this SoC. The `wayne-modem-heal` boot path still writes the sysfs node directly (kernel-side, not this RPC). SIM-switch reconnect still relies on the existing retry/recovery; the transient `pending-redial-call-cleanup` failure was not changed in this fix.

No SIM-slot payload, EFS/calibration, partition or Wi-Fi calibration data was written at any point in this investigation.

