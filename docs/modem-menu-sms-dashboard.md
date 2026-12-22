# Dedicated Modem menu and live dashboard

Kanban: `t_71927ee0`.

## SMS Manager root cause and packaging

The 25.12 assembler explicitly listed `luci-app-sms-manager` in `OMITTED`.
The self-hosted feed had only its architecture-all 1.0.9 IPK, no SMS APK.
The IPK's menu also supplied `admin/modem`; without it the dedicated parent
was absent. A prior workaround placed Wayne Modem and Wayne Radio in Network.

The 25 assembler now verifies a pinned feed payload (commit
`4d01417c1c2f044952c4ad676fabdfbdc8eaf43a`, SHA-256
`ee06c8d6ab9c8ef8a66ed37490eab14510e983c5d1f28c2174ee698bcca0036d`),
rejects paths/links and ELF binaries, and uses native `apk mkpkg` to create
`luci-app-sms-manager` version `1.0.9-r1`, architecture `noarch`. A private APK ID-cache mapping sets target root ownership even for static APK
tooling; host extended ACLs are excluded. Only its shell/JS/config payload crosses the format boundary:
no IPK metadata, opkg database, foreign executables or package maintainer scripts.
Existing SMS views, config, RPC forwarding helper, optional LED scripts and ACL
ship together. ModemManager remains the modem owner; `sms-tool` and native LuCI
and RPC dependencies are explicit. Source URL/hash/version enter ROM provenance.
The native installed DB, config, ACL, receive/send views and RPC helper are gated.
The 24/opkg installer continues using its community package.

The upstream APK host-tool download had disappeared (3.0.11 returned HTTP 404).
The shared build workflow now pins the retrieved 3.0.12 archive and its SHA-256.

## Menu and branding

The ROM overlay, not the optional SMS package, now owns `admin/modem`.
After package installation the shared assembler installs the authoritative menu:
Dashboard, Wayne Modem, Wayne Radio and SMS Manager, with child ACL gates.
SMS retains its UCI gate and all six working subviews. Wayne Modem presents
read-only identity/connection details and links to the existing confirmed
Dashboard APN/data controls; Wayne Radio retains its armed RF policy controls.
The rootfs service gate checks this dedicated parent instead of Network.

UI branding is Modem/Phone. The asset is `modem-house.svg`, and the dashboard
CSS root is `modem-dashboard`; `ns-*` are private component class names, not UI
branding. Historical reference/test filenames remain provenance/compatibility.

## Motion and data contract

The pinned reference HTML's RF beam flow, ripple and desktop pointer tilt are
adapted in production JS/CSS, not only in a standalone HTML mockup. Flow/ripples
run only with fresh, connected, positive measured traffic. Real chart histories
slide into place on new samples using the browser Animation API (700ms).
Hover/arrow keys inspect actual samples. No random metrics or fake histories
from the reference are copied. Existing ten-second LuCI polling supplies real
status, CPU/network-counter deltas and signal; it preserves focused/dirty forms,
resets on reboot and keeps gaps for missing readings. No new background timer.

Pause motion stops CSS/JS motion while reads continue. OS reduced-motion disables
both. Stale/failed telemetry stops traffic effects and keeps confirmed write
and permission gates intact. Light/dark styling remains scoped to the dashboard.

## Reproducible offline verification

```sh
python3 scripts/test-2410.py -v
python3 scripts/test-2512.py -v
python3 scripts/test-dashboard.py -v
python3 scripts/test-dbus.py -v
# Install these outside the repository; export NODE_PATH to that node_modules.
npm install --prefix "$TMPDIR/modem-tests" jsdom@26.1.0 playwright@1.66.0
export NODE_PATH="$TMPDIR/modem-tests/node_modules"
"$TMPDIR/modem-tests/node_modules/.bin/playwright" install chromium
node scripts/test-netsync-dashboard.cjs
node scripts/test-wayne-radio.cjs
node scripts/test-modem-dashboard-browser.cjs
# Native APK tooling on PATH
python3 scripts/test-sms-apk.py --apk /path/to/apk
```

The native APK test builds the pinned source payload with APK v3, checks target-root
ownership and no host xattrs, extracts it offline with native APK tooling, and
verifies every required SMS file and menu view. It performs no target script,
ROM package solver, SMS send/receive or device operation. Full 25 release assembly
runs the native solver against its actual rootfs and verifies its installed DB.

Chromium verifies actual running chart animations and advancing RF animation
times, pause/resume, reduced motion, keyboard chart inspection, refresh/data
control clicks, stale-animation stop and no overflow at 360/390/768/1440 pixels
in light and dark modes, with no page errors. DOM tests cover endpoint wiring,
APN/charge validation, dirty/focus preservation, permission failures and reboot.
The PR workflow runs the Python, DOM, Radio and Chromium regressions.

Scope: offline packaging/browser evidence only. No image build, phone deployment,
live SMS send/receive, authenticated device LuCI navigation or RF action was
performed. Native ucode and built-WLFW checks may be skipped on hosts without
those prerequisites; skips are not target execution evidence.
