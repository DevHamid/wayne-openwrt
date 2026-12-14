#!/usr/bin/env node
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const libpath = path.join(__dirname, '../overlay-openwrt/usr/lib/wayne/radio-lib.uc');
assert.ok(fs.existsSync(libpath), 'radio parser library must be shipped');
// These ucode builtins are mirrored here for fast pure-function tests. The
// same library is also exercised by test-wayne-radio.uc on the target ucode.
const c = {
  die: message => {throw new Error(message);},
  length: x => x == null ? 0 : x.length,
  split: (s, d) => s.split(d), join: (d, a) => a.join(d),
  trim: s => s.trim(), match: (s, r) => s.match(r),
  replace: (s, a, b) => s.replace(a, b),
  int: (s, b) => parseInt(s, b || 10),
  index: (a, v) => a.indexOf(v), push: (a, v) => a.push(v),
  sort: a => a.sort(), type: x => Array.isArray(x) ? 'array' : typeof x,
  lc: s => s.toLowerCase(), sprintf: (f, n) => f === '%X' ? n.toString(16).toUpperCase() : String(n)
};
vm.createContext(c);
vm.runInContext(fs.readFileSync(libpath, 'utf8').replace(/^export /gm, ''), c);
const plain = x => JSON.parse(JSON.stringify(x));
let tests = 0;
function test(name, fn) { fn(); tests++; console.log('PASS ' + name); }
test('serving LTE cell distinguishes global CI from physical CI and converts MM hex', () => {
  const cell = c.parse_cell('cell type: lte, serving: yes, operator id: 51010, tac: 1D1C, ci: 459D721, physical ci: 2C, earfcn: 500, rsrp: -104.200000, rsrq: -10.900000');
  assert.equal(cell.cell_id, 72996641);
  assert.equal(cell.pci, 44);
  assert.equal(cell.tac, 7452);
  assert.equal(cell.earfcn, 500);
  assert.equal(cell.rsrp, -104.2);
});
test('band planner accepts only supported band tokens and refuses unsafe state', () => {
  const g = { plugin: 'qcom-soc', state: 'registered',
    'supported-bands': ['eutran-1', 'eutran-3'],
    'supported-modes': ['allowed: 2g, 3g, 4g; preferred: 4g'] };
  assert.deepEqual(plain(c.plan_change(g, 'bands', 'eutran-1|eutran-3')), ['--set-current-bands=eutran-1|eutran-3']);
  assert.throws(() => c.plan_change(g, 'bands', 'eutran-1;reboot'));
  assert.throws(() => c.plan_change(g, 'bands', 'eutran-99'));
  assert.throws(() => c.plan_change(g, 'bands', ''));
  assert.throws(() => c.plan_change(g, 'bands', 'eutran-1|eutran-1'));
  // 'connected' is the normal state of this pocket modem: the setter drops the
  // bearer and MM re-registers, so it must stay settable. 'searching' is the
  // recovery path after a mask excluded the serving band.
  for (const state of ['connected', 'searching', 'enabled']) {
    assert.deepEqual(plain(c.plan_change({...g, state}, 'bands', 'eutran-1')), ['--set-current-bands=eutran-1'], state + ' must stay settable');
  }
  for (const state of ['connecting', 'disconnected', 'locked', 'disabled']) {
    assert.throws(() => c.plan_change({...g, state}, 'bands', 'eutran-1'), state + ' must be refused');
  }
  assert.throws(() => c.plan_change({...g, plugin: 'generic'}, 'bands', 'eutran-1'));
  assert.deepEqual(plain(c.plan_change(g, 'modes', '2g|3g|4g;4g')), ['--set-allowed-modes=2g|3g|4g', '--set-preferred-mode=4g']);
  assert.throws(() => c.plan_change(g, 'modes', '4g;none'), 'unadvertised LTE-only must be refused');
  assert.throws(() => c.plan_change(g, 'sim', '2'));
  assert.throws(() => c.plan_change(g, 'frequency', '500'));
});
test('serving and RF parsers retain measured band and compute LTE carrier frequency', () => {
  const f = c.lte_frequency(500);
  assert.equal(f.band, 'eutran-1'); assert.equal(f.downlink_mhz, 2160); assert.equal(f.uplink_mhz, 1970);
  assert.equal(c.lte_frequency(38750).band, 'eutran-40');
  assert.equal(c.lte_frequency(65535), null);
  const r = c.parse_rf("Band Information:\n\tRadio Interface:   'lte'\n\tActive Band Class: 'eutran-1'\n\tActive Channel:    '500'\n");
  assert.equal(r.band, 'eutran-1'); assert.equal(r.channel, 500);
  assert.equal(c.parse_cell('cell type: lte, serving: no, physical ci: FFFF, ci: FFFFFFFF').cell_id, undefined);
  assert.equal(c.parse_cell('cell type: lte, serving: no, physical ci: FFFF').pci, undefined);
});
test('dual SIM inventory extracts states without publishing card identifiers', () => {
  const s = c.parse_uim("Primary GW:   slot '1', application '1'\nSlot [1]:\n Card state: 'present'\n Application [1]:\n Application type:  'usim (2)'\n Application state: 'ready'\n Application ID:\n A0:01:SECRET\nSlot [2]:\n Card state: 'present'\n Application [1]:\n Application type:  'usim (2)'\n Application state: 'detected'\n");
  assert.equal(s.primary_gw_slot, 1); assert.equal(s.slots.length, 2);
  assert.equal(s.slots[0].applications[0].state, 'ready');
  assert.equal(s.slots[1].applications[0].state, 'detected');
  assert.ok(!JSON.stringify(s).includes('SECRET'));
});
test('snapshot output is allowlisted and preserves serving cell vs neighbors', () => {
  const info = { 'dbus-path': '/org/freedesktop/ModemManager1/Modem/0', generic: {
    state: 'connected', plugin: 'qcom-soc', 'equipment-identifier': 'PRIVATE_IMEI',
    'own-numbers': ['PRIVATE_PHONE'], 'supported-bands': ['eutran-1'],
    'current-bands': ['eutran-1'], 'supported-modes': ['allowed: 2g, 3g, 4g; preferred: 4g'],
    'current-modes': 'allowed: 2g, 3g, 4g; preferred: 4g', 'signal-quality': {value:'60'} },
    '3gpp': {'operator-name':'TELKOMSEL','operator-code':'51010',imei:'PRIVATE_IMEI'} };
  const out = c.make_status(info, {lte:{rsrp:'-104.0'}},
    ['cell type: lte, serving: no, physical ci: BA, earfcn: 1850', 'cell type: lte, serving: yes, ci: 459D721, physical ci: 2C, earfcn: 500'], '', {slots:[]});
  assert.equal(out.serving.cell_id, 72996641); assert.equal(out.cells.length, 2);
  assert.equal(out.capabilities.sim_switch, false); assert.equal(out.capabilities.channel_lock, false);
  assert.equal(out.capabilities.lte_only, false);
  // The view consumes this flag instead of keeping its own copy of the state list.
  assert.equal(out.state_settable, true, 'a connected modem must publish a settable state');
  assert.equal(c.make_status({...info, generic:{...info.generic, state:'connecting'}}, {}, [], '', {slots:[]}).state_settable, false);
  assert.ok(!JSON.stringify(out).includes('PRIVATE'));
});
test('backend refuses an unarmed write before opening any modem command', () => {
  const backend = path.join(path.dirname(libpath), 'wayne-radio.uc');
  assert.ok(fs.existsSync(backend), 'radio backend must be shipped');
  const calls = [], output = [];
  const env = { ...c, ARGV: ['control', 'bands', 'eutran-1', 'confirm-radio-change'],
    cursor: () => ({get: () => '0'}),
    print: s => output.push(s), time: () => 1000,
    readfile: () => null, popen: command => {calls.push(command); throw Error('unexpected process');},
    sprintf: (format, data) => format === '%J\n' ? JSON.stringify(data) + '\n' : String(data)
  };
  vm.createContext(env);
  vm.runInContext(fs.readFileSync(backend, 'utf8').replace(/^import .*;\n/gm, ''), env);
  assert.equal(JSON.parse(output.join('')).ok, false);
  assert.equal(calls.length, 0);
});
test('installed UI renders readout and ships no dead channel-lock control', () => {
  const uiPath = path.join(__dirname, '../overlay-openwrt/www/luci-static/resources/view/wayne-modem/radio.js');
  assert.ok(fs.existsSync(uiPath), 'LuCI radio page must be shipped');
  const text = fs.readFileSync(uiPath, 'utf8');
  assert.ok(text.includes('Cell ID'));
  assert.ok(text.includes('EARFCN'));
  assert.ok(text.includes('sim_switch_reason'));
  assert.ok(!text.includes('innerHTML'));
  // The exact channel lock is unavailable on this firmware: ship the reason as
  // text, never a permanently disabled input that implies a feature exists.
  assert.ok(!/E\('input'/.test(text), 'no dead input may be shipped on the radio page');
  assert.ok(!text.includes('EARFCN / PCI'));
  assert.ok(text.includes('channel_lock_reason'));
  // The view must consume the backend's state flag instead of its own list.
  assert.ok(text.includes('state_settable'));
  assert.ok(!text.includes("['registered', 'enabled', 'searching']"));
  // No dashboard ACL probe: writes go through the radio endpoint.
  assert.ok(!text.includes("object: 'wayne.dashboard'"), 'the view must not declare a dashboard rpc');
  assert.ok(!text.includes('dashboard_write_allowed'));
  assert.ok(text.includes('fs.exec(CONTROL'));
  const page = new Function('view', 'rpc', text)({extend: x => x}, {declare: () => () => Promise.resolve({})});
  assert.equal(typeof page.render, 'function');
  assert.equal(page.isFresh({cache_stale:false,age_seconds:10,ts:1}), true);
  assert.equal(page.isFresh({cache_stale:true,age_seconds:1000}), false);
});
test('shipped config arms nothing but re-applies the saved policy by default', () => {
  const cfg = fs.readFileSync(path.join(__dirname, '../overlay-openwrt/etc/config/wayne-radio'), 'utf8');
  assert.match(cfg, /option reapply_boot '1'/, 'boot re-apply must be on by default');
  assert.match(cfg, /option allow_changes '0'/, 'the arm interlock must not be removed');
});

function backend(args, options = {}) {
  const calls = [], output = [], files = {...(options.files || {})};
  const generic = { plugin: 'qcom-soc', state: 'registered', 'primary-port': 'qrtr0',
    'current-bands': ['eutran-1','eutran-3'], 'supported-bands': ['eutran-1','eutran-3'],
    'current-modes': 'allowed: 2g, 3g, 4g; preferred: 4g',
    'supported-modes': ['allowed: 2g, 3g, 4g; preferred: 4g'] };
  const info = {generic, 'dbus-path':'/org/freedesktop/ModemManager1/Modem/0'};
  let armed = options.armed === false ? '0' : '1';
  // Minimal UCI store: [section, option] -> value, so persistence and boot
  // re-apply can be exercised without a device.
  const store = { ...(options.store || {}), 'main.allow_changes': armed };
  let commits = 0;
  if (options.state) generic.state = options.state;
  if (options.absent) generic.plugin = 'generic';
  Object.assign(generic, options.generic || {});
  generic['access-technologies'] = options.access || ['lte'];
  info['3gpp'] = {'registration-state': 'home'};
  const cursor = {
    get: (a, b, k) => store[b + '.' + k] ?? null,
    set: (a, b, k, v) => { store[b + '.' + k] = v; },
    delete: (a, b, k) => { delete store[b + '.' + k]; },
    section: () => 'policy',
    save: () => true, commit: () => { commits++; return !options.commitFailure; }
  };
  const env = {...c, ARGV: args, json: JSON.parse, time: () => 1000,
    cursor: () => cursor,
    print: text => output.push(text),
    readfile: name => name.includes('/sys/class/') ? 'online\n' : name === '/proc/uptime' ? '10000.00 0.00\n' : (files[name] || null),
    writefile: (name, text) => {files[name] = text; return text.length;},
    rename: (from,to) => {files[to] = files[from]; delete files[from]; return true;},
    popen: command => {
      calls.push(command); let rc = 0, text = '';
      if (command.includes('--set-current-bands=')) {
        if (!options.mismatch) generic['current-bands'] = ['eutran-1'];
        if (options.writeFailure) rc = 1;
      } else if (command.includes('--set-allowed-modes=') || command.includes('--set-preferred-mode=')) {
        const allowed = command.match(/--set-allowed-modes=([234]g(?:\|[234]g)*)/);
        const preferred = command.match(/--set-preferred-mode=(none|[234]g)/);
        if (allowed && preferred) generic['current-modes'] = `allowed: ${allowed[1].split('|').join(', ')}; preferred: ${preferred[1]}`;
        if (options.writeFailure) rc = 1;
      } else if (command.includes('--signal-get')) text = JSON.stringify({modem:{signal:{lte:{rsrp:'-104'}}}});
      else if (command.includes('--get-cell-info')) text = JSON.stringify({modem:{generic:{'cell-info':['cell type: lte, serving: yes, ci: 459D721, physical ci: 2C, earfcn: 500']}}});
      else if (command.includes('--nas-get-lte-cphy-ca-info')) text = "Primary Cell Info\nPhysical Cell ID: '44'\nLTE Band: 'eutran-1'\nNo Secondary Cells\n";
      else if (command.includes('--nas-get-rf-band-info')) text = "Radio Interface: 'lte'\nActive Band Class: 'eutran-1'\nActive Channel: '500'\n";
      else if (command.includes('--uim-get-card-status')) text = "Primary GW: slot '1', application '1'\nSlot [1]:\nCard state: 'present'\n";
      else if (command.includes('wayne.dashboard') && command.includes('control')) {
        if (!command.includes('"action":"sim"') || !command.includes('"confirmation":"confirm-sim-switch"'))
          throw new Error('SIM action must carry the dashboard confirmation token: ' + command);
        text = JSON.stringify(options.simResult || { ok: true, verified: true,
          detail: 'SIM provisioning moved to slot 2 and mobile data reconnected' });
      }
      else if (command.includes('--output-json')) text = JSON.stringify({modem:info});
      else if (command.includes('/bin/sleep')) { if (options.registrationLost) {generic.state = 'searching'; info['3gpp']['registration-state'] = 'searching';} }
      else if (command.includes('logger')) { calls.push(command); return {read: () => '', close: () => 0}; }
      else throw new Error('unexpected command ' + command);
      return {read: () => text, close: () => rc};
    },
    sprintf: (f, x) => f.startsWith('%J') ? JSON.stringify(x) + (f.endsWith('\n') ? '\n' : '') : c.sprintf(f,x)
  };
  vm.createContext(env);
  // boot_apply reuses the library parsers, so expose them the same way the
  // backend imports them on the target.
  vm.runInContext(fs.readFileSync(libpath, 'utf8').replace(/^export /gm, ''), env);
  vm.runInContext(fs.readFileSync(path.join(path.dirname(libpath),'wayne-radio.uc'),'utf8').replace(/^import .*;\n/gm,''), env);
  return {result: JSON.parse(output.join('')), calls, files, armed, store, commits};
}
test('collector performs only read operations and publishes a usable atomic cache', () => {
  const b = backend(['collect']);
  assert.equal(b.result.serving.cell_id, 72996641);
  assert.equal(b.result.rf.band, 'eutran-1');
  assert.ok(b.files['/var/run/wayne-radio/status.json']);
  assert.ok(!b.calls.some(x => /--set-|--signal-setup|--uim-switch/.test(x)));
});
test('control validates confirmation and capabilities, sends one setter, then verifies readback', () => {
  const yes = backend(['control','bands','eutran-1','confirm-radio-change']);
  assert.equal(yes.result.ok, true); assert.equal(yes.result.verified,true);
  assert.equal(yes.calls.filter(x => x.includes('--set-current-bands')).length,1);
  const mismatch = backend(['control','bands','eutran-1','confirm-radio-change'],{mismatch:true});
  assert.equal(mismatch.result.ok,false); assert.equal(mismatch.result.may_have_changed,true);
  assert.equal(mismatch.calls.filter(x => x.includes('--set-current-bands')).length,1);
  const failed = backend(['control','bands','eutran-1','confirm-radio-change'],{writeFailure:true});
  assert.equal(failed.result.ok,false);
  assert.equal(failed.calls.filter(x => x.includes('--set-current-bands')).length,1);
  for (const [action,value,confirm] of [['frequency','500','confirm-radio-change'],['bands','eutran-1','no'],['sim','','no']]) {
    const no = backend(['control',action,value,confirm]);
    assert.equal(no.result.ok,false); assert.equal(no.calls.length,0);
  }
  for (const [action,value] of [['bands','eutran-1;reboot'],['bands','eutran-99'],['modes','4g;none']]) {
    const no = backend(['control',action,value,'confirm-radio-change']);
    assert.equal(no.result.ok,false); assert.ok(!no.calls.some(x => x.includes('--set-')));
  }
});

test('SIM switch is routed through the radio write endpoint, not the dashboard ACL', () => {
  const ok = backend(['control', 'sim', '', 'confirm-radio-change']);
  assert.equal(ok.result.ok, true);
  assert.equal(ok.result.action, 'sim');
  assert.match(ok.result.detail, /slot 2/);
  assert.equal(ok.calls.filter(x => x.includes('wayne.dashboard')).length, 1);
  assert.ok(!ok.calls.some(x => /--uim-change-provisioning|--set-/.test(x)),
    'the radio backend must not re-implement the UIM request');
  const refused = backend(['control', 'sim', '', 'confirm-radio-change'], { armed: false });
  assert.equal(refused.result.ok, false);
  assert.match(refused.result.detail, /disarmed/);
  assert.equal(refused.calls.length, 0);
  const failed = backend(['control', 'sim', '', 'confirm-radio-change'],
    { simResult: { ok: false, detail: 'A second USIM must be present to switch; only 1 card is usable' } });
  assert.equal(failed.result.ok, false);
  assert.match(failed.result.detail, /second USIM/);
});

test('a verified band or mode change is stored for boot re-apply; an unverified one is not', () => {
  const bands = backend(['control', 'bands', 'eutran-1', 'confirm-radio-change']);
  assert.equal(bands.result.ok, true);
  assert.equal(bands.store['policy.bands'], 'eutran-1');
  const mismatch = backend(['control', 'bands', 'eutran-1', 'confirm-radio-change'], { mismatch: true });
  assert.equal(mismatch.result.ok, false);
  assert.equal(mismatch.store['policy.bands'], undefined);
  assert.equal(mismatch.store['policy.mode'], undefined);
  const failed = backend(['control', 'bands', 'eutran-1', 'confirm-radio-change'], { writeFailure: true });
  assert.equal(failed.store['policy.bands'], undefined);
  const modes = backend(['control', 'modes', '2g|3g|4g;4g', 'confirm-radio-change']);
  assert.equal(modes.result.ok, true);
  assert.equal(modes.store['policy.mode'], '2g|3g|4g;4g');
  const cleared = backend(['control', 'clear', '', 'confirm-radio-change'],
    { store: { 'policy.bands': 'eutran-1', 'policy.mode': '2g|3g|4g;4g' } });
  assert.equal(cleared.result.ok, true);
  assert.equal(cleared.store['policy.bands'], undefined);
  assert.equal(cleared.store['policy.mode'], undefined);
});

test('early GSM or unknown access defers the combined policy without RF writes or consuming the latch', () => {
  for (const access of [['gsm'], []]) {
    const b = backend(['boot_apply'], {access,
      generic: {'supported-modes': ['allowed: 3g, 4g; preferred: 4g']},
      store: {'main.reapply_boot':'1', 'policy.bands':'eutran-1', 'policy.mode':'3g|4g;4g'}});
    assert.equal(b.result.retryable, true);
    assert.equal(b.result.applied, false);
    assert.ok(!b.calls.some(x => x.includes('--set-')));
    assert.equal(b.store['main.reapply_boot'], '1');
    assert.equal(b.commits, 0);
  }
  const lte = backend(['boot_apply'], {access:['lte'],
    generic: {'supported-modes': ['allowed: 3g, 4g; preferred: 4g', 'allowed: 2g, 3g, 4g; preferred: 4g']},
    store: {'main.reapply_boot':'1', 'policy.bands':'eutran-1', 'policy.mode':'3g|4g;4g'}});
  assert.equal(lte.result.ok, true);
  assert.equal(lte.result.verified, true);
  assert.equal(lte.calls.filter(x => x.includes('--set-current-bands=')).length, 1);
  assert.equal(lte.calls.filter(x => x.includes('--set-allowed-modes=3g|4g')).length, 1);
});

test('boot refuses a supported mask excluding the registered serving band', () => {
  const b = backend(['boot_apply'], {store: {'main.reapply_boot':'1', 'policy.bands':'eutran-3'}});
  assert.equal(b.result.applied, false);
  assert.ok(!b.calls.some(x => x.includes('--set-')));
});

test('boot re-apply restores the saved policy only when enabled and still advertised', () => {
  // Disabled by default: nothing is sent even with a policy stored.
  const off = backend(['boot_apply'], {
    store: { 'policy.bands': 'eutran-1', 'policy.mode': '2g|3g|4g;4g' } });
  assert.equal(off.result.applied, false);
  assert.equal(off.calls.length, 0);
  // Enabled: one bands setter and one mode pair, then a readback.
  const on = backend(['boot_apply'], {
    store: { 'main.reapply_boot': '1', 'policy.bands': 'eutran-1', 'policy.mode': '2g|3g|4g;4g' } });
  assert.equal(on.result.ok, true);
  assert.equal(on.result.applied, true);
  assert.equal(on.calls.filter(x => x.includes('--set-current-bands=eutran-1')).length, 1);
  assert.equal(on.calls.filter(x => x.includes('--set-allowed-modes=2g|3g|4g')).length, 1);
  assert.equal(on.calls.filter(x => x.includes('--set-preferred-mode=4g')).length, 1);
  // A band the modem no longer advertises is dropped, never sent.
  const stale = backend(['boot_apply'], {
    store: { 'main.reapply_boot': '1', 'policy.bands': 'eutran-7|eutran-1' } });
  assert.equal(stale.result.applied, false);
  assert.equal(stale.calls.filter(x => x.includes('--set-current-bands')).length, 0);
  assert.match(stale.result.detail, /Unsupported/);
  const staleMode = backend(['boot_apply'], {
    store: { 'main.reapply_boot': '1', 'policy.mode': '4g;none' } });
  assert.equal(staleMode.calls.filter(x => x.includes('--set-')).length, 0);
  assert.match(staleMode.result.detail, /not advertised/);
  // A modem that is absent fails closed without sending anything.
  const absent = backend(['boot_apply'], {
    store: { 'main.reapply_boot': '1', 'policy.bands': 'eutran-1' },
    absent: true });
  assert.equal(absent.result.ok, false);
  assert.ok(!absent.calls.some(x => x.includes('--set-')));
});

test('failed registration restores baseline once and leaves the boot latch disabled', () => {
  const b = backend(['boot_apply'], {registrationLost:true,
    store:{'main.reapply_boot':'1','policy.bands':'eutran-1'}});
  assert.equal(b.result.ok, false);
  assert.equal(b.result.applied, false);
  assert.equal(b.store['main.reapply_boot'], '0');
  assert.match(b.result.detail, /previous policy restore attempted/);
  assert.equal(b.calls.filter(x => x.includes('--set-current-bands=')).length, 2);
  assert.ok(b.calls.some(x => x.includes('--set-current-bands=eutran-1|eutran-3')));
});
test('commit failure is reported and boot refuses to write without a recovery latch', () => {
  const b = backend(['control','bands','eutran-1','confirm-radio-change'], {commitFailure:true});
  assert.equal(b.result.ok, false); assert.equal(b.result.saved, false);
  assert.equal(b.commits, 1);
  const boot = backend(['boot_apply'], {commitFailure:true,
    store:{'main.reapply_boot':'1','policy.bands':'eutran-1'}});
  assert.ok(!boot.calls.some(x => x.includes('--set-')));
});
test('boot never changes a connected or unregistered modem', () => {
  for (const state of ['connected','searching']) {
    const b = backend(['boot_apply'], {state,store:{'main.reapply_boot':'1','policy.bands':'eutran-1'}});
    assert.equal(b.result.applied, false);
    assert.ok(!b.calls.some(x => x.includes('--set-')));
  }
});
test('mode allowed and preferred are sent together in one MM request', () => {
  const b = backend(['boot_apply'], {store:{'main.reapply_boot':'1','policy.mode':'2g|3g|4g;4g','policy.bands':'eutran-1'}});
  const modes = b.calls.filter(x => x.includes('--set-allowed-modes='));
  assert.equal(modes.length, 1); assert.ok(modes[0].includes('--set-preferred-mode=4g'));
});

test('cache freshness uses device uptime, not the skewed device wall clock', () => {
  const cache = backend(['cached'], {files:{'/var/run/wayne-radio/status.json':JSON.stringify({present:true,ts:1,sample_uptime:9990})}});
  assert.equal(cache.result.age_seconds, 10);
  assert.equal(cache.result.cache_stale, false);
  assert.equal(cache.calls.length, 0);
  const stale = backend(['cached'], {files:{'/var/run/wayne-radio/status.json':JSON.stringify({present:true,ts:1,sample_uptime:9000})}});
  assert.equal(stale.result.cache_stale, true);
  assert.equal(backend(['cached']).result.present, false);
});
function radioHarness(options = {}) {
  const calls = [];
  // Model LuCI dom.append semantics: arrays are accepted only at the immediate
  // E() child boundary. Nested arrays become text, reproducing the original bug.
  class Element {
    constructor(tag, attrs = {}) { this.tagName = tag; this.attrs = attrs; this.children = []; this.parentNode = null; }
    appendChild(child) { if (child instanceof Element) child.parentNode = this; this.children.push(child); return child; }
    contains(node) { return this === node || this.children.some(c => c instanceof Element && c.contains(node)); }
    get textContent() { return this.children.map(c => c instanceof Element ? c.textContent : String(c)).join(''); }
    set textContent(value) { this.children = [String(value)]; }
    toString() { return '[object HTMLElement]'; }
  }
  function E(tag, attrs, children) {
    const el = new Element(tag, attrs);
    for (const child of Array.isArray(children) ? children : [children]) {
      if (child != null) el.appendChild(child instanceof Element ? child : String(child));
    }
    return el;
  }
  const uiPath = path.join(__dirname, '../overlay-openwrt/www/luci-static/resources/view/wayne-modem/radio.js');
  const page = new Function('view', 'rpc', 'E', '_', 'L', 'poll', 'window', 'ui', 'dom', 'fs', 'uci', fs.readFileSync(uiPath, 'utf8'))(
    {extend: x => x},
    // Any rpc.declare() left in the view would be recorded here; the page must
    // not need one at all: writes go through the ACLed file endpoint.
    {declare: spec => (...args) => { calls.push({object:spec.object, method:spec.method, args}); return Promise.resolve({ok:true}); }},
    E, x => x,
    {hasViewPermission: () => options.writable !== false, bind: (f, self) => f.bind(self)}, {add: () => {}},
    {confirm: () => true}, {addNotification: () => {}},
    {content: (node, child) => { node.children = []; node.appendChild(child); }},
    {exec: (script, args) => {
      calls.push({exec: script, args});
      if (options.execDenied) return Promise.reject(new Error('Permission denied'));
      if (options.execFailure) return Promise.resolve({code: 1, stdout: 'not json', stderr: 'Backend busy'});
      return Promise.resolve({code: 0, stderr: '',
        stdout: JSON.stringify(options.execResult || {ok: true, verified: true, detail: 'SIM provisioning moved to slot 2'})});
    }},
    // Hostname-derived page title (LuCI 'require uci'): no hostname in the fixture.
    {get: () => null});
  const data = {present:true, cache_stale:false, age_seconds:1, ts:100, state:'connected', state_settable:true,
    write_enabled:true, supported_bands:['eutran-1'], current_bands:['eutran-1'],
    modes:[{value:'4g;none',label:'LTE'}], capabilities:{bands:true,modes:true,sim_switch:true}, sim:{slots:[]}};
  page.fetchStatus = () => Promise.resolve(JSON.parse(JSON.stringify(data)));
  return {page, data, calls};
}
test('rendered control tree attaches band/mode selects and buttons without stringified elements', () => {
  const {page, data} = radioHarness();
  const root = page.render(data);
  for (const node of [page.bandSelect, page.modeSelect, page.bandButton, page.modeButton, page.persistButton, page.simButton, page.armButton]) {
    assert.ok(root.contains(node), 'interactive control must be attached to rendered root');
  }
  assert.ok(!root.textContent.includes('[object '), 'no nested-array HTMLElement placeholders');
  assert.equal(page.simButton.disabled, false);
  assert.equal(page.bandButton.disabled, false, 'an armed, connected modem must allow band writes');
  assert.equal(page.modeButton.disabled, false);
  page.data.cache_stale = true; page.updateButtons();
  assert.equal(page.simButton.disabled, true, 'stale SIM state cannot switch');
  assert.equal(page.bandButton.disabled, true);
  assert.equal(page.armButton.disabled, false, 'arming is a local latch and survives a stale sample');
});
test('band and mode gating follows the backend state flag, not a private state list', () => {
  const {page, data} = radioHarness();
  for (const state of ['connected', 'registered', 'searching', 'enabled']) {
    page.render({...data, state, state_settable: true});
    assert.equal(page.bandButton.disabled, false, state + ' must be settable');
    assert.equal(page.modeButton.disabled, false, state + ' must be settable');
  }
  for (const state of ['connecting', 'disconnected', 'locked']) {
    page.render({...data, state, state_settable: false});
    assert.equal(page.bandButton.disabled, true, state + ' must not be settable');
    assert.equal(page.modeButton.disabled, true, state + ' must not be settable');
    assert.equal(page.armButton.disabled, false, 'arm stays available while the modem settles');
  }
  // A cache written by an older backend carries no flag: fail closed.
  page.render({...data, state_settable: undefined});
  assert.equal(page.bandButton.disabled, true);
  // The arm interlock still gates every write.
  page.render({...data, write_enabled: false, state_settable: true});
  assert.equal(page.bandButton.disabled, true);
  assert.equal(page.modeButton.disabled, true);
  assert.equal(page.simButton.disabled, true);
  assert.equal(page.armButton.disabled, false);
});
(async function() {
  const {page, calls} = radioHarness();
  const loaded = await page.load();
  page.render(loaded);
  assert.equal(page.simButton.disabled, false, 'SIM switch is enabled on first render, without waiting for a poll');
  assert.equal(calls.some(c => c.object === 'session'), false, 'the page must not probe the dashboard ACL');
  await page.refresh();
  await page.switchSim();
  assert.deepEqual(calls.filter(c => c.exec),
    [{exec:'/usr/lib/wayne/wayne-radio-ctl', args:['sim','', 'confirm-radio-change']}],
    'SIM switching must go through the radio write endpoint');
  assert.equal(page.simButton.disabled, false, 'switch completion releases the busy gate');
  tests++; console.log('PASS SIM switch uses the radio write endpoint on first render, poll and action');

  const denied = radioHarness({execDenied: true});
  denied.page.render(await denied.page.load());
  await denied.page.switchSim();
  assert.equal(denied.calls.filter(c => c.exec).length, 1, 'a denied exec is not retried');
  const garbage = radioHarness({execFailure: true});
  garbage.page.render(await garbage.page.load());
  await garbage.page.switchSim();
  assert.equal(garbage.calls.filter(c => c.exec).length, 1);
  tests++; console.log('PASS a denied or unparsable radio write endpoint is reported once, never retried');

  for (const gate of ['stale', 'missing-age', 'absent', 'unsupported', 'read-only', 'busy', 'disarmed']) {
    const {page, calls} = radioHarness({writable:gate !== 'read-only'});
    const data = await page.load();
    if (gate === 'stale') data.cache_stale = true;
    if (gate === 'missing-age') delete data.age_seconds;
    if (gate === 'absent') data.present = false;
    if (gate === 'unsupported') data.capabilities.sim_switch = false;
    if (gate === 'disarmed') data.write_enabled = false;
    page.render(data);
    if (gate === 'busy') { page.busy = true; page.updateButtons(); }
    assert.equal(page.simButton.disabled, true, gate + ' must still disable SIM switching');
    await page.switchSim();
    assert.equal(calls.some(c => c.exec), false, gate + ' cannot send a SIM action');
  }
  tests++; console.log('PASS freshness, presence, capability, view permission and busy gates remain enforced');
  console.log('TOTAL ' + tests + ' passed');
})().catch(error => { console.error(error); process.exitCode = 1; });
