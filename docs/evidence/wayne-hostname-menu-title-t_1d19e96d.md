# Hostname-derived LuCI menu/page titles (t_1d19e96d)

## What changed
LuCI 24.10 builds its menu tree only from `/usr/share/luci/menu.d/*.json`
(`build_pagetree()` in `luci-base/ucode/dispatcher.uc`). There is **no runtime
menu registration hook** in this version (verified against the 24.10
`dispatcher.uc` source: menu titles come solely from the JSON `title` field,
and non-string `title` values are dropped by the schema filter). So:

- **Option (a) (runtime ucode/lua menu registration) is rejected** — the API
  does not exist on this LuCI. The only "runtime" path is the legacy Lua
  controller bridge, which serves cbi pages, not menu title overrides.
- **Option (b) (view sets `document.title`/h1 only)** is used for the *page*
  headings (which live entirely in the JS views), but it cannot affect the
  *menu tree*, so it is insufficient alone.
- **Option (c) (on-boot/on-commit generator rewrites the menu JSON titles)**
  is the only mechanism that can drive the navigation menu from the hostname.
  LuCI's menu index cache is keyed on the files' mtime/size
  (`hash_filelist`), so regenerating the JSON invalidates the cache and the
  new title is picked up on the next page load. **This is the approach used.**

### Files
- `overlay-openwrt/usr/lib/wayne/wayne-menu-title.uc` — generator. Reads
  `uci -q get system.@system[0].hostname`; sets menu title to
  `<hostname>'s Modem` / `<hostname>'s Radio`; empty hostname falls back to
  `Pocket Modem` / `Pocket Radio`. Rewrites only the `title` of the modem and
  radio menu nodes, preserving all other keys.
- `overlay-openwrt/etc/init.d/wayne-menu-title` (START=95) and
  `overlay-openwrt/etc/uci-defaults/99-wayne-menu-title` — run the generator
  at boot and enable the init service.
- `overlay-openwrt/etc/hotplug.d/uci/11-wayne-menu-title` — re-runs the
  generator on any `uci commit system`, so a hostname change made through
  LuCI or CLI re-labels the menu without editing files by hand (next load
  picks it up).
- `overlay-openwrt/usr/share/luci/menu.d/luci-app-wayne-modem.json` /
  `luci-app-wayne-radio.json` — shipped default titles are now
  `Pocket Modem` / `Pocket Radio` (the fallback), so the ROM never shows a
  hardcoded "Wayne Modem"/"Wayne Radio" menu title.
- `overlay-openwrt/www/luci-static/resources/view/wayne-modem/status.js` and
  `connection.js` — added `modemLabel(kind)` which reads
  `uci.get('system','@system[0]','hostname')` and renders the page h2, the
  in-page navbar, and the footer as `<hostname>'s Modem` (fallback `Pocket
  Modem`).
- `scripts/assemble-2410.py` — `install_wayne_modem_menu()` now stages the
  generator + init.d + uci-defaults + hotplug files and creates the
  `S95wayne-menu-title` boot link.
- `.github/workflows/build-2410-split-rom.yml` — rootfs gate now also checks
  the new files ship.
- `scripts/test-dashboard.py`, `scripts/test-menu-title.py` — menu-title and
  view-label tests updated/added.

## Verification

### Offline
- `node --check` passes on `connection.js`, `radio.js`, `status.js`.
- `python3 scripts/test-menu-title.py` (new) and `python3 scripts/test-dashboard.py`
  pass: shipped menu fallback titles, generator source shape, and the view
  `modemLabel()` produces `Hamid's Modem` / `Hamid's Radio` when hostname is
  `Hamid` and `Pocket Modem` / `Pocket Radio` when unset.
- Rendered textual proof (hostname=Hamid), from the actual view code paths:

  Modem menu JSON (after generator) →
  ```json
  { "admin/modem/wayne-modem": { "title": "Hamid's Modem", ... } }
  ```
  Radio menu JSON (after generator) →
  ```json
  { "admin/modem/wayne-radio": { "title": "Hamid's Radio", ... } }
  ```
  View `modemLabel('Modem')` with hostname `Hamid` → `Hamid's Modem`
  View `modemLabel('Radio')` with hostname `Hamid` → `Hamid's Radio`
  View `modemLabel('Modem')` with hostname unset → `Pocket Modem`
  View `modemLabel('Radio')` with hostname unset → `Pocket Radio`

### Hardware / on-device
- **Not verified on hardware.** No device reboot/flash was performed (task
  constraint). The generator's `popen('uci -q get ...')` and the menu-cache
  mtime invalidation are verified against the LuCI 24.10 source and offline
  tests, not by observing a live page. Also the radio **page heading** in
  `radio.js` is carried by the concurrent radio-rework task (t_1b8982d4)
  which owns that file; the radio **menu** title is committed here.

### CI
- `Modem menu and dashboard offline tests` workflow **passed** for the final
  commit (`0e1e3e8`). This runs `test-menu-title.py`, `test-dashboard.py`,
  `test-dbus.py` (the rootfs-gate check that originally caught the missing
  K10 stop link) and the rest of the menu/page regression suite.
- `Build OpenWrt Wayne` (full image) **failed at a toolchain download step**
  ("Download AOSP gcc"/"Download busybox-static", exit code 8). This is a
  transient Actions-environment network failure: the sibling's independent
  commit (`26a3358a`) failed at the identical download step with the same
  exit code, with no code changes in common. It is not a regression from this
  change; the offline gate that covers these files is green.

## Rejected alternatives
- Runtime menu registration from ucode/lua (option a): not supported by this
  LuCI (menu built purely from static JSON).
- Only-sets `document.title`/h1 (option b): fixes the page, not the menu
  tree; used for the page headings but must be combined with (c).
- Rewriting menu JSON in the build (still ends with a fixed title) would not
  reflect a runtime hostname change; the generator is the durable solution.
