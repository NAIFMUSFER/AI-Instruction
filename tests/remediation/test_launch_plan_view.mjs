import assert from 'node:assert/strict';
import fs from 'node:fs';
import {EXIT_WORDS,PLAN_FIT_SITE_M,PLAN_MIN_VIEW_M,exitLabelAt,panView,planFitView,wholePlotView,zoomView} from '../../public/app/core/plan-labels.mjs';
import {STREET_FRONT,streetSides} from '../../public/app/ui/approved-viewer.mjs';

// Launch test round 1 (2026-12-02), the review plan's view and the approved 3D's
// street side, on the saved live warehouse (tests/remediation/fixtures/launch_round1).
const warehouse=JSON.parse(fs.readFileSync(new URL('./fixtures/launch_round1/warehouse_v1.json',import.meta.url),'utf8'));
const clinic=JSON.parse(fs.readFileSync(new URL('./fixtures/launch_round1/clinic_v1.json',import.meta.url),'utf8'));
const rects=(model,template)=>model.floors[template].rooms.map(room=>room.rect);

{
  // W-5: the 90 × 84 m plot opened whole; the office (12 × 8 m) was a speck.
  const whole=wholePlotView(warehouse.site);
  assert.ok(Math.max(warehouse.site.w,warehouse.site.d)>PLAN_FIT_SITE_M);
  const ground=planFitView(warehouse.site,rects(warehouse,'level_0')),office=planFitView(warehouse.site,rects(warehouse,'level_1'));
  assert.ok(ground[2]*ground[3]<whole[2]*whole[3]*.85,'the ground floor opens on its rooms: '+ground);
  assert.ok(ground[0]<=6&&ground[1]<=6&&ground[0]+ground[2]>=78.4&&ground[1]+ground[3]>=78,'every room in view: '+ground);
  assert.ok(office[2]<20&&office[3]<15&&office[0]<=66.2&&office[0]+office[2]>=78.4,'the office floor opens on the office: '+office);
  // A small plot opens whole, as before.
  assert.deepEqual(planFitView(clinic.site,rects(clinic,'level_0')),wholePlotView(clinic.site));
  assert.notDeepEqual(planFitView(clinic.site,rects(clinic,'level_0'),{force:true}),wholePlotView(clinic.site),'«المبنى» fits the rooms on any plot');
  // Zoom keeps the point under the finger, stops at 4 m across and at the whole plot.
  const at=[72,44],closer=zoomView(ground,2,at,whole);
  assert.ok(Math.abs(closer[2]-ground[2]/2)<1e-9);
  assert.ok(Math.abs((at[0]-closer[0])/closer[2]-(at[0]-ground[0])/ground[2])<1e-9,'the point under the finger stays put');
  let view=ground;for(let i=0;i<20;i++)view=zoomView(view,2,at,whole);
  assert.ok(Math.abs(Math.max(view[2],view[3])-PLAN_MIN_VIEW_M)<1e-9,'no closer than '+PLAN_MIN_VIEW_M+' m: '+view);
  for(let i=0;i<20;i++)view=zoomView(view,.5,at,whole);
  assert.ok(Math.abs(Math.max(view[2],view[3])-Math.max(whole[2],whole[3]))<1e-9,'no wider than the plot: '+view);
  const moved=panView(closer,-500,-500,whole);
  assert.ok(moved[0]+moved[2]>whole[0]&&moved[1]+moved[3]>whole[1],'a pan never leaves the plot wholly: '+moved);
  console.log('PASS W-5: a large plot opens on the floor\'s rooms, zooms about the finger between 4 m and the whole plot, and pans within it');
}
{
  // C-3: «مخرج طوارئ» sits outside the door's wall, along it.
  assert.equal(EXIT_WORDS,'مخرج طوارئ');
  const east=exitLabelAt([16,14.175,16,15.375],1,.35);
  assert.ok(east.vertical&&east.x>16&&Math.abs(east.y-14.775)<1e-9,'outside an east wall, upright along it: '+JSON.stringify(east));
  const north=exitLabelAt([19.4,6,20.6,6],-1,1);
  assert.ok(!north.vertical&&north.y<6&&Math.abs(north.x-20)<1e-9,'above a north wall: '+JSON.stringify(north));
  console.log('PASS C-3: the plan writes «مخرج طوارئ» just outside the exit door, along its wall');
}
{
  // W-2: the approved 3D faces the street the design states.
  assert.deepEqual(streetSides(warehouse.site,[]),['S']);
  assert.deepEqual(streetSides({...warehouse.site,streets:undefined},warehouse.meta.assumptions),['S'],'from «الشارع من جهة الجنوب»');
  assert.deepEqual(streetSides({},['افتراض: الشارع من جهة الشمال بعرض 15 م (غير محدد في الوصف).']),['N']);
  assert.deepEqual(streetSides({streets:['n','E','x']},[]),['N','E'],'a corner plot keeps both streets');
  assert.deepEqual(streetSides({},['لا ذكر للطريق هنا.']),[]);
  // Final audit FA-8 (apartment p6, streets S then E): the site carried no streets and the
  // first street assumption was the second street's, so the 3D faced the doorless east side.
  const corner=['افتراض: ارتداد جانبي (الشمال) 2 م — §4-2-4 (4): المجاورون 2 م حتى خمسة أدوار و3 م لما زاد؛ عدّله حسب اشتراطات أمانة منطقتك.',
    'افتراض: ارتداد على الشارع الثاني (الشرق) 3 م بافتراض عرضه 15 م — §4-2-4 (4): الشوارع الخلفية والجانبية خمس عرض الشارع ولا يقل عن 2 م؛ عدّله حسب اشتراطات أمانة منطقتك.',
    'افتراض: ارتداد أمامي (الجنوب) 4 م — §4-2-4 (4): خمس عرض الشارع ولا يقل عن 3 م؛ عدّله حسب اشتراطات أمانة منطقتك.',
    'افتراض: المواقف في الارتداد الأمامي على شارع الجنوب بصف عمودي عمقه 5.5 م.'];
  assert.deepEqual(streetSides({},corner),['S'],'the front setback names the street, not «الشارع الثاني»');
  assert.deepEqual(streetSides({},[corner[1],corner[3]]),['S'],'a street assumption that is not the second street');
  assert.deepEqual(streetSides({},[corner[1]]),[],'the second street alone is not the front');
  assert.deepEqual(streetSides({},corner,['s','E']),['S','E'],'the plot rules\' streets (workspace state) before any assumption');
  assert.deepEqual(streetSides({streets:['N']},corner,['S','E']),['N'],'the projection\'s own streets first');
  const workspace=fs.readFileSync('public/app/ui/connected-workspace.mjs','utf8');
  assert.ok(workspace.includes('assumptions:state?.planning_assumptions,streets:state?.plot_rules?.streets,'),'the workspace hands the viewer its plot rules\' streets');
  assert.deepEqual([STREET_FRONT.N,STREET_FRONT.S,STREET_FRONT.E,STREET_FRONT.W],['nz','pz','px','nx'],'plan north is −z');
  console.log('PASS W-2: the street side comes from site.streets, else from the design\'s street assumption');
}
