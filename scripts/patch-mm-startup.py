#!/usr/bin/env python3
"""Repair no-udev QRTR startup in an offline rootfs (never against live /)."""
from pathlib import Path
import sys


def patch_startup(root):
    root = Path(root).resolve()
    if root == Path('/'):
        raise ValueError('offline rootfs required')
    wrapper = root / 'usr/sbin/ModemManager-wrapper'
    monitor = root / 'usr/sbin/ModemManager-monitor'
    proto = root / 'lib/netifd/proto/modemmanager.sh'
    texts = {p: p.read_text() for p in (wrapper, monitor, proto)}
    daemon = '\t/usr/sbin/ModemManager "$@" 1>/dev/null 2>/dev/null &\n'
    if '# Wayne pre-daemon readiness gate' not in texts[wrapper]:
        if texts[wrapper].count(daemon) != 1:
            raise ValueError('unexpected MM wrapper daemon anchor')
        texts[wrapper] = texts[wrapper].replace(daemon,
            '\t# Wayne pre-daemon readiness gate (also covers procd respawn).\n'
            '\t/usr/lib/wayne/wayne-modem-ready prepare &\n'
            '\tCHILD="$!"\n'
            '\twait "$CHILD" || return 1\n' + daemon)
    enable = ('\tmmcli --modem="${device}" --timeout 120 --enable || {\n'
              '\t\tproto_notify_error "${interface}" MM_MODEM_DISABLED\n'
              '\t\treturn 1\n\t}\n')
    if '# Wayne paired-port enable' not in texts[proto]:
        if texts[proto].count(enable) != 1:
            raise ValueError('unexpected MM netifd enable anchor')
        texts[proto] = texts[proto].replace(enable,
            '\t# Wayne paired-port enable; other modem types retain native enable.\n'
            '\tif [ "${device}" = qcom-soc ]; then\n'
            '\t\t/usr/lib/wayne/wayne-modem-ready enable || {\n'
            '\t\t\tproto_notify_error "${interface}" MM_WAYNE_NOT_READY\n'
            '\t\t\tproto_block_restart "${interface}"\n'
            '\t\t\treturn 1\n\t\t}\n'
            '\telse\n' + enable + '\tfi\n')
    anchor = '\t# setup connect args; APN mandatory (even if it may be empty)'
    if '# Wayne post-registration readiness' not in texts[proto]:
        if texts[proto].count(anchor) != 1:
            raise ValueError('unexpected MM netifd connect anchor')
        texts[proto] = texts[proto].replace(anchor,
            '\t# Wayne post-registration readiness: re-enable only if disabled.\n'
            '\tif [ "${device}" = qcom-soc ]; then\n'
            '\t\t/usr/lib/wayne/wayne-modem-ready preconnect || {\n'
            '\t\t\tproto_notify_error "${interface}" MM_WAYNE_NOT_READY\n'
            '\t\t\tproto_block_restart "${interface}"\n'
            '\t\t\treturn 1\n\t\t}\n\tfi\n\n' + anchor)
    anchor = '\n\tmm_report_events_from_cache\n'
    replacement = (
        '\n\t# Pair immediately, before the slower unrelated cached hotplug replay.\n'
        '\t# Every procd respawn must pair both ports, not just the first boot.\n'
        '\tif ! MM_OWNER_PID="$CHILD" /usr/lib/wayne/mm-netport-replay; then\n'
        '\t\tlogger -t mm-netport "pairing failed; returning failure to bounded procd respawn"\n'
        '\t\tkill -TERM "$CHILD" 2>/dev/null\n'
        '\t\twait "$CHILD"\n'
        '\t\treturn 1\n'
        '\tfi\n') + anchor
    if '/usr/lib/wayne/mm-netport-replay' not in texts[wrapper]:
        if texts[wrapper].count(anchor) != 1:
            raise ValueError('unexpected MM wrapper replay anchor')
        texts[wrapper] = texts[wrapper].replace(anchor, replacement)
    anchor = '\tsysfspath=$(modemmanager_get_field "${modemstatus}" "modem.generic.physdev")\n'
    if '# Wayne QRTR UID fallback' not in texts[monitor]:
        if texts[monitor].count(anchor) != 1:
            raise ValueError('unexpected MM monitor physdev anchor')
        texts[monitor] = texts[monitor].replace(anchor, anchor +
            '\t# Wayne QRTR UID fallback: the SoC has no physical sysfs control port.\n'
            '\t[ -n "${sysfspath}" ] || [ "${device}" != "qcom-soc" ] || sysfspath="qcom-soc"\n')
    for path, text in texts.items():
        path.write_text(text)


if __name__ == '__main__':
    patch_startup(sys.argv[1])
