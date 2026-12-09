---
version: alpha
name: Wayne Pocket Modem
colors:
  primary: "#18181b"
  on-primary: "#fafafa"
  surface: "#ffffff"
  on-surface: "#18181b"
  muted: "#52525b"
  border: "#e4e4e7"
  success: "#15803d"
  warning: "#a16207"
  danger: "#b91c1c"
  chart-1: "#0f766e"
  chart-2: "#6366f1"
  ring: "#52525b"
typography:
  body:
    fontFamily: "ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif"
    fontSize: 14px
    lineHeight: 1.5
  value:
    fontFamily: "ui-sans-serif, system-ui, sans-serif"
    fontSize: 32px
    fontWeight: 600
    lineHeight: 1.15
spacing:
  sm: 8px
  md: 16px
  lg: 24px
rounded:
  sm: 6px
  md: 12px
  lg: 16px
components:
  card:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.on-surface}"
    rounded: "{rounded.lg}"
    padding: "{spacing.lg}"
  action:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.on-surface}"
    rounded: "{rounded.md}"
  action-pressed:
    backgroundColor: "{colors.primary}"
    textColor: "{colors.on-primary}"
---

## Overview

Operational, calm, mobile-first. Preserve the user's chosen luci-theme-shadcn shell and its actual full CSS color tokens; never replace it with a second theme. This is an existing interface redesign, not a landing page. The primary task is spotting power, radio or resource trouble before choosing a quick action. No editorial serif/cream prior, gradient wallpaper or decorative charts.

## Signature Element

An oversized horizontal battery silhouette with a precise charge fill and readable state, paired with real signal and transfer histories. The phone is a battery-powered modem; power belongs first, before resource detail.

## Colors

Neutral surfaces inherit `--panel-bg`, `--foreground`, `--secondary-foreground`, `--border` and `--primary` from shadcn. The light defaults above are fallback tokens, not a theme override. Dark fallback surface/text is #18181b/#fafafa, secondary text #a1a1aa, borders #3f3f46. Semantic colors in dark mode are success #4ade80, warning #facc15, danger #f87171; chart teal #2dd4bf and indigo #a5b4fc. Green means Charging or Full; amber means a held/not-charging or discharging battery, and red means a discharging battery at <=15%. Missing/unknown states stay neutral. Text always names state, so color is not the only signal. RX is solid teal and TX dashed indigo with textual legends. Charts inherit text and border chrome. Body contrast target 4.5:1; graphical marks 3:1.

## Typography

Use the existing theme's system UI stack, tabular numeric readings, 32px key values, 20px operator/SSID and 14px supporting text. No downloaded fonts. SSIDs, errors and translated strings wrap. CJK uses system fallbacks without letterspacing or forced single-line truncation.

## Layout

Spacing scale 4/8/12/16/24/32px. Battery, LTE and Wi-Fi are top-level peers with LTE allotted more room for four measurements. A second resource row shows CPU, GPU, RAM and system storage. Percentage gauges show only actual CPU ticks, KGSL GPU percentages and memory/storage quantities; missing inputs have no filled gauge. All four requested histories are inline in the relevant cards, not detached decoration. Cards use minmax(0,1fr); below 768px stack them in reading order, at intermediate widths use two columns, and at desktop use three top-level and four resource columns. Page owns scroll; never create nested horizontal scroll. Charts reserve 80px and explain their window/units. Quick actions retain 44px minimum hit targets and focus across polling.

## Elevation & Depth

Flat solid cards with 1px theme borders, no shadows, blur, gradients or animated glow. Separation uses whitespace and a restrained secondary surface.

## Shapes

One 16px card radius with 12px actions and 6px meters derived from it. Do not pill every element. The battery graphic earns a rounded rectangular enclosure because it depicts a physical battery.

## Components

Battery: charge number, charging/discharging/full/unknown state, temperature, proportional silhouette. CPU: actual utilization, online/total cores, real cluster frequencies, live sensor peak and per-core bars. RAM: used/total, a semantic meter and temperature only from explicitly named DDR/DRAM/memory zones. GPU: load and clock from observed KGSL nodes and temperature from GPU user thermal zones. CPU, GPU and RAM temperatures remain independent; absent zones render Unavailable. The read-only Wayne inventory found CPU/CPUSS and gpu-usr sensors, but no RAM/DDR sensor. The system section uses a responsive definition grid and preserves native firmware, hostname, kernel, load and uptime details. Storage: root filesystem used/total, free capacity and usage history. Radio and traffic charts: DOM-created inline SVG only, fixed viewBox, stable aspect, no external dependencies; accessible title and latest textual values. Histories hold at most 60 samples in page memory, add only fresh device uptime samples, reset across boot/counter reset and show gaps for missing data. First throughput sample says measuring, not zero. Missing sensor/counter states give a specific reason. RPC failure marks displayed data stale, disables actions, and retries via LuCI's existing poll. No fabricated histories.

Buttons keep default, hover, focus-visible (3px outline), active, pressed, disabled and sending states from the existing confirmed control flow. No new action authority or generic file/exec ACL.

## Motion & Interaction

No continuous CSS animation or interpolation. Poll-driven SVG updates are immediate. Reduced motion needs no alternate transition because no animation is introduced. No extra timer: existing Status polling owns lifecycle; modem reads remain throttled to ten seconds, inexpensive metrics sampled on each poll.

## Do's and Don'ts

Keep native LuCI details below the cards. Replace the stock System include in the overlay to show measured identity/topology without the MTP debug label. Never hardcode eight working cores or an advertised clock when sysfs says otherwise. No CDNs, heavy chart packages, fake transfer rates, seeded samples or random data. Keep existing LTE, Wi-Fi and confirmed quick actions.

## Accessibility Constraints & Accepted Debt

Keyboard focus survives polling; controls retain native confirmation and accessible pressed state. SVG charts have textual equivalents and legends distinguish line style as well as color. Test 375/768/1440px in both themes, errors, absent data and first-sample states. Device/relay latency prevents a meaningful field Core Web Vitals claim; no p75 claim. Lab target is CLS <0.1 on authenticated warm overview at 375px, desktop browser over the existing USB bridge tunnel; baseline is not yet measured. Prefer fixed graph dimensions and no third-party resources. The phone currently has no password: retain the security warning, never hide it for a screenshot.

## Research Log

Reading this as an operational phone-modem dashboard in the existing shadcn visual language: ENERGY 2 / RHYTHM 2 / MOTION 1. Rounded neutral cards group hardware subsystems; the battery silhouette is the power focal point; compact circular resource gauges make load comparison scannable. Typography stays inherited for LuCI consistency, and real-state green/amber/red indicators communicate power attention rather than decoration. The supplied references are [E-Bike](https://dribbble.com/shots/27445321), [Solar Charge](https://dribbble.com/shots/26747756), and [EvoCare](https://dribbble.com/shots/27648142); no copied imagery, fake map or invented telemetry is introduced. Offline screenshots and geometry are layout evidence, not installed-device qualification.
