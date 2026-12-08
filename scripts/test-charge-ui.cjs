#!/usr/bin/env node
'use strict';
// Execute the real LuCI include against DOM/RPC fixtures, not a browser claim.
const fs = require('fs'), vm = require('vm'), assert = require('assert/strict');
let calls = [], confirm = true, response = {ok:true,supported:true,enabled:false,limit:80,hysteresis:5,capacity:100,inhibited:false};
function E(tag, attrs, children) { return {tag, attrs:attrs||{}, children, value:attrs?.value, checked:false, disabled:attrs?.disabled, textContent:''}; }
const c = { E, _:s=>s, Number, Promise, Error, String,
 baseclass:{extend:x=>x},
 rpc:{declare:spec => (...args)=> { calls.push([spec.method,args]); return Promise.resolve(spec.method==='access' ? true : response); }},
 ui:{addNotification:()=>{}},window:{confirm:()=>confirm},L:{bind:(fn,self)=>fn.bind(self)} };
const p = __dirname+'/../overlay-openwrt/www/luci-static/resources/view/status/include/01_wayne_charge.js';
const view = vm.runInNewContext('(function(){'+fs.readFileSync(p,'utf8')+'})()',c);
(async()=>{
 view.render([response,true]);
 assert.equal(view.limit.value,80);assert.equal(view.button.disabled,false);
 view.limit.value='101';await view.apply();assert.match(view.message.textContent,/50 to 100/);assert.equal(calls.length,0);
 view.limit.value='100';view.enabled.checked=true;confirm=false;await view.apply();assert.equal(calls.length,0);
 confirm=true;response={...response,enabled:true,limit:100,inhibited:true};await view.apply();
 assert.deepEqual(JSON.parse(JSON.stringify(calls[0])),['control',[true,100,5,'confirm-charge-limit']]);
 assert.match(view.state.textContent,/FCC 0/);assert.equal(view.button.disabled,false);
 view.render([{ok:false,detail:'transport failed'},false]);assert.equal(view.button.disabled,true);assert.match(view.state.textContent,/transport failed/);
 view.render([{ok:true,supported:false},true]);assert.equal(view.button.disabled,true);
 assert.ok(!fs.readFileSync(p,'utf8').includes('innerHTML'));
 console.log('PASS charge LuCI fixture: validation, cancellation, enable RPC, status, read-only/error/unsupported states; no hardware writes');
})().catch(e=>{console.error(e);process.exitCode=1;});
