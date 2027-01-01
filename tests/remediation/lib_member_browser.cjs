'use strict';
// The signed-in page in a browser, shared by the suites that open it: the shipped files served on
// the official origin, the real workspace routes and store behind it, and the repository's own
// offline stand-ins for the provider and the designer (connected_workspace_browser_server.py).
// Nothing leaves the machine: a request to any other host is refused and recorded.
const fs=require('node:fs'),os=require('node:os'),path=require('node:path');
const {spawn}=require('node:child_process');
const PW=require('../../tools/pw_chromium.js');
const {readText}=require('../lib/fixture_files.js');
const {publicResponse}=require('../lib/public_site.js');
const ROOT=path.resolve(__dirname,'../..'),PUB=path.join(ROOT,'public');
const CSP=/Content-Security-Policy\s*=\s*"([^"]+)"/.exec(readText(path.join(ROOT,'netlify.toml')))[1];
const ORIGIN=/OFFICIAL_ORIGIN\s*=\s*"([^"]+)"/.exec(readText(path.join(PUB,'app','boot','api-base.js')))[1];
const delay=ms=>new Promise(r=>setTimeout(r,ms));

// member(options, body): body gets the helpers below; the server and the browser stop after it.
async function member({port,args=['--designer'],env={}},body){
 const dir=fs.mkdtempSync(path.join(os.tmpdir(),'acs-member-')),backend='http://127.0.0.1:'+port;
 const childEnv={...process.env,ACS_ENV:'test',PYTHONDONTWRITEBYTECODE:'1',ACS_RL_GEN_HOUR:'60',ACS_RL_GEN_DAY:'200',...env};delete childEnv.ANTHROPIC_BASE_URL;
 const child=spawn(process.env.PYTHON||'python3',['tests/remediation/connected_workspace_browser_server.py','--port',String(port),'--database',path.join(dir,'member.sqlite3'),...args],{cwd:ROOT,env:childEnv,stdio:['ignore','pipe','pipe']});
 let log='',browser=null;for(const s of [child.stdout,child.stderr])s.on('data',b=>{log=(log+b).slice(-6000);});
 try{
  let up=false;
  for(let i=0;i<160&&!up;i++){try{up=(await fetch(backend+'/health')).ok;}catch(e){}if(!up)await delay(250);}
  if(!up)throw new Error('the fixture backend did not start: '+log);
  browser=await PW.launch({headless:true,args:['--no-sandbox','--enable-unsafe-swiftshader']});
  const K={backend,ORIGIN,delay},contexts=[];log='';
  K.op=async(op,more={})=>{const r=await fetch(backend+'/test-designer',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({op,...more})});if(!r.ok)throw new Error(op+' '+r.status);return r.json();};
  // change(action,answer,sent): an answer changed before the page reads it; before(action,sent): waited for before the request goes; {status,body} answers in the back end's place, {post} sends that body on instead.
  K.device=async({width=1280,height=900,phone=false,change=null,before=null,studio=true,scheme='light'}={})=>{
   const context=await browser.newContext({viewport:{width,height},deviceScaleFactor:1,colorScheme:scheme,...(phone?{isMobile:true,hasTouch:true}:{})});
   contexts.push(context);context.setDefaultTimeout(30000);Object.assign(context,{errors:[],calls:[],sent:[],outside:[]});
   await context.route('**/*',async route=>{try{
     const q=route.request(),u=new URL(q.url());
     if(u.hostname==='acs-engine.onrender.com'){
      let sent=null;try{sent=q.postDataJSON();}catch(e){}
      const action=sent?.action||u.pathname;if(sent)context.sent.push(sent);
      const stopped=before?await before(action,sent):null;
      if(stopped&&!stopped.post)return route.fulfill({status:stopped.status||400,contentType:'application/json',headers:{'access-control-allow-origin':ORIGIN,'access-control-allow-credentials':'true'},body:JSON.stringify(stopped.body)});
      const r=await route.fetch({url:backend+u.pathname+u.search,timeout:90000,...(stopped?.post?{postData:JSON.stringify(stopped.post)}:{})});
      let answer=null;try{answer=await r.json();}catch(e){}
      context.calls.push(action+' '+r.status()+(answer?.error?.code?' '+answer.error.code:''));
      const changed=change&&answer?change(action,answer,sent):null;
      if(changed)return route.fulfill({status:changed.status||r.status(),headers:r.headers(),body:JSON.stringify(changed.body||changed)});
      return route.fulfill({response:r});
     }
     if(u.origin!==ORIGIN){context.outside.push(q.url().slice(0,120));return route.abort();}
     // studio false: the studio's files are left unreachable, so the project stays on its steps.
     if(!studio&&u.pathname==='/app/core/stairs.mjs')return route.abort('failed');
     return route.fulfill(publicResponse(PUB,u.pathname,CSP));
    }catch(e){try{await route.abort('failed');}catch(_){}}});
   context.on('page',page=>page.on('pageerror',e=>context.errors.push(e.message.slice(0,200))));
   return context;
  };
  K.says=(page,text,timeout=60000)=>page.waitForFunction(t=>document.querySelector('#cwStatus')?.textContent.includes(t),text,{timeout});
  // A finished design is saved: said with its differences from his words, or without any.
  K.designSaved=page=>page.waitForFunction(()=>/اكتمل التصميم الكامل|حُفظ المخطط نسخةً جديدة/.test(document.querySelector('#cwStatus')?.textContent||''),null,{timeout:60000});
  K.status=page=>page.evaluate(()=>document.querySelector('#cwStatus')?.textContent||'');
  K.idle=page=>page.waitForFunction(()=>{const page=document.querySelector('#designWorkspace');return !!page&&page.getAttribute('aria-busy')!=='true';},null,{timeout:60000});
  K.signIn=async(page,says='مشروعك جاهز')=>{await page.goto(ORIGIN+'/?signin=1');await page.locator('#acsAuthEmailToggle').click();await page.locator('#lgEmail').fill('fixture@example.test');await page.locator('#lgPassword').fill('fixture-password');await page.locator('#lgGo').click();await K.says(page,says);};
  K.project=async(page,name)=>{
   await page.evaluate(()=>{document.querySelector('#cwNewProject').closest('details')?.setAttribute('open','');});
   await page.locator('#cwNewProject').click();await page.locator('#cwProjectName').fill(name);
   await Promise.all([page.waitForEvent('framenavigated',f=>f===page.mainFrame()),page.locator('#cwNewProjectForm button[type=submit]').click()]);
   await K.says(page,'مشروعك جاهز');await K.idle(page);
  };
  K.projectName=page=>page.evaluate(()=>{const o=document.querySelector('#cwProject')?.selectedOptions?.[0];return o?.dataset?.name??o?.textContent??'';});
  // The full design's confirmation: opened, its text read, and accepted unless go is false.
  K.askDesign=async page=>{await page.locator('#cwDesignFull').click();await page.locator('#cwPaidConfirm').waitFor({state:'visible'});return page.locator('#cwPaidConfirm').innerText();};
  K.design=async(page,brief)=>{if(brief)await page.locator('#cwBrief').fill(brief);const text=await K.askDesign(page);await page.locator('#cwConfirmGenerate').click();return text;};
  // The panel keeps the last run's phase while it is hidden: a second run is running once it is shown.
  K.running=page=>page.waitForFunction(()=>{const panel=document.querySelector('#cwJobProgress');return !!panel&&!panel.hidden&&panel.dataset.phase==='LAYOUT';},null,{timeout:60000});
  K.studio=page=>page.waitForFunction(()=>window.ACS?.memberStudioState?.()?.open===true,null,{timeout:120000});
  K.workspace=(page,body)=>page.evaluate(async body=>{const session=await window.ACS_AUTH.freshSession();return window.ACS_AUTH.acsFetchJSON('/v1/projects/'+window.ACS.projectId+'/workspace',body,session.access_token);},body);
  K.shot=async(page,name)=>{const out=process.env.ACS_MEMBER_OUTPUT;if(!out)return null;fs.mkdirSync(out,{recursive:true});const file=path.join(out,name+'.png');await page.screenshot({path:file});return file;};
  try{await body(K);}
  catch(e){   // what each page said when the case stopped
   for(const c of contexts)e.message+='\n[page] errors '+JSON.stringify(c.errors)+' last calls '+c.calls.slice(-6).join(', ')+' status '+JSON.stringify(await c.pages()[0]?.evaluate(()=>[document.querySelector('#cwStatus')?.textContent,document.querySelector('#cwLastFailure:not([hidden])')?.textContent].filter(Boolean).join(' | ')).catch(()=>null));
   throw e;
  }
 }catch(e){e.message+='\n[backend] '+log.slice(-900);throw e;}
 finally{
  await Promise.race([browser?.close().catch(()=>{}),delay(6000)]);child.kill('SIGTERM');
  for(const name of fs.readdirSync(dir))try{fs.unlinkSync(path.join(dir,name));}catch(e){}
  try{fs.rmdirSync(dir);}catch(e){}
 }
}
// Runs the named cases in order; ACS_MEMBER_CASES=a,b runs those only. Every case is tried; one failure fails the suite.
async function cases(suite,port,list){
 const only=(process.env.ACS_MEMBER_CASES||'').split(',').filter(Boolean);let failed=0,n=0;
 const unknown=only.filter(name=>!list.some(row=>row[0]===name));
 if(unknown.length){console.error(suite+': no case called '+unknown.join(', '));process.exitCode=1;return;}
 for(const [name,title,body,options] of list){
  if(only.length&&!only.includes(name))continue;
  try{await member({port:port+n,...options},body);console.log('PASS: '+title);}
  catch(e){failed++;console.log('FAIL: '+title+'\n  '+String(e.stack||e).replace(/\x1b\[\d+m/g,'').slice(0,2600)+(String(e.stack).includes('[page]')?'':'\n  '+String(e.message).split('\n').filter(l=>/^\[(?:page|backend)\]/.test(l)).join('\n  ').slice(0,1800)));}
  n++;
 }
 console.log(suite+': '+(n-failed)+' of '+n+' passed');
 process.exitCode=failed||!n?1:0;
}
module.exports={member,cases,delay};
