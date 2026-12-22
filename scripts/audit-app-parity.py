#!/usr/bin/env python3
"""Capture an app inventory from two real rootfs/metadata tarballs, offline."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import tarfile

BASE = Path(__file__).resolve().parents[1]


def inventory(path):
    with tarfile.open(path, mode='r:*') as archive:
        members = {m.name.removeprefix('./'): m for m in archive if m.isfile()}
        def read(name):
            return archive.extractfile(members[name]).read().decode()
        build = json.loads(read('etc/wayne-build.json'))
        menus = {name: json.loads(read(name)) for name in sorted(members)
                 if name.startswith('usr/share/luci/menu.d/')}
        if 'usr/lib/opkg/status' in members:
            packages = {}
            for block in read('usr/lib/opkg/status').split('\n\n'):
                fields = dict(line.split(': ', 1) for line in block.splitlines() if ': ' in line and not line.startswith(' '))
                if fields.get('Status', '').endswith(' installed'):
                    packages[fields['Package']] = fields['Version']
        else:
            packages = {}
            for block in read('lib/apk/db/installed').split('\n\n'):
                fields = dict(line.split(':', 1) for line in block.splitlines() if len(line) > 1 and line[1] == ':')
                if 'P' in fields:
                    packages[fields['P']] = fields['V']
        return {'build_commit': build['repository_commit'], 'release': build['rootfs'],
                'archive_sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
                'packages': dict(sorted(packages.items())), 'menus': menus}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rootfs24', type=Path, required=True)
    parser.add_argument('--rootfs25', type=Path, required=True)
    parser.add_argument('--feed', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    old, new = inventory(args.rootfs24), inventory(args.rootfs25)
    spec = importlib.util.spec_from_file_location('parity', BASE / 'scripts/check-app-parity.py')
    gate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gate)
    user = {n for n in old['packages'] if n.startswith(('luci-app-', 'luci-theme-', 'luci-mod-', 'luci-proto-'))}
    user |= gate.requested_24()
    # Capture full menu.d sets; the strict gate uses app anchors, not every
    # version-specific/dynamic LuCI child route (e.g. 24 Lua vs 25 JS Docker).
    routes = ['admin/network/guest-wifi', 'admin/services/istore',
              'admin/system/advanced', 'admin/system/fileassistant',
              'admin/vpn/tailscale', 'admin/services/mini-diskmanager',
              'admin/docker/overview', 'admin/services/adguardhome',
              'admin/system/aurora', 'admin/status/modemmanager',
              'admin/network/wayne-modem', 'admin/network/wayne-radio',
              'admin/modem/luci-app-sms-manager', 'admin/system/package-manager',
              'admin/network/firewall', 'admin/network/network',
              'admin/network/wireless', 'admin/system/flash', 'admin/status/overview']
    result = {'baseline_24': old, 'observed_25': new,
              'user_facing_packages_24': sorted(user), 'app_routes': routes,
              'missing_user_facing_packages_25': sorted(user - set(new['packages'])),
              'feed_manifest_sha256': hashlib.sha256(args.feed.read_bytes()).hexdigest(),
              'feed_manifest_packages': sorted(block.split('Package: ', 1)[1].splitlines()[0]
                  for block in args.feed.read_text().split('\n\n') if block.startswith('Package: ')),
              'notes': ['24 ROM run 48005904979 / community run 47987897198',
                        '25 is a read-only live metadata capture; runtime functionality is not inferred from menus',
                        '24 Wayne Modem relocated from admin/modem to admin/network by current shared assembler',
                        'luci-mod-dashboard exists in feed but is NOT requested/installed by 24; not a parity gap']}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({'user_facing_count': len(user), 'missing': result['missing_user_facing_packages_25'],
                      'menus24': len(old['menus']), 'menus25': len(new['menus'])}, indent=2))


if __name__ == '__main__':
    main()
