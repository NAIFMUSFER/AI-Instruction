'use strict';
// Round 4 (testers, 2026-12-06): the visitor's free local draft, in the browser, says
// what it does and does not apply. Served like production (real CSP, every backend
// request aborted), at 1440×900 and on a phone:
//  - the simplified studio (no WebGL) names its field «وصف المبنى»; an empty brief or
//    revision is answered in Arabic, never by the browser's English bubble; a plot too
//    small for the free draft asks for the size in the description (the studio shows no
//    fields) and its designer link carries the visitor's brief, in this browser only;
//  - the 3D page does the same, and lists a stair asked on the east as not applied;
//  - the 2D fallback names its two ways on and what each needs, never says generation is
//    unavailable, and titles its warehouse «مخطط مناطق مبسّط»;
//  - without WebGL the first page keeps its word (outside check, December 2026): the sample
//    villa is its full plan, «ارسم مسودتي» with nothing written leads to the description, and a warehouse is
//    drawn from its description, the very model the 3D page draws;
//  - a zoomed 2D plan scrolls inside its own box: the page and the dialog do not.
// The parser side is test_free_draft_honesty.mjs.
const assert=require('node:assert/strict');
const PW=require('../../tools/pw_chromium.js');
const G=require('./lib_guest_browser.cjs');
const ORIGIN='https://acs-free-draft-honesty.test';
const DESKTOP=G.SIZES.find(s=>s.name==='desktop'),PHONE=G.SIZES.find(s=>s.name==='phone');
const WAREHOUSE='مستودع، المبنى 60×40 م بارتفاع صافي 10 م، الاستلام من الشمال برصيفين، وتخزين بالتات، والشحن من الجنوب بثلاثة أرصفة، ومكتب، بدون صيانة.';
const BASE='عمارة سكنية 3 أدوار، عرض المبنى 20 م وعمقه 25 م، شقتين في كل دور، ';

// Which boxes scroll, and which way, once the plan is zoomed.
const scrolling=page=>page.evaluate(()=>{
 const out={document:{x:document.scrollingElement.scrollWidth>innerWidth+1,y:document.scrollingElement.scrollHeight>innerHeight+1}};
 for(const el of document.querySelectorAll('#acsGuestFallback,#guestSoftwareStudio,#guestPlanDialog,#guestPlanViewport,#guestInlinePlan')){
  const s=getComputedStyle(el),r=el.getBoundingClientRect();
  if(!r.width||!r.height)continue;
  out[el.id]={x:/auto|scroll/.test(s.overflowX)&&el.scrollWidth>el.clientWidth+1,y:/auto|scroll/.test(s.overflowY)&&el.scrollHeight>el.clientHeight+1};
 }
 return out;
});
function contained(seen,box,label){
 assert.ok(seen[box]?.x||seen[box]?.y,label+': the zoomed plan scrolls in its box '+JSON.stringify(seen));
 for(const [id,s] of Object.entries(seen))if(id!==box)assert.ok(!(s.x&&s.y),label+': '+id+' does not scroll both ways '+JSON.stringify(seen));
 assert.deepEqual(seen.document,{x:false,y:false},label+': the page does not scroll');
}

const sizesTable=page=>page.locator('#guestConfirmUnsupported table.guest-confirm-sizes').evaluate(t=>[...t.rows].map(r=>[...r.cells].map(c=>c.textContent)));
// UI review 2026-12-10: a room size asked for sits in a table beside the size drawn, under one line.
function checkSizes(rows,where){
  assert.deepEqual(rows[0],['الغرفة','طلبت','سيُرسم'],where);
  assert.equal(rows.length,2,where);
  assert.deepEqual(rows[1].slice(0,2),['المطبخ','5.75 × 5.50 م صافيًا'],where);
  assert.match(rows[1][2],/^\d+\.\d\d × \d+\.\d\d م صافيًا$/,where);
}
async function studio(){
 const browser=await PW.launch({args:['--disable-webgl']});
 try{
  const {context,backend}=await G.guestContext(browser,DESKTOP,ORIGIN);
  const page=await context.newPage(),errors=[];page.on('pageerror',e=>errors.push(e.message));
  page.setDefaultTimeout(60000);
  const open=async()=>{await page.goto(ORIGIN+'/?guest=1&new=1');await page.locator('#guestSoftwareStudio[data-recovery="complete"]').waitFor();};
  await open();
  assert.equal(await page.locator('#guestSoftwareStudio label[for="descText"]').textContent(),'وصف المبنى','D: the field names a building, whichever kind');
  // F: an empty brief.
  await page.locator('#guestSoftwareSubmit').click();
  const error=page.locator('#guestSoftwareError');
  await error.waitFor({state:'visible'});
  assert.equal(await error.textContent(),'اكتب وصف مبناك أولاً.','F: the studio says it in Arabic');
  assert.deepEqual(await page.evaluate(()=>[document.activeElement.id,document.activeElement.getAttribute('aria-invalid')]),['descText','true']);
  // What the page asks for, it draws: it once asked for «مستودع 40 × 60 م», and then refused those words (checker, 27 December).
  for(const [words,answer] of [['مساء الخير',/^لم تذكر نوع المبنى\. اكتبه مع مقاسه وعدد أدواره، مثل «عمارة سكنية [^«]*» أو «مستودع على أرض 40 × 60 م بأرفف تخزين»/],['كبّر المسبح',/اكتب وصف عمارة أو مستودع كاملًا لنرسمه، أو سجّل مجانًا/]]) {
   await page.locator('#descText').fill(words);await page.locator('#guestSoftwareSubmit').click();
   await page.waitForFunction(source=>new RegExp(source).test(document.getElementById('guestSoftwareError').textContent),answer.source).catch(()=>assert.fail(words+': '+answer));
   // No refusal without something to press (visitor check 2026-12-29).
   assert.ok(await page.locator('#guestSoftwarePrompt :is(#guestSoftwareNext :is(a,button),#guestSoftwareDesigner):visible').count(),words+' has a way on');
  }
  await page.locator('#descText').fill('مستودع على أرض 40 × 60 م بأرفف تخزين');await page.locator('#guestSoftwareSubmit').click();
  await page.locator('#guestSoftwareResult').waitFor();
  assert.equal(await page.locator('#guestSoftwareTitle').textContent(),'المستودع','the words the page itself proposes are drawn');
  await open();
  // C: a plot too small, in a studio with no fields; the designer link carries the brief.
  const brief='عمارة سكنية 3 أدوار على أرض 20 × 25 م، شقتين في كل دور';
  await page.locator('#descText').fill(brief);
  await page.locator('#guestSoftwareSubmit').click();
  await page.waitForFunction(()=>/المصمم بالذكاء الاصطناعي/.test(document.getElementById('guestSoftwareError').textContent));
  const said=await error.textContent();
  // Review 2026-12-09: the smaller-setbacks way on names the smallest size to write.
  assert.match(said,/اكتب في الوصف «عرض المبنى 18 م وعمقه 22 م»، أصغر ما يرسمه المولّد على جهازك بما طلبت، أو مقاساً آخر\./,'C: '+said);
  assert.doesNotMatch(said,/الحقول|الحقل/,'C: the studio never mentions fields it does not show');
  const designer=page.locator('#guestSoftwareDesigner');
  assert.equal(await designer.isVisible(),true,'C: the way to the designer is on the page');
  await Promise.all([page.waitForURL(url=>new URL(url).searchParams.get('signin')==='1'),designer.click()]);
  const carried=await page.evaluate(()=>({session:sessionStorage.getItem('acs_carry_brief'),local:JSON.parse(localStorage.getItem('acs_carry_brief')||'null')}));
  assert.equal(carried.session,brief,'C: this tab carries the brief to sign-up');
  assert.equal(carried.local,null,'no unbound copy for a different account');
  // F: an empty revision.
  await open();
  await page.locator('#descText').fill(BASE+'بدرج مركزي ومطبخ 5.75 × 5.50 م صافيًا');
  await page.locator('#guestSoftwareSubmit').click();
  await page.locator('#guestConfirm').waitFor();
  checkSizes(await sizesTable(page),'the simplified studio');
  assert.match(await page.locator('#guestConfirmUnsupported p').textContent(),/^لن ترسمه المسودة المجانية:$/);
  await page.locator('#guestConfirmDraw').click();
  await page.locator('#guestSoftwareResult').waitFor();
  await page.locator('#guestRevise').click();
  await page.locator('#guestApplyRevision').click();
  await page.locator('#guestRevisionDialog #guestRevisionError').waitFor({state:'visible'});
  assert.equal(await page.locator('#guestRevisionDialog #guestRevisionError').textContent(),'اكتب التعديل الذي تريده أولاً.');
  assert.equal(await page.locator('#guestRevisionDialog').evaluate(d=>d.open),true,'the dialog stays open to write in');
  await page.locator('#guestCancelRevision').click();
  // A change refused in part is given its ways on here too: the part the draft makes, a new description and the designer, both
  // with his description and the change after it (visitor check 2026-12-29).
  const mine=BASE+'بدرج مركزي ومطبخ 5.75 × 5.50 م صافيًا',line='\nالتعديل المطلوب: ',steps=place=>page.locator(place+' :is(a,button):visible').allTextContents();
  const NEXT=['اكتب وصفًا جديدًا','صمّم بالذكاء الاصطناعي (تسجيل مجاني)'],lifts=()=>page.evaluate(()=>JSON.stringify(window.ACS.exportModel().floors).includes('مصعد'));
  await page.locator('#guestRevise').click();await page.locator('#guestRevisionText').fill('احذف المصعد وكبّر المجلس');await page.locator('#guestApplyRevision').click();
  await page.locator('#guestRevisionNext').waitFor({state:'visible'});
  assert.deepEqual(await steps('#guestRevisionNext'),['نفّذ «احذف المصعد» فقط',...NEXT]);assert.equal(await lifts(),true,'nothing is made unasked');
  if(process.env.SHOT)await page.screenshot({path:process.env.SHOT+'/simple-refusal.png'});
  await page.locator('#guestRevisionNext button').first().click();await page.waitForFunction(()=>!JSON.stringify(window.ACS.exportModel().floors).includes('مصعد'));
  assert.match(await page.locator('#guestChangeNote').textContent(),/حذفنا المصعد من كل الأدوار.*لم ننفّذ: «كبر المجلس»/);assert.deepEqual(await steps('#guestChangeNext'),NEXT);
  if(process.env.SHOT)await page.screenshot({path:process.env.SHOT+'/simple-part-done.png'});
  const link=page.locator('#guestChangeNext a');assert.equal(await link.getAttribute('href'),'/?signin=1&signup=1');
  const text=mine+line+'بدون مصعد، كبر المجلس';
  assert.equal(await link.evaluate(way=>{document.addEventListener('click',event=>event.preventDefault(),{once:true});way.click();const brief=sessionStorage.getItem('acs_carry_brief');sessionStorage.removeItem('acs_carry_brief');sessionStorage.removeItem('acs_carry_origin');return brief;}),text,'his description goes with the change');
  await page.locator('#guestChangeNext button').first().click();
  assert.deepEqual(await page.evaluate(()=>[document.activeElement.id,document.activeElement.value,document.activeElement.checkVisibility()]),['descText',text,true],'the description box holds all he wrote');
  await page.locator('#descText').fill('كبّر المجلس');await page.locator('#guestSoftwareSubmit').click();await page.locator('#guestSoftwareNext').waitFor({state:'visible'});
  assert.deepEqual(await steps('#guestSoftwareNext'),NEXT,'the same in the description box');
  await page.locator('#descText').fill('احذف المصعد');await page.locator('#guestSoftwareSubmit').click();await page.locator('#guestReviseAgain').waitFor({state:'visible'});
  assert.match(await error.textContent(),/لم يتغيّر شيء: لا يوجد مصعد/);await page.locator('#guestReviseAgain').click();assert.equal(await page.evaluate(()=>document.activeElement.id),'guestRevisionText');
  await page.locator('#guestCancelRevision').click();
  // I: the zoomed plan scrolls in its box.
  await page.locator('#guestPlan').click();
  await page.locator('#guestPlanDialog[open] #guestPlanViewport svg').waitFor();
  await page.locator('#guestPlanZoom').click();
  contained(await scrolling(page),'guestPlanViewport','I: simplified studio at 1440×900');
  assert.deepEqual(errors,[]);assert.deepEqual(backend,[],'no backend request');
  await context.close();
  console.log('PASS the simplified studio: «وصف المبنى», Arabic for empty fields, no fields it does not show, the brief carried to the designer, the zoom kept in its box');
 }finally{await browser.close();}
}

async function page3d(browser){
 const {context,backend}=await G.guestContext(browser,DESKTOP,ORIGIN);
 const {page,errors}=await G.openGuest(context,ORIGIN,'');
 assert.equal(await page.locator('label[for="descText"]').textContent(),'وصف المبنى','D: the 3D page names the field the same way');
 // F: an empty brief, said where the visitor looks.
 await page.locator('#guestStart').click();
 await page.locator('#guestCreate').click();
 await page.waitForFunction(()=>document.activeElement?.id==='descText');
 await page.locator('#genText').click();
 await page.locator('#guestWarning').waitFor({state:'visible'});
 assert.equal(await page.locator('#guestFeedback').textContent(),'اكتب وصف مبناك أولاً.','F: the 3D page says it in Arabic');
 assert.equal(await page.locator('#guestNext button:visible').textContent(),'اكتب الوصف');
 // A: a stair asked on the east is listed as not applied before anything is drawn.
 await page.locator('#descText').fill(BASE+'والدرج في الطرف الشرقي، ومطبخ 5.75 × 5.50 م صافيًا');
 await page.locator('#genText').click();
 await page.locator('#guestConfirmUnsupported').waitFor({state:'visible'});
 checkSizes(await sizesTable(page),'the 3D page');
 // Final audit 2026-12-11 (UX-5): sizes the draft replaces are accepted by name, and the line
 // under the form names the same buttons (live check: it still said «ارسم»).
 assert.equal(await page.locator('#guestConfirmDraw').textContent(),'ارسم بالمقاسات المقترحة');
 assert.equal(await page.locator('#guestConfirmSizesDesigner').getAttribute('href'),'/?signin=1');
 assert.equal(await page.locator('#status').textContent(),'راجع ما فهمناه، ثم اضغط «ارسم بالمقاسات المقترحة» أو «صمّم بمقاساتي».');
 assert.ok((await page.locator('#guestConfirmUnsupported li').allTextContents()).includes('مقاسات الغرف: تثبّت المسودة المجانية مقاسات الغرف في كل شقة، فتُرسم كما في الجدول أدناه؛ لتغييرها صمّم مع المصمم بالذكاء الاصطناعي'));
 assert.ok((await page.locator('#guestConfirmUnsupported li').allTextContents()).some(t=>t.startsWith('موقع الدرج: طلبت الطرف الشرقي، وتضع المسودة المجانية الدرج والمصعد في وسط المبنى دائماً')),'A: the east stair is not applied, and says so');
 assert.match(await page.locator('#guestConfirm').textContent(),/ثابت في المسودة المجانية/);
 await page.locator('#guestConfirmEdit').click();
 // A guest who rules out a fixed room must explicitly approve a partial drawing or carry the brief on.
 const original=await page.evaluate(()=>window.ACS.exportModel());
 const unchanged=async()=>assert.deepEqual(await page.evaluate(()=>window.ACS.exportModel()),original,'no unapproved drawing replaces the current project');
 await page.locator('#descText').fill(BASE+'ما أبي مجلس ولا مطبخ');
 await page.locator('#genText').click();
 assert.equal(await page.locator('#guestConfirmDraw').textContent(),'ارسم المسودة الجزئية');
 assert.equal(await page.locator('#guestConfirmSizesDesigner').getAttribute('href'),'/?signin=1');
 assert.match(await page.locator('#guestConfirmUnsupported').textContent(),/مجلس الضيوف.*المطبخ/);
 await unchanged();
 await page.locator('#descText').fill(BASE+'مطبخ ومجلس ضيوف');
 assert.equal(await page.locator('#guestConfirm').isVisible(),false,'editing the brief cancels the previous confirmation');
 // What is typed in the fields is used, asked about or said (25 Dec audit): a warehouse.
 await page.locator('#descText').fill('مستودع على أرض 80×50 فيه استلام وتخزين بالتات وشحن');
 await page.locator('#nFloors').fill('2');await page.locator('#bldW').fill('60');
 await page.locator('#genText').click();
 await page.waitForFunction(()=>/كتبت عرض المبنى 60 م دون عمقه/.test(document.getElementById('guestConfirmQuestion').textContent));
 await page.locator('#guestConfirmEdit').click();
 assert.equal(await page.evaluate(()=>document.activeElement.id),'bldD','the question leads to the empty field');
 await page.locator('#bldW').fill('');
 await page.locator('#genText').click();
 const question=page.locator('#guestConfirmQuestion'), answers=page.locator('#guestConfirmChoices .guest-confirm-answer');
 assert.match(await question.textContent(),/^طلبت دورين، وترسم المسودة المجانية المستودع بدور واحد/);
 assert.equal(await page.locator('#guestConfirmDesigner').getAttribute('href'),'/?signin=1');
 await unchanged();
 if(process.env.SHOT)await page.screenshot({path:process.env.SHOT+'/warehouse-storeys.png'});
 await page.locator('#guestConfirmEdit').click();
 assert.equal(await page.locator('#srvPill').isVisible(),false,'no box of three dots that never change');
 await page.locator('#nFloors').fill('');
 // A brief that names no zone stops at a question, never a ready example.
 const custom='أبغى مستودع على أرض 80×50 حسب احتياجي';
 await page.locator('#descText').fill(custom);await page.locator('#genText').click();
 assert.match(await question.textContent(),/ما أقسام المستودع المطلوبة/);
 assert.equal(await page.locator('#guestConfirmDesigner').getAttribute('href'),'/?signin=1');
 assert.equal(await page.locator('#descText').inputValue(),custom);
 await unchanged();
 await page.locator('#guestConfirmEdit').click();
 // Knowing one warehouse zone cannot make a sloping roof drawable on the device.
 const roof='مستودع على أرض 80×50 فيه مكاتب وسقف جملون';
 await page.locator('#descText').fill(roof);await page.locator('#genText').click();
 assert.match(await question.textContent(),/سقف جملون/);
 assert.equal(await page.locator('#guestConfirmDesigner').getAttribute('href'),'/?signin=1');
 assert.equal(await page.locator('#descText').inputValue(),roof);
 await unchanged();
 await page.locator('#guestConfirmEdit').click();
 // A conflict with the form requires a choice.
 await page.locator('#siteW').fill('90');await page.locator('#siteD').fill('70');
 await page.locator('#descText').fill('مستودع على أرض 80×50 فيه تخزين بالتات');await page.locator('#genText').click();
 assert.deepEqual(await page.locator('#guestConfirmChoices [data-key="plot"] button').allTextContents(),['80×50 م من الوصف','90×70 م من الحقل']);
 await unchanged();
 await page.locator('#guestConfirmEdit').click();
 await page.locator('#siteW').fill('');await page.locator('#siteD').fill('');
 // Previously eight ready-made docks replaced the requested five. Two answers keep his words and his count.
 const five='مستودع 40 × 60 م مع 5 أرصفة تحميل';
 await page.locator('#descText').fill(five);await page.locator('#genText').click();
 assert.deepEqual(await answers.allTextContents(),['الأرصفة كلها للاستلام','الأرصفة كلها للشحن']);
 await unchanged();
 await answers.nth(1).click();
 assert.match(await question.textContent(),/أبعاد الأرض أم أبعاد المبنى/);
 const leftToRight = await page.locator('#guestConfirm bdi').evaluateAll(nodes => nodes.map(n => {
  const first = document.createRange(), last = document.createRange();
  first.setStart(n.firstChild,0); first.setEnd(n.firstChild,1);
  last.setStart(n.firstChild,n.textContent.length-1); last.setEnd(n.firstChild,n.textContent.length);
  return [n.textContent, first.getBoundingClientRect().left < last.getBoundingClientRect().left];
 }));
 assert.deepEqual(leftToRight,[['40×60',true],['40×60',true],['40×60',true]]);
 await unchanged();
 await answers.nth(1).click();
 await page.waitForFunction(()=>window.ACS.exportModel()?.meta?.acs_warehouse?.shipping?.count===5);
 const wh=await page.evaluate(()=>window.ACS.exportModel().meta.acs_warehouse);
 assert.equal(wh.receiving,null); assert.equal(wh.shipping.count_source,'brief');
 assert.deepEqual(wh.building_rect.slice(2),[40,60]);assert.notEqual(wh.sample,true);
 assert.equal(await page.locator('#descText').inputValue(),five+'. الأرصفة كلها للشحن. المبنى 40×60 م.');
 await page.evaluate(()=>window.ACS.setProjectPanelOpen(true));await page.locator('#acsTabMake').click();
 // F: an empty revision of the example: the residential sample's (the villa shown first has none).
 await G.showResidential(page);
 if(!await page.locator('#guestReviseExisting').isVisible())await page.locator('#guestTools').click();
 await page.locator('#guestReviseExisting').click();
 await page.locator('#guestApplyRevision').click();
 await page.locator('#guestRevisionError').waitFor({state:'visible'});
 assert.equal(await page.locator('#guestRevisionError').textContent(),'اكتب التعديل الذي تريده أولاً.','F: the revision says it in Arabic');
 await page.locator('#guestCancelRevision').click();
 // I: the zoomed plan scrolls in its box.
 await page.locator('#guestPlan').click();
 await page.locator('#guestPlanDialog[open] #guestPlanViewport svg').waitFor();
 await page.locator('#guestPlanZoom').click();
 contained(await scrolling(page),'guestPlanViewport','I: the 3D page at 1440×900');
 assert.deepEqual(errors,[]);assert.deepEqual(backend,[],'no backend request');
 await context.close();
 console.log('PASS the 3D page: omitted rooms, sizes, storeys and roof are flagged before drawing, conflicts ask, and five docks stay five');
}

async function fallback(browser,size){
 const {context,backend}=await G.guestContext(browser,size,ORIGIN);
 await context.addInitScript(()=>{const original=HTMLCanvasElement.prototype.getContext;
  HTMLCanvasElement.prototype.getContext=function(kind,...args){return /webgl/i.test(kind)?null:original.call(this,kind,...args);};});
 const page=await context.newPage(),errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.goto(ORIGIN+'/');
 await page.waitForFunction(()=>document.getElementById('acsGuestFallback')?.dataset.engineState==='unavailable');
 // FM-5: a first visit draws the landing before anything else, in a browser without the
 // 3D too; the visitor leaves it by its ✕ and finds the schematic under it.
 assert.equal(await G.leaveLanding(page),true,size.name+': the landing is shown on a first visit here too');
 const local=page.locator('#guestFallbackLocal'),signin=page.locator('#guestFallbackSignin');
 assert.deepEqual([await local.textContent(),await local.getAttribute('href')],['مسودة مبسطة على جهازك — بدون حساب','/?guest=1&new=1'],'E: the local way, and that it needs no account');
 assert.deepEqual([await signin.textContent(),await signin.getAttribute('href')],['التصميم بالذكاء الاصطناعي — بعد تسجيل مجاني','/?signin=1'],'E: the AI way, and that it needs a free sign-up');
 assert.doesNotMatch(await page.locator('#acsGuestFallback').innerText(),/غير متاح/,'E: nothing says generation is unavailable');
 assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false,size.name+': the two ways wrap, the page does not widen');
 assert.equal(await page.locator('#guestFallbackTitle').textContent(),'مخطط المبنى');
 await page.locator('[data-plan="warehouse"]').click();
 assert.equal(await page.locator('#guestFallbackTitle').textContent(),'مخطط مناطق مبسّط','H: the warehouse is a simplified zone plan');
 assert.match(await page.locator('#acsGuestFallbackPlan').getAttribute('aria-label'),/مخطط مناطق مبسّط/);
 await page.locator('[data-plan="apartment"]').click();
 assert.equal(await page.locator('#guestFallbackTitle').textContent(),'مخطط المبنى');
 if(size===DESKTOP){
  await page.waitForFunction(()=>document.getElementById('guestApartmentDrawing')?.complete&&document.getElementById('guestApartmentDrawing').naturalWidth>0);
  await page.locator('#guestSheetZoom').click();
  contained(await scrolling(page),'guestInlinePlan','I: the 2D fallback at 1440×900');
 }
 assert.deepEqual(errors,[]);assert.deepEqual(backend,[],'no backend request');
 await context.close();
 console.log('PASS '+size.name+' 2D fallback: both ways named with what each needs, no «unavailable», the warehouse a simplified zone plan');
}

// The model the 3D page draws of the warehouse: what the page without WebGL must draw too.
async function warehouseIn3d(browser){
 const {context}=await G.guestContext(browser,DESKTOP,ORIGIN);
 const {page}=await G.openGuest(context,ORIGIN,'?guest=1&new=1');
 await page.locator('#descText').fill(WAREHOUSE);await page.locator('#genText').click();
 // What the page did not check of his words is shown first («عبارات تحتاج مراجعتك»), and he presses to draw.
 await page.locator('#guestConfirmDraw').click();
 await page.waitForFunction(()=>window.ACS.exportModel()?.meta?.acs_warehouse,null,{polling:200});
 const model=await page.evaluate(()=>window.ACS.exportModel());
 await context.close();
 return model;
}
async function withoutWebgl(browser,size,expected){
 const noGl=()=>{const original=HTMLCanvasElement.prototype.getContext;
  HTMLCanvasElement.prototype.getContext=function(kind,...args){return /webgl/i.test(kind)?null:original.call(this,kind,...args);};};
 const errors=[],shot=(page,name)=>process.env.SHOT?page.screenshot({path:process.env.SHOT+'/no-webgl-'+name+'-'+size.name+'.png'}):null;
 const narrow=async(page,where)=>assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false,size.name+': '+where+' does not widen the page');
 // 1. «تجوّل في الفيلا التجريبية»: the villa of the first page, its whole ground floor.
 {
  const {context,backend}=await G.guestContext(browser,size,ORIGIN);await context.addInitScript(noGl);
  const page=await context.newPage();page.on('pageerror',e=>errors.push(e.message));
  await page.goto(ORIGIN+'/');
  assert.match(await page.locator('#guestIntroTrial').textContent(),/عمارة سكنية أو مستودعًا على جهازك/,'what the first page promises on the device');
  // Pressed before the 3D is known to have failed (the phone), and after it (the desktop).
  if(size===DESKTOP)await page.waitForFunction(()=>document.getElementById('acsGuestFallback')?.dataset.engineState==='unavailable');
  await page.locator('#guestIntroSample').click();
  await page.waitForFunction(()=>document.getElementById('acsGuestFallback')?.dataset.engineState==='unavailable');
  const plan=page.locator('#guestApartmentDrawing');
  await plan.waitFor({state:'visible'});
  assert.equal(await page.locator('[data-plan="villa"]').getAttribute('aria-pressed'),'true',size.name+': the sample villa he asked for is the one shown');
  assert.equal(await plan.getAttribute('src'),'/showcase/villa-plan-preview.svg');
  await page.waitForFunction(()=>document.getElementById('guestApartmentDrawing').naturalWidth>0);
  assert.match(await plan.getAttribute('alt'),/الدور الأرضي/);
  assert.match(await page.locator('#guestSheetFacts').textContent(),/أرض 25 × 36 م.*الدور الأرضي فقط/,size.name+': one floor is drawn, and it says so');
  assert.equal(await page.locator('#guestFullSheet').getAttribute('href'),'/showcase/villa-plan.svg');
  assert.equal(await page.locator('#acsGuestFallbackPlan').isVisible(),false,size.name+': not two rectangles');
  assert.equal(await page.locator('#guestFallbackNative').count(),0);
  await narrow(page,'the villa');await shot(page,'villa');
  const [sheet]=await Promise.all([page.waitForEvent('download'),page.locator('#guestSheetDownload').click()]);
  assert.equal(sheet.suggestedFilename(),'villa-plan.svg');
  assert.match(await page.locator('.guest-fallback-note').textContent(),/عمارتك السكنية أو مستودعك/,size.name+': the simplified draft names both buildings');
  assert.deepEqual(backend,[]);await context.close();
 }
 // 2. «ارسم مسودتي» with nothing written: the description, not a list of examples; a warehouse is drawn from it.
 {
  const {context,backend}=await G.guestContext(browser,size,ORIGIN);await context.addInitScript(noGl);
  const page=await context.newPage();page.on('pageerror',e=>errors.push(e.message));page.setDefaultTimeout(60000);
  await page.goto(ORIGIN+'/');
  if(size===DESKTOP)await page.waitForFunction(()=>document.getElementById('acsGuestFallback')?.dataset.engineState==='unavailable');
  await page.locator('#guestIntroTry').click();
  const ready='#guestSoftwareStudio[data-recovery="complete"]';
  await page.locator(ready).waitFor();
  assert.ok(await page.locator('#descText').isVisible(),size.name+': he can write at once');
  assert.match(await page.locator('#guestSoftwareScope').textContent(),/عمارة أو مستودعًا على جهازك/,size.name+': what is drawn here is said before he writes');
  const submit=async text=>{await page.locator('#descText').fill(text);await page.locator('#guestSoftwareSubmit').click();};
  // A building this page does not draw: both kinds it draws are named, with the way on.
  await submit('مكتب إداري من دورين فيه قاعة اجتماعات');
  await page.locator('#guestSoftwareError').waitFor({state:'visible'});
  assert.match(await page.locator('#guestSoftwareError').textContent(),/العمائر السكنية والمستودعات/);
  assert.ok(await page.locator('#guestSoftwareDesigner').isVisible());
  // A size that may be the land's or the building's is asked with its two answers.
  await submit('مستودع 60×40 م فيه استلام من رصيفين وتخزين بالتات وشحن من ثلاثة أرصفة');
  await page.locator('#guestConfirmQuestion').waitFor({state:'visible'});
  assert.match(await page.locator('#guestConfirmQuestion').textContent(),/أبعاد الأرض أم أبعاد المبنى/);
  assert.deepEqual(await page.locator('.guest-confirm-answer').allTextContents(),['الأرض 60×40 م','المبنى 60×40 م']);
  await page.locator('.guest-confirm-answer').last().click();
  await page.locator('#guestConfirmDraw').click();
  await page.locator('#guestSoftwareResult').waitFor();
  assert.match(await page.locator('#descText').inputValue(),/المبنى 60×40 م\.$/);
  // His own words again, in full: the button returns to the description he wrote.
  await page.locator('#guestRewrite').click();
  await page.waitForFunction(()=>document.activeElement?.id==='descText');
  await submit(WAREHOUSE);
  await page.locator('#guestConfirmDraw').click();
  await page.waitForFunction(()=>window.ACS.exportModel()?.meta?.excluded?.length);
  assert.equal(await page.locator('#guestSoftwarePrompt').isVisible(),false);
  const drawn=await page.evaluate(()=>window.ACS.exportModel());
  assert.deepEqual(drawn.floors,expected.floors,size.name+': the same zones, doors and racks as on the 3D page');
  assert.deepEqual([drawn.site,drawn.levels.map(l=>l.index),drawn.meta.added,drawn.meta.excluded],[expected.site,expected.levels.map(l=>l.index),expected.meta.added,expected.meta.excluded]);
  assert.equal(await page.locator('#guestSoftwareTitle').textContent(),'المستودع');
  assert.match(await page.locator('#guestSoftwareFacts').textContent(),/المبنى 60 × 40 م · دور واحد/);
  assert.equal(await page.locator('#guestSoftwareViewError').isVisible(),false,size.name+': the picture is drawn');
  // What this draft assumed is said beside the drawing, and what he ruled out is named.
  assert.match(await page.locator('#guestChangeNote').textContent(),/لم تذكر أبعاد الأرض، فرسمنا ساحة شاحنات 12 م/);
  await shot(page,'warehouse');
  await page.locator('#guestSoftwareReport summary').click();
  const report=await page.locator('#guestSoftwareReport').innerText();
  for(const said of ['أرصفة الاستلام (2)','أرصفة الصادر (3)','9 باب أفراد ومخرج طوارئ','الارتدادات النظامية غير مطبّقة','ورشة الصيانة'])assert.ok(report.includes(said),size.name+': the report says «'+said+'»');
  await narrow(page,'the warehouse');await shot(page,'warehouse-report');
  await page.locator('#guestPlan').click();
  await page.locator('#guestPlanDialog[open] svg').waitFor();
  const names=await page.evaluate(()=>[...document.querySelectorAll('#guestPlanRoom option')].map(o=>o.textContent).slice(1));
  for(const name of ['أرصفة الاستلام','أرصفة الصادر','تخزين بالتات'])assert.ok(names.some(n=>n.includes(name)),size.name+': «'+name+'» on the plan: '+names.join(' / '));
  assert.match(await page.locator('#guestPlanDialog').innerText(),/مخطط مناطق مبسّط/);
  await shot(page,'warehouse-plan');await page.locator('#guestPlanClose').click();
  // Kept on this device, with what was assumed.
  await page.waitForFunction(()=>document.getElementById('guestSaveStatus').textContent==='محفوظ على هذا الجهاز');
  await page.reload();await page.locator(ready).waitFor();
  assert.deepEqual(await page.evaluate(()=>window.ACS.exportModel()),drawn);
  assert.ok(await page.locator('#guestSoftwareReport').isVisible());
  // Words that name no part of it, and more storeys than one, are asked about: no ready example, and his drawing stays.
  const asked=page.locator('#guestConfirmQuestion');
  for(const [words,question] of [['مستودع من دورين',/^ما أقسام المستودع المطلوبة؟/],
    ['مستودع على أرض 80×50 من دورين فيه استلام وتخزين بالتات وشحن',/^طلبت دورين، وترسم المسودة المجانية المستودع بدور واحد/]]){
   await page.locator('#guestRewrite').click();await submit(words);await asked.waitFor({state:'visible'});
   assert.match(await asked.textContent(),question);
   assert.ok(await page.locator('#guestConfirmDesigner').isVisible(),words+' has a way on');
   await shot(page,'warehouse-asked');await page.locator('#guestConfirmEdit').click();
   assert.deepEqual(await page.evaluate(()=>window.ACS.exportModel()),drawn,words+': nothing is drawn unasked');
  }
  assert.deepEqual(backend,[]);await context.close();
 }
 assert.deepEqual(errors,[]);
 console.log('PASS '+size.name+' without WebGL: the villa is its full plan, the trial leads to the description, and a warehouse is drawn as on the 3D page with what was assumed');
}

(async()=>{
 await studio();
 const browser=await PW.launch();
 try{
  await page3d(browser);
  for(const size of [DESKTOP,PHONE])await fallback(browser,size);
  const warehouse=await warehouseIn3d(browser);
  for(const size of [DESKTOP,PHONE])await withoutWebgl(browser,size,warehouse);
 }finally{await browser.close();}
})().catch(error=>{console.error(error);process.exit(1);});
