'use strict';
// Tapping a room keeps the building on screen and shows a plain Arabic card:
// name, floor, area and dimensions (the same numbers as the floor plan). The
// engineering inspector opens only from «تفاصيل هندسية».
const assert=require('node:assert/strict');
const PW=require('../../tools/pw_chromium.js');
const L=require('./lib_guest_browser.cjs');
const ORIGIN='https://acs-guest-room.test';
async function run(){
 const browser=await PW.launch();let passed=0;
 try{
  for(const size of L.SIZES){
   const {context,backend}=await L.guestContext(browser,size,ORIGIN);
   // Drawn by software, the lit and furnished building takes seconds a frame on CI: starting the walk
   // passed the usual 30 s there (24 December). Nothing here measures speed.
   context.setDefaultTimeout(90000);
   const {page,errors}=await L.openGuest(context,ORIGIN);
   await L.showResidential(page);   // the residential building's rooms and storeys
   await L.press(page,size,'#guestViewToggle');
   await page.waitForFunction(()=>window.ACS.guestViewState().mode==='cutaway');
   const point=await L.roomPoint(page);assert.ok(point,size.name+': a room is under the pointer');
   const [,floorKey,roomId]=point.tag.split('|');
   const hit=await page.evaluate(async({x,y})=>{
    const {model,camera}=await import('/app/ui/workspace-ui-wiring.js');
    const {Raycaster,Vector2}=await import('three'),ray=new Raycaster();
    ray.setFromCamera(new Vector2(x/innerWidth*2-1,1-y/innerHeight*2),camera);
    return ray.intersectObject(model,true).find(h=>h.object.visible).point.toArray();
   },point);
   const before=await page.evaluate(()=>JSON.stringify(window.ACS.exportModel()));
   await L.tapAt(page,size,point.x,point.y);
   const card=page.locator('#guestRoomCard');
   await card.waitFor({state:'visible'});
   if(size.hasTouch)assert.ok(await page.evaluate(async point=>{
    const {camera}=await import('/app/ui/workspace-ui-wiring.js');
    const {Vector3}=await import('three');
    const y=(1-new Vector3().fromArray(point).project(camera).y)*innerHeight/2;
    return y>0&&y<document.getElementById('guestRoomCard').getBoundingClientRect().top;
   },hit),'the tapped room stays visible above its card');

   // The building stays: no full-screen inspector, the canvas keeps most of the screen.
   assert.equal(await page.locator('#acsWorkspace').isVisible(),false,size.name+': the inspector does not cover the building');
   const view=await page.evaluate(()=>{
    const c=document.getElementById('guestRoomCard').getBoundingClientRect(),canvas=document.querySelector('#app canvas');
    let free=0,total=0;
    for(let y=8;y<innerHeight;y+=16)for(let x=8;x<innerWidth;x+=16){total++;if(document.elementFromPoint(x,y)===canvas)free++;}
    return {cardShare:c.width*c.height/(innerWidth*innerHeight),canvasShare:free/total,highlights:0};
   });
   assert.ok(view.cardShare<=0.4,size.name+': the card covers at most 40% of the screen '+view.cardShare.toFixed(2));
   assert.ok(view.canvasShare>=0.4,size.name+': at least 40% of the screen still shows the 3D view '+view.canvasShare.toFixed(2));

   // Plain Arabic facts for the tapped room.
   const facts=await page.evaluate(({floorKey,roomId})=>{
    const model=window.ACS.exportModel(),index=Number(floorKey.slice(1));
    const level=model.levels.find(l=>l.index===index),room=model.floors[level.template].rooms.find(r=>r.id===roomId);
    const t=id=>document.getElementById(id).textContent.trim();
    return {roomName:room.name,name:t('guestRoomName'),where:t('guestRoomWhere'),area:t('guestRoomArea'),size:t('guestRoomSize'),text:document.getElementById('guestRoomCard').innerText};
   },{floorKey,roomId});
   assert.equal(facts.name,facts.roomName,size.name+': card names the tapped room');
   assert.match(facts.where,/الدور|السطح/,size.name+': card names the floor');
   assert.match(facts.area,/^[\d.,]+ م²$/,size.name+': area in m²');
   assert.match(facts.size,/^[\d.,]+ × [\d.,]+ م$/,size.name+': width × depth in metres');
   assert.doesNotMatch(facts.text,/[A-Za-z_]{3,}/,size.name+': no engineering identifiers or English labels on the card');
   assert.equal(await page.locator('#guestRoomClose').getAttribute('aria-label'),'إغلاق بطاقة الغرفة');
   for(const id of ['guestRoomClose','guestRoomPlan','guestRoomDetails']){
    const box=await page.locator('#'+id).boundingBox();assert.ok(box.width>=44&&box.height>=44,size.name+': 44px target '+id);
   }
   assert.match(await page.locator('#acsLiveRegion').textContent(),new RegExp(facts.name),size.name+': selection is announced in Arabic');

   const colours=card.locator('button[data-hex]');
   assert.equal(await colours.count(),30);
   assert.equal(new Set(await colours.evaluateAll(list=>list.map(b=>b.dataset.hex))).size,30);
   assert.ok(await colours.evaluateAll(list=>list.every(b=>b.getAttribute('aria-label'))));
   assert.equal(await card.locator('input[aria-label="رمز اللون السداسي"]').count(),1);
   // The plan opens on the same room and agrees on its numbers.
   await L.press(page,size,'#guestRoomPlan');
   await page.locator('#guestPlanDialog').waitFor({state:'visible'});
   const plan=await page.locator('#guestPlanDetails').textContent();
   assert.ok(plan.includes(facts.size)&&plan.includes(facts.area),size.name+': plan and card agree: '+plan);
   const choices=(await page.locator('#guestPlanRoom option').allTextContents()).slice(1);
   assert.ok(choices.length>1);
   // The room at the far corner is outside the phone's scrollport if zoom
   // simply increases image width. Test both zoom and a subsequent menu pick.
   const ordered=await page.locator('#guestPlanViewport [data-room-key]').evaluateAll(nodes=>nodes.map(node=>{
    const b=node.getBoundingClientRect();
    return {id:node.dataset.roomKey,position:b.left+b.top};
   }).sort((a,b)=>a.position-b.position));
   const centreVisible=()=>page.evaluate(()=>{
    const vp=document.getElementById('guestPlanViewport'),bounds=vp.getBoundingClientRect();
    const key=document.getElementById('guestPlanRoom').value;
    const room=[...vp.querySelectorAll('[data-room-key]')].find(node=>node.dataset.roomKey===key);
    const box=room.getBoundingClientRect(),cx=box.left+box.width/2,cy=box.top+box.height/2;
    return cx>=bounds.left&&cx<=bounds.right&&cy>=bounds.top&&cy<=bounds.bottom;
   });
   await page.selectOption('#guestPlanRoom',ordered.at(-1).id);
   await L.press(page,size,'#guestPlanZoom');
   assert.ok(await centreVisible(),size.name+': zoom keeps selected room in view');
   await page.selectOption('#guestPlanRoom',ordered[0].id);
   assert.ok(await centreVisible(),size.name+': selecting another room moves the zoomed drawing');
   await page.selectOption('#guestPlanFloor',{index:1});
   assert.equal(await page.getAttribute('#guestPlanZoom','aria-pressed'),'false','another floor starts fitted');
   await L.press(page,size,'#guestPlanClose');

   // The engineering inspector is one explicit step away.
   await L.press(page,size,'#guestRoomDetails');
   await page.locator('#acsWorkspace').waitFor({state:'visible'});
   assert.equal(await card.isVisible(),false);
   // An inspector with working side panels but a blank centre is a broken journey.
   const host=page.locator('#wsViewHost'), sheet=host.locator('svg');
   await sheet.waitFor({state:'visible'});
   assert.equal(await host.getAttribute('data-revision'),await page.locator('#wsRev').textContent());
   assert.equal(await sheet.getAttribute('data-level-index'),floorKey.slice(1));
   assert.equal(await sheet.locator('.inspection-selected').count(),1);
   assert.deepEqual((await host.locator('select option').allTextContents()).slice(1),choices,
     'the inspector preserves plan numbers and apartment labels');
   const detail=await host.innerText();
   for(const text of [facts.name,facts.area,facts.size])assert.ok(detail.includes(text),text);
   const areaNote=await page.locator('#wsInsp [data-area-basis]').textContent();
   assert.ok(areaNote.includes('محاور الجدران')&&areaNote.includes('الصافي بين أوجه الجدران'));
   assert.ok(areaNote.includes(facts.area)&&areaNote.includes(facts.size),'inspector retains the card basis alongside its model rectangle');
   const box=await sheet.getAttribute('viewBox');
   await L.press(page,size,'#wsViewHost button[aria-pressed]');
   assert.notEqual(await sheet.getAttribute('viewBox'),box);
   assert.equal(await page.evaluate(()=>JSON.stringify(window.ACS.exportModel())),before,'viewing a sheet changes no template');
   await L.press(page,size,'#guestReturnToModel');
   await page.locator('#acsWorkspace').waitFor({state:'hidden'});

   // Closing and replacing the model retire the card and its colour handlers.
   await L.tapAt(page,size,point.x,point.y);await card.waitFor({state:'visible'});
   await page.keyboard.press('Escape');await card.waitFor({state:'hidden'});
   await L.tapAt(page,size,point.x,point.y);await card.waitFor({state:'visible'});
   assert.ok(await page.locator('#guestRoomColours input[type=color]').count()===1,size.name+': colour actions live on the card');
   // FM-18: a preset view or a walk takes the camera off the room, and the card goes with it.
   // On a phone the views are in the «أدوات العرض» sheet, which only hid the card while open.
   const viewSheet=async()=>{if(size.hasTouch){await page.locator('#mobileToolsToggle').tap();await page.locator('#camBar.mobile-open').waitFor();}};
   await viewSheet();
   await L.press(page,size,'#camBar button[data-view="bird"]');
   await page.waitForFunction(()=>window.ACS.guestViewState().mode==='aerial');
   assert.equal(await card.isVisible(),false,size.name+': a preset view closes the room card');
   await L.press(page,size,'#guestViewToggle');
   await page.waitForFunction(()=>window.ACS.guestViewState().mode==='cutaway');
   const again=await L.roomPoint(page);assert.ok(again,size.name+': a room is under the pointer again');
   await L.tapAt(page,size,again.x,again.y);await card.waitFor({state:'visible'});
   await viewSheet();
   await L.press(page,size,'#camBar button[data-view="walk"]');
   await page.waitForFunction(()=>document.getElementById('walkHUD').classList.contains('on'));
   assert.equal(await card.isVisible(),false,size.name+': a walk closes the room card');
   assert.equal(await page.locator('#guestRoomColours').evaluate(el=>el.childElementCount),0,size.name+': its colour handlers go too');
   await L.press(page,size,'#wExit');
   await page.waitForFunction(()=>!document.getElementById('walkHUD').classList.contains('on'));
   await L.press(page,size,'#guestViewToggle');
   await page.waitForFunction(()=>window.ACS.guestViewState().mode==='cutaway');
   const last=await L.roomPoint(page);assert.ok(last,size.name+': a room is under the pointer after the walk');
   await L.tapAt(page,size,last.x,last.y);await card.waitFor({state:'visible'});
   await page.evaluate(()=>window.ACS.guestWorkspace.sample('warehouse'));
   await page.waitForFunction(()=>window.ACS.exportModel().site.w===120);
   assert.equal(await page.evaluate(async()=>{
    const {model}=await import('/app/ui/workspace-ui-wiring.js');
    return !!model.parent.getObjectByName('ACS_SELECTION_HIGHLIGHT');
   }),false,'a different project never inherits the room highlight');
   assert.equal(await card.isVisible(),false,size.name+': a new model retires the card');
   assert.equal(await page.locator('#guestRoomColours').evaluate(el=>el.childElementCount),0);
   assert.notEqual(await page.evaluate(()=>JSON.stringify(window.ACS.exportModel())),before);
   assert.deepEqual(errors,[]);assert.deepEqual(backend,[]);
   passed++;console.log('GUEST ROOM CARD '+size.name+': ok');
   await context.close();
  }
 }finally{await browser.close();}
 assert.equal(passed,2);console.log('PASS test_guest_room_card (393x852 + 1440x900)');
}
run().catch(error=>{console.error(error);process.exit(1);});
