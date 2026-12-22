# Managed LTE r24 service recovery and startup contract

## Verified service gates

- Boot ID stayed `0c253722-51d4-4dab-86ff-045209a3f021`; no reboot or flash.
- Installed MM binary SHA-256 matched the r24 CI package exactly:
  `5d8a731ace77fd2e64584a54d39ed8eef3b9a429ab6ed7dee5e09c317462f12f`.
- Real ports: `qrtr0 (qmi)` and `rmnet_ipa0 (net)`; TELKOMSEL, LTE/home.
- Working manual request:
  `mmcli -m any --simple-connect=apn=internet,allowed-auth=none,ip-type=ipv4`.
- Explicit connect of the initial EPS attach bearer was refused as unsupported;
  no WDS-error-70 workaround or arbitrary duplicate client was necessary.
- Native netifd `wwan` then successfully disconnected/reconnected the managed
  default bearer and applied its newly allocated settings. Final address
  `10.111.17.113/30`, gateway `10.111.17.114`, DNS `192.168.144.30`, metric 30.
  These are observed allocations, never hardcoded startup defaults.
- `curl --interface rmnet_data0 -sS -o /dev/null -m 12 -w
  'CODE=%{http_code} BYTES=%{size_download} REMOTE=%{remote_ip}
  VERIFY=%{ssl_verify_result}' https://www.byu.id/` returned code 200,
  5,585 bytes, remote `182.0.188.11`, TLS verify 0, exit 0.
- Exact plain-HTTP acceptance probe `curl -o /dev/null -m 12 http://byu.id/`
  did not pass: initially exit 28/timeout, finally exit 7/connect failure.
  HTTPS success is not represented as success of that distinct requirement.

## Boot and restart contract now installed and assembled

1. Leave QRTR nameserver, read-only rmtfs, PIL and WLAN services independent.
2. S97 `modem-boot-trigger` retains the existing `allow_boot=1` / rmtfs gate.
3. S98 `wayne-dpm-open` waits on real QRTR control, opens DPM embedded/1 with
   modem RX4/TX5, raises the IPA parent link, invokes UIM synchronously, sets
   DMS radio online and starts MM through its normal procd init service.
4. Do not enable the independent package S70 MM start or a second S99 UIM
   activation. Duplicate starts leave an already usable modem untouched.
5. Require managed MM r24 from CI run 47114692461, source
   `4a51eddf4e8ee3c0af39968a8f642f6fd11f386d`. Reapply qcom-soc IPA tagging and
   no-udev startup patches after package extraction; a package reinstall
   otherwise restores the stock rule/wrapper.
6. The wrapper uses bounded fresh both-port replay on every start, returning
   failure to the existing five-retry procd policy if pairing is absent.
   QRTR has no `/sys/class/net/qrtr0`; do not gate on that fictitious netdev.
7. The monitor uses `qcom-soc` as its valid UID when `physdev` is empty.
   Native netifd `wwan` owns connect, IPv4 address/default route/DNS, using
   APN `internet`, IPv4 and allowed-auth `none` from persistent UCI defaults.
8. Individual preflight QMI commands have a real child watchdog (BusyBox has
   no `timeout`). Repeated DPM reassertion is diagnostic-only, disabled by
   default: an open reply is not an endpoint-sysfs or traffic guarantee.

## Limitations and preservation

The service was recovered again after an MM restart, but the first handover
inherited a stale `up` dynamic interface from the old monitor. Recreating only
that runtime `wwan` was necessary. Persistent UCI `wwan` is saved for next boot;
no network/WLAN restart was used. Therefore automatic restart recovery,
owner-watched cold boot and fresh-ROM boot remain unverified.

Wireless/DHCP/firewall config hashes and the existing 192.168.3.0/24 legacy
MASQUERADE / forward rules were unchanged. This acquired boot already lacked
`phy0-ap0` and `br-lan`; no Wi-Fi service was restarted or reconstructed, and
no new client-internet verification is claimed. Public-internet/carrier-account
entitlement and the failed port-80 service are separate unresolved questions.

Offline validation covers real init dispatch, DPM/UIM-before-MM order, fail-closed
DPM handling, both-port replay, source-drift/no-partial-write, patch idempotency,
and actual watchdog success/failure/timeout. These tests are not hardware boot
proof. Run `python3 scripts/test-2410.py`; it includes the focused
`test-modem-startup.py` suite.
