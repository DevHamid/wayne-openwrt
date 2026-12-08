#!/usr/bin/env python3
"""Offline failure injection; never mount, flash, or execute switch_root."""
import os
from pathlib import Path
import re
import shlex
import subprocess
import tempfile
import unittest

BASE = Path(__file__).resolve().parents[1]
INIT = (BASE / 'overlay-system/init').read_text()


def helpers():
    match = re.search(r'^bootstrap_\w+\(\) \{', INIT, re.M)
    assert match is not None
    start = match.start()
    return INIT[start:INIT.index('echo "bootstrap: M9')]


class DiagnosticsTests(unittest.TestCase):
    def test_fatal_after_dev_move_keeps_console_and_serial_rescue(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            dev = root / 'system/dev'
            dev.mkdir(parents=True)
            (dev / 'ttyGS0').touch()
            console = root / 'console'
            shell = root / 'rescue-shell'
            shell.write_text('#!/bin/sh\necho rescue-reached\n')
            shell.chmod(0o755)
            source = helpers().replace('/bin/busybox-static sh', shlex.quote(str(shell)))
            source = source.replace('/bin/busybox-static sync', 'true')
            source = source.replace('/bin/sh', shlex.quote(str(shell)))
            source = source.replace('/dev/console', str(root / 'gone/dev/console'))
            script = (
                'exec 3<>' + shlex.quote(str(console)) + '\n'
                'MNT=' + shlex.quote(str(root / 'system')) + '\n'
                'RESCUE_DEV="$MNT/dev"\n'
                'BOOT_LOG=' + shlex.quote(str(root / 'ram.log')) + '\n'
                'sleep() { exit 99; }\n' + source + '\n'
                'bootstrap_fatal "move /proc failed"\n'
            )
            result = subprocess.run(['sh', '-c', script], stdin=subprocess.DEVNULL,
                                    capture_output=True, text=True, timeout=5)
            self.assertEqual(result.returncode, 99, result.stderr)
            self.assertIn('FATAL -- move /proc failed', console.read_text())
            self.assertIn('rescue-reached', (dev / 'ttyGS0').read_text())
            self.assertIn('move /proc failed', (root / 'system/wayne-bootstrap.log').read_text())

    def test_log_survives_replacement_of_system_tree(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            system = root / 'system'
            system.mkdir()
            source = helpers().replace('/bin/busybox-static sync', 'true')
            script = (
                'exec 3>/dev/null\nMNT=' + shlex.quote(str(system)) + '\n'
                'BOOT_LOG=' + shlex.quote(str(root / 'ram.log')) + '\n' + source + '\n'
                'bootstrap_log "before deletion"\n'
                'rm -f "$MNT/wayne-bootstrap.log"\n'
                'bootstrap_log "after extraction"\n'
            )
            result = subprocess.run(['sh', '-c', script], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual((system / 'wayne-bootstrap.log').read_text(),
                             'bootstrap: before deletion\nbootstrap: after extraction\n')


if __name__ == '__main__':
    unittest.main()
