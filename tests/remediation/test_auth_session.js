'use strict';
// Exercise the shipped classic auth controller with a controlled network and DOM.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const {webcrypto,createHash}=require('node:crypto');
const source = fs.readFileSync('public/app/boot/engine-guard.js', 'utf8');
const KEY = 'acs_supabase_session_v1';
const PROJECT = 'acs_project_v1';
const session = (overrides = {}) => ({access_token:'access-a', refresh_token:'refresh-a',
  expires_at: Math.floor(Date.now()/1000)+3600, user:{id:'user-a',email:'a@example.test'}, ...overrides});
const response = (data, status=200) => ({ok:status<400, status, text:async()=>JSON.stringify(data)});
const problem = (code, status=503) => response({error:{code,message:'message-'+code}},status);
const settle = () => new Promise(resolve=>setImmediate(resolve));
// The page's own 15 s wait (a file that hangs) holds no finished test open.
const brief = (act, ms) => { const timer = setTimeout(act, ms); if (ms === 15000) timer.unref(); return timer; };
const OFFICIAL = 'https://acs.example.test', PREVIEW = 'main--acs.example.test';
function harness(handler, initial=null, hostname='acs.example.test', hash='', options={}) {
  const map=new Map(initial?[[KEY,JSON.stringify(initial)]]:[]), calls=[], entered=[], nodes=new Map(), listeners={};
  if(options.recovery)map.set("acs_password_recovery_v1",options.recovery);
  const tab=options.tab||new Map(), navigations=[], told=[];
  function element(id){
    if(nodes.has(id))return nodes.get(id);
    const events={}, classes=new Set();
    const e={id, value:'',type:id==='lgPassword'?'password':'',validity:{valid:true},hidden:false,
      style:{},textContent:'',attrs:{},classList:{toggle(k,v){if(v)classes.add(k);else classes.delete(k);},add:k=>classes.add(k),remove:k=>classes.delete(k),contains:k=>classes.has(k)},
      setAttribute(k,v){this.attrs[k]=v;},getAttribute(k){return this.attrs[k];},addEventListener(k,fn){events[k]=fn;},
      focus(){},appendChild(){},emit(k){return events[k]&&events[k]({preventDefault(){}});}};
    nodes.set(id,e);return e;
  }
  const document={readyState:'loading',getElementById:element,querySelector:()=>null,
    addEventListener(){},dispatchEvent(e){told.push(e.type);},createElement:()=>element('new'),body:{classList:{remove(){}}}};
  const location={hostname,origin:'https://'+hostname,hash,pathname:options.pathname||'/',search:options.search===undefined?'?signin=1':options.search,reload(){h.reloads++;},assign(url){navigations.push(url);}};
  const ctx={document,location,history:{replaceState(a,b,url){const u=new URL(url,location.origin);location.hash=u.hash;location.search=u.search;}},console,setTimeout:brief,clearTimeout,AbortController,URL,URLSearchParams,CustomEvent:class{constructor(type){this.type=type;}},
    crypto:webcrypto,TextEncoder,btoa:s=>Buffer.from(s,'binary').toString('base64'),
    sessionStorage:{getItem:k=>tab.get(k)||null,setItem:(k,v)=>tab.set(k,v),removeItem:k=>tab.delete(k)},
    localStorage:{get length(){return map.size;},key:i=>Array.from(map.keys())[i]??null,getItem:k=>map.get(k)||null,setItem:(k,v)=>map.set(k,v),removeItem:k=>map.delete(k)},
    fetch:async(url,opts)=>{calls.push({url,opts});return handler(new URL(url).pathname,opts,calls);},
    // Production api-base.js names the official site; acs.example.test plays it here.
    window:{ACS_API:options.api||{configured:'https://api.example.test',officialOrigin:options.officialOrigin===undefined?OFFICIAL:options.officialOrigin,
      ...(options.officialOrigins?{officialOrigins:options.officialOrigins}:{}),url:p=>'https://override.example.test'+p},
      addEventListener:(k,fn)=>{listeners[k]=fn;}}};
  const h={ctx,calls,map,tab,navigations,told,nodes,entered,reloads:0,el:element,listeners};
  vm.runInNewContext(source,ctx);
  h.auth=ctx.window.ACS_AUTH;
  h.init=()=>h.auth.init(identity=>{entered.push(identity);});
  return h;
}
let passed=0;
const GOOGLE='acs_google_pkce_v1', CODE='11111111-1111-4111-8111-111111111111';
const pending=(overrides={})=>new Map([[GOOGLE,JSON.stringify({verifier:'b'.repeat(64),created_at:Date.now(),
  user_id:null,redirect_to:'https://acs.example.test/',...overrides})]]);
function googleStart(opts,origin='https://acs.example.test/'){
  const challenge=JSON.parse(opts.body).code_challenge;
  return response({redirect_to:origin,url:'https://fixture.supabase.co/auth/v1/authorize?'+new URLSearchParams({
    provider:'google',redirect_to:origin,code_challenge:challenge,code_challenge_method:'s256'})});
}
async function test(name,fn){await fn();passed++;console.log('PASS '+name);}
(async()=>{
  await test('local renderer watchdog never treats lightweight account entry as a WebGL failure',async()=>{
    // Execute the shipped timeout body, so this guards its route ownership rather
    // than setting legacy ACS.ready just to make the account path appear ready.
    const start=source.lastIndexOf('    setTimeout(function(){');
    const end=source.indexOf('    }, 12000);',start);
    assert.ok(start>=0&&end>start);
    const codeFailed=source.match(/function codeFailed\(\)\{.*\}/)[0];
    // Final audit FM (2026-12-08): a guest's 3D still loading at 12 s on a slow phone is said
    // to be loading (guestBootSlow), not to have failed; a boot error still says it failed. A file that did not arrive (recorded with
    // no message of its own) is asked for again, so alone it is not one (31 Dec 2026).
    for(const {guest,local,ready,warn,failure,slow=false,errors=[],slowed=0,said=false} of [
      {guest:false,local:false,ready:false,warn:0,failure:0},
      {guest:false,local:true,ready:false,warn:1,failure:0},
      {guest:false,local:true,ready:true,warn:0,failure:0},
      {guest:true,local:false,ready:false,warn:0,failure:1},
      {guest:true,local:false,ready:false,warn:0,failure:0,slow:true,slowed:1},
      {guest:true,local:false,ready:false,warn:0,failure:1,slow:true,errors:[{message:'module failed'}]},
      {guest:true,local:false,ready:false,warn:0,failure:0,slow:true,errors:[{message:'[object Event]'}],slowed:1},
      {guest:true,local:false,ready:false,warn:0,failure:1,slow:true,errors:[{message:'[object Event]'},{message:'module failed'}]},
      {guest:true,local:false,ready:true,warn:0,failure:0,slow:true},
      // the reason is already on the screen: this timer only guesses
      {guest:true,local:false,ready:false,warn:0,failure:0,slow:true,said:true},
      {guest:true,local:false,ready:false,warn:0,failure:0,slow:true,said:true,errors:[{message:'something else'}]}
    ]){
      let warned=0,failed=0,slowCalls=0;
      const ACS={guest,ready,guestBootSaid:said,guestBootFailure(){failed++;}};if(slow)ACS.guestBootSlow=()=>{slowCalls++;};
      const ctx={window:{ACS,ACS_AUTH:{isLocalTestHost:()=>local},ACS_BOOT_ERRORS:errors},
        byId:()=>({classList:{remove(){warned++;}},style:{}}),setTimeout:fn=>fn()};
      vm.runInNewContext(codeFailed+'\n'+source.slice(start,end+'    }, 12000);'.length),ctx);
      assert.equal(warned,warn);assert.equal(failed,failure);assert.equal(slowCalls,slowed);
    }
  });
  await test('fresh public entry is a guest with no auth network or identity',async()=>{
    const h=harness(()=>{throw new Error('guest must not fetch');},null,'acs.example.test','',{search:''});
    h.init();await settle();
    assert.equal(h.entered[0].mode,'guest');assert.equal(h.auth.storageScope(),'acs_guest_project_v2');
    assert.equal(h.auth.loadSession(),null);assert.equal(await h.auth.freshSession(),null);
    await assert.rejects(h.auth.acsFetchJSON('/v1/auth/projects',{}),e=>e.code==='GUEST_SIGNIN_REQUIRED');
    assert.equal(h.calls.length,0);assert.equal(h.ctx.window.ACS.authSession,undefined);
    // The link to a draft of before the launch is the explicit guest's alone.
    const plain=harness(()=>{throw new Error('guest must not fetch');},null,'acs.example.test','',{search:'?saved=v1'});
    plain.init();await settle();
    assert.equal(plain.entered[0].mode,'guest');assert.equal(plain.auth.storageScope(),'acs_guest_project_v2');
  });
  await test('«ابدأ مجانًا» opens the new-account card; every other sign-in link opens sign-in',async()=>{
    // Final UI/UX audit FU-03: the free start sent new visitors to «تسجيل الدخول».
    for(const [search,title,go]of[['?signin=1&signup=1','حساب جديد','إنشاء الحساب'],['?signin=1','تسجيل الدخول','تسجيل الدخول']]){
      const h=harness(()=>{throw new Error('no stored session, so no auth request');},null,'acs.example.test','',{search});
      h.init();await settle();
      assert.equal(h.el('acsAuthTitle').textContent,title,search);assert.equal(h.el('lgGo').textContent,go,search);
      assert.equal(h.calls.length,0,search);
    }
  });
  await test('explicit guest leaves stored account credentials untouched and unread',async()=>{
    const h=harness(()=>{throw new Error('guest must not fetch');},session(),'acs.example.test','',{search:'?guest=1',recovery:'private-user'});
    const before=h.map.get(KEY);let reads=0;h.ctx.localStorage.getItem=()=>{reads++;throw new Error('credential read');};
    h.init();assert.equal(h.entered[0].mode,'guest');assert.equal(h.auth.loadSession(),null);assert.equal(await h.auth.freshSession(),null);
    assert.equal(reads,0);assert.equal(h.map.get(KEY),before);assert.equal(h.calls.length,0);
  });
  await test('explicit guest strips stale callback parameters without entering account recovery',async()=>{
    for(const [query,fragment] of [['?guest=1&code='+CODE,''],['?guest=1','#type=recovery&refresh_token=fixture-refresh']]){
      const h=harness(()=>{throw Error('guest callback must not fetch');},session(),'acs.example.test',fragment,{search:query});
      const saved=h.map.get(KEY);
      let reads=0;h.ctx.localStorage.getItem=()=>{reads++;return null;};
      h.init();await settle();
      assert.equal(h.entered[0]?.mode,'guest');assert.equal(h.calls.length,0);
      assert.equal(h.map.get(KEY),saved);assert.equal(reads,0);
      assert.equal(h.ctx.location.hash,'');assert.equal(h.ctx.location.search,'?guest=1');
    }
  });
  await test('the explicit apartment guest route cannot use the general draft or private session',async()=>{
    for(const [search,scope] of [
      ['?guest=1&example=apartment-20x25','acs_guest_apartment_20x25_v2'],
      // What a browser saved before the launch opens only from its own link.
      ['?guest=1&saved=v1','acs_guest_project_v1'],
      ['?guest=1&example=apartment-20x25&saved=v1','acs_guest_apartment_20x25_v1'],
      ['?guest=1&saved=v0','acs_guest_project_v2'],
      ['?guest=1&example=from-private-project','acs_guest_project_v2'],
      ['?example=apartment-20x25&guest=1&example=other','acs_guest_project_v2']
    ]){
      const h=harness(()=>{throw Error('unexpected network');},session(),'acs.example.test','',{search});
      h.ctx.localStorage.getItem=()=>{throw Error('unrelated storage read');};
      h.init();assert.equal(h.auth.storageScope(),scope);assert.equal(h.entered[0].mode,'guest');
      assert.equal(h.calls.length,0);assert.equal(h.auth.loadSession(),null);
    }
    const signed=harness(()=>response({project:{id:'private-a'},user:{id:'user-a'}}),session(),'acs.example.test','',
      {search:'?signin=1&example=apartment-20x25'});
    signed.init();await settle();assert.equal(signed.entered[0].mode,'supabase');
    assert.equal(signed.el('acsAuthGuestLink').getAttribute('href'),'/?guest=1&example=apartment-20x25');
  });
  await test('Google service outage keeps the account flow and offers a fresh Google retry',async()=>{
    let failed=true;
    const h=harness((path,opts)=>failed?problem('AUTH_UPSTREAM_UNAVAILABLE'):googleStart(opts));h.init();
    await h.el('acsAuthGoogle').emit('click');
    assert.equal(h.el('login').classList.contains('auth-outage'),true);
    assert.equal(h.el('acsAuthGoogleLabel').textContent,'إعادة المحاولة باستخدام Google');
    assert.match(h.el('acsAuthStatus').textContent,/الاتصال بخدمة الحسابات.*Google/);
    assert.equal(h.el('acsAuthStatus').attrs.role,'alert');assert.equal(h.calls.length,1);assert.equal(h.entered.length,0);
    assert.equal(h.el('acsAuthGoogle').disabled,false);assert.equal(h.tab.has(GOOGLE),false);
    failed=false;await h.el('acsAuthGoogle').emit('click');
    assert.equal(h.el('login').classList.contains('auth-outage'),false);assert.equal(h.navigations.length,1);
    assert.notEqual(JSON.parse(h.calls[0].opts.body).code_challenge,JSON.parse(h.calls[1].opts.body).code_challenge);
  });
  await test('network abort remains retryable and never resembles a browser storage error',async()=>{
    const h=harness(()=>{throw Object.assign(new Error('fixture offline'),{name:'AbortError',code:20});});
    h.init();await h.el('acsAuthGoogle').emit('click');
    assert.equal(h.el('login').classList.contains('auth-outage'),true);
    assert.match(h.el('acsAuthStatus').textContent,/تعذّر الاتصال/);
    assert.ok(!h.el('acsAuthStatus').textContent.includes('تخزين'));
    assert.equal(h.tab.has(GOOGLE),false);assert.equal(h.navigations.length,0);
  });
  await test('a request stopped on the way while the device is online says so, not «check your internet» (audit SEC-08)',async()=>{
    const h=harness(()=>{throw new TypeError('Failed to fetch');});
    h.ctx.navigator={onLine:true};
    const lost=await h.auth.acsFetchJSON('/v1/projects/p1/workspace',{}).catch(e=>e);
    assert.equal(h.calls.length,1,'the request was tried');
    assert.equal(lost.code,'AUTH_NETWORK');assert.equal(lost.blocked,true);
    assert.match(lost.message,/^تعذّر الوصول إلى الخادم: ربما حُجب الطلب في الطريق/);
    assert.ok(lost.message.includes('لم تُحذف جلستك')&&!lost.message.includes('تحقق من الإنترنت'),lost.message);
    h.ctx.navigator={onLine:false};
    const offline=await h.auth.acsFetchJSON('/v1/projects/p1/workspace',{}).catch(e=>e);
    assert.equal(offline.blocked,undefined);assert.match(offline.message,/تحقق من الإنترنت/,'offline: the connection is the cause');
    const signin=harness(()=>{throw new TypeError('Failed to fetch');});signin.ctx.navigator={onLine:true};
    signin.init();await signin.el('acsAuthGoogle').emit('click');
    assert.match(signin.el('acsAuthStatus').textContent,/^تعذّر الوصول إلى خدمة الدخول: ربما حُجب الطلب/);
  });
  await test('a refusal that came without words is marked, so the page names what did not happen',async()=>{
    const ask=body=>harness(()=>response(body,400)).auth.acsFetchJSON('/v1/projects/p1/workspace',{}).catch(e=>e);
    const wordless=await ask({ok:false,error:{code:'UNKNOWN_ACTION'}});
    assert.equal(wordless.code,'UNKNOWN_ACTION');assert.equal(wordless.unsaid,true);
    assert.equal((await ask({error:{code:'X',message:'السبب كما قاله الخادم.'}})).unsaid,undefined);
  });
  await test('a stored session on the default public URL retains authenticated entry',async()=>{
    const h=harness(()=>response({project:{id:'project-a'},user:{id:'user-a'}}),session(),'acs.example.test','',{search:''});
    h.init();await settle();assert.equal(h.entered[0].mode,'supabase');assert.equal(h.calls.length,1);
  });
  await test('a domain migration starts a fresh Google flow on the pinned alias with no secrets in transit',async()=>{
    const site='https://acscube.com', host='sprightly-selkie-d906c3.netlify.app', alias='https://'+host;
    const options={officialOrigin:site,officialOrigins:[site,alias]};
    const h=harness(()=>response({google_entry:'netlify',url:'https://untrusted.invalid/'}),null,'acscube.com','',
      {...options,search:'?signin=1&example=private'});
    h.init();h.el('lgEmail').value='fixture@example.test';
    await h.el('acsAuthGoogle').emit('click');
    assert.deepEqual(h.navigations,[alias+'/?signin=1&start_google=1']);
    assert.equal(h.tab.has(GOOGLE),false);
    const g=harness((path,opts)=>googleStart(opts,alias),null,host,'',{...options,search:'?signin=1&start_google=1'});
    await g.init();
    assert.equal(g.ctx.location.search,'?signin=1');
    assert.equal(g.calls.length,1);
    assert.notEqual(JSON.parse(h.calls[0].opts.body).code_challenge,JSON.parse(g.calls[0].opts.body).code_challenge);
    assert.equal(JSON.parse(g.tab.get(GOOGLE)).redirect_to,alias+'/');
    assert.equal(new URL(g.navigations[0]).searchParams.get('redirect_to'),alias);
    const loop=harness(()=>response({google_entry:'netlify'}),null,host,'',options);
    loop.init();await loop.el('acsAuthGoogle').emit('click');assert.deepEqual(loop.navigations,[]);
  });
  await test('the registered bare alias returns to the same browser origin and exchanges the code once',async()=>{
    const host='sprightly-selkie-d906c3.netlify.app',alias='https://'+host;
    const opts={officialOrigin:OFFICIAL,officialOrigins:[OFFICIAL,alias]};
    const start=harness((path,body)=>googleStart(body,alias),null,host,'',opts);
    start.init();await start.el('acsAuthGoogle').emit('click');
    const returned=harness((path,body)=>path==='/v1/auth/google/exchange'?response(session()):
      response({project:{id:'project-a'},user:{id:'user-a'}}),null,host,'',{...opts,tab:start.tab,search:'?code='+CODE});
    returned.init();await settle();
    assert.equal(returned.entered[0].mode,'supabase');
    assert.equal(returned.calls.filter(r=>r.url.endsWith('/google/exchange')).length,1);
    assert.equal(returned.tab.has(GOOGLE),false);
  });
  await test('Google uses a fresh PKCE proof and recovers from browser Back',async()=>{
    const h=harness((path,opts)=>{assert.equal(path,'/v1/auth/google/start');return googleStart(opts);});h.init();
    h.el('lgPassword').value='existing-password';
    const first=h.el('acsAuthGoogle').emit('click');h.el('acsAuthGoogle').emit('click');await first;
    assert.equal(h.calls.length,1);assert.equal(h.navigations.length,1);assert.equal(h.el('lgPassword').value,'');
    const state=JSON.parse(h.tab.get(GOOGLE)),body=JSON.parse(h.calls[0].opts.body);
    assert.equal(body.code_challenge,createHash('sha256').update(state.verifier).digest('base64url'));
    assert.equal(body.code_verifier,undefined);assert.equal(h.el('acsAuthGoogle').disabled,true);
    assert.equal(h.map.has(GOOGLE),false,'proof stays in this tab, not localStorage');
    h.listeners.pageshow({persisted:true});assert.equal(h.tab.has(GOOGLE),false);assert.equal(h.el('acsAuthGoogle').disabled,false);
    await h.el('acsAuthGoogle').emit('click');assert.notEqual(JSON.parse(h.tab.get(GOOGLE)).verifier,state.verifier);
  });
  await test('unavailable Google and wrong callback origin leave email login usable',async()=>{
    for(const handler of [()=>problem('GOOGLE_NOT_CONFIGURED'),(path,opts)=>googleStart(opts,'https://other.example.test/')]){
      const h=harness(handler);h.init();await h.el('acsAuthGoogle').emit('click');
      assert.equal(h.navigations.length,0);assert.equal(h.tab.has(GOOGLE),false);
      assert.equal(h.el('lgGo').disabled,false);assert.equal(h.el('acsAuthStatus').attrs.role,'alert');
      assert.equal(h.el('login').classList.contains('auth-outage'),false);
    }
  });
  await test('Google callback removes the code and reuses the existing project and Supabase user',async()=>{
    let h;h=harness((path,opts)=>{
      assert.equal(h.ctx.location.search,'?keep=value');assert.equal(h.tab.has(GOOGLE),false);
      if(path.endsWith('google/exchange')){
        assert.deepEqual(JSON.parse(opts.body),{auth_code:CODE,code_verifier:'b'.repeat(64)});
        return response(session({provider_token:'do-not-store',user:{id:'user-a',email:'a@example.test',user_metadata:{full_name:'Fixture Name'}}}));
      }
      assert.equal(path,'/v1/auth/bootstrap-project');assert.equal(opts.headers.authorization,'Bearer access-a');
      assert.equal(JSON.parse(opts.body).project_id,'existing-project');
      return response({project:{id:'existing-project',name:'Existing'},user:{id:'user-a'}});
    },session(),'acs.example.test','',{search:'?code='+CODE+'&keep=value',tab:pending({user_id:'user-a'})});
    h.map.set(PROJECT,JSON.stringify({id:'existing-project'}));h.init();await settle();
    assert.equal(h.entered.length,1);assert.equal(h.entered[0].project.id,'existing-project');
    assert.equal(h.entered[0].name,'Fixture Name');assert.ok(!h.map.get(KEY).includes('do-not-store'));
    assert.equal(h.calls.length,2);
  });
  await test('a sign-out, an ended session and another person signing in leave no project name in the tab',async()=>{
    // Checker 25 Dec 2026: the next person on the tab read «تركت تصميمًا جاريًا في مشروع «…»» with the
    // name of the one before (test_member_page_state_browser.cjs next-person looks at the whole tab).
    const kept=['acs_left_running','acs_open_example','acs_project_deleted'];
    const after=async change=>{   // user-a comes back from Google to a tab that keeps all three
      const h=harness((path)=>path.endsWith('google/exchange')?response(session())
        :response({project:{id:'project-a',name:'فيلا سارة'},user:{id:'user-a'}}),session(),'acs.example.test','',{search:'?code='+CODE,tab:pending({user_id:'user-a'})});
      for(const key of kept)h.tab.set(key,JSON.stringify({id:'project-a',name:'فيلا سارة'}));
      h.init();await settle();assert.equal(h.entered.length,1);h.ctx.window.ACS={...h.ctx.window.ACS,authSession:session()};
      change(h);return kept.filter(key=>h.tab.has(key));
    };
    const elsewhere=next=>h=>{next?h.map.set(KEY,JSON.stringify(next)):h.map.delete(KEY);h.listeners.storage({key:KEY});};
    assert.deepEqual(await after(()=>{}),kept,'the same person keeps what his tab was doing');
    assert.deepEqual(await after(elsewhere(session({user:{id:'user-b',email:'b@example.test'}}))),[],'another person signed in on another tab');
    assert.deepEqual(await after(elsewhere(null)),[],'he signed out on another tab');
    assert.deepEqual(await after(h=>h.auth.clearSession()),[],'he signed out here, or his session ended');
  });
  await test('a refreshed tab reopens its own project, not the one another tab opened last',async()=>{
    // Live QA 2026-12-10: tab A refreshed onto the project tab B had opened. This tab's
    // project (sessionStorage) is asked for first; both stores keep the one that opened.
    let h;h=harness((path,opts)=>{
      if(path.endsWith('google/exchange'))return response(session());
      assert.equal(path,'/v1/auth/bootstrap-project');
      assert.equal(JSON.parse(opts.body).project_id,'tab-project');
      return response({project:{id:'tab-project',name:'This tab'},user:{id:'user-a'}});
    },session(),'acs.example.test','',{search:'?code='+CODE,tab:pending({user_id:'user-a'})});
    h.tab.set(PROJECT,JSON.stringify({id:'tab-project'}));
    h.map.set(PROJECT,JSON.stringify({id:'other-tab-project'}));h.init();await settle();
    assert.equal(h.entered.length,1);assert.equal(h.entered[0].project.id,'tab-project');
    assert.equal(JSON.parse(h.tab.get(PROJECT)).id,'tab-project');
    assert.equal(JSON.parse(h.map.get(PROJECT)).id,'tab-project');
    h.auth.clearSession();
    assert.equal(h.tab.has(PROJECT),false);assert.equal(h.map.has(PROJECT),false);
  });
  await test('a new tab opens the project opened last in any tab',async()=>{
    let h;h=harness((path,opts)=>{
      if(path.endsWith('google/exchange'))return response(session());
      assert.equal(JSON.parse(opts.body).project_id,'last-project');
      return response({project:{id:'last-project'},user:{id:'user-a'}});
    },session(),'acs.example.test','',{search:'?code='+CODE,tab:pending({user_id:'user-a'})});
    h.map.set(PROJECT,JSON.stringify({id:'last-project'}));h.init();await settle();
    assert.equal(h.entered[0].project.id,'last-project');assert.equal(JSON.parse(h.tab.get(PROJECT)).id,'last-project');
  });
  await test('new Google user names a project without sending a password',async()=>{
    const h=harness((path,opts)=>{
      if(path.endsWith('google/exchange'))return response(session());
      assert.equal(path,'/v1/auth/bootstrap-project');
      return JSON.parse(opts.body).name?response({project:{id:'new-project'},user:{id:'user-a'}}):problem('PROJECT_NAME_REQUIRED',400);
    },null,'acs.example.test','',{search:'?code='+CODE,tab:pending()});
    h.init();await settle();assert.equal(h.el('acsAuthGoogleField').hidden,true);
    assert.equal(h.el('acsAuthProjectField').hidden,false);h.el('lgProject').value='New';
    h.el('acsAuthForm').emit('submit');await settle();assert.equal(h.entered[0].project.id,'new-project');
    assert.ok(h.calls.every(c=>!('password' in JSON.parse(c.opts.body))));
  });
  await test('missing, expired, duplicate or changed-account callbacks cannot open a project',async()=>{
    for(const opts of [{tab:new Map()},{tab:pending({created_at:Date.now()-11*60*1000})},
      {tab:pending({user_id:'different-user'})},{tab:pending(),search:'?code='+CODE+'&code='+CODE}]){
      const h=harness(()=>{throw Error('unexpected network');},null,'acs.example.test','',
        {search:'?code='+CODE,...opts});h.init();await settle();
      assert.equal(h.calls.length,0);assert.equal(h.entered.length,0);assert.equal(h.tab.has(GOOGLE),false);
      assert.equal(h.el('acsAuthStatus').attrs.role,'alert');assert.equal(h.ctx.location.search,'');
    }
  });
  await test('Google denial is sanitized and does not erase an existing account',async()=>{
    for(const fragment of [false,true]){
      const value='error=access_denied&error_description=private-detail';
      const h=harness(()=>{throw Error('no exchange after denial');},session(),'acs.example.test',fragment?'#'+value:'',
        {search:fragment?'':'?'+value,tab:pending({user_id:'user-a'})});h.init();await settle();
      assert.equal(h.calls.length,0);assert.equal(h.auth.loadSession().user.id,'user-a');
      assert.ok(!h.el('acsAuthStatus').textContent.includes('private-detail'));assert.equal(h.ctx.location.hash,'');
    }
  });
  await test('Google exchange finishing after logout cannot restore that session',async()=>{
    let resolve;const h=harness(()=>new Promise(r=>{resolve=r;}),null,'acs.example.test','',{search:'?code='+CODE,tab:pending()});
    h.init();h.auth.clearSession();resolve(response(session()));await settle();
    assert.equal(h.auth.loadSession(),null);assert.equal(h.entered.length,0);
  });
  await test('required fields follow the account step, including when email is collapsed',async()=>{
    const h=harness(()=>response({}));h.init();
    const required=()=>['lgName','lgEmail','lgPassword','lgPasswordConfirm','lgProject'].filter(id=>h.el(id).required);
    assert.deepEqual(required(),[]);
    h.el('acsAuthEmailToggle').emit('click');
    assert.deepEqual(required(),['lgEmail','lgPassword']);
    assert.equal(h.el('lgPassword').minLength,0);
    h.el('lgSignup').emit('click');
    assert.deepEqual(required(),['lgEmail','lgPassword']);
    assert.equal(h.el('lgPassword').minLength,8);
    h.el('lgSignup').emit('click');h.el('acsAuthRecover').emit('click');
    assert.deepEqual(required(),['lgEmail']);
    assert.equal(h.calls.length,0);
  });
  await test('recovery sends only the selected email and never a saved password',async()=>{
    const h=harness(()=>response({ok:true,message:'Check email'}));h.init();
    h.el('lgEmail').value='a@example.test';h.el('lgPassword').value='old-fixture-password';
    h.el('acsAuthRecover').emit('click');assert.equal(h.el('lgPassword').value,'');
    assert.equal(h.el('acsAuthPasswordField').hidden,true);
    h.el('acsAuthForm').emit('submit');await settle();
    assert.equal(h.calls[0].url,'https://api.example.test/v1/auth/recover');
    assert.deepEqual(JSON.parse(h.calls[0].opts.body),{email:'a@example.test'});assert.equal(h.entered.length,0);
    assert.match(h.el('acsAuthStatus').textContent,/إذا كان البريد مرتبطًا بحساب.*البريد غير الهام/);
    assert.match(h.el('acsAuthStatus').textContent,/حدّ الإرسال.*تواصل معنا/);
    assert.doesNotMatch(h.el('acsAuthStatus').textContent,/Check email/);
  });
  await test('failed or malformed mail replies never become receipts or discard the email',async()=>{
    for(const action of ['acsAuthRecover','acsAuthResend']){
      for(const [reply,copy] of [
        [problem('AUTH_EMAIL_UNAVAILABLE'),/تعذّر إرسال رسالة/],
        [problem('email_address_not_authorized',400),/تواصل معنا/],
        [problem('over_email_send_rate_limit',429),/انتظر قليلًا/],
        [problem('AUTH_UPSTREAM_INVALID_RESPONSE',502),/تعذّر التحقق/],
        [response({ok:false,message:'private'}),/تعذّر التحقق/],
        [response({message:'private'}),/تعذّر التحقق/]
      ]){
        const h=harness(()=>reply);h.init();h.el('acsAuthEmailToggle').emit('click');
        h.el('lgEmail').value='fixture@example.test';h.el(action).emit('click');
        h.el('acsAuthForm').emit('submit');await settle();
        assert.equal(h.calls.length,1);assert.deepEqual(JSON.parse(h.calls[0].opts.body),{email:'fixture@example.test'});
        assert.equal(h.el('lgEmail').value,'fixture@example.test');assert.equal(h.el('lgGo').disabled,false);
        assert.equal(h.el('acsAuthStatus').attrs.role,'alert');assert.match(h.el('acsAuthStatus').textContent,copy);
        assert.doesNotMatch(h.el('acsAuthStatus').textContent,/private|message-/);assert.equal(h.auth.loadSession(),null);
      }
    }
  });
  await test('recovery callback is verified and stripped before the password form opens',async()=>{
    let h;h=harness(path=>{assert.equal(h.ctx.location.hash,'');return path.endsWith('refresh')?response(session()):response({ok:true});},null,'acs.example.test','#type=recovery&refresh_token=fixture-link-refresh');
    assert.equal(h.ctx.location.hash,'');h.init();await settle();
    assert.equal(h.el('acsAuthTitle').textContent,'اختر كلمة مرور جديدة');assert.equal(h.entered.length,0);
    assert.equal(h.el('lgEmail').required,false);
    assert.equal(h.el('lgPassword').required,true);assert.equal(h.el('lgPasswordConfirm').required,true);
    h.el('lgPassword').value='replacement-fixture';h.el('lgPasswordConfirm').value='different';
    h.el('acsAuthForm').emit('submit');await settle();assert.equal(h.calls.length,1);
    h.el('lgPasswordConfirm').value='replacement-fixture';h.el('acsAuthForm').emit('submit');await settle();
    assert.equal(h.calls[1].url,'https://api.example.test/v1/auth/update-password');assert.equal(h.calls[1].opts.headers.authorization,'Bearer access-a');
    assert.equal(h.auth.loadSession(),null);assert.equal(h.el('lgPassword').value,'');assert.equal(h.el('lgPasswordConfirm').value,'');assert.equal(h.entered.length,0);
    assert.equal(h.el('acsAuthEmailBox').hidden,false);assert.equal(h.el('lgEmail').value,'a@example.test');
  });
  await test('a missing update receipt is retryable and switching accounts cancels recovery',async()=>{
    const h=harness(()=>response({}),session(),'acs.example.test','',{recovery:'user-a'});h.init();await settle();
    h.el('lgPassword').value=h.el('lgPasswordConfirm').value='new-fixture-password';
    h.el('acsAuthForm').emit('submit');await settle();
    assert.equal(h.calls.length,1);assert.equal(h.el('acsAuthStatus').attrs.role,'alert');
    assert.equal(h.el('login').attrs['data-auth-mode'],'update');assert.equal(h.auth.loadSession().user.id,'user-a');
    h.map.set(KEY,JSON.stringify(session({user:{id:'user-b'}})));h.listeners.storage({key:KEY});
    assert.equal(h.el('login').attrs['data-auth-mode'],'signin');assert.equal(h.el('lgPassword').value,'');
    assert.equal(h.el('lgPasswordConfirm').value,'');assert.equal(h.auth.loadSession().user.id,'user-b');
    h.el('acsAuthForm').emit('submit');await settle();assert.equal(h.calls.length,1);
  });
  await test('an expired recovery session offers another request and clears both new password fields',async()=>{
    const h=harness(()=>problem('reauthentication_needed',403),session(),'acs.example.test','',{recovery:'user-a'});
    h.init();await settle();h.el('lgPassword').value=h.el('lgPasswordConfirm').value='fixture-password';
    h.el('acsAuthForm').emit('submit');await settle();
    assert.equal(h.auth.loadSession(),null);assert.equal(h.el('lgPassword').value,'');assert.equal(h.el('lgPasswordConfirm').value,'');
    assert.equal(h.el('acsAuthEmailBox').hidden,false);assert.equal(h.el('acsAuthRecover').hidden,false);
    assert.match(h.el('acsAuthStatus').textContent,/رابط جديد/);
  });
  await test('a sign-in error marks its own field invalid and moves the focus there (FU-17)',async()=>{
    const h=harness(()=>response(session()));h.init();let focused=null;
    for(const id of ['lgEmail','lgPassword'])h.el(id).focus=()=>{focused=id;};
    h.el('acsAuthForm').emit('submit');await settle();
    assert.deepEqual([h.el('lgEmail').getAttribute('aria-invalid'),h.el('lgPassword').getAttribute('aria-invalid'),focused],['true','false','lgEmail']);
    h.el('lgEmail').value='a@example.test';h.el('acsAuthForm').emit('submit');await settle();
    assert.deepEqual([h.el('lgEmail').getAttribute('aria-invalid'),h.el('lgPassword').getAttribute('aria-invalid'),focused],['false','true','lgPassword']);
    assert.equal(h.calls.length,0,'nothing is sent while a field is wrong');
    h.el('lgPassword').value='fixture-password';h.el('acsAuthForm').emit('submit');await settle();
    assert.deepEqual([h.el('lgEmail').getAttribute('aria-invalid'),h.el('lgPassword').getAttribute('aria-invalid')],['false','false']);
    assert.equal(h.calls.length>0,true,'a complete form is sent');
  });
  // Audit 25 Dec 2026: a link signed the member out before it was looked at, or moved him into
  // the account of whoever sent it, without a word. Nothing opens by itself here either: the
  // person who meant another account sees which one this browser holds.
  const HELD={id:'project-a',name:'فيلا العميل'};
  const holding=(handler,hash,options)=>{const h=harness(handler,session(),'acs.example.test',hash,options);h.map.set(PROJECT,JSON.stringify(HELD));return h;};
  const other=()=>session({access_token:'access-b',refresh_token:'refresh-b',user:{id:'user-b',email:'sender@example.test'}});
  const backend=raw=>path=>path.endsWith('refresh')?raw():response({project:{id:'opened',name:'opened'}});
  const kept=(h,why)=>{
    assert.equal(h.auth.loadSession().user.id,'user-a',why);assert.equal(JSON.parse(h.map.get(PROJECT)).id,'project-a',why);
    assert.equal(h.entered.length,0,why);
  };
  // What the workspace reads to name the account a link opened (test_link_account_line.mjs).
  const mark=h=>h.tab.get('acs_link_account');
  await test('a broken or spent link changes nothing for a signed-in member, and says whose account is open',async()=>{
    for(const [hash,answer] of [['#error=access_denied&error_description=private',()=>{throw Error('no network');}],['#error=1',()=>{throw Error('no network');}],
      ['#access_token=x&refresh_token=x&refresh_token=y',()=>{throw Error('no network');}],['#type=signup&refresh_token=spent',()=>problem('refresh_token_already_used',400)]]){
      const h=holding(backend(answer),hash);h.init();await settle();
      kept(h,hash);
      const said=h.el('acsAuthStatus').textContent;
      assert.match(said,/a@example\.test/,hash);assert.match(said,/لم يتغير شيء/,hash);assert.ok(!said.includes('private'),hash);
      assert.equal(h.el('acsAuthTitle').textContent,'العودة إلى مشروعك',hash);assert.equal(h.el('acsAuthCredentials').hidden,true,hash);
      h.el('acsAuthForm').emit('submit');await settle();
      assert.equal(h.entered.length,1,hash);assert.equal(h.entered[0].session.user.id,'user-a',hash);
      assert.equal(JSON.parse(h.calls.at(-1).opts.body).project_id,'project-a',hash);
    }
  });
  await test('a link to another account asks first, names both, and staying keeps account and project',async()=>{
    for(const type of ['signup','recovery','magiclink']){
      const h=holding(backend(()=>response(other())),'#access_token=x&refresh_token=sent&type='+type);h.init();await settle();
      kept(h,type);
      const said=h.el('acsAuthStatus').textContent;
      assert.match(said,/sender@example\.test/,type);assert.match(said,/a@example\.test/,type);
      assert.equal(h.el('lgGo').textContent,'المتابعة بحسابي',type);assert.equal(h.el('lgSignup').textContent,'الانتقال إلى حساب الرابط',type);
      h.el('acsAuthForm').emit('submit');await settle();
      assert.equal(h.entered[0].session.user.id,'user-a',type);assert.equal(h.map.get('acs_password_recovery_v1'),undefined,type);
      assert.ok(!JSON.stringify([...h.map]).includes('user-b'),type);
    }
  });
  await test('moving to the link\'s account is the member\'s own press, and the project stays behind',async()=>{
    const h=holding(backend(()=>response(other())),'#access_token=x&refresh_token=sent&type=signup');h.init();await settle();
    h.el('lgSignup').emit('click');await settle();
    assert.equal(h.entered[0].session.user.id,'user-b');assert.equal(JSON.parse(h.calls.at(-1).opts.body).project_id,undefined);
    const r=holding(backend(()=>response(other())),'#access_token=x&refresh_token=sent&type=recovery');r.init();await settle();
    r.el('lgSignup').emit('click');await settle();
    assert.equal(r.el('login').attrs['data-auth-mode'],'update');assert.equal(r.auth.loadSession().user.id,'user-b');assert.equal(r.entered.length,0);
  });
  await test('the member\'s own link goes on: a recovery link to the new password, another to the same project',async()=>{
    const own=()=>response(session({access_token:'access-new',refresh_token:'refresh-new'}));
    const r=holding(backend(own),'#access_token=x&refresh_token=own&type=recovery');r.init();await settle();
    assert.equal(r.el('login').attrs['data-auth-mode'],'update');assert.equal(r.auth.loadSession().access_token,'access-new');
    assert.equal(r.map.get('acs_password_recovery_v1'),'user-a');assert.equal(JSON.parse(r.map.get(PROJECT)).id,'project-a');
    const h=holding(backend(own),'#access_token=x&refresh_token=own&type=signup',{recovery:'user-a'});h.init();await settle();
    assert.equal(h.entered[0].session.access_token,'access-new');assert.equal(JSON.parse(h.calls.at(-1).opts.body).project_id,'project-a');
    assert.equal(h.map.get('acs_password_recovery_v1'),undefined);
  });
  await test('an outage while a link is checked keeps the member signed in, with a way to go on',async()=>{
    for(const answer of [()=>problem('AUTH_UPSTREAM_UNAVAILABLE',503),()=>problem('ACS_AUTH_SHARE_SPENT',429),()=>response({ok:true})]){
      let first=true;const h=holding(path=>path.endsWith('refresh')&&first?(first=false,answer()):response({project:{id:'opened',name:'opened'}}),'#access_token=x&refresh_token=sent&type=signup');
      h.init();await settle();kept(h);
      assert.equal(h.el('login').attrs['data-auth-mode'],'resume');assert.equal(h.el('acsAuthStatus').attrs.role,'alert');
      h.el('acsAuthForm').emit('submit');await settle();assert.equal(h.entered[0].session.user.id,'user-a');
    }
  });
  await test('a link opened with nobody signed in opens its account, and leaves its name for the workspace to say',async()=>{
    const h=harness(backend(()=>response(other())),null,'acs.example.test','#access_token=x&refresh_token=sent&type=signup');h.init();await settle();
    assert.equal(h.entered[0].session.user.id,'user-b');
    assert.equal(mark(h),'user-b','the id, so that another account is never called by it');
  });
  await test('an account entered by its password is never called the one the link opened',async()=>{
    // The link's account opened, its project did not (no name yet, or a busy server), and the
    // person signed in with his own account instead.
    for(const answer of [()=>problem('PROJECT_NAME_REQUIRED',400),()=>problem('STORE_UNAVAILABLE',503)]){
      let first=true;
      const h=harness(path=>path.endsWith('refresh')?response(other()):path.endsWith('signin')?response(session()):
        first?(first=false,answer()):response({project:{id:'opened',name:'opened'}}),null,'acs.example.test','#access_token=x&refresh_token=sent&type=signup');
      h.init();await settle();await settle();assert.equal(h.entered.length,0);
      h.el('lgSignup').emit('click');await settle();
      h.el('lgEmail').value='a@example.test';h.el('lgPassword').value='12345678';h.el('acsAuthForm').emit('submit');await settle();await settle();
      assert.equal(h.entered.at(-1).session.user.id,'user-a');assert.equal(mark(h),undefined);
    }
    // Another tab signed in with another account meanwhile: this tab opens that one, unnamed.
    let first=true;
    const h=harness(path=>path.endsWith('refresh')?response(other()):first?(first=false,problem('STORE_UNAVAILABLE',503)):response({project:{id:'opened',name:'opened'}}),
      null,'acs.example.test','#access_token=x&refresh_token=sent&type=signup');
    h.init();await settle();await settle();
    h.map.set(KEY,JSON.stringify(session()));h.listeners.storage({key:KEY});
    h.el('acsAuthForm').emit('submit');await settle();await settle();
    assert.equal(h.entered.at(-1).session.user.id,'user-a');assert.notEqual(mark(h),'user-a');
  });
  await test('a return from Google that does not complete leaves the member signed in, with his account named and a way on',async()=>{
    for(const search of ['?error=access_denied','?code=11111111-1111-4111-8111-111111111111']){
      const h=holding(backend(()=>{throw Error('no refresh');}),'',{search});h.init();await settle();
      kept(h,search);
      assert.match(h.el('acsAuthStatus').textContent,/لم يتغير شيء: أنت داخل بحساب .*a@example\.test/,search);
      assert.equal(h.el('lgGo').textContent,'المتابعة بحسابي',search);
      h.el('acsAuthForm').emit('submit');await settle();
      assert.equal(h.entered[0].session.user.id,'user-a',search);
    }
  });
  await test('partial and ambiguous email links are stripped before offering a new request',async()=>{
    for(const fragment of ['#access_token=fixture&type=recovery','#refresh_token=x&refresh_token=y']){
      const h=harness(()=>{throw Error('must not fetch');},null,'acs.example.test',fragment,{search:''});
      assert.equal(h.ctx.location.hash,'');h.init();await settle();
      assert.equal(h.calls.length,0);assert.equal(h.entered.length,0);assert.equal(h.el('acsAuthStatus').attrs.role,'alert');
      assert.equal(h.el('acsAuthEmailBox').hidden,false);assert.equal(h.el('acsAuthRecover').hidden,false);
    }
  });
  await test('existing session stays usable without a refresh request',async()=>{
    const h=harness(()=>{throw Error('unexpected network');},session());
    assert.equal((await h.auth.freshSession()).user.id,'user-a');assert.equal(h.calls.length,0);
  });
  await test('concurrent expiration refreshes only once',async()=>{
    let resolve;const h=harness(()=>new Promise(r=>{resolve=r;}),session({expires_at:1}));
    const a=h.auth.freshSession(),b=h.auth.freshSession();
    assert.equal(h.calls.length,1);resolve(response(session({refresh_token:'rotated'})));
    assert.equal((await a).refresh_token,'rotated');assert.equal((await b).refresh_token,'rotated');
  });
  await test('temporary refresh failure retains the session and project',async()=>{
    const h=harness(()=>problem('AUTH_UPSTREAM_UNAVAILABLE'),session({expires_at:1}));
    h.map.set(PROJECT,'project-backup');
    await assert.rejects(h.auth.freshSession(),e=>e.status===503);
    assert.ok(h.map.has(KEY));assert.equal(h.map.get(PROJECT),'project-backup');
  });
  await test('revoked refresh clears stale session and project',async()=>{
    const h=harness(()=>problem('refresh_token_not_found',400),session({expires_at:1}));
    h.map.set(PROJECT,'project-backup');assert.equal(await h.auth.freshSession(),null);
    assert.equal(h.map.has(KEY),false);assert.equal(h.map.has(PROJECT),false);
  });
  await test('a session that expires while a project is open says so on the sign-in card',async()=>{
    // Audit UXAD-08: the workspace closed onto a bare login card, with no word why.
    const h=harness(()=>problem('refresh_token_not_found',400),null);h.init();await settle();
    h.auth.clearSession();h.ctx.localStorage.setItem(KEY,JSON.stringify(session({expires_at:1})));
    h.ctx.window.ACS.authSession=session();h.ctx.window.ACS.projectId='project-a';
    assert.equal(await h.auth.freshSession(),null);
    assert.equal(h.ctx.window.ACS.authSession,undefined);
    assert.equal(h.el('acsAuthTitle').textContent,'تسجيل الدخول');
    assert.match(h.el('acsAuthStatus').textContent,/انتهت جلسة الدخول.*كما هي/);
    // The workspace is told, so it closes its windows: one left modal took every press of this form.
    assert.ok(h.told.includes('acs:session-over'));
    assert.equal(h.el('acsAuthStatus').attrs.role,'status','an expiry is told, not alarmed');
  });
  await test('a revoked refresh before any project opened adds no expiry message',async()=>{
    const h=harness(()=>problem('refresh_token_not_found',400),session({expires_at:1}));
    assert.equal(await h.auth.freshSession(),null);
    assert.doesNotMatch(h.el('acsAuthStatus').textContent||'',/انتهت جلسة الدخول/);
  });
  await test('a refresh completing after logout cannot restore the old account',async()=>{
    let resolve;const h=harness(()=>new Promise(r=>{resolve=r;}),session({expires_at:1}));
    const pending=h.auth.freshSession();h.auth.clearSession();resolve(response(session()));
    assert.equal(await pending,null);assert.equal(h.auth.loadSession(),null);
  });
  await test('malformed refresh result preserves recovery credentials',async()=>{
    const h=harness(()=>response({access_token:'incomplete'}),session({expires_at:1}));
    await assert.rejects(h.auth.freshSession(),e=>e.code==='AUTH_INVALID_RESPONSE');
    assert.equal(h.auth.loadSession().refresh_token,'refresh-a');
  });
  await test('auth requests use pinned origin and bounded fetch',async()=>{
    const h=harness(()=>response(session()),session({expires_at:1}));await h.auth.freshSession();
    assert.equal(h.calls[0].url,'https://api.example.test/v1/auth/refresh');
    assert.equal(h.calls[0].opts.redirect,'error');assert.ok(h.calls[0].opts.signal);
  });
  await test('login opens only credentials and signup has a separate mode',async()=>{
    const h=harness(()=>{throw Error('no network on mode selection');});h.init();
    assert.equal(h.el('acsAuthNameField').hidden,true);assert.equal(h.el('acsAuthProjectField').hidden,true);
    h.el('lgSignup').emit('click');assert.equal(h.el('acsAuthNameField').hidden,false);
    assert.equal(h.el('lgPassword').autocomplete,'new-password');assert.equal(h.calls.length,0);
  });
  await test('confirmation receipt clears the password without authenticating or opening a project',async()=>{
    const h=harness(()=>response({user:{id:'pending-user',email:'a@example.test'},session:null}));h.init();
    h.el('lgSignup').emit('click');h.el('lgEmail').value='a@example.test';h.el('lgPassword').value='fixture-password';
    h.el('acsAuthForm').emit('submit');await settle();
    assert.equal(h.calls.length,1);assert.ok(h.calls[0].url.endsWith('/signup'));
    assert.equal(h.auth.loadSession(),null);assert.equal(h.map.has(KEY),false);assert.equal(h.entered.length,0);
    assert.equal(h.el('lgPassword').value,'');assert.equal(h.el('acsAuthTitle').textContent,'تسجيل الدخول');
    assert.equal(h.el('acsAuthStatus').attrs.role,'status');assert.equal(h.el('acsAuthResend').hidden,false);
    assert.match(h.el('acsAuthStatus').textContent,/إذا كان الحساب يحتاج تأكيدًا/);
    assert.equal(h.el('acsAuthEmailBox').hidden,false);assert.equal(h.el('lgEmail').value,'a@example.test');
  });
  await test('direct signup shows one neutral receipt and manual help for new or existing accounts',async()=>{
    const notices=new Set();
    for(const reply of [response({ok:true,pending_confirmation:true,user:{id:'pending'},session:null}),
      response({ok:true,pending_confirmation:true,session:null}),problem('email_exists',400),
      problem('user_already_exists',400),problem('user_repeated_signup',422)]){
      const h=harness(()=>reply,null,'acs.example.test','',{search:'?signin=1&signup=1'});h.init();await settle();
      h.el('lgEmail').value='fixture@example.test';h.el('lgPassword').value='fixture-password';
      h.el('acsAuthForm').emit('submit');await settle();
      notices.add(h.el('acsAuthStatus').textContent);
      assert.match(h.el('acsAuthStatus').textContent,/أحدث رابط.*Google/);
      assert.equal(h.el('acsAuthEmailToggle').attrs['aria-expanded'],'true');assert.equal(h.el('acsAuthRecover').hidden,false);
      assert.equal(h.el('lgPassword').value,'');assert.equal(h.el('lgEmail').value,'fixture@example.test');
      h.el('acsAuthResend').emit('click');assert.equal(h.calls.length,1,'no automatic resend');
      assert.equal(h.auth.loadSession(),null);assert.equal(h.entered.length,0);
    }
    assert.equal(notices.size,1);
  });
  await test('partial sessions and malformed users cannot become confirmation receipts',async()=>{
    for(const raw of [{user:{id:'pending-user'},access_token:'incomplete'},
      {user:{id:'pending-user'},refresh_token:'incomplete'}, {user:'unexpected',session:null},
      {user:{},session:null}, {user:{id:'pending-user'}}, {ok:false,user:{id:'pending'},session:null},
      {ok:true,pending_confirmation:true,session:null,access_token:'incomplete'}]){
      const h=harness(()=>response(raw));h.init();h.el('lgSignup').emit('click');
      h.el('lgEmail').value='a@example.test';h.el('lgPassword').value='fixture-password';
      h.el('acsAuthForm').emit('submit');await settle();
      assert.equal(h.el('acsAuthStatus').attrs.role,'alert');assert.equal(h.auth.loadSession(),null);
      assert.equal(h.entered.length,0);assert.equal(h.calls.length,1);
    }
  });
  await test('a user-only signin response cannot authenticate or show signup confirmation',async()=>{
    const h=harness(()=>response({user:{id:'pending-user'},session:null}));h.init();
    h.el('lgEmail').value='a@example.test';h.el('lgPassword').value='fixture-password';
    h.el('acsAuthForm').emit('submit');await settle();
    assert.equal(h.el('acsAuthStatus').attrs.role,'alert');assert.equal(h.auth.loadSession(),null);
    assert.equal(h.entered.length,0);assert.equal(h.calls.length,1);
  });
  await test('new account onboarding reuses the session without another password submission',async()=>{
    let bootstrap=0;
    const h=harness(path=>path.endsWith('signin')?response(session()):++bootstrap===1?
      problem('PROJECT_NAME_REQUIRED',400):response({project:{id:'project-a',name:'First'},user:{id:'user-a'}}));
    h.init();h.el('lgEmail').value='a@example.test';h.el('lgPassword').value='correct-password';
    h.el('acsAuthForm').emit('submit');await settle();
    assert.equal(h.el('acsAuthCredentials').hidden,true);assert.equal(h.el('acsAuthProjectField').hidden,false);
    assert.equal(h.el('lgPassword').value,'');h.el('lgProject').value='First';
    h.el('acsAuthForm').emit('submit');await settle();
    assert.equal(h.entered.length,1);assert.equal(h.entered[0].project.id,'project-a');
    assert.equal(h.calls.filter(c=>c.url.endsWith('/signin')).length,1);
  });
  await test('repeated submit while signing in sends one login request',async()=>{
    let resolve;const h=harness(path=>path.endsWith('signin')?new Promise(r=>{resolve=r;}):response({project:{id:'p'}}));
    h.init();h.el('lgEmail').value='a@example.test';h.el('lgPassword').value='correct-password';
    h.el('acsAuthForm').emit('submit');h.el('acsAuthForm').emit('submit');
    assert.equal(h.calls.length,1);resolve(response(session()));await settle();assert.equal(h.entered.length,1);
  });
  await test('restore distinguishes an upstream outage from missing first project',async()=>{
    const h=harness(()=>problem('AUTH_UPSTREAM_UNAVAILABLE'),session());h.init();await settle();
    assert.equal(h.entered.length,0);assert.equal(h.el('acsAuthProjectField').hidden,true);
    assert.match(h.el('acsAuthStatus').textContent,/غير متاحة مؤقتًا/);assert.ok(h.auth.loadSession());
    assert.equal(h.el('login').classList.contains('auth-outage'),true);
  });
  await test('local backup namespaces follow authenticated account and project',async()=>{
    const h=harness(()=>{});assert.equal(h.auth.storageScope(),null);
    h.ctx.window.ACS={authSession:session(),projectId:'project-a'};const first=h.auth.storageScope();
    h.ctx.window.ACS.projectId='project-b';assert.notEqual(h.auth.storageScope(),first);
    h.ctx.window.ACS.authSession=session({user:{id:'user-b'}});assert.notEqual(h.auth.storageScope(),first);
    h.auth.clearSession();assert.equal(h.auth.storageScope(),null);
  });
  await test('revocation after a temporary outage returns the retry screen to sign-in',async()=>{
    let revoked=false;
    const h=harness(()=>revoked?problem('refresh_token_not_found',400):problem('AUTH_UPSTREAM_UNAVAILABLE'),session({expires_at:1}));
    h.init();await settle();assert.equal(h.el('acsAuthCredentials').hidden,true);
    revoked=true;h.el('acsAuthForm').emit('submit');await settle();
    assert.equal(h.auth.loadSession(),null);assert.equal(h.el('acsAuthCredentials').hidden,false);
    assert.equal(h.el('acsAuthTitle').textContent,'تسجيل الدخول');assert.equal(h.el('lgGo').disabled,false);
  });
  await test('changing account in another tab closes the previous workspace',async()=>{
    const h=harness(()=>{},null);h.init();h.ctx.window.ACS.authSession=session();
    h.map.set(KEY,JSON.stringify(session({user:{id:'user-b'}})));h.listeners.storage({key:KEY});
    assert.equal(h.reloads,1);
    assert.equal(h.el('designWorkspace').hidden,true,'old geometry must disappear before navigation finishes');
    assert.equal(h.ctx.window.ACS.projectId,null);
    assert.equal(h.ctx.window.ACS.authSession,undefined);
    assert.equal(JSON.parse(h.map.get(KEY)).user.id,'user-b','handoff preserves the other account');
  });
  await test('clearing storage in another tab immediately closes the old project',async()=>{
    const h=harness(()=>{},null);h.init();
    h.ctx.window.ACS.authSession=session();h.ctx.window.ACS.projectId='old-project';
    h.map.clear();h.listeners.storage({key:null});
    assert.equal(h.el('designWorkspace').hidden,true);
    assert.equal(h.ctx.window.ACS.projectId,null);assert.equal(h.reloads,1);
  });
  // A Netlify preview or branch deploy is refused by the backend's CORS. Sign-in
  // there must lead to the official site instead of failing as a network error.
  await test('a preview copy sends Google and email sign-in to the official site without any account request',async()=>{
    const h=harness(()=>{throw Error('a preview copy must not call account services');},null,PREVIEW,
      '#access_token=leak-access&refresh_token=leak-refresh',
      {search:'?signin=1&example=apartment-20x25&debug=1&code='+CODE+'&error=leak&token=leak'});
    const target=OFFICIAL+'/?signin=1&example=apartment-20x25&debug=1';
    h.init();await settle();
    assert.equal(h.calls.length,0);assert.equal(h.entered.length,0);assert.equal(h.ctx.location.hash,'');
    assert.equal(h.el('acsAuthOfficial').hidden,false);
    assert.equal(h.el('acsAuthOfficialLink').getAttribute('href'),target);
    assert.notEqual(h.el('acsAuthStatus').attrs.role,'alert','the notice is not an error');
    assert.equal(h.el('login').classList.contains('auth-outage'),false);
    assert.equal(h.el('acsAuthGuestLink').getAttribute('href'),'/?guest=1&example=apartment-20x25');
    await h.el('acsAuthGoogle').emit('click');
    assert.deepEqual(h.navigations,[target]);assert.equal(h.tab.has(GOOGLE),false);
    assert.equal(h.el('acsAuthStatus').attrs.role,'status');assert.match(h.el('acsAuthStatus').textContent,/الموقع الرسمي/);
    assert.equal(h.el('acsAuthGoogleLabel').textContent,'المتابعة باستخدام Google');
    h.el('lgEmail').value='a@example.test';h.el('lgPassword').value='typed-password';
    h.el('acsAuthForm').emit('submit');await settle();
    assert.equal(h.navigations[1],target);assert.equal(h.el('lgPassword').value,'','the typed password is cleared, never carried');
    h.el('lgSignup').emit('click');assert.equal(h.el('acsAuthTitle').textContent,'حساب جديد');
    h.el('lgEmail').value='a@example.test';h.el('lgPassword').value='typed-password';
    h.el('acsAuthForm').emit('submit');await settle();
    assert.equal(h.navigations[2],target);assert.equal(h.el('lgPassword').value,'');
    await assert.rejects(h.auth.acsFetchJSON('/v1/auth/signin',{}),e=>e.code==='AUTH_OFFICIAL_SITE_REQUIRED'&&e.status===421);
    assert.equal(h.calls.length,0);
    for(const url of h.navigations){
      const u=new URL(url);assert.equal(u.origin,OFFICIAL);assert.equal(u.hash,'');
      assert.ok(!/leak|code|token|error|password|a%40example/.test(url),url);
    }
  });
  // The owner's own domain is a second official address (boot/api-base.js
  // officialOrigins): sign-in there talks to the account service itself and never
  // shows the "official site" notice, while a preview copy still does.
  await test('the owner domain is official too: sign-in stays there, a preview copy still leaves',async()=>{
    const OWN='own.example.test';
    const h=harness(path=>path==='/v1/auth/signin'?response(session()):problem('NOPE',404),null,OWN,'',
      {officialOrigins:[OFFICIAL,'https://'+OWN]});
    h.init();await settle();
    assert.equal(h.el('acsAuthOfficialLink').getAttribute('href'),undefined,'no official-site notice on the owner domain');
    h.el('lgEmail').value='a@example.test';h.el('lgPassword').value='typed-password';
    h.el('acsAuthForm').emit('submit');await settle();
    assert.ok(h.calls.some(c=>new URL(c.url).pathname==='/v1/auth/signin'),'the account service is called from the owner domain');
    assert.equal(h.navigations.length,0,'nothing leaves the owner domain');
    const p=harness(()=>{throw Error('a preview copy must not call account services');},null,PREVIEW,'',
      {officialOrigins:[OFFICIAL,'https://'+OWN]});
    p.init();await settle();
    assert.equal(p.el('acsAuthOfficial').hidden,false);
    assert.equal(p.el('acsAuthOfficialLink').getAttribute('href'),OFFICIAL+'/?signin=1');
    assert.equal(p.calls.length,0);
  });
  await test('shipped aliases keep sign-in on the same host and previews point to the existing primary',async()=>{
    const boot={window:{},URL};
    vm.runInNewContext(fs.readFileSync('public/app/boot/api-base.js','utf8'),boot);
    const api=boot.window.ACS_API, PRIMARY='https://acscube.com', NETLIFY='sprightly-selkie-d906c3.netlify.app';
    assert.equal(api.officialOrigin,PRIMARY);
    const hosts=['acscube.com','www.acscube.com',NETLIFY,'naifmusfer.com','www.naifmusfer.com'];
    assert.deepEqual(Array.from(api.officialOrigins),hosts.map(host=>'https://'+host));
    for(const host of hosts){
      const h=harness(path=>path==='/v1/auth/signin'?response(session()):problem('NOPE',404),null,host,'',{api});
      h.init();await settle();
      assert.equal(h.el('acsAuthOfficialLink').getAttribute('href'),undefined,'no official-site notice on '+host);
      h.el('lgEmail').value='a@example.test';h.el('lgPassword').value='typed-password';
      h.el('acsAuthForm').emit('submit');await settle();
      assert.ok(h.calls.some(c=>new URL(c.url).pathname==='/v1/auth/signin'),'the account service is called from '+host);
      assert.equal(h.navigations.length,0,'nothing leaves '+host);
    }
    for(const host of ['main--'+NETLIFY,'preview.naifmusfer.com','naifmusfer.com.invalid','naifmusfer.com:8443']){
      const p=harness(()=>{throw Error('unexpected account request from '+host);},null,host,'',{api});
      p.init();await settle();
      assert.equal(p.el('acsAuthOfficial').hidden,false);
      assert.equal(p.el('acsAuthOfficialLink').getAttribute('href'),PRIMARY+'/?signin=1');
      assert.equal(p.calls.length,0);
    }
  });
  await test('a preview copy uses no Google return, pending proof or stored session',async()=>{
    const h=harness(()=>{throw Error('no account request from a preview copy');},session({expires_at:1}),PREVIEW,'',
      {search:'?code='+CODE,tab:pending({user_id:'user-a',redirect_to:'https://'+PREVIEW+'/'})});
    const saved=h.map.get(KEY);
    h.init();await settle();
    assert.equal(h.calls.length,0);assert.equal(h.entered.length,0);
    assert.equal(h.navigations.length,0,'the notice offers the official site; it never navigates by itself');
    assert.equal(h.tab.has(GOOGLE),false);assert.equal(h.ctx.location.search,'');
    assert.equal(h.el('acsAuthOfficialLink').getAttribute('href'),OFFICIAL+'/?signin=1');
    await assert.rejects(h.auth.freshSession(),e=>e.code==='AUTH_OFFICIAL_SITE_REQUIRED');
    assert.equal(h.map.get(KEY),saved,'an account saved in this browser is left untouched');
    assert.equal(h.calls.length,0);
  });
  await test('guest entry on a preview copy is unchanged',async()=>{
    for(const [search,scope] of [['','acs_guest_project_v2'],['?guest=1&example=apartment-20x25','acs_guest_apartment_20x25_v2']]){
      const h=harness(()=>{throw Error('guest must not fetch');},null,PREVIEW,'',{search});
      h.init();await settle();
      assert.equal(h.entered[0].mode,'guest');assert.equal(h.auth.storageScope(),scope);
      assert.equal(h.calls.length,0);assert.equal(h.navigations.length,0);
      assert.equal(h.el('acsAuthOfficialLink').getAttribute('href'),undefined);
      await assert.rejects(h.auth.acsFetchJSON('/v1/auth/projects',{}),e=>e.code==='GUEST_SIGNIN_REQUIRED');
    }
  });
  await test('the official site and localhost keep the direct account flow',async()=>{
    const official=harness((path,opts)=>googleStart(opts));official.init();await settle();
    assert.equal(official.el('acsAuthOfficialLink').getAttribute('href'),undefined);
    await official.el('acsAuthGoogle').emit('click');
    assert.equal(official.calls.length,1);assert.equal(new URL(official.navigations[0]).origin,'https://fixture.supabase.co');
    const local=harness(()=>{throw Error('local entry needs no network');},null,'localhost','',{search:''});
    local.init();await settle();assert.equal(local.el('acsAuthOfficialLink').getAttribute('href'),undefined);
    local.el('acsAuthForm').emit('submit');await settle();
    assert.equal(local.entered[0].mode,'local');assert.equal(local.navigations.length,0);
  });
  await test('local test editor and authenticated local projects have separate draft scopes',async()=>{
    const h=harness(()=>{throw Error('scope check needs no network');},session(),'127.0.0.1');
    const app=h.ctx.window.ACS;
    assert.equal(h.auth.storageScope(),'acs_local_project','ordinary offline editor');
    app.authSession=session();app.projectId='first';
    assert.equal(h.auth.storageScope(),'acs_local_project:user-a:first');
    app.projectId='second';
    assert.equal(h.auth.storageScope(),'acs_local_project:user-a:second');
    app.authSession=session({user:{id:'user-b'}});
    assert.equal(h.auth.storageScope(),null,'identity mismatch must not fall back to the local editor');
    h.map.set(KEY,JSON.stringify(app.authSession));
    assert.equal(h.auth.storageScope(),'acs_local_project:user-b:second');
    app.projectId=null;
    assert.equal(h.auth.storageScope(),null,'an incomplete account cannot address a project');
  });
  await test('the official link keeps the path on the official origin and drops other parameters',async()=>{
    const h=harness(()=>{throw Error('no network');},null,PREVIEW,'',
      {pathname:'//evil.example/x',search:'?signin=1&next=https%3A%2F%2Fevil.example&refresh_token=leak&example=apartment-20x25'});
    h.init();await settle();
    const link=new URL(h.el('acsAuthOfficialLink').getAttribute('href'));
    assert.equal(link.origin,OFFICIAL);assert.equal(link.pathname,'//evil.example/x');
    assert.equal(link.search,'?signin=1&example=apartment-20x25');assert.equal(link.hash,'');
  });
  await test('without a declared official origin the account flow is the previous direct one',async()=>{
    // A cached older api-base.js must not strand sign-in; the backend stays the authority.
    const h=harness((path,opts)=>googleStart(opts,'https://'+PREVIEW+'/'),null,PREVIEW,'',{officialOrigin:''});
    h.init();await h.el('acsAuthGoogle').emit('click');
    assert.equal(h.calls.length,1);assert.equal(h.el('acsAuthOfficialLink').getAttribute('href'),undefined);
  });
  await test('a workspace reply that cannot be read names the server, a sign-in reply names sign-in (audit FA-08)',async()=>{
    const h=harness(()=>({ok:true,status:200,text:async()=>'<html>'}),null);
    await assert.rejects(h.auth.acsFetchJSON('/v1/projects/p1/workspace',{action:'state'},'t'),
      e=>e.code==='AUTH_INVALID_RESPONSE'&&e.message==='استجابة الخادم غير مكتملة. حاول مجددًا.'&&!e.message.includes('الدخول'));
    await assert.rejects(h.auth.acsFetchJSON('/v1/auth/refresh',{refresh_token:'r'}),
      e=>e.code==='AUTH_INVALID_RESPONSE'&&e.message==='استجابة خدمة الدخول غير مكتملة. حاول مجددًا.');
    const list=harness(()=>response([1,2]),null);
    await assert.rejects(list.auth.acsFetchJSON('/v1/projects/p1/workspace/photoreal',{},'t'),
      e=>e.message==='استجابة الخادم غير صالحة. حاول مجددًا.');
  });
  console.log('AUTH SESSION: '+passed+' passed, 0 failed');
})().catch(e=>{console.error(e);process.exitCode=1;});
