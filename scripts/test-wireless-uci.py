#!/usr/bin/env python3
"""Offline packaging and real-UCI tests; never connects to a device.

Set WAYNE_TEST_UCI to a native OpenWrt uci executable to run parser/defaults
integration tests. No mock parser or simulated netifd success is substituted.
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
        assert binary is not None
        self.binary = binary
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.config = self.root / 'config'
        self.config.mkdir()
        self.state = self.root / 'state'
        self.state.mkdir()
        shutil.copyfile(WIRELESS, self.config / 'wireless')
        (self.config / 'network').write_text("""config interface 'loopback'
 option device 'lo'
 option proto 'static'
 option ipaddr '127.0.0.1'
config interface 'usb0'
 option device 'usb0'
 option proto 'static'
 option ipaddr '192.168.1.1'
 option netmask '255.255.255.0'
""")
        (self.config / 'dhcp').write_text("""config dhcp 'usb0'
 option interface 'usb0'
 option start '100'
 option limit '150'
 option leasetime '12h'
""")
        # Intentionally put LAN second, with an existing custom network member.
        (self.config / 'firewall').write_text("""config zone
 option name 'wan'
 list network 'wan'
config zone
 option name 'lan'
 list network 'usb0'
 list network 'custom'
""")

    def uci(self, *args):
        result = subprocess.run([self.binary, '-c', str(self.config), '-t', str(self.state), *args],
                                capture_output=True, text=True, timeout=5)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.strip()

    def defaults(self):
        env = dict(os.environ, UCI_BIN=self.binary, TEST_CONFIG=str(self.config),
                   TEST_STATE=str(self.state), DEFAULTS=str(DEFAULTS))
        harness = '''uci() { "$UCI_BIN" -c "$TEST_CONFIG" -t "$TEST_STATE" "$@"; }
logger() { printf '%s\\n' "$*" >&2; }
. "$DEFAULTS"
'''
        return subprocess.run(['sh', '-c', harness], env=env, capture_output=True,
                              text=True, timeout=5)

    def snapshot(self):
        return {p.name: p.read_bytes() for p in self.config.iterdir()}

    def test_native_inventory_satisfies_luci_menu_dependency(self):
        # Installed luci-mod-network.json requires wireless.@wifi-device.
        inventory = self.uci('show', 'wireless')
        self.assertIn('wireless.radio0=wifi-device', inventory)
        self.assertIn('wireless.default_radio0=wifi-iface', inventory)
        expected = {'radio0.type': 'mac80211', 'radio0.phy': 'phy0',
                    'radio0.band': '2g', 'radio0.channel': '6',
                    'radio0.htmode': 'NOHT', 'radio0.disabled': '1',
                    'default_radio0.device': 'radio0', 'default_radio0.ifname': 'wlan0',
                    'default_radio0.mode': 'ap', 'default_radio0.network': 'wlan',
                    'default_radio0.ssid': 'wayne-icnss-debug'}
        for key, value in expected.items():
            self.assertEqual(self.uci('get', 'wireless.' + key), value)
        self.assertEqual(self.uci('get', 'wireless.radio0.path'),
                         'platform/soc/18800000.qcom,icnss')  # Device-read identity.
        self.assertNotIn('.macaddr=', inventory)  # Never invent calibration/MAC data.

    def test_defaults_add_routed_ap_preserve_usb_and_all_zone_members(self):
        usb_before = self.uci('show', 'network.usb0')
        dhcp_before = self.uci('show', 'dhcp.usb0')
        wireless_before = (self.config / 'wireless').read_bytes()
        result = self.defaults()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.uci('get', 'network.wlan.proto'), 'static')
        self.assertEqual(self.uci('get', 'network.wlan.ipaddr'), '192.168.2.1')
        self.assertNotIn('network.wlan.device=', self.uci('show', 'network.wlan'))
        self.assertEqual(self.uci('get', 'dhcp.wlan.interface'), 'wlan')
        self.assertEqual(self.uci('get', 'firewall.@zone[1].network'), 'usb0 custom wlan')
        self.assertEqual(self.uci('get', 'firewall.@zone[0].network'), 'wan')
        self.assertEqual(self.uci('show', 'network.usb0'), usb_before)
        self.assertEqual(self.uci('show', 'dhcp.usb0'), dhcp_before)
        self.assertEqual((self.config / 'wireless').read_bytes(), wireless_before)
        first = self.snapshot()
        result = self.defaults()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.snapshot(), first)

    def test_existing_network_and_disabled_dhcp_are_not_replaced(self):
        with (self.config / 'network').open('a') as stream:
            stream.write("config interface 'wlan'\n option proto 'none'\n")
        with (self.config / 'dhcp').open('a') as stream:
            stream.write("config dhcp 'wlan'\n option ignore '1'\n")
        before = self.snapshot()
        result = self.defaults()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.snapshot(), before)

    def test_custom_wireless_network_is_not_changed(self):
        self.uci('set', 'wireless.default_radio0.network=guest')
        self.uci('commit', 'wireless')
        before = self.snapshot()
        result = self.defaults()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.snapshot(), before)

    def test_conflicting_dhcp_is_refused_before_any_write(self):
        with (self.config / 'dhcp').open('a') as stream:
            stream.write("config dhcp 'wlan'\n option interface 'custom'\n")
        before = self.snapshot()
        result = self.defaults()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('refusing to replace', result.stderr)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.uci('changes'), '')

    def test_missing_lan_zone_is_refused_before_any_write(self):
        self.uci('set', 'firewall.@zone[1].name=guest')
        self.uci('commit', 'firewall')
        before = self.snapshot()
        result = self.defaults()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('no LAN firewall zone', result.stderr)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.uci('changes'), '')

    def test_empty_zone_membership_is_supported(self):
        self.uci('delete', 'firewall.@zone[1].network')
        self.uci('commit', 'firewall')
        result = self.defaults()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.uci('get', 'firewall.@zone[1].network'), 'wlan')

    def test_preexisting_zone_membership_is_not_duplicated(self):
        self.uci('add_list', 'firewall.@zone[1].network=wlan')
        self.uci('commit', 'firewall')
        result = self.defaults()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.uci('get', 'firewall.@zone[1].network'), 'usb0 custom wlan')


if __name__ == '__main__':
    unittest.main()
