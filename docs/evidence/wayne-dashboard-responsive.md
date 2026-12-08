# Adaptive dashboard verification

Task: `t_6d9dc2d0`. Baseline: `cba9910`.

## Scope and decisions

- Preserve shadcn colors, borders, radius tokens, typography inheritance, content,
  controls and telemetry. This is responsive polish, not a redesign.
- Mobile-first stacking keeps each card readable; 768px/1200px add two/three
  columns. The original desktop weighted tiles and equal resource columns remain.
- Signal metrics use single-column label/value rows below 480px, preserving
  scanability without tall label-then-value blocks. Cores use two columns below
  768px and one at 320px or narrower. Quick actions remain at least 44px tall.
- Fluid 12–24px padding, gaps, numeric type, chart height and battery height
  reduce phone scroll length without changing desktop maxima.
- `minmax(0,1fr)`, zero intrinsic minimums and wrapping prevent overflow rather
  than hiding it. The CSS battery reserves its terminal gutter; existing SVG
  `viewBox` charts use 100% width and a fluid height.

## Browser evidence

Real Chromium via Browser Use/CDP; production `00_wayne.js` build/render code
and production CSS, with explicitly synthetic telemetry and disabled RPC.
No phone/bridge access, radio action, reboot, flash or local ROM build.

Generate a standalone fixture:

```sh
python3 scripts/dashboard-layout-fixture.py > "$TMPDIR/dashboard.html"
```

Open the file, resize in browser device tools, run `auditDashboardLayout()`.
Use `setFixtureState('loading'|'populated'|'long'|'error')` with one state string
at a time. Toggle `document.body.className = 'dark'` / `''` for theme coverage.

Observed matrix: 68 cases, all passing.

| Widths (CSS px) | Themes | States | Result |
| --- | --- | --- | --- |
| 360, 390, 430 | light, dark | loading, populated, long, error | 24 passes |
| 280, 320, 479, 480, 600, 767, 768, 1024, 1199, 1200, 1440 | light, dark | populated, long | 44 passes |

Checks: expected grid columns; document scroll width equals viewport; all visible
HTML/SVG boxes stay inside the dashboard and their cards; child scroll widths do
not overflow (battery terminal explicitly checked against its reserved gutter);
SVGs retain a viewBox and fit their plot; all buttons at least 44×44px; no recorded
JavaScript errors. Long strings wrap without `overflow:hidden` or clipping rules.

Same-fixture baseline comparison in light mode:

| Width | Card padding, before → after | Battery number | Battery card height |
| --- | --- | --- | --- |
| 390px | 20px → 12px | 48px → 32px | 304.69px → 197.86px |
| 1024px | 24px → 20.48px | 48px → 44.48px | 404.50px → 375.59px |
| 1440px | 24px → 24px | 48px → 48px | 404.50px → 400.50px |

The 1024px two-column and 1440px three-column grids are preserved. Height is the
rendered grid item height, including row stretch, not a physical-device measure.
Screenshot capture succeeded; image-analysis service refused with HTTP 403.
Consequently these are measured DOM/layout results, not a screenshot-based
visual verdict or an authenticated full-LuCI/device integration test.

## Tests and CI

`python3 scripts/test-dashboard.py -v`: exit 0, five tests, four passed and one
explicit skip because native ucode is absent. Includes byte-exact dashboard
installation, ACL wiring, runtime/theme wiring and responsive fixture contracts.
`git diff --check`: exit 0.

ROM assembly ran only in `build-2410-split-rom.yml`:
[run 48039217853](https://github.com/DevHamid/wayne-openwrt/actions/runs/48039217853)
completed **successfully** for exact code commit
`653a1733f2537f3d11c92e68d80ec6082887e031`. Helper tests (including the dashboard
suite), rootfs assembly/router checks, boot packing, ROM ZIP/container checks and
artifact upload all passed. Kernel source run `48025598989` was pinned to
`93589096dbc6bbb1bcff1f6756fb69da0dc17f2f`; community run was `47987897198`.

Artifact: `wayne-openwrt-2410-rom`, ID `16158476994`, 681483539 bytes,
server digest `sha256:acb9452ba8fa21806453d58903ddca2bfab9864805c327f3319ccaceb1c5c553`.
This receipt identifies the CI artifact; it is not a local extraction/hash check.

Non-blocking workflow warnings: existing registry-absent kernel with userspace
QRTR discovery; empty release tag/offline manifest; Node action runtime
deprecation; checkout cleanup could not find a URL for the existing
`modem/registry/mapper/source` submodule and emitted git exit 128 after artifact
upload. The ROM job and all required build/check steps concluded success.
No release was requested or published, and nothing was deployed/flashed.
