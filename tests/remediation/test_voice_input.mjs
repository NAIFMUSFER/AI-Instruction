// Speaking instead of typing (launch goal «الكلام», 2026-12-09): ui/voice-input.mjs.
// The pure rules here; tests/remediation/test_connected_workspace_browser.cjs presses the
// button in the shipped workspace with a stand-in recognition.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {VOICE_LANG,VOICE_WORDS,STOP_GRACE_MS,QUIET_MS,MAX_LISTEN_MS,androidEngine,appendSpoken,appleEngine,attachVoiceInput,homeScreenApp,recognitionOf,speechService,voiceError,voicePrivacy} from '../../public/app/ui/voice-input.mjs';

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
  assert.equal(voiceError('not-allowed'),VOICE_WORDS.denied);
  // specialist review: a busy microphone and voice typing that is off here are told apart
  assert.equal(voiceError('audio-capture'),VOICE_WORDS.busy);
  assert.equal(voiceError('service-not-allowed'),VOICE_WORDS.unavailable);
  for(const code of ['no-speech','aborted'])assert.equal(voiceError(code),VOICE_WORDS.nothing);
  assert.equal(voiceError('network'),VOICE_WORDS.offline);
  assert.equal(voiceError('language-not-supported'),VOICE_WORDS.failed);
  for(const words of [VOICE_WORDS.denied,VOICE_WORDS.unavailable,VOICE_WORDS.nothing,VOICE_WORDS.offline,VOICE_WORDS.failed])assert.match(words,/لوحة المفاتيح/);
  assert.match(VOICE_WORDS.busy,/مكالمة أو تطبيق آخر/);
});
chk('the module sends nothing: no request of its own',()=>{
  const src=fs.readFileSync(path.join(ROOT,'public/app/ui/voice-input.mjs'),'utf8');
  for(const call of ['fetch(','XMLHttpRequest','sendBeacon','WebSocket','innerHTML'])assert.ok(!src.includes(call),call);
});
chk('the note names the service this browser sends the voice to',()=>{
  assert.equal(speechService({navigator:{vendor:'Apple Computer, Inc.',userAgent:'Mozilla/5.0 (iPhone) Safari'}}),'Apple');
  assert.equal(speechService({navigator:{vendor:'Google Inc.',userAgent:'Mozilla/5.0 Chrome/131.0 Safari/537.36 Edg/131.0'}}),'Microsoft');
  assert.equal(speechService({navigator:{vendor:'Google Inc.',userAgent:'Mozilla/5.0 Chrome/131.0 Safari/537.36'}}),'Google');
  assert.equal(voicePrivacy('Google'),'يحوّل متصفحك صوتك إلى نص عبر خدمة Google، ولا يصلنا صوتك.');
  // the instruction alone while listening; the one-phrase note names the button to press again
  assert.doesNotMatch(VOICE_WORDS.listening,/Google|Apple/);
  assert.match(VOICE_WORDS.listeningOne,/اضغط «تكلّم بدل الكتابة» من جديد/);
});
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
function page({vendor='Google Inc.',standalone=false,coarse=true,userAgent='Mozilla/5.0 (X11; Linux x86_64) Chrome/131.0 Safari/537.36',maxlength=null}={}){
 const listeners={};
 const el=tag=>{const e={tag,dataset:{},attrs:{},hidden:false,textContent:'',children:[],next:[],
  classList:{set:new Set(),add(c){this.set.add(c);},remove(c){this.set.delete(c);},contains(c){return this.set.has(c);}},
  setAttribute(k,v){this.attrs[k]=String(v);},getAttribute(k){return k in this.attrs?this.attrs[k]:null;},
  append(...c){this.children.push(...c);},after(n){this.next.push(n);},ownerDocument:null,handlers:{},
  addEventListener(t,f){(this.handlers[t]=this.handlers[t]||[]).push(f);},dispatchEvent(ev){(this.handlers[ev.type]||[]).forEach(f=>f(ev));return true;},
  click(){this.dispatchEvent({type:'click'});},focus(){this.focused=true;}};return e;};
 const doc={visibilityState:'visible',createElement:el,addEventListener(t,f){(listeners[t]=listeners[t]||[]).push(f);},
  hide(){this.visibilityState='hidden';(listeners.visibilitychange||[]).forEach(f=>f());}};
 const box=el('textarea');box.id='descText';box.value='';box.ownerDocument=doc;if(maxlength)box.setAttribute('maxlength',maxlength);
 let now=0,seq=0;const timers=new Map();
 const clock={setTimeout(fn,ms){timers.set(++seq,{at:now+ms,fn});return seq;},clearTimeout(id){timers.delete(id);},
  tick(ms){const end=now+ms;for(;;){let next=null;for(const [id,t] of timers)if(t.at<=end&&(!next||t.at<next[1].at))next=[id,t];if(!next)break;timers.delete(next[0]);now=next[1].at;next[1].fn();}now=end;}};
 const made=[];
 class Engine{constructor(){made.push(this);this.calls=[];}start(){this.calls.push('start');}stop(){this.calls.push('stop');}abort(){this.calls.push('abort');}
  // like a real engine, every event carries the whole list: the finished phrases, then the one being said
  hear(text,final){this.done=this.done||[];const r=[{transcript:text}];r.isFinal=final;const results=[...this.done,r];if(final)this.done.push(r);this.onresult?.({results});}
  end(){this.onend?.();}}
 const env={webkitSpeechRecognition:Engine,navigator:{vendor,standalone,userAgent},
  matchMedia:q=>({matches:q==='(pointer: coarse)'?coarse:q==='(display-mode: standalone)'?standalone:false}),
  setTimeout:(f,ms)=>clock.setTimeout(f,ms),clearTimeout:id=>clock.clearTimeout(id)};
 const ui=attachVoiceInput(box,{env});
 const label=()=>ui.button.children[1].textContent;
 return {box,doc,clock,made,ui,env,label,state:()=>ui.button.dataset.state,note:()=>ui.note.textContent,
  type(text){box.value=text;box.dispatchEvent({type:'input'});}};
}
chk('Apple\'s engine is told apart, and the iPhone home-screen app',()=>{
 assert.equal(appleEngine({navigator:{vendor:'Apple Computer, Inc.'}}),true);
 assert.equal(appleEngine({navigator:{vendor:'Google Inc.'}}),false);
 assert.equal(appleEngine({}),false);
 const touch=q=>({matches:q==='(pointer: coarse)'});
 assert.equal(homeScreenApp({navigator:{vendor:'Apple Computer, Inc.',standalone:true},matchMedia:touch}),true);
 // a Mac's «Add to Dock» app is no phone: it keeps the button
 assert.equal(homeScreenApp({navigator:{vendor:'Apple Computer, Inc.',standalone:false},matchMedia:q=>({matches:q==='(display-mode: standalone)'})}),false);
 assert.equal(androidEngine({navigator:{vendor:'Google Inc.',userAgent:'Mozilla/5.0 (Linux; Android 14; Pixel 8) Chrome/131.0 Mobile'}}),true);
 assert.equal(androidEngine({navigator:{vendor:'Google Inc.',userAgent:'Mozilla/5.0 (X11; Linux x86_64) Chrome/131.0'}}),false);
 assert.equal(homeScreenApp({navigator:{vendor:'Apple Computer, Inc.',standalone:false},matchMedia:()=>({matches:false})}),false);
 assert.equal(homeScreenApp({navigator:{vendor:'Google Inc.'},matchMedia:()=>({matches:true})}),false);
});
chk('«إيقاف الاستماع» brings the button back even when the engine never ends',()=>{
 const p=page();
 assert.equal(p.note(),voicePrivacy('Google'),'before the first press the note says where the voice goes');
 assert.equal(p.ui.button.getAttribute('aria-pressed'),null,'the label says the state; no aria-pressed beside it');
 p.ui.button.click();
 assert.equal(p.state(),'listening');assert.equal(p.label(),VOICE_WORDS.stop);
 assert.equal(p.note(),VOICE_WORDS.listening);
 const r=p.made[0];
 assert.equal(r.continuous,true);assert.equal(r.interimResults,true);assert.equal(r.lang,'ar-SA');
 p.ui.button.click(); // the engine hangs: no end comes
 assert.deepEqual(r.calls,['start','stop']);
 assert.equal(p.state(),'stopping','the press shows at once');assert.equal(p.label(),VOICE_WORDS.stopping);
 assert.equal(p.ui.button.classList.contains('is-listening'),false);
 p.clock.tick(STOP_GRACE_MS-1);assert.equal(p.state(),'stopping','it waits a moment for the engine');
 p.clock.tick(1);
 assert.equal(p.state(),'idle');assert.equal(p.label(),VOICE_WORDS.start);
 assert.ok(r.calls.includes('abort'),'the engine is told to drop the microphone');
 assert.equal(p.note(),VOICE_WORDS.nothing);
 // what the engine sends afterwards is ignored, and the button works again
 r.hear('متأخر',true);r.end();
 assert.equal(p.box.value,'');
 p.ui.button.click();assert.equal(p.made.length,2);assert.equal(p.state(),'listening');
});
chk('a second press while stopping closes at once, and the finished words stay',()=>{
 const p=page();p.box.value='أرض ٢٠ × ٣٠';
 p.ui.button.click();const r=p.made[0];
 r.hear('وأربع غرف نوم',true);r.hear('ومجلس',false);
 assert.equal(p.box.value,'أرض ٢٠ × ٣٠ وأربع غرف نوم ومجلس','what is heard shows as it is said');
 p.ui.button.click();p.ui.button.click();
 assert.equal(p.state(),'idle');
 assert.equal(p.box.value,'أرض ٢٠ × ٣٠ وأربع غرف نوم ومجلس','the page closed it: the words seen in the box stay');
 assert.equal(p.note(),VOICE_WORDS.added);
});
chk('an engine that ends by itself is followed as before',()=>{
 const p=page();p.ui.button.click();const r=p.made[0];
 r.hear('فيلا من دورين',true);r.end();
 assert.equal(p.state(),'idle');assert.equal(p.box.value,'فيلا من دورين');assert.equal(p.note(),VOICE_WORDS.added);
 assert.equal(p.box.focused,undefined,'the focus stays where the owner pressed');
 // an error closes the listening at once, even when the engine sends no end
 const q=page();q.ui.button.click();q.made[0].onerror({error:'not-allowed'});
 assert.equal(q.note(),VOICE_WORDS.denied);assert.equal(q.state(),'idle');
 const b=page();b.ui.button.click();b.made[0].onerror({error:'audio-capture'});
 assert.equal(b.note(),VOICE_WORDS.busy);assert.equal(b.state(),'idle');
});
chk('stopped by the owner, an engine that ends without finishing its phrase keeps the words seen',()=>{
 // live check of #392 on desktop Edge: the half-heard words shown in the box went when the engine ended
 const p=page();p.ui.button.click();const r=p.made[0];
 r.hear('فيلا من دورين',true);r.hear('على أرض ٢٠ في ٣٠',false);
 assert.equal(p.box.value,'فيلا من دورين على أرض ٢٠ في ٣٠');
 p.ui.button.click();assert.equal(p.state(),'stopping');
 r.end(); // the engine ends at once, with no final result for the last words
 assert.equal(p.state(),'idle');
 assert.equal(p.box.value,'فيلا من دورين على أرض ٢٠ في ٣٠','the words seen in the box stay');
 assert.equal(p.note(),VOICE_WORDS.added);
 // the same with Esc, and with only half-heard words
 const e=page();e.ui.button.click();e.made[0].hear('مجلس',false);
 e.ui.button.dispatchEvent({type:'keydown',key:'Escape',preventDefault(){}});e.made[0].end();
 assert.equal(e.box.value,'مجلس');assert.equal(e.note(),VOICE_WORDS.added);
 // not asked to stop: an engine that ends by itself is followed (its unfinished words go)
 const q=page();q.ui.button.click();q.made[0].hear('غرفة',true);q.made[0].hear('نوم',false);q.made[0].end();
 assert.equal(q.box.value,'غرفة');
});
chk('a silent, stuck engine is closed after a quiet spell, and any listening after a minute',()=>{
 const p=page();p.ui.button.click();
 p.clock.tick(QUIET_MS+STOP_GRACE_MS);
 assert.equal(p.state(),'idle');assert.equal(p.note(),VOICE_WORDS.nothing);
 const q=page();q.ui.button.click();const r=q.made[0];
 for(let t=0;t<MAX_LISTEN_MS;t+=5000){r.hear('كلام',false);q.clock.tick(5000);}
 q.clock.tick(STOP_GRACE_MS);
 assert.equal(q.state(),'idle','a minute at most');assert.equal(q.box.value,'كلام','the words in the box stay');
});
chk('leaving the page closes the listening',()=>{
 const p=page();p.ui.button.click();p.made[0].hear('مطبخ',true);
 p.doc.hide();
 assert.equal(p.state(),'idle');assert.equal(p.box.value,'مطبخ');
});
chk('on Apple\'s engine one phrase is heard per press, and the page closes it as soon as it is heard',()=>{
 const p=page({vendor:'Apple Computer, Inc.',userAgent:'Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) Safari'});
 assert.equal(p.note(),voicePrivacy('Apple'));
 p.ui.button.click();const r=p.made[0];
 assert.equal(r.continuous,false);assert.equal(r.interimResults,true,'the words show as they are said');
 assert.equal(p.note(),VOICE_WORDS.listeningOne);
 r.hear('غرفة سائق',false);assert.equal(p.box.value,'غرفة سائق');
 r.hear('غرفة سائق بدورة مياه',true);
 assert.deepEqual(r.calls,['start','abort'],'heard: closed here, without waiting for the engine');
 assert.equal(p.state(),'idle');assert.equal(p.box.value,'غرفة سائق بدورة مياه');assert.equal(p.note(),VOICE_WORDS.addedOne);
 p.ui.button.click();assert.equal(p.made.length,2,'the next press hears the next phrase');
});
chk('Android Chrome hears one phrase per press too (its continuous mode repeats phrases)',()=>{
 const p=page({userAgent:'Mozilla/5.0 (Linux; Android 14; Pixel 8) Chrome/131.0 Mobile Safari/537.36'});
 p.ui.button.click();const r=p.made[0];
 assert.equal(r.continuous,false);assert.equal(p.note(),VOICE_WORDS.listeningOne);
 r.hear('مجلس رجال',true);
 assert.equal(p.state(),'idle');assert.equal(p.box.value,'مجلس رجال');assert.equal(p.note(),VOICE_WORDS.addedOne);
});
chk('what the owner or the page writes while listening is never overwritten',()=>{
 const p=page();p.ui.button.click();const r=p.made[0];
 r.hear('مطبخ',true);assert.equal(p.box.value,'مطبخ');
 p.type('مطبخ ومجلس كبير'); // the owner types a correction
 assert.equal(p.state(),'idle','typing ends the listening');
 assert.equal(p.box.value,'مطبخ ومجلس كبير');assert.equal(p.note(),VOICE_WORDS.kept);
 r.hear('مطبخ وصالة',true);r.end();assert.equal(p.box.value,'مطبخ ومجلس كبير','late words are ignored');
 const q=page();q.ui.button.click();
 q.box.value='الغرفة: المجلس'; // the page fills the box (no input event)
 q.made[0].hear('كلام',true);
 assert.equal(q.box.value,'الغرفة: المجلس');assert.equal(q.state(),'idle');assert.equal(q.note(),VOICE_WORDS.kept);
});
chk('a slow last phrase, a full box and the Esc key',()=>{
 const p=page();p.ui.button.click();p.made[0].hear('غرفة',false);
 p.ui.button.click();p.clock.tick(STOP_GRACE_MS);
 assert.equal(p.box.value,'غرفة','closed by the page: the word seen is kept');assert.equal(p.note(),VOICE_WORDS.added);
 const f=page({maxlength:'5'});f.box.value='١٢٣٤٥';f.ui.button.click();f.made[0].hear('كلام',true);f.made[0].end();
 assert.equal(f.box.value,'١٢٣٤٥');assert.equal(f.note(),VOICE_WORDS.full,'nothing was added, and it says so');
 const e=page();e.ui.button.click();e.ui.button.dispatchEvent({type:'keydown',key:'Escape',preventDefault(){}});
 assert.equal(e.state(),'stopping');
});
chk('the iPhone home-screen app gets the keyboard hint, not a button that may hang',()=>{
 const p=page({vendor:'Apple Computer, Inc.',standalone:true});
 assert.equal(p.ui.button,null);assert.equal(p.ui.supported,false);
 assert.equal(p.ui.note.textContent,VOICE_WORDS.keyboard);assert.equal(p.ui.note.hidden,false);
 const s=page({vendor:'Apple Computer, Inc.',standalone:false});
 assert.ok(s.ui.button,'Safari itself keeps the button');
});
console.log('test_voice_input: '+checks+' checks passed');
