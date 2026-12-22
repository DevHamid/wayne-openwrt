#!/usr/bin/env python3
"""Charge/storage packaging and isolated native-ucode charge regressions."""
import importlib.util
import json
import os
import shlex
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
OVERLAY = ROOT / 'overlay-openwrt'
CHARGE = OVERLAY / 'usr/lib/wayne/charge.uc'


def charge_defaults():
    options = {}
    for line in (OVERLAY / 'etc/config/wayne-charge').read_text().splitlines():
        fields = shlex.split(line)
        if fields and fields[0] == 'option':
            options[fields[1]] = fields[2]
    return options


def fixture():
    source = CHARGE.read_text().split('let output;')[0]
    source = '\n'.join(x for x in source.splitlines() if not x.startswith(('import ', '#!')))
    prelude = (ROOT / 'scripts/fixtures/charge-prelude.uc').read_text()
    prelude = prelude.replace('__CHARGE_DEFAULTS__', json.dumps(charge_defaults()))
    assertions = (ROOT / 'scripts/fixtures/charge-assertions.uc').read_text()
    shutdown_assertions = (ROOT / 'scripts/fixtures/charge-shutdown-assertions.uc').read_text()
    return prelude + '\n' + source + '\n' + assertions + '\n' + shutdown_assertions


class PowerStorage(unittest.TestCase):
    def test_shipped_charge_defaults(self):
        self.assertEqual(charge_defaults(), {'enabled': '1', 'limit': '90', 'hysteresis': '5',
                                             'shutdown_enabled': '1', 'shutdown_percent': '3'})

    def test_native_charge_fixture(self):
        self.assertTrue(CHARGE.is_file(), 'charge controller missing')
        if not os.environ.get('UCODE'):
            self.skipTest('run emitted fixture with device ucode')
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp) / 'test.uc'
            script.write_text(fixture())
            subprocess.run([os.environ['UCODE'], str(script)], check=True)

    def test_storage_refuses_an_existing_userdata_mount_alias(self):
        # Path-rewrite only read paths and stub commands in an isolated tree.
        # The real mount guard must refuse by major:minor, not a /dev alias.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sys = root / 'sys/class/block/mmcblk0p64'
            sys.mkdir(parents=True)
            (sys / 'uevent').write_text('PARTNAME=userdata\n')
            (sys / 'dev').write_text('259:32\n')
            (root / 'proc/self').mkdir(parents=True)
            (root / 'proc/mounts').write_text('/dev/alias /overlay ext4 rw 0 0\n')
            (root / 'proc/self/mountinfo').write_text('1 0 259:32 / /overlay rw - ext4 /dev/alias rw\n')
            tools = root / 'bin'
            tools.mkdir()
            for cmd in ('logger', 'mount', 'umount', 'blkid'):
                path = tools / cmd
                path.write_text('#!/bin/sh\n' + ('exit 0\n' if cmd == 'logger' else 'exit 99\n'))
                path.chmod(0o755)
            source = (OVERLAY / 'usr/lib/wayne/sdcard-mount').read_text()
            source = source.replace('/sys/', str(root / 'sys') + '/').replace('/proc/', str(root / 'proc') + '/')
            source = source.replace('/mnt/', str(root / 'mnt') + '/').replace('/var/run/', str(root) + '/')
            source = source.replace('[ -b "$DEV" ]', '[ "$DEV" = /dev/mmcblk0p64 ]')
            script = root / 'mount-test'
            script.write_text(source)
            result = subprocess.run(['sh', str(script)], capture_output=True, text=True,
                                    env=dict(os.environ, PATH=f'{tools}:' + os.environ['PATH']))
            self.assertEqual(result.returncode, 1)
            self.assertIn('userdata already mounted; no changes made', result.stderr)

    def test_installation_and_scoped_rpc(self):
        spec = importlib.util.spec_from_file_location('assembly', ROOT / 'scripts/assemble-2410.py')
        assert spec is not None and spec.loader is not None
        assembly = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(assembly)
        self.assertTrue(hasattr(assembly, 'install_wayne_power_storage'), 'ROM installation missing')
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            assembly.install_wayne_power_storage(ROOT, root)
            checker_spec = importlib.util.spec_from_file_location('router_check', ROOT / 'scripts/check-router-rootfs.py')
            assert checker_spec is not None and checker_spec.loader is not None
            checker = importlib.util.module_from_spec(checker_spec)
            checker_spec.loader.exec_module(checker)
            checker.check_power_storage(root)
            for path in ('usr/lib/wayne/charge.uc', 'usr/lib/wayne/charge-loop', 'usr/lib/wayne/sdcard-mount',
                         'usr/libexec/rpcd/wayne.charge', 'etc/init.d/wayne-charge', 'etc/init.d/wayne-sdcard',
                         'etc/config/wayne-charge', 'usr/share/rpcd/acl.d/luci-app-wayne-charge.json'):
                self.assertEqual((root / path).read_bytes(), (OVERLAY / path).read_bytes())
            for link in ('S90wayne-charge', 'S12wayne-sdcard'):
                self.assertTrue((root / 'etc/rc.d' / link).is_symlink())
            subprocess.run(['sh', '-n', str(root / 'usr/lib/wayne/sdcard-mount')], check=True)
            subprocess.run(['sh', '-n', str(root / 'usr/lib/wayne/charge-loop')], check=True)


if __name__ == '__main__':
    import sys
    if sys.argv[1:] == ['--emit-ucode']:
        print(fixture())
    else:
        unittest.main()
