# USB-ECM presents a random MAC every boot (configfs store is a no-op)

Date: 2026-12-21
Device: wayne `ed0cc268`, `ImmortalWrt 25.12.1 r37978-cd0a06bfd3fd`,
kernel `4.19.325-LKGeek-devhamid-remastered`, image `barbase22` (`cc2d139`).
Host: the operator PC, NetworkManager-managed.

## What we see

The PC's `cdc_ether` interface for the phone changes name and MAC on every
boot, and its DHCP address changes with it:

| boot | host interface | host MAC | host IPv4 |
|------|----------------|----------|-----------|
| A | `enxbe514facd247` | `be:51:4f:ac:d2:47` | none (link DOWN) |
| B | `enx420cc199f148` | `42:0c:c1:99:f1:48` | `192.168.1.243` |
| C | `enx4e73aabc1fcc` | `4e:73:aa:bc:1f:cc` | `192.168.1.168` |

`overlay-common/usb-gadget.sh` intends a fixed pair:

```sh
echo "02:1a:11:11:55:00" > "$G/functions/ecm.usb0/host_addr" 2>/dev/null
echo "02:1a:11:11:55:01" > "$G/functions/ecm.usb0/dev_addr"  2>/dev/null
```

Neither value ever reaches the descriptor.

## Measured on the running phone

Live gadget attributes (read-only):

```
host_addr = 4e:73:aa:bc:1f:cc      <- equals the host's enx4e73aabc1fcc
dev_addr  = 7e:42:73:0b:b8:48      <- equals usb0's own address
usb0 MAC  = 7e:42:73:0b:b8:48
```

Store test on a throwaway, never-linked instance:

```
mkdir -p /sys/kernel/config/usb_gadget/probe1/functions/ecm.probe1   -> ok
echo 02:aa:bb:cc:dd:ee > .../ecm.probe1/host_addr                    -> rc=0
cat  .../ecm.probe1/host_addr
  ash: write error: No such device
  cat: read error: No such device
```

Store test against the live bound instance:

```
echo 02:aa:bb:cc:dd:ee > .../ecm.usb0/host_addr   -> rc=0
cat  .../ecm.usb0/host_addr                       -> 4e:73:aa:bc:1f:cc  (unchanged)
```

## Root cause

1. **The `host_addr` / `dev_addr` configfs stores do not work on this vendor
   4.19 tree.** They fail with `ENODEV`. `echo` reports success because the
   error surfaces on `close()`, not on `write()` — which is exactly why the
   `2>/dev/null` in the helper has hidden it since the file was written.
2. The ECM function therefore keeps the kernel-generated random
   locally-administered addresses created at instance setup, and those are what
   the host sees in the interface descriptor.
3. `usb_gadget_up()` logs `already bound to <UDC>` on **every** invocation
   (initramfs build, then the procd service, then later re-assertions), so the
   idempotent early-return path never re-attempts the write. The random MAC
   from the first bind is carried for the life of the boot.
4. Because `cdc_ether` derives the host interface name from the MAC, the PC
   gets a new `enx…` netdev on every boot. A NetworkManager profile pinned to
   the previous name or MAC is then ineligible for the new device, so the link
   can sit up-but-unconfigured with no DHCP request and no SSH — the exact
   shape of the "management path is dead" failures we have been recording.

## Why this matters for the reboot-hang investigation

A failed boot and a healthy phone with a host-side link that never activated
are indistinguishable from the SSH probe alone. Both show "no SSH, gadget
enumerated". The console path had the same class of defect: `acm-bridge.py`
was pinned to `/dev/ttyACM1`, a number that depends on enumeration order, so a
boot where the phone landed on `ttyACM0` produced a *silently empty* log.

## Fixes applied

- Console capture is now pinned to the USB identity, not the tty number:
  `/dev/serial/by-id/usb-Xiaomi_Wayne_M5_deadbeef001155-if00`.
- `scripts/reboot-hang-test.sh` records, on a failed boot, the host's `enx*`
  link state and NetworkManager device state next to the captured console
  output, so the next failure names the side that broke.

## Fixes still required

- **Host side (authoritative, works today):** rename the phone's USB netdev by
  USB identity (`ATTRS{idVendor}=="1d6b", ATTRS{idProduct}=="0104",
  ATTRS{serial}=="deadbeef001155"`) to a stable name and bind one
  NetworkManager profile to that name. This is immune to the phone's MAC
  randomisation.
- **Phone side:** a stable descriptor MAC needs the kernel ECM store fixed
  (`ecm_opts_host_addr_store` returning `ENODEV` on this tree), or a function
  implementation whose MAC is settable. Do not attempt to paper over it by
  rewriting the netdev address after bind — the descriptor has already been
  sent by then.
