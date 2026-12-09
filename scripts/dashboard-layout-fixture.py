#!/usr/bin/env python3
"""Emit an offline browser fixture using the real dashboard build/render code.

Usage: python3 scripts/dashboard-layout-fixture.py > "$TMPDIR/dashboard.html"
Telemetry is deliberately synthetic; no router RPC or controls can run.
Use setFixtureState('loading'|'populated'|'long'|'error'|'missing'|'first'|'charging'|'low') in the browser console.
"""
import json
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
UI = BASE / 'overlay-openwrt/www/luci-static/resources/view'


def fixture_html():
    css = (UI / 'wayne-modem/dashboard.css').read_text()
    source = (UI / 'status/include/00_wayne.js').read_text()
    system_source = (UI / 'status/include/10_system.js').read_text()
    return '''<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Wayne dashboard offline layout fixture</title><style>
body { margin: 0; font: 14px/1.5 system-ui, sans-serif; background: #fafafa; }
main { padding: 16px; }
body.dark { background: #09090b; --foreground: #fafafa; --panel-bg: #18181b;
--border: #3f3f46; --secondary-foreground: #d4d4d8; --secondary: #27272a;
--primary: #fafafa; --primary-foreground: #18181b; }
.fixture-label { font-size: 12px; color: #52525b; margin: 0 0 12px; }
.dark .fixture-label { color: #d4d4d8; }
''' + css + '''</style><main><p class="fixture-label">Offline layout fixture. Synthetic telemetry; no device connection.</p><div id="mount"></div></main><script>
'use strict';
window.fixtureErrors = [];
window.addEventListener('error', e => fixtureErrors.push(e.message));
const E = (tag, attrs = {}, children = []) => {
    const node = document.createElement(tag);
    Object.entries(attrs).forEach(([key, value]) => {
        if (typeof value === 'function') node.addEventListener(key, value);
        else if (key === 'hidden' || key === 'disabled') node[key] = !!value;
        else node.setAttribute(key, value);
    });
    (Array.isArray(children) ? children : [children]).forEach(child => {
        if (child != null) node.append(child instanceof Node ? child : String(child));
    });
    return node;
};
const rpc = { declare: () => () => { throw new Error('Offline fixture forbids RPC'); } };
const L = { bind: (fn, self) => fn.bind(self), resource: () => 'data:text/css,' };
const dashboard = new Function('baseclass', 'rpc', 'ui', 'E', 'L', '_', ''' + json.dumps(source) + ''')(
    { extend: value => value }, rpc, {}, E, L, text => text);
const systemView = new Function('baseclass', 'rpc', 'E', 'L', '_', ''' + json.dumps(system_source) + ''')(
    { extend: value => value }, rpc, E, L, text => text);
function renderSystem(metrics = {}) {
    const old = document.querySelector('[data-wayne-system]'); if (old) old.remove();
    document.getElementById('mount').append(systemView.render([
        { hostname: 'fixture-wayne', kernel: 'fixture-kernel', release: { target: 'armsr/armv8', description: 'Offline test firmware' } },
        {}, { branch: 'LuCI fixture' }, metrics
    ]));
}
window.setFixtureState = state => {
    document.getElementById('mount').replaceChildren();
    delete dashboard.root;
    delete dashboard.previousMetrics;
    dashboard.allowed = false;
    dashboard.build();
    document.getElementById('mount').append(dashboard.root);
    renderSystem();
    if (state === 'loading') return;
    if (state === 'error') {
        dashboard.render({ status: { ok: false, detail: 'Fixture endpoint unavailable' }, metrics: { ok: false } });
        return;
    }
    const cores = Array.from({ length: 8 }, (_, id) => ({
        id, role: id < 4 ? 'efficiency' : 'performance', online: true,
        current_mhz: 633, ticks: { total: 1000, idle: 750 }
    }));
    const metrics = {
        ok: true, boot_id: 'offline-fixture', uptime: 100,
        identity: { model: 'MI 6X / wayne / Qualcomm Snapdragon 660', soc: 'Qualcomm Snapdragon 660', core_arch: 'Kryo 260', gpu: 'Adreno 512' },
        cpu: { ticks: { total: 8000, idle: 6000 }, temperature_c: 42.5, online: 8,
            count: 8, cores, clusters: [{ cores: 4, role: 'Efficiency', max_mhz: 1843 },
                { cores: 4, role: 'Performance', max_mhz: 2208 }] },
        gpu: { usage_percent: 0, usage_source: '/sys/class/kgsl/kgsl-3d0/gpu_busy_percentage', current_mhz: 266, clock_source: '/sys/class/kgsl/kgsl-3d0/gpuclk', temperature_c: 44.25, sensors: [{ name: 'gpu-usr', temperature_c: 44.25, source: '/sys/class/thermal/thermal_zone13/temp' }] },
        memory: { used_bytes: 536870912, total_bytes: 4294967296, temperature_c: 39.25, sensors: [{ name: 'ddr-0-usr', temperature_c: 39.25, source: '/sys/class/thermal/thermal_zone3/temp' }] },
        storage: { used_bytes: 104857600, total_bytes: 1073741824, available_bytes: 968884224 },
        interfaces: [{ kind: 'network', name: 'rmnet_data0', rx_bytes: 1000, tx_bytes: 1000 },
            { kind: 'wifi', name: 'wlan0', rx_bytes: 2000, tx_bytes: 1000 }]
    };
    const status = {
        ok: true, uptime: 100,
        battery: { percent: 78, present: true, charging: false, plugged: true,
            status: 'Not charging', temperature_c: 31.2 },
        lte: { present: true, enabled: true, data: true, operator: 'Fixture operator',
            state: 'connected', band: 'eutran-3', sim_slot: 1, sim_switch_supported: false,
            signal: { rsrp: -98, rsrq: -11, rssi: -67, snr: 12.5 },
            source: 'Fixture serving cell', cache_age_seconds: 2 },
        wifi: { enabled: true, available: true, aps: [{ ssid: 'Wayne fixture', up: true, clients: 2, channel: 36 }] },
        bluetooth: { enabled: false }, airplane: { enabled: false },
        flashlight: { enabled: false }, front_flashlight: { enabled: false },
        power: { restart: true, poweroff: true }
    };
    if (state === 'long') {
        status.lte.operator = 'LongUnbrokenOperatorName'.repeat(8);
        status.wifi.aps[0].ssid = 'LongUnbrokenSSID'.repeat(12);
        status.wifi.aps.push({ ssid: 'Second fixture AP', up: false, configured_channel: 6 });
    }
    if (state === 'missing') {
        metrics.cpu.temperature_c = metrics.gpu.temperature_c = metrics.memory.temperature_c = null;
        metrics.cpu.sensors = metrics.gpu.sensors = metrics.memory.sensors = [];
        metrics.gpu.usage_percent = metrics.gpu.current_mhz = null;
        metrics.interfaces = []; metrics.memory.used_bytes = null; metrics.storage.used_bytes = null;
        status.battery = { present: false, percent: null, status: 'Unavailable' };
        status.lte.present = false; status.lte.operator = null; status.lte.signal = {};
        status.wifi.aps = [];
    }
    if (state === 'charging') { status.battery.charging = true; status.battery.status = 'Charging'; }
    if (state === 'low') { status.battery.percent = 12; status.battery.status = 'Discharging'; status.battery.plugged = false; }
    window.fixtureDashboard = dashboard;
    window.fixtureSample = { status, metrics };
    renderSystem(metrics);
    dashboard.render({ status, metrics });
    if (state === 'first') return;
    const next = JSON.parse(JSON.stringify(metrics));
    next.uptime += 5; status.uptime += 5;
    next.cpu.ticks.total += 100; next.cpu.ticks.idle += 60;
    next.cpu.cores.forEach(c => { c.ticks.total += 100; c.ticks.idle += 60; });
    next.interfaces.forEach(i => { i.rx_bytes += 100000; i.tx_bytes += 50000; });
    dashboard.render({ status, metrics: next });
};
window.auditDashboardLayout = () => {
    const root = document.getElementById('mount'), bounds = root.getBoundingClientRect();
    const columns = selector => getComputedStyle(root.querySelector(selector)).gridTemplateColumns.split(' ').length;
    const bad = [...root.querySelectorAll('*')].filter(e =>
        e.namespaceURI !== 'http://www.w3.org/2000/svg' || e.tagName === 'svg').flatMap(e => {
        if (!e.getClientRects().length) return [];
        const r = e.getBoundingClientRect(), failures = [];
        if (r.left < bounds.left - 1 || r.right > bounds.right + 1) failures.push('outside dashboard');
        // The battery terminal deliberately extends into its reserved 8px gutter.
        if (!e.classList.contains('wayne-battery-body') && e.clientWidth > 0 && e.scrollWidth > e.clientWidth + 1)
            failures.push('scroll overflow');
        const card = e.closest('.wayne-tile, .wayne-action');
        if (card && e !== card) {
            const c = card.getBoundingClientRect();
            if (r.left < c.left - 1 || r.right > c.right + 1) failures.push('outside card');
        }
        return failures.length ? [{ tag: e.tagName, cls: e.className, failures }] : [];
    });
    const small = [...root.querySelectorAll('button')].filter(e =>
        e.getBoundingClientRect().height < 44 || e.getBoundingClientRect().width < 44).length;
    const svg = [...root.querySelectorAll('svg')].every(e => e.hasAttribute('viewBox') &&
        e.getBoundingClientRect().width <= e.parentElement.clientWidth + 1);
    const battery = root.querySelector('.wayne-battery-body'), terminal = getComputedStyle(battery, '::after');
    const terminalRight = battery.getBoundingClientRect().right - parseFloat(terminal.right);
    if (terminalRight > battery.closest('.wayne-tile').getBoundingClientRect().right - 1)
        bad.push({ cls: 'battery terminal', failures: ['outside card'] });
    return { width: innerWidth, theme: document.body.className || 'light',
        tiles: columns('.wayne-tiles'), resources: columns('.wayne-resources'),
        cores: columns('.wayne-cores'), signal: columns('.wayne-signal'),
        padding: getComputedStyle(root.querySelector('.wayne-tile')).paddingTop,
        batteryHeight: root.querySelector('.wayne-tile').getBoundingClientRect().height,
        chargeSize: getComputedStyle(root.querySelector('.wayne-charge')).fontSize,
        pageOverflow: document.documentElement.scrollWidth > innerWidth, bad, small, svg,
        panels: [...root.querySelectorAll('section[aria-label]')].map(e => e.getAttribute('aria-label')),
        system: !!root.querySelector('[data-wayne-system] .wayne-system-grid'),
        errors: window.fixtureErrors };
};
setFixtureState('populated');
</script></html>'''


if __name__ == '__main__':
    print(fixture_html())
