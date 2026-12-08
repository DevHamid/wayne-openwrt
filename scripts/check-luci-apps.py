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
         'admin/system/fileassistant', 'admin/vpn/tailscale',
         'admin/services/mini-diskmanager')


def _installed(status_path):
    installed = set()
    for block in status_path.read_text().split('\n\n'):
        fields = dict(line.split(': ', 1) for line in block.splitlines()
                      if ': ' in line and not line.startswith(' '))
        if fields.get('Status', '').endswith(' installed'):
            installed.add(fields.get('Package'))
    return installed


def _menus(root):
    menus = {}
    for path in sorted((root / 'usr/share/luci/menu.d').glob('*.json')):
        menus.update(json.loads(path.read_text()))
    return menus


def _acls(root):
    acls = {}
    for path in sorted((root / 'usr/share/rpcd/acl.d').glob('*.json')):
        acls.update(json.loads(path.read_text()))
    return acls


def _fs_depends(root, depends):
    for path, kind in depends.items():
        candidate = root / path.lstrip('/')
        if kind == 'file' and not candidate.is_file():
            return False
        if kind == 'executable' and (not candidate.is_file() or not candidate.stat().st_mode & 0o111):
            return False
        if kind == 'directory' and (not candidate.is_dir() or not any(candidate.iterdir())):
            return False
        if kind == 'absent' and candidate.exists():
            return False
    return True


def _menu_is_discoverable(root, route, menus, acls):
    spec = menus[route]
    depends = spec.get('depends', {})
    if 'fs' in depends and not _fs_depends(root, depends['fs']):
        return False
    if any(not (root / 'etc/config' / config).is_file()
           for config, requirement in depends.get('uci', {}).items()
           if requirement is True):
        return False
    acl_groups = depends.get('acl', [])
    if not all(group in acls and (acls[group].get('read') or acls[group].get('write'))
               for group in acl_groups):
        return False
    action = spec.get('action', {})
    path = action.get('path')
    if action.get('type') == 'view' and path:
        return (root / 'www/luci-static/resources/view' / (path + '.js')).is_file()
    if action.get('type') == 'cbi' and path:
        return (root / 'usr/lib/lua/luci/model/cbi' / (path + '.lua')).is_file()
    if action.get('type') == 'template' and path:
        return (root / 'usr/lib/lua/luci/view' / (path + '.htm')).is_file()
    if action.get('type') == 'firstchild':
        return any(child.startswith(route + '/') and _menu_is_discoverable(root, child, menus, acls)
                   for child in menus)
    return True


def check(root):
    missing = set(PACKAGES) - _installed(root / 'usr/lib/opkg/status')
    if missing:
        raise ValueError('Missing installed apps: ' + ', '.join(sorted(missing)))
    menus, acls = _menus(root), _acls(root)
    for route in MENUS:
        if route not in menus:
            raise ValueError('Missing menu ' + route)
        if not _menu_is_discoverable(root, route, menus, acls):
            raise ValueError('Undiscoverable menu ' + route)
    docker_menu = any('docker' in route for route in menus)
    docker_controller = root / 'usr/lib/lua/luci/controller/dockerman.lua'
    if not docker_menu and not docker_controller.is_file():
        raise ValueError('Dockerman has neither a menu nor its legacy controller')
    if docker_controller.is_file() and not (
            acls.get('luci-app-dockerman', {}).get('read') or
            acls.get('luci-app-dockerman', {}).get('write')):
        raise ValueError('Legacy Dockerman controller has no ACL access group')
    if docker_controller.is_file() and not (root / 'usr/lib/lua/luci/ucodebridge.lua').is_file():
        raise ValueError('Legacy Lua controllers need the LuCI bridge')
    print('PASS: all seven requested packages, discoverable menus/controllers and referenced read ACLs')


if __name__ == '__main__':
    check(Path(sys.argv[1]))
