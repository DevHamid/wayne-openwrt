# WLAN live bring-up: missing helper, BDF rejection

## Outcome

AP bring-up remains blocked. Final `iw dev` returned no interfaces (exit 0),
`pidof hostapd wpad` returned no processes, `ubus list 'hostapd.*'` returned
no AP objects, and `ip link show br-lan` reported no such device. No client
association or over-the-air SSID visibility was demonstrated.

## Observed cause and boundary

The flashed rootfs identifies repository commit
`1c39aabfb68b47513f531bdbd3493f3af7803d7d` and kernel source run `44445539855`.
`/root/wlan-load.log` exits immediately with:

    RESULT phy=none: WLFW userspace helper is missing from the ROM

All four 24.10 assembly entrypoints omitted `build-wlfw.sh`, while the assembler
silently omitted the binary when it did not exist. The init script, firmware
and loader were present, but `/usr/lib/wayne/wayne-wlfw` was absent.

Do not interpret `wlan_pd state: 0x1fffffff` as firmware-not-ready: the vendor
`include/soc/qcom/service-notifier.h` defines that value as service UP. It is
not the WLFW FW_READY indication, and waiting for state 0 would be incorrect.

Although the running kernel has no `qrtr_svc_record` symbol, its active
userspace nameserver advertises WLFW service 69, version 1, node 0, port 89.
The helper discovered that endpoint and received successful IND_REGISTER and
CAP responses. Thus absence of that kernel marker alone does not establish a
discovery failure in this boot. The service returned MSA_READY in fw_status
0x4 (subsequently 0x5), not FW_READY.

A static aarch64 build of the repository helper was staged with SHA-256
`652099d6618a539b785da2d366a86134fe4d227b418096b3f1d038faf0086a2f`.
It reached BDF download, then received QMI error 1. Experimental v1 client-ID,
MSA-ready, BDF file-ID/type, and smaller transmit-segment changes did not
remove that rejection. Those source changes were discarded, not committed.
The exact reason for the BDF rejection remains unresolved; this is not a
verified kernel-registry or UCI fix.

CAP identified firmware build
`WLAN.HL.1.0.1.c2-00538-QCAHLSWMTPLZ-1.214870.1`.
The packaged WLAN firmware and base BDF matched the phone's existing
read-only firmware partition by SHA-256, ruling out a simple staging mismatch.
No alternate calibration variants were substituted.

## Reversibility and exclusions

Only the newly installed WLAN helper/service was started and stopped.
All newly staged device candidate binaries and the installed helper were
removed; the helper path was verified absent again. The failed temporary
debugfs mount attempt left no mount. USB management, wireless/network UCI,
boot, modem services, ModemManager, rmnet_ipa0, NV and EFS were not changed.
The boot ID remained `18d41684-5838-4dd9-a044-a299457b6272`.
Every bridge SSH/transfer was enclosed in a ten-attempt retry loop with a
seven-second delay; one read needed a second attempt.

## Shipped correction, not an AP success claim

The workflows now build and check the WLFW helper before all four assembly
calls. Assembly fails before output creation for missing, non-executable or
wrong-architecture helpers, and always includes the binary. The split-ROM
archive gate checks the helper, init script and S98 enable link.

Verification: `test-wlfw-package.py` (5 tests), `test-wifi.py` (18 tests),
`test-2410.py` (25 tests, one ARM64-emulation test skipped), and
`git diff --check` passed. The packaging tests used the real cross-compiled
helper for artifact validation. No new ROM was built, flashed or booted, and
no unverified protocol changes were left on the phone.
