# Intermittent LTE startup: paired ports, unstable QMI transport

## Outcome: unresolved, device access blocked

Seven acknowledged warm-reboot commands were issued. Six resulting boots were
acquired over USB-ECM; the seventh lost its management link. No permanent modem
fix or reliable-every-boot claim is made. A supervised QMI-proxy candidate remains
an experiment, not a release-qualified change.

## Actual running topology and provenance

The installed ModemManager is managed **1.22.0-r24**, executable SHA-256
`5d8a731ace77fd2e64584a54d39ed8eef3b9a429ab6ed7dee5e09c317462f12f`.
The current kernel is vendor Linux 4.19.325, build banner dated 6 December 2026.
Unlike the historical parentless-IPA boot, current sysfs resolves the parent to
`/sys/devices/platform/soc/soc:qcom,rmnet-ipa/net/rmnet_ipa0`, with a real
`device/driver` link to `rmnet_ipa`. `/dev/qmi/` is absent. Control is **qrtr0**,
not `/dev/qmi/rmnet_ipa0`; **rmnet_ipa0** is MM's parent data port and
**rmnet_data0** is the managed mux-1 bearer child.

The original task described c1aa9d5 as the r25 fix. That commit is the historical
runtime-recovery documentation, not proof of an installed r25 executable. The
current phone does not need the parentless fallback to recognize this topology.

## Captured boots

| Boot ID | Change under test | Acquired result | QRTR reprobing events |
|---|---|---|---:|
| `3dc78156-1339-4990-af53-0979467f2e93` | Baseline; MM debug logging | Connected; `10.105.118.205/30`; pairing guard timed out and respawned | 37 |
| `478dace5-36c6-4454-a4dc-31e22a4fe70b` | Same baseline | Connected; `10.131.206.202/30` | 7 |
| `309e549a-eac3-4c58-a497-a99dbdf812fe` | Same baseline | No MM service/IP at acquisition; a competing stop/kill/restart shell was observed | 20 |
| `36203f49-8556-4325-8f3a-0706ea0d5cf5` | Standalone procd QMI proxy, `--no-exit --verbose` | Connected; `10.104.107.151/28`; verified HTTPS 200 | 0 |
| `ce85e951-06ef-4c1f-866e-e88100fbfa8f` | Diagnostic auto-spawn wrapper, verbose proxy | Connected; `10.105.23.230/30`; verified HTTPS 200 | 0 |
| `e69d601a-3251-4a15-8a30-09e4fbc6fa83` | Diagnostic auto-spawn wrapper, no verbose flag | Connected; `10.136.252.60/29`; verified HTTPS 200 | 7 |

These are **different diagnostic configurations**, not six tests of one fix.
The first summary parser missed ANSI-colored `connected` text; the table above
was regenerated from full captured logs with ANSI escapes removed. Do not reuse
the early machine summaries' false disconnected flags.

The seventh reboot was a negative control restoring the original QMI-proxy
binary. It was acknowledged from boot `e69d601a-3251-4a15-8a30-09e4fbc6fa83`,
but no new phone boot ID was acquired. The follow-on reboot batch was cancelled;
there must be no queued reboot when access returns.

## What the logs establish, and what they do not

Both ports were already present **before** the repeated initialization failures:

```text
[device qcom-soc] creating modem with plugin 'qcom-soc' and '2' ports
[modem0] port 'net/rmnet_ipa0' grabbed
[modem0] port 'qrtr/qrtr0' grabbed
[qrtr0/qmi] endpoint info updated: type 'embedded', interface number '1'
Cannot read from istream: connection broken
[qrtr://0] endpoint hangup: removed
[modem0] port 'qrtr0' no longer controllable, reprobing
```

The baseline therefore does **not** demonstrate an unsupported/null net driver,
wrong data/control pairing, or a missing net-port event. Repeating net-port add
events cannot repair a broken QMI transport. Reprobing every two seconds delays
object export long enough for the existing 60-second wrapper guard to kill and
respawn MM. A separate live shell issuing `modemmanager stop`,
`killall -9 ModemManager`, and restart was also observed during baseline boot 3;
that boot cannot establish an independent spontaneous startup failure.

Owning the QMI proxy independently before MM probing eliminated the observed
hangups on **one** diagnostic boot. However, the exact reason the auto-spawned
proxy connection closes is **not yet isolated**: a verbose auto-spawn wrapper
also changed the behavior, and a quiet wrapper still showed seven reprobes.
No claim of a proven libqmi race, proxy crash, or deterministic fix is justified.
The next test needs an exclusive device window and the proxy's exit/signal trace
with original timing, followed by repeated boots of one unchanged candidate.

## Traffic evidence

Pings bound to `rmnet_data0` received no replies on the captured boots. That is
not equivalent to no LTE data: the SIM restricts destinations. The three
successful diagnostic boots each returned **HTTPS 200, 5,585 downloaded bytes,
TLS verify 0**, bound to the real child interface:

```sh
curl --interface rmnet_data0 --connect-timeout 8 -m 20 \
  --resolve www.byu.id:443:182.0.188.11 \
  -sS -o /dev/null \
  -w 'CODE=%{http_code} BYTES=%{size_download} VERIFY=%{ssl_verify_result}\n' \
  https://www.byu.id/
```

The explicit address preserves hostname/TLS verification and avoids confusing
DNS failure with a broken data bearer. It is a point-in-time test endpoint, not
a persistent network configuration or a guarantee that this address stays valid.

## Root cause (established 2026-12-08, boot 4639cb8f)

Not a net-port pairing bug. On a **good** boot both ports still grab and pair
(`qrtr0 (qmi)` + `rmnet_ipa0 (net)`), yet `/var/log/mm.log` shows the QMI
transport tearing down ~30 times before LTE settles:

```text
cannot connect to proxy: Could not connect: Connection refused
spawning new qmi-proxy (try 1)...
[modem0] port 'net/rmnet_ipa0' grabbed / port 'qrtr/qrtr0' grabbed
[qrtr0/qmi] endpoint info updated: type 'embedded', interface number '1'
<wrn> Cannot read from istream: connection broken
[qrtr://0] endpoint hangup: removed
[modem0] port 'qrtr0' no longer controllable, reprobing
```

MM spawn-races a **fresh `qmi-proxy` on every reprobe** (modem0→modem29, ~2 s
apart, 108 hangup lines). The instance that finally sticks is an **orphan
proxy (ppid=1)** that a *later* MM instance adopts. LTE "works" on a good boot
only after this churn + an MM restart; on a bad boot nothing stabilizes within
procd's 5-retry budget, so no bearer ever forms. The `mm-netport-replay` guard
cannot help — replaying the rmnet_ipa0 add-event does not repair a broken QMI
transport.

Fix implemented on branch `fix/modem-boot-qmi-persistence`: the ROM now stages
`overlay-openwrt/etc/init.d/wayne-qmi-proxy`, registers one procd-owned
`/usr/libexec/qmi-proxy --no-exit` instance with respawn at S97 after
`modem-boot-trigger`, and before the S98 DPM/ModemManager gate. Rootfs assembly
fails closed if the qmi-utils package did not install the executable, and the
packed-image checker requires the service and its S97 rc link. Offline fixtures
cover init syntax, procd command/respawn registration, and packaging/order. This
removes ModemManager's proxy spawn race in the source design; it remains
unverified on the offline device until an authorized boot test is possible.

The radio policy is already implemented in the same ROM: only verified band or
mode readbacks are saved to UCI; boot re-apply is opt-in; restore validates
capability, serving band and access technology, skips active bearers, uses a
one-shot rollback and disables re-apply if registration is not retained. It
never resets or reboots the modem. See [radio persistence](wayne-radio-persistence.md)
for its offline coverage and prior on-device evidence.

## Access blocker and rollback inventory

The PC remains reachable. On the seventh reboot it reports:

- ECM interface `enxeed9a274f9bd`, real USB parent, **carrier 0** and operstate down;
- no 192.168.1.x address; `ip route get 192.168.1.1` incorrectly falls through
  the PC's unrelated Wi-Fi default route;
- composite gadget and `/dev/ttyACM0` still enumerate;
- no response to two bounded serial-console probes; no competing serial reader;
- `sudo -n` requires authentication, so no PC USB reset was attempted.

This is a device management/boot blocker, **not proof that SSH alone failed or
that LTE port pairing caused the boot hang**. Physical recovery/reboot is needed
before verification can continue. No boot image, EFS/NV/modemst, Wi-Fi loader,
thermal policy, or broad network restart was changed by this investigation.
The Wi-Fi AP remained `type AP` on all six acquired boots.

On-device diagnostic leftovers to remove after recovering access:

1. Restore `/etc/init.d/modemmanager` from
   `/root/wayne-lte-backup/modemmanager.init` (only LOG_LEVEL was changed to DEBUG).
2. `/etc/init.d/wayne-qmi-proxy-debug` is **disabled**; remove its diagnostic file
   after checking its identity. No permanent proxy service was installed.
3. `/usr/libexec/qmi-proxy` was restored before the seventh reboot; verified hash
   `0e2829f3c05bc2d1834889fee9e2a536be7685e221846bb6e54702c020971a5d`, identical
   to `/root/wayne-lte-backup/qmi-proxy`. The diagnostic sibling
   `/usr/libexec/qmi-proxy.wayne-original` is an extra copy, not a runtime hook.
4. Keep `/root/wayne-lte-backup/` until rollback and service ownership are checked.

Private raw logs, retry scripts and a corrected `verified-summary.json` are under
`/opt/data/profiles/shifu/cache/scratch/wayne-lte-evidence/` on the agent host.
They include sensitive modem identifiers and are deliberately not published.
The candidate test/service files in the isolated `wayne-lte-fix` worktree are
uncommitted and uninstalled, pending the exclusive-device validation above.
