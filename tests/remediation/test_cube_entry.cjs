'use strict';
// Shipped Arabic guest, login and member surfaces with a local read-only fixture.
// No text is sent to an external service. All unrecognised requests are rejected.
const assert=require('node:assert/strict'),path=require('node:path'),fs=require('node:fs');
const PW=require('../../tools/pw_chromium.js');
const pub=path.resolve(__dirname,'../../public'),origin='https://cube.test';
const projects=[{id:'one',name:'فيلا الرياض على أرض عشرين في خمسة وعشرين'},{id:'two',name:'عمارة جدة'}];
const reads={state:{designer_enabled:true,designer_daily_limit:3,designer_brief_max_chars:8000,head:null,baseline:null,history:[],revision_id:null},
  ready_examples:{examples:[]},generated_versions:{versions:[]},brief_read_latest:{read:null}};
const errors=[];
async function serve(route){
  const req=route.request(),url=new URL(req.url()),key=url.pathname;
  const refuse=()=>{errors.push(req.method()+' '+key);return route.abort();};
  if(url.origin!==origin)return refuse();
  if(key==='/health')return route.fulfill({json:{ok:true,api_key_configured:true}});
  if(key.startsWith('/v1/')){
    const {action,project_id}=req.postDataJSON()||{};
    const reply=data=>route.fulfill({json:{ok:true,...data}});
    if(key==='/v1/auth/bootstrap-project')return reply({project:projects.find(p=>p.id===project_id)||projects[0]});
    if(key==='/v1/auth/projects'&&action==='list')return reply({projects});
    if(key.endsWith('/plan-source')&&action==='list')return reply({sources:[]});
    if(key.endsWith('/workspace')&&Object.hasOwn(reads,action))return reply(reads[action]);
    return refuse();
  }
  const file=path.resolve(pub,'.'+(key==='/'?'/index.html':key));
  if(req.method()!=='GET'||!file.startsWith(pub+path.sep))return refuse();
  if(!fs.existsSync(file)||!fs.statSync(file).isFile())return route.fulfill({status:404,body:''});
  if(key==='/app/boot/api-base.js'){
    const body=fs.readFileSync(file,'utf8').replace(/(var (?:CONFIGURED_BASE|OFFICIAL_ORIGIN) = )"[^"]+"/g,'$1"'+origin+'"');
    return route.fulfill({body,contentType:'text/javascript'});
  }
  return route.fulfill({path:file,contentType:path.extname(file)==='.mjs'?'text/javascript':undefined});
}
async function visible(p,selector){
  const result=await p.locator(selector).evaluate(node=>{
    const {top,bottom,left,right,height}=node.getBoundingClientRect();
    return height>=44&&top>=0&&bottom<=innerHeight&&left>=0&&right<=innerWidth&&
      [top+2,(top+bottom)/2,bottom-2].every(y=>node.contains(document.elementFromPoint((left+right)/2,y)));
  });
  assert.equal(result,true,selector+' is visible and tappable');
}
async function run(browser){
  const context=await browser.newContext({viewport:{width:393,height:852},locale:'ar-SA',hasTouch:true,isMobile:true,serviceWorkers:'block'});
  await context.route('**/*',serve);
  const p=await context.newPage();p.setDefaultTimeout(60000);
  p.on('pageerror',e=>errors.push(e.message));
  const el=selector=>p.locator(selector),goto=route=>p.goto(origin+route,{waitUntil:'domcontentloaded'});
  await goto('/?utm_source=whatsapp&utm_medium=share&gclid=test');
  await el('#guestIntro').waitFor();
  assert.equal(await p.evaluate(()=>window.ACS_LANDING.hasRoute),false);
  assert.match(await p.title(),/ACS Cube/);
  for(const id of ['Start','Try','Signin','Sample'])await visible(p,'#guestIntro'+id);
  await el('#guestIntroSignin').tap();
  await el('#acsAuthEmailToggle').tap();
  await el('#lgGo').tap();
  assert.equal(await el('#lgEmail').getAttribute('aria-invalid'),'true');
  assert.equal(await el('#acsAuthEmailField #acsAuthStatus').isVisible(),true);
  await el('#lgEmail').fill('member@example.test');
  assert.equal(await el('#lgEmail').getAttribute('aria-invalid'),'false');
  await el('#lgGo').tap();
  assert.equal(await el('#acsAuthPasswordField #acsAuthStatus').isVisible(),true);
  await el('#lgPassword').fill('fixture-only');
  await el('#lgSignup').tap();
  assert.equal(await el('#lgPassword').inputValue(),'');
  assert.equal(await p.evaluate(()=>document.activeElement.id),'acsAuthTitle');
  console.log('PASS campaign home, login, validation and mode change');
  await goto('/?guest=1&new=1&utm_source=whatsapp');
  await el('#guestSoftwareStudio[data-recovery=complete]').waitFor();
  assert.equal(await el('#guestIntro').isVisible(),false);
  const brief=el('#descText'),review='#guestClarifications',dialog=el(review+' dialog');
  const skip=async id=>{await dialog.locator('[data-question='+id+']').waitFor();await dialog.getByRole('button',{name:'تخطّي',exact:true}).tap();};
  await brief.fill('بيت ٢٠×٢٥ الشارع شرق، مجلس ومقلط بباب مباشر، بدون سور');
  await el(review+'[data-account=pending]').waitFor();
  assert.equal(await el('#guestSoftwareSubmit').isVisible(),false);
  await el(review+' .cw-ask-start').tap();
  await dialog.getByRole('button',{name:'الأرض بالمتر'}).tap();
  await dialog.locator('[data-question=frontage] .cw-ask-options button').last().tap();
  await dialog.getByRole('button',{name:'تم',exact:true}).tap();
  await visible(p,review+' .cw-guest-continue');
  assert.equal(await p.evaluate(()=>document.activeElement.classList.contains('cw-guest-continue')),true);
  assert.equal(await el('#guestSoftwareSubmit').isVisible(),false);
  await brief.fill('مستودع ٤٠ × ٦٠ متر مع مكتب إداري');
  await el(review+' .cw-guest-continue').waitFor({state:'detached'});
  assert.equal(await el('#guestSoftwareSubmit').isVisible(),true);
  console.log('PASS account handoff, explicit review and local warehouse');
  const scope='عمارة ٣ أدوار فيها ٦ شقق، بدون سور';
  await brief.fill(scope);
  await el(review+' .cw-ask-start').tap();
  await dialog.locator('[data-question=scope] .cw-ask-options button').last().tap();
  // the land and the street come next; each may be skipped
  await skip('dimensionScope');await skip('streetSide');
  assert.match(await dialog.innerText(),/شقتين في كل دور/);
  await dialog.getByRole('button',{name:'تم',exact:true}).tap();
  await visible(p,review+' .cw-guest-continue');
  assert.equal(await el('#guestSoftwareSubmit').isVisible(),false);
  assert.match(await brief.inputValue(),/عدد الشقق المذكور لكل دور/);
  // Returning to six apartments in total restores local drawing.
  await el(review+' .cw-ask-start').tap();
  await dialog.getByRole('button',{name:'مراجعة الأسئلة من البداية'}).tap();
  await dialog.locator('[data-question=scope] .cw-ask-options button').first().tap();
  await skip('dimensionScope');await skip('streetSide');
  await dialog.getByRole('button',{name:'تم',exact:true}).tap();
  await visible(p,'#guestSoftwareSubmit');
  assert.equal(await el(review+' .cw-guest-continue').count(),0);
  assert.match(await brief.inputValue(),/إجمالي لكامل المبنى/);
  await brief.fill('مستودع فيه تخزين ومكتب وسور ببوابة شاحنات');
  await el(review+' .cw-guest-continue').waitFor();
  assert.equal(await el('#guestSoftwareSubmit').isVisible(),false);
  await brief.fill('مستودع على أرض 60×40 م، بوابة تفريغ واحدة ومكتب، بدون سور');
  await el(review+' .cw-guest-continue').waitFor({state:'detached'});
  assert.equal(await el('#guestSoftwareSubmit').isVisible(),true);
  await brief.fill('عمارة سكنية عرض المبنى ٢٠ م وعمقه ٢٥ م، ٧ أدوار، شقتين في كل دور، بدون سور');
  await el('#guestSoftwareSubmit').tap();
  assert.match(await el('#guestSoftwareError').innerText(),/ستة أدوار/);
  assert.equal(await el('#guestSoftwareDesignerWay').isVisible(),true);
  await brief.fill('عيادة أسنان من دورين على أرض 20 × 30 م مع سور');
  await el('#guestSoftwareSubmit').tap();
  assert.match(await el('#guestSoftwareError').innerText(),/غير متاح في الفترة التجريبية/);
  assert.equal(await el('#guestSoftwareDesignerWay').isVisible(),false);
  assert.equal(await el(review+' .cw-guest-continue').count(),0);
  console.log('PASS choice of total or repeated apartment count, perimeter route and dock exception');
  await p.evaluate(()=>localStorage.setItem('acs_supabase_session_v1',JSON.stringify({
    user:{id:'visitor'},access_token:'local',refresh_token:'local',expires_at:Math.floor(Date.now()/1000)+1200
  })));
  await goto('/?utm_source=whatsapp');
  await el('#cwStatus').filter({hasText:'مشروعك جاهز'}).waitFor();
  assert.equal(await el('#guestIntro').isVisible(),false);
  for(const [width,height] of [[320,568],[393,852],[1440,900]]){
    await p.setViewportSize({width,height});
    await visible(p,'#cwProject');await visible(p,'#cwNewProject');await visible(p,'#cwBrowseExamples');
    assert.equal(await el('#designWorkspace').evaluate(n=>n.scrollWidth<=n.clientWidth+1),true);
    if(width===393)await visible(p,'#cwBrief');
  }
  const type=id=>el('#cwTypeChips [data-type="'+id+'"]'),input=el('#cwBrief');
  await p.setViewportSize({width:393,height:852});
  await input.fill('مبنى متعدد الاستخدامات: محلات تجارية ومكاتب وشقق');
  await el('#cwDesignFull').tap();
  await el('#cwTypeAsk').waitFor();
  assert.equal(await el('#cwTypeAsk button').first().evaluate(n=>document.activeElement===n),true);
  await input.fill('');
  await type('villa').click();assert.match(await input.inputValue(),/فيلا/);
  await type('warehouse').click();assert.match(await input.inputValue(),/مستودع/);
  const own='فيلا من دورين على أرض ٢٠ في ٢٥ مع حديقة غربية';
  await input.fill(own);await type('villa').click();assert.equal(await input.inputValue(),own);
  await el('#cwBrowseExamples').click();
  assert.equal(await p.evaluate(()=>document.activeElement.hasAttribute('data-brief-starter')),true);
  await el('[data-brief-starter=foodstore]').click();
  assert.equal(await input.inputValue(),own);
  await el('#cwReplaceBrief').click();
  assert.match(await input.inputValue(),/مستودع/);
  assert.equal(await type('villa').getAttribute('aria-pressed'),'false');
  assert.deepEqual(errors,[]);
  console.log('PASS project selector, editable presets, explicit replacement and 320/393/1440 layouts');
}
(async()=>{const browser=await PW.launch({args:['--disable-webgl']});try{await run(browser);}finally{await browser.close();}})()
  .catch(e=>{console.error(e,errors);process.exitCode=1;});
