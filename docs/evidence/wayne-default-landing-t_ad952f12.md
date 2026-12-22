# Default landing page → modem page (task t_ad952f12, 14 December 2026)

## Question

Opening `http(s)://192.168.1.1` must land on the Pocket Modem page; if that page's
package is not installed it must fall back to the existing Wayne Modem connection
view, then to stock Status → Overview, with no 404 and no redirect loop.

## What this ImmortalWrt build actually honours (verified from the release images)

Both lane base images were downloaded from `downloads.immortalwrt.org` and
inspected directly (not from source trees):

| Image | sha256 |
|---|---|
| `24.10.4/targets/armsr/armv8/immortalwrt-24.10.4-armsr-armv8-rootfs.tar.gz` | `16e1cd7c5dfb4b944119024843612b39afc1e6980383c6114a5966cca1b77fc5` |
| `25.12.1/targets/armsr/armv8/immortalwrt-25.12.1-armsr-armv8-rootfs.tar.gz` | `55945c8ef456e1b1dfc0d9d3f5456e5ba65d653c47a1fcc24a8c028c81626f9c` (matches the `ROOTFS_SHA256` pinned in `scripts/assemble-2512.py`) |

Findings, identical in both images:

- `/etc/config/luci` has **no default-page key** (`lang`, `mediaurlbase`,
  `resourcebase`, `ubuspath` only). No `luci.main.default_page` exists in
  `dispatcher.uc` either.
- `/etc/config/uhttpd` has **no `index_page`**; uhttpd's built-in index list
  (`index.html`, `index.htm`, `default.html`, `default.htm`) therefore serves the
  shipped `/www/index.html`, which is a plain
  `<meta http-equiv="refresh" content="0; URL=cgi-bin/luci/">` — no JS.
- `/usr/share/ucode/luci/dispatcher.uc` resolves the landing page for an empty
  request path: `build_pagetree()` starts at `{action:{type:'firstchild'}}`,
  `resolve_page()` calls `resolve_firstchild()`, which picks the eligible child
  with the smallest `node_weight()` = `min(order, 9999)` (+10000 when
  `auth.login`), recursing into children whose action is `firstchild`.
- `check_depends()` supports `depends.fs` with an **array of alternatives (OR)**
  and the kinds `file` / `executable` / `directory` / `absent` — so an entry can
  be offered only while its view file exists, at request time.
- Stock admin-level orders are `admin/status` 10, `admin/system` 20,
  `admin/services` 30, `admin/nas` 40, `admin/vpn` 50, `admin/network` 60,
  `admin/logout` 999 (identical in 24.10.4 and 25.12.1).

Conclusion: the supported lever is the `order` values in
`/usr/share/luci/menu.d/*.json` plus `depends.fs` gates — no patched dispatcher,
no hand-written index.html, no extra CGI, nothing that can break the web root.

## Change

| File | Change |
|---|---|
| `overlay-openwrt/usr/share/luci/menu.d/wayne-modem-section.json` | `admin/modem` order `30 → 1`; `admin/modem/dashboard` order `1 → 20` and gated on `view/wayne-modem/status.js` |
| `overlay-openwrt/usr/share/luci/menu.d/luci-app-wayne-modem.json` | `depends.fs` OR-gate on `view/wayne-modem/modem.js` (sibling package) or `view/wayne-modem/connection.js` (this ROM) |
| `overlay-openwrt/usr/share/luci/menu.d/luci-app-wayne-radio.json` | `depends.fs` on `view/wayne-modem/radio.js` so the group cannot resolve to a missing view |
| `scripts/test-landing.py` (+ `scripts/fixtures/luci-2410-menu-base.json`) | offline resolver test |
| `scripts/check-router-rootfs.py` | assembled-rootfs gate on the same ordering |
| `.github/workflows/{build-2410-split-rom,test-modem-dashboard}.yml` | run `scripts/test-landing.py` |

The sibling board's package (`DevHamid/wayne-opkg-feed`,
`packages/luci-app-wayne-modem`) registers the **same route**
`admin/modem/wayne-modem` with view `wayne-modem/modem`, so the landing URL is
stable whether or not the package is installed; only the rendered view changes.

## Verified offline

- `python3 scripts/test-landing.py -v` — 8 tests, all pass. The test reimplements
  `build_pagetree`, `check_fs_depends`, `check_uci_depends`, `node_weight`,
  `resolve_firstchild` and `resolve_page` from the shipped dispatcher, builds the
  tree from the stock 24.10.4 menu set (`scripts/fixtures/luci-2410-menu-base.json`,
  merged verbatim from the rootfs tarball above) plus this repo's `menu.d` files
  and its real `/etc/config/*`, and asserts:
  - package installed → `admin/modem/wayne-modem`;
  - package owns the entry (view `wayne-modem/modem`) → `admin/modem/wayne-modem`;
  - package absent, ROM `connection.js` present → `admin/modem/wayne-modem`;
  - no modem views at all → `admin/status/overview`, action type `template`
    (not the dispatcher's 404 `firstchild` path);
  - revert recipe (`admin/modem` order back to 30) → `admin/status/overview`.
- `python3 scripts/test-2410.py` (38 tests, 1 skipped), `python3
  scripts/test-2512.py` (17), `python3 scripts/test-dashboard.py` +
  `scripts/test-menu-title.py` (11, 1 skipped), `python3 scripts/test-dbus.py`
  (4, 1 skipped) — all pass after the change.

## NOT verified

- **No hardware.** The bridge `devhamid@100.86.22.114` refused connections
  (port 22 timeout) for both attempts during this run, so nothing was read from or
  exercised on the phone; per task constraint nothing was flashed, rebooted or
  sysupgraded. "Fresh flash lands on the modem page" remains unobserved.
- **Not run under real `ucode`.** The `ucode` interpreter is not installed on this
  host and has no distro package available, so the resolver is a faithful Python
  model of `dispatcher.uc` (line-level cross-check against the shipped file), not
  the dispatcher itself. The CI image gate (`check-router-rootfs.py`) runs against
  a genuinely assembled rootfs but still does not execute the dispatcher.
- The sibling package's own `menu.d` entry (no `fs` gate) is outside this repo;
  if the package is installed with its view file missing, the landing page would
  render a broken view. That case is the package's to gate.

## CI (commit `c703078` on main)

- `Modem menu and dashboard offline tests` — **success**, including the new
  `python3 scripts/test-landing.py -v` step (run 49221078756).
- `Build OpenWrt Wayne` — failed in `Download busybox-static (aarch64, Alpine
  prebuilt)` (run 49221078860). The identical step failed the same way on the
  parent commit `7f91c42` (run 49215152548), so this is the known transient
  external-download failure, not a regression from this change. It means the
  full-image path (and `check-router-rootfs.py` against a real assembled rootfs)
  did not run for this commit.
