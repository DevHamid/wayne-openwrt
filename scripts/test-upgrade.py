#!/usr/bin/env python3
"""Offline upgrade contracts; all device entrypoints are fixture-isolated."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
import time
import unittest

BASE = Path(__file__).resolve().parents[1]


class ContainerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.boot = self.root / 'boot.img'
        self.rootfs = self.root / 'rootfs.tar.gz'
        self.image = self.root / 'update.bin'
        self.boot.write_bytes(b'ANDROID!fixture-boot')
        self.rootfs.write_bytes(b'fixture-rootfs')
        subprocess.run([sys.executable, str(BASE / 'scripts/make-sysupgrade-bin.py'),
                        str(self.boot), str(self.rootfs), str(self.image)],
                       check=True, capture_output=True)

    def run_wrapper(self):
        # Use the host's real byte decoder via a BusyBox dispatcher fixture.
        # Deliberately omit standalone od: production only bundles busybox-static.
        tools = self.root / 'tools'
        tools.mkdir()
        (tools / 'od').write_text('#!/bin/sh\nexit 127\n')
        (tools / 'od').chmod(0o755)
        bb = self.root / 'busybox-static'
        bb.write_text('#!/bin/sh\nexec /usr/bin/"$@"\n')
        bb.chmod(0o755)
        ota = self.root / 'ota'
        ota.write_text('''#!/bin/sh
set -eu
cp "$1" "$CAPTURE"
for key in version boot_url rootfs_url boot_sha256 rootfs_sha256; do
    grep -q "^$key=." "$1" || exit 40
done
for part in boot rootfs; do
    url=$(sed -n "s/^${part}_url=//p" "$1")
    sha=$(sed -n "s/^${part}_sha256=//p" "$1")
    test "$(sha256sum "${url#file://}" | cut -d' ' -f1)" = "$sha"
done
exit "${OTA_STATUS:-0}"
''')
        ota.chmod(0o755)
        source = (BASE / 'overlay-openwrt/usr/lib/wayne/wayne-sysupgrade').read_text()
        source = source.replace('/usr/sbin/wayne-ota', str(ota))
        busybox = os.environ.get('BB_HOST', str(bb))
        source = source.replace('/bin/busybox-static', busybox)
        source = source.replace('/tmp/wayne-sysupgrade.', str(self.root / 'extract.'))
        wrapper = self.root / 'wrapper'
        wrapper.write_text(source)
        env = dict(os.environ, PATH=str(tools) + ':' + os.environ['PATH'],
                   CAPTURE=str(self.root / 'MANIFEST'))
        shell = [busybox, 'sh'] if 'BB_HOST' in os.environ else ['sh']
        return subprocess.run(shell + [str(wrapper), str(self.image)], env=env,
                              capture_output=True, text=True, timeout=10)

    def test_unsupported_container_versions_never_reach_ota(self):
        data = bytearray(self.image.read_bytes())
        struct.pack_into('<I', data, 8, 2)
        self.image.write_bytes(data)
        result = self.run_wrapper()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('unsupported version', result.stderr)
        self.assertFalse((self.root / 'MANIFEST').exists())

    def test_trailing_data_never_reaches_ota(self):
        self.image.write_bytes(self.image.read_bytes() + b'extra')
        result = self.run_wrapper()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('length mismatch', result.stderr)
        self.assertFalse((self.root / 'MANIFEST').exists())

    def test_corrupt_payload_never_reaches_ota(self):
        data = bytearray(self.image.read_bytes())
        data[-1] ^= 1
        self.image.write_bytes(data)
        result = self.run_wrapper()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('SHA mismatch', result.stderr)
        self.assertFalse((self.root / 'MANIFEST').exists())

    def test_packer_roundtrip_hands_ota_key_value_manifest(self):
        result = self.run_wrapper()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        manifest = (self.root / 'MANIFEST').read_text()
        self.assertIn('boot_sha256=' + hashlib.sha256(self.boot.read_bytes()).hexdigest(), manifest)
        self.assertEqual(list(self.root.glob('extract.*')), [], 'temporary payload leaked')


class OtaTests(unittest.TestCase):
    def test_backup_preserves_entire_old_boot_when_new_image_is_smaller(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            old = root / 'boot'
            original = b'old-image' * 262144
            old.write_bytes(original)
            (root / 'boot.img.new').write_bytes(b'ANDROID!smaller-new-image')
            sysdir = root / 'sys' / 'boot'
            sysdir.mkdir(parents=True)
            (sysdir / 'size').write_text(str(len(original) // 512) + '\n')
            source = (BASE / 'overlay-openwrt/usr/sbin/wayne-ota').read_text()
            block = source[source.index('# Never ship'):source.index('log "writing new boot image"')]
            block = block.replace('/sys/class/block/', str(root / 'sys') + '/')
            result = subprocess.run(['sh', '-ec', 'log() { :; }; die() { exit 1; };\n' + block],
                                    env=dict(os.environ, BOOT_DEV=str(old), OTA_DIR=str(root)),
                                    capture_output=True, text=True, timeout=5)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual((root / 'boot.prev').stat().st_size, len(original), 'old boot backup truncated to NEW image length')
            self.assertEqual((root / 'boot.prev').read_bytes(), original)

    def test_config_archive_is_staged_privately_before_boot_write(self):
        import tarfile
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'etc').mkdir()
            (root / 'etc/custom').write_text('keep-me')
            archive = root / 'backup.tgz'
            with tarfile.open(archive, 'w:gz') as tf:
                tf.add(root / 'etc', arcname='etc')
            stage = root / 'stage'
            stage.mkdir()
            source = (BASE / 'overlay-openwrt/usr/sbin/wayne-ota').read_text()
            block = source[source.index('# Stage the native sysupgrade'):source.index('log "writing new boot image"')]
            env = dict(os.environ, OTA_DIR=str(stage), WAYNE_SAVE_CONFIG='1', WAYNE_CONFIG_ARCHIVE=str(archive))
            def run():
                return subprocess.run(['sh', '-ec', 'die() { echo "$*" >&2; exit 1; };\n' + block],
                                      env=env, capture_output=True, text=True)
            result = run()
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual((stage / 'config.tgz').read_bytes(), archive.read_bytes())
            self.assertEqual((stage / 'config.tgz').stat().st_mode & 0o777, 0o600)
            archive.write_bytes(b'corrupt')
            result = run()
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('config archive unreadable', result.stderr)
            env['WAYNE_SAVE_CONFIG'] = '0'
            result = run()
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertFalse((stage / 'config.tgz').exists())

    def test_missing_loader_is_rejected_before_boot_write(self):
        import tarfile
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            tools = root / 'tools'
            tools.mkdir()
            for name, body in {'id': 'echo 0', 'df': "printf 'header\\nfixture 1 1 999999 1%% /\\n'",
                               'sync': ':', 'reboot': 'exit 0'}.items():
                p = tools / name
                p.write_text('#!/bin/sh\n' + body + '\n')
                p.chmod(0o755)
            dev = root / 'dev'
            dev.mkdir()
            for number, name in ((1, 'boot'), (2, 'system')):
                sysdir = root / 'sys' / f'mmcblk0p{number}'
                sysdir.mkdir(parents=True)
                (sysdir / 'uevent').write_text('PARTNAME=' + name + '\n')
                (sysdir / 'size').write_text('4096\n')
                (dev / sysdir.name).write_bytes(b'old-boot' * 1024)
            boot = root / 'new.img'
            boot.write_bytes(b'ANDROID!new-boot')
            payload = root / 'payload'
            (payload / 'sbin').mkdir(parents=True)
            (payload / 'etc').mkdir()
            (payload / 'sbin/init').write_text('#!/bin/sh\n')
            (payload / 'etc/wayne-build.json').write_text('{}')
            archive = root / 'rootfs.tar.gz'
            with tarfile.open(archive, 'w:gz') as tf:
                tf.add(payload, arcname='.')
            manifest = root / 'MANIFEST'
            manifest.write_text('version=test\nboot_url=' + str(boot) + '\nrootfs_url=' + str(archive) +
                                '\nboot_sha256=' + hashlib.sha256(boot.read_bytes()).hexdigest() +
                                '\nrootfs_sha256=' + hashlib.sha256(archive.read_bytes()).hexdigest() + '\n')
            source = (BASE / 'overlay-openwrt/usr/sbin/wayne-ota').read_text()
            source = source.replace('OTA_DIR=/wayne-ota', 'OTA_DIR=' + str(root / 'stage'))
            source = source.replace('/sys/class/block/', str(root / 'sys') + '/')
            source = source.replace("'/dev/%s", "'" + str(dev) + '/%s')
            source = source.replace('[ -b "$BOOT_DEV" ]', '[ -f "$BOOT_DEV" ]')
            script = root / 'ota.sh'
            script.write_text(source)
            original = (dev / 'mmcblk0p1').read_bytes()
            result = subprocess.run(['sh', str(script), str(manifest)], capture_output=True,
                                    text=True, timeout=10,
                                    env=dict(os.environ, PATH=str(tools) + ':' + os.environ['PATH']))
            self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn('missing ./lib/ld-musl-aarch64.so.1', result.stderr)
            self.assertEqual((dev / 'mmcblk0p1').read_bytes(), original)


class BootstrapOtaTests(unittest.TestCase):
    def setUp(self):
        # GitHub Actions /tmp is mounted noexec; wrapper scripts must live on a
        # regular filesystem. Use a scratch dir under the repo instead.
        self.temp = tempfile.TemporaryDirectory(dir=str(BASE))
        self.addCleanup(self.temp.cleanup)

    def run_block(self, root, flag, valid=False, config_archive=False,
                  corrupt_config=False, save_config=True):
        import tarfile
        source = (BASE / 'overlay-system/init').read_text()
        block = source[source.index('# --- 3b.'):source.index('[ -x "$MNT/sbin/init" ]')]
        (root / 'ram').mkdir()
        mnt = root / 'system'
        (mnt / 'wayne-ota').mkdir(parents=True)
        if valid:
            payload = root / 'payload'
            for name in ('sbin', 'etc', 'lib'):
                (payload / name).mkdir(parents=True)
            (payload / 'sbin/init').write_text('#!/bin/sh\n')
            (payload / 'sbin/init').chmod(0o755)
            (payload / 'etc/wayne-build.json').write_text('{}')
            (payload / 'lib/ld-musl-aarch64.so.1').touch()
            archive = mnt / 'wayne-ota/rootfs.tar.gz'
            with tarfile.open(archive, 'w:gz') as tf:
                tf.add(payload, arcname='.')
            flag = 'version=test\nrootfs_sha256=' + hashlib.sha256(archive.read_bytes()).hexdigest() + '\n'
        if config_archive:
            config = root / 'config'
            (config / 'etc/dropbear').mkdir(parents=True)
            (config / 'etc/dropbear/host-key').write_text('user-host-key')
            (config / 'etc/custom').write_text('user-custom')
            (config / 'etc/custom').chmod(0o600)
            archive = mnt / 'wayne-ota/config.tgz'
            with tarfile.open(archive, 'w:gz') as tf:
                tf.add(config / 'etc', arcname='etc')
            flag += 'config_sha256=' + hashlib.sha256(archive.read_bytes()).hexdigest() + '\n'
            if corrupt_config:
                archive.write_bytes(b'corrupt')
        if not save_config:
            (mnt / 'etc/config').mkdir(parents=True)
            (mnt / 'etc/config/old').write_text('old')
            flag += 'preserve_config=0\n'
        (mnt / 'wayne-ota/install.flag').write_text(flag)
        tools = root / 'tools'
        tools.mkdir()
        (tools / 'sync').write_text('#!/bin/sh\nexit 127\n')
        (tools / 'sync').chmod(0o755)
        bb = root / 'busybox-static'
        bb.write_text('#!/bin/sh\necho "$*" >> "$STATIC_CALLS"\ntest "$1" = sync\n')
        bb.chmod(0o755)
        block = block.replace('/bin/busybox-static', str(bb))
        block = block.replace('/tmp/', str(root / 'ram') + '/')
        block = block.replace('/dev/console', str(root / 'console'))
        return subprocess.run(['sh', '-c', 'bootstrap_fatal() { echo "$*" >&2; exit 3; };\n' + block],
                              env=dict(os.environ, MNT=str(mnt), STATIC_CALLS=str(root / 'sync-calls'),
                                       PATH=str(tools) + ':' + os.environ['PATH']),
                              capture_output=True, text=True, timeout=5)

    def test_staged_archive_restores_non_uci_config(self):
        root = Path(self.temp.name)
        result = self.run_block(root, '', valid=True, config_archive=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((root / 'system/etc/dropbear/host-key').read_text(), 'user-host-key')
        self.assertEqual((root / 'system/etc/custom').read_text(), 'user-custom')
        self.assertEqual((root / 'system/etc/custom').stat().st_mode & 0o777, 0o600)
        self.assertFalse((root / 'ram/sysupgrade-config.tgz').exists())

    def test_corrupt_staged_config_aborts_before_tree_replacement(self):
        root = Path(self.temp.name)
        result = self.run_block(root, '', valid=True, config_archive=True, corrupt_config=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('config checksum', result.stderr)
        self.assertTrue((root / 'system/wayne-ota/install.flag').exists())

    def test_no_config_request_does_not_restore_old_uci(self):
        root = Path(self.temp.name)
        result = self.run_block(root, '', valid=True, save_config=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse((root / 'system/etc/config/old').exists())

    def test_install_syncs_with_the_bundled_static_busybox(self):
        root = Path(self.temp.name)
        result = self.run_block(root, '', valid=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue((root / 'sync-calls').exists(), 'bootstrap lacks a standalone sync applet')
        self.assertEqual((root / 'sync-calls').read_text().splitlines(), ['sync', 'sync'])

    def test_flag_values_are_not_executed_as_shell(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            marker = root / 'executed'
            result = self.run_block(root, f'version=$(touch {marker})\nrootfs_sha256=x\n')
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(marker.exists(), 'install.flag was executed as root shell code')


class PlatformHookTests(unittest.TestCase):
    """Native sysupgrade platform hooks (overlay-openwrt/lib/upgrade/platform.sh).

    These run the real hook file under the host shell against a generated
    WAYNEUP1 container. No block device is touched: platform_check_image must be
    a pure header read, which is exactly what these tests assert.
    """

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.boot = self.root / 'boot.img'
        self.rootfs = self.root / 'rootfs.tar.gz'
        self.image = self.root / 'wayne-sysupgrade.bin'
        self.boot.write_bytes(b'ANDROID!fixture-boot')
        self.rootfs.write_bytes(b'fixture-rootfs')
        subprocess.run([sys.executable, str(BASE / 'scripts/make-sysupgrade-bin.py'),
                        str(self.boot), str(self.rootfs), str(self.image)],
                       check=True, capture_output=True)

    def byte_reader_tools(self, od=False, hexdump=True):
        """Isolated PATH: do not accidentally use the host's missing applet."""
        tools = Path(tempfile.mkdtemp(dir=self.root))
        for name in ('dd', 'wc', 'awk') + (('od',) if od else ()):
            target = shutil.which(name)
            self.assertIsNotNone(target, f'host test prerequisite missing: {name}')
            assert target is not None
            (tools / name).symlink_to(target)
        if hexdump:
            decoder = tools / 'hexdump'
            # Hosts need not ship hexdump. Model only its decimal-byte CLI;
            # device/rootfs checks use the actual BusyBox applet.
            decoder.write_text('#!' + sys.executable + '\n'
                               'import sys\n'
                               'assert sys.argv[1:] == ["-v", "-e", \'1/1 "%d\\\\n"\']\n'
                               'for byte in sys.stdin.buffer.read(): print(byte if byte < 128 else byte - 256)\n')
            decoder.chmod(0o755)
        return tools

    def run_hook(self, function, *args, tools=None, env_extra=None):
        """Source the real platform.sh and call one hook; report rc + output."""
        source = (BASE / 'overlay-openwrt/lib/upgrade/platform.sh').read_text()
        # Re-point the wrapper at a sentinel so platform_do_upgrade can be
        # exercised without any wayne-ota on the host.
        source = source.replace("WAYUP_WRAPPER=/usr/lib/wayne/wayne-sysupgrade",
                                "WAYUP_WRAPPER=" + str(self.root / 'wrapper'))
        wrapper = self.root / 'wrapper'
        wrapper.write_text('#!/bin/sh\nprintf \'wrapper:%s\\n\' "$1" >> "$WRAPPER_CALLS"\n')
        wrapper.chmod(0o755)
        calls = self.root / 'wrapper-calls'
        script = self.root / 'hook.sh'
        script.write_text(source + '\n' + function + ' "$@"\n')
        env = dict(os.environ, WRAPPER_CALLS=str(calls))
        env.pop('WAYNE_PROVENANCE', None)
        env.pop('WAYNE_ALLOW_CROSS_RELEASE', None)
        if env_extra:
            env.update(env_extra)
        if tools is not None:
            env['PATH'] = str(tools)
        result = subprocess.run(['/bin/sh', str(script), *args], env=env,
                                capture_output=True, text=True, timeout=10)
        seen = calls.read_text() if calls.exists() else ''
        return result, seen

    def image_for_lane(self, lane, dot_prefix=True):
        """A container whose rootfs payload really carries etc/wayne-build.json.

        The assembler stores members as './etc/...', so that is the default
        fixture layout; the bare-name variant covers hand-built payloads.
        """
        tree = Path(tempfile.mkdtemp(dir=self.root))
        (tree / 'etc').mkdir()
        (tree / 'etc/wayne-build.json').write_text(
            json.dumps({'rootfs': lane, 'kernel_sha256': 'x'}, indent=2) + '\n')
        rootfs = self.root / f'rootfs-{lane}-{int(dot_prefix)}.tar.gz'
        with tarfile.open(rootfs, 'w:gz') as archive:
            if dot_prefix:
                archive.add(tree, arcname='.')
            else:
                archive.add(tree / 'etc', arcname='etc')
        image = self.root / f'image-{lane}-{int(dot_prefix)}.bin'
        subprocess.run([sys.executable, str(BASE / 'scripts/make-sysupgrade-bin.py'),
                        str(self.boot), str(rootfs), str(image)],
                       check=True, capture_output=True)
        return image

    def provenance_for_lane(self, lane):
        path = self.root / f'wayne-build-{lane}.json'
        path.write_text(json.dumps({'rootfs': lane}, indent=2) + '\n')
        return {'WAYNE_PROVENANCE': str(path)}

    def test_cross_release_image_is_refused_before_any_write(self):
        """A 24.10 container must not install over a 25.12 system."""
        image = self.image_for_lane('24.10.4')
        env = self.provenance_for_lane('25.12.1')
        result, seen = self.run_hook('platform_check_image', str(image), env_extra=env)
        self.assertNotEqual(result.returncode, 0, 'cross-lane image was accepted')
        self.assertIn('24.10', result.stderr)
        self.assertIn('25.12.1', result.stderr)
        self.assertEqual(seen, '', 'cross-lane image reached wayne-ota')
        # Same guard on the write path, not just --test.
        result, seen = self.run_hook('platform_do_upgrade', str(image), env_extra=env)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(seen, '', 'cross-lane image reached wayne-ota')

    def test_same_lane_image_is_accepted(self):
        for running, image in (('25.12.1', '25.12.1'), ('24.10.4', '24.10.4'),
                               ('24.10.4', '24.10.5')):
            with self.subTest(running=running, image=image):
                env = self.provenance_for_lane(running)
                result, _ = self.run_hook('platform_check_image',
                                          str(self.image_for_lane(image)), env_extra=env)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_cross_release_override_is_explicit(self):
        env = self.provenance_for_lane('25.12.1')
        env['WAYNE_ALLOW_CROSS_RELEASE'] = '1'
        result, _ = self.run_hook('platform_check_image',
                                  str(self.image_for_lane('24.10.4')), env_extra=env)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_lane_check_degrades_when_manifest_is_absent(self):
        """Payloads without a provenance file (fixtures, old images) still pass."""
        result, _ = self.run_hook('platform_check_image', str(self.image),
                                  env_extra=self.provenance_for_lane('25.12.1'))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_lane_is_read_with_and_without_dot_prefix(self):
        """Shipped payloads use './etc/...'; a bare-name payload must also work."""
        env = self.provenance_for_lane('25.12.1')
        for dot in (True, False):
            with self.subTest(dot_prefix=dot):
                image = self.image_for_lane('24.10.4', dot_prefix=dot)
                result, _ = self.run_hook('platform_check_image', str(image), env_extra=env)
                self.assertNotEqual(result.returncode, 0,
                                    f'lane not read from payload (dot_prefix={dot})')

    def test_image_check_without_od_uses_hexdump(self):
        tools = self.byte_reader_tools()
        result, seen = self.run_hook('platform_check_image', str(self.image), tools=tools)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(seen, '')
        # The same reader is sourced by /usr/libexec/validate_firmware_image.
        for offset, value, message in ((8, 2, 'version'), (20, 1, 'reserved'),
                                       (12, 4096, 'length mismatch')):
            with self.subTest(offset=offset):
                bad = bytearray(self.image.read_bytes())
                struct.pack_into('<I', bad, offset, value)
                path = self.root / f'bad-hexdump-{offset}.bin'
                path.write_bytes(bad)
                result, seen = self.run_hook('platform_check_image', str(path), tools=tools)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(message, result.stderr)
                self.assertEqual(seen, '')

    def test_u32_hexdump_composes_all_four_little_endian_bytes(self):
        tools = self.byte_reader_tools()
        data = self.root / 'u32'
        for value in (0, 1, 0x12345678, 15540224, 197610460, 0x80ED80FF, 0xFFFFFFFF):
            with self.subTest(value=value):
                data.write_bytes(b'prefix' + struct.pack('<I', value))
                result, _ = self.run_hook('wayup_read_u32', str(data), '6', tools=tools)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.strip(), str(value))
        data.write_bytes(b'prefix' + b'\x01\x00\x00')
        result, _ = self.run_hook('wayup_read_u32', str(data), '6', tools=tools)
        self.assertNotEqual(result.returncode, 0, 'incomplete u32 accepted')

    def test_u32_prefers_od_when_both_decoders_are_present(self):
        tools = self.byte_reader_tools(od=True)
        (tools / 'hexdump').write_text('#!/bin/sh\nexit 99\n')
        result, _ = self.run_hook('wayup_read_u32', str(self.image), '8', tools=tools)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), '1')

    def test_u32_fails_when_no_byte_decoder_is_present(self):
        result, _ = self.run_hook('wayup_read_u32', str(self.image), '8',
                                  tools=self.byte_reader_tools(hexdump=False))
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, '')

    def test_valid_wayneup1_container_passes_image_check(self):
        result, _ = self.run_hook('platform_check_image', str(self.image))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_check_is_pure_header_read_and_never_calls_the_wrapper(self):
        before = self.image.read_bytes()
        result, seen = self.run_hook('platform_check_image', str(self.image))
        self.assertEqual(result.returncode, 0)
        self.assertEqual(self.image.read_bytes(), before, 'image check modified the image')
        self.assertEqual(seen, '', 'image check invoked the upgrade wrapper')

    def test_test_flag_path_writes_nothing(self):
        # sysupgrade --test reaches only platform_check_image; assert it accepts
        # a container whose payloads are NOT valid images (no boot write).
        result, seen = self.run_hook('platform_check_image', str(self.image))
        self.assertEqual(result.returncode, 0)
        self.assertEqual(seen, '')

    def test_stock_openwrt_image_is_rejected(self):
        stock = self.root / 'stock.bin'
        stock.write_bytes(b'openwrt' + b'\x00' * 300)
        result, seen = self.run_hook('platform_check_image', str(stock))
        self.assertNotEqual(result.returncode, 0, 'stock image accepted')
        self.assertIn('bad magic', result.stderr)
        self.assertEqual(seen, '')

    def test_truncated_container_is_rejected(self):
        truncated = self.root / 'trunc.bin'
        truncated.write_bytes(self.image.read_bytes()[:-1])
        result, _ = self.run_hook('platform_check_image', str(truncated))
        self.assertNotEqual(result.returncode, 0, 'truncated container accepted')
        self.assertIn('length mismatch', result.stderr)

    def test_wrong_version_and_reserved_field_are_rejected(self):
        for offset, value, needle in ((8, 2, 'version'), (20, 1, 'reserved')):
            data = bytearray(self.image.read_bytes())
            struct.pack_into('<I', data, offset, value)
            bad = self.root / f'bad-{offset}.bin'
            bad.write_bytes(data)
            result, _ = self.run_hook('platform_check_image', str(bad))
            self.assertNotEqual(result.returncode, 0, f'offset {offset} accepted')
            self.assertIn(needle, result.stderr)

    def test_do_upgrade_delegates_the_whole_container_to_the_wrapper(self):
        result, seen = self.run_hook('platform_do_upgrade', str(self.image))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(seen, 'wrapper:' + str(self.image) + '\n',
                         'do_upgrade must pass the container path unchanged')

    def test_do_upgrade_still_gates_on_the_header_before_the_wrapper(self):
        stock = self.root / 'stock.bin'
        stock.write_bytes(b'openwrt' + b'\x00' * 300)
        result, seen = self.run_hook('platform_do_upgrade', str(stock))
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(seen, '', 'do_upgrade flashed a non-WAYNEUP1 image')

    def test_fwtool_probes_do_not_force_a_flash(self):
        # validate_firmware_image sources this file and runs the fwtool_* probes;
        # they must not mark a readable container invalid (which would demand -F).
        result, _ = self.run_hook('fwtool_check_signature', str(self.image))
        self.assertEqual(result.returncode, 0)
        result, _ = self.run_hook('fwtool_check_image', str(self.image))
        self.assertEqual(result.returncode, 0)

    def test_copy_config_is_a_safe_noop(self):
        result, _ = self.run_hook('platform_copy_config')
        self.assertEqual(result.returncode, 0)


class UpgradeRootfsGateTests(unittest.TestCase):
    def test_validator_uses_shared_hooks_and_a_shipped_byte_decoder(self):
        spec = importlib.util.spec_from_file_location('router_gate', BASE / 'scripts/check-router-rootfs.py')
        assert spec is not None and spec.loader is not None
        gate = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(gate)
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            validator = root / 'usr/libexec/validate_firmware_image'
            validator.parent.mkdir(parents=True)
            validator.write_text('#!/bin/sh\ninclude /lib/upgrade\nplatform_check_image "$1"\n')
            with self.assertRaisesRegex(AssertionError, 'od or hexdump'):
                gate.check_upgrade_validation(root)
            tool = root / 'usr/bin/hexdump'
            tool.parent.mkdir(parents=True)
            tool.write_text('fixture decoder')
            tool.chmod(0o755)
            gate.check_upgrade_validation(root)
            validator.write_text(validator.read_text() + 'dd if="$1" | od -An -tu1\n')
            with self.assertRaisesRegex(AssertionError, 'unconditional od'):
                gate.check_upgrade_validation(root)


class WorkflowTests(unittest.TestCase):
    @staticmethod
    def step(name):
        source = (BASE / '.github/workflows/build-2410-split-rom.yml').read_text()
        block = source.split('      - name: ' + name + '\n', 1)[1].split('\n      - ', 1)[0]
        return '\n'.join(line[10:] for line in block.split('        run: |\n', 1)[1].splitlines()
                         if line.startswith('          ') or not line.strip()) + '\n'

    def test_dispatch_refuses_a_tag_owned_by_another_commit(self):
        block = self.step('Tag release (dispatch with release_tag only)')
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            git = root / 'git'
            git.write_text('#!/bin/sh\ncase "$1" in\n'
                           'check-ref-format) exit 0;;\n'
                           'ls-remote) printf "%s\\trefs/tags/v9.9.9\\n" ' + 'b' * 40 + ';;\n'
                           '*) echo "$*" >> "$MUTATIONS";;\nesac\n')
            git.chmod(0o755)
            result = subprocess.run(['bash', '-c', block], capture_output=True, text=True,
                                    env=dict(os.environ, PATH=str(root) + ':' + os.environ['PATH'],
                                             RELEASE_TAG='v9.9.9', GITHUB_SHA='a' * 40,
                                             MUTATIONS=str(root / 'mutations')), timeout=5)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('points to another commit', result.stdout)
            self.assertFalse((root / 'mutations').exists())

    def test_missing_release_is_a_failed_attach_not_success(self):
        block = self.step('Attach ROM to the release (tag push)')
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for name, body in {'gh': 'exit 1', 'sleep': ':', 'seq': 'echo 1'}.items():
                command = root / name
                command.write_text('#!/bin/sh\n' + body + '\n')
                command.chmod(0o755)
            result = subprocess.run(['bash', '-c', block], capture_output=True, text=True,
                                    env=dict(os.environ, PATH=str(root) + ':' + os.environ['PATH'],
                                             GITHUB_REF_NAME='v9.9.9', GITHUB_REPOSITORY='owner/repo'), timeout=5)
            self.assertNotEqual(result.returncode, 0, 'release attachment silently succeeded without uploading assets')

    def test_dispatch_offline_does_not_inherit_branch_as_release_tag(self):
        workflow = (BASE / '.github/workflows/build-2410-split-rom.yml').read_text()
        self.assertNotIn('inputs.release_tag || github.ref_name', workflow)

    def test_stable_dispatch_publishes_assets_without_token_push_fanout(self):
        source = (BASE / '.github/workflows/build-2410-split-rom.yml').read_text()
        # Stable dispatch must itself reach a publish command, rather than rely
        # on a GITHUB_TOKEN tag push triggering docs/split-ROM (GitHub suppresses it).
        self.assertIn("if: github.event_name == 'workflow_dispatch' && inputs.release_tag != ''", source)
        self.assertIn('- name: Publish release (dispatch)', source)
        block = self.step('Publish release (dispatch)')
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            gh = root / 'gh'
            gh.write_text('#!/bin/sh\nprintf "%s\\n" "$*" >> "$CALLS"\n'
                          'case "$1 $2" in "release view") exit 1;; esac\n')
            gh.chmod(0o755)
            git = root / 'git'
            git.write_text('#!/bin/sh\ncase "$1" in describe) echo v0.1.0;; log) echo 2026-01-01;; esac\n')
            git.chmod(0o755)
            python = root / 'python3'
            python.write_text('#!/bin/sh\ntouch "$RUNNER_TEMP/notes.md"\n')
            python.chmod(0o755)
            result = subprocess.run(['bash', '-c', block], capture_output=True, text=True,
                                    env=dict(os.environ, PATH=str(root) + ':' + os.environ['PATH'],
                                             CALLS=str(root / 'calls'), RELEASE_TAG='v9.9.9',
                                             GITHUB_SHA='a' * 40, GITHUB_REPOSITORY='owner/repo',
                                             RUNNER_TEMP=str(root), LEGACY_MAP=''), timeout=5)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            calls = (root / 'calls').read_text()
            self.assertIn('release create v9.9.9', calls)
            self.assertIn('--target ' + 'a' * 40, calls)
            self.assertIn('release upload v9.9.9', calls)
            for asset in ('wayne-openwrt-rom.zip', 'rom-boot.img', 'MANIFEST', 'rootfs.tar.gz', 'wayne-sysupgrade.bin'):
                self.assertIn(asset, calls)


class WebFlashLauncherTests(unittest.TestCase):
    """LuCI flashes through a detached launcher; rpcd must not be able to kill it.

    Measured on a Wayne device with rpcd timeout 30 s: a direct
    fs.exec('/sbin/sysupgrade', args) dies at 30 s and nothing is written, while
    this launcher returns in 0 s and the install completes at 45 s.
    """

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.sysupgrade = self.root / 'sbin/sysupgrade'
        self.sysupgrade.parent.mkdir()
        self.sysupgrade.write_text(
            '#!/bin/sh\n'
            'echo "args: $*" > "%(r)s/args"\n'
            "awk '{print $6}' /proc/self/stat > \"%(r)s/session\"\n"
            "awk '{print $5}' /proc/self/stat > \"%(r)s/pgrp\"\n"
            'echo "out $*"\n'
            'sleep 3\n'
            'touch "%(r)s/done"\n' % {'r': self.root})
        self.sysupgrade.chmod(0o755)
        self.image = self.root / 'firmware.bin'
        self.image.write_bytes(b'WAYNEUP1' + b'\0' * 64)
        self.launcher = self.build(self.sysupgrade, self.image)

    def build(self, sysupgrade, image):
        source = (BASE / 'overlay-openwrt/usr/sbin/wayne-web-flash').read_text()
        source = source.replace('/sbin/sysupgrade', str(sysupgrade))
        source = source.replace('LOG=/tmp/wayne-web-flash.log', 'LOG=%s/web.log' % self.root)
        source = source.replace('IMAGE=/tmp/firmware.bin', 'IMAGE=%s' % image)
        path = self.root / 'launcher.sh'
        path.write_text(source)
        path.chmod(0o755)
        return path

    def run_launcher(self, args, launcher=None):
        started = time.time()
        result = subprocess.run(['sh', str(launcher or self.launcher)] + args,
                                capture_output=True, text=True, timeout=30)
        return result, time.time() - started

    def wait_for(self, name, timeout=10, nonempty=False):
        """Wait for a file the detached install writes.

        The child creates the file before filling it, so a reader can catch it
        empty; nonempty=True waits for content, not just existence.
        """
        path = self.root / name
        deadline = time.time() + timeout
        while time.time() < deadline:
            if path.exists() and (not nonempty or path.read_text().strip()):
                return path
            time.sleep(0.05)
        self.assertTrue(path.exists(), 'detached install never wrote %s' % name)
        self.assertTrue(path.read_text().strip(), '%s stayed empty' % name)
        return path

    def test_default_luci_vector_returns_at_once_and_finishes_detached(self):
        result, elapsed = self.run_launcher(['--force', '-u', '-k', str(self.image)])
        self.assertEqual(result.returncode, 0, result.stderr)
        # subprocess.run only returns once every writer of the pipe is gone, so
        # this also proves the install does not inherit rpcd's stdout/stderr.
        self.assertLess(elapsed, 2.0, 'launcher waited for the install (%.2fs)' % elapsed)
        self.assertFalse((self.root / 'done').exists(), 'install ran in the foreground')
        # The install is detached, so it may still be starting when the launcher
        # returns: poll instead of assuming the child has already run.
        self.assertEqual(self.wait_for('args', nonempty=True).read_text().strip(),
                         'args: --force -u -k ' + str(self.image))
        self.wait_for('done')
        self.assertIn('out --force -u -k ' + str(self.image),
                      (self.root / 'web.log').read_text(),
                      'install stdout did not go to the log instead of rpcd')

    def test_install_runs_in_its_own_session_and_process_group(self):
        self.run_launcher(['--force', '-u', '-k', str(self.image)])
        session = int(self.wait_for('session', nonempty=True).read_text())
        pgrp = int(self.wait_for('pgrp', nonempty=True).read_text())
        self.assertNotEqual(session, os.getsid(0), 'install stayed in the caller session')
        self.assertEqual(pgrp, session, 'install is not its own process group')

    def test_hostile_vectors_are_refused(self):
        for args in (['--restore-backup', '/tmp/backup.tar.gz'],
                     [str(self.root / 'firmware.bin') + '.other'],
                     ['--test', str(self.image)],
                     ['--force', '-u', '-k', str(self.image), '-x'],
                     ['--force', '-u', '-k']):
            result, elapsed = self.run_launcher(args)
            self.assertNotEqual(result.returncode, 0, args)
            self.assertLess(elapsed, 2.0)
            self.assertIn('wayne-web-flash:', result.stderr, args)
        self.assertFalse((self.root / 'done').exists())

    def test_foreign_image_never_reaches_sysupgrade(self):
        foreign = self.root / 'stock.bin'
        foreign.write_bytes(b'\0' * 64)
        launcher = self.build(self.sysupgrade, foreign)
        result, _ = self.run_launcher(['--force', '-u', '-k', str(foreign)], launcher)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('not a Wayne container', result.stderr)
        self.assertFalse((self.root / 'args').exists())

    def test_missing_image_is_refused(self):
        (self.root / 'firmware.bin').unlink()
        result, _ = self.run_launcher(['--force', '-u', '-k', str(self.image)])
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('no uploaded image', result.stderr)


class LuCiFlashPatchTests(unittest.TestCase):
    """The shipped flash page must call the launcher, not sysupgrade itself."""

    @staticmethod
    def module():
        spec = importlib.util.spec_from_file_location('luci_flash', BASE / 'scripts/patch-luci-flash.py')
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_confirmation_is_rewritten_and_the_check_stays_synchronous(self):
        patch = self.module()
        source = ("a;fs.exec('/sbin/sysupgrade',['--test','/tmp/firmware.bin']);b;"
                  "fs.exec('/sbin/sysupgrade',args);if(opts['keep'][0].checked)c")
        once = patch.patch_view(source)
        self.assertIn("fs.exec('/usr/sbin/wayne-web-flash',args);", once)
        self.assertNotIn("fs.exec('/sbin/sysupgrade',args);", once)
        self.assertIn("fs.exec('/sbin/sysupgrade',['--test','/tmp/firmware.bin'])", once)
        self.assertEqual(patch.patch_view(once), once, 'patch is not idempotent')

    def test_unknown_layout_is_refused_instead_of_half_patched(self):
        patch = self.module()
        with self.assertRaisesRegex(ValueError, 'flash confirm contract changed'):
            patch.patch_view("fs.exec('/sbin/sysupgrade',args);fs.exec('/sbin/sysupgrade',args);")
        with self.assertRaisesRegex(ValueError, 'flash confirm contract changed'):
            patch.patch_view("fs.exec('/sbin/sysupgrade',opts);")

    def test_acl_grants_cover_both_acl_layouts_and_the_default_vector(self):
        patch = self.module()
        for wrapped in (False, True):
            body = {'luci-mod-system-flash': {'write': {'file': {
                '/sbin/sysupgrade --force -u -k /tmp/firmware.bin': ['exec']}}}}
            data = {'permissions': body} if wrapped else body
            files = patch._acl_files(json.loads(patch.patch_acl(json.dumps(data))))
            self.assertEqual(files['/usr/sbin/wayne-web-flash --force -u -k /tmp/firmware.bin'],
                             ['exec'])
            self.assertEqual(files['/usr/sbin/wayne-web-flash *'], ['exec'])
            self.assertIn('/sbin/sysupgrade --force -u -k /tmp/firmware.bin', files,
                          'existing grants must survive the rewrite')

    def test_check_requires_the_launcher_and_the_acl(self):
        patch = self.module()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'www/luci-static/resources/view/system').mkdir(parents=True)
            (root / 'usr/share/rpcd/acl.d').mkdir(parents=True)
            (root / 'usr/sbin').mkdir()
            (root / patch.VIEW).write_text(
                "x;fs.exec('/sbin/sysupgrade',['--test','/tmp/firmware.bin']);"
                "fs.exec('/sbin/sysupgrade',args);y")
            (root / patch.ACL).write_text(json.dumps(
                {'luci-mod-system-flash': {'write': {'file': {}}}}))
            patch.install(root)
            with self.assertRaisesRegex(AssertionError, 'launcher'):
                patch.check(root)
            launcher = root / patch.LAUNCHER
            launcher.write_text('#!/bin/sh\n')
            launcher.chmod(0o755)
            patch.check(root)


if __name__ == '__main__':
    unittest.main()
