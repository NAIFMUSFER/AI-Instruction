'use strict';
// The server's side of «فهمنا من وصفك», for the page's own suites: the reading of a description, the
// list with his answers and changes, and a start that carries them, by the shapes the page and the
// server agreed on. As strict as the server: an unknown field, line, answer or number is refused.
// Every description here is invented.

// ── what the server answers ─────────────────────────────────────────────────
const T={type:'نوع المبنى',site:'الأرض والموقع',building:'المبنى والأدوار',rooms:'الغرف والعناصر',refused:'ما لا تريده',
 wishes:'يصل إلى المصمم كما كتبتَه، ولا نفحصه آليًا',ask:'نحتاج تأكيدك',mentioned:'ذكرتَه ولم نضعه في بند',aside:'قرأناه ولم نعدّه طلبًا'};
const many=(one,two,few,more)=>n=>n===1?one:n===2?two:n<=10?n+' '+few:n+' '+more;
const beds=many('غرفة نوم واحدة','غرفتا نوم','غرف نوم','غرفة نوم');
const HOME='أبغى فيلا من دورين على أرض 20 × 30 م. في الأرضي مجلس رجال وصالة ومطبخين، وفوق 4 غرف نوم ولكل غرفة حمام، وفيها مصعد. بدون قبو. ولا تنسون ركن القهوة.';
// A line: its group, what it says (of its number), his words; count: [now (null: he gave none), least, most]; not: how it reads refused.
const home=()=>({type:'فيلا',lines:[
 {n:1,group:'building',say:many('دور واحد','دوران','أدوار','دورًا'),quote:'دورين',count:[2,1,10]},
 {n:2,group:'site',say:()=>'أرض 20 × 30 م',quote:'أرض 20 × 30 م'},
 {n:3,group:'rooms',say:()=>'مجلس رجال في الدور الأرضي',quote:'مجلس رجال',not:'بلا مجلس رجال'},
 {n:4,group:'rooms',say:()=>'صالة في الدور الأرضي',quote:'وصالة',not:'بلا صالة'},
 {n:5,group:'rooms',say:n=>many('مطبخ','مطبخان','مطابخ','مطبخًا')(n)+' في الدور الأرضي',quote:'ومطبخين',count:[2,1,6]},
 {n:6,group:'rooms',say:n=>beds(n)+' في الدور الأول',quote:'4 غرف نوم',count:[4,1,40],not:'بلا غرف نوم',
  // With one storey only, a room on the first floor can not be: his change of line 1 raises this question.
  against:{n:1,value:1,text:'كتبتَ «4 غرف نوم»، وصحّحت الأدوار إلى دور واحد. أيهما تريد؟',mine:'غرف النوم في الدور الأول',his:'دور واحد'}},
 {n:7,group:'ask',say:()=>'حمام',quote:'ولكل غرفة حمام',ask:{why:'G5',text:'كتبتَ «ولكل غرفة حمام». هل هذا لكل غرفة أم للمبنى كله؟',
  choices:[{code:'room',text:'لكل غرفة'},{code:'building',text:'للمبنى كله'}],then:{room:'حمام لكل غرفة',building:'حمام في المبنى كله'}}},
 {n:8,group:'rooms',say:()=>'مصعد',quote:'وفيها مصعد',not:'بلا مصعد'},
 {n:9,group:'refused',say:()=>'بلا قبو',quote:'بدون قبو',not:'قبو'}],
 mentioned:['ولا تنسون ركن القهوة'],aside:[]});
// The same words with 3 typed in the floors box: ACS wrote its sentence after them, and the two are asked about.
const BOXED=HOME+'\nعدد الأدوار: 3';
const boxed=()=>{const b=home();
 b.lines[0]={...b.lines[0],group:'ask',ask:{why:'G7',text:'كتبتَ «دورين» وكتبتَ «عدد الأدوار: 3». أيهما تريد؟',choices:[{code:'n1',text:'دورين'},{code:'n10',text:'عدد الأدوار: 3'}],then:{n1:'دوران'}}};
 b.lines.push({n:10,group:'ask',pair:1,say:()=>'عدد الأدوار: 3',quote:'عدد الأدوار: 3'});return b;};
// His description with a sentence more: the lines are the same and numbered otherwise. edit: what it says differently.
const MORE=HOME+' والمطبخ قريب من الصالة.';
const again=(by=3,edit=()=>{})=>{
 const b=home();b.lines.forEach(l=>{l.n+=by;if(l.against)l.against={...l.against,n:l.against.n+by};});
 edit(n=>b.lines.find(l=>l.n===n+by));return b;
};
// A building ACS has no name for: the page's own word rule asks «سكني أم منتجع؟», and does not read the area.
const GYM='أبغى نادي رياضي لأهل الحي على أرض 20 × 30 م: صالة أجهزة في الدور الأرضي، وصالة كاراتيه فوقها، وركن عصير. والصالة 7 في 8 على الأقل. مساحة البناء بحدود 300 متر مربع.';
const gym=()=>({type:null,lines:[{n:1,group:'site',say:()=>'أرض 20 × 30 م',quote:'أرض 20 × 30 م'},{n:2,group:'building',say:()=>'مسطح البناء 300 م² تقريبًا',quote:'مساحة البناء بحدود 300 متر مربع'}],
 mentioned:[],aside:[],kinds:[{code:'residential',text:'سكني'},{code:'office',text:'مبنى مكاتب'},{code:'commercial',text:'مبنى تجاري'}]});
// The same with «محلات», and no word of how many.
const shops=()=>{const b=home();b.lines.push({n:10,group:'rooms',say:n=>n===null?'محلات في الدور الأرضي':many('محل','محلان','محلات','محلًا')(n)+' في الدور الأرضي',quote:'محلات',count:[null,1,10000],not:'بلا محلات'});return b;};
// A long description: 41 lines, two questions (one that only his own words answer).
const LONG='أبغى قصرًا من ثلاثة أدوار على أرض 40 × 50 م '+Array.from({length:30},(_,i)=>'وغرفة رقم '+(i+1)+' بنافذة على الحوش').join('، ')+'، بدون مسبح ولا قبو. عرض الشارع 20.';
const long=()=>({type:'فيلا',lines:[
 {n:1,group:'building',say:many('دور واحد','دوران','أدوار','دورًا'),quote:'ثلاثة أدوار',count:[3,1,10]},
 {n:2,group:'site',say:()=>'أرض 40 × 50 م',quote:'أرض 40 × 50 م'},
 {n:3,group:'site',say:()=>'الشارع الرئيسي بعرض 20 م',quote:'عرض الشارع 20',ask:{why:'side',text:'كتبتَ «عرض الشارع 20». من أي جهة الشارع؟',choices:[],then:{}}},
 ...Array.from({length:30},(_,i)=>({n:4+i,group:'rooms',say:()=>'غرفة رقم '+(i+1)+' بنافذة على الحوش',quote:'وغرفة رقم '+(i+1)+' بنافذة على الحوش',not:'بلا غرفة رقم '+(i+1)})),
 {n:34,group:'refused',say:()=>'بلا مسبح',quote:'بدون مسبح',not:'مسبح'},{n:35,group:'refused',say:()=>'بلا قبو',quote:'ولا قبو',not:'قبو'},
 {n:36,group:'ask',say:()=>'مدخل مستقل',quote:'مدخل مستقل للضيوف من الشارع الجنوبي يفتح على مجلس الرجال مباشرة',ask:{why:'understood',text:'كتبتَ «مدخل مستقل للضيوف من الشارع الجنوبي يفتح على مجلس الرجال مباشرة»، وفهمنا: مدخل مستقل. هل هذا صحيح؟',
  choices:[{code:'yes',text:'نعم'},{code:'no',text:'لا'}],then:{yes:'مدخل مستقل'}}},
 {n:37,group:'wishes',say:()=>'واجهة نجدية',quote:'واجهة نجدية'},{n:38,group:'wishes',say:()=>'إضاءة هادئة',quote:'إضاءة هادئة'}],
 mentioned:['وأهم شيء الخصوصية','نبي البيت يشرح الصدر'],aside:['بيتنا الحالي ضيق']});

class Refused extends Error{constructor(code,message,status=400){super(message);Object.assign(this,{code,status});}}
const bad=why=>{throw new Refused('INVALID_PLAN_COMMAND','الطلب يحتوي حقولاً غير مدعومة. '+why);};
// Exactly these fields, no other: the server's checked_command.
const only=(sent,needed,may=[])=>{
 for(const k of Object.keys(sent))if(![...needed,...may].includes(k))bad('unknown field '+k);
 for(const k of needed)if(!(k in sent))bad('missing field '+k);
};
const plain=v=>v&&typeof v==='object'&&!Array.isArray(v);
// The list as it stands with his answers and changes: the one place that applies them.
function listed(book,{answers={},changes={}}={}){
 if(!plain(answers)||!plain(changes)||Object.keys(answers).length>60||Object.keys(changes).length>60)bad('reading');
 const groups=Object.fromEntries(Object.keys(T).map(k=>[k,[]])),questions=[];
 const kind=book.kinds?.find(c=>c.code===answers[0]);      // question 0 is of the building itself
 if(answers[0]!==undefined&&!kind)bad('answer '+answers[0]);
 for(const n of [...Object.keys(answers).filter(n=>n!=='0'),...Object.keys(changes)])if(!book.lines.some(l=>String(l.n)===n))bad('no line '+n);
 if(book.kinds&&!kind)questions.push({n:0,why:'type_unknown',quote:'',text:'لم نعرف نوع المبنى من وصفك. ما أقرب نوع له؟',choices:book.kinds});
 if(book.type||kind)groups.type.push({n:null,text:book.type||kind.text,quote:book.type||''});
 for(const l of book.lines){
  const code=answers[l.n],change=changes[l.n];
  const raised=l.against&&changes[l.against.n]?.value===l.against.value?{why:'G7',text:l.against.text,then:{},
   choices:[{code:'n'+l.n,text:l.against.mine,drops:l.against.his},{code:'n'+l.against.n,text:l.against.his,drops:l.against.mine}]}:null;
  const question=l.ask||raised;
  if(code!==undefined&&!question?.choices.some(c=>c.code===code))bad('answer '+code);
  const can=['drop',...(l.count?['value']:[]),...(l.not?['state']:[])];
  if(change!==undefined){
   if(!plain(change)||Object.keys(change).length!==1)bad('change');
   const [kind]=Object.keys(change);if(!can.includes(kind))bad('change '+kind);
   if(kind==='drop'&&change.drop!==true||kind==='state'&&!['asked','ruled_out'].includes(change.state))bad('change '+kind);
   if(kind==='value'&&!(Number.isInteger(change.value)&&change.value>=l.count[1]&&change.value<=l.count[2]))bad('range');
   if(change.drop)continue;
  }
  // Settled between two lines: the other one is not what he meant.
  if(raised&&code==='n'+l.against.n||book.lines.some(x=>x.against?.n===l.n&&answers[x.n]==='n'+x.n))continue;
  if(l.ask?.why==='G7'&&code&&code!=='n'+l.n||l.pair&&answers[l.pair]==='n'+l.pair)continue;
  if(l.ask&&code==='no')continue;
  const asking=question&&code===undefined;
  if(asking)questions.push({n:l.n,why:question.why,quote:l.quote,text:question.text,choices:question.choices});
  const value=change?.value??l.count?.[0],was=l.group==='refused',ruled=change?.state?change.state==='ruled_out':was;
  const group=l.pair?(answers[l.pair]?'building':'ask'):raised&&asking?'ask':asking?l.group:ruled?'refused':['refused','ask'].includes(l.group)?'rooms':l.group;
  groups[group].push({n:l.n,text:asking&&group==='ask'?l.quote:question?.then[code]||(l.group==='ask'?l.quote:ruled!==was?l.not:l.say(value)),quote:l.quote,
   change:can,...(l.count?{...(value===null?{}:{value}),min:l.count[1],max:l.count[2]}:{}),...(l.not?{state:ruled?'ruled_out':'asked'}:{})});
 }
 for(const q of book.mentioned)groups.mentioned.push({n:null,text:q,quote:q});
 for(const q of book.aside)groups.aside.push({n:null,text:q+' (بيتك الحالي)',quote:q});
 return {facts:Object.entries(groups).filter(([,l])=>l.length).map(([k,lines])=>({title:T[k],lines})),questions:questions.slice(0,3)};
}
// One account's readings, and one job at a time in the project. polls: how many looks a reading takes.
class Reader{
 constructor({polls=1,books={[HOME]:home,[LONG]:long},trial=null}={}){Object.assign(this,{polls,books,trial,jobs:new Map(),running:null,refusals:[],reads:0,answers:0,designs:[],held:false,down:false,fails:null,stale:0,busy:0,types:[]});}
 book(words){const k=Object.keys(this.books).filter(k=>words.startsWith(k)).sort((a,b)=>b.length-a.length)[0];return (this.books[k]||home)();}
 view(job,more={}){
  const v={id:job.id,kind:'read_brief',state:job.state,created_at:job.at,provider_calls:job.state==='SUCCEEDED'?1:0,...more};
  if(job.state==='SUCCEEDED'){const book=this.book(job.brief);Object.assign(v,listed(book),book.closed?{closed:book.closed}:{});}
  if(job.state==='FAILED')Object.assign(v,{error_code:job.error[0],error_message:job.error[1]});
  return {job:v};
 }
 read(sent){
  only(sent,['action','facts','job_id','brief','confirmed','max_provider_calls'],['building_type']);
  if(sent.facts!==true||sent.confirmed!==true||sent.max_provider_calls!==1)bad('read');
  if([...sent.brief.trim()].length<20)throw new Refused('DESCRIPTION_REQUIRED','اكتب وصفًا من 20 إلى 20000 حرف قبل القراءة الذكية.');
  const prior=this.jobs.get(sent.job_id);if(prior)return this.view(prior);
  const same=[...this.jobs.values()].reverse().find(j=>j.state==='SUCCEEDED'&&j.brief===sent.brief);
  if(same)return this.view(same,{reused:true,provider_calls:0});
  if(this.running)throw new Refused('GENERATION_IN_PROGRESS','توجد مهمة جارية لهذا المشروع. تابعها حتى تنتهي.',409);
  const job={id:sent.job_id,brief:sent.brief,state:'RUNNING',at:new Date().toISOString(),looks:0};
  this.jobs.set(job.id,job);this.running=job;this.reads++;return this.view(job);
 }
 look(sent){
  only(sent,['action','job_id']);const job=this.jobs.get(sent.job_id);
  if(job.state==='RUNNING'&&!this.held&&++job.looks>=this.polls){
   this.running=null;job.state=this.fails?'FAILED':'SUCCEEDED';if(this.fails)job.error=this.fails;
  }
  return this.view(job);
 }
 known(reading){
  only(reading,['job_id','answers','changes']);const job=this.jobs.get(reading.job_id);
  if(!job||job.state!=='SUCCEEDED'||this.stale>0){this.stale--;throw new Refused('READING_STALE','تغيّر وصفك بعد قراءته. نقرؤه من جديد قبل التصميم.');}
  return job;
 }
 answer(sent){
  only(sent,['action','reading'],['building_type']);this.answers++;this.types.push('building_type' in sent?sent.building_type:'(stored)');
  if(this.busy>0){this.busy--;throw new Refused('GENERATION_BUSY','الخدمة مشغولة الآن. أعد المحاولة بعد قليل.',503);}
  const job=this.known(sent.reading),book=this.book(job.brief),list=listed(book,sent.reading);
  if(book.shut&&sent.reading.answers[0]===book.shut.code)throw new Refused('TRIAL_TYPE_CLOSED',book.shut.message,409);
  return {ok:true,...list};
 }
 // Answered here, or passed on without the field the back end behind this page does not know.
 before(action,sent){
  if(this.down&&['read_brief','job','answer_reading'].includes(action))throw new Error('no connection');
  try{
   if(action==='read_brief')return {status:200,body:this.read(sent)};
   if(action==='job'&&this.jobs.has(sent.job_id))return {status:200,body:this.look(sent)};
   if(action==='answer_reading')return {status:200,body:this.answer(sent)};
   if(action==='design'){
    only(sent,['action','job_id','brief','expected_head','confirmed'],['requirements','building_type','as_written','typed_lines','reading']);
    if(this.running)throw new Refused('GENERATION_IN_PROGRESS','توجد مهمة جارية لهذا المشروع. تابعها حتى تنتهي.',409);
    if(sent.reading){const job=this.known(sent.reading);if(job.brief!==sent.brief)throw new Refused('READING_STALE','تغيّر وصفك بعد قراءته. نقرؤه من جديد قبل التصميم.');listed(this.book(job.brief),sent.reading);}
    this.designs.push(sent);const {reading,...rest}=sent;return {post:rest};
   }
  }catch(e){
   if(!(e instanceof Refused))throw e;
   if(e.code==='INVALID_PLAN_COMMAND')this.refusals.push(e.message);
   return {status:e.status,body:{error:{code:e.code,message:e.message}}};
  }
  return null;
 }
 change(action,answer){
  if(action!=='state'||!answer||answer.error)return null;
  const run=this.running;
  return {...answer,reading_facts:true,...this.trial,...(run?{running_job:{id:run.id,design:false,kind:'read_brief',created_at:run.at,brief:run.brief}}:{})};
 }
}
module.exports={HOME,LONG,BOXED,MORE,GYM,gym,boxed,again,shops,Reader,Refused,listed,home,long};
