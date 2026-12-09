#!/usr/bin/env node
'use strict';
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
class Element {
  constructor(tag, attrs = {}, children = []) {
    this.tagName = tag; this.attrs = {}; this.children = []; this.style = {};
    this._text = ''; this.hidden = false; this.disabled = false;
    Object.entries(attrs).forEach(([k, v]) => {
      if (typeof v === 'function') this[k] = v;
      else if (k === 'hidden' || k === 'disabled') this[k] = !!v;
      else this.setAttribute(k, v);
    });
    (Array.isArray(children) ? children : [children]).forEach(c => this.appendChild(c));
  }
  appendChild(n) { if (n instanceof Element) n.parentNode = this; this.children.push(n); return n; }
  removeChild(n) { this.children.splice(this.children.indexOf(n), 1); }
  replaceChildren(...nodes) { this.children = []; this._text = ''; nodes.forEach(n => this.appendChild(n)); }
  get firstChild() { return this.children[0]; }
  get textContent() { return this._text + this.children.map(c => c instanceof Element ? c.textContent : String(c)).join(''); }
  set textContent(v) { this._text = String(v); this.children = []; }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  getAttribute(k) { return this.attrs[k] ?? null; }
  hasAttribute(k) { return Object.hasOwn(this.attrs, k); }
  removeAttribute(k) { delete this.attrs[k]; }
  querySelector(tag) { return this.children.filter(n => n instanceof Element).map(n => n.tagName === tag ? n : n.querySelector(tag)).find(Boolean) || null; }
}
const source = fs.readFileSync(__dirname + '/../overlay-openwrt/www/luci-static/resources/view/status/include/00_wayne.js', 'utf8');
let rpcCalls = [], confirmResult = false;
function view() {
  return vm.runInNewContext('(function(){' + source + '})()', {
    E: (t, a, c) => new Element(t, a, c),
    document: { createElementNS: (ns, t) => new Element(t) },
    _: s => s, baseclass: { extend: x => x },
    rpc: { declare: spec => (...args) => { rpcCalls.push([spec.method, args]); return Promise.resolve({ ok: true }); } },
    ui: {}, L: { bind: (fn, self) => fn.bind(self), resource: x => x },
    window: { confirm: () => confirmResult }, console
  });
}
function sample(time = 100, missing = false) {
  return { status: { ok: true, uptime: time,
    battery: { present: !missing, percent: missing ? null : 78, status: missing ? 'Unavailable' : 'Charging', charging: !missing, plugged: !missing, temperature_c: missing ? null : 31.2 },
    lte: { present: !missing, signal: {}, source: 'fixture', cache_stale: true },
    wifi: { aps: [], available: !missing }, airplane: {}, bluetooth: {}, power: {}, flashlight: {}, front_flashlight: {}
  }, metrics: { ok: true, boot_id: 'fixture', uptime: time,
    identity: { model: 'MI 6X / wayne / Qualcomm Snapdragon 660' },
    cpu: { ticks: { total: time * 10, idle: time * 4 }, temperature_c: missing ? null : 42.5,
      cores: [], clusters: [{ cores: 4, role: 'Efficiency', max_mhz: 1843.2 }, { cores: 4, role: 'Performance', max_mhz: 2208 }], online: 8, count: 8 },
    gpu: { temperature_c: missing ? null : 45.25, sensors: missing ? [] : [{ name: 'gpu-0-usr', source: '/sys/class/thermal/thermal_zone2/temp' }] },
    memory: { total_bytes: missing ? null : 1000, used_bytes: missing ? null : 300, temperature_c: missing ? null : 40.25, sensors: [] },
    storage: { total_bytes: missing ? null : 1000, used_bytes: missing ? null : 200, available_bytes: missing ? null : 800 },
    interfaces: missing ? [] : [{ name: 'wlan0', kind: 'wifi', rx_bytes: time * 100000, tx_bytes: time * 50000 }, { name: 'rmnet_data0', kind: 'network', rx_bytes: time * 100000, tx_bytes: time * 50000 }]
  } };
}
let passed = 0;
function test(name, fn) { fn(); passed++; console.log('PASS ' + name); }
const v = view(); v.allowed = false;
v.render(sample()); v.render(sample(105));
test('real telemetry fields render independently', () => {
  assert.equal(v.cpuTemperature.querySelector('dd').textContent, '42.5 °C');
  assert.equal(v.gpuTemperature.querySelector('dd').textContent, '45.3 °C');
  assert.equal(v.ramTemperature.querySelector('dd').textContent, '40.3 °C');
  assert.equal(v.gpu.value.textContent, 'Unavailable');
  assert.match(v.gpuUsage.textContent, /Unavailable/);
  assert.match(v.cpuTopology.textContent, /4×.*efficiency.*4×.*performance/);
  assert.equal(v.identity.textContent, 'MI 6X / wayne / Qualcomm Snapdragon 660');
});
test('only sourced percentage metrics receive live gauges', () => {
  assert.equal(v.cpu.gauge.getAttribute('data-value'), '60.0');
  assert.equal(v.ram.gauge.getAttribute('data-value'), '30.0');
  assert.equal(v.gpu.gauge.hidden, true);
});
test('only counter deltas make throughput and storage samples', () => {
  assert.match(v.networkRate.textContent, /RX 0.80 · TX 0.40 Mbps/);
  assert.match(v.wifiRate.textContent, /RX 0.80 · TX 0.40 Mbps/);
  assert.equal(v.charts.storage.samples.at(-1).values[0], 20);
});
test('KGSL load uses real percent and clock, including a genuine zero', () => {
  const device = sample(106); device.metrics.gpu.usage_percent = 0; device.metrics.gpu.current_mhz = 266;
  device.metrics.gpu.usage_source = '/sys/class/kgsl/kgsl-3d0/gpu_busy_percentage';
  v.render(device);
  assert.equal(v.gpu.value.textContent, '0.0%');
  assert.equal(v.gpu.gauge.getAttribute('data-value'), '0.0');
  assert.match(v.gpuUsage.textContent, /266 MHz/);
});
test('missing CPU ticks and interface counters remain unavailable', () => {
  const data = sample(108); data.metrics.cpu.ticks = null;
  data.metrics.interfaces.forEach(i => { i.rx_bytes = null; i.tx_bytes = null; });
  v.render(data);
  assert.equal(v.cpu.value.textContent, 'Unavailable');
  assert.match(v.networkRate.textContent, /Unavailable/);
});
test('battery color names the actual charge state, not only level', () => {
  assert.equal(v.batteryState.getAttribute('data-tone'), 'success');
  const held = sample(110); held.status.battery.charging = false; held.status.battery.status = 'Not charging';
  v.render(held); assert.equal(v.batteryState.getAttribute('data-tone'), 'warning');
  const low = sample(115); low.status.battery.percent = 12; low.status.battery.charging = false; low.status.battery.status = 'Discharging'; low.status.battery.plugged = false;
  v.render(low); assert.equal(v.batteryState.getAttribute('data-tone'), 'danger');
});
test('absent sensors/counters never retain old temperatures or synthesize zero', () => {
  v.render(sample(120, true));
  for (const n of [v.cpuTemperature, v.gpuTemperature, v.ramTemperature]) assert.equal(n.querySelector('dd').textContent, 'Unavailable');
  assert.equal(v.gpu.value.textContent, 'Unavailable');
  assert.equal(v.batteryState.getAttribute('data-tone'), 'unknown');
  assert.match(v.networkRate.textContent, /unavailable/i);
  assert.equal(v.charts.network.samples.at(-1).values[0], null);
});
test('counter resets/gaps/reboot break lines and never produce negative rates', () => {
  const reset = sample(125); reset.metrics.interfaces.forEach(i => { i.rx_bytes = 1; i.tx_bytes = 1; });
  v.render(reset); assert.equal(v.charts.network.samples.at(-1).values[0], null);
  v.render(sample(200)); assert.equal(v.charts.network.samples.at(-1).values[0], null);
  const boot = sample(5); boot.metrics.boot_id = 'next-boot'; v.render(boot);
  assert.equal(v.charts.network.samples.length, 1); assert.equal(v.charts.network.samples[0].values[0], null);
});
test('endpoint failures visibly clear real resource values', () => {
  v.render({ status: { ok: false }, metrics: { ok: false } });
  assert.equal(v.gpu.value.textContent, 'Unavailable');
  assert.equal(v.cpuTemperature.querySelector('dd').textContent, 'Unavailable');
  assert.match(v.resourceNotice.textContent, /unavailable/);
  assert.ok(Object.values(v.buttons).every(b => b.disabled));
});
test('unchanged mounted subtree preserves poll focus and limits histories', () => {
  const root = v.root;
  for (let t = 10; t <= 410; t += 5) v.render(sample(t));
  assert.equal(v.root, root);
  assert.ok(v.charts.network.samples.length <= 60);
});
console.log('TOTAL ' + passed + ' dashboard UI behavior checks passed');
