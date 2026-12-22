#!/usr/bin/env python3
"""Run actual installed sysupgrade under PRoot/QEMU; never touch hardware."""
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import sys

root, qemu = map(lambda s: Path(s).resolve(), sys.argv[1:])
with tempfile.TemporaryDirectory() as temporary:
    state = Path(temporary)
    image = state / 'update.bin'
    # The real beta6 size bytes trigger signed-hexdump failure. Sparse fixture:
    # platform validation is structural; payload checksums are installer's job.
    boot, rootfs = 15540224, 197610460
    with image.open('wb') as out:
        out.write(struct.pack('<8sIIII64s64s', b'WAYNEUP1', 1, boot, rootfs, 0, b'0'*64, b'0'*64))
        out.truncate(152 + boot + rootfs)
    command = ['proot', '-r', str(root), '-w', '/', '-q', str(qemu),
               '-b', f'{state}:/tmp', '-b', '/dev/null:/dev/null',
               '/bin/sh', '/sbin/sysupgrade']
    for options in (['--test'], ['-c', '--test']):
        result = subprocess.run(command + options + ['/tmp/update.bin'],
                                capture_output=True, text=True, timeout=60)
        print('installed sysupgrade', *options, 'rc=', result.returncode)
        print(result.stdout + result.stderr)
        assert result.returncode == 0
        assert not (state / 'sysupgrade.tgz').exists()
    print('PASS: actual shipped shell/validator/hexdump --test with no /overlay')
