'use strict';
// The engineer's notes belong to the building they were written on (audit page_ui3#3): another
// building opens without them, their markers or the note mode; a change made to the same building
// keeps them; and the building he comes back to brings its own back.
const assert=require('node:assert/strict');
const PW=require('../../tools/pw_chromium.js');
const {SIZES,guestContext,openGuest,showResidential,roomPoint,tapAt}=require('./lib_guest_browser.cjs');
const ORIGIN='https://acs-engineer-notes.test';
const seen=page=>page.evaluate(async()=>{
 const {scene}=await import('/app/render/scene.js');let markers=0;
 scene.traverse(o=>{if(/^NOTE\|/.test(o.name||''))markers++;});
 return {notes:window.ACS.engineerNotes().map(n=>n.text),count:document.getElementById('noteCount').textContent,rows:document.querySelectorAll('#notesList .noteItem').length,markers,
  mode:[document.getElementById('bNoteMode').classList.contains('active'),document.getElementById('cbNote').classList.contains('on')]};});
async function note(page,size,text){
 if(!(await seen(page)).mode[0])await page.evaluate(()=>document.getElementById('bNoteMode').click());
 const at=await roomPoint(page);assert.ok(at,'a room under the finger');
 await tapAt(page,size,at.x,at.y);await page.locator('#noteModal.on').waitFor();
 await page.locator('#nmText').fill(text);await page.locator('#nmSave').click();
 await page.locator('#noteModal.on').waitFor({state:'detached'}).catch(()=>{});
}
const is=(at,notes,mode,why)=>assert.deepEqual(at,{notes,count:String(notes.length),rows:notes.length,markers:notes.length,mode:[mode,mode]},why);
(async()=>{
 const browser=await PW.launch(),size=SIZES[1];
 try{
  const {context}=await guestContext(browser,size,ORIGIN),{page,errors}=await openGuest(context,ORIGIN);
  await showResidential(page);
  await note(page,size,'وسّع هذه الغرفة مترًا واحدًا');
  is(await seen(page),['وسّع هذه الغرفة مترًا واحدًا'],true,'written, marked, and both buttons say the mode is on');
  await page.evaluate(()=>window.ACS.localRoof.remove());
  is(await seen(page),['وسّع هذه الغرفة مترًا واحدًا'],true,'a change to the same building keeps them');
  await page.evaluate(()=>window.ACS.localRoof.restore());
  // a box left open with a request in it goes with its building too
  await page.evaluate(()=>window.ACS.guestWorkspace.sample('warehouse'));
  await page.waitForFunction(()=>document.getElementById('status').textContent==='مستودع تجريبي');
  is(await seen(page),[],false,'another building opens without them');
  await note(page,size,'أضف رصيف تحميل ثالثًا');
  is(await seen(page),['أضف رصيف تحميل ثالثًا'],true,'and takes its own');
  await showResidential(page);
  is(await seen(page),['وسّع هذه الغرفة مترًا واحدًا'],false,'the first building brings its note back');
  assert.deepEqual(errors,[]);
  console.log('ENGINEER NOTES BROWSER: passed');
 }finally{await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
