# Does the kernel base explain slow modem discovery? (2026-12-20)

Question from the owner: "look at latest kernel vs build-all-rekernel, what causes modem slow".

## Answer: the base does not touch the modem path at all

Bases compared:

- lean base (ours): `origin/build-all-rekernel`, shipped as `wayne/bar-base`
- latest base (dev's, used by `beta26`): `origin/feat/le9uo-switch-zstd`
  (documented in `docs/evidence/wayne-lean-kernel-reboot-test-20261218.md:69`)
- merge-base: `a1e6b3a97`

Whole-tree distance between them:

```
756 files changed, 27882 insertions(+), 4823 deletions(-)
```

Modem-path distance between them (ipa, qmi_interface, qrtr, rmnet, modem_boot,
net/ipa, glink, smd):

```
drivers/net/ethernet/qualcomm/rmnet/rmnet_map_data.c | 16 +++++++----------
net/qrtr/qrtr.c                                      | 10 +++++++++-
2 files changed, 15 insertions(+), 11 deletions(-)
```

Both diffs are the v4.19.325-cip136 merge, not modem bring-up work:

- `rmnet_map_data.c`: `csum_start_offset` computed from
  `skb_network_header_len(skb)` instead of a transport-header pointer diff.
  Uplink checksum offset only; nothing to do with discovery.
- `qrtr.c`: `qrtr_endpoint_post()` adds `size > len` bounds check, and
  `qrtr_create()` confines the family to `init_net`
  (`-EAFNOSUPPORT` outside it). Hardening. On wayne every QRTR user
  (qmi-proxy, qrtr-ns, pd-mapper, MM) runs in `init_net`, so the new
  refusal never fires.

`git log <merge-base>..feat/le9uo-switch-zstd -- <modem paths>` returns a
single entry, that same CIP136 merge.

## What the 756-file gap actually is

72 commits touch `mm/` and `kernel/sched/` — the le9uo working-set
protection, memcg and writeback work. That is where the reboot hang lives
(see `docs/evidence/wayne-hang-verdict-20261220.md`), and it is the reason
`wayne/bar-base` is the shipped base.

## So why is discovery 84 s on one boot and 600 s on another?

Because the modem path is identical between bases, the spread cannot be a
base difference. It is a boot-time race inside one kernel, and it was
measured on the lean base alone:

| boot | time to a modem object | outcome |
| --- | --- | --- |
| barbase10 (5 reboots) | 84, 84, 84, 84, 90 s | connected, route=1 |
| barbase10 (long boot) | 402 s none → 419 s registered → 437 s connected | connected on its own |
| barbase8 boot 1 | 650 s, none | dead until the next reboot |
| barbase15 boot 1 | 236 s | connected, route=1 |

Two failure shapes, not one:

1. **Late but self-healing** — the modem object appears on its own once the
   firmware is ready. Nothing to fix, only to wait.
2. **Never** — MM has no modem object and re-reporting the net port does
   not create one, because MM never received a QMI port. `mmcli
   --report-kernel-event` cannot replay a QRTR/QMI port
   (`InvalidArgs: device qrtr/qrtr0 not found`), and `qmi-proxy` is
   already `running:true` with `qrtr-ns` and `pd-mapper` alive, so the
   userspace stack is not the thing that is missing.

Shape 2 is what `wayne-modem-heal` now covers: after the bounded
re-report rounds fail, it restarts the **modem subsystem** once through
`/sys/class/modem-boot/modem0/restart`, waits 60 s and re-reports three
more times. Restarting ModemManager itself stays forbidden — it tears the
bearer down and wedges the modem until a reboot.

## Reproduce

```sh
cd /opt/data/profiles/shifu/cache/scratch/lk-wr
git diff --shortstat origin/build-all-rekernel origin/feat/le9uo-switch-zstd
git diff --stat origin/build-all-rekernel origin/feat/le9uo-switch-zstd -- \
  drivers/soc/qcom/ipa* drivers/soc/qcom/qmi_interface* net/qrtr* \
  drivers/net/ethernet/qualcomm/rmnet* drivers/soc/qcom/modem_boot* \
  drivers/net/ipa*
```
