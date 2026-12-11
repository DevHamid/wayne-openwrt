#!/usr/bin/env python3
"""Offline release isolation and APK metadata regressions; no image build."""
import importlib.util
from pathlib import Path
import unittest

BASE = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('assembly25', BASE / 'scripts/assemble-2512.py')
assert spec is not None and spec.loader is not None
assembly = importlib.util.module_from_spec(spec)
spec.loader.exec_module(assembly)


class ReleaseTests(unittest.TestCase):
    def test_import_keeps_24_defaults_untouched(self):
        self.assertEqual(assembly.a.VERSION, '24.10.4')
        self.assertEqual(assembly.VERSION, '25.12.1')
        self.assertTrue(all('/25.12.1/' in feed for feed in assembly.FEEDS))
        self.assertFalse(any('wayne-opkg-feed' in feed for feed in assembly.FEEDS))

    def test_apk_records_ignore_repeated_file_fields(self):
        records = assembly.apk_records('P:libc\nV:1.2.5-r5\np:libc-any\nF:lib\nR:libc.so\nF:usr\nR:ldd\n\nP:firewall\nV:1\nD:libc\n')
        self.assertEqual(set(records), {'libc', 'firewall'})
        self.assertEqual(records['libc'][0]['V'], '1.2.5-r5')
        self.assertIn('R:ldd', records['libc'][1])

    def test_dependency_names_keep_literal_package_identity(self):
        for dep, name in [('libc=1.2.5-r5', 'libc'), ('ucode>=2022.03.22', 'ucode'),
                          ('!firewall4', 'firewall4'), ('kmod-ipt-core', 'kmod-ipt-core')]:
            self.assertEqual(assembly.dep_name(dep), name)

    def test_kernel_dependency_stripping_is_package_scoped(self):
        conntrack_kept, conntrack_dropped = assembly.strip_vendor_kernel_deps(
            'libnetfilter-conntrack3', ['kmod-nf-conntrack-netlink', 'libmnl0'])
        self.assertEqual(conntrack_kept, ['libmnl0'])
        self.assertEqual(conntrack_dropped, ['kmod-nf-conntrack-netlink'])
        shellsync_kept, shellsync_dropped = assembly.strip_vendor_kernel_deps(
            'shellsync', ['kmod-macvlan', 'libc', 'libpthread'])
        self.assertEqual(shellsync_kept, ['libc', 'libpthread'])
        self.assertEqual(shellsync_dropped, ['kmod-macvlan'])
        unrelated_kept, unrelated_dropped = assembly.strip_vendor_kernel_deps(
            'unrelated', ['kmod-macvlan', 'libc'])
        self.assertEqual(unrelated_kept, ['kmod-macvlan', 'libc'])
        self.assertEqual(unrelated_dropped, [])
        self.assertIn('libnetfilter-conntrack3', assembly.REMOVE_FROM_BASE)
        self.assertIn('shellsync', assembly.ADAPTED_PACKAGES)

    def test_docker_extra_extension_is_adapted_not_dropped(self):
        self.assertIn('iptables-mod-extra', assembly.ADAPTED_PACKAGES)
        kept, dropped = assembly.strip_vendor_kernel_deps(
            'iptables-mod-extra', ['libc', 'libxtables12', 'kmod-ipt-extra'])
        self.assertEqual(kept, ['libc', 'libxtables12'])
        self.assertEqual(dropped, ['kmod-ipt-extra'])
        unrelated, dropped = assembly.strip_vendor_kernel_deps(
            'unrelated', ['kmod-ipt-extra'])
        self.assertEqual(unrelated, ['kmod-ipt-extra'])
        self.assertEqual(dropped, [])

    def test_managed_modemmanager_is_version_pinned_for_apk_solver(self):
        # A local APK plus an unversioned request lets the newer stock feed win.
        requests = [dep for dep in assembly.REQUESTED
                    if assembly.dep_name(dep) == 'modemmanager']
        self.assertEqual(requests, ['modemmanager=1.22.0-r2512'])

    def test_community_ipks_are_not_requested(self):
        self.assertFalse(set(assembly.REQUESTED) & set(assembly.OMITTED))
        workflow = (BASE / '.github/workflows/build-2512-split-rom.yml').read_text()
        self.assertIn("community_run: ''", workflow)
        self.assertIn('immortalwrt-sdk-25.12.1-armsr-armv8_gcc-14.3.0_musl', workflow)
        self.assertIn('managed_mm_run: ${{ inputs.managed_mm_run || github.run_id }}', workflow)
        self.assertIn('fakeroot', workflow)
        self.assertIn("subprocess.run(['fakeroot', 'sh', '-ec', shell], check=True)",
                      (BASE / 'scripts/assemble-2512.py').read_text())

    def test_apk_repository_indexes_are_refreshed_before_install(self):
        import tempfile
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            cache = root / 'var/cache/apk'
            cache.mkdir(parents=True)
            stale = cache / 'packages.adb'
            stale.write_bytes(b'stale index')
            package = cache / 'preserved.apk'
            package.write_bytes(b'package cache')
            packages = assembly.ApkPackages(root, Path('/not/executed'), Path('/not/executed'))
            with patch.object(packages, 'command') as command:
                packages.refresh_repository_indexes()
            self.assertFalse(stale.exists())
            self.assertTrue(package.exists())
            command.assert_called_once_with('--force-refresh', 'update')

    def test_accounts_group_only_and_alternatives_are_applied_idempotently(self):
        import tempfile
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'etc').mkdir()
            (root / 'etc/passwd').write_text('root:x:0:0:root:/root:/bin/ash\n')
            (root / 'etc/group').write_text('root:x:0:\n')
            metadata = root / 'lib/apk/packages'
            metadata.mkdir(parents=True)
            (metadata / 'dbus.rusers').write_text('dbus=91:dbus=91\n:dialout=20\n')
            (metadata / 'a.alternatives').write_text('100:/usr/bin/tool:/bin/old\n')
            (metadata / 'b.alternatives').write_text('200:/usr/bin/tool:/bin/new\n')
            packages = assembly.ApkPackages(root, Path('/not/executed'), Path('/not/executed'))
            packages.accounts_and_alternatives()
            packages.accounts_and_alternatives()
            self.assertEqual((root / 'etc/passwd').read_text().count('dbus:x:91:91:'), 1)
            self.assertEqual((root / 'etc/group').read_text().count('dialout:x:20:'), 1)
            self.assertEqual(str((root / 'usr/bin/tool').readlink()), '/bin/new')

    def test_dynamic_package_accounts_match_openwrt_allocation(self):
        import tempfile
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'etc').mkdir()
            (root / 'etc/passwd').write_text('root:x:0:0:root:/root:/bin/ash\nother:x:32768:1::/:/bin/false\n')
            (root / 'etc/group').write_text('root:x:0:\nother:x:32768:')
            (root / 'etc/shadow').write_text('root:*:0:0:99999:7:::\n')
            metadata = root / 'lib/apk/packages'
            metadata.mkdir(parents=True)
            (metadata / 'dockerd.rusers').write_text('docker:docker\n')
            packages = assembly.ApkPackages(root, Path('/not/executed'), Path('/not/executed'))
            packages.accounts_and_alternatives()
            packages.accounts_and_alternatives()
            self.assertEqual((root / 'etc/passwd').read_text().count(
                'docker:x:32769:32769:docker:/var/run/docker:/bin/false\n'), 1)
            self.assertEqual((root / 'etc/group').read_text().count('docker:x:32769:docker\n'), 1)
            self.assertEqual((root / 'etc/shadow').read_text().count('docker:x:0:0:99999:7:::\n'), 1)

    def test_25_router_preseeds_current_odhcpd_paths_without_changing_24(self):
        import tempfile
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            from unittest.mock import patch
            with patch.object(assembly.a, 'VERSION', assembly.VERSION):
                assembly.a.install_wayne_router(root, BASE)
            dhcp = (root / 'etc/config/dhcp').read_text()
            self.assertIn("option piodir '/tmp/odhcpd-piodir'", dhcp)
            self.assertIn("option hostsdir '/tmp/hosts'", dhcp)
            self.assertIn("option leasefile '/tmp/odhcpd.leases'", dhcp)
            self.assertNotIn('option piofolder', dhcp)
            source = (BASE / 'overlay-openwrt/etc/config/dhcp').read_text()
            self.assertIn("option piofolder '/tmp/odhcpd-piofolder'", source)

    def test_same_kernel_and_same_packers_are_reused(self):
        workflow = (BASE / '.github/workflows/build-2512-split-rom.yml').read_text()
        self.assertIn('uses: ./.github/workflows/build-2410-split-rom.yml', workflow)
        self.assertIn('source_run: ${{ inputs.source_run }}', workflow)
        self.assertNotIn('kernel_ref:', workflow)


if __name__ == '__main__':
    unittest.main()
