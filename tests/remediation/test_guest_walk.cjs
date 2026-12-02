'use strict';
// Launch test 2026-12-02 (A-10): the visitor's walk «🚶 مشي» in the example
// building began at the middle of the building, inside its core, on a blank
// view, and walked through walls; on a phone ✕ and 🏃 sat under the bottom bar
// and the sliders under the project bar; the hint mixed English («Speed»,
// «Field of view», «الجويستيك», WASD on a phone); and «تجوّل في المثال» on the
// first-visit card only closed the card. Served like production (real CSP,
// every backend request aborted), at 393×852, 390×664 (in an app) and desktop:
//  - the walk starts on the street outside the entrance door, facing it;
//  - walking in through the door reaches the lobby, and its walls stop a step;
//  - no walk control lies under the top bar or the bottom bar, or off the screen;
//  - the hint and the sliders are Arabic only; a phone hint names no key;
//  - «تجوّل في المثال» starts the walk.
const assert=require('node:assert/strict');
const PW=require('../../tools/pw_chromium.js');
const G=require('./lib_guest_browser.cjs');
const ORIGIN='https://acs-guest-walk.test';
const SIZES=[...G.SIZES,{name:'in-app',viewport:{width:390,height:664},isMobile:true,hasTouch:true}];

async function scene(page){
 return page.evaluate(async()=>{
  const W=await import('/app/ui/workspace-ui-wiring.js');
  const b=W.lastBuilding,level=b.levels.find(l=>l.index===0),rooms=b.floors[level.template].rooms;
  const lobby=rooms.find(r=>r.id==='lobby').rect;
  return {camera:W.camera.position.toArray(),dir:W.camera.getWorldDirection(new (await import('three')).Vector3()).toArray(),
   lobby,walking:document.getElementById('walkHUD').classList.contains('on'),
   footprint:[Math.min(...rooms.map(r=>r.rect[1])),Math.max(...rooms.map(r=>r.rect[1]+r.rect[3]))]};
 });
}
const overlap=(a,b)=>a&&b&&a.x<b.x+b.width&&b.x<a.x+a.width&&a.y<b.y+b.height&&b.y<a.y+a.height;
async function box(page,selector){
 return page.locator(selector).first().evaluate(n=>{const r=n.getBoundingClientRect();
  const s=getComputedStyle(n);return r.width>0&&r.height>0&&s.display!=='none'&&s.visibility!=='hidden'?{x:r.x,y:r.y,width:r.width,height:r.height}:null;});
}
async function startWalk(page,size){
 if(size.hasTouch){await page.locator('#mobileToolsToggle').tap();await page.waitForTimeout(300);}
 await G.press(page,size,'#camBar button[data-view="walk"]');
 await page.waitForFunction(()=>document.getElementById('walkHUD').classList.contains('on'));
 await page.waitForTimeout(400);
}

async function layout(page,size){
 const vp=page.viewportSize(),banner=await box(page,'#acsGuestBanner');
 const bars=[banner,await box(page,'#panelToggle'),await box(page,'#mobileToolsToggle'),size.hasTouch?null:await box(page,'#left')].filter(Boolean);
 for(const id of ['wExit','wRun','wUp','wDown','joy','optFov','optEye','optSpd']){
  const r=await box(page,'#'+id);
  assert.ok(r,size.name+': #'+id+' is shown');
  assert.ok(r.x>=0&&r.y>=0&&r.x+r.width<=vp.width&&r.y+r.height<=vp.height,size.name+': #'+id+' is on the screen '+JSON.stringify(r));
  for(const bar of bars)assert.ok(!overlap(r,bar),size.name+': #'+id+' is clear of the bars '+JSON.stringify({control:r,bar}));
  // What a finger reaches there is the control itself.
  const top=await page.evaluate(([x,y])=>document.elementFromPoint(x,y)?.closest('#walkHUD')!==null,[r.x+r.width/2,r.y+r.height/2]);
  assert.ok(top,size.name+': #'+id+' is on top where it is drawn');
 }
 const text=await page.locator('#walkOpts').innerText();
 assert.doesNotMatch(text,/Speed|Field of view|Eye height|الجويستيك/,size.name+': the hint and sliders are plain Arabic: '+text);
 const hint=await page.locator('#walkHint').innerText();
 if(size.hasTouch)assert.doesNotMatch(hint,/[A-Za-z]/,size.name+': a phone hint names no key: '+hint);
 else assert.match(hint,/WASD/,size.name+': a computer hint names the keys');
}

async function run(browser,size){
 const {context,backend}=await G.guestContext(browser,size,ORIGIN);
 const {page,errors}=await G.openGuest(context,ORIGIN,'?guest=1');
 await startWalk(page,size);
 const start=await scene(page);
 const [x,,z]=start.camera,[lx,lz,lw]=start.lobby;
 // Outside, on the street side (north, −z) in front of the lobby's door, facing in (+z).
 assert.ok(z<start.footprint[0]&&z>start.footprint[0]-7,size.name+': the walk starts outside the building, by its front '+JSON.stringify(start));
 assert.ok(x>lx&&x<lx+lw,size.name+': in front of the entrance');
 assert.ok(start.dir[2]>0.9,size.name+': facing the entrance door '+JSON.stringify(start.dir));
 await layout(page,size);
 if(!size.hasTouch){
  // In through the door, then sideways into the lobby's wall: it stops the step.
  await page.mouse.move(5,5);
  await page.keyboard.down('KeyW');await page.waitForTimeout(2600);await page.keyboard.up('KeyW');
  await page.waitForTimeout(300);
  const inside=await scene(page);
  assert.ok(inside.camera[2]>lz+0.5,'desktop: walked in through the entrance door '+JSON.stringify(inside.camera));
  assert.ok(inside.camera[0]>lx&&inside.camera[0]<lx+lw,'desktop: inside the lobby');
  for(const key of ['KeyD','KeyA']){
   await page.keyboard.down(key);await page.waitForTimeout(2500);await page.keyboard.up(key);await page.waitForTimeout(300);
   const side=await scene(page);
   assert.ok(side.camera[0]>lx+0.2&&side.camera[0]<lx+lw-0.2,'desktop: the lobby wall stops a step ('+key+') '+JSON.stringify(side.camera));
  }
  await page.keyboard.down('KeyW');await page.waitForTimeout(4000);await page.keyboard.up('KeyW');await page.waitForTimeout(300);
  const far=await scene(page);
  assert.ok(far.camera[0]>lx+0.2&&far.camera[0]<lx+lw-0.2&&far.camera[2]<far.footprint[1],'desktop: walking on stays within the walls '+JSON.stringify(far.camera));
 }else{
  // The pad walks in through the door too.
  const pad=await box(page,'#joy'),cx=pad.x+pad.width/2,cy=pad.y+pad.height/2;
  const cdp=await context.newCDPSession(page);
  await cdp.send('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[{x:cx,y:cy,id:1}]});
  for(let i=1;i<=8;i++){await cdp.send('Input.dispatchTouchEvent',{type:'touchMove',touchPoints:[{x:cx,y:cy-5*i,id:1}]});await page.waitForTimeout(20);}
  await page.waitForTimeout(2600);
  await cdp.send('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[]});await cdp.detach();
  await page.waitForTimeout(300);
  const inside=await scene(page);
  assert.ok(inside.camera[2]>z+1,size.name+': the pad walks toward the door '+JSON.stringify(inside.camera));
  assert.ok(inside.camera[0]>lx+0.2&&inside.camera[0]<lx+lw-0.2,size.name+': and stays between the walls');
 }
 await G.press(page,size,'#wExit');
 await page.waitForFunction(()=>!document.getElementById('walkHUD').classList.contains('on'));
 assert.equal(await page.evaluate(()=>['walkOpts','joy','walkBtns'].filter(id=>document.getElementById(id).hasAttribute('style')).length),0,
  size.name+': leaving the walk leaves no inline style behind');
 assert.deepEqual(errors,[]);assert.deepEqual(backend,[],'no backend request');
 await context.close();
 console.log('PASS '+size.name+': the walk starts outside the entrance door facing it, walls stop a step, the controls clear the bars, the hint is Arabic');
}

async function introWalk(browser,size){
 const {context}=await G.guestContext(browser,size,ORIGIN);
 const {page,errors}=await G.openGuest(context,ORIGIN,'');
 await page.locator('#guestIntro').waitFor({state:'visible'});
 assert.equal((await page.locator('#guestIntroSample').textContent()).trim(),'تجوّل في المثال');
 await G.press(page,size,'#guestIntroSample');
 await page.locator('#guestIntro').waitFor({state:'detached'});
 await page.waitForFunction(()=>document.getElementById('walkHUD').classList.contains('on'),null,{timeout:10000});
 const at=await scene(page);
 assert.ok(at.camera[2]<at.footprint[0],size.name+': «تجوّل في المثال» starts the walk at the entrance');
 assert.deepEqual(errors,[]);
 await context.close();
 console.log('PASS '+size.name+': «تجوّل في المثال» starts the walk at the entrance');
}

(async()=>{
 const browser=await PW.launch();
 try{
  for(const size of SIZES)await run(browser,size);
  for(const size of G.SIZES)await introWalk(browser,size);
 }finally{await browser.close();}
})().catch(error=>{console.error(error);process.exit(1);});
