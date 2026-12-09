# Wayne thermal dashboard rework

Baseline: `ae4fe74e41876da1b19c058e19938bccf6f4ab36`.
Branch: `feat/wayne-dashboard-thermal-panels`.

## Source inventory and limits

`wayne-dashboard-thermal-sources.json` records an actual production `metrics()`
sample from native ucode on the phone. It ran over stdin, with only the
radio-library import made absolute; no files were staged on the phone, and
there was no control invocation, reboot, flash or local build.

- CPU: eight CPU/CPUSS `*-usr` thermal sensors, converted from millidegrees.
  The recorded peak is 42.4 °C. Generic PMIC, battery and unrelated thermal
  sensors never stand in for CPU/GPU/RAM.
- GPU: `thermal_zone13/type=gpu-usr` supplies the recorded 41.1 °C reading.
  `/sys/class/kgsl/kgsl-3d0/gpu_busy_percentage` supplies a genuine `0 %`;
  `gpuclk` supplies 266 MHz. A `gpubusy` reading of `0 0` was observed but is
  deliberately not divided or substituted for the kernel percentage.
- RAM: no explicitly named DDR/DRAM/memory thermal zone exists in this
  inventory. The shipped RAM temperature field therefore says **Unavailable**.
  The reader can expose such a zone if a future kernel actually provides one;
  the positive DDR fixture is explicitly synthetic test data, not device proof.
- RAM quantities come from `/proc/meminfo`, root storage from `df -Pk /`, CPU
  load from `/proc/stat`, topology/clocks from CPU sysfs, and graph counters from
  `/proc/net/dev`.
- Wi-Fi: `wlan0` exists, with real byte counters. Mobile: `rmnet_data0` was absent
  in the acquired sample, so `graphs.network.interfaces=[]`. Mobile throughput
  is unavailable until a real data interface exists. `rmnet_ipa0`, bridge,
  Docker, loopback and USB traffic are not substituted or double counted.
- Battery capacity/status/temperature remain physical power-supply readings;
  LTE signal and AP/client status retain the existing QMI/cache/ubus readers.
  No additional permission or generic exec/file/UCI ACL was granted.

## Implemented UI and requirements

| Requirement | Implementation | Evidence |
| --- | --- | --- |
| Real CPU/GPU/RAM temperatures | Independent named thermal groups and source paths; absent values stay null | Recorded production JSON; native positive/malformed/missing fixtures |
| Modern shadcn cards and gauges | Inherited light/dark tokens, compact SVG load gauges, four resource cards | Production-renderer browser fixture, both themes |
| Modem, network, Wi-Fi, storage panels | Existing LTE history, RX/TX byte-delta graphs and root-usage history | UI behavior fixture; counter reset/gap/boot tests |
| Correct identity and topology | `MI 6X / wayne / Qualcomm Snapdragon 660`; Kryo 260 4+4 inferred from observed maxima | Native production sample: 4 efficiency at 1843.2 MHz, 4 performance at 2208 MHz |
| Battery state redesign | Readable state indicator: Charging/Full green, held/discharging amber, discharging <=15% red; unknown neutral | UI charging/held/low/missing assertions and browser states |
| Reworked System | Responsive definition grid with native firmware/kernel/uptime/load plus independent temperatures and GPU clock/load | System renderer embedded in the browser fixture |
| No fake telemetry | No seeded production samples, no fallback temperatures or clocks, missing counters explicitly unavailable | Backend and UI negative cases; live RAM/mobile unavailable sample |
| CI-only builds | Existing split-ROM workflow, pinned source artifacts, native dashboard fixture added under ARM64 user emulation | Final exact-head run receipt is reported separately |

## Observed verification

- `python3 scripts/test-dashboard.py -v`: six tests, five passed; native ucode
  is skipped on the host. Its Node child executes **10 UI behavior checks**.
- `python3 scripts/test-dashboard.py --emit-ucode`, piped to native phone ucode:
  **52 checks passed**. All fs, ubus and command functions in that fixture are
  in-memory replacements. The test names involving control writes are simulated;
  they did not actuate phone hardware or write its files.
- `node scripts/test-wayne-radio.cjs`: **22 passed**.
- `node scripts/test-wayne-wireless.cjs` and `node scripts/test-charge-ui.cjs`:
  passed, mocked controls only.
- `python3 scripts/test-power-storage.py -v`: two passed, one host-ucode skip.
- `python3 scripts/test-luci-wireless.py -v`: two passed.
- Both changed LuCI includes pass `node --check`; `git diff --check` passes.
- Chromium production JS/CSS + actual System renderer: **92/92 cases passed**.
  The original 68 cases remain covered, plus missing sensor/counter, first-sample,
  charging and low-battery states at 360/390/430px in both themes. All visible
  cards, gauges, System fields and charts stayed within bounds; no horizontal
  overflow, JavaScript errors or undersized action targets were observed.
- Contrast calculations: dark muted text 6.91:1; dark success/warning/danger
  10.17/11.57/6.40:1; light muted text 7.73:1. Graph colors pass the graphical
  3:1 bar (teal 5.47:1, indigo 4.47:1 on white); indigo is not used for body text.

## UI quality gate and unobserved boundaries

- Honesty/function: unavailable fields, first samples, counter resets, stale
  endpoint, mounted-subtree reuse and denied controls have executable coverage.
- Responsive/accessibility: measured box bounds, native named buttons, visible
  focus CSS, 44px targets and textual equivalents for every gauge/chart.
- Direction/craft: existing theme typography and tokens; power silhouette focal
  point, state-only colors, no copied assets, CDN, extra polling timer or motion.
- Existing action confirmation handlers remain unchanged. Browser fixture RPC is
  disabled, so no claim is made that live hardware controls were clicked.
- A tablet screenshot analysis succeeded; a later desktop dark image-analysis
  request returned HTTP 403. Desktop layout evidence is measured Chromium DOM,
  not an independent screenshot-based aesthetic approval.
- The built UI has not been installed on the phone. Source-reader execution and
  native fixtures do not prove deployed LuCI or fresh-flash operation. No release
  tag or main-branch merge is part of this branch-only delivery.
