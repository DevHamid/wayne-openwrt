# Reboot-hang bisect conclusion — `wayne/bar-base` is hang-free (20 Dec 2026)

## Verdict

The warm-reboot hang is **not** present on the kernel base we build
(`wayne/bar-base`, the `build-all-rekernel` lineage with only our wayne patches).
It **is** present on the newer loop base (`beta26`), which carries the dev's
later kernel work.

Connected-state reboot tally on `wayne/bar-base`:

| Image     | Rebooting from           | Reboots | Hung | Return time |
|-----------|--------------------------|---------|------|-------------|
| barbase1  | connected, data route up | 6       | 0    | ~85 s       |
| barbase6  | connected, data route up | 8       | 0    | ~85 s       |
| barbase10 | connected, data route up | 5       | 0    | 84–90 s     |
| **total** |                          | **19**  | **0**|             |

`beta26` (loop base) hung on the **first** reboot taken with the modem connected:
console silent, USB-ECM carrier 0, no pstore survived. One data point, but it is
the same action that 19/19 clean reboots reproduce without incident on our base.

Harness: `scripts/reboot-hang-test.sh 5 900` with `WAIT_CONNECTED=1`, which
blocks until `mmcli` reports `connected` and a default route exists before
issuing the reboot. Raw record:
`docs/evidence/barbase10-reboot-hang-test.json`.

## What this does not say

- It does not identify *which* upstream commit in the newer base causes the
  hang — never bisected. The inference is by base-lineage difference only.
- It does not mean the hang can never occur on our base; 19/19 is strong
  evidence, not proof. Two earlier boots of `barbase8` came back fine but never
  produced a modem object at all (see the heal-regression doc), so a boot that
  returns does not imply a working modem.

## Secondary finding: modem discovery latency

Same image, same kernel, wildly different discovery times:

| Boot            | Modem object appears | Notes                                  |
|-----------------|----------------------|----------------------------------------|
| barbase6/7 good | 84–97 s              | normal                                 |
| barbase10 #1    | never (≤650 s)       | heal ran 6 rounds, 0 QMI peek failures |
| barbase10 later | ~437–460 s           | connected unaided                      |
| barbase8 #2     | never (≤497 s)       | 76 × "port no longer controllable"     |

`qmi-proxy` segfaults on every boot (procd `exit_code 139`, direct run → 
`Segmentation fault`, `/proc/net/qrtr/ns` absent). A boot that connected at
286 s did so with the proxy **dead**, so the proxy is not on the discovery
critical path — but MM's `SIM hot swap setup failed: Couldn't peek QMI port`
lines correlate with it being down.

Replaying the control port is not possible: MM rejects it.

```
mmcli --report-kernel-event="action=add,name=qrtr0,subsystem=qrtr,uid=qcom-soc"
error: InvalidArgs: device qrtr/qrtr0 not found
```

Only the net port (`rmnet_ipa0`) can be re-reported, which is what
`wayne-modem-heal` does. A boot that never enumerated the QMI port can only be
recovered by rebooting.

## Console: three independent faults, all found

1. **Wrong packer.** The 25.12 hand-off path packs through `scripts/pack-boot.py`
   (copies the donor cmdline verbatim), not `pack-boot-root.py`. Only the latter
   had the transform. Fixed in `0114af1`.
2. **Byte-faithfulness gate.** `build.yml`'s donor-control step repacks the
   stock boot image and asserts byte identity; the cmdline transform broke it.
   Added `PACK_KEEP_CMDLINE=1` as an explicit opt-out for that gate only.
3. **`CONFIG_VT` was invisible to Kconfig, and setting EXPERT is not enough.**
   In this tree `drivers/tty/Kconfig` has `config VT` /
   `bool "Virtual terminal" if EXPERT`. Kconfig evaluates each defconfig line
   against the values applied **so far** and a dropped value emits no warning,
   so:
   - barbase9/10/11 (fragment only, no EXPERT): `/proc/config.gz` carried no
     `CONFIG_VT` line at all, not even `# CONFIG_VT is not set`;
   - barbase12 (defconfig `CONFIG_EXPERT=y` on line 503, `CONFIG_VT=y` on 504):
     `CONFIG_EXPERT=y` reached the kernel, `CONFIG_VT` was still
     `# CONFIG_VT is not set`. The immediately preceding EXPERT line does not
     make the following VT line visible.

   The fix that works is three layers:
   - `drivers/tty/Kconfig` (`wayne/bar-base` `51c94c98d`): drop the `if EXPERT`
     condition from the VT prompt so the defconfig value sticks;
   - `build.yml`: `./scripts/config --file out/.config -e EXPERT -e VT
     -e VT_CONSOLE -e FRAMEBUFFER_CONSOLE -e FRAMEBUFFER_CONSOLE_DETECT_PRIMARY`
     on the **generated** config, then `olddefconfig`;
   - `build.yml` gate: fail with `::error::CONFIG_VT still not set` and dump the
     surrounding lines if it is ever dropped again. Confirmed passing on run
     `50569426679`: `CONFIG_EXPERT=y CONFIG_VT=y CONFIG_VT_CONSOLE=y
     CONFIG_FRAMEBUFFER_CONSOLE=y`.

   The VT lines were removed from `kernel-config-fragment.txt` (duplicate-symbol
   override warnings only).

Evidence that the fragment alone never worked: `barbase11`'s on-device
`/proc/config.gz` showed zero `CONFIG_VT` symbols while `kernel_source` listed
the defconfig commit at the head — i.e. the commit was present and still had no
effect, which is the signature of an invisible symbol.
