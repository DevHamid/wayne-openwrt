# Cellular Network, writable emulated storage, and 25 mesh userspace

Kanban: `t_1b488a4b`.

## Changes and checks

- The upstream `admin/status/modemmanager` route remains under the existing
  Status parent and depends only on its package ACL, never on a runtime modem.
  Assembly installs a readable resilient view after packages. Initial RPC
  failures render a waiting message. SIM/location failures cannot hide modem
  status; missing optional arrays and 3GPP fields are safe. Polling recovers
  when a modem appears. `node scripts/test-cellular-menu.js` exercises absent,
  malformed/partial, connected-data, SIM/location failure and poll recovery cases.
- `wayne-sdcard` at S12 normally mounts the discovered ext4 userdata rw and
  bind-mounts only `media/0` with nodev/nosuid/noexec. `/sdcard` and `/emulated/0`
  alias `/mnt/sdcard`. It preserves Android ownership (observed 1023:1023,
  mode 2770 for media/0), rejects other owners' mounts including extroot device
  aliases, and never formats or repairs userdata. Normal ext4 journal replay
  is allowed. Owned old noload/RO mounts are released before the normal mount.
  Both `start` and `check` require rw flags and actual temporary-file
  create/read/remove checks through the backing directory and every public path.
  `scripts/test-storage-rw.py` exercises fresh start, RO migration, idempotency,
  failed RW mount cleanup and RO check rejection. The existing power/storage
  suite retains the extroot major:minor refusal regression.
- The 25 APK assembler requests full `wpad-mbedtls`, removes inherited basic
  wpad manifests/world entries, and never substitutes a basic variant. The
  rootfs gate requires the full package and rejects basic wpad in 25. Its native
  QEMU pass additionally runs the shipped `wpa_supplicant -vmesh` feature probe.
  `scripts/test-2512.py` covers package selection and removal of a base-image
  basic-wpad pin. 24's existing wpad package selection is unchanged.
- Both new fixture scripts run in the shared split-ROM assembly workflow used
  by the 25 wrapper. The rootfs gate checks the exact installed storage/view
  bytes and modem-independent route. These are assembly gates, not a claim
  that a new ROM image was built or flashed.

## Device observations

Bridge: the authorized PC USB route to `192.168.1.1`.
Boot ID throughout: `744e409b-7ac9-4d57-b5be-83eed405106d`.
No flash, reboot, ModemManager restart, or Wi-Fi restart was performed.

After installing the exact overlay files:

```text
/dev/mmcblk0p64 /mnt/wayne-userdata ext4 rw,nosuid,nodev,noexec,noatime,resgid=1065 0 0
/dev/mmcblk0p64 /mnt/sdcard ext4 rw,nosuid,nodev,noexec,noatime,resgid=1065 0 0
/sdcard -> /mnt/sdcard
/emulated/0 -> /mnt/sdcard
```

`/usr/lib/wayne/sdcard-mount start` (repeated) and `check` returned zero.
The probes removed their own temporary files. Device script SHA256:
`d1e3824a6b3633257c6169f992731e984ae7e5e1f496c31f819e360ce67bd046`.

The device and HTTP-served Cellular Network view both match source SHA256
`20dd12119c23a987b4c86e2ee52e84206dcdf0b34fb13e9bd6ff50641e4fead0`.
`mmcli --timeout=5 -L -J` reported that the ModemManager process was absent
from the bus. This verifies the unavailable-modem condition and installed/
served asset, not a browser session with a recovered live modem. Rendering and
recovery are covered by the executable JavaScript fixture; the separate modem
worker owns modem bring-up.

Installed `wpad-mbedtls-2025.08.26~ca266cc2-r9` replaced the basic package
with APK scripts disabled. Its official release APK SHA256 was verified on the
bridge and device:
`3d026cb9259bc6737522e5b877d21bc76bc224300ad6647fe7a10aa99f1d6218`.
The old rootfs key did not trust its signature, so installation used
`--allow-untrusted` only after that release-checksum verification. Existing
repositories could not refresh on the device; the exact local APK installed
without fetching dependencies. `apk list --installed` confirms full wpad,
`wpa_supplicant -vmesh` returns zero, and `ubus call luci getFeatures` reports
`hostapd.mesh=true` and `wpasupplicant.mesh=true`. The stock wireless view's
`have_mesh` predicate uses those flags to add `mode.value('mesh','802.11s')`
and suppress the package-install prompt. Existing hostapd/supplicant PIDs
4429/4430 remained unchanged during package replacement.

**Hardware limitation:** `iw phy phy0 info` advertises IBSS, managed, AP,
monitor, P2P-client, P2P-GO and NAN, but no mesh-point mode. Full userspace and
LuCI feature availability do not prove an operational 802.11s link on qcacld.
No mesh reconfiguration was attempted because it would disturb the live radio;
actual mesh operation requires driver support and a separate hardware trial.
Clean-flash/reboot persistence was intentionally not tested under the no-reboot
instruction; installation and startup policy are covered offline.

## Offline reproduction

```sh
node scripts/test-cellular-menu.js
python3 scripts/test-storage-rw.py -v
python3 scripts/test-power-storage.py -v
python3 scripts/test-2512.py -v
python3 scripts/test-dbus.py -v
python3 scripts/test-2410.py -v
python3 scripts/test-router.py -v
python3 scripts/test-luci-wireless.py -v
node scripts/test-wayne-wireless.cjs
sh -n overlay-openwrt/usr/lib/wayne/sdcard-mount
git diff --check
```

The charge-controller native ucode fixture is unrelated and may skip without
`UCODE`; this must not be counted as an executed native charge test. No new
full ROM build, CI result or mesh-peer link is claimed by these host tests.
