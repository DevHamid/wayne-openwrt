#!/usr/bin/env python3
"""Offline legacy-router regressions. Rule fixtures do not claim kernel NAT."""
import gzip
import importlib.util
import io
import json
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import tarfile

BASE = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('assembly', BASE / 'scripts/assemble-2410.py')
assert spec is not None and spec.loader is not None
assembly = importlib.util.module_from_spec(spec)
spec.loader.exec_module(assembly)


def ipk(files):
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode='w:gz') as archive:
        for name, text in files.items():
            raw = text.encode()
            member = tarfile.TarInfo('./' + name)
            member.size = len(raw)
            member.mode = 0o755
            archive.addfile(member, io.BytesIO(raw))
    payload = io.BytesIO()
    with tarfile.open(fileobj=payload, mode='w:gz') as archive:
        member = tarfile.TarInfo('./data.tar.gz')
        member.size = len(data.getvalue())
        archive.addfile(member, io.BytesIO(data.getvalue()))
    return payload.getvalue()


class LegacyPackageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.info = self.root / 'usr/lib/opkg/info'
        self.info.mkdir(parents=True)
        (self.root / 'usr/lib/opkg/status').write_text(
            'Package: libc\nVersion: 1\n\nPackage: firewall4\nVersion: 1\n\n')
        stale = self.root / 'sbin/fw4'
        stale.parent.mkdir()
        stale.write_text('nft backend')
        (self.info / 'firewall4.list').write_text('/sbin/fw4\n')
        self.packages = {
            'dnsmasq': ('libc', {'usr/sbin/dnsmasq': 'dnsmasq'}),
            'firewall': ('libc, kmod-ipt-core, kmod-ipt-conntrack, kmod-ipt-nat, '
                         'kmod-nf-conntrack6, iptables-mod-fullconenat', {'sbin/fw3': 'fw3'}),
            'iptables-zz-legacy': ('libc, xtables-legacy', {'usr/sbin/iptables-legacy': 'legacy'}),
            'xtables-legacy': ('libc, kmod-ipt-core', {'usr/sbin/xtables-legacy-multi': 'legacy'}),
        }

    def feed(self, corrupt=False):
        payloads, fields = {}, []
        for name, (deps, files) in self.packages.items():
            data = ipk(files)
            filename = name + '.ipk'
            payloads[assembly.BASE + filename] = data
            fields.append({'Package': name, 'Version': '1', 'Depends': deps, 'Filename': filename,
                           'SHA256sum': '0' * 64 if corrupt else assembly.digest(data)})
        index = '\n\n'.join('\n'.join(f'{k}: {v}' for k, v in p.items()) for p in fields)
        payloads[assembly.BASE + 'Packages.gz'] = gzip.compress(index.encode())
        payloads[assembly.TARGET_PACKAGES + 'Packages.gz'] = gzip.compress(b'')
        return payloads

    def test_swap_removes_fw4_and_wires_legacy_alternatives_without_foreign_kmods(self):
        with patch.object(assembly, 'fetch', side_effect=self.feed().__getitem__):
            packages = assembly.install_legacy_firewall(self.root)
        self.assertFalse((self.root / 'sbin/fw4').exists())
        self.assertFalse((self.info / 'firewall4.list').exists())
        self.assertEqual({p['Package'] for p in packages}, set(self.packages))
        status = {p['Package']: p for p in assembly.package_fields(
            (self.root / 'usr/lib/opkg/status').read_text())}
        self.assertNotIn('firewall4', status)
        self.assertEqual(status['firewall']['Depends'], 'libc')
        self.assertIn('kmod-ipt-nat', status['firewall']['X-Wayne-Kernel-Builtins'])
        self.assertIn('iptables-mod-fullconenat', status['firewall']['X-Wayne-Disabled-Feature-Depends'])
        for suffix in ('', '-save', '-restore'):
            self.assertEqual(os.readlink(self.root / ('usr/sbin/iptables' + suffix)),
                             'xtables-legacy-multi')

    def test_unknown_kernel_dependency_fails_closed(self):
        self.packages['xtables-legacy'] = ('libc, kmod-surprise', {})
        with patch.object(assembly, 'fetch', side_effect=self.feed().__getitem__):
            with self.assertRaisesRegex(ValueError, 'foreign kernel dependency kmod-surprise'):
                assembly.install_legacy_firewall(self.root)

    def test_checksum_failure_is_not_ignored(self):
        with patch.object(assembly, 'fetch', side_effect=self.feed(corrupt=True).__getitem__):
            with self.assertRaisesRegex(ValueError, 'checksum failed'):
                assembly.install_legacy_firewall(self.root)

    def test_router_defaults_and_init_links_are_in_actual_install_path(self):
        assembly.install_wayne_router(self.root, BASE)
        for name in ('network', 'dhcp', 'wireless', 'firewall'):
            self.assertEqual((self.root / 'etc/config' / name).read_bytes(),
                             (BASE / 'overlay-openwrt/etc/config' / name).read_bytes())
        for name in ('S95legacy-lte-nat', 'K10legacy-lte-nat'):
            self.assertEqual(os.readlink(self.root / 'etc/rc.d' / name), '../init.d/legacy-lte-nat')
        for path in ('usr/sbin/legacy-lte-nat', 'etc/init.d/legacy-lte-nat',
                     'etc/hotplug.d/iface/95-legacy-lte-nat'):
            self.assertEqual((self.root / path).stat().st_mode & 0o777, 0o755)


class NatScriptTests(unittest.TestCase):
    def test_apply_idempotence_remove_and_forwarding_before_reject(self):
        # A command-level iptables fixture tests script control flow only. It
        # deliberately starts with a terminal reject, as fw3 may have installed.
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            state, forward = root / 'rules.json', root / 'ip_forward'
            state.write_text(json.dumps({'filter:FORWARD': [['-j', 'REJECT']]}))
            fake = root / 'iptables'
            fake.write_text('''#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
p=Path(os.environ['RULES'])
s=json.loads(p.read_text())
a=sys.argv[1:]
assert a[:2] == ['-w','5']; a=a[2:]
table='filter'
if a[:1] == ['-t']: table=a[1]; a=a[2:]
op,chain=a[:2]; rule=a[2:]
if op == '-I': assert rule[0]=='1'; rule=rule[1:]
key=table+':'+chain
rules=s.setdefault(key,[])
if op == '-C': sys.exit(0 if rule in rules else 1)
if op == '-A': rules.append(rule)
elif op == '-I': rules.insert(0,rule)
elif op == '-D': rules.remove(rule)
else: raise AssertionError(op)
p.write_text(json.dumps(s))
''')
            fake.chmod(0o755)
            script = root / 'nat.sh'
            source = (BASE / 'overlay-openwrt/usr/sbin/legacy-lte-nat').read_text()
            source = source.replace('IPT=/usr/sbin/iptables-legacy', 'IPT=' + shlex.quote(str(fake)))
            source = source.replace('/proc/sys/net/ipv4/ip_forward', str(forward))
            source = source.replace('/var/lock', str(root / 'lock'))
            source = source.replace('/lib/functions/network.sh', str(root / 'no-network-helper'))
            script.write_text(source)
            env = dict(os.environ, RULES=str(state))
            for action in ('apply', 'apply'):
                subprocess.run(['sh', str(script), action], check=True, env=env)
            rules = json.loads(state.read_text())
            self.assertEqual(forward.read_text(), '1\n')
            self.assertEqual(len(rules['nat:POSTROUTING']), 2)
            self.assertEqual(len(rules['filter:FORWARD']), 5)
            self.assertEqual(rules['filter:FORWARD'][-1], ['-j', 'REJECT'])
            self.assertTrue(all(rule[-1] == 'ACCEPT' for rule in rules['filter:FORWARD'][:-1]))
            subprocess.run(['sh', str(script), 'remove'], check=True, env=env)
            rules = json.loads(state.read_text())
            self.assertEqual(rules['nat:POSTROUTING'], [])
            self.assertEqual(rules['filter:FORWARD'], [['-j', 'REJECT']])

    def test_boot_start_reload_and_interface_hooks_dispatch_apply(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            log = root / 'calls'
            fake = root / 'nat'
            fake.write_text('#!/bin/sh\nprintf "%s\\n" "$*" >> ' + shlex.quote(str(log)) + '\n')
            fake.chmod(0o755)
            for relative, actions in {
                'etc/init.d/legacy-lte-nat': [('boot', {}), ('start', {}), ('reload', {}), ('stop', {})],
                'etc/hotplug.d/iface/95-legacy-lte-nat': [('', {'ACTION': action, 'INTERFACE': iface})
                    for action, iface in [('ifup', 'lan'), ('ifupdate', 'wwan'), ('ifup', 'usb0'),
                                          ('ifdown', 'wwan'), ('ifup', 'unrelated')]],
            }.items():
                script = root / Path(relative).name
                script.write_text((BASE / 'overlay-openwrt' / relative).read_text().replace(
                    '/usr/sbin/legacy-lte-nat', shlex.quote(str(fake))))
                for action, variables in actions:
                    # rc.common's non-procd boot hook calls start, unlike an
                    # unopted-in start_service() which silently does nothing.
                    harness = 'boot() { start "$@"; }; . ' + shlex.quote(str(script))
                    if action:
                        harness += '; ' + action
                    subprocess.run(['sh', '-c', harness], env=dict(os.environ, **variables), check=True)
            self.assertEqual(log.read_text().splitlines(), ['apply', 'apply', 'apply', 'remove',
                                                            'apply', 'apply', 'apply'])


if __name__ == '__main__':
    unittest.main()
