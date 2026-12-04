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
    texts = {p: p.read_text() for p in (wrapper, monitor)}
    anchor = '\n\tmm_report_events_from_cache\n'
    replacement = anchor + (
        '\t# Every procd respawn must pair both ports, not just the first boot.\n'
        '\tif ! MM_OWNER_PID="$CHILD" /usr/lib/wayne/mm-netport-replay; then\n'
        '\t\tlogger -t mm-netport "pairing failed; returning failure to bounded procd respawn"\n'
        '\t\tkill -TERM "$CHILD" 2>/dev/null\n'
        '\t\twait "$CHILD"\n'
        '\t\treturn 1\n'
        '\tfi\n')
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
