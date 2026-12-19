# Forced warm reboot is not the hang (19 Dec 2026)

## Hypothesis

`d18a6a47` ("dts: force warm reboot so pstore/ramoops survives reboot") sets
`qcom,force-warm-reboot` on the PMIC restart node, so every reboot is a PMIC
WARM_RESET instead of a cold power cycle. The hang we chase is warm-reboot
shaped (modem connected, console silent, ECM carrier 0, empty pstore), and the
lean base -- which never hung -- does not carry that commit.

## Test build

- Kernel branch `wayne/no-warm-reboot` = `f5a080ed` (the latest base) + a revert
  of `d18a6a47` -> `a68102c3`.
- Kernel run `50421847453`; its artifact's `build/kernel-source.txt` says
  `ref=wayne/no-warm-reboot`, and on the device
  `/proc/device-tree/soc/restart@10ac000/` no longer has
  `qcom,force-warm-reboot`.
- ROM `testbuild-25.12.1-nowarm2`, `source_run 50421847453` verified on the
  phone.

## Results

Series 1 (5 cycles, `WAIT_CONNECTED=1`): 5/5 "returned", but the PC bridge
dropped twice and the script counted stale uptimes (838 s, 1705 s) as returns,
so only 3 cycles were real. No hang.

Series 2 (after `aa9d555`, which only accepts an uptime lower than the
pre-reboot one): reboots 1-3 returned in 84 s each; reboot 4 exceeded the 300 s
window and was recorded HUNG. The phone then came back on its own:

```
uptime 539 -> 579, modem.generic.state connected, 1 default route
dmesg: no gap between kernel log lines larger than 10 s
```

So reboot 4 was a ~9 minute userspace bring-up, not a kernel hang. The ECM
carrier during that window was unobserved (the PC bridge was down again), so it
cannot be fully separated from the earlier hang signature.

## Conclusion

Removing the forced warm reboot did not remove the hang/slowness: the
hypothesis is not confirmed. Two follow-ups fall out of this:

- A 300 s window is too short for this device; use 900 s and record the boot
  duration, so a slow boot is never mistaken for a hang.
- The slow boots correlate with the modem-pairing failure ("couldn't find
  modem" in the pre-reboot probe), which is the remaining unsolved issue.

## Second suspect: the IPA cleanup on restart (a6b1b95e) -- also not it

`wayne/no-ipa-reboot` = `f5a080ed` + revert of `a6b1b95e` (31 lines in
`ipa_v2/ipa.c`); kernel run `50440360765` (artifact verified
`ref=wayne/no-ipa-reboot` @ `3c300893`), ROM `testbuild-25.12.1-noiparb`
(`source_run 50440360765` verified on the device).

Cycle 1 of the connected-state series never came back within 900 s. Console
dump while stuck: the USB gadget enumerated (`1d6b:0104`) but there was NO ECM
netdev at all, `/dev/ttyACM0` printed nothing, and pstore stayed empty after
the power cycle.

So neither `d18a6a47` (forced warm reset) nor `a6b1b95e` explains it. The
missing ECM netdev points at the USB gadget/ECM setup path rather than the
modem: SSH is unreachable because the management netdev never appears, which
is also why the device never recovers by itself.

