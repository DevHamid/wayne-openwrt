# Charge-limit hold and WLAN interface-combination readback (2026-12-22)

Read-only checks from the authorized PC under `~/.wayne-device.lock`, USB serial `deadbeef001155` / product `Wayne M5`. No config, sysfs or service writes.

## Charge limit at 100%

`ubus call wayne.charge status` sampled twice 5 s apart, with USB present:

- `supported: true`, `enabled: true`, `limit: 90`, `hysteresis: 5`, `capacity: 100`
- `inhibited: true`, `owned: true`, `bypass: false`
- `main_fcc_ua: 0`
- sysfs corroboration: `restrict_chg=1`, `restrict_cur=0`, `main/constant_charge_current_max=0`, `parallel/input_suspend=1`, `battery/input_suspend=0`
- ownership journal `/var/run/wayne-charge-owner.json` = `{ "original_current": 1000000 }`
- UCI: `wayne-charge.main.enabled=1`, `limit=90`, `hysteresis=5`, `shutdown_enabled=1`, `shutdown_percent=3`
- `shutdown_low_samples: 0`, `shutdown_fired: false`

So the hold side of the limit (charge current inhibited once capacity is at/above limit) is confirmed live for this boot. **Not verified:** the resume path below `limit - hysteresis` (85%), which needs the capacity to fall with USB absent; and the low-battery shutdown threshold.

## WLAN interface combinations

`iw list` (phy0 / qcacld) lists these `valid interface combinations`:

- `#{ managed } <= 3, total <= 3, #channels <= 2`
- `#{ managed } <= 1, #{ IBSS } <= 1, total <= 2, #channels <= 2`
- `#{ AP } <= 3, total <= 3, #channels <= 2`
- `#{ P2P-client } <= 1, #{ P2P-GO } <= 1, total <= 2, #channels <= 2`

No advertised rule combines `managed` with `AP`. Consequence: AP + STA concurrent operation is **not advertised** by this firmware/driver; a STA (client) test needs the AP removed first (or a separate STA-only config), and must not be planned as "AP stays up while STA associates". Current runtime: single `wlan0` AP (`ImmortalWrt`, channel 1, hostapd ENABLED).

## Also seen

- `iw dev wlan0 info` printed `txpower 38.00 dBm` in one call and `txpower 0.00 dBm` in another seconds apart. Both had AP enabled; treat `iw` txpower output as unreliable and use hostapd status for AP state.
