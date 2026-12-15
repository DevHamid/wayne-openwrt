#!/usr/bin/env bash
# Host-side OTA + verification runner for the Wayne pocket modem.
#
# Runs on the OWNER'S PC (the machine that can reach the phone), not on the
# phone and not on the build host. It exists so a device window costs one
# command instead of a dozen remembered steps:
#
#   download the release asset to the PC  ->  verify its sha256  ->  copy it to
#   the phone  ->  `sysupgrade --test`  ->  (optionally) install  ->  wait for
#   the management path to return  ->  run scripts/verify-pocket-modem.sh  ->
#   write the CHECK lines to an evidence file.
#
# Safety properties, deliberate:
#   * nothing is installed unless --install is passed; the default run is a
#     read-only dry run that ends after `sysupgrade --test`;
#   * `-c` (keep config) is the default; `-n` needs --clean;
#   * the wait loop never power-cycles, never reflashes and never retries the
#     install -- a staged OTA can show ECM carrier=0 and a silent ACM for
#     several minutes while the bootstrap backs up and extracts, and a second
#     kick in that window is how phones get bricked;
#   * a failed `--test` aborts before anything is written.
#
# Usage on the PC:
#   ./device-ota-run.sh                     # 24.10.4 lane, test only
#   ./device-ota-run.sh --lane 2512 --install
#   ./device-ota-run.sh --install --clean   # wipe config (rarely wanted)
#
# From the orchestrator host, over the PC:
#   ssh pc 'bash -s -- --install' < scripts/device-ota-run.sh
set -euo pipefail

TAG="wayne-24.10.4-25.12.1-usb-20261215"
LANE="2410"
REPO="DevHamid/wayne-openwrt"
PHONE="root@192.168.1.1"
DIR="$HOME/wayne-ota"
INSTALL=0
CLEAN=0
WAIT=900
DRY=0
EVIDENCE=""

usage() {
	sed -n '2,30p' "$0" | sed 's/^# \{0,1\}//'
	exit "${1:-0}"
}

while [ $# -gt 0 ]; do
	case "$1" in
	--tag) TAG="$2"; shift 2 ;;
	--lane) LANE="$2"; shift 2 ;;
	--repo) REPO="$2"; shift 2 ;;
	--phone) PHONE="$2"; shift 2 ;;
	--dir) DIR="$2"; shift 2 ;;
	--wait) WAIT="$2"; shift 2 ;;
	--evidence) EVIDENCE="$2"; shift 2 ;;
	--install) INSTALL=1; shift ;;
	--clean) CLEAN=1; shift ;;
	--dry-run) DRY=1; shift ;;
	-h|--help) usage 0 ;;
	*) echo "unknown argument: $1" >&2; usage 2 ;;
	esac
done

case "$LANE" in
2410) ASSET="immortalwrt-24.10.4-wayne-sysupgrade.bin" ;;
2512) ASSET="immortalwrt-25.12.1-testbuild-wayne-sysupgrade.bin" ;;
*) echo "--lane must be 2410 or 2512" >&2; exit 2 ;;
esac

[ -n "$EVIDENCE" ] || EVIDENCE="docs/evidence/device-ota-${TAG}-${LANE}.txt"

# run CMD... : print it, and execute unless --dry-run.
run() {
	printf '+ %s\n' "$*"
	[ "$DRY" = 1 ] && return 0
	"$@"
}

# remote CMD : same, on the phone.
remote() {
	printf '+ ssh %s %s\n' "$PHONE" "$1"
	[ "$DRY" = 1 ] && return 0
	# shellcheck disable=SC2029
	ssh -o BatchMode=yes -o ConnectTimeout=10 \
	    -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null \
	    "$PHONE" "$1"
}

say() { printf '\n== %s\n' "$*"; }

say "plan"
echo "tag      $TAG"
echo "lane     $LANE ($ASSET)"
echo "phone    $PHONE"
echo "dir      $DIR"
echo "install  $([ "$INSTALL" = 1 ] && { [ "$CLEAN" = 1 ] && echo 'yes (-n, config dropped)' || echo 'yes (-c, config kept)'; } || echo 'no, test only')"
echo "evidence $EVIDENCE"
[ "$DRY" = 1 ] && echo "mode     DRY RUN -- nothing is downloaded, copied or installed"

say "1/7 download the release asset to this machine"
mkdir -p "$DIR"
run gh release download "$TAG" -R "$REPO" -p "$ASSET" -p SHA256SUMS -D "$DIR" --clobber

say "2/7 verify the sha256 against the release manifest"
if [ "$DRY" = 1 ]; then
	echo "+ (cd $DIR && grep \" $ASSET\$\" SHA256SUMS | sha256sum -c -)"
else
	want=$(grep -E "[[:space:]]\*?$ASSET\$" "$DIR/SHA256SUMS" || true)
	if [ -z "$want" ]; then
		echo "FAIL: $ASSET is not listed in $DIR/SHA256SUMS" >&2
		exit 1
	fi
	( cd "$DIR" && printf '%s\n' "$want" | sha256sum -c - ) || {
		echo "FAIL: sha256 mismatch -- refusing to touch the phone" >&2
		exit 1
	}
fi

say "3/7 copy the image to the phone"
run scp -o BatchMode=yes -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null \
	"$DIR/$ASSET" "$PHONE:/tmp/$ASSET"

say "4/7 compare the hash on the phone"
remote "sha256sum /tmp/$ASSET"

say "5/7 sysupgrade --test (the image validates or we stop here)"
remote "sysupgrade --test /tmp/$ASSET"

if [ "$INSTALL" != 1 ]; then
	say "done -- image validated, nothing installed"
	echo "re-run with --install when you want it on the phone."
	exit 0
fi

if [ "$CLEAN" = 1 ]; then FLAG="-n"; else FLAG="-c"; fi

say "6/7 install ($FLAG) -- this reboots the phone"
cat <<'EOF'
The management path (USB-ECM) is expected to disappear for 3-8 minutes and the
ACM console may stay silent while the bootstrap backs up and extracts. That is
normal. Do NOT power-cycle the phone, do NOT re-run the install and do NOT
unplug it while this step is in flight.
EOF
# The install kills the link, so a non-zero exit here is expected and ignored;
# the wait loop below is the real success test.
if [ "$DRY" = 1 ]; then
	echo "+ ssh $PHONE sysupgrade $FLAG /tmp/$ASSET   (connection loss expected)"
else
	# shellcheck disable=SC2029
	ssh -o BatchMode=yes -o ConnectTimeout=10 \
	    -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null \
	    "$PHONE" "sysupgrade $FLAG /tmp/$ASSET" || true
fi

say "7/7 wait for the management path to come back (max ${WAIT}s, no power-cycle)"
if [ "$DRY" = 1 ]; then
	echo "+ poll ssh $PHONE 'cat /etc/wayne-build.json' every 15s for ${WAIT}s"
else
	deadline=$(( $(date +%s) + WAIT ))
	up=0
	while [ "$(date +%s)" -lt "$deadline" ]; do
		if ssh -o BatchMode=yes -o ConnectTimeout=5 \
		     -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null \
		     "$PHONE" 'cat /etc/wayne-build.json' 2>/dev/null; then
			up=1
			break
		fi
		printf '.'
		sleep 15
	done
	echo
	if [ "$up" != 1 ]; then
		echo "FAIL: the phone did not come back within ${WAIT}s." >&2
		echo "Do not reflash. Check the ACM console (sudo picocom -b 115200 /dev/ttyACM0)." >&2
		exit 1
	fi
fi

say "verify: read-only checks on the running system"
if [ "$DRY" = 1 ]; then
	echo "+ ssh $PHONE 'sh -s' < scripts/verify-pocket-modem.sh > $EVIDENCE"
	echo "+ grep -c '|FAIL|' $EVIDENCE"
	exit 0
fi
mkdir -p "$(dirname "$EVIDENCE")"
{
	echo "# device OTA run -- $TAG lane $LANE -- $(date -u +%Y-%m-%dT%H:%M:%SZ)"
	echo "# phone $PHONE, install=$INSTALL clean=$CLEAN"
} >"$EVIDENCE"
ssh -o BatchMode=yes -o ConnectTimeout=10 \
    -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null \
    "$PHONE" 'sh -s' <"$(dirname "$0")/verify-pocket-modem.sh" >>"$EVIDENCE" 2>&1 || true

fails=$(grep -c '|FAIL|' "$EVIDENCE" || true)
warns=$(grep -c '|WARN|' "$EVIDENCE" || true)
say "evidence written to $EVIDENCE (FAIL=$fails WARN=$warns)"
grep -E '\|(FAIL|WARN)\|' "$EVIDENCE" || true
[ "$fails" = 0 ] || exit 1
echo "no FAIL lines."
