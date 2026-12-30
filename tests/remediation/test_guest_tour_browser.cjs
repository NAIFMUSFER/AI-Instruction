'use strict';
// The visitor's tour of the rooms (owner 2026-12-05, after the reference video), in a real
// browser served like production (real CSP, every backend request aborted), on a phone and on a
// desktop:
//  - outside, the line of room names is not shown; «كشف الدور» and the inside of a room show it,
//    with the storey beside the names;
//  - a name stands the view inside that room; the storey list takes the view to the storey chosen:
//    inside a room into the same room there, else that storey's view (launch test round 3, L3-19:
//    the old room stayed on screen), and in the storey views the storey shown;
//  - circulation (stairs, lift, corridors) is not offered; an apartment building's rooms follow
//    the name of their dwelling, the way in first;
//  - the line sits above the phone's dock and under the building, and leaves for a walk;
//  - a warehouse's zones are entered too, not only its first rack aisle;
//  - each room is seen across, never at its floor (a balcony along its length), and a dining
//    table's edge a step in front is stepped around; the entrance porch is seen as it is
//    approached, from outside facing its door (round 3, L3-20: it was a planter close up);
//  - «ليلاً» shows the room by lamplight and moves nothing; pressed again, the day comes back as
//    it was; it lasts through a walk and outside, where the menu turns it off and on (round 3,
//    L3-20: it went off on the way out, and there was no night outside);
//  - «مسقط علوي» looks down into one storey cut under its ceiling, with the line to choose another
//    (round 3, L3-10: it showed only the white roof);
//  - «جولة تلقائية» turns round the whole building, every corner of it in the picture (round 3,
//    L3-11: it flew along the roof parapet), and another view ends it;
//  - round 5: «مسقط علوي» shows the sheets' north, «ش» and its arrow, under the banner and clear
//    of every control, pointing where the plan's top (-z) is on the screen and turning with the
//    camera; the views across show none.
const assert=require('node:assert/strict');
const PW=require('../../tools/pw_chromium.js');
const G=require('./lib_guest_browser.cjs');
const ORIGIN='https://acs-guest-tour.test';
const SHOTS=process.env.ACS_R5_SHOTS||null;
// Round 5: the north marker as drawn, and where the plan's north is on the screen by the camera.
const northNow=page=>page.evaluate(async()=>{
 const {camera,orbit}=await import('/app/ui/workspace-ui-wiring.js');const {Vector3}=await import('three');
 camera.updateMatrixWorld();const a=orbit.target.clone().project(camera),b=orbit.target.clone().add(new Vector3(0,0,-1)).project(camera);
 const m=document.querySelector('#app .acs-north-marker'),r=m&&!m.hidden?m.getBoundingClientRect():null,letter=m?.querySelector('text');
 const banner=document.getElementById('acsGuestBanner').getBoundingClientRect(),canvas=document.querySelector('#app canvas');
 return {state:window.ACS.guestNorth(),want:Math.atan2((b.x-a.x)*camera.aspect,b.y-a.y)*180/Math.PI,
  box:r&&{left:Math.round(r.left),top:Math.round(r.top),width:Math.round(r.width),bannerBottom:Math.round(banner.bottom),
   clear:[[.5,.5],[.15,.5],[.85,.5],[.5,.15],[.5,.85]].every(([fx,fy])=>document.elementFromPoint(r.left+r.width*fx,r.top+r.height*fy)===canvas),
   letter:letter.textContent,letterPx:Math.round(letter.getBoundingClientRect().height)},
  azimuth:Math.atan2(camera.position.x-orbit.target.x,camera.position.z-orbit.target.z)};
});
const sameTurn=(a,b)=>Math.abs(((a-b+540)%360)-180)<=2;
// The mean brightness (0-255) of what the screen shows of an element.
const meanLight=async(page,locator)=>page.evaluate(async bytes=>{
  const bitmap=await createImageBitmap(new Blob([new Uint8Array(bytes)],{type:'image/png'})),canvas=new OffscreenCanvas(bitmap.width,bitmap.height),g=canvas.getContext('2d');
  g.drawImage(bitmap,0,0);const d=g.getImageData(0,0,canvas.width,canvas.height).data;let sum=0,n=0;for(let i=0;i<d.length;i+=32){sum+=(d[i]+d[i+1]+d[i+2])/3;n++;}return sum/n;},[...await locator.screenshot()]);
// What the scene shows once a change has been drawn.
async function lightAfter(page,change){
 const before=await page.evaluate(()=>window.ACS.guestRenderStats().draws);
 await change();
 await page.waitForFunction(d=>window.ACS.guestRenderStats().draws>d,before);
 await page.waitForTimeout(800);
 return meanLight(page,page.locator('#app canvas'));
}

const bar=page=>page.evaluate(()=>{
 const nav=document.getElementById('guestTour'),select=document.getElementById('guestTourFloor');
 const box=nav?.getBoundingClientRect(),dock=document.getElementById('panelToggle')?.getBoundingClientRect();
 const banner=document.getElementById('acsGuestBanner')?.getBoundingClientRect();
 const rooms=document.getElementById('guestTourRooms');
 const first=rooms.querySelector('button')?.getBoundingClientRect(),line=rooms.getBoundingClientRect();
 return {exists:!!nav,shown:!!nav&&!nav.hidden&&box.height>0,floors:[...select.options].map(o=>[o.value,o.textContent]),
  floor:select.value,floorShown:!select.closest('label').hidden,
  rooms:[...rooms.querySelectorAll('button')].map(b=>({id:b.dataset.room,text:b.textContent,pressed:b.getAttribute('aria-pressed')})),
  units:[...rooms.querySelectorAll('.guest-tour-unit')].map(n=>n.textContent),
  first:rooms.firstElementChild?.textContent||'',firstInView:!!first&&first.width>0&&first.left>=line.left-1&&first.right<=line.right+1,
  box:box&&{top:box.top,bottom:box.bottom,left:box.left,right:box.right},dockTop:dock?.height?dock.top:null,bannerBottom:banner?.bottom??0,
  width:innerWidth,height:innerHeight,pageWide:document.documentElement.scrollWidth>innerWidth+1,
  view:window.ACS.guestViewState()};
});

async function run(browser,size){
 const {context,backend}=await G.guestContext(browser,size,ORIGIN);
 context.setDefaultTimeout(90000);
 const {page,errors}=await G.openGuest(context,ORIGIN,'?guest=1');
 await G.showResidential(page);   // the residential building's storeys and rooms
 await page.waitForFunction(()=>window.ACS.guestTour&&window.ACS.exportModel?.());
 const model=await page.evaluate(()=>{
  const b=window.ACS.exportModel();
  return {levels:b.levels.map(l=>({index:l.index,kind:l.kind||null,template:l.template})),
   rooms:Object.fromEntries(Object.entries(b.floors).map(([t,f])=>[t,f.rooms.map(r=>({id:r.id,role:r.role,unit:r.unit_id||null}))]))};
 });
 const roleOf=Object.fromEntries(Object.values(model.rooms).flat().map(r=>[r.id,r.role]));

 // outside: no line
 let now=await bar(page);
 assert.ok(now.exists,`${size.name}: the tour is installed`);
 assert.equal(now.shown,false,`${size.name}: the line is not shown outside`);

 // the storey view: the line, the storeys beside it, the ground storey's rooms
 await page.evaluate(()=>window.ACS.guestView('cutaway','F0'));
 now=await bar(page);
 const storeys=model.levels.filter(l=>l.kind!=='roof').map(l=>'F'+l.index);
 assert.ok(now.shown,`${size.name}: «كشف الدور» shows the line`);
 assert.deepEqual(now.floors.map(f=>f[0]),storeys,`${size.name}: every storey with rooms, lowest first, no roof`);
 assert.equal(now.floors[0][1],'الدور الأرضي');
 assert.ok(now.floorShown&&now.floor==='F0',`${size.name}: the storey shown is chosen: ${now.floor}`);
 const overflow = await page.evaluate(() => {
   const list = document.getElementById('guestTourRooms');
   return list.scrollWidth - list.clientWidth;
 });
 const more = page.locator('#guestTourMore');
 if (overflow > 1) {
   assert.equal(await more.isVisible(),true);
   assert.equal(await more.getAttribute('aria-label'),'عرض المزيد من الغرف');
   await more.focus();
   await page.keyboard.press('Enter');
   await page.waitForFunction(()=>Math.abs(document.getElementById('guestTourRooms').scrollLeft)>1);
   assert.equal((await bar(page)).view.mode,'cutaway');
   await page.evaluate(()=>{ const list=document.getElementById('guestTourRooms'); list.scrollLeft=-list.scrollWidth; });
   await page.waitForFunction(()=>document.getElementById('guestTourMore').getAttribute('aria-label')==='العودة إلى أول الغرف');
   await more.click();
   await page.waitForFunction(()=>Math.abs(document.getElementById('guestTourRooms').scrollLeft)<2);
 } else assert.equal(await more.isVisible(),false);
 const ground=model.rooms[model.levels.find(l=>l.index===0).template];
 const passage=new Set(ground.filter(r=>/^(stairs|elevator|corridor)$/.test(r.role)).map(r=>r.id));
 assert.ok(passage.size>=2,`${size.name}: the example has stairs, a lift and corridors to leave out`);
 assert.ok(now.rooms.length>=10&&now.rooms.every(r=>!passage.has(r.id)&&r.text.trim()&&!/[A-Za-z_]/.test(r.text)),
  `${size.name}: the rooms are named in Arabic, circulation is not offered: ${JSON.stringify(now.rooms.map(r=>r.text))}`);
 assert.ok(now.rooms.every(r=>r.pressed==='false'),`${size.name}: in the storey view no room is the current one`);
 assert.equal(now.first,'بهو المدخل',`${size.name}: the way in comes first`);
 assert.equal(now.units.length,2,`${size.name}: the two dwellings are named: ${now.units}`);
 assert.ok(now.units.every(u=>/^الشقة /.test(u)));
 assert.equal(now.pageWide,false,`${size.name}: the page does not scroll sideways`);
 assert.ok(now.box.left>=0&&now.box.right<=now.width&&now.box.top>now.bannerBottom,`${size.name}: the line is on screen under the bar: ${JSON.stringify(now.box)}`);
 if(now.dockTop!=null)assert.ok(now.box.bottom<=now.dockTop,`${size.name}: the line sits above the dock (${now.box.bottom} <= ${now.dockTop})`);

 // every room of the two lower storeys, with the show furnished: seen across, never at its floor
 await page.waitForFunction(()=>{const s=window.ACS.stagingState?.();return s&&s.ready&&!s.pending;});
 const looks=await page.evaluate(()=>{
  const out=[];
  for(const key of ['F0','F1']){
   window.ACS.guestView('cutaway',key);
   for(const b of [...document.querySelectorAll('#guestTourRooms [data-room]')]){
    const ok=window.ACS.guestView('interior',key,b.dataset.room),v=window.ACS.guestViewState();
    out.push({key,id:b.dataset.room,ok,source:v.focusSource,drop:v.cameraY-v.targetY,across:v.lookAcross,clear:v.focusClear});
   }
  }
  window.ACS.guestView('cutaway','F0');
  return out;
 });
 assert.ok(looks.length>=20&&looks.every(l=>l.ok!==false&&l.source===l.key+'|'+l.id),`${size.name}: every room offered is entered: ${JSON.stringify(looks.filter(l=>l.ok===false||l.source!==l.key+'|'+l.id))}`);
 const steep=looks.filter(l=>!(l.across>0)||l.drop/l.across>.8);
 assert.deepEqual(steep.map(l=>l.id),[],`${size.name}: no room is seen at its floor: ${JSON.stringify(steep)}`);
 const shallow=looks.filter(l=>/^(balcony|porch)$/.test(roleOf[l.id]));
 assert.ok(shallow.length>=2&&shallow.every(l=>l.across>=1.5),`${size.name}: a balcony or a porch is seen along its length: ${JSON.stringify(shallow)}`);
 const dining=looks.filter(l=>l.key==='F0'&&roleOf[l.id]==='dining');
 assert.ok(dining.length>=2&&dining.every(l=>l.clear>=1),`${size.name}: the dining table is not a step in front of the eye: ${JSON.stringify(dining)}`);
 // the entrance porch is seen as it is approached: from outside, beyond its open side, facing its
 // door into the building, nothing in the way (it was a planter close up, from a step inside it)
 const porch=await page.evaluate(async()=>{
  const {camera,orbit}=await import('/app/ui/workspace-ui-wiring.js');
  const b=window.ACS.exportModel(),room=b.floors[b.levels.find(l=>l.index===0).template].rooms.find(r=>r.role==='porch');
  const ok=window.ACS.guestView('interior','F0',room.id),v=window.ACS.guestViewState();
  const [x,z,w,d]=room.rect,door=room.doors[0];
  const at={N:[x+door.offset,z],S:[x+door.offset,z+d],W:[x,z+door.offset],E:[x+w,z+door.offset]}[door.edge];
  const seen={ok,id:room.id,rect:room.rect,edge:door.edge,door:at,eye:[camera.position.x,camera.position.z],target:[orbit.target.x,orbit.target.z],clear:v.focusClear,source:v.focusSource};
  window.ACS.guestView('cutaway','F0');
  return seen;
 });
 {
  const [x,z,w,d]=porch.rect,out={N:[0,1],S:[0,-1],W:[1,0],E:[-1,0]}[porch.edge],across=/[NS]/.test(porch.edge)?d:w;
  const beyond=(porch.eye[0]-porch.door[0])*out[0]+(porch.eye[1]-porch.door[1])*out[1];
  const inside=porch.eye[0]>=x&&porch.eye[0]<=x+w&&porch.eye[1]>=z&&porch.eye[1]<=z+d;
  assert.ok(porch.ok!==false&&porch.source==='F0|'+porch.id,`${size.name}: the porch is offered and entered: ${JSON.stringify(porch)}`);
  assert.ok(!inside&&beyond>=across+2,`${size.name}: the porch is seen from outside, beyond its open side: ${JSON.stringify(porch)}`);
  assert.ok(Math.hypot(porch.target[0]-porch.door[0],porch.target[1]-porch.door[1])<.3,`${size.name}: facing its door: ${JSON.stringify(porch)}`);
  assert.ok(porch.clear>=3,`${size.name}: nothing stands between the eye and the door: ${JSON.stringify(porch)}`);
 }

 // a name: inside that room
 const living=now.rooms.find(r=>/living/.test(r.id));
 assert.ok(living,`${size.name}: a living room is offered`);
 await G.press(page,size,`#guestTourRooms [data-room="${living.id}"]`);
 now=await bar(page);
 assert.equal(now.view.mode,'interior');
 assert.equal(now.view.focusSource,'F0|'+living.id,`${size.name}: the view stands in the room named`);
 assert.ok(now.shown,`${size.name}: inside a room the line stays`);
 assert.deepEqual(now.rooms.filter(r=>r.pressed==='true').map(r=>r.id),[living.id],`${size.name}: the room is marked as the current one`);

 // another storey from inside: the view goes with it, into the same room on that storey
 await page.locator('#guestTourFloor').selectOption('F1');
 now=await bar(page);
 assert.equal(now.floor,'F1');
 assert.equal(now.view.mode,'interior');
 assert.equal(now.view.focusSource,'F1|'+living.id,`${size.name}: choosing a storey takes the view into the same room there`);
 assert.ok(now.view.cameraY>2.5,`${size.name}: the eye is on the first storey: ${now.view.cameraY}`);
 assert.ok(now.rooms.length>=10,`${size.name}: the first storey's names`);
 assert.deepEqual(now.rooms.filter(r=>r.pressed==='true').map(r=>r.id),[living.id],`${size.name}: that room is the current one`);
 // a room the storey chosen has not (the porch): that storey, seen from the side
 await page.locator('#guestTourFloor').selectOption('F0');
 assert.equal((await bar(page)).view.focusSource,'F0|'+living.id,`${size.name}: and back down`);
 const porchStop=(await bar(page)).rooms.find(r=>roleOf[r.id]==='porch');
 assert.ok(porchStop&&!model.rooms[model.levels.find(l=>l.index===1).template].some(r=>r.id===porchStop.id),`${size.name}: the porch is on the ground storey only`);
 await G.press(page,size,`#guestTourRooms [data-room="${porchStop.id}"]`);
 await page.locator('#guestTourFloor').selectOption('F1');
 now=await bar(page);
 assert.equal(now.view.mode,'cutaway');assert.equal(now.view.floorKey,'F1',`${size.name}: from a room the first storey has not, the first storey's view`);
 assert.ok(now.rooms.length>=10&&now.rooms.every(r=>r.pressed==='false'),`${size.name}: the first storey's names, none current`);
 const upper=now.rooms.find(r=>/bed/.test(r.id))||now.rooms[1];
 await G.press(page,size,`#guestTourRooms [data-room="${upper.id}"]`);
 now=await bar(page);
 assert.equal(now.view.focusSource,'F1|'+upper.id,`${size.name}: a room of the first storey`);
 assert.ok(now.view.cameraY>2.5,`${size.name}: the eye is on the first storey: ${now.view.cameraY}`);

 // «ليلاً»: the room by lamplight, nothing moved; again: the day as it was
 const night=page.locator('#guestTourNight');
 assert.ok(await night.isVisible(),`${size.name}: «ليلاً» is on the line`);
 assert.equal(await night.getAttribute('aria-pressed'),'false');
 const day=await lightAfter(page,()=>page.evaluate(()=>window.ACS.requestGuestRender()));
 const dark=await lightAfter(page,()=>G.press(page,size,'#guestTourNight'));
 now=await bar(page);
 assert.equal(await night.getAttribute('aria-pressed'),'true');
 assert.equal(now.view.night,true);
 assert.equal(now.view.focusSource,'F1|'+upper.id,`${size.name}: the night moves nothing`);
 assert.ok(dark<day*.8,`${size.name}: the room is darker by night: ${dark.toFixed(1)} < ${day.toFixed(1)}`);
 const back=await lightAfter(page,()=>G.press(page,size,'#guestTourNight'));
 assert.equal(await night.getAttribute('aria-pressed'),'false');
 assert.ok(Math.abs(back-day)<day*.12,`${size.name}: the day comes back as it was: ${back.toFixed(1)} ~ ${day.toFixed(1)}`);
 await G.press(page,size,'#guestTourNight');
 assert.equal((await bar(page)).view.night,true);

 // in the storey view, another storey shows that storey; its names from their first
 await page.evaluate(()=>window.ACS.guestView('cutaway','F0'));
 assert.ok((await bar(page)).firstInView,`${size.name}: the ground storey's names from their first, wherever the first storey's were scrolled`);
 await page.locator('#guestTourFloor').selectOption('F2');
 now=await bar(page);
 assert.equal(now.view.mode,'cutaway');assert.equal(now.view.floorKey,'F2',`${size.name}: the storey view follows the list`);

 // a walk takes the screen; the line comes back after it
 await page.evaluate(()=>window.ACS.guestView('interior','F0',document.querySelector('#guestTourRooms [data-room]')?.dataset.room));
 await page.evaluate(()=>window.ACS.startWalk());
 await page.waitForFunction(()=>window.ACS.walking());
 assert.equal((await bar(page)).shown,false,`${size.name}: no line during a walk`);
 await page.evaluate(()=>window.ACS.guestView('cutaway','F0'));
 now=await bar(page);
 assert.equal(now.shown,true,`${size.name}: the line is back after the walk`);
 assert.ok(now.view.night&&await night.getAttribute('aria-pressed')==='true',`${size.name}: the night lasts through a walk`);
 assert.equal(now.rooms[0]?.text,'بهو المدخل',`${size.name}: another storey's names from their first`);
 assert.ok(now.firstInView,`${size.name}: the first name is in view`);

 // outside again: no line; the night lasts, the building by night, and the menu turns it off
 // and on there
 const nightOut=await lightAfter(page,()=>page.evaluate(()=>window.ACS.guestView('exterior')));
 now=await bar(page);
 assert.equal(now.shown,false,`${size.name}: the line leaves with the exterior view`);
 assert.equal(now.view.night,true,`${size.name}: «ليلاً» lasts outside`);
 await G.press(page,size,'#guestTools');
 const menuNight=page.locator('#guestNight');
 assert.ok(await menuNight.isVisible(),`${size.name}: outside, the menu offers «ليلاً»`);
 assert.equal(await menuNight.getAttribute('aria-pressed'),'true');
 const dayOut=await lightAfter(page,()=>G.press(page,size,'#guestNight'));
 assert.equal((await bar(page)).view.night,false,`${size.name}: the menu brings the day back`);
 assert.equal(await menuNight.getAttribute('aria-pressed'),'false');
 assert.ok(nightOut<dayOut*.75,`${size.name}: the building by night is darker than by day: ${nightOut.toFixed(1)} < ${dayOut.toFixed(1)}`);
 await G.press(page,size,'#guestTools');
 await G.press(page,size,'#guestNight');
 assert.equal((await bar(page)).view.night,true,`${size.name}: and the night again, from outside`);

 // «مسقط علوي»: the ground storey from straight above, cut under its ceiling, and the line under
 // it to choose another storey
 const cam=async name=>{
  const tools=page.locator('#mobileToolsToggle');
  if(!await page.locator(`#camBar [data-view="${name}"]`).isVisible())await G.press(page,size,'#mobileToolsToggle');
  await G.press(page,size,`#camBar [data-view="${name}"]`);
  if(await tools.isVisible()&&await tools.getAttribute('aria-expanded')==='true')await G.press(page,size,'#mobileToolsToggle');
 };
 const drawn=()=>page.evaluate(async()=>{
  const {registry,camera,orbit,floorSel}=await import('/app/ui/workspace-ui-wiring.js');
  const floors=new Set(),arriving=new Set();let ceilings=0;
  for(const layer of Object.values(registry))for(const m of layer.meshes){
   // The last steps of the stair that comes up to a storey are shown with it, as a floor plan shows them.
   if(!m.visible)continue;if(m.userData.arrives)arriving.add(m.userData.arrives);if(m.userData.arrives!==floorSel)floors.add(m.userData.floor);if(/^FLOOR\|[^|]+\|[^|]+\|ceil\d*$/.test(m.name))ceilings++;
  }
  return {floors:[...floors].sort(),arriving:[...arriving],ceilings,down:(camera.position.y-orbit.target.y)/camera.position.distanceTo(orbit.target),
   toggle:document.getElementById('guestViewToggle').textContent};
 });
 await cam('top');
 now=await bar(page);let top=await drawn();
 assert.equal(now.view.mode,'top');
 assert.equal(now.view.floorKey,'F0',`${size.name}: «مسقط علوي» shows the ground storey`);
 assert.deepEqual(top.floors,['F0'],`${size.name}: no storey above it and no roof: ${top.floors}`);
 assert.equal(top.ceilings,0,`${size.name}: cut under its ceiling`);
 assert.ok(top.down>.999,`${size.name}: seen from straight above: ${top.down}`);
 assert.ok(now.shown&&now.floorShown&&now.floor==='F0'&&now.rooms.length>=10,`${size.name}: the line under it names the storey and its rooms`);
 assert.equal(top.toggle,'الواجهة',`${size.name}: «الواجهة» goes back to the whole building`);
 await page.locator('#guestTourFloor').selectOption('F1');
 now=await bar(page);top=await drawn();
 assert.equal(now.view.mode,'top');assert.equal(now.view.floorKey,'F1',`${size.name}: another storey from above`);
 assert.deepEqual(top.floors,['F1'],`${size.name}: that storey alone: ${top.floors}`);
 assert.ok(top.arriving.includes('F1'),`${size.name}: with the last steps of the stair that comes up to it`);

 // Round 5: from above, the sheets' north: «ش» and its arrow, in the top left corner under the
 // banner, clear of every control, pointing where the plan's top is on the screen.
 await page.waitForFunction(()=>window.ACS.guestNorth().shown,null,{timeout:10000});
 let north=await northNow(page);
 assert.ok(north.box&&north.box.letter==='ش'&&north.box.width===64,`${size.name}: «مسقط علوي» shows «ش» and its arrow: ${JSON.stringify(north)}`);
 assert.ok(north.box.left<=12&&north.box.top>=north.box.bannerBottom,`${size.name}: in the top left corner, under the banner: ${JSON.stringify(north.box)}`);
 assert.ok(north.box.clear,`${size.name}: no control covers it: ${JSON.stringify(north.box)}`);
 assert.ok(north.box.letterPx>=11,`${size.name}: «ش» readable: ${north.box.letterPx} px`);
 assert.ok(sameTurn(north.state.angle,north.want),`${size.name}: the arrow points where the plan's north is on the screen: ${north.state.angle} vs ${north.want.toFixed(1)}`);
 if(SHOTS){require('node:fs').mkdirSync(SHOTS,{recursive:true});await page.screenshot({path:require('node:path').join(SHOTS,'visitor-top-'+size.name+'.png')});}
 // An orbit over the plan turns it with the camera.
 {
  const W=size.viewport.width,H=size.viewport.height,y=Math.round(H*.55),x=Math.round(W*.45);
  await G.gesture(page,size,[[x,y],[x+30,y],[x+60,y],[x+90,y],[x+120,y]]);await page.waitForTimeout(900);
  const turned=await northNow(page);
  const moved=Math.abs(Math.atan2(Math.sin(turned.azimuth-north.azimuth),Math.cos(turned.azimuth-north.azimuth)))>.05;
  assert.ok(turned.state.shown&&sameTurn(turned.state.angle,turned.want)&&(!moved||Math.abs(turned.state.angle-north.state.angle)>2),
   `${size.name}: the arrow turns with the camera: ${north.state.angle} -> ${turned.state.angle} (camera ${turned.want.toFixed(1)}, turned ${moved})`);
  if(SHOTS)await page.screenshot({path:require('node:path').join(SHOTS,'visitor-top-orbit-'+size.name+'.png')});
 }

 // «جولة تلقائية»: round the whole building, every corner of it in the picture all the way
 await cam('tour');
 const turns=[];
 for(const wait of [1200,2500,2500]){
  await page.waitForTimeout(wait);
  turns.push(await page.evaluate(async()=>{
   const {registry,camera,orbit,bounds}=await import('/app/ui/workspace-ui-wiring.js');
   const {Box3,Vector3}=await import('three');
   const box=new Box3(),part=new Box3();
   for(const layer of Object.values(registry))for(const m of layer.meshes){
    if(!m.visible)continue;part.setFromObject(m);
    if(Number.isFinite(part.min.x+part.min.y+part.min.z+part.max.x+part.max.y+part.max.z)&&part.distanceToPoint(bounds.c)<=bounds.r*1.5)box.union(part);
   }
   const W=innerWidth,H=innerHeight,panel=document.getElementById('left')?.getBoundingClientRect(),right=W>820&&panel?.width?Math.max(0,W-panel.left):0;
   const banner=document.getElementById('acsGuestBanner').getBoundingClientRect(),dock=document.getElementById('panelToggle')?.getBoundingClientRect();
   const top=Math.min(banner.bottom,H*.24),bottom=W<=820&&dock?.height?H-dock.top:0,xs=[],off=[];
   for(const x of [box.min.x,box.max.x])for(const y of [box.min.y,box.max.y])for(const z of [box.min.z,box.max.z]){
    const p=new Vector3(x,y,z).project(camera),px=(p.x+1)*W/2,py=(1-p.y)*H/2;xs.push(px);
    if(!(p.z<1&&px>=-1&&px<=W-right+1&&py>=top-1&&py<=H-bottom+1))off.push([Math.round(px),Math.round(py)]);
   }
   return {off,span:(Math.max(...xs)-Math.min(...xs))/(W-right),azimuth:Math.atan2(camera.position.x-orbit.target.x,camera.position.z-orbit.target.z),
    turning:orbit.autoRotate,mode:window.ACS.guestViewState().mode,floors:window.ACS.guestViewState().floorKey};
  }));
 }
 assert.ok(turns.every(t=>t.turning&&t.mode==='exterior'&&t.floors===null),`${size.name}: the tour turns round the whole building: ${JSON.stringify(turns)}`);
 assert.ok(turns.every(t=>!t.off.length),`${size.name}: every corner of the building stays in the picture: ${JSON.stringify(turns)}`);
 assert.ok(turns.every(t=>t.span>.3),`${size.name}: the building fills the picture: ${JSON.stringify(turns.map(t=>t.span))}`);
 const turned=(a,b)=>Math.abs(Math.atan2(Math.sin(b-a),Math.cos(b-a)));
 assert.ok(turned(turns[0].azimuth,turns[2].azimuth)>.05,`${size.name}: it turns: ${turns.map(t=>t.azimuth.toFixed(3))}`);
 await page.evaluate(()=>window.ACS.guestView('exterior'));
 assert.equal(await page.evaluate(async()=>(await import('/app/ui/workspace-ui-wiring.js')).orbit.autoRotate),false,`${size.name}: another view ends the tour`);
 await page.waitForFunction(()=>!window.ACS.guestNorth().shown,null,{timeout:10000});
 assert.equal(await page.evaluate(()=>document.querySelector('#app .acs-north-marker')?.hidden),true,`${size.name}: looking across, no north marker`);

 // a warehouse's zones are entered, not only its first aisle
 await G.press(page,size,'#guestStart');
 await G.press(page,size,'#guestWarehouse');
 await page.waitForFunction(()=>window.ACS.exportModel()?.site?.w===120&&document.getElementById('acsGuestBanner')?.dataset.recovery==='complete');
 assert.equal((await page.evaluate(()=>window.ACS.guestView('interior'))),true);
 const aisle=(await bar(page)).view.focusSource;
 assert.match(aisle||'',/rack/,`${size.name}: the warehouse's own view is still its rack aisle: ${aisle}`);
 now=await bar(page);
 assert.ok(now.shown&&now.rooms.length>=5,`${size.name}: the warehouse's zones are offered: ${now.rooms.length}`);
 const zone=now.rooms[now.rooms.length-1];
 await G.press(page,size,`#guestTourRooms [data-room="${zone.id}"]`);
 now=await bar(page);
 assert.equal(now.view.focusSource,now.floor+'|'+zone.id,`${size.name}: a zone of the warehouse is entered (${zone.text})`);

 assert.deepEqual(errors,[],`${size.name}: no page errors`);
 assert.ok(backend.every(url=>!/\/v1\//.test(url)),`${size.name}: no backend call`);
 await context.close();
 return {size:size.name,storeys:storeys.length};
}

(async()=>{
 const browser=await PW.launch();
 try{
  const out=[];
  for(const size of G.SIZES)out.push(await run(browser,size));
  console.log('PASS guest tour: '+out.map(o=>`${o.size} ${o.storeys} storeys`).join(', ')+'; names stand the view in the room, storeys, walk, warehouse zones');
 }finally{await browser.close();}
})().catch(error=>{console.error(error);process.exit(1);});
