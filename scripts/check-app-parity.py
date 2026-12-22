#!/usr/bin/env python3
"""Fail closed on package, menu, ACL, view, controller and config app parity."""
import ast
import json
import os
from pathlib import Path
import re
import sys

BASE = Path(__file__).resolve().parents[1]
SNAPSHOT = BASE / 'docs/evidence/apk-app-parity.json'


def requested_24(source=None):
    """Read actual install request lists, including the community-feed branch."""
    source = source if source is not None else (BASE / 'scripts/assemble-2410.py').read_text()
    names = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, (ast.Assign, ast.AugAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if any(isinstance(x, ast.Name) and x.id == 'requested' for x in targets):
                for value in ast.walk(node.value):
                    if isinstance(value, ast.Constant) and isinstance(value.value, str):
                        name = value.value
                        if name.startswith(('luci-app-', 'luci-theme-', 'luci-proto-', 'luci-mod-')) or name == 'adguardhome':
                            names.add(name)
    return names


def installed(root):
    apk = root / 'lib/apk/db/installed'
    if apk.exists():
        return {line[2:] for line in apk.read_text().splitlines() if line.startswith('P:')}
    opkg = root / 'usr/lib/opkg/status'
    result = set()
    if opkg.exists():
        for block in opkg.read_text().split('\n\n'):
            fields = dict(line.split(': ', 1) for line in block.splitlines() if ': ' in line and not line.startswith(' '))
            if fields.get('Status', '').endswith(' installed'):
                result.add(fields.get('Package'))
    return result


def check(root, packages=None, routes=None):
    snapshot = json.loads(SNAPSHOT.read_text()) if packages is None or routes is None else {}
    packages = (set(snapshot['user_facing_packages_24']) | requested_24()) if packages is None else set(packages)
    routes = set(snapshot['app_routes']) if routes is None else set(routes)
    missing = packages - installed(root)
    if missing:
        raise ValueError('Missing installed apps: ' + ', '.join(sorted(missing)))
    menus, acls = {}, {}
    for path in sorted((root / 'usr/share/luci/menu.d').glob('*.json')):
        menus.update(json.loads(path.read_text()))
    for path in sorted((root / 'usr/share/rpcd/acl.d').glob('*.json')):
        acls.update(json.loads(path.read_text()))

    def payload(route, visited):
        if route in visited:
            raise ValueError('Menu alias cycle: ' + route)
        if route not in menus:
            # 24/25's iStore registers its pages in a Lua controller, not JSON.
            if route == 'admin/store/pages':
                for filename in ('usr/lib/lua/luci/controller/store.lua',
                                 'usr/lib/lua/luci/view/store/main.htm'):
                    if not (root / filename).is_file():
                        raise ValueError('Missing legacy iStore payload ' + filename)
                return
            raise ValueError('Missing menu ' + route)
        entry = menus[route]
        for group in entry.get('depends', {}).get('acl', []):
            if not acls.get(group, {}).get('read'):
                raise ValueError('Missing read ACL ' + group + ' for ' + route)
        action = entry.get('action', {})
        kind, name = action.get('type'), action.get('path', '')
        paths = {'view': ('www/luci-static/resources/view/', '.js'),
                 'cbi': ('usr/lib/lua/luci/model/cbi/', '.lua')}
        if kind in paths:
            prefix, suffix = paths[kind]
            if not (root / (prefix + name + suffix)).is_file():
                raise ValueError('Missing ' + kind + ' payload for ' + route)
        elif kind == 'template':
            candidates = ['usr/lib/lua/luci/view/' + name + '.htm',
                          'usr/share/ucode/luci/template/' + name + '.ut']
            if not any((root / p).is_file() for p in candidates):
                raise ValueError('Missing template payload for ' + route)
        elif kind == 'alias':
            payload(name, visited | {route})
        elif kind == 'firstchild':
            children = [child for child in menus if child.startswith(route + '/')
                        and '*' not in child]
            if not children:
                raise ValueError('Missing firstchild payload for ' + route)
            for child in children:
                payload(child, visited | {route})
        # A child under an absent parent is silently invisible in LuCI.
        parts = route.split('/')
        for end in range(1, len(parts)):
            parent = '/'.join(parts[:end])
            if parent not in menus:
                raise ValueError('Missing parent ' + parent + ' for ' + route)

    # Canonicalise version-dependent upstream app entry points, not functionality.
    for route in sorted(routes):
        if route == 'admin/docker/overview' and route not in menus:
            if 'admin/services/dockerman/overview' in menus:
                payload('admin/services/dockerman/overview', set())
                continue
            controller = root / 'usr/lib/lua/luci/controller/dockerman.lua'
            if controller.is_file():
                continue
        payload(route, set())
    print(f'PASS: {len(packages)} user-facing package identities and {len(routes)} app routes with payloads/ACLs/parents')


if __name__ == '__main__':
    check(Path(sys.argv[1]))
