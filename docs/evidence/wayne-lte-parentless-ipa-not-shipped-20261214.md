# Parentless IPA ModemManager fix exists, builds green, is not in any shipped ROM

**Status:** OPEN · recorded 14 Dec 2026 · no device verification possible (phone
unreachable after a cross-lane OTA, see the README recipe)

## Symptom it targets

The modem registers and gets a carrier address, a hand-made
`mmcli -m any --simple-connect="apn=internet,ip-type=ipv4"` returns a connected
Bearer, and that bearer counts downlink (`bytes rx: 467232`) — but **no
`rmnet_data0` ever appears** (`ip -br addr` shows only `rmnet_ipa0`), so nothing
reaches the host and TCP by IP literal times out.

ModemManager is what creates the data netdev. If it cannot resolve the QMI data
port, the bearer exists and counts packets while no interface is materialised.
That is exactly the shape of this symptom.

## What already exists

- `scripts/patch-mm-parentless-ipa.py` adds a read-only, ABI-verified
  driver-discovery fallback to `src/kerneldevice/mm-kernel-device-generic.c`.
  It only fires when `/sys/devices/virtual/net/rmnet_ipa0` appears, the
  `soc:qcom,rmnet-ipa` platform binding resolves to `rmnet_ipa`, and the
  endpoint probe agrees (`RMNET_IOCTL_GET_EPID` == 1, GET_EP_PAIR consumer 4 /
  producer 5). It never invents a driver or a sysfs link.
- `tests/test-mm-parentless-ipa.py` covers the patch.
- `.github/workflows/build-parentless-mm.yml` builds it, scoped to branch
  `fix/wayne-mm-parentless-ipa`. Run **47625615726** finished **success**,
  artifact `wayne-parentless-modemmanager-r25`.

## The gap

Neither `scripts/assemble-2410.py` nor `scripts/assemble-2512.py` applies this
patch. The ROM takes ModemManager from the override feed
(`assemble-2410.py:52`, pinned at `1.22.0-r24` by the check at line 632), and
the feed's `build-modemmanager.yml` generates its quilt patch from a diff of
pristine 1.22.0 against a few edited files — it never adds the parentless
fallback. So the fallback is **built, tested, and shipped nowhere**.

## Why it is not a one-line integration

`patch-mm-parentless-ipa.py` edits three files, two of which are Wayne additions
(`wayne-managed-ipa.h`, `wayne-rmnet-managed.c`) rather than upstream files. The
feed's generated `b/` tree contains only pristine upstream sources, so the script
would fail on `read_text()` unless those two files are staged into the tree
first, and the diff loop must then also emit them as new files in the quilt.

## Discriminating test (needs the device)

1. `mmcli -m any --simple-connect="apn=internet,ip-type=ipv4"`
2. `mmcli -b <n>` → note whether an interface name is reported.
3. `journalctl -u ModemManager -b` / `logread | grep -i -e 'data port' -e 'netdev'`

If the bearer reports no interface and MM logs that it cannot find the data
port, the parentless fallback is the right fix and the remaining work is the
feed integration above. If MM *does* name an interface but no netdev exists,
the fault is downstream (IPA/rmnet driver binding), and this patch is not the
answer — do not ship it on that evidence.
