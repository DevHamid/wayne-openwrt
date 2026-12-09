#!/usr/bin/env python3
"""Home include packaging and real ucode backend fixtures (UCODE optional)."""
import importlib.util
import json
import os
from pathlib import Path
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
                'www/luci-static/resources/view/status/include/00_wayne.js',
                'www/luci-static/resources/view/status/include/10_system.js',
                'www/luci-static/resources/view/wayne-modem/dashboard.css',
                'etc/uci-defaults/99-wayne-dashboard',
            ]
            for rel in expected:
                self.assertEqual((root / rel).read_bytes(), (OVERLAY / rel).read_bytes())
            for rel in [expected[0], expected[-1]]:
                self.assertTrue((root / rel).stat().st_mode & 0o111)
                subprocess.run(['sh', '-n', str(root / rel)], check=True)
            self.assertFalse((root / 'usr/share/luci/menu.d').exists(), 'not a separate menu page')

    def test_acl_is_method_scoped_without_generic_exec_or_uci(self):
        acl = json.loads((OVERLAY / 'usr/share/rpcd/acl.d/luci-app-wayne-dashboard.json').read_text())
        grant = acl['luci-app-wayne-dashboard']
        self.assertEqual(grant['read'], {'ubus': {'wayne.dashboard': ['status', 'metrics', 'signal']}})
        self.assertEqual(grant['write'], {'ubus': {'wayne.dashboard': ['control']}})
        advertised = subprocess.check_output(['sh', str(OVERLAY / 'usr/libexec/rpcd/wayne.dashboard'), 'list'], text=True)
        self.assertEqual(set(json.loads(advertised)), {'status', 'metrics', 'signal', 'control'})

    def test_runtime_and_theme_are_wired_into_rom(self):
        source = (BASE / 'scripts/assemble-2410.py').read_text()
        self.assertIn('    install_wayne_dashboard(repo, root)', source)
        self.assertIn("luci.main.mediaurlbase='/luci-static/shadcn'", (OVERLAY / 'etc/uci-defaults/99-wayne-dashboard').read_text())
        ui = (OVERLAY / 'www/luci-static/resources/view/status/include/00_wayne.js').read_text()
        self.assertNotIn('innerHTML', ui)
        self.assertNotIn('setInterval', ui)
        for panel in ['CPU temperature', 'GPU temperature', 'RAM temperature', 'Mobile data traffic', 'Mobile network throughput', 'Wi-Fi throughput', 'Storage used']:
            self.assertIn(panel, ui, f'missing requested live dashboard panel: {panel}')
        for panel in ['GPU temperature', 'RAM temperature', 'GPU clock']:
            self.assertIn(panel, (OVERLAY / 'www/luci-static/resources/view/status/include/10_system.js').read_text())
        backend = (OVERLAY / 'usr/lib/wayne/dashboard.uc').read_text()
        self.assertIn('gpu: { temperature_c: gpuThermal.temperature_c', backend)
        self.assertIn('temperature_c: ramThermal.temperature_c', backend)
        self.assertIn('graphs: { network:', backend)
        self.assertIn("'MI 6X / wayne / Qualcomm Snapdragon 660'", backend)

    def test_responsive_graphics_and_offline_fixture(self):
        ui = (OVERLAY / 'www/luci-static/resources/view/status/include/00_wayne.js').read_text()
        self.assertIn("viewBox: '0 0 300 80'", ui)
        self.assertNotIn("width: '300'", ui)
        css = (OVERLAY / 'www/luci-static/resources/view/wayne-modem/dashboard.css').read_text()
        self.assertIn('--wayne-padding: clamp(', css)
        self.assertIn('--wayne-chart-height: clamp(', css)
        self.assertIn('max-width: 100%', css)
        self.assertNotIn('overflow: hidden', css, 'reflow content rather than clipping it')
        fixture_spec = importlib.util.spec_from_file_location('layout_fixture', BASE / 'scripts/dashboard-layout-fixture.py')
        assert fixture_spec is not None and fixture_spec.loader is not None
        fixture = importlib.util.module_from_spec(fixture_spec)
        fixture_spec.loader.exec_module(fixture)
        html = fixture.fixture_html()
        self.assertIn(json.dumps(ui), html, 'render production JS, not a duplicate mock layout')
        self.assertIn(css, html)
        self.assertIn('Offline fixture forbids RPC', html)

    def test_dashboard_ui_behaviors(self):
        subprocess.run(['node', str(BASE / 'scripts/test-dashboard-ui.cjs')], check=True)

    @unittest.skipUnless(os.environ.get('UCODE') or shutil.which('ucode'), 'native ucode not installed; backend fixture also runs under CI ARM64 emulation')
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
