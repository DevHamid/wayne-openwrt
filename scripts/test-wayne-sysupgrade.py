#!/usr/bin/env python3
"""Test installed CLI flow without procd or device writes; supply distro script."""
import importlib.util
import os
from pathlib import Path
import subprocess
import tarfile
import tempfile
import unittest

BASE = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('upgrade', BASE / 'scripts/wayne-upgrade.py')
assert spec and spec.loader
upgrade = importlib.util.module_from_spec(spec)
spec.loader.exec_module(upgrade)


class UpgradeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.cli = self.root / 'sbin/sysupgrade'
        self.cli.parent.mkdir()
        source = os.environ.get('WAYNE_SYSUPGRADE_SOURCE')
        self.cli.write_text(Path(source).read_text() if source else '''#!/bin/sh
if [ $SAVE_OVERLAY = 1 ]; then
    echo "Cannot find '/overlay/upper/etc'"
fi
install_bin /sbin/upgraded
''')

    def test_installed_gate_rejects_stale_platform_and_cli(self):
        upgrade.install(BASE, self.root)
        # The minimal source fixture has no --test; exact distro CI does.
        if os.environ.get('WAYNE_SYSUPGRADE_SOURCE'):
            upgrade.check(self.root)
            data = self.cli.read_text()
            self.cli.write_text(data.replace(upgrade.HANDOFF, ''))
            with self.assertRaisesRegex(AssertionError, 'CLI'):
                upgrade.check(self.root)
            self.cli.write_text(data)
        hooks = self.root / 'lib/upgrade/platform.sh'
        hooks.write_text('# old od-only file\n')
        with self.assertRaisesRegex(AssertionError, 'platform.sh'):
            upgrade.check(self.root)
        upgrade.install(BASE, self.root)
        before = self.cli.read_bytes()
        upgrade.install(BASE, self.root)
        self.assertEqual(before, self.cli.read_bytes())

    def test_unknown_distro_layout_fails_closed(self):
        self.cli.write_text('#!/bin/sh\nunknown\n')
        with self.assertRaisesRegex(ValueError, 'sysupgrade layout'):
            upgrade.install(BASE, self.root)

    @unittest.skipUnless(os.environ.get('WAYNE_SYSUPGRADE_SOURCE'), 'supply distro sysupgrade')
    def test_real_cli_test_backup_and_preserving_handoff_without_overlay(self):
        upgrade.install(BASE, self.root)
        etc = self.root / 'etc'
        (etc / 'config').mkdir(parents=True)
        (etc / 'dropbear').mkdir()
        (etc / 'config/wireless').write_text('user-wifi-key')
        (etc / 'dropbear/host-key').write_text('host-key')
        (etc / 'custom').write_text('custom-value')
        (etc / 'custom').chmod(0o600)
        (etc / 'link').symlink_to('custom')
        image = self.root / 'image'
        image.touch()
        text = '\n'.join(line for line in self.cli.read_text().splitlines()
                         if not line.startswith('. /') and line != 'include /lib/upgrade')
        text = text.replace('$(/usr/libexec/validate_firmware_image "$IMAGE")', 'fixture-valid')
        text = text.replace('exec /usr/lib/wayne/wayne-sysupgrade "$IMAGE"', 'handoff "$IMAGE"; exit $?')
        text = text.replace('/tmp/', str(self.root) + '/').replace('/etc', str(etc))
        support = '''
platform_check_image() { :; }
json_load() { :; }
json_get_var() { eval "$1=1"; }
ask_bool() { [ "$1" = 1 ]; }
v() { :; }
rootfs_type() { echo ext4; }
list_static_conffiles() { :; }
list_changed_conffiles() { :; }
run_hooks() { f="$1"; shift; for hook in "$@"; do "$hook" "$f"; done; }
tar_print_member() { :; }
handoff() { printf '%s\\n%s\\n%s\\n' "$1" "$WAYNE_SAVE_CONFIG" "$WAYNE_CONFIG_ARCHIVE" > "$CAPTURE"; }
'''
        text = text.replace('# Wayne SYSTEM-root config selection', support + '\n# Wayne SYSTEM-root config selection')
        self.cli.write_text(text)
        calls = self.root / 'calls'
        def run(*args):
            return subprocess.run(['bash', str(self.cli), *args, str(image)],
                                  env=dict(os.environ, CAPTURE=str(calls)),
                                  capture_output=True, text=True, timeout=15)
        for args in (('--test',), ('-c', '--test')):
            r = run(*args)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertFalse(calls.exists())
            self.assertFalse((self.root / 'sysupgrade.tgz').exists())
        r = run('-c')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(calls.read_text().splitlines(), [str(image), '1', str(self.root / 'sysupgrade.tgz')])
        with tarfile.open(self.root / 'sysupgrade.tgz') as tf:
            for name, expected in (('custom', b'custom-value'), ('dropbear/host-key', b'host-key')):
                member = tf.extractfile(str(etc / name).lstrip('/'))
                assert member
                self.assertEqual(member.read(), expected)
            self.assertEqual(tf.getmember(str(etc / 'custom').lstrip('/')).mode, 0o600)
            self.assertTrue(tf.getmember(str(etc / 'link').lstrip('/')).issym())
        r = run('-n')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(calls.read_text().splitlines()[1], '0')
        calls.unlink()
        r = run('-o')
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('use -c', r.stderr)
        self.assertFalse(calls.exists())


if __name__ == '__main__':
    unittest.main()
