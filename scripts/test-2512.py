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
    def test_sms_manager_is_native_noarch_payload_not_an_omitted_app(self):
        import io
        import tarfile
        self.assertNotIn('luci-app-sms-manager', assembly.OMITTED)
        self.assertIn('sms-tool', assembly.REQUESTED)
        self.assertRegex(assembly.SMS_SOURCE_SHA256, r'^[0-9a-f]{64}$')
        # Only architecture-independent data may cross the package-format boundary.
        def archive(name, data):
            output = io.BytesIO()
            with tarfile.open(fileobj=output, mode='w:gz') as tar:
                entry = tarfile.TarInfo(name)
                entry.size = len(data)
                tar.addfile(entry, io.BytesIO(data))
            return output.getvalue()
        import tempfile
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            payload = archive('data.tar.gz', archive('www/luci-static/resources/view/modem/sms_manager_readsms.js', b'return view.extend({});'))
            assembly.extract_sms_payload(payload, root)
            self.assertTrue((root / 'www/luci-static/resources/view/modem/sms_manager_readsms.js').is_file())
            for name, data in [('../escaped', b'x'), ('usr/bin/foreign', b'\x7fELFbinary')]:
                with self.assertRaises(ValueError):
                    assembly.extract_sms_payload(archive('data.tar.gz', archive(name, data)), root)
        self.assertIn('self.build_sms_apk(temp)', (BASE / 'scripts/assemble-2512.py').read_text())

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
        tailscale_kept, tailscale_dropped = assembly.strip_vendor_kernel_deps(
            'tailscale', ['ca-bundle', 'kmod-tun', 'libc'])
        self.assertEqual(tailscale_kept, ['ca-bundle', 'libc'])
        self.assertEqual(tailscale_dropped, ['kmod-tun'])
        self.assertIn('tailscale', assembly.ADAPTED_PACKAGES)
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

    def test_mesh_capable_full_wpad_requested(self):
        self.assertIn('wpad-mbedtls', assembly.REQUESTED)
        self.assertFalse(any(name.startswith('wpad-basic') for name in assembly.REQUESTED))

    def test_managed_modemmanager_is_version_pinned_for_apk_solver(self):
        # A local APK plus an unversioned request lets the newer stock feed win.
        requests = [dep for dep in assembly.REQUESTED
                    if assembly.dep_name(dep) == 'modemmanager']
        self.assertEqual(requests, ['modemmanager=1.22.0-r2512'])

    def test_checksum_pinned_community_apks_are_requested_not_omitted(self):
        self.assertEqual(assembly.OMITTED, [])
        for package in assembly.COMMUNITY_PACKAGES:
            self.assertTrue(package['file'].endswith('.apk'))
            self.assertIn(package['name'] + '=' + package['version'], assembly.REQUESTED)
        workflow = (BASE / '.github/workflows/build-2512-split-rom.yml').read_text()
        self.assertIn("community_run: ''", workflow)
        self.assertIn('immortalwrt-sdk-25.12.1-armsr-armv8_gcc-14.3.0_musl', workflow)
        self.assertIn('managed_mm_run: ${{ inputs.managed_mm_run || github.run_id }}', workflow)
        self.assertIn('fakeroot', workflow)
        self.assertIn("subprocess.run(['fakeroot', 'sh', '-ec', shell], check=True)",
                      (BASE / 'scripts/assemble-2512.py').read_text())

    def test_theme_feed_is_pinned_and_shipped_with_its_public_key(self):
        import tempfile
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            other = root / 'etc/apk/repositories.d/other.list'
            other.parent.mkdir(parents=True)
            other.write_text('https://example.invalid/unchanged/packages.adb\n')
            packages = assembly.ApkPackages(root, Path('/not/executed'), Path('/not/executed'))
            packages.configure_theme_feed()
            self.assertEqual((other.parent / 'wayne-themes.list').read_text(), assembly.THEME_FEED + '\n')
            self.assertEqual(other.read_text(), 'https://example.invalid/unchanged/packages.adb\n')
            self.assertRegex(assembly.THEME_FEED_COMMIT, r'^[0-9a-f]{40}$')
            self.assertIn('/' + assembly.THEME_FEED_COMMIT + '/apk/25.12/noarch/', assembly.THEME_FEED)
            self.assertEqual((root / 'etc/apk/keys/wayne-themes.pem').read_bytes(),
                             (BASE / 'scripts/keys/wayne-themes.pem').read_bytes())
            for name, version in assembly.THEME_PACKAGES.items():
                self.assertNotIn(name, assembly.OMITTED)
                self.assertIn(name + '=' + version, assembly.REQUESTED)
            # The shared installer supplies the same first-boot shadcn selection
            # as 24, after the upstream 30_luci-theme-* defaults.
            assembly.a.install_wayne_dashboard(BASE, root)
            defaults = (root / 'etc/uci-defaults/99-wayne-dashboard').read_text()
            self.assertIn("uci -q set luci.main.mediaurlbase='/luci-static/shadcn'", defaults)

    def test_prepare_adds_signed_theme_feed_before_refresh_without_touching_mm(self):
        import tempfile
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for directory in ('lib/apk/db', 'lib/apk/packages', 'etc/apk/repositories.d'):
                (root / directory).mkdir(parents=True)
            db = root / 'lib/apk/db/installed'
            db.write_text('P:kernel\nV:6.12\n\nP:wpad-basic-mbedtls\nV:1\n\nP:modemmanager\nV:1.22.0-r2512\n\n')
            (root / 'etc/apk/world').write_text('kernel\nwpad-basic-mbedtls\nmodemmanager=1.22.0-r2512\n')
            packages = assembly.ApkPackages(root, Path('/not/executed'), Path('/not/executed'))
            def refreshed(*args):
                self.assertEqual(args, ('--force-refresh', 'update'))
                self.assertTrue((root / 'etc/apk/keys/wayne-themes.pem').is_file())
                self.assertEqual((root / 'etc/apk/repositories.d/wayne-themes.list').read_text(),
                                 assembly.THEME_FEED + '\n')
            with patch.object(packages, 'command', side_effect=refreshed) as command:
                packages.prepare()
            command.assert_called_once()
            self.assertNotIn('P:kernel', db.read_text())
            self.assertNotIn('P:wpad-basic', db.read_text())
            self.assertIn('P:modemmanager\nV:1.22.0-r2512', db.read_text())
            self.assertEqual((root / 'etc/apk/world').read_text(), 'modemmanager=1.22.0-r2512\n')

    def test_theme_gate_requires_native_noarch_records_and_real_assets(self):
        import tempfile
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            db = root / 'lib/apk/db/installed'
            db.parent.mkdir(parents=True)
            records = '\n\n'.join('P:' + name + '\nV:' + version + '\nA:noarch'
                                  for name, version in assembly.THEME_PACKAGES.items()) + '\n\n'
            db.write_text(records)
            packages = assembly.ApkPackages(root, Path('/not/executed'), Path('/not/executed'))
            with self.assertRaisesRegex(ValueError, 'Missing theme asset'):
                packages.verify_themes()
            for theme in ('aurora', 'shadcn'):
                for asset in ('www/luci-static/' + theme + '/main.css',
                              'usr/share/ucode/luci/template/themes/' + theme + '/header.ut'):
                    path = root / asset
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text('test asset')
            packages.verify_themes()
            for invalid in (records.replace('A:noarch', 'A:aarch64_generic', 1),
                            records.replace('V:1.4.4-r20261209', 'V:0-r0'), ''):
                db.write_text(invalid)
                with self.assertRaisesRegex(ValueError, 'Missing or unexpected 25 noarch theme APK'):
                    packages.verify_themes()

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
