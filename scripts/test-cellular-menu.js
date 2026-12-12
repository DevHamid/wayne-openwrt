#!/usr/bin/env node
'use strict';
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const source = fs.readFileSync(path.join(__dirname, '../overlay-openwrt/www/luci-static/resources/view/modemmanager/status.js'), 'utf8');
function E(tag, attrs, children) {
    if (Array.isArray(tag)) return { tag: 'fragment', children: tag };
    return { tag, attrs: attrs || {}, children: children == null ? [] : children };
}
let scenario = [];
let polling;
const helper = {
    getModems: () => scenario instanceof Error ? Promise.reject(scenario) : Promise.resolve(scenario),
    getModemSims: () => Promise.reject(new Error('SIM unavailable')),
    getModemLocation: () => Promise.reject(new Error('Location unsupported'))
};
const dom = { content: (container, value) => { container.children = value; } };
const view = new Function('view', 'helper', 'poll', 'dom', 'E', '_', source)(
    { extend: value => value }, helper, { add: fn => { polling = fn; } }, dom, E, x => x);
(async () => {
    scenario = new Error('ModemManager unavailable');
    assert.deepStrictEqual(await view.load(), []);
    assert.match(JSON.stringify(view.renderContent(await view.load())), /No modem available/);
    scenario = [null, {}, { modem: {} }, { modem: { generic: { device: 'qrtr0' } } }];
    const partial = await view.load();
    assert.doesNotThrow(() => view.renderContent(partial));
    scenario = [{ modem: { generic: { device: 'qrtr0', model: 'SDM660', 'own-numbers': null,
        'access-technologies': null, 'signal-quality': null }, '3gpp': { 'operator-name': 'Test carrier' } } }];
    const data = await view.load();
    const text = JSON.stringify(view.renderContent(data));
    assert.match(text, /SDM660/);
    assert.match(text, /Test carrier/);
    assert.doesNotThrow(() => view.renderContent([{modem: {generic: {}, '3gpp': null}, sims: [null, {}, {sim: {properties: {}}}], location: {}}]));
    const container = {};
    view.pollData(container);
    scenario = [];
    await polling();
    assert.match(JSON.stringify(container), /No modem available/);
    scenario = data;
    await polling();
    assert.match(JSON.stringify(container), /Test carrier/);
    console.log('PASS: Cellular Network handles unavailable/partial modem, SIM and location errors, and polling recovery');
})().catch(error => { console.error(error); process.exitCode = 1; });
