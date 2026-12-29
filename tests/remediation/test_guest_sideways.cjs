'use strict';
// The visitor's page on a phone held sideways (audit 2026-12-25): the project's bar, the
// phone's own bar and the tools took more than half of a screen 320 to 430 px high, and the
// form showed one line. Sideways what floats is one row high (two where the tools stand under
// the bar), the form, the plan and the cards take the rest, and the building is drawn in what
// is left (styles/guest-workspace.css, ui/workspace-ui-wiring.js guestViewport).
const assert=require('node:assert/strict');
const PW=require('../../tools/pw_chromium.js');
const L=require('./lib_guest_browser.cjs');
const ORIGIN='https://acs-sideways.test';
const SCREENS=[['sideways-844',844,390],['sideways-667',667,375],['sideways-568',568,320],['sideways-932',932,430]];
const BRIEF='عمارة سكنية بعرض 20 م وعمق 25 م، أرضي وأول. شقتان في كل دور، وفي كل شقة ثلاث غرف نوم وصالة ومطبخ';
const ROOMS='غرفة معيشة 5×4 ومطبخ 4×3 وغرفة نوم 4×4';

const box=(page,selector)=>page.locator(selector).evaluate(e=>{const r=e.getBoundingClientRect();return {x:r.x,y:r.y,w:r.width,h:r.height,right:r.right,bottom:r.bottom,height:r.height};});
// What is really in view of an element: the middle and the two ends of it answer a finger there.
const reached=(page,selector)=>page.locator(selector).evaluate(e=>{const r=e.getBoundingClientRect();
 return [.12,.5,.88].every(f=>[.15,.85].every(g=>e.contains(document.elementFromPoint(r.left+r.width*f,r.top+r.height*g))));});
const bars=page=>page.evaluate(()=>['acsGuestBanner','camBar','panelToggle','mobileToolsToggle','guestTour','tip','info'].flatMap(id=>{
 const e=document.getElementById(id),r=e?.getBoundingClientRect(),c=e&&getComputedStyle(e);
 return !r?.height||c.display==='none'||c.visibility==='hidden'||c.opacity==='0'?[]:[{id,x:r.x,y:r.y,right:r.right,bottom:r.bottom}];}));
const cross=(a,b)=>a.x<b.right-1&&b.x<a.right-1&&a.y<b.bottom-1&&b.y<a.bottom-1;
// The rows of the building's part of the screen, as drawn: a row that is one colour from end
// to end and the bar's own colour is a blank strip over the building.
async function strips(page,left,right,from,to){
 const png=(await page.screenshot()).toString('base64');
 return page.evaluate(async([png,left,right,from,to])=>{
  const bytes=Uint8Array.from(atob(png),c=>c.charCodeAt(0)),bitmap=await createImageBitmap(new Blob([bytes],{type:'image/png'}));
  const canvas=new OffscreenCanvas(bitmap.width,bitmap.height),ctx=canvas.getContext('2d');ctx.drawImage(bitmap,0,0);
  const rows=[];
  for(let y=from;y<to;y+=4){
   const {data}=ctx.getImageData(left,y,right-left,1);let same=true;
   for(let i=4;i<data.length&&same;i+=4)same=Math.abs(data[i]-data[0])<2&&Math.abs(data[i+1]-data[1])<2&&Math.abs(data[i+2]-data[2])<2;
   if(same&&data[0]>240&&data[1]>240&&data[2]>235)rows.push(y);
  }
  return rows;
 },[png,left,right,from,to].map(v=>typeof v==='number'?Math.round(v):v));
}

(async()=>{
 const browser=await PW.launch();
 try{
  for(const [name,width,height] of SCREENS){
   const size={name,viewport:{width,height},isMobile:true,hasTouch:true},phone=width<=820;
   const {context,backend}=await L.guestContext(browser,size,ORIGIN);
   const {page,errors}=await L.openGuest(context,ORIGIN,'?guest=1');
   const snap=what=>process.env.SHOT?page.screenshot({path:process.env.SHOT+'/'+name+'-'+what+'.png'}):null;
   await page.waitForTimeout(700);

   // The building: what floats over it, and nothing over anything else.
   const floating=await bars(page);await snap('view');
   const lowest=Math.max(...floating.filter(b=>b.y<height/2).map(b=>b.bottom));
   assert.ok(lowest<=height*.34,`${name}: the bars end at ${Math.round(lowest)} of ${height}`);
   assert.deepEqual(floating.filter(b=>b.y>=height/2).map(b=>b.id),[],name+': nothing is left at the bottom');
   for(const [i,a] of floating.entries())for(const b of floating.slice(i+1))assert.ok(!cross(a,b),`${name}: ${a.id} and ${b.id} lie over each other`);
   for(const id of ['guestStart','guestPlan','guestViewToggle','guestTools',...phone?['panelToggle','mobileToolsToggle']:[]]){
    const at=await box(page,'#'+id);
    assert.ok(at.h>=43.5&&at.w>=43.5&&at.x>=0&&at.right<=width&&at.y>=0,`${name}: #${id} is whole and wide enough for a finger ${JSON.stringify(at)}`);
    assert.ok(await reached(page,'#'+id),name+': #'+id+' can be pressed');
    assert.ok(await page.locator('#'+id).evaluate(e=>e.scrollWidth<=e.clientWidth+1),name+': the words of #'+id+' are not cut');
   }
   if(!phone){const bar=await box(page,'#camBar');assert.ok(bar.h<=56,name+': the tools are one row: '+bar.h);}
   const free=phone?width:(await box(page,'#left')).x;
   assert.deepEqual(await strips(page,14,free-14,lowest+6,height-4),[],name+': no blank strip lies over the building');

   // The tools of a phone: all of them on one screen.
   if(phone){
    await L.press(page,size,'#mobileToolsToggle');await page.waitForTimeout(200);await snap('tools');
    const tiles=await page.locator('#camBar').evaluate(e=>[e.scrollHeight-e.clientHeight,e.getBoundingClientRect().bottom,[...e.querySelectorAll('button')].filter(b=>b.offsetHeight&&b.offsetHeight<44).length]);
    assert.ok(tiles[0]<=1&&tiles[1]<=height&&tiles[2]===0,name+': every tool is in view, tall enough for a finger '+tiles);
    await L.press(page,size,'#mobileToolsToggle');
   }

   // The form: more than one line of it, and most of the height.
   if(phone){await L.press(page,size,'#panelToggle');await page.waitForTimeout(350);}
   await page.locator('#acsTabMake').click();
   const panel=await box(page,'#left'),words=await box(page,'#descText');await snap('form');
   assert.ok(panel.h>=height*.7&&panel.bottom<=height+1&&panel.y>=0,`${name}: the form takes the height: ${Math.round(panel.h)} of ${height}`);
   assert.ok(words.h>=80&&await reached(page,'#descText'),name+': three lines of the description are in view: '+words.h);

   // What was understood: the way on is whole, and is not under the line below the form.
   await page.locator('#descText').fill(BRIEF);
   await page.locator('#genText').click();
   await page.locator('#guestConfirm').waitFor({state:'visible'});await page.waitForTimeout(300);await snap('confirm');
   for(const id of ['guestConfirmDraw','guestConfirmEdit'])assert.ok(await reached(page,'#'+id),name+': #'+id+' is whole in view');
   await page.locator('#guestConfirmDraw').click();
   await page.waitForFunction(()=>window.ACS.exportModel()?.meta?.acs_apartment?.source==='local_brief');
   if(phone)assert.equal(await page.locator('#left').evaluate(e=>e.classList.contains('open')),false,name+': the drawing is in view, not under the form');
   await page.waitForTimeout(1200);await snap('drawn');

   // The plan: the drawing has the height, and the way to keep it is in view.
   await L.press(page,size,'#guestPlan');await page.locator('#guestPlanDialog svg').waitFor();await page.waitForTimeout(250);await snap('plan');
   const drawing=await box(page,'#guestPlanViewport'),drawn=await box(page,'#guestPlanViewport svg');
   assert.ok(drawing.h>=height*.7&&drawn.h>=height*.6,`${name}: the plan is drawn ${Math.round(drawn.h)} high in ${Math.round(drawing.h)} of ${height}`);
   for(const id of ['guestPlanClose','guestPlanFloor','guestPlanDetails','guestPlanPicture'])assert.ok(await reached(page,'#'+id),name+': #'+id+' is in view beside the plan');
   // The words of a chosen room, its sizes among them, are read whole above the buttons: the grid took the
   // paragraph for one line high and gave the rest of it to the buttons below (third release's check, 26 Dec 2026).
   for(const [w,h] of name==='sideways-844'?[[width,height],[740,360]]:[[width,height]]){
    await page.setViewportSize({width:w,height:h});await page.waitForTimeout(150);
    const cut=await page.evaluate(async()=>{
     const keys=[...new Set([...document.querySelectorAll('#guestPlanViewport [data-room-key]')].map(e=>e.dataset.roomKey))],details=document.getElementById('guestPlanDetails'),bad=[];let longest=0;
     for(const key of keys){
      document.querySelector('#guestPlanViewport [data-room-key="'+CSS.escape(key)+'"]').dispatchEvent(new MouseEvent('click',{bubbles:true}));await new Promise(requestAnimationFrame);
      const words=document.createRange();words.selectNodeContents(details);const text=words.getBoundingClientRect(),own=details.getBoundingClientRect(),below=details.nextElementSibling.getBoundingClientRect();
      longest=Math.max(longest,text.height);if(text.bottom>own.bottom+1||text.bottom>below.top+1)bad.push(key+': '+Math.round(text.bottom)+' over '+Math.round(own.bottom)+' and '+Math.round(below.top));
     }
     return {rooms:keys.length,longest,bad};
    });
    assert.ok(cut.rooms>5&&cut.longest>30,name+': rooms of more than one line are measured '+JSON.stringify(cut));
    assert.deepEqual(cut.bad,[],`${name}: the words of a chosen room are whole above the buttons at ${w}x${h}`);
   }
   await snap('plan-room');await page.setViewportSize({width,height});await page.waitForTimeout(150);
   // What does not fit is scrolled beside the drawing, which stays where it is.
   await page.locator('#guestPlanDownload').evaluate(e=>e.scrollIntoView({block:'nearest'}));
   assert.ok(await reached(page,'#guestPlanDownload'),name+': the other ways to keep the plan are one short scroll away');
   assert.ok(Math.abs((await box(page,'#guestPlanViewport')).y-drawing.y)<=1,name+': the drawing stays in view');
   await page.locator('#guestPlanClose').scrollIntoViewIfNeeded();
   await L.press(page,size,'#guestPlanClose');

   // A room's card stands in the corner: the building stays the size it was, beside it.
   const spot=await L.roomPoint(page);assert.ok(spot,name+': a room is in view');
   await L.tapAt(page,size,spot.x,spot.y);await page.locator('#guestRoomCard').waitFor({state:'visible'});await page.waitForTimeout(300);await snap('card');
   const card=await box(page,'#guestRoomCard');
   assert.ok(card.y>=0&&card.bottom<=height&&(phone?card.w<=width*.48&&card.y>=lowest-1:card.x>=free),`${name}: the card leaves the building in view ${JSON.stringify(card)}`);
   assert.equal(await page.evaluate(()=>window.ACS.guestSqueeze(200,true)),1,name+': the picture is not pressed into the strip above the card');
   await L.press(page,size,'#guestRoomClose');

   // Words that name no building are answered with what can be changed in the one on screen, and a building the
   // device does not draw with the reason and the way on: both are read without a scroll.
   if(phone){await L.press(page,size,'#panelToggle');await page.waitForTimeout(350);}
   await page.locator('#acsTabMake').click();
   await page.locator('#descText').fill('مرحبا');await page.locator('#genText').click();
   await page.waitForFunction(()=>/يمكنك تعديل الفناء أو تحديد جهة المدخل/.test(document.getElementById('guestFeedback').textContent));await page.waitForTimeout(300);await snap('refused');
   // Said in the bar, whole and with its ways on: a phone's sheet, which covers the bar, closes (visitor check 2026-12-29).
   assert.equal(await page.locator('#guestWarning').isVisible(),true,name+': the reason is in the bar');
   const line=await page.locator('#guestFeedback').evaluate(e=>[e.textContent,e.scrollHeight-e.clientHeight]);
   assert.match(line[0],/يمكنك تعديل الفناء أو تحديد جهة المدخل/);assert.ok(line[1]<=1&&(await box(page,'#guestFeedback')).bottom<=height+1,`${name}: the whole reason is in view: ${line}`);
   for(const step of ['#guestWriteNew','#guestDesignerInvite'])assert.ok(await reached(page,step),name+': '+step+' is in view');
   if(phone){assert.equal(await page.evaluate(()=>document.getElementById('left').classList.contains('open')),false,name+': the sheet is closed');
    await L.press(page,size,'#panelToggle');await page.waitForTimeout(350);await page.locator('#acsTabMake').click();}
   await page.locator('#descText').fill(ROOMS);await page.locator('#genText').click();
   await page.waitForFunction(()=>/يرسم المولّد على جهازك العمائر السكنية والمستودعات فقط/.test(document.getElementById('guestFeedback').textContent));
   await page.locator('#guestDesignerInvite').waitFor({state:'visible'});await page.waitForTimeout(300);await snap('invited');
   assert.ok(await reached(page,'#guestDesignerInvite'),name+': the way on is in view');

   assert.deepEqual(errors,[],name+': no page error');
   assert.deepEqual(backend,[],name+': no backend request');
   await context.close();console.log('PASS guest sideways '+name);
  }
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exit(1);});
