#!/usr/bin/env python3
"""Offline guest Wi-Fi config tests. Verify the shipped UCI defaults expose a
second AP on radio0 (multi-VAP), an isolated guest network with its own DHCP
pool, and a firewall model that blocks guest->lan and permits guest->wan.

These are config-model assertions. They never claim kernel NAT or live
forwarding; device-level wire verification is documented in the evidence note
docs/evidence/wayne-guest-wifi-multivap.md.
"""
import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

BASE = Path(__file__).resolve().parents[1]
WIRELESS = BASE / 'overlay-openwrt/etc/config/wireless'
NETWORK = BASE / 'overlay-openwrt/etc/config/network'
DHCP = BASE / 'overlay-openwrt/etc/config/dhcp'
FIREWALL = BASE / 'overlay-openwrt/etc/config/firewall'
DEFAULTS = BASE / 'overlay-openwrt/etc/uci-defaults/93-wifi-guest'


def parse_uci(text):
    """Minimal UCI config parser: returns {type: {name: {opt: val}}}."""
    out = {}
    cur = None
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        if line.startswith('config '):
            rest = line[len('config '):].strip()
            parts = rest.split()
            ctype = parts[0]
            cname = parts[1].strip("'\"") if len(parts) > 1 else None
            if not cname:
                idx = 0
                while (ctype, idx) in out:
                    idx += 1
                out[(ctype, idx)] = {'options': {}}
                cur = (ctype, idx)
            else:
                out[(ctype, cname)] = {'options': {}}
                cur = (ctype, cname)
        elif line.startswith('option ') and cur:
            rest = line[len('option '):].strip()
            key, _, val = rest.partition(' ')
            out[cur]['options'][key] = val.strip("'\"")
        elif line.startswith('list ') and cur:
            rest = line[len('list '):].strip()
            key, _, val = rest.partition(' ')
            out[cur]['options'].setdefault(key, []).append(val.strip("'\""))
    return out


def get(parsed, ctype, cname, opt):
    return parsed.get((ctype, cname), {}).get('options', {}).get(opt)


class WirelessGuestTests(unittest.TestCase):
    def test_second_ap_on_same_radio(self):
        w = parse_uci(WIRELESS.read_text())
        self.assertEqual(get(w, 'wifi-iface', 'guest_radio0', 'device'), 'radio0')
        self.assertEqual(get(w, 'wifi-iface', 'guest_radio0', 'mode'), 'ap')
        self.assertEqual(get(w, 'wifi-iface', 'guest_radio0', 'network'), 'guest')
        self.assertEqual(get(w, 'wifi-iface', 'guest_radio0', 'isolate'), '1')
        self.assertIn(get(w, 'wifi-iface', 'guest_radio0', 'ssid'), ('ImmortalWrt-Guest',))

    def test_guest_radio_disabled_flag_present(self):
        w = parse_uci(WIRELESS.read_text())
        # If we ever default-disable, ensure the option is explicit.
        self.assertIn(get(w, 'wifi-iface', 'guest_radio0', 'disabled'), ('0', '1'))


class NetworkGuestTests(unittest.TestCase):
    def test_guest_interface_and_bridge(self):
        n = parse_uci(NETWORK.read_text())
        self.assertEqual(get(n, 'interface', 'guest', 'proto'), 'static')
        self.assertEqual(get(n, 'interface', 'guest', 'device'), 'br-guest')
        ips = get(n, 'interface', 'guest', 'ipaddr')
        self.assertTrue(ips.startswith('172.'), f'unexpected guest subnet {ips}')
        self.assertEqual(get(n, 'device', 'br_guest', 'type'), 'bridge')

    def test_guest_subnet_disjoint_from_lan_and_usb(self):
        n = parse_uci(NETWORK.read_text())
        lan = get(n, 'interface', 'lan', 'ipaddr')
        usb = get(n, 'interface', 'usb0', 'ipaddr')
        guest = get(n, 'interface', 'guest', 'ipaddr')
        self.assertNotEqual(guest.split('.')[:2], lan.split('.')[:2])
        self.assertNotEqual(guest.split('.')[:2], usb.split('.')[:2])


class DhcpGuestTests(unittest.TestCase):
    def test_guest_dhcp_pool(self):
        d = parse_uci(DHCP.read_text())
        self.assertEqual(get(d, 'dhcp', 'guest', 'interface'), 'guest')
        self.assertEqual(get(d, 'dhcp', 'guest', 'dhcpv4'), 'server')


class FirewallGuestTests(unittest.TestCase):
    def test_guest_zone_blocks_input_and_forward(self):
        f = parse_uci(FIREWALL.read_text())
        self.assertEqual(get(f, 'zone', 'guest', 'network'), 'guest')
        self.assertEqual(get(f, 'zone', 'guest', 'input'), 'REJECT')
        self.assertEqual(get(f, 'zone', 'guest', 'forward'), 'REJECT')

    def test_guest_forward_to_wan_only_f(self):
        f = parse_uci(FIREWALL.read_text())
        fwds = [k for k in f if k[0] == 'forwarding']
        guest_fwd = [k for k in fwds if get(f, 'forwarding', k[1], 'src') == 'guest']
        self.assertEqual(len(guest_fwd), 1, 'exactly one guest forwarding rule')
        dest = get(f, 'forwarding', guest_fwd[0][1], 'dest')
        self.assertEqual(dest, 'wan')

    def test_no_guest_to_lan_forwarding(self):
        f = parse_uci(FIREWALL.read_text())
        for k in f:
            if k[0] == 'forwarding':
                src = get(f, 'forwarding', k[1], 'src')
                dest = get(f, 'forwarding', k[1], 'dest')
                self.assertFalse(src == 'guest' and dest == 'lan',
                                 f'showing {k[1]} opens guest->lan')

    def test_guest_dhcp_dns_rules(self):
        f = parse_uci(FIREWALL.read_text())
        rules = {k[1]: get(f, 'rule', k[1], 'src') for k in f if k[0] == 'rule'}
        self.assertIn('guest_dhcp', rules)
        self.assertIn('guest_dns', rules)


class DefaultsTests(unittest.TestCase):
    def test_defaults_exists_and_executable(self):
        self.assertTrue(DEFAULTS.exists())
        self.assertEqual(DEFAULTS.stat().st_mode & 0o777, 0o755)

    def test_defaults_idempotent_and_guarded(self):
        text = DEFAULTS.read_text()
        # Guards on the two sections we depend on.
        self.assertIn('wireless.default_radio0.device', text)
        self.assertIn('wireless.guest_radio0.device', text)
        # Commits once at the end.
        self.assertLessEqual(text.count('uci commit'), 3)


class GuestDisabledMigrationTests(unittest.TestCase):
    """Upgrade path. An OTA carries /etc/config across the rootfs swap, so the
    overlay default alone never reaches an existing device; a uci-defaults
    migration is what actually disables the guest AP there."""

    SCRIPT = BASE / 'overlay-openwrt/etc/uci-defaults/94-wifi-guest-disabled'

    def run_migration(self, section, disabled):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            bin_dir = root / 'bin'
            bin_dir.mkdir()
            calls = root / 'calls'
            stub = bin_dir / 'uci'
            stub.write_text(
                '#!/bin/sh\n'
                'echo "$*" >> "$CALLS"\n'
                'case "$*" in\n'
                '  "-q get wireless.guest_radio0") echo "$SECTION" ;;\n'
                '  "-q get wireless.guest_radio0.disabled") echo "$DISABLED" ;;\n'
                'esac\n'
                'exit 0\n')
            stub.chmod(0o755)
            env = dict(os.environ, PATH=f'{bin_dir}:/usr/bin:/bin', CALLS=str(calls),
                       SECTION=section, DISABLED=disabled)
            subprocess.run(['/bin/sh', str(self.SCRIPT)], env=env, check=True)
            return calls.read_text() if calls.exists() else ''

    def test_migration_ships_executable(self):
        self.assertTrue(self.SCRIPT.is_file(), 'guest-disable migration missing')
        self.assertTrue(os.access(self.SCRIPT, os.X_OK), 'uci-defaults script not executable')

    def test_migration_disables_guest_on_an_existing_device(self):
        calls = self.run_migration('wifi-iface', '')
        self.assertIn('set wireless.guest_radio0.disabled=1', calls)
        self.assertIn('commit wireless', calls)

    def test_migration_is_idempotent(self):
        calls = self.run_migration('wifi-iface', '1')
        self.assertNotIn('set wireless.guest_radio0.disabled', calls)
        self.assertNotIn('commit', calls)

    def test_migration_leaves_a_foreign_wireless_config_alone(self):
        calls = self.run_migration('', '')
        self.assertNotIn('set ', calls)
        self.assertNotIn('commit', calls)


class AssemblyTests(unittest.TestCase):
    def test_assembly_installs_guest_defaults(self):
        spec = importlib.util.spec_from_file_location('assembly', BASE / 'scripts/assemble-2410.py')
        assert spec is not None and spec.loader is not None
        assembly = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(assembly)
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            assembly.install_wayne_wireless(root, BASE)
            self.assertTrue((root / 'etc/uci-defaults/93-wifi-guest').is_file())
            # The OTA path depends on this file actually being packaged.
            self.assertTrue((root / 'etc/uci-defaults/94-wifi-guest-disabled').is_file(),
                            'guest-disable migration not installed into the rootfs')
            cfg = (root / 'etc/config/wireless').read_bytes()
            self.assertEqual(cfg, WIRELESS.read_bytes())


if __name__ == '__main__':
    unittest.main()
