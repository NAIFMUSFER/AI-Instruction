// First-party journey events (review finding 22): where people leave the way from a
// brief to a saved design, recorded in ACS's own database and no third party's
// (acs_journey.py, POST /v1/events). Six fixed steps, each with its surface
// (visitor | workspace):
//   visited         the page stayed in view for three seconds (once a load)
//   brief_started   the first character typed or file attached in the brief (once a load)
//   preview_shown   the first plan/3D of the visitor's own design, or the workspace's
//                   first drawing (once a load)
//   plan_drawn      a generation ended with a plan; kind quick | designer
//   saved           a design or version saved, or a version approved; kind save | approve
//   failed          a generation, save or upload failed; code = the page's failure code
// Nothing else leaves: no brief, project name, file name or size. The id is a random
// one this browser keeps for 30 days (one a load when storage is closed); the server
// adds the account only from the session token the request carries. A browser that
// sends Do Not Track or Global Privacy Control sends nothing, and only the site's own
// origin sends, to the API origin the workspace already calls (CSP connect-src).
// Events wait up to 2 s and leave together, by sendBeacon (fetch with keepalive when
// it is refused, or with the workspace's token). journey() never throws and never waits.
export const JOURNEY_EVENTS=Object.freeze(['visited','brief_started','preview_shown','plan_drawn','saved','failed']);
export const JOURNEY_SURFACES=Object.freeze(['visitor','workspace']);
export const JOURNEY_KINDS=Object.freeze({plan_drawn:Object.freeze(['quick','designer']),saved:Object.freeze(['save','approve'])});
export const ANON_KEY='acs_journey_anon_v1';
export const ANON_DAYS=30;
export const OURS_KEY='acs_journey_ours_v1';   // set by the owner's page: this browser is ours, not a visitor's
export const VISIT_MS=3000;
export const BATCH_MS=2000;
export const MAX_BATCH=20;
export const SAME_PER_LOAD=3;      // one load sends the same event at most this often
export const PER_LOAD=200;         // and at most this many in all
const ONCE=new Set(['visited','brief_started','preview_shown']);
const CODE=/^[A-Z][A-Z0-9_]{1,63}$/;
const UUID=/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const DAY_MS=864e5;

// What a failure is called: the page's own code when it is one (ACS_FAIL, an API
// error code), never a message.
export function failureCode(value){
  const code=typeof value==='string'?value:value&&typeof value.code==='string'?value.code:'';
  return CODE.test(code)?code:'UNKNOWN';
}

// env: {navigator, storage(), randomUUID(), randomBytes(n), now(), endpoint(), token(),
// beacon(url, body), fetch(url, init), setTimeout, clearTimeout, onHide(fn)}. Every
// member is optional; a missing one means that way is closed.
export function createJourney(env={}){
  let queue=[],timer=null,count=0,memoryId=null;
  const once=new Set(),same=new Map();
  const call=(name,...args)=>{try{return typeof env[name]==='function'?env[name](...args):undefined;}catch(e){return undefined;}};
  // Do Not Track, Global Privacy Control, or a browser driven by automation
  // (navigator.webdriver: test runs and QA bots are not people's journeys), or a
  // browser that opened the owner's page (OURS_KEY).
  function quiet(){
    try{if(call('storage')?.getItem(OURS_KEY)==='1')return true;}catch(e){}
    try{const n=env.navigator;return !!n&&(n.doNotTrack==='1'||n.globalPrivacyControl===true||n.webdriver===true);}catch(e){return true;}
  }
  function fresh(){
    const id=call('randomUUID');
    if(typeof id==='string'&&UUID.test(id))return id;
    const b=call('randomBytes',16);
    if(!b||b.length!==16)return null;
    b[6]=(b[6]&15)|64;b[8]=(b[8]&63)|128;
    const h=Array.from(b,x=>(x+256).toString(16).slice(1)).join('');
    return h.slice(0,8)+'-'+h.slice(8,12)+'-'+h.slice(12,16)+'-'+h.slice(16,20)+'-'+h.slice(20);
  }
  // Read once a load: the kept id while it is younger than 30 days, else a new one
  // kept for the next 30; with storage closed, this load's own.
  function anonId(){
    if(memoryId)return memoryId;
    const now=Number(call('now'))||0,store=call('storage');
    try{
      const kept=store?JSON.parse(store.getItem(ANON_KEY)||'null'):null;
      if(kept&&typeof kept.id==='string'&&UUID.test(kept.id)&&Number.isFinite(kept.at)&&kept.at<=now&&now-kept.at<ANON_DAYS*DAY_MS)return (memoryId=kept.id);
    }catch(e){}
    const id=fresh();
    if(!id)return null;
    memoryId=id;
    try{store&&store.setItem(ANON_KEY,JSON.stringify({id,at:now}));}catch(e){}
    return id;
  }
  function post(url,body,token){
    const plain=()=>{
      try{if(call('beacon',url,body)===true)return;}catch(e){}
      try{const sent=call('fetch',url,{method:'POST',body,keepalive:true,credentials:'omit',mode:'no-cors',headers:{'Content-Type':'text/plain;charset=UTF-8'}});
        if(sent&&typeof sent.then==='function')sent.then(null,()=>{});}catch(e){}
    };
    if(!token){plain();return;}
    // The workspace's own token, so the server can name the account; sent as fetch
    // because sendBeacon carries no header. Refused, it goes without it.
    try{
      const sent=call('fetch',url,{method:'POST',body,keepalive:true,credentials:'omit',mode:'cors',
        headers:{'Content-Type':'text/plain;charset=UTF-8',Authorization:'Bearer '+token}});
      if(sent&&typeof sent.then==='function'){sent.then(null,plain);return;}
    }catch(e){}
    plain();
  }
  function flush(){
    try{
      if(timer!==null){call('clearTimeout',timer);timer=null;}
      if(!queue.length)return;
      const url=call('endpoint'),id=anonId(),token=call('token');
      while(queue.length){
        const batch=queue.splice(0,MAX_BATCH);
        if(typeof url==='string'&&url&&id)post(url,JSON.stringify({anon_id:id,events:batch}),typeof token==='string'&&token?token:null);
      }
    }catch(e){queue=[];}
  }
  function journey(event,fields={}){
    try{
      if(quiet()||!JOURNEY_EVENTS.includes(event))return false;
      const f=fields&&typeof fields==='object'?fields:{};
      if(!JOURNEY_SURFACES.includes(f.surface))return false;
      const item={event,surface:f.surface};
      if(JOURNEY_KINDS[event]){if(!JOURNEY_KINDS[event].includes(f.kind))return false;item.kind=f.kind;}
      if(event==='failed')item.code=failureCode(f.code);
      if(typeof f.project==='string'&&UUID.test(f.project.toLowerCase()))item.project=f.project.toLowerCase();
      const url=call('endpoint');
      if(typeof url!=='string'||!url)return false;
      const key=JSON.stringify(item);
      if(ONCE.has(event)){if(once.has(event+'|'+item.surface))return false;once.add(event+'|'+item.surface);}
      if((same.get(key)||0)>=SAME_PER_LOAD||count>=PER_LOAD)return false;
      same.set(key,(same.get(key)||0)+1);count++;
      queue.push(item);
      if(queue.length>=MAX_BATCH)flush();
      else if(timer===null)timer=call('setTimeout',flush,BATCH_MS)??null;
      return true;
    }catch(e){return false;}
  }
  call('onHide',flush);
  return {journey,flush,pending:()=>queue.map(item=>({...item})),anonId};
}

// An open closed at once, a tab opened behind another or a link's preview is not a visit.
export function watchVisit({page,send,setTimeout,clearTimeout}){
  let timer=null;
  const check=()=>{
    const seen=page.visibilityState==='visible';
    if(seen&&timer===null)timer=setTimeout(()=>{page.removeEventListener('visibilitychange',check);send();},VISIT_MS);
    else if(!seen&&timer!==null){clearTimeout(timer);timer=null;}
  };
  page.addEventListener('visibilitychange',check);
  check();
}

// The browser's own ways, read when used. Only the site's official origin sends, to
// the API origin it calls (boot/api-base.js), never a manual override's.
function browserEnv(){
  if(typeof window==='undefined'||typeof document==='undefined')return null;
  return {
    navigator:typeof navigator!=='undefined'?navigator:null,
    storage:()=>localStorage,
    randomUUID:()=>crypto.randomUUID(),
    randomBytes:n=>crypto.getRandomValues(new Uint8Array(n)),
    now:()=>Date.now(),
    endpoint:()=>{
      const api=window.ACS_API;
      const official=Array.isArray(api?.officialOrigins)?api.officialOrigins:[api?.officialOrigin];
      if(!api||typeof api.url!=='function'||!official.includes(location.origin)||api.source?.()!=='configured')return '';
      return api.url('/v1/events');
    },
    // A token with at least a minute left; a guest has none (boot/engine-guard.js).
    token:()=>{
      const s=window.ACS_AUTH?.loadSession?.();
      return s&&typeof s.access_token==='string'&&Number(s.expires_at)*1000-Date.now()>60000?s.access_token:null;
    },
    beacon:(url,body)=>typeof navigator.sendBeacon==='function'&&navigator.sendBeacon(url,body)===true,
    fetch:(url,init)=>fetch(url,init),
    setTimeout:(fn,ms)=>setTimeout(fn,ms),
    clearTimeout:t=>clearTimeout(t),
    onHide:fn=>{
      addEventListener('pagehide',fn);
      document.addEventListener('visibilitychange',()=>{if(document.visibilityState==='hidden')fn();});
    },
  };
}
let shared=null;
try{const env=browserEnv();shared=env?createJourney(env):null;}catch(e){shared=null;}
if(shared)try{
  watchVisit({page:document,setTimeout:(fn,ms)=>setTimeout(fn,ms),clearTimeout:t=>clearTimeout(t),
    send:()=>journey('visited',{surface:window.ACS_AUTH?.loadSession?.()?'workspace':'visitor'})});
}catch(e){}

export function journey(event,fields){
  try{return shared?shared.journey(event,fields):false;}catch(e){return false;}
}
