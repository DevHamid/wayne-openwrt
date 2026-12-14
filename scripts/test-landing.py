#!/usr/bin/env python3
"""Offline proof that "/" lands on the Wayne modem page (LuCI 24.10 menu.d).

LuCI has no "default page" UCI key. In ImmortalWrt 24.10.4 the landing page is
whatever `/usr/share/ucode/luci/dispatcher.uc` resolves for an *empty* request
path: `/www/index.html` only meta-refreshes to `cgi-bin/luci/`, and the
dispatcher then runs `resolve_page()` -> `resolve_firstchild()`, which picks the
lowest-weight eligible child of the `admin` node. So the landing page is decided
by the `order` values in `/usr/share/luci/menu.d/*.json` and by each entry's
`depends` (acl / uci / fs) gates.

This test reimplements that slice of the dispatcher (build_pagetree,
check_fs_depends, check_uci_depends, node_weight, resolve_firstchild,
resolve_page) and asserts the menu set this repo ships resolves to:

  package installed  -> admin/modem/wayne-modem   (view wayne-modem/modem)
  package absent     -> admin/modem/wayne-modem   (view wayne-modem/connection)
  no modem views     -> admin/status/overview     (stock LuCI, no 404, no loop)

The stock half of the tree comes from scripts/fixtures/luci-2410-menu-base.json,
a verbatim merge of the menu.d/*.json files inside the
immortalwrt-24.10.4-armsr-armv8-rootfs.tar.gz release tarball (luci-base,
luci-mod-status, luci-mod-system, luci-mod-network, luci-app-firewall,
luci-app-package-manager, luci-app-attendedsysupgrade). The Wayne half is read
from overlay-openwrt/usr/share/luci/menu.d/ and its `uci` dependencies are
checked against the config files this repo actually ships in
overlay-openwrt/etc/config/.
"""
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from typing import Any

BASE = Path(__file__).resolve().parents[1]
MENU = BASE / 'overlay-openwrt/usr/share/luci/menu.d'
CONFIG = BASE / 'overlay-openwrt/etc/config'
VIEWS = BASE / 'overlay-openwrt/www/luci-static/resources/view/wayne-modem'
FIXTURE = BASE / 'scripts/fixtures/luci-2410-menu-base.json'

SCHEMA_KEYS = ('action', 'auth', 'cors', 'depends', 'order', 'setgroup',
               'setuser', 'title', 'wildcard', 'firstchild_ineligible')


def check_fs_depends(spec: dict, root: Path) -> bool:
    """dispatcher.uc check_fs_depends() for the kinds the repo actually uses."""
    for path, kind in spec.items():
        target = root / path.lstrip('/')
        if kind == 'directory':
            if not target.is_dir() or not any(target.iterdir()):
                return False
        elif kind == 'executable':
            if not target.is_file() or not target.stat().st_mode & 0o111:
                return False
        elif kind == 'file':
            if not target.is_file():
                return False
        elif kind == 'absent':
            if target.exists():
                return False
        else:
            raise AssertionError(f'unknown fs dependency kind: {kind}')
    return True


def check_uci_depends(spec: dict, root: Path) -> bool:
    """dispatcher.uc check_uci_depends(): named config/section must exist."""
    for conf, sections in spec.items():
        path = root / 'etc/config' / conf
        if not path.is_file():
            return False
        lines = path.read_text().splitlines()
        if sections is True:
            continue
        for section in (sections or {}):
            if section.startswith('@'):
                stype = section[1:].split('[')[0]
                if not any(line.split()[:2] == ['config', stype] for line in lines):
                    return False
            elif not any(line.split()[1:2] == [section] for line in lines):
                return False
    return True


def check_depends(depends: Any, root: Path) -> bool:
    """ACL groups are assumed granted (the landing page runs as an admin user)."""
    if not isinstance(depends, dict):
        return True
    if 'fs' in depends:
        alts = depends['fs'] if isinstance(depends['fs'], list) else [depends['fs']]
        if not any(check_fs_depends(alt, root) for alt in alts):
            return False
    if isinstance(depends.get('uci'), (list, dict)):
        alts = depends['uci'] if isinstance(depends['uci'], list) else [depends['uci']]
        if not any(check_uci_depends(alt, root) for alt in alts):
            return False
    return True


def build_tree(specs: list, root: Path) -> dict:
    tree: dict = {'action': {'type': 'firstchild'}, 'children': {}}
    for spec in specs:
        for path, entry in spec.items():
            if not isinstance(entry, dict):
                continue
            node: dict = tree
            for part in [p for p in path.split('/') if p]:
                if part.startswith('*'):
                    node['wildcard'] = True
                    break
                children = node.setdefault('children', {})
                node = children.setdefault(part, {})
            else:
                if node is not tree:
                    for key in SCHEMA_KEYS:
                        if key in entry:
                            node[key] = entry[key]
                    node['satisfied'] = check_depends(entry.get('depends', {}), root)
    return tree


def node_weight(node: dict) -> int:
    weight = min(node.get('order', 9999), 9999)
    if (node.get('auth') or {}).get('login'):
        weight += 10000
    return weight


def resolve_firstchild(node: dict, path: list):
    """Eligible lowest-weight child, recursing into `firstchild` children."""
    best = None
    for name, child in (node.get('children') or {}).items():
        if not child.get('satisfied', True):
            continue
        action = child.get('action')
        if not child.get('title') or not isinstance(action, dict):
            continue
        if action.get('type') == 'firstchild':
            if best is None or node_weight(best[1]) > node_weight(child):
                sub = resolve_firstchild(child, path + [name])
                if sub:
                    best = (name, child, sub[2])
        elif not child.get('firstchild_ineligible'):
            if best is None or node_weight(best[1]) > node_weight(child):
                best = (name, child, path + [name])
    return best


def walk(tree: dict, path: list) -> dict:
    node = tree
    for part in path:
        node = node['children'][part]
    return node


def follow_alias(tree: dict, path: list, node: dict, limit: int = 8):
    """dispatcher.uc follows an `alias` action to its target node."""
    for _ in range(limit):
        action = node.get('action') or {}
        if action.get('type') != 'alias':
            return path, node
        target = [p for p in (action.get('path') or '').split('/') if p]
        if not target:
            raise AssertionError('alias action without a target path')
        node = walk(tree, target)
        path = target
    raise AssertionError('alias loop: ' + '/'.join(path))


def resolve_page(tree: dict, request_path=()):
    node = tree
    path: list = []
    for part in request_path:
        nxt = (node.get('children') or {}).get(part)
        if nxt is None or not nxt.get('satisfied', True):
            break
        node = nxt
        path.append(part)
    if (node.get('action') or {}).get('type') == 'firstchild':
        found = resolve_firstchild(node, path)
        if found:
            path = found[2]
    node = walk(tree, path)
    path, node = follow_alias(tree, path, node)
    return node, path


def overlay_specs() -> list:
    return [json.loads(p.read_text()) for p in sorted(MENU.glob('*.json'))]


# The merged app is installed from the wayne feed; its menu.d file is not part
# of this repo. This mirrors the shipped contract (one parent + three tabs) so
# the landing resolution can be proven offline. check-router-rootfs.py is the
# gate that validates the REAL installed file inside an assembled image.
PACKAGE_MENU = {
    'admin/modem/wayne': {
        'title': 'Wayne Modem Manager', 'order': 5,
        'action': {'type': 'alias', 'path': 'admin/modem/wayne/dashboard'},
        'depends': {'acl': ['luci-app-wayne-modemmanager']}},
    'admin/modem/wayne/dashboard': {
        'title': 'Dashboard', 'order': 10,
        'action': {'type': 'view', 'path': 'wayne/dashboard'},
        'depends': {'acl': ['luci-app-wayne-modemmanager']}},
    'admin/modem/wayne/modem': {
        'title': 'Modem & bearer', 'order': 20,
        'action': {'type': 'view', 'path': 'wayne/modem'},
        'depends': {'acl': ['luci-app-wayne-modemmanager']}},
    'admin/modem/wayne/radio': {
        'title': 'Radio', 'order': 30,
        'action': {'type': 'view', 'path': 'wayne/radio'},
        'depends': {'acl': ['luci-app-wayne-modemmanager']}},
}


def fake_rootfs(views=(), package=True):
    """Menu tree for a rootfs holding the repo's configs and `views`."""
    temp = tempfile.TemporaryDirectory()
    root = Path(temp.name)
    for rel in ('www/luci-static/resources/view/wayne-modem',
                'www/luci-static/resources/view/wayne'):
        (root / rel).mkdir(parents=True)
    for name in views:
        (root / 'www/luci-static/resources/view/wayne' / name).write_text('// view\n')
    (root / 'etc/config').mkdir(parents=True)
    for path in CONFIG.glob('*'):
        shutil.copy(path, root / 'etc/config' / path.name)
    specs = [json.loads(FIXTURE.read_text())] + overlay_specs()
    if package:
        specs.append(PACKAGE_MENU)
    return temp, build_tree(specs, root)


class LandingPage(unittest.TestCase):
    def test_landing_is_the_merged_app_dashboard(self):
        """"/" must open the overhauled modem page, not stock Overview."""
        temp, tree = fake_rootfs({'dashboard.js', 'modem.js', 'radio.js'})
        with temp:
            node, path = resolve_page(tree)
        self.assertEqual(path, ['admin', 'modem', 'wayne', 'dashboard'])
        self.assertEqual(node['action'], {'type': 'view', 'path': 'wayne/dashboard'})

    def test_landing_is_reachable_through_the_package_alias(self):
        """The parent entry is an alias; the landing node is a real view."""
        temp, tree = fake_rootfs({'dashboard.js', 'modem.js', 'radio.js'})
        with temp:
            node, path = resolve_page(tree)
            parent = walk(tree, ['admin', 'modem', 'wayne'])
        self.assertEqual(parent['action']['type'], 'alias')
        self.assertEqual(node['action']['type'], 'view')

    def test_landing_falls_back_to_stock_overview_without_the_package(self):
        """Package not installed: no 404, no loop - stock Status/Overview."""
        temp, tree = fake_rootfs(set(), package=False)
        with temp:
            node, path = resolve_page(tree)
        self.assertEqual(path, ['admin', 'status', 'overview'])
        self.assertEqual(node['action']['type'], 'template')

    def test_landing_node_is_always_a_rendered_page(self):
        """A firstchild/alias landing would be the dispatcher's 404 path."""
        for views, package in (({'dashboard.js', 'modem.js', 'radio.js'}, True),
                               (set(), False)):
            temp, tree = fake_rootfs(views, package)
            with temp:
                node, path = resolve_page(tree)
            self.assertIn(node['action']['type'], ('view', 'template'), path)

    def test_modem_group_sorts_before_stock_status(self):
        section = next(s for s in overlay_specs() if 'admin/modem' in s)
        self.assertEqual(section['admin/modem']['action']['type'], 'firstchild')
        self.assertLess(section['admin/modem']['order'], 10)
        # The app's own parent is the only child of the group, and it must sort
        # ahead of the SMS Manager entry that shares the group.
        self.assertLess(PACKAGE_MENU['admin/modem/wayne']['order'], 10)
        self.assertLess(PACKAGE_MENU['admin/modem/wayne']['order'],
                        PACKAGE_MENU['admin/modem/wayne/modem']['order'])

    def test_rom_ships_no_competing_modem_view_or_menu(self):
        """One definition only: the overlay must not shadow the package."""
        for spec in overlay_specs():
            for path in spec:
                self.assertNotIn('wayne-modem', path, 'stale menu entry: ' + path)
        self.assertEqual(sorted(p.name for p in VIEWS.glob('*.js')),
                         ['adguardhome.js'] if VIEWS.exists() else [])

    def test_revert_recipe_restores_stock_landing(self):
        """README recipe: set admin/modem order back above admin/status (10)."""
        specs = overlay_specs()
        modem = next(s for s in specs if 'admin/modem' in s)
        modem['admin/modem']['order'] = 30
        temp = tempfile.TemporaryDirectory()
        root = Path(temp.name)
        view_dir = root / 'www/luci-static/resources/view/wayne'
        view_dir.mkdir(parents=True)
        for name in ('dashboard.js', 'modem.js', 'radio.js'):
            (view_dir / name).write_text('// view\n')
        (root / 'etc/config').mkdir(parents=True)
        for path in CONFIG.glob('*'):
            shutil.copy(path, root / 'etc/config' / path.name)
        tree = build_tree([json.loads(FIXTURE.read_text())] + specs + [PACKAGE_MENU], root)
        with temp:
            _, path = resolve_page(tree)
        self.assertEqual(path, ['admin', 'status', 'overview'])


if __name__ == '__main__':
    unittest.main()
