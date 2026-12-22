#!/usr/bin/env python3
"""Build native APKs from audited, checksum-pinned, data-only community payloads.

Regeneration input: gh run download 47987897198 -n community-packages-2410.
No IPK is installed, no target control script is run, and no 24 ABI ELF is reused.
"""
import argparse
import hashlib
import io
import json
from pathlib import Path
import subprocess
import tarfile
import tempfile

BASE = Path(__file__).resolve().parents[1]
MANIFEST = BASE / 'packages/apk/25.12/community.json'


def unpack_data(data, root):
    with tarfile.open(fileobj=io.BytesIO(data), mode='r:*') as archive:
        for member in archive.getmembers():
            path = Path(member.name.removeprefix('./'))
            if path.is_absolute() or '..' in path.parts:
                raise ValueError('Unsafe portable payload path: ' + member.name)
            if not (member.isdir() or member.isfile()):
                raise ValueError('Non-data member: ' + member.name)
            if member.isfile():
                payload = archive.extractfile(member).read()
                if payload.startswith((b'\x7fELF', b'\x1bLua', b'\x1bLJ')):
                    raise ValueError('24 ABI native code in portable package: ' + member.name)
        archive.extractall(root, filter='data')


def build(source, apk):
    manifest = json.loads(MANIFEST.read_text())
    for package in manifest['packages']:
        raw = (source / package['source_file']).read_bytes()
        if hashlib.sha256(raw).hexdigest() != package['source_sha256']:
            raise ValueError('Source checksum failed: ' + package['name'])
        with tarfile.open(fileobj=io.BytesIO(raw), mode='r:*') as ipk:
            control = ipk.extractfile(next(m for m in ipk if m.name.removeprefix('./').startswith('control.tar'))).read()
            data = ipk.extractfile(next(m for m in ipk if m.name.removeprefix('./').startswith('data.tar'))).read()
        with tarfile.open(fileobj=io.BytesIO(control), mode='r:*') as archive:
            metadata = archive.extractfile(next(m for m in archive if m.name.removeprefix('./') == 'control')).read().decode()
        fields = dict(line.split(': ', 1) for line in metadata.splitlines() if ': ' in line and not line.startswith(' '))
        if fields.get('Architecture') != 'all' or fields.get('Package') != package['name']:
            raise ValueError('Not an allow-listed all/data package: ' + package['name'])
        with tempfile.TemporaryDirectory(prefix='wayne-noarch-') as temp:
            root = Path(temp) / 'files'
            root.mkdir()
            unpack_data(data, root)
            if package['name'] == 'luci-app-advanced':
                # File Assistant's upload/install action is the only hardcoded
                # package mutation in this app. Use native APK, never add opkg.
                path = root / 'usr/lib/lua/luci/controller/fileassistant.lua'
                text = path.read_text()
                old = 'opkg --force-depends install '
                if text.count(old) != 1:
                    raise ValueError('Unknown Advanced installer contract')
                text = text.replace(old, 'apk add ')
                if text.count('ext == "ipk"') != 1:
                    raise ValueError('Unknown Advanced package extension check')
                path.write_text(text.replace('ext == "ipk"', 'ext == "apk"'))
                browser = root / 'www/luci-static/resources/fileassistant/fb.js'
                text = browser.read_text()
                if text.count("ext==='ipk'") != 2:
                    raise ValueError('Unknown File Assistant browser extension check')
                browser.write_text(text.replace("ext==='ipk'", "ext==='apk'").replace(' ipk ', ' apk '))
            if package['name'] == 'luci-app-mini-diskmanager':
                # Native 25 exposes package metadata through apk, not opkg. Keep
                # the app's storage-operation backend unchanged and adapt only
                # its read-only installed-package probe.
                browser = root / 'www/luci-static/resources/view/minidiskmanager.js'
                text = browser.read_text()
                old = "return tryCmd('/usr/bin/opkg',['list-installed'])"
                if text.count(old) != 1:
                    raise ValueError('Unknown Mini Disk Manager package probe')
                browser.write_text(text.replace(old, "return tryCmd('/sbin/apk',['info'])"))
                config = root / 'www/luci-static/resources/view/mdmconfig.js'
                text = config.read_text()
                if "get pkgMgrURINew(){return'admin/system/package-manager';}" not in text:
                    raise ValueError('Unknown Disk Manager package manager route contract')
                old_cmd = "'/usr/bin/opkg',['list-installed']"
                if text.count(old_cmd) != 1:
                    raise ValueError('Unknown Disk Manager config package probe')
                config.write_text(text.replace(old_cmd, "'/sbin/apk',['info']"))
                acl = root / 'usr/share/rpcd/acl.d/luci-app-mini-diskmanager.json'
                text = acl.read_text()
                old_acl = '"/usr/bin/opkg list-installed": ["exec"],'
                if text.count(old_acl) != 1:
                    raise ValueError('Unknown Disk Manager package ACL')
                acl.write_text(text.replace(old_acl, '"/sbin/apk info": ["exec"],'))
            if package['name'] == 'luci-app-store':
                # is-opkg already selects APK using /etc/apk/arch. Its old IPK
                # repository files are not applicable to the APK rootfs.
                import shutil
                shutil.rmtree(root / 'etc/opkg')
                if 'USE_APK=true' not in (root / 'bin/is-opkg').read_text():
                    raise ValueError('iStore lacks APK backend')
            # Stable target ownership names without relying on host uid 0 or
            # fakeroot (the host apk may itself be statically linked).
            import os
            identity = Path(temp) / 'identity/etc'
            identity.mkdir(parents=True)
            (identity / 'passwd').write_text(f'root:x:{os.getuid()}:0::/:/bin/sh\n')
            (identity / 'group').write_text(f'root:x:{os.getgid()}:\n')
            for path in [root, *root.rglob('*')]:
                if path.is_dir():
                    path.chmod(0o755)
                os.utime(path, (0, 0))
            output = MANIFEST.parent / 'noarch' / package['file']
            output.parent.mkdir(exist_ok=True)
            command = [str(apk), '--root', str(identity.parent), 'mkpkg',
                       '--no-xattrs', '--no-rootnode', '--files', str(root), '--output', str(output)]
            for key, value in {'name': package['name'], 'version': package['version'],
                               'arch': 'noarch', 'description': fields.get('Description', package['name']),
                               'origin': 'wayne-community-port',
                               'depends': ' '.join(package['depends'])}.items():
                command += ['--info', key + ':' + value]
            subprocess.run(command, check=True)
            package['sha256'] = hashlib.sha256(output.read_bytes()).hexdigest()
            package['payload_sha256'] = {str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest()
                                         for path in sorted(root.rglob('*')) if path.is_file()}
    MANIFEST.write_text(json.dumps(manifest, indent=2) + '\n')
    print('Built native noarch APKs:', len(manifest['packages']))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--apk', type=Path, required=True)
    args = parser.parse_args()
    build(args.source, args.apk)
