#!/bin/sh
# Retry only failed WLAN bring-up attempts. Do not configure Wi-Fi again after
# one successful pass: procd respawn is time-based and also restarts exit 0.
LOAD=/usr/lib/wayne/wlan-load.sh
RETRY_DELAY=60

while :; do
    "$LOAD"
    status=$?
    [ "$status" -eq 0 ] && exit 0
    logger -t wayne-wlan "bring-up attempt failed (status=$status); retrying in ${RETRY_DELAY}s"
    sleep "$RETRY_DELAY"
done
