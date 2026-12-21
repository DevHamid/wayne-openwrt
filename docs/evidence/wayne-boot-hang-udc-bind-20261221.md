# Boot hang: the initramfs wedges inside the USB gadget bind (21 December 2026)

Device: wayne `ed0cc268`, image `barbase22` (`cc2d139`), ImmortalWrt 25.12.1,
kernel `4.19.325-LKGeek-devhamid-remastered`.
Reproduced twice; the second time the operator reported it independently
("Phone got Hung again. Now I force reboot to recovery").

## Symptom

Intermittent cold-boot failure, roughly one boot in five. The phone stops at the
Xiaomi splash. On the host:

- the Wayne USB gadget enumerates (`1d6b:0104`, `Wayne M5`, serial
  `deadbeef001155`) and both an ACM node and an ECM netdev appear,
- the ECM netdev is `DOWN` / NetworkManager `unavailable` — no carrier, no DHCP,
- `192.168.1.1` does not answer ping or SSH,
- the USB console prints **nothing at all** — no `bootstrap:` line, no OpenWrt
  banner.

A power cycle recovers it. The install itself is intact: after the hang the boot
partition still hashes to `2260da7a3009c0b045f23181eac9be08444e34bb6d2b8396c8b646fe84c4dd1a`
and the system partition still carries the 25.12.1 tree.

## What the boot chain does

`overlay-system/init` is PID 1 in the boot image's initramfs (extracted from the
shipped `rom-boot.img`; byte-identical to the repo file, sha256
`c0f446ae5508b0036b4831b2604d2084cca76f45838ec3f3188518ef94ce03ad` at the time
of this investigation). In order:

1. mount devtmpfs, proc, sysfs, devpts, tmpfs;
2. **source `/usb-gadget.sh` and call `usb_gadget_up` synchronously** — this is
   where the gadget's ACM and ECM nodes are created and the UDC is bound;
3. find the partition whose `PARTNAME=system`, mount it ext4 at `/mnt/system`;
4. handle a staged OTA if `/mnt/system/wayne-ota/install.flag` exists;
5. persist pstore, `mount --move` the pseudo filesystems, `exec switch_root`.

Every `bootstrap:` progress line goes to `/dev/console`, which is `ttyGS0` —
i.e. the ACM console. The host only opens that port after enumeration, so the
first few lines are always lost; silence alone proves nothing.

## Discriminating the hang from the alternatives

Two other explanations produce a similar host view, and both were tested:

| Hypothesis | Test | Result |
|---|---|---|
| PID 1 is in `bootstrap_fatal()`'s rescue shell, waiting for input on `ttyGS0` | write a newline and a command into the console FIFO | **no response of any kind** — rejected |
| PID 1 is blocked in a kernel call | same test | consistent: a wedged PID 1 cannot read its tty |
| The host simply failed to activate the ECM link | host link state during the hang | the netdev is `DOWN`/`unavailable`, but that is a *consequence* of the gadget never connecting, not a separate fault |

The gadget helper's own waits are bounded (60 s for the UDC, 20 s for `ttyGS0`,
10 s for `usb0`), so the stall cannot come from the shell's polling loops. What
is not bounded is the one statement that is not a file write:

```sh
echo "$UDC" > "$G/UDC"
```

Binding a UDC runs the function binds and the pull-up in the kernel. On this
dwc3-msm tree that call can block. A blocked bind explains every observation at
once: the functions have already registered (ACM node + ECM netdev exist), the
pull-up never completes (ECM has no carrier), and PID 1 never reaches step 3, so
there is no mount, no `switch_root`, no userspace and no console reader.

The previous fix for the same gadget (`8b2db33`) moved the build from background
to **foreground** because `switch_root` used to kill a half-finished background
builder. That made the build reliable in the common case and made this failure
mode fatal: a foreground build that blocks now blocks the whole boot.

## Fix

`cf608cb` — the gadget build is bounded instead of synchronous:

- the build runs in a subshell and signals completion with `/tmp/gadget.done`
  (this static BusyBox has no `kill` applet installed, so no PID tracking);
- `/init` waits for that marker with a 30 s hard bound;
- if the bound expires the bootstrap **continues to the root handoff anyway**
  and warns on the console and `/dev/kmsg`.

Losing the USB path is recoverable: the Wi-Fi AP and the modem still come up, and
the procd `usb-gadget` service already retries the build (and rebuilds once when
the UDC reads `not attached`). A wedged PID 1 is not recoverable.

Instrumentation added in the same commit:

- `usb-gadget.sh` logs `binding UDC <name> (kernel call; may block)` to
  `/dev/kmsg` **before** the write, so a future wedge names itself;
- every bootstrap stage marker is mirrored to `/dev/kmsg`, so `dmesg` — and
  ramoops, if it is ever enabled — carries the progress that the late-opened
  console misses.

## Verification status

Repo-side tests pass (`test-2410.py` 39, gadget bring-up 23, upgrade 36). The
device-side proof is pending: install `cf608cb` and run a reboot series. Until
that series returns clean, this is a well-supported root cause with an untested
fix, not a verified repair.
