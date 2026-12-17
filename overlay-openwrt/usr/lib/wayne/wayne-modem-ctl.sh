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
#   restart-mm  REFUSED by default: a ModemManager restart wedges wayne until reboot
#               (docs/evidence/wayne-mm-restart-wedge-20261217.md). Test-only escape:
#               WAYNE_ALLOW_MM_RESTART=1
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
QMICLI=/usr/bin/qmicli
MM_INIT=/etc/init.d/modemmanager

# APN comes from UCI so the owner can change it without rebuilding. Fall back
# to the carrier-default "internet" (TELKOMSEL) that the proven bring-up uses.
get_apn() {
	apn="$(uci -q get wayne-modem.main.apn 2>/dev/null)"
	[ -n "$apn" ] || apn="internet"
	printf '%s' "$apn"
}

# Clear stale PAP/CHAP credentials from the 3GPP profile matching $1.
#
# Modem NVRAM ships carrier profiles with leftover usernames/passwords from a
# different operator (e.g. profile 4 "internet" carries the Indosat wap/wap123
# pair). On a SIM that expects auth=NONE the network answers the PDP context
# activation with "implicitly-detached", so the bearer reports connected but
# no traffic is ever routed. Clearing auth on the matching profile fixes the
# attach. Safe/no-op when qmicli is absent or no profile matches: profile
# writes are NVRAM-only and do not touch EFS calibration.
sanitize_profile() {
	apn="$1"
	[ -x "$QMICLI" ] || return 0
	idx="$("$QMICLI" -d qrtr://0 --wds-get-profile-list=3gpp 2>/dev/null \
		| awk -v want="$apn" '
			/^[[:space:]]*\[[0-9]+\]/ { i=$1; gsub(/[^0-9]/,"",i); next }
			/APN:/ { v=$0; sub(/^.*APN:[[:space:]]*/,"",v);
			         gsub(/[^A-Za-z0-9._-]/,"",v);
			         if (v == want && i != "") { print i; exit } }')"
	[ -n "$idx" ] || return 0
	"$QMICLI" -d qrtr://0 \
		--wds-modify-profile="3gpp,${idx},apn=${apn},pdp-type=IP,auth=NONE,username=,password=" \
		>/dev/null 2>&1
	# Point the EPS default-attach profile at this one. At boot the modem
	# attaches using whatever profile is set as default; observed default was
	# profile 5, and the live attach bearer came up as type "default-attach"
	# with APN "byu" (a carrier walled garden) sharing rmnet_data0 with the
	# healthy "internet" bearer. Aligning the default with the APN we actually
	# use keeps one attach context instead of two. Reversible NVRAM-only write.
	# NOTE: the TCP/ICMP failure is NOT yet proven to be caused by this.
	"$QMICLI" -d qrtr://0 --wds-set-default-profile-number="3gpp,${idx}" \
		>/dev/null 2>&1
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
		sanitize_profile "$apn"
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
		# UNSUPPORTED (verified on device 2026-12-17). Restarting ModemManager
		# leaves rmnet_ipa0 DOWN, so the prepare gate refuses to launch the
		# daemon; when it does launch, its probe burst EAGAINs qmi-proxy and the
		# netport pairing failure kills the daemon. The modem then stays gone
		# until a reboot. Refuse by default so a UI tap cannot wedge a working
		# pocket modem; WAYNE_ALLOW_MM_RESTART=1 is the deliberate test escape.
		if [ "${WAYNE_ALLOW_MM_RESTART:-0}" != "1" ]; then
			report restart-mm 0 "unsupported on this build; reboot the device instead (see docs/evidence/wayne-mm-restart-wedge-20261217.md)"
			break
		fi
		if [ -x "$MM_INIT" ]; then
			out="$("$MM_INIT" restart 2>&1)"
			rc=$?
			[ $rc -eq 0 ] && report restart-mm 1 "ModemManager restarted (unsupported path)" \
			                  || report restart-mm 0 "rc=${rc}: ${out}"
		else
			report restart-mm 0 "${MM_INIT} not present"
		fi
		;;
	*)
		report "${action:-none}" 0 "unknown action; use connect|disconnect|enable|disable|restart-mm"
		;;
esac