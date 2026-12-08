#!/usr/bin/env python3
"""Offline startup patch, replay and real watchdog regression tests."""
import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('startup', ROOT / 'scripts/patch-mm-startup.py')
assert spec and spec.loader
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class StartupTests(unittest.TestCase):
    def test_patch_idempotent_and_drift_has_no_partial_write(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            wrapper = root / 'usr/sbin/ModemManager-wrapper'
            monitor = root / 'usr/sbin/ModemManager-monitor'
            wrapper.parent.mkdir(parents=True)
            original = '#!/bin/sh\nmain() {\n\t/usr/sbin/ModemManager "$@" 1>/dev/null 2>/dev/null &\n\tmm_report_events_from_cache\n}\n'
            proto = root / 'lib/netifd/proto/modemmanager.sh'
            proto.parent.mkdir(parents=True)
            proto.write_text('\tmmcli --modem="${device}" --timeout 120 --enable || {\n\t\tproto_notify_error "${interface}" MM_MODEM_DISABLED\n\t\treturn 1\n\t}\n\t# setup connect args; APN mandatory (even if it may be empty)\n')
            wrapper.write_text(original)
            monitor.write_text('unexpected source')
            with self.assertRaises(ValueError):
                module.patch_startup(root)
            self.assertEqual(wrapper.read_text(), original)
            monitor.write_text('sysfspath-start\n\tsysfspath=$(modemmanager_get_field "${modemstatus}" "modem.generic.physdev")\n')
            module.patch_startup(root)
            first = (wrapper.read_text(), monitor.read_text())
            module.patch_startup(root)
            self.assertEqual(first, (wrapper.read_text(), monitor.read_text()))
            self.assertIn('MM_OWNER_PID="$CHILD"', first[0])
            self.assertIn('return 1', first[0])
            self.assertIn('sysfspath="qcom-soc"', first[1])

    def test_replay_fresh_paired_missing_and_unavailable(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / 'net').mkdir()
            mmcli = root / 'mmcli'
            mmcli.write_text('''#!/bin/sh
case "$1" in
-m)
 [ "$MODE" != unavailable ] || exit 1
 echo 'ports: qrtr0 (qmi)'
 if [ "$MODE" = paired ] || [ -f "$FIXTURE/event" ]; then
  echo 'ports: rmnet_ipa0 (net)'
 fi
 ;;
--report-kernel-event=*) echo event >> "$FIXTURE/event" ;;
*) exit 9 ;;
esac
''')
            mmcli.chmod(0o755)
            for name in ('sleep', 'logger'):
                p = root / name
                p.write_text('#!/bin/sh\nexit 0\n')
                p.chmod(0o755)
            for mode in ('fresh', 'paired', 'unavailable'):
                event = root / 'event'
                event.unlink(missing_ok=True)
                env = dict(os.environ, MODE=mode, FIXTURE=d, MMCLI=str(mmcli),
                           NET_SYSFS=str(root / 'net'), MAX_REPORT_S='2',
                           PATH=d + ':' + os.environ['PATH'])
                p = subprocess.run(['sh', str(ROOT / 'overlay-openwrt/usr/lib/wayne/mm-netport-replay')],
                                   env=env, capture_output=True, timeout=3)
                self.assertEqual(p.returncode, 1 if mode == 'unavailable' else 0)
                self.assertEqual(event.exists(), mode != 'paired')
                if event.exists():
                    self.assertEqual(event.read_text().splitlines(), ['event'])
            env['NET_SYSFS'] = str(root / 'missing')
            p = subprocess.run(['sh', str(ROOT / 'overlay-openwrt/usr/lib/wayne/mm-netport-replay')], env=env)
            self.assertNotEqual(p.returncode, 0)

    def test_qmi_watchdog_success_failure_and_timeout(self):
        with tempfile.TemporaryDirectory() as d:
            stub = Path(d) / 'qmicli'
            stub.write_text('#!/bin/sh\ncase "$MODE" in ok) exit 0;; fail) exit 7;; *) exec sleep 30;; esac\n')
            stub.chmod(0o755)
            script = ROOT / 'overlay-openwrt/etc/init.d/wayne-dpm-open'
            for mode, expected in [('ok', 0), ('fail', 7), ('hung', 143)]:
                before = time.monotonic()
                p = subprocess.run(['sh', '-c', '. "$1"; QMICLI="$2"; QMI_TIMEOUT_S=1; qmi_call',
                                    'test', str(script), str(stub)],
                                   env=dict(os.environ, MODE=mode), capture_output=True, timeout=4)
                self.assertEqual(p.returncode, expected, p.stderr)
                self.assertLess(time.monotonic() - before, 3)

    def test_required_package_and_native_network_defaults(self):
        source = (ROOT / 'scripts/assemble-2410.py').read_text()
        self.assertIn("mm.get('Version') != '1.22.0-r24'", source)
        self.assertIn('startup.patch_startup(root)', source)
        self.assertIn("glob('S*wayne-uim-activate')", source)
        network = (ROOT / 'overlay-openwrt/etc/config/network').read_text()
        for value in ["option proto 'modemmanager'", "option device 'qcom-soc'", "option iptype 'ipv4'", "option allowedauth 'none'", "option auto '1'"]:
            self.assertIn(value, network)


if __name__ == '__main__':
    unittest.main()
