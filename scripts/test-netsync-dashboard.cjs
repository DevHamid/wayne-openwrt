'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { JSDOM } = require('jsdom');
String.prototype.format = function(...args) { let i=0; return this.replace(/%[sd]/g,()=>String(args[i++])); };
const source = fs.readFileSync(path.join(__dirname, '../overlay-openwrt/www/luci-static/resources/view/wayne-modem/status.js'), 'utf8');
function harness() {
 const document = new JSDOM('<!doctype html><html><body></body></html>').window.document;
 const calls = [], timers = [];
 function E(tag, attrs = {}, children = []) {
  const n = document.createElement(tag);
  Object.entries(attrs).forEach(([k,v]) => {
   if (typeof v === 'function') n.addEventListener(k,v);
   else if (v != null && v !== false) n.setAttribute(k, v === true ? '' : String(v));
  });
  function append(c) { if (Array.isArray(c)) c.forEach(append); else if (c != null) n.append(c); }
  append(children); return n;
 }
 const sample = {
  status: {ok:true,uptime:100,battery:{present:true,percent:72,status:'Discharging',temperature_c:33},lte:{present:true,state:'connected',operator:'Actual Carrier',data:true,signal:{rsrp:-92,rsrq:-10,rssi:-65,snr:12},source:'QMI NAS',cache_stale:false,band:'eutran-3',sim_slot:1},wifi:{available:true,enabled:true,aps:[{ssid:'Actual AP',up:true,clients:2,channel:36}]},airplane:{enabled:false},bluetooth:{supported:false},flashlight:{supported:true,enabled:false},front_flashlight:{supported:false},power:{restart:true,poweroff:true}},
  metrics:{ok:true,uptime:100,boot_id:'test-boot',identity:{model:'MI 6X / wayne',soc:'Snapdragon 660'},cpu:{ticks:{total:100,idle:50},temperature_c:41,online:8,count:8},memory:{used_bytes:100,total_bytes:1000},storage:{used_bytes:200,total_bytes:1000},interfaces:[{name:'rmnet_data0',kind:'network',rx_bytes:1000,tx_bytes:500}]},
  charge:{ok:true,supported:true,enabled:true,limit:80,hysteresis:5,inhibited:false},
  modem:{present:true,modem:{generic:{state:'connected'},'3gpp':{}},bearer:{status:{connected:'yes',interface:'rmnet_data0'},properties:{apn:'real.apn'},'ipv4-config':{address:'10.0.0.2',prefix:'30'},stats:{'bytes-rx':'1000','bytes-tx':'500',duration:'100'}}},
  radio:{present:true,cache_stale:false,age_seconds:1,serving:{pci:123,earfcn:1300},rf:{band:'eutran-3'},ca:{detail:'Not aggregated'}}
 };
 const rpc = {declare: spec => (...args) => { calls.push({object:spec.object,method:spec.method,args}); return Promise.resolve(spec.object === 'session' ? true : spec.method === 'control' ? {ok:true,detail:'Accepted'} : JSON.parse(JSON.stringify(sample[spec.object === 'wayne.charge' ? 'charge' : spec.method]))); }};
 const files = {exec: (bin,args) => { calls.push({bin,args}); return Promise.resolve({code:0,stdout:JSON.stringify(bin.endsWith('wayne-radio-status') ? sample.radio : sample.modem)}); }};
 const uci = {load:()=>Promise.resolve(),get:()=> 'real.apn',set:(...args)=>calls.push({uci:args}),save:()=>Promise.resolve(),apply:()=>Promise.resolve()};
 const page = new Function('view','rpc','fs','ui','uci','poll','dom','E','_','L','window','document',source)(
 {extend:x=>x},rpc,files,{addNotification:()=>{},awaitReconnect:()=>{},createHandlerFn:(o,k,...a)=>e=>o[k](...a,e)},uci,{add:f=>timers.push(f)}, {content:(n,c)=>n.replaceChildren(c)},E,x=>x,{resource:x=>'/resources/'+x,url:(...x)=>'/cgi-bin/luci/'+x.join('/'),hasViewPermission:()=>true,bind:(f,o)=>f.bind(o)},{confirm:()=>true},document);
 return {page,sample,calls,document,timers};
}
(async () => {
 const h = harness(), {page,sample,calls,document} = h;
 await page.load(); document.body.append(page.render()); await page.refresh();
 assert.ok(document.querySelector('.netsync-dashboard'), 'NetSync shell must replace the old tables');
 assert.match(document.body.textContent,/Actual Carrier/);
 assert.match(document.body.textContent,/Actual AP/);
 assert.equal(document.querySelectorAll('img').length,1);
 assert.equal(document.querySelectorAll('[data-action="sim"]').length,0);
 assert.ok(document.querySelector('a[href$="admin/network/wayne-radio"]'));
 assert.ok(calls.some(c=>c.object==='wayne.dashboard' && c.method==='metrics'));
 assert.ok(calls.some(c=>c.object==='wayne.charge' && c.method==='status'));
 const input = page.apnInput; input.value = 'unsaved.apn'; input.focus();
 page.chargeLimit.value='85'; page.chargeLimit.dispatchEvent(new document.defaultView.Event('input'));
 sample.metrics.uptime=110; sample.metrics.interfaces[0].rx_bytes+=1000000;
 sample.metrics.cpu.ticks={total:200,idle:100}; await page.refresh();
 assert.equal(page.apnInput,input); assert.equal(input.value,'unsaved.apn');
 assert.equal(document.activeElement,input); assert.equal(page.chargeLimit.value,'85');
 assert.match(page.fields.rx.textContent,/0.80/);
 await page.request('data');
 assert.ok(calls.some(c=>c.object==='wayne.dashboard' && c.method==='control' && c.args[0]==='data' && c.args[2]==='confirm-dashboard-action'));
 assert.equal(calls.some(c=>c.args && c.args[0]==='sim'),false);
 page.chargeLimit.value='49'; const before=calls.length; await page.applyCharge();
 assert.equal(calls.length,before,'invalid charge policy must not send a write');
 page.chargeLimit.value='85'; await page.applyCharge();
 assert.ok(calls.some(c=>c.object==='wayne.charge' && c.method==='control' && c.args[1]===85 && c.args[3]==='confirm-charge-limit'));
 page.allowed=false; page.updateButtons(); assert.equal(page.buttons.data.disabled,true);
 const old = page.fetchStatus; page.fetchStatus=()=>Promise.resolve({status:{ok:false,detail:'offline'},metrics:{ok:false},charge:{ok:false},modem:{present:false},radio:{present:false}});
 await page.refresh(); assert.equal(page.buttons.data.disabled,true); assert.match(page.freshness.textContent,/offline|failed/i);
 assert.equal(page.root.getAttribute('data-stale'),'');
 page.fetchStatus=old;
 page.allowed=true; page.apnInput.value='invalid APN'; const apnBefore=calls.length; await page.saveApn();
 assert.equal(calls.length,apnBefore,'invalid APN must not initiate an endpoint call');
 assert.match(page.apnNotice.textContent,/Use 1–100/);
 page.apnInput.value='valid.apn'; await page.saveApn();
 assert.ok(calls.some(c=>c.uci && c.uci[2]==='apn' && c.uci[3]==='valid.apn'));
 sample.metrics.boot_id='new-boot'; sample.metrics.uptime=1; await page.refresh();
 assert.match(page.fields.rx.textContent,/Collecting|Measuring/);
 console.log('PASS NetSync rendering, real endpoint wiring, local rate deltas, focus/dirty preservation, confirmed writes, validation, read-only/error gates and reboot reset');
})().catch(e=>{console.error(e);process.exitCode=1;});
