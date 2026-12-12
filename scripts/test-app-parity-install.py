#!/usr/bin/env python3
"""Exercise native APK installation on a disposable 25.12 Wayne rootfs.

With --fetch, stage pinned local APKs and their upstream dependency closure.
The APK install itself always runs with networking and repositories disabled.
"""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile

HERE = Path(__file__).resolve().parent


def load(name):
    spec = importlib.util.spec_from_file_location(name, HERE / (name + '.py'))
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def apk_info(apk, package):
    return json.loads(subprocess.check_output(
        [str(apk), 'adbdump', '--format', 'json', str(package)], text=True))['info']


def build_tailscale_apk(assembly, packages, cache, temp, fetch):
    target = cache / 'tailscale-wayne.apk'
    if fetch:
        urls = packages.command('fetch', '--url', '--simulate', 'tailscale', capture=True).strip().splitlines()
        if len(urls) != 1 or not urls[0].startswith('https://'):
            raise ValueError('Unexpected upstream Tailscale APK URL')
        url = urls[0]
        original = cache / 'tailscale-upstream.apk'
        original.write_bytes(assembly.a.fetch(url))
        checksums = assembly.a.fetch(
            assembly.RELEASE + 'packages/aarch64_generic/sha256sums').decode()
        checksum = next(line.split()[0] for line in checksums.splitlines()
                        if line.split()[-1].lstrip('*') == 'packages/' + url.rsplit('/', 1)[1])
        if assembly.a.digest(original.read_bytes()) != checksum:
            raise ValueError('Upstream Tailscale APK checksum mismatch')
        info = apk_info(packages.apk, original)
        if info.get('name') != 'tailscale' or info.get('version') != assembly.TAILSCALE_VERSION:
            raise ValueError('Tailscale APK version does not match pinned request')
        deps, dropped = assembly.strip_vendor_kernel_deps('tailscale', info.get('depends', []))
        if dropped != ['kmod-tun']:
            raise ValueError('Unexpected Tailscale dependency adaptation: ' + repr(dropped))
        files = temp / 'tailscale-files'
        files.mkdir()
        subprocess.run([str(packages.apk), '--allow-untrusted', 'extract',
                        '--destination', str(files), str(original)], check=True)
        owner_map = temp / 'tailscale-owner-map'
        (owner_map / 'etc').mkdir(parents=True)
        (owner_map / 'etc/passwd').write_text(
            f'root:x:{os.getuid()}:{os.getgid()}:root:/:/bin/false\n')
        (owner_map / 'etc/group').write_text(f'root:x:{os.getgid()}:\n')
        command = [str(packages.apk), '--root', str(owner_map), 'mkpkg',
                   '--no-xattrs', '--no-rootnode', '--files', str(files),
                   '--output', str(target)]
        for key in ('name', 'version', 'arch', 'description', 'license', 'origin', 'url'):
            if info.get(key):
                command += ['--info', key + ':' + str(info[key])]
        command += ['--info', 'depends:' + ' '.join(deps)]
        command += ['--info', 'provides:' + ' '.join(info.get('provides', []))]
        subprocess.run(command, check=True)
    if not target.is_file():
        raise FileNotFoundError('Missing adapted Tailscale APK cache: ' + str(target))
    adapted = apk_info(packages.apk, target)
    if adapted.get('name') != 'tailscale' or adapted.get('version') != assembly.TAILSCALE_VERSION:
        raise ValueError('Adapted Tailscale APK has unexpected identity/version')
    if any(assembly.dep_name(dep) == 'kmod-tun' for dep in adapted.get('depends', [])):
        raise ValueError('Adapted Tailscale APK still depends on kmod-tun')
    return target


def stage_dependencies(assembly, packages, cache, root, local_apks):
    local_info = [apk_info(packages.apk, path) for path in local_apks]
    local_names = {item['name'] for item in local_info}
    installed = set(assembly.apk_records((root / 'lib/apk/db/installed').read_text()))
    dependencies = set()
    for item in local_info:
        for dep in item.get('depends', []):
            name = assembly.dep_name(dep)
            if name not in local_names and name not in installed:
                dependencies.add(dep)
    index_cache = cache / 'index-cache'
    index_cache.mkdir(parents=True, exist_ok=True)
    output = cache / 'dependency-apks'
    output.mkdir(parents=True, exist_ok=True)
    if dependencies:
        packages.command('--cache-dir', str(index_cache), 'fetch', '--recursive',
                         '--output', str(output), '--allow-untrusted', *sorted(dependencies))
    return sorted(output.glob('*.apk'))


def run(args):
    assembly = load('assemble-2512')
    gate = load('check-app-parity')
    args.cache.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='wayne-parity-install-') as temporary:
        temp = Path(temporary)
        root = temp / 'root'
        root.mkdir()
        with tarfile.open(args.rootfs, mode='r:*') as archive:
            archive.extractall(root, filter='tar')
        for directory in ('tmp', 'tmp/log', 'tmp/cache/apk', 'var/cache/apk'):
            (root / directory).mkdir(parents=True, exist_ok=True)
        packages = assembly.ApkPackages(root, args.apk.resolve(), Path('/unused'))
        local_apks = [Path(path) for path in packages.community_apks()]
        sms = args.cache / 'luci-app-sms-manager.apk'
        if args.fetch:
            packages.configure_theme_feed()
            packages.refresh_repository_indexes()
            generated = packages.build_sms_apk(temp)
            shutil.copyfile(generated, sms)
        if not sms.is_file():
            raise FileNotFoundError('Missing pinned SMS Manager APK cache: ' + str(sms))
        tailscale = build_tailscale_apk(assembly, packages, args.cache, temp, args.fetch)
        install_apks = local_apks + [sms, tailscale]
        if args.fetch:
            dependencies = stage_dependencies(assembly, packages, args.cache, root, install_apks)
        else:
            dependencies = sorted((args.cache / 'dependency-apks').glob('*.apk'))
            if not dependencies:
                raise FileNotFoundError('Missing offline dependency APK cache; prepare it with --fetch first')
        install_apks += dependencies
        # Exercise the actual APK solver against the release image's installed
        # database. No scripts, repositories, or network are enabled at install.
        packages.command('--network=no', '--repositories-file', '/dev/null',
                         'add', '--no-scripts', '--allow-untrusted',
                         *[str(path) for path in install_apks])
        packages.verify_sms()
        packages.verify_community()
        installed = assembly.apk_records((root / 'lib/apk/db/installed').read_text())
        if any(name == 'kernel' or name.startswith('kmod-') for name in installed):
            raise ValueError('Foreign kernel package leaked into APK fixture')
        if (root / 'usr/lib/opkg').exists():
            raise ValueError('Unexpected opkg database in APK fixture')
        # Restore the overlay-owned menu parents and entries exactly as the
        # assembler does; SMS Manager omits the admin/modem parent itself.
        for filename in ('usr/share/luci/menu.d/zz-wayne-community.json',
                         'usr/share/rpcd/acl.d/luci-app-wayne-adguardhome.json',
                         'usr/share/luci/menu.d/wayne-modem-section.json',
                         'usr/share/luci/menu.d/luci-app-sms-manager.json'):
            shutil.copyfile(HERE.parent / 'overlay-openwrt' / filename, root / filename)
        gate.check(root)
        # Negative control: a package record and menu cannot conceal a missing
        # or modified app view payload.
        view = root / 'www/luci-static/resources/view/guest-wifi/wifi.js'
        original = view.read_bytes()
        view.unlink()
        try:
            packages.verify_community()
        except ValueError as error:
            if 'Missing or modified community payload' not in str(error):
                raise
            print('PASS: removed real view is rejected despite installed APK metadata')
        else:
            raise AssertionError('Payload negative control did not fail')
        view.write_bytes(original)
        print('PASS: native noarch APKs installed by the real offline solver')
        print('PASS: all 24-lane user-facing package identities, routes, ACLs, and views are present')
        print('PASS: Tailscale APK metadata drops only kmod-tun; no foreign kmod or opkg DB')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rootfs', type=Path, required=True)
    parser.add_argument('--apk', type=Path, required=True)
    parser.add_argument('--cache', type=Path, required=True)
    parser.add_argument('--fetch', action='store_true')
    run(parser.parse_args())
