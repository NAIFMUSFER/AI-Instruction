'use strict';
// Launch test round 3 (2026-12-06), job 32b72080: a quick generation of «عمارة سكنية في
// الرياض على أرض 20 × 25 م … ثلاثة أدوار، شقتان في كل دور …» failed at its call limit.
// Signed in on another device (a phone), the project showed:
//  - L3-6: step ١'s description with the sixteen lines the page adds to the request, and
//    every value the owner had confirmed empty (plot, storeys, flats, bedrooms, baths,
//    city, street, parking);
//  - L3-14: the failure said three times (status line, card, and a red banner over the
//    form on the phone), and step ٢'s generic «استثمار المساحة …» where the flat cards
//    («صالة أوسع …») had been.
// The shipped UI and the real workspace routes and store (connected_workspace_browser_server.py):
// the failed job is the live one's saved request, written to the stand-in jobs table;
// no request reaches a provider and nothing is paid.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),os=require('node:os');
const {spawn,execFileSync}=require('node:child_process');
const PW=require('../../tools/pw_chromium.js');
const ROOT=path.resolve(__dirname,'../..'),PUB=path.join(ROOT,'public');
const CSP=/Content-Security-Policy\s*=\s*"([^"]+)"/.exec(fs.readFileSync(path.join(ROOT,'netlify.toml'),'utf8'))[1];
const ORIGIN=/OFFICIAL_ORIGIN\s*=\s*"([^"]+)"/.exec(fs.readFileSync(path.join(PUB,'app','boot','api-base.js'),'utf8'))[1];
const MIME={'.html':'text/html','.js':'text/javascript','.mjs':'text/javascript','.css':'text/css','.json':'application/json'};
// ACS_FAILED_REOPEN_PORT picks the loopback port (two runs side by side need two).
const PORT=Number(process.env.ACS_FAILED_REOPEN_PORT||8901),BACKEND='http://127.0.0.1:'+PORT;
const delay=ms=>new Promise(r=>setTimeout(r,ms));
const PHONE={viewport:{width:393,height:852},isMobile:true,hasTouch:true};

// The live job's request (resume_command): the owner's sentence, the lines the page added,
// the rows he confirmed (plot, storeys, card A's flats and rooms) and the plot block.
const OWNER='عمارة سكنية في الرياض على أرض 20 × 25 م، الشارع جنوب، ثلاثة أدوار، شقتان في كل دور، '+
 'كل شقة 3 غرف نوم و3 دورات مياه وصالة 5 × 4 ومطبخ 3.5 × 3، مواقف في القبو';
const BRIEF=OWNER+'\n\nنوع المشروع: سكني / عمارة / فيلا\nإجمالي الشقق: 6\nعدد الشقق في كل دور: 2\n'+
 'إجمالي غرف النوم: 18\nغرف النوم في كل شقة: 3\nإجمالي الصالات: 6\nالصالات في كل شقة: 1\n'+
 'إجمالي المطابخ: 6\nالمطابخ في كل شقة: 1\nإجمالي دورات المياه: 18\nدورات المياه في كل شقة: 3\n'+
 'إجمالي المجالس: 0\nالمجالس في كل شقة: 0\n'+
 'الخيار المختار: صالة أوسع؛ لكل شقة 3 غرف نوم وصالة ومطبخ و3 دورات مياه و0 مجلس مستقل.\n'+
 'توزيع الشقق من الأرضي إلى الأعلى: 2، 2، 2.\nالمدينة: الرياض؛ جهة الشارع: جنوب.';
const row=(id,metric,expected,role,source='inferred',source_id='brief:selected-option')=>
 ({id,metric,expected,source,source_id,confirmed:true,...(role?{role}:{})});
const ROWS=[row('brief-0','site_width_m',20,null,'inferred','brief:text'),row('brief-1','site_depth_m',25,null,'inferred','brief:text'),
 row('brief-2','level_count',3,null,'requested','brief:text'),row('option-A-unit_count-all','unit_count',6),
 row('option-A-unit_count_per_level-all','unit_count_per_level',2),
 ...[['bedroom',3],['living',1],['kitchen',1],['bathroom',3],['majlis',0]].flatMap(([role,n])=>
  [row('option-A-room_count-'+role,'room_count',n*6,role),row('option-A-room_count_per_unit-'+role,'room_count_per_unit',n,role)])];
const PLOT={parking:{placement:'none'},streets:['S'],setbacks_m:{},landing_entries:false};

async function device(browser,options){
 const context=await browser.newContext(options),page=await context.newPage(),errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 await page.route('**/*',async route=>{
  try{
   const request=route.request(),url=new URL(request.url());
   if(url.hostname==='acs-engine.onrender.com')return await route.fulfill({response:await route.fetch({url:BACKEND+url.pathname+url.search})});
   if(url.origin!==ORIGIN)return await route.abort();
   const f=path.resolve(PUB,'.'+(url.pathname==='/'?'/index.html':url.pathname));
   if(!f.startsWith(PUB+path.sep)||!fs.existsSync(f)||!fs.statSync(f).isFile())return await route.fulfill({status:404,body:''});
   return await route.fulfill({status:200,headers:{'content-type':MIME[path.extname(f)]||'application/octet-stream','content-security-policy':CSP,'x-content-type-options':'nosniff'},body:fs.readFileSync(f)});
  }catch(error){if(!page.isClosed())try{await route.abort('failed');}catch(_){}}
 });
 return {context,page,errors};
}
async function signIn(page){
 await page.goto(ORIGIN+'/?signin=1');
 await page.locator('#acsAuthEmailToggle').click();await page.locator('#lgEmail').fill('fixture@example.test');await page.locator('#lgPassword').fill('fixture-password');await page.locator('#lgGo').click();
 await page.waitForFunction(()=>document.querySelector('#cwProject option:checked')&&!document.querySelector('#designWorkspace')?.classList.contains('cw-loading'),null,{timeout:30000});
}
const statusHas=(page,text,timeout=30000)=>page.waitForFunction(t=>document.querySelector('#cwStatus')?.textContent.includes(t),text,{timeout});
async function newProject(page,name){
 await page.locator('#cwNewProject').click();
 await page.locator('#cwProjectName').fill(name);
 await Promise.all([page.waitForEvent('framenavigated',frame=>frame===page.mainFrame()),page.locator('#cwNewProjectForm button[type=submit]').click()]);
 await statusHas(page,'مشروعك جاهز');
}
// The failed job as the jobs table holds it, newest row: the sign-in opens its project.
function seedFailedJob(database,project){
 const job={id:'32b72080-fe74-4717-aa6b-a01b7554a308',project_id:project,state:'FAILED',error_code:'ACS_PROVIDER_BUDGET_EXHAUSTED',
  expected_head:null,created_at:'2026-12-06T09:28:22+00:00',finished_at:'2026-12-06T09:31:00+00:00',provider_calls:8,checkpoint:null,
  resume_command:{action:'generate',job_id:'32b72080-fe74-4717-aa6b-a01b7554a308',brief:BRIEF,requirements:ROWS,expected_head:null,
   option:'A',confirmed:true,max_provider_calls:8,plot:PLOT}};
 execFileSync(process.env.PYTHON||'python',['-c',`import json,sqlite3,sys
sys.path.insert(0,'tests/remediation')
from test_connected_workspace import ACTOR
job=json.loads(sys.stdin.read());job['created_by']=ACTOR
with sqlite3.connect(sys.argv[1]) as con:
    con.execute('insert into ci_jobs values(?,?)',(job['id'],json.dumps(job,ensure_ascii=False)))`,database],{cwd:ROOT,input:JSON.stringify(job)});
}

(async()=>{
 const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'acs-failed-reopen-')),database=path.join(tmp,'plans.sqlite3');
 const child=spawn(process.env.PYTHON||'python',['tests/remediation/connected_workspace_browser_server.py','--port',String(PORT),'--database',database],
  {cwd:ROOT,stdio:['ignore','pipe','pipe'],env:process.env});
 let backendLog='';child.stdout.on('data',b=>{backendLog=(backendLog+b).slice(-8000);});child.stderr.on('data',b=>{backendLog=(backendLog+b).slice(-8000);});
 let browser;
 try{
  let ready=false;for(let i=0;i<60;i++){try{if((await fetch(BACKEND+'/health')).ok){ready=true;break;}}catch(e){}await delay(250);}
  assert.ok(ready,'fixture backend did not start: '+backendLog);
  browser=await PW.launch();
  // 1. The computer where the owner started the generation: its project and its failed job.
  const desk=await device(browser,{viewport:{width:1280,height:900}});
  await signIn(desk.page);
  await newProject(desk.page,'عمارة الرياض');
  const project=await desk.page.evaluate(()=>window.ACS.projectId);
  await desk.context.close();
  seedFailedJob(database,project);

  // 2. His phone: nothing stored on it.
  const phone=await device(browser,PHONE),page=phone.page;
  await signIn(page);
  assert.equal(await page.evaluate(()=>window.ACS.projectId),project,'the sign-in opens the project used last');
  await page.locator('#cwLastFailure').waitFor({state:'visible'});
  await statusHas(page,'لم يكتمل التوليد السريع في آخر محاولة');

  // L3-6: his own words and the values he confirmed, as he left them.
  assert.equal(await page.locator('#cwBrief').inputValue(),OWNER,'his sentence, without the lines the page added');
  const values=await page.evaluate(()=>Object.fromEntries(['cwType','cwWidth','cwDepth','cwLevels','cwUnits','cwUnitsScope','cwBedrooms','cwBathrooms','cwCity','cwStreet','cwPlotParking']
   .map(id=>[id,document.getElementById(id)?.value])));
  assert.deepEqual(values,{cwType:'residential',cwWidth:'20',cwDepth:'25',cwLevels:'3',cwUnits:'2',cwUnitsScope:'per_level',cwBedrooms:'3',cwBathrooms:'3',
   cwCity:'الرياض',cwStreet:'S',cwPlotParking:'none'},'the plot, storeys, flats, rooms, city, street and parking he confirmed');
  assert.equal(await page.locator('#cwLastFailureBrief').isVisible(),false,'nothing to bring back: the box holds his words');

  // L3-14: said once, in the card; the line points to it, and no banner covers the form.
  const line=await page.locator('#cwStatus').textContent();
  assert.equal(await page.locator('#cwStatus').getAttribute('role'),'alert');
  assert.ok(!line.includes('لم تُحفظ')&&line.includes('في البطاقة أدناه'),'the line points to the card: '+line);
  assert.equal(await page.locator('#cwToast').isVisible(),false,'no red banner over the form on the phone');
  assert.match(await page.locator('#cwLastFailureTitle').textContent(),/^لم يكتمل التوليد السريع/);

  // L3-14: step ٢ shows the flat cards of these values, not the generic three.
  await page.locator('[data-step="2"]').click();
  await page.locator('[data-step-panel="2"]').waitFor({state:'visible'});
  const titles=await page.locator('[data-step-panel="2"] .cw-option h2').allTextContents();
  assert.equal(titles.length,3,JSON.stringify(titles));
  assert.ok(titles.every(t=>!/استثمار المساحة|وضوح الحركة|المرونة والفصل/.test(t)),'not the generic cards: '+JSON.stringify(titles));
  assert.match(titles[0],/^صالة أوسع/,JSON.stringify(titles));
  // L3-1: three confirmed storeys get the 12-call ceiling, in the note and in the paid confirmation.
  assert.match(await page.locator('#cwDesignerHint').textContent(),/بحد أعلى 12 طلبًا/,'the step ٢ note');
  await page.locator('[data-step="1"]').click();
  await page.locator('#cwConfirmed').check();
  await page.locator('[data-step="2"]').click();
  await page.locator('[data-step-panel="2"] [data-option="A"]').click();
  await page.locator('#cwPaidConfirm[open]').waitFor();
  const cost=await page.locator('#cwPaidConfirmText').textContent();
  assert.ok(cost.includes('«صالة أوسع')&&cost.includes('التكلفة: حتى 12 طلبًا'),'the confirmation states 12: '+cost);
  await page.locator('#cwCancelGenerate').click();
  await statusHas(page,'لم يبدأ التوليد');
  assert.deepEqual(phone.errors,[],'no page errors');
  console.log('PASS a failed quick generation reopened on a phone: his words, plot, storeys, flats, rooms, city, street and parking; one line to the card, no banner; step ٢ shows the flat cards; the confirmation states 12 calls');
 }finally{
  if(browser)await browser.close().catch(()=>{});
  child.kill();
 }
})().catch(e=>{console.error(e);process.exit(1);});
