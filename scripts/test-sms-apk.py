#!/usr/bin/env python3
"""Native APK install fixture against a real prior 25 ROM package database.

No target scripts execute. This tests packaging/solver/payload, not hardware SMS.
"""
import argparse
import importlib.util
import json
from pathlib import Path
import subprocess
import tarfile
import tempfile

BASE = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('assembly25', BASE / 'scripts/assemble-2512.py')
assert spec is not None and spec.loader is not None
assembly = importlib.util.module_from_spec(spec)
spec.loader.exec_module(assembly)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--apk', required=True, type=Path)
    parser.add_argument('--rootfs', required=True, type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='wayne-sms-apk-') as temporary:
        temp = Path(temporary)
        root = temp / 'root'
        root.mkdir()
        # Use real ROM state, never invented dependency-provider APKs/DB rows.
        with tarfile.open(args.rootfs) as archive:
            for member in archive:
                path = Path(member.name)
                name = str(path)
                if path.is_absolute() or '..' in path.parts:
                    raise ValueError('Unsafe rootfs path')
                if not member.isfile() or not name.startswith(('lib/apk/', 'etc/apk/')):
                    continue
                stream = archive.extractfile(member)
                assert stream is not None
                destination = root / path
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(stream.read())
        for repository in (root / 'etc/apk/repositories.d').glob('*'):
            if repository.is_file():
                repository.unlink()
        (root / 'etc/apk/repositories').unlink(missing_ok=True)
        package_manager = assembly.ApkPackages(root, args.apk.resolve(), Path('/unused'))
        package = package_manager.build_sms_apk(temp)
        metadata = json.loads(subprocess.check_output([str(args.apk), 'adbdump', '--format', 'json', str(package)], text=True))
        assert metadata['info']['arch'] == 'noarch'
        assert metadata['info']['version'] == assembly.SMS_APK_VERSION
        subprocess.run([str(args.apk), '--root', str(root), '--arch', 'aarch64_generic',
                        '--usermode', '--network=no', '--allow-untrusted', 'add',
                        '--no-scripts', str(package)], check=True)
        package_manager.verify_sms()
        assembly.a.install_wayne_modem_menu(BASE, root)
        menus = {}
        for path in (root / 'usr/share/luci/menu.d').glob('*.json'):
            menus.update(json.loads(path.read_text()))
        for path, entry in menus.items():
            if path.startswith('admin/modem/') and entry.get('action', {}).get('type') == 'view':
                assert (root / ('www/luci-static/resources/view/' + entry['action']['path'] + '.js')).is_file(), path
        assert menus['admin/modem']['title'] == 'Modem'
        assert menus['admin/modem/luci-app-sms-manager']['title'] == 'SMS Manager'
        assert not (root / 'usr/lib/opkg').exists()
        print('PASS native noarch SMS APK: real prior ROM solver state, offline install, backend/config/ACL/views and dedicated menu; no target scripts or hardware execution')


if __name__ == '__main__':
    main()
