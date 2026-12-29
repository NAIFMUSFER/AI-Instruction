'use strict';
// Launch test 2026-12-02 (A-10): the visitor's walk «🚶 مشي» in the example
// building began at the middle of the building, inside its core, on a blank
// view, and walked through walls; on a phone ✕ and 🏃 sat under the bottom bar
// and the sliders under the project bar; the hint mixed English («Speed»,
// «Field of view», «الجويستيك», WASD on a phone); and «تجوّل في المثال» on the
// first-visit card only closed the card (it reads «تجوّل في الفيلا التجريبية» since 2026-12-11). Served like production (real CSP,
// every backend request aborted), at 393×852, 390×664 (in an app) and desktop:
//  - the walk starts on the street outside the entrance door, facing it;
//  - walking in through the door reaches the lobby, and its walls stop a step;
//  - no walk control lies under the top bar or the bottom bar, or off the screen;
//  - the hint and the sliders are Arabic only; a phone hint names no key;
//  - «تجوّل في الفيلا التجريبية» starts the walk at the main entrance;
//  - on a computer, Enter and Space on a focused ▲ or ▼ raise and lower the view (A-5).
const assert=require('node:assert/strict');
const PW=require('../../tools/pw_chromium.js');
const G=require('./lib_guest_browser.cjs');
const ORIGIN='https://acs-guest-walk.test';
const SIZES=[...G.SIZES,{name:'in-app',viewport:{width:390,height:664},isMobile:true,hasTouch:true}];

async function scene(page){
 return page.evaluate(async()=>{
  const W=await import('/app/ui/workspace-ui-wiring.js');
  const b=W.lastBuilding,level=b.levels.find(l=>l.index===0),rooms=b.floors[level.template].rooms;
  const lobby=rooms.find(r=>r.id==='lobby')?.rect||null;
  // The villa's entrance hall: its double door opens on the front yard and the street (south).
  const hall=rooms.find(r=>r.id==='level_0_hall')?.rect||null;
  return {camera:W.camera.position.toArray(),dir:W.camera.getWorldDirection(new (await import('three')).Vector3()).toArray(),
   lobby,hall,walking:document.getElementById('walkHUD').classList.contains('on'),
   footprint:[Math.min(...rooms.map(r=>r.rect[1])),Math.max(...rooms.map(r=>r.rect[1]+r.rect[3]))]};
 });
}
const overlap=(a,b)=>a&&b&&a.x<b.x+b.width&&b.x<a.x+a.width&&a.y<b.y+b.height&&b.y<a.y+a.height;
async function box(page,selector){
 return page.locator(selector).first().evaluate(n=>{const r=n.getBoundingClientRect();
  const s=getComputedStyle(n);return r.width>0&&r.height>0&&s.display!=='none'&&s.visibility!=='hidden'?{x:r.x,y:r.y,width:r.width,height:r.height}:null;});
}
// Holds a key until `done` (or, without it, until the walker stands still), at most 20 s.
async function hold(page,key,done=null){
 await page.keyboard.down(key);
 const t0=Date.now();let at=await scene(page),still=0;
 while(Date.now()-t0<20000){
  await page.waitForTimeout(400);
  const next=await scene(page),moved=Math.hypot(next.camera[0]-at.camera[0],next.camera[2]-at.camera[2]);
  at=next;
  if(done){if(done(at))break;}
  else if(Date.now()-t0>1200&&moved<0.01){if(++still>=3)break;}
  else still=0;
 }
 await page.keyboard.up(key);await page.waitForTimeout(300);
 return scene(page);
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
 // On a phone the sliders wait behind «إعدادات المشي»; a tap opens them.
 const folded=await page.evaluate(()=>!document.getElementById('walkSet').open),small=Math.min(vp.width,vp.height)<=600;
 assert.equal(folded,small,size.name+': the settings start folded on a phone only');
 const slim=await box(page,'#walkOpts');
 if(folded){
  assert.ok(slim.height<=110,size.name+': folded, the panel leaves the picture free '+JSON.stringify(slim));
  const s=await box(page,'#walkSet summary');assert.ok(s.height>=44,size.name+': the title is a finger\'s size '+JSON.stringify(s));
  await page.locator('#walkSet summary').click();
 }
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
 await G.showResidential(page);   // the residential building: its lobby behind the entrance door
 await startWalk(page,size);
 const start=await scene(page);
 const [x,,z]=start.camera,[lx,lz,lw]=start.lobby;
 // Outside, on the street side (north, −z) in front of the lobby's door, facing in (+z).
 assert.ok(z<start.footprint[0]&&z>start.footprint[0]-7,size.name+': the walk starts outside the building, by its front '+JSON.stringify(start));
 assert.ok(x>lx&&x<lx+lw,size.name+': in front of the entrance');
 assert.ok(start.dir[2]>0.9,size.name+': facing the entrance door '+JSON.stringify(start.dir));
 await layout(page,size);
 if(size.name==='desktop'){
  // In through the door, then sideways into the lobby's walls, which stop the step.
  // Each key is held until the walker is through, or stands still, so a slow
  // machine (a software GPU in CI) is judged on where it gets, not on how fast.
  await page.mouse.move(5,5);
  const inside=await hold(page,'KeyW',at=>at.camera[2]>lz+1);
  assert.ok(inside.camera[2]>lz+0.5,'desktop: walked in through the entrance door '+JSON.stringify(inside.camera));
  assert.ok(inside.camera[0]>lx&&inside.camera[0]<lx+lw,'desktop: inside the lobby');
  // Sideways one way, then the other: each of the lobby's side walls stops the walker. From a set
  // place before its side doors: how far in a slow machine sees the key let go differs, and past 4 m
  // the walker stood before an open one. A sofa stands against one of the walls there.
  await page.evaluate(async z=>{(await import('/app/ui/workspace-ui-wiring.js')).camera.position.z=z;window.ACS.requestGuestRender();},lz+1.5);
  const near=x=>Math.min(x-lx,lx+lw-x),SOFA=1.3;
  const one=await hold(page,'KeyD');
  assert.ok(one.camera[0]>lx+0.2&&one.camera[0]<lx+lw-0.2,'desktop: the lobby\'s wall stops a step '+JSON.stringify(one.camera));
  assert.ok(near(one.camera[0])<SOFA,'desktop: walked up to that wall '+JSON.stringify(one.camera));
  const other=await hold(page,'KeyA');
  assert.ok(other.camera[0]>lx+0.2&&other.camera[0]<lx+lw-0.2&&near(other.camera[0])<SOFA&&Math.min(near(one.camera[0]),near(other.camera[0]))<0.8,'desktop: and the other wall '+JSON.stringify(other.camera));
  assert.ok(Math.abs(other.camera[0]-one.camera[0])>lw-1.6-.5,'desktop: across the lobby '+JSON.stringify([one.camera,other.camera]));
  const far=await hold(page,'KeyW');
  assert.ok(far.camera[0]>lx+0.2&&far.camera[0]<lx+lw-0.2&&far.camera[2]<far.footprint[1],'desktop: walking on stays within the walls '+JSON.stringify(far.camera));
  // Final audit 2026-12-11 (A-5): a focused ▲ or ▼ did nothing on Enter, and Space on ▼ made
  // the walker rise. Enter and Space hold the focused button as a press does; the hint names Q and E.
  assert.match(await page.locator('#walkHint').innerText(),/Q وE صعود ونزول/,'desktop: the hint names the keys for up and down');
  await page.locator('#wUp').focus();
  const up=await hold(page,'Enter',at=>at.camera[1]>far.camera[1]+0.4);
  assert.ok(up.camera[1]>far.camera[1]+0.3,'desktop: Enter on a focused ▲ rises '+JSON.stringify([far.camera,up.camera]));
  assert.equal(await page.evaluate(()=>document.activeElement?.id),'wUp','desktop: the focus stays on ▲');
  await page.locator('#wDown').focus();
  const down=await hold(page,'Space',at=>at.camera[1]<up.camera[1]-0.3);
  assert.ok(down.camera[1]<up.camera[1]-0.2,'desktop: Space on a focused ▼ lowers, not rises '+JSON.stringify([up.camera,down.camera]));
  assert.equal(await page.evaluate(()=>['wUp','wDown'].filter(id=>document.getElementById(id).classList.contains('active')).length),0,
   'desktop: letting the key go lets the button go');
 }else if(size.name==='phone'){
  // The pad walks in through the door too.
  const pad=await box(page,'#joy'),cx=pad.x+pad.width/2,cy=pad.y+pad.height/2;
  const cdp=await context.newCDPSession(page);
  await cdp.send('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[{x:cx,y:cy,id:1}]});
  for(let i=1;i<=8;i++){await cdp.send('Input.dispatchTouchEvent',{type:'touchMove',touchPoints:[{x:cx,y:cy-5*i,id:1}]});await page.waitForTimeout(20);}
  const t0=Date.now();let inside=await scene(page);
  while(inside.camera[2]<z+1.2&&Date.now()-t0<20000){await page.waitForTimeout(300);inside=await scene(page);}
  await cdp.send('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[]});await cdp.detach();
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
 const {page,errors}=await G.openGuest(context,ORIGIN,'',{landing:true});
 await page.locator('#guestIntro').waitFor({state:'visible'});
 assert.equal((await page.locator('#guestIntroSample').textContent()).trim(),'تجوّل في الفيلا التجريبية');
 await G.press(page,size,'#guestIntroSample');
 await page.locator('#guestIntro').waitFor({state:'detached'});
 await page.waitForFunction(()=>document.getElementById('walkHUD').classList.contains('on'),null,{timeout:10000});
 const at=await scene(page);
 // The villa's street is south: the walk starts in the front yard before the entrance hall's
 // double door, facing it (north), not at a side or service door.
 const [hx,hz,hw,hd]=at.hall;
 assert.ok(at.camera[2]>hz+hd&&at.camera[2]<hz+hd+4&&at.camera[0]>hx&&at.camera[0]<hx+hw,size.name+': «تجوّل في الفيلا التجريبية» starts the walk at the main entrance '+JSON.stringify(at));
 assert.ok(at.dir[2]<-0.9,size.name+': facing the door '+JSON.stringify(at.dir));
 assert.deepEqual(errors,[]);
 await context.close();
 console.log('PASS '+size.name+': «تجوّل في الفيلا التجريبية» starts the walk at the main entrance');
}

(async()=>{
 const browser=await PW.launch();
 try{
  for(const size of SIZES)await run(browser,size);
  for(const size of G.SIZES)await introWalk(browser,size);
 }finally{await browser.close();}
})().catch(error=>{console.error(error);process.exit(1);});
