'use strict';
// Offline real-browser checks: production JS/CSS, fixture data, no device RPC.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright');
const { harness } = require('./test-netsync-dashboard.cjs');
const folder = path.join(__dirname,'../overlay-openwrt/www/luci-static/resources/view/wayne-modem');
(async () => {
 const browser = await chromium.launch({headless:true,args:['--no-sandbox']});
 try {
  const page = await browser.newPage();
  const errors = [];
  page.on('pageerror',error=>errors.push(String(error)));
  await page.route('**/*',route=> {
   const url = route.request().url();
   if (url.endsWith('/dashboard.css')) return route.fulfill({contentType:'text/css',body:fs.readFileSync(path.join(folder,'dashboard.css'))});
   if (url.endsWith('/modem-house.svg')) return route.fulfill({contentType:'image/svg+xml',body:fs.readFileSync(path.join(folder,'modem-house.svg'))});
   return route.fulfill({contentType:'text/html',body:'<!doctype html><html lang="en"><head><title>Offline Modem fixture</title></head><body></body></html>'});
  });
  await page.goto('http://fixture.invalid');
  await page.evaluate(async ({source,sample})=> {
   function E(tag,attrs={},children=[]) {
    const node=document.createElement(tag);
    Object.entries(attrs).forEach(([key,value])=> {
     if (typeof value==='function') node.addEventListener(key,value);
     else if (value!=null && value!==false) node.setAttribute(key,value===true?'':String(value));
    });
    function append(child) { if (Array.isArray(child)) child.forEach(append); else if (child!=null) node.append(child); }
    append(children); return node;
   }
   window.fixture=sample; window.timers=[]; window.writes=[];
   const rpc={declare:spec=>(...args)=> {
    if (spec.method==='access') return Promise.resolve(true);
    if (spec.method==='control') { window.writes.push({object:spec.object,args}); return Promise.resolve({ok:true}); }
    return Promise.resolve(structuredClone(sample[spec.object==='wayne.charge'?'charge':spec.method]));
   }};
   const files={exec:bin=>Promise.resolve({code:0,stdout:JSON.stringify(bin.endsWith('wayne-radio-status')?sample.radio:sample.modem)})};
   const uci={load:()=>Promise.resolve(),get:()=> 'real.apn',set:()=>{},save:()=>Promise.resolve(),apply:()=>Promise.resolve()};
   window.confirm=()=>true;
   window.pageView=new Function('view','rpc','fs','ui','uci','poll','dom','E','_','L','window','document',source)(
    {extend:x=>x},rpc,files,{awaitReconnect:()=>{}},uci,{add:f=>window.timers.push(f)},
    {content:(node,child)=>node.replaceChildren(child)},E,x=>x,
    {resource:x=>'http://fixture.invalid/'+x,url:(...x)=>'/cgi-bin/luci/'+x.join('/'),hasViewPermission:()=>true,bind:(f,o)=>f.bind(o)},window,document);
   await window.pageView.load(); document.body.append(window.pageView.render()); await window.pageView.refresh();
   sample.metrics.uptime=110; sample.metrics.interfaces[0].rx_bytes+=1000000;
   await window.timers[0]();
  },{source:fs.readFileSync(path.join(folder,'status.js'),'utf8'),sample:harness().sample});
  await page.waitForFunction(()=>getComputedStyle(document.querySelector('.ns-rf-flow')).animationName==='modem-rf-flow');
  const animation = await page.evaluate(()=>({
   css:getComputedStyle(document.querySelector('.ns-rf-flow')).animationName,
   chart:window.pageView.trafficChart.lines[0].getAnimations().length,
   reduced:matchMedia('(prefers-reduced-motion: reduce)').matches
  }));
  assert.equal(animation.css,'modem-rf-flow'); assert.ok(animation.chart>0,'browser must actually run chart animation');
  // Read native animation progress on two successive rendered frames.
  const progress=await page.evaluate(async()=> {
   const animation=document.querySelector('.ns-rf-flow').getAnimations()[0];
   await new Promise(requestAnimationFrame); const before=animation.currentTime;
   await new Promise(requestAnimationFrame); await new Promise(requestAnimationFrame);
   return {before,after:animation.currentTime};
  });
  assert.ok(progress.after>progress.before,'RF animation time must advance, not just have a CSS name');
  await page.getByRole('button',{name:'Pause motion',exact:true}).click();
  assert.equal(await page.locator('.ns-rf-flow').evaluate(node=>getComputedStyle(node).animationName),'none');
  await page.getByRole('button',{name:'Resume motion',exact:true}).click();
  await page.emulateMedia({reducedMotion:'reduce'});
  assert.equal(await page.locator('.ns-rf-flow').evaluate(node=>getComputedStyle(node).animationName),'none');
  await page.emulateMedia({reducedMotion:'no-preference'});
  await page.locator('.ns-chart').first().focus(); await page.keyboard.press('ArrowLeft');
  assert.equal(await page.locator('.ns-chart-tooltip').first().isVisible(),true);
  for (const width of [360,390,768,1440]) {
   await page.setViewportSize({width,height:1000});
   for (const theme of ['light','dark']) {
    await page.evaluate(theme=>document.documentElement.classList.toggle('dark',theme==='dark'),theme);
    const overflow=await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth);
    assert.equal(overflow,false,`${width}px ${theme} must not horizontally overflow`);
   }
  }
  await page.getByRole('button',{name:'Refresh',exact:true}).click();
  await page.locator('[data-action="data"]').click();
  assert.ok(await page.evaluate(()=>window.writes.some(call=>call.args[0]==='data')));
  await page.evaluate(async()=> { window.fixture.status.ok=false; window.fixture.metrics.ok=false; await window.pageView.refresh(); });
  assert.equal(await page.locator('.ns-rf-flow').evaluate(node=>getComputedStyle(node).animationName),'none');
  assert.deepEqual(errors,[]);
  if (process.env.DASHBOARD_SCREENSHOT) await page.screenshot({path:process.env.DASHBOARD_SCREENSHOT,fullPage:true});
  console.log('PASS Chromium: running RF/chart animations, advancing frames, pause/resume, reduced motion, chart keyboard inspection, refresh/control click, stale stop, light/dark 360/390/768/1440px without overflow; no console errors');
 } finally { await browser.close(); }
})().catch(error=>{console.error(error);process.exitCode=1;});
