# AP visible, client gets no IP: shared LAN/DHCP path

## Findings and limits

Source inspected at `7d91cc9cc90aeada7952104e299a027812d43880`.
The bridge fix `36d6fc0070bbf99de668925b7ea77f93bf6210d4` and router bake
`c4ca6bf5d8c08139aac8312aad61a072725644fe` are present in that history.
They are source evidence, not proof the currently installed image contains them.

A confirmed packaging defect remains in the shared DHCP fallback:

1. `etc/hotplug.d/net/20-br-lan-attach` attaches either `wlan0` or `phy0-ap0`
   to `br-lan`, assigns `192.168.3.1/24`, and writes a static fallback pool to
   `/tmp/etc/dnsmasq.d/br-lan.conf`.
2. The shipped UCI DHCP config did not set `dnsmasq.confdir`. ImmortalWrt
   24.10.4's init script defaults to `/tmp/dnsmasq.<instance>.d`, not that
   directory. The fallback file therefore was never consumed.
3. When netifd has not resolved LAN's device/subnet, the same init script
   returns from `dhcp_add()` without emitting LAN's normal `dhcp-range`.
   In that condition, bridging the AP is insufficient: the intended backup
   DHCP pool is invisible too. This path is shared across both band choices.

The fix explicitly sets `option confdir '/tmp/etc/dnsmasq.d'` on the sole
shipped dnsmasq instance. It also removes the fallback's `interface=br-lan`:
otherwise making that file effective would restrict the previously unrestricted
instance to Wi-Fi plus loopback, losing USB management's DHCP/DNS service.
Subnet-specific ranges still select which networks receive leases.

Separately, the shipped WPA2 key was `wayne-v1-ap`, not the requested
`test1234`. The fix retains SSID `ImmortalWrt`, uses `test1234`, and updates
the rootfs gate and UCI tests. A wrong WPA2 key causes authentication failure,
not a post-handshake DHCP failure; do not conflate them.

The source bridge already has `bridge_empty=1`, both AP port names, and a
separate USB subnet (`192.168.1.0/24`). LAN already has a DHCPv4 pool
`192.168.3.100` through `192.168.3.249`, lease time `12h`; firewall LAN input
is ACCEPT and includes logical `lan` and `usb0`. Those source configs do not
justify changing NAT, firewall, band, country, calibration, or modem settings.
The new regression is wired into the split-ROM assembly-helper CI step.

### Device observation

The supplied PC was intermittently reachable. When reachable it identified as
`devhamid`; SSH from it to `192.168.1.1` timed out, with no ECM interface or
`192.168.1.0/24` route. A subsequent read-only `adb devices -l` reported
`ed0cc268 recovery`, product `fox_wayne`, model `MI_6X`. This was recovery,
not a running OpenWrt system. No phone config, modem state, partitions, or
firmware were changed. No live client lease or cold-boot success is claimed.

### Modem dependency

`wlan-load.sh` observes modem state only in a bounded wait and continues even
when it is offline. If a PHY already exists, that wait is bypassed. The loader
has no `allow_boot=1` prerequisite; the WLAN init and WLFW helper are separate
services. Initial ICNSS/WLFW firmware readiness is still required before any
AP can operate. Source inspection of a bounded userspace wait does NOT prove
that the underlying WLFW service is available with MPSS disabled.

Keep `allow_boot=0` unchanged. Once OpenWrt is back, record its actual value,
modem subsystem state, `iw dev`, WLAN logs and FW-ready evidence in the same
boot. If the intended AP reaches WPA2 authorization while MPSS remains offline,
DHCP on its LAN bridge must not depend on LTE connectivity. If there is no PHY
or no authorized AP, that is an earlier WLAN bring-up failure, not evidence
against the DHCP fix. The repo still bakes `allow_boot=1`; this report does not
assert the operator's temporary disabled setting has been baked into the ROM.

## Evidence sources

- `overlay-openwrt/etc/config/{network,dhcp,wireless,firewall}`.
- `overlay-openwrt/etc/hotplug.d/net/20-br-lan-attach`.
- `scripts/assemble-2410.py`, `install_wayne_router()` copies the hook/configs.
- `overlay-openwrt/usr/lib/wayne/wlan-load.sh`, `modem_up()` and `main()`.
- Official 24.10.4 init: https://raw.githubusercontent.com/immortalwrt/immortalwrt/v24.10.4/package/network/services/dnsmasq/files/dnsmasq.init
  (`dnsmasq_start()` confdir selection and `dhcp_add()` network lookups).
- dnsmasq manual: https://thekelleys.org.uk/dnsmasq/docs/dnsmasq-man.html
  (`--interface` and `--test`).
- The same include-directory mismatch was checked against the init script in
  the older local `/opt/data/wayne-openwrt-2410.zip` initramfs. That archive is
  not evidence of the current phone's installed build.

## Reversible on-device application

Do this over USB SSH after the other worker returns the device to OpenWrt.
Do not reboot, flash, or enable the modem for this task. First inspect
`/etc/wayne-build.json`, `iw dev`, `uci show network`, `uci show dhcp`,
`ubus call network.interface.lan status`, and generated
`/var/etc/dnsmasq.conf.*`. If LAN uses a custom subnet/pool or there is more
than one dnsmasq instance, adapt to that configuration rather than applying
this default-profile repair.

Install this commit's updated `20-br-lan-attach` at
`/etc/hotplug.d/net/20-br-lan-attach`, mode 0755, retaining a backup of the
old hook. Then run the following on the PHONE (not the PC):

```sh
set -eu
backup=/root/wifi-dhcp-backup-$(date +%s)
mkdir -p "$backup"
cp /etc/config/dhcp /etc/config/wireless "$backup/"
if [ -f /tmp/etc/dnsmasq.d/br-lan.conf ]; then
    cp /tmp/etc/dnsmasq.d/br-lan.conf "$backup/br-lan.conf"
fi
printf 'Rollback directory: %s\n' "$backup"

# Guards: this recovery is for the shipped LAN profile only.
[ "$(uci -q get network.lan.device)" = br-lan ]
[ "$(uci -q get network.lan.ipaddr)" = 192.168.3.1 ]
[ "$(uci -q get network.lan.netmask)" = 255.255.255.0 ]
[ "$(uci -q get wireless.default_radio0.network)" = lan ]
[ "$(uci -q get dhcp.lan.interface)" = lan ]
[ "$(uci -q get dhcp.lan.ignore || true)" != 1 ]
[ "$(uci show dhcp | grep -c '=dnsmasq$')" = 1 ]

AP=$(iw dev | awk '$1=="Interface" {i=$2} $1=="type" && $2=="AP" {print i; exit}')
case "$AP" in wlan0|phy0-ap0) ;; *) echo 'No supported AP; stop here'; exit 1 ;; esac

uci set 'dhcp.@dnsmasq[0].confdir=/tmp/etc/dnsmasq.d'
uci commit dhcp
uci set wireless.default_radio0.ssid=ImmortalWrt
uci set wireless.default_radio0.encryption=psk2
uci set wireless.default_radio0.key=test1234
uci commit wireless

# Replace the old tmpfs fallback so its Wi-Fi-only interface restriction is gone.
rm -f /tmp/etc/dnsmasq.d/br-lan.conf
ACTION=add INTERFACE="$AP" sh /etc/hotplug.d/net/20-br-lan-attach
# This reload changes AP credentials and disconnects existing wireless clients.
wifi reload
```

The hook leaves `/etc/config/network` untouched, avoiding the historical
single-file bind-mount/`uci commit network` problem. If kernel bridge creation
or attachment fails, stop and capture `ip link`, `brctl show`, and netifd logs;
the existing hook suppresses command errors, so its zero exit is not proof.
Confirm the postconditions below. A new ROM build includes these source changes;
this source commit itself neither updates nor flashes the phone.

Rollback over USB: restore the backed-up DHCP/wireless files and hook, restore
the backed-up fallback file if present (otherwise remove the newly created one),
restart dnsmasq, then `wifi reload`. Do not overwrite unrelated subsequent edits.

## Acceptance verification (not yet performed on hardware)

1. Record the installed build identity and modem-disabled state without changing
   either. Use `uci -q get wayne-modem.main.allow_boot`, the `name`/`state` files
   below `/sys/bus/msm_subsys/devices`, `iw dev`,
   `/root/wlan-load.log`, and `dmesg` WLAN/ICNSS/WLFW messages. Do not infer
   the running configuration from this branch's defaults.
2. On the PHONE, identify the actual `type AP` interface and SSID with `iw dev`.
   Inspect `ubus list 'hostapd.*'` and the corresponding
   `ubus call hostapd.<actual-ifname> get_clients`; verify WPA authorization
   when the client connects. A debug SSID is not the `ImmortalWrt` AP.
3. `brctl show` must list the actual AP under `br-lan`;
   `/sys/class/net/br-lan/brif/<actual-ifname>` must exist, and
   `ip -4 addr show dev br-lan` must show `192.168.3.1/24`.
   Check again after every Wi-Fi reload/band switch.
4. `grep '^conf-dir=' /var/etc/dnsmasq.conf.*` must include
   `/tmp/etc/dnsmasq.d`. Inspect that directory's `br-lan.conf` and generated
   configs for the LAN pool; run `dnsmasq --test --conf-file=<active-config>`
   using the actual config path from the running dnsmasq process. Check
   `pidof dnsmasq` and `netstat -lunp` for UDP port 67. Do not rely on
   `dnsmasq --test` with no argument: it may test a different file.
5. Start `tcpdump -ni br-lan -e -vv 'udp port 67 or udp port 68'` if tcpdump is
   available, and follow `logread -f`. On a SEPARATE client, forget the saved
   network and join `ImmortalWrt` with `test1234`, automatic IPv4/DHCP enabled.
   Do not repurpose the PC's sole Wi-Fi uplink and cut the remote management path.
6. Pass only when the client shows `192.168.3.100`-`192.168.3.249/24`, gateway
   and DNS `192.168.3.1`, the client's MAC appears in `/tmp/dhcp.leases`, and
   `ping 192.168.3.1` succeeds from that client. Capture DHCP
   DISCOVER/OFFER/REQUEST/ACK, not just a port-67 listener. No LTE/internet
   test is required while the modem is deliberately disabled.
7. If DISCOVER is visible on the AP but not `br-lan`, investigate bridge/driver
   forwarding. If it reaches `br-lan` but no OFFER, inspect the active pool,
   dnsmasq log, and `iptables-save`/`ebtables` counters without flushing rules.
   If OFFER/ACK leaves but the client never receives it, inspect the AP
   downlink/authorization. An INPUT/LAN policy failure is separate from NAT.
8. Verify 2.4 GHz and 5 GHz sequentially, never by adding a second radio on the
   same PHY. Save/restore the existing band/channel/htmode and retain the legal
   deployment country. Repeat bridge membership, WPA authorization, DORA,
   lease and client ping on each band. The fix does not enable simultaneous DBS.
9. After coordinating with the modem worker, repeat after a real cold boot and
   a Wi-Fi reload. Verify USB management DHCP still works. These hardware gates
   remain OPEN until the results are captured; host tests cannot close them.

## Offline regressions

Executed on the agent host: the new DHCP suite passed all six tests, including
an upstream dnsmasq 2.90 parser and its poisoned-file negative control. The
wireless UCI suite passed all five tests with an actual host-built OpenWrt UCI
CLI, including first-boot config preservation. These are not the phone's
binaries: UCI source was `74f6277aabffc943d026f406df57c22595134c42` and
libubox was `184418767364cacbab01525b533a8717d5e117e1`.

The complete selected offline verification ran 72 Python tests: 71 passed and
one ARM64 bootstrap/emulator test was skipped because its CI-only fixtures were
not supplied. Router, WLAN, upgrade, JS radio, OTA shell and USB-gadget checks
passed; `git diff --check` passed. Logs are in the task scratch directory,
`wifi-dhcp-evidence/verification.json`. No ROM build or hardware test ran.

```sh
WAYNE_TEST_DNSMASQ=/path/to/host/dnsmasq python3 scripts/test-wifi-dhcp.py -v
WAYNE_TEST_UCI=/path/to/host/uci python3 scripts/test-wireless-uci.py -v
python3 scripts/test-router.py -v
python3 scripts/test-wifi.py -v
```

The new test executes the shipped hotplug script with isolated commands and
filesystem paths. Its real-dnsmasq test validates the included pool and adds an
invalid directive as a negative control: before the fix dnsmasq ignores that
file and incorrectly succeeds; after the fix it rejects it. This proves file
consumption and syntax, not DHCP packet delivery or AP hardware operation.
