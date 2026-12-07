import assert from 'node:assert/strict';
import fs from 'node:fs';
import * as local from '../../public/app/core/local-apartment.mjs';

// Round 4 (testers, 2026-12-06): the visitor's FREE local draft said less than it did.
// A stair asked for on the east was drawn in the middle without a word; «حوش خلفي», a
// yard on the plot, was refused as a courtyard the layout cannot draw; the simplified
// studio asked for fields it does not show; the 2D fallback said generation was
// unavailable while a local draft could still be drawn. Each case here is what the
// visitor now reads. The browser side is test_free_draft_honesty_browser.cjs.
const BASE='عمارة سكنية 3 أدوار، عرض المبنى 20 م وعمقه 25 م، شقتين في كل دور، ';
const read=text=>{const model=local.apartmentFromBrief(text);return {model,card:local.apartmentConfirmation(model)};};
const row=(card,key)=>card.rows.find(r=>r.key===key);
const caught=fn=>{try{fn();}catch(error){return error;}assert.fail('expected a refusal or a question');};
const stairOf=model=>JSON.stringify(Object.values(model.floors).flatMap(f=>f.rooms).filter(r=>/درج|مصعد/.test(r.name||'')).map(r=>r.rect));

// A · nothing asked for is dropped in silence.
{
  const central=read(BASE+'بدرج مركزي'),east=read(BASE+'والدرج في الطرف الشرقي'),west=read(BASE+'والدرج والمصعد في الجهة الغربية');
  assert.deepEqual([row(central.card,'place_stair')?.label,row(central.card,'place_stair')?.value],['موقع الدرج','في الوسط بين الشقتين، كما طلبت'],'a central stair is shown as applied');
  assert.ok(!central.card.notDrawn.some(n=>/موقع/.test(n)));
  assert.ok(east.card.notDrawn.includes('موقع الدرج: طلبت الطرف الشرقي، وتضع المسودة المجانية الدرج والمصعد في وسط المبنى دائماً. لنقله صمّم مع المصمم بالذكاء الاصطناعي'),
    'an east stair is listed as not applied: '+JSON.stringify(east.card.notDrawn));
  assert.ok(west.card.notDrawn.some(n=>n.startsWith('موقع الدرج: طلبت الجهة الغربية، وتضع المسودة المجانية الدرج والمصعد في وسط المبنى دائماً')));
  assert.ok(west.card.notDrawn.some(n=>n.startsWith('موقع المصعد: طلبت الجهة الغربية')),'the lift asked with it is listed too');
  assert.equal(row(east.card,'place_stair'),undefined,'a position not drawn is never shown as applied');
  assert.equal(stairOf(east.model),stairOf(central.model),'the stair is drawn where it always is');
  assert.equal(stairOf(west.model),stairOf(central.model));
  for(const {card} of [central,east,west])
    assert.match(row(card,'fixed')?.value||'',/^درج ومصعد مشتركان في الوسط بين الشقتين، شقتان في كل دور، ثلاث غرف نوم لكل شقة/,'what the free draft always draws is said');
  assert.equal(row(central.card,'fixed').label,'ثابت في المسودة المجانية');
  // Rooms the plan places: applied where the plan has them, listed where it does not.
  const rooms=read(BASE+'والمطبخ في الشمال، والمجلس على الشارع');
  assert.equal(row(rooms.card,'place_majlis')?.value,'على واجهة الشارع قرب مدخل الشقة، كما طلبت');
  assert.ok(rooms.card.notDrawn.some(n=>n.startsWith('موقع المطبخ: طلبت الجهة الشمالية، وتثبّت المسودة المجانية مواقع الغرف')),JSON.stringify(rooms.card.notDrawn));
  // The product's own briefs gain no position they did not ask for.
  for(const file of fs.readdirSync('tests/fixtures/briefs')){
    const {card}=read(fs.readFileSync('tests/fixtures/briefs/'+file,'utf8'));
    assert.ok(!card.notDrawn.some(n=>/^موقع/.test(n)),file+': '+JSON.stringify(card.notDrawn));
  }
  console.log('PASS A: a stair, lift or room position is shown as applied or listed as not applied, never dropped');
}

// A (warehouse) · «والمكاتب في الجهة الشرقية» was not read («مكاتب» is not «مكتب») and its side was lost.
{
  const viewer=await import('../../public/app/core/viewer.js');
  const brief=side=>'مستودع، المبنى 60×40 م، رصيف استلام شمالي وشحن جنوبي، تخزين بالتات، والمكاتب في الجهة '+side;
  const east=viewer.warehouseFromText(brief('الشرقية'),60,40,{}),west=viewer.warehouseFromText(brief('الغربية'),60,40,{});
  assert.ok(east.building.floors.ops.rooms.some(r=>r.id==='inventory_office'),'the offices are drawn');
  assert.ok(east.added.includes('المكاتب في الجهة الشرقية، كما طلبت.'),JSON.stringify(east.added));
  assert.ok(west.added.includes('موقع المكاتب: طلبت الجهة الغربية، وتضعها المسودة المجانية في الجهة الشرقية على الضلع الخالي من الأرصفة. لنقلها صمّم مع المصمم بالذكاء الاصطناعي.'),JSON.stringify(west.added));
  console.log('PASS A: a warehouse\'s offices are drawn, and the side asked for them is said, applied or not');
}

// B · «حوش خلفي» is a yard on the plot, never a refused courtyard.
{
  const plot=read(BASE+'على قطعة أرض 28 × 34 م، بدرج مركزي وحوش خلفي');
  assert.equal(row(plot.card,'yard_rear')?.label,'الحوش الخلفي');
  assert.equal(row(plot.card,'yard_rear').value,'أرض مفتوحة خلف المبنى بعمق نحو 6 م','the yard\'s depth on this plot');
  assert.match(row(plot.card,'yard_rear').note,/نضع المبنى عند ارتداد الشارع \(3 م\) ليبقى الحوش خلفه/);
  assert.deepEqual(plot.model.meta.acs_apartment.yards.map(y=>[y.kind,y.placement]),[['rear','building_at_street_setback']]);
  const none=read(BASE+'وحوش خلفي');
  assert.ok(none.card.notDrawn.includes('الحوش الخلفي: ترسم المسودة المبنى وحده؛ يبقى الحوش في أرضك خلفه'),JSON.stringify(none.card.notDrawn));
  const front=read(BASE+'وحوش أمامي');
  assert.ok(front.card.notDrawn.some(n=>n.startsWith('الحوش الأمامي: ترسم المسودة المبنى وحده')));
  // The testers' brief: a plot too small for this layout is the honest question, not a courtyard refusal.
  const testers=caught(()=>local.apartmentFromBrief('عمارة سكنية 3 أدوار على أرض 20 × 25 م، شقتين في كل دور، بدرج مركزي وحوش خلفي'));
  assert.equal(testers.question,true,testers.message);
  assert.doesNotMatch(testers.message,/فناء|الحوش/,'the yard is not what stops it');
  // A courtyard inside the building keeps today's behaviour; a side «فناء» says exactly what was asked.
  const inner=read(fs.readFileSync('tests/fixtures/briefs/riyadh-apartment-courtyard-ar.txt','utf8'));
  assert.notEqual(row(inner.card,'courtyard')?.value,'لا يوجد','an internal courtyard is still drawn');
  assert.match(caught(()=>local.apartmentFromBrief(BASE+'بفناء جانبي')).message,/^طلبت فناءً جانبياً، ويرسم هذا التوزيع فناءً واحداً داخل المبنى/);
  // In a revision the yard is said, not refused as a courtyard.
  const base=local.apartmentFromBrief(BASE+'بدرج مركزي');
  assert.match(caught(()=>local.apartmentFromRevision('أضف حوش خلفي',base)).message,/^الحوش الخلفي: ترسم المسودة المبنى وحده، ويبقى الحوش في أرضك خلفه/);
  console.log('PASS B: a back, front or side yard is read on the plot, with its depth or as not drawn; refusals name what was asked');
}

// C · a plot too small: the simplified studio shows no fields, so it never mentions them,
// and the way on carries the visitor's own brief to the designer.
{
  const brief='عمارة سكنية 3 أدوار على أرض 20 × 25 م، شقتين في كل دور';
  const page=caught(()=>local.apartmentFromBrief(brief));
  assert.match(page.message,/في الوصف أو في الحقول/,'the 3D page has the fields');
  const studio=caught(()=>local.apartmentFromBrief(brief,{},{fields:false}));
  assert.equal(studio.designer,true);
  assert.doesNotMatch(studio.message,/الحقول|الحقل/,studio.message);
  assert.match(studio.message,/اكتب عرض المبنى وعمقه في الوصف\./);
  const source=fs.readFileSync('public/app/ui/guest-software-studio.mjs','utf8');
  assert.ok(source.includes('apartmentFromBrief(text,{},{fields:false})'),'the studio asks without fields');
  assert.ok(source.includes('<a id="guestSoftwareDesigner" href="/?signin=1">سجّل مجانًا وصمّم بوصفك</a>'));
  assert.ok(source.includes("try{localStorage.setItem('acs_carry_brief',JSON.stringify({brief,at:Date.now()}));}catch(e){}"),'the brief is kept in this browser, dated');
  const guest=fs.readFileSync('public/app/ui/guest-workspace.js','utf8');
  assert.equal((guest.match(/localStorage\.setItem\('acs_carry_brief'/g)||[]).length,2,'both invitations of the 3D page carry it the same way');
  console.log('PASS C: the studio asks for the size in the description, and its designer link carries the brief');
}

// D · the field names what the visitor describes.
{
  const studio=fs.readFileSync('public/app/ui/guest-software-studio.mjs','utf8'),guest=fs.readFileSync('public/app/ui/guest-workspace.js','utf8');
  assert.ok(studio.includes('<label for="descText">وصف المبنى</label>')&&!studio.includes('وصف العمارة السكنية'));
  assert.ok(studio.includes("model.meta?.type==='warehouse'?'المستودع':'المبنى'"),'a restored warehouse is not titled as an apartment building');
  assert.ok(guest.includes("if (descriptionLabel) descriptionLabel.textContent = 'وصف المبنى';"));
  console.log('PASS D: the description is labelled «وصف المبنى»');
}

// E and H · the 2D fallback names the two ways on and what each needs, and never says
// generation is unavailable; its warehouse is a simplified zone plan.
{
  const guard=fs.readFileSync('public/app/boot/engine-guard.js','utf8');
  const from=guard.indexOf("panel.innerHTML='<div class=\"guest-fallback-card\">"),to=guard.indexOf('document.body.appendChild(panel);',from);
  assert.ok(from>0&&to>from,'the fallback panel is found');
  const panel=guard.slice(from,to);
  assert.ok(panel.includes('<a id="guestFallbackLocal" href="/?guest=1&amp;new=1">مسودة مبسطة على جهازك — بدون حساب</a>'));
  assert.ok(panel.includes('<a id="guestFallbackSignin" href="/?signin=1">التصميم بالذكاء الاصطناعي — بعد تسجيل مجاني</a>'));
  assert.doesNotMatch(panel,/غير متاح/,'no sentence says generation is unavailable');
  assert.ok(guard.includes("byId('guestFallbackTitle').textContent = active === 'warehouse' ? 'مخطط مناطق مبسّط' : 'مخطط المبنى';"));
  const plan=fs.readFileSync('public/app/ui/guest-floor-plan.mjs','utf8');
  assert.ok(plan.includes("model?.meta?.type==='warehouse'?'مخطط مناطق مبسّط':'مخطط الدور'"),'the plan dialog of a warehouse says the same');
  console.log('PASS E/H: the fallback names both ways and what each needs; a warehouse is a simplified zone plan');
}

// F · an empty brief or revision is answered in Arabic, never by the browser's English.
{
  const studio=fs.readFileSync('public/app/ui/guest-software-studio.mjs','utf8'),guest=fs.readFileSync('public/app/ui/guest-workspace.js','utf8');
  const wiring=fs.readFileSync('public/app/ui/workspace-ui-wiring.js','utf8');
  assert.ok(studio.includes('<form id="guestSoftwareForm" novalidate>')&&studio.includes('<form id="guestRevisionForm" novalidate>'));
  assert.ok(studio.includes("'اكتب التعديل الذي تريده أولاً.':'اكتب وصف مبناك أولاً.'"));
  assert.ok(guest.includes('<form id="guestRevisionForm" novalidate>')&&guest.includes("revisionError.textContent = 'اكتب التعديل الذي تريده أولاً.';"));
  assert.ok(wiring.includes("if(!txt){statusEl.textContent='اكتب وصف مبناك أولاً.';"),'the 3D page says it where the visitor looks');
  console.log('PASS F: empty fields are answered in the page\'s own Arabic words');
}

// G · the landing has a way in without an account, beside «ابدأ مجانًا».
{
  const guest=fs.readFileSync('public/app/ui/guest-workspace.js','utf8');
  assert.match(guest,/<a id="guestIntroStart"[^>]*>ابدأ مجانًا<\/a>\s*<button id="guestIntroTry" type="button">جرّب بدون حساب<\/button>/);
  console.log('PASS G: «جرّب بدون حساب» stands beside «ابدأ مجانًا»');
}
