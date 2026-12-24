'use strict';
// A view that moves looks like the one that rests (owner, 2026-12-24: «الجودة ضعيفة وقت الحركة حتى
// التوقف»), in a real browser at a phone's size with the light a real device gets:
//  - the first frame drawn in a room, and every frame while it turns, has the room's own soft light;
//  - it is close to the refined picture that follows when the view rests;
//  - the sun's shadows are drawn again when the furniture goes and comes, not for a turn of the head;
//  - by night, and from outside, the room's kept light is not read.
const assert=require('node:assert/strict');
const PW=require('../../tools/pw_chromium.js');
const G=require('./lib_guest_browser.cjs');
const ORIGIN='https://acs-moving.test';
(async()=>{
 const browser=await PW.launch();
 try{
  const {context,backend}=await G.guestContext(browser,{...G.SIZES[0],viewport:{width:320,height:560}},ORIGIN,{deviceScaleFactor:1});context.setDefaultTimeout(180000);
  // This machine draws in software, where the page keeps its plain light: say it is a device with a
  // graphics chip, and ask for few samples.
  await context.addInitScript(()=>{for(const C of[window.WebGL2RenderingContext,window.WebGLRenderingContext]){if(!C)continue;const g=C.prototype.getParameter;C.prototype.getParameter=function(p){return p===0x9246||p===0x1F01?'Test GPU':g.call(this,p);};}
   let v=window.ACS;const put=x=>{if(x&&typeof x==='object')x.lookTier={name:'medium',refine:{samples:16,perFrame:1,seconds:600}};return x;};put(v);Object.defineProperty(window,'ACS',{get:()=>v,set:x=>{v=put(x);},configurable:true});});
  const {page,errors}=await G.openGuest(context,ORIGIN,'?guest=1');
  await G.showResidential(page);
  await page.waitForFunction(()=>{const s=window.ACS.stagingState?.();return s&&s.ready&&!s.pending&&!!window.ACS.studioLight;});
  await page.evaluate(async()=>{
   const {renderer}=await import('/app/render/scene.js'),{camera,orbit}=await import('/app/ui/workspace-ui-wiring.js'),map=renderer.shadowMap,draw=map.render;window.__shadows=0;
   map.render=function(...a){if(map.enabled&&(map.autoUpdate||map.needsUpdate)&&a[1]?.getObjectByName?.('GROUND_PLANE'))window.__shadows++;return draw.apply(this,a);};
   const paint=renderer.render;renderer.render=function(s,c){const out=paint.apply(this,arguments);
    if(s.getObjectByName?.('GROUND_PLANE')&&!this.getRenderTarget())window.__frame={light:window.ACS.studioLight(),shadows:window.__shadows,picture:window.__picture()};return out;};
   // the picture on the canvas, small: what a person would tell apart
   window.__picture=()=>{const c=document.createElement('canvas');c.width=40;c.height=70;const g=c.getContext('2d');g.drawImage(document.querySelector('#app canvas'),0,0,40,70);return [...g.getImageData(0,0,40,70).data];};
   window.__turn=a=>{const d=orbit.target.clone().sub(camera.position);d.applyAxisAngle(camera.up,a);orbit.target.copy(camera.position).add(d);orbit.update();window.ACS.requestGuestRender();};
  });
  // What is read of a frame is read as it is drawn: a request for the next one puts the room's light
  // away until then, and on a slow machine one may come before the test has looked.
  const frame=async act=>{await page.evaluate(`(window.__frame=null,${act})`);return (await page.waitForFunction(()=>window.__frame)).jsonValue();};
  const apart=(a,b)=>{let n=0,s=0;for(let i=0;i<a.length;i++)if(i%4<3){s+=Math.abs(a[i]-b[i]);n++;}return s/n;};

  const first=await frame(`window.ACS.guestView('interior','F0','west_living')`);
  assert.ok(first.light.room&&first.light.kept?.samples===48,'the first frame of a room has its whole light: '+JSON.stringify(first.light));
  const same=await frame('window.ACS.requestGuestRender()');
  await page.waitForFunction(()=>window.ACS.studioLight().state==='converged');
  const rest=await page.evaluate(()=>window.__picture()),off=apart(same.picture,rest);
  assert.ok(off<13,`moving and resting, the picture is nearly the same: ${off.toFixed(1)} of 255`);

  const before=(await frame('window.__turn(.05)')).shadows;let turned;
  for(let k=0;k<3;k++){turned=await frame('window.__turn(.05)');assert.equal(turned.light.kept.samples,48,'and while it turns');}
  assert.equal(turned.shadows,before,'a turn of the head draws no shadow again');
  const bare=await frame('window.ACS.setStaging(false)');assert.ok(bare.shadows>before,'the furniture gone: its shadows go');

  // by night the lamps light the room, and in the open air no room is read
  await page.evaluate(()=>window.ACS.setStaging(true));await page.waitForFunction(()=>{const s=window.ACS.stagingState();return s.ready&&!s.pending;});
  const night=await frame('window.ACS.setGuestNight(true)');assert.equal(night.light.light,null);
  const day=await frame('window.ACS.setGuestNight(false)');assert.equal(day.light.light,'room');
  const outside=await frame(`window.ACS.guestView('exterior')`);assert.ok(!outside.light.room&&outside.light.light==='outside',JSON.stringify(outside.light));
  assert.deepEqual(errors,[]);assert.deepEqual(backend.filter(u=>/generate|design|photoreal/.test(u)),[]);
  console.log(`PASS moving light: whole at the first frame, ${off.toFixed(1)} of 255 from the resting picture, shadows drawn once`);
 }finally{await browser.close();}
})().catch(error=>{console.error('FAIL',error);process.exit(1);});
