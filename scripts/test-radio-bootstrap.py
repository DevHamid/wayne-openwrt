#!/usr/bin/env python3
"""Boot-link regression: rc.common requires STOP links as well as START links."""
import importlib.util
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

BASE = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('assembly', BASE / 'scripts/assemble-2410.py')
assert spec is not None and spec.loader is not None
assembly = importlib.util.module_from_spec(spec)
spec.loader.exec_module(assembly)
MIGRATION = BASE / 'overlay-openwrt/etc/uci-defaults/11-wayne-radio-bootstrap'


class BootLinksTests(unittest.TestCase):
    def test_complete_links_preserves_shutdown_order_and_disabled_services(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / 'etc/init.d').mkdir(parents=True)
            (root / 'etc/rc.d').mkdir()
            for name, start, stop in [('trigger', '97', '03'), ('wlan', '99', '05'),
                                      ('qrtr', '11', '90'), ('no-stop', '60', None),
                                      ('disabled', '99', '10')]:
                (root / 'etc/init.d' / name).write_text(
                    'START=' + start + '\n' + ('STOP=' + stop + '\n' if stop else ''))
                if name != 'disabled':
                    (root / f'etc/rc.d/S{start}{name}').symlink_to('../init.d/' + name)
            with self.assertRaisesRegex(AssertionError, 'Incomplete rc.common enablement'):
                assembly.complete_enabled_service_links(root, check=True)
            assembly.complete_enabled_service_links(root)
            before = sorted((p.name, str(p.readlink())) for p in (root / 'etc/rc.d').iterdir())
            assembly.complete_enabled_service_links(root)
            assembly.complete_enabled_service_links(root, check=True)
            self.assertEqual(before, sorted((p.name, str(p.readlink())) for p in (root / 'etc/rc.d').iterdir()))
            for name in ('K03trigger', 'K05wlan', 'K90qrtr'):
                self.assertTrue((root / 'etc/rc.d' / name).is_symlink())
            self.assertFalse(any('disabled' in name or 'modemmanager' in name for name, _ in before))

    def test_legacy_migration_reenables_without_starting_or_changing_uci(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            init = root / 'etc/init.d'
            init.mkdir(parents=True)
            trace = root / 'trace'
            text = MIGRATION.read_text()
            match = re.search(r'for service in (.*?); do', text, re.S)
            assert match is not None
            services = match[1].replace('\\\n', '').split()
            self.assertIn('diag-reader', services)
            self.assertIn('wayne-dpm-open', services)
            self.assertNotIn('modemmanager', services)
            for name in services:
                service = init / name
                service.write_text('#!/bin/sh\n[ "$1" = enable ] || exit 90\nprintf "%s\\n" "$0 $1" >> "' + str(trace) + '"\n')
                service.chmod(0o755)
            script = text.replace('/etc/init.d/', str(init) + '/').replace('/etc/wayne-usb-root', str(root / 'rescue'))
            subprocess.run(['sh', '-c', script], check=True)
            self.assertEqual(len(trace.read_text().splitlines()), len(services))
            trace.unlink()
            (root / 'rescue').touch()
            subprocess.run(['sh', '-c', script], check=True)
            self.assertFalse(trace.exists(), 'USB rescue must not enable radio services')
            self.assertNotIn('uci set', text)

    def test_migration_runs_after_restored_disable_services(self):
        self.assertGreater(MIGRATION.name, '10_disable_services')
        source = (BASE / 'scripts/assemble-2410.py').read_text()
        self.assertLess(source.index('complete_enabled_service_links(root)\n    copy'),
                        source.index("str(repo / 'scripts/check-router-rootfs.py')", source.index('def main():')))
        self.assertIn('a.main()', (BASE / 'scripts/assemble-2512.py').read_text())


if __name__ == '__main__':
    unittest.main()
