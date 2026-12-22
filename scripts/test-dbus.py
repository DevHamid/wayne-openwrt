#!/usr/bin/env python3
"""Offline dbus init/packaging regressions; not target procd or hardware proof."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
import time
import unittest

BASE = Path(__file__).resolve().parents[1]


def module(name, file):
    spec = importlib.util.spec_from_file_location(name, BASE / 'scripts' / file)
    assert spec is not None and spec.loader is not None
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


class DbusTests(unittest.TestCase):
    def test_both_assemblers_override_package_init_after_package_install(self):
        for file in ('assemble-2410.py', 'assemble-2512.py'):
            assembly = module('assembly', file)
            shared = getattr(assembly, 'a', assembly)
            self.assertTrue(hasattr(shared, 'install_wayne_dbus'), 'missing persistent dbus override')
            with tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                target = root / 'etc/init.d/dbus'
                target.parent.mkdir(parents=True)
                target.write_text('stock jailed init')
                shared.install_wayne_dbus(BASE, root)
                self.assertEqual(target.read_bytes(), (BASE / 'overlay-openwrt/etc/init.d/dbus').read_bytes())
                self.assertEqual(target.stat().st_mode & 0o777, 0o755)
            source = (BASE / 'scripts/assemble-2410.py').read_text()
            self.assertGreater(source.index('    install_wayne_dbus(repo, root)'),
                               source.index('    packages += install_modem(root)'))

    def test_boot_and_start_register_unjailed_system_bus(self):
        init = BASE / 'overlay-openwrt/etc/init.d/dbus'
        self.assertTrue(init.is_file(), 'missing persistent dbus init')
        source = init.read_text()
        harness = '''
start() { [ "$USE_PROCD" = 1 ] && start_service; }
boot() { start; }
mkdir() { :; }
chown() { :; }
procd_open_instance() { :; }
procd_set_param() { printf '%s\\n' "$*"; }
procd_append_param() { printf '%s\\n' "$*"; }
procd_add_jail() { echo JAIL_REQUESTED; }
procd_close_instance() { :; }
'''
        # Force the old optional jail branch to be available in the fixture.
        source = source.replace('[ -x /sbin/ujail -a -e /etc/capabilities/dbus.json ]', '[ 1 = 1 ]')
        source = source.replace('/usr/bin/dbus-uuidgen', '/nonexistent/uuidgen')
        for action in ('boot', 'start'):
            result = subprocess.run(['sh', '-c', harness + source + '\n' + action],
                                    capture_output=True, text=True, check=True)
            self.assertIn('command /usr/bin/dbus-daemon', result.stdout)
            self.assertIn('--system', result.stdout)
            self.assertIn('--nofork', result.stdout)
            for forbidden in ('JAIL_REQUESTED', '--nopidfile', 'capabilities ', 'user ', 'group '):
                self.assertNotIn(forbidden, result.stdout)

    def test_rootfs_gate_rejects_stock_init_and_missing_menu_parent(self):
        checker = module('checker', 'check-router-rootfs.py')
        assembly = module('assembly', 'assemble-2410.py')
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for path in ('usr/bin', 'etc/rc.d', 'usr/share/luci/menu.d'):
                (root / path).mkdir(parents=True)
            assembly.install_wayne_dbus(BASE, root)
            migration = 'etc/uci-defaults/11-wayne-radio-bootstrap'
            assembly.copy(BASE, root, 'overlay-openwrt/' + migration, migration)
            (root / 'usr/bin/dbus-daemon').touch()
            (root / 'etc/rc.d/S60dbus').symlink_to('../init.d/dbus')
            for rel in ('usr/share/luci/menu.d/luci-proto-modemmanager.json',
                        'www/luci-static/resources/view/modemmanager/status.js',
                        'usr/lib/wayne/wayne-modem-status.sh',
                        'usr/lib/wayne/wayne-modem-ctl.sh'):
                assembly.copy(BASE, root, 'overlay-openwrt/' + rel, rel, False)
            # The merged app is installed from the wayne feed, so stage what the
            # package would drop on disk: its menu.d, its ACL and its three views.
            menu = {'admin/modem/wayne': {
                        'title': 'Wayne Modem Manager', 'order': 5,
                        'action': {'type': 'alias', 'path': 'admin/modem/wayne/dashboard'},
                        'depends': {'acl': ['luci-app-wayne-modemmanager']}}}
            # One page: the tab strip is in-app, so the menu ships only the
            # dashboard view (check-router-rootfs.py refuses the old tab nodes).
            for tab, path, order in (('dashboard', 'wayne/dashboard', 10),):
                menu['admin/modem/wayne/' + tab] = {
                    'title': tab.title(), 'order': order,
                    'action': {'type': 'view', 'path': path},
                    'depends': {'acl': ['luci-app-wayne-modemmanager']}}
                view = root / ('www/luci-static/resources/view/' + path + '.js')
                view.parent.mkdir(parents=True, exist_ok=True)
                view.write_text('// view\n')
            (root / 'usr/share/luci/menu.d/luci-app-wayne-modemmanager.json').write_text(
                json.dumps(menu, indent='\t'))
            acl = {'luci-app-wayne-modemmanager': {
                'description': 'Wayne modem manager',
                'read': {'file': {'/usr/lib/wayne/wayne-modem-status.sh': ['exec']}},
                'write': {'file': {'/usr/lib/wayne/wayne-modem-ctl.sh': ['exec']}}}}
            (root / 'usr/share/rpcd/acl.d').mkdir(parents=True)
            (root / 'usr/share/rpcd/acl.d/luci-app-wayne-modemmanager.json').write_text(
                json.dumps(acl, indent=2))
            assembly.install_wayne_modem_menu(BASE, root)
            parent = root / 'usr/share/luci/menu.d/wayne-modem-section.json'
            parent.unlink()
            with self.assertRaisesRegex(AssertionError, 'parent missing'):
                checker.check_modem_services(root)
            assembly.copy(BASE, root, 'overlay-openwrt/usr/share/luci/menu.d/wayne-modem-section.json',
                          'usr/share/luci/menu.d/wayne-modem-section.json', False)
            checker.check_modem_services(root)
            cellular = root / 'www/luci-static/resources/view/modemmanager/status.js'
            saved = cellular.read_bytes()
            cellular.write_text('stock modem-dependent view')
            with self.assertRaisesRegex(AssertionError, 'resilient Cellular Network view not shipped'):
                checker.check_modem_services(root)
            cellular.write_bytes(saved)
            (root / 'etc/init.d/dbus').write_text('stock jailed init')
            with self.assertRaisesRegex(AssertionError, 'no-jail override not shipped'):
                checker.check_modem_services(root)

    def test_registered_command_opens_real_bus_socket(self):
        daemon = os.environ.get('WAYNE_TEST_DBUS') or shutil.which('dbus-daemon')
        if not daemon:
            self.skipTest('set WAYNE_TEST_DBUS for real daemon socket test')
        init = BASE / 'overlay-openwrt/etc/init.d/dbus'
        self.assertTrue(init.is_file(), 'missing persistent dbus init')
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            address = root / 'system_bus_socket'
            config = root / 'system.conf'
            config.write_text('<busconfig><type>system</type><listen>unix:path=' + str(address) +
                              '</listen><auth>EXTERNAL</auth><policy context="default">'
                              '<allow user="*"/><allow own="*"/><allow send_destination="*"/>'
                              '</policy></busconfig>')
            harness = '''
mkdir() { :; }
chown() { :; }
procd_open_instance() { :; }
procd_set_param() { if [ "$1" = command ]; then shift; printf '%s\\n' "$@" > "$COMMAND"; fi; }
procd_append_param() { if [ "$1" = command ]; then shift; printf '%s\\n' "$@" >> "$COMMAND"; fi; }
procd_close_instance() { :; }
'''
            source = init.read_text().replace('/usr/bin/dbus-uuidgen', '/nonexistent/uuidgen')
            command_file = root / 'command'
            subprocess.run(['sh', '-c', harness + source + '\nstart_service'],
                           env=dict(os.environ, COMMAND=str(command_file)), check=True)
            command = command_file.read_text().splitlines()
            self.assertEqual(command[0], '/usr/bin/dbus-daemon')
            command[0] = daemon
            command[command.index('--system')] = '--config-file=' + str(config)
            process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            try:
                deadline = time.monotonic() + 5
                while not address.exists() and process.poll() is None and time.monotonic() < deadline:
                    time.sleep(0.05)
                self.assertIsNone(process.poll(), 'registered dbus command exited')
                with socket.socket(socket.AF_UNIX) as bus:
                    bus.settimeout(2)
                    bus.connect(str(address))
                    bus.sendall(b'\0AUTH EXTERNAL ' + str(os.getuid()).encode().hex().encode() + b'\r\n')
                    self.assertTrue(bus.recv(256).startswith(b'OK '))
            finally:
                process.terminate()
                process.communicate(timeout=5)


if __name__ == '__main__':
    unittest.main()
