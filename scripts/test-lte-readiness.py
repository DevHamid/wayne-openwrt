#!/usr/bin/env python3
"""Execute the shipped readiness worker with offline QMI/MM/sysfs fixtures."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
HELPER = ROOT / 'overlay-openwrt/usr/lib/wayne/wayne-modem-ready'


class ReadinessTests(unittest.TestCase):
    def fixture(self, mode='ready', phase='prepare'):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            net = root / 'net'
            (net / 'device/driver').mkdir(parents=True)
            (net / 'ifindex').write_text('8\n')
            (net / 'flags').write_text('0x1\n')
            for name, body in {
                'qmicli': '''echo "qmi $*" >> "$FIXTURE/calls"
case "$*" in
 *--wda-get-data-format*)
  [ "$MODE" != wda-unavailable ] || exit 1
  # Vendor IPA-v2 rejects endpoint-less WDA GET with InvalidArgument (48).
  case "$*" in
   *--wda-get-data-format=ep-type=embedded,ep-iface-number=1*) ;;
   *) echo "QMI protocol error (48): InvalidArgument" >&2; exit 1;;
  esac;;
 *--nas-get-serving-system*)
  n=$(cat "$FIXTURE/nas" 2>/dev/null || echo 0); n=$((n+1)); echo "$n" > "$FIXTURE/nas"
  [ "$MODE" != partial ] || exit 1
  if [ "$MODE" = delayed ] && [ "$n" -lt 3 ]; then exit 1; fi;;
esac
''',
                'mmcli': '''echo "mm $*" >> "$FIXTURE/calls"
case "$*" in
 *--enable*)
  n=$(cat "$FIXTURE/enables" 2>/dev/null || echo 0); n=$((n+1)); echo "$n" > "$FIXTURE/enables"
  [ "$MODE" != enable-fails ] || exit 1
  [ "$MODE" != ack-no-state ] || exit 0
  if [ "$MODE" = retry ] && [ "$n" -eq 1 ]; then exit 1; fi
  echo registered > "$FIXTURE/state";;
 *)
  echo 'modem.dbus-path : /org/freedesktop/ModemManager1/Modem/7'
  echo 'modem.generic.ports.value[1] : qrtr0 (qmi)'
  [ "$MODE" = unpaired ] || echo 'modem.generic.ports.value[2] : rmnet_ipa0 (net)'
  echo "modem.generic.state : $(cat "$FIXTURE/state" 2>/dev/null || echo disabled)";;
esac
''',
                'dmesg': '''[ "$MODE" != unreadable ] || exit 1
[ "$MODE" != poisoned ] || echo 'ipa-wan __ipa_wwan_close:1016 [rmnet_ipa0]: ipa2_deregister_intf failed -22'
if [ "$MODE" = poison-after-enable ] && [ -f "$FIXTURE/enables" ]; then
 echo 'ipa2_deregister_intf failed -22'
fi
exit 0
''',
                'sleep': 'if [ "$1" = 5 ]; then exec /bin/sleep 2; fi; echo sleep >> "$FIXTURE/calls"',
                'logger': 'exit 0',
            }.items():
                p = root / name
                p.write_text('#!/bin/sh\n' + body + '\n')
                p.chmod(0o755)
            if mode == 'unbound':
                (net / 'device/driver').rmdir()
            if mode == 'down':
                (net / 'flags').write_text('0x0\n')
            if mode == 'registered':
                (root / 'state').write_text('registered\n')
            env = dict(os.environ, FIXTURE=d, MODE=mode, PATH=d + ':' + os.environ['PATH'],
                       MMCLI=str(root / 'mmcli'), QMICLI=str(root / 'qmicli'),
                       NET_SYSFS=str(net), READY_RUN=str(root / 'run'),
                       READY_POLLS='8', READY_STABLE='3')
            result = subprocess.run(['sh', str(HELPER), phase], env=env,
                                    text=True, capture_output=True, timeout=5)
            calls = (root / 'calls').read_text() if (root / 'calls').exists() else ''
            return result, calls

    def test_prepare_requires_stable_full_service_set_before_launch(self):
        result, calls = self.fixture('delayed')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertGreaterEqual(calls.count('--nas-get-serving-system'), 5)
        for action in ('--dms-get-operating-mode', '--uim-get-card-status', '--wda-get-data-format'):
            self.assertGreaterEqual(calls.count(action), 3)
        result, _ = self.fixture('partial')
        self.assertNotEqual(result.returncode, 0)

    def test_prepare_uses_ipa_endpoint_but_still_requires_wda_success(self):
        result, calls = self.fixture()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(calls.count('--wda-get-data-format='), 3)
        self.assertIn('--wda-get-data-format=ep-type=embedded,ep-iface-number=1', calls)
        result, calls = self.fixture('wda-unavailable')
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn('mm ', calls)

    def test_enable_retries_then_reads_back_enabled_state(self):
        result, calls = self.fixture('retry', 'enable')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(calls.count('--enable'), 2)
        self.assertNotIn('--simple-connect', calls)
        result, calls = self.fixture('enable-fails', 'enable')
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(calls.count('--enable'), 3)

    def test_successful_enable_ack_is_not_state_or_ipa_proof(self):
        result, calls = self.fixture('ack-no-state', 'preconnect')
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(calls.count('--enable'), 3)
        # A dmesg 'ipa2_deregister_intf failed' line is historical, not live
        # state: it is advisory in every phase (device-verified 2026-12-17 --
        # vetoing on it left the modem dead until reboot), so this fixture now
        # proceeds instead of failing closed.
        result, calls = self.fixture('poison-after-enable', 'preconnect')
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_ipa_error_unbound_down_and_unpaired_never_enable(self):
        for mode in ('unreadable', 'unbound', 'down', 'unpaired'):
            with self.subTest(mode=mode):
                result, calls = self.fixture(mode, 'enable')
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn('--enable', calls)
                self.assertNotIn('--simple-connect', calls)

    def test_preconnect_reenables_disabled_but_does_not_reenable_registered(self):
        result, calls = self.fixture('retry', 'preconnect')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(calls.count('--enable'), 2)
        result, calls = self.fixture('registered', 'preconnect')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn('--enable', calls)
    def test_wrapper_defers_daemon_and_proto_fails_closed(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            wrapper = root / 'usr/sbin/ModemManager-wrapper'
            monitor = root / 'usr/sbin/ModemManager-monitor'
            proto = root / 'lib/netifd/proto/modemmanager.sh'
            wrapper.parent.mkdir(parents=True)
            proto.parent.mkdir(parents=True)
            init_script = root / 'etc/init.d/modemmanager'
            init_script.parent.mkdir(parents=True)
            init_script.write_text(
                '#!/bin/sh /etc/rc.common\nUSE_PROCD=1\nSTART=70\nLOG_LEVEL="INFO"\n'
                'start_service() {\n'
                '\t[ "$LOG_LEVEL" = "DEBUG" ] && procd_append_param command --log-file "/var/log/mm.log"\n'
                '}\n')
            wrapper.write_text('#!/bin/sh\nmain() {\n\t/usr/sbin/ModemManager "$@" 1>/dev/null 2>/dev/null &\n\tCHILD="$!"\n\tmm_report_events_from_cache\n}\n')
            monitor.write_text('\tsysfspath=$(modemmanager_get_field "${modemstatus}" "modem.generic.physdev")\n')
            proto.write_text('''setup() {
    local device=qcom-soc interface=wwan
	mmcli --modem="${device}" --timeout 120 --enable || {
		proto_notify_error "${interface}" MM_MODEM_DISABLED
		return 1
	}
	# setup connect args; APN mandatory (even if it may be empty)
	mmcli --modem="${device}" --timeout 120 --simple-connect="${connectargs}" || {
		if [ -n "${force_connection}" ] && [ "${force_connection}" -eq 1 ]; then
			echo "Connection failed -> attempting restart"
			proto_notify_error "${interface}" MM_INTERFACE_RESTART
		else
			proto_notify_error "${interface}" MM_CONNECT_FAILED
			proto_block_restart "${interface}"
		fi
		return 1
	}
    echo connect
}
''')
            import importlib.util
            spec = importlib.util.spec_from_file_location('startup', ROOT / 'scripts/patch-mm-startup.py')
            assert spec is not None and spec.loader is not None
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            module.patch_startup(root)
            self.assertLess(wrapper.read_text().index('wayne-modem-ready prepare'),
                            wrapper.read_text().index('/usr/sbin/ModemManager "'))
            first = proto.read_text()
            module.patch_startup(root)
            self.assertEqual(first, proto.read_text())
            assembly_spec = importlib.util.spec_from_file_location('assembly', ROOT / 'scripts/assemble-2410.py')
            assert assembly_spec is not None and assembly_spec.loader is not None
            assembly = importlib.util.module_from_spec(assembly_spec)
            assembly_spec.loader.exec_module(assembly)
            assembly.patch_radio_preconnect(root)
            self.assertLess(proto.read_text().index('wayne-radio-boot preconnect'),
                            proto.read_text().index('wayne-modem-ready preconnect'))
            helper = root / 'ready'
            helper.write_text('#!/bin/sh\necho "$1" >> "$FIXTURE/phases"\nif [ "$READY_RC" = late ]; then [ "$1" != preconnect ]; else exit "$READY_RC"; fi\n')
            helper.chmod(0o755)
            proto.write_text(first.replace('/usr/lib/wayne/wayne-modem-ready', str(helper)))
            for rc in ('0', '1', 'late'):
                result = subprocess.run(['sh', '-c', '. "$1"; mmcli() { return 0; }; proto_notify_error() { :; }; proto_block_restart() { :; }; setup', 'test', str(proto)],
                                        env=dict(os.environ, FIXTURE=d, READY_RC=rc),
                                        text=True, capture_output=True, timeout=3)
                self.assertEqual('connect' in result.stdout, rc == '0')
                self.assertEqual(result.returncode, 0 if rc == '0' else 1)
            daemon = root / 'daemon'
            daemon.write_text('#!/bin/sh\ntouch "$FIXTURE/daemon-started"\n')
            daemon.chmod(0o755)
            source = wrapper.read_text().replace('/usr/lib/wayne/wayne-modem-ready', str(helper))
            source = source.replace('/usr/sbin/ModemManager "', str(daemon) + ' "')
            wrapper.write_text(source)
            result = subprocess.run(['sh', '-c', '. "$1"; main', 'test', str(wrapper)],
                                    env=dict(os.environ, FIXTURE=d, READY_RC='1'),
                                    capture_output=True, timeout=3)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse((root / 'daemon-started').exists())

    def test_boot_worker_is_supervised_without_respawn(self):
        service = ROOT / 'overlay-openwrt/etc/init.d/wayne-modem-boot'
        self.assertTrue(service.exists(), 'missing procd boot enable worker')
        text = service.read_text()
        self.assertIn('USE_PROCD=1', text)
        self.assertNotIn('procd_set_param respawn', text)
        self.assertIn('wayne-modem-ready enable', text)


if __name__ == '__main__':
    unittest.main()
