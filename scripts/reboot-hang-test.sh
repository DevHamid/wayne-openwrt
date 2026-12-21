#!/bin/sh
# reboot-hang-test.sh -- reboot the wayne phone N times and record whether the
# management link (USB-ECM + SSH) comes back. Stops COLD at the first hang: no
# second reboot, no reflash, no recovery writes (see wayne reboot-test safety).
#
# Usage:  ./reboot-hang-test.sh [COUNT] [MAX_WAIT_SECONDS]
#   COUNT         number of reboots to attempt            (default 3)
#   MAX_WAIT      how long to wait for SSH after a reboot  (default 300)
#
# Runs on the host that can reach the phone (or through the bridge), using the
# same ssh indirection as the rest of the wayne tooling:
#   HOST=devhamid@100.86.22.114  PHONE=root@192.168.1.1  KEY=~/.ssh/id_ed25519
#
# Exit codes: 0 all reboots returned, 2 a reboot hung (stopped cold), 1 setup error.
set -u

COUNT=${1:-3}
MAX_WAIT=${2:-300}
# MAX_WAIT is the SLOW threshold, not the deadline: a boot that returns late is
# still a returned boot, and treating it as a hang costs a whole series. Wait up
# to HARD_WAIT, then classify anything slower than MAX_WAIT as SLOW.
HARD_WAIT=${HARD_WAIT:-900}
# WAIT_CONNECTED=1 makes each reboot happen only after the modem is actually
# connected with a data route -- the condition under which the hang was seen.
WAIT_CONNECTED=${WAIT_CONNECTED:-0}
HOST=${HOST:-devhamid@100.86.22.114}
PHONE=${PHONE:-root@192.168.1.1}
KEY=${KEY:-$HOME/.ssh/id_ed25519}
OUT=${OUT:-$PWD/reboot-hang-test.json}

SSH_O="-F /dev/null -o BatchMode=yes -o ConnectTimeout=8 -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null"
PHONE_SSH="ssh -o ConnectTimeout=8 -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null $PHONE"

# The PC keeps the phone's USB console in a log file (acm-bridge.py). When a
# reboot hangs, the ONLY surviving evidence is what the phone printed after the
# last good boot, so capture the byte offset before each reboot and dump the
# delta afterwards. CONLOG="" disables it.
CONLOG=${CONLOG:-/tmp/acm2.log}

host() { # run a command on the bridge host itself
	ssh $SSH_O -i "$KEY" "$HOST" "$1" 2>&1 | tr -d '\r' | grep -v Warning
}

conlog_size() {
	[ -n "$CONLOG" ] || { echo 0; return; }
	host "stat -c %s $CONLOG 2>/dev/null || echo 0" | grep -E '^[0-9]+$' | head -1
}

conlog_since() { # conlog_since <offset> <lines>
	[ -n "$CONLOG" ] || return 0
	host "tail -c +$(($1 + 1)) $CONLOG 2>/dev/null | strings | tail -$2"
}

phone() { # run a command on the phone through the bridge
	ssh $SSH_O -i "$KEY" "$HOST" "$PHONE_SSH '$1' 2>&1" 2>&1 | tr -d '\r' | grep -v Warning
}

bridge_up() { # is the host that reaches the phone reachable at all?
	ssh $SSH_O -i "$KEY" "$HOST" true >/dev/null 2>&1
}

wait_phone() { # wait_phone <max_wait> <previous_uptime> -> fresh uptime or nothing
	# A reachable phone is not a rebooted phone: the bridge can be down when
	# the reboot is issued, and a stale uptime would count as 'returned'.
	# Require the uptime to be lower than before the reboot.
	# A dead BRIDGE is not a hung phone: count those separately instead of
	# burning the deadline on an unreachable PC (a tailscale hiccup once
	# reported reboot 9 as HUNG while the phone had been up for minutes).
	deadline=$(( $(date +%s) + $1 ))
	BRIDGE_FAILS=0
	while [ "$(date +%s)" -lt "$deadline" ]; do
		if ! bridge_up; then
			BRIDGE_FAILS=$((BRIDGE_FAILS + 1))
			echo "bridge unreachable (#$BRIDGE_FAILS), still waiting" >&2
			sleep 20
			continue
		fi
		up=$(phone 'cut -d. -f1 /proc/uptime' | grep -E '^[0-9]+$' | head -1)
		[ -n "$up" ] && [ "$up" -lt "$2" ] && { echo "$up"; return 0; }
		sleep 20
	done
	return 1
}

echo '{"test":"reboot-hang","reboots":[' > "$OUT"
sep=
i=1
rc=0
while [ "$i" -le "$COUNT" ]; do
	before=$(phone 'cut -d. -f1 /proc/uptime' | grep -E '^[0-9]+$' | head -1)
	if [ -z "$before" ]; then
		# A single failed sample is usually a transient on the PC's USB link
		# (the host iface re-enumerates), not a dead phone. Retry before
		# aborting the whole series.
		n=0
		while [ -z "$before" ] && [ $n -lt 8 ]; do
			n=$((n + 1))
			echo "phone not reachable yet before reboot $i (retry $n/8)" >&2
			sleep 15
			before=$(phone 'cut -d. -f1 /proc/uptime' | grep -E '^[0-9]+$' | head -1)
		done
	fi
	if [ -z "$before" ]; then
		echo "ERROR: phone not reachable before reboot $i" >&2
		rc=1
		break
	fi
	if [ "$WAIT_CONNECTED" = 1 ]; then
		# wait for the modem to be connected with a default route before rebooting
		wdeadline=$(( $(date +%s) + 600 ))
		while [ "$(date +%s)" -lt "$wdeadline" ]; do
			# NOTE: the command passed to phone() is wrapped in single quotes for the
			# nested ssh hop, so it must not contain single quotes itself.
			st=$(phone 'mmcli -m any -K | grep -m1 state' | sed 's/.*: //')
			rt=$(phone 'ip route | grep -c ^default' | grep -E '^[0-9]+$' | head -1)
			[ "$st" = connected ] && [ "${rt:-0}" -ge 1 ] && break
			sleep 15
		done
		echo "pre-reboot $i: modem=${st:-?} routes=${rt:-?}"
	fi
	started=$(date -u +%Y-%m-%dT%H:%M:%SZ)
	consz=$(conlog_size)
	phone 'reboot' >/dev/null
	t0=$(date +%s)
	sleep 90
	if up=$(wait_phone "$HARD_WAIT" "$before"); then
		elapsed=$(( $(date +%s) - t0 ))
		slow=no
		[ "$elapsed" -gt "$MAX_WAIT" ] && slow=yes
		modem=$(phone 'mmcli -m any -K 2>/dev/null | grep -m1 state' | sed 's/.*: //')
		routes=$(phone 'ip route | grep -c ^default')
		# Wait for the modem HERE, not at the next pre-reboot check: a boot that
		# needs the heal only shows it minutes in, and sampling at the 84 s
		# return recorded heal=0 for a boot that never connected within 600 s
		# (barbase16 reboot 2). Poll first, then read the counters, so each
		# record describes the whole boot.
		connected_at=none
		if [ "$WAIT_CONNECTED" = 1 ]; then
			cdeadline=$(( $(date +%s) + ${CONNECT_WAIT:-600} ))
			while [ "$(date +%s)" -lt "$cdeadline" ]; do
				st=$(phone 'mmcli -m any -K | grep -m1 state' | sed 's/.*: //')
				rt=$(phone 'ip route | grep -c ^default' | grep -E '^[0-9]+$' | head -1)
				if [ "$st" = connected ] && [ "${rt:-0}" -ge 1 ]; then
					connected_at=$(phone 'cut -d. -f1 /proc/uptime' | grep -E '^[0-9]+$' | head -1)
					modem=$st; routes=$rt
					break
				fi
				sleep 15
			done
		fi
		# Per-boot health counters, so a fixed bug can be proven gone instead
		# of eyeballed: MM's QMI peek failures (the "SIM not detected" loop),
		# qmi-proxy bind failures (the stray-socket loop) and how often the heal
		# had to act. logread still holds the boot at this point.
		peek=$(phone 'logread | grep -c "Couldn.t peek QMI port"' | grep -E '^[0-9]+$' | head -1)
		bind=$(phone 'logread | grep -c "Address in use"' | grep -E '^[0-9]+$' | head -1)
		heal=$(phone 'logread | grep -c "wayne-heal"' | grep -E '^[0-9]+$' | head -1)
		printf '%s{"n":%s,"started":"%s","outcome":"returned","returned_after_s":%s,"slow":"%s","uptime":%s,"modem":"%s","default_routes":%s,"connected_at":%s,"peek_failures":%s,"proxy_bind_failures":%s,"heal_actions":%s}' \
			"$sep" "$i" "$started" "$elapsed" "$slow" "$up" "$modem" "$routes" "$connected_at" "${peek:-?}" "${bind:-?}" "${heal:-?}" >> "$OUT"
		echo "reboot $i: returned after ${elapsed}s (slow=${slow}, uptime ${up}s, modem=${modem:-?}, routes=${routes:-?}, connected_at=${connected_at}, peek=${peek:-?}, bind=${bind:-?}, heal=${heal:-?})"
	else
		# A hang leaves the gadget alive but no shell. Dump whatever the phone
		# printed after the last good boot so the stall point is visible.
		conl=$(conlog_since "${consz:-0}" 120 | tr '\n' '|' | tr -d '"' | cut -c1-4000)
		# Which side actually failed? A phone that booted fine can still look
		# dead when the host never brought the USB netdev up (the gadget picks a
		# RANDOM MAC each boot, so the host iface name changes and a stale
		# NetworkManager profile never matches). Record the host link state.
		hlink=$(host 'ip -br addr show | grep -E "^enx"' | tr '\n' '|' | tr -s ' ' | tr -d '"')
		nmstate=$(host 'nmcli -t -f DEVICE,STATE,CONNECTION device 2>/dev/null | grep -E "^enx"' | tr '\n' '|' | tr -d '"')
		printf '%s{"n":%s,"started":"%s","outcome":"HUNG","waited":%s,"bridge_failures":%s,"host_links":"%s","host_nm":"%s","console_after_reboot":"%s"}' \
			"$sep" "$i" "$started" "$MAX_WAIT" "${BRIDGE_FAILS:-0}" "$hlink" "$nmstate" "$conl" >> "$OUT"
		echo "reboot $i: HUNG - no SSH within ${HARD_WAIT}s (bridge failures: ${BRIDGE_FAILS:-0}). Stopping cold; do not reflash or reboot again." >&2
		echo "--- host USB netdevs: ${hlink:-none} ---" >&2
		echo "--- host NetworkManager: ${nmstate:-none} ---" >&2
		if [ -n "$conl" ]; then
			echo "--- console output after the reboot (${CONLOG}) ---" >&2
			echo "$conl" | tr '|' '\n' >&2
		else
			echo "--- console was silent after the reboot ---" >&2
		fi
		rc=2
		break
	fi
	sep=,
	i=$((i + 1))
done
echo ']}' >> "$OUT"
echo "result written to $OUT"
exit $rc
