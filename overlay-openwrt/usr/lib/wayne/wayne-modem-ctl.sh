#!/bin/sh
# wayne-modem-ctl — control actions for the wayne modem (LuCI backend).
#
# Usage: wayne-modem-ctl.sh {connect|disconnect|enable|disable|restart-mm}
#
# Companion to wayne-modem-status.sh. All actions drive ModemManager over the
# system bus with mmcli, the same control plane that brings the modem up at
# boot (wayne-dpm-open / wayne-mm-netport / wayne-uim-activate). Actions are
# deliberately narrow and reversible:
#   connect     simple-connect the default bearer (APN from UCI, default internet)
#   disconnect  tear down the active bearer(s)
#   enable      power/enable the modem (radio on)
#   disable     disable the modem (radio off)
#   restart-mm  restart the ModemManager service (recovers a wedged modem object)
#
# None of these touch EFS/calibration or the bootloader; worst case the modem
# re-registers on the next enable. ALWAYS exits 0 and reports the outcome as
# JSON so the page's fs.exec() never rejects on a nonzero code:
#   {"action":"connect","ok":true|false,"detail":"..."}
#
# NOTE (device-test safety): connect/disconnect/enable/disable/restart-mm all
# CHANGE live modem state. They never write partitions, EFS, or calibration.
# Disconnect/enable-off will drop LTE data until a connect/enable is issued.

MMCLI=/usr/bin/mmcli
MM_INIT=/etc/init.d/modemmanager

# APN comes from UCI so the owner can change it without rebuilding. Fall back
# to the carrier-default "internet" (TELKOMSEL) that the proven bring-up uses.
get_apn() {
	apn="$(uci -q get wayne-modem.main.apn 2>/dev/null)"
	[ -n "$apn" ] || apn="internet"
	printf '%s' "$apn"
}

# Emit the result JSON and exit 0 regardless of mmcli's exit code.
report() {
	action="$1"; ok="$2"; detail="$3"
	# Collapse newlines/quotes in detail so the JSON stays one valid line.
	detail="$(printf '%s' "$detail" | tr '\n' ' ' | sed -e 's/"/\\"/g')"
	if [ "$ok" = "1" ]; then
		printf '{"action":"%s","ok":true,"detail":"%s"}\n' "$action" "$detail"
	else
		printf '{"action":"%s","ok":false,"detail":"%s"}\n' "$action" "$detail"
	fi
	exit 0
}

action="${1:-}"

case "$action" in
	connect)
		apn="$(get_apn)"
		out="$("$MMCLI" -m any --simple-connect="apn=${apn}" 2>&1)"
		rc=$?
		[ $rc -eq 0 ] && report connect 1 "simple-connect apn=${apn} accepted" \
		                  || report connect 0 "rc=${rc}: ${out}"
		;;
	disconnect)
		out="$("$MMCLI" -m any --simple-disconnect 2>&1)"
		rc=$?
		[ $rc -eq 0 ] && report disconnect 1 "bearers disconnected" \
		                  || report disconnect 0 "rc=${rc}: ${out}"
		;;
	enable)
		out="$("$MMCLI" -m any --enable 2>&1)"
		rc=$?
		[ $rc -eq 0 ] && report enable 1 "modem enabled" \
		                  || report enable 0 "rc=${rc}: ${out}"
		;;
	disable)
		out="$("$MMCLI" -m any --disable 2>&1)"
		rc=$?
		[ $rc -eq 0 ] && report disable 1 "modem disabled" \
		                  || report disable 0 "rc=${rc}: ${out}"
		;;
	restart-mm)
		if [ -x "$MM_INIT" ]; then
			out="$("$MM_INIT" restart 2>&1)"
			rc=$?
			[ $rc -eq 0 ] && report restart-mm 1 "ModemManager restarted" \
			                  || report restart-mm 0 "rc=${rc}: ${out}"
		else
			report restart-mm 0 "${MM_INIT} not present"
		fi
		;;
	*)
		report "${action:-none}" 0 "unknown action; use connect|disconnect|enable|disable|restart-mm"
		;;
esac