# Wayne home dashboard: implementation and observed evidence

## Scope and design

The dashboard is a native `view/status/include/00_wayne.js` include in the existing
24.10 Status Overview, not a replacement page or new menu item. The stock system,
memory, network and wireless includes remain. The pre-existing Wayne Modem and
Wayne Radio helpers, menus and ACLs are not edited.

Design direction: pocket-modem operator, minimal shadcn visual language; energy 1,
rhythm 2, motion 1. Battery has a large charge reading; LTE gets the largest tile
because four measurements need space; Wi-Fi exposes per-AP status. Equal quick-action
buttons communicate a predictable Android-style control panel. The font and colour
palette are inherited, not a second theme. The only accent is the selected/on state.
The component deliberately uses shadcn's full CSS colour values (`--primary`,
`--foreground`, `--panel-bg`), not `hsl(var(--primary))`. Rounded controls and panels
follow its existing radius scale. Native buttons retain visible 3px focus outlines;
polling updates their existing subtree without moving keyboard focus.

## Upstream references inspected

- [Modernized luci-mod-dashboard discussion](https://forum.openwrt.org/t/luci-mod-dashboard-a-modernized-ui-rewrite/253559): stat cards above detail sections, native LuCI integration and theme consistency. No upstream dashboard package or replacement status page is required.
- [BFR-WEBUI-GO](https://github.com/latifangren/BFR-WEBUI-GO), specifically [`internal/sysinfo/battery.go`](https://github.com/latifangren/BFR-WEBUI-GO/blob/dev/internal/sysinfo/battery.go): direct `capacity`, `status`, `temp` sysfs reads. The implementation adopts this idea in ucode rather than importing an Android Go/Svelte service. Battery selection checks `type=Battery`; invalid data stays null. No upstream source code is copied.
- [luci-app-poweroffdevice](https://github.com/sirpdboy/luci-app-poweroffdevice), specifically its JS confirmation flow and `/sbin/poweroff`: the same graceful shutdown command is used behind a separately write-ACLed method and explicit confirmation, delayed three seconds to let the RPC acknowledgement leave. No upstream source code is copied.

## Telemetry and control boundary

`wayne.dashboard status` reads physical battery sysfs, ModemManager overview,
passive QMI NAS LTE signal info, the existing Wayne radio cache, netifd wireless
status, iwinfo channel and hostapd clients. It emits only allowlisted fields, not
Wi-Fi passwords or SIM/modem identifiers. LTE cache freshness uses device uptime;
negative age or 180 seconds marks it stale. Active RF band is not the allowed mask.
Missing RSSI/SNR remain unavailable unless a real LTE sample supplies them.

LuCI's existing polling runs the include; hardware reads are throttled to ten
seconds. Slow hardware work executes in rpcd's exec helper process, not a synchronous
ucode plugin in rpcd's event loop. Read and write ubus permissions are separate;
controls have a fixed action allowlist, strict boolean validation, a confirmation
string and `flock`. No generic command or file-write RPC is exposed to the browser.

Airplane mode saves the prior enabled radio/data state in volatile RAM before its
first change, keeps that record on partial failure, and exposes a restore action.
USB management is not changed. The response distinguishes accepted requests from
observed readback; only Bluetooth rfkill reports immediate verification. netifd's
successful up/down returns a null payload, so `bus.error()` must be checked instead
of mistaking null for failure. Data restore also checks the existing controller's
JSON `ok`, because that helper intentionally exits zero on errors.

SIM switching is deliberately refused because no end-to-end switch is qualified.
The captured Get Slot Status failure blocks MM's physical-slot API, not necessarily
the separate provisioning/DDS routes. [The SIM-switch investigation](../wayne-sim-switch-investigation.md)
reopens qualification; hardware impossibility has not been proved. The UI includes
the requested Switch SIM control as disabled with the reason visible. Bluetooth
means radio power, not pairing or a claim that Bluetooth tethering is installed.

The rear-only implementation described below has been extended with separate
front/back controls. See [front/back inventory and live control evidence](wayne-front-back-flashlight.md)
for the front channel, its required enable switch and verification limits.

The rear flashlight is the rear camera torch: Qualcomm PM660L flash LED, driver
`qcom,qpnp-flash-led-v2`, at `/sys/class/leds/flashlight` (brightness 0–255). It is
a plain LED, not a radio, so the `flashlight` toggle is deliberately **not** gated
by airplane mode and stays usable while radios are off. On requests it writes full
scale and on completion reads brightness back; only a matching readback reports
`verified`. A node that is missing or reports a non-numeric/zero `max_brightness`
is shown unsupported rather than given a button that cannot work. Full scale is the
torch; there is no intermediate brightness step.

## Observed verification

On the physical phone through the USB bridge:

- Installed endpoint advertises `status` and `control` with typed parameters.
- Actual battery path `/sys/class/power_supply/battery`: 100%, `Full`, temperature
  38.3 °C in a later sample. Charging is not inferred from battery percentage or
  USB-ECM connectivity; it comes from the charging status string.
- Browser at `/cgi-bin/luci/admin/status/overview` rendered all three tiles above
  the stock sections. One live sample: TELKOMSEL, connected, Band 1/SIM 1,
  RSRP -106 dBm, RSRQ -12 dB, RSSI -73 dBm, SNR 6.8 dB. These are observations,
  not constants in the code.
- Wi-Fi: SSID ImmortalWrt, on, runtime channel 36, zero clients from hostapd.
  The existing generic wireless section's vendor-driver association count can differ;
  the dashboard does not substitute that questionable count for hostapd clients.
- Bluetooth on then off: browser state and separate rfkill `soft=0` then `soft=1`
  readback matched. The original blocked/off state was restored.
- Flashlight on then off through the real `ubus call wayne.dashboard control`
  path on the phone: on drove `/sys/class/leds/flashlight/brightness` to 255 and
  off returned it to 0, each reporting `ok:true, verified:true`. `wayne.dashboard
  status` reports `flashlight:{supported:true,enabled:false,on:false,max:255}` at
  rest. The brief write test returned the LED to 0 with no stuck-on state.
- Mobile data off/on: browser state and fresh ModemManager status matched.
- Wi-Fi off/on: browser state matched netifd; USB browser access stayed available.
- Airplane on/off: browser state matched and previous LTE-data/Wi-Fi states restored.
- Switch SIM: disabled in browser and direct endpoint request returned `ok:false`
  with its unsupported-firmware reason, without a slot/provisioning write.
- Restart and Power off: each native confirmation opened and was cancelled. The
  actual phone was **not** deliberately rebooted or powered off as a UI test.
- 1440px and 390px in light/dark mode: no dashboard horizontal overflow, no tap
  target below 44px. Sampled normal text minimum contrast 4.6999:1 across the four
  combinations; focus outline solid 3px. Measurements use rendered CSS colours,
  including waiting for theme transitions and the component stylesheet.
- Native ucode fixtures: 32 checks passed against the production backend functions
  with isolated fake hardware, covering invalid/missing battery, signal-source
  parsing, cache age, privacy, rejected input, all reversible controls (including
  the flashlight torch on/off readback and its airplane-mode independence), restore
  failures and fixed graceful power scheduling. Fixture values never reach the UI.
- Host packaging tests: three passed; native-ucode test is skipped on this host
  because ucode is not installed, and the generated fixture was run on the phone.
  Existing radio JS tests: 10 passed. Existing 24.10 tests: 25 run, one skipped.

## Limits and non-blocking observations

The phone rebooted during initial read-only inspection and at first MM exposed no
modem; the dashboard correctly displayed unavailable. After MM recovered, all live
LTE measurements and reversible controls were exercised. Do not interpret this UI
work as resolving the separate modem startup/reboot stability problem.

The installed shadcn/LuCI header emits `TypeError: "%s/%s.js%s".format is not a
function` from LuCI initialization in the document head, before the status include
runs. It was recorded; it did not prevent the tiles or controls from working. This
change does not patch the external theme's global loader.

Screenshot captures were produced during browser checks. The vision-analysis
service failed with a connection error, so visual interpretation is not claimed;
DOM geometry, computed contrast, keyboard focus and real interaction results are
the recorded UI evidence. Full power-off/reboot and a clean new ROM flash remain
unperformed. ROM assembly and packed-rootfs gates include these files for the next
build; live overlay deployment is not a claim that a newly built image was flashed.

## Reproduce

```sh
python3 scripts/test-dashboard.py -v
python3 scripts/test-dashboard.py --emit-ucode > dashboard-tests.uc
# Run the generated fixture with the target's real ucode runtime:
ucode dashboard-tests.uc
node scripts/test-wayne-radio.cjs
python3 scripts/test-2410.py
ubus call wayne.dashboard status
```

Live overlay changes are additive. A pre-change copy of `/etc/config/luci` was kept
on the phone at `/tmp/wayne-dashboard-backup/luci`; removing the six installed
component files and restoring that config reverses the deployment without touching
existing modem/radio pages or firmware partitions.
