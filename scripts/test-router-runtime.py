#!/usr/bin/env python3
"""Filesystem-isolation regressions; actual aarch64 execution is a CI gate."""
import importlib.util
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

BASE = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('checker', BASE / 'scripts/check-router-rootfs.py')
assert spec is not None and spec.loader is not None
checker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(checker)


class DefaultsRuntimeTests(unittest.TestCase):
    def setUp(self):
        if not shutil.which('proot'):
            self.skipTest('proot is required (installed by ROM CI)')
        self.temp = tempfile.TemporaryDirectory(prefix='wayne-runtime-')
        self.addCleanup(self.temp.cleanup)
        self.tempdir = Path(self.temp.name)
        self.root = self.tempdir / 'root'
        self.configs = self.tempdir / 'config'
        self.state = self.tempdir / 'state'
        for path in ('bin', 'etc/config', 'etc/uci-defaults', 'usr/share/libubox', 'tmp', 'dev'):
            (self.root / path).mkdir(parents=True, exist_ok=True)
        self.configs.mkdir()
        self.state.mkdir()
        # Use the host architecture only for this filesystem test. CI separately
        # runs native_check with qemu, the real APK image and its BusyBox shell.
        shell = Path('/bin/sh').resolve()
        shutil.copy2(shell, self.root / 'bin/sh')
        libraries = subprocess.check_output(['ldd', str(shell)], text=True)
        for library in re.findall(r'(/[^\s()]+)', libraries):
            destination = self.root / library.lstrip('/')
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(library, destination)
        (self.root / 'etc/config/dhcp').write_text('shipped config\n')
        (self.configs / 'dhcp').write_text('fixture config\n')
        (self.root / 'usr/share/libubox/jshn.sh').write_text(
            'json_fixture() { printf "target library\\n"; }\n')
        (self.root / 'etc/uci-defaults/15_odhcpd').write_text(
            '. /usr/share/libubox/jshn.sh\n'
            'json_fixture > /tmp/loaded\n'
            'printf "changed fixture\\n" > /etc/config/dhcp\n')
        for name in ('90-usb0-lan', '92-wifi-network'):
            (self.root / 'etc/uci-defaults' / name).write_text('exit 0\n')

    def test_absolute_library_config_and_tmp_paths_use_fixture_root(self):
        checker.run_first_boot_defaults(self.root, None, self.configs, self.state)
        self.assertEqual((self.state / 'loaded').read_text(), 'target library\n')
        self.assertEqual((self.configs / 'dhcp').read_text(), 'changed fixture\n')
        self.assertEqual((self.root / 'etc/config/dhcp').read_text(), 'shipped config\n')
        self.assertFalse((self.root / 'tmp/loaded').exists())

    def test_missing_target_library_fails_closed(self):
        (self.root / 'usr/share/libubox/jshn.sh').unlink()
        with self.assertRaises(subprocess.CalledProcessError):
            checker.run_first_boot_defaults(self.root, None, self.configs, self.state)


if __name__ == '__main__':
    unittest.main()
