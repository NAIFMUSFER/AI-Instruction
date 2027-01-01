'use strict';
// Audit 2026-12-25 (page_ui2#0, page_ui1#2, page_ui1#3, page_ui3#2): the visitor's saved design in
// a real browser. «مشروع جديد», an opened file, a version or a backup took the place of his saved
// design without a word; his notes were saved and never came back; and of two windows on one
// draft the last to save won. The rule is in the save itself (public/app/trust/saved-design.mjs):
// an example is looked at, never saved over his design; a design that gives way to another is
// kept as a project of its own first; what cannot be kept is not replaced; a newer design saved
// by another window is not written over; and what was saved comes back whole.
const assert=require('node:assert/strict');
const fs=require('node:fs'),os=require('node:os'),path=require('node:path');
const PW=require('../../tools/pw_chromium.js');
const L=require('./lib_guest_browser.cjs');
const ORIGIN='https://guest.test',MAIN='acs_guest_project_v2';

const house=(name,width=6)=>({meta:{name},site:{w:14,d:12},levels:[{index:0,template:'ground',name:'الأرضي',height:3.2}],
 floors:{ground:{rooms:[{id:'majlis',name:'مجلس',rect:[0,0,width,5],doors:[{side:'S',at:2,w:1}],windows:[{side:'N',at:2,w:1.5}]},
  {id:'hall',name:'صالة',rect:[width,0,5,5],doors:[{side:'S',at:2,w:1}],windows:[]}]}}});
const named=(page,name)=>page.waitForFunction(n=>window.ACS.exportModel()?.meta?.name===n,name);
async function openFile(page,model){
 await page.locator('#impFile').setInputFiles({name:'plan.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(model))});
 await named(page,model.meta.name);
}
async function describe(page,text){
 await page.evaluate(()=>window.ACS.setProjectPanelOpen?.(true));await page.locator('#acsTabMake').click();
 for(const id of ['bldW','bldD','siteW','siteD','nFloors'])await page.locator('#'+id).fill('');
 await page.locator('#descText').fill(text);await page.locator('#genText').click();
 await page.locator('#guestConfirmDraw').click();
 await page.waitForFunction(()=>Boolean(window.ACS.exportModel()?.meta?.acs_apartment));
}
const save=page=>page.evaluate(()=>window.ACS.persistence.save('MANUAL'));
const notesShown=page=>page.locator('#notesList .noteItem').allTextContents();
const example=page=>page.evaluate(()=>window.ACS.guestWorkspace.sample('warehouse'));
// Every local project on the device, read from its own database as the page wrote it.
const projects=page=>page.evaluate(async()=>{
 const out={},P=window.ACS.persistence;
 for(const {name} of await indexedDB.databases()){
  if(!/^acs_guest/.test(name))continue;
  // An autosave can finish deleting its failed archive after databases()
  // resolves. A read-only test must not recreate it with an empty schema.
  const db=await new Promise((yes,no)=>{
   const r=indexedDB.open(name);let absent=false;
   r.onupgradeneeded=e=>{absent=e.oldVersion===0;r.transaction.abort();};
   r.onsuccess=()=>yes(r.result);
   r.onerror=()=>absent&&r.error.name==='AbortError'?yes(null):no(r.error);
  });
  if(!db)continue;
  try{
   const rows=await new Promise((yes,no)=>{const r=db.transaction('records').objectStore('records').getAll();r.onsuccess=()=>yes(r.result);r.onerror=()=>no(r.error);});
   const pick=P.chooseRecovery(rows);if(pick.chosen)out[name]=P.decode(pick.chosen).project;
  }finally{db.close();}
 }
 return out;
});
const keptNames=all=>Object.entries(all).filter(([scope])=>scope!==MAIN).map(([,p])=>p.model.meta.name).sort();

// Use the real browser catalog, without a studio autosave. Check event order in the same
// task that sees the refusal, then replay an already stale catalog entry from another tab.
async function failedArchive(browser){
 const {context,backend}=await L.guestContext(browser,L.SIZES[1],ORIGIN);
 try{
  const page=await context.newPage();
  await page.goto(ORIGIN+'/404.html');
  const state=await page.evaluate(async model=>{
   const {keepAsOwnProject}=await import('/app/trust/saved-design.mjs');
   const {listGuestProjects}=await import('/app/ui/guest-projects.mjs');
   const {ACS_TRUST}=await import('/app/trust/core.js');
   const project={contract:'acs-local-project-payload/1',project_id:'default',model,notes:[],request_text:''};
   const put=IDBObjectStore.prototype.put,drop=IDBFactory.prototype.deleteDatabase;
   const events=[];
   let deleted,scope;
   try{
    IDBObjectStore.prototype.put=function(...args){
     if(this.name==='records'&&this.transaction.db.name.startsWith('acs_guest_draft_')){
      scope=this.transaction.db.name;
      throw new DOMException('full','QuotaExceededError');
     }
     return put.apply(this,args);
    };
    IDBFactory.prototype.deleteDatabase=function(name){
     const request=drop.call(this,name);
     if(name===scope)deleted=new Promise((resolve,reject)=>{
      request.addEventListener('success',()=>{events.push('deleted');resolve();});
      request.addEventListener('error',()=>reject(request.error));
     });
     return request;
    };
    try{await keepAsOwnProject(project);}catch(error){events.push(error.name);}
    await deleted;
   }finally{
    IDBObjectStore.prototype.put=put;
    IDBFactory.prototype.deleteDatabase=drop;
   }
   const names=async()=>(await indexedDB.databases()).map(row=>row.name);
   const afterFailure=await names();
   const catalog=IDBFactory.prototype.databases;
   let stale,live;
   try{
    IDBFactory.prototype.databases=async()=>[{name:scope,version:2}];
    stale=await listGuestProjects(ACS_TRUST,null);
    live=await listGuestProjects({...ACS_TRUST,exportModel:()=>model},scope);
   }finally{IDBFactory.prototype.databases=catalog;}
   const afterListing=await names();
   const retry=await keepAsOwnProject(project);
   const listed=await listGuestProjects(ACS_TRUST,null);
   return {events,afterFailure,stale,unsaved:live.rows.map(r=>r.unsaved),afterListing,
    retried:listed.rows.map(row=>[row.scope===retry.scope,row.name])};
  },house('تصميم الاستعادة'));
  assert.deepEqual(state.events,['deleted','QuotaExceededError'],'cleanup completes before the quota refusal');
  assert.deepEqual(state.afterFailure,[],'no partial archive survives');
  assert.deepEqual(state.stale,{complete:true,rows:[]},'a stale name is not a project');
  assert.deepEqual(state.unsaved,[true],'a missing live project is shown as unsaved');
  assert.deepEqual(state.afterListing,[],'a read does not re-create the missing database');
  assert.deepEqual(state.retried,[[true,'تصميم الاستعادة']],'retry produces one readable project');
  await page.evaluate(()=>{
   const list=IDBFactory.prototype.databases;
   IDBFactory.prototype.databases=async function(){
    const actual=await list.call(this);
    IDBFactory.prototype.databases=list;
    return [{name:'acs_guest_draft_already_deleted',version:2},...actual];
   };
  });
  // Load the studio persistence decoder for the inventory helper on this fixture page.
  await page.evaluate(async()=>{
   const {ACS_TRUST}=await import('/app/trust/core.js');
   window.ACS={...window.ACS,persistence:ACS_TRUST.persistence};
  });
  assert.equal(Object.keys(await projects(page)).length,1,'inventory still verifies the real archive');
  assert.equal(await page.evaluate(async()=>(await indexedDB.databases()).length),1,'inspection did not recreate a deleted archive');
  assert.deepEqual(backend,[]);
  console.log('PASS failed archive cleanup, stale list, unsaved current design and retry');
 }finally{await context.close();}
}

async function replaced(browser,size){
 const at=text=>size.name+': '+text;
 const {context,backend}=await L.guestContext(browser,size,ORIGIN);
 const {page,errors}=await L.openGuest(context,ORIGIN);
 // The first example of the page is not his: his first design keeps nothing of it.
 await openFile(page,house('بيت الأول'));
 await L.noteOnWall(page,'وسّع هذه الغرفة');
 assert.equal((await save(page)).code,'SAVED');
 let all=await projects(page);
 assert.deepEqual(keptNames(all),[],at('an example is not kept as his project'));
 assert.equal(all[MAIN].notes.length,1);assert.equal(all[MAIN].own,true);

 // An example is drawn at once and looked at; his design, with what he did since the last save, stays.
 await L.noteOnWall(page,'والباب من الشرق');
 await example(page);
 assert.deepEqual(await notesShown(page),[],at('a note written on one building does not follow the next'));
 await page.waitForFunction(()=>window.ACS.persistence.status().key==='EXAMPLE');
 assert.match(await page.locator('#guestSaveStatus').textContent(),/مثال للعرض.*تصميمك محفوظ كما هو/);
 all=await projects(page);
 assert.equal(all[MAIN].model.meta.name,'بيت الأول',at('the example is not saved over his design'));
 assert.deepEqual(all[MAIN].notes.map(n=>n.text),['وسّع هذه الغرفة','والباب من الشرق'],at('nor what he wrote after the last save lost'));
 assert.equal((await save(page)).code,'EXAMPLE',at('«احفظ الآن» on an example says the same'));
 assert.equal((await projects(page))[MAIN].model.meta.name,'بيت الأول');
 // The way back: «مشروع جديد» lists his design as one to open.
 await L.press(page,size,'#guestStart');
 const back=page.locator('#guestRecentList a',{hasText:'بيت الأول'});await back.waitFor();
 await Promise.all([page.waitForEvent('load'),size.hasTouch?back.tap():back.click()]);
 await page.waitForFunction(()=>document.getElementById('acsGuestBanner')?.dataset.recovery==='complete');
 await named(page,'بيت الأول');
 assert.equal((await notesShown(page)).length,2,at('the notes come back with the design'));

 // A building he describes takes the screen: the earlier design is kept as a project of its own.
 await describe(page,'عمارة سكنية 20 × 25 م، 3 أدوار، شقتين في كل دور');
 assert.deepEqual(await notesShown(page),[],at('a note written on one building does not follow the next'));
 await page.waitForFunction(()=>/حفظنا تصميمك السابق.*مشاريعي على هذا الجهاز/.test(document.getElementById('guestFeedback').textContent));   // the page says it was kept, and where
 all=await projects(page);
 assert.ok(all[MAIN].model.meta.acs_apartment,at('the new building is the saved one'));
 assert.match(all[MAIN].request_text,/3 أدوار/,at('with what was asked for it'));
 assert.deepEqual(keptNames(all),['بيت الأول']);
 const scope=Object.keys(all).find(name=>name!==MAIN);
 // An opened file does the same to the building he described.
 await openFile(page,house('بيت الملف',7));
 await page.waitForFunction(()=>window.ACS.persistence.status().key==='SAVED');
 assert.equal((await save(page)).ok,true);
 all=await projects(page);
 assert.equal(all[MAIN].model.meta.name,'بيت الملف');
 assert.equal(all[MAIN].request_text,'',at('a file was not asked for in words'));
 assert.equal(Object.keys(all).length,3,at('three designs, none lost'));
 // The kept design opens whole from its own link, and saving there touches only it.
 await page.goto(ORIGIN+'/?guest=1&project='+scope.replace('acs_guest_draft_',''));
 await page.waitForFunction(()=>document.getElementById('acsGuestBanner')?.dataset.recovery==='complete');
 await named(page,'بيت الأول');
 assert.deepEqual((await page.evaluate(()=>window.ACS.engineerNotes())).map(n=>n.text),['وسّع هذه الغرفة','والباب من الشرق']);
 assert.equal((await save(page)).ok,true);
 assert.equal((await projects(page))[MAIN].model.meta.name,'بيت الملف');
 // The list has its way out: asked twice, then gone.
 await page.goto(ORIGIN+'/');await page.waitForFunction(()=>document.getElementById('acsGuestBanner')?.dataset.recovery==='complete');
 await L.leaveLanding(page);
 await L.press(page,size,'#guestStart');await page.locator('#guestRecentAll').click();
 const drop=page.locator('#guestProjectsList li',{hasText:'بيت الأول'}).locator('.guest-project-delete');
 await drop.waitFor();await drop.click();
 assert.match(await drop.textContent(),/نهائيًا/);assert.equal(Object.keys(await projects(page)).length,3,at('one press deletes nothing'));
 await drop.click();await drop.waitFor({state:'detached'});
 assert.equal(Object.keys(await projects(page)).length,2);
 assert.deepEqual(errors,[]);assert.deepEqual(backend.filter(url=>/\/(v1|auth|rest)\//.test(url)),[],at('no request leaves for an account or a provider'));
 await context.close();
 console.log('PASS '+size.name+': no design of his is replaced without being kept, and an example is only looked at');
}

async function whole(browser){
 const {context}=await L.guestContext(browser,L.SIZES[1],ORIGIN);
 const {page,errors}=await L.openGuest(context,ORIGIN);
 const brief='عمارة سكنية 20 × 25 م، دورين، شقتين في كل دور';
 await describe(page,brief);
 // A colour or a wood word in a note does not carry the note out.
 await L.noteOnWall(page,'خلّ الجدار أخضر وانقل الباب');
 assert.deepEqual((await page.evaluate(()=>window.ACS.engineerNotes())).map(n=>n.done),[false]);
 assert.equal((await save(page)).code,'SAVED');
 // Two saves of one window, one after the other or at once, are never another window's.
 const both=await page.evaluate(async()=>{
  const S=window.ACS.persistence.save,A=window.ACS,next=()=>{const m=A.exportModel();m.meta.name='تجربة '+Math.random();A.setModel(m);};
  const out=await Promise.all([S('AUTOSAVE'),S('MANUAL')]);
  next();out.push(await S('AUTOSAVE'));next();const slow=S('AUTOSAVE');next();out.push(await slow,await S('MANUAL'));
  return out;
 });
 assert.ok(both.every(r=>r.ok),JSON.stringify(both));
 assert.equal(await page.locator('#guestDraftChanged').isVisible(),false);
 await describe(page,brief);
 assert.deepEqual((await page.evaluate(()=>window.ACS.engineerNotes())).map(n=>n.text),['خلّ الجدار أخضر وانقل الباب'],'the same building again brings back the note that waited on it');
 assert.equal((await save(page)).ok,true);
 await page.reload();await page.waitForFunction(()=>document.getElementById('acsGuestBanner')?.dataset.recovery==='complete');
 assert.equal((await notesShown(page)).length,1,'the note comes back after a reload');
 assert.equal(await page.locator('#descText').inputValue(),brief,'and what he asked for');
 await page.waitForTimeout(3000);   // the autosave after a reload used to write the project without them
 const after=(await projects(page))[MAIN];
 assert.equal(after.notes.length,1);assert.equal(after.request_text,brief);

 // A version and a backup file bring their notes and words back, and take the place of nothing.
 await openFile(page,house('النسخة الأولى'));await L.noteOnWall(page,'ملاحظة النسخة');
 assert.equal((await page.evaluate(()=>window.ACS.designVersions.save())).ok,true);
 const backup=await page.evaluate(()=>window.ACS.persistence.exportBackup({contract:'acs-local-project-payload/1',project_id:'default',
  model:window.ACS.exportModel(),notes:window.ACS.engineerNotes(),request_text:'طلبي الأول'},{now:Date.now()}));
 await openFile(page,house('البيت الثاني'));
 assert.equal((await save(page)).ok,true);
 await page.evaluate(async()=>window.ACS.designVersions.restore((await window.ACS.designVersions.list())[0].record_id));
 await named(page,'النسخة الأولى');
 assert.equal((await notesShown(page)).length,1,'a version brings its notes');
 assert.equal((await save(page)).ok,true);
 assert.ok(keptNames(await projects(page)).includes('البيت الثاني'),'and the design it replaced is kept');
 await openFile(page,house('البيت الثالث'));
 const file=path.join(fs.mkdtempSync(path.join(os.tmpdir(),'acs-backup-')),'backup.json');
 fs.writeFileSync(file,backup.file.text);
 await page.locator('#acsRestoreBackup').setInputFiles(file);
 await page.waitForFunction(()=>window.ACS.exportModel()?.meta?.name==='النسخة الأولى');fs.unlinkSync(file);fs.rmdirSync(path.dirname(file));
 assert.equal((await notesShown(page)).length,1,'a backup brings its notes');
 assert.equal(await page.locator('#descText').inputValue(),'طلبي الأول');
 assert.equal((await save(page)).ok,true);
 assert.ok(keptNames(await projects(page)).includes('البيت الثالث'));

 // What cannot be kept is not replaced.
 const before=await projects(page);
 await page.evaluate(()=>{const put=IDBObjectStore.prototype.put;window.__full=true;
  IDBObjectStore.prototype.put=function(...a){if(window.__full&&this.name==='records'&&/^acs_guest_draft_/.test(this.transaction.db.name))throw new DOMException('full','QuotaExceededError');return put.apply(this,a);};});
 await openFile(page,house('البيت الرابع'));
 const refused=await save(page);
 assert.equal(refused.ok,false);assert.equal(refused.code,'STORAGE_QUOTA');
 assert.deepEqual((await projects(page))[MAIN],before[MAIN],'the saved design is as it was');
 // The page's own save may be under way at this moment, and says so first; it meets the same full device.
 await page.waitForFunction(()=>/ممتلئة|تعذّر|امتلأ/.test(document.getElementById('guestSaveStatus').textContent));
 await page.evaluate(()=>{window.__full=false;});
 assert.equal((await save(page)).ok,true,'and once there is room, both are saved');
 const now=await projects(page);
 assert.equal(now[MAIN].model.meta.name,'البيت الرابع');assert.ok(keptNames(now).includes('النسخة الأولى'));
 assert.deepEqual(errors,[]);await context.close();
 console.log('PASS versions, backups and notes come back whole; what cannot be kept is not replaced');
}

async function windows(browser){
 const {context}=await L.guestContext(browser,L.SIZES[1],ORIGIN);
 const {page:first}=await L.openGuest(context,ORIGIN);
 await openFile(first,house('المشترك'));assert.equal((await save(first)).ok,true);
 const {page:second}=await L.openGuest(context,ORIGIN);await named(second,'المشترك');
 await L.noteOnWall(second,'من النافذة الثانية');assert.equal((await save(second)).ok,true);
 // The first window still shows the older design: it changes it and its save is refused.
 await L.noteOnWall(first,'من النافذة الأولى');
 const refused=await save(first);
 assert.deepEqual([refused.ok,refused.code],[false,'DRAFT_CHANGED']);
 await first.locator('#guestDraftChanged').waitFor({state:'visible'});
 assert.match(await first.locator('#guestFeedback').textContent(),/نافذة أخرى.*فلم نحفظ فوقه.*لم يُحفظ بعد/);
 assert.deepEqual((await projects(first))[MAIN].notes.map(n=>n.text),['من النافذة الثانية'],'nothing is written over the newer one');
 // «احتفظ بما هنا مشروعًا مستقلًا»: both designs are on the device.
 await Promise.all([first.waitForURL(/[?&]project=/),first.locator('#guestKeepHere').click()]);
 await first.waitForFunction(()=>document.getElementById('acsGuestBanner')?.dataset.recovery==='complete');
 await named(first,'المشترك');
 assert.deepEqual((await first.evaluate(()=>window.ACS.engineerNotes())).map(n=>n.text),['من النافذة الأولى']);
 assert.deepEqual((await projects(first))[MAIN].notes.map(n=>n.text),['من النافذة الثانية']);
 // «افتح التصميم الأحدث»: the window comes back on the newer design.
 const {page:third}=await L.openGuest(context,ORIGIN);await named(third,'المشترك');
 await L.noteOnWall(second,'والثانية أيضًا');assert.equal((await save(second)).ok,true);
 await L.noteOnWall(third,'ملاحظة الثالثة');assert.equal((await save(third)).code,'DRAFT_CHANGED');
 await Promise.all([third.waitForEvent('load'),third.locator('#guestOpenNewer').click()]);
 await third.waitForFunction(()=>document.getElementById('acsGuestBanner')?.dataset.recovery==='complete');
 assert.equal((await third.evaluate(()=>window.ACS.engineerNotes())).length,2);
 await context.close();
 console.log('PASS two windows: the later save never replaces a newer design, and both ways on work');
}

// A project deleted from the list while another window shows it. A window holds the project's storage only while
// it reads or saves: then the browser keeps the deletion until it lets go. The page used to say the deletion had
// failed, and the project disappeared later all the same.
async function deletedWhileOpen(browser){
 const {context}=await L.guestContext(browser,L.SIZES[1],ORIGIN);
 const {page:list}=await L.openGuest(context,ORIGIN);
 for(const name of ['بيت النافذتين','بيت القراءة','البيت التالي']){await openFile(list,house(name));assert.equal((await save(list)).ok,true);}
 const all=await projects(list),scopeOf=name=>Object.keys(all).find(scope=>scope!==MAIN&&all[scope].model.meta.name===name);
 const stored=()=>list.evaluate(async()=>(await indexedDB.databases()).map(db=>db.name));
 const window2=async name=>{
  const {page}=await L.openGuest(context,ORIGIN,'?guest=1&project='+scopeOf(name).replace('acs_guest_draft_',''));
  await named(page,name);await page.waitForFunction(()=>window.ACS.persistence.status().key==='SAVED');return page;
 };
 const drop=async name=>{
  const item=list.locator('#guestProjectsList li',{hasText:name}),button=item.locator('.guest-project-delete');
  await button.click();await button.click();return {item,button};
 };
 const first=await window2('بيت النافذتين'),second=await window2('بيت القراءة');
 await second.evaluate(scope=>new Promise(yes=>{const r=indexedDB.open(scope);r.onsuccess=()=>{window.__reading=r.result;yes();};}),scopeOf('بيت القراءة'));
 await list.bringToFront();await list.locator('#guestStart').click();await list.locator('#guestRecentAll').click();

 // Only on the other window's screen: deleted at once, still on that screen, and not written back while he only looks.
 const gone=await drop('بيت النافذتين');await gone.item.waitFor({state:'detached'});
 assert.equal((await stored()).includes(scopeOf('بيت النافذتين')),false);
 await first.bringToFront();await first.waitForTimeout(3500);
 assert.equal(await first.evaluate(()=>window.ACS.exportModel().meta.name),'بيت النافذتين','the window that shows it keeps it on screen');
 assert.equal((await stored()).includes(scopeOf('بيت النافذتين')),false,'a deleted project does not come back by itself');
 // What he does there afterwards is his work: it is saved, and nothing of the other designs is touched.
 await L.noteOnWall(first,'أكملت هنا');assert.equal((await save(first)).ok,true);
 assert.deepEqual((await projects(list))[scopeOf('بيت النافذتين')].notes.map(n=>n.text),['أكملت هنا']);
 await first.close();

 // While the other window holds its storage: the list says what will happen, and keeps the project until it has.
 await list.bringToFront();
 const held=await drop('بيت القراءة'),SAYS='مفتوح في نافذة أخرى: يُحذف عند إغلاقها';
 await list.waitForFunction(()=>[...document.querySelectorAll('.guest-project-delete')].some(b=>b.disabled&&/نافذة أخرى|تعذّر/.test(b.textContent))
  ||[...document.querySelectorAll('.guest-project-delete')].some(b=>/تعذّر/.test(b.textContent)));
 assert.equal(await held.button.textContent(),SAYS);
 await list.locator('#guestProjectsClose').focus();await list.waitForTimeout(300);
 assert.equal(await held.button.textContent(),SAYS,'and goes on saying it when he moves on');
 assert.equal((await stored()).includes(scopeOf('بيت القراءة')),true);
 await second.close();
 await held.item.waitFor({state:'detached'});
 assert.equal((await stored()).includes(scopeOf('بيت القراءة')),false,'the project is deleted once that window closes');
 assert.equal((await projects(list))[MAIN].model.meta.name,'البيت التالي');
 await context.close();
 console.log('PASS a project deleted while another window shows it goes, or goes when that window lets it, and the page says so');
}

(async()=>{
 const browser=await PW.launch();
 try{await failedArchive(browser);for(const size of L.SIZES)await replaced(browser,size);await whole(browser);await windows(browser);await deletedWhileOpen(browser);}
 finally{await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
