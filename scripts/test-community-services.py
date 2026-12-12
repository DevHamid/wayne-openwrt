#!/usr/bin/env python3
"""Offline contracts for optional AdGuard setup and the packaged Docker engine."""
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

BASE = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('assembly', BASE / 'scripts/assemble-2410.py')
assert spec is not None and spec.loader is not None
a = importlib.util.module_from_spec(spec)
spec.loader.exec_module(a)


class CommunityServicesTests(unittest.TestCase):
    def test_both_release_lanes_stage_services_after_packages(self):
        for file in ('assemble-2410.py', 'assemble-2512.py'):
            spec = importlib.util.spec_from_file_location('lane', BASE / 'scripts' / file)
            assert spec is not None and spec.loader is not None
            lane = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(lane)
            shared = getattr(lane, 'a', lane)
            with self.subTest(assembler=file), tempfile.TemporaryDirectory() as td:
                root = Path(td)
                shared.install_wayne_community_services(BASE, root)
                self.assertTrue((root / 'etc/init.d/adguardhome').stat().st_mode & 0o111)
                self.assertTrue((root / 'etc/uci-defaults/98-wayne-dockerd').is_file())
                self.assertEqual((root / 'etc/rc.d/S99dockerd').readlink(), Path('../init.d/dockerd'))
                self.assertIn("enabled '0'", (root / 'etc/config/adguardhome').read_text())
        source = (BASE / 'scripts/assemble-2410.py').read_text()
        self.assertGreater(source.index('    install_wayne_community_services(repo, root)'),
                           source.index('    packages += install_utils(root)'))

    def test_adguard_command_is_unprivileged_without_unsupported_jail_caps(self):
        init = BASE / 'overlay-openwrt/etc/init.d/adguardhome'
        self.assertTrue(init.exists(), 'missing vendor-kernel-safe init')
        fixture = r'''
config_load() { :; }
config_get() {
    if [ "$1" = config_file ]; then eval "$1=\"$AGH_TEST_CONFIG\"";
    else eval "$1=\"$4\""; fi
}
config_get_bool() { eval "$1=${AGH_TEST_ENABLED:-1}"; }
mkdir() { :; }
chown() { :; }
procd_open_instance() { :; }
procd_close_instance() { :; }
procd_set_param() { printf '%s\n' "$*"; }
procd_append_param() { printf '%s\n' "$*"; }
. "$1"
start_service
'''
        import os
        with tempfile.TemporaryDirectory() as td:
            config = Path(td) / 'adguardhome.yaml'
            env = dict(os.environ, AGH_TEST_CONFIG=str(config))
            def invoke():
                return subprocess.run(['sh', '-c', fixture, 'fixture', str(init)], text=True,
                                      capture_output=True, check=True, env=env).stdout
            output = invoke()
            self.assertIn('user root', output)
            self.assertIn('--config ' + str(config), output)
            self.assertNotIn('capabilities', output)
            config.write_text('schema_version: 33\n')
            self.assertIn('user adguardhome', invoke())
            env['AGH_TEST_ENABLED'] = '0'
            self.assertEqual(invoke(), '')
        self.assertNotIn('procd_add_jail', init.read_text())

    def test_rootfs_gate_rejects_missing_packaged_docker_init(self):
        spec = importlib.util.spec_from_file_location('gate', BASE / 'scripts/check-router-rootfs.py')
        assert spec is not None and spec.loader is not None
        gate = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(gate)
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            a.install_wayne_community_services(BASE, root)
            for rel in ('etc/init.d/dockerd', 'usr/bin/dockerd', 'usr/bin/AdGuardHome'):
                path = root / rel
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text('#!/bin/sh\n')
                path.chmod(0o755)
            gate.check_community_services(root)
            (root / 'etc/init.d/dockerd').unlink()
            with self.assertRaisesRegex(AssertionError, 'Missing packaged service'):
                gate.check_community_services(root)

    def test_ui_explains_safe_dns_and_offers_intentional_start(self):
        view = (BASE / 'overlay-openwrt/www/luci-static/resources/view/wayne-modem/adguardhome.js').read_text()
        self.assertIn('5353', view)
        self.assertIn('dnsmasq', view)
        self.assertIn('/usr/lib/wayne/wayne-adguardhome', view)
        acl = json.loads((BASE / 'overlay-openwrt/usr/share/rpcd/acl.d/luci-app-wayne-adguardhome.json').read_text())
        self.assertIn('/usr/lib/wayne/wayne-adguardhome start',
                      acl['luci-app-wayne-adguardhome']['write']['file'])


if __name__ == '__main__':
    unittest.main()
