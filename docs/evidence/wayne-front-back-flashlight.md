# Front and back flashlight control

## Hardware inventory and mapping

Observed on 7 December 2026 through the USB bridge, with the phone running
`4.19.325-LKGeek-devhamid-remastered` (build stamp 6 December 2026 16:15:59 UTC),
boot ID `4639cb8f-d9cf-4458-b37d-d5d9e5a491ba`. The phone was running OpenWrt,
not recovery. No reboot, flash, radio configuration or firmware write was used.

Complete `/sys/class/leds/*` inventory (the prefix is omitted below):

| Node | max_brightness | Final brightness | Role |
|---|---:|---:|---|
| `flashlight` | 255 | 0 | Existing rear aggregate torch |
| `lcd-backlight` | 4095 | 4095 | Display, not a flashlight candidate |
| `led:flash_0` | 1500 | 900 | Rear flash current preset, not tested |
| `led:flash_1` | 1500 | 900 | Rear flash current preset, not tested |
| `led:flash_2` | 100 | 90 | Front flash current preset, not tested |
| `led:switch_0` | 255 | 0 | Rear channels 0/1 gate |
| `led:switch_1` | 255 | 0 | Front channel 2 gate |
| `led:torch_0` | 1000 | 0 | Rear torch channel |
| `led:torch_1` | 1000 | 0 | Rear torch channel |
| `led:torch_2` | 150 | 0 | Front torch current, 90 mA operational setting |
| `mmc0::` | 255 | 0 | Storage activity |
| `mmc1::` | 255 | 0 | Storage activity |
| `red` | 255 | 0 | Separate notification LED, not substituted for front flash |
| `torch-light0` | 255 | 0 | Camera-class trigger alias, not selected |
| `torch-light0_1` | 255 | 0 | Camera-class trigger alias, not selected |
| `torch-light1` | 255 | 0 | Camera-class trigger alias, not selected |

The running device tree establishes front/back identity, rather than guessing
from a sysfs suffix:

- `soc/qcom,cci@ca0c000/qcom,camera@0` and `camera@1` have
  `qcom,sensor-position = 0` and `qcom,led-flash-src = 0x17a`.
- `camera@2` has `qcom,sensor-position = 1` (front) and
  `qcom,led-flash-src = 0x180`, the phandle of `qcom,camera-flash@1`.
- `qcom,camera-flash@1` points to torch phandle `0x224` (`qcom,torch_2`)
  and switch phandle `0x225` (`qcom,led_switch_1`). Their LED names are
  `led:torch_2` and `led:switch_1`; the switch LED mask is `0x04`.
- The rear `qcom,camera-flash@0` uses torch phandles `0x220`/`0x221`
  (channels 0/1) and switch `0x222` (mask `0x03`). The existing `flashlight`
  aggregate names those same two torches and `led:switch_0`.

All flash/torch/switch nodes belong to the PM660L `qcom,leds@d300` device.
Front `qcom,current-ma` is 90 and `qcom,max-current` is 150. The dashboard uses
90, not full-scale 150. A preset brightness of 90 with switch 0 is **off**.
The initial direct one-second test restored the original current preset 90 and
switch 0; completed dashboard off requests clear both to 0.

Driver reference: `drivers/leds/leds-qpnp-flash-v2.c` in
[LKGeek_sdm660](https://github.com/DevHamid/LKGeek_sdm660), specifically
`qpnp_flash_led_brightness_set()` and `qpnp_flashlight_led_brightness_set()`.
The current node programs a torch channel; the switch enables it. The camera
`torch-light*` aliases were avoided because the inspected camera driver's
brightness callback uses a shared `torch_trigger` pointer rather than a
per-class-device front/back mapping.

## Dashboard/API contract

The existing rear action and status field remain compatible:

- **Back flashlight**: `control` action `flashlight`; `status.flashlight`;
  `/sys/class/leds/flashlight/brightness` on 255, off 0.
- **Front flashlight**: `control` action `flashlight_front`;
  `status.front_flashlight`; current node `led:torch_2` plus gate
  `led:switch_1`. Disable the gate before programming current, then set it to 1
  for on; off disables the gate and clears current. Read both back.

Both controls require boolean `enabled`, the existing explicit confirmation,
and the existing `flock` serialisation. ACL remains method-scoped:
`wayne.dashboard.status` is read-only; `wayne.dashboard.control` requires write
permission. No arbitrary path, current, trigger or shell command is accepted.
Both LEDs remain usable in airplane mode. Missing/invalid front nodes report
unsupported and disable the front control rather than falling back to rear.

## Observed tests and limits

Production backend and UI were deployed live, with pre-change copies in
`/tmp/wayne-front-dashboard-backup/`. SHA-256 of both installed files matched
the repository. Native ucode compilation succeeded.

The real `ubus call wayne.dashboard control` path returned `ok:true,
verified:true` on every on/off request in these brief trials. Values below are
independent sysfs reads after the request, not fixture output:

| Trial | Front current | Front switch | Rear aggregate |
|---|---:|---:|---:|
| Front only | 90 | 1 | 0 |
| Back only | 0 | 0 | 255 |
| Both | 90 | 1 | 255 |
| Final off | 0 | 0 | 0 |

Each on trial lasted one second before its off request (plus RPC overhead).
The same boot ID remained throughout. Final `status` reported both supported
and disabled. No flash/torch failure appeared in the sampled kernel log.
This verifies node mapping, writable control and sysfs readback on the phone;
it is **not optical confirmation** by a camera or person watching the front LED.
Kernel LED brightness getters return cached state, so readback alone does not
measure emitted light. The user had already confirmed the rear LED physically.

Live LuCI displayed separate Back/Front flashlight controls, both enabled and
Off. Both native confirmation dialogs opened and were cancelled (no additional
LED actuation from the browser). At 390px and 1440px in both themes there was no
dashboard overflow and all button targets measured at least 44px. The existing
shadcn header `"%s/%s.js%s".format is not a function` error remains outside this
change. Native production-backend fixtures passed 39 checks, including front
switch-vs-current state, independent front control, input validation and missing
switch refusal. Host packaging tests pass separately; host native-ucode is
skipped because that runtime is available on the phone instead.

The overlay files are included by the existing ROM assembly path. A new ROM
build/clean flash was not performed and is not implied by live deployment.
