#!/usr/bin/env node
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const base = path.join(__dirname, '../overlay-openwrt');
const lib = {
  index: (a, v) => a.indexOf(v), length: a => a == null ? 0 : a.length,
  type: a => Array.isArray(a) ? 'array' : typeof a, push: (a, v) => a.push(v),
  match: (s, r) => s.match(r), split: (s, d) => s.split(d), trim: s => s.trim()
};
vm.createContext(lib);
vm.runInContext(fs.readFileSync(path.join(base, 'usr/lib/wayne/radio-lib.uc'), 'utf8').replace(/^export /gm, ''), lib);
let passed = 0;
function test(label, fn) { fn(); passed++; console.log('PASS ' + label); }
const help = '--uim-get-card-status\n--uim-change-provisioning-session=[session-type,activate,slot,aid]';
test('missing qmicli provisioning support is a missing backend, not missing cards', () => {
  for (const output of ['', '--uim-get-card-status', '--uim-change-provisioning-session']) {
    const backend = lib.sim_switch_backend(output, true);
    assert.equal(backend.present, false);
    assert.match(backend.reason, /backend not present/i);
  }
  assert.equal(lib.sim_switch_backend(help, true).present, true);
});
test('missing ModemManager controller keeps the SIM backend unavailable', () => {
  const backend = lib.sim_switch_backend(help, false);
  assert.equal(backend.present, false);
  assert.match(backend.reason, /ModemManager/);
});
const sim = {primary_gw_slot: 1, slots: [1, 2].map(slot => ({slot, card_state:'present', applications:[{type:'usim', aid:'A000'}]}))};
test('two USIMs cannot advertise switching when the installed backend is missing', () => {
  for (const backend of [undefined, lib.sim_switch_backend('', true)]) {
    const status = lib.make_status({generic:{}}, {}, [], '', sim, backend);
    assert.equal(status.capabilities.sim_switch, false);
    assert.match(status.sim_switch_reason, /backend not present/i);
  }
  const backend = lib.sim_switch_backend(help, true);
  assert.equal(lib.make_status({generic:{}}, {}, [], '', sim, backend).capabilities.sim_switch, true);
  const one = lib.make_status({generic:{}}, {}, [], '', {slots:sim.slots.slice(0, 1)}, backend);
  assert.equal(one.capabilities.sim_switch, false);
  assert.match(one.sim_switch_reason, /both slots/);
});
class Element {
  constructor(tag, attrs = {}, children = []) {
    this.tag = tag; this.attrs = attrs || {}; this.children = [];
    this.disabled = !!this.attrs.disabled; this.style = {};
    for (const child of Array.isArray(children) ? children : [children]) if (child != null) this.appendChild(child);
  }
  appendChild(child) { this.children.push(child); return child; }
  setAttribute(k, v) { this.attrs[k] = v; }
  hasAttribute(k) { return k in this.attrs; }
  getAttribute(k) { return this.attrs[k]; }
  querySelector(tag) { return this.children.find(c => c.tag === tag); }
  get textContent() { return this.children.map(c => c instanceof Element ? c.textContent : String(c)).join(''); }
  set textContent(value) { this.children = [String(value)]; }
}
function dashboard() {
  const E = (tag, attrs, children) => new Element(tag, attrs, children);
  const source = fs.readFileSync(path.join(base, 'www/luci-static/resources/view/status/include/00_wayne.js'), 'utf8');
  return new Function('baseclass', 'rpc', 'ui', 'E', 'L', '_', 'document', source)(
    {extend: x => x}, {declare: () => () => { throw Error('offline test forbids RPC'); }}, {}, E,
    {bind: (f, self) => f.bind(self), resource: p => p}, x => x,
    {createElementNS: (ns, tag) => E(tag)});
}
test('Bluetooth control is visibly labelled as radio power, not pairing', () => {
  const page = dashboard(); page.build();
  assert.equal(page.buttons.bluetooth.querySelector('strong').textContent, 'Bluetooth radio power');
});
test('dashboard shows unavailable SIM reason inline and updates it without rebuilding', () => {
  const page = dashboard(); page.build(); page.allowed = true;
  page.data = {ok:true, airplane:{enabled:false}, lte:{sim_switch_supported:false,
    sim_switch_reason:'SIM switching unavailable: backend not present (test fixture).'}, wifi:{}, bluetooth:{}};
  page.updateButtons();
  assert.equal(page.buttons.sim.disabled, true);
  assert.match(page.buttons.sim.querySelector('span').textContent, /Unavailable/);
  assert.match(page.root.textContent, /backend not present/);
  page.data.lte.sim_switch_supported = true; page.data.lte.sim_slot = 2;
  page.updateButtons();
  assert.equal(page.buttons.sim.disabled, false);
  assert.match(page.buttons.sim.querySelector('span').textContent, /slot 2/);
  assert.ok(!page.root.textContent.includes('backend not present'));
});
console.log('TOTAL ' + passed + ' action checks passed');
