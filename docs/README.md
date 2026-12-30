# Wayne OpenWrt Documentation

This index groups the project docs by what a reader needs to do. The two canonical current-status pages are the short [consumer progress report](../PROGRESS.md) and the [technical reference](../README.md); dated topic notes preserve their narrower investigations without replacing the current status.

## Start here

| Reader / task | Document |
|---|---|
| I want to know what works today, what is blocked, and what remains | [Wayne Pocket Modem — Progress](../PROGRESS.md) |
| I need the technical architecture, build flow, install/update limits, radio details, or troubleshooting | [Technical Reference](../README.md) |
| I want to bring up OpenWrt on a different phone | [Reusable New-Device Porting Guide](guides/porting-new-device.md) |

## Guides and reference

| Area | Document | Scope |
|---|---|---|
| New hardware | [Porting OpenWrt to another phone](guides/porting-new-device.md) | General bring-up phases, evidence gates, install safety, and Wayne lessons that can transfer to other devices. |
| Installation and updates | [Upgrade and release audit](upgrade-release-audit.md) | Project-specific recovery ZIP and custom updater formats; point-in-time audit and explicit safety limits. |
| SIM switching | [SIM-switch source investigation](wayne-sim-switch-investigation.md) | Open/blocked on recovery: distinguishes failed MM slot mapping from untested UIM provisioning/DDS routes; exact historical outputs and safe read-only collector. |
| LTE / modem startup | [LTE r24 startup and recovery](lte-r24-startup-recovery.md) | Managed ModemManager startup contract and service-level test results from a particular device session. |
| LuCI wireless | [Wireless page integration](luci-wireless.md) | Native LuCI/netifd integration design and an earlier device/offline audit. |
| Wi-Fi diagnostics | [Native WLAN audit](wifi-native-audit.md) | Loader, firmware/PHY, native wireless, and packaging observations from a dated audit. Current fresh-flash blocker is documented in the main reference. |
| Wi-Fi capability | [Dual-band safety assessment](wayne-dbs-safety-assessment.md) | Why concurrent dual-band is not qualified and why the project keeps a single-band AP. |
| Kernel / modem crash | [Crash analysis](crash-analysis-20261126.md) | Forensic record of an earlier modem SSR/IPA panic; current fixes and their verification boundary are in the technical reference. |

## Evidence, diagrams, and background

- [Wayne Radio device evidence (JSON)](evidence/wayne-radio-2026-12-03.json) — dated readout and scope of a radio-page audit.
- [Wayne Radio prior-art inventory (JSON)](evidence/wayne-radio-prior-art.json) — sources reviewed during that UI work.
- [Dual-band read-only evidence (JSON)](data/wayne-dbs-readonly-20261203.json) — supporting data for the single-band decision.
- [WebUI showcase: screenshots from the phone](screenshots/README.md) — nine dark-theme captures of the running LuCI WebUI (Home, Status, Cellular, Wi-Fi, SMS Manager, Battery, Storage, System, Thermal), 30 December 2026.
- [Deployment diagram source (JSON)](data/deployment.json)
- Diagrams: [deployment](diagrams/deploy.svg), [roadmap](diagrams/roadmap.svg), [activity](diagrams/activity.svg), [release timeline](diagrams/timeline.svg). Dark variants are alongside these SVGs.
- [Knowledge note: why a vendor 4.19 kernel can run newer OpenWrt userspace](knowledge-notes/2026-10-16-why-419-carries-newer-openwrt.md) — historical explainer from the earlier bring-up; its baseline/version examples are not the current release status.

## Reading dated evidence correctly

A topic audit may describe the source tree, an offline fixture, one boot, or one image rather than the current flashed phone. Read its date and scope before treating a statement as current. For today's verified capabilities and the fresh-flash Wi-Fi gate, start with [PROGRESS.md](../PROGRESS.md) and [README.md](../README.md).

`PROGRESS.md` is the single consumer status page. The older [`PROGRESS-USER.md`](PROGRESS-USER.md) path is retained as a redirect for existing links, not as a second status source. Keep current claims in the two root pages and preserve detailed investigations as dated, scoped topic records.
