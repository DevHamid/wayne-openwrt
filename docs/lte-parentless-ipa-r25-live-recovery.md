# Parentless IPA-v2: runtime ModemManager recovery, not traffic success

## Scope and verified outcome

On the acquired Wayne boot `18d41684-5838-4dd9-a044-a299457b6272`, the existing
ModemManager package was already the managed `1.22.0-r24`, not an unpatched
stock package. Its executable SHA-256 was
`5d8a731ace77fd2e64584a54d39ed8eef3b9a429ab6ed7dee5e09c317462f12f`.
The DPM init service and S98 enable link were already present.

The immediate blocker was driver discovery: `rmnet_ipa0` resolved to
`/sys/devices/virtual/net/rmnet_ipa0`, without `driver`, `device`, or
`device/driver` links. The real platform device was already bound to
`/sys/bus/platform/drivers/rmnet_ipa`. Consequently the qcom-soc pairing gate
rejected a NULL driver before a data bearer could connect. Rebinding the
already-bound platform driver or merely starting the DPM init script would
not supply the omitted netdev-parent relationship.

A targeted userspace fallback was built in GitHub Actions run `47625615726`,
from source `87fda84ae76ac2e63e3a3f348274fe455c5d8b55`, retaining the pinned
managed-r24 source at `4a51eddf4e8ee3c0af39968a8f642f6fd11f386d`.
It recognizes ONLY the exact parentless netdev, requires the real
`rmnet_ipa` platform binding, and verifies read-only `GET_EPID=1` and
`GET_EP_PAIR` consumer=4/producer=5. Other missing drivers remain rejected;
normal driver discovery retains priority. Source-derived compiled fixtures
cover successful discovery, wrong subsystem/netdev/binding/endpoint,
normal-driver priority, ioctl/socket errors, and descriptor cleanup.
The complete SDK package build passed.

The r25 package SHA-256 was
`50df75f2e886d63b13c671cc1c5ea8f5ab0b6f6cc2855d9ba0b5029f490e2fb6`.
The executable SHA-256 was
`42158043b7d59e6744b63ce97a53b5fc927e414c0f9f983bf5b56037acf73a5b`.
Artifact ZIP, package and on-phone executable hashes were verified before use.

## Reversible live actions

All PC SSH calls used the supplied key and a ten-attempt loop with seven-second
retry sleeps. The phone was accessed only through the PC's USB-ECM route.

1. Opened DPM with `qmicli -d qrtr://0` and
   `--dpm-open-port=ctrl-ep-type=embedded,ctrl-ep-iface-number=1,ctrl-port-name=rmnet_ipa0,hw-data-ep-type=embedded,hw-data-ep-iface-number=1,hw-data-rx-id=4,hw-data-tx-id=5`.
   A child watchdog bounded the command to 15 seconds. It returned
   `Successfully opened the port`, exit 0, then the parent link was raised.
2. Staged `/tmp/ModemManager-r25`; its `--version` loaded successfully.
3. Preserved the original executable as `/tmp/ModemManager-r24.backup`.
   Stopped only `/etc/init.d/modemmanager`, bind-mounted the candidate over
   `/usr/sbin/ModemManager`, then started that same procd service. No opkg
   installation or package downgrade was performed; the on-disk r24 executable
   and package database remain unchanged underneath the runtime mount.
4. Ran `mmcli --timeout=30 -m any --enable`, then
   `mmcli --timeout=60 -m any --simple-connect=apn=internet,allowed-auth=none,ip-type=ipv4`.
   Both succeeded. The first connected bearer allocated `10.104.90.95/26`.
5. Ran `ifup wwan` using the unchanged existing UCI settings. Native netifd
   disconnected/reconnected the managed bearer and configured its new
   allocation: bearer `/org/freedesktop/ModemManager1/Bearer/2`,
   `connected=yes`, interface **rmnet_data0**, IPv4 **10.108.44.44/29**, gateway
   `10.108.44.45`, DNS `192.168.144.30`.

## Required ping and unmet criteria

Exactly one bounded ping command was executed, guarded by a persistent-in-this-
boot `/tmp/wayne-lte-ping-once` directory so a lossy SSH retry could not repeat it:

```sh
ping -I rmnet_ipa0 -c 4 -W 2 -w 12 8.8.8.8
```

Observed result: **4 packets transmitted, 0 packets received, 100% packet loss**,
exit 1. No child-interface ping, HTTP request or other deliberate traffic test
was executed after consuming the single-ping allowance.

The managed IPA-v2 backend creates QMAP mux-1 child `rmnet_data0@rmnet_ipa0`.
The bearer and Linux IPv4 are on that child. The parent `rmnet_ipa0` still has
**no IPv4 address**. Therefore the requested exact parent-interface/IP/ping
acceptance criteria **are not met**. Connected bearer and child IPv4 are verified;
working Internet/downlink is **not** claimed. The failed parent-bound ping also
does not establish whether an otherwise correctly child-bound probe would pass.
No interface renaming or duplicate parent address was used to disguise this gap.

## Preservation and rollback

Boot ID, network/firewall/wireless config hashes and MM wrapper hash were
unchanged at final readback. No reboot, flash, boot/NV/EFS/modemst modification,
Wi-Fi operation, broad network restart, driver unbind or module reload occurred.
The runtime executable mount is intentionally nonpersistent. The connected
managed bearer and native `wwan` were left up; cold boot recovery is unverified.

Rollback commands (documented, **not executed**):

```sh
ifdown wwan
/etc/init.d/modemmanager stop
umount /usr/sbin/ModemManager
/etc/init.d/modemmanager start
```

The original r24 hash should then reappear at `/usr/sbin/ModemManager`.
Do not re-run ingress-pipe allocation manually: the managed backend preserves
its once-per-boot RMNET child/pipe state. Further traffic testing requires a
new allowance because the authorized four-packet test has already been consumed.
