#!/usr/bin/env python3
"""Fail if a packed 24.10 image omits required Wayne debug components."""
import argparse
import gzip
import hashlib
import importlib.util
import json
from pathlib import Path
import stat

spec = importlib.util.spec_from_file_location('assembly', Path(__file__).with_name('assemble-2410.py'))
assert spec is not None and spec.loader is not None
assembly = importlib.util.module_from_spec(spec)
spec.loader.exec_module(assembly)


def check(image_path, source_kernel, expected_ujail=None, max_mib=32):
    kernel, ramdisk = assembly.boot_parts(image_path.read_bytes())
    assert kernel == source_kernel.read_bytes(), 'Kernel payload changed'
    # The 24.10 RAM diagnostic image intentionally carries the whole rootfs
    # (incl. the radio stack and modem firmware), so the ceiling is a
    # parameter.  Images written to the 32 MiB boot partition keep the
    # conservative default.
    assert image_path.stat().st_size < max_mib * 1024 * 1024, f'Boot image exceeds {max_mib} MiB limit'
    files = {name: (mode, data) for name, mode, data in assembly.newc(gzip.decompress(ramdisk))}
    required = [
        'init', 'sbin/init', 'sbin/procd', 'usr/libexec/login.sh', 'bin/busybox-static',
        'usr/bin/rmtfs', 'etc/init.d/rmtfs', 'etc/init.d/modem-boot-trigger',
        'etc/init.d/wayne-qmi-proxy', 'usr/libexec/qmi-proxy',
        'usr/lib/wayne/wayne-qmi-proxy-control',
        'root/screen.sh', 'etc/init.d/burnin-guard', 'etc/config/wayne-modem',
        'usr/sbin/iw', 'usr/bin/iwinfo', 'usr/sbin/wpad', 'etc/init.d/wpad',
        'sbin/wifi', 'lib/wifi/mac80211.uc', 'usr/share/hostap/wifi-detect.uc', 'etc/wayne-build.json',
        'etc/config/wireless', 'etc/uci-defaults/92-wifi-network',
        'etc/uci-defaults/93-wifi-guest',
        'lib/firmware/wlan/qca_cld/wlanmdsp.mbn',
        'lib/firmware/wlan/qca_cld/bdwlan30.bin',
        # Radio stack + WLAN loader: required for modem bring-up and to keep
        # the modem up without tripping the IPA QMI use-after-free.
        'usr/lib/wayne/radio/pd-mapper', 'usr/lib/wayne/radio/qrtr-ns',
        'usr/lib/wayne/radio/locator-query', 'usr/lib/wayne/radio/qrtr-lookup',
        'usr/bin/tqftpserv', 'usr/share/wayne/pd-maps/MODEMR.JSN',
        'usr/share/wayne/pd-maps/MODEMUW.JSN', 'lib/firmware/modem.mdt',
        'lib/firmware/mba.mbn', 'etc/init.d/pd-mapper', 'etc/init.d/tqftpserv',
        'etc/init.d/qrtr-ns', 'etc/init.d/wayne-wlan-fw', 'etc/init.d/wayne-wlan',
        'usr/lib/wayne/wlan-load.sh', 'root/wifi-diag.sh',
    ]
    # wifi-scripts uses a directory; gate it by a payload beneath it as well.
    for name in required:
        assert name in files, f'Missing {name}'
    # Fresh-flash router AP contract (supersedes the retired 2.4 GHz opt-in AP).
    # PHY inventory is still asserted, but ICNSS registers late so radio0 is
    # keyed by its platform path + band, not a phy name that does not exist yet.
    wrt = files['etc/config/wireless'][1]
    for token in (b"option path 'platform/soc/18800000.qcom,icnss'", b"option band '2g'",
                  b"option channel '1'", b"option htmode 'HT20'"):
        assert token in wrt, f'Wayne AP PHY inventory absent: {token!r}'
    # The AP must NOT ship open: psk2 + bound to the bridged lan as wlan0.
    assert b"option disabled '0'" in wrt, 'Router AP is disabled; fresh flash has no client internet'
    assert b"option encryption 'psk2'" in wrt, 'AP must be WPA2, never open'
    assert b"option key '" in wrt, 'AP has no WPA key'
    assert b"option ifname 'wlan0'" in wrt, 'AP is not the br-lan bridge port'
    assert b"option network 'lan'" in wrt, 'AP is not bound to the lan network'
    assert files['etc/uci-defaults/92-wifi-network'][0] & 0o111, 'AP network defaults not executable'
    repo = Path(__file__).resolve().parents[1]
    for path in ('etc/init.d/wpad', 'usr/lib/wayne/wlan-load.sh'):
        assert files[path][1] == (repo / 'overlay-openwrt' / path).read_bytes(), f'AP override not shipped: {path}'
    tab = files['etc/inittab'][1]
    assembly.validate_console(tab)
    assert files['usr/libexec/login.sh'][0] & 0o111, 'Login script is not executable'
    assert b'USE_PROCD=1' in files['etc/init.d/rmtfs'][1]
    assert b'start_service()' in files['etc/init.d/rmtfs'][1]
    assert b' -r -P ' in files['etc/init.d/rmtfs'][1], 'Read-only backing lost'
    assert b"option allow_boot '1'" in files['etc/config/wayne-modem'][1]
    assert 'etc/uci-defaults/11-anonmount' not in files, 'Internal RW automount default remains enabled'
    assert b"option anon_mount '0'" in files['etc/config/fstab'][1]
    for svc, number in [('rmtfs', 95), ('usb-gadget', 95), ('modem-boot-trigger', 97),
                        ('wayne-qmi-proxy', 97), ('burnin-guard', 99), ('wpad', 19), ('qrtr-ns', 11), ('wayne-wlan-fw', 95), ('pd-mapper', 96), ('tqftpserv', 96), ('wayne-wlan', 99)]:
        mode, target = files[f'etc/rc.d/S{number}{svc}']
        assert stat.S_ISLNK(mode) and target == ('../init.d/' + svc).encode(), f'Bad service link {svc}'
    provenance = json.loads(files['etc/wayne-build.json'][1])
    assert provenance['rootfs'] == '24.10.4'
    assert provenance['kernel_sha256'] == hashlib.sha256(kernel).hexdigest()
    if expected_ujail is not None:
        mode, binary = files['sbin/ujail']
        assert stat.S_ISREG(mode) and mode & 0o111, 'Packed ujail is not executable'
        assert provenance['ujail']['package_sha256'] == hashlib.sha256(expected_ujail.read_bytes()).hexdigest()
        assert provenance['ujail']['binary_sha256'] == hashlib.sha256(binary).hexdigest()
        assert b'kernel does not support capability %d; skipping' in binary, 'Patched ujail missing from image'
        required.append('sbin/ujail')
    kv = provenance['kernel_banner'].split()[2]
    mod = f'lib/modules/{kv}/kernel/drivers/soc/qcom/modem-boot.ko'
    assert mod in files, 'Matching modem module absent'
    assert b'vermagic=' + kv.encode() + b' ' in files[mod][1], 'Module/kernel version mismatch'
    assert provenance['modem_module_sha256'] == hashlib.sha256(files[mod][1]).hexdigest()
    assert stat.S_ISLNK(files[f'lib/modules/{kv}/modem-boot.ko'][0]), 'Flat loader alias missing'
    for name in ('backlight', 'qcom-spmi-wled'):
        assert f'lib/modules/{kv}/kernel/drivers/video/backlight/{name}.ko' in files, f'Missing {name} module'
    assert b'ensure_backlight' in files['root/screen.sh'][1]
    assert b'procd burnin-guard' in files['root/screen.sh'][1]
    foreign = [n for n in files if n.startswith('lib/modules/') and len(n.split('/')) > 2 and n.split('/')[2] != kv]
    assert not foreign, f'Foreign module trees: {foreign[:3]}'
    for name, (mode, data) in files.items():
        if name.endswith('wlan_mac.bin'):
            assert data, 'Empty placeholder WLAN MAC file shipped'
    print(json.dumps({'check': 'PASS', 'image': image_path.name, 'bytes': image_path.stat().st_size,
                      'kernel_unchanged': True, 'components': required,
                      'sha256': hashlib.sha256(image_path.read_bytes()).hexdigest()}, indent=2))
    return files


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('image', type=Path)
    parser.add_argument('kernel', type=Path)
    parser.add_argument('--expected-ujail', type=Path)
    parser.add_argument('--max-mib', type=int, default=32)
    args = parser.parse_args()
    check(args.image, args.kernel, args.expected_ujail, args.max_mib)
