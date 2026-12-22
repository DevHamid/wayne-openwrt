# Charge-limit investigation: t_181cd1b7

## Finding

The reported device policy was disabled, not an enabled policy losing its vote:
`wayne-charge.main.enabled=0`, limit 80, hysteresis 5. A saved limit does not
opt in. The displayed disabled/released message accurately describes an RPC
submission with `enabled=false`. This investigation cannot establish which
historical browser action submitted that value.

The unchanged production controller successfully enabled and held inhibition.
There is a reproducible UI state bug: the form copied saved enabled/limit values
only on its first render. If that first request failed, recovery updated the
status line but left the checkbox unchecked and limit at its default. External
policy changes similarly left pristine inputs stale. Applying such a form could
disable a policy while the status line displayed Enabled. The regression failed
before the fix with `false !== true` for first-error recovery.

The fix refreshes pristine form fields from successful status reads, preserves
explicit unsaved edits, rebases after a successful control call, and locks both
fields during the request. No charger, hysteresis, safety, release, or default
opt-in logic was changed.

## Live evidence

Target: ImmortalWrt 24.10.4; kernel 4.19.325-LKGeek-devhamid-remastered.
Boot ID throughout: `c3040b5c-a6b2-463b-8b2a-87bc18e1e046`.
`/etc/wayne-build.json` identified repository commit
`fc9fdfc96afd29294f3f29dc98d331bc56651cae`, kernel source run `47671462352`,
kernel SHA256 `e59e3f65370c2dd374883f415544b84feb71015db14b1366063b5b46e17c6784`.
Device charge.uc SHA256:
`ff832f44bf6d45efcc49f5e12c73da3e56bd460212753b5094a0a9bc3b9868bf`.

The changed SSH key was independently verified through the idle USB ACM serial
console before any device policy/file writes, then pinned in a task-specific
bridge known-hosts file. No existing shared host pin was replaced.

At uptime 2106.91 seconds the baseline was enabled=0, capacity=100,
restrict_chg=0, restrict_cur=1000000, main FCC=3000000, parallel suspend=1,
battery input_suspend=0 and USB present=1. Through the real ubus control method:

```json
{"enabled":true,"limit":80,"hysteresis":5,"confirmation":"confirm-charge-limit"}
```

At uptime 2107.00, 2109.03, 2142.06 and 2173.08 seconds, independent reads showed:

```text
enabled=1 limit=80 hysteresis=5
restrict_chg=1 restrict_cur=0 main/constant_charge_current_max=0
parallel/input_suspend=1 battery/input_suspend=0 usb/present=1
owned=true inhibited=true capacity=100
```

Battery current changed from +76660 to -34667, -28320 and -27832 microamps.
The native battery status alternated Charging/Full despite FCC=0, so that status
alone is not a valid inhibition readback.

Disable through ubus returned enabled=false, owned=false and main FCC=3000000.
Then, at uptime 2215.20, only UCI enabled was set to 1 and committed. Without an
explicit tick or service restart, at uptime 2249.22 the running loop had engaged
restrict_chg=1, restrict_cur=0, main FCC=0, parallel suspend=1, input_suspend=0.
This proves cadence and fresh configuration loading rather than a cached policy.
The 100% capacity and USB-present guards did not reject the enabled policy.

A Node DOM fixture executed the patched production view with its RPC transport
connected to the real device ubus endpoint. First-error recovery hydrated the
checkbox, Apply enabled at 80 with FCC=0, disable released the owned vote, and
re-enable restored enabled=1/80/5 with input_suspend=0. This is UI-logic plus real
RPC/device evidence, not an authenticated browser or visual-QA claim.

The patched UI was staged at its production device path. Both the file readback
and HTTP asset response had SHA256
`af546ba3dc96576e85a651108cb95249122ad68eb1e1c1657cc1392b296aadc6`.
Original UI backup: `/tmp/wayne-charge-ui.t181.original` on the phone.
Final policy was left enabled at 80/5 with inhibition active. No reboot, flash,
raw PMIC write, thermal/JEITA/profile change or input-suspend write was performed.

## Regression verification

- `python scripts/test-2410.py`: 37 tests, 36 passed, one existing environment
  skip (the ARM64 BusyBox handoff-PID test needs the emulator supplied by CI).
- `UCODE=<remote-native-wrapper> python scripts/test-power-storage.py -v`:
  three passed, no skips. The native fixture ran on the target ucode interpreter
  against in-memory fake sysfs/UCI only; 73 checks and zero hardware writes.
- `node scripts/test-charge-ui.cjs`: passed, including recovered initial load,
  pristine external changes, preservation of edited enable/limit, exact confirmed
  enable RPC, busy controls and confirmed disable.
- `git diff --check`: passed.
- CI now executes the native fixture with the assembled rootfs ucode under QEMU;
  it no longer relies on the host test's optional UCODE skip for policy coverage.

The native fixture covers 80% engagement at 100, holding at 79 and 76, release at
75, waiting until 80 to re-engage, capacity above 100, malformed capacity, USB
detach, failed FCC/parallel readback rollback, external input suspension and
refusal to overwrite an externally replaced restriction current.

## Remaining boundary

The physical battery began at 100%. No artificial SOC, forced discharge,
USB-input suspension or safety override was used to speed it down to 80/75.
Real inhibition holding above the configured ceiling and explicit disable release
are verified. A natural discharge/recharge cycle proving the physical 80/75%
boundaries remains unobserved; those transitions are regression-tested with the
real policy code and isolated inputs, not claimed as measured battery behavior.
