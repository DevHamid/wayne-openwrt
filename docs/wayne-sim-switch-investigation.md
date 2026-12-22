# Wayne data-SIM switching — RESOLVED, on-device verified (7 Dec 2026)

> **Update — now working.** Since this investigation was written, the switch was
> qualified live. The modem still rejects the physical-slot-mapping API below, but
> the **separate UIM Change Provisioning Session (0x0038)** operation with the
> `primary-gw-provisioning` session type **is honored**. Moving that session to the
> other populated USIM slot switches the data card. Verified both directions through
> the real dashboard control path, reversible, no reboot. See
> [live evidence and exact outputs](evidence/wayne-sim-switch-live-verified.txt).
> The historical findings below are retained for provenance on *why* the MM
> physical-slot route fails and why provisioning is a distinct operation.

## Original investigation (historical)

## Result and acceptance boundary

**No verified switch has been delivered, and there is no defensible proof that
this hardware/firmware cannot switch data SIM. Do not close the feature request.**
The phone was reported in recovery after lost USB-ECM. This investigation did
not SSH to the phone or bridge, reboot, change modem logging, drop a bearer,
provision a SIM, or send a slot/power/AT setter. No recovery-complete confirmation
was received. Source inspection and historical captures are explicitly not a
live switching test.

The previous PROGRESS claim that the hardware/driver cannot support switching
was too strong. What is proven is narrower: the existing **physical-slot mapping
API used by ModemManager does not work on the captured firmware**, and the UI
has no qualified alternative. Qualcomm **provisioning** and **default-data
subscription selection** are different operations. A negative result for one
must not be promoted into a negative result for all three.

## Exact captured output, with provenance

[Selected verbatim historical excerpts](evidence/wayne-sim-switch-offline.txt)
are retained without subscriber identifiers. They include:

```text
modem.generic.primary-sim-slot                  : --
modem.generic.sim-slots                         : --
<<<<<<   message     = "Get Slot Status" (0x0047)
<<<<<< TLV:
<<<<<<   type       = "Result" (0x02)
<<<<<<   length     = 4
<<<<<<   value      = 01:00:5E:00
<<<<<<   translated = FAILURE: NotSupported
```

This is an MM debug capture, **not** a newly executed `qmicli` command. Boot ID
`36203f49-8556-4325-8f3a-0706ea0d5cf5` reports firmware
`MPSS.AT.3.1-00777-SDM660_GEN_PACK-1.290939.2.294155.1` and ports
`qrtr0 (qmi), rmnet_ipa0 (net)`. The full private log SHA-256 is
`076e7c0dbc6d796e1ab9634a2323b580b71b361e059b20573e7e6724196b9da6`.
The same boot log records:

```text
Tue Dec  8 01:41:09 2026 daemon.notice procd: /etc/rc.d/S98wayne-dpm-open: [uim-activate] sending ChangeProvisioningSession (0x0038) primary-gw activate=1 slot=1, txn=1
Tue Dec  8 01:41:09 2026 daemon.notice procd: /etc/rc.d/S98wayne-dpm-open: [uim-activate] SUCCESS: modem accepted provisioning session activation
```

Acceptance of **slot 1** activation does not establish slot 2, a working switch,
or successful rollback. It does establish why `0x0047` rejection is insufficient
to dismiss `0x0038` without qualification.

An earlier private `qmicli -d qrtr://0 --uim-get-card-status` capture shows primary
GW on slot 1, a ready USIM in slot 1 and a detected USIM in slot 2. Its SHA-256 is
`d9135884f7b8ad088543c0d100af51e7920a46b0c6820567bb39add69120764e`.
It is a **different acquisition**, not the same boot or a switching test.

The LTE investigation identifies its historical binary as **1.22.0-r24**, with
SHA-256 `5d8a731ace77fd2e64584a54d39ed8eef3b9a429ab6ed7dee5e09c317462f12f`.
The task context calls the current build r25. This discrepancy is not resolved
by guessing: record `opkg status modemmanager` after access returns. The
historical log must not be relabelled as an r25 test.

## Investigation of the five requested control paths

### 1. ModemManager SetPrimarySimSlot

Inspected upstream **1.22.0**, peeled commit
[`03f786ce66360d67c669f4f122f8aa458e6f01ea`](https://github.com/linux-mobile-broadband/ModemManager/tree/03f786ce66360d67c669f4f122f8aa458e6f01ea).
This is the base version of the patched package, not proof of the current
installed patched executable.

- [`src/mm-iface-modem.c`, lines 1269–1289](https://github.com/linux-mobile-broadband/ModemManager/blob/03f786ce66360d67c669f4f122f8aa458e6f01ea/src/mm-iface-modem.c#L1269-L1289)
  checks the SIM-slot array and rejects a requested slot beyond it with
  `Requested SIM slot number is out of bounds`.
- [`src/mm-shared-qmi.c`, lines 3338–3349](https://github.com/linux-mobile-broadband/ModemManager/blob/03f786ce66360d67c669f4f122f8aa458e6f01ea/src/mm-shared-qmi.c#L3338-L3349)
  translates Get Slot Status NotSupported into
  `QMI SIM slot switch operation not supported`. This is the origin of the
  overly broad-sounding error; **no provisioning attempt is made there**.
- Its setter, lines 3511–3604, first repeats Get Slot Status, derives the active
  logical ID, and only then sends UIM Switch Slot (`0x0046`). It has no fallback
  that migrates primary-GW provisioning to another card.
- Successful SetPrimarySimSlot invokes `mm_iface_modem_process_sim_event`, which
  disables/reprobes the modem (lines 1244–1248). **Do not call it as a harmless
  read-only probe while connected**, even for the current slot.

Conclusion: the existing MM API is unavailable for the captured topology. That
is a userspace/control-path conclusion, not proof of physical incapability.

### 2. QMI UIM via qmicli

Inspected libqmi **1.34.0**, commit
[`3f07d6e5b4677558543b3b4484ea88ad92257e92`](https://github.com/linux-mobile-broadband/libqmi/tree/3f07d6e5b4677558543b3b4484ea88ad92257e92),
[`data/qmi-service-uim.json`](https://github.com/linux-mobile-broadband/libqmi/blob/3f07d6e5b4677558543b3b4484ea88ad92257e92/data/qmi-service-uim.json)
and [`src/qmicli/qmicli-uim.c`](https://github.com/linux-mobile-broadband/libqmi/blob/3f07d6e5b4677558543b3b4484ea88ad92257e92/src/qmicli/qmicli-uim.c).

| Operation | Message | Evidence/status |
|---|---|---|
| Get Supported Messages | `0x001E` | Read-only; no retained Wayne result found in inspected captures. Collect after recovery. A listed bit alone is not behavioral qualification. |
| Get Card Status | `0x002F` | Returns a card/application array for both slots; no per-slot request input. Historical success. Do not invent `--uim-get-card-status=2`. |
| Power Off/On SIM | `0x0030` / `0x0031` | Setters, not harmless discovery. Not run. No evidence that repowering alone moves primary-GW or DDS. |
| Change Provisioning Session | `0x0038` | Separate slot + AID + session-type activation/deactivation. Historical slot-1 activation accepted; slot-2 migration and rollback untested. |
| Switch Slot | `0x0046` | qmicli first requests `0x0047` to derive the logical slot (lines 1216–1287, 2944–2949). An error from `--uim-switch-slot=2` may therefore be a failed **read**, not a rejected `0x0046` write. Not run. |
| Get Slot Status | `0x0047` | Historical modem response NotSupported (94). This does not answer support for `0x0038`. |

The repository's `tools/wayne-uim-activate.c` hardcodes slot 1 and a historical
AID. It is **not** a generic two-SIM switch and must not be called with imagined
slot arguments. A future switch must discover the current slot-specific USIM AID,
not copy the ISIM AID or the other card's AID. libqmi 1.34.0 directly sends Change
Provisioning Session; its failure callback misleadingly prints `could not power
off SIM` (line 985). That string does not prove a power-off preamble occurred.

### 3. AT-command path

Historical MM inventory exposes QMI and net ports, no AT port. That establishes
only **no MM-managed AT channel in that capture**. It does not prove all raw SMD
or vendor channels are absent. After recovery, inventory `/dev/smd*`,
`/dev/ttyHS*`, `/dev/ttyUSB*`, `/dev/ttyACM*`, `/dev/wwan*` and identify a channel's
actual driver/owner before any write. A serial console or diagnostic port is not
an AT port. No Qualcomm/Xiaomi slot-select AT command was qualified, and no
Quectel/SIMCom/Huawei-specific command should be transplanted on that basis.
No AT commands were sent. This path remains unqualified, not disproven.

### 4. Android/Qualcomm subscription control

A Wayne Android device configuration at immutable commit
[`b553b76db24de6e3e8878d13f0794353d5116b6f/vendor.prop`](https://github.com/OdSazib/device_xiaomi_wayne-common/blob/b553b76db24de6e3e8878d13f0794353d5116b6f/vendor.prop)
contains exactly `persist.radio.multisim.config=dsds`. It is an Android port's
configuration, **not a dump of this phone's currently loaded stock firmware**.
It supports DSDS as the intended Android configuration, not verified DSDS on
OpenWrt and not a standalone OpenWrt setter.

A Qualcomm BSP reference (SDM670/710 generation, **not the exact Wayne binary**)
at commit
[`9f4c0d4b9116d6e31ade3b7dac6c70996c14d0c1`](https://github.com/David112x/android_vendor_qcom_proprietary/tree/9f4c0d4b9116d6e31ade3b7dac6c70996c14d0c1)
separates:

- UIM provisioning-session/application state in
  `qcril-hal/modules/uim/src/qcril_uim_card.cpp`, including
  `qcril_uim_fill_change_session_params` and `qcril_uim_change_prov_session_callback`.
- Android default-data preference and NAS dual-standby coordination in
  `qcril-hal/modules/nas/src/qcril_qmi_nas.cpp` (lines 28840–28939 and 39615–39633).
- Explicit QMI DSD **Switch DDS** (`0x004E`) and read-only **Get Current DDS**
  (`0x004F`) in
  [`qmi/data/data_system_determination_v01.h`](https://github.com/David112x/android_vendor_qcom_proprietary/blob/9f4c0d4b9116d6e31ade3b7dac6c70996c14d0c1/qmi/data/data_system_determination_v01.h#L3830-L3911).
  Primary/secondary subscriptions are logical subscriptions, **not automatically
  physical slots 1/2**. Switch response acceptance and asynchronous completion
  indications are distinct.

This is a second candidate if primary-GW migration is insufficient, not proof
that Wayne honors DSD DDS messages. The installed qmicli command list must be
checked before assuming it offers them. If absent, any raw-QMI implementation
needs exact IDL TLVs, service discovery, bounded timeouts, response correlation
and tests; no blind setter is shipped here. `qmuxd` is transport plumbing, not a
magic slot-select CLI. Android qcrild/IMS binaries depend on their Android
runtime, services and properties; no verified musl/OpenWrt execution of that
stack was found. Do not start it alongside ModemManager as a shortcut.

The [pmOS/Nura provisioning guide](https://wiki.nura.eco/wiki/User:TravMurav/Dual-Sim_QMI_draft)
documents primary-GW application selection on other Qualcomm phones. It supports
investigating this route, **not claiming it works on Wayne**. Its suggestions to
stop services or reboot must not be followed in the current recovery window.

### 5. Standby mode versus data selection

The Android configuration says **DSDS (dual SIM dual standby)**. One ready USIM,
one detected USIM and only primary-GW provisioned in the OpenWrt capture do not
prove either single-standby-only hardware or functioning dual standby. Both
physical cards can be visible while only one logical data subscription is
configured. Switching data is expected to involve a service interruption; it is
not a zero-impact toggle. Repower alone is not established as sufficient.

## Safe next evidence collection — not executed on the phone

After the user/shifu explicitly confirms recovery is finished and phone SSH is
back, transfer `scripts/collect-sim-switch-evidence.sh` and run **on the phone**:

```sh
sh collect-sim-switch-evidence.sh --confirmed-running-openwrt /root/sim-switch-evidence-1
```

This makes no SSH connections itself and refuses a missing confirmation flag,
relative destination or existing destination. Its new directory/file are
0700/0600. It uses fixed read-only mmcli/qmicli requests through the existing
proxy, bounds each command to 20 seconds, preserves stdout/stderr and exit status,
and brackets the capture with boot ID, uptime and MM state. All card identities
in that private transcript must be redacted before publication. Query failure
is recorded, not silently converted to a supported capability. The script's
exit 0 means collection completed, **not that every query succeeded**.

There is no slot/provisioning/power/bearer setter, MM restart, debug-level
change or AT write in it. It does not qualify switching. Host tests use labelled
command stubs solely to exercise this collector, never as modem evidence.

## Qualification before any functional dashboard switch

Current instructions prohibit disruptive modem actions, even if SSH returns.
A later **separately authorized disconnected maintenance window** is required
for any provisioning/slot/DDS write. Preserve USB management independently and
coordinate exclusive modem ownership. Capture exact request/response, current
USIM AIDs and primary/secondary-GW mappings; do not assume slot = subscription.
A candidate is not accepted until both directions are exercised with:

1. No active bearer when starting the write; fail closed if state is unknown.
2. Slot-specific USIM application, provisioning mapping and SIM identity readback.
3. Reacquired MM SIM identity/operator and a newly connected data bearer on the
   requested SIM; prove traffic on `rmnet_data0`, not merely a QMI success code.
4. The reverse switch and service restoration, without reboot or lost USB access.
5. ROM-baked implementation behind the existing write ACL, explicit confirmation,
   concurrency lock, rejection of invalid/absent/locked cards and stale evidence,
   and readback before reporting success. No generic shell/QMI RPC.

Until then the Switch SIM control must remain disabled and its backend must
return an explicit error. The best **currently verified** alternative is to keep
using the already-provisioned slot-1 data path. For an immediate two-carrier
requirement, use a separately qualified modem/router; physically swapping SIMs
or boot-time selection on this phone is not claimed tested. The most promising
Wayne software route is dynamic primary-GW provisioning, followed if necessary
by logical-subscription/DDS integration — not a declaration that the hardware
cannot do it.

**Acceptance (a) and (b) are both unmet.** The work is blocked, not completed.
