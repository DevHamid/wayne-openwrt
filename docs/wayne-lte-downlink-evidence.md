# Wayne LTE downlink: verified IPv4 delivery, ICMP still unanswered

## Result

On a clean boot, a retained WDS client bound to **embedded interface 1, mux 1** delivered two carrier-DNS replies through `rmnet_data0`. WDS RX advanced **0 -> 1 -> 2 packets, 0 -> 89 -> 178 bytes**; the child interface independently advanced **0 -> 2 RX packets / 178 bytes**. The packet capture contains two inbound mux-1 IPv4/UDP DNS responses from `192.168.144.30` to the call's assigned address `10.108.4.242`, each matching an outgoing DNS transaction.

**Do not call this a proven general-Internet or ping fix.** A separate retained-client test to `1.1.1.1` sent eight ICMP requests and received no replies. WDS TX advanced by four packets/240 bytes in each ICMP phase, proving the requests rode the probe's own WDS call rather than another bearer's default route.

**Do not attribute success solely to the new DL-filter sender.** One DNS response arrived before `WAN_IOC_ADD_FLT_RULE` and one after it. Both phases already had the corrected endpoint contract and the IPACM-style own-address route with the registered mux-1 QMAP header. The claim that a missing AP-originated DL-filter send makes *all* downlink impossible is not supported by this measurement. The necessity of each individual change is not isolated.

## Changes

- Reconcile DPM with live `GET_EPID=1`, consumer/producer pair `4/5`; WDS Bind now uses `{4,1}` and WDA Set Data Format includes explicit embedded-interface-1 endpoint information. Reject mux zero and do not derive the child name from the mux number.
- Add `wayne-wan-dl.c/.h`, the bounded IPv4 software-routing subset of Android IPACM revision `624b5c54852e34f3df3bdb1abd71de6009428327`: query native RX/TX properties; verify the registered QMAP header's mux; get its handle; add an own-address /32 route to `IPA_CLIENT_APPS_WAN_CONS`; query routing-table handle **and index**; ask the driver to generate filter equations; send a mux-qualified request through **`/dev/wwan_ioctl`**, not a netdev SIOC ioctl. No fabricated route to pipe 9.
- Use the existing `ipa_dflt_wan_rt` table, whose queried handle and index were both 8 in these trials. The owned route used header `dmux_hdr_v4_1` (handle 14) and route handle 15. Index 8 is a measured result, not a hardcoded sender constant.
- Add a source-pinned, retained-socket probe with correct little-endian IPv4 conversion, 64-bit WDS byte counters, missing-counter validity checks, explicit source-address host routes, bounded ICMP/DNS phases, and owned-resource cleanup. It is diagnostic userspace, not a persistent netifd/ModemManager integration.
- Carry the previously reviewed native RMNET mux-1 setup helper. It creates/arms the interfaces only once in a new boot. The traffic probe never repeats ingress allocation.

The native driver UAPI headers are copied verbatim by the userspace build script, not redefined. The original IPACM BSD notice is in `tools/NOTICE.ipacm`.

## Measured traffic

| Trial / phase | WDS TX delta | WDS RX delta | Result |
|---|---:|---:|---|
| ICMP baseline | 4 packets / 240 bytes | 0 / 0 | 0 of 4 ping replies |
| ICMP after filter ioctl | 4 packets / 240 bytes | 0 / 0 | 0 of 4 ping replies |
| Carrier DNS before filter ioctl | 1 packet / 57 bytes | 1 packet / 89 bytes | `example.com` A answers received |
| Carrier DNS after filter ioctl | 1 packet / 57 bytes | 1 packet / 89 bytes | `example.com` A answers received |

The ICMP capture exposed four-byte null frames, which are not IP replies. The later DNS capture contains real matched replies; therefore the earlier ICMP result cannot establish a universally dead downlink or a universally broken QMAP parser. WDA reported DL maximum size 63 even when 2000 was requested; an 89-byte DNS reply nevertheless reached Linux, so do not present that reported value alone as a hard 63-byte delivery limit.

## Reboot and control ownership

The authorized reboot changed boot ID from `4f2237f9-93b6-471e-965d-3af0d117b463` to `8bbd4286-3c3e-4a0c-a635-8b3c38f858b9`. S98 DPM opening succeeded. The existing UIM startup service activated primary GW and a query confirmed USIM ready. No additional provisioning command was issued by this investigation.

ModemManager initialized before that readiness point, first reported `sim-missing`, and subsequently reprobed after WDA `InvalidArgument`. Thus `mmcli -m 0` was not used as a registration verdict. For each decisive test ModemManager was stopped; no competing WDS helper or bearer was running, stale addresses were absent, and QMI NAS independently confirmed LTE/home/PS attached. DPM/WDA were configured on interface 1. Only the probe's retained socket started the application call. `1.1.1.1` or the returned carrier DNS server received a source-pinned host route; there was no competing default route.

After each test, WDS Stop Network returned QMI success; the owned /32 route, address and IPA route were removed, and the header reference released. Address and route snapshots compared equal to the clean pre-trial baseline. Final independent readback confirmed child RX 2/178, no remaining WDS helper or tcpdump, unchanged boot ID and preserved USB route. ModemManager was started again and its net-port event replayed. Its process restoration is not evidence that its startup/reprobe issue is fixed. The bounded test call was not left connected.

## Filter-acknowledgment ceiling and CI-only candidate

Both filter-add and empty-list clear ioctls returned zero. **This does not prove modem acceptance or rule removal.** In the tested source lineage, `ipa_check_qmi_response()` checks a non-success modem result only while `ipa_rmnet_ctx.ipa_rmnet_ssr` is true. Outside SSR it can return zero despite rejection. The original trial-1 log's `DL_SEND_CONFIRMED` label must be read with this correction; the final tool prints an explicit warning instead.

A narrow kernel candidate on `DevHamid/LKGeek_sdm660` branch `fix/wayne-dl-filter-ack`, commit `8f70e295dfba5e481a58e4a863e3e7a3722b24ff`, logs the actual filter response and propagates a failed result independently of SSR. It leaves other QMI operations unchanged. **It is not a proven downlink repair.** `DevHamid/Kernel_Action` run **47104316550**, workflow **build-kernel.yml**, completed successfully using that source branch. Artifact metadata and source-selection log are retained. A subsequent PC-side artifact-download verification failed; no artifact bytes are advertised as verified or ready to flash.

**No local kernel build, flashing, re-image, sysupgrade, or partition write was performed.** System, vendor, userdata, bootloader, recovery, EFS/NV and calibration were not modified. No known-good OrangeFox backup/restore path was established in this task, so the CI kernel was not installed. QMAP offsets and the hardware pipe contract were not changed.

## Evidence and reproduction

- `wayne-dl-trial1.log`: source-pinned ICMP/WDS counters and cleanup.
- `wayne-dl-trial2.log`: successful DNS, same-client before/after counters and cleanup.
- `wayne-dl-trial2.pcap`: actual packets; MD5 `8c4fd5c88286fca812861be954bba571`.
- `wayne-dl-transfer-final.log`: chunked staging and target no-socket self-tests; tested final probe MD5 `e107fd1a1908cd4ef25af3fab8e5e6d1`.
- `wayne-dl-final-closeout.log`: independent counters, routes, boot identity and process restoration.
- `tests/verify-wayne-dl-evidence.py`: parse the raw capture, match DNS transactions, validate mux/source/destination and reconcile WDS deltas.

Build userspace only with `KERNEL_SOURCE=<pinned-kernel-checkout> CC=<aarch64-musl-gcc> OUT=<build-directory> sh scripts/build-wayne-dl-probe.sh`. Inspect all current device ownership, registration, routing and once-per-boot ingress state before any later live use. `--selftest` opens no sockets; `--run internet` performs the bounded ICMP comparison; `--run internet dns` performs the bounded comparison against the WDS-returned DNS server. The helper requires exclusive ownership of AP-originated DL filter requests and does not preserve another filter manager's rule set.

Next: integrate the verified mux-specific route/header and sender into the managed bearer lifecycle, resolve the separate MM startup/reprobe issue, and test public reachability independently. Do not install the CI kernel merely to claim the already-observed DNS delivery.
