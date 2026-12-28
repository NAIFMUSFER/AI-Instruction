'use strict';
// «أدوات المجسّم» for a signed-in customer, in the shipped UI. Owner 2026-12-10, from his phone:
// «بدل ما يكون عرض المجسّم والمجسّم بالأدوات ليه التكرار يفتح دايركت بالأدوات». Step ٤ showed the
// model, and under it «كل أدوات المجسّم» opened a second page with the same model again. Now one
// press on «عرض المجسّم ثلاثي الأبعاد» shows the model with its tools under it:
//   الطبقات (counted as in the scene, each hidden or shown), المقطع (three directions, in metres),
//   القياس (a distance between two tapped points, an area), الشمس (a day and an hour at a city,
//   the place and the north said as assumptions), ملاحظات (carried to «تعديل بالكتابة», unsent),
//   وصف (the storeys and rooms by name), تنزيل (the version's model data file).
// Cases: an approved ACS model (quick generation) at 393 px and 1440 px, and an approved ACS
// Designer design (the pilot's villa) at 393 px. The tools are view only: the version stays as
// it was, nothing paid starts, nothing is sent until the owner sends it himself.
// The workspace routes, store, review and approval are real; the provider and the Managed
// Agents API are the offline stand-ins of connected_workspace_browser_server.py.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),os=require('node:os');
const {spawn}=require('node:child_process');
const PW=require('../../tools/pw_chromium.js');
const ROOT=path.resolve(__dirname,'../..'),PUB=path.join(ROOT,'public');
const CSP=/Content-Security-Policy\s*=\s*"([^"]+)"/.exec(fs.readFileSync(path.join(ROOT,'netlify.toml'),'utf8'))[1];
// Sign-in works only on the official site's origin (any other is a preview copy).
const ORIGIN=/OFFICIAL_ORIGIN\s*=\s*"([^"]+)"/.exec(fs.readFileSync(path.join(PUB,'app','boot','api-base.js'),'utf8'))[1];
const MIME={'.html':'text/html','.js':'text/javascript','.mjs':'text/javascript','.css':'text/css','.json':'application/json','.svg':'image/svg+xml','.jpg':'image/jpeg','.png':'image/png'};
// ACS_MODEL_TOOLS_UI_PORT picks the first of two loopback ports (two runs side by side need their own).
const PORT=Number(process.env.ACS_MODEL_TOOLS_UI_PORT||8899);
// ACS_MODEL_TOOLS_UI_SHOTS, a folder for screenshots of step ٤ with the model and its tools.
const SHOTS=process.env.ACS_MODEL_TOOLS_UI_SHOTS||'';
const delay=ms=>new Promise(r=>setTimeout(r,ms));
const VILLA_BRIEF='فيلا سكنية من دورين وملحق علوي على أرض ٢٠×٣٠ م، مجلس رجال قرب المدخل، أربع غرف نوم ومصعد.';
const PHONE={width:393,height:852},SHORT_PHONE={width:390,height:664},DESKTOP={width:1440,height:900};
const NOTE_HEAD='نفّذ ملاحظات المهندس التالية على التصميم، مع الحفاظ على المتطلبات المؤكدة والأقفال وعدم حذف الغرف:\n';
const TABS=['الطبقات','الألوان','المقطع','القياس','الشمس','ملاحظات','وصف','تنزيل'];
// What step ٤ may ask the server while the tools are used: reads only.
const READS=new Set(['state','draft_model','artifact','designer_files','designer_file','review_packet','jobs','projects']);

const statusHas=(page,text,timeout=30000)=>page.waitForFunction(t=>document.querySelector('#cwStatus')?.textContent.includes(t),text,{timeout});
async function workspace(page,body){return page.evaluate(async body=>{const session=await window.ACS_AUTH.freshSession();return window.ACS_AUTH.acsFetchJSON('/v1/projects/'+window.ACS.projectId+'/workspace',body,session.access_token);},body);}
const stats=async backend=>(await fetch(backend+'/test-stats')).json();
async function shot(page,name,locator=null){
 if(!SHOTS)return;fs.mkdirSync(SHOTS,{recursive:true});
 const file=path.join(SHOTS,name+'.png');if(locator)await locator.screenshot({path:file});else await page.screenshot({path:file});
}

async function signIn(page,press){
 await page.goto(ORIGIN+'/?signin=1');
 await press('#acsAuthEmailToggle');await page.locator('#lgEmail').fill('fixture@example.test');await page.locator('#lgPassword').fill('fixture-password');await press('#lgGo');
 await statusHas(page,'مشروعك جاهز');
}
async function newProject(page,press,name){
 await press('#cwNewProject');
 await page.locator('#cwProjectName').fill(name);
 await Promise.all([page.waitForEvent('framenavigated',frame=>frame===page.mainFrame()),press('#cwNewProjectForm button[type=submit]')]);
 await statusHas(page,'مشروعك جاهز');
 assert.equal(await page.locator('#cwProject option:checked').textContent(),name);
}
// An ACS model: the quick generation of the fixture provider (two flats: walls, doors, lights).
async function quickVersion(page,press,name){
 await newProject(page,press,name);
 await page.locator('#cwBrief').waitFor({state:'visible'});
 await page.locator('#cwType').selectOption('residential');
 await page.locator('#cwBrief').fill('🏡 مشروع سكني تجريبي؛ عرض الموقع ٢٠ متر؛ عمق الموقع ٢٠ متر؛ عدد الأدوار ١');
 await press('#cwReadBrief');
 for(const metric of ['site_width_m','site_depth_m','level_count'])await press('[data-brief-metric="'+metric+'"]');
 await page.locator('#cwUnits').fill('2');await page.locator('#cwUnitsScope').selectOption('total');
 await page.locator('#cwConfirmed').check();await press('#cwBriefForm button[type=submit]');
 await page.locator('[data-option="A"]').waitFor({state:'visible'});
 await press('[data-option="A"]');
 await page.locator('#cwPaidConfirm').waitFor({state:'visible'});await press('#cwConfirmGenerate');
 await page.locator('#cwReviewContent').waitFor({state:'visible',timeout:60000});
 await page.waitForFunction(()=>document.querySelector('#cwJobProgress').hidden&&document.querySelector('#designWorkspace').getAttribute('aria-busy')==='false');
}
// An ACS Designer design: the pilot's villa, imported as an ordinary version.
async function designedVersion(page,press,backend,name){
 await newProject(page,press,name);
 await page.locator('#cwDesigner').waitFor({state:'visible'});
 await page.locator('#cwBrief').fill(VILLA_BRIEF);
 await press('#cwDesignFull');await page.locator('#cwPaidConfirm').waitFor({state:'visible'});await press('#cwConfirmGenerate');
 await page.waitForFunction(()=>document.querySelector('#cwJobProgress')?.dataset.phase==='LAYOUT',null,{timeout:30000});
 const answer=await fetch(backend+'/test-designer',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({op:'finish'})});
 assert.ok(answer.ok,'the designer stand-in finished the run');
 await statusHas(page,'اكتمل التصميم الكامل وحُفظ كنسخة جديدة',60000);
 await page.locator('#cwReviewContent').waitFor({state:'visible'});
 await page.waitForFunction(()=>document.querySelector('#designWorkspace').getAttribute('aria-busy')==='false');
}
async function approve(page,press){
 await page.locator('#cwApproveConfirm').check();await press('#cwApprove');
 await page.locator('#cwShow3D').waitFor({state:'visible'});
 await page.waitForFunction(()=>document.querySelector('#designWorkspace').getAttribute('aria-busy')==='false');
}

// The tools' own read-only state (model-tools.mjs inspect()), and the viewer's under it.
const tools=page=>page.evaluate(()=>document.getElementById('cwViewer').acsModelTools?.inspect()||null);
const meshCount=page=>page.evaluate(()=>{const host=document.getElementById('cwViewer');return host.acsViewer?host.acsViewer.meshCount:host.acsDesignerViewer?.inspect().model.meshes;});
const roomCardShown=page=>page.evaluate(()=>[...document.querySelectorAll('#cwViewer .cw-room-card')].some(card=>!card.hidden));
// The model as drawn: two canvas pictures in a row that agree (the view has settled).
async function picture(page){
 const canvas=page.locator('#cwViewer canvas').first();let last=await canvas.screenshot();
 for(let i=0;i<30;i++){await delay(250);const now=await canvas.screenshot();if(now.equals(last))return now;last=now;}
 return last;
}
async function setRange(page,selector,value){
 await page.locator(selector).evaluate((node,value)=>{node.value=String(value);node.dispatchEvent(new Event('input',{bubbles:true}));node.dispatchEvent(new Event('change',{bubbles:true}));},value);
}
// Every tab and every control of every section: its own centre is itself on the screen, not a
// bar or a card over it; and the page does not scroll sideways.
async function reachableTools(page){
 return page.evaluate(()=>{
  const panel=document.querySelector('#cwViewer .mt-panel'),fails=[];let checked=0;
  const check=node=>{
   node.scrollIntoView({block:'center',inline:'nearest'});checked++;
   const r=node.getBoundingClientRect();if(!r.width||!r.height)return 'not shown';
   const x=r.left+r.width/2,y=r.top+r.height/2;if(x<0||y<0||x>innerWidth||y>innerHeight)return 'outside the screen';
   const at=document.elementFromPoint(x,y);
   return at===node||node.contains(at)||at?.closest('label')?.contains(node)?'ok':'under '+(at?.id?'#'+at.id:at?.className||at?.tagName);
  };
  const tabs=[...panel.querySelectorAll('[role=tab]')];
  for(const tab of tabs){
   const said=check(tab);if(said!=='ok')fails.push(tab.textContent+': '+said);
   tab.click();
   const body=document.getElementById(tab.getAttribute('aria-controls'));
   const folded=[...body.querySelectorAll('details:not([open]) > summary')];
   for(const summary of folded){
    const result=check(summary);if(result!=='ok')fails.push(tab.textContent+' › '+summary.textContent+': '+result);
    summary.click();
   }
   for(const control of body.querySelectorAll('button,input,select,textarea')){
    const result=check(control);if(result!=='ok')fails.push(tab.textContent+' › '+(control.textContent||control.getAttribute('aria-label')||control.dataset.axis||control.dataset.sun||control.dataset.layer||control.tagName)+': '+result);
   }
   for(const summary of folded)summary.click();
  }
  tabs[0].click();
  const wide=Math.max(document.querySelector('#designWorkspace').scrollWidth,document.documentElement.scrollWidth)>innerWidth;
  return {fails,checked,wide};
 });
}
// Screen points on the canvas, from its centre outwards, that nothing lies over.
async function canvasPoints(page){
 return page.evaluate(()=>{
  const canvas=document.querySelector('#cwViewer canvas');canvas.scrollIntoView({block:'center'});
  const r=canvas.getBoundingClientRect(),out=[];
  for(const [fx,fy] of [[.5,.5],[.38,.5],[.62,.5],[.5,.4],[.5,.6],[.3,.45],[.7,.45],[.42,.62],[.58,.62],[.35,.35],[.65,.35],[.45,.3],[.55,.7],[.25,.55],[.75,.55]]){
   const x=Math.round(r.left+r.width*fx),y=Math.round(r.top+r.height*fy);
   if(document.elementFromPoint(x,y)===canvas)out.push({x,y});
  }
  return out;
 });
}
// Taps on the model until `want` points are measured (a tap beside the model measures nothing).
async function measurePoints(page,phone,want){
 const points=await canvasPoints(page);assert.ok(points.length>=want,'free points on the model view: '+points.length);
 for(const {x,y} of points){
  const before=(await tools(page)).measure.points.length;if(before>=want)break;
  if(phone)await page.touchscreen.tap(x,y);else await page.mouse.click(x,y);
  await delay(200);
  assert.equal(await roomCardShown(page),false,'a tap while measuring opens no room card');
 }
 return (await tools(page)).measure;
}

async function modelWithTools(page,press,{kind,phone,width,backend,workspaceActions,approvedModel,tag}){
 const tab=async name=>{await press('#cwViewer [role=tab] >> text="'+name+'"');await page.waitForFunction(name=>document.querySelector('#cwViewer [role=tab][aria-selected=true]')?.textContent===name,name);};
 const before=await workspace(page,{action:'state'});
 const revisionId=before.head,version=before.history.find(v=>v.revision_id===revisionId).version;
 assert.equal(before.history.find(v=>v.revision_id===revisionId).state,'APPROVED');
 const paidBefore=await stats(backend);
 // 1. Step ٤: one way into the 3D, no second tools button, no second page.
 await press('[data-step="4"]');
 await page.locator('#cwShow3D').waitFor({state:'visible'});
 assert.equal(await page.locator('#cwStudioTools').count(),0,'no «كل أدوات المجسّم» on step ٤');
 assert.equal(await page.locator('#cwModelTools').count(),0,'no separate tools box on step ٤');
 workspaceActions.length=0;
 await press('#cwShow3D');
 // One press: the model and its tools, on this page.
 await page.locator('#cwViewer canvas').first().waitFor({state:'visible',timeout:90000});
 await page.locator('#cwViewer .mt-panel').waitFor({state:'visible',timeout:30000});
 await page.waitForFunction(()=>!!document.getElementById('cwViewer').acsModelTools,null,{timeout:30000});
 assert.equal(new URL(page.url()).searchParams.has('studio'),false,'no second page');
 assert.equal(await page.locator('#cwShow3D').isVisible(),false,'the model is on screen');
 assert.equal(await page.locator('#cwViewer canvas').first().isVisible(),true);
 assert.deepEqual(await page.locator('#cwViewer [role=tab]').allTextContents(),TABS,'the tools, in a row of tabs');
 assert.equal(await page.locator('#cwViewer [role=tabpanel]:not([hidden])').count(),1,'one section open');
 assert.equal(await page.locator('#cwViewer [role=tab][aria-selected=true]').textContent(),'الطبقات');
 assert.match(await page.locator('#cwViewer .mt-note').textContent(),/^للعرض فقط: لا تتغيّر نسختك، ولا يُستدعى الذكاء الاصطناعي/);
 await page.waitForFunction(()=>document.querySelector('#designWorkspace').getAttribute('aria-busy')==='false');
 await page.locator('#cwViewer').evaluate(node=>node.scrollIntoView({block:'start'}));await delay(600);
 await shot(page,tag+'-step4-model-with-tools');
 await page.locator('#cwViewer .mt-panel').evaluate(node=>node.scrollIntoView({block:'end'}));await delay(300);
 await shot(page,tag+'-step4-tools-panel');
 // 2. Every control in reach, nothing wider than the screen.
 const reach=await reachableTools(page);
 assert.deepEqual(reach.fails,[],'every tool control is reachable at '+width+' px');
 assert.ok(reach.checked>=20,'tabs and controls checked: '+reach.checked);assert.equal(reach.wide,false,'no sideways scroll at '+width+' px');
 if(phone){
  await page.setViewportSize(SHORT_PHONE);await delay(500);
  const short=await reachableTools(page);
  assert.deepEqual(short.fails,[],'every tool control is reachable at 390 × 664');assert.equal(short.wide,false,'no sideways scroll at 390 × 664');
  await shot(page,tag+'-short-phone-tools');
  await page.setViewportSize(PHONE);await delay(500);
 }
 // 3. Plain Arabic: no English anywhere in the panel, hidden sections included. The design's own
 //    room names are its own (the fixture names two rooms «A» and «B»), not the product's words.
 const names=approvedModel.levels.flatMap(level=>(approvedModel.floors[level.template]?.rooms||[]).map(room=>String(room.name||''))).filter(Boolean).sort((x,y)=>y.length-x.length);
 let words=await page.locator('#cwViewer .mt-panel').evaluate(node=>[...node.querySelectorAll('*')].filter(n=>!n.matches('li')||!n.closest('[data-tool="text"]')).map(n=>[...n.childNodes].filter(c=>c.nodeType===3).map(c=>c.textContent).join(' ')+' '+(n.getAttribute('aria-label')||'')+' '+(n.getAttribute('placeholder')||'')).join(' '));
 const rooms=await page.locator('#cwViewer [data-tool="text"] li').allTextContents();
 for(const line of rooms){let rest=line;for(const name of names)rest=rest.split(name+':').join(':');words+=' '+rest;}
 assert.ok(!/[A-Za-z]/.test(words),'no English in the tools panel: '+(words.match(/[A-Za-z]+/g)||[]).join(' '));
 // 4. الطبقات: each layer with the number of its parts, as in the scene; hiding one stops drawing it.
 await tab('الطبقات');
 const rows=await page.locator('#cwViewer .mt-check').evaluateAll(list=>list.map(row=>({name:row.querySelector('span').textContent,count:row.querySelector('b').textContent,checked:row.querySelector('input').checked})));
 const state=await tools(page);
 assert.deepEqual(rows.map(r=>r.name),state.layers.map(l=>l.label),'the panel lists the scene\'s layers');
 assert.deepEqual(rows.map(r=>Number(r.count)),state.layers.map(l=>l.count),'each count as in the scene');
 assert.equal(state.layers.reduce((n,l)=>n+l.count,0),await meshCount(page),'every part of the model is in one layer');
 assert.ok(rows.every(r=>r.checked&&/^[1-9]\d*$/.test(r.count)),JSON.stringify(rows));
 if(kind==='quick')for(const name of ['الجدران','الأرضيات','الأبواب'])assert.ok(rows.some(r=>r.name===name&&Number(r.count)>0),name+' in '+JSON.stringify(rows));
 const first=state.layers[0],whole=await picture(page);
 await page.locator('#cwViewer .mt-check input[data-layer="'+first.key+'"]').setChecked(false);
 const hidden=await tools(page);
 assert.equal(hidden.layers.find(l=>l.key===first.key).drawn,0,first.label+' is no longer drawn');
 assert.equal(hidden.layers.find(l=>l.key===first.key).shown,false);
 for(const layer of hidden.layers.filter(l=>l.key!==first.key))assert.equal(layer.drawn,state.layers.find(l=>l.key===layer.key).drawn,'the other layers stay: '+layer.label);
 assert.ok(!whole.equals(await picture(page)),'hiding '+first.label+' changes the picture');
 await page.locator('#cwViewer .mt-check input[data-layer="'+first.key+'"]').setChecked(true);
 assert.equal((await tools(page)).layers.find(l=>l.key===first.key).drawn,first.drawn,first.label+' is drawn again');
 // 4b. الألوان: a colour for a kind of surface is drawn on its parts, said in words, and
 // «الألوان الأصلية» puts the model's own back; a section still cuts the coloured parts.
 await tab('الألوان');
 const tint=(await tools(page)).colours;
 if(kind==='quick')assert.deepEqual(tint.surfaces.slice(0,2),['WALL','FLOOR'],'walls and floors can take a colour: '+JSON.stringify(tint));
 if(!tint.surfaces.length)assert.match(await page.locator('#cwViewer [data-tool="colours"]').innerText(),/لا توجد في هذا المجسّم جدران أو أرضيات/);
 else{
  assert.equal(await page.locator('#cwViewer [data-tool="colours"] .mt-out').textContent(),'ألوان المجسّم الأصلية.');
  const before=await picture(page),key=tint.surfaces[0],label=await page.locator('#cwViewer [data-tool="colours"] select option[value="'+key+'"]').textContent();
  await press('#cwViewer [data-tool="colours"] button[data-colour="أزرق"]');
  let painted=(await tools(page)).colours;
  assert.equal(painted.painted[key],'أزرق');assert.equal(painted.sample[key],0x2563eb,'the parts are drawn blue');
  assert.equal(painted.tinted.find(([k])=>k===key)[1],state.layers.find(l=>l.key===key).count,'every part of '+label+' takes the colour');
  assert.equal(painted.sharedPlanes,true,'a section still cuts the coloured parts');
  assert.equal(await page.locator('#cwViewer [data-tool="colours"] .mt-out').textContent(),label+': أزرق');
  assert.equal(await page.locator('#cwViewer [data-tool="colours"] button[data-colour="أزرق"]').getAttribute('aria-pressed'),'true');
  const blue=await picture(page);assert.ok(!blue.equals(before),'the colour shows on the model');
  await press('#cwViewer [data-tool="colours"] button[data-colour="بيج"]');
  assert.equal((await tools(page)).colours.sample[key],0xe3d5b8,'a second colour replaces the first');
  const palette=page.locator('#cwViewer [data-tool="colours"]');
  assert.equal(await palette.locator('button[data-colour]').count(),30);
  await press('#cwViewer [data-tool="colours"] summary');
  await press('#cwViewer [data-tool="colours"] button[data-colour="عنابي"]');
  assert.equal((await tools(page)).colours.sample[key],0x7b1f2b,'extended palette matches the visitor palette');
  const custom=palette.locator('input[type=color]');
  assert.equal(await custom.inputValue(),'#7b1f2b');
  await custom.evaluate(input=>{input.value='#119922';input.dispatchEvent(new Event('change'));});
  assert.equal((await tools(page)).colours.sample[key],0x119922,'custom paint works on preview materials');
  assert.equal(await palette.locator('button[aria-pressed=true]').count(),0);
  await press('#cwViewer [data-tool="colours"] button >> text="الألوان الأصلية"');
  painted=(await tools(page)).colours;
  assert.deepEqual(painted.painted,{});assert.equal(painted.sample[key],tint.sample[key],'the model\'s own colour is back');
  assert.ok(painted.tinted.every(([,n])=>n===0),JSON.stringify(painted.tinted));
  assert.equal(await page.locator('#cwViewer [data-tool="colours"] .mt-out').textContent(),'ألوان المجسّم الأصلية.');
 }
 // 5. المقطع: a cut at half the height changes what is drawn, and says where in metres.
 await tab('المقطع');
 const [, height]=(await tools(page)).size;
 const low=await page.locator('#cwViewer input[data-axis="y"]').evaluate(node=>Number(node.min));
 await setRange(page,'#cwViewer input[data-axis="y"]',low+height*.5);
 const cutState=(await tools(page)).section;
 assert.equal(cutState.joined,true);assert.ok(Number.isFinite(cutState.cuts[1])&&cutState.cuts[0]===null&&cutState.cuts[2]===null,JSON.stringify(cutState));
 assert.match(await page.locator('#cwViewer [data-tool="section"] output').nth(1).textContent(),/^يبقى \d+(\.\d+)? م من \d+(\.\d+)? م$/,'the cut in metres');
 const cut=await picture(page);
 assert.ok(!cut.equals(whole),'the section changes what is drawn');
 await press('#cwViewer [data-tool="section"] button >> text="بلا مقطع"');
 assert.deepEqual((await tools(page)).section.cuts,[null,null,null],'«بلا مقطع» takes the cut away');
 assert.deepEqual(await page.locator('#cwViewer [data-tool="section"] output').allTextContents(),['بلا قصّ','بلا قصّ','بلا قصّ']);
 assert.ok(!cut.equals(await picture(page)),'the building is whole again');
 // 6. القياس: two taps on the model give the distance between them, in metres.
 await tab('القياس');
 await press('#cwViewer [data-tool="measure"] button >> text="قياس مسافة"');
 const measured=await measurePoints(page,phone,2);
 assert.equal(measured.points.length,2,'two points on the model: '+JSON.stringify(measured));
 const [p,q]=measured.points,straight=Math.hypot(p[0]-q[0],p[1]-q[1],p[2]-q[2]),size=(await tools(page)).size,diagonal=Math.hypot(...size);
 assert.ok(Math.abs(measured.distance-straight)<1e-6,'the distance is the one between the points');
 assert.ok(measured.distance>.2&&measured.distance<=diagonal*1.5+1,'a plausible distance on a '+size.map(v=>v.toFixed(1)).join(' × ')+' m model: '+measured.distance);
 const distanceText=await page.locator('#cwViewer [data-tool="measure"] .mt-out').textContent();
 assert.match(distanceText,/^المسافة: \d+(\.\d+)? م \(أفقيًا \d+(\.\d+)? م، رأسيًا \d+(\.\d+)? م\)$/);
 assert.equal(Number(/^المسافة: ([\d.]+) م/.exec(distanceText)[1]),Math.round(measured.distance*100)/100);
 await press('#cwViewer [data-tool="measure"] button >> text="قياس مساحة"');
 const area=await measurePoints(page,phone,3);
 assert.equal(area.points.length,3,JSON.stringify(area));
 assert.ok(area.area>=0,'an area on the plan: '+area.area);
 assert.match(await page.locator('#cwViewer [data-tool="measure"] .mt-out').textContent(),/^المساحة: [\d.,]+ م² على المسقط الأفقي · المحيط [\d.,]+ م$/);
 await shot(page,tag+'-measure');
 await press('#cwViewer [data-tool="measure"] button >> text="مسح القياس"');
 assert.deepEqual((await tools(page)).measure.points,[]);
 // 7. الشمس: the date moves the sun at the same hour; the place and the north are said as assumptions.
 await tab('الشمس');
 assert.equal((await tools(page)).sun.study,true,'opening «الشمس» shows its sun');
 // What the project does not state is said as an assumption: here the north, and the place unless named.
 const stated=await page.locator('#cwViewer [data-tool="sun"] [role=note]').textContent(),assumedPlace=(await tools(page)).sun.assumedPlace;
 assert.ok(/افتراض: الشمال هو أعلى المخطط/.test(stated),'the plan\'s north, as an assumption: '+stated);
 assert.equal(/افتراض: (المكان الرياض|مدينة مشروعك)/.test(stated),assumedPlace,'the place is an assumption exactly when the project names none we know: '+stated);
 await page.locator('#cwViewer [data-tool="sun"] select').selectOption({label:'الرياض'});
 await setRange(page,'#cwViewer input[data-sun="hour"]',12);
 await setRange(page,'#cwViewer input[data-sun="day"]',172);
 const june=(await tools(page)).sun;
 assert.match(await page.locator('#cwViewer [data-tool="sun"] .mt-out').textContent(),/^12:00 · 21 يونيو · الرياض · ارتفاع الشمس \d+° · تأتي من /);
 await setRange(page,'#cwViewer input[data-sun="day"]',355);
 const december=(await tools(page)).sun;
 assert.match(await page.locator('#cwViewer [data-tool="sun"] .mt-out').textContent(),/^12:00 · 21 ديسمبر · الرياض · ارتفاع الشمس \d+° · تأتي من الجنوب$/);
 assert.ok(june.elevation>december.elevation+30,'a higher sun in June at noon: '+june.elevation+' / '+december.elevation);
 const turn=Math.acos(Math.min(1,june.light.reduce((s,v,i)=>s+v*december.light[i],0)))*180/Math.PI;
 assert.ok(turn>20,'the light comes from another direction in December: '+turn.toFixed(1)+'°');
 const towardSun=december.direction;assert.ok(december.light.every((v,i)=>Math.abs(v-towardSun[i])<1e-3),'the model\'s light is the study\'s sun');
 const assumptions=await page.locator('#cwViewer [data-tool="sun"] [role=note]').textContent();
 assert.ok(assumptions.includes('الشمال'),'the north is said: '+assumptions);
 assert.ok(/تقريبي للعرض، وليس دراسة ظلال معتمدة/.test(assumptions),assumptions);
 assert.ok(/المكان: الرياض كما اخترته/.test(assumptions),'the place as chosen: '+assumptions);
 await press('#cwViewer [data-tool="sun"] button >> text="إرجاع شمس العرض"');
 assert.equal((await tools(page)).sun.study,false,'the presentation sun is back');
 // 8. وصف: the storeys and their rooms by name.
 await tab('وصف');
 const text=await page.locator('#cwViewer [data-tool="text"]').innerText();
 const described=(await tools(page)).storeys;
 assert.ok(described.length>=1&&described.every(s=>s.rooms.length>0),'storeys with rooms: '+JSON.stringify(described));
 const roomNames=approvedModel.levels.flatMap(level=>(approvedModel.floors[level.template]?.rooms||[]).map(room=>room.name)).filter(Boolean);
 assert.ok(roomNames.some(name=>text.includes(name)),'the rooms by their names: '+text.slice(0,200));
 if(kind==='designer')assert.ok(/مجلس/.test(text)&&!/level_\d|majlis/.test(text),'the villa\'s rooms in Arabic: '+text.slice(0,200));
 assert.match(text,/عدد الأدوار: \d+ · عدد الفراغات: \d+/);
 assert.equal(await page.locator('#cwViewer canvas').first().getAttribute('aria-describedby'),await page.locator('#cwViewer [data-tool="text"]').getAttribute('id'),'the model is described by the text');
 // 9. تنزيل: the version's model data file, checked as every file is.
 await tab('تنزيل');
 const [download]=await Promise.all([page.waitForEvent('download',{timeout:60000}),press('#cwViewer [data-tool="download"] button >> text="نزّل ملف بيانات المجسّم"')]);
 assert.equal(await download.failure(),null);
 assert.match(download.suggestedFilename(),/^ACS-[A-Za-z0-9.-]*V\d+-model-data\.json$/);
 const saved=JSON.parse(fs.readFileSync(await download.path(),'utf8'));
 assert.ok(Array.isArray(saved.levels)&&saved.floors&&typeof saved.floors==='object','a building model');
 const savedText=JSON.stringify(saved);
 for(const level of approvedModel.levels)for(const room of approvedModel.floors[level.template].rooms)assert.ok(savedText.includes(JSON.stringify(room.id)),'the file holds the room '+room.id);
 await statusHas(page,'تم تنزيل الملف');
 // Nothing but reads so far, and nothing paid.
 assert.deepEqual(workspaceActions.filter(action=>!READS.has(action)),[],'the tools only read: '+workspaceActions);
 assert.deepEqual(await stats(backend),paidBefore,'no provider call');
 return {before,revisionId,version};
}
// 10. ملاحظات: a note goes to «تعديل بالكتابة» at step ٣, unsent; the version stays as it was.
async function notesToTheEdit(page,press,{backend,workspaceActions,opened,send}){
 const {before,version}=opened;
 await press('#cwViewer [role=tab] >> text="ملاحظات"');
 const field=page.locator('#cwViewer [data-tool="notes"] textarea');
 await field.fill('وسّع المجلس مترًا واحدًا نحو الشرق');
 await press('#cwViewer [data-tool="notes"] button >> text="أضف الملاحظة"');
 assert.deepEqual(await page.locator('#cwViewer [data-tool="notes"] li').allInnerTexts().then(list=>list.map(t=>t.replace(/\s*حذف$/,''))),['عام: وسّع المجلس مترًا واحدًا نحو الشرق']);
 const paid=await stats(backend);workspaceActions.length=0;
 await press('#cwViewer [data-tool="notes"] button >> text="انقلها إلى «تعديل بالكتابة»"');
 await statusHas(page,'ملاحظاتك من أدوات المجسّم مكتوبة في «تعديل بالكتابة»');
 assert.equal(await page.locator('[data-step="3"]').getAttribute('aria-current'),'step','the written edit is in step ٣');
 const request=await page.locator('#cwChat').inputValue();
 assert.equal(request,NOTE_HEAD+'1. عام: وسّع المجلس مترًا واحدًا نحو الشرق');
 assert.ok(!workspaceActions.includes('chat_edit'),'nothing is sent: '+workspaceActions);
 assert.match(await page.locator('#cwStatus').textContent(),new RegExp('النسخة '+version+' كما هي'));
 if(send){
  // Sending is the owner's own written edit: it stops at its cost, and cancelling sends nothing.
  await page.locator('#cwEditApprovalConfirm').check();
  await page.locator('#cwChatSubmit').scrollIntoViewIfNeeded();await press('#cwChatSubmit');
  await page.locator('#cwPaidConfirm').waitFor({state:'visible'});
  assert.equal(await page.locator('#cwPaidConfirmTitle').textContent(),'إرسال التعديل إلى الذكاء الاصطناعي؟');
  assert.match(await page.locator('#cwPaidConfirmText').textContent(),/التكلفة: حتى /,'the confirmation states the cost');
  await press('#cwCancelGenerate');
  await statusHas(page,'لم يُرسل التعديل');
  assert.ok(!workspaceActions.includes('chat_edit'),'cancelled: nothing sent');
  assert.equal(await page.locator('#cwChat').inputValue(),request,'the notes stay in the box');
 }
 assert.deepEqual(await stats(backend),paid,'nothing paid started');
 const after=await workspace(page,{action:'state'});
 assert.equal(after.head,before.head);assert.deepEqual(after.history,before.history,'the version and its history are unchanged');
 assert.equal(after.review_packet.payload_sha256,before.review_packet.payload_sha256,'the same model, to the hash');
 // Back on step ٤: one button, and the model with its tools again.
 await press('[data-step="4"]');
 await page.locator('#cwShow3D').waitFor({state:'visible'});
 assert.equal(await page.locator('#cwStudioTools').count(),0);
}

async function quickCase(page,press,context){
 const {width,phone}=context,name='أدوات المجسّم '+width,tag='quick-'+width;
 await quickVersion(page,press,name);
 // A draft is seen in the studio from its own saved plan (owner 2026-12-24); no file of it before
 // its approval. That view is test_member_studio_land_browser.cjs.
 await press('[data-step="4"]');
 assert.equal(await page.locator('#cwShow3D').isEnabled(),true);
 assert.equal(await page.evaluate(()=>[...document.querySelectorAll('[data-format]:not([data-format=review])')].every(b=>b.disabled)),true,'a draft gives no file');
 await press('[data-step="3"]');
 await approve(page,press);
 const revisionId=(await workspace(page,{action:'state'})).head;
 const approvedModel=JSON.parse(Buffer.from((await workspace(page,{action:'artifact',format:'model',revision_id:revisionId})).data_base64,'base64').toString('utf8'));
 const opened=await modelWithTools(page,press,{...context,kind:'quick',approvedModel,tag});
 await notesToTheEdit(page,press,{...context,opened,send:phone});
 console.log('PASS model tools under the approved ACS model at '+width+' px: one press shows the model and its tools, layers counted as in the scene and hidden, section, measure, sun by date with its assumptions, text by room names, model file, '
  +(phone?'every control reachable at 393 × 852 and 390 × 664, ':'every control reachable, ')+'notes in «تعديل بالكتابة» unsent, the version unchanged');
}
async function designerCase(page,press,context){
 const name='فيلا بأدوات المجسّم',tag='designer-'+context.width;
 await designedVersion(page,press,context.backend,name);
 const draft=await workspace(page,{action:'state'});
 assert.equal(draft.authority.can_approve_concept,true,draft.authority.brief_match_block||'the imported villa passes the server review');
 assert.ok(!draft.authority.brief_match_block,'the tools start from a verified design');
 await approve(page,press);
 const revisionId=(await workspace(page,{action:'state'})).head;
 const approvedModel=JSON.parse(Buffer.from((await workspace(page,{action:'artifact',format:'model',revision_id:revisionId})).data_base64,'base64').toString('utf8'));
 const opened=await modelWithTools(page,press,{...context,kind:'designer',approvedModel,tag});
 assert.equal(await page.evaluate(()=>!!document.getElementById('cwViewer').acsDesignerViewer),true,'the designer\'s own model, with its tools');
 await notesToTheEdit(page,press,{...context,opened,send:false});
 console.log('PASS model tools under the approved ACS Designer design at '+context.width+' px: the villa\'s layers, section, measure, sun, Arabic room names, model file, every control reachable at 393 × 852 and 390 × 664, notes unsent, the version unchanged');
}

(async()=>{
 const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'acs-model-tools-'));
 const servers=[],logs=[];
 const start=(port,designer)=>{
  const child=spawn(process.env.PYTHON||'python',['tests/remediation/connected_workspace_browser_server.py','--port',String(port),'--database',path.join(tmp,'plans-'+port+'.sqlite3'),...(designer?['--designer']:[])],
   {cwd:ROOT,stdio:['ignore','pipe','pipe'],env:{...process.env,ACS_RL_GEN_HOUR:'40',ACS_RL_GEN_DAY:'80'}});
  const log={port,text:''};logs.push(log);const append=b=>{log.text=(log.text+String(b)).slice(-8000);};
  child.stdout.on('data',append);child.stderr.on('data',append);servers.push(child);
  return 'http://127.0.0.1:'+port;
 };
 const quickBackend=start(PORT,false),designerBackend=start(PORT+1,true);
 let browser,activePage,activeCase;
 try{
  for(const backend of [quickBackend,designerBackend]){
   let ready=false;for(let i=0;i<80;i++){try{if((await fetch(backend+'/health')).ok){ready=true;break;}}catch(e){}await delay(250);}
   assert.ok(ready,'fixture backend did not start: '+JSON.stringify(logs));
  }
  // The viewers need WebGL: software rendering, as in the other viewer tests.
  browser=await PW.launch({headless:true,args:['--no-sandbox','--enable-unsafe-swiftshader']});
  const cases=[{width:393,viewport:PHONE,phone:true,run:quickCase,backend:quickBackend},
   {width:1440,viewport:DESKTOP,phone:false,run:quickCase,backend:quickBackend},
   {width:393,viewport:PHONE,phone:true,run:designerCase,backend:designerBackend}];
  for(const item of cases){
   const context=await browser.newContext({viewport:item.viewport,acceptDownloads:true,...(item.phone?{isMobile:true,hasTouch:true}:{})}),page=await context.newPage();
   context.setDefaultTimeout(45000);
   activePage=page;activeCase={width:item.width,kind:item.run.name};
   const errors=[],workspaceActions=[],engineRequests=[],routeErrors=[];let closing=false;
   page.on('pageerror',e=>errors.push(e.message.slice(0,600)));
   const press=selector=>item.phone?page.locator(selector).first().tap():page.locator(selector).first().click();
   const handleRoute=async route=>{
    const request=route.request(),url=new URL(request.url());
    if(url.hostname==='acs-engine.onrender.com'){
     const body=request.method()==='POST'&&url.pathname.endsWith('/workspace')?request.postDataJSON():null;
     engineRequests.push(request.method()+' '+url.pathname+(body?.action?' '+body.action:''));
     if(body)workspaceActions.push(body.action);
     return route.fulfill({response:await route.fetch({url:item.backend+url.pathname+url.search})});
    }
    if(url.origin!==ORIGIN)return route.abort();
    // «عرض المجسّم» opens the version in the studio on this page where it can run (the member
    // studio, test_member_studio_open_browser.cjs). Its files are left unreachable here, so the
    // press shows the account's 3D viewer this suite checks, as it does where the studio cannot run.
    if(url.pathname==='/app/core/stairs.mjs')return route.abort('failed');
    const file=path.resolve(PUB,'.'+(url.pathname==='/'?'/index.html':url.pathname));
    if(!file.startsWith(PUB+path.sep)||!fs.existsSync(file)||!fs.statSync(file).isFile())return route.fulfill({status:404,body:''});
    return route.fulfill({status:200,headers:{'content-type':MIME[path.extname(file)]||'application/octet-stream','content-security-policy':CSP,'x-content-type-options':'nosniff'},body:fs.readFileSync(file)});
   };
   await page.route('**/*',async route=>{
    try{return await handleRoute(route);}
    catch(error){if(closing||page.isClosed())return;routeErrors.push(String(error?.message||error).slice(0,300));try{await route.abort('failed');}catch(_){}}
   });
   await signIn(page,press);
   await item.run(page,press,{width:item.width,phone:item.phone,backend:item.backend,workspaceActions,engineRequests});
   assert.deepEqual(errors,[],'no page errors');
   assert.deepEqual(routeErrors.filter(e=>!/disposed|closed|aborted|navigat/i.test(e)),[],'request routing failed during the case');
   closing=true;await context.close();
  }
 }catch(error){
  const evidence={case:activeCase,backend_logs:logs};
  if(activePage&&!activePage.isClosed()){
   let timer;
   try{evidence.ui=await Promise.race([activePage.evaluate(()=>({url:location.href,status:document.querySelector('#cwStatus')?.textContent,
     busy:document.querySelector('#designWorkspace')?.getAttribute('aria-busy'),active_step:document.querySelector('[data-step][aria-current]')?.dataset.step,revision:document.querySelector('#cwRevision')?.value,
     tools:document.getElementById('cwViewer')?.acsModelTools?.inspect()||null})),new Promise((_,reject)=>{timer=setTimeout(()=>reject(new Error('UI diagnostic timeout')),2000);})]);}
   catch(e){evidence.ui_error=e.message;}finally{clearTimeout(timer);}
  }
  const logDir=path.join(ROOT,'logs');fs.mkdirSync(logDir,{recursive:true});
  fs.writeFileSync(path.join(logDir,'member-model-tools-failure.json'),JSON.stringify(evidence,null,2));
  console.error('MEMBER MODEL TOOLS FAILURE DIAGNOSTICS '+JSON.stringify(evidence).slice(0,4000));
  if(activePage&&!activePage.isClosed())try{await activePage.screenshot({path:path.join(logDir,'member-model-tools-failure.png'),timeout:5000});}catch(e){console.error('Failure screenshot unavailable: '+e.message);}
  throw error;
 }finally{if(browser)await browser.close();for(const child of servers)child.kill('SIGTERM');fs.rmSync(tmp,{recursive:true,force:true});}
})().catch(e=>{console.error(e);process.exitCode=1;});
