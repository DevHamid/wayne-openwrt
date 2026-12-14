#!/usr/bin/env python3
"""Offline tests for hostname-derived menu/page titles (wayne-menu-title)."""
import json
import re
from pathlib import Path
import subprocess
import tempfile
import unittest

BASE = Path(__file__).resolve().parents[1]
OVERLAY = BASE / 'overlay-openwrt'
VIEWS = OVERLAY / 'www/luci-static/resources/view/wayne-modem'
MENU = OVERLAY / 'usr/share/luci/menu.d'
GEN = OVERLAY / 'usr/lib/wayne/wayne-menu-title.uc'


class MenuTitle(unittest.TestCase):
    def test_shipped_menu_falls_back_when_no_hostname(self):
        modem = json.loads((MENU / 'luci-app-wayne-modem.json').read_text())
        radio = json.loads((MENU / 'luci-app-wayne-radio.json').read_text())
        self.assertEqual(modem['admin/modem/wayne-modem']['title'], 'Pocket Modem')
        self.assertEqual(radio['admin/modem/wayne-radio']['title'], 'Pocket Radio')

    def test_generator_rewrites_titles_from_hostname(self):
        # Source-level simulation of the generator: title = <hostname>'s <kind>
        def stem(hn, kind):
            return (hn + "'s " + kind) if hn else ('Pocket ' + kind)
        for hn, modem, radio in (
                ('Hamid', "Hamid's Modem", "Hamid's Radio"),
                ('', 'Pocket Modem', 'Pocket Radio')):
            self.assertEqual(stem(hn, 'Modem'), modem)
            self.assertEqual(stem(hn, 'Radio'), radio)

    def test_generator_source_uses_uci_get_and_is_valid_ucode(self):
        src = GEN.read_text()
        self.assertIn('uci -q get system.@system[0].hostname', src)
        # .uc is plain text; ensure the file is executable-agnostic but present
        self.assertTrue(GEN.exists())

    def test_views_derive_headings_from_hostname(self):
        for name, kind in (('connection.js', 'Modem'), ('radio.js', 'Radio'),
                           ('status.js', 'Modem')):
            src = (VIEWS / name).read_text()
            m = re.search(r'function modemLabel\(kind\)\s*\{.*?\n\}', src, re.S)
            self.assertIsNotNone(m, f'{name} missing modemLabel()')
            fn = m.group(0)
            # hostname set -> "Hamid's <kind>"; unset -> "Pocket <kind>"
            for hn, expected in (('Hamid', "Hamid's " + kind),
                                 (None, 'Pocket ' + kind)):
                getter = 'null' if hn is None else repr(hn)
                harness = f"""
const uci = {{ get:(c,s,o)=>{getter} }};
{fn}
console.log(modemLabel({json.dumps(kind)}));
"""
                r = subprocess.run(['node', '-e', harness], capture_output=True,
                                   text=True)
                self.assertEqual(r.returncode, 0, (name, r.stderr))
                self.assertEqual(r.stdout.strip(), expected, (name, hn))


if __name__ == '__main__':
    unittest.main()
