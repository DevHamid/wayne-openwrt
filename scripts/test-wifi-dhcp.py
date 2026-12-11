#!/usr/bin/env python3
"""Host regressions for the late-AP DHCP fallback, not hardware DHCP proof.

WAYNE_TEST_DNSMASQ optionally exercises the real dnsmasq parser as well.
"""
import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

BASE = Path(__file__).resolve().parents[1]
HOOK = BASE / 'overlay-openwrt/etc/hotplug.d/net/20-br-lan-attach'
spec = importlib.util.spec_from_file_location('router_check', BASE / 'scripts/check-router-rootfs.py')
assert spec is not None and spec.loader is not None
checker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(checker)


class LateApDhcpTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.calls = self.root / 'calls'
        self.calls.touch()
        self.bin = self.root / 'bin'
        self.bin.mkdir()
        for name, command in {
            'sleep': ':',
            'ip': 'printf "ip %s\\n" "$*" >> "$CALLS"; exit 0',
            'logger': 'printf "logger %s\\n" "$*" >> "$CALLS"',
            'uci': '''[ "$1" = -q ] && shift
case "$1:$2" in
show:wireless) echo wireless.default_radio0=wifi-iface ;;
get:wireless.default_radio0.ifname) echo "${AP_IFNAME:-wlan0}" ;;
get:wireless.default_radio0.mode) echo "${WIFI_MODE:-ap}" ;;
get:wireless.default_radio0.network) echo "${AP_NETWORK:-lan}" ;;
get:wireless.default_radio0.disabled) echo "${AP_DISABLED:-0}" ;;
get:wireless.default_radio0.device) echo radio0 ;;
get:wireless.radio0.disabled) echo "${RADIO_DISABLED:-0}" ;;
*) exit 1 ;;
esac''',
        }.items():
            file = self.bin / name
            file.write_text('#!/bin/sh\n' + command + '\n')
            file.chmod(0o755)
        init = self.root / 'etc/init.d/dnsmasq'
        init.parent.mkdir(parents=True)
        init.write_text('#!/bin/sh\nprintf "dnsmasq %s\\n" "$*" >> "$CALLS"\n')
        init.chmod(0o755)
        self.source = HOOK.read_text()
        self.script = self.root / 'hook.sh'
        for prefix in ('/tmp/etc/', '/sys/class/net/', '/etc/init.d/'):
            self.source = self.source.replace(prefix, str(self.root) + prefix)
        self.script.write_text(self.source)
        self.env = dict(os.environ, CALLS=str(self.calls),
                        PATH=str(self.bin) + ':' + os.environ['PATH'])

    def run_hook(self, interface, action='add'):
        return subprocess.run(['sh', str(self.script)],
                              env=dict(self.env, INTERFACE=interface, ACTION=action),
                              capture_output=True, text=True, timeout=5)

    def fallback(self):
        return self.root / 'tmp/etc/dnsmasq.d/br-lan.conf'

    def test_fallback_is_in_the_directory_consumed_by_dnsmasq(self):
        # 24.10.4 defaults to /tmp/dnsmasq.<UCI-instance>.d, not the
        # /tmp/etc/dnsmasq.d path used by this project's fallback hook.
        config = checker.config_sections(BASE / 'overlay-openwrt/etc/config/dhcp')
        instances = [section for section in config if section['type'] == 'dnsmasq']
        self.assertEqual(len(instances), 1)
        confdir = instances[0]['options'].get('confdir', '/tmp/dnsmasq.cfg000000.d')
        self.env['AP_IFNAME'] = 'phy0-ap0'
        self.assertEqual(self.run_hook('phy0-ap0').returncode, 0)
        consumed = self.root / confdir.lstrip('/') / 'br-lan.conf'
        self.assertTrue(consumed.is_file(),
                        f'fallback exists at {self.fallback()} but dnsmasq reads {confdir}')
        self.assertIn('dhcp-range=set:lan,192.168.3.100,192.168.3.249,255.255.255.0,12h',
                      consumed.read_text())

    def test_both_interface_names_attach_without_restarting_twice(self):
        for interface in ('wlan0', 'phy0-ap0'):
            self.env['AP_IFNAME'] = interface
            result = self.run_hook(interface)
            self.assertEqual(result.returncode, 0, result.stderr)
        calls = self.calls.read_text().splitlines()
        self.assertIn('ip link set wlan0 master br-lan', calls)
        self.assertIn('ip link set phy0-ap0 master br-lan', calls)
        self.assertEqual(calls.count('dnsmasq restart'), 1)

    def test_station_disabled_and_non_lan_interfaces_are_never_bridged(self):
        for values in ({'WIFI_MODE': 'sta'}, {'AP_DISABLED': '1'},
                       {'RADIO_DISABLED': '1'}, {'AP_NETWORK': 'wifiwan'}):
            with self.subTest(values=values):
                old = dict(self.env)
                self.env.update(values)
                result = self.run_hook('wlan0')
                self.env = old
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(self.calls.read_text(), '')
                self.assertFalse(self.fallback().exists())

    def test_custom_lan_ap_name_is_attached(self):
        self.env['AP_IFNAME'] = 'ap_lan'
        result = self.run_hook('ap_lan')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('ip link set ap_lan master br-lan', self.calls.read_text())

    def test_non_ap_and_remove_events_do_not_change_dhcp(self):
        for interface, action in [('usb0', 'add'), ('wlan0', 'remove')]:
            result = self.run_hook(interface, action)
            self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.calls.read_text(), '')
        self.assertFalse(self.fallback().exists())

    def test_fallback_does_not_disable_usb_dhcp(self):
        self.assertEqual(self.run_hook('wlan0').returncode, 0)
        interfaces = [line.split('=', 1)[1] for line in self.fallback().read_text().splitlines()
                      if line.startswith('interface=')]
        # A previously unrestricted instance becomes restricted as soon as a
        # single interface= line is included. USB management must stay served.
        self.assertTrue(not interfaces or 'usb0' in interfaces,
                        'the fallback restricts dnsmasq to Wi-Fi, dropping the USB listener')

    def test_shipped_ap_matches_requested_credentials(self):
        sections = checker.config_sections(BASE / 'overlay-openwrt/etc/config/wireless')
        ap = next(s for s in sections if s['name'] == 'default_radio0')['options']
        self.assertEqual(ap['ssid'], 'ImmortalWrt')
        self.assertEqual(ap['encryption'], 'psk2')
        self.assertEqual(ap['key'], 'test1234')

    def test_real_dnsmasq_parser_accepts_consumed_fallback(self):
        binary = os.environ.get('WAYNE_TEST_DNSMASQ')
        if not binary:
            self.skipTest('set WAYNE_TEST_DNSMASQ for actual parser execution')
        self.assertEqual(self.run_hook('wlan0').returncode, 0)
        config = checker.config_sections(BASE / 'overlay-openwrt/etc/config/dhcp')
        section = next(s for s in config if s['type'] == 'dnsmasq')
        confdir = section['options'].get('confdir', '/tmp/dnsmasq.cfg000000.d')
        directory = self.root / confdir.lstrip('/')
        directory.mkdir(parents=True, exist_ok=True)
        main = self.root / 'dnsmasq.conf'
        # Include the ranges netifd emits when healthy too: the fallback
        # must remain parseable if native LAN subsequently recovers.
        main.write_text(f'port=0\nconf-dir={directory}\n'
                        'dhcp-range=set:lan,192.168.3.100,192.168.3.249,255.255.255.0,12h\n'
                        'dhcp-range=set:usb0,192.168.1.100,192.168.1.249,255.255.255.0,12h\n')
        command = [binary, '--test', '--conf-file=' + str(main)]
        result = subprocess.run(command, capture_output=True, text=True, timeout=5)
        self.assertEqual(result.returncode, 0, result.stderr)
        # A negative control proves the fallback is parsed, not just present.
        self.fallback().write_text(self.fallback().read_text() + '\ninvalid-wayne-dhcp-option\n')
        result = subprocess.run(command, capture_output=True, text=True, timeout=5)
        self.assertNotEqual(result.returncode, 0, 'dnsmasq ignored the fallback file')
        self.assertIn('br-lan.conf', result.stderr)


if __name__ == '__main__':
    unittest.main()
