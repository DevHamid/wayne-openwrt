---
version: alpha
name: Wayne Phone Modem
description: The supplied spatial dashboard adapted to live Wayne LTE telemetry.
colors:
  primary: "#0F172A"
  secondary: "#526071"
  tertiary: "#BE320C"
  neutral: "#F6F7F5"
  coral: "#FF5A1F"
  mint: "#047857"
  dark: "#0F1115"
  darkCard: "#171A21"
typography:
  h1:
    fontFamily: Plus Jakarta Sans, system-ui, sans-serif
    fontSize: 1.625rem
    fontWeight: 800
    lineHeight: 1.15
    letterSpacing: "-0.03em"
  body-md:
    fontFamily: Plus Jakarta Sans, system-ui, sans-serif
    fontSize: 0.875rem
    lineHeight: 1.5
  data:
    fontFamily: JetBrains Mono, ui-monospace, monospace
    fontSize: 0.875rem
rounded:
  sm: 10px
  md: 24px
  lg: 34px
spacing:
  sm: 8px
  md: 16px
  lg: 24px
components:
  button-primary:
    backgroundColor: "{colors.tertiary}"
    textColor: "#FFFFFF"
    rounded: "{rounded.sm}"
    padding: 12px
  button-primary-hover:
    backgroundColor: "{colors.primary}"
    textColor: "#FFFFFF"
  telemetry-downlink:
    backgroundColor: "{colors.coral}"
    textColor: "#0F172A"
  telemetry-uplink:
    backgroundColor: "{colors.mint}"
    textColor: "#FFFFFF"
  app-shell:
    backgroundColor: "{colors.neutral}"
    textColor: "{colors.primary}"
  dark-shell:
    backgroundColor: "{colors.dark}"
    textColor: "#F1F5F9"
  dark-card:
    backgroundColor: "{colors.darkCard}"
    textColor: "#F1F5F9"
---

## Overview

Source: DevHamid/wayne-opkg-feed, commit c9cba59fb0b512709abcc8f9acedb332dff9a5fd,
NetSync 5G × ImmortalWrt Pocket Modem Dashboard.html. User-owned direction takes
precedence over generic visual defaults. ENERGY 2 / RHYTHM 3 / MOTION 2.
The job is to assess modem connectivity, signal, traffic and battery at a glance.
The central supplied house artwork is a schematic, never a measured topology.

## Colors

Alabaster shell, white cards and coral navigation reproduce the reference.
Mint identifies uplink/battery state; coral identifies downlink and selection.
Accessible dark coral replaces bright coral behind small white button text.
Dark mode uses obsidian and obsidian-card with light slate text and coral-300.

## Typography

Jakarta-style geometric headings preserve the reference's rounded identity;
mono readings keep rapidly changing measurements aligned. Use installed fonts
with system fallbacks; do not make device management depend on third-party CDNs.

## Layout

Mobile: one column, wrapped navigation and 44px controls. Tablet: two columns,
with the house spanning the stage; desktop: asymmetric 4:5:3 telemetry / house /
signal stage, then two wide analytical cards. Gap 16px, fluid shell padding.

## Elevation & Depth

The house is the focal point. A restrained shell gradient and light card shadows
retain the supplied spatial depth. RF flow/ripples indicate fresh measured traffic;
new samples slide into the real SVG history over 700ms. Pause motion stops all
movement without stopping polls; reduced motion disables JS and CSS animation.
Pointer tilt follows the reference as an optional desktop interaction, not topology.
Arrow keys and pointer hover inspect measured chart samples.

## Shapes

34px shell, 24px cards, 10px fields; pills only for navigation and small state labels.

## Components

Real session rates (counter deltas), battery/CPU/Wi-Fi cards, serving-cell readout,
five-minute local history, session totals, APN editor and confirmed data actions.
A separate charge form binds to wayne.charge and retains unsaved edits on polling.

## Do's and Don'ts

Keep Wayne Modem and Wayne Radio separate. No band, mode or SIM write controls in
this dashboard. RF policy is linked to the separate armed-gated Radio page.
Never claim 5G, monthly quotas, ping, topology, efficiency, or historical readings
that the endpoints do not provide. Use Unavailable/Collecting messages explicitly.

## State and verification contract

Loading, no modem, read-only, endpoint error, stale cache and per-source failures
must remain visible. Disable writes on failed/stale telemetry or denied access.
Keep focused controls and dirty fields mounted across polls. Poll without overlap;
reset history on boot ID change or counter reset. Native controls, focus rings,
reduced-motion branch and no clipped mobile content. Static JS/CSS and isolated
DOM tests are the acceptance evidence while the device is offline; no device
contact, deployment, on-device screenshot or field performance claim is made.
