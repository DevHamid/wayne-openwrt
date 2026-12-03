#!/usr/bin/env python3
"""Exercise bounded no-udev pairing replay with explicit stub state."""
import os
from pathlib import Path
import subprocess
import tempfile
ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'overlay-openwrt/usr/lib/wayne/mm-netport-replay'
with tempfile.TemporaryDirectory() as d:
    root = Path(d)
    for mode in ('fresh', 'paired', 'unavailable'):
        case = root / mode
        case.mkdir()
        (case / 'net').mkdir()
        (case / 'mmcli').write_text('''#!/bin/sh
printf '%s\\n' "$*" >> "$FIXTURE/mm.calls"
case "$1" in
-L)
 [ "$MODE" != unavailable ] || exit 1
 echo '/org/freedesktop/ModemManager1/Modem/7 [QUALCOMM] modem'
 ;;
-m)
 echo 'modem.generic.ports.value[1] : qrtr0 (qmi)'
 if [ "$MODE" = paired ] || [ -f "$FIXTURE/event" ]; then
  echo 'modem.generic.ports.value[2] : rmnet_ipa0 (net)'
 else
  echo 'modem.generic.ports.value[2] : unrelated0 (net)'
 fi
 ;;
--report-kernel-event=*) : > "$FIXTURE/event" ;;
*) exit 9 ;;
esac
''')
        (case / 'qmicli').write_text('#!/bin/sh\nprintf "%s\\n" "$*" >> "$FIXTURE/qmi.calls"\n')
        for name in ('sleep', 'logger'):
            (case / name).write_text('#!/bin/sh\nexit 0\n')
        for path in case.iterdir():
            if path.is_file():
                path.chmod(0o755)
        env = dict(os.environ, MODE=mode, FIXTURE=str(case), MMCLI=str(case / 'mmcli'),
                   QMICLI=str(case / 'qmicli'), NET_SYSFS=str(case / 'net'), MAX_REPORT_S='2',
                   PATH=str(case) + ':' + os.environ['PATH'])
        result = subprocess.run(['sh', str(SCRIPT)], env=env, timeout=5)
        assert result.returncode == (1 if mode == 'unavailable' else 0), mode
        calls = (case / 'mm.calls').read_text()
        if mode == 'fresh':
            assert 'uid=qcom-soc' in calls
            assert '--dms-get-operating-mode' in (case / 'qmi.calls').read_text()
        else:
            assert not (case / 'event').exists()
print('PASS: fresh control query, both-port validation, UID grouping, no spurious replay, bounded unavailable exit')
