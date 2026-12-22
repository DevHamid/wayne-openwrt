#!/usr/bin/env node
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const source = fs.readFileSync(path.join(__dirname, '../overlay-openwrt/www/luci-static/resources/view/wayne-modem/adguardhome.js'), 'utf8');
let executed = [], reloaded = false;
const page = new Function('view', 'uci', 'fs', 'rpc', 'ui', 'E', '_', 'window', source)(
  { extend: o => o }, { get: () => '0', load: async () => {} },
  { exec: async (...args) => { executed.push(args); return {code: 0}; } },
  { declare: () => async () => ({}) },
  { createHandlerFn: (self, fn) => fn.bind(self), addNotification: () => {} },
  (tag, attrs, children) => ({tag, attrs, children}), s => s,
  { location: {href: 'https://192.168.1.1/cgi-bin/luci/admin/services/adguardhome', reload: () => { reloaded = true; }} }
);
function nodes(node) {
  if (typeof node !== 'object' || !node) return [];
  return [node, ...(Array.isArray(node.children) ? node.children.flatMap(nodes) : [])];
}
(async () => {
  let tree = nodes(page.render([null, {}]));
  const link = tree.find(n => n.tag === 'a');
  assert.equal(link.attrs.href, 'http://192.168.1.1:3000/');
  const button = tree.find(n => n.tag === 'button');
  assert.equal(button.attrs.disabled, null);
  await button.attrs.click();
  assert.deepEqual(executed, [['/usr/lib/wayne/wayne-adguardhome', ['start']]]);
  assert.ok(reloaded);
  tree = nodes(page.render([null, {adguardhome: {instances: {adguardhome: {running: true}}}}]));
  assert.equal(tree.find(n => n.tag === 'button').attrs.disabled, true);
  console.log('PASS: AdGuard LuCI link, intentional-start action and running state');
})().catch(error => { console.error(error); process.exitCode = 1; });
