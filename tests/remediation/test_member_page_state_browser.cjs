'use strict';
// The signed-in page never freezes, never loses what was typed and never acts on another project
// (whole-product audit, 25 December). Each case is a member's own steps on the shipped page.
// ACS_MEMBER_CASES: the names of the cases to run; ACS_MEMBER_OUTPUT: a folder for screenshots.
const assert=require('node:assert/strict');
const {cases,delay}=require('./lib_member_browser.cjs');
const {roomPoint}=require('./lib_guest_browser.cjs');
const BRIEF='فيلا دورين على أرض 20 × 30 م، مجلس رجال قرب المدخل، صالة عائلية، أربع غرف نوم.';

// What a press would reach: a modal dialog with nothing on screen takes every press of the page.
const pressable=(page,targets)=>page.evaluate(targets=>{
 const under=n=>{const r=n.getBoundingClientRect();return document.elementFromPoint(r.left+r.width/2,r.top+r.height/2);};
 return {hiddenModal:[...document.querySelectorAll('dialog')].filter(d=>d.matches(':modal')&&!d.getClientRects().length).map(d=>d.id||d.className),
  blocked:targets.filter(s=>{const n=document.querySelector(s),e=n&&under(n);return !e||!(n===e||n.contains(e));})};
},targets);

async function questionOpenWhenTheDesignEnds(K,studio){
 const context=await K.device({width:393,height:852,phone:true,studio}),page=await context.newPage();
 await K.signIn(page);await K.design(page,BRIEF);await K.running(page);
 await page.locator('#designWorkspace .cw-ask-start').click();
 await page.locator('#designWorkspace dialog.cw-ask details summary').click();
 await page.locator('#designWorkspace dialog.cw-ask details input').fill('سور حجري منخفض');
 const question=await page.locator('#designWorkspace dialog.cw-ask h2').innerText();
 await K.op('finish');
 if(studio)await K.studio(page);else await page.locator('#cwReviewContent').waitFor({state:'visible',timeout:60000});
 await delay(1200);
 const seen=await pressable(page,studio?['#memberBack','#panelToggle']:['[data-step="1"]','[data-step="3"]']);
 assert.deepEqual(seen.hiddenModal,[],'no question stays open behind the screen');
 assert.deepEqual(seen.blocked,[],'the page takes presses');
 await K.shot(page,'question-'+(studio?'studio':'steps'));
 // his unsent answer waits where he left it
 if(studio)await page.evaluate(()=>document.querySelector('#memberBack').click());
 await page.waitForFunction(()=>!document.querySelector('#designWorkspace').hidden);
 await page.locator('[data-step="1"]').click();
 await page.locator('#designWorkspace .cw-ask-start').click();
 assert.equal(await page.locator('#designWorkspace dialog.cw-ask h2').innerText(),question,'the same question');
 assert.equal(await page.locator('#designWorkspace dialog.cw-ask details input').inputValue(),'سور حجري منخفض','with the answer he was typing');
 assert.deepEqual(context.errors,[]);
}

// His session ends (it was closed on another device) while a question is open: the page hides the
// project behind the sign-in, and the question must not stay modal behind it.
async function questionOpenWhenTheSessionEnds(K){
 let ended=false;
 const context=await K.device({studio:false,change:action=>ended&&/refresh/.test(action)?{status:401,body:{error:{code:'AUTH_INVALID',message_ar:'انتهت الجلسة.'}}}:null}),page=await context.newPage();
 await K.signIn(page);await K.design(page,BRIEF);await K.running(page);
 await page.locator('#designWorkspace .cw-ask-start').click();
 await page.locator('#designWorkspace dialog.cw-ask details summary').click();
 await page.locator('#designWorkspace dialog.cw-ask details input').fill('سور حجري منخفض');
 ended=true;await page.evaluate(async()=>{(await window.ACS_AUTH.freshSession()).expires_at=1;});
 await page.waitForFunction(()=>document.querySelector('#designWorkspace').hidden,null,{timeout:60000});await delay(600);
 await K.shot(page,'session-over');const seen=await pressable(page,['#lgEmail','#lgGo']);
 assert.deepEqual([seen.hiddenModal,seen.blocked],[[],[]],'he can sign in again');
 // he signs in on the same page: the running design is followed again, and his unsent answer waits
 ended=false;await page.locator('#lgPassword').fill('fixture-password');await page.locator('#lgGo').click();
 await page.waitForFunction(()=>!document.querySelector('#designWorkspace').hidden);await K.running(page);
 await page.locator('[data-step="1"]').click();await page.locator('#designWorkspace .cw-ask-start').click();
 assert.equal(await page.locator('#designWorkspace dialog.cw-ask details input').inputValue(),'سور حجري منخفض');
 await K.op('finish');await page.locator('#cwReviewContent').waitFor({state:'visible',timeout:60000});
 assert.deepEqual(context.errors,[]);
}

// What step 1's boxes hold: every one of them, by id.
const boxes=page=>page.evaluate(()=>Object.fromEntries([...document.querySelectorAll('#cwBriefForm input[id],#cwBriefForm select[id],#cwBriefForm textarea[id]')].map(n=>[n.id,n.type==='checkbox'?n.checked:n.value])));
const type=(page,values)=>page.evaluate(values=>{for(const [id,value] of Object.entries(values)){const n=document.getElementById(id);if(n.type==='checkbox')n.checked=value;else n.value=value;for(const kind of ['input','change'])n.dispatchEvent(new Event(kind,{bubbles:true}));}},values);
const TYPED={cwPlotSetbackN:'6',cwPlotCoverage:'55',cwVillaBedrooms:'6',cwVillaMaid:'yes'};

async function readyDesignKeepsHisWords(K){
 const context=await K.device({studio:false}),page=await context.newPage();
 await K.signIn(page);await K.project(page,'مشروعي الأول');
 const words='استراحة عائلية من دور واحد على أرض 25 × 30 م، بمجلسين وحوش واسع.';
 await page.locator('#cwBrief').fill(words);await type(page,TYPED);
 await page.locator('[data-first-ready="villa"]').click();
 await page.waitForFunction(()=>document.querySelector('#cwStatus')?.textContent.includes('فُتح التصميم الجاهز'),null,{timeout:60000});
 assert.equal(await K.projectName(page),'مثال: فيلا عائلية','the ready design opens in a project of its own');
 const there=await boxes(page);
 assert.ok(there.cwBrief.startsWith('مثال جاهز للاختبار'),there.cwBrief);
 for(const id of Object.keys(TYPED))assert.notEqual(there[id],TYPED[id],id+' is not carried into the example');
 await page.locator('#cwProject').selectOption(await page.evaluate(()=>[...document.querySelector('#cwProject').options].find(o=>o.dataset.name==='مشروعي الأول').value));
 await page.waitForFunction(()=>[...document.querySelector('#cwProject')?.selectedOptions||[]][0]?.dataset.name==='مشروعي الأول',null,{timeout:60000});await K.says(page,'مشروعك جاهز');
 const back=await boxes(page);
 assert.equal(back.cwBrief,words,'his words wait in his project');
 for(const [id,value] of Object.entries(TYPED))assert.equal(back[id],value,id+' waits too');
 assert.deepEqual(context.errors,[]);
}
async function readyDesignInAnEmptyProject(K){
 const context=await K.device({studio:false}),page=await context.newPage();
 await K.signIn(page);await K.project(page,'مشروع فارغ');
 // an example's own text is not his words: its ready design opens here
 await page.locator('[data-brief-starter="villa"]').click();
 await page.locator('#cwOpenReady').click();
 await page.waitForFunction(()=>document.querySelector('#cwStatus')?.textContent.includes('فُتح التصميم الجاهز'),null,{timeout:60000});
 assert.equal(await K.projectName(page),'مشروع فارغ');
}
async function editedExampleKeepsFields(K){
 const context=await K.device({studio:false}), page=await context.newPage();
 await K.signIn(page);await K.project(page,'أبعاد أرضي');
 await page.locator('[data-brief-starter="villa"]').click();
 const brief=page.locator('#cwBrief'), original=await brief.inputValue();
 await type(page,{cwWidth:'31'});
 assert.match(await page.locator('#cwStarterReadyText').textContent(),/المثال الأصلي لا يشمل تعديلاتك/);
 assert.equal(await page.locator('#cwOpenReady').textContent(),'افتح التصميم الجاهز في مشروع جديد');
 // A full replacement removes the original design action. An interrupted handoff must not open over that restored draft.
 const mine='عمارة سكنية على أرض 31 × 40 م، أربعة أدوار، ثلاث شقق لكل دور.';
 await brief.fill(mine);
 assert.notEqual(original,mine);
 assert.equal(await page.locator('#cwStarterReady').isVisible(),false);
 await page.evaluate(()=>sessionStorage.setItem('acs_open_example',JSON.stringify({id:'villa',project:window.ACS.projectId,label:'فيلا عائلية'})));
 await page.reload();
 await page.waitForFunction(()=>document.querySelector('#cwStatus')?.textContent.includes('احتفظنا بوصفك ومدخلاتك'),null,{timeout:60000});
 assert.equal(await brief.inputValue(),mine);
 assert.equal((await boxes(page)).cwWidth,'31');
 assert.equal(await page.evaluate(()=>sessionStorage.getItem('acs_open_example')),null);
 assert.deepEqual(context.errors,[]);
}
async function anotherExampleTakesNothingOfTheLast(K){
 const context=await K.device({studio:false}),page=await context.newPage();
 await K.signIn(page);await K.project(page,'مشروع الأمثلة');
 const blank=await boxes(page);
 await page.locator('[data-brief-starter="villa"]').click();await type(page,{...TYPED,cwPlotStreetN:true,cwPlotStreetWidthN:'20'});
 await page.evaluate(()=>document.querySelector('#cwAddRequirement')?.click());
 await page.evaluate(()=>{for(const d of document.querySelectorAll('#cwBriefForm details'))d.open=true;});
 await page.locator('#cwMoreStarters').click();await page.locator('[data-brief-starter="courtyard"]').click();
 assert.match(await page.locator('.cw-starter-preview').innerText(),/يحلّ المثال محلّ وصفك وما كتبته في خانات الأرض والمبنى والغرف/);
 await page.locator('#cwReplaceBrief').click();
 const now=await boxes(page);
 for(const id of [...Object.keys(TYPED),'cwPlotStreetWidthN'])assert.equal(now[id],blank[id],id+' went with the description it was typed for');
 assert.equal(await page.locator('#cwRequirements tr').count(),0);
 await page.reload();await K.says(page,'مشروعك جاهز');
 const again=await boxes(page);
 for(const id of Object.keys(TYPED))assert.equal(again[id],blank[id],id+' does not come back with the draft');
 assert.deepEqual(context.errors,[]);
}
async function readyDesignDuringARun(K){
 const context=await K.device({studio:false}),page=await context.newPage();
 await K.signIn(page);await K.project(page,'فيلا العائلة');
 await K.design(page,BRIEF);await K.running(page);
 await page.locator('[data-step="1"]').click();
 await page.locator('[data-first-ready="villa"]').click();
 await page.locator('#cwPaidConfirm').waitFor({state:'visible'});
 assert.match(await page.locator('#cwPaidConfirmText').innerText(),/تصميمك في مشروع «فيلا العائلة» ما زال جاريًا/);
 await K.shot(page,'example-during-run');
 await page.locator('#cwCancelGenerate').click();await K.idle(page);
 assert.equal(await K.projectName(page),'فيلا العائلة','«إلغاء» leaves him where he is');
 await page.locator('[data-first-ready="villa"]').click();await page.locator('#cwConfirmGenerate').click();
 await page.waitForFunction(()=>document.querySelector('#cwStatus')?.textContent.includes('فُتح التصميم الجاهز'),null,{timeout:60000});
 assert.match(await page.locator('#cwLeftRunning').innerText(),/«فيلا العائلة»/);
 await K.shot(page,'example-left-running');
 await page.locator('#cwLeftBack').click();
 await page.waitForFunction(()=>[...document.querySelector('#cwProject')?.selectedOptions||[]][0]?.dataset.name==='فيلا العائلة',null,{timeout:60000});
 await K.running(page);
 assert.equal(await page.locator('#cwLeftRunning').isVisible(),false,'and the line is gone once he is back');
 await K.op('finish');
 assert.deepEqual(context.errors,[]);
}
async function boxesTravelWithTheDesign(K){
 const context=await K.device({studio:false}),page=await context.newPage();
 await K.signIn(page);await K.project(page,'فيلا بالخانات');
 await page.locator('#cwBrief').fill(BRIEF);
 // typed in the advanced panel, which he then folds away
 await page.locator('#cwQuickToggle').click();
 await type(page,{cwPlotStreetS:true,cwPlotStreetWidthS:'20',cwPlotSetbackS:'6',cwPlotSetbackN:'3',cwPlotCoverage:'55',cwPlotParkingCount:'4',cwVillaMaid:'yes',cwVillaDriver:'yes',cwCity:'الطائف'});
 await page.locator('#cwQuickToggle').click();
 const text=await K.askDesign(page);
 for(const part of ['أضفنا إلى وصفك ما كتبته في خانات الخطوة 1','شارع من الجنوب بعرض 20 م','6 م من الجنوب','3 م من الشمال','55%','4 مواقف سيارات','غرفة خادمة','غرفة سائق','الطائف'])
  assert.ok(text.includes(part),part+' is said before he pays:\n'+text);
 await K.shot(page,'typed-boxes');
 // a box that says otherwise than the words is a question, not a silent choice
 await page.locator('#cwCancelGenerate').click();await K.idle(page);
 await page.locator('#cwQuickToggle').click();await type(page,{cwVillaBedrooms:'6'});
 assert.match(await K.askDesign(page),/تعارض بين الوصف والحقول في غرف النوم: الوصف يذكر 4 والحقل 6/);
 await K.shot(page,'typed-clash');
 await page.locator('#cwEditRequest').click();await K.idle(page);
 assert.equal(await page.locator('#cwVillaBedrooms').isVisible(),true,'«تعديل الطلب» shows the box it asks about');
 await type(page,{cwVillaBedrooms:''});
 await K.askDesign(page);await page.locator('#cwConfirmGenerate').click();await K.running(page);
 const sent=context.sent.findLast(b=>b.action==='design');
 assert.ok(sent.brief.startsWith(BRIEF),'his words come first');
 for(const part of ['ارتداد 3 م من الشمال و6 م من الجنوب.','نسبة البناء لا تزيد على 55% من مساحة الأرض.','4 مواقف سيارات.','غرفة سائق.','المدينة: الطائف.'])assert.ok(sent.brief.includes(part),part+' is sent:\n'+sent.brief);
 await K.op('finish');
 assert.deepEqual(context.errors,[]);
}

// A drawing of a plan, made in the page: a border and straight walls.
const drawing=async(page,name,walls)=>({name,mimeType:'image/png',buffer:Buffer.from((await page.evaluate(walls=>{
 const c=document.createElement('canvas');c.width=900;c.height=700;const g=c.getContext('2d');g.fillStyle='#fff';g.fillRect(0,0,900,700);g.lineWidth=8;g.strokeRect(40,40,820,620);
 for(let i=1;i<walls;i++){g.beginPath();g.moveTo(40+i*820/walls,40);g.lineTo(40+i*820/walls,660);g.stroke();}
 return c.toDataURL('image/png').split(',')[1];},walls)),'base64')});
const sourceSays=(page,text)=>page.waitForFunction(t=>document.querySelector('#cwSourceStatus').textContent.includes(t),text);
// Beside an uploaded plan the rooms' and the land's boxes are off the page: what they hold goes with
// the drawing and is said; a box his words overrule is named, never dropped in silence.
async function boxesTravelWithAnUploadedPlan(K){
 const context=await K.device({studio:false}),page=await context.newPage();
 await K.signIn(page);await K.project(page,'مخطط وخانات');
 await page.locator('#cwBrief').fill('فيلا دورين على أرض 20 × 30 م كما في مخططي المرفق، أربع غرف نوم.');
 await page.locator('#cwQuickToggle').click();
 await type(page,{cwPlotStreetS:true,cwPlotStreetWidthS:'20',cwPlotCoverage:'55',cwVillaDriver:'yes',cwVillaBedrooms:'6'});
 await page.locator('#cwStartMode').selectOption('upload');await page.locator('#cwSourceScale').selectOption('written');await page.locator('#cwSourceNorth').selectOption('up');
 await page.locator('#cwTypeChips [data-type="villa"]').click();
 await page.locator('#cwPlanFile').setInputFiles(await drawing(page,'plan.png',4));await sourceSays(page,'المعاينة جاهزة');
 await page.locator('#cwSaveSource').click();await sourceSays(page,'حُفظ الأصل');
 const text=await K.askDesign(page);
 for(const part of ['أضفنا إلى وصفك ما كتبته في خانات الخطوة 1','شارع من الجنوب بعرض 20 م','55%','غرفة سائق','وأخذنا بوصفك لا بالخانة في غرف النوم'])assert.ok(text.includes(part),part+' is said before he pays:\n'+text);
 await K.shot(page,'upload-boxes');
 await page.locator('#cwConfirmGenerate').click();await K.running(page);
 const sent=context.sent.findLast(b=>b.action==='design');
 assert.ok(sent.source_id,'the drawing goes with it');
 for(const part of ['غرفة سائق.','نسبة البناء لا تزيد على 55% من مساحة الأرض.'])assert.ok(sent.brief.includes(part),part+' is sent:\n'+sent.brief);
 assert.ok(!/6 غرف نوم/.test(sent.brief),sent.brief);
 await K.op('finish');await K.designSaved(page);await K.idle(page);
 // The drawing alone, «فيلا» chosen (third release's check, 26 Dec 2026): the villa's boxes were named
 // «لا تخص نوع مبناك» beside «نوع المبنى: فيلا، كما اخترته», and never sent.
 await K.project(page,'مخطط بلا وصف');
 if(!await page.locator('#cwVillaBedrooms').isVisible())await page.locator('#cwTypeChips [data-type="villa"]').click();
 if(!await page.locator('#cwVillaBedrooms').isVisible())await page.locator('#cwQuickToggle').click();
 await type(page,{cwVillaDriver:'yes',cwVillaBedrooms:'6'});
 await page.locator('#cwStartMode').selectOption('upload');await page.locator('#cwSourceScale').selectOption('written');await page.locator('#cwSourceNorth').selectOption('up');
 await page.locator('#cwPlanFile').setInputFiles(await drawing(page,'plan.png',5));await sourceSays(page,'المعاينة جاهزة');
 await page.locator('#cwSaveSource').click();await sourceSays(page,'حُفظ الأصل');
 await page.locator('#cwBrief').fill('');
 const told=await K.askDesign(page);
 for(const part of ['نوع المبنى: فيلا','أضفنا إلى طلبك ما كتبته في خانات الخطوة 1','6 غرف نوم','غرفة سائق'])assert.ok(told.includes(part),part+' is said before he pays:\n'+told);
 assert.doesNotMatch(told,/لا تخص نوع مبناك|وصفك/);
 await K.shot(page,'upload-no-words');
 await page.locator('#cwConfirmGenerate').click();await K.running(page);
 const alone=context.sent.findLast(b=>b.action==='design');assert.notEqual(alone,sent);
 for(const part of ['6 غرف نوم','غرفة سائق.'])assert.ok(alone.brief.includes(part),part+' is sent:\n'+alone.brief);
 await K.op('finish');
 assert.deepEqual(context.errors,[]);
}
// He types the land, then presses «مستودع»: the land's and the rooms' boxes leave the page. What they hold
// of the land goes with either way on, and the rooms of a home are named (second check, 26 Dec 2026).
async function boxesTravelWithAnotherType(K){
 const context=await K.device({studio:false}),page=await context.newPage();
 const BRIEF='مستودع على أرض 60 × 80 م بارتفاع صافٍ 10 م مع رصيفي تحميل ومكتب صغير، دور واحد.';
 const open=()=>page.locator('#cwPlotCoverage').evaluate(n=>{for(let a=n.parentElement;a;a=a.parentElement)if(a.tagName==='DETAILS')a.open=true;});
 await K.signIn(page);await K.project(page,'مستودع وخانات');
 await page.locator('#cwQuickToggle').click();await open();
 await type(page,{cwPlotStreetN:true,cwPlotStreetWidthN:'40',cwPlotSetbackN:'10',cwPlotCoverage:'50',cwPlotParkingCount:'8',cwUnits:'8',cwCity:'الدمام'});
 assert.equal(await page.locator('#cwPlotCoverage').isVisible(),true,'he sees the box he fills');
 await page.locator('#cwTypeChips [data-type="warehouse"]').click();await page.locator('#cwBrief').fill(BRIEF);
 assert.equal(await page.locator('#cwPlotCoverage').isVisible(),false,'the type takes it off the page');
 const LAND=['شارع من الشمال بعرض 40 م.','ارتداد 10 م من الشمال.','نسبة البناء لا تزيد على 50% من مساحة الأرض.','8 مواقف سيارات.','المدينة: الدمام.'];
 let text=await K.askDesign(page);
 for(const part of [...LAND,'لا تخص نوع مبناك: 8 شقق في المبنى كله.'])assert.ok(text.includes(part),part+' is said before he pays:\n'+text);
 await K.shot(page,'other-type');await page.locator('#cwConfirmGenerate').click();await K.running(page);
 const sent=context.sent.findLast(b=>b.action==='design');
 assert.ok(sent.brief.startsWith(BRIEF),sent.brief);for(const part of LAND)assert.ok(sent.brief.includes(part),part+' is sent:\n'+sent.brief);
 assert.ok(!sent.brief.includes('شقق'),sent.brief);
 await K.op('finish');await K.designSaved(page);await K.idle(page);
 // the quick generator, in a project of its own
 await K.project(page,'مستودع سريع');if(!await page.locator('#cwConfirmed').isVisible())await page.locator('#cwQuickToggle').click();
 await open();await type(page,{cwPlotStreetN:true,cwPlotStreetWidthN:'40',cwPlotCoverage:'50',cwWidth:'60',cwDepth:'80',cwLevels:'1'});
 await page.locator('#cwTypeChips [data-type="warehouse"]').click();await page.locator('#cwBrief').fill(BRIEF);
 await page.locator('#cwConfirmed').check();await page.locator('#cwBriefForm button[type=submit]').click();
 await page.locator('[data-option]').first().waitFor({state:'visible'});await page.locator('[data-option]').first().click();
 await page.locator('#cwPaidConfirm').waitFor({state:'visible'});text=await page.locator('#cwPaidConfirm').innerText();
 for(const part of [LAND[0],LAND[2]])assert.ok(text.includes(part),part+' in '+text);
 await K.shot(page,'other-type-quick');await page.locator('#cwConfirmGenerate').click();
 for(let i=0;i<200&&!context.calls.some(c=>/^generate /.test(c));i++)await K.delay(100);
 const quick=context.sent.findLast(b=>b.action==='generate');assert.ok(quick.brief.includes(LAND[2]),quick.brief);assert.equal(quick.plot,undefined);
 // named to the server as his own entry, so the plan is held to them as after a full design
 for(const part of [LAND[0],LAND[2]])assert.ok((quick.typed_lines||[]).some(l=>l.includes(part)),part+' in '+JSON.stringify(quick.typed_lines));
 assert.match(context.calls.find(c=>/^generate /.test(c))||'',/^generate 20\d$/,context.calls.slice(-4).join(', '));
 assert.deepEqual(context.errors,[]);
}
// A box of the land that says otherwise than the words is asked about on both ways on.
async function theLandsBoxesAreComparedWithTheWords(K){
 const context=await K.device({studio:false}),page=await context.newPage();
 await K.signIn(page);await K.project(page,'أرض متعارضة');
 await page.locator('#cwBrief').fill('فيلا دورين على أرض 20 × 30 م، ارتداد 3 م من كل الجهات، نسبة البناء 50%، على شارع شمالي، مجلس رجال قرب المدخل وصالة ومطبخ.');
 await page.locator('#cwQuickToggle').click();
 await type(page,{cwPlotStreetN:false,cwPlotStreetW:true,cwPlotCoverage:'70',cwPlotSetbackE:'2',cwLevels:'3'});
 // while he sees the boxes, each one is a question; folded away, his words win and the boxes are named
 let text=await K.askDesign(page);
 for(const clash of ['في جهة الشارع: الوصف يذكر الشمال والحقل الغرب','في نسبة البناء: الوصف يذكر 50% والحقل 70%','في ارتداد الشرق: الوصف يذكر 3 م والحقل 2 م'])assert.ok(text.includes('تعارض بين الوصف والحقول '+clash),clash+'\n'+text);
 await K.shot(page,'land-clash');await page.locator('#cwCancelGenerate').click();await K.idle(page);
 await page.locator('#cwQuickToggle').click();text=await K.askDesign(page);
 assert.match(text,/أخذنا بوصفك لا بالخانة في عدد الأدوار، جهة الشارع، ارتداد الشرق، نسبة البناء\./);assert.doesNotMatch(text,/تعارض/);
 await page.locator('#cwCancelGenerate').click();await K.idle(page);
 // the quick generation asks the same in its own confirmation, and never stops at a box: it takes the boxes
 await page.locator('#cwQuickToggle').click();await type(page,{cwWidth:'20',cwDepth:'30',cwLevels:'2'});
 await page.locator('#cwConfirmed').check();await page.locator('#cwBriefForm button[type=submit]').click();
 await page.locator('[data-option]').first().waitFor({state:'visible'});await page.locator('[data-option]').first().click();
 await page.locator('#cwPaidConfirm').waitFor({state:'visible'});text=await page.locator('#cwPaidConfirm').innerText();
 for(const clash of ['في نسبة البناء: الوصف يذكر 50% والحقل','يأخذ التوليد السريع بما في الخانات'])assert.ok(text.includes(clash),clash+' in '+text);
 assert.doesNotMatch(text,/صحّح أحدهما|يحسم هذا بنفسه/);assert.equal(await page.locator('#cwConfirmGenerate').innerText(),'ابدأ بما في الخانات');
 await K.shot(page,'land-clash-quick');await page.locator('#cwEditRequest').click();await K.idle(page);
 assert.equal(await page.locator('#cwBrief').isVisible(),true,'the way back is to his description');
 // his yes goes with the start, and the server takes it
 await page.locator('#cwBriefForm button[type=submit]').click();await page.locator('[data-option]').first().waitFor({state:'visible'});await page.locator('[data-option]').first().click();
 await page.locator('#cwPaidConfirm').waitFor({state:'visible'});await page.locator('#cwConfirmGenerate').click();
 for(let i=0;i<200&&!context.calls.some(c=>/^generate /.test(c));i++)await K.delay(100);
 assert.match(context.calls.find(c=>/^generate /.test(c))||'',/^generate 20\d$/,context.calls.slice(-4).join(', '));
 const quick=context.sent.findLast(b=>b.action==='generate');assert.equal(quick.plot.max_coverage,.7);
 assert.ok(quick.as_written.some(t=>t.startsWith('تعارض بين الوصف والحقول في نسبة البناء')),JSON.stringify(quick.as_written));
 assert.deepEqual(context.errors,[]);
}
// page_ui3#0: a corrected drawing was ignored, or went to the floor above the one it corrects.
async function theCorrectedPlanIsTheOneRead(K){
 const context=await K.device({studio:false}),page=await context.newPage();
 await K.signIn(page);await K.project(page,'مخطط مصحح');
 const note=text=>page.waitForFunction(t=>document.querySelector('#cwSourceStatus').textContent.includes(t),text);
 const choose=async(name,walls)=>{await page.locator('#cwPlanFile').setInputFiles(await drawing(page,name,walls));await note('المعاينة جاهزة');};
 const save=async(name,walls)=>{await choose(name,walls);await page.locator('#cwSaveSource').click();await note('حُفظ الأصل');};
 const rows=()=>page.evaluate(()=>[0,1].map(i=>document.querySelector('#cwFloorSource'+i).selectedOptions[0]?.textContent));
 await page.locator('#cwBrief').fill('فيلا سكنية من دورين على أرض 20 × 30 م كما في مخططي المرفق.');
 await page.locator('#cwQuickToggle').click();
 for(const [box,value] of [['#cwWidth','20'],['#cwDepth','30'],['#cwLevels','2']])await page.locator(box).fill(value);
 await page.locator('#cwStartMode').selectOption('upload');await page.locator('#cwSourceScale').selectOption('written');await page.locator('#cwSourceNorth').selectOption('up');
 await page.locator('#cwTypeChips [data-type="villa"]').click();
 await save('old.png',3);await note('ورُبط بالدور الأرضي');
 // chosen and seen in the preview, not saved: neither way on reads the old drawing instead
 await choose('new.png',5);
 await page.locator('#cwDesignFull').click();await K.says(page,'ملف «new.png» لم يُحفظ في المشروع');
 assert.equal(await page.locator('#cwPaidConfirm').isVisible(),false,'nothing is confirmed over an unsaved file');
 await page.locator('#cwConfirmed').check();await page.locator('#cwBriefForm button[type=submit]').click();await K.says(page,'ملف «new.png» لم يُحفظ في المشروع');
 // saved: its floor is said, and one press puts it in place of the drawing it corrects
 await page.locator('#cwSaveSource').click();await note('ورُبط بالدور الأول');
 assert.match(await page.locator('#cwFloorAsk').innerText(),/«new\.png» مربوط بالدور الأول\. إن كان تصحيحًا/);
 await page.locator('#cwFloorAsk').scrollIntoViewIfNeeded();await K.shot(page,'plan-correction');
 await page.locator('#cwFloorAsk button',{hasText:'بدل «old.png» في الدور الأرضي'}).click();
 assert.deepEqual(await rows(),['new.png','اختر صفحة أو صورة']);assert.equal(await page.locator('#cwFloorAsk').isVisible(),false);
 assert.match(await K.askDesign(page),/المخطط: «new\.png»\./);await K.shot(page,'plan-named');
 await page.locator('#cwCancelGenerate').click();await K.idle(page);
 // every floor has its drawing: a further one is said to belong to none
 await save('upper.png',4);await note('ورُبط بالدور الأول');
 await save('upper2.png',6);await note('ولم يُربط بأي دور');
 assert.match(await K.askDesign(page),/أما «upper2\.png» فمحفوظ في مشروعك ولن يُستخدم/);await page.locator('#cwCancelGenerate').click();await K.idle(page);
 await page.locator('#cwFloorAsk button',{hasText:'بدل «upper.png» في الدور الأول'}).click();
 assert.deepEqual(await rows(),['new.png','upper2.png']);
 await page.locator('#cwConfirmed').check();await page.locator('#cwBriefForm button[type=submit]').click();
 await K.says(page,'الدور الأرضي من «new.png»، الدور الأول من «upper2.png»');
 await page.locator('#cwGenerateSource').click();await page.locator('#cwPaidConfirm').waitFor({state:'visible'});
 assert.match(await page.locator('#cwPaidConfirm').innerText(),/المخططات: الدور الأرضي من «new\.png»، الدور الأول من «upper2\.png»\./);
 await page.locator('#cwCancelGenerate').click();await K.idle(page);
 await page.locator('[data-step="1"]').click();await K.askDesign(page);await page.locator('#cwConfirmGenerate').click();await K.running(page);
 const names=await page.evaluate(()=>Object.fromEntries([...document.querySelectorAll('#cwSavedSource option')].map(o=>[o.value,o.textContent])));
 assert.deepEqual(context.sent.findLast(b=>b.action==='design').source_read.floors.map(f=>names[f.source_id]),['new.png','upper2.png']);
 await K.op('finish');
 assert.deepEqual(context.errors,[]);
}
// Every box of step 1 a villa uses, away from its blank value, saved and read back in a browser that never held it.
const VILLA_BOXES={cwWidth:'24',cwDepth:'32',cwLevels:'2',cwBldWidth:'12',cwBldDepth:'16',cwVillaBedrooms:'5',cwVillaMaster:'all',cwVillaBathrooms:'9',cwVillaMaid:'yes',cwVillaDriver:'yes',cwGuests:'separate',cwCity:'أبها',
 cwPlotStreetW:true,cwPlotStreetWidthW:'25',cwPlotStreetN:true,cwPlotStreetWidthN:'15',cwPlotFront:'W',cwPlotSetbackN:'2.5',cwPlotSetbackE:'4',cwPlotSetbackS:'2.5',cwPlotSetbackW:'6',cwPlotCoverage:'45',cwPlotParkingCount:'3'};
async function theBoxesComeBackOnAnotherDevice(K){
 const first=await K.device({studio:false}),page=await first.newPage();
 await K.signIn(page);await K.project(page,'فيلا على جهازين');
 await page.locator('#cwBrief').fill('فيلا سكنية، مجلس رجال قرب المدخل وصالة ومطبخ.');
 await page.locator('#cwQuickToggle').click();
 for(const [id,value] of Object.entries(VILLA_BOXES))await type(page,{[id]:value});
 const typed=await boxes(page);
 for(const [id,value] of Object.entries(VILLA_BOXES))assert.equal(typed[id],value,id+' is typed');
 await page.locator('#cwConfirmed').check();await page.locator('#cwBriefForm button[type=submit]').click();
 await page.locator('[data-step-panel="2"] [data-option]:not([disabled])').first().click();
 await page.locator('#cwPaidConfirm').waitFor({state:'visible'});await page.locator('#cwConfirmGenerate').click();
 await page.waitForFunction(()=>/حُفظت|مسودة/.test(document.querySelector('#cwStatus')?.textContent||''),null,{timeout:90000});await K.idle(page);
 const second=await K.device({studio:false}),there=await second.newPage();
 await K.signIn(there,'فتحنا مشروعك');await K.idle(there);
 const back=await boxes(there);
 // the uploaded drawing's boxes are filled when its list arrives, and hold nothing typed here
 for(const id of Object.keys(typed))if(!['cwConfirmed'].includes(id)&&!/^cw(Read|Requirement|FloorSource)/.test(id))assert.equal(back[id],typed[id],id+' comes back');
 assert.deepEqual([...first.errors,...second.errors],[]);
}
// page_ui3#3: the note he had carried to his edit waited again on the version that carried it out.
async function notesStayWithTheirVersion(K){
 const context=await K.device(),page=await context.newPage();
 await K.signIn(page);await K.project(page,'ملاحظات');await K.design(page,BRIEF);await K.running(page);await K.op('finish');
 await K.studio(page);await K.idle(page);
 const note=async text=>{
  await page.evaluate(()=>{if(!document.getElementById('bNoteMode').classList.contains('active'))document.getElementById('bNoteMode').click();});
  const at=await roomPoint(page);assert.ok(at);await page.mouse.click(at.x,at.y);await page.locator('#noteModal.on').waitFor();
  await page.locator('#nmText').fill(text);await page.locator('#nmSave').click();};
 const carry=()=>page.evaluate(()=>document.getElementById('bNotesApply').click()),notes=()=>page.evaluate(()=>window.ACS.engineerNotes().map(n=>n.text));
 await note('وسّع هذه الغرفة مترًا واحدًا');
 await page.locator('#cwChat').evaluate(n=>{n.value='غيّر اسم المجلس إلى مجلس الرجال.';});
 await carry();
 let box=await page.locator('#cwChat').inputValue();
 assert.ok(box.startsWith('غيّر اسم المجلس إلى مجلس الرجال.\n')&&box.includes('وسّع هذه الغرفة مترًا واحدًا'),'his own words stay, the note after them: '+box);
 await carry();assert.equal(await page.locator('#cwChat').inputValue(),box,'carried once');
 // «اطلب إصلاحها بالكتابة» writes after what is in the box: it used to take its place.
 const fix=()=>page.evaluate(()=>[...document.querySelectorAll('#cwIssues button')].find(b=>b.textContent==='اطلب إصلاحها بالكتابة').click());
 await fix();const asked=await page.locator('#cwChat').inputValue();
 assert.ok(asked.startsWith(box+'\nعالج الملاحظة التالية'),'the review note after his words and his note: '+asked);
 await fix();assert.equal(await page.locator('#cwChat').inputValue(),asked,'asked once');
 const send=async()=>{
  const version=await page.evaluate(()=>window.ACS.memberStudioState().revision);
  await page.evaluate(()=>document.getElementById('cwChatSubmit').click());await page.locator('#cwPaidConfirm').waitFor({state:'visible'});await page.locator('#cwConfirmGenerate').click();
  await page.waitForFunction(v=>window.ACS.memberStudioState().revision!==v,version,{timeout:120000});await K.idle(page);};
 await send();
 assert.deepEqual(await notes(),[],'the version that carries it out starts without it');
 assert.equal(await page.locator('#cwChat').inputValue(),'','and what he sent is not left in the box, to be sent again before his next request');
 await note('أضف نافذة هنا');await page.locator('#cwChat').evaluate(n=>{n.value='';});await carry();
 box=await page.locator('#cwChat').inputValue();assert.ok(box.includes('أضف نافذة هنا')&&!box.includes('وسّع هذه الغرفة'),box);
 // Third release's check: moved to the box, then written over there. It was never sent, and it left
 // the list with the next version without a word.
 await page.locator('#cwChat').evaluate(n=>{n.value='غيّر اسم المجلس إلى مجلس الضيوف.';});await send();
 assert.deepEqual(await notes(),['أضف نافذة هنا'],'a note that was not in what he sent still waits');
 await carry();await send();
 assert.deepEqual(await notes(),[],'sent at last, it is in that version');
 // A version that did only part of what he asked says so, and the note it left still waits, with his words in the
 // box: both were gone while the page said it was not done (checker, 26 December).
 await note('وسّع المطبخ إلى 9 × 8 م');await page.locator('#cwChat').evaluate(n=>{n.value='غيّر اسم المجلس إلى مجلس الأهل.';});await carry();
 box=await page.locator('#cwChat').inputValue();await send();
 // The line is written after the new version is on the page and compared: waited for, not read in between.
 await page.waitForFunction(()=>/لم يُنفَّذ كل طلبك: مقاس «[^»]*مطبخ[^»]*»/.test(document.querySelector('#cwStatus')?.textContent),null,{timeout:30000}).catch(async()=>assert.fail(await K.status(page)));
 assert.deepEqual(await notes(),['وسّع المطبخ إلى 9 × 8 م'],'the part that was not done still waits');
 assert.equal(await page.locator('#cwChat').inputValue(),box,'and what he sent is there to ask again');
 await K.shot(page,'notes-partial');
 assert.deepEqual(context.errors,[]);
}

// member_journey#2 and the checker's «the description changed» said when it did not: step 1 says
// that a run does not take what is changed now, and the end says it only when he changed something.
async function runTakesTheWordsOfItsStart(K){
 const context=await K.device({studio:false}),page=await context.newPage();
 const step1=()=>page.locator('[data-step="1"]').click(),line=()=>page.locator('#cwBriefRunning');
 await K.signIn(page);await K.project(page,'تصميم وأنا أكتب');
 assert.equal(await line().isVisible(),false,'nothing runs yet');
 await type(page,{cwVillaMaid:'yes'});await K.design(page,BRIEF);await K.running(page);await step1();
 assert.equal(await line().isVisible(),true,'the line is on the screen, not only in the page');
 assert.match(await line().innerText(),/بوصفك كما كان عند البدء.*لا يدخل فيه.*محفوظًا/,'said beside the description');
 await line().scrollIntoViewIfNeeded();await K.shot(page,'run-words');
 // a word typed and taken back is no change, and a page opened again still knows it
 await page.locator('#cwBrief').fill(BRIEF+' مع مسبح.');await page.reload();await K.running(page);await step1();
 await page.locator('#cwBrief').fill(BRIEF);
 await K.op('finish');await K.designSaved(page);
 assert.ok(!/غيّرت الوصف/.test(await K.status(page)),'the same words: '+await K.status(page));
 await step1();assert.equal(await line().isVisible(),false);assert.equal(await page.locator('#cwBrief').inputValue(),BRIEF);
 // typed after the start: said at the end and kept
 await K.design(page);await K.running(page);await step1();await page.locator('#cwBrief').fill(BRIEF+' مع مسبح.');
 await K.op('finish');await K.says(page,'غيّرت الوصف أو الخانات أثناء العمل');
 await step1();assert.equal(await line().isVisible(),true);assert.match(await line().innerText(),/ليس في النسخة الجديدة/);assert.equal(await page.locator('#cwBrief').inputValue(),BRIEF+' مع مسبح.','his later words wait for the next design');
 await line().scrollIntoViewIfNeeded();await K.shot(page,'run-words-changed');
 // on another device an older draft gives way to the words of the version the run made, and that is said
 const there=await (await K.device({studio:false})).newPage();await K.signIn(there);await K.idle(there);
 await there.locator('[data-step="1"]').click();await there.locator('#cwBrief').fill('استراحة صغيرة قديمة.');
 await K.design(page);await K.running(page);
 await there.reload();await K.running(there);await K.op('finish');await K.says(there,'بدأ هذا التصميم من جهاز آخر');
 assert.ok(!/غيّرت الوصف/.test(await K.status(there)),await K.status(there));
 // the version's words hold the line his box added: it is not lost there, and asking again adds nothing
 assert.equal(await there.locator('#cwBrief').inputValue(),BRIEF+' مع مسبح.\nغرفة خادمة.','the words of the version');
 await there.locator('[data-step="1"]').click();const again=await K.askDesign(there);assert.ok(!/أضفنا إلى وصفك|تعارض/.test(again),'nothing to add to words that say it: '+again);
 assert.deepEqual(context.errors,[]);
}

// The villa the designer's stand-in builds, in words: a design of these has nothing that stops its approval.
const BUILT='فيلا سكنية من دورين وملحق علوي على أرض ٢٠×٣٠ م، مجلس رجال قرب المدخل، أربع غرف نوم ومصعد.';
const refusal=(code,message)=>({status:409,body:{ok:false,error:{code,message}}});
// A finished design of his own, on its step 3 (the studio's files left out).
const reviewed=async(K,page,name,brief=BRIEF)=>{
 await K.signIn(page);await K.project(page,name);await K.design(page,brief);await K.running(page);
 await K.op('finish');await K.designSaved(page);await K.idle(page);await page.locator('[data-step="3"]').click();
};

// page_ui2#3: the reason stood a quarter of a second, then «الأقفال المحفوظة…» took its place.
async function aRefusedLockKeepsItsReason(K){
 const why='القفل لم يُحفظ: وصل تعديل أحدث لهذا المشروع. افتح آخر نسخة ثم أعد القفل.';let refused=true;
 const context=await K.device({studio:false,before:async action=>refused&&action==='replace_semantic_locks'?refusal('STALE_REVISION',why):null}),page=await context.newPage();
 await reviewed(K,page,'قفل باب');
 await page.evaluate(()=>{for(let n=document.querySelector('#cwSemanticLocks');n;n=n.parentElement)if(n.tagName==='DETAILS')n.open=true;});
 const ready=()=>page.waitForFunction(()=>{const b=document.querySelector('#cwSemanticLockToggle');return b&&!b.disabled;},null,{timeout:60000});
 const said=()=>page.locator('#cwSemanticLockStatus').innerText();
 await ready();const usual=await said();assert.match(usual,/^الأقفال المحفوظة/);
 await page.locator('#cwSemanticLockToggle').click();
 await page.waitForFunction(why=>document.querySelector('#cwSemanticLockStatus').textContent===why,why);
 await delay(2500);assert.equal(await said(),why,'the reason is still there when he looks');
 assert.equal(await page.locator('#cwSemanticLockStatus').getAttribute('role'),'alert');
 await page.locator('#cwSemanticLockStatus').scrollIntoViewIfNeeded();await K.shot(page,'lock-refused');
 // another element is another question
 await page.locator('#cwSemanticLockTarget').selectOption({index:1});assert.equal(await said(),usual);
 refused=false;await ready();await page.locator('#cwSemanticLockToggle').click();
 await page.waitForFunction(()=>/الأقفال المحفوظة في النسخة الحالية: 1\./.test(document.querySelector('#cwSemanticLockStatus').textContent),null,{timeout:60000});
 assert.deepEqual(context.errors,[]);
}

// member_journey#5: a refusal names what he has to press, and that thing is on his screen.
async function whatARefusalNamesIsOnTheScreen(K){
 const said='هذه النسخة تحتاج قيمًا ناقصة قبل بناء مجسّمها. اضغط «إكمال قيم المجسّم».';
 const context=await K.device({studio:false,width:390,height:780,phone:true,before:async(action,sent)=>action==='artifact'?refusal('DOWNSTREAM_GEOMETRY_NOT_SPECIFIED',said):null}),page=await context.newPage();
 await reviewed(K,page,'طلب مرفوض',BUILT);
 await page.locator('#cwApproveConfirm').check();await page.locator('#cwApprove').click();await K.idle(page);
 await page.locator('[data-step="3"]').click();await page.locator('#cwEditApprovalNotice').waitFor({state:'attached'});
 // an edit of an approved version asks for its box, which stands at the top of a long review
 const asked=()=>page.evaluate(()=>{const n=document.querySelector('#cwEditApprovalNotice'),r=n.getBoundingClientRect(),b=document.querySelector('#cwEditApprovalConfirm');
  return {marked:n.classList.contains('cw-asked'),seen:r.height>0&&r.top>=0&&r.bottom<=innerHeight,focused:document.activeElement===b,ring:getComputedStyle(n).outlineStyle};});
 await page.locator('#cwChat').fill('كبّر المطبخ مترًا واحدًا.');await page.locator('#cwChatSubmit').click();
 await K.says(page,'ضع علامة في المربع المحدد أمامك');await delay(700);
 assert.deepEqual(await asked(),{marked:true,seen:true,focused:true,ring:'solid'},'the box is brought to him, with a ring');
 await K.shot(page,'confirm-draft');
 await page.locator('#cwEditApprovalConfirm').check();assert.equal((await asked()).marked,false,'and the ring goes once he ticks it');
 await page.locator('#cwChatSubmit').click();await page.locator('#cwPaidConfirm').waitFor({state:'visible'});
 await page.locator('#cwCancelGenerate').click();await K.idle(page);
 assert.equal(await page.locator('#cwChat').inputValue(),'كبّر المطبخ مترًا واحدًا.','his request waits as he wrote it');
 // a file the model refuses names a button of another place: the banner carries it
 await page.locator('[data-step="4"]').click();
 await page.locator('[data-step-panel="4"] [data-format="gltf"]').first().evaluate(b=>b.click());
 await page.locator('#cwToastGo').waitFor({state:'visible'});
 assert.equal(await page.locator('#cwToastGo').innerText(),'إكمال قيم المجسّم');
 assert.ok((await page.locator('#cwToastText').innerText()).includes('«إكمال قيم المجسّم»'));
 await delay(500);await K.shot(page,'banner-button');
 await delay(12000);assert.equal(await page.locator('#cwToastGo').isVisible(),true,'a banner that carries the way on waits for him');
 await page.locator('#cwToastGo').click();
 await page.waitForFunction(()=>document.querySelector('#cwToast').hidden||!/إكمال قيم المجسّم/.test(document.querySelector('#cwToastText').textContent),null,{timeout:60000});await K.idle(page);
 assert.ok(context.sent.some(b=>b.action==='complete_openings'),'its press is the press of the button it names');
 assert.deepEqual(context.errors,[]);
}

// page_ui4#0 and member_journey#5: in the studio, which is the first page he sees, a finished design
// comes with its warnings, its files and the pictures; and no line there counts steps he does not see.
async function theStudioHoldsTheWholeDesign(K){
 const context=await K.device(),page=await context.newPage();
 await K.signIn(page);await K.project(page,'تصميم بتنبيهات');await K.design(page,BRIEF);await K.running(page);
 await K.op('finish',{stale:true});await K.studio(page);await K.idle(page);
 await page.waitForFunction(()=>/تنبيهات: [0-9]+/.test(document.querySelector('#mpBadge-approve')?.textContent||''),null,{timeout:60000});
 const open=key=>page.evaluate(key=>{document.querySelector('#mpSec-'+key).open=true;},key);
 const inside=(key,selector)=>page.evaluate(([key,selector])=>{const n=document.querySelector('#mpSec-'+key+' '+selector);return !!n&&n.getClientRects().length>0;},[key,selector]);
 await open('approve');
 assert.equal(await inside('approve','#cwDesignNotices'),true,'the warnings stand above the approval');
 const warned=await page.locator('#cwDesignNotices li').allInnerTexts();
 assert.equal(await page.locator('#mpBadge-approve').innerText(),'مسودة · تنبيهات: '+warned.length);
 assert.equal(await inside('approve','#cwApprove'),true);
 await page.locator('#cwDesignNotices').scrollIntoViewIfNeeded();await K.shot(page,'studio-warnings');
 await open('files');
 assert.equal(await page.locator('#mpBadge-files').innerText(),'ملفات التصميم');
 assert.equal(await inside('files','#cwDesignFileList button'),true,'the designer\'s files open from the studio');
 assert.match(await page.locator('#mpDraftFiles').innerText(),/لا ملفات معتمدة لها قبل اعتمادها\. ما سلّمه المصمم متاح أدناه\./);
 await page.locator('#cwDesignFiles').scrollIntoViewIfNeeded();await K.shot(page,'studio-files');
 await open('photo');assert.equal(await inside('photo','#cwRenders')||await page.locator('#cwRenders').evaluate(n=>!!n.closest('#mpSec-photo')),true,'the gallery the photo names');
 // what he reads there, section by section
 for(const key of ['versions','review','approve','edit','files','photo']){
  if(!await page.locator('#mpSec-'+key).count())continue;
  await open(key);const text=await page.locator('#mpSec-'+key).innerText();
  assert.ok(!/الخطوة\s*[0-9٠-٩]/.test(text),key+' names a step the studio does not have: '+(text.match(/.{0,60}الخطوة\s*[0-9٠-٩].{0,40}/)||[])[0]);
 }
 // back on the steps everything stands where it was
 await page.evaluate(()=>window.ACS.memberStudio?.close?.()||document.getElementById('memberBack').click());
 await page.locator('#designWorkspace').waitFor({state:'visible'});await page.locator('[data-step="3"]').click();
 assert.equal(await page.locator('[data-step-panel="3"] #cwDesignFiles #cwDesignNotices').isVisible(),true,'above the files again');
 assert.match(await page.locator('#cwDesignFiles').innerText(),/في الخطوة 4/,'and the steps are named by their numbers there');
 assert.deepEqual(context.errors,[]);
}

// page_ui4#1: one rule for every button under the mouse set the ground of filled ones to the page's
// own light colour, and their light words went with it.
async function everyButtonReadsUnderTheMouse(K){
 for(const scheme of ['light','dark']){
  const context=await K.device({studio:false,scheme}),page=await context.newPage(),weak=[];let looked=0;
  if(scheme==='light')await reviewed(K,page,'أزرار');else{await K.signIn(page);await K.idle(page);}
  for(const step of [1,2,3,4]){
   await page.locator('[data-step="'+step+'"]').click();
   if(step===1)await page.evaluate(()=>{const b=document.querySelector('#cwTypeChips button');if(b&&!document.querySelector('#cwTypeChips button[aria-pressed=true]'))b.click();});
   const buttons=page.locator('#designWorkspace button:visible:not([disabled])');
   for(let i=0,n=await buttons.count();i<n;i++){
    const button=buttons.nth(i);
    try{await button.scrollIntoViewIfNeeded({timeout:2000});await button.hover({timeout:2000});}catch(e){continue;}
    await delay(260);   // the hover's own transition
    const seen=await button.evaluate(b=>{
     const paint=document.createElement('canvas').getContext('2d',{willReadFrequently:true});paint.canvas.width=paint.canvas.height=1;
     const parse=color=>{paint.clearRect(0,0,1,1);paint.fillStyle='#000';paint.fillStyle=color;paint.fillRect(0,0,1,1);const [r,g,bl,a]=paint.getImageData(0,0,1,1).data;return [r,g,bl,a/255];};
     const over=(top,under)=>[0,1,2].map(i=>top[i]*top[3]+under[i]*(1-top[3]));
     const lum=c=>{const [r,g,bl]=c.map(v=>{v/=255;return v<=.03928?v/12.92:((v+.055)/1.055)**2.4;});return .2126*r+.7152*g+.0722*bl;};
     const layers=[];for(let n=b;n;n=n.parentElement){const s=getComputedStyle(n);layers.unshift(parse(s.backgroundColor));
      // the tint is an inner shadow that covers the whole button
      if(n===b&&/inset/.test(s.boxShadow)){const tint=s.boxShadow.match(/^(?:rgba?|color|oklab|oklch|lab|lch|color-mix)\([^)]*\)/);if(tint)layers.push(parse(tint[0]));}}
     let back=[255,255,255];for(const layer of layers)back=over(layer,back);
     const ink=over(parse(getComputedStyle(b).color),back),[hi,lo]=[lum(ink),lum(back)].sort((x,y)=>y-x);
     return {name:(b.id||b.className)+' «'+b.textContent.trim().slice(0,30)+'»',ratio:Math.round((hi+.05)/(lo+.05)*10)/10,hovered:b.matches(':hover')};});
    if(seen.hovered)looked++;
    if(seen.hovered&&seen.ratio<4.5)weak.push(scheme+' step '+step+' '+seen.name+' '+seen.ratio);
   }
   if(step===1){const chip=page.locator('#cwTypeChips button[aria-pressed=true]').first();if(await chip.count()){await chip.hover();await delay(260);await K.shot(page,'hover-'+scheme);}}
  }
  assert.ok(looked>12,'buttons were looked at: '+looked);
  assert.deepEqual(weak,[],'every button reads under the mouse');
  assert.deepEqual(context.errors,[]);
 }
}

// member_journey#4: the designer's files belonged to «before your edits» once a second version was
// saved, even where the plan in it was the designer's own.
async function filesOfTheSamePlanAreHisOwn(K){
 const context=await K.device({studio:false}),page=await context.newPage();
 await reviewed(K,page,'نفس المخطط');
 const before=/قبل تعديلاتك/,files=async()=>{await page.locator('[data-step="3"]').click();await page.locator('#cwDesignFileList button').first().waitFor();return page.locator('#cwDesignFiles').innerText();};
 assert.ok(!before.test(await files()));
 // an edit of his: the files are the design as it was before it
 const saved=n=>page.waitForFunction(n=>document.querySelectorAll('#cwRevision option').length===n,n,{timeout:120000});
 await page.locator('[data-step="3"]').click();await page.locator('#cwChat').fill('غيّر اسم المجلس إلى مجلس الرجال.');
 await page.locator('#cwChatSubmit').click();await page.locator('#cwPaidConfirm').waitFor({state:'visible'});await page.locator('#cwConfirmGenerate').click();
 await saved(2);await K.idle(page);assert.match(await files(),before,'an edited plan says so');
 // the design's own plan brought back as a third version: the files are this version's own again
 await page.locator('[data-step="3"]').click();
 const first=await page.locator('#cwRevision option').evaluateAll(list=>list.find(o=>/1/.test(o.textContent)&&!/2/.test(o.textContent.split('·')[0]))?.value);
 await page.evaluate(id=>{const pick=document.querySelector('#cwRevision');for(const at of [pick,document.querySelector('#cwRestore')])for(let n=at;n;n=n.parentElement)if(n.tagName==='DETAILS')n.open=true;pick.value=id;pick.dispatchEvent(new Event('change',{bubbles:true}));},first);
 await page.waitForFunction(()=>!document.querySelector('#cwRestore').disabled,null,{timeout:60000});await page.locator('#cwRestore').click();
 await saved(3);await K.idle(page);
 const text=await files();assert.ok(!before.test(text),'the same plan, whatever its number:\n'+text.slice(0,900));
 await K.shot(page,'same-plan');
 assert.deepEqual(context.errors,[]);
}

// The page opened again before he sends: what he typed is there, in the folded part too, and asking
// twice adds the same lines once.
async function aSecondLookFindsWhatHeTyped(K){
 const context=await K.device({studio:false}),page=await context.newPage();
 await K.signIn(page);await K.project(page,'نظرة ثانية');await page.locator('#cwBrief').fill(BRIEF);
 await type(page,{cwPlotSetbackS:'6',cwPlotCoverage:'55',cwVillaDriver:'yes'});const typed=await boxes(page);
 const first=await K.askDesign(page);await page.locator('#cwCancelGenerate').click();await K.idle(page);
 await page.reload();await K.says(page,'مشروعك جاهز');await K.idle(page);
 const back=await boxes(page);
 for(const id of ['cwBrief','cwPlotSetbackS','cwPlotCoverage','cwVillaDriver'])assert.equal(back[id],typed[id],id+' waits for him');
 const second=await K.askDesign(page);
 for(const part of ['6 م من الجنوب','55%','غرفة سائق'])assert.deepEqual([first.split(part).length,second.split(part).length],[2,2],part+' is said once, each time:\n'+second);
 await page.locator('#cwConfirmGenerate').click();await K.running(page);
 const sent=context.sent.findLast(b=>b.action==='design').brief;
 assert.equal(sent.split('غرفة سائق').length,2,'and sent once: '+sent);
 await K.op('finish');await K.designSaved(page);
 assert.equal(await page.locator('#cwBrief').inputValue(),BRIEF,'his own words are left as he wrote them');
 assert.deepEqual(context.errors,[]);
}

// Checker 25 Dec 2026: he signed out in the middle of a design, and the next person on the tab read
// the name of his project.
async function theNextPersonFindsNothingOfHis(K){
 const NAME='فيلا سارة الخاصة',context=await K.device({studio:false}),page=await context.newPage();
 await K.signIn(page);await K.project(page,NAME);await K.design(page,BRIEF);await K.running(page);
 await page.locator('[data-step="1"]').click();await page.locator('[data-first-ready="villa"]').click();await page.locator('#cwConfirmGenerate').click();
 await page.waitForFunction(()=>document.querySelector('#cwStatus')?.textContent.includes('فُتح التصميم الجاهز'),null,{timeout:60000});
 assert.match(await page.locator('#cwLeftRunning').innerText(),new RegExp(NAME));
 const kept=()=>page.evaluate(name=>[sessionStorage,localStorage].flatMap((store,i)=>Object.keys(store).filter(k=>(k+' '+store.getItem(k)).includes(name)).map(k=>(i?'local ':'tab ')+k)),NAME);
 assert.ok((await kept()).some(k=>k.startsWith('tab ')),'the tab holds it while he works');
 // the address says signin=1 before and after: the page of before is told by its mark
 await page.evaluate(()=>{window.__his=true;document.querySelector('#cwLogout').click();});
 await page.waitForFunction(()=>!window.__his&&document.querySelector('#acsAuthEmailToggle')?.getClientRects().length>0,null,{timeout:60000});
 assert.deepEqual(await kept(),[],'nothing of his is left in the tab or the browser');
 assert.ok(!(await page.locator('body').innerText()).includes(NAME));
 await K.op('finish');
 // another account on the same tab: its own list, none of his names
 await K.signIn(page,'مشروع');await K.idle(page);
 assert.equal(await page.locator('#cwLeftRunning').isVisible(),false,'no line leads to a project of the person before');
 assert.deepEqual(context.errors,[]);
}

// The connection drops as he presses the start. The request never reached the server: the page asks for a while, says that
// nothing began, and the same press works again with all he wrote. A request that did arrive is followed as its own run.
async function aStartCutOffByTheConnection(K){
 let cut=null;
 const context=await K.device({width:393,height:852,phone:true,studio:false,before:async(action,sent)=>{
  if(cut==='before'&&['design','job'].includes(action))throw new Error('cut off');
  if(cut==='after'&&action==='design'){cut=null;await K.workspace(page,sent);throw new Error('the answer is lost');}
 }});
 const page=await context.newPage();
 await K.signIn(page);cut='before';
 await K.design(page,BRIEF);
 await K.says(page,'لم يصل تأكيد الطلب بعد');
 await delay(4000);cut=null;
 await K.says(page,'نتأكد هل وصل طلبك إلى الخادم');
 await K.shot(page,'cut-off-asking');
 assert.equal(await page.locator('#cwDismissJob').isHidden(),true,'nothing for him to clear by hand');
 await K.says(page,'لم يصل طلبك إلى الخادم لأن الاتصال انقطع. لم يبدأ شيء ولم يُحتسب عليك',90000);
 await K.shot(page,'cut-off-told');
 assert.deepEqual(await page.evaluate(()=>({brief:document.querySelector('#cwBrief').value,start:document.querySelector('#cwDesignFull').disabled,running:document.querySelector('#cwJobProgress').hidden,
  follow:document.querySelector('#cwRecoverJob').hidden,kept:Object.keys(localStorage).filter(k=>(localStorage.getItem(k)||'').includes('"jobId"')).map(k=>k.split(':').pop())})),{brief:BRIEF,start:false,running:true,follow:true,kept:['lost']},'kept only to be asked about before the next start');
 // Opened again while the server has not been asked yet: the same answer, not an unknown job.
 cut='before';await K.design(page);await K.says(page,'لم يصل تأكيد الطلب بعد');
 cut=null;await page.reload();await K.says(page,'لم يصل طلبك إلى الخادم لأن الاتصال انقطع',90000);
 assert.equal(await page.locator('#cwBrief').inputValue(),BRIEF);
 // The server had it and its answer was lost: the run is followed, and no second one is sent.
 cut='after';await K.design(page);await K.running(page);
 assert.equal(context.sent.filter(b=>b.action==='design').length,3,'two presses, and the one sent in the page\'s place by this test: the press between them had no answer about the start before it, so it sent nothing');
 assert.deepEqual(context.errors,[]);
}

// The job is written last: a start the server is still admitting, or has refused, was told as «لم يبدأ شيء» and sent again.
const everySaid=()=>{window.__said=[];const watch=()=>{const line=document.querySelector('#cwStatus');if(!line)return setTimeout(watch,50);
 new MutationObserver(()=>window.__said.push(line.textContent)).observe(line,{childList:true,characterData:true,subtree:true});};watch();};
const jobsOf=async K=>(await (await fetch(K.backend+'/test-diagnostics')).json()).jobs;
async function aStartWhoseAnswerIsLost(K){
 const next=body=>fetch(K.backend+'/test-admission',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify(body)});
 let lose=false;
 const context=await K.device({width:393,height:852,phone:true,studio:false,before:async(action,sent)=>{
  if(action==='design'&&lose){lose=false;void K.workspace(page,sent).catch(()=>{});await delay(500);throw new Error('the answer is lost');}
 }});
 const page=await context.newPage();await page.addInitScript(everySaid);await K.signIn(page);
 const never=async()=>{const said=(await page.evaluate(()=>window.__said)).join('\n');assert.match(said,/لم يصل تأكيد الطلب بعد/);assert.doesNotMatch(said,/لم يبدأ شيء|لم يصل طلبك/,'never told that it did not arrive');};
 // Refused after the connection dropped: the server's own reason, and the start is his again.
 await next({seconds:4,refuse:'تعذّر التحقق من حصة التوليد. حاول لاحقًا.'});lose=true;
 await K.design(page,BRIEF);
 await K.says(page,'تعذّر التحقق من حصة التوليد. حاول لاحقًا.',90000);await never();
 await K.idle(page);assert.equal(await page.locator('#cwDesignFull').isEnabled(),true);assert.equal((await jobsOf(K)).length,0);
 // Half a minute to admit it: he is told that it arrived, then the run is followed.
 await next({seconds:32});lose=true;await K.design(page);
 await K.says(page,'وصل طلبك إلى الخادم، ونجهّزه الآن',90000);assert.equal(await page.locator('#cwJobPhase').textContent(),'وصل طلبك إلى الخادم…');await K.shot(page,'late-start-admitted');
 await K.running(page);await never();assert.equal((await jobsOf(K)).length,1);
 assert.deepEqual(context.errors,[]);
}
// The request itself travelled longer than the page waits: the sentence is put right by itself, and one edit is made, not two.
async function anEditThatArrivesAfterAll(K){
 let travel=0,travelOf=null;
 const context=await K.device({studio:false,before:async action=>{if(action!=='chat_edit')return;if(travel){const ms=travel;travel=0;await delay(ms);}
  if(travelOf){const wait=travelOf();travelOf=null;await wait;throw new Error('cut off');}}});
 const page=await context.newPage();await page.addInitScript(everySaid);await K.signIn(page);
 const project=await page.evaluate(()=>window.ACS.projectId);
 await fetch(K.backend+'/test-seed-plain',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({project})});
 await page.reload();await K.idle(page);await page.locator('[data-step="3"]').click();
 const send=async()=>{await page.locator('#cwChatSubmit').click();await page.locator('#cwPaidConfirm').waitFor({state:'visible'});await page.locator('#cwConfirmGenerate').click();};
 // He presses again as he was told, while the first one is still to arrive or just has: followed, never doubled.
 travel=50000;await page.locator('#cwChat').fill('وسّع الصالة مترًا واحدًا نحو الحوش.');await send();
 await K.says(page,'لم يصل طلبك إلى الخادم لأن الاتصال انقطع. لم يبدأ شيء ولم يُحتسب عليك، وما كتبته كما هو',90000);
 await K.shot(page,'late-edit-told');
 await page.waitForFunction(()=>window.__said.some(t=>t.includes('وصل طلبك السابق إلى الخادم بعد انقطاع الاتصال، ولم يُرسل غيره')),null,{timeout:90000,polling:200});
 await K.idle(page);await K.shot(page,'late-edit-followed');
 assert.equal((await jobsOf(K)).length,1,'one edit');assert.equal(context.sent.filter(b=>b.action==='chat_edit').length,1);
 // Told as lost, the page opened again, and another edit written: the first has arrived meanwhile. It is followed, and he
 // is told beside its result that the other one was not sent.
 await page.locator('[data-step="3"]').click();await page.evaluate(()=>{window.__said=[];});
 let hold=null;travelOf=()=>new Promise(go=>{hold=go;});
 await page.locator('#cwChat').fill('اجعل باب المطبخ على الممر.');await send();
 await K.says(page,'لم يصل طلبك إلى الخادم لأن الاتصال انقطع. لم يبدأ شيء',90000);
 const late=context.sent.filter(b=>b.action==='chat_edit').at(-1);hold();
 await page.reload();await K.says(page,'مشروعك جاهز');await K.idle(page);await page.locator('[data-step="3"]').click();
 await K.workspace(page,late);
 await page.locator('#cwChat').fill('أضف نافذة للصالة.');await send();
 await K.says(page,'أما آخر طلب ضغطت إرساله فلم يُرسل ولم يُحتسب عليك',90000);await K.shot(page,'late-edit-other-words');
 assert.equal(await page.locator('#cwChat').inputValue(),'أضف نافذة للصالة.');
 assert.equal((await jobsOf(K)).length,2,'the two that arrived, and never a third');
 assert.deepEqual(context.errors,[]);
}

cases('MEMBER PAGE STATE BROWSER',9160,[
 ['question-studio','a design that ends while a question is open leaves the page usable, and the answer unsent is kept',K=>questionOpenWhenTheDesignEnds(K,true)],
 ['question-steps','the same where the 3D studio cannot run and the page stays on its steps',K=>questionOpenWhenTheDesignEnds(K,false)],
 ['ready-words','a ready design never replaces a description he wrote: it opens in a project of its own',readyDesignKeepsHisWords],
 ['ready-empty','a ready design opens here when the project holds nothing of his',readyDesignInAnEmptyProject],
 ['ready-edited','a changed field names the separate example, and restoring a visitor draft cancels an interrupted handoff',editedExampleKeepsFields],
 ['replace','an example put in place of a description takes nothing typed for the one before',anotherExampleTakesNothingOfTheLast],
 ['typed-boxes','what is typed in the boxes of step 1 goes with the full design, and is said before it starts',boxesTravelWithTheDesign],
 ['upload-boxes','beside an uploaded plan what the boxes hold is sent and said, and what gives way to the words is named',boxesTravelWithAnUploadedPlan],
 ['other-type','the boxes that leave the page with another type are sent or named on both ways on',boxesTravelWithAnotherType],
 ['land-clash','a box of the land that contradicts the words is asked about before either way on starts',theLandsBoxesAreComparedWithTheWords],
 ['second-device','every box of step 1 comes back with the version on another device',theBoxesComeBackOnAnotherDevice],
 ['plan-file','a corrected plan file is the one read, and the page names the file and its floor before he pays',theCorrectedPlanIsTheOneRead],
 ['run-words','step 1 says a run takes the words of its start, and a change is said only when there is one',runTakesTheWordsOfItsStart],
 ['locks','a refused lock keeps its reason until he chooses something else',aRefusedLockKeepsItsReason],
 ['refusals','what a refusal names is on his screen: the box to tick, and the button the banner speaks of',whatARefusalNamesIsOnTheScreen],
 ['studio-names','the studio holds a design\'s warnings, files and pictures, and names no step it does not show',theStudioHoldsTheWholeDesign],
 ['hover','every button of the workspace reads under the mouse, light and dark',everyButtonReadsUnderTheMouse],
 ['same-plan','a second version of the same plan does not make the files «before your edits»',filesOfTheSamePlanAreHisOwn],
 ['second-look','the page opened again holds what he typed, and asking twice adds it once',aSecondLookFindsWhatHeTyped],
 ['next-person','signing out leaves nothing of his project for the next person on the tab',theNextPersonFindsNothingOfHis],
 ['notes','a note stays with the version it was written on: the version that carries it out starts without it',notesStayWithTheirVersion],
 ['ready-running','a ready design pressed during a run asks first, and the running design is linked back to',readyDesignDuringARun],
 ['cut-off','a start that never reached the server is said so, and the same press works again',aStartCutOffByTheConnection],
 ['late-start','a start the server is still admitting, or has refused, is told as that, never as nothing',aStartWhoseAnswerIsLost],
 ['late-edit','an edit that arrived after all is followed, and one request never becomes two',anEditThatArrivesAfterAll],
 ['question-session','a session that ends while a question is open leaves the sign-in usable',questionOpenWhenTheSessionEnds],
]);
