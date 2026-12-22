#!/usr/bin/env python3
"""Build/extract the native noarch SMS APK without target scripts or network."""
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile

BASE = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('assembly25', BASE / 'scripts/assemble-2512.py')
assert spec is not None and spec.loader is not None
assembly = importlib.util.module_from_spec(spec)
spec.loader.exec_module(assembly)


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--apk', required=True, type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='wayne-sms-apk-') as temporary:
        temp = Path(temporary)
        root = temp / 'root'
        root.mkdir()
        manager = assembly.ApkPackages(root, args.apk.resolve(), Path('/unused'))
        package = manager.build_sms_apk(temp)
        metadata = json.loads(subprocess.check_output(
            [str(args.apk), 'adbdump', '--format', 'json', str(package)], text=True))
        assert metadata['info']['arch'] == 'noarch'
        assert metadata['info']['version'] == assembly.SMS_APK_VERSION
        for directory in metadata['paths']:
            for entry in (directory, *directory.get('files', [])):
                acl = entry['acl']
                assert acl['user'] == acl['group'] == 'root', acl
                assert not acl.get('xattrs'), 'Host ACLs must not enter ROM packages'
        extracted = temp / 'extracted'
        extracted.mkdir()
        subprocess.run([str(args.apk), '--allow-untrusted', 'extract', '--destination', str(extracted), str(package)], check=True)
        for path in assembly.SMS_REQUIRED:
            assert (extracted / path).is_file(), path
        assembly.a.install_wayne_modem_menu(BASE, root)
        for path in assembly.SMS_REQUIRED:
            target = root / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes((extracted / path).read_bytes())
        menus = {}
        for path in (root / 'usr/share/luci/menu.d').glob('*.json'):
            menus.update(json.loads(path.read_text()))
        for menu_path, entry in menus.items():
            if menu_path.startswith('admin/modem/') and entry.get('action', {}).get('type') == 'view':
                assert (root / ('www/luci-static/resources/view/' + entry['action']['path'] + '.js')).is_file(), menu_path
        assert menus['admin/modem']['title'] == 'Modem'
        assert menus['admin/modem/luci-app-sms-manager']['title'] == 'SMS Manager'
        assert not (root / 'usr/lib/opkg').exists()
        print('PASS native noarch SMS APK: pinned payload, root-owned metadata, offline extraction, required backend/config/ACL/views and dedicated menu; no target scripts or hardware execution')


if __name__ == '__main__':
    main()
