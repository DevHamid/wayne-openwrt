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
    modem_init = root / 'etc/init.d/modemmanager'
    texts = {p: p.read_text() for p in (wrapper, monitor, proto, modem_init)}
    stop_marker = '# Wayne active-bearer shutdown ordering'
    if stop_marker not in texts[modem_init]:
        anchor = 'start_service() {'
        if texts[modem_init].count(anchor) != 1:
            raise ValueError('unexpected ModemManager init start anchor')
        stop_hook = (
            'stop_service() {\n'
            '\t# Wayne active-bearer shutdown ordering. rc.common calls this before procd_kill.\n'
            '\t# Let netifd disconnect the WDS bearer while ModemManager D-Bus is alive.\n'
            '\tlocal status up attempt modemstatus mmcli\n'
            '\t[ "$(uci -q get network.wwan.proto 2>/dev/null)" = "modemmanager" ] || return 0\n'
            '\t[ "$(uci -q get network.wwan.device 2>/dev/null)" = "qcom-soc" ] || return 0\n'
            '\tstatus=$(ubus call network.interface.wwan status 2>/dev/null) || {\n'
            '\t\tlogger -t modemmanager "cannot read wwan state; refusing MM stop"\n'
            '\t\texit 1\n'
            '\t}\n'
            '\tup=$(printf "%s\\n" "$status" | jsonfilter -e "@.up" 2>/dev/null) || up=\n'
            '\tcase "$up" in\n'
            '\t\tfalse) return 0 ;;\n'
            '\t\ttrue) ;;\n'
            '\t\t*) logger -t modemmanager "unknown wwan state; refusing MM stop"; exit 1 ;;\n'
            '\tesac\n'
            '\tif ! ubus call network.interface.wwan down >/dev/null 2>&1; then\n'
            '\t\tlogger -t modemmanager "wwan teardown request failed; refusing MM stop"\n'
            '\t\texit 1\n'
            '\tfi\n'
            '\tattempt=0\n'
            '\twhile [ "$attempt" -lt 30 ]; do\n'
            '\t\tstatus=$(ubus call network.interface.wwan status 2>/dev/null) || status=\n'
            '\t\tup=$(printf "%s\\n" "$status" | jsonfilter -e "@.up" 2>/dev/null) || up=\n'
            '\t\t[ "$up" = false ] && break\n'
            '\t\tattempt=$((attempt + 1))\n'
            '\t\tsleep 1\n'
            '\tdone\n'
            '\tif [ "$up" != false ]; then\n'
            '\t\tlogger -t modemmanager "wwan did not go down; refusing MM stop"\n'
            '\t\texit 1\n'
            '\tfi\n'
            '\tmmcli=${MMCLI:-/usr/bin/mmcli}\n'
            '\tmodemstatus=$("$mmcli" -m qcom-soc -K --timeout=5 2>/dev/null) || {\n'
            '\t\tlogger -t modemmanager "cannot read post-teardown modem state; refusing MM stop"\n'
            '\t\texit 1\n'
            '\t}\n'
            "\tif printf '%s\\n' \"$modemstatus\" | grep -q 'modem.generic.state.*: connected'; then\n"
            '\t\tlogger -t modemmanager "modem still connected after netifd teardown; refusing MM stop"\n'
            '\t\texit 1\n'
            '\tfi\n'
            '}\n\n')
        texts[modem_init] = texts[modem_init].replace(anchor, stop_hook + anchor, 1)
    # Wayne: MM at debug level pairs the QMI port on the first try. Measured on
    # barbase17/18: 10 boots with DEBUG connected 16 s after MM start with zero
    # failed peeks; at INFO, 9 of 10 boots spent 44-46 failed peeks and
    # 200-600 s in a qrtr0 "no longer controllable" reprobe storm.
    # See docs/evidence/wayne-modem-discovery-race-20261220.md.
    #
    # The log goes to /tmp/mm.log, NOT /dev/null. "modem not detected after
    # reboot" is the one failure we cannot diagnose from outside: when MM never
    # creates the modem object, mmcli says only "No modems were found" and the
    # wrapper gives up once MM dies. Discarding MM's own log threw away the only
    # record of why. tmpfs is cleared on every boot, so the file costs one boot
    # of RAM and cannot accumulate across reboots; reboot-hang-test.sh copies it
    # out when a boot comes back without a modem.
    if 'LOG_LEVEL="DEBUG"' not in texts[modem_init]:
        if texts[modem_init].count('LOG_LEVEL="INFO"') != 1:
            raise ValueError('unexpected ModemManager LOG_LEVEL anchor')
        texts[modem_init] = texts[modem_init].replace('LOG_LEVEL="INFO"', 'LOG_LEVEL="DEBUG"', 1)
    logfile = '[ "$LOG_LEVEL" = "DEBUG" ] && procd_append_param command --log-file "/var/log/mm.log"'
    if '--log-file "/tmp/mm.log"' not in texts[modem_init]:
        if texts[modem_init].count(logfile) != 1:
            raise ValueError('unexpected ModemManager log-file anchor')
        texts[modem_init] = texts[modem_init].replace(logfile, logfile.replace('/var/log/mm.log', '/tmp/mm.log'), 1)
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
    connect = ('\tmmcli --modem="${device}" --timeout 120 --simple-connect="${connectargs}" || {\n'
               '\t\tif [ -n "${force_connection}" ] && [ "${force_connection}" -eq 1 ]; then\n'
               '\t\t\techo "Connection failed -> attempting restart"\n'
               '\t\t\tproto_notify_error "${interface}" MM_INTERFACE_RESTART\n'
               '\t\telse\n'
               '\t\t\tproto_notify_error "${interface}" MM_CONNECT_FAILED\n'
               '\t\t\tproto_block_restart "${interface}"\n'
               '\t\tfi\n'
               '\t\treturn 1\n'
               '\t}\n')
    if '# Wayne post-UIM connect retry' not in texts[proto]:
        if texts[proto].count(connect) != 1:
            raise ValueError('unexpected MM netifd simple-connect anchor')
        texts[proto] = texts[proto].replace(connect,
            '\t# Wayne post-UIM connect retry: right after a SIM switch the modem often\n'
            '\t# answers the first simple-connect with QMI CallFailed / cm error:\n'
            '\t# pending-redial-call-cleanup while it finishes clearing the previous\n'
            '\t# call. That transient used to fail the interface, and netifd teardown\n'
            '\t# then runs `mmcli --disable`, leaving the phone with no data until a\n'
            '\t# reboot. Retry the same connect briefly before failing.\n'
            '\tconnect_ok=0\n'
            '\tconnect_try=1\n'
            '\twhile [ "${connect_try}" -le 4 ]; do\n'
            '\t\tif connect_out=$(mmcli --modem="${device}" --timeout 120 \\\n'
            '\t\t\t--simple-connect="${connectargs}" 2>&1); then\n'
            '\t\t\tconnect_ok=1\n'
            '\t\t\tbreak\n'
            '\t\tfi\n'
            '\t\tcase "${connect_out}" in\n'
            '\t\t\t*pending-redial-call-cleanup*)\n'
            '\t\t\t\techo "connect attempt ${connect_try} deferred: ${connect_out}"\n'
            '\t\t\t\tif [ "${connect_try}" -lt 4 ]; then sleep 8; fi\n'
            '\t\t\t\tconnect_try=$((connect_try + 1))\n'
            '\t\t\t\tcontinue\n'
            '\t\t\t\t;;\n'
            '\t\t\t*)\n'
            '\t\t\t\tbreak\n'
            '\t\t\t\t;;\n'
            '\t\tesac\n'
            '\tdone\n'
            '\tif [ "${connect_ok}" -ne 1 ]; then\n'
            '\t\techo "connect failed: ${connect_out}"\n'
            '\t\tif [ -n "${force_connection}" ] && [ "${force_connection}" -eq 1 ]; then\n'
            '\t\t\techo "Connection failed -> attempting restart"\n'
            '\t\t\tproto_notify_error "${interface}" MM_INTERFACE_RESTART\n'
            '\t\telse\n'
            '\t\t\tproto_notify_error "${interface}" MM_CONNECT_FAILED\n'
            '\t\t\tproto_block_restart "${interface}"\n'
            '\t\tfi\n'
            '\t\treturn 1\n'
            '\tfi\n')
    anchor = '\n\tmm_report_events_from_cache\n'
    replacement = (
        '\n\t# Pair immediately, before the slower unrelated cached hotplug replay.\n'
        '\t# Keep MM alive while the net-port event and proxy recover. The replay\n'
        '\t# helper is itself bounded; this outer loop makes pairing retryable\n'
        '\t# instead of turning one transient QRTR failure into an MM kill.\n'
        '\tpair_attempt=0\n'
        '\twhile ! MM_OWNER_PID="$CHILD" /usr/lib/wayne/mm-netport-replay; do\n'
        '\t\tif ! kill -0 "$CHILD" 2>/dev/null; then\n'
        '\t\t\twait "$CHILD"\n'
        '\t\t\treturn 1\n'
        '\t\tfi\n'
        '\t\tpair_attempt=$((pair_attempt + 1))\n'
        '\t\tlogger -t mm-netport "both-port pairing not confirmed; retrying while ModemManager stays alive (attempt $pair_attempt)"\n'
        '\t\tsleep 2\n'
        '\tdone\n') + anchor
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
