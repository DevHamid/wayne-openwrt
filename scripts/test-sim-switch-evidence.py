#!/usr/bin/env python3
"""Exercise the collector against command stubs; never contact a real modem."""
from pathlib import Path
import os
import shlex
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'scripts/collect-sim-switch-evidence.sh'


class SimEvidenceCollector(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.bin = self.root / 'bin'
        self.bin.mkdir()
        self.calls = self.root / 'calls'
        self.env = dict(os.environ, PATH=f'{self.bin}:{os.environ["PATH"]}', CALLS=str(self.calls))
        for name in ('mmcli', 'qmicli', 'opkg'):
            stub = self.bin / name
            stub.write_text('''#!/bin/sh
printf '%s' "${0##*/}" >> "$CALLS"
for arg in "$@"; do printf ' %s' "$arg" >> "$CALLS"; done
printf '\\n' >> "$CALLS"
printf '%s\\n' 'TEST STUB: not on-device evidence'
case "$*" in *--uim-get-slot-status*) printf '%s\\n' 'TEST error: NotSupported' >&2; exit 1;; esac
''')
            stub.chmod(0o700)
        # Redirect only local read paths in a copy, never the production script.
        release = self.root / 'openwrt_release'
        release.write_text("DISTRIB_ID='TEST ONLY'\n")
        boot = self.root / 'boot_id'
        boot.write_text('test-boot\n')
        net = self.root / 'net'
        net.mkdir()
        source = SOURCE.read_text().replace('/etc/openwrt_release', str(release))
        source = source.replace('/sys/class/net', str(net))
        source = source.replace('/proc/sys/kernel/random/boot_id', str(boot))
        self.script = self.root / 'collector.sh'
        self.script.write_text(source)

    def run_script(self, *args):
        return subprocess.run(['sh', str(self.script), *args], env=self.env,
                              capture_output=True, text=True, timeout=30)

    def test_confirmation_required_without_any_modem_command(self):
        result = self.run_script()
        self.assertEqual(result.returncode, 2)
        self.assertIn('AFTER', result.stderr)
        self.assertFalse(self.calls.exists())

    def test_relative_and_existing_destinations_refused(self):
        for destination in ('relative', str(self.root)):
            result = self.run_script('--confirmed-running-openwrt', destination)
            self.assertEqual(result.returncode, 2)
        self.assertFalse(self.calls.exists())

    def test_read_queries_only_failures_retained_and_private(self):
        out = self.root / 'evidence'
        result = self.run_script('--confirmed-running-openwrt', str(out))
        self.assertEqual(result.returncode, 0, result.stderr)
        actual = [shlex.split(line) for line in self.calls.read_text().splitlines()]
        expected = [
            ['opkg', 'status', 'modemmanager', 'libqmi', 'qmi-utils'],
            ['mmcli', '--version'], ['qmicli', '--version'],
            ['mmcli', '-m', 'any', '-K'], ['qmicli', '--help-all'],
        ] + [['qmicli', '-p', '-d', 'qrtr://0', option] for option in (
            '--uim-get-supported-messages', '--uim-get-card-status',
            '--uim-get-slot-status', '--dms-get-capabilities',
            '--nas-get-system-selection-preference',
        )] + [['mmcli', '-m', 'any', '-K']]
        self.assertEqual(actual, expected)
        report = (out / 'transcript.txt').read_text()
        self.assertIn('TEST error: NotSupported\n\nEXIT: 1', report)
        self.assertIn('BOOT_BEFORE: test-boot', report)
        self.assertIn('BOOT_AFTER: test-boot', report)
        self.assertIn('NOT proof', report)
        self.assertEqual(out.stat().st_mode & 0o777, 0o700)
        self.assertEqual((out / 'transcript.txt').stat().st_mode & 0o777, 0o600)

    def test_source_shell_syntax(self):
        subprocess.run(['sh', '-n', str(SOURCE)], check=True)


if __name__ == '__main__':
    unittest.main()
