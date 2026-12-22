# sysupgrade WAYNEUP1 reader: signed-hexdump fix + overlay gate verified (2026-12-22)

Card: `t_fcf3683d` — sysupgrade reader: mask hexdump signed bytes to unsigned + overlay not applied to rootfs.

## Live device

- Running 25.12.1, app `1.3.14-r1`. `/lib/upgrade/platform.sh` on the phone is byte-identical to `overlay-openwrt/lib/upgrade/platform.sh` in the repo: sha256 `f04fb06b693f35c2aba6b820cd38730740fff9a8a953a89270dc61661d418f5f`.
- Installed file contains the hexdump fallback (`command -v hexdump`, `hexdump -v -e '1/1 "%d\n"'`) and the unsigned mask (`b=($1<0)?$1+256:$1`, `printf "%u\n", v`): 5 `hexdump` matches, 1 `od -An` line (od branch kept first).
- Tooling on the device: `od` is **absent**, `hexdump` present at `/usr/bin/hexdump` — the fallback is the live code path.
- Functional check of the signed case on the device shell: a temp file with bytes `0x00 0x20 0xED 0x00` prints from `hexdump -v -e '1/1 "%d\n"'` as `0 32 -19 0`; sourcing `/lib/upgrade/platform.sh` and calling `wayup_read_u32 file 0` returns `15540224` (= 0x00ED2000), the correct unsigned composition. Temp file removed.
- `sysupgrade --test` on this boot with the previously installed 1.3.14 image returned rc=0 (recorded during the OTA session). The old copy is no longer in `/root` (installer cleans it), so a fresh container-level `--test` was not rerun; the device unit probe above exercises the exact failing arithmetic.

## Why the earlier "overlay not applied" regression is closed

- `scripts/assemble-2410.py:1136` installs `overlay-openwrt/lib/upgrade/platform.sh` → `lib/upgrade/platform.sh` in the rootfs; the 25.12 workflow reuses that assembler (`.github/workflows/build-2512-split-rom.yml:123 uses ./.github/workflows/build-2410-split-rom.yml`).
- The packed-archive gate runs on every ROM: `.github/workflows/build-2410-split-rom.yml` extracts `./lib/upgrade/platform.sh` from `rootfs.tar.gz` and runs `scripts/wayne-upgrade.py "$G"`, which asserts the installed hooks match the overlay verbatim and contain the three unsigned-decoder tokens (`command -v hexdump`, `b=($1<0)?$1+256:$1`, `printf "%u\n", v`). `scripts/check-router-rootfs.py` additionally asserts an `od` or `hexdump` binary exists in the shipped rootfs.
- Local unit tests: `scripts/test-upgrade.py` 36 tests OK; `test-upgrade-native.py` needs the assembled rootfs + qemu args (run by the workflow, not locally).
- The 25.12 `1.3.14-r1` build (`50996412664`) and 24.10 build (`50996418884`) both passed the packed-archive gate and published.

## Disposition

Both symptoms in the card are fixed and verified in source + shipped image: signed hexdump bytes are masked (device unit test), and the overlay file is applied (sha256 match on device + build gate). No code change was needed in this run.
