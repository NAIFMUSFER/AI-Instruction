'use strict';
// DXF import keeps the drawing's declared size, its north and its room labels.
// An opened plan is one storey, the one that was drawn (V-104): it used to be repeated
// on three storeys above a lobby nobody drew, under tanks and solar panels, on a lot of
// 30 x 25 m nobody typed.
// The ACS DXF export writes CAD Y = -plan Z (north up) with $INSUNITS=6 (metres);
// importing that convention back must not mirror the plan or rescale it to the site.
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const PW=require('../../tools/pw_chromium.js');
const ROOT=path.resolve(__dirname,'../..'),PUB=path.join(ROOT,'public');
const CSP=/Content-Security-Policy\s*=\s*"([^"]+)"/.exec(fs.readFileSync(path.join(ROOT,'netlify.toml'),'utf8'))[1];
const MIME={'.jpg':'image/jpeg','.svg':'image/svg+xml','.html':'text/html','.js':'text/javascript','.mjs':'text/javascript','.css':'text/css','.json':'application/json','.woff2':'font/woff2'};
const ORIGIN='https://acs-guest.test';

function dxf({insunits,rooms}){
  const out=['0','SECTION','2','HEADER'];
  if(insunits!=null)out.push('9','$INSUNITS','70',String(insunits));
  out.push('0','ENDSEC','0','SECTION','2','ENTITIES');
  for(const r of rooms){
    if(r.pts.length)out.push('0','LWPOLYLINE','8','ACS_SPACE_BOUNDARIES','90',String(r.pts.length),'70','1');
    for(const [x,y] of r.pts)out.push('10',String(x),'20',String(y));
    if(r.label)out.push('0','TEXT','8','ACS_SPACE_LABELS','10',String(r.label[0]),'20',String(r.label[1]),'40','0.3','1',r.label[2]);
  }
  out.push('0','ENDSEC','0','EOF');
  return out.join('\n')+'\n';
}
// North room A (4 x 4 m) above south room B (4 x 6 m), CAD north up.
const rooms=[
  {pts:[[0,0],[4,0],[4,-4],[0,-4]],label:[1,-2,'غرفة شمالية']},
  {pts:[[0,-4],[4,-4],[4,-10],[0,-10]],label:[1,-7,'غرفة جنوبية']},
];
const near=(a,b)=>Math.abs(a-b)<1e-6;

(async()=>{
  const browser=await PW.launch();
  try{
    const ctx=await browser.newContext({viewport:{width:1280,height:860},serviceWorkers:'block'});
    const denied=[];
    await ctx.route('**/*',route=>{
      const u=new URL(route.request().url());
      if(u.origin!==ORIGIN){denied.push(u.href);return route.abort();}
      const file=path.resolve(PUB,'.'+(u.pathname==='/'?'/index.html':u.pathname));
      if(!file.startsWith(PUB+path.sep)||!fs.existsSync(file)||!fs.statSync(file).isFile())return route.fulfill({status:404,body:''});
      return route.fulfill({body:fs.readFileSync(file),headers:{'content-type':MIME[path.extname(file)]||'application/octet-stream','content-security-policy':CSP}});
    });
    const page=await ctx.newPage();const errors=[];page.on('pageerror',e=>errors.push(e.message));
    // Inspect the studio directly. Its text is hidden behind a first-visit welcome.
    await page.goto(ORIGIN+'/?guest=1');
    await page.waitForFunction(()=>window.ACS?.exportModel?.()&&document.querySelector('#acsGuestBanner')?.dataset.recovery==='complete',null,{timeout:60000});
    async function importDxf(name,text){
      await page.locator('#impFile').setInputFiles({name,mimeType:'application/dxf',buffer:Buffer.from(text,'utf8')});
      await page.waitForFunction(()=>/DXF ✓/.test(document.getElementById('impInfo')?.textContent||''),null,{timeout:30000});
      return page.evaluate(()=>({model:window.ACS.exportModel(),info:document.getElementById('impInfo').textContent}));
    }
    // 1. Metres declared: true size, north stays north, labels kept.
    // A number of storeys typed in the form is not a second storey in the file.
    await page.evaluate(()=>{document.getElementById('nFloors').value='3';});
    const metric=await importDxf('north-south.dxf',dxf({insunits:6,rooms}));
    const occupied=metric.model.levels.filter(level=>level.kind!=='roof');
    assert.deepEqual(occupied.map(level=>level.template),['ground'],'the opened plan is one storey: '+JSON.stringify(metric.model.levels));
    assert.deepEqual(metric.model.levels.filter(level=>level.kind==='roof').map(level=>level.auto),[true],'under one roof, marked automatic');
    assert.equal(metric.model.meta.acs_roof?.source,'system_default','and disclosed as the device\'s own');
    const drawn=Object.values(metric.model.floors).flatMap(floor=>floor.rooms||[]);
    assert.deepEqual(drawn.filter(room=>room.role!=='roof_deck').map(room=>room.name),['غرفة شمالية','غرفة جنوبية'],'no room the file does not draw');
    assert.ok(!drawn.some(room=>(room.furniture||[]).length),'and no tank, panel or counter');
    assert.ok(!drawn.some(room=>(room.points||[]).length),'no light, socket, air conditioner or smoke detector the file does not draw');
    assert.deepEqual(metric.model.floors.ground.rooms.map(room=>room.doors.length),[1,1],'one assumed door a room, so it can be entered');
    assert.deepEqual(metric.model.site,{w:6,d:12},'a lot nobody typed is the plan and a metre around it');
    assert.equal(metric.model.meta.acs_land,'assumed');
    const landLine=()=>page.evaluate(()=>{window.ACS.renderAccessibleAlternative();return document.getElementById('acsA11yLand').textContent;});
    assert.equal(await landLine(),'مقاس الأرض غير محدد في هذا التصميم.','and is not said to be the land');
    assert.match(metric.info,/دور واحد كما في الملف/);assert.match(metric.info,/الأبواب مفترضة لأن الملف يرسم حدود الغرف فقط/);
    assert.equal(await page.locator('#guestFeedback').innerText(),'رُسم المخطط دورًا واحدًا كما في الملف. الأبواب مفترضة لأن الملف يرسم حدود الغرف فقط.','what was assumed is said beside the drawing');
    // Review 2026-12-08 (FM-17): what was built, in words that agree with their numbers.
    assert.equal(await page.locator('#status').innerText(),'جاهز: دور واحد وغرفتان');
    const [a,b]=metric.model.floors.ground.rooms;
    assert.deepEqual([a.rect[2],a.rect[3]],[4,4],'declared metres keep the north room size');
    assert.deepEqual([b.rect[2],b.rect[3]],[4,6],'declared metres keep the south room size');
    assert.ok(a.rect[1]<b.rect[1],'the CAD-north room stays north (smaller plan Z): '+JSON.stringify([a.rect,b.rect]));
    assert.ok(near(a.rect[1]+a.rect[3],b.rect[1]),'rooms that share a CAD edge still share it');
    assert.equal(a.name,'غرفة شمالية');assert.equal(b.name,'غرفة جنوبية');
    assert.equal(metric.model.meta.north,'-Z');
    assert.equal(metric.model.meta.acs_dxf_import.true_scale,true);
    assert.match(metric.info,/بالأبعاد الفعلية/);
    // 2. Millimetres declared: converted, not fitted to the site.
    const mm=await importDxf('north-south-mm.dxf',dxf({insunits:4,rooms:rooms.map(r=>({...r,pts:r.pts.map(([x,y])=>[x*1000,y*1000]),label:[r.label[0]*1000,r.label[1]*1000,r.label[2]]}))}));
    const [am,bm]=mm.model.floors.ground.rooms;
    assert.ok(near(am.rect[2],4)&&near(am.rect[3],4)&&near(bm.rect[3],6),'millimetre drawings convert to metres');
    assert.ok(am.rect[1]<bm.rect[1]);
    // 3. No declared unit: the one that gives a building's size is assumed, as the server
    // assumes it (acs_plan_dxf.units), and the page says so beside the drawing.
    const scaled=k=>rooms.map(r=>({pts:r.pts.map(([x,y])=>[x*k,y*k]),label:[r.label[0]*k,r.label[1]*k,r.label[2]]}));
    const said=()=>page.locator('#guestFeedback').innerText();
    const silent=await importDxf('no-unit.dxf',dxf({insunits:null,rooms}));
    assert.deepEqual(silent.model.floors.ground.rooms.map(room=>room.rect.slice(2)),[[4,4],[4,6]],'a drawing that is ten long is ten metres');
    assert.equal(silent.model.meta.acs_dxf_import.true_scale,false);assert.equal(silent.model.meta.acs_dxf_import.unit_source,'assumed');
    assert.match(silent.info,/وحدة الرسم المتر افتراضًا/);assert.match(await said(),/لا يذكر وحدة الرسم؛ افترضنا أنها المتر، فمقاس المخطط 4 × 10 م/);
    // A header that says metres over millimetres drew a building ten kilometres long.
    const wrong=await importDxf('wrong-unit.dxf',dxf({insunits:6,rooms:scaled(1000)}));
    assert.deepEqual(wrong.model.floors.ground.rooms.map(room=>room.rect.slice(2).map(v=>+v.toFixed(6))),[[4,4],[4,6]]);
    assert.match(await said(),/يذكر أن وحدته المتر، لكن المقاس بها لا يناسب مبنى؛ افترضنا أنها المليمتر/);
    // No unit gives a building: fitted to the lot, disclosed, still not mirrored.
    const unitless=await importDxf('unitless.dxf',dxf({insunits:null,rooms:scaled(.001)}));
    const [au,bu]=unitless.model.floors.ground.rooms;
    assert.equal(unitless.model.meta.acs_dxf_import.true_scale,false);
    assert.ok(au.rect[2]>4,'a drawing no unit fits is fitted to the site');
    assert.ok(au.rect[1]<bu.rect[1],'a unit-less drawing is not mirrored either');
    assert.match(unitless.info,/بلا وحدة معلنة/);assert.match(await said(),/المقاسات على الشاشة تقريبية/);
    assert.deepEqual(unitless.model.site,{w:30,d:25},'only such a drawing is fitted to the form\'s lot');assert.equal(unitless.model.meta.acs_land,'assumed');
    // 4. A lot the visitor typed is kept when the plan fits inside it.
    await page.evaluate(()=>{document.getElementById('siteW').value='20';document.getElementById('siteD').value='18';});
    const typed=await importDxf('north-south-typed.dxf',dxf({insunits:6,rooms}));
    assert.deepEqual(typed.model.site,{w:20,d:18});assert.equal(await landLine(),'الأرض: العرض 20 م، والعمق 18 م.');
    assert.deepEqual(typed.model.floors.ground.rooms.map(room=>room.rect),[[1,1,4,4],[1,5,4,6]],'the plan keeps its size on the typed lot');
    await page.evaluate(()=>{document.getElementById('siteW').value='';document.getElementById('siteD').value='';});
    // 4b. A basement goes under the ground storey, and an L-shaped room keeps its shape: it was
    // laid as the storey above, and drawn as the rectangle over its neighbours.
    const box=(x,y,w,d,name)=>({pts:[[x,y],[x+w,y],[x+w,y+d],[x,y+d]],label:[x+w/2,y+d/2,name]});
    const plate=(x,title,big)=>[box(x,0,5,5,big),box(x+5,0,3,5,'درج'),box(x+8,0,4,5,'حمام'),{pts:[],label:[x+5,-1.5,title]}];
    const ell={pts:[[0,5],[12,5],[12,9],[6,9],[6,13],[0,13]],label:[2,7,'صالة']};
    const levels=await importDxf('three-storeys.dxf',dxf({insunits:6,rooms:[...plate(20,'القبو','مستودع'),...plate(0,'الدور الأرضي','مجلس'),ell,box(6,9,6,4,'مطبخ'),...plate(40,'الدور الأول','غرفة نوم')]}));
    assert.deepEqual(levels.model.levels.filter(l=>l.kind!=='roof').map(l=>[l.index,l.name,l.template]),[[-1,'القبو','basement'],[0,'الأرضي','ground'],[1,'الأول','level_1']]);
    assert.deepEqual(levels.model.floors.basement.rooms.map(room=>room.name).sort(),['حمام','درج','مستودع']);
    const hall=levels.model.floors.ground.rooms.filter(room=>room.name.startsWith('صالة')),kitchen=levels.model.floors.ground.rooms.find(room=>room.name==='مطبخ');
    assert.equal(hall.length,2);assert.equal(hall.reduce((t,r)=>t+r.rect[2]*r.rect[3],0),72,'the hall\'s own area');
    assert.ok(hall.every(r=>r.rect[0]+r.rect[2]<=kitchen.rect[0]+1e-6||r.rect[1]>=kitchen.rect[1]+kitchen.rect[3]-1e-6||r.rect[1]+r.rect[3]<=kitchen.rect[1]+1e-6),'and none of the kitchen');
    assert.match(levels.info,/3 أدوار.*القبو، الأرضي، الأول/);assert.match(await said(),/«صالة»: الغرفة ليست مستطيلة في الملف/);
    assert.match(levels.info,/11 غرفة/,'the hall is one room');assert.equal(await page.locator('#status').innerText(),'جاهز: 3 أدوار و11 غرفة');
    assert.deepEqual(await page.locator('#floors [data-floor]').allInnerTexts().then(all=>all.slice(0,4)),['الكل','القبو','الأرضي','الأول']);
    if(process.env.SHOT){
      await page.waitForTimeout(1500);await page.screenshot({path:process.env.SHOT+'/dxf-3d.png'});
      await page.evaluate(()=>document.querySelector('#guestPlan')?.click());await page.waitForTimeout(800);
      await page.screenshot({path:process.env.SHOT+'/dxf-plan.png'});await page.keyboard.press('Escape');
    }
    // 4c. A file that cannot be opened: the bar said the earlier one was drawn, over the form's «خطأ».
    // The page saves an opened file when it is at rest, and the bar then adds where the design before
    // it is kept (test_guest_saved_design.cjs): at any moment here, so that sentence is read apart.
    const KEPT='حفظنا تصميمك السابق مشروعًا مستقلًا، وتجده في «مشاريعي على هذا الجهاز».';
    const failed=async(name,type,text)=>{
      await page.locator('#impFile').setInputFiles({name,mimeType:type,buffer:Buffer.from(text,'utf8')});
      await page.waitForFunction(()=>/^(خطأ|يمكن استيراد)/.test(document.getElementById('impInfo')?.textContent||''),null,{timeout:30000});
      return page.evaluate(()=>({model:JSON.stringify(window.ACS.exportModel()),info:document.getElementById('impInfo').textContent,bar:document.getElementById('guestFeedback').innerText,shown:document.getElementById('guestFeedback').checkVisibility()}));
    };
    const kept=JSON.stringify(levels.model),reason=info=>info.replace(/^خطأ: /,'');
    for(const [name,type,text] of [['walls-only.dxf','application/dxf',dxf({insunits:6,rooms:[{pts:[],label:[2,2,'مجلس']},{pts:[],label:[7,2,'مطبخ']}]})],['notes.pdf','application/pdf','%PDF-1.4'],['broken.json','application/json','{']]){
      const no=await failed(name,type,text);
      assert.equal(no.bar.replace(KEPT,'').trim(),'لم نفتح الملف. '+reason(no.info)+' بقي الرسم المعروض كما كان.',name);assert.equal(no.model,kept,name+' changes nothing');assert.ok(no.shown);
      assert.doesNotMatch(no.bar,/رُسم/);
    }
    // On a phone the open sheet says it under the file field; once closed, the bar does.
    await page.setViewportSize({width:390,height:844});
    await page.evaluate(()=>window.ACS.setProjectPanelOpen(true));
    const sheet=await failed('broken.json','application/json','{');
    assert.equal(sheet.shown,false,'not said twice, the second one cut behind the sheet');
    if(process.env.SHOT)await page.screenshot({path:process.env.SHOT+'/import-failed-sheet.png'});
    await page.evaluate(()=>window.ACS.setProjectPanelOpen(false));
    assert.equal(await page.evaluate(()=>document.getElementById('guestFeedback').checkVisibility()),true);
    assert.match(await said(),/^لم نفتح الملف\. الملف ليس JSON سليمًا/);
    if(process.env.SHOT){await page.waitForTimeout(900);await page.screenshot({path:process.env.SHOT+'/import-failed-phone.png'});}
    await page.setViewportSize({width:1280,height:860});
    if(process.env.SHOT){await page.waitForTimeout(900);await page.screenshot({path:process.env.SHOT+'/import-failed-desk.png'});}
    // 5. A file of rooms only is one storey too. Doors it gives are kept and nothing is said;
    // a room without one gets an assumed door, and the page says so.
    // The design it replaced is kept as a project of its own, and the bar says so when that save ends: sometimes beside the next file's words.
    const KEPT='حفظنا تصميمك السابق مشروعًا مستقلًا، وتجده في «مشاريعي على هذا الجهاز».';
    async function importRooms(name,data){
      await page.evaluate(()=>{document.getElementById('impInfo').textContent='';});
      await page.locator('#impFile').setInputFiles({name,mimeType:'application/json',buffer:Buffer.from(JSON.stringify(data),'utf8')});
      await page.waitForFunction(()=>/JSON ✓|خطأ/.test(document.getElementById('impInfo')?.textContent||''),null,{timeout:30000});
      return page.evaluate(kept=>({model:window.ACS.exportModel(),info:document.getElementById('impInfo').textContent,said:document.getElementById('guestFeedback').innerText.replace(kept,'').trim()}),KEPT);
    }
    const door={edge:'S',offset:1,width:.9,height:2.1};
    const given=await importRooms('rooms-doors.json',{rooms:[{id:'a',name:'مكتب',rect:[2,2,5,4],doors:[door]},{id:'b',name:'مخزن',rect:[7,2,3,4],doors:[door]}]});
    assert.deepEqual(given.model.levels.filter(level=>level.kind!=='roof').map(level=>level.template),['ground']);
    assert.deepEqual(given.model.floors.ground.rooms.map(room=>[room.name,room.rect,room.doors]),[['مكتب',[2,2,5,4],[door]],['مخزن',[7,2,3,4],[door]]],'rooms and doors as the file gives them');
    assert.deepEqual(given.model.site,{w:11,d:7});
    assert.equal(given.info,'تم استيراد JSON ✓ (غرفتان · دور واحد كما في الملف).');assert.equal(given.said,'','nothing was assumed, so nothing is said');
    const bare=await importRooms('rooms-bare.json',{site:{w:16,d:12},rooms:[{id:'a',name:'مكتب',rect:[2,2,5,4]}]});
    assert.deepEqual(bare.model.site,{w:16,d:12},'the file\'s own lot is kept');
    assert.equal(bare.model.floors.ground.rooms[0].doors.length,1);
    assert.equal(bare.info,'تم استيراد JSON ✓ (غرفة واحدة · دور واحد كما في الملف). الأبواب مفترضة حيث لم يحددها الملف.');
    assert.equal(bare.said,'رُسم الملف دورًا واحدًا كما هو. الأبواب مفترضة حيث لم يحددها الملف.');
    const before=JSON.stringify(bare.model);
    const empty=await importRooms('rooms-none.json',{rooms:[]});
    assert.equal(empty.info,'خطأ: لا توجد غرف في الملف.');assert.equal(JSON.stringify(empty.model),before,'a file without rooms draws nothing and keeps the project');
    // Rooms written in millimetres: said, never a building twelve kilometres wide.
    const huge=await importRooms('rooms-mm.json',{rooms:[{id:'a',name:'مكتب',rect:[0,0,12000,9000]}]});
    assert.match(huge.info,/12,000 م، ولا مبنى بهذا المقاس/);assert.equal(JSON.stringify(huge.model),before);
    assert.deepEqual(errors,[]);assert.deepEqual(denied,[]);
    console.log('guest DXF import: one storey as drawn, true scale, north and labels preserved; rooms-only JSON the same');
  }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exit(1);});
