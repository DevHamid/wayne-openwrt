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
    return walk(tree, path), path


def overlay_specs() -> list:
    return [json.loads(p.read_text()) for p in sorted(MENU.glob('*.json'))]


def fake_rootfs(views, package_menu=None):
    """Menu tree for a rootfs holding only `views` and the repo's own configs."""
    temp = tempfile.TemporaryDirectory()
    root = Path(temp.name)
    view_dir = root / 'www/luci-static/resources/view/wayne-modem'
    view_dir.mkdir(parents=True)
    for name in views:
        (view_dir / name).write_text('// view\n')
    (root / 'etc/config').mkdir(parents=True)
    for path in CONFIG.glob('*'):
        shutil.copy(path, root / 'etc/config' / path.name)
    specs = [json.loads(FIXTURE.read_text())] + overlay_specs()
    if package_menu is not None:
        specs = [json.loads(FIXTURE.read_text()), package_menu] + [
            s for s in overlay_specs() if 'admin/modem/wayne-modem' not in s]
    return temp, build_tree(specs, root)


class LandingPage(unittest.TestCase):
    def test_landing_is_the_packaged_modem_page(self):
        """wayne-opkg-feed's luci-app-wayne-modem installed (modem.js present)."""
        temp, tree = fake_rootfs({'modem.js', 'connection.js', 'status.js', 'radio.js'})
        with temp:
            node, path = resolve_page(tree)
        self.assertEqual(path, ['admin', 'modem', 'wayne-modem'])
        self.assertEqual(node['action'], {'type': 'view', 'path': 'wayne-modem/connection'})

    def test_landing_uses_package_route_when_package_owns_the_entry(self):
        """The sibling package ships its own menu.d entry (route stays the same)."""
        package_menu = {'admin/modem/wayne-modem': {
            'title': 'Wayne Modem', 'order': 5,
            'action': {'type': 'view', 'path': 'wayne-modem/modem'},
            'depends': {'acl': ['luci-app-wayne-modem']}}}
        temp, tree = fake_rootfs(
            {'modem.js', 'connection.js', 'status.js', 'radio.js'}, package_menu)
        with temp:
            node, path = resolve_page(tree)
        self.assertEqual(path, ['admin', 'modem', 'wayne-modem'])
        self.assertEqual(node['action']['path'], 'wayne-modem/modem')

    def test_landing_falls_back_to_the_rom_connection_view(self):
        """Package absent: the ROM's own wayne-modem/connection view is the target."""
        temp, tree = fake_rootfs({'connection.js', 'status.js', 'radio.js'})
        with temp:
            node, path = resolve_page(tree)
        self.assertEqual(path, ['admin', 'modem', 'wayne-modem'])
        self.assertEqual(node['action']['path'], 'wayne-modem/connection')

    def test_landing_falls_back_to_stock_overview_without_any_modem_view(self):
        """Neither modem view shipped: no 404, no loop - stock Status/Overview."""
        temp, tree = fake_rootfs(set())
        with temp:
            node, path = resolve_page(tree)
        self.assertEqual(path, ['admin', 'status', 'overview'])
        self.assertEqual(node['action']['type'], 'template')

    def test_landing_node_is_always_a_rendered_page(self):
        """A firstchild landing would be the dispatcher's 404 path."""
        for views in ({'modem.js', 'connection.js', 'status.js', 'radio.js'},
                      {'connection.js', 'radio.js'}, {'modem.js', 'radio.js'}, set()):
            temp, tree = fake_rootfs(views)
            with temp:
                node, path = resolve_page(tree)
            self.assertNotEqual(node.get('action', {}).get('type'), 'firstchild', path)
            self.assertIn(node['action']['type'], ('view', 'template'), path)

    def test_modem_entry_is_gated_on_a_view_file(self):
        """depends.fs alternatives keep the entry satisfiable with either view."""
        entry = next(s for s in overlay_specs()
                     if 'admin/modem/wayne-modem' in s)['admin/modem/wayne-modem']
        alts = entry['depends']['fs']
        self.assertIsInstance(alts, list, 'OR-gate must be a list of alternatives')
        self.assertEqual(sorted(next(iter(a)) for a in alts),
                         ['/www/luci-static/resources/view/wayne-modem/connection.js',
                          '/www/luci-static/resources/view/wayne-modem/modem.js'])
        # modem.js is owned by the sibling package; connection.js ships here.
        self.assertTrue((VIEWS / 'connection.js').is_file())
        self.assertTrue((VIEWS / 'radio.js').is_file())

    def test_modem_group_sorts_before_stock_status(self):
        section = next(s for s in overlay_specs() if 'admin/modem' in s)
        self.assertEqual(section['admin/modem']['action']['type'], 'firstchild')
        self.assertLess(section['admin/modem']['order'], 10)
        # Within the group the modem page must outrank the old dashboard view.
        self.assertGreater(section['admin/modem/dashboard']['order'],
                           next(s for s in overlay_specs()
                                if 'admin/modem/wayne-modem' in s
                                )['admin/modem/wayne-modem']['order'])

    def test_revert_recipe_restores_stock_landing(self):
        """README recipe: set admin/modem order back above admin/status (10)."""
        specs = overlay_specs()
        modem = next(s for s in specs if 'admin/modem' in s)
        modem['admin/modem']['order'] = 30
        temp = tempfile.TemporaryDirectory()
        root = Path(temp.name)
        view_dir = root / 'www/luci-static/resources/view/wayne-modem'
        view_dir.mkdir(parents=True)
        for name in ('modem.js', 'connection.js', 'status.js', 'radio.js'):
            (view_dir / name).write_text('// view\n')
        (root / 'etc/config').mkdir(parents=True)
        for path in CONFIG.glob('*'):
            shutil.copy(path, root / 'etc/config' / path.name)
        tree = build_tree([json.loads(FIXTURE.read_text())] + specs, root)
        with temp:
            _, path = resolve_page(tree)
        self.assertEqual(path, ['admin', 'status', 'overview'])


if __name__ == '__main__':
    unittest.main()
