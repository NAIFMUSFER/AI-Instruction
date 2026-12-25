'use strict';
// The phone's Back button closes what is open on the visitor's page, one thing at a time, and
// leaves the site only when nothing is (audit 2026-12-25: with the project sheet or the plan
// open, Back left the site and what was being written with it). ui/back-step.mjs holds the
// rule and test_back_step.mjs its cases; here the page's own things are opened as a finger
// opens them. The visitor's words survive a Back and a reload. No backend request is made.
const assert=require('node:assert/strict');
const PW=require('../../tools/pw_chromium.js');
const L=require('./lib_guest_browser.cjs');
const ORIGIN='https://acs-guest-back.test';
const BEFORE='/privacy.html';
const shown=page=>page.evaluate(()=>({
 sheet:document.getElementById('left').classList.contains('open')&&innerWidth<=820,
 menu:document.getElementById('guestOptions').open,
 dialog:[...document.querySelectorAll('dialog[open]')].map(d=>d.id),
 words:document.getElementById('acsA11yAlt').classList.contains('on'),
 walk:window.ACS.walking(),inside:window.ACS.guestViewState().mode==='interior',
 card:!document.getElementById('guestRoomCard').hidden}));
const settle=page=>page.waitForTimeout(150);
const back=async page=>{await page.evaluate(()=>history.back());await settle(page);};

(async()=>{
 const browser=await PW.launch();
 try{
  for(const size of L.SIZES){
   const {context,backend}=await L.guestContext(browser,size,ORIGIN);
   const page=await context.newPage(),errors=[];page.on('pageerror',e=>errors.push(e.message));
   const at=what=>size.name+': '+what;
   // He came from another page of the web.
   await page.goto(ORIGIN+BEFORE);
   await page.goto(ORIGIN+'/?guest=1');
   await page.waitForFunction(()=>window.ACS?.guestWorkspace&&document.getElementById('acsGuestBanner')?.dataset.recovery==='complete');
   await L.leaveLanding(page);
   const here=()=>new URL(page.url()).pathname+new URL(page.url()).search;

   // The start sheet, then the plan from the bar.
   await L.press(page,size,'#guestStart');await settle(page);
   assert.deepEqual((await shown(page)).dialog,['guestStartDialog']);
   await back(page);assert.deepEqual((await shown(page)).dialog,[],at('Back closes the start sheet'));
   assert.equal(here(),'/?guest=1');
   await L.press(page,size,'#guestPlan');await page.locator('#guestPlanDialog[open]').waitFor();await settle(page);
   await back(page);assert.deepEqual((await shown(page)).dialog,[],at('Back closes the plan'));

   // The menu, and the description of the building in words.
   await L.press(page,size,'#guestTools');await settle(page);assert.equal((await shown(page)).menu,true);
   await back(page);assert.equal((await shown(page)).menu,false,at('Back closes the menu'));
   await page.evaluate(()=>window.ACS.openAccessibleAlternative());await page.keyboard.press('Shift');await settle(page);
   await back(page);assert.equal((await shown(page)).words,false,at('Back closes the description in words'));

   // Inside a room, then walking.
   await L.press(page,size,'#guestTools');await L.press(page,size,'#guestInterior');await settle(page);
   assert.equal((await shown(page)).inside,true);
   await back(page);assert.equal((await shown(page)).inside,false,at('Back leaves the room'));
   await page.evaluate(()=>window.ACS.startWalk());await settle(page);assert.equal((await shown(page)).walk,true);
   await back(page);assert.equal((await shown(page)).walk,false,at('Back ends the walk'));
   assert.equal(here(),'/?guest=1');

   if(size.hasTouch){
    // The project sheet, with the plan opened over it: one at a time, the last first.
    await page.locator('#panelToggle').tap();await page.locator('#acsTabMake').tap();
    await page.locator('#descText').fill('عمارة سكنية بعرض 20 م وعمق 25 م');
    await page.evaluate(()=>document.getElementById('guestPlan').click());await page.locator('#guestPlanDialog[open]').waitFor();await settle(page);
    await back(page);let now=await shown(page);
    assert.deepEqual([now.sheet,now.dialog],[true,[]],at('the plan over the sheet closes first'));
    if(process.env.SHOT)await page.screenshot({path:process.env.SHOT+'/back-sheet.png'});
    await back(page);now=await shown(page);assert.equal(now.sheet,false,at('then the sheet'));
    if(process.env.SHOT)await page.screenshot({path:process.env.SHOT+'/back-closed.png'});
    assert.equal(await page.locator('#descText').inputValue(),'عمارة سكنية بعرض 20 م وعمق 25 م');
    await page.reload();await page.waitForFunction(()=>window.ACS?.guestWorkspace&&document.getElementById('acsGuestBanner')?.dataset.recovery==='complete');
    assert.equal(await page.locator('#descText').inputValue(),'عمارة سكنية بعرض 20 م وعمق 25 م',at('his words are still there after Back and a reload'));
    // A sheet closed by its own ✕ costs no extra press: Back then leaves.
    await page.locator('#panelToggle').tap();await settle(page);await page.locator('#projectPanelClose').tap();await settle(page);
   }
   await page.evaluate(()=>history.back());await page.waitForURL(ORIGIN+BEFORE);
   assert.deepEqual(errors,[]);assert.deepEqual(backend,[],at('no request left the device'));
   await context.close();
   console.log('PASS guest back step '+size.name);
  }
 }finally{await browser.close();}
})().catch(error=>{console.error(error);process.exit(1);});
