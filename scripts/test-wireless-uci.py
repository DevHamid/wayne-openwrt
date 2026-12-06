#!/usr/bin/env python3
"""Offline packaging and real-UCI tests; never connects to a device.

Set WAYNE_TEST_UCI to a native UCI executable for parser/defaults tests. The
fresh-flash policy is a secured, enabled AP on the shipped LAN bridge.
"""
import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

BASE = Path(__file__).resolve().parents[1]
WIRELESS = BASE / 'overlay-openwrt/etc/config/wireless'
DEFAULTS = BASE / 'overlay-openwrt/etc/uci-defaults/92-wifi-network'


class PackagingTests(unittest.TestCase):
    def test_assembly_installs_wireless_inventory_and_executable_defaults(self):
        spec = importlib.util.spec_from_file_location('assembly', BASE / 'scripts/assemble-2410.py')
        assert spec is not None and spec.loader is not None
        assembly = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(assembly)
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            assembly.install_wayne_wireless(root, BASE)
            config = root / 'etc/config/wireless'
            defaults = root / 'etc/uci-defaults/92-wifi-network'
            self.assertEqual(config.read_bytes(), WIRELESS.read_bytes())
            self.assertEqual(defaults.read_bytes(), DEFAULTS.read_bytes())
            self.assertEqual(config.stat().st_mode & 0o777, 0o644)
            self.assertEqual(defaults.stat().st_mode & 0o777, 0o755)

    def test_scripts_parse_as_posix_shell(self):
        for script in (DEFAULTS, BASE / 'overlay-openwrt/usr/lib/wayne/wlan-load.sh'):
            result = subprocess.run(['sh', '-n', str(script)], text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)


class NativeUciTests(unittest.TestCase):
    def setUp(self):
        binary = os.environ.get('WAYNE_TEST_UCI') or shutil.which('uci')
        if not binary:
            self.skipTest('set WAYNE_TEST_UCI to exercise the actual OpenWrt parser')
        self.binary = binary
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.config = self.root / 'config'
        self.config.mkdir()
        self.state = self.root / 'state'
        self.state.mkdir()
        for name in ('wireless', 'network', 'dhcp', 'firewall'):
            shutil.copyfile(BASE / 'overlay-openwrt/etc/config' / name, self.config / name)
        (self.config / 'dropbear').write_text("config dropbear\n option Interface 'usb0'\n")

    def uci(self, *args):
        result = subprocess.run([self.binary, '-c', str(self.config), '-t', str(self.state), *args],
                                capture_output=True, text=True, timeout=5)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.strip()

    def defaults(self, name):
        env = dict(os.environ, UCI_BIN=self.binary, TEST_CONFIG=str(self.config),
                   TEST_STATE=str(self.state), DEFAULTS=str(BASE / 'overlay-openwrt/etc/uci-defaults' / name))
        harness = '''uci() { "$UCI_BIN" -c "$TEST_CONFIG" -t "$TEST_STATE" "$@"; }
. "$DEFAULTS"
'''
        return subprocess.run(['sh', '-c', harness], env=env, capture_output=True,
                              text=True, timeout=5)

    def snapshot(self):
        return {p.name: p.read_bytes() for p in self.config.iterdir() if p.name != 'dropbear'}

    def test_native_inventory_matches_secured_enabled_5ghz_lan_ap(self):
        expected = {'radio0.type': 'mac80211', 'radio0.band': '5g', 'radio0.channel': '36',
                    'radio0.htmode': 'VHT80', 'radio0.disabled': '0',
                    'default_radio0.device': 'radio0', 'default_radio0.ifname': 'phy0-ap0',
                    'default_radio0.mode': 'ap', 'default_radio0.network': 'lan',
                    'default_radio0.ssid': 'ImmortalWrt', 'default_radio0.encryption': 'psk2',
                    'default_radio0.key': 'test1234'}
        for key, value in expected.items():
            self.assertEqual(self.uci('get', 'wireless.' + key), value)
        self.assertEqual(self.uci('get', 'wireless.radio0.path'),
                         'platform/soc/18800000.qcom,icnss')
        self.assertNotIn('.macaddr=', self.uci('show', 'wireless'))

    def test_first_boot_preserves_bridge_lan_dhcp_and_both_zone_members(self):
        before = self.snapshot()
        for _ in range(2):
            for name in ('90-usb0-lan', '92-wifi-network'):
                result = self.defaults(name)
                self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.uci('get', 'network.br_lan.type'), 'bridge')
        self.assertEqual(self.uci('get', 'network.br_lan.ports'), 'phy0-ap0 wlan0')
        self.assertEqual(self.uci('get', 'network.lan.ipaddr'), '192.168.3.1')
        self.assertEqual(self.uci('get', 'dhcp.lan.interface'), 'lan')
        self.assertEqual(self.uci('get', 'dhcp.@dnsmasq[0].confdir'), '/tmp/etc/dnsmasq.d')
        self.assertEqual(self.uci('get', 'firewall.lan.network'), 'usb0 lan')
        self.assertEqual(self.uci('get', 'firewall.wan.network'), 'wwan')

    def test_compatibility_defaults_preserve_custom_configuration(self):
        self.uci('set', 'wireless.default_radio0.network=guest')
        self.uci('set', 'wireless.radio0.disabled=1')
        self.uci('set', 'network.lan.ipaddr=10.77.0.1')
        self.uci('set', 'dhcp.lan.ignore=1')
        self.uci('add_list', 'firewall.lan.network=custom')
        for config in ('wireless', 'network', 'dhcp', 'firewall'):
            self.uci('commit', config)
        before = self.snapshot()
        for name in ('90-usb0-lan', '92-wifi-network'):
            result = self.defaults(name)
            self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.uci('changes'), '')


if __name__ == '__main__':
    unittest.main()
