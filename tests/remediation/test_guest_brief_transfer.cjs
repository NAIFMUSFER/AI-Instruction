'use strict';
// Local static page, simulated accounts and read-only mocked service. No network fallback.
const assert=require('node:assert/strict');
const path=require('node:path'), fs=require('node:fs');
const PW=require('../../tools/pw_chromium.js');
const pub=path.resolve(__dirname,'../../public');
const origin=process.env.ACS_PRODUCT_LOOPBACK==='1'?'http://127.0.0.1:3177':'https://acs.test';
const mime={'.html':'text/html','.js':'text/javascript','.mjs':'text/javascript','.css':'text/css','.json':'application/json'};
const out=process.env.ACS_PRODUCT_EVIDENCE;
const projects=[{id:'one',name:'المشروع الأول'},{id:'two',name:'مشروع آخر'}];
const text='بيت ٢٠×٢٥ الشارع شرق، مجلس ومقلط بباب مباشر، بدون سور';
const report={checks:[],unexpected:[],errors:[],calls:{}};
const check=(id,result)=>{assert.ok(result,id);report.checks.push(id);console.log('PASS',id);};
// The site's own files, or false for anything else.
function serve(route,home){
  const req=route.request(),pathname=new URL(req.url()).pathname;
  const f=path.resolve(pub,'.'+(pathname==='/'?'/index.html':pathname));
  if(req.method()!=='GET'||!f.startsWith(pub+path.sep))return false;
  if(!fs.existsSync(f)||!fs.statSync(f).isFile())return route.fulfill({status:404,body:''});
  let body=fs.readFileSync(f);
  if(pathname==='/app/boot/api-base.js')body=body.toString().replace(/(var (?:CONFIGURED_BASE|OFFICIAL_ORIGIN) = )"[^"]+"/g,'$1"'+home+'"');
  return route.fulfill({body,contentType:mime[path.extname(f)]||'application/octet-stream'});
}
async function run(){
  const browser=await PW.launch({args:['--disable-webgl']});
  report.version=browser.version();
  if(out)fs.mkdirSync(out,{recursive:true});
  const c=await browser.newContext({viewport:{width:393,height:852},locale:'ar-SA',hasTouch:true,isMobile:true,serviceWorkers:'block'});
  let failed=false,shared=false,designer=false,entering='visitor';
  await c.route('**/*',route=>{
    const req=route.request(),url=new URL(req.url()),pathname=url.pathname;
    const block=()=>{report.unexpected.push(req.method()+' '+pathname);return route.abort();};
    if(url.origin!==origin)return block();
    if(pathname.startsWith('/v1/') || pathname==='/health'){
      const action=req.postDataJSON()?.action;
      const call=pathname+' '+(action||'');
      report.calls[call]=(report.calls[call]||0)+1;
      if(pathname==='/health')return route.fulfill({json:{ok:true,api_key_configured:true}});
      if(pathname==='/v1/auth/signin')return route.fulfill({json:{access_token:'local',refresh_token:'local',expires_at:Math.floor(Date.now()/1000)+1200,
        user:{id:entering,email:entering+'@example.test',user_metadata:{}}}});
      if(pathname==='/v1/auth/bootstrap-project'){
        const id=req.postDataJSON()?.project_id;
        return route.fulfill({json:{project:projects.find(p=>p.id===id)||projects[0]}});
      }
      if(pathname==='/v1/auth/projects' && action==='list')return route.fulfill({json:{projects:projects.map(p=>({...p,shared}))}});
      if(pathname.endsWith('/plan-source') && action==='list')return route.fulfill({json:{ok:true,sources:[]}});
      if(pathname.endsWith('/workspace')){
        if(action==='state' && failed)return route.fulfill({status:503,json:{error:{code:'UNAVAILABLE'}}});
        const responses={state:{head:null,baseline:null,history:[],revision_id:null,designer_enabled:designer},ready_examples:{examples:[]},generated_versions:{versions:[]},brief_read_latest:{read:null}};
        if(Object.hasOwn(responses,action))return route.fulfill({json:{ok:true,...responses[action]}});
      }
      return block();
    }
    return serve(route,origin)||block();
  });
  const p=await c.newPage();p.setDefaultTimeout(45000);
  p.on('pageerror',e=>report.errors.push(e.message));
  const shot=async name=>{if(out)await p.screenshot({path:path.join(out,name+'.png')});};
  const layout=async(selector,tag)=>{
    for(const width of [320,393]){
      await p.setViewportSize({width,height:width===320?568:852});
      const box=p.locator(selector);
      await box.scrollIntoViewIfNeeded();
      const result=await box.evaluate(node=>{
        const outer=document.querySelector('#designWorkspace');
        const rects=[...node.querySelectorAll('summary,button,textarea')].map(el=>el.getBoundingClientRect());
        const overlap=rects.some((a,i)=>rects.slice(i+1).some(b=>a.left<b.right&&a.right>b.left&&a.top<b.bottom&&a.bottom>b.top));
        return {overlap,excess:outer.scrollWidth-outer.clientWidth,minHeight:Math.min(...rects.map(r=>r.height))};
      });
      report.layout??={};report.layout[tag+'-'+width]=result;
      assert.ok(!result.overlap&&result.excess<=1&&result.minHeight>=44,JSON.stringify(result));
      await shot(tag+'-'+width);
    }
  };
  const input=p.locator('#cwBrief');
  const session=async(page,id)=>page.evaluate(uid=>localStorage.setItem('acs_supabase_session_v1',JSON.stringify({
    user:{id:uid},access_token:'local',refresh_token:'local',expires_at:Math.floor(Date.now()/1000)+1200
  })),id);
  const ready=async pid=>{
    await p.waitForFunction(id=>window.ACS?.projectId===id && document.getElementById('cwProject')?.value===id && document.getElementById('cwStatus')?.textContent.includes('مشروعك جاهز'),pid);
  };
  const begin=async()=>{
    await p.goto(origin+'/?guest=1&new=1',{waitUntil:'commit'});
    await p.locator('#guestSoftwareStudio[data-recovery=complete]').waitFor();
    await p.locator('#descText').fill(text);
    const modal=p.locator('#guestClarifications dialog');
    const launch=p.locator('#guestClarifications .cw-ask-start');
    await launch.waitFor();
    assert.equal(await modal.isVisible(),false,'no interruption while typing');
    await launch.tap();
    assert.equal(await modal.locator('[data-question]').count(),1);
    assert.equal(await modal.getAttribute('open'),'');
    await modal.getByRole('button',{name:'الأرض بالمتر'}).tap();
    await modal.locator('[data-question=frontage] .cw-ask-options button').last().tap();
    assert.equal(await modal.locator('dt').count(),6);
    assert.match(await modal.innerText(),/500 م²/);
    await modal.getByRole('button',{name:'تم',exact:true}).tap();
    assert.equal(await modal.isVisible(),false);
    const original=await p.locator('#descText').inputValue();
    assert.ok(original.includes('الضلع بطول 25 م')&&original.includes('نطاق القياس: الأرض'));
    await signIn(()=>p.locator('#guestClarifications a[href^="/?signin=1"]').tap());
    return original;
  };
  // No account is open in this browser while he writes; he signs in from the card.
  const signIn=async(leave,who='visitor')=>{
    await p.evaluate(()=>localStorage.removeItem('acs_supabase_session_v1'));
    await leave();
    await p.waitForURL(url=>url.searchParams.get('signin')==='1',{waitUntil:'commit'});
    await p.waitForFunction(()=>!!window.ACS_AUTH&&!document.getElementById('acsAuthKept').hidden&&!document.getElementById('acsAuthGoogle').disabled);
    entering=who;
    const mail=p.locator('#lgEmail'),toggle=p.locator('#acsAuthEmailToggle');
    await mail.or(toggle).filter({visible:true}).first().waitFor();
    // the panel's link opens the new-account card, a moment after the card itself; this one has an account
    const title=words=>p.waitForFunction(want=>document.getElementById('acsAuthTitle').textContent===want,words);
    await title('حساب جديد');await p.locator('#lgSignup').tap();await title('تسجيل الدخول');
    if(await toggle.isVisible())await toggle.tap();
    await mail.fill(who+'@example.test');await p.locator('#lgPassword').fill('not-a-real-one');
    await p.locator('#lgGo').tap();
  };
  try{
    failed=true;
    const original=await begin();
    await p.locator('#cwRetryOpen').waitFor();
    check('cwRetryOpen.failed-no-transfer',!(await input.inputValue())&&!await p.locator('#cwGuestTransfer').count());
    check('cwRetryOpen.single-alert',await p.locator('#cwToast').isHidden()&&
      await p.locator('#cwStatus').getAttribute('role')==='alert'&&/أعد فتح المشروع/.test(await p.locator('#cwStatus').innerText()));
    await shot('01-failed');
    failed=false;await p.locator('#cwRetryOpen').tap();await ready('one');
    // Outside check 2026-12-29: his own empty project takes his words by itself, as if typed.
    const filled=p.locator('#cwGuestFilled');
    check('cwRetryOpen.recovered',await input.inputValue()===original&&await filled.isVisible()&&!await p.locator('#cwGuestTransfer').count());
    check('cwGuestFilled.one-use',await p.evaluate(()=>!sessionStorage.getItem('acs_carry_brief')&&!sessionStorage.getItem('acs_carry_origin')));
    check('cwGuestFilled.only-his-draft',await p.evaluate(t=>{
      const line=t.split('\n')[0],own=window.ACS_AUTH.storageScope();
      return Object.keys(localStorage).filter(k=>localStorage[k].includes(line)).every(k=>k.includes(own));
    },original));
    await layout('#cwGuestFilled','02-filled');
    await p.locator('#cwDropGuestBrief').tap();
    check('cwDropGuestBrief.removed',!await input.inputValue()&&!await filled.count());
    await p.reload({waitUntil:'commit'});await ready('one');
    check('cwDropGuestBrief.stays-removed',!await input.inputValue()&&!await filled.count());
    await begin();await ready('one');
    check('cwGuestFilled.copies-answer',await input.inputValue()===original);
    await shot('03-accepted');
    await p.reload({waitUntil:'commit'});await ready('one');
    check('cwBrief.reloaded',await input.inputValue()===original&&!await p.locator('#cwGuestTransfer').count()&&!await filled.count());
    // The same one-question dialog in the signed-in workspace. Backtracking
    // replaces only the edited answer; a skipped optional count stays absent.
    const modal=p.locator('#cwClarifications dialog');
    const press=name=>modal.getByRole('button',{name,exact:true}).tap({timeout:8000});
    await input.fill('فيلا مساحة ٢٠ في ٢٥');
    await p.locator('#cwClarifications .cw-ask-start').filter({hasText:'ابدأ الأسئلة'}).tap({timeout:8000});
    check('cwClarifications.one-at-a-time',await modal.locator('[data-question]').count()===1);
    await press('الأرض بالمتر');
    // the street comes after the land and may be skipped
    await modal.locator('[data-question=streetSide]').waitFor();await press('تخطّي');
    await modal.locator('[data-question=villaLevels]').waitFor();await press('دوران');
    await press('٤ غرف نوم');await press('السابق');await press('٣ غرف نوم');
    for(const id of ['majlis','boundary']){await modal.locator('[data-question='+id+']').waitFor();await press('تخطّي');}
    check('cwClarifications.review-six',await modal.locator('dt').count()===6&&/500 م²/.test(await modal.innerText()));
    await press('تم');
    const decision=await input.inputValue();
    check('cwClarifications.edit-skip',decision.includes('3 غرف نوم')&&!/4 غرف نوم|حدود الأرض/.test(decision));
    await input.fill('وصف المالك السابق');
    await begin();await ready('one');
    check('cwGuestTransfer.occupied-only-offers',await input.inputValue()==='وصف المالك السابق'&&!await filled.count());
    await layout('#cwGuestTransfer','02-offer');
    await p.locator('#cwUseGuestBrief').tap();
    const copy=p.locator('#cwBriefStarters details textarea');
    check('cwBrief.preserve-occupied',await input.inputValue()==='وصف المالك السابق'&&await copy.inputValue()===original&&await copy.isVisible()&&await copy.getAttribute('readonly')!==null);
    await layout('#cwBriefStarters details','04-readonly');
    await p.locator('#cwBriefStarters details button').tap();
    check('cwBriefStarters.remove-copy',!await copy.count());
    await begin();await ready('one');
    await p.locator('#cwCancelGuestBrief').tap();
    check('cwCancelGuestBrief.discard',!await p.locator('#cwGuestTransfer').count()&&await input.inputValue()==='وصف المالك السابق');
    await begin();await ready('one');
    await p.locator('#cwProject').selectOption('two');await ready('two');
    assert.ok(await p.evaluate(()=>window.ACS_AUTH.storageScope().endsWith(':visitor:two')));
    check('cwProject.no-cross-project',!await p.locator('#cwGuestTransfer').count()&&!await input.inputValue());
    await p.locator('#cwProject').selectOption('one');await ready('one');
    check('cwProject.original-preserved',!await p.locator('#cwGuestTransfer').count()&&await input.inputValue()==='وصف المالك السابق');
    shared=true;await begin();await ready('one');
    check('cwProject.shared-denied',!await p.locator('#cwGuestTransfer').count()&&await input.inputValue()==='وصف المالك السابق');
    const settings=p.locator('#cwSettingsToggle');
    await settings.tap();
    check('cwSettingsToggle.shared',await p.locator('#cwSharedProject').isVisible()&&!await p.locator('#cwRenameZone').isVisible()&&!await p.locator('#cwDeleteProjectZone').isVisible());
    await shot('05-shared');
    await p.locator('#cwCloseSettings').tap();
    shared=false;await begin();await ready('one');
    await p.locator('#cwGuestTransfer').waitFor();
    const other=await c.newPage();await other.goto(origin+'/app/boot/api-base.js');
    await session(other,'another');
    await p.waitForFunction(()=>window.ACS?.authSession?.user?.id==='another');
    await ready('one');
    check('cwGuestTransfer.no-cross-account',!await p.locator('#cwGuestTransfer').count()&&!await input.inputValue());
    await shot('06-account-switched');
    await p.locator('#cwNewProject').tap();
    check('cwNewProject.open',await p.evaluate(()=>document.activeElement.id==='cwProjectName'));
    await p.locator('#cwProjectName').fill('اسم مسودة مؤقت');
    await p.locator('#cwCancelProject').tap();
    check('cwCancelProject.no-create',!await p.locator('#cwNewProjectForm').isVisible()&&await p.locator('#cwProject').inputValue()==='one');
    await settings.tap();
    check('cwSettingsToggle.owner',await settings.getAttribute('aria-expanded')==='true'&&await p.locator('#cwRenameName').inputValue()===projects[0].name);
    const confirm=p.locator('#cwDeleteProjectConfirm'), remove=p.locator('#cwDeleteProject');
    assert.ok(await remove.isDisabled());
    await confirm.tap();assert.ok(await remove.isEnabled());
    await confirm.tap();
    check('cwDeleteProjectConfirm.toggle-only',await remove.isDisabled());
    await p.locator('#cwDeleteAccountWord').fill('تراجع');
    check('cwDeleteAccountWord.invalid',await p.locator('#cwDeleteAccount').isDisabled());
    await shot('07-settings');
    await p.locator('#cwCloseSettings').tap();
    check('cwCloseSettings.hide',await settings.getAttribute('aria-expanded')==='false'&&!await p.locator('#cwSettings').isVisible());
    await p.locator('#cwReload').tap();
    await p.waitForFunction(()=>document.querySelector('#cwStatus')?.textContent.includes('آخر نسخة محفوظة'));
    check('cwReload.current',await p.locator('#cwProject').inputValue()==='one'&&!await input.inputValue());

    // A positive boundary decision survives the handoff, including the exact
    // height and a zero-car-gate decision. The optional local draft can leave
    // the perimeter out only after its explicit explanation and confirmation.
    await other.close();
    await p.goto(origin+'/?guest=1&new=1',{waitUntil:'commit'});
    await p.locator('#guestSoftwareStudio[data-recovery=complete]').waitFor();
    const desc=p.locator('#descText'),panel=p.locator('#guestClarifications');
    const dialog=panel.locator('dialog'),local=p.locator('#guestSoftwareSubmit');
    const choice=name=>dialog.getByRole('button',{name,exact:true}).tap();
    const request='عمارة سكنية عرض المبنى ٢٠ م وعمقه ٢٥ م، ٣ أدوار، شقتان في كل دور على أرض 30 × 35 م';
    await desc.fill(request);
    await panel.locator('.cw-ask-start').tap();
    // the street comes before the fence, and may be skipped
    await dialog.locator('[data-question=streetSide]').waitFor();await choice('تخطّي');
    await choice('سور وبوابات');
    await dialog.locator('[data-question=height] input').fill('٢٫٤');
    await choice('متابعة');await choice('واحدة');await choice('لا توجد');
    check('guest.site-in-review',/لا تشمل السور والبوابات/.test(await dialog.innerText()));
    await shot('08-site-outline');
    await choice('تم');
    const siteText=await desc.inputValue();
    check('guest.site-values',siteText.startsWith(request)&&siteText.includes('2.4 م')&&siteText.includes('بوابة مشاة واحدة')&&siteText.includes('بدون بوابة سيارات'));
    check('guest.site-offer',await p.evaluate(()=>document.activeElement.classList.contains('cw-guest-continue'))&&await local.isVisible()&&/المبنى فقط/.test(await local.innerText()));
    await shot('09-site-choices');
    await local.tap();
    await p.locator('#guestConfirmUnsupported:not([hidden])').waitFor();
    check('guest.site-confirm',/السور والبوابات/.test(await p.locator('#guestConfirmUnsupported').innerText()));
    await shot('10-site-limits');
    await p.locator('#guestConfirmEdit').tap();
    check('guest.site-unmodified',await desc.inputValue()===siteText&&await p.evaluate(()=>!window.ACS.exportModel()));
    designer=true;
    await signIn(()=>panel.locator('.cw-guest-continue').tap(),'another');await ready('one');
    check('member.site-handoff',await input.inputValue()===siteText&&await filled.isVisible());
    check('member.site-awaits-approval',await p.locator('#cwDesignFull').isVisible()&&!await p.locator('#cwClarifications [role=alert]').count());
    await shot('11-site-handoff');
    await p.locator('#cwProject').selectOption('two');await ready('two');
    await p.goto(origin+'/?guest=1&new=1',{waitUntil:'commit'});
    await p.locator('#guestSoftwareStudio[data-recovery=complete]').waitFor();
    // The household interview is optional, atomic and stays in one accessible
    // dialog, with the same Arabic brief going to the member workspace.
    const villa='فيلا على أرض ٢٠×٢٥ م، أنا وزوجتي وولدين وبنت، دوران، بدون سور';
    await desc.fill(villa);
    await p.setViewportSize({width:320,height:568});
    await panel.locator('.cw-family-start').tap({timeout:10000});
    check('family.one-question',await dialog.locator('[data-question]').count()===1);
    assert.deepEqual(await dialog.locator('input').evaluateAll(nodes=>nodes.map(n=>n.value)),['٢','٢','١']);
    const total=dialog.locator('.cw-ask-content [role=status]');
    const boys=dialog.getByLabel('الأولاد',{exact:true});
    assert.match(await total.innerText(),/٥/);
    await boys.fill('٣');assert.match(await total.innerText(),/٦/);
    await boys.fill('١٫٥');assert.equal(await total.textContent(),'');
    await boys.fill('٢');assert.match(await total.innerText(),/٥/);
    check('family.mobile-layout',await dialog.evaluate(node=>node.scrollWidth<=node.clientWidth+1&&node.scrollHeight<=node.clientHeight+1));
    await shot('12-household');
    await choice('متابعة');await choice('غرفة مشتركة للبالغين');
    await p.keyboard.press('Escape');
    check('family.cancelled',await desc.inputValue()===villa&&!await dialog.isVisible());
    await panel.locator('.cw-family-start').tap();
    await choice('متابعة');await choice('غرفة مشتركة للبالغين');
    await choice('غرفة للأولاد وأخرى للبنات، سرير لكل طفل');
    await choice('غرفة في الدور الأرضي قرب حمام مهيأ مع وصول دون درجات');
    await choice('غرفة مستقلة قريبة من المدخل');
    await choice('ممر خاص يربط غرف الأسرة بحمام قريب بعيدًا عن مسار الضيوف');
    check('family.review-before-save',await desc.inputValue()===villa&&/اختياراتك · ٥/.test(await dialog.innerText()));
    await shot('13-family-review');
    // Change a single answer, keep the rest, and return straight to the
    // summary. Even a completed edit cannot mutate the brief before saving.
    await choice('تعديل مبيت الضيوف');
    await choice('زيارات نهارية فقط بلا مبيت');
    check('family.review-amended',await desc.inputValue()===villa&&/اختياراتك · ٤/.test(await dialog.innerText()));
    await choice('تعديل مبيت الضيوف');
    await choice('غرفة مستقلة قريبة من المدخل');
    check('family.review-restored',await desc.inputValue()===villa&&/اختياراتك · ٥/.test(await dialog.innerText()));
    await choice('اعتمد التوزيع والإجمالي');
    const reviewed=await desc.inputValue();
    check('family.confirmed',reviewed.startsWith(villa)&&reviewed.includes('إجمالي غرف النوم: 5 غرف نوم.'));
    // what the household did not settle is asked next; each may be skipped
    const rest=async(box,tap)=>{for(const id of ['streetSide','majlis']){await box.locator('[data-question='+id+']').waitFor();await tap('تخطّي');}await tap('تم');};
    await rest(dialog,choice);
    await signIn(()=>panel.locator('.cw-guest-continue').tap(),'family');await ready('one');
    check('family.handoff',await input.inputValue()===reviewed&&await filled.isVisible());
    await input.fill(reviewed.replace('5 غرف نوم','3 غرف نوم'));
    check('cwGuestFilled.leaves-with-his-edit',!await filled.count());
    await p.locator('#cwClarifications [role=alert]').filter({hasText:'العدد المحدد'}).waitFor({timeout:8000});
    await p.locator('#cwClarifications .cw-family-start').tap();
    await press('متابعة');await press('غرفة مشتركة للبالغين');
    await press('غرفة للأولاد وأخرى للبنات، سرير لكل طفل');
    await press('غرفة في الدور الأرضي قرب حمام مهيأ مع وصول دون درجات');
    await press('غرفة مستقلة قريبة من المدخل');await press('مسح وتخطّي');
    check('family.conflict',/العدد المحدد ٣/.test(await modal.innerText())&&!await modal.locator('.cw-ask-primary').count());
    await press('السابق');await press('السابق');await press('السابق');
    await press('لا حاجة لغرفة للأجداد');await press('زيارات نهارية فقط بلا مبيت');await press('تخطّي');
    await press('اعتمد التفضيلات');
    check('family.edited-total-preserved',/3 غرف نوم/.test(await input.inputValue())&&!/مهيأ|حركة الأسرة/.test(await input.inputValue()));
    await rest(modal,press);
    assert.deepEqual(report.errors,[]);assert.deepEqual(report.unexpected,[]);
  }catch(e){
    console.error(await p.evaluate(()=>[document.querySelector('#cwStatus')?.textContent,document.querySelector('#acsAuthStatus')?.textContent,document.body.className]).catch(()=>null));
    await shot('error').catch(()=>{});throw e;
  }finally{
    if(out)fs.writeFileSync(path.join(out,'report.json'),JSON.stringify(report,null,2));
    await browser.close();
  }
}
// Outside check 2026-12-29: a visitor without an account describes a villa, signs up, and finds
// his words in his first project. Every way in is walked in a tab of its own.
async function newcomer(browser){
  const home='https://acs.test',google='https://auth.example.test',CARRY='acs_carry_brief';
  const words='فيلا دوران على أرض ٢٠×٢٥ م، مجلس بمدخل خاص، بدون قبو';
  const user={id:'newcomer',email:'new@example.test',user_metadata:{}};
  let who=user;
  const session=who=>({access_token:'local',refresh_token:'local',expires_at:Math.floor(Date.now()/1000)+3600,user:who});
  async function open({confirm=false,googleBack='code',lost=()=>false}={}){
    const context=await browser.newContext({viewport:{width:393,height:852},locale:'ar-SA',hasTouch:true,isMobile:true,serviceWorkers:'block'});
    const seen=[];
    await context.route('**/*',route=>{
      const req=route.request(),url=new URL(req.url()),action=req.method()==='POST'?req.postDataJSON()?.action:null;
      const block=()=>{report.unexpected.push(req.method()+' '+url.pathname+' '+(action||''));return route.abort();};
      if(url.origin===google)return route.fulfill({contentType:'text/html',body:'<title>Google</title><a id="back" href="'+home+'/?'+
        (googleBack==='code'?'code=11111111-1111-4111-8111-111111111111':'error=access_denied')+'">back</a>'});
      if(url.origin!==home)return block();
      if(url.pathname==='/health')return route.fulfill({json:{ok:true,api_key_configured:true}});
      if(lost(url.pathname))return route.fulfill({status:502,body:''});
      if(!url.pathname.startsWith('/v1/'))return serve(route,home)||block();
      seen.push(url.pathname+(action?' '+action:''));
      if(url.pathname==='/v1/auth/signup')return route.fulfill({json:confirm?{ok:true,pending_confirmation:true,session:null}:session(user)});
      if(['/v1/auth/signin','/v1/auth/google/exchange'].includes(url.pathname))return route.fulfill({json:session(who)});
      if(url.pathname==='/v1/auth/signout')return route.fulfill({json:{ok:true}});
      if(url.pathname==='/v1/auth/google/start')return route.fulfill({json:{redirect_to:home+'/',url:google+'/auth/v1/authorize?'+new URLSearchParams({
        provider:'google',redirect_to:home+'/',code_challenge:req.postDataJSON().code_challenge,code_challenge_method:'s256'})}});
      // A new account has no project: the service opens its first one itself.
      if(url.pathname==='/v1/auth/bootstrap-project')return route.fulfill({json:{ok:true,created:true,project:{id:'first',name:'مشروعي الأول'},user:who}});
      if(url.pathname==='/v1/auth/projects'&&action==='list')return route.fulfill({json:{projects:[{id:'first',name:'مشروعي الأول',shared:false}]}});
      if(url.pathname.endsWith('/plan-source')&&action==='list')return route.fulfill({json:{ok:true,sources:[]}});
      const said={state:{head:null,baseline:null,history:[],revision_id:null,designer_enabled:true},ready_examples:{examples:['apartments','poolvilla','foodstore'].map(id=>({id}))},
        generated_versions:{versions:[]},brief_read_latest:{read:null}};
      if(url.pathname.endsWith('/workspace')&&Object.hasOwn(said,action))return route.fulfill({json:{ok:true,...said[action]}});
      return block();
    });
    const page=await context.newPage();page.setDefaultTimeout(45000);
    page.on('pageerror',e=>report.errors.push(e.message));
    return {context,page,seen};
  }
  const known=['/v1/auth/signup','/v1/auth/bootstrap-project','/v1/auth/projects list','/v1/projects/first/workspace/plan-source list',
    ...['state','ready_examples','generated_versions','brief_read_latest'].map(a=>'/v1/projects/first/workspace '+a)];
  const kept=page=>page.locator('#acsAuthKept');
  // Writes the description and presses a sign-in link of the page: the panel's own, at the sign-up address.
  const describe=async(page,text=words)=>{
    await page.goto(home+'/?guest=1&new=1',{waitUntil:'commit'});
    await page.locator('#guestSoftwareStudio[data-recovery=complete]').waitFor();
    if(text)await page.locator('#descText').fill(text);
    const link=text?page.locator('#guestClarifications a[href^="/?signin=1"]'):page.locator('#guestSoftwareStudio a[href="/?signin=1"]').first();
    await link.waitFor({state:text?'visible':'attached'});
    await link.evaluate(a=>{a.setAttribute('href','/?signin=1&signup=1');a.click();});
    await page.waitForURL('**/?signin=1&signup=1',{waitUntil:'commit'});
    await page.waitForFunction(()=>document.getElementById('acsAuthTitle')?.textContent==='حساب جديد');
  };
  const account=async page=>{
    await page.locator('#lgEmail').fill(user.email);await page.locator('#lgPassword').fill('not-a-real-one');
    await page.locator('#lgGo').tap();
  };
  const arrived=async(page,name)=>{
    await page.waitForFunction(()=>document.getElementById('cwStatus')?.textContent.includes('مشروعك جاهز'));
    check(name,await page.locator('#cwBrief').inputValue()===words&&await page.locator('#cwGuestFilled').isVisible()&&
      await page.evaluate(k=>!sessionStorage.getItem(k),CARRY));
  };
  {
    const {context,page,seen}=await open();
    await describe(page);
    check('card.says-kept',/وصفك محفوظ معك/.test(await kept(page).innerText())&&await page.evaluate(k=>sessionStorage.getItem(k),CARRY)===words);
    if(out)await page.screenshot({path:path.join(out,'14-card-kept.png')});
    // The terms are read before signing up; the way back is a link of that page.
    await page.locator('#login .auth-privacy a[href="/terms.html"]').tap();await page.waitForURL('**/terms.html');
    await page.locator('a[href^="/?signin=1"]').first().tap();
    await page.waitForFunction(()=>document.getElementById('acsAuthTitle')?.textContent==='تسجيل الدخول'&&!document.getElementById('acsAuthGoogle').disabled);
    check('card.kept-after-reading-terms',await kept(page).isVisible());
    check('card.sign-in-says-nothing-of-prices',await page.locator('#acsAuthFree').isHidden());
    // The prices are read on the way too; their «ابدأ مجانًا» opens the sign-up card, which says what is free.
    await page.locator('#login .auth-privacy a[href="/pricing.html"]').tap();await page.waitForURL('**/pricing.html');
    await page.locator('.return-nav a',{hasText:'ابدأ مجانًا'}).tap();
    await page.waitForFunction(()=>!!window.ACS_AUTH&&document.getElementById('acsAuthTitle')?.textContent==='حساب جديد'&&!document.getElementById('lgSignup').disabled);
    check('card.kept-after-reading-prices',await kept(page).isVisible());
    check('card.sign-up-says-what-is-free',/أول تصميم كامل بالمصمم الذكي مجاني/.test(await page.locator('#acsAuthFree').innerText())&&await page.locator('#acsAuthFree a[href="/terms.html"]').isVisible());
    await account(page);await arrived(page,'signup.new-account-finds-his-words');
    check('signup.words-before-examples',await page.locator('#cwFirst').isHidden());
    assert.deepEqual([...new Set(seen)].filter(call=>!known.includes(call)),[],'nothing is started by itself');check('signup.nothing-started',true);
    if(out)await page.screenshot({path:path.join(out,'15-first-project.png')});
    await page.locator('#cwDropGuestBrief').tap();
    check('signup.removed-brings-the-examples-back',!await page.locator('#cwBrief').inputValue()&&await page.locator('#cwFirst').isVisible());
    // «الرئيسية» on the site's other pages asks for the visitor's first page; a member gets his project.
    await page.goto(home+'/?intro=1',{waitUntil:'commit'});
    await page.waitForFunction(()=>document.getElementById('cwStatus')?.textContent.includes('مشروعك جاهز'));
    check('member.home-link-opens-his-project',await page.locator('#cwProject').inputValue()==='first'&&!await page.locator('#guestIntro').count());
    await context.close();
  }
  for(const googleBack of ['code','error']){
    const {context,page}=await open({googleBack});
    await describe(page);
    await page.locator('#acsAuthGoogle').tap();await page.waitForURL(google+'/**');
    await page.locator('#back').click();await page.waitForURL(home+'/**',{waitUntil:'commit'});
    if(googleBack==='error'){
      // He leaves Google without finishing and uses his e-mail on the same card.
      await page.waitForFunction(()=>/لم يكتمل الدخول/.test(document.getElementById('acsAuthStatus')?.textContent??''));
      check('google.cancelled-still-kept',await kept(page).isVisible());
      await page.locator('#acsAuthEmailToggle').tap();await account(page);
    }
    await arrived(page,'google.'+googleBack+'-finds-his-words');
    await context.close();
  }
  for(const [by,then] of [['google','again'],['email','again'],['google','back'],['google','leave'],['email','leave'],['google','next'],['email','next'],['google','guest'],['email','guest'],['google','late']]){
    // A file of his projects page is lost on the way back, twice; his words are there when it opens,
    // from the sign-in card too when he goes back to it, and when he signs out and in again. Nobody else
    // gets them: not the next account on this tab, nor the visitor's page after he signed out.
    let dead=false;who=user;
    const {context,page}=await open({lost:path=>dead&&path==='/app/core/journey.mjs'});
    if(then==='late')await page.clock.install();
    await describe(page);
    if(by==='google'){
      await page.locator('#acsAuthGoogle').tap();await page.waitForURL(google+'/**');dead=true;
      await page.locator('#back').click();await page.waitForURL(home+'/**',{waitUntil:'commit'});
    }else{
      dead=true;await page.reload();await page.waitForFunction(()=>document.getElementById('acsAuthTitle')?.textContent==='حساب جديد');
      await account(page);
    }
    const box=page.locator('#acsWorkspaceMissing');
    if(then!=='again'){
      await box.waitFor();dead=false;
      const opened=async()=>page.waitForFunction(()=>document.getElementById('cwStatus')?.textContent.includes('مشروعك جاهز'));
      if(then==='back'){
        for(let i=0;i<2;i++){await page.goBack({waitUntil:'commit'});await page.waitForTimeout(300);}
        assert.equal(new URL(page.url()).origin,home,'back on the sign-in card: '+page.url());
        await arrived(page,by+'.lost-page-back-to-the-card-finds-his-words');
      }else if(then==='late'){
        const said=await box.innerText();
        await page.clock.fastForward(16*60*1000);
        assert.equal(await box.innerText(),said);assert.match(said,/محفوظ في هذا التبويب حتى الساعة \d/);
        await page.locator('#acsWorkspaceAgain').tap();await opened();
        check(by+'.kept-until-the-hour-it-says',!await page.locator('#cwBrief').inputValue());
      }else{
        await page.locator('#acsWorkspaceLeave').tap();await page.waitForURL('**/?signin=1&signed_out=1');
        await page.waitForFunction(()=>document.getElementById('acsAuthEmailToggle')?.offsetParent&&!document.getElementById('acsAuthGoogle').disabled);
        assert.equal(await kept(page).isVisible(),false,'the card does not say that the next person\'s words are kept');
        if(then==='guest'){
          await page.locator('#acsAuthGuestLink').tap();await page.locator('#guestFallbackLocal').tap();await page.locator('#guestSoftwareStudio[data-recovery=complete]').waitFor();
          check(by+'.signed-out-the-visitor-page-shows-none-of-his-words',!await page.locator('#descText').inputValue());
          await page.locator('#guestSoftwareStudio a[href="/?signin=1"]').first().evaluate(a=>a.click());
          await page.waitForFunction(()=>!!window.ACS_AUTH&&document.getElementById('acsAuthEmailToggle')?.offsetParent&&!document.getElementById('acsAuthGoogle').disabled);
        }
        if(then==='next')who={...user,id:'next-person'};
        await page.locator('#acsAuthEmailToggle').tap();await account(page);
        if(then==='next'){
          await opened();
          check(by+'.the-next-account-gets-none-of-his-words',!await page.locator('#cwBrief').inputValue()&&!await page.locator('#cwGuestFilled').count());
        }else await arrived(page,by+'.signed-out-and-in-again-finds-his-words'+(then==='guest'?'-from-the-visitor-page':''));
      }
      await context.close();continue;
    }
    for(const last of [false,true]){
      await box.waitFor();
      check(by+'.lost-page-says-his-words-are-kept'+(last?'-again':''),/لم تصل كل ملفات الصفحة[^]*وصفك الذي كتبته محفوظ في هذا التبويب حتى الساعة \d{1,2}:\d{2} [صم]\./.test(await box.innerText()));
      dead=!last;
      await Promise.all([page.waitForEvent('framenavigated'),page.locator('#acsWorkspaceAgain').tap()]);
    }
    await arrived(page,by+'.lost-page-opened-again-finds-his-words');
    await context.close();
  }
  {
    const {context,page}=await open({confirm:true});
    await describe(page);await account(page);
    await page.waitForFunction(()=>/انتظر الرسالة/.test(document.getElementById('acsAuthStatus').textContent));
    check('confirm.says-this-tab',/في هذا التبويب/.test(await kept(page).innerText()));
    if(out)await page.screenshot({path:path.join(out,'16-confirm.png')});
    // The link in the message opens a tab of its own, which never sees the words.
    const other=await context.newPage();await other.goto(home+'/app/boot/api-base.js');
    const enter=who=>other.evaluate(s=>localStorage.setItem('acs_supabase_session_v1',JSON.stringify(s)),session(who));
    await enter({id:'someone-else',email:'else@example.test'});await page.waitForTimeout(700);
    check('confirm.not-for-another-account',await page.evaluate(k=>!window.ACS?.projectId&&!!sessionStorage.getItem(k),CARRY));
    check('confirm.other-tab-has-none',await other.evaluate(k=>!sessionStorage.getItem(k)&&!Object.keys(localStorage).includes(k),CARRY));
    await enter(user);await arrived(page,'confirm.first-tab-opens-with-his-words');
    await context.close();
  }
  {
    // Out of the card without an account: his words are in the visitor's box again, and go with him
    // when he comes back to sign up, from there or from the first page.
    const {context,page}=await open();
    await describe(page);
    await page.locator('#acsAuthGuestLink').tap();
    // This browser shows no 3D: the simplified studio is one press away on the visitor's page.
    await page.locator('#guestFallbackLocal').tap();
    await page.locator('#guestSoftwareStudio[data-recovery=complete]').waitFor();
    await page.waitForFunction(text=>document.getElementById('descText').value===text,words);
    check('leave.without-an-account-keeps-his-words',await page.evaluate(k=>!sessionStorage.getItem(k),CARRY));
    // and he sees them: the sample that opens with the page does not close the panel over them
    await page.locator('#descText').waitFor();
    check('leave.his-words-are-in-sight',await page.locator('#descText').isVisible());
    await page.locator('#guestClarifications a[href^="/?signin=1"]').tap();
    await kept(page).waitFor();
    await page.locator('#login .auth-privacy a[href="/pricing.html"]').tap();await page.waitForURL('**/pricing.html');
    await page.locator('.return-nav a',{hasText:'الرئيسية'}).tap();
    const start=page.locator('#guestIntroStart');await start.waitFor();
    if(out)await page.screenshot({path:path.join(out,'18-first-page-again.png')});
    await start.tap();
    await page.waitForFunction(()=>!!window.ACS_AUTH&&document.getElementById('acsAuthTitle')?.textContent==='حساب جديد'&&!document.getElementById('lgSignup').disabled);
    check('leave.back-on-the-card',await kept(page).isVisible());
    await account(page);await arrived(page,'leave.then-signed-up-finds-his-words');
    await context.close();
  }
  {
    // Another person's account is already open in this browser: nothing goes into its project unasked.
    const {context,page}=await open();
    await page.goto(home+'/app/boot/api-base.js');
    await page.evaluate(s=>localStorage.setItem('acs_supabase_session_v1',JSON.stringify(s)),session({id:'someone-else',email:'else@example.test'}));
    await page.goto(home+'/?guest=1&new=1',{waitUntil:'commit'});
    await page.locator('#guestSoftwareStudio[data-recovery=complete]').waitFor();
    await page.locator('#descText').fill(words);
    await page.locator('#guestClarifications a[href^="/?signin=1"]').tap();
    await page.waitForFunction(()=>document.getElementById('cwStatus')?.textContent.includes('مشروعك جاهز'));
    const box=page.locator('#cwGuestTransfer');await box.waitFor();
    check('open-account.asked-first',!await page.locator('#cwBrief').inputValue()&&!await page.locator('#cwGuestFilled').count()&&
      /«مشروعي الأول»/.test(await box.innerText())&&/else@example\.test/.test(await box.innerText()));
    if(out)await page.screenshot({path:path.join(out,'17-open-account.png')});
    await page.locator('#cwUseGuestBrief').tap();
    check('open-account.used-on-his-press',await page.locator('#cwBrief').inputValue()===words);
    await context.close();
  }
  {
    const {context,page}=await open();
    await describe(page,'');
    check('card.silent-without-words',await kept(page).isHidden());
    await context.close();
  }
}
run().then(async()=>{
  const browser=await PW.launch({args:['--disable-webgl']});
  try{await newcomer(browser);assert.deepEqual(report.errors,[]);assert.deepEqual(report.unexpected,[]);}
  finally{await browser.close();}
}).catch(e=>{console.error(e);process.exitCode=1;});
