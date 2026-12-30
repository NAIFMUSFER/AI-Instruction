import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {analyzeBrief, buildBriefProgram, buildStatedProgram, normalizeNumberText, statedText, statesExtraLevel, warehouseRequirementsPreflight} from '../../public/app/core/brief-program.mjs';

const form = (brief, extra={}) => ({brief, type:'residential', width:'20', depth:'25', levels:'3', rows:[], ...extra});
const evidence = program => {
  const points = Array.from(program.brief);
  for (const r of program.requirements) {
    assert.equal(points.slice(r.source_span.start,r.source_span.end).join(''),r.evidence);
    assert.equal(r.confirmed,true);
  }
};
const cases = [
  ['Labelled sides keep their own dimensions and evidence in either order', () => {
    for(const text of [
      'أرضي عمقها ٢٥ م، وعرضها ٢٠ م والمبنى عرضه ١٥ م وعمقه ٢٠ م',
      'عرض المبنى ١٥ م وعمقه ٢٠ م وأرضي عرضها ٢٠ م وعمقها ٢٥ م',
      '🏡 أرض عرضها ٢٠٠٠ سم وعمقها ٢٥ م، عمق المبنى ٢٠ م وعرضه ١٥ م',
    ]){
      const pairs=analyzeBrief(text).candidates;
      assert.deepEqual(pairs.map(c=>[c.metric,c.expected]),[
        ['building_width_m',15],['building_depth_m',20],['site_width_m',20],['site_depth_m',25]],text);
      for(const c of pairs)
        assert.equal(Array.from(text).slice(c.source_span.start,c.source_span.end).join(''),c.evidence);
    }
    for(const text of ['أرض عرضها ٢٠ م وصالة عرضها ٦ م وعمقها ٤ م','عرض المبنى ٢٥ م وصالة عرضها ٦ م وعمقها ٤ م'])
      assert.equal(analyzeBrief(text).candidates.some(r=>r.metric.endsWith('_depth_m')),false,text);
    for(const text of ['دور أرضي عرضها ٢٠ م وعمقها ٢٥ م','الطابق الأرضي عرضه ٢٠ م وعمقه ٢٥ م',
      'معارض عرضها ٥ م وعمقها ٦ م','معارض ٥×٦ م','website 30×40 m'])
      assert.equal(analyzeBrief(text).candidates.some(r=>r.metric.startsWith('site_')),false,text);
  }],
  ['The plot has both labelled sides after an explicit shape', () => {
    const brief='مستودع على أرض مستطيلة عرضها ٣٢ م وعمقها ٤٥ م. شارع جنوبي ٢٤ م. دور واحد.';
    assert.deepEqual(analyzeBrief(brief).candidates.map(c=>[c.metric,c.expected]),
      [['site_width_m',32],['site_depth_m',45],['level_count',1]]);
  }],
  ['Standalone Arabic dimensions and dual floors keep exact reviewable evidence', () => {
    const brief='🏡 عمارة سكنية\n٢٠ متر في ٢٥ متر\nدورين';
    const a=analyzeBrief(brief);
    assert.deepEqual(a.candidates.map(r=>[r.metric,r.expected]),[['site_width_m',20],['site_depth_m',25],['level_count',2]]);
    assert.ok(a.candidates.slice(0,2).every(r=>r.source==='inferred'&&!r.confirmed));
    const p=buildBriefProgram(form(brief,{levels:'2'}));evidence(p);
    assert.equal(p.requirements[2].evidence,'دورين');
    for(const text of ['عرض 100 متر\n150 متر عمق','100 متر عرض\nعمق 150 متر']){
      assert.deepEqual(analyzeBrief(text).candidates.map(r=>[r.metric,r.expected]),[['site_width_m',100],['site_depth_m',150]]);
    }
    assert.deepEqual(analyzeBrief('۲۰۰۰ سم في ۲۵ متر').candidates.map(r=>r.expected),[20,25]);
    for(const text of ['غرفة 20 متر في 25 متر','غرفة عرض 4 متر','100 عرض\n150 عمق','دورين أو ثلاثة','لا أريد دورين','20 متر في 25 متر تقريبًا'])assert.equal(analyzeBrief(text).candidates.length,0,text);
    assert.throws(()=>buildBriefProgram(form(brief,{levels:'3'})),/تعارض/);
  }],
  ['Arabic quantities and original Unicode spans', () => {
    const brief='🏡 فيلا. عرض الموقع ٢٠ متر؛ عمق الموقع ٢٥ متر؛ عدد الأدوار ٣؛ إجمالي ٤ غرف نوم.';
    const a=analyzeBrief(brief);
    assert.equal(a.candidates.find(r=>r.metric==='site_width_m').expected,20);
    assert.equal(a.candidates.find(r=>r.role==='bedroom').expected,4);
    for(const r of a.candidates)assert.equal(Array.from(brief).slice(r.source_span.start,r.source_span.end).join(''),r.evidence);
    const p=buildBriefProgram(form(brief,{rows:[{metric:'room_count',role:'bedroom',expected:'4'}]}));
    evidence(p);assert.equal(p.requirements.find(r=>r.role==='bedroom').evidence,'٤ غرف نوم');
    assert.ok(p.brief.startsWith(brief));
  }],
  ['Explicit units convert to meters without inventing absent dimensions', () => {
    const a=analyzeBrief('عرض الموقع ۲۵۰۰ سم؛ عمق الموقع 30000 mm؛ 2 floors.');
    assert.equal(a.candidates.find(r=>r.metric==='site_width_m').expected,25);
    assert.equal(a.candidates.find(r=>r.metric==='site_depth_m').expected,30);
    assert.equal(a.candidates.find(r=>r.metric==='level_count').expected,2);
    assert.equal(analyzeBrief('مستودع مساحته ٥٠٠٠ م²').candidates.length,0);
    assert.equal(analyzeBrief('غرفة بعرض 4 متر وعمق 5 متر').candidates.length,0);
    assert.equal(analyzeBrief('عرض الموقع 20 feet').candidates.length,0);
  }],
  ['Unlabelled dimension order remains an explicitly confirmed interpretation', () => {
    const a=analyzeBrief('أبعاد الموقع ٢٠ × ٢٥ متر');
    assert.equal(a.candidates.length,2);assert.ok(a.candidates.every(r=>r.source==='inferred'&&!r.confirmed));
    const p=buildBriefProgram(form('أبعاد الموقع ٢٠ × ٢٥ متر'));
    assert.equal(p.requirements[0].source,'inferred');evidence(p);
  }],
  ['Do not turn per-floor, conditional, negative, approximate or fractional counts into totals', () => {
    for(const text of ['٣ غرف نوم في كل دور','٣ غرف نوم بالدور الأرضي','لا أريد ٣ غرف نوم','إذا أمكن ٣ غرف نوم','حوالي ٣ غرف نوم','3 bedrooms per floor','3.5 bedrooms','عدد الأدوار ٢ أو ٣','عدد الأدوار ٣-٤','3–4 bedrooms','1,000 bedrooms','-3 bedrooms','على الأقل ٣ غرف نوم','٣ غرف نوم على الأقل']) {
      assert.equal(analyzeBrief(text).candidates.length,0,text);
      assert.ok(analyzeBrief(text).questions.length,text);
    }
  }],
  ['Thousands-grouped measured areas do not create fake ambiguity questions', () => {
    const text='أريد مستودعًا بمساحة بناء إجمالية تقارب 5,000 م²، ثم Zoning Plan يوزع المساحة الإجمالية 5,000 م²، ولا تفترض أن مساحة الأرض نفسها 5,000 م².';
    const a=analyzeBrief(text);
    assert.equal(a.questions.length,0,'5,000 m² is a measured area with a thousands separator, not a range');
    assert.equal(a.candidates.length,0,'unsupported area wording must remain prose rather than become an invented hard requirement');
    assert.ok(analyzeBrief('1,000 bedrooms').questions.length,'non-area grouped counts remain reviewable instead of silently becoming totals');
  }],
  ['Warehouse site/building envelope stops in requirements before design options', () => {
    const reqs=(target=5000,levels=1)=>[
      {metric:'site_width_m',expected:50},{metric:'site_depth_m',expected:100},
      {metric:'level_count',expected:levels},{metric:'building_target_area_m2',expected:target},
    ];
    const blocked=warehouseRequirementsPreflight(reqs());
    assert.equal(blocked.status,'BUILDABLE_ENVELOPE_NOT_VERIFIED');
    assert.equal(blocked.site_area_m2,5000);assert.equal(blocked.unallocated_site_area_m2,0);assert.equal(blocked.may_generate_layout,false);
    assert.equal(warehouseRequirementsPreflight(reqs(2000)).status,'FEASIBLE_FOR_LAYOUT_PREFLIGHT');
    assert.equal(warehouseRequirementsPreflight(reqs(5000,2)).may_generate_layout,true);
    assert.equal(warehouseRequirementsPreflight(reqs(10001,2)).status,'BUILDING_TARGET_EXCEEDS_THEORETICAL_FLOOR_AREA');
    assert.equal(warehouseRequirementsPreflight(reqs().slice(0,3)).status,'NOT_EVALUATED');
    const warehouse=form('مستودع لوجستي',{type:'warehouse',width:'50',depth:'100',levels:'1',rows:[{metric:'building_target_area_m2',expected:'5000'}]});
    assert.throws(()=>buildBriefProgram(warehouse),/تستهلك كامل مساحة الموقع/);
    assert.doesNotThrow(()=>buildBriefProgram(form('مستودع لوجستي',{type:'warehouse',width:'50',depth:'100',levels:'1',rows:[{metric:'building_target_area_m2',expected:'2000'}]})));
    assert.doesNotThrow(()=>buildBriefProgram(form('مشروع سكني',{type:'residential',width:'50',depth:'100',levels:'1',rows:[{metric:'building_target_area_m2',expected:'5000'}]})));
  }],
  ['Conflicting description and inputs stop before generation', () => {
    assert.throws(()=>buildBriefProgram(form('عرض الموقع ٢٢ متر')),/تعارض/);
    assert.throws(()=>buildBriefProgram(form('عرض الموقع 20 متر؛ عرض الموقع 22 متر')),/تعارض/);
    assert.throws(()=>buildBriefProgram(form('عدد الأدوار 3؛ 4 غرف نوم')),/غرف النوم/);
    assert.throws(()=>buildBriefProgram(form('طلب بناء',{rows:[{metric:'room_count',role:'bedroom',expected:'1.5'}]})),/صحيح/);
    assert.throws(()=>buildBriefProgram(form('طلب بناء',{width:''})),/عرض الموقع/);
    assert.throws(()=>buildBriefProgram(form('طلب بناء',{width:'0'})),/موجبة/);
  }],
  ['Manual answers get exact separately labelled source spans', () => {
    const p=buildBriefProgram(form('مستودع باستلام وشحن',{type:'warehouse',rows:[{metric:'dock_count',role:'',expected:'0'}]}));
    evidence(p);const dock=p.requirements.find(r=>r.metric==='dock_count');
    assert.equal(dock.expected,0);assert.equal(dock.source_id,'brief:form');
    assert.ok(dock.evidence.includes('الأرصفة'));
    assert.throws(()=>buildBriefProgram(form('طلب بناء',{rows:[{metric:'room_count',role:'',expected:'2'}]})),/استخدام/);
  }],
  ['Exact dock counts differ from minimum groups and repeated facts are not added', () => {
    const a=analyzeBrief('عدد الأرصفة ٤؛ ٤ أرصفة؛ على الأقل ٣ مجموعات رفوف');
    assert.equal(a.candidates.filter(r=>r.metric==='dock_count').length,1);
    assert.equal(a.candidates.find(r=>r.metric==='min_rack_group_count').expected,3);
    assert.equal(analyzeBrief('أربعة أرصفة').candidates.length,0);
    assert.equal(analyzeBrief('٤ رفوف').candidates.length,0);
  }],
  ['No silent merging of conflicting rows, unsupported selectors or oversized programs', () => {
    const rows=[{metric:'room_count',role:'bedroom',expected:2},{metric:'room_count',role:'bedroom',expected:3}];
    assert.throws(()=>buildBriefProgram(form('طلب بناء',{rows})),/تعارض/);
    assert.throws(()=>buildBriefProgram(form('طلب بناء',{rows:[{metric:'unknown',expected:2}]})),/متطلب/);
    assert.throws(()=>buildBriefProgram(form('x'.repeat(60001))),/الحد/);
  }],
  ['Requirement identities survive row reordering and legacy reopen when evidence is unchanged', () => {
    const initialRows=[
      {metric:'room_count',role:'bedroom',expected:'2'},
      {metric:'min_space_area_by_role_m2',role:'bedroom',expected:'18'},
    ];
    const first=buildBriefProgram(form('طلب بناء',{rows:initialRows}));
    const firstIds=new Map(first.requirements.map(r=>[JSON.stringify([r.metric,r.role||'']),r.id]));
    const reordered=buildBriefProgram(form(first.brief,{savedRequirements:first.requirements,rows:[
      {metric:'room_count',role:'kitchen',expected:'1'},
      initialRows[1],initialRows[0],
    ]}));
    evidence(reordered);
    for(const r of first.requirements){
      const current=reordered.requirements.find(x=>x.metric===r.metric&&(x.role||'')===(r.role||''));
      assert.equal(current.id,r.id,'unchanged requirement identity must survive form row reordering');
    }
    const kitchen=reordered.requirements.find(r=>r.role==='kitchen');
    assert.ok(kitchen&&!new Set(firstIds.values()).has(kitchen.id),'new requirement needs a fresh non-colliding identity');

    // If the engineer rewrites the brief and retires the old evidence, a changed
    // requirement must not inherit that retired identity merely because the
    // local fresh-id counter reaches the same brief-N slot.
    const changed=buildBriefProgram(form('طلب بناء',{savedRequirements:first.requirements,rows:[
      {metric:'room_count',role:'bedroom',expected:'3'},
      initialRows[1],
    ]}));
    const oldBedroom=first.requirements.find(r=>r.metric==='room_count'&&r.role==='bedroom');
    const changedBedroom=changed.requirements.find(r=>r.metric==='room_count'&&r.role==='bedroom');
    assert.notEqual(changedBedroom.id,oldBedroom.id,'changed requirement value must receive a new provenance identity');
    assert.ok(!new Set(first.requirements.map(r=>r.id)).has(changedBedroom.id),'fresh identity must not recycle a retired saved requirement id');

    const legacyBrief='طلب بناء\nالعرض: 20\nالعمق: 25\nعدد الأدوار: 3\nroom_count bedroom: 2';
    const legacySaved=[
      {id:'brief-site_width_m',metric:'site_width_m',expected:20,source:'requested',evidence:'العرض: 20',confirmed:true},
      {id:'brief-site_depth_m',metric:'site_depth_m',expected:25,source:'requested',evidence:'العمق: 25',confirmed:true},
      {id:'brief-level_count',metric:'level_count',expected:3,source:'requested',evidence:'عدد الأدوار: 3',confirmed:true},
      {id:'program-0',metric:'room_count',role:'bedroom',expected:2,source:'requested',evidence:'room_count bedroom: 2',confirmed:true},
    ];
    const migrated=buildBriefProgram(form(legacyBrief,{savedRequirements:legacySaved,rows:[{metric:'room_count',role:'bedroom',expected:'2'}]}));
    evidence(migrated);
    for(const prior of legacySaved){
      const current=migrated.requirements.find(r=>r.metric===prior.metric&&(r.role||'')===(prior.role||''));
      assert.equal(current.id,prior.id,'legacy requirement identity must survive provenance-span migration');
    }
  }],
  ['Reopening retains the original evidence and never upgrades unknown input to a measured value', () => {
    const p=buildBriefProgram(form('طلب بناء'));
    const restored=buildBriefProgram(form(p.brief,{savedRequirements:p.requirements}));
    evidence(restored);assert.equal(restored.requirements[0].evidence,p.requirements[0].evidence);
    assert.equal(restored.brief,p.brief,'reopening must not append duplicate metadata that changes the confirmed program');
    assert.deepEqual(restored.requirements,p.requirements,'a saved manual answer must not become a quoted description requirement');
    assert.throws(()=>buildBriefProgram(form('طلب بناء',{depth:'NaN'})),/موجبة/);
    assert.throws(()=>buildBriefProgram(form('طلب بناء',{rows:[{metric:'dock_count',expected:' '}]})),/غير محددة/);
    const source=form('طلب بناء',{rows:[{metric:'room_count',role:'bedroom',expected:'2'}]});
    const snapshot=JSON.stringify(source);buildBriefProgram(source);assert.equal(JSON.stringify(source),snapshot);
  }],
  ['Land and building are separate sizes; the ground floor is added when the count excludes it (owner decision 3)', () => {
    const plot='عمارة سكنية على أرض ٢٥×٣٠ م، والمبنى ٢٠×٢٥ م، ثلاث أدوار';
    // «ثلاث أدوار» in words is a floor count too (owner launch test 2026-12-02, A-8).
    assert.deepEqual(analyzeBrief(plot).candidates.map(r=>[r.metric,r.expected,r.source]),
      [['building_width_m',20,'inferred'],['building_depth_m',25,'inferred'],['level_count',3,'requested'],['site_width_m',25,'inferred'],['site_depth_m',30,'inferred']]);
    const p=buildBriefProgram(form(plot,{width:'25',depth:'30',buildingWidth:'20',buildingDepth:'25'}));evidence(p);
    assert.deepEqual(Object.fromEntries(p.requirements.map(r=>[r.metric,r.expected])),
      {site_width_m:25,site_depth_m:30,level_count:3,building_width_m:20,building_depth_m:25});
    assert.throws(()=>buildBriefProgram(form(plot,{width:'25',depth:'30'})),/عرض المبنى.*في الوصف|ورد متطلب عرض المبنى/,'a building size in the brief must be confirmed, not dropped');
    assert.throws(()=>buildBriefProgram(form('عمارة',{buildingWidth:'22'})),/أكبر من عرض الموقع/);
    assert.deepEqual(analyzeBrief('عمارة. عرض المبنى ٢٠ م وعمقه ٢٥ م.').candidates.map(r=>[r.metric,r.expected,r.evidence]),
      [['building_width_m',20,'عرض المبنى ٢٠ م'],['building_depth_m',25,'وعمقه ٢٥ م']]);
    const optional=buildBriefProgram(form('عمارة سكنية'));
    assert.ok(!optional.requirements.some(r=>r.metric.startsWith('building_')),'an empty building size stays unconfirmed');
    const excluded='أبغى عمارة سكنية. عرض الأرض ٢٤ م. عمق الأرض ٢٨ م. ٣ أدوار غير الأرضي.';
    assert.deepEqual(analyzeBrief(excluded).candidates.filter(r=>r.metric==='level_count').map(r=>[r.expected,r.evidence]),[[4,'٣ أدوار غير الأرضي']]);
    evidence(buildBriefProgram(form(excluded,{width:'24',depth:'28',levels:'4'})));
    assert.throws(()=>buildBriefProgram(form(excluded,{width:'24',depth:'28',levels:'3'})),/تعارض/);
    for(const [text,n,quote] of [['عمارة سكنية. أرضي + ٣ أدوار.',4,'أرضي + ٣ أدوار'],['عمارة سكنية. دورين فوق الأرضي.',3,'دورين فوق الأرضي'],
      ['عمارة. عدد الأدوار ٣ شاملة الأرضي.',3,'عدد الأدوار ٣']])
      assert.deepEqual(analyzeBrief(text).candidates.filter(r=>r.metric==='level_count').map(r=>[r.expected,r.evidence]),[[n,quote]],text);
  }],
  ['Arabic-keyboard digits are accepted and absurd sizes are refused in Arabic before any paid request', () => {
    assert.equal(normalizeNumberText('٢٠٫٥'),'20.5');assert.equal(normalizeNumberText('۲۵'),'25');
    assert.equal(normalizeNumberText('20,5'),'20.5');assert.equal(normalizeNumberText('١٬٢٠٠'),'1200');
    const p=buildBriefProgram(form('عمارة سكنية',{width:'٢٠٫٥',depth:'٢٥',levels:'٣'}));
    assert.deepEqual(p.requirements.map(r=>[r.metric,r.expected]),[['site_width_m',20.5],['site_depth_m',25],['level_count',3]]);
    assert.throws(()=>buildBriefProgram(form('عمارة سكنية',{width:'99999'})),/الحد المدعوم للمشاريع السكنية \(200 م\)/);
    assert.throws(()=>buildBriefProgram(form('عمارة سكنية',{levels:'100'})),/الحد المدعوم للمشاريع السكنية \(30 دورًا\)/);
    assert.throws(()=>buildBriefProgram(form('عمارة سكنية',{buildingWidth:'201'})),/200 م/);
    assert.equal(buildBriefProgram(form('مستودع',{type:'warehouse',width:'400',depth:'300',levels:'1'})).requirements[0].expected,400,'warehouses keep a wider limit');
    assert.throws(()=>buildBriefProgram(form('مستودع',{type:'warehouse',width:'4000',levels:'1'})),/للمستودعات \(1000 م\)/);
  }],
  ['The owner\'s detailed brief (live QA): plot width from the street frontage, depth, listed floors and the plot area check', () => {
    const owner=readFileSync(new URL('./fixtures/brief_reader/owner_brief.txt',import.meta.url),'utf8');
    const a=analyzeBrief(owner);
    assert.deepEqual(a.candidates.filter(r=>r.metric!=='stated_room_size_m').map(r=>[r.metric,r.expected,r.evidence]),
      [['level_count',3,'أرضي وأول وثانٍ'],['site_width_m',20,'عرض الواجهة الشمالية ٢٠ م'],['site_depth_m',25,'عمق الأرض ٢٥ م']]);
    // Its room sizes are read too, each with its own words (owner launch test 2026-12-02, A-1),
    // as acs_brief_check reads them (test_stated_room_sizes.mjs holds the two readers equal).
    // «السفرة ٣ × ٣٫٤» is the owner's dining room (owner 2026-12-08, Saudi words), read since #380.
    // «مستودع المؤن ١٫٥ × ١٫٨» opens a bulleted line and is read as the pantry since FB-47.
    assert.deepEqual(a.candidates.filter(r=>r.metric==='stated_room_size_m').map(r=>r.evidence).slice(0,6),
      ['مجلس الضيوف ٤ × ٤٫٥','الصالة العائلية ٤٫٢ × ٤٫٨','السفرة ٣ × ٣٫٤','المطبخ الرئيسي ٣٫٤ × ٤','مستودع المؤن ١٫٥ × ١٫٨','غرفة النوم الرئيسية ٣٫٨ × ٤']);
    assert.equal(a.site_area_m2.value,500);assert.equal(a.site_area_m2.matches,true);
    assert.equal(a.questions.length,2,'only the approximate building block and a per-floor count are questioned');
    evidence(buildBriefProgram(form(owner)));
    // One clean sentence is still read when another sentence on the same line is qualified.
    assert.deepEqual(analyzeBrief('عرض الأرض ٢٠ م. في كل دور ٣ غرف نوم.').candidates.map(r=>[r.metric,r.expected]),[['site_width_m',20]]);
    assert.equal(analyzeBrief('عرض الأرض ٢٠ م. في كل دور ٣ غرف نوم.').questions.length,1);
    for(const [text,n] of [['أرضي + ٢',3],['أرضي+3',4],['دور أرضي ودور أول',2],['من أرضي وأول وثاني وثالث',4]])
      assert.deepEqual(analyzeBrief(text).candidates.map(r=>[r.metric,r.expected]),[['level_count',n]],text);
    for(const text of ['في الأرضي والأول','أرضي وأول أو ثاني','الأرضي والأول والثالث','لا أريد أرضي وأول'])assert.equal(analyzeBrief(text).candidates.length,0,text);
  }],
  ['A floor list that names one dwelling, and a floor heading\'s room count, are not building totals (owner corner brief, live)', () => {
    const corner=readFileSync(new URL('./fixtures/brief_reader/corner_duplex_brief.txt',import.meta.url),'utf8');
    const a=analyzeBrief(corner);
    // «اجعل الأرضي والأول مسكنًا واحدًا … وخصص الدور الثاني لشقة»: three floors, not two.
    // «من ثلاثة أدوار» in words is read now (owner launch test 2026-12-02, A-8): 3, never the list's 2.
    assert.deepEqual(a.candidates.filter(r=>r.metric==='level_count').map(r=>[r.expected,r.evidence]),[[3,'من ثلاثة أدوار']]);
    // «٣. الدور الأول — أربع غرف نوم»: the first floor's bedrooms, not the building's.
    assert.equal(a.candidates.filter(r=>r.metric==='room_count').length,0);
    assert.ok(a.questions.some(q=>q.includes('الدور الأول — أربع غرف نوم')&&q.includes('لا للمبنى كله')),JSON.stringify(a.questions));
    // The confirmed card (24 × 30 m, three floors) passes with the brief unchanged.
    const p=buildBriefProgram(form(corner,{width:'24',depth:'30',levels:'3',buildingWidth:'16',buildingDepth:'18'}));
    assert.equal(p.requirements.find(r=>r.metric==='level_count').expected,3);
    for(const text of ['اجعل الأرضي والأول مسكنًا واحدًا، وخصص الدور الثاني لشقة','الأرضي والأول دوبلكس، والطابق الثالث سطح'])
      assert.equal(analyzeBrief(text).candidates.length,0,text);
    // A full list stays exact even when a listed floor is named again.
    for(const [text,n] of [['تتكون العمارة من أرضي وأول وثانٍ. الدور الثاني شقة مستقلة',3],['أرضي وأول. الدور الأول لغرف النوم',2]])
      assert.deepEqual(analyzeBrief(text).candidates.map(r=>[r.metric,r.expected]),[['level_count',n]],text);
    for(const text of ['الدور الأول: ٤ غرف نوم','الدور الأرضي — ثلاث غرف نوم','4 غرف نوم في الطابق الثاني']){
      const b=analyzeBrief(text);assert.equal(b.candidates.length,0,text);assert.equal(b.questions.length,1,text);
    }
    // A building total is still read.
    assert.deepEqual(analyzeBrief('أربع غرف نوم').candidates.map(r=>[r.metric,r.expected]),[['room_count',4]]);
  }],
  ['A full design carries the plot and floors the client stated, never the designer\'s own (review #1)', () => {
    // The brief's explicit numbers, with their own words as evidence.
    const brief='أبغى فيلا عائلية في جدة. عرض الأرض ١٨ متر وعمق الأرض ٢٨ متر. عدد الأدوار ٢ شاملة الأرضي.';
    let p=buildStatedProgram({brief});evidence(p);
    assert.equal(p.brief,brief,'nothing appended when the brief says it');
    assert.deepEqual(p.requirements.map(r=>[r.id,r.metric,r.expected,r.source,r.source_id]),
      [['stated-site_width_m','site_width_m',18,'requested','brief:text'],['stated-site_depth_m','site_depth_m',28,'requested','brief:text'],
       ['stated-level_count','level_count',2,'requested','brief:text']]);
    assert.equal(statedText(p.requirements),'عرض الأرض 18 م، عمق الأرض 28 م، عدد الأدوار 2');
    // Step ١ fields the brief does not state are written into it, as requested rows.
    p=buildStatedProgram({brief:'فيلا 5 أدوار على أرض 30 × 40 م',width:'30',depth:'٤٠'});evidence(p);
    assert.deepEqual(p.requirements.map(r=>[r.metric,r.expected,r.source_id]),
      [['site_width_m',30,'brief:form'],['site_depth_m',40,'brief:form'],['level_count',5,'brief:text']]);
    assert.ok(p.brief.endsWith('\nعرض الموقع (م): 30\nعمق الموقع (م): 40'),p.brief);
    // A box he filled is the row even where the words say the same (release A): its own line is the evidence.
    p=buildStatedProgram({brief,width:'18',levels:'2'});evidence(p);
    assert.deepEqual(p.requirements.map(r=>[r.metric,r.expected,r.source_id]),
      [['site_width_m',18,'brief:form'],['site_depth_m',28,'brief:text'],['level_count',2,'brief:form']]);
    assert.ok(p.brief.endsWith('\nعرض الموقع (م): 18\nعدد الأدوار: 2'),p.brief);
    // A box the page filled from his words is their reading, so they give the row (it is asked about, not held);
    // beside a storey that may be one more, no row; and what only the box says is its own row as before.
    p=buildStatedProgram({brief,width:'18',levels:'2',read:['site_width_m','level_count']});evidence(p);
    assert.deepEqual([p.requirements.map(r=>r.source_id),p.brief],[['brief:text','brief:text','brief:text'],brief]);
    assert.deepEqual(buildStatedProgram({brief:'فيلا دورين وغرفة سائق في السطح',levels:'2',read:['level_count']},[]).requirements,[]);
    assert.deepEqual(buildStatedProgram({brief:'فيلا على أرض 30 × 40 م',width:'30',read:['site_width_m']}).requirements.map(r=>r.source_id),['brief:form']);
    // An ambiguous «30 × 40» alone is not a stated width and depth (its order is the owner's to confirm).
    assert.deepEqual(buildStatedProgram({brief:'فيلا على أرض 30 × 40 م'}).requirements,[]);
    // «دورين وملحق علوي»: the annex may be a level of the design, so the brief's count is not held.
    assert.deepEqual(buildStatedProgram({brief:'فيلا سكنية من دورين وملحق علوي على أرض ٢٠×٣٠ م'}).requirements,[]);
    assert.equal(buildStatedProgram({brief:'فيلا دورين وقبو',levels:'3'}).requirements[0].expected,3,'a typed count still is');
    // Nothing stated: no rows and the brief as written.
    assert.deepEqual(buildStatedProgram({brief:'مستودع'}),{brief:'مستودع',requirements:[]});
    p=buildStatedProgram({brief:'صمّم المبنى كما في مخططي المرفوع.',levels:'2'});evidence(p);
    assert.equal(p.requirements[0].expected,2);
    // A field that disagrees with the brief, or a bad value, is refused before any paid start.
    assert.throws(()=>buildStatedProgram({brief:'عدد الأدوار ٢',levels:'3'}),/تعارض بين الوصف والحقول في عدد الأدوار/);
    assert.throws(()=>buildStatedProgram({brief:'فيلا',levels:'2.5'}),/عددًا صحيحًا موجبًا/);
    assert.throws(()=>buildStatedProgram({brief:'فيلا',width:'-3'}),/قيمة موجبة بالمتر/);
  }],
  ['A basement the brief rules out, or a total it states, keeps its floor count (live 2026-12-07)', () => {
    // «بدون قبو» was read as a basement, so the owner's three storeys were not held at all.
    const owner='عمارة سكنية من ٣ أدوار إجمالًا: الأرضي والأول والثاني، بدون قبو، على أرض ٢٠×٢٥ متر، في كل دور شقتان، مع درج مركزي وحوش خلفي.';
    const p=buildStatedProgram({brief:owner});evidence(p);
    assert.deepEqual(p.requirements.map(r=>[r.metric,r.expected,r.source_id]),[['level_count',3,'brief:text']]);
    assert.equal(statedText(p.requirements),'عدد الأدوار 3');
    const held={'عمارة ٣ أدوار بلا قبو':3,'عمارة ٣ أدوار من غير بدروم':3,'عمارة ٣ أدوار، ما فيه سرداب':3,'عمارة ٣ أدوار، لا قبو ولا ملحق':3,
      'عمارة ٣ أدوار، ما في ميزانين':3,'عمارة ٣ أدوار، ولا يوجد قبو':3,'building of 3 floors, no basement':3,'3 storeys without a basement':3,
      'إجمالي ٣ أدوار بما فيها القبو':3,'٣ أدوار إجمالًا مع قبو':3,'عمارة من 4 طوابق بما فيها البدروم':4,'فيلا دورين، غرفة نوم رئيسية بحمام ملحق':2,
      // FB-05 (D1-39): a basement is below the storeys counted, «ثلاثة أدوار وقبو» holds three
      'ثلاثة أدوار وقبو':3,'عمارة ٣ أدوار. وفيها قبو للمواقف.':3,'عمارة ٣ أدوار غير القبو':3,
      // the page asks about the scope of a clause with «لا» («راجع الشرط أو نطاق العدد») and the owner types the count
      'عمارة ٣ أدوار لا تشمل القبو':null,
      // still not held: the annex may be a storey the count leaves out
      'فيلا دورين وملحق علوي':null,'فيلا دورين بدون قبو وملحق علوي':null,'فيلا دورين وملحق، تصميم شامل':null};
    for(const [brief,count] of Object.entries(held)){
      const rows=buildStatedProgram({brief}).requirements.filter(r=>r.metric==='level_count');
      assert.equal(rows.length?rows[0].expected:null,count,brief);
    }
    // the same words as the server's reader (acs_brief_check.extra_level)
    for(const [text,extra] of [['no basement',false],['3 storeys without a basement',false],['3 floors and a basement',true],
      ['3 floors in total including the basement',false],['فيلا مع ظروف خاصة',false],['عمارة ٣ أدوار بدون قبو أو ملحق',false],
      ['عمارة ٣ أدوار ولا يوجد قبو',false]])
      assert.equal(statesExtraLevel(text),extra,text);
  }],
  ['A dwelling over two floors is not the building floor count (review 95)', () => {
    // «شقة على دورين», «يمتد على الدورين الأرضي والأول»: the floors one dwelling (a duplex) spans.
    // Before, the second brief read 2 and 3 and buildStatedProgram threw «تعارض في الوصف».
    for(const [brief,count] of [['عمارة سكنية فيها شقة على دورين وشقة مستقلة فوقها.',null],
      ['عمارة سكنية فيها شقة من دورين وشقة فوقها.',null],
      ['عمارة من ثلاثة أدوار: دوبلكس يمتد على الدورين الأرضي والأول وشقة مستقلة في الثاني.',3],
      // the building's own floors are still read (acs_brief_check reads the same)
      ['عمارة سكنية من دورين وفي كل دور شقتان.',2],['فيلا من دورين على أرض ٢٠ × ٣٠.',2],['فيلا دوبلكس من دورين.',2]]){
      const rows=buildStatedProgram({brief}).requirements.filter(r=>r.metric==='level_count');
      assert.equal(rows.length?rows[0].expected:null,count,brief);
      assert.deepEqual(analyzeBrief(brief).candidates.filter(r=>r.metric==='level_count').map(r=>r.expected),count===null?[]:[count],brief);
    }
  }],
  ['An approximate plot size in Arabic-Indic digits is read for the owner to confirm (journey 2026-11-30)', () => {
    // «اقرأ الأرقام من وصفي» read nothing from this sentence, not even a question.
    const brief='فيلا دور واحد (دور أرضي فقط) على أرض تقريبًا ٣٠٫١٠ × ٢٨٫٤٨ م، والمدخل الرئيسي والمواقف من جهة أسفل المخطط.';
    const a=analyzeBrief(brief);
    const plot=a.candidates.filter(c=>/^site_/.test(c.metric));
    assert.deepEqual(plot.map(c=>[c.metric,c.expected,c.source,c.confirmed]),[['site_width_m',30.1,'inferred',false],['site_depth_m',28.48,'inferred',false]]);
    assert.equal(plot[0].evidence,'أرض تقريبًا ٣٠٫١٠ × ٢٨٫٤٨ م','the owner\'s own words, as written');
    const points=Array.from(brief);
    for(const c of a.candidates)assert.equal(points.slice(c.source_span.start,c.source_span.end).join(''),c.evidence);
    assert.ok(a.candidates.every(c=>c.source==='inferred'),'an approximate sentence is never read as requested');
    assert.ok(a.questions.some(q=>q.startsWith('القيمة تقريبية في «فيلا دور واحد')),'the approximation is said');
    for(const word of ['حوالي','تقريباً'])assert.deepEqual(analyzeBrief('على أرض '+word+' 20 × 25 م').candidates.map(c=>c.expected),[20,25],word);
    // Only a plot size is tolerated: an approximate building block, a range or an alternative stays a question.
    for(const text of ['- كتلة المبنى: ١٣ × ١٦ م تقريبًا','أرض 20 × 25 م أو 30 × 30 م تقريبًا','أرض 20-25 × 30 م تقريبًا'])
      assert.equal(analyzeBrief(text).candidates.length,0,text);
  }],
  ['an approximate land and a bedroom count in one description are asked about, on the live page they stopped the review (30 December)',()=>{
    // «الأرض ٤٠٠ متر تقريبًا، ٤ غرف نوم» threw «Cannot read properties of null», and the visitor was shown that sentence.
    for(const land of ['الارض ٤٠٠ متر تقريبا','عندي ارض تقريبًا ٤٠٠ متر','مساحة الأرض حوالي ٥٠٠ متر','قطعة ارض قرابة ٤٠٠ متر','الارض ٢٠ في ٢٥ متر تقريبا'])for(const between of ['. ','، ','\n',' ',' و'])for(const rooms of ['٤ غرف نوم','نبي ٤ غرف نوم ومجلس وصالة','نبي فيلا دورين ٥ غرف نوم ومجلس']){
      const text=land+between+rooms, a=analyzeBrief(text);
      assert.ok(a.questions.some(q=>q.startsWith('القيمة تقريبية في «')),text);
      // Nothing in one line with «تقريبًا» is taken as sure, on a line of its own the count is.
      assert.ok(between==='\n'||a.candidates.every(c=>c.source==='inferred'),text);
      if(between==='\n')assert.deepEqual(a.candidates.filter(c=>c.metric==='room_count'&&c.role==='bedroom').map(c=>c.expected),[/٥ غرف/.test(rooms)?5:4],text);
    }
    // Both sides stay proposals, wherever in the sentence the word stands.
    const sides=analyzeBrief('الارض عرضها ٢٠ متر، وعمقها ٢٥ متر تقريبا');
    assert.deepEqual(sides.candidates.map(c=>[c.metric,c.expected,c.source]),[['site_width_m',20,'inferred'],['site_depth_m',25,'inferred']]);
  }],
  ['live QA 2026-12-10: a street\'s width after the land it runs beside is not the land\'s width',()=>{
    const read=analyzeBrief('عمارة سكنية على أرض 24 × 30 متر. عرض المبنى 20 م وعمقه 24 م. ثلاثة أدوار، شقتان في كل دور. الشارع جنوب الأرض بعرض 15 متر.');
    assert.deepEqual(read.candidates.filter(c=>/^site_/.test(c.metric)).map(c=>[c.metric,c.expected]),[['site_width_m',24],['site_depth_m',30]]);
    assert.deepEqual(analyzeBrief('مستودع على أرض عرضها 80 متر وعمقها 60 متر. الشارع شمالًا بعرض 24 متر.').candidates.map(c=>[c.metric,c.expected]),
      [['site_width_m',80],['site_depth_m',60]]);
    assert.deepEqual(analyzeBrief('مستودع، الأرض بعرض 80 متر').candidates.map(c=>[c.metric,c.expected]),[['site_width_m',80]]);
  }],
];
for(const [name,test] of cases){test();console.log('PASS '+name);}
console.log('BRIEF PROGRAM: '+cases.length+' passed');
