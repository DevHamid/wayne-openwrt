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
const source = fs.readFileSync(p,'utf8');
const makeView = () => vm.runInNewContext('(function(){'+source+'})()',c);
const view = makeView();
(async()=>{
 const mismatch = makeView();
 mismatch.render([{...response,enabled:false,limit:80},true]);
 mismatch.enabled.checked=true; mismatch.enabled.attrs.change();
 response={...response,enabled:false,limit:80};
 await mismatch.apply();
 assert.match(mismatch.message.textContent,/did not match/,'an enable returning disabled must be an error, not disabled success');
 assert.equal(mismatch.dirty,true,'failed enable preserves the requested opt-in');
 assert.equal(mismatch.enabled.checked,true);
 calls=[];
 const raced = makeView();
 raced.render([{...response,enabled:false,limit:80},true]);
 let finishPoll;
 response=new Promise(resolve=>{finishPoll=resolve;});
 const oldPoll=raced.load();
 raced.enabled.checked=true; raced.enabled.attrs.change();
 response={ok:true,supported:true,enabled:true,limit:80,hysteresis:5,capacity:80,inhibited:true};
 await raced.apply();
 finishPoll({...response,enabled:false,inhibited:false});
 raced.render(await oldPoll);
 assert.equal(raced.enabled.checked,true,'a pre-apply status read must not undo a successful enable');
 assert.equal(raced.data.enabled,true,'stale polling must not display the newly saved policy as disabled');
 await raced.apply();
 assert.equal(calls.filter(x=>x[0]==='control').at(-1)[1][0],true,'Apply after a stale poll must keep the charge limit enabled');
 calls=[];
 const recovered = makeView();
 recovered.render([{ok:false,detail:'temporary failure'},true]);
 recovered.render([{...response,enabled:true,limit:85},true]);
 assert.equal(recovered.enabled.checked,true,'recovered first load must hydrate the enable checkbox');
 assert.equal(recovered.limit.value,85,'recovered first load must hydrate the configured limit');
 recovered.render([{...response,enabled:false,limit:90},true]);
 assert.equal(recovered.enabled.checked,false,'pristine fields follow external policy changes');
 assert.equal(recovered.limit.value,90);
 recovered.enabled.checked=true; recovered.enabled.attrs.change();
 recovered.limit.value='80'; recovered.limit.attrs.input();
 recovered.render([{...response,enabled:false,limit:90},true]);
 assert.equal(recovered.enabled.checked,true,'poll must preserve an explicit enable edit');
 assert.equal(recovered.limit.value,'80','poll must preserve the edited limit');
 response={...response,enabled:true,limit:80,inhibited:true};
 await recovered.apply();
 assert.deepEqual(JSON.parse(JSON.stringify(calls[0])),['control',[true,80,5,'confirm-charge-limit']]);
 assert.equal(recovered.dirty,false,'successful apply rebases the form');
 assert.equal(recovered.enabled.disabled,false);
 calls=[]; response={...response,enabled:false,limit:80,inhibited:false};
 view.render([response,true]);
 assert.equal(view.limit.value,80);assert.equal(view.button.disabled,false);
 view.limit.value='101';await view.apply();assert.match(view.message.textContent,/50 to 100/);assert.equal(calls.length,0);
 view.limit.value='100';view.enabled.checked=true;confirm=false;await view.apply();assert.equal(calls.length,0);
 confirm=true;response={...response,enabled:true,limit:100,inhibited:true};await view.apply();
 assert.deepEqual(JSON.parse(JSON.stringify(calls[0])),['control',[true,100,5,'confirm-charge-limit']]);
 assert.match(view.state.textContent,/FCC 0/);assert.equal(view.button.disabled,false);
 view.enabled.checked=false; view.enabled.attrs.change();
 let finish; response=new Promise(resolve=>{finish=resolve;});
 const pending=view.apply();
 assert.equal(view.enabled.disabled,true);assert.equal(view.limit.disabled,true);
 response={ok:true,supported:true,enabled:false,limit:100,hysteresis:5,capacity:100,inhibited:false};
 finish(response); await pending;
 assert.equal(view.enabled.checked,false);assert.equal(view.limit.disabled,false);
 assert.match(view.message.textContent,/disabled; its vote was released/);
 assert.equal(calls.filter(x=>x[0]==='control').at(-1)[1][0],false);
 view.render([{ok:false,detail:'transport failed'},false]);assert.equal(view.button.disabled,true);assert.match(view.state.textContent,/transport failed/);
 view.render([{ok:true,supported:false},true]);assert.equal(view.button.disabled,true);
 assert.ok(!fs.readFileSync(p,'utf8').includes('innerHTML'));
 console.log('PASS charge LuCI fixture: recovered/external policy sync, draft preservation, 80% enable RPC, busy controls, disable, validation and unavailable states; no hardware writes');
})().catch(e=>{console.error(e);process.exitCode=1;});
