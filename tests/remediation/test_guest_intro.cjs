'use strict';
// Audit 2026-11-29 (UXF-01): a first visit opened straight into the sample
// building, with no word on what ACS does and no visible way to sign up.
// Owner 2026-12-05: «ابغى صورة واجهة الزائر بالصورة شبه الحقيقيه مع مخططها» — the
// landing shows a real result: the near-real picture of a villa and the plan
// sheet of the same design. Served like production (real CSP, every backend
// request aborted), at phone and desktop size:
//  - «/» shows the picture and its plan, says what ACS delivers, that it is free
//    during the beta and concept-only, with «أنشئ حسابًا» to sign-in and
//    «تجوّل في الفيلا التجريبية» (owner IMG_1070: a villa with its site); the picture carries the product's own «صورة تخيلية» caption;
//  - on a phone the landing is the whole page: one figure fills the top and the
//    other is a small picture that swaps with it; on a desktop both stand side by
//    side; the full plan sheet opens from the plan's caption;
//  - a phone on its side has the figure beside the words with both actions in
//    view; an upright tablet has the two figures across the top;
//  - it is the home page of a visitor with no project on this device; one who
//    has a project sees it once, with «متابعة مشروعي», then opens on the project;
//  - a saved draft is never replaced: an apartment sample that differs from the
//    example comes back exactly as it was saved, whatever the last visit recorded;
//  - a browser that used a version before the launch starts as a new visitor's:
//    what it saved then (the owner's Safari, 2026-12-05: a list of rooms the old
//    generator drew as a row of boxes on three storeys, opened first as «استُعيد
//    المشروع المحلي») does not open first. It is kept as it was, listed in «مشاريعي
//    على هذا الجهاز» as a draft of an earlier version, and opens from there unchanged;
//  - our own links (?guest=1, examples) open without it; «intro=1» previews it;
//  - «دخول» is visible in the bar at every phone width, and no label is cut;
//  - the keyboard reaches the box to write in right after the skip links, and Escape
//    hands focus on to the project bar (review 2026-11-30 #28);
//  - «ارسم مسودتي» stands under the box, beside «أنشئ حسابًا»: with nothing written it
//    closes the card and puts the visitor in his own description field (round 4, G); what
//    happens to written words is in test_first_page_box.cjs;
//  - that description has «تكلّم بدل الكتابة» under it: what is said is written in the box,
//    and nothing is sent anywhere (launch goal «الكلام», 2026-12-09);
//  - the page carries a description and a share image, and the showcase files
//    are plain pictures of a size a phone can load.
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const PW=require('../../tools/pw_chromium.js');
const G=require('./lib_guest_browser.cjs');
const ORIGIN='https://acs-guest-intro.test';

async function cutLabels(page){
 return page.locator('#acsGuestBanner .guest-controls > *').evaluateAll(nodes=>nodes
  .filter(n=>n.offsetParent).filter(n=>n.scrollWidth>n.clientWidth+1).map(n=>n.id));
}

// Review 2026-11-30 (#28): appended at the end of the page, the first action was the
// 49th Tab stop on a desktop and the 11th on a phone. It now follows the skip
// links, and closing it from the keyboard does not drop focus to the top.
async function keyboard(page,size){
 assert.equal(await page.evaluate(()=>[...document.querySelectorAll('body > a.acs-skip')].at(-1)?.nextElementSibling?.id),
  'guestIntro',size.name+': the card comes right after the skip links');
 const stops=[];
 for(let i=0;i<6;i++){
  await page.keyboard.press('Tab');
  stops.push(await page.evaluate(()=>document.activeElement.id||document.activeElement.className));
 }
 assert.deepEqual(stops,['acs-skip','acs-skip','guestIntroClose','guestIntroBrief','guestIntroTry','guestIntroStart'],size.name+': the box is the fourth Tab stop, then «ارسم مسودتي» and «أنشئ حسابًا»');
 await page.keyboard.press('Escape');
 await page.locator('#guestIntro').waitFor({state:'detached'});
 assert.equal(await page.evaluate(()=>document.activeElement?.id),'guestStart',size.name+': Escape hands focus on to the project bar');
 // Open the actual new-project sheet from the focused button. Check both
 // tab boundaries and restoration without copying a UI template into a fixture.
 await page.keyboard.press('Enter');
 const sheet=page.locator('#guestStartDialog');
 await sheet.waitFor({state:'visible'});
 await page.focus('#guestStartClose');
 await page.keyboard.press('Shift+Tab');
 assert.ok(await sheet.evaluate(el=>el.contains(document.activeElement)&&document.activeElement.id!=='guestStartClose'));
 await page.keyboard.press('Tab');
 assert.equal(await page.evaluate(()=>document.activeElement.id),'guestStartClose');
 await page.keyboard.press('Escape');
 await sheet.waitFor({state:'hidden'});
 assert.equal(await page.evaluate(()=>document.activeElement.id),'guestStart');
}

// The picture and the plan of the same design: both arrive, both are in view, and
// the picture says in the product's own words that it is not the reference.
async function showcase(page,size,vp){
 const checkDrawingLink=async()=>assert.equal(await page.locator('#guestIntroSheet').evaluate(link=>{
  const r=document.querySelector('.guest-intro-plan img').getBoundingClientRect();
  return document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)?.closest('a')===link;
  }),true,'the full drawing opens from the plan itself');
 await page.waitForFunction(()=>[...document.querySelectorAll('#guestIntro img')].every(i=>i.complete&&i.naturalWidth>0));
 const at=await page.evaluate(()=>{
  const box=q=>{const n=document.querySelector(q);if(!n||!n.offsetParent)return null;const b=n.getBoundingClientRect();return {x:b.x,y:b.y,w:b.width,h:b.height};};
  return {picture:box('.guest-intro-picture img'),plan:box('.guest-intro-plan img'),swap:box('#guestIntroSwap'),sheet:box('#guestIntroSheet'),
   main:document.querySelector('.guest-intro-gallery').dataset.main,alts:[...document.querySelectorAll('#guestIntro img')].map(i=>i.alt.length>10),
   caption:document.querySelector('.guest-intro-picture figcaption').textContent,inline:document.querySelectorAll('#guestIntro [style]').length};
 });
 assert.ok(at.caption.includes('صورة تخيلية للعرض — المرجع هو المخططات والمجسّم'),size.name+': the picture carries the product\'s own caption');
 assert.deepEqual(at.alts,[true,true],size.name+': both pictures are described');
 assert.equal(at.inline,0,size.name+': no inline style (the CSP would drop it)');
 assert.equal(await page.locator('#guestIntroSheet').getAttribute('href'),'/showcase/villa-plan.svg');
 const inside=b=>b&&b.x>=-1&&b.y>=-1&&b.x+b.w<=vp.width+1&&b.y+b.h<=vp.height+1;
 assert.ok(inside(at.picture)&&inside(at.plan),size.name+': the picture and its plan are both on the screen');
 if(!size.isMobile){
  assert.equal(at.swap,null,size.name+': side by side, nothing to swap');
  assert.ok(at.picture.h>=380&&at.plan.h>=380,size.name+': both figures are large ('+at.picture.h+', '+at.plan.h+')');
  assert.ok(Math.abs(at.picture.y-at.plan.y)<2&&at.picture.x>at.plan.x+at.plan.w,size.name+': the picture stands before its plan');
  await checkDrawingLink();
  assert.ok(at.sheet,size.name+': the full sheet opens from the plan\'s caption');
  return;
 }
 assert.equal(at.main,'picture');
 // 28 % of the page at least, what the style sheet keeps for it, since the box to write in stands under it (owner,
 // 2 January 2027): 34 % with this machine's letters, 30 % with GitHub's wider ones. It was 40 %.
 assert.ok(at.picture.w>=vp.width-1&&at.picture.h>=vp.height*0.28,size.name+': the picture fills the top of the page ('+at.picture.h+')');
 assert.ok(at.plan.w<120&&at.swap&&at.swap.w>=44&&at.swap.h>=44,size.name+': the plan is a small picture a finger can press');
 await G.press(page,size,'#guestIntroSwap');
 const swapped=await page.evaluate(()=>{const b=q=>document.querySelector(q).getBoundingClientRect();
  return {main:document.querySelector('.guest-intro-gallery').dataset.main,plan:b('.guest-intro-plan img').height,picture:b('.guest-intro-picture img').width,
   sheet:!!document.getElementById('guestIntroSheet').offsetParent,label:document.getElementById('guestIntroSwap').textContent};});
 assert.deepEqual([swapped.main,swapped.label,swapped.sheet],['plan','الصورة',true],size.name+': pressing the small picture shows the plan');
 await checkDrawingLink();
 assert.ok(swapped.plan>=vp.height*0.28&&swapped.picture<120,size.name+': the plan takes the picture\'s place');
 await G.press(page,size,'#guestIntroSwap');
 assert.equal(await page.evaluate(()=>document.querySelector('.guest-intro-gallery').dataset.main),'picture');
 assert.equal(await page.locator('#guestIntro').count(),1,size.name+': swapping keeps the landing open');
}

// A visitor who has a project on this device: the landing shows once, its second
// action opens the project (no walk through the example), and the next visit
// opens straight on the project.
async function ownProject(browser,size){
 const {context,backend}=await G.guestContext(browser,size,ORIGIN);
 const first=await G.openGuest(context,ORIGIN,'?guest=1');
 // Their own model: the example with another name, no longer the example.
 await first.page.evaluate(()=>{const model=window.ACS.exportModel();model.meta={...model.meta,name:'مشروعي'};delete model.meta.acs_apartment;window.ACS.setModel(model);});
 assert.equal((await first.page.evaluate(()=>window.ACS.persistence.save('GUEST_TEST'))).ok,true);
 await first.page.close();
 const {page,errors}=await G.openGuest(context,ORIGIN,'',{landing:true});
 await page.locator('#guestIntro').waitFor({state:'visible'});
 assert.match(await page.locator('#acsGuestStatus').textContent(),/استُعيد/);
 assert.equal((await page.locator('#guestIntroSample').textContent()).trim(),'متابعة مشروعي',size.name+': the second action opens the visitor\'s own project');
 await G.press(page,size,'#guestIntroSample');
 await page.locator('#guestIntro').waitFor({state:'detached'});
 await page.waitForTimeout(400);
 assert.equal(await page.evaluate(()=>document.getElementById('walkHUD').classList.contains('on')),false,size.name+': no walk through the example over the visitor\'s project');
 await page.close();
 const next=await G.openGuest(context,ORIGIN,'',{landing:true});
 assert.equal(await next.page.locator('#guestIntro').count(),0,size.name+': with a project, the landing is shown once: the next visit opens on the project');
 assert.match(await next.page.locator('#acsGuestStatus').textContent(),/استُعيد/);
 errors.push(...next.errors);
 assert.deepEqual([...first.errors,...errors],[]);assert.deepEqual(backend,[],'no backend request');
 await context.close();
}

// What the device holds is saved as an earlier visit left it; then the visitor comes
// back to «/». {hint} is what that visit recorded: «1» a project, «0» the example.
async function returning(browser,size,change,hint){
 const {context,backend}=await G.guestContext(browser,size,ORIGIN);
 const first=await G.openGuest(context,ORIGIN,'?guest=1');
 const fresh=await first.page.evaluate(()=>JSON.stringify(window.ACS.exportModel()));
 await first.page.evaluate(change);
 const saved=await first.page.evaluate(()=>JSON.stringify(window.ACS.exportModel()));
 assert.equal((await first.page.evaluate(()=>window.ACS.persistence.save('GUEST_TEST'))).ok,true);
 await first.page.evaluate(value=>localStorage.setItem('acs_guest_has_project_v2',value),hint);
 await first.page.close();
 const {page,errors}=await G.openGuest(context,ORIGIN,'',{landing:true});
 await page.locator('#guestIntro').waitFor({state:'visible'});
 await page.waitForFunction(()=>document.getElementById('acsGuestBanner').dataset.recovery==='complete');
 const seen=await page.evaluate(()=>({second:document.querySelector('#guestIntroSample').textContent.trim(),
  status:document.getElementById('acsGuestStatus').textContent,model:JSON.stringify(window.ACS.exportModel()),
  hint:localStorage.getItem('acs_guest_has_project_v2')}));
 return {context,page,seen,fresh,saved,errors:[...first.errors,...errors],backend};
}

// A saved draft is never replaced by the example: a sample that differs from today's may
// hold the visitor's changes, and comes back exactly as saved, whatever the last visit
// recorded. A reload leaves it as it is.
async function savedDraftComesBack(browser,size){
 const changed=`(()=>{const model=window.ACS.exportModel();model.floors.level_0.rooms[0].wall_color='#bfab91';window.ACS.setModel(model);})()`;
 for(const hint of ['0','1']){
  const visit=await returning(browser,size,changed,hint);
  assert.equal(visit.seen.second,'متابعة مشروعي',size.name+': a sample that differs from today\'s comes back (hint '+hint+')');
  assert.notEqual(visit.saved,visit.fresh);
  assert.equal(visit.seen.model,visit.saved,size.name+': the draft comes back exactly as it was saved');
  assert.match(visit.seen.status,/استُعيد/);
  await visit.page.reload();
  await visit.page.waitForFunction(()=>document.getElementById('acsGuestBanner')?.dataset.recovery==='complete',null,{timeout:60000});
  assert.equal(await visit.page.evaluate(()=>JSON.stringify(window.ACS.exportModel())),visit.saved,size.name+': a reload leaves the draft as it was');
  assert.deepEqual(visit.errors,[]);
  await visit.context.close();
 }
}

// A list of rooms as the generator's removed general path drew it: the rooms in a row on
// every storey above a lobby nobody asked for.
function rowOfBoxes(){
 const rooms=[['مجلس',5,4],['غرفة_نوم',4,4],['مطبخ',3,4],['حمام',2,3]];
 let x=1;
 const typical=rooms.map(([id,w,d])=>{const room={id,rect:[x,1,w,d],doors:[{edge:'N',offset:w/2,width:0.9,height:2.1,material:'wood'}],windows:[],points:[],furniture:[]};x+=w+0.4;return room;});
 return {site:{w:30,d:25},floor_height:3.2,wall_h:3.0,wall_t:0.15,
  levels:[{index:0,name:'الأرضي',template:'ground'},{index:1,name:'الأول',template:'typical'},{index:2,name:'الثاني',template:'typical'},{index:3,name:'الثالث',template:'typical'}],
  floors:{ground:{rooms:[{id:'lobby',rect:[11,1,8,7],doors:[{edge:'N',offset:4,width:2.5,height:2.5,material:'glass'}]}]},typical:{rooms:typical}},
  meta:{type:'residential',source:'local'}};
}

// The browser of someone who used the page before the launch: the draft that version
// saved, where that version saved it, and its marks of a visitor who has a project.
async function beforeTheLaunch(browser,size){
 const {context,backend}=await G.guestContext(browser,size,ORIGIN);
 const first=await G.openGuest(context,ORIGIN,'?guest=1');
 const fresh=await first.page.evaluate(()=>JSON.stringify(window.ACS.exportModel()));
 const record=await first.page.evaluate(model=>window.ACS.persistence.encode(
  {contract:'acs-local-project-payload/1',project_id:'default',current_revision:null,model,request_text:'',notes:[],generation_in_flight:false},
  {now:Date.now()-86400000,origin:'AUTOSAVE'}).record,rowOfBoxes());
 await first.page.close();
 // Written from a plain file of the same site: this browser never opened the launch's page.
 const plain=await context.newPage();
 await plain.goto(ORIGIN+'/showcase/villa-plan-preview.svg');
 await plain.evaluate(record=>new Promise((resolve,reject)=>{
  const gone=indexedDB.deleteDatabase('acs_guest_project_v2');
  gone.onerror=()=>reject(gone.error);
  gone.onsuccess=()=>{
   const opening=indexedDB.open('acs_guest_project_v1',2);
   opening.onupgradeneeded=()=>{const db=opening.result;
    db.createObjectStore('records',{keyPath:'record_id'});db.createObjectStore('meta');db.createObjectStore('design_versions',{keyPath:'record_id'});};
   opening.onerror=()=>reject(opening.error);
   opening.onsuccess=()=>{const db=opening.result,tx=db.transaction(['records','meta'],'readwrite');
    tx.objectStore('records').put(record);tx.objectStore('meta').put(record.record_id,'pointer');
    tx.oncomplete=()=>{db.close();localStorage.clear();localStorage.setItem('acs_intro_seen_v2','1');localStorage.setItem('acs_guest_has_project','1');resolve();};
    tx.onerror=()=>reject(tx.error);};
  };
 }),record);
 await plain.close();
 const saved=record.record_id;
 const {page,errors}=await G.openGuest(context,ORIGIN,'',{landing:true});
 await page.locator('#guestIntro').waitFor({state:'visible'});
 await page.waitForFunction(()=>document.getElementById('acsGuestBanner').dataset.recovery==='complete');
 assert.equal((await page.locator('#guestIntroSample').textContent()).trim(),'تجوّل في الفيلا التجريبية',size.name+': a draft of a version before the launch is not the visitor\'s project');
 assert.equal(await page.evaluate(()=>JSON.stringify(window.ACS.exportModel())),fresh,size.name+': the launch\'s example is behind the landing');
 const status=await page.locator('#acsGuestStatus').textContent();
 assert.match(status,/فيلا تجريبية/);assert.doesNotMatch(status,/استُعيد/);
 assert.equal(await page.evaluate(()=>window.ACS_AUTH.storageScope()),'acs_guest_project_v2');
 // The page saves the example where the launch reads; the old draft is where it was.
 await G.press(page,size,'#guestIntroClose');
 await page.waitForFunction(()=>/^محفوظ/.test(document.getElementById('guestSaveStatus').textContent),null,{timeout:20000});
 const kept=await page.evaluate(()=>new Promise((resolve,reject)=>{
  const opening=indexedDB.open('acs_guest_project_v1');
  opening.onerror=()=>reject(opening.error);
  opening.onsuccess=()=>{const db=opening.result,all=db.transaction('records').objectStore('records').getAll();
   all.onsuccess=()=>{db.close();resolve(all.result.map(row=>row.record_id));};all.onerror=()=>reject(all.error);};
 }));
 assert.deepEqual(kept,[saved],size.name+': the old draft is neither replaced nor removed');
 // The list of this device's projects names it as a draft of an earlier version, with its link.
 await G.press(page,size,'#guestOptions > summary');
 await G.press(page,size,'#guestProjects');
 const row=page.locator('#guestProjectsList li').filter({hasText:'من نسخة سابقة للموقع'});
 await row.waitFor({state:'visible'});
 assert.equal(await page.locator('#guestProjectsList li').count(),2,size.name+': the launch\'s project and the earlier draft');
 assert.equal(await row.locator('a').getAttribute('href'),'/?guest=1&saved=v1');
 await page.close();
 // Opened from there, it is what was saved, to the letter; a reload leaves it so; and the
 // launch's page still knows this visitor as one with no project.
 const old=await G.openGuest(context,ORIGIN,'?guest=1&saved=v1');
 const was=JSON.stringify(rowOfBoxes());
 const shown=()=>old.page.evaluate(()=>JSON.stringify(window.ACS.exportModel()));
 assert.equal(await shown(),was,size.name+': the earlier draft opens unchanged');
 assert.match(await old.page.locator('#acsGuestStatus').textContent(),/مسودة من نسخة سابقة للموقع/);
 assert.equal(await old.page.evaluate(()=>window.ACS_AUTH.storageScope()),'acs_guest_project_v1');
 await old.page.reload();
 await old.page.waitForFunction(()=>window.ACS?.guestWorkspace&&document.getElementById('acsGuestBanner')?.dataset.recovery==='complete',null,{timeout:60000});
 assert.equal(await shown(),was,size.name+': a reload leaves the earlier draft unchanged');
 assert.equal(await old.page.evaluate(()=>localStorage.getItem('acs_guest_has_project_v2')),'0');
 assert.deepEqual([...first.errors,...errors,...old.errors],[]);assert.deepEqual(backend,[],'no backend request');
 await context.close();
}

// Round 4, G: a way in without an account, beside «أنشئ حسابًا». It closes the card and
// opens the visitor's own description, with the focus in it, as «اكتب وصف مبناك» does.
// Launch goal «الكلام» (2026-12-09): a stand-in for the browser's speech recognition, so the
// visitor's microphone button can be pressed and words «heard» (window.__acsVoice.say / end).
function fakeRecognition(){
 class FakeRecognition{constructor(){window.__acsVoice.last=this;}start(){this.started=true;}stop(){this.onend?.();}}
 window.__acsVoice={last:null,
  say(text,final){const result=[{transcript:text}];result.isFinal=final;this.last?.onresult?.({results:[result]});},
  end(){this.last?.onend?.();}};
 window.SpeechRecognition=FakeRecognition;window.webkitSpeechRecognition=FakeRecognition;
}
async function speakTheDescription(page,size){
 const box=page.locator('#descText'),voice=page.locator('#descTextVoice'),note=page.locator('#descTextVoiceNote');
 assert.equal(await voice.textContent(),'تكلّم بدل الكتابة',size.name+': the description has a microphone button');
 assert.equal(await page.locator('#descTextVoice svg').count(),1,size.name+': drawn microphone icon');
 assert.match(await note.textContent(),/ولا يصلنا صوتك/,size.name+': before the first press it says where the voice goes');
 // both read at once: the panel may still be scrolling the description into view
 const [b,v]=await page.evaluate(()=>['descText','descTextVoice'].map(id=>{const r=document.getElementById(id).getBoundingClientRect();return {y:r.y,bottom:r.bottom,height:r.height};}));
 assert.ok(v.y>=b.bottom-1&&v.height>=44,size.name+': it sits under the description, 44 px or more '+JSON.stringify([b,v]));
 await G.press(page,size,'#descTextVoice');
 assert.equal(await voice.getAttribute('data-state'),'listening');
 assert.equal(await page.evaluate(()=>window.__acsVoice.last.lang),'ar-SA');
 await page.evaluate(()=>{window.__acsVoice.say('فيلا من دورين على أرض ٢٠ في ٣٠',true);window.__acsVoice.end();});
 assert.equal(await box.inputValue(),'فيلا من دورين على أرض ٢٠ في ٣٠',size.name+': what was said is written in the description');
 assert.equal(await note.textContent(),'أُضيف كلامك إلى النص. راجعه وعدّل ما تحتاج.');
 assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),true,size.name+': the page does not scroll sideways');
 await box.fill('');
}

async function tryWithoutAccount(browser,size){
 const {context,backend}=await G.guestContext(browser,size,ORIGIN);
 await context.addInitScript(fakeRecognition);
 const {page,errors}=await G.openGuest(context,ORIGIN,'',{landing:true});
 await page.locator('#guestIntro').waitFor({state:'visible'});
 const start=page.locator('#guestIntroStart'),tryIt=page.locator('#guestIntroTry');
 assert.equal((await tryIt.textContent()).trim(),'ارسم مسودتي');
 const [a,b]=[await start.boundingBox(),await tryIt.boundingBox()];
 assert.ok(Math.abs(a.y-b.y)<4&&b.height>=44,size.name+': it stands beside «أنشئ حسابًا» '+JSON.stringify([a,b]));
 await G.press(page,size,'#guestIntroTry');
 await page.locator('#guestIntro').waitFor({state:'detached'});
 await page.waitForFunction(()=>document.activeElement?.id==='descText');
 assert.equal(await page.locator('#descText').isVisible(),true,size.name+': the description is open to write in');
 assert.equal(page.url(),ORIGIN+'/','no account page: the visitor stays on his own draft page');
 await speakTheDescription(page,size);
 assert.deepEqual(errors,[]);assert.deepEqual(backend,[],'no backend request');
 await context.close();
 console.log('PASS '+size.name+': «ارسم مسودتي» with nothing written closes the card and opens the visitor\'s description, which can be spoken');
}

async function run(browser,size){
 const {context,backend}=await G.guestContext(browser,size,ORIGIN);
 const {page,errors}=await G.openGuest(context,ORIGIN,'',{landing:true});
 const intro=page.locator('#guestIntro');
 await intro.waitFor({state:'visible'});
 assert.equal(await page.locator('#guestIntroTitle').textContent(),'صِف مبناك بكلماتك، ونصمّمه لك');
 const text=await intro.textContent();
 for(const words of ['مخطط كل دور','ثلاثي الأبعاد','مجاني خلال الإطلاق التجريبي','مكتب هندسي مرخّص'])
  assert.ok(text.includes(words),size.name+': the card says '+words);
 // Review 2026-12-08 (FM-6): the card shows a villa; what the trial draws is said before it is pressed.
 assert.equal(await page.locator('#guestIntroTrial').textContent(),'نرسم عمارة سكنية أو مستودعًا على جهازك بدون حساب. للبيت أو الفيلا أنشئ حسابًا مجانيًا، وينتقل وصفك معك.');
 assert.equal(await page.locator('#guestIntroTry').getAttribute('aria-describedby'),'guestIntroTrial','read with «ارسم مسودتي»');
 assert.equal(await page.locator('#guestIntroTrial').isVisible(),true,size.name+': and on the screen');
 // Final UI/UX audit FU-03: «أنشئ حسابًا» asks for the new-account card, not sign-in.
 assert.equal(await page.locator('#guestIntroStart').getAttribute('href'),'/?signin=1&signup=1');
 assert.equal(await page.locator('#guestSigninTop').isVisible(),false,'the project bar is hidden behind the welcome');
 assert.equal(await page.getByRole('main').count(),1);
 assert.equal(await page.getByRole('navigation',{name:'خيارات بدء المشروع'}).count(),1);
 assert.equal(await page.locator('#guestSigninTop').getAttribute('href'),'/?signin=1');
 assert.equal(await page.locator('#guestSignin').getAttribute('href'),'/?signin=1','sign-in is always in «•••»');
 assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false,size.name+': no sideways scroll');
 const box=await intro.boundingBox(),vp=page.viewportSize();
 assert.ok(box.y>=0&&box.y+box.height<=vp.height&&box.x>=0&&box.x+box.width<=vp.width,size.name+': the card fits the screen');
 assert.equal(await page.evaluate(()=>window.ACS.guestRenderStats().owner),'hidden',size.name+': the welcome page covers the canvas');
 await showcase(page,size,vp);
 await G.press(page,size,'#guestIntroSample');
 await intro.waitFor({state:'detached'});
 await page.waitForFunction(()=>window.ACS.guestRenderStats().owner==='guest'&&window.ACS.guestRenderStats().draws>0);
 // «دخول» is in the bar wherever the labels still fit beside it (always on a
 // desktop); otherwise it stays in «•••». It never cuts a label.
 if(!size.isMobile)assert.equal(await page.locator('#guestSigninTop').isVisible(),true,size.name+': «دخول» is visible without opening «•••»');
 if(await page.locator('#guestSigninTop').isVisible())assert.deepEqual(await cutLabels(page),[],size.name+': «دخول» cuts no label');
 // The untouched example is saved like any draft; it does not count as a project.
 assert.equal((await page.evaluate(()=>window.ACS.persistence.save('GUEST_TEST'))).ok,true);
 // Left once, it stays away for the rest of this tab's visit: a reload returns to the model.
 await page.reload();
 await page.waitForFunction(()=>document.getElementById('acsGuestBanner')?.dataset.recovery==='complete',null,{timeout:60000});
 assert.equal(await intro.count(),0,size.name+': a reload in the same visit returns to the model');
 await page.close();
 // The next visit (a new tab) of a visitor with no project of their own lands on it again.
 const again=await G.openGuest(context,ORIGIN,'',{landing:true});
 await again.page.locator('#guestIntro').waitFor({state:'visible'});
 assert.match(await again.page.locator('#acsGuestStatus').textContent(),/فيلا تجريبية/,size.name+': the saved example behind the landing is named as the example, not as a restored project');
 assert.equal((await again.page.locator('#guestIntroSample').textContent()).trim(),'تجوّل في الفيلا التجريبية',size.name+': a visitor with no project lands on the showcase again');
 // Owner brief 2026-12-05: the picture is of a villa («مثال من ACS») and the walk opens
 // the sample villa, another design. The button names the building it opens, in the bar's
 // own words, and not «المثال», which under that picture read as a walk through the pictured villa.
 assert.match(await again.page.locator('.guest-intro-picture figcaption').textContent(),/مثال من ACS/);
 assert.match(await again.page.locator('.guest-intro-picture img').getAttribute('alt'),/فيلا/);
 assert.doesNotMatch(await again.page.locator('#guestIntroSample').textContent(),/المثال/,size.name+': the walk is not offered as the pictured villa\'s');
 assert.deepEqual(again.errors,[]);
 await again.page.close();
 // The welcome now fills the screen at both sizes. A click in the
 // desktop header must not pass through to the underlying model.
 const fresh=await G.guestContext(browser,size,ORIGIN);
 const second=await G.openGuest(fresh.context,ORIGIN,'',{landing:true});
 await second.page.locator('#guestIntro').waitFor({state:'visible'});
 if(!size.isMobile){
  await G.tapAt(second.page,size,Math.round(vp.width/2),60);
  assert.ok(await second.page.locator('#guestIntro').isVisible(),'the desktop welcome covers the model');
 }
 await G.press(second.page,size,'#guestIntroClose');
 await second.page.locator('#guestIntro').waitFor({state:'detached'});
 await ownProject(browser,size);
 await savedDraftComesBack(browser,size);
 await beforeTheLaunch(browser,size);
 // Our own links open without it; intro=1 previews it.
 const other=await G.guestContext(browser,size,ORIGIN);
 const linked=await G.openGuest(other.context,ORIGIN,'?guest=1');
 assert.equal(await linked.page.locator('#guestIntro').count(),0,size.name+': ?guest=1 opens straight in');
 const preview=await G.openGuest(other.context,ORIGIN,'?guest=1&intro=1',{landing:true});
 await preview.page.locator('#guestIntro').waitFor({state:'visible'});
 await keyboard(preview.page,size);
 assert.deepEqual([...errors,...second.errors,...linked.errors,...preview.errors],[]);
 assert.deepEqual([...backend,...fresh.backend,...other.backend],[],'no backend request');
 await Promise.all([context.close(),fresh.context.close(),other.context.close()]);
 console.log('PASS '+size.name+': the landing shows the near-real picture with its plan and what ACS does; a visitor with a project sees it once, a saved draft comes back as saved, and a browser of before the launch starts as new with its old draft kept; «دخول» is in view; the keyboard reaches the card first');
}

async function widths(browser){
 // At every phone width «دخول» shows only where no label is cut beside it, with
 // whatever font this machine has; the cut labels are never more than without it.
 const shown=[];
 for(const width of [320,360,375,393,412,430]){
  const size={name:'w'+width,viewport:{width,height:800},isMobile:true,hasTouch:true};
  const {context}=await G.guestContext(browser,size,ORIGIN);
  const {page}=await G.openGuest(context,ORIGIN,'?guest=1');
  const visible=await page.locator('#guestSigninTop').isVisible();
  if(visible){shown.push(width);assert.deepEqual(await cutLabels(page),[],width+'px: «دخول» cuts no label');}
  const before=await cutLabels(page);
  await page.locator('#guestSigninTop').evaluate(n=>{n.hidden=true;});
  assert.deepEqual(await cutLabels(page),before,width+'px: «دخول» never cuts a label that fits without it');
  const height=await page.locator('#acsGuestBanner').evaluate(n=>n.getBoundingClientRect().height);
  assert.ok(height<80,width+'px: the bar stays under 80px ('+height+')');
  await context.close();
 }
 console.log('PASS 320-430px: «دخول» shows where it fits ('+shown.join(', ')+' px) and never cuts a label');
}

// Final audit 2026-12-11 (A-1): at 820 px or less the card covers the page, so a Tab
// past its last control reached buttons under it that nobody could see. Focus that
// leaves the card there closes it, and the focus stands on a control in view. On a
// computer Tab wraps to the visible Close button and keeps the welcome open.
async function tabPastTheCard(browser){
 const last=page=>page.locator('#guestIntro').evaluate(card=>{
  const all=[...card.querySelectorAll('a[href],button:not([disabled]),input,select,textarea,[tabindex]:not([tabindex="-1"])')].filter(n=>n.offsetParent);
  all.at(-1).focus();return all.at(-1).id||all.at(-1).className;
 });
 for(const width of [360,393,820]){
  const size={name:'w'+width,viewport:{width,height:800},isMobile:true,hasTouch:true};
  const {context}=await G.guestContext(browser,size,ORIGIN);
  const {page,errors}=await G.openGuest(context,ORIGIN,'?guest=1&intro=1',{landing:true});
  await page.locator('#guestIntro').waitFor({state:'visible'});
  const from=await last(page);
  await page.keyboard.press('Tab');
  await page.locator('#guestIntro').waitFor({state:'detached',timeout:3000}).catch(()=>{});
  assert.equal(await page.locator('#guestIntro').count(),0,width+'px: a Tab past «'+from+'» closes the card');
  const at=await page.evaluate(()=>{const n=document.activeElement;if(!n||n===document.body)return null;
   n.scrollIntoView({block:'nearest'});const r=n.getBoundingClientRect(),s=getComputedStyle(n);
   return {id:n.id||n.className,shown:r.width>0&&r.height>0&&s.visibility!=='hidden'&&r.bottom>0&&r.top<innerHeight,
    top:document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)?.closest('*')===n||n.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2))};});
  assert.ok(at&&at.shown&&at.top,width+'px: the focus stands on a control in view '+JSON.stringify(at));
  assert.deepEqual(errors,[]);
  await context.close();
 }
 const size={name:'desktop',viewport:{width:1280,height:800}};
 const {context}=await G.guestContext(browser,size,ORIGIN);
 const {page}=await G.openGuest(context,ORIGIN,'?guest=1&intro=1',{landing:true});
 await page.locator('#guestIntro').waitFor({state:'visible'});
 const end=await last(page);
 await page.keyboard.press('Tab');
 await page.waitForTimeout(300);
 assert.equal(await page.locator('#guestIntro').count(),1,'1280px: Tab past the card leaves it open');
 assert.equal(await page.evaluate(()=>document.activeElement.id),'guestIntroClose','desktop focus returns to the visible Close button');
 await page.keyboard.press('Shift+Tab');
 assert.equal(await page.evaluate(()=>document.activeElement.id||document.activeElement.className),end,'desktop reverse Tab returns to the last visible action');
 await context.close();
 console.log('PASS 360-820px: a Tab past the card\'s last control closes it and the focus is on a control in view; a computer keeps it open');
}

async function shapes(browser){
 // A phone on its side has the figure beside the words, and both actions need no
 // scrolling; an upright tablet has the two figures across the top at a size
 // worth looking at, with the words below.
 const box=(page,selector)=>page.locator(selector).evaluate(n=>{const r=n.getBoundingClientRect();return{x:r.x,y:r.y,width:r.width,height:r.height,bottom:r.bottom,right:r.right};});
 for(const viewport of [{width:740,height:360},{width:667,height:375}]){
  const name=viewport.width+'×'+viewport.height;
  const {context}=await G.guestContext(browser,{name,viewport,isMobile:true,hasTouch:true},ORIGIN);
  const {page}=await G.openGuest(context,ORIGIN,'',{landing:true});
  await page.locator('#guestIntro').waitFor({state:'visible'});
  const gallery=await box(page,'.guest-intro-gallery'),text=await box(page,'.guest-intro-text');
  assert.ok(gallery.height>=viewport.height-1&&gallery.width>=viewport.width*.38,name+': the picture stands the full height of the page');
  assert.ok(text.x>=gallery.right-1||text.right<=gallery.x+1,name+': the words stand beside the picture');
  for(const id of ['#guestIntroStart','#guestIntroTry','#guestIntroSample']){
   const b=await box(page,id);
   assert.ok(b.y>=0&&b.bottom<=viewport.height&&b.height>=44,name+': '+id+' is in view without scrolling');
  }
  assert.equal(await page.locator('#guestIntro').evaluate(n=>n.scrollHeight<=n.clientHeight+1),true,name+': nothing is below the fold');
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true,name+': no sideways scroll');
  await context.close();
 }
 for(const viewport of [{width:834,height:1112},{width:1024,height:1366}]){
  const name=viewport.width+'×'+viewport.height;
  const {context}=await G.guestContext(browser,{name,viewport,isMobile:true,hasTouch:true},ORIGIN);
  const {page}=await G.openGuest(context,ORIGIN,'',{landing:true});
  await page.locator('#guestIntro').waitFor({state:'visible'});
  const card=await box(page,'#guestIntro'),picture=await box(page,'.guest-intro-picture img'),plan=await box(page,'.guest-intro-plan img'),text=await box(page,'.guest-intro-text');
  // 480 until the box to write in came under them (owner, 2 January 2027)
  assert.ok(picture.height>=400&&plan.height>=400,name+': both figures are at a size worth looking at ('+Math.round(picture.height)+', '+Math.round(plan.height)+')');
  assert.ok(Math.abs(picture.y-plan.y)<4&&text.y>=Math.max(picture.bottom,plan.bottom),name+': the figures stand side by side above the words');
  assert.ok(card.y>=0&&card.bottom<=viewport.height,name+': the landing fits the page');
  assert.equal(await page.locator('#guestIntro').evaluate(n=>n.scrollHeight<=n.clientHeight+1),true,name+': nothing is below the fold');
  await context.close();
 }
 console.log('PASS a phone on its side and an upright tablet: the figures and both actions are in view');
}

// Outside check 2026-12-29: a new visitor could not tell what it costs or how to reach us. The
// foot of the first page links to it, on every screen, without pushing the first
// page's actions out of view.
async function footLinks(browser){
 const wanted=[['الأسعار','/pricing.html'],['المساعدة','/help.html'],['تواصل معنا','/privacy.html#contact'],['الشروط','/terms.html'],['الخصوصية','/privacy.html']];
 // The last two with wider letters: a device brings its own Arabic font, and GitHub's own put the links under the fold.
 for(const [width,height,letters] of [[320,640],[360,640],[375,667],[393,852],[740,360],[834,1112],[1024,768],[1280,720],[1440,900],[320,640,'"DejaVu Sans"'],[375,667,'"DejaVu Sans"']]){
  const name=width+'×'+height+(letters?' in '+letters:''),phone=width<900;
  const {context}=await G.guestContext(browser,{name,viewport:{width,height},...(phone?{isMobile:true,hasTouch:true}:{})},ORIGIN);
  const {page}=await G.openGuest(context,ORIGIN,'',{landing:true});
  await page.locator('#guestIntro').waitFor({state:'visible'});
  if(letters)await page.evaluate(f=>document.documentElement.style.setProperty('--ui-font',f),letters);
  const at=await page.evaluate(()=>{
   const box=n=>{const r=n.getBoundingClientRect();return {x:r.x,y:r.y,right:r.right,bottom:r.bottom,w:r.width,h:r.height};};
   const card=document.getElementById('guestIntro'),body=document.querySelector('.guest-intro-body');
   return {links:[...document.querySelectorAll('.guest-intro-foot .guest-intro-links a')].map(a=>({name:a.textContent.trim(),href:a.getAttribute('href'),cut:a.scrollWidth>a.clientWidth+1,...box(a)})),
    actions:['guestIntroStart','guestIntroTry'].map(id=>box(document.getElementById(id))),
    others:['guestIntroInstall','guestIntroSample'].map(id=>box(document.getElementById(id))),
    fold:card.scrollHeight<=card.clientHeight+1,sideways:document.documentElement.scrollWidth<=innerWidth,inner:getComputedStyle(body).display!=='contents'};
  });
  assert.deepEqual(at.links.map(l=>[l.name,l.href]),wanted,name+': the foot has the five links');
  for(const l of at.links)assert.ok(l.h>=44&&l.w>=40&&!l.cut,name+': «'+l.name+'» is a target for a finger '+JSON.stringify(l));
  const apart=(a,b)=>a.right<=b.x+.5||b.right<=a.x+.5||a.bottom<=b.y+.5||b.bottom<=a.y+.5;
  const all=[...at.links,...at.others,...at.actions];
  all.forEach((a,i)=>all.slice(i+1).forEach(b=>assert.ok(apart(a,b),name+': no control covers another '+JSON.stringify([a,b]))));
  for(const b of at.actions)assert.ok(b.y>=0&&b.bottom<=height&&b.x>=0&&b.right<=width,name+': both ways in stay in view');
  assert.ok(at.sideways,name+': no sideways scroll');
  if(at.inner)await page.locator('.guest-intro-links a').first().scrollIntoViewIfNeeded();   // a phone on its side: the words scroll beside the picture
  else {assert.ok(at.fold,name+': nothing is below the fold');for(const l of at.links)assert.ok(l.bottom<=height,name+': the links are in view without scrolling');}
  if(!letters&&(width===320||width===1440)){
   await page.locator('.guest-intro-links a').first()[phone?'tap':'click']();
   await page.waitForURL(ORIGIN+'/pricing.html');
   assert.match(await page.locator('main').innerText(),/لا يُحتسب إن لم يكتمل/);
   await page.goBack();await page.locator('#guestIntro').waitFor({state:'visible'});
  }
  await context.close();
 }
 console.log('PASS the foot of the first page links to prices, help, contact, terms and privacy on nine screens, and in wider letters');
}

function head(){
 const html=fs.readFileSync(path.join(G.PUB,'index.html'),'utf8');
 for(const tag of ['name="description"','property="og:title"','property="og:description"','property="og:image"','name="twitter:card"'])
  assert.ok(html.includes(tag),'index.html has '+tag);
 const image=/property="og:image" content="https:\/\/[^/"]+(\/[^"]+)"/.exec(html)[1];
 const bytes=fs.readFileSync(path.join(G.PUB,image));
 assert.ok(bytes[0]===0xff&&bytes[1]===0xd8&&bytes.length<300*1024,'the share image is a JPEG under 300 KB');
 console.log('PASS the page has a description and a share image');
}

// The showcase files are served as they are: plain pictures a phone can load,
// and drawings with nothing in them that runs or calls another site.
function files(){
 const dir=path.join(G.PUB,'showcase');
 for(const [name,limit] of [['villa-aerial-640.jpg',120],['villa-aerial-1080.jpg',260]]){
  const bytes=fs.readFileSync(path.join(dir,name));
  assert.ok(bytes[0]===0xff&&bytes[1]===0xd8&&bytes.length<limit*1024,name+' is a JPEG under '+limit+' KB ('+bytes.length+')');
 }
 for(const [name,limit] of [['villa-aerial-640.webp',62],['villa-aerial-1080.webp',115]]){
  const bytes=fs.readFileSync(path.join(dir,name));
  assert.ok(bytes.toString('latin1',0,4)==='RIFF'&&bytes.toString('latin1',8,12)==='WEBP'&&bytes.length<limit*1024,name+' is a WebP under '+limit+' KB ('+bytes.length+')');
 }
 for(const name of ['villa-plan.svg','villa-plan-preview.svg']){
  const svg=fs.readFileSync(path.join(dir,name),'utf8');
  assert.ok(svg.length<150*1024,name+' is under 150 KB');
  assert.equal(/<script|<image|<foreignObject|\son[a-z]+\s*=|href\s*=\s*["']\s*(?:https?:|\/\/|javascript:)/i.test(svg),false,name+' holds nothing that runs or calls out');
  assert.ok(svg.includes('مخطط الدور الأرضي')&&svg.includes('الفناء')&&svg.includes('مسبح'),name+' is the villa\'s ground plan');
 }
 const sheet=fs.readFileSync(path.join(dir,'villa-plan.svg'),'utf8');
 // Launch round 4: the full sheet speaks Arabic like its picture, so its concept-only
 // stamp is the Arabic line alone (tools/build_showcase_plan_preview.py writes both).
 assert.ok(sheet.includes('>ليست للتنفيذ · الامتثال النظامي والإنشائي غير متحقق<'),'the full sheet keeps its concept-only stamp');
 assert.equal(/NOT FOR CONSTRUCTION|floor plan|>Scale |A-101|ACS plan/.test(sheet),false,'the full sheet has no English title block');
 assert.equal(/نقل مخطط المالك|owner_plan_|فراغ غير مسمى/.test(sheet),false,'the sheet carries no working note of the source project');
 console.log('PASS the showcase picture and plan are plain files of a size a phone can load');
}

(async()=>{
 head();
 files();
 const browser=await PW.launch();
 try{
  for(const size of G.SIZES){await run(browser,size);await tryWithoutAccount(browser,size);}
  await shapes(browser);
  await footLinks(browser);
  await widths(browser);
  await tabPastTheCard(browser);
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exit(1);});
