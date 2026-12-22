#!/usr/bin/env python3
"""USB track tests. Image execution/integration runs only in GitHub CI."""
import gzip
import importlib.util
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


def module(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / 'scripts' / (name + '.py'))
    assert spec is not None and spec.loader is not None
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


class USBTests(unittest.TestCase):
    def test_packer_exists(self):
        self.assertTrue((ROOT / 'scripts/pack-usb-rootfs.py').is_file(), 'raw image packer missing')

    def test_cmdline_refuses_bad_values(self):
        for value in ('usbroot.timeout=0', 'usbroot.delay=121', 'usbroot.label=../../mmc', 'usbroot.mode=format', 'usbroot.timeout=hello'):
            run = subprocess.run(['sh', '-c', '. "$1"; usbroot_defaults; usbroot_parse "$2"', 'fixture', str(ROOT / 'usb-boot/usb-root.sh'), value])
            self.assertNotEqual(run.returncode, 0, value)

    def test_cmdline_valid(self):
        run = subprocess.run(['sh', '-c', '. "$1"; usbroot_defaults; usbroot_parse "$2" && printf "%s:%s:%s:%s" "$USBROOT_LABEL" "$USBROOT_DELAY" "$USBROOT_TIMEOUT" "$USBROOT_MODE"', 'fixture', str(ROOT / 'usb-boot/usb-root.sh'), 'root=/dev/mmcblk0p1 usbroot.label=MYROOT usbroot.delay=20 usbroot.timeout=60 usbroot.mode=rw'], capture_output=True, text=True, check=True)
        self.assertEqual(run.stdout, 'MYROOT:20:60:rw')

    def test_effective_kernel_not_requested_fragment(self):
        gate = module('check-usb-kernel')
        config = (ROOT / 'usb-boot/kernel.config').read_text()
        kernel = gzip.compress(b'prefixIKCFG_ST' + gzip.compress(config.encode()) + b'IKCFG_EDsuffix') + b'DTB'
        self.assertEqual(gate.extract_config(kernel), config)
        gate.gate(config, config)
        with self.assertRaises(ValueError):
            gate.gate(config.replace('CONFIG_USB_STORAGE=y', 'CONFIG_USB_STORAGE=m'), config)
        with self.assertRaises(ValueError):
            gate.extract_config(b'no config')

    def test_usb_selection_uses_busybox_blkid_and_rejects_duplicates(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            blocks = tmp / 'sys/class/block'
            blocks.mkdir(parents=True)
            devs = tmp / 'dev'
            devs.mkdir()
            tools = tmp / 'bin'
            tools.mkdir()
            blkid = tools / 'blkid'
            # BusyBox blkid accepts device arguments only, not util-linux -s/-o.
            blkid.write_text('#!/bin/sh\n[ "$#" = 1 ] || exit 9\necho "$1: LABEL=\\"WAYNE_ROOT\\" UUID=\\"test\\" TYPE=\\"ext4\\""\n')
            blkid.chmod(0o755)
            source = (ROOT / 'usb-boot/usb-root.sh').read_text()
            source = source.replace('/sys/class/block', str(blocks)).replace('/dev/${node##*/}', str(devs) + '/${node##*/}')
            source = source.replace('[ -b "$dev" ]', '[ -f "$dev" ]')
            script = tmp / 'library.sh'
            script.write_text(source)
            for name, usb in (('sda1', True), ('sdc1', False)):
                target = tmp / ('devices/usb1/1-1' if usb else 'devices/internal-scsi') / name
                target.mkdir(parents=True)
                (target / 'partition').write_text('1')
                (blocks / name).symlink_to(target)
                (devs / name).touch()
            command = '. "$1"; usbroot_defaults; usbroot_find; rc=$?; echo "$TARGET"; exit "$rc"'
            env = dict(os.environ, PATH=str(tools) + ':' + os.environ['PATH'])
            run = subprocess.run(['sh', '-c', command, 'fixture', str(script)], env=env, capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual(run.stdout.strip(), str(devs / 'sda1'))
            (blocks / 'sdb1').symlink_to((blocks / 'sda1').resolve())
            (devs / 'sdb1').touch()
            run = subprocess.run(['sh', '-c', command, 'fixture', str(script)], env=env, capture_output=True, text=True)
            self.assertEqual(run.returncode, 2)
            self.assertEqual(run.stdout.strip(), '')

    def test_devfs_falls_back_to_tmpfs(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            mount = tmp / 'mount'
            log = tmp / 'calls'
            mount.write_text('#!/bin/sh\necho "$*" >> "$LOG"\n[ "$2" = tmpfs ]\n')
            mount.chmod(0o755)
            run = subprocess.run(['sh', '-c', '. "$1"; usbroot_devfs', 'fixture', str(ROOT / 'usb-boot/usb-root.sh')],
                                 env=dict(os.environ, PATH=str(tmp) + ':' + os.environ['PATH'], LOG=str(log)), capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual(log.read_text().splitlines(), ['-t devtmpfs devtmpfs /dev', '-t tmpfs -o mode=0755 tmpfs /dev'])

    def test_sanitization_isolated_from_normal_source(self):
        packer = module('pack-usb-rootfs')
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'sbin').mkdir()
            (root / 'sbin/init').touch()
            (root / 'etc/rc.d').mkdir(parents=True)
            (root / 'etc/rc.d/S12wayne-sdcard').symlink_to('../init.d/wayne-sdcard')
            (root / 'etc/rc.d/S50network').symlink_to('../init.d/network')
            packer.sanitize(root)
            self.assertFalse((root / 'etc/rc.d/S12wayne-sdcard').is_symlink())
            self.assertTrue((root / 'etc/rc.d/S50network').is_symlink())
            self.assertIn('disabled', (root / 'sbin/sysupgrade').read_text())
            self.assertNotIn('mmc', (root / 'etc/config/fstab').read_text())
            self.assertNotIn('mount_root start', (root / 'lib/preinit/80_mount_root').read_text())

    def test_no_normal_files_changed(self):
        changed = subprocess.check_output(['git', 'diff', '--name-only', 'origin/main...HEAD'], cwd=ROOT, text=True).splitlines()
        allowed = ('.github/workflows/build-usb.yml', 'usb-boot/', 'scripts/pack-usb-', 'scripts/check-usb-', 'scripts/test-usb-boot.py', 'docs/wayne-usb-boot')
        self.assertFalse([p for p in changed if not p.startswith(allowed)])

    @unittest.skipUnless(os.environ.get('USB_IMAGE_TEST') == '1', 'real compressed-image creation is CI-only by user request')
    def test_compressed_image_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            root = tmp / 'root'
            (root / 'sbin').mkdir(parents=True)
            (root / 'etc/config').mkdir(parents=True)
            (root / 'etc/rc.d').mkdir()
            (root / 'sbin/init').write_text('#!/bin/sh\nexit 0\n')
            (root / 'sbin/init').chmod(0o755)
            (root / 'etc/config/fstab').write_text('DANGEROUS_INTERNAL_MOUNT')
            (root / 'etc/rc.d/S12wayne-sdcard').symlink_to('../init.d/wayne-sdcard')
            (root / 'etc/rc.d/S50network').symlink_to('../init.d/network')
            out = tmp / 'rootfs-usb.img.xz'
            subprocess.run(['python3', str(ROOT / 'scripts/pack-usb-rootfs.py'), str(root), str(out), '--size-mib', '64'], check=True)
            self.assertEqual(out.read_bytes()[:6], b'\xfd7zXZ\x00')
            raw = tmp / 'rootfs-usb.img'
            with raw.open('wb') as disk:
                subprocess.run(['xz', '-dc', str(out)], stdout=disk, check=True)
            self.assertEqual(raw.stat().st_size, 64 * 1024 * 1024)
            sector = raw.read_bytes()[:512]
            self.assertEqual(sector[510:], b'\x55\xaa')
            part = struct.unpack('<B3sB3sII', sector[446:462])
            self.assertEqual((part[2], part[4], part[5]), (0x83, 2048, 63 * 2048))
            partition = tmp / 'partition.img'
            with raw.open('rb') as disk, partition.open('wb') as fs:
                disk.seek(1048576)
                import shutil
                shutil.copyfileobj(disk, fs)
            subprocess.run(['e2fsck', '-fn', str(partition)], check=True)
            text = subprocess.check_output(['debugfs', '-R', 'cat /etc/wayne-usb-root', str(partition)], text=True)
            self.assertIn('WAYNE_ROOT', text)
            check = subprocess.check_output(['debugfs', '-R', 'cat /sbin/sysupgrade', str(partition)], text=True)
            self.assertIn('disabled', check)
            self.assertEqual((root / 'etc/config/fstab').read_text(), 'DANGEROUS_INTERNAL_MOUNT')


if __name__ == '__main__':
    unittest.main()
