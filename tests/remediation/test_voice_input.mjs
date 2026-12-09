// Speaking instead of typing (launch goal «الكلام», 2026-12-09): ui/voice-input.mjs.
// The pure rules here; tests/remediation/test_connected_workspace_browser.cjs presses the
// button in the shipped workspace with a stand-in recognition.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {VOICE_LANG,VOICE_WORDS,STOP_GRACE_MS,QUIET_MS,MAX_LISTEN_MS,appendSpoken,appleEngine,attachVoiceInput,homeScreenApp,recognitionOf,voiceError} from '../../public/app/ui/voice-input.mjs';

const ROOT=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../..');
let checks=0;const chk=(name,fn)=>{fn();checks++;};

chk('Saudi Arabic by default',()=>assert.equal(VOICE_LANG,'ar-SA'));
chk('the browser recognition is found under either name',()=>{
  const A=function(){},B=function(){};
  assert.equal(recognitionOf({SpeechRecognition:A,webkitSpeechRecognition:B}),A);
  assert.equal(recognitionOf({webkitSpeechRecognition:B}),B);
  assert.equal(recognitionOf({}),null);
  assert.equal(recognitionOf(null),null);
});
chk('spoken words join what is written with one space',()=>{
  assert.equal(appendSpoken('','فيلا من دورين'),'فيلا من دورين');
  assert.equal(appendSpoken('   ','  فيلا   من دورين '),'فيلا من دورين');
  assert.equal(appendSpoken('أرض ٢٠ × ٣٠','وأربع غرف نوم'),'أرض ٢٠ × ٣٠ وأربع غرف نوم');
  assert.equal(appendSpoken('أرض ٢٠ × ٣٠   ','مجلس'),'أرض ٢٠ × ٣٠ مجلس');
  assert.equal(appendSpoken('سطر أول\n','سطر ثانٍ'),'سطر أول\nسطر ثانٍ');
  assert.equal(appendSpoken('كما هو',''),'كما هو');
  assert.equal(appendSpoken('كما هو','   '),'كما هو');
});
chk('each failure is said in plain words, with the keyboard as the way on',()=>{
  for(const code of ['not-allowed','service-not-allowed','audio-capture'])assert.equal(voiceError(code),VOICE_WORDS.denied);
  for(const code of ['no-speech','aborted'])assert.equal(voiceError(code),VOICE_WORDS.nothing);
  assert.equal(voiceError('network'),VOICE_WORDS.offline);
  assert.equal(voiceError('language-not-supported'),VOICE_WORDS.failed);
  for(const words of [VOICE_WORDS.denied,VOICE_WORDS.offline,VOICE_WORDS.failed])assert.match(words,/لوحة المفاتيح/);
});
chk('the module sends nothing: no request of its own',()=>{
  const src=fs.readFileSync(path.join(ROOT,'public/app/ui/voice-input.mjs'),'utf8');
  for(const call of ['fetch(','XMLHttpRequest','sendBeacon','WebSocket','innerHTML'])assert.ok(!src.includes(call),call);
});
chk('the listening note says who turns the voice into text',()=>assert.match(VOICE_WORDS.listening,/Google أو Apple/));
chk('the site allows the microphone to itself only',()=>{
  const toml=fs.readFileSync(path.join(ROOT,'netlify.toml'),'utf8');
  const policy=/Permissions-Policy\s*=\s*"([^"]+)"/.exec(toml)[1];
  assert.match(policy,/(?:^|,\s*)microphone=\(self\)(?:,|$)/);
  assert.match(policy,/geolocation=\(\)/);
});
chk('the workspace offers it in the description and in the written edit',()=>{
  const ws=fs.readFileSync(path.join(ROOT,'public/app/ui/connected-workspace.mjs'),'utf8');
  assert.match(ws,/import \{attachVoiceInput\} from '\.\/voice-input\.mjs';/);
  assert.ok(ws.includes("attachVoiceInput($('cwBrief'),{after:$('cwBriefCount')});attachVoiceInput($('cwChat'));"));
});

// --- Owner's iPhone, 2026-12-09: «إيقاف الاستماع» did nothing and the button stayed stuck. ---
// A small stand-in page (the elements the module touches), a clock moved by hand, and an engine
// that, like Apple's when it hangs, sends no result, no error and no end unless told to.
function page({vendor='Google Inc.',standalone=false,coarse=true}={}){
 const listeners={};
 const el=tag=>{const e={tag,dataset:{},attrs:{},hidden:false,textContent:'',children:[],next:[],
  classList:{set:new Set(),add(c){this.set.add(c);},remove(c){this.set.delete(c);},contains(c){return this.set.has(c);}},
  setAttribute(k,v){this.attrs[k]=String(v);},getAttribute(k){return k in this.attrs?this.attrs[k]:null;},
  append(...c){this.children.push(...c);},after(n){this.next.push(n);},ownerDocument:null,handlers:{},
  addEventListener(t,f){(this.handlers[t]=this.handlers[t]||[]).push(f);},dispatchEvent(ev){(this.handlers[ev.type]||[]).forEach(f=>f(ev));return true;},
  click(){this.dispatchEvent({type:'click'});},focus(){this.focused=true;}};return e;};
 const doc={visibilityState:'visible',createElement:el,addEventListener(t,f){(listeners[t]=listeners[t]||[]).push(f);},
  hide(){this.visibilityState='hidden';(listeners.visibilitychange||[]).forEach(f=>f());}};
 const box=el('textarea');box.id='descText';box.value='';box.ownerDocument=doc;
 let now=0,seq=0;const timers=new Map();
 const clock={setTimeout(fn,ms){timers.set(++seq,{at:now+ms,fn});return seq;},clearTimeout(id){timers.delete(id);},
  tick(ms){const end=now+ms;for(;;){let next=null;for(const [id,t] of timers)if(t.at<=end&&(!next||t.at<next[1].at))next=[id,t];if(!next)break;timers.delete(next[0]);now=next[1].at;next[1].fn();}now=end;}};
 const made=[];
 class Engine{constructor(){made.push(this);this.calls=[];}start(){this.calls.push('start');}stop(){this.calls.push('stop');}abort(){this.calls.push('abort');}
  // like a real engine, every event carries the whole list: the finished phrases, then the one being said
  hear(text,final){this.done=this.done||[];const r=[{transcript:text}];r.isFinal=final;const results=[...this.done,r];if(final)this.done.push(r);this.onresult?.({results});}
  end(){this.onend?.();}}
 const env={webkitSpeechRecognition:Engine,navigator:{vendor,standalone},
  matchMedia:q=>({matches:q==='(pointer: coarse)'?coarse:q==='(display-mode: standalone)'?standalone:false}),
  setTimeout:(f,ms)=>clock.setTimeout(f,ms),clearTimeout:id=>clock.clearTimeout(id)};
 const ui=attachVoiceInput(box,{env});
 const label=()=>ui.button.children[1].textContent;
 return {box,doc,clock,made,ui,env,label,pressed:()=>ui.button.getAttribute('aria-pressed'),note:()=>ui.note.textContent};
}
chk('Apple\'s engine is told apart, and the iPhone home-screen app',()=>{
 assert.equal(appleEngine({navigator:{vendor:'Apple Computer, Inc.'}}),true);
 assert.equal(appleEngine({navigator:{vendor:'Google Inc.'}}),false);
 assert.equal(appleEngine({}),false);
 assert.equal(homeScreenApp({navigator:{vendor:'Apple Computer, Inc.',standalone:true}}),true);
 assert.equal(homeScreenApp({navigator:{vendor:'Apple Computer, Inc.',standalone:false},matchMedia:()=>({matches:false})}),false);
 assert.equal(homeScreenApp({navigator:{vendor:'Google Inc.'},matchMedia:()=>({matches:true})}),false);
});
chk('«إيقاف الاستماع» brings the button back even when the engine never ends',()=>{
 const p=page();
 p.ui.button.click();
 assert.equal(p.pressed(),'true');assert.equal(p.label(),VOICE_WORDS.stop);
 const r=p.made[0];
 assert.equal(r.continuous,true);assert.equal(r.interimResults,true);assert.equal(r.lang,'ar-SA');
 p.ui.button.click(); // the engine hangs: no end comes
 assert.deepEqual(r.calls,['start','stop']);
 p.clock.tick(STOP_GRACE_MS-1);assert.equal(p.pressed(),'true','it waits a moment for the engine');
 p.clock.tick(1);
 assert.equal(p.pressed(),'false');assert.equal(p.label(),VOICE_WORDS.start);
 assert.ok(r.calls.includes('abort'),'the engine is told to drop the microphone');
 assert.equal(p.note(),VOICE_WORDS.nothing);
 // what the engine sends afterwards is ignored, and the button works again
 r.hear('متأخر',true);r.end();
 assert.equal(p.box.value,'');
 p.ui.button.click();assert.equal(p.made.length,2);assert.equal(p.pressed(),'true');
});
chk('a second press while stopping closes at once, and the finished words stay',()=>{
 const p=page();p.box.value='أرض ٢٠ × ٣٠';
 p.ui.button.click();const r=p.made[0];
 r.hear('وأربع غرف نوم',true);r.hear('ومجلس',false);
 assert.equal(p.box.value,'أرض ٢٠ × ٣٠ وأربع غرف نوم ومجلس','what is heard shows as it is said');
 p.ui.button.click();p.ui.button.click();
 assert.equal(p.pressed(),'false');
 assert.equal(p.box.value,'أرض ٢٠ × ٣٠ وأربع غرف نوم','the half-heard word is dropped, the finished phrase stays');
 assert.equal(p.note(),VOICE_WORDS.added);
});
chk('an engine that ends by itself is followed as before',()=>{
 const p=page();p.ui.button.click();const r=p.made[0];
 r.hear('فيلا من دورين',true);r.end();
 assert.equal(p.pressed(),'false');assert.equal(p.box.value,'فيلا من دورين');assert.equal(p.note(),VOICE_WORDS.added);
 assert.equal(p.box.focused,true);
 const q=page();q.ui.button.click();q.made[0].onerror({error:'not-allowed'});q.made[0].end();
 assert.equal(q.note(),VOICE_WORDS.denied);assert.equal(q.pressed(),'false');
});
chk('a silent, stuck engine is closed after a quiet spell, and any listening after a minute',()=>{
 const p=page();p.ui.button.click();
 p.clock.tick(QUIET_MS+STOP_GRACE_MS);
 assert.equal(p.pressed(),'false');assert.equal(p.note(),VOICE_WORDS.nothing);
 const q=page();q.ui.button.click();const r=q.made[0];
 for(let t=0;t<MAX_LISTEN_MS;t+=5000){r.hear('كلام',false);q.clock.tick(5000);}
 q.clock.tick(STOP_GRACE_MS);
 assert.equal(q.pressed(),'false','a minute at most');
});
chk('leaving the page closes the listening',()=>{
 const p=page();p.ui.button.click();p.made[0].hear('مطبخ',true);
 p.doc.hide();
 assert.equal(p.pressed(),'false');assert.equal(p.box.value,'مطبخ');
});
chk('on Apple\'s engine one phrase is heard per press, and the page closes it if the engine does not',()=>{
 const p=page({vendor:'Apple Computer, Inc.'});
 p.ui.button.click();const r=p.made[0];
 assert.equal(r.continuous,false);assert.equal(r.interimResults,false);
 assert.equal(p.note(),VOICE_WORDS.listeningOne);
 r.hear('غرفة سائق بدورة مياه',true);
 assert.deepEqual(r.calls,['start','stop'],'heard: the listening is ended');
 p.clock.tick(STOP_GRACE_MS);
 assert.equal(p.pressed(),'false');assert.equal(p.box.value,'غرفة سائق بدورة مياه');assert.equal(p.note(),VOICE_WORDS.added);
 assert.match(VOICE_WORDS.listeningOne,/Apple/);
});
chk('the iPhone home-screen app gets the keyboard hint, not a button that may hang',()=>{
 const p=page({vendor:'Apple Computer, Inc.',standalone:true});
 assert.equal(p.ui.button,null);assert.equal(p.ui.supported,false);
 assert.equal(p.ui.note.textContent,VOICE_WORDS.keyboard);assert.equal(p.ui.note.hidden,false);
 const s=page({vendor:'Apple Computer, Inc.',standalone:false});
 assert.ok(s.ui.button,'Safari itself keeps the button');
});
console.log('test_voice_input: '+checks+' checks passed');
