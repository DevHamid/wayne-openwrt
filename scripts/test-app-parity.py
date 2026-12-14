#!/usr/bin/env python3
"""Offline regressions for cross-release app inclusion and real payload gates."""
import importlib.util
import io
import json
from pathlib import Path
import tarfile
import tempfile
import unittest

HERE = Path(__file__).resolve().parent


def load(name):
    spec = importlib.util.spec_from_file_location(name, HERE / (name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ParityTests(unittest.TestCase):
    def test_port_rejects_native_code_even_with_all_architecture(self):
        port = load('build-community-apk')
        with tempfile.TemporaryDirectory() as temp:
            archive = io.BytesIO()
            with tarfile.open(fileobj=archive, mode='w:gz') as tar:
                item = tarfile.TarInfo('./usr/bin/not-noarch')
                payload = b'\x7fELF' + bytes(32)
                item.size = len(payload)
                tar.addfile(item, io.BytesIO(payload))
            with self.assertRaisesRegex(ValueError, 'native code'):
                port.unpack_data(archive.getvalue(), Path(temp))

    def test_25_requests_every_user_facing_app_from_the_24_lane(self):
        gate = load('check-app-parity')
        assembly = load('assemble-2512')
        requested_25 = {assembly.dep_name(value) for value in assembly.REQUESTED}
        requested_25.add('luci-app-sms-manager')  # locally built native APK
        # The merged modem app is installed the same way: fetched by pinned
        # commit+checksum from the feed and added as a local APK, so it never
        # appears in REQUESTED (which only names repo-resolved packages).
        requested_25.add(assembly.WAYNE_APP_NAME)
        self.assertEqual(gate.requested_24() - requested_25, set())
        self.assertEqual(assembly.OMITTED, [])

    def test_five_community_apps_have_checksum_pinned_noarch_ports(self):
        assembly = load('assemble-2512')
        manifest = assembly.COMMUNITY_PACKAGES
        apps = {package['name']: package for package in manifest
                if package['name'].startswith('luci-app-')}
        expected = {'luci-app-advanced', 'luci-app-guest-wifi',
                    'luci-app-mini-diskmanager', 'luci-app-store',
                    'luci-app-tailscale-community'}
        self.assertTrue(expected <= apps.keys())
        for name in expected:
            package = apps[name]
            self.assertRegex(package['source_sha256'], r'^[0-9a-f]{64}$')
            self.assertRegex(package.get('sha256', ''), r'^[0-9a-f]{64}$')
            self.assertTrue((assembly.COMMUNITY_MANIFEST.parent / 'noarch' /
                             package['file']).is_file(), name)
        self.assertNotIn('luci-app-tailscale-community', assembly.OMITTED)

    def test_source_addition_is_detected_without_updating_snapshot(self):
        gate = load('check-app-parity')
        source = "def install_utils(root):\n requested = ['luci-app-new-feature']\n"
        self.assertEqual(gate.requested_24(source), {'luci-app-new-feature'})

    def test_gate_does_not_accept_menu_without_payload_or_package(self):
        gate = load('check-app-parity')
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            path = root / 'usr/share/luci/menu.d/placeholder.json'
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps({'admin/services/example': {
                'action': {'type': 'view', 'path': 'example'},
                'depends': {'acl': ['example']}}}))
            with self.assertRaisesRegex(ValueError, 'Missing installed apps'):
                gate.check(root, packages={'luci-app-example'}, routes={'admin/services/example'})
            db = root / 'lib/apk/db/installed'
            db.parent.mkdir(parents=True)
            db.write_text('P:luci-app-example\nV:1-r1\nA:noarch\n\n')
            with self.assertRaisesRegex(ValueError, 'Missing read ACL'):
                gate.check(root, packages={'luci-app-example'}, routes={'admin/services/example'})
            acl = root / 'usr/share/rpcd/acl.d/example.json'
            acl.parent.mkdir(parents=True)
            acl.write_text(json.dumps({'example': {'read': {'uci': ['example']}}}))
            with self.assertRaisesRegex(ValueError, 'Missing view'):
                gate.check(root, packages={'luci-app-example'}, routes={'admin/services/example'})
            view = root / 'www/luci-static/resources/view/example.js'
            view.parent.mkdir(parents=True)
            view.write_text('return {};')
            with self.assertRaisesRegex(ValueError, 'Missing parent'):
                gate.check(root, packages={'luci-app-example'}, routes={'admin/services/example'})
            path.write_text(json.dumps({'admin': {}, 'admin/services': {},
                'admin/services/example': {'action': {'type': 'view', 'path': 'example'},
                    'depends': {'acl': ['example']}}}))
            gate.check(root, packages={'luci-app-example'}, routes={'admin/services/example'})
            view.unlink()
            with self.assertRaisesRegex(ValueError, 'Missing view'):
                gate.check(root, packages={'luci-app-example'}, routes={'admin/services/example'})


if __name__ == '__main__':
    unittest.main()
