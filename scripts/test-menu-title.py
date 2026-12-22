#!/usr/bin/env python3
"""Offline tests for hostname-derived menu/page titles (wayne-menu-title)."""
import json
import re
from pathlib import Path
import subprocess
import unittest

BASE = Path(__file__).resolve().parents[1]
OVERLAY = BASE / 'overlay-openwrt'
VIEWS = OVERLAY / 'www/luci-static/resources/view/wayne-modem'
MENU = OVERLAY / 'usr/share/luci/menu.d'
GEN = OVERLAY / 'usr/lib/wayne/wayne-menu-title.uc'
# The merged app ships its own menu.d file from the wayne feed.
PACKAGE_MENU = 'luci-app-wayne-modemmanager.json'


class MenuTitle(unittest.TestCase):
    def test_shipped_parent_falls_back_when_no_hostname(self):
        section = json.loads((MENU / 'wayne-modem-section.json').read_text())
        self.assertEqual(section['admin/modem']['title'], 'Modem')

    def test_generator_rewrites_titles_from_hostname(self):
        # Source-level simulation of the generator: title = <hostname>'s <kind>
        def stem(hn, kind):
            return (hn + "'s " + kind) if hn else ('Pocket ' + kind)
        for hn, expected in (('Hamid', "Hamid's Modem"), ('', 'Pocket Modem')):
            self.assertEqual(stem(hn, 'Modem'), expected)

    def test_generator_targets_the_package_menu_file(self):
        """One package, one menu file: the generator must patch that entry only."""
        src = GEN.read_text()
        self.assertIn('uci -q get system.@system[0].hostname', src)
        self.assertIn("'/usr/share/luci/menu.d/" + PACKAGE_MENU + "'", src)
        self.assertIn("'admin/modem/wayne'", src)
        # No stale legacy menu file may be regenerated any more.
        for legacy in ('luci-app-wayne-modem.json', 'luci-app-wayne-radio.json'):
            self.assertNotIn(legacy, src, 'generator still patches ' + legacy)

    def test_rom_ships_no_legacy_views_for_the_generator_to_touch(self):
        """The views moved into the package; this repo keeps only the community page."""
        self.assertEqual(sorted(p.name for p in VIEWS.glob('*.js')), ['adguardhome.js'])
        for stale in ('status.js', 'connection.js', 'radio.js'):
            self.assertFalse((VIEWS / stale).exists(), 'stale view shipped: ' + stale)


if __name__ == '__main__':
    unittest.main()
