#!/usr/bin/env python3
"""Offline discovery gates must reject installed-but-unreachable LuCI apps."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location('apps', Path(__file__).with_name('check-luci-apps.py'))
assert spec is not None and spec.loader is not None
apps = importlib.util.module_from_spec(spec)
spec.loader.exec_module(apps)


class AppDiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.put('usr/lib/opkg/status', '\n\n'.join(
            f'Package: {name}\nStatus: install ok installed' for name in apps.PACKAGES))
        actions = {
            'admin/services/adguardhome': {'type': 'view', 'path': 'wayne-modem/adguardhome'},
            'admin/network/guest-wifi': {'type': 'view', 'path': 'guest-wifi/wifi'},
            'admin/services/istore': {'type': 'alias', 'path': 'admin/store/pages'},
            'admin/system/advanced': {'type': 'cbi', 'path': 'advanced'},
            'admin/system/fileassistant': {'type': 'template', 'path': 'fileassistant'},
            'admin/vpn/tailscale': {'type': 'view', 'path': 'tailscale'},
            'admin/services/mini-diskmanager': {'type': 'firstchild'},
        }
        self.menus = {route: {'action': action, 'depends': {'acl': ['test-app']}}
                      for route, action in actions.items()}
        self.menus['admin/services/mini-diskmanager']['depends']['uci'] = {'fstab': True}
        self.menus['admin/services/mini-diskmanager/minidiskmanager'] = {
            'action': {'type': 'view', 'path': 'minidiskmanager'},
            'depends': {'acl': ['test-app']}}
        targets = {
            'www/luci-static/resources/view/wayne-modem/adguardhome.js',
            'www/luci-static/resources/view/guest-wifi/wifi.js',
            'usr/lib/lua/luci/model/cbi/advanced.lua',
            'usr/lib/lua/luci/view/fileassistant.htm',
            'www/luci-static/resources/view/tailscale.js',
            'www/luci-static/resources/view/minidiskmanager.js',
        }
        for target in targets:
            self.put(target, 'fixture payload')
        self.put('etc/config/fstab', "config global 'automount'\\n")
        self.put('etc/config/wireless', "config wifi-device 'radio0'\\n")
        self.put('usr/lib/lua/luci/controller/store.lua', 'function index() end')
        self.put('usr/lib/lua/luci/controller/dockerman.lua', 'function index() end')
        self.put('usr/lib/lua/luci/ucodebridge.lua', 'fixture bridge')
        self.put('usr/share/rpcd/acl.d/apps.json', json.dumps({
            'test-app': {'read': {'uci': ['test']}},
            'luci-app-dockerman': {'read': {'uci': ['dockerd']}}}))
        self.save_menus()

    def put(self, name, data):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(data)
        return path

    def save_menus(self):
        self.put('usr/share/luci/menu.d/apps.json', json.dumps(self.menus))

    def check(self):
        with contextlib.redirect_stdout(io.StringIO()):
            apps.check(self.root)

    def test_complete_payload_is_discoverable(self):
        self.check()

    def test_installed_status_does_not_replace_a_view_payload(self):
        (self.root / 'www/luci-static/resources/view/guest-wifi/wifi.js').unlink()
        with self.assertRaisesRegex(ValueError, 'Undiscoverable menu admin/network/guest-wifi'):
            self.check()

    def test_missing_menu_registration_is_rejected(self):
        del self.menus['admin/services/istore']
        self.save_menus()
        with self.assertRaisesRegex(ValueError, 'Missing menu admin/services/istore'):
            self.check()

    def test_menu_acl_group_must_be_installed(self):
        self.menus['admin/network/guest-wifi']['depends']['acl'] = ['missing-app-acl']
        self.save_menus()
        with self.assertRaisesRegex(ValueError, 'Undiscoverable menu admin/network/guest-wifi'):
            self.check()

    def test_firstchild_menu_needs_a_discoverable_child(self):
        del self.menus['admin/services/mini-diskmanager/minidiskmanager']
        self.save_menus()
        with self.assertRaisesRegex(ValueError, 'Undiscoverable menu admin/services/mini-diskmanager'):
            self.check()

    def test_menu_uci_dependency_must_exist(self):
        (self.root / 'etc/config/fstab').unlink()
        with self.assertRaisesRegex(ValueError, 'Undiscoverable menu admin/services/mini-diskmanager'):
            self.check()

    def test_declared_menu_with_unsatisfied_file_dependency_is_not_visible(self):
        self.menus['admin/services/istore']['depends']['fs'] = {'/missing/store.lua': 'file'}
        self.save_menus()
        with self.assertRaisesRegex(ValueError, 'Undiscoverable menu admin/services/istore'):
            self.check()

    def test_legacy_controller_requires_its_acl(self):
        self.put('usr/share/rpcd/acl.d/apps.json', json.dumps({'test-app': {'read': {'uci': ['test']}}}))
        with self.assertRaisesRegex(ValueError, 'no ACL access group'):
            self.check()

    def test_legacy_controller_requires_lua_bridge(self):
        (self.root / 'usr/lib/lua/luci/ucodebridge.lua').unlink()
        with self.assertRaisesRegex(ValueError, 'LuCI bridge'):
            self.check()


if __name__ == '__main__':
    unittest.main()
