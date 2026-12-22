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
            init_script = root / 'etc/init.d/modemmanager'
            init_script.parent.mkdir(parents=True)
            init_original = ('#!/bin/sh /etc/rc.common\nUSE_PROCD=1\nSTART=70\nLOG_LEVEL="INFO"\n'
                              'start_service() {\n'
                              '\t[ "$LOG_LEVEL" = "DEBUG" ] && procd_append_param command --log-file "/var/log/mm.log"\n'
                              '}\n')
            init_script.write_text(init_original)
            proto = root / 'lib/netifd/proto/modemmanager.sh'
            proto.parent.mkdir(parents=True)
            proto.write_text('\tmmcli --modem="${device}" --timeout 120 --enable || {\n\t\tproto_notify_error "${interface}" MM_MODEM_DISABLED\n\t\treturn 1\n\t}\n\t# setup connect args; APN mandatory (even if it may be empty)\n\tmmcli --modem="${device}" --timeout 120 --simple-connect="${connectargs}" || {\n\t\tif [ -n "${force_connection}" ] && [ "${force_connection}" -eq 1 ]; then\n\t\t\techo "Connection failed -> attempting restart"\n\t\t\tproto_notify_error "${interface}" MM_INTERFACE_RESTART\n\t\telse\n\t\t\tproto_notify_error "${interface}" MM_CONNECT_FAILED\n\t\t\tproto_block_restart "${interface}"\n\t\tfi\n\t\treturn 1\n\t}\n')
            wrapper.write_text(original)
            monitor.write_text('unexpected source')
            with self.assertRaises(ValueError):
                module.patch_startup(root)
            self.assertEqual(wrapper.read_text(), original)
            self.assertEqual(init_script.read_text(), init_original)
            monitor.write_text('sysfspath-start\n\tsysfspath=$(modemmanager_get_field "${modemstatus}" "modem.generic.physdev")\n')
            module.patch_startup(root)
            first = (wrapper.read_text(), monitor.read_text(), init_script.read_text())
            module.patch_startup(root)
            self.assertEqual(first, (wrapper.read_text(), monitor.read_text(), init_script.read_text()))
            self.assertIn('MM_OWNER_PID="$CHILD"', first[0])
            self.assertIn('return 1', first[0])
            self.assertIn('retrying while ModemManager stays alive', first[0])
            self.assertIn('while ! MM_OWNER_PID=', first[0])
            self.assertNotIn('kill -TERM "$CHILD"', first[0])
            self.assertIn('sysfspath="qcom-soc"', first[1])
            self.assertIn('# Wayne active-bearer shutdown ordering', first[2])
            self.assertLess(first[2].index('ubus call network.interface.wwan down'),
                            first[2].index('start_service()'))
            self.assertIn('refusing MM stop', first[2])
            subprocess.run(['sh', '-n', str(init_script)], check=True)
            patched_proto = proto.read_text()
            self.assertIn('# Wayne post-UIM connect retry', patched_proto)
            self.assertIn('pending-redial-call-cleanup', patched_proto)
            subprocess.run(['sh', '-n', str(proto)], check=True)
            # Behaviour: two transient pending-redial failures then success; a
            # hard failure must still notify MM_CONNECT_FAILED after one try.
            start = patched_proto.index('\t# Wayne post-UIM connect retry')
            endmark = '\t\treturn 1\n\tfi\n'
            end = patched_proto.index(endmark, start) + len(endmark)
            snippet = patched_proto[start:end].replace('sleep 8', 'sleep 0')
            harness = (
                'device=qcom-soc\ninterface=wwan\nconnectargs="apn=internet"\n'
                'force_connection=0\n'
                'proto_notify_error(){ echo "NOTIFY:$1:$2"; }\n'
                'proto_block_restart(){ echo "BLOCK:$1"; }\n'
                'mmcli(){ n=$(cat "$CNT"); n=$((n+1)); echo "$n" > "$CNT";\n'
                '  if [ "$FAILMODE" = transient ] && [ "$n" -le 2 ]; then\n'
                '    echo "Call failed: cm error: pending-redial-call-cleanup"; return 1; fi\n'
                '  if [ "$FAILMODE" = hard ]; then\n'
                '    echo "Call failed: cm error: something-else"; return 1; fi\n'
                '  echo "connected"; return 0; }\n'
            )
            with tempfile.TemporaryDirectory() as harnessdir:
                hdir = Path(harnessdir)
                for mode, tries, rc in (('transient', '3', 0), ('hard', '1', 1)):
                    cnt = hdir / f'cnt-{mode}'
                    cnt.write_text('0')
                    script = hdir / f'h-{mode}.sh'
                    script.write_text(harness + snippet + '\necho RC=$?\n')
                    res = subprocess.run(['sh', str(script)], capture_output=True,
                                         text=True, env={**os.environ, 'CNT': str(cnt), 'FAILMODE': mode})
                    self.assertEqual(cnt.read_text().strip(), tries, mode)
                    if mode == 'transient':
                        self.assertEqual(res.returncode, rc)
                        self.assertNotIn('NOTIFY:', res.stdout)
                        self.assertIn('connect attempt 2 deferred', res.stdout)
                    else:
                        self.assertEqual(res.returncode, rc)
                        self.assertIn('NOTIFY:wwan:MM_CONNECT_FAILED', res.stdout)
            for down_fail in ('0', '1'):
                with tempfile.TemporaryDirectory() as runtime:
                    runtime = Path(runtime)
                    bindir = runtime / 'bin'
                    bindir.mkdir()
                    order = runtime / 'order'
                    def stub(name, body):
                        path = bindir / name
                        path.write_text('#!/bin/sh\n' + body + '\n')
                        path.chmod(0o755)
                        return path
                    stub('uci', '''case "$*" in
*network.wwan.proto*) echo modemmanager;;
*network.wwan.device*) echo qcom-soc;;
*) exit 1;;
esac''')
                    stub('ubus', '''case "$*" in
*network.interface.wwan\\ status*)
 if [ -f "$FIXTURE/down" ]; then echo '{"up":false}'; else echo '{"up":true}'; fi;;
*network.interface.wwan\\ down*)
 echo down >> "$FIXTURE/order"
 [ "$DOWN_FAIL" = 0 ] || exit 1
 touch "$FIXTURE/down";;
*) exit 1;;
esac''')
                    stub('jsonfilter', '''data=$(cat)
case "$data" in *'"up":true'*) echo true;; *'"up":false'*) echo false;; *) exit 1;; esac''')
                    stub('logger', 'exit 0')
                    stub('sleep', 'exit 0')
                    mmcli = stub('mmcli', '''echo mmcli >> "$FIXTURE/order"
echo 'modem.generic.state : disabled'
''')
                    fixture_init = runtime / 'modemmanager'
                    fixture_init.write_text(first[2])
                    command = '. "$1"; stop_service; echo kill >> "$FIXTURE/order"'
                    result = subprocess.run(
                        ['sh', '-c', command, 'test', str(fixture_init)],
                        env=dict(os.environ, FIXTURE=str(runtime), DOWN_FAIL=down_fail,
                                 MMCLI=str(mmcli), PATH=str(bindir) + ':' + os.environ['PATH']),
                        text=True, capture_output=True, timeout=4)
                    events = order.read_text().splitlines() if order.exists() else []
                    if down_fail == '0':
                        self.assertEqual(result.returncode, 0, result.stderr)
                        self.assertEqual(events, ['down', 'mmcli', 'kill'])
                    else:
                        self.assertNotEqual(result.returncode, 0)
                        self.assertEqual(events, ['down'])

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

    def test_gate_raises_a_bound_ipa_netdev_for_every_phase(self):
        # A bearer teardown (airplane mode, MM restart) clears IFF_UP on
        # rmnet_ipa0. The readiness gate requires that netdev UP, so without the
        # hint every poll fails and netifd reports MM_WAYNE_NOT_READY forever.
        # Verified on hardware 2026-12-17: flags 0x0 -> ip link up -> gate rc=0
        # -> 'connected' in 12 s.
        source = (ROOT / 'overlay-openwrt/usr/lib/wayne/wayne-modem-ready').read_text()
        self.assertIn('ipa_up_hint()', source)
        self.assertIn('ip link set rmnet_ipa0 up', source)
        # Called unconditionally, not only for the prepare phase.
        self.assertNotIn('[ "$phase" = prepare ] && ipa_up_hint', source)
        self.assertIn('\nipa_up_hint\n', source)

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
