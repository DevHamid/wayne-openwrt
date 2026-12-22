#!/bin/sh
# wayne-modem-status — emit one JSON object describing the wayne modem.
#
# Backend for the LuCI "Wayne Modem" status page (luci-app-wayne-modem).
# Called by the page (via rpcd file.exec, as root) on a poll interval; it is
# deliberately STATELESS and on-demand rather than a resident poller: the
# modem state already lives in ModemManager (state/registration/bearer), and
# mmcli can read all of it over the system bus at query time. A resident
# daemon would only duplicate MM's state and add a failure mode.
#
# Output (single line, valid JSON) — consumed by
# /www/luci-static/resources/view/wayne-modem/status.js:
#   {
#     "present": true|false,        modem object exists in ModemManager
#     "ts": <epoch>,                when this snapshot was taken
#     "modem":  { ... },            mmcli -m any --output-json  -> .modem
#     "signal": { ... },            mmcli --signal-get           -> .modem.signal
#     "bearer": { ... } | omitted   the connected DATA bearer (the one with an
#                                   interface + IP), when one exists
#   }
# When no modem is present it emits {"present":false,"ts":...,"error":...}
# so the page can render a clean "modem not detected" state instead of breaking.
#
# Why --output-json: mmcli 1.22 prints machine-readable JSON, which avoids the
# fragile column parsing the human tables would need on a busybox-only rootfs
# (no jq/python on device). We stitch the per-call JSON docs into one object
# with plain sed (strip each doc's outer braces, comma-join the "key":{...}
# forms). Passive MM signal data is optional; the page shares the dashboard NAS
# collector for live readings. A status read never changes signal polling.

MMCLI=/usr/bin/mmcli

emit_not_present() {
	err="$1"
	printf '{"present":false,"ts":%s,"error":"%s"}\n' "$(date +%s)" "$err"
	exit 0
}

# Strip the outermost { } so `{"modem":{...}}` becomes `"modem":{...}`.
unwrap() {
	printf '%s' "$1" | sed -e 's/^{//' -e 's/}$//'
}

[ -x "$MMCLI" ] || emit_not_present "mmcli-missing"

# ---- modem overview -------------------------------------------------------
MODEM_JSON="$("$MMCLI" -m any --output-json 2>/dev/null)"
[ -n "$MODEM_JSON" ] || emit_not_present "no-modem"
# Guard against mmcli printing an error object / empty modem.
printf '%s' "$MODEM_JSON" | grep -q '"modem":' || emit_not_present "no-modem"

# Every bearer index the modem currently holds (a reconnect leaves the old
# disconnected bearer object behind, so there can be several; prefer the
# CONNECTED one so the page shows live data, falling back to the first).
BEARER_NUMS="$(printf '%s' "$MODEM_JSON" | tr ',' '\n' | sed -n 's/.*Bearer\/\([0-9][0-9]*\).*/\1/p')"

# ---- passive signal detail ------------------------------------------------
SIGNAL_JSON="$("$MMCLI" -m any --signal-get --output-json 2>/dev/null)"
# {"modem":{"signal":S}} -> "signal":S   (stay balanced at every step)
#   unwrap outer {}        -> "modem":{"signal":S}
#   drop the "modem": key  -> {"signal":S}
#   unwrap that {}         -> "signal":S
SIGNAL_KEY="$(printf '%s' "$SIGNAL_JSON" \
	| sed -e 's/^{//' -e 's/}$//' \
	| sed -e 's/^"modem"://' \
	| sed -e 's/^{//' -e 's/}$//')"

[ -n "$SIGNAL_KEY" ] || SIGNAL_KEY='"signal":{}'

# ---- bearer detail --------------------------------------------------------
# The modem ALWAYS holds a "default-attach" EPS bearer (usually Bearer/0) that
# reports connected=yes but carries NO interface and NO IP config — reading it
# blanks every data field on the page (interface/IP/gateway/DNS/MTU/RX/TX all
# show "--"). The real data bearer is the CONNECTED one that ALSO exposes an
# interface (rmnet_data0). Score each bearer (+2 connected, +1 real interface)
# and keep the highest; break early once a fully-qualified bearer is found.
# Fall back to the first bearer seen so a disconnected modem still shows its
# (inactive) bearer.
BEARER_KEY=""
BEARER_FALLBACK=""
BEARER_SCORE=-1
for BEARER_NUM in $BEARER_NUMS; do
	BEARER_JSON="$("$MMCLI" -m any -b "$BEARER_NUM" --output-json 2>/dev/null)"
	case "$BEARER_JSON" in
		*'"bearer":'*) ;;
		*) continue ;;
	esac
	[ -n "$BEARER_FALLBACK" ] || BEARER_FALLBACK="$(unwrap "$BEARER_JSON")"
	bearer_score=0
	case "$BEARER_JSON" in
		*'"connected":"yes"'*) bearer_score=$((bearer_score + 2)) ;;
	esac
	# A real data bearer reports interface=rmnet_data0; a default-attach bearer
	# reports the "--" placeholder. Treat only a non-placeholder as qualified.
	BEARER_IFACE="$(printf '%s' "$BEARER_JSON" | sed -n 's/.*"interface":"\([^"]*\)".*/\1/p')"
	case "$BEARER_IFACE" in
		''|-- ) : ;;
		*) bearer_score=$((bearer_score + 1)) ;;
	esac
	if [ "$bearer_score" -gt "$BEARER_SCORE" ]; then
		BEARER_SCORE="$bearer_score"
		BEARER_KEY="$(unwrap "$BEARER_JSON")"
	fi
	[ "$BEARER_SCORE" -ge 3 ] && break
done
[ -n "$BEARER_KEY" ] || BEARER_KEY="$BEARER_FALLBACK"

# ---- assemble -------------------------------------------------------------
IPTYPE="$(uci -q get network.wwan.iptype)"
case "$IPTYPE" in ipv4|ipv6|ipv4v6) : ;; *) IPTYPE=unknown ;; esac
OUT="$(printf '{"present":true,"iptype":"%s","ts":%s,%s,%s' "$IPTYPE" "$(date +%s)" "$(unwrap "$MODEM_JSON")" "$SIGNAL_KEY")"
if [ -n "$BEARER_KEY" ]; then
	OUT="${OUT},${BEARER_KEY}"
fi
OUT="${OUT}}"
printf '%s\n' "$OUT"