#!/usr/bin/env python3
"""Exercise the actual storage shell policy with isolated mount command stubs."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'overlay-openwrt/usr/lib/wayne/sdcard-mount'


class StorageRW(unittest.TestCase):
    def run_storage(self, mode='start', readonly=False, reject_rw=False):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for name in ('sys/class/block/mmcblk0p64', 'proc/self', 'mnt/wayne-userdata/media/0',
                         'mnt/sdcard', 'bin', 'var/run'):
                (root / name).mkdir(parents=True)
            (root / 'sys/class/block/mmcblk0p64/uevent').write_text('PARTNAME=userdata\n')
            (root / 'sys/class/block/mmcblk0p64/dev').write_text('259:32\n')
            mounts = root / 'proc/mounts'
            mounts.write_text('')
            (root / 'proc/self/mountinfo').write_text('')
            if readonly:
                mounts.write_text(f'/dev/mmcblk0p64 {root}/mnt/wayne-userdata ext4 ro,norecovery 0 0\n'
                                  f'/dev/mmcblk0p64 {root}/mnt/sdcard ext4 ro,norecovery 0 0\n')
                (root / 'var/run/wayne-sdcard-owned').write_text('/dev/mmcblk0p64\n')
            tools = {
                'logger': '#!/bin/sh\nexit 0\n',
                'blkid': '#!/bin/sh\necho ext4\n',
                'mount': '''#!/usr/bin/env python3
import os, sys
from pathlib import Path
p = Path(os.environ['FIXTURE']) / 'proc/mounts'
args = sys.argv[1:]
if os.environ.get('REJECT_RW') == '1' and 'rw' in args[args.index('-o') + 1].split(','):
    sys.exit(1)
rows = [line.split() for line in p.read_text().splitlines()]
target = args[-1]
opts = args[args.index('-o') + 1]
if 'remount' in opts:
    rows = [row[:3] + [opts] + row[4:] if row[1] == target else row for row in rows]
else:
    rows.append(['/dev/mmcblk0p64', target, 'ext4', opts, '0', '0'])
p.write_text(''.join(' '.join(row) + '\\n' for row in rows))
''',
                'umount': '''#!/usr/bin/env python3
import os, sys
from pathlib import Path
p = Path(os.environ['FIXTURE']) / 'proc/mounts'
p.write_text(''.join(line + '\\n' for line in p.read_text().splitlines() if line.split()[1] != sys.argv[-1]))
'''
            }
            for name, text in tools.items():
                tool = root / 'bin' / name
                tool.write_text(text)
                tool.chmod(0o755)
            source = SOURCE.read_text()
            for prefix in ('/sys/', '/proc/', '/mnt/', '/var/run/'):
                source = source.replace(prefix, str(root) + prefix)
            # Alias literals, not the /mnt/sdcard suffix already rewritten above.
            source = source.replace('SDCARD=/sdcard', f'SDCARD={root}/sdcard')
            source = source.replace('EMULATED=/emulated', f'EMULATED={root}/emulated')
            source = source.replace('[ -b "$DEV" ]', '[ "$DEV" = /dev/mmcblk0p64 ]')
            source = source.replace('[ -z "$(ls -A "$BASE")" ] && ', '')
            script = root / 'storage'
            script.write_text(source)
            result = subprocess.run(['sh', str(script), mode], text=True, capture_output=True,
                                    env=dict(os.environ, FIXTURE=str(root), REJECT_RW=str(int(reject_rw)),
                                             PATH=str(root / 'bin') + ':' + os.environ['PATH']))
            if result.returncode == 0 and mode == 'start':
                before = mounts.read_text()
                for action in ('start', 'check'):
                    repeated = subprocess.run(['sh', str(script), action], text=True, capture_output=True,
                                              env=dict(os.environ, FIXTURE=str(root), REJECT_RW='0',
                                                       PATH=str(root / 'bin') + ':' + os.environ['PATH']))
                    self.assertEqual(repeated.returncode, 0, repeated.stderr)
                    self.assertEqual(mounts.read_text(), before, 'idempotent start changed mounts')
            return result, mounts.read_text(), (root / 'sdcard').is_symlink(), (root / 'emulated/0').is_symlink()

    def test_fresh_start_mounts_userdata_and_media_rw_with_android_aliases(self):
        result, mounts, sdcard, emulated = self.run_storage()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(sdcard and emulated, 'Android emulated-storage aliases missing')
        rows = [line.split() for line in mounts.splitlines()]
        self.assertEqual(len(rows), 2)
        for row in rows:
            self.assertIn('rw', row[3].split(','))
            self.assertNotIn('ro', row[3].split(','))
            self.assertNotIn('noload', row[3].split(','))

    def test_owned_readonly_mount_migrates_to_rw(self):
        result, mounts, sdcard, emulated = self.run_storage(readonly=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(sdcard and emulated)
        self.assertNotIn(' ro,', mounts)
        self.assertNotIn('norecovery', mounts)

    def test_check_rejects_a_readonly_mount(self):
        result, _, _, _ = self.run_storage(mode='check', readonly=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('not rw', result.stderr)

    def test_cannot_report_success_when_rw_mount_fails(self):
        result, mounts, _, _ = self.run_storage(reject_rw=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(mounts, '')


if __name__ == '__main__':
    unittest.main()
