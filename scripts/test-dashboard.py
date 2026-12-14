#!/usr/bin/env python3
"""Home include packaging and real ucode backend fixtures (UCODE optional)."""
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

BASE = Path(__file__).resolve().parents[1]
OVERLAY = BASE / 'overlay-openwrt'
spec = importlib.util.spec_from_file_location('assembly', BASE / 'scripts/assemble-2410.py')
assert spec is not None and spec.loader is not None
assembly = importlib.util.module_from_spec(spec)
spec.loader.exec_module(assembly)


class DashboardPackaging(unittest.TestCase):
    def test_dashboard_is_on_existing_home_and_installed_byte_exact(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            assembly.install_wayne_dashboard(BASE, root)
            expected = [
                'usr/libexec/rpcd/wayne.dashboard', 'usr/lib/wayne/dashboard.uc',
                'usr/share/rpcd/acl.d/luci-app-wayne-dashboard.json',
                'www/luci-static/resources/view/status/include/10_system.js',
                'etc/uci-defaults/99-wayne-dashboard',
            ]
            for rel in expected:
                self.assertEqual((root / rel).read_bytes(), (OVERLAY / rel).read_bytes())
            for rel in [expected[0], expected[-1]]:
                self.assertTrue((root / rel).stat().st_mode & 0o111)
                subprocess.run(['sh', '-n', str(root / rel)], check=True)
            self.assertFalse((root / 'usr/share/luci/menu.d').exists(), 'not a separate menu page')
            self.assertFalse((root / 'www/luci-static/resources/view/status/include/00_wayne.js').exists(),
                             'Pocket Modem Overview include must not be shipped')

    def test_dedicated_modem_menu_and_sms_are_installed_after_packages(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            assembly.install_wayne_modem_menu(BASE, root)
            menus = {}
            for path in (root / 'usr/share/luci/menu.d').glob('*.json'):
                menus.update(json.loads(path.read_text()))
            self.assertEqual(menus['admin/modem']['action']['type'], 'firstchild')
            # The merged app (luci-app-wayne-modemmanager) ships the group's only
            # page from the wayne feed; this repo contributes the parent and SMS.
            top = {k for k in menus if k.count('/') <= 2}
            self.assertEqual(sorted(top), ['admin/modem', 'admin/modem/luci-app-sms-manager'])
            sms = menus['admin/modem/luci-app-sms-manager']
            self.assertEqual(sms['title'], 'SMS Manager')
            self.assertTrue(sms['depends']['acl'])
            for stale in ('admin/modem/dashboard', 'admin/modem/wayne-modem',
                          'admin/modem/wayne-radio'):
                self.assertNotIn(stale, menus, 'superseded menu entry: ' + stale)
            # Hostname-derived title generator is staged with the menu.
            for rel in ('usr/lib/wayne/wayne-menu-title.uc',
                        'etc/init.d/wayne-menu-title',
                        'etc/uci-defaults/99-wayne-menu-title',
                        'etc/hotplug.d/uci/11-wayne-menu-title'):
                self.assertTrue((root / rel).is_file(), rel)
            self.assertEqual((root / 'etc/rc.d/S95wayne-menu-title').readlink(),
                             Path('../init.d/wayne-menu-title'))
            self.assertEqual((root / 'etc/rc.d/K10wayne-menu-title').readlink(),
                             Path('../init.d/wayne-menu-title'))
            self.assertFalse(any(path.startswith('admin/network/wayne-') for path in menus))
            sms = menus['admin/modem/luci-app-sms-manager']
            self.assertEqual(sms['depends']['uci'], {'sms_manager': True})
            self.assertIn('admin/modem/luci-app-sms-manager/sms_manager_readsms', menus)
        source = (BASE / 'scripts/assemble-2410.py').read_text()
        self.assertGreater(source.index('    install_wayne_modem_menu(repo, root)'),
                           source.index('    install_wayne_dashboard(repo, root)'))

    def test_acl_is_method_scoped_without_generic_exec_or_uci(self):
        acl = json.loads((OVERLAY / 'usr/share/rpcd/acl.d/luci-app-wayne-dashboard.json').read_text())
        grant = acl['luci-app-wayne-dashboard']
        self.assertEqual(grant['read'], {'ubus': {'wayne.dashboard': ['status', 'metrics', 'signal']}})
        self.assertEqual(grant['write'], {'ubus': {'wayne.dashboard': ['control']}})
        advertised = subprocess.check_output(['sh', str(OVERLAY / 'usr/libexec/rpcd/wayne.dashboard'), 'list'], text=True)
        self.assertEqual(set(json.loads(advertised)), {'status', 'metrics', 'signal', 'control'})

    def test_theme_mediaurlbase_is_wired_into_rom(self):
        source = (BASE / 'scripts/assemble-2410.py').read_text()
        self.assertIn('    install_wayne_dashboard(repo, root)', source)
        self.assertIn("luci.main.mediaurlbase='/luci-static/shadcn'", (OVERLAY / 'etc/uci-defaults/99-wayne-dashboard').read_text())

    def test_airplane_backend_never_touches_wifi(self):
        source = (OVERLAY / 'usr/lib/wayne/dashboard.uc').read_text()
        body = source[source.index('function airplane('):source.index('function sim_port(')]
        self.assertNotIn('set_wifi(', body, 'airplane mode must not bring a Wi-Fi radio up or down')
        self.assertNotIn('radios: []', body, 'restore file must not carry Wi-Fi radios to re-enable')
        self.assertIn("index(['bluetooth', 'data'], p.action)", source,
                      'Wi-Fi must stay controllable while airplane mode is on')
        self.assertIn('w.enabled === true', source,
                      'airplane verification must require the Wi-Fi radio to be observed up')

    def test_no_ui_copy_promises_wifi_turns_off_with_airplane(self):
        views = OVERLAY / 'www/luci-static/resources/view'
        offenders = []
        for path in views.rglob('*.js'):
            for number, line in enumerate(path.read_text().splitlines(), 1):
                if 'airplane' not in line.lower():
                    continue
                if 'Wi-Fi and Bluetooth' in line or re.search(r"Wi-Fi[^'\"]*turn(s|ed)? off", line):
                    offenders.append(f'{path.relative_to(OVERLAY)}:{number}: {line.strip()}')
        self.assertEqual(offenders, [], 'airplane copy must not promise that Wi-Fi turns off')
        # The modem page that carries the prompt now ships in the wayne feed
        # package; this repo owns the backend that must keep Wi-Fi up.
        backend = (OVERLAY / 'usr/lib/wayne/dashboard.uc').read_text()
        self.assertIn('Wi-Fi is never switched off here', backend)
        self.assertIn('wifi: false', backend,
                      'airplane restore state must record that Wi-Fi was never touched')

    @unittest.skipUnless(os.environ.get('UCODE') or shutil.which('ucode'), 'native ucode not installed; run --emit-ucode fixtures on device')
    def test_real_ucode_backend(self):
        with tempfile.TemporaryDirectory() as temp:
            script = Path(temp) / 'dashboard-tests.uc'
            script.write_text(backend_fixture())
            subprocess.run([os.environ.get('UCODE', 'ucode'), str(script)], check=True)


def backend_fixture():
    source = (OVERLAY / 'usr/lib/wayne/dashboard.uc').read_text()
    definitions = '\n'.join(line for line in source.split('let output;')[0].splitlines() if not line.startswith('import ') and not line.startswith('#!'))
    # Substitute only imports and entry point. All production functions execute
    # unchanged on the native ucode runtime, against isolated fake hardware.
    library = (OVERLAY / 'usr/lib/wayne/radio-lib.uc').read_text().replace('export ', '')
    return (BASE / 'scripts/fixtures/dashboard-prelude.uc').read_text() + '\n' + library + '\n' + definitions + '\n' + (BASE / 'scripts/fixtures/dashboard-assertions.uc').read_text()


if __name__ == '__main__':
    import sys
    if sys.argv[1:] == ['--emit-ucode']:
        print(backend_fixture())
    else:
        unittest.main()
