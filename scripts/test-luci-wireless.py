#!/usr/bin/env python3
"""Regression contract for the native feed-view transform."""
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location('patch_wireless', Path(__file__).with_name('patch-luci-wireless.py'))
assert spec is not None and spec.loader is not None
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

class WirelessPatchTests(unittest.TestCase):
    def test_transform_preserves_other_wireless_controls_and_is_idempotent(self):
        source = "'use strict';'require rpc';var x={callTxPowerList:rpc.declare({object:'iwinfo',method:'txpowerlist',params:['device'],expect:{results:[]}})};o=ss.taboption('general',CBIWifiTxPowerValue,'txpower',_('Maximum transmit power'));o.wifiNetwork=radioNet;ssid.edit();security.edit();"
        updated = module.patch_wireless(source)
        self.assertIn('callTxPowerList: wayneWireless.txPowerList', updated)
        self.assertIn('wayneWireless.configureTxPower(o,radioNet.getWifiDeviceName());', updated)
        self.assertIn('ssid.edit();security.edit();', updated)
        self.assertEqual(module.patch_wireless(updated), updated)

    def test_unknown_feed_revision_fails_closed(self):
        with self.assertRaisesRegex(ValueError, 'contract changed'):
            module.patch_wireless("'use strict';return view.extend({});")

if __name__ == '__main__':
    unittest.main()
