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
            wpad = root / 'etc/init.d/wpad'
            self.assertTrue(wpad.is_file(), 'Wayne no-jail service must override the package init')
            self.assertEqual(wpad.read_bytes(), (BASE / 'overlay-openwrt/etc/init.d/wpad').read_bytes())
            self.assertEqual(wpad.stat().st_mode & 0o777, 0o755)

    def test_wpad_boot_and_start_register_unjailed_daemons(self):
        service = BASE / 'overlay-openwrt/etc/init.d/wpad'
        self.assertTrue(service.exists(), 'Persistent no-jail wpad service is missing')
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for name in ('hostapd', 'wpa_supplicant'):
                binary = root / name
                binary.touch()
                binary.chmod(0o755)
            source = service.read_text().replace('/usr/sbin/', str(root) + '/')
            for action in ('boot', 'start', 'start'):
                harness = '''start() { [ "$USE_PROCD" = 1 ] && start_service; }
boot() { start; }
mkdir() { :; }
chown() { :; }
procd_open_instance() { echo "instance $*"; }
procd_set_param() { echo "param $*"; }
procd_add_jail() { echo JAIL_REQUESTED; }
procd_close_instance() { echo close; }
'''
                result = subprocess.run(['sh', '-c', harness + source + '\n' + action],
                                        capture_output=True, text=True, timeout=5)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn('instance hostapd', result.stdout)
                self.assertIn('instance supplicant', result.stdout)
                self.assertIn(f'param command {root}/hostapd -s -g /var/run/hostapd/global', result.stdout)
                self.assertEqual(result.stdout.count('param respawn 3600 1 0'), 2)
                for forbidden in ('JAIL_REQUESTED', 'param user ', 'param group ',
                                  'param capabilities ', 'param no_new_privs '):
                    self.assertNotIn(forbidden, result.stdout)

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
                    'default_radio0.device': 'radio0', 'default_radio0.ifname': 'wlan0',
                    'default_radio0.mode': 'ap', 'default_radio0.network': 'lan',
                    'default_radio0.ssid': 'ImmortalWrt', 'default_radio0.encryption': 'psk2',
                    'default_radio0.key': 'test1234'}
        for key, value in expected.items():
            self.assertEqual(self.uci('get', 'wireless.' + key), value)
        self.assertEqual(self.uci('get', 'wireless.radio0.path'),
                         'platform/soc/18800000.qcom,icnss')
        self.assertNotIn('.macaddr=', self.uci('show', 'wireless'))

    def run_loader_with_mac(self, mac):
        phy = self.root / 'sys/phy'
        phy.mkdir(exist_ok=True, parents=True)
        (phy / 'phy0').mkdir(exist_ok=True)
        address = self.root / 'sys/address'
        address.write_text(mac + '\n')
        log = self.root / 'loader.log'
        reload_mac = self.root / 'reload-mac'
        source = (BASE / 'overlay-openwrt/usr/lib/wayne/wlan-load.sh').read_text()
        source = source.replace('/sys/class/ieee80211', str(phy))
        source = source.replace('/sys/class/net/wlan0/address', str(address))
        source = source.replace('/root/wlan-load.log', str(log))
        harness = '''uci() { "$UCI_BIN" -c "$TEST_CONFIG" -t "$TEST_STATE" "$@"; }
sleep() { :; }
wifi() { [ "$1" != up ] || uci get wireless.default_radio0.macaddr > "$RELOAD_MAC"; }
iw() { echo 'type AP'; }
'''
        result = subprocess.run(['sh', '-c', harness + source], capture_output=True,
                                text=True, timeout=5, env=dict(os.environ,
            UCI_BIN=self.binary, TEST_CONFIG=str(self.config), TEST_STATE=str(self.state),
            RELOAD_MAC=str(reload_mac)))
        return result, log.read_text(), reload_mac

    def test_late_phy_pins_real_mac_before_ap_reload_and_keeps_it(self):
        result, log, reload_mac = self.run_loader_with_mac('08:f3:95:98:bd:6c')
        self.assertEqual(result.returncode, 0, log)
        self.assertEqual(reload_mac.read_text().strip(), '08:f3:95:98:bd:6c')
        self.assertEqual(self.uci('get', 'wireless.default_radio0.macaddr'), '08:f3:95:98:bd:6c')
        self.assertEqual(self.uci('changes'), '')
        before = self.snapshot()
        result, log, reload_mac = self.run_loader_with_mac('08:f3:95:98:bd:6c')
        self.assertEqual(result.returncode, 0, log)
        self.assertEqual(self.snapshot(), before)

    def test_bad_interface_mac_never_becomes_a_persistent_bssid(self):
        for mac in ('00:00:00:00:00:00', 'ff:ff:ff:ff:ff:ff', 'not-a-mac'):
            with self.subTest(mac=mac):
                before = self.snapshot()
                result, log, reload_mac = self.run_loader_with_mac(mac)
                self.assertNotEqual(result.returncode, 0, log)
                self.assertFalse(reload_mac.exists())
                self.assertEqual(self.snapshot(), before)

    def test_custom_ap_mac_is_preserved(self):
        self.uci('set', 'wireless.default_radio0.macaddr=02:11:22:33:44:55')
        self.uci('commit', 'wireless')
        result, log, reload_mac = self.run_loader_with_mac('08:f3:95:98:bd:6c')
        self.assertEqual(result.returncode, 0, log)
        self.assertEqual(reload_mac.read_text().strip(), '02:11:22:33:44:55')
        self.assertEqual(self.uci('changes'), '')

    def test_defaults_preserve_stock_named_station_interface(self):
        self.uci('set', 'wireless.default_radio0.mode=sta')
        self.uci('set', 'wireless.default_radio0.ifname=phy0-ap0')
        self.uci('commit', 'wireless')
        before = self.snapshot()
        result = self.defaults('92-wifi-network')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.snapshot(), before)

    def test_defaults_migrate_only_the_stock_ap_interface(self):
        self.uci('set', 'wireless.default_radio0.ifname=phy0-ap0')
        self.uci('commit', 'wireless')
        result = self.defaults('92-wifi-network')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.uci('get', 'wireless.default_radio0.ifname'), 'wlan0')
        self.assertEqual(self.uci('changes'), '')
        self.uci('set', 'wireless.default_radio0.ifname=custom0')
        self.uci('commit', 'wireless')
        before = self.snapshot()
        result = self.defaults('92-wifi-network')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.snapshot(), before)

    def test_first_boot_preserves_bridge_lan_dhcp_and_both_zone_members(self):
        before = self.snapshot()
        for _ in range(2):
            for name in ('90-usb0-lan', '92-wifi-network'):
                result = self.defaults(name)
                self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.uci('get', 'network.br_lan.type'), 'bridge')
        self.assertNotIn('network.br_lan.ports=', self.uci('show', 'network'))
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
