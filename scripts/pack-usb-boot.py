#!/usr/bin/env python3
"""Pack the USB-only static bootstrap around a release's exact kernel/DTBs/header."""
import argparse
import gzip
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--mkboot', type=Path, required=True)
    p.add_argument('--source-boot', type=Path, required=True)
    p.add_argument('--busybox', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True)
    a = p.parse_args()
    a.mkboot = a.mkboot.resolve()
    a.source_boot = a.source_boot.resolve()
    a.busybox = a.busybox.resolve()
    a.out = a.out.resolve()
    a.out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='usb-bootstrap-') as tmp:
        tmp = Path(tmp)
        unpacked, bootstrap = tmp / 'unpacked', tmp / 'bootstrap'
        bootstrap.mkdir()
        subprocess.run([sys.executable, str(a.mkboot / 'unpack_bootimg.py'), '--boot_img', str(a.source_boot), '--out', str(unpacked)], check=True)
        subprocess.run([sys.executable, str(ROOT / 'scripts/check-usb-kernel.py'), str(unpacked / 'kernel'), str(a.out / 'usb-kernel.config')], check=True)
        for name in ('bin', 'dev', 'proc', 'sys', 'tmp', 'mnt'):
            (bootstrap / name).mkdir()
        shutil.copy2(a.busybox, bootstrap / 'bin/busybox-static')
        (bootstrap / 'bin/busybox-static').chmod(0o755)
        for name in ('init', 'usb-root.sh'):
            shutil.copy2(ROOT / 'usb-boot' / name, bootstrap / name)
            (bootstrap / name).chmod(0o755)
        paths = sorted(str(p.relative_to(bootstrap)) for p in bootstrap.rglob('*'))
        cpio = subprocess.run(['cpio', '--null', '-o', '--format=newc', '--owner=0:0', '--reproducible'],
                              cwd=bootstrap, input=('\0'.join(paths) + '\0').encode(), capture_output=True, check=True)
        ramdisk = a.out / 'usb-initramfs.cpio.gz'
        ramdisk.write_bytes(gzip.compress(cpio.stdout, mtime=0))
        packed = tmp / 'boot-usb.img'
        # The shared packer invokes unpack_bootimg without --out; confine its
        # default out/kernel and out/ramdisk to scratch, never our USB assets.
        subprocess.run([sys.executable, str(ROOT / 'scripts/pack-boot.py'), str(a.mkboot), str(a.source_boot),
                        str(unpacked / 'kernel'), str(ramdisk), str(packed)], cwd=tmp, check=True)
        shutil.copy2(packed, a.out / 'boot-usb.img')
        image = a.out / 'boot-usb.img'
        if image.stat().st_size >= 33554432 or image.read_bytes()[:8] != b'ANDROID!':
            raise ValueError('Android boot image header or size gate failed')
        print('PASS: boot-usb.img uses source kernel/DTBs/cmdline, USB-only initramfs')


if __name__ == '__main__':
    main()
