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
async function run(){
  const browser=await PW.launch({args:['--disable-webgl']});
  report.version=browser.version();
  if(out)fs.mkdirSync(out,{recursive:true});
  const c=await browser.newContext({viewport:{width:393,height:852},locale:'ar-SA',hasTouch:true,isMobile:true,serviceWorkers:'block'});
  let failed=false,shared=false,designer=false;
  await c.route('**/*',route=>{
    const req=route.request(),url=new URL(req.url()),pathname=url.pathname;
    const block=()=>{report.unexpected.push(req.method()+' '+pathname);return route.abort();};
    if(url.origin!==origin)return block();
    if(pathname.startsWith('/v1/') || pathname==='/health'){
      const action=req.postDataJSON()?.action;
      const call=pathname+' '+(action||'');
      report.calls[call]=(report.calls[call]||0)+1;
      if(pathname==='/health')return route.fulfill({json:{ok:true,api_key_configured:true}});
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
    const f=path.resolve(pub,'.'+(pathname==='/'?'/index.html':pathname));
    if(req.method()!=='GET'||!f.startsWith(pub+path.sep))return block();
    if(!fs.existsSync(f)||!fs.statSync(f).isFile())return route.fulfill({status:404,body:''});
    let body=fs.readFileSync(f);
    if(pathname==='/app/boot/api-base.js')body=body.toString().replace(/(var (?:CONFIGURED_BASE|OFFICIAL_ORIGIN) = )"[^"]+"/g,'$1"'+origin+'"');
    return route.fulfill({body,contentType:mime[path.extname(f)]||'application/octet-stream'});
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
    await session(p,'visitor');
    await p.locator('#guestClarifications a').tap();
    await p.waitForURL('**/?signin=1',{waitUntil:'commit'});
    return original;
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
    check('cwRetryOpen.recovered',await p.locator('#cwGuestTransfer').isVisible());
    check('cwGuestTransfer.no-raw-copy',await p.evaluate(t=>!document.body.innerText.includes(t)&&!sessionStorage.getItem('acs_carry_brief')&&!sessionStorage.getItem('acs_carry_origin')&&!Object.values(localStorage).some(v=>v.includes(t)),original));
    await layout('#cwGuestTransfer','02-offer');
    await p.locator('#cwUseGuestBrief').tap();
    check('cwUseGuestBrief.copies-answer',await input.inputValue()===original);
    await shot('03-accepted');
    await p.reload({waitUntil:'commit'});await ready('one');
    check('cwBrief.reloaded',await input.inputValue()===original&&!await p.locator('#cwGuestTransfer').count());
    // The same one-question dialog in the signed-in workspace. Backtracking
    // replaces only the edited answer; a skipped optional count stays absent.
    const modal=p.locator('#cwClarifications dialog');
    const press=name=>modal.getByRole('button',{name,exact:true}).tap({timeout:8000});
    await input.fill('فيلا مساحة ٢٠ في ٢٥');
    await p.locator('#cwClarifications .cw-ask-start').filter({hasText:'ابدأ الأسئلة'}).tap({timeout:8000});
    check('cwClarifications.one-at-a-time',await modal.locator('[data-question]').count()===1);
    await press('الأرض بالمتر');
    if(await modal.locator('[data-question=villaLevels]').count())await press('دوران');
    await press('٤ غرف نوم');await press('السابق');await press('٣ غرف نوم');
    await press('تخطّي');
    check('cwClarifications.review-six',await modal.locator('dt').count()===6&&/500 م²/.test(await modal.innerText()));
    await press('تم');
    const decision=await input.inputValue();
    check('cwClarifications.edit-skip',decision.includes('3 غرف نوم')&&!/4 غرف نوم|حدود الأرض/.test(decision));
    await input.fill('وصف المالك السابق');
    await begin();await ready('one');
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
    await panel.locator('.cw-guest-continue').tap();await ready('one');
    await p.locator('#cwUseGuestBrief').tap();
    check('member.site-handoff',await input.inputValue()===siteText);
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
    await choice('تم');
    await panel.locator('.cw-guest-continue').tap();await ready('two');
    await p.locator('#cwUseGuestBrief').tap();
    check('family.handoff',await input.inputValue()===reviewed);
    await input.fill(reviewed.replace('5 غرف نوم','3 غرف نوم'));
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
    await press('تم');
    assert.deepEqual(report.errors,[]);assert.deepEqual(report.unexpected,[]);
  }catch(e){
    console.error(await p.evaluate(()=>[document.querySelector('#cwStatus')?.textContent,document.querySelector('#acsAuthStatus')?.textContent,document.body.className]).catch(()=>null));
    await shot('error').catch(()=>{});throw e;
  }finally{
    if(out)fs.writeFileSync(path.join(out,'report.json'),JSON.stringify(report,null,2));
    await browser.close();
  }
}
run().catch(e=>{console.error(e);process.exitCode=1;});
