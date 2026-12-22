#!/usr/bin/env python3
"""Install the ICNSS-only guard in the feed's native Wireless view."""
from pathlib import Path
import re
import sys


def patch_wireless(source):
    if "'require tools.wayne-wireless as wayneWireless';" in source:
        return source
    declaration = r"callTxPowerList\s*:\s*rpc\.declare\(\{\s*object\s*:\s*'iwinfo'\s*,\s*method\s*:\s*'txpowerlist'\s*,\s*params\s*:\s*\[\s*'device'\s*\]\s*,\s*expect\s*:\s*\{\s*results\s*:\s*\[\s*\]\s*\}\s*\}\)"
    updated, count = re.subn(declaration, 'callTxPowerList: wayneWireless.txPowerList', source)
    if count != 1:
        raise ValueError('Wireless TX-power RPC contract changed')
    anchor = "o=ss.taboption('general',CBIWifiTxPowerValue,'txpower',"
    start = updated.find(anchor)
    if start < 0:
        raise ValueError('Wireless TX-power option contract changed')
    end = updated.find('o.wifiNetwork=radioNet;', start)
    if end < 0:
        raise ValueError('Wireless TX-power network binding missing')
    end += len('o.wifiNetwork=radioNet;')
    updated = updated[:end] + 'wayneWireless.configureTxPower(o,radioNet.getWifiDeviceName());' + updated[end:]
    # LuCI parses dependency pragmas only at the beginning of a module.
    return "'require tools.wayne-wireless as wayneWireless';\n" + updated


if __name__ == '__main__':
    path = Path(sys.argv[1]) / 'www/luci-static/resources/view/network/wireless.js'
    path.write_text(patch_wireless(path.read_text()))
