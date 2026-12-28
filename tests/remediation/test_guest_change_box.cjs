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
const FILE={levels:[{index:0,name:'الأرضي',elevation:0,floor:'ground',kind:'floor'}],floors:{ground:{rooms:[{name:'مجلس',rect:[0,0,6,5],doors:[],windows:[]},{name:'صالة',rect:[6,0,6,5],doors:[],windows:[]}]}},site:{w:12,d:5},floor_height:3.2,meta:{project:'بيت الملف'}};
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

   // A change to the villa example is answered with what is on the screen and the way on. It was answered as a
   // change to an apartment building, «ارسم عمارتك أولاً» (checker, 26 December).
   const answered=async(page,shown,text,named)=>{
    const kept=await model(page);await write(page,text);
    await page.locator('#guestDesignerInvite').waitFor({state:'visible'});
    assert.match(await said(page),named,at(text)); assert.doesNotMatch(await said(page),/ارسم عمارتك أولاً/,at(text));
    assert.equal(await model(page),kept,at('the drawing stays'));
    if(process.env.SHOT)await page.screenshot({path:process.env.SHOT+'/'+shown+'-'+size.name+'.png'});
   };
   await answered(page,'villa','كبّر المسبح',/على الشاشة الفيلا التجريبية/);

   await L.showResidential(page);
   const before=await page.evaluate(()=>window.ACS.exportModel().meta.acs_apartment.street_edge);
   await write(page,'خلّ المدخل من الجنوب');
   await page.waitForFunction(()=>window.ACS.exportModel()?.meta?.acs_apartment?.street_edge==='S');
   assert.notEqual(before,'S');
   assert.equal(await invited(page),0,at('the change is made, not sold'));
   assert.equal(await page.locator('#guestConfirm').isVisible(),false,at('and asks nothing more'));
   if(process.env.SHOT)await page.screenshot({path:process.env.SHOT+'/change-'+size.name+'.png'});

   // His building is on screen: a greeting, a colon or «والباقي كما هو» does not turn the change into a new
   // building, and what the bar says is what happened to the drawing (checker, 26 December).
   for(const [text,edge,note] of [['عدّل المدخل: الغرب','W',/^$/],['السلام عليكم، ابي المدخل من الشرق','E',/^$/],['المدخل من الغرب والباقي كما هو','W',/بقيت مقاسات المبنى وأدواره وشققه كما هي، وتغيّر توزيع الغرف مع جهة المدخل/],
    ['خليها على الشارع الشرقي','E',/^$/],['أبي المدخل جنوبي والدرج يبقى مكانه','S',/تغيّر موضع الدرج مع جهة المدخل/]]){
    await write(page,text);
    await page.waitForFunction(edge=>window.ACS.exportModel()?.meta?.acs_apartment?.street_edge===edge,edge,{timeout:20000}).catch(()=>assert.fail(at('«'+text+'» changes the drawing')));
    assert.match((await said(page)).trim(),note,at(text)); assert.equal(await invited(page),0,at(text));
    if(process.env.SHOT&&note.source.length>4)await page.screenshot({path:process.env.SHOT+'/note-'+edge+'-'+size.name+'.png'});
   }
   // Words that name nothing at all are answered with what can be changed.
   await write(page,'السلام عليكم');
   await page.waitForFunction(()=>/تعديل الفناء أو تحديد جهة المدخل/.test(document.getElementById('guestFeedback').textContent));
   assert.doesNotMatch(await said(page),/نوع المبنى/);

   // A change this layout cannot make says what it can, and the drawing stays.
   const drawn=await model(page);
   // A change of the storeys keeps the way to the designer beside the answer; a change of one room does not sell it.
   for(const [text,way] of [['كبّر المجلس',0],['أضف دور رابع',1]]){
    await write(page,text);
    await page.waitForFunction(way=>/تعديل الفناء أو تحديد جهة المدخل/.test(document.getElementById('guestFeedback').textContent)&&document.querySelectorAll('#guestDesignerInvite').length===way,way).catch(()=>assert.fail(at('«'+text+'» is answered')));
    assert.equal(await model(page),drawn,at('a refused change leaves the drawing'));
   }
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
   // A shop he names is a building this device does not draw: he is told so and given the way in, never
   // «لم تذكر نوع المبنى», which was the answer to every name missing from a word list.
   for(const text of ['سوبر ماركت 15 × 20 م','صالون حلاقة 6 × 10','كوفي 8 × 12']){
    await write(page,text);
    await page.locator('#guestDesignerInvite').waitFor({state:'visible'});
    assert.match(await said(page),/يرسم المولّد على جهازك العمائر السكنية والمستودعات فقط/,at(text)); assert.doesNotMatch(await said(page),/لم تذكر/,at(text));
    assert.equal(await model(page),drawn,at(text));
    if(process.env.SHOT&&/سوبر/.test(text))await page.screenshot({path:process.env.SHOT+'/shop-'+size.name+'.png'});
    await write(page,'أضف دور رابع');
    await page.waitForFunction(()=>/تعديل الفناء أو تحديد جهة المدخل/.test(document.getElementById('guestFeedback').textContent));
   }
   assert.deepEqual(backend,[],at('no request left the device'));assert.deepEqual(errors,[]);
   await context.close();
   // The same with a file he opened, on a page of its own: the page keeps his file as a project when another
   // drawing takes its place, and says so.
   const fresh=await L.guestContext(browser,size,ORIGIN),file=await L.openGuest(fresh.context,ORIGIN,'?guest=1');
   await file.page.locator('#impFile').setInputFiles({name:'plan.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(FILE))});
   await file.page.waitForFunction(()=>window.ACS.exportModel()?.meta?.project==='بيت الملف');
   await answered(file.page,'file','كبّر المجلس',/على الشاشة مخطط فتحته من ملف/);
   assert.deepEqual([fresh.backend,file.errors],[[],[]]);await fresh.context.close();
   const visit=await L.guestContext(browser,size,ORIGIN),first=await L.openGuest(visit.context,ORIGIN,'?guest=1');
   // On a first visit, with only the example villa on screen, a whole description that opens like a change is drawn,
   // and a new size draws the warehouse anew; words that ask for a part of it are answered (checker, 27 December).
   const drawnAs=async(text,w,d,kind)=>{await write(first.page,text);
    await first.page.waitForFunction(([w,d,kind])=>{const m=window.ACS.exportModel();return m?.site?.w===w&&m.site.d===d&&Boolean(m.meta?.acs_warehouse)&&Boolean(m.meta.acs_warehouse.sample)===kind;},[w,d,kind],{timeout:30000}).catch(()=>assert.fail(at('«'+text+'» is drawn')));
    assert.equal(await invited(first.page),0,at(text));assert.doesNotMatch(await said(first.page),/التعديل المكتوب/,at(text));
    if(process.env.SHOT)await first.page.screenshot({path:process.env.SHOT+'/whole-'+w+'-'+size.name+'.png'});};
   // Words with no size are asked for one, as before this release: they were refused as «a change» with no way on.
   const asks=async text=>{await write(first.page,text);const card=first.page.locator('#guestConfirm');
    await card.waitFor({state:'visible',timeout:30000}).catch(()=>assert.fail(at('«'+text+'» is asked')));
    assert.match(await card.innerText(),/نحتاج معلومة قبل الرسم[\s\S]*كم عرض المبنى/,at(text));
    if(process.env.SHOT)await first.page.screenshot({path:process.env.SHOT+'/asked-'+text.length+'-'+size.name+'.png'});};
   for(const text of ['ابي احول ارضي لعمارة سكنية','بدون قبو، ابي عمارة سكنية'])await asks(text);
   // A building this page cannot draw is told why, or sent to the designer, whatever verb opens it: he was told to draw his
   // building first, and the way on was gone (two checkers, 27 December).
   const toldWhy=async(text,why)=>{await write(first.page,text);await first.page.locator('#guestDesignerInvite').waitFor({state:'visible'}).catch(()=>assert.fail(at('«'+text+'» keeps the way to the designer')));
    assert.match(await said(first.page),why,at(text));assert.doesNotMatch(await said(first.page),/ارسم عمارتك أولاً|لا يشمل هذا التعديل/,at(text));
    if(process.env.SHOT)await first.page.screenshot({path:process.env.SHOT+'/why-'+text.length+'-'+size.name+'.png'});};
   for(const [text,why] of [['حط لي شقق ثلاث أدوار ٢٠×٢٥',/./],['خل العمارة 20×25 وكل دور أربع شقق',/ذكرت 4 شقق في الدور، ويرسم المولّد على جهازك شقتين/],['كبّر العمارة إلى 40×50',/فلا يرسم مبنى 40 × 50 م/]]) await toldWhy(text,why);
   await drawnAs('حط لي هنجر على أرض 50×70، المبنى 30×40، وفيه مكتب ومنطقة استلام وتخزين وشحن',50,70,false);
   const customWarehouse=async(w,d,footprint)=>{
    const building=JSON.parse(await model(first.page)), store=building.meta.acs_warehouse;
    assert.ok(store&&!store.sample,'a customer program cannot turn into the example');
    assert.deepEqual([building.site.w,building.site.d],[w,d]);
    assert.deepEqual(store.building_rect.slice(2),footprint);
    const rooms=building.floors.ops.rooms;
    for(const id of ['inventory_office','general_storage','inbound_docks','outbound_docks']){
     const room=rooms.find(r=>r.id===id);assert.ok(room&&room.rect[2]>0&&room.rect[3]>0,id+' really drawn');
    }
    assert.deepEqual(rooms.find(r=>r.id==='envelope').rect,store.building_rect);
    assert.deepEqual(rooms.filter(r=>r.docks?.length).map(r=>[r.id,r.docks.length]),
     [['inbound_docks',1],['outbound_docks',1]]);
    assert.equal(await invited(first.page),0);
   };
   await customWarehouse(50,70,[30,40]);
   const previous=await model(first.page), resize='كبّر المستودع إلى 60×80';
   const chooseSize=async who=>{
    await write(first.page,resize);
    await first.page.locator('#guestConfirm').waitFor({state:'visible'});
    assert.match(await first.page.locator('#guestConfirmQuestion').innerText(),/60×80 م قياس الأرض أم المبنى/);
    assert.equal(await model(first.page),previous,'never change the plan before a choice');
    await first.page.locator('#guestConfirmChoices button').filter({hasText:who}).click();
   };
   await chooseSize('المقاس للمبنى');
   await first.page.waitForFunction(()=>/ما أبعاد الأرض الجديدة/.test(document.getElementById('guestConfirmQuestion')?.textContent));
   assert.equal(await model(first.page),previous,'do not grow the customer plot to make a footprint fit');
   await chooseSize('المقاس للأرض');
   await first.page.waitForFunction(()=>window.ACS.exportModel()?.site?.w===60);
   await customWarehouse(60,80,[30,40]);
   await drawnAs('كبّر مبنى المستودع إلى ٣٥×٤٥',60,80,false);
   await customWarehouse(60,80,[35,45]);
   const stood=await model(first.page);await write(first.page,'عدّل الأرصفة');
   await first.page.waitForFunction(()=>/على الشاشة مستودع، والتعديل المكتوب/.test(document.getElementById('guestFeedback').textContent));
   assert.equal(await model(first.page),stood,at('his warehouse stays'));
   // Over his drawing too, a description is asked about, and a kind this device does not draw keeps its way in.
   await asks('ابي احول ارضي لعمارة ثلاث ادوار');
   await write(first.page,'حط لي مخزن ٤٠×٦٠ فيه تخزين بالتات واستلام وشحن ومكاتب');
   await first.page.waitForFunction(()=>/هل 40×60 م أبعاد الأرض أم أبعاد المبنى نفسه/.test(document.getElementById('guestConfirm').innerText)).catch(()=>assert.fail(at('a store with what is in it is asked about')));
   await toldWhy('كبّر العمارة إلى 40×50',/فلا يرسم مبنى 40 × 50 م/);
   // The neighbour's side is not the entrance's, and a bigger court with no size is asked for: the first turned the
   // drawing to the neighbour, the second was shown as done with the court as it was (two checkers, 27 December).
   await write(first.page,'عمارة سكنية 22×26 ثلاثة أدوار، كل دور شقتين مع فناء داخلي، على شارع عرضه 15 م، الجنوب جار، شرق جار');
   await first.page.locator('#guestConfirmDraw').click();
   await first.page.waitForFunction(()=>window.ACS.exportModel()?.meta?.acs_apartment?.courtyard).catch(()=>assert.fail(at('a brief with its neighbours is drawn')));
   assert.equal(await first.page.evaluate(()=>window.ACS.exportModel().meta.acs_apartment.street_edge),'N',at('not on the neighbour'));
   const court=await model(first.page);
   for(const text of ['كبّر الفناء شوي','ابغى الفناء أكبر شوي']){await write(first.page,text);
    await first.page.waitForFunction(()=>/الفناء الآن 4 × 5 م\. اكتب ما تريده/.test(document.getElementById('guestFeedback').textContent)).catch(()=>assert.fail(at('«'+text+'» is answered')));
    assert.equal(await model(first.page),court,at('the court stays'));}
   if(process.env.SHOT)await first.page.screenshot({path:process.env.SHOT+'/court-'+size.name+'.png'});
   // The side is moved whatever is said of the court beside it, the court that stayed is named, and the same side again is said.
   await write(first.page,'المدخل من الجنوب وكبّر الفناء شوي');
   await first.page.waitForFunction(()=>window.ACS.exportModel()?.meta?.acs_apartment?.street_edge==='S').catch(()=>assert.fail(at('the entrance is moved')));
   assert.match(await said(first.page),/بقي الفناء 4 × 5 م\. لتغييره اكتب مقاسه الصافي وحده\./,at('the court is named'));
   const south=await model(first.page); await write(first.page,'المدخل من الجنوب');
   await first.page.waitForFunction(()=>/لم يتغيّر شيء: المدخل من الجنوب الآن/.test(document.getElementById('guestFeedback').textContent)).catch(()=>assert.fail(at('the same side is said')));
   assert.equal(await model(first.page),south);
   // What he rules out is never carried out, and words with no kind of building over his own drawing keep the way to the designer.
   for(const [text,answer] of [['لا تحذف الفناء',/لم يتغيّر شيء\. الفناء الآن 4 × 5 م/],['ما أفضل حذف الفناء',/لم يتغيّر شيء\. الفناء الآن 4 × 5 م/],['كم تكلفة حذف الفناء؟',/لم يتغيّر شيء\. الفناء الآن 4 × 5 م/],['لا تنقل المدخل للشمال',/لا تريد المدخل من الشمال/]]) {await write(first.page,text);
    await first.page.waitForFunction(source=>new RegExp(source).test(document.getElementById('guestFeedback').textContent),answer.source).catch(()=>assert.fail(at('«'+text+'» is answered')));
    assert.equal(await model(first.page),south,at('«'+text+'» changes nothing'));}
   await write(first.page,'المبنى يكون أربعة أدوار');await first.page.locator('#guestDesignerInvite').waitFor({state:'visible'});
   assert.match(await said(first.page),/على الشاشة عمارتك \d+ × \d+ م\. يغيّر هذا التعديل الفناء الداخلي أو جهة المدخل الرئيسي\. .*اكتب وصف العمارة كاملًا/,at('what changes here is said, and the whole description is offered'));assert.equal(await model(first.page),south);
   await write(first.page,'المدخل من الشمال ولا تحذف الفناء');
   await first.page.waitForFunction(()=>window.ACS.exportModel()?.meta?.acs_apartment?.street_edge==='N').catch(()=>assert.fail(at('the entrance is moved back')));
   assert.deepEqual(await first.page.evaluate(()=>window.ACS.exportModel().meta.acs_apartment.courtyard.rect_m.slice(2)),[4,5],at('the court he keeps is kept'));
   // So is it in words no list of negations holds; an opening and a word of praise do not stop the change, and what it does not cover is named.
   await write(first.page,'عندي تعديل بسيط، المدخل من الجنوب وإياك تحذف الفناء');
   await first.page.waitForFunction(()=>window.ACS.exportModel()?.meta?.acs_apartment?.street_edge==='S').catch(()=>assert.fail(at('the entrance is moved, with an opening before it')));
   assert.deepEqual(await first.page.evaluate(()=>window.ACS.exportModel().meta.acs_apartment.courtyard.rect_m.slice(2)),[4,5],at('the court he warns of is kept'));
   await write(first.page,'الشقق حلوة، بس المدخل من الشمال وتأكد من الدرج');
   await first.page.waitForFunction(()=>window.ACS.exportModel()?.meta?.acs_apartment?.street_edge==='N').catch(()=>assert.fail(at('the entrance is moved, with praise before it')));
   assert.match(await said(first.page),/لا يشمل هذا التعديل: «تأكد من الدرج»، فلم نغيّر بسببه شيئًا/,at('what the change does not cover is named'));
   if(process.env.SHOT)await first.page.screenshot({path:process.env.SHOT+'/beside-'+size.name+'.png'});
   // A resize with no size in it, said by pronoun, leaves the entrance beside it to be moved; a request it does not cover is named, in the dialog too.
   const inDialog=async text=>{await L.press(first.page,size,'#guestTools');await L.press(first.page,size,'#guestReviseExisting');await first.page.fill('#guestRevisionText',text);await L.press(first.page,size,'#guestApplyRevision');};
   const faces=edge=>first.page.waitForFunction(side=>window.ACS.exportModel()?.meta?.acs_apartment?.street_edge===side,edge).catch(()=>assert.fail(at('the entrance is moved to '+edge)));
   await inDialog('انقل المدخل للجنوب، والفناء صغير، كبّره شوي');await faces('S');assert.match(await said(first.page),/بقي الفناء 4 × 5 م/,at('the court that stayed is named'));
   await inDialog('المدخل من الشمال ونبي الدرج أوسع مع الحفاظ على الغرف');await faces('N');assert.match(await said(first.page),/لا يشمل هذا التعديل: «نبي الدرج أوسع»، فلم نغيّر بسببه شيئًا/,at('the request is named'));
   if(process.env.SHOT)await first.page.screenshot({path:process.env.SHOT+'/named-'+size.name+'.png'});
   // A cover he does not want is no court taken away, and the parking behind the building is no side of the entrance.
   await inDialog('المدخل من الجنوب، وتغطية الفناء غير مطلوبة');await faces('S');assert.match(await said(first.page),/بقي الفناء 4 × 5 م/,at('the court stays without a cover'));
   await write(first.page,'المدخل من الشمال وما نبي الفناء يتغير');await faces('N');assert.equal(await first.page.evaluate(()=>String(window.ACS.exportModel().meta.acs_apartment.courtyard.rect_m.slice(2))),'4,5',at('the court he keeps'));
   // A second thing after «ولا» is kept with the first, and a roof said beside the street's width is answered (words checker, 27 December).
   await write(first.page,'المدخل من الجنوب ولا تحذف الدرج ولا الفناء');await faces('S');assert.equal(await first.page.evaluate(()=>String(window.ACS.exportModel().meta.acs_apartment.courtyard?.rect_m.slice(2))),'4,5',at('the court after «ولا» is kept'));
   const kept=await model(first.page);await write(first.page,'الشارع عرضه 20 م، أبي الفناء مسقوف');
   await first.page.waitForFunction(()=>/طلبت فناءً مسقوفاً/.test(document.getElementById('guestFeedback').textContent)).catch(()=>assert.fail(at('the roof is answered')));assert.equal(await model(first.page),kept,at('no open court for a roofed one'));
   // The phone's own line does not say twice that nothing was done.
   await write(first.page,'المدخل من الجنوب');await first.page.waitForFunction(()=>/لم يتغيّر شيء: المدخل من الجنوب الآن/.test(document.getElementById('guestFeedback').textContent)).catch(()=>assert.fail(at('the same side is said again')));
   assert.doesNotMatch(await first.page.evaluate(()=>document.getElementById('status').textContent),/لم يُرسم شيء: لم يتغيّر/,at('said once'));
   if(process.env.SHOT)await first.page.screenshot({path:process.env.SHOT+'/once-'+size.name+'.png'});
   await write(first.page,'المدخل من الشمال');await faces('N');
   // A second entrance after a dash does not take the main one with it, and «وليس الفناء» leaves the court alone (words checker, 27 December).
   await write(first.page,'انقل المدخل للجنوب - مدخل السيارات من الشرق');await faces('S');assert.match(await said(first.page),/لا يشمل هذا التعديل: «مدخل السيارات من الشرق»، فلم نغيّر بسببه شيئًا/,at('the second entrance is named'));
   if(process.env.SHOT)await first.page.screenshot({path:process.env.SHOT+'/second-'+size.name+'.png'});
   await write(first.page,'انقل المدخل للشمال وليس الفناء');await faces('N');assert.equal(await first.page.evaluate(()=>String(window.ACS.exportModel().meta.acs_apartment.courtyard?.rect_m.slice(2))),'4,5',at('«وليس الفناء» keeps the court'));
   // The edit dialog reads the size said of the court by pronoun.
   await L.press(first.page,size,'#guestTools');await L.press(first.page,size,'#guestReviseExisting');
   await first.page.fill('#guestRevisionText','الفناء صغير، كبّره إلى 5 × 5 م');await L.press(first.page,size,'#guestApplyRevision');
   await first.page.waitForFunction(()=>String(window.ACS.exportModel()?.meta?.acs_apartment?.courtyard?.rect_m?.slice(2))==='5,5').catch(()=>assert.fail(at('the court is made 5 × 5 in the dialog')));
   await write(first.page,'كبّر الفناء إلى 5×6');
   await first.page.waitForFunction(()=>window.ACS.exportModel()?.meta?.acs_apartment?.courtyard?.rect_m?.[3]===6).catch(()=>assert.fail(at('the court is made 5 × 6')));
   await inDialog('ما نبي الفناء، احذفوه من المخطط');
   await first.page.waitForFunction(()=>{const a=window.ACS.exportModel()?.meta?.acs_apartment;return a&&!a.courtyard;}).catch(()=>assert.fail(at('the court is taken away')));
   assert.doesNotMatch(await said(first.page),/لم نفهم|لا يشمل/,at('the removal said twice is no word left over'));
   // What was taken away is told with the words that bring it back, and those words do (seventeenth look, 27 December).
   assert.match(await said(first.page),/حذفنا الفناء الداخلي\. لإعادته اكتب «أضف فناء 5 × 6 م»\./,at('the way back is told'));
   if(process.env.SHOT)await first.page.screenshot({path:process.env.SHOT+'/removed-'+size.name+'.png'});
   await write(first.page,'أضف فناء 5 × 6 م');await first.page.waitForFunction(()=>String(window.ACS.exportModel()?.meta?.acs_apartment?.courtyard?.rect_m?.slice(2))==='5,6').catch(()=>assert.fail(at('the way back brings the court back')));
   // A question is not an order, and a remark after a dash leaves the side.
   const asked=await model(first.page);await write(first.page,'نحذف الفناء ولا نخليه');
   await first.page.waitForFunction(()=>/لم يتغيّر شيء\. الفناء الآن 5 × 6 م/.test(document.getElementById('guestFeedback').textContent)).catch(async()=>assert.fail(at('the question keeps the court: '+await said(first.page))));assert.equal(await model(first.page),asked,at('nothing changed by a question'));
   await write(first.page,'المدخل من الجنوب - نبي مظلة على المدخل');await faces('S');assert.match(await said(first.page),/لا يشمل هذا التعديل: «نبي مظلة على المدخل»/,at('the canopy is named'));
   if(process.env.SHOT)await first.page.screenshot({path:process.env.SHOT+'/remark-'+size.name+'.png'});
   await first.page.evaluate(()=>window.ACS.setProjectPanelOpen(false));await inDialog('المدخل من الشمال، احذف الفناء');await faces('N');assert.match(await said(first.page),/حذفنا الفناء الداخلي/,at('the removal beside a side is told'));
   // Words after a refusal do not bring the court back: over the building without one, and with a courtesy after the order.
   await inDialog('المدخل من الجنوب وبدون فناء يعطيك العافية');await faces('S');assert.equal(await first.page.evaluate(()=>window.ACS.exportModel().meta.acs_apartment.courtyard??null),null,at('no court is added by words that refuse one'));
   await write(first.page,'فناء 4×5');await first.page.waitForFunction(()=>window.ACS.exportModel()?.meta?.acs_apartment?.courtyard).catch(()=>assert.fail(at('the court is drawn')));
   await inDialog('احذف الفناء يعطيك العافية');await first.page.waitForFunction(()=>{const a=window.ACS.exportModel()?.meta?.acs_apartment;return a&&!a.courtyard;}).catch(()=>assert.fail(at('the court is taken away with a courtesy after the order')));
   // «ما فيه فناء» over a building without one: told how to ask where it suits him, and drawn where he misses it.
   const bare=await model(first.page);await write(first.page,'ما فيه فناء وما نبيه');
   await first.page.waitForFunction(()=>/لا يوجد فناء في هذا المبنى\. لإضافته اكتب «أضف فناء داخلي»/.test(document.getElementById('guestFeedback').textContent)).catch(async()=>assert.fail(at('told how to ask for a court: '+await said(first.page))));assert.equal(await model(first.page),bare,at('nothing changed'));
   if(process.env.SHOT)await first.page.screenshot({path:process.env.SHOT+'/none-'+size.name+'.png'});
   await first.page.evaluate(()=>window.ACS.setProjectPanelOpen(false));await inDialog('ما فيه فناء، حطوا واحد');await first.page.waitForFunction(()=>String(window.ACS.exportModel()?.meta?.acs_apartment?.courtyard?.rect_m?.slice(2))==='4,5').catch(()=>assert.fail(at('the court he misses is added')));assert.doesNotMatch(await said(first.page),/لم نغيّر|فلم نغيّر|لا يشمل/,at('what was drawn is not said to be left out'));
   // A line of the list answers for itself: «ملحق: بدون», then the entrance on the next line.
   await write(first.page,'عمارة سكنية\nمقاس المبنى: 28×30 م\nعدد الأدوار: 3\nعدد الشقق في كل دور: 2\nملحق: بدون\nالمدخل من الجنوب');
   const listed=first.page.locator('#guestConfirm');await listed.waitFor({state:'visible',timeout:30000}).catch(async()=>assert.fail(at('the list is understood: '+await said(first.page))));
   assert.match(await listed.innerText(),/المدخل: من الجنوب/,at('the side in the list'));assert.doesNotMatch(await listed.innerText(),/ملحق/,at('the annex he ruled out is not listed'));
   if(process.env.SHOT)await first.page.screenshot({path:process.env.SHOT+'/listed-'+size.name+'.png'});
   await drawnAs('مستودع على أرض 50×70، المبنى 30×40، فيه مكتب ومنطقة استلام وتخزين وشحن',50,70,false);
   const store=await model(first.page);
   await write(first.page,'ابي احول ارضي الى مطعم');await first.page.locator('#guestClarifications a').first().waitFor({state:'visible'});
   assert.match(await first.page.locator('#guestClarifications').innerText(),/تصميم هذا المبنى يحتاج حسابًا مجانيًا/);
   assert.doesNotMatch(await said(first.page),/والتعديل المكتوب/);assert.equal(await model(first.page),store);
   if(process.env.SHOT)await first.page.screenshot({path:process.env.SHOT+'/restaurant-'+size.name+'.png'});
   assert.deepEqual([visit.backend,first.errors],[[],[]]);await visit.context.close();
   console.log('PASS guest change box '+size.name);
  }
 }finally{await browser.close();}
})().catch(error=>{console.error(error);process.exit(1);});
