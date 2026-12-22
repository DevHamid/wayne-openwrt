#!/usr/bin/env python3
"""Regression checks using the broken released console and fake device paths."""
import gzip
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

BASE = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('assembly', BASE / 'scripts/assemble-2410.py')
assert spec is not None and spec.loader is not None
assembly = importlib.util.module_from_spec(spec)
spec.loader.exec_module(assembly)


class ConsoleTests(unittest.TestCase):
    def test_literal_backslash_n_rejected(self):
        with self.assertRaises(ValueError):
            assembly.validate_console(b'ttyGS0::askfirst:/usr/libexec/login.sh\\n')

    def test_duplicate_console_rejected(self):
        with self.assertRaises(ValueError):
            assembly.validate_console(b'ttyGS0::askfirst:/usr/libexec/login.sh\n' * 2)

    def test_native_lf_and_idempotency(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'etc').mkdir()
            path = root / 'etc/inittab'
            path.write_bytes(b'::sysinit:/etc/init.d/rcS S boot\nttyGS0::askfirst:/usr/libexec/login.sh\\n')
            assembly.configure_console(root)
            first = path.read_bytes()
            assembly.configure_console(root)
            self.assertEqual(first, path.read_bytes())
            assembly.validate_console(first)
            self.assertTrue(first.startswith(b'::sysinit:/etc/init.d/rcS S boot\n'))


class ScreenTests(unittest.TestCase):
    def test_sysfs_actuator_writes_are_single_write(self):
        source = (BASE / 'scripts/screen.sh').read_text()
        self.assertIn('echo 0 > "$BL"', source)
        self.assertIn('echo 4 > "$FB/blank"', source)
        self.assertNotIn("printf '0\\n' > \"$BL\"", source)
        self.assertNotIn("printf '4\\n' > \"$FB/blank\"", source)


class BootstrapTests(unittest.TestCase):
    def test_bootstrap_fails_closed_before_switch_root(self):
        init = (BASE / 'overlay-system/init').read_text()
        self.assertIn('bootstrap_fatal()', init)
        self.assertIn('bootstrap_fatal "system partition not found', init)
        self.assertIn('bootstrap_fatal "mount $MNT failed', init)
        self.assertIn('bootstrap_fatal "$MNT has no /sbin/init', init)

    def test_handoff_preserves_bootstrap_pid(self):
        self._check_handoff_pid(['sh'])

    def test_handoff_preserves_bootstrap_pid_arm64(self):
        import os
        import shutil
        binary = os.environ.get('BB')
        if not binary or not shutil.which('qemu-aarch64-static'):
            self.skipTest('ARM64 BusyBox and emulator supplied by repack CI')
        self._check_handoff_pid(['qemu-aarch64-static', binary, 'sh'])

    def _check_handoff_pid(self, shell):
        import os
        import sys
        import shlex
        init = (BASE / 'overlay-system/init').read_text()
        tail = init[init.index('echo "bootstrap: ', init.index('# --- 4.')):]
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            stub = root / 'switch_root'
            stub.write_text(
                '#!' + sys.executable + '\n'
                'import os, sys\n'
                'same = os.getpid() == int(os.environ["BOOTSTRAP_PID"])\n'
                'print("HANDOFF_PID_PRESERVED=" + str(same), flush=True)\n'
                'sys.exit(0 if same else 41)\n'
            )
            stub.chmod(0o755)
            harness = (
                'export BOOTSTRAP_PID=$$\n'
                'bootstrap_fatal() { echo "RESCUE: $*"; exit 99; }\n'
                'MNT=' + shlex.quote(str(root)) + '\n' +
                tail.replace('/dev/console', shlex.quote(str(root / 'console')))
            )
            env = dict(os.environ, PATH=str(root) + ':' + os.environ['PATH'])
            result = subprocess.run(shell + ['-c', harness], env=env,
                                    capture_output=True, text=True, timeout=5)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn('HANDOFF_PID_PRESERVED=True', result.stdout)

    def test_handoff_rejects_non_executable_init(self):
        import shlex
        init = (BASE / 'overlay-system/init').read_text()
        guard = next(line for line in init.splitlines()
                     if line.startswith('[ -') and '$MNT/sbin/init' in line)
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'sbin').mkdir()
            target = root / 'sbin/init'
            target.write_text('#!/bin/sh\nexit 0\n')
            target.chmod(0o644)
            harness = ('MNT=' + shlex.quote(str(root)) + '\n'
                       'bootstrap_fatal() { exit 99; }\n' + guard + '\n')
            result = subprocess.run(['sh', '-c', harness], timeout=5)
            self.assertEqual(result.returncode, 99)
            target.chmod(0o755)
            result = subprocess.run(['sh', '-c', harness], timeout=5)
            self.assertEqual(result.returncode, 0)

    def test_bootstrap_bundles_gadget_helper(self):
        workflow = (BASE / '.github/workflows/build.yml').read_text()
        self.assertIn(
            'cp overlay-common/usb-gadget.sh build/bootstrap/usb-gadget.sh',
            workflow,
        )

    def test_rom_rootfs_bundles_usb_gadget_helper_for_service(self):
        workflow = (BASE / '.github/workflows/build.yml').read_text()
        self.assertIn(
            'install -D -m 0755 overlay-common/usb-gadget.sh "$ROOTFS/usr/lib/wayne/usb-gadget.sh"',
            workflow,
        )
        # build.yml no longer zips its 21.02.7 debug rootfs into a ROM (it was
        # being mistaken for the product image), so the ROM-side tar check now
        # lives only in the split-ROM lane.
        self.assertNotIn('zip -qr ../wayne-openwrt-rom.zip', workflow)
        split = (BASE / '.github/workflows/build-2410-split-rom.yml').read_text()
        self.assertIn('./usr/lib/wayne/usb-gadget.sh ./root/screen.sh', split)
        self.assertIn('install -D -m 0755 overlay-common/usb-gadget.sh "$R/usr/lib/wayne/usb-gadget.sh"', split)
        self.assertIn('test -x "$ROOTFS/root/screen.sh"', workflow)
        self.assertIn('test -x "$ROOTFS/etc/init.d/burnin-guard"', workflow)
        self.assertIn('test -f "$BL_DIR/qcom-spmi-wled.ko"', workflow)

    def test_bootstrap_starts_usb_gadget_without_blocking_system_lookup(self):
        # Contract history, because it has now moved twice and the reason
        # matters:
        #   1. The bootloop post-mortem (commit 8b2db33) proved a plain
        #      background build (&) was killed mid-build by switch_root,
        #      leaving the gadget half-configured (carrier=0, no DHCP/SSH).
        #   2. The gadget was then run FOREGROUND - and that became a permanent
        #      hang: `echo $UDC > $G/UDC` is a kernel call on this dwc3-msm
        #      tree and can block. Observed: ACM node and ECM netdev appear,
        #      ECM never gets carrier, and nothing after the call ever runs -
        #      no mount, no switch_root, no network - and the console answers
        #      nothing because PID 1 is inside the write.
        # The contract now: the build runs in the background BUT the bootstrap
        # WAITS for a completion marker with a hard bound, so the normal build
        # still finishes before the PID-1 handoff, while a wedged bind can only
        # cost the USB path - not the whole boot.
        init = (BASE / 'overlay-system/init').read_text()
        start = init.index('USB gadget setup starting (bounded)')
        locate = init.index('locating system partition')
        self.assertLess(start, locate)
        gadget = init[init.index('if [ -r /usb-gadget.sh ]'):locate]
        self.assertIn('usb_gadget_up', gadget)
        # The wait must be bounded by a literal limit, not a busy loop.
        self.assertIn('/tmp/gadget.done', gadget)
        self.assertRegex(gadget, r'\[ \$n -lt [0-9]+ \]')
        # Giving up on the gadget must NOT stop the root handoff.
        self.assertIn('booting root anyway', gadget)
        self.assertNotIn('bootstrap_fatal', gadget)

    def test_modem_view_menu_entry_is_registered(self):
        # The shipped package menu lists only the dashboard. wayne/modem.js holds
        # the APN form ("Next connection APN" / "Save APN"), so without a menu
        # entry that view is unreachable and the APN form is missing in the UI.
        menu = json.loads((BASE / 'overlay-openwrt/usr/share/luci/menu.d/'
                           'luci-app-wayne-modemmanager.json').read_text())
        self.assertIn('admin/modem/wayne/dashboard', menu)
        entry = menu['admin/modem/wayne/modem']
        self.assertEqual(entry['action']['type'], 'view')
        self.assertEqual(entry['action']['path'], 'wayne/modem')
        self.assertIn('luci-app-wayne-modemmanager', entry['depends']['acl'])
        asm = (BASE / 'scripts/assemble-2410.py').read_text()
        self.assertIn("'luci-app-wayne-modemmanager')", asm)

    def test_sysntpd_override_drops_the_jail_bundle(self):
        # The vendor 4.19 kernel's capability set ends at CAP_AUDIT_READ (37) while
        # the 25.12 SDK builds ujail with CAP_LAST_CAP=40, so procd_add_jail's
        # capability drop aborts before exec and ntpd never starts: procd logs
        # 'in a crash loop N crashes, 0 seconds since last crash'. The override
        # must keep the stock script but drop the jail/capabilities/user bundle,
        # and the assembler must install it on the ROM.
        sh = (BASE / 'overlay-openwrt/etc/init.d/sysntpd').read_text()
        self.assertNotIn('procd_add_jail ntpd', sh)
        self.assertNotIn('procd_add_jail_mount', sh)
        self.assertNotIn('capabilities /etc/capabilities/ntpd.json', sh)
        self.assertNotIn('procd_set_param user ntp', sh)
        self.assertIn('procd_open_instance', sh)
        self.assertIn('procd_set_param respawn', sh)
        asm = (BASE / 'scripts/assemble-2410.py').read_text()
        self.assertIn("'overlay-openwrt/etc/init.d/sysntpd', 'etc/init.d/sysntpd'", asm)
        self.assertIn('install_wayne_sysntpd(repo, root)', asm)

    def test_usb_gadget_service_retries_a_missing_ecm_netdev(self):
        # A boot that loses the ECM netdev leaves no management path at all,
        # so the service must retry the gadget instead of returning silently.
        init = (BASE / 'overlay-openwrt/usb-gadget.init').read_text()
        self.assertNotIn('[ -e /sys/class/net/usb0 ] || return 0', init)
        self.assertIn('while [ ! -e /sys/class/net/usb0 ]', init)
        self.assertIn('usb_gadget_up', init[init.index('while [ ! -e /sys/class/net/usb0 ]'):])


class ModemOneshotDispatchTests(unittest.TestCase):
    def test_qmi_proxy_lifecycle_regressions(self):
        result = subprocess.run(
            [sys.executable, str(BASE / 'scripts/test-qmi-proxy-startup.py')],
            text=True, capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_managed_startup_regressions(self):
        result = subprocess.run(
            [sys.executable, str(BASE / 'scripts/test-modem-startup.py')],
            text=True, capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_boot_and_start_execute_modem_oneshots(self):
        import os
        services = {
            'wayne-dpm-open': ('dpm -d qrtr://0 --dpm-open-port=', 98),
            'wayne-uim-activate': ('uim\n', 99),
            'wayne-mm-netport': (
                'replay\n', 99),
        }
        for name, (expected, order) in services.items():
            for action in ('boot', 'start'):
                with self.subTest(service=name, action=action):
                    with tempfile.TemporaryDirectory() as temp:
                        root = Path(temp)
                        calls = root / 'calls'
                        calls.touch()
                        for binary, body in {
                            'qmicli': (
                                'echo "dpm $*" >> "$FIXTURE/calls"; '
                                '[ "${DPM_FAIL:-0}" = 0 ]'),
                            'uim': 'echo uim >> "$FIXTURE/calls"',
                            'replay': 'echo replay >> "$FIXTURE/calls"',
                            'ip': 'echo ip >> "$FIXTURE/calls"',
                            'modemmanager': (
                                'echo "mm $*" >> "$FIXTURE/calls"; '
                                '[ "$1" = running ] || [ "$1" = start ]'),
                            'net-hotplug': (
                                'echo "net $ACTION $INTERFACE $DEVPATH $SUBSYSTEM" '
                                '>> "$FIXTURE/calls"'),
                        }.items():
                            path = root / binary
                            path.write_text('#!/bin/sh\n' + body + '\n')
                            path.chmod(0o755)
                        proxy_control = root / 'proxy-control'
                        proxy_control.write_text(
                            '#!/bin/sh\n'
                            'echo "proxy-control $*" >> "$FIXTURE/calls"\n'
                            'exit 0\n')
                        proxy_control.chmod(0o755)
                        common = root / 'mm-common'
                        common.write_text('mm_report_event() { :; }\n')
                        source = (BASE / 'overlay-openwrt/etc/init.d' / name).read_text()
                        source = source.replace('/usr/lib/wayne/wayne-qmi-proxy-control',
                                                str(proxy_control))
                        source = source.replace('/usr/share/ModemManager/modemmanager.common', str(common))
                        source = source.replace('/etc/init.d/modemmanager',
                                                str(root / 'modemmanager'))
                        source = source.replace('/usr/lib/wayne/mm-netport-replay', str(root / 'replay'))
                        script = root / 'service.sh'
                        script.write_text(source)
                        # rc.common 24.10.4 defaults to no-op start/stop; boot
                        # calls start. Do not invoke start_service directly: that
                        # hid the missing USE_PROCD dispatch on cold boots.
                        harness = '''
start() { :; }
stop() { :; }
boot() { start "$@"; }
. "$1"
log() { :; }
modem_online() { return 0; }
modemmanager_ready() { return 1; }
qmi_call() { "$QMICLI" "$@"; }
UIM_INIT="$FIXTURE/uim"
IP="$FIXTURE/ip"
wait_for_iface() { return 0; }
sleep() { :; }
mmcli() { echo /modem/0; }
QMICLI="$FIXTURE/qmicli"
UIM_ACTIVATE_BIN="$FIXTURE/uim"
MM_NET_HOTPLUG="$FIXTURE/net-hotplug"
DPM_REASSERT_ATTEMPTS=0
"$2"
'''
                        result = subprocess.run(
                            ['sh', '-c', harness, 'test', str(script), action],
                            env=dict(os.environ, FIXTURE=str(root)),
                            text=True, capture_output=True, timeout=5)
                        self.assertEqual(result.returncode, 0, result.stderr)
                        self.assertIn(expected, calls.read_text())
                        self.assertIn(f'\nSTART={order}\n', source)
                        if name != 'wayne-uim-activate':
                            self.assertIn(f"('{name}', {order})",
                                          (BASE / 'scripts/assemble-2410.py').read_text())
                        if name == 'wayne-dpm-open':
                            ordered_calls = calls.read_text().splitlines()
                            dpm_calls = [line for line in ordered_calls if '--dpm-open-port=' in line]
                            self.assertEqual(len(dpm_calls), 2, ordered_calls)
                            self.assertEqual(ordered_calls[-1], 'mm start', ordered_calls)
                            self.assertLess(ordered_calls.index('uim'), ordered_calls.index('mm start'))
                            self.assertIn('dpm -d qrtr://0 --dms-set-operating-mode=online', ordered_calls)

    def test_dpm_failure_never_starts_modemmanager(self):
        import os
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            calls = root / 'calls'
            calls.touch()
            qmicli = root / 'qmicli'
            qmicli.write_text(
                '#!/bin/sh\necho "dpm $*" >> "$FIXTURE/calls"\nexit "$QMICLI_RC"\n')
            qmicli.chmod(0o755)
            mm = root / 'modemmanager'
            mm.write_text('#!/bin/sh\necho "mm $*" >> "$FIXTURE/calls"\nexit 0\n')
            mm.chmod(0o755)
            source = (BASE / 'overlay-openwrt/etc/init.d/wayne-dpm-open').read_text()
            source = source.replace('/etc/init.d/modemmanager', str(mm))
            script = root / 'service.sh'
            script.write_text(source)
            harness = '''
log() { :; }
sleep() { :; }
. "$1"
modem_online() { return 0; }
modemmanager_ready() { return 1; }
qmi_call() { "$QMICLI" "$@"; }
QMICLI="$FIXTURE/qmicli"
"$2"
'''
            result = subprocess.run(
                ['sh', '-c', harness, 'test', str(script), 'start'],
                env=dict(os.environ, FIXTURE=str(root), QMICLI_RC='1'),
                text=True, capture_output=True, timeout=5)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(calls.read_text().splitlines(), [
                'dpm -d qrtr://0 --dpm-open-port=' +
                source.split('DPM_ARGS="', 1)[1].split('"', 1)[0]
            ] * 3)
            self.assertNotIn('mm start', calls.read_text())

    def test_dpm_reassert_guard_is_bounded_and_exits_on_healthy_pair(self):
        import os
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            calls = root / 'calls'
            calls.touch()
            qmicli = root / 'qmicli'
            qmicli.write_text(
                '#!/bin/sh\necho "dpm $*" >> "$FIXTURE/calls"\nexit 0\n')
            qmicli.chmod(0o755)
            mm = root / 'modemmanager'
            mm.write_text('#!/bin/sh\n[ "$1" = running ]\n')
            mm.chmod(0o755)
            mmcli = root / 'mmcli'
            mmcli.write_text(
                '#!/bin/sh\n'
                'if [ "$MM_HEALTHY" = 1 ]; then\n'
                '  echo "ports: qrtr0 (qmi), rmnet_ipa0 (net)"\n'
                '  echo "state: registered"\n'
                'else\n  exit 1\nfi\n')
            mmcli.chmod(0o755)
            source = (BASE / 'overlay-openwrt/etc/init.d/wayne-dpm-open').read_text()
            source = source.replace('/etc/init.d/modemmanager', str(mm))
            script = root / 'service.sh'
            script.write_text(source)
            harness = '''
log() { :; }
sleep() { :; }
. "$1"
QMICLI="$FIXTURE/qmicli"
MM_INIT="$FIXTURE/modemmanager"
MMCLI="$FIXTURE/mmcli"
DPM_REASSERT_LOCK="$FIXTURE/guard"
DPM_REASSERT_INTERVAL=0
DPM_REASSERT_ATTEMPTS=2
qmi_call() { "$QMICLI" "$@"; }
reassert_dpm_until_mm_ready
'''
            env = dict(os.environ, FIXTURE=str(root), MM_HEALTHY='0')
            result = subprocess.run(
                ['sh', '-c', harness, 'test', str(script)],
                env=env, text=True, capture_output=True, timeout=5)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(len(calls.read_text().splitlines()), 2)
            calls.write_text('')
            env['MM_HEALTHY'] = '1'
            result = subprocess.run(
                ['sh', '-c', harness, 'test', str(script)],
                env=env, text=True, capture_output=True, timeout=5)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(calls.read_text(), '')

    def test_modemmanager_is_not_boot_enabled_before_dpm_gate(self):
        assemble = (BASE / 'scripts/assemble-2410.py').read_text()
        self.assertNotIn("('modemmanager', 70)", assemble)
        self.assertIn("glob('S*modemmanager')", assemble)
        self.assertIn("starts MM only after DPM has been opened, re-asserted", assemble)


class ModemServiceTests(unittest.TestCase):
    def test_existing_automount_image_layout_and_readonly_procd(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            fw = root / 'firmware/image'
            fw.mkdir(parents=True)
            for name in ('mba.mbn', 'modem.mdt', 'modem.b00', 'modem.b0a'):
                (fw / name).write_bytes(b'real-firmware-fixture')
            (root / 'proc').mkdir()
            (root / 'proc/mounts').write_text(f'{root}/dev/modem {fw.parent} vfat rw 0 0\n')
            (root / 'dev').mkdir()
            for name in ('modem', 'modemst1', 'modemst2', 'fsg', 'fsc', 'uio0'):
                (root / 'dev' / name).touch()
            service = (BASE / 'modem/rmtfs').read_text()
            # Isolate absolute paths; the service can only see this fixture.
            service = service.replace('/tmp/wayne-rmtfs', str(root / 'backing'))
            service = service.replace('/proc/mounts', str(root / 'proc/mounts'))
            service = service.replace('/lib/firmware', str(root / 'lib/firmware'))
            service = service.replace('/dev/', str(root / 'dev') + '/')
            path = root / 'service.sh'
            path.write_text(service)
            harness = '''
. "$1"
find_partition() { printf '%s/%s\\n' "$FIXTURE/dev" "$1"; }
find_uio() { printf '%s/dev/uio0\\n' "$FIXTURE"; }
mount() { echo 'UNEXPECTED MOUNT' >&2; return 92; }
log() { :; }
procd_open_instance() { :; }
procd_close_instance() { :; }
procd_set_param() { printf '%s\\n' "$*" >> "$FIXTURE/procd-calls"; }
RMTFS_BIN="$FIXTURE/daemon"
printf '#!/bin/sh\\nexit 0\\n' > "$RMTFS_BIN"
chmod +x "$RMTFS_BIN"
start_service
'''
            import os
            env = dict(os.environ, FIXTURE=str(root))
            result = subprocess.run(['sh', '-c', harness, 'test', str(path)], env=env,
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            calls = (root / 'procd-calls').read_text()
            self.assertIn(f'command {root}/daemon -r -P -o {root}/backing -v', calls)
            for name in ('modemst1', 'modemst2', 'fsg', 'fsc'):
                self.assertEqual((root / 'backing' / name).readlink(), root / 'dev' / name)
            for name in ('mba.mbn', 'modem.mdt', 'modem.b00', 'modem.b0a'):
                self.assertEqual((root / 'lib/firmware' / name).readlink(), fw / name)
            self.assertNotIn('UNEXPECTED MOUNT', result.stderr)


class LuCIAppTests(unittest.TestCase):
    """luci-app-wayne-modem: status/control page + mmcli backend ships correctly."""

    def overlay(self, rel):
        return BASE / 'overlay-openwrt' / rel

    def test_backend_helpers_present_and_executable(self):
        for rel in ('usr/lib/wayne/wayne-modem-status.sh', 'usr/lib/wayne/wayne-modem-ctl.sh'):
            p = self.overlay(rel)
            self.assertTrue(p.is_file(), f'missing backend helper {rel}')
            self.assertTrue(p.stat().st_mode & 0o111, f'helper not executable: {rel}')

    def test_status_helper_reads_modem_via_output_json(self):
        src = self.overlay('usr/lib/wayne/wayne-modem-status.sh').read_text()
        # Machine-readable JSON (not fragile human-table parsing).
        self.assertIn('--output-json', src)
        # Graceful no-modem path so the page renders a clean "not detected" state.
        self.assertIn('present', src)

    def test_ctl_helper_actions_are_narrow_and_json_reported(self):
        src = self.overlay('usr/lib/wayne/wayne-modem-ctl.sh').read_text()
        for action in ('connect', 'disconnect', 'enable', 'disable', 'restart-mm'):
            self.assertIn(action, src)
        # Always exits 0 and reports JSON so the view's fs.exec() never rejects.
        self.assertIn('"ok"', src)
        self.assertIn('exit 0', src)

    def test_luci_app_triple_ships_in_the_feed_package(self):
        """The UI triple moved to luci-app-wayne-modemmanager; the ROM keeps backends.

        The overlay must NOT carry a menu, ACL or view any more — two definitions
        of the same page is exactly what this integration removed. The package
        source in wayne-opkg-feed is the single owner; this repo asserts the
        contract it depends on: both helpers exist and the ACL it relies on
        grants exec on exactly those two paths.
        """
        import json
        for rel in ('usr/lib/wayne/wayne-modem-status.sh',
                    'usr/lib/wayne/wayne-modem-ctl.sh'):
            self.assertTrue(self.overlay(rel).is_file(), rel)
        for rel in ('usr/share/luci/menu.d/luci-app-wayne-modem.json',
                    'usr/share/luci/menu.d/luci-app-wayne-radio.json',
                    'usr/share/rpcd/acl.d/luci-app-wayne-modem.json',
                    'usr/share/rpcd/acl.d/luci-app-wayne-radio.json',
                    'www/luci-static/resources/view/wayne-modem/status.js',
                    'www/luci-static/resources/view/wayne-modem/connection.js',
                    'www/luci-static/resources/view/wayne-modem/radio.js'):
            self.assertFalse(self.overlay(rel).exists(),
                             'superseded UI asset must not ship in the overlay: ' + rel)

    def test_assembly_requests_the_package_and_strips_its_kmod(self):
        src = (BASE / 'scripts/assemble-2410.py').read_text()
        self.assertIn("'luci-app-wayne-modemmanager'", src,
                      'assemble-2410.py does not request the merged package')
        self.assertIn("'luci-app-wayne-modemmanager',\n})", src,
                      'the merged package is not in KMOD_STRIP_PACKAGES')
        self.assertIn("'kmod-nf-conntrack',\n})", src,
                      'kmod-nf-conntrack is not stripped from its Depends')
        for rel in ('usr/lib/wayne/wayne-modem-status.sh',
                    'usr/lib/wayne/wayne-modem-ctl.sh'):
            self.assertIn(rel, src, f'assemble-2410.py does not stage {rel}')

    def test_rootfs_gate_requires_exactly_one_wayne_ui_package(self):
        """`opkg list-installed | grep wayne` must show one package, both formats."""
        spec = importlib.util.spec_from_file_location(
            'rootfs_gate', BASE / 'scripts/check-router-rootfs.py')
        assert spec is not None and spec.loader is not None
        gate = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(gate)

        def rootfs(database, names):
            root = Path(self.enterContext(tempfile.TemporaryDirectory()))
            for view in ('wayne/dashboard', 'wayne/modem', 'wayne/radio'):
                path = root / 'www/luci-static/resources/view' / (view + '.js')
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text('// view\n')
            path = root / database
            path.parent.mkdir(parents=True, exist_ok=True)
            if database.endswith('status'):
                path.write_text(''.join(f'Package: {name}\nVersion: 1\n\n' for name in names))
            else:
                path.write_text(''.join(f'P:{name}\nV:1\n\n' for name in names))
            return root

        merged = ['luci-app-wayne-modemmanager']
        for database in ('usr/lib/opkg/status', 'lib/apk/db/installed'):
            gate.check_one_wayne_ui_package(rootfs(database, merged))
            with self.assertRaises(AssertionError, msg=database):
                gate.check_one_wayne_ui_package(
                    rootfs(database, merged + ['luci-app-wayne-modem']))
            with self.assertRaises(AssertionError, msg=database + ' (empty)'):
                gate.check_one_wayne_ui_package(rootfs(database, ['luci-app-sms-manager']))

    def test_apn_option_present_for_connect_action(self):
        cfg = self.overlay('etc/config/wayne-modem').read_text()
        self.assertIn("option apn", cfg)


class UtilityDependencyTests(unittest.TestCase):
    def test_docker_retains_userspace_addrtype_extension(self):
        self.assertIn('iptables-mod-extra', assembly.filter_deps(
            'dockerd', 'libc, iptables-mod-extra, kmod-veth'))
        self.assertEqual(assembly.filter_deps('iptables-mod-extra',
            'libc, libxtables12, kmod-ipt-extra'), 'libc, libxtables12')
        defaults = (BASE / 'overlay-openwrt/etc/uci-defaults/98-wayne-dockerd').read_text()
        self.assertIn('/etc/init.d/dockerd enable', defaults)
        self.assertIn('auto_start=1', defaults)

    def test_tailscale_uses_builtin_tun_without_dropping_other_dependencies(self):
        depends = 'libc, ca-bundle, kmod-tun, helper'
        self.assertEqual(assembly.filter_deps('tailscale', depends),
                         'libc, ca-bundle, helper')
        self.assertEqual(assembly.filter_deps('unrelated-vpn', depends), depends)
        self.assertIn('kmod-veth', assembly.filter_deps('tailscale',
                                                      'libc, kmod-veth'))

    def install_fixture(self, root, providers, dependency='uci-firewall',
                        available_providers=()):
        import io
        import tarfile
        from unittest.mock import patch

        # Only curl is fetched; all other requested utilities are in the image.
        present = [
            'openssh-sftp-server', 'tcpdump', 'ethtool', 'ip-full', 'htop',
            'procps-ng', 'rsync', 'luci-app-sms-manager', 'ucode', 'ucode-mod-fs',
            'ucode-mod-uci', 'flock', 'rpcd-mod-file', 'sms-tool', 'adguardhome',
            'luci-app-dockerman', 'luci-app-wayne-modemmanager',
        ]
        records = [dict(Package=name, Version='1', Status='install ok installed')
                   for name in present] + providers
        status = root / 'usr/lib/opkg/status'
        (status.parent / 'info').mkdir(parents=True)
        status.write_text('\n\n'.join('\n'.join(f'{k}: {v}' for k, v in p.items())
                                    for p in records) + '\n\n')
        data = io.BytesIO()
        with tarfile.open(fileobj=data, mode='w:gz'):
            pass
        payload = io.BytesIO()
        with tarfile.open(fileobj=payload, mode='w:gz') as archive:
            member = tarfile.TarInfo('data.tar.gz')
            member.size = len(data.getvalue())
            archive.addfile(member, io.BytesIO(data.getvalue()))
        ipk = payload.getvalue()
        index_records = [dict(Package='curl', Version='1', Filename='curl.ipk',
                              Depends=dependency, SHA256sum=assembly.digest(ipk))]
        index_records += [dict(p, Filename=p['Package'] + '.ipk',
                               SHA256sum=assembly.digest(ipk))
                          for p in available_providers]
        index = gzip.compress(('\n\n'.join(
            '\n'.join(f'{k}: {v}' for k, v in p.items())
            for p in index_records) + '\n\n').encode())

        def fetch(url):
            if url.endswith('Packages.gz'):
                return index
            if any(url.endswith('/' + p['Filename']) for p in index_records):
                return ipk
            self.fail(f'Unexpected fetch: {url}')

        with patch.object(assembly, 'fetch', side_effect=fetch), \
                patch.object(assembly, 'COMMUNITY_FEED', ''):
            added = assembly.install_utils(root)
        return added, list(assembly.package_fields(status.read_text()))

    def test_feed_provider_satisfies_virtual_dependency_without_fake_record(self):
        with tempfile.TemporaryDirectory() as temp:
            added, records = self.install_fixture(
                Path(temp), [], 'libncursesw6 (= 1)',
                available_providers=[dict(Package='libncurses6', Version='1',
                                          Provides='libncursesw6')])
            self.assertEqual([p['Package'] for p in added], ['libncurses6', 'curl'])
            self.assertNotIn('libncursesw6', [p['Package'] for p in records])
            self.assertEqual(next(p for p in records if p['Package'] == 'curl')['Depends'],
                             'libncursesw6 (= 1)')

    def test_installed_firewall_provider_satisfies_virtual_dependency(self):
        for name in ('firewall', 'firewall4'):
            with self.subTest(provider=name), tempfile.TemporaryDirectory() as temp:
                provider = dict(Package=name, Version='1',
                                Provides='other-firewall, uci-firewall',
                                Status='install ok installed')
                added, records = self.install_fixture(Path(temp), [provider])
                self.assertEqual([p['Package'] for p in added], ['curl'])
                self.assertIn(provider, records)
                self.assertNotIn('uci-firewall', [p['Package'] for p in records])
                curl = next(p for p in records if p['Package'] == 'curl')
                self.assertEqual(curl['Depends'], 'uci-firewall')

    def test_virtual_dependency_requires_an_installed_provider(self):
        for providers in ([], [dict(Package='firewall', Version='1',
                                    Provides='uci-firewall',
                                    Status='deinstall ok config-files')]):
            with self.subTest(providers=providers), tempfile.TemporaryDirectory() as temp:
                with self.assertRaisesRegex(ValueError,
                        'Package not found in any feed: uci-firewall'):
                    self.install_fixture(Path(temp), providers)

    def test_unknown_dependency_still_fails(self):
        with tempfile.TemporaryDirectory() as temp:
            provider = dict(Package='firewall', Version='1',
                            Provides='uci-firewall', Status='install ok installed')
            with self.assertRaisesRegex(ValueError,
                    'Package not found in any feed: missing-helper'):
                self.install_fixture(Path(temp), [provider], 'missing-helper')

    def test_virtual_dependency_preserves_exact_version_check(self):
        with tempfile.TemporaryDirectory() as temp:
            provider = dict(Package='firewall', Version='1',
                            Provides='uci-firewall', Status='install ok installed')
            with self.assertRaisesRegex(ValueError,
                    'Version mismatch uci-firewall: 1 != 2'):
                self.install_fixture(Path(temp), [provider], 'uci-firewall (= 2)')

    def test_real_installed_package_takes_precedence_over_virtual_alias(self):
        with tempfile.TemporaryDirectory() as temp:
            providers = [
                dict(Package='firewall', Version='1', Provides='uci-firewall',
                     Status='install ok installed'),
                dict(Package='uci-firewall', Version='2', Status='install ok installed'),
            ]
            added, records = self.install_fixture(
                Path(temp), providers, 'uci-firewall (= 2)')
            self.assertEqual([p['Package'] for p in added], ['curl'])
            for provider in providers:
                self.assertIn(provider, records)


class RadioPackagingTests(unittest.TestCase):
    def test_radio_installed_tree_has_all_entrypoints_and_passive_boot(self):
        import json
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            assembly.install_wayne_radio(BASE, root)
            expected = [
                'etc/config/wayne-radio', 'etc/init.d/wayne-radio',
                'etc/init.d/wayne-radio-boot', 'usr/lib/wayne/wayne-radio-boot',
                'usr/lib/wayne/radio-lib.uc', 'usr/lib/wayne/wayne-radio.uc',
                'usr/lib/wayne/wayne-radio-status', 'usr/lib/wayne/wayne-radio-ctl',
                'usr/lib/wayne/wayne-radio-daemon',
            ]
            for rel in expected:
                self.assertEqual((root / rel).read_bytes(), (BASE / 'overlay-openwrt' / rel).read_bytes())
            self.assertEqual((root / 'etc/rc.d/S96wayne-radio').readlink(), Path('../init.d/wayne-radio'))
            self.assertEqual((root / 'etc/rc.d/S99wayne-radio-boot').readlink(), Path('../init.d/wayne-radio-boot'))
            self.assertIn("option reapply_boot '1'", (root / 'etc/config/wayne-radio').read_text())
            self.assertIn("option allow_changes '0'", (root / 'etc/config/wayne-radio').read_text())
            # The ACL, menu and view now ship inside luci-app-wayne-modemmanager.
            for rel in ('usr/share/rpcd/acl.d/luci-app-wayne-radio.json',
                        'usr/share/luci/menu.d/luci-app-wayne-radio.json',
                        'www/luci-static/resources/view/wayne-modem/radio.js'):
                self.assertFalse((root / rel).exists(), 'superseded radio UI asset shipped: ' + rel)
            for rel in ['etc/init.d/wayne-radio', 'etc/init.d/wayne-radio-boot',
                        'usr/lib/wayne/wayne-radio-boot', 'usr/lib/wayne/wayne-radio-status',
                        'usr/lib/wayne/wayne-radio-ctl', 'usr/lib/wayne/wayne-radio-daemon']:
                self.assertTrue((root / rel).stat().st_mode & 0o111)
                subprocess.run(['sh', '-n', str(root / rel)], check=True)


    def test_radio_preconnect_hook_follows_registration_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            proto = root / 'lib/netifd/proto/modemmanager.sh'
            proto.parent.mkdir(parents=True)
            original = ('#!/bin/sh\n'
                'echo default-mode\necho registered\n'
                '\t# setup connect args; APN mandatory (even if it may be empty)\n'
                'echo connected\n')
            proto.write_text(original)
            assembly.patch_radio_preconnect(root)
            once = proto.read_text()
            assembly.patch_radio_preconnect(root)
            self.assertEqual(proto.read_text(), once)
            helper = root / 'restore'
            helper.write_text('#!/bin/sh\necho restore-$1\nexit 1\n')
            helper.chmod(0o755)
            source = once.replace('/usr/lib/wayne/wayne-radio-boot', str(helper))
            proto.write_text(source)
            result = subprocess.run(['sh', str(proto)], text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.splitlines(), ['default-mode','registered','restore-preconnect','connected'])
            proto.write_text('unknown package revision')
            with self.assertRaisesRegex(ValueError, 'pre-connect contract'):
                assembly.patch_radio_preconnect(root)


    def test_boot_restore_dispatch_is_opt_in_and_supervised_without_respawn(self):
        service = BASE / 'overlay-openwrt/etc/init.d/wayne-radio-boot'
        harness = r"""
start() { :; }
boot() { start; }
. "$1"
config_load() { :; }
config_get_bool() { eval "$1=$ENABLED"; }
procd_open_instance() { :; }
procd_close_instance() { :; }
procd_set_param() { printf '%s\n' "$*"; }
if [ "$USE_PROCD" = 1 ]; then start() { start_service; }; fi
"$ACTION"
"""
        import os
        for action in ('boot', 'start'):
            for enabled in ('0', '1'):
                result = subprocess.run(['sh', '-c', harness, 'fixture', str(service)],
                    env=dict(os.environ, ENABLED=enabled, ACTION=action),
                    text=True, capture_output=True, timeout=5)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout, 'command /usr/lib/wayne/wayne-radio-boot\nstdout 1\nstderr 1\n' if enabled == '1' else '')

    def test_radio_boot_helper_retries_only_deferred_preconnect_results(self):
        import os
        import textwrap
        helper = BASE / 'overlay-openwrt/usr/lib/wayne/wayne-radio-boot'
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            bindir = root / 'bin'
            bindir.mkdir()
            scripts = {
                'uci': 'echo 1\n',
                'mmcli': 'echo "modem.generic.state : registered"\n',
                'ucode': '''
                    n=$(cat "$TEST_ROOT/count" 2>/dev/null || echo 0)
                    n=$((n + 1)); echo "$n" > "$TEST_ROOT/count"
                    if [ "$n" -lt 3 ]; then echo '{"retryable":true}';
                    else echo '{"ok":true,"applied":true}'; fi
                ''',
                'jsonfilter': '''
                    case "$*" in *retryable*)
                        grep -q '"retryable":true' && echo true;;
                    esac
                ''',
                'sleep': '''
                    flock -n "$TEST_ROOT/state/lock" true || exit 9
                    echo released >> "$TEST_ROOT/sleeps"
                ''',
                'logger': 'exit 0\n',
            }
            for name, source in scripts.items():
                script = bindir / name
                script.write_text('#!/bin/sh\n' + textwrap.dedent(source))
                script.chmod(0o755)
            source = helper.read_text().replace('/var/run/wayne-radio', str(root / 'state'))
            source = source.replace('/usr/bin/mmcli', str(bindir / 'mmcli'))
            source = source.replace('/usr/bin/ucode', str(bindir / 'ucode'))
            script = root / 'helper'
            script.write_text(source)
            result = subprocess.run(['sh', str(script), 'preconnect'],
                env=dict(os.environ, PATH=str(bindir) + ':' + os.environ['PATH'], TEST_ROOT=str(root)),
                capture_output=True, text=True, timeout=5)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual((root / 'count').read_text().strip(), '3')
            self.assertEqual((root / 'sleeps').read_text().splitlines(), ['released', 'released'])
            # A failed or uncertain setter is terminal: it must never be replayed.
            (root / 'count').unlink()
            (bindir / 'ucode').write_text('#!/bin/sh\necho called >> "$TEST_ROOT/count"\necho \'{"ok":false,"may_have_changed":true}\'\n')
            result = subprocess.run(['sh', str(script), 'preconnect'],
                env=dict(os.environ, PATH=str(bindir) + ':' + os.environ['PATH'], TEST_ROOT=str(root)),
                capture_output=True, text=True, timeout=5)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual((root / 'count').read_text().splitlines(), ['called'])
            # A RAT which never settles cannot block the native connect forever.
            (root / 'count').unlink()
            (bindir / 'ucode').write_text('#!/bin/sh\necho called >> "$TEST_ROOT/count"\necho \'{"retryable":true}\'\n')
            result = subprocess.run(['sh', str(script), 'preconnect'],
                env=dict(os.environ, PATH=str(bindir) + ':' + os.environ['PATH'], TEST_ROOT=str(root)),
                capture_output=True, text=True, timeout=5)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(len((root / 'count').read_text().splitlines()), 90)

    def test_radio_boot_helper_uses_busybox_compatible_flock(self):
        """BusyBox flock has no -w; the restore must not die on a usage error."""
        import re
        helper = BASE / 'overlay-openwrt/usr/lib/wayne/wayne-radio-boot'
        result = subprocess.run(['sh', '-n', str(helper)], capture_output=True, text=True, timeout=5)
        self.assertEqual(result.returncode, 0, result.stderr)
        text = helper.read_text()
        for match in re.finditer(r'\bflock\s+(-\S+)', text):
            self.assertNotIn(
                '-w', match.group(1),
                'flock -w is unsupported by BusyBox; use flock -n with a poll loop')


if __name__ == '__main__':
    unittest.main()
