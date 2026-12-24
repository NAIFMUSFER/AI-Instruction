'use strict';
// «عرض سينمائي» in a real browser, on a phone and a desktop, served like production:
//  - its button starts it and the picture moves by itself, from the street into the rooms;
//  - the low sun of the tour is gone after it, and so is the dark between two shots;
//  - the visitor's finger or mouse ends it where it stands; another view ends it too and gets its
//    own lens back; the model itself is never touched.
const assert=require('node:assert/strict');
const PW=require('../../tools/pw_chromium.js');
const G=require('./lib_guest_browser.cjs');
const ORIGIN='https://acs-cinema.test';
// Read in one go inside the page, and without waiting in it: on a slow machine the next shot can
// begin between two calls, and waitForFunction takes any promise for a yes.
const state=()=>{
 const {camera,orbit,registry,GOLDEN}=window.__cinemaParts,t=window.ACS.cinema.inspect(),veil=document.getElementById('guestCinema');
 return {...t,active:window.ACS.cinema.active(),at3:camera.position.toArray(),tilt:Math.abs(camera.position.y-orbit.target.y)/camera.position.distanceTo(orbit.target),fov:camera.fov,golden:GOLDEN.value,
  mode:window.ACS.guestViewState().mode,veil:veil?veil.className:null,pressed:document.querySelector('#camBar [data-view="cinema"]').classList.contains('on'),
  meshes:Object.values(registry).reduce((n,l)=>n+l.meshes.length,0),index:t.at};
};
const look=page=>page.evaluate(()=>window.__cinemaState());
(async()=>{
 const browser=await PW.launch();
 try{for(const size of G.SIZES){
  const {context,backend}=await G.guestContext(browser,size,ORIGIN);context.setDefaultTimeout(60000);
  await context.addInitScript(`window.__cinemaState=${state}`);
  const {page,errors}=await G.openGuest(context,ORIGIN,'?guest=1');
  await G.showResidential(page);
  await page.waitForFunction(()=>{const s=window.ACS.stagingState?.();return s&&s.ready&&!s.pending;});
  await page.evaluate(()=>window.ACS.guestView('exterior'));
  await page.evaluate(async()=>{window.__cinemaParts={...await import('/app/ui/workspace-ui-wiring.js'),...await import('/app/render/cinema.mjs')};});
  const before=await look(page);
  assert.equal(before.active,false);
  const button=page.locator('#camBar [data-view="cinema"]');
  assert.equal((await button.innerText()).trim()||await button.getAttribute('aria-label'),'عرض سينمائي',`${size.name}: the button says what it does`);
  if(!await button.isVisible())await G.press(page,size,'#mobileToolsToggle');
  await G.press(page,size,'#camBar [data-view="cinema"]');
  const tools=page.locator('#mobileToolsToggle');
  if(await tools.isVisible()&&await tools.getAttribute('aria-expanded')==='true')await G.press(page,size,'#mobileToolsToggle');
  const first=await look(page);
  assert.ok(first.active&&first.pressed&&first.index===0&&first.mode==='exterior'&&first.golden===1,`${size.name}: it starts from the street, under a low sun: ${JSON.stringify(first)}`);
  assert.ok(first.tilt<.004,`${size.name}: the street is seen level: ${first.tilt}`);   // the page keeps the eye .06° above
  await page.waitForFunction(was=>Math.hypot(...window.__cinemaState().at3.map((v,i)=>v-was[i]))>.05,first.at3);
  const room=await(await page.waitForFunction(()=>{const s=window.__cinemaState();return s.index>=1&&(s.phase==='move'||s.phase==='hold')&&s;},null,{timeout:60000})).jsonValue();
  assert.ok(room.mode==='interior'&&room.shots[room.index].room&&!/dark/.test(room.veil),`${size.name}: then into a room: ${JSON.stringify(room)}`);
  // a drag on the model takes the camera
  const y=Math.round(size.viewport.height*.45),x=Math.round(size.viewport.width*.4);
  await G.gesture(page,size,[[x,y],[x+20,y+4],[x+40,y+6]]);
  await page.waitForFunction(()=>!window.ACS.cinema.active());
  const held=await look(page);
  assert.ok(held.golden===0&&!held.pressed&&!/on|dark/.test(held.veil)&&held.mode==='interior',`${size.name}: a touch ends it where it stands: ${JSON.stringify(held)}`);
  assert.equal(await page.evaluate(()=>window.ACS.guestView('exterior')),true);
  assert.equal((await look(page)).fov,before.fov,`${size.name}: the free lens is back`);
  // and a button that is seen ends it, by a tap or from the keyboard
  const halt=page.locator('#guestCinemaStop');
  assert.equal(await halt.isVisible(),false,`${size.name}: no stop button while the film is off`);
  await page.evaluate(()=>window.ACS.cinema.start());await halt.waitFor({state:'visible'});
  const box=await halt.boundingBox();
  assert.ok(box.height>=44&&box.x>=0&&box.x+box.width<=size.viewport.width&&box.y+box.height<=size.viewport.height,`${size.name}: ${JSON.stringify(box)}`);
  assert.equal((await halt.innerText()).trim(),'إيقاف العرض');
  // in the street, in every room (the line of room names stands under the building there) and from above, nothing covers it
  const stops=await page.evaluate(async()=>{const out=[];for(let k=0;k<window.ACS.cinema.inspect().shots.length;k++){window.ACS.cinema.show(k,.5);await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));
   const h=document.getElementById('guestCinemaStop'),r=h.getBoundingClientRect(),line=document.getElementById('guestTour');
   out.push({k,mode:window.ACS.guestViewState().mode,line:!!line?.getClientRects().length,free:[[.1,.5],[.5,.15],[.5,.5],[.5,.85],[.9,.5]].every(([x,y])=>document.elementFromPoint(r.x+r.width*x,r.y+r.height*y)===h)});}return out;});
  assert.ok(stops.some(s=>s.mode==='interior'&&s.line)&&stops.every(s=>s.free),`${size.name}: «إيقاف العرض» is never covered: ${JSON.stringify(stops)}`);
  await page.evaluate(()=>window.ACS.cinema.show(1,.5));
  assert.equal((await look(page)).mode,'interior');
  await G.press(page,size,'#guestCinemaStop');
  assert.equal((await look(page)).active,false,`${size.name}: «إيقاف العرض» ends it`);assert.equal(await halt.isVisible(),false);
  await page.evaluate(()=>window.ACS.guestView('exterior'));
  // another view ends it as well
  await page.evaluate(()=>window.ACS.cinema.start());assert.equal((await look(page)).active,true);
  await page.evaluate(()=>window.ACS.guestView('aerial'));
  const after=await look(page);
  assert.ok(!after.active&&after.golden===0&&after.fov===before.fov&&after.meshes===before.meshes,`${size.name}: another view ends it, and the model is as it was: ${JSON.stringify(after)}`);
  assert.deepEqual(errors,[]);
  assert.deepEqual(backend.filter(u=>/generate|design|photoreal/.test(u)),[],`${size.name}: it asks no server for a picture`);
  console.log(`PASS ${size.name}: street, room, touch, lens and sun back`);
  await context.close();
 }}finally{await browser.close();}
})().catch(error=>{console.error('FAIL',error);process.exit(1);});
