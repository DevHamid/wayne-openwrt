#!/usr/bin/env python3
"""Fail the 24.10 packaging gate if an app cannot be discovered by LuCI."""
import json
from pathlib import Path
import sys

PACKAGES = ('adguardhome', 'luci-app-dockerman', 'luci-app-guest-wifi',
            'luci-app-store', 'luci-app-advanced', 'luci-app-tailscale-community',
            'luci-app-mini-diskmanager')
MENUS = ('admin/services/adguardhome', 'admin/network/guest-wifi',
         'admin/services/istore', 'admin/system/advanced',
         'admin/vpn/tailscale', 'admin/services/mini-diskmanager')


def check(root):
    status = (root / 'usr/lib/opkg/status').read_text()
    installed = set()
    for block in status.split('\n\n'):
        fields = dict(line.split(': ', 1) for line in block.splitlines() if ': ' in line and not line.startswith(' '))
        if fields.get('Status', '').endswith(' installed'):
            installed.add(fields.get('Package'))
    missing = set(PACKAGES) - installed
    if missing:
        raise ValueError('Missing installed apps: ' + ', '.join(sorted(missing)))
    menus, acls = {}, {}
    for path in sorted((root / 'usr/share/luci/menu.d').glob('*.json')):
        menus.update(json.loads(path.read_text()))
    for path in sorted((root / 'usr/share/rpcd/acl.d').glob('*.json')):
        acls.update(json.loads(path.read_text()))
    for route in MENUS:
        if route not in menus:
            raise ValueError('Missing menu ' + route)
        for group in menus[route].get('depends', {}).get('acl', []):
            if group not in acls or not acls[group].get('read'):
                raise ValueError('Missing read ACL ' + group + ' for ' + route)
    docker_menu = any('docker' in route for route in menus)
    docker_controller = root / 'usr/lib/lua/luci/controller/dockerman.lua'
    if not docker_menu and not docker_controller.is_file():
        raise ValueError('Dockerman has neither a menu nor its legacy controller')
    print('PASS: all seven requested packages, menu/controller entry points and referenced read ACLs')

if __name__ == '__main__':
    check(Path(sys.argv[1]))
