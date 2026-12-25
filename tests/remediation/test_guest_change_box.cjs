'use strict';
// A change written in the box where a building is described is a change to the building on
// screen (audit 2026-12-25). «خلّ المدخل من الجنوب» was read as a new building, refused as one
// this device does not draw, and answered with an invitation to sign up. Words that name no
// building at all are asked for one, in both views; a building of another kind still goes to the
// designer. No backend request is ever made.
const assert=require('node:assert/strict');
const PW=require('../../tools/pw_chromium.js');
const L=require('./lib_guest_browser.cjs');
const ORIGIN='https://acs-guest-change.test';
const write=(page,text)=>page.evaluate(text=>{window.ACS.setProjectPanelOpen(true);document.getElementById('acsTabMake').click();
 const box=document.getElementById('descText');box.value=text;box.dispatchEvent(new Event('input',{bubbles:true}));document.getElementById('genText').click();},text);
const said=page=>page.locator('#guestFeedback').innerText();
const invited=page=>page.locator('#guestDesignerInvite').count();
const model=page=>page.evaluate(()=>JSON.stringify(window.ACS.exportModel()));

(async()=>{
 const browser=await PW.launch();
 try{
  for(const size of L.SIZES){
   const {context,backend}=await L.guestContext(browser,size,ORIGIN);
   const {page,errors}=await L.openGuest(context,ORIGIN,'?guest=1');
   const at=what=>size.name+': '+what;
   // Nothing of a building, with the villa example on screen.
   await write(page,'مرحبا');
   await page.waitForFunction(()=>/لم تذكر نوع المبنى/.test(document.getElementById('guestFeedback').textContent));
   assert.equal(await invited(page),0,at('a greeting is not a building to sign up for'));
   assert.doesNotMatch(await said(page),/وصفك كما كتبته/);

   await L.showResidential(page);
   const before=await page.evaluate(()=>window.ACS.exportModel().meta.acs_apartment.street_edge);
   await write(page,'خلّ المدخل من الجنوب');
   await page.waitForFunction(()=>window.ACS.exportModel()?.meta?.acs_apartment?.street_edge==='S');
   assert.notEqual(before,'S');
   assert.equal(await invited(page),0,at('the change is made, not sold'));
   assert.equal(await page.locator('#guestConfirm').isVisible(),false,at('and asks nothing more'));
   if(process.env.SHOT)await page.screenshot({path:process.env.SHOT+'/change-'+size.name+'.png'});

   // A change this layout cannot make says what it can, and the drawing stays.
   const drawn=await model(page);
   await write(page,'أضف دور رابع');
   await page.waitForFunction(()=>/تعديل الفناء أو تحديد جهة المدخل/.test(document.getElementById('guestFeedback').textContent));
   assert.equal(await invited(page),0);
   assert.equal(await model(page),drawn,at('a refused change leaves the drawing'));
   if(process.env.SHOT)await page.screenshot({path:process.env.SHOT+'/refused-'+size.name+'.png'});
   // The bar grows with what it says; the view tools stand under it, never behind it.
   if(!size.hasTouch){const [bar,tools]=await page.evaluate(()=>['acsGuestBanner','camBar'].map(id=>{const r=document.getElementById(id).getBoundingClientRect();return [r.top,r.bottom];}));
    assert.ok(bar[1]<=tools[0],at(`the bar (to ${bar[1]}) lies over the view tools (from ${tools[0]})`));}
   // The dialog says the same before he writes.
   await page.evaluate(()=>window.ACS.setProjectPanelOpen(false));
   await L.press(page,size,'#guestTools');await L.press(page,size,'#guestReviseExisting');
   assert.match(await page.locator('#guestRevisionScope').innerText(),/الفناء.*جهة المدخل الرئيسي/);
   assert.equal(await page.locator('#guestRevisionText').getAttribute('aria-describedby'),'guestRevisionScope');
   if(process.env.SHOT)await page.screenshot({path:process.env.SHOT+'/dialog-'+size.name+'.png'});
   await L.press(page,size,'#guestCancelRevision');
   // Another building is still another building.
   // the questions panel says it needs an account and gives the way in (ui/brief-decisions.mjs).
   await write(page,'فيلا دورين مع مجلس');
   const way=page.locator('#guestClarifications a');await way.first().waitFor({state:'visible'});
   assert.match(await page.locator('#guestClarifications').innerText(),/تصميم هذا المبنى يحتاج حسابًا مجانيًا/);
   assert.equal(await page.locator('#guestConfirm').isVisible(),false);
   assert.equal(await model(page),drawn);
   assert.deepEqual(backend,[],at('no request left the device'));assert.deepEqual(errors,[]);
   await context.close();
   console.log('PASS guest change box '+size.name);
  }
 }finally{await browser.close();}
})().catch(error=>{console.error(error);process.exit(1);});
