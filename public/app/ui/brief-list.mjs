// «فهمنا من وصفك»: what ACS read in his words, said back to him before a full design starts
// (#cwPaidConfirm). He sees it, corrects a line in place, answers up to three questions or leaves
// them, and starts. Fetched by ui/design-start.mjs only where the server reads descriptions
// (``reading_facts`` of the workspace state).
//
// The server alone applies what he changes (``answer_reading``): the page keeps his answers and
// changes, sends them, and shows the list that comes back. Nothing here writes a fact.
import {refusedByServer,transientPoll} from './design-status.mjs';

export const TEXT={
  waiting:'نقرأ وصفك الآن…',
  waitingLead:'بعدها نعرض عليك ما فهمناه، فتصحّح ما تريد ثم تبدأ.',
  waitingSent:'نرسل وصفك إلى خدمة ذكاء اصطناعي خارجية لنقرأه. لم يبدأ التصميم بعد.',
  waitingOther:'تعمل الآن قراءة بدأتها قبل هذه. ننتظرها، ثم نعرض عليك ما فهمناه من وصفك الحالي.',
  lost:'انقطع الاتصال. نعيد المحاولة تلقائيًا، ووصفك محفوظ في هذه الصفحة.',
  stop:'أوقف الانتظار وارجع إلى وصفي',
  stopped:'أوقفت الانتظار ولم يبدأ التصميم. وصفك كما هو، وإن ضغطت «صمّم المشروع بالكامل» من جديد أكملنا القراءة نفسها.',
  title:'فهمنا من وصفك',
  lead:'صحّح ما لا يطابق قصدك، ثم ابدأ.',
  compared:'نقارن التصميم بما يمكن قياسه من هذه البنود، ونعرض عليك كل فرق قبل الاعتماد.',
  nothing:'لم نجد في وصفك بندًا نضعه في هذه القائمة. يصل وصفك كله إلى المصمم كما كتبته.',
  start:'ابدأ التصميم الكامل',
  later:'ليس الآن',
  notStarted:'لم يبدأ التصميم. وصفك وما غيّرته في القائمة محفوظان في هذه الصفحة.',
  toTypes:'لم يبدأ التصميم. اختر نوع المبنى، ثم اضغط «صمّم المشروع بالكامل» من جديد. وصفك وما غيّرته محفوظان.',
  kept:'لم يبدأ التصميم. وصفك كما هو.',
  questionsNote:'يمكنك البدء دون إجابة.',
  leave:'اتركه للمصمم',
  leftNote:'يقرؤه المصمم في وصفك ويقرره.',
  leftSaid:'تركت السؤال.',
  complete:'أكمل وصفي',
  clashes:'خانات تخالف وصفك',
  clashesNote:'عدّل وصفك أو الخانة إن أردت.',
  clashesHeld:'إن بدأت الآن نأخذ بما كتبته في الخانات: ',
  leftHeld:'إن تركته نأخذ بما كتبته في الخانات: ',
  clashesOpen:'إن بدأت الآن يحسمه المصمم ويكتب لك ما أخذ به في افتراضات التصميم.',
  edit:'أعدّل وصفي',
  change:'غيّر',
  wrong:'ليس صحيحًا',
  write:'اكتب الصحيح في وصفك',
  writeType:'اختر النوع الصحيح فوق وصفك',
  otherType:'نوع آخر، أختاره فوق وصفي',
  shut:'أغلق',
  less:'أنقص واحدًا',
  more:'زد واحدًا',
  done:'تم',
  refuse:'لا أريده',
  want:'أريده',
  drop:'لم أقصد هذا',
  undo:'أعده كما كان',
  raised:'تغييرك هذا يحتاج جوابًا منك.',
  toQuestion:'أجب عنه',
  mentionedNote:'تصل إلى المصمم كما كتبتها.',
  askNote:'إن تركتها يقرؤها المصمم في وصفك ويقررها.',
  asideNote:'تبقى في وصفك الذي يصل إلى المصمم.',
  fold:'اعرض أقل',
  asked:'قرأ الذكاء الاصطناعي وصفك مرة واحدة. لم يبدأ التصميم بعد.',
  failed:'تعذّرت قراءة وصفك آليًا الآن',
  failedNext:'يصل وصفك كله إلى المصمم كما كتبته. ابدأ به الآن، أو أعد المحاولة.',
  asWritten:'ابدأ بوصفي كما كتبته',
  retry:'أعد المحاولة',
  lostWhy:'انقطع الاتصال قبل وصول الرد.',
  lateWhy:'تأخر الرد كثيرًا.',
  emptyWhy:'وصل رد لا يمكن الاعتماد عليه.',
  staleWhy:'تكرر اختلاف القراءة عن وصفك الحالي.',
  stale:'تغيّر وصفك بعد قراءته. نقرؤه من جديد قبل التصميم.',
  reread:'قرأنا وصفك من جديد.',
  redo:'قرأنا وصفك من جديد، وبقي ما غيّرته في القائمة كما هو.',
  gone:'تغييرات لم نستطع إبقاءها',
  goneNext:'أعدها في القائمة، أو اكتبها في وصفك.',
  unsent:'تغييرات لا تُرسل إن بدأت الآن',
  unsentNext:'أعد المحاولة، أو اكتبها في وصفك.',
  offline:'لم تتحدّث القائمة بعد، ونعيد المحاولة تلقائيًا. ما غيّرته محفوظ هنا ويُرسل مع التصميم.',
  notTaken:'لم نستطع أخذ هذا التغيير، فأعدنا البند كما كان. اكتب تصحيحك في وصفك إن أردت.',
  tooMany:'وصلت إلى 60 تغييرًا، وهو أقصى ما تتسع له القائمة. اكتب بقية التصحيح في وصفك.',
};

// ── counting, in Arabic ─────────────────────────────────────────────────────
const counted=(n,one,two,few,many)=>n===1?one:n===2?two:n%100>=3&&n%100<=10?n+' '+few:n+' '+many;
const seconds=n=>counted(n,'ثانية واحدة','ثانيتان','ثوانٍ','ثانية');
const minutes=n=>counted(n,'دقيقة','دقيقتان','دقائق','دقيقة');
export function elapsedText(ms){
  const all=Math.max(0,Math.floor(ms/1000)),m=Math.floor(all/60),s=all%60;
  return 'مضى من الوقت: '+(m?minutes(m)+(s?' و'+seconds(s):''):s?seconds(s):'0 ثانية')+'.';
}
export const moreText=n=>'اعرض '+counted(n,'بندًا آخر','بندين آخرين','بنود أخرى','بندًا آخر');
export const questionsText=n=>counted(n,'سؤال واحد قبل أن تبدأ','سؤالان قبل أن تبدأ','أسئلة قبل أن تبدأ','سؤالًا قبل أن تبدأ');
export const readText=(lines,questions)=>'قرأنا وصفك: '+counted(lines,'بند واحد','بندان','بنود','بندًا')
  +(questions?'، و'+counted(questions,'سؤال واحد لك','سؤالان لك','أسئلة لك','سؤالًا لك'):'')+'.';
export const rangeText=(min,max)=>'اكتب عددًا من '+min+' إلى '+max+'.';
// His digits may be Arabic ones: «٥» is 5. null for anything that is no whole number.
export function wholeNumber(text){
  const s=String(text??'').trim().replace(/[٠-٩]/g,d=>'٠١٢٣٤٥٦٧٨٩'.indexOf(d)).replace(/[۰-۹]/g,d=>'۰۱۲۳۴۵۶۷۸۹'.indexOf(d));
  return /^\d{1,6}$/.test(s)?Number(s):null;
}

// ── what the server sends ───────────────────────────────────────────────────
// A description the server reads: from 20 to 20,000 letters (acs_brief_reader.read_command).
export const readable=text=>{const n=[...String(text??'').trim()].length;return n>=20&&n<=20000;};
// The groups that are no plain list of what was read, by the titles of acs_facts.json. The pages go live some minutes
// before the server: a title that is changing is known by both its names.
const KINDS={'نوع المبنى':'type','الأرض والموقع':'site','المبنى والأدوار':'building','الغرف والعناصر':'rooms','ما لا تريده':'refused',
  'يصل إلى المصمم كما كتبتَه، ولا يقيسه ACS':'wishes','يصل إلى المصمم كما كتبتَه، ولا نفحصه آليًا':'wishes','نحتاج تأكيدك':'ask','ذكرتَه ولم نضعه في بند':'mentioned','قرأناه ولم نعدّه طلبًا':'aside'};
export const kindOf=group=>KINDS[group?.title]||'other';
const isText=v=>typeof v==='string'&&v.trim()!=='';
// The list as it can be shown, or null: a reading that can not be read is a failed one.
export function groupsOf(facts){
  if(!Array.isArray(facts))return null;
  return facts.filter(g=>isText(g?.title)&&Array.isArray(g.lines)).map(g=>({title:g.title,lines:g.lines.filter(l=>isText(l?.text))})).filter(g=>g.lines.length);
}
export const questionsOf=list=>(Array.isArray(list)?list:[]).filter(q=>Number.isInteger(q?.n)&&isText(q.text))
  .map(q=>({...q,choices:(Array.isArray(q.choices)?q.choices:[]).filter(c=>isText(c?.code)&&isText(c.text))}));
// What he may do with a line: {drop, state, value: {now, min, max} or null}. now: null where he gave no number («محلات»).
export function changeOf(line){
  const can=Array.isArray(line?.change)&&Number.isInteger(line.n)?line.change:[];
  const count=can.includes('value')&&[line.value??line.min,line.min,line.max].every(Number.isInteger)&&line.min<line.max;
  return {drop:can.includes('drop'),state:can.includes('state'),value:count?{now:line.value??null,min:line.min,max:line.max}:null};
}
// The reason of a failed reading. The server's sentence holds the title and the two ways on as
// well, which stand here as a title and buttons; words that are its own are kept whole.
export function whyText(message){
  if(!isText(message)||!/[\u0600-\u06FF]/.test(message))return '';
  return message.trim().replace(/^تعذّرت قراءة وصفك آليًا الآن:?\s*/,'').replace(/\s*ابدأ بوصف[كي] كما كتبته، أو أعد المحاولة\.?$/,'');
}

// ── the list as he sees it ──────────────────────────────────────────────────
// What he did to a line, said on the line itself, whether the server has answered yet or not.
const didOf=change=>change.drop?'لم تقصده':'value' in change?'صحّحته إلى '+change.value:change.state==='ruled_out'?'قلتَ: لا أريده':'قلتَ: أريده';
const markOf=change=>!change?'':didOf(change)+(change.drop?'، ونبلغ المصمم بذلك':'');
// Is the thing on this line refused now: the server says it on the line, or by the group it stands in.
const refusedNow=(line,group)=>line.state?line.state==='ruled_out':kindOf(group)==='refused';
// The first reading's questions, three at the most, then the ones his own changes raised. The rest of
// what is unsure stays in its group and is never asked one after another. One that a change settled goes.
function askedOf({base,questions=[],answers={},accepted}){
  const still=new Set(questions.map(q=>q.n)),first=base.questions.slice(0,3),unsure=new Set(base.questions.map(q=>q.n));
  for(const g of base.facts)if(kindOf(g)==='ask')for(const l of g.lines)unsure.add(l.n);
  const answered=n=>Object.hasOwn(answers,n)||Object.hasOwn(accepted?.answers||{},n);
  return {first:first.filter(q=>still.has(q.n)||answered(q.n)),raised:questions.filter(q=>!unsure.has(q.n))};
}
// {questions, groups}: the questions, each with his answer; the groups as the server gives them now,
// with a line he dropped still in its place, so he can take it back.
export function listView(mem){
  const {base,facts,questions=[],answers={},changes={},left=new Set(),raised=[],cause=null}=mem;
  const still=new Map(questions.map(q=>[q.n,q])),now=askedOf(mem);
  // A question he raised and answered is no longer open for the server: it stays here with his answer.
  const asked=[...now.first,...now.raised,...raised.filter(q=>!still.has(q.n)&&Object.hasOwn(answers,q.n))]
    .map(q=>({...(still.get(q.n)||q),answer:answers[q.n]??null,left:left.has(q.n)}));
  const opened=now.raised.find(q=>!Object.hasOwn(answers,q.n)&&!left.has(q.n));
  // «أيهما تريد؟» is of two lines, and holds both.
  const onTop=new Set(asked.flatMap(q=>[q.n,...q.choices.map(c=>Number(/^n(\d+)$/.exec(c.code)?.[1]??NaN))])),dropped=n=>changes[n]?.drop===true;
  const groups=facts.map(g=>({title:g.title,kind:kindOf(g),lines:g.lines.map((l,i)=>({...l,key:Number.isInteger(l.n)?String(l.n):g.title+':'+i}))}));
  const shown=new Set(groups.flatMap(g=>g.lines.map(l=>l.key)));
  base.facts.forEach((g,at)=>g.lines.forEach((l,i)=>{
    if(!Number.isInteger(l.n)||!changes[l.n]||shown.has(String(l.n)))return;
    let to=groups.find(x=>x.title===g.title);
    if(!to){
      to={title:g.title,kind:kindOf(g),lines:[]};
      const before=new Set(base.facts.slice(0,at).map(x=>x.title));
      let place=0;groups.forEach((x,k)=>{if(before.has(x.title))place=k+1;});
      groups.splice(place,0,to);
    }
    to.lines.splice(Math.min(i,to.lines.length),0,{...l,key:String(l.n)});
  }));
  for(const g of groups)g.lines=g.lines
    .filter(l=>!(g.kind==='ask'&&onTop.has(l.n??0)))      // it stands above, as its question
    .map(l=>({...l,can:changeOf(l),mark:markOf(changes[l.n]),dropped:dropped(l.n),ruledOut:refusedNow(l,g),hisWords:g.kind==='ask'||g.kind==='mentioned',
      asks:opened&&changes[l.n]&&l.n===cause?opened.n:null}));     // the question this change of his raised
  return {questions:asked,groups:groups.filter(g=>g.lines.length)};
}
// A box of his that a question already quotes is asked there, and not said a second time.
export const openClashes=(clashes,questions)=>clashes.filter(c=>!c.lines.some(l=>questions.some(q=>q.text.includes(l))));
// What becomes of a question he does not answer: his box holds where it is about one, else the designer decides.
export function leftNote(q,clashes){
  const box=q.answer?null:clashes.find(c=>c.held&&c.lines.some(l=>q.text.includes(l)));
  return box?TEXT.leftHeld+box.held+'.':q.left?TEXT.leftNote:'';
}
// What a start does with them: the boxes of step 1 are held as he typed them, the designer settles the rest.
export const boxesNote=boxes=>{
  const held=boxes.map(c=>c.held).filter(Boolean).join('، ');
  return [TEXT.clashesNote,held?TEXT.clashesHeld+held+'.':'',boxes.some(c=>!c.held)?TEXT.clashesOpen:''].filter(Boolean).join(' ');
};
// A long list opens with the lines that change the building most; the rest wait under one button
// that says how many. Of each group first the few he looks for at once, which many sized rooms would push out (bedrooms,
// lift, pool, parking), then a number or a size, then what he asked for by name. A line he touched is never folded away.
const SHOWN=16,FIRST={type:1,site:2,building:2,rooms:10,refused:2,ask:1,mentioned:1};
const SOUGHT=/^(\d+ )?(غرف نوم|غرفتا نوم|مصعد|مصاعد|مسبح|مسابح|موقف|مواقف)/;
const weight=l=>SOUGHT.test(l.text)?0:/\d/.test(l.text)||l.can?.value?.now>1?1:l.can?.state&&!l.can.value?2:3;
export function foldList(groups,all=false,keep=()=>false){
  const total=groups.reduce((n,g)=>n+g.lines.length,0),show=new Set();
  if(all||total<=SHOWN+2)return {groups:groups.map(g=>({...g,total:g.lines.length})),hidden:0,total};
  const byWeight=g=>[0,1,2,3].flatMap(w=>g.lines.filter(l=>weight(l)===w));
  for(const g of groups)byWeight(g).forEach((l,i)=>{if(i<(FIRST[g.kind]||0)||keep(l))show.add(l);});
  for(const kinds of [['type','site','building','rooms','refused','other'],['ask','mentioned','wishes','aside']])
    for(const g of groups)if(kinds.includes(g.kind))for(const l of byWeight(g))if(show.size<SHOWN)show.add(l);
  const hidden=total-show.size;
  if(hidden<3)return foldList(groups,true);
  return {groups:groups.map(g=>({...g,total:g.lines.length,lines:g.lines.filter(l=>show.has(l))})).filter(g=>g.lines.length),hidden,total};
}

// ── what he changed, in another reading of his words ────────────────────────
const linesOf=base=>base.facts.flatMap(g=>g.lines);
const questionIn=(mem,n)=>[...mem.base.questions,...mem.raised].find(q=>String(q.n)===n);
const answerText=(q,code)=>'جوابك «'+(q?.choices.find(c=>c.code===code)?.text||code)+'» عن: '+(q?.text||'');
const changeText=(line,change)=>'«'+(line?.text||'')+'»: '+didOf(change);
// His changes and answers, each by name: «5 غرف نوم»: صحّحته إلى 6.
const namesOf=(mem,{answers,changes}=mem)=>[...Object.entries(changes).map(([n,c])=>changeText(linesOf(mem.base).find(l=>String(l.n)===n),c)),
  ...Object.entries(answers).map(([n,code])=>answerText(questionIn(mem,n),code))];
const takes=(line,what)=>{const can=changeOf(line);return what.drop?can.drop:what.state?can.state:!!can.value&&what.value>=can.value.min&&what.value<=can.value.max;};
// Each reading numbers its lines anew. What he did to a line goes to the line that says the same of the same words
// of his (its text names the place, too); an answer goes to the same question. gone: the names of the rest.
// again: the same reading, whose lines keep their numbers even where a newer server says them otherwise.
export function carryOver(old,base,again=false){
  const from=linesOf(old.base),to=linesOf(base),out={answers:{},changes:{},left:new Set(),raised:[],gone:[]};
  const line=n=>{
    if(again)return to.find(l=>String(l.n)===String(n));
    const was=from.find(l=>String(l.n)===String(n)),alike=all=>all.filter(l=>l.text===was?.text&&l.quote===was?.quote),a=alike(from),b=alike(to);
    return a.length===b.length?b[a.indexOf(was)]:undefined;      // one more or one fewer of them: which is which is not known
  };
  const moved=q=>({...q,n:q.n===0?0:line(q.n)?.n,choices:q.choices.map(c=>({...c,code:c.code.replace(/^n(\d+)$/,(_,k)=>'n'+line(k)?.n)}))});
  for(const [n,what] of Object.entries(old.changes)){
    const now=line(n);if(now&&takes(now,what))out.changes[now.n]=what;else out.gone.push(changeText(from.find(l=>String(l.n)===n),what));
  }
  const whole=!out.gone.length;      // a question that a change of his raised is there only with that change
  const asked=(q,code)=>base.questions.some(x=>x.n===q.n&&(again||x.text===q.text)&&(!code||x.choices.some(c=>c.code===code)));
  for(const [n,code] of Object.entries(old.answers)){
    const was=questionIn(old,n),q=was&&moved(was),own=old.raised.includes(was),now=q?.choices[was.choices.findIndex(c=>c.code===code)]?.code;
    if(now&&(own?whole&&Number.isInteger(q.n):asked(q,now))){out.answers[q.n]=now;if(own)out.raised.push(q);}
    else out.gone.push(answerText(was,code));
  }
  for(const q of old.base.questions)if([...old.left].includes(q.n)&&asked(moved(q)))out.left.add(moved(q).n);
  return out;
}
// Kept on this device as the draft of his description is (connected-workspace.mjs draftKey): under his account and
// project, so signing out clears it (boot/engine-guard.js). One who never signed out leaves no list to the next person.
const KEPT='acs_brief_reading:';
const scopeNow=()=>globalThis.window?.ACS_AUTH?.storageScope?.()||null;
function stored(scope){
  if(!scope)return null;
  try{
    const mine=KEPT+scope.slice(0,scope.lastIndexOf(':')+1);
    for(const k of Array.from({length:localStorage.length},(_,i)=>localStorage.key(i)))if(k.startsWith(KEPT)&&!k.startsWith(mine))localStorage.removeItem(k);
    const old=JSON.parse(localStorage.getItem(KEPT+scope)||'null');
    return old&&[old.base?.facts,old.base?.questions,old.raised,old.left,old.gone].every(Array.isArray)&&old.answers&&old.changes?old:null;
  }catch(e){return null;}
}

// ── the reading: asked, followed, answered ──────────────────────────────────
export const POLL_MS=2000,LOST_MS=60000,LONG_MS=5*60000,QUIET_MS=350,AGAIN_MS=5000,MANY=12,MOST=60;
// One job runs in a project at a time, so a reading may meet another one still running.
const RUNNING=new Set(['GENERATION_IN_PROGRESS','DESIGNER_IN_PROGRESS']);
const ENDED=new Set(['FAILED','INTERRUPTED','CANCELLED']);
// The start would be refused for the same reason: said as its refusal is, with nothing to choose.
const CLOSES=new Set(['TRIAL_TYPE_CLOSED','TYPE_CHOICE_NEEDED','INVALID_BUILDING_TYPE','AUTH_REQUIRED']);
const closes=e=>CLOSES.has(e?.code)||e?.status===401||e?.status===403;
// His reading of each project, while this page is open: the words, the job, his answers and changes. carry: a reading
// before it, whose answers and changes wait for its list.
const kept=new Map();let calls=0;
export const forgetReadings=()=>kept.clear();
const fresh=(text,type,more={})=>({text,type,job:null,run:null,base:null,facts:null,questions:[],answers:{},changes:{},left:new Set(),
  accepted:null,raised:[],gone:[],cause:null,late:false,asked:false,stale:0,carry:null,turn:0,...more});
const before=mem=>mem?.base?mem:mem?.carry||null;

export function readingFlow({api,project,text,type=null,id=()=>globalThis.crypto.randomUUID(),now=()=>Date.now(),
  later=(fn,ms)=>setTimeout(fn,ms),cancel=t=>clearTimeout(t)},show=()=>{}){
  const scope=scopeNow(),own=scope||project;
  let mem=kept.get(own);
  // Other words are another reading; one still running for the old ones is waited for first.
  if(!mem||mem.text!==text){mem=fresh(text,type,{run:mem?.run||null,carry:mem?before(mem):stored(scope)});kept.set(own,mem);}
  let phase='',why='',note='',refused=null,over=false,turn=0,began=0,lost=false,tries=0,timer=null,wake=null,quiet=null,pressed=false;
  const at=(next,event='phase')=>{phase=next;if(!over)show(event);};
  const rest=ms=>new Promise(go=>{wake=go;timer=later(go,ms);});
  const touched=()=>Object.keys(mem.answers).length+Object.keys(mem.changes).length>0;
  const command=()=>({job_id:mem.job,answers:{...mem.answers},changes:structuredClone(mem.changes)});
  function keep(){
    if(!scope||scopeNow()!==scope)return;
    const {job,base,answers,changes,raised,left,gone}=mem;
    try{touched()||gone.length?localStorage.setItem(KEPT+scope,JSON.stringify({type:mem.type,job,base,answers,changes,raised,left:[...left],gone})):localStorage.removeItem(KEPT+scope);}catch(e){}
  }
  const fail=message=>{why=whyText(message);note='';at('failed');};
  const refuse=e=>{refused=e;at('refused');};

  async function read(){
    const mine=++turn,going=()=>!over&&turn===mine;let starts=0,lostAt=0;
    began=now();lost=false;at('waiting');
    while(going()){
      if(!mem.run){starts++;mem.run={job:id(),text,type,since:now(),told:false};}
      const run=mem.run;let job=null,error=null;
      try{
        // Pressed again while the answer is on its way: the same call, never a second one.
        run.call||=Promise.resolve(api(run.told?{action:'job',job_id:run.job}:{action:'read_brief',facts:true,job_id:run.job,brief:run.text,
          confirmed:true,max_provider_calls:1,...(run.type?{building_type:run.type}:{})})).finally(()=>{run.call=null;});
        job=(await run.call)?.job||null;run.told=job?.reused!==true;
      }catch(e){error=e;}
      if(!going())return;
      if(job&&(job.id===run.job||job.reused===true)){
        lostAt=0;
        if(job.state==='SUCCEEDED'||ENDED.has(job.state)){
          mem.run=null;
          // Of other words, or of another type: these words are asked for now (free when read before).
          if(run.text!==text||run.type!==type){at('waiting','same');continue;}
          return job.state==='SUCCEEDED'?take(job):fail(job.error_message);
        }
      }else if(error&&(run.told?transientPoll(error):!refusedByServer(error))){
        // The same request goes again: the server answers a job it knows and never starts it twice.
        lostAt||=now();
        if(now()-lostAt>LOST_MS)return fail(TEXT.lostWhy);
      }else if(error){
        mem.run=null;
        if(RUNNING.has(error.code)){
          let state=null;try{state=await api({action:'state'});}catch(e){}
          if(!going())return;
          const other=state?.running_job;
          if(other?.kind==='read_brief'&&isText(other.id)){
            const since=Date.parse(other.created_at),his=other.id===run.job;
            mem.run=his?{...run,told:true}:{job:other.id,text:null,type:null,since:since<=now()?since:now(),told:true};
            at('waiting','same');continue;
          }
          if(other||starts>3)return refuse(error);
        }else if(closes(error))return refuse(error);
        else if(!run.told||starts>1)return fail(error.message);     // a job that is gone is asked for once more
        else continue;
      }
      if(now()-began>LONG_MS)return fail(TEXT.lateWhy);
      lost=lostAt>0;at('waiting','same');
      await rest(POLL_MS);
    }
  }
  function take(job){
    // A building of a type that is closed for now: said before he corrects a list that no start would take.
    if(isText(job.closed))return refuse({code:'TRIAL_TYPE_CLOSED',message:job.closed});
    const facts=groupsOf(job.facts);
    if(!facts)return fail(TEXT.emptyWhy);
    const questions=questionsOf(job.questions),base={facts,questions},old=before(mem);
    // With another type his answers stay, but not the one about the type itself.
    const more=old?carryOver(old.type===type?old:{...old,answers:Object.fromEntries(Object.entries(old.answers).filter(([n])=>n!=='0'))},base,old.job===job.id):{gone:[]};
    if(old?.job===job.id)more.gone.unshift(...old.gone);
    pressed=false;
    Object.assign(mem,{type,job:job.id,base,facts,questions,reused:job.reused===true,asked:job.reused!==true&&job.provider_calls!==0,accepted:{answers:{},changes:{}},carry:null,...more});
    note=!old||old.job===job.id&&!mem.stale?'':mem.gone.length?TEXT.reread:touched()?TEXT.redo:'';
    at('list');keep();
    if(touched())sync();
  }
  // His answers and changes, applied by the server. The newest press wins.
  async function sync(){
    const mine=mem.turn=++calls;cancel(quiet);
    if(!touched()){Object.assign(mem,{raised:[],facts:mem.base.facts,questions:mem.base.questions,accepted:{answers:{},changes:{}},late:false});at('list','taken');return;}
    let facts=null,questions=[];
    try{
      // The reading may be an older one of the same words, kept with another type.
      const told=await api({action:'answer_reading',reading:command(),...(type||mem.reused?{building_type:type}:{})});
      facts=groupsOf(told?.facts);questions=questionsOf(told?.questions);
      if(!facts)throw new Error('no list');
    }catch(e){
      if(mine!==mem.turn)return;
      if(e?.code==='READING_STALE'){if(!over){outOfDate(e.message);await start();}return;}
      if(closes(e)){if(e.code==='TRIAL_TYPE_CLOSED'){delete mem.answers[0];keep();}return refuse(e);}     // he may answer it otherwise next time
      if(e?.code==='INVALID_PLAN_COMMAND'){
        const off=box=>Object.fromEntries(Object.entries(mem[box]).filter(([n,v])=>JSON.stringify(v)!==JSON.stringify(mem.accepted[box][n])));
        const lost=namesOf(mem,{answers:off('answers'),changes:off('changes')});
        mem.answers={...mem.accepted.answers};mem.changes=structuredClone(mem.accepted.changes);
        // «هذا التغيير» is the one he pressed just now; any other is named.
        if(pressed&&lost.length===1)note=TEXT.notTaken;else{note='';mem.gone=[...mem.gone,...lost];}
        at('list','note');keep();return;
      }
      mem.late=true;at('list','late');
      if(!over&&++tries<MANY)quiet=later(()=>{if(!over&&mem.late)sync();},AGAIN_MS);
      return;
    }
    if(mine!==mem.turn)return;
    tries=0;
    Object.assign(mem,{facts,questions,accepted:{answers:{...mem.answers},changes:structuredClone(mem.changes)},late:false});
    mem.raised=[...mem.raised.filter(q=>Object.hasOwn(mem.answers,q.n)&&!questions.some(x=>x.n===q.n)),...askedOf(mem).raised];
    at('list','taken');
  }
  function put(box,n,value,wait){
    tries=0;pressed=true;
    const key=String(n);note='';
    if(box==='changes'){
      // An answer to a question that an earlier change raised goes with that change: the server would
      // refuse an answer to a question it no longer asks. Asked again, he answers again.
      if(Object.hasOwn(mem.changes,key))for(const q of mem.raised)delete mem.answers[q.n];
      mem.cause=n;
    }
    if(value===null)delete mem[box][key];
    else if(!Object.hasOwn(mem[box],key)&&Object.keys(mem[box]).length>=MOST){note=TEXT.tooMany;at('list','note');return;}
    else mem[box][key]=value;
    mem.turn=++calls;at('list','same');cancel(quiet);keep();
    if(wait)quiet=later(sync,QUIET_MS);else sync();
  }
  // The server no longer takes this reading for his words: it is read again, once.
  function outOfDate(message){
    mem=fresh(text,type,{stale:mem.stale+1,carry:before(mem)});kept.set(own,mem);
    note=isText(message)?message:TEXT.stale;
  }
  function start(){
    if(mem.stale>1)return fail(TEXT.staleWhy);
    if(mem.stale===1&&!mem.facts)note=note||TEXT.stale;
    if(mem.facts&&mem.type===type){at('list');if(JSON.stringify({answers:mem.answers,changes:mem.changes})!==JSON.stringify(mem.accepted))sync();return;}
    return read();
  }
  return {
    start,
    stop(){over=true;turn++;cancel(timer);cancel(quiet);wake?.();},
    retry(){mem.stale=0;return read();},
    answer(n,code){mem.left.delete(n);put('answers',n,code);},
    leave(n){const was=Object.hasOwn(mem.answers,String(n));if(mem.left.has(n)){mem.left.delete(n);at('list','same');keep();return;}
      mem.left.add(n);if(was)put('answers',n,null);else{at('list','left');keep();}},
    // A number set back to what was read is no change.
    change(n,what,wait=false){
      const read=mem.base.facts.flatMap(g=>g.lines.map(l=>[l,g])).find(([l])=>l.n===n);
      const same=what&&read&&('value' in what?what.value===read[0].value:'state' in what&&(what.state==='ruled_out')===refusedNow(...read));
      put('changes',n,same?null:what,wait);
    },
    stale(e){if(e?.code!=='READING_STALE')return false;outOfDate(e.message);return true;},
    // What the design is sent with: only the list he saw, never a reading that failed.
    command:()=>phase==='list'?command():null,
    // What of his is not in this list, or does not go with a start from here.
    get gone(){const old=before(mem);return phase!=='failed'?mem.gone:old?namesOf(old):[];},
    seen(){mem.gone=[];keep();at('list','same');},
    view:()=>listView(mem),
    changeAt:n=>mem.changes[n]||null,
    clock:()=>now()-(mem.run?.text===text?mem.run.since:began),
    get phase(){return phase;},get why(){return why;},get note(){return note;},get refused(){return refused;},
    get lost(){return lost;},get late(){return mem.late;},get asked(){return mem.asked;},get other(){return !!mem.run&&mem.run.text!==text;},
  };
}

// ── in the dialog ───────────────────────────────────────────────────────────
const el=(tag,text='',to=null,cls='')=>{const n=document.createElement(tag);if(text)n.textContent=text;if(cls)n.className=cls;to?.append(n);return n;};
const press=(text,to,key,act,cls='')=>{const b=el('button',text,to,cls);b.type='button';b.dataset.key=key;b.addEventListener('click',act);return b;};
// clashes: his boxes that say otherwise than his words (design-start.mjs boxClashes). note: what his other boxes
// did (design-start.mjs typedNote). kind: the type the page goes by, said first in today's dialog
// (building-type.mjs line). The rest is readingFlow's.
export function openReading({clashes=[],note='',kind='',terms='',...asked}){
  const flow=readingFlow(asked,event=>draw(event));
  let dialog=null,foot=null,sizes=null,box=null,body=null,live=null,clock=null,ticker=null,before=null,shape='',refresh=[],said='';
  // The line being changed, how it stood when he opened it and before he typed; whether the whole list is shown.
  let open=null,was=null,sure=null,all=false,focused=null,notes=null;
  const part=id=>dialog.querySelector('#'+id);
  const say=text=>{if(text&&text!==said){said=text;live.textContent=text;}};

  // The dialog of today is filled by its caller; what this list changes in it is put back when it closes.
  // notes(listed): today's «ما لا نرسمه بعد», without what the page's own rules could not read where the list stands.
  function attach(on,fill=()=>{}){
    dialog=on;notes=fill;
    const text=part('cwPaidConfirmText'),nodes=['cwPaidConfirmTitle','cwConfirmGenerate','cwEditRequest','cwCancelGenerate'].map(part);
    before={words:[...text.childNodes],texts:nodes.map(n=>[n,n.textContent]),
      hidden:['cwPaidConfirmDoubts','cwPaidConfirmHeld','cwPaidConfirmNotDone','cwConfirmGenerate','cwEditRequest'].map(id=>[part(id),part(id).hidden])};
    box=el('section','',null,'cw-reading');live=el('p','',box,'cw-sr');live.setAttribute('role','status');body=el('div','',box);
    text.before(box);dialog.classList.add('cw-reading-dialog');
    dialog.addEventListener('cancel',held);dialog.addEventListener('close',detach,{once:true});part('cwConfirmGenerate').addEventListener('click',unsettled);
    foot=dialog.querySelector('.cw-actions');sizes=new ResizeObserver(seat);sizes.observe(foot);sizes.observe(dialog);
    ticker=setInterval(()=>{if(clock)clock.textContent=elapsedText(flow.clock());},1000);
    flow.start();
  }
  // Esc, and a phone's back gesture, close the open box first.
  const held=e=>{if(open){e.preventDefault();shut(true);}};
  // The buttons stay at the foot of the list, and stand at its end where they would take a third of it: a small
  // screen, a page or letters made larger.
  const seat=()=>{dialog.classList.toggle('cw-reading-low',foot.offsetHeight*3>dialog.clientHeight);dialog.style.setProperty('--cw-reading-foot',foot.offsetHeight+'px');};
  // Nothing starts while the open box holds a number its line can not: he is brought to it, and told why.
  const unsettled=e=>{if(!open||settle())return;e.preventDefault();const to=body.querySelector('.cw-reading-box');to.querySelector('input').focus({preventScroll:true});to.scrollIntoView({block:'center'});};
  function detach(){
    part('cwConfirmGenerate').removeEventListener('click',unsettled);flow.stop();clearInterval(ticker);sizes.disconnect();dialog.removeEventListener('cancel',held);dialog.classList.remove('cw-reading-dialog','cw-reading-low');dialog.style.removeProperty('--cw-reading-foot');
    part('cwPaidConfirmText').replaceChildren(...before.words);
    for(const [n,t] of before.texts)n.textContent=t;
    for(const [n,h] of before.hidden)n.hidden=h;
    dialog.querySelector('[data-key="retry"]')?.remove();box.remove();dialog=null;
  }

  function draw(event){
    if(!dialog)return;
    if(flow.phase==='refused'){dialog.close('cancel');return;}
    if(event==='phase')frame();
    if(flow.phase==='waiting')waiting();else if(flow.phase==='failed')failed();else list(event);
    if(event!=='phase')return;
    dialog.scrollTop=0;
    // The way back while he waits; the title once there is something to read.
    const to=part(flow.phase==='waiting'?'cwCancelGenerate':'cwPaidConfirmTitle');
    if(flow.phase!=='waiting')to.tabIndex=-1;
    to.focus({preventScroll:true});
  }
  // The dialog around the list: its title, its buttons, and which of today's parts stand beside it.
  function frame(){
    const wait=flow.phase==='waiting',fail=flow.phase==='failed',[doubts,heldRows,notDone,go,edit]=before.hidden;
    shape='';open=null;clock=null;said='';
    part('cwPaidConfirmTitle').textContent=wait?TEXT.waiting:fail?TEXT.failed:TEXT.title;
    const text=part('cwPaidConfirmText'),link=before.words.find(n=>n.nodeType===1);
    text.replaceChildren(...(wait?[TEXT.waitingSent,...(link?[' ',link]:[])]:before.words));
    // The list says the type as it was read: a second word for it, the page's own, is not said under it.
    const today=before.words[0]?.textContent||'';
    if(!wait&&!fail&&kind&&today.startsWith(kind))text.firstChild.replaceWith(today.slice(kind.length));
    doubts[0].hidden=fail?doubts[1]:true;heldRows[0].hidden=fail?heldRows[1]:true;
    notes(!fail);if(wait)notDone[0].hidden=true;
    go[0].hidden=wait;go[0].textContent=fail?TEXT.asWritten:TEXT.start;
    // The list does not hold all he may want to mend: the way back to his words is always beside it.
    edit[0].hidden=wait||fail&&edit[1];if(!fail)edit[0].textContent=TEXT.edit;
    part('cwCancelGenerate').textContent=wait?TEXT.stop:TEXT.later;
    dialog.querySelector('[data-key="retry"]')?.remove();
    if(fail){const b=press(TEXT.retry,null,'retry',()=>flow.retry());go[0].after(b);}
  }
  function waiting(){
    if(!clock){
      body.replaceChildren();
      el('p',TEXT.waitingLead,body);
      el('div','',body,'cw-reading-bar').setAttribute('aria-hidden','true');
      clock=el('p',elapsedText(flow.clock()),body,'cw-reading-clock');
      const more=el('p','',body,'cw-reading-more');refresh=[()=>{
        const text=flow.lost?TEXT.lost:flow.note||(flow.other?TEXT.waitingOther:'');
        more.textContent=text;more.hidden=!text;say(TEXT.waiting+(text?' '+text:''));
      }];
    }
    refresh.forEach(f=>f());
  }
  function failed(){
    body.replaceChildren();
    el('p',[flow.why,TEXT.failedNext].filter(Boolean).join(' '),body);
    if(flow.gone.length)told(TEXT.unsent,flow.gone,TEXT.unsentNext);
    say([TEXT.failed+'.',flow.why,goneText(TEXT.unsent)].join(' ').trim());
  }

  const told=(title,items,next)=>{const to=el('div','',body,'cw-reading-ask');el('h3',title,to);const ul=el('ul','',to);for(const i of items)el('li',i,ul);el('p',next,to,'cw-muted');return to;};
  const goneText=title=>flow.gone.length?title+': '+flow.gone.join('، ')+'.':'';

  // The list is built again only when its lines or buttons change; new words alone are written in
  // place, so a box he is typing in keeps its focus and its keyboard.
  function list(event){
    const view=flow.view(),fold=foldList(view.groups,all,l=>!!l.mark||l.key===open);
    if(open&&!view.groups.some(g=>g.lines.some(l=>l.key===open&&!l.dropped)))open=null;
    const next=JSON.stringify([flow.gone,openClashes(clashes,view.questions).map(c=>c.said),view.questions.map(q=>[q.n,q.choices.map(c=>c.code)]),fold.groups.map(g=>[g.title,g.lines.map(l=>[l.key,l.dropped,l.can.drop,l.can.state,l.can.value&&[l.can.value.min,l.can.value.max],l.asks])]),fold.hidden>0,open]);
    if(next!==shape){
      const active=document.activeElement,key=focused||(body.contains(active)?active.dataset.key:null),line=key?.includes(' ')?key.slice(key.indexOf(' ')+1):null;
      shape=next;refresh=[];body.replaceChildren();build(view,fold);
      if(key)([...body.querySelectorAll('[data-key]')].find(n=>n.dataset.key===key)
        ||line&&body.querySelector('[data-key="undo '+line+'"],[data-key="change '+line+'"]')||part('cwPaidConfirmTitle')).focus({preventScroll:true});
      focused=null;
    }
    refresh.forEach(f=>f(view));
    if(event==='taken'&&view.groups.some(g=>g.lines.some(l=>l.asks!==null)))body.querySelector('.cw-reading-raised')?.scrollIntoView({block:'nearest'});
    if(event==='phase')say([fold.total||view.questions.length?readText(fold.total,view.questions.length):TEXT.nothing,flow.note,goneText(TEXT.gone)].join(' ').trim());
    else if(event==='taken')say(toldOf(view));
    else if(event==='left')say(TEXT.leftSaid+' '+noteOf(view));
    else if(event==='late')say(TEXT.offline);
    else if(event==='note')say(flow.note||goneText(TEXT.gone));
  }
  let last=null;   // what he pressed last, said once the server has taken it
  const noteOf=view=>{const q=view.questions.find(x=>x.n===last?.question);return q?leftNote({...q,left:true},clashes):'';};
  function toldOf(view){
    if(!last)return '';
    if(last.question!==undefined){
      const q=view.questions.find(x=>x.n===last.question),c=q?.choices.find(x=>x.code===q.answer);
      return c?'سجّلنا جوابك: '+c.text+'.'+(isText(c.drops)?' وأزلنا من القائمة: '+c.drops+'.':''):'أزلنا جوابك. '+noteOf(view);
    }
    const l=view.groups.flatMap(g=>g.lines).find(x=>x.key===last.line);
    return !l?'':(l.dropped?'أزلناه من القائمة: ':'صار في القائمة: ')+l.text+'.'+(l.asks!==null?' '+TEXT.raised:'');
  }
  const lineIn=(view,key)=>view.groups.flatMap(g=>g.lines).find(l=>l.key===key);
  const put=(l,what,wait=false)=>{last={line:l.key};flow.change(l.n,what,wait);};
  function shut(back){const key=open;open=null;if(back)focused='change '+key;list('same');}

  function build(view,fold){
    if(fold.total||view.questions.length)el('p',TEXT.lead,body);else el('p',TEXT.nothing,body);
    if(terms)el('p',terms,body,'cw-muted');
    const more=el('p','',body,'cw-reading-more');refresh.push(()=>{more.textContent=flow.late?TEXT.offline:flow.note;more.hidden=!more.textContent;});
    if(flow.gone.length)press(TEXT.done,told(TEXT.gone,flow.gone,TEXT.goneNext),'seen',()=>flow.seen());
    if(view.questions.length)questions(view.questions);
    const boxes=openClashes(clashes,view.questions);
    if(boxes.length)told(TEXT.clashes,boxes.map(c=>c.shown),boxesNote(boxes));
    for(const g of fold.groups){
      // The type is one word: it is said on one line, without a heading of its own.
      const h=g.kind==='type'?null:el('h3',g.title,body);if(h&&g.lines.length<g.total)el('small',g.lines.length+' من '+g.total,h,'cw-muted').before(' ');
      const why={mentioned:TEXT.mentionedNote,ask:TEXT.askNote,aside:TEXT.asideNote}[g.kind];if(why)el('p',why,body,'cw-muted cw-reading-note');
      const ul=el('ul','',body,'cw-reading-lines');for(const l of g.lines)row(l,ul,h?'':g.title+': ');
    }
    if(fold.hidden||all&&foldList(view.groups).hidden)
      press(fold.hidden?moreText(fold.hidden):TEXT.fold,body,'fold',()=>{all=!all;focused='fold';list('same');},'cw-reading-fold').setAttribute('aria-expanded',String(!fold.hidden));
    for(const text of [fold.total?TEXT.compared:'',note,flow.asked?TEXT.asked:''].filter(Boolean))el('p',text,body,'cw-muted cw-reading-note');
  }
  function questions(all){
    const to=el('div','',body,'cw-reading-ask');el('h3',questionsText(all.length),to);el('p',TEXT.questionsNote,to,'cw-muted');
    for(const q of all){
      const one=el('div','',to,'cw-reading-question'),text=el('p','',one);text.id='cwReadingQ'+q.n;
      one.setAttribute('role','group');one.setAttribute('aria-labelledby',text.id);
      const row=el('div','',one,'cw-reading-choices'),now=view=>view.questions.find(x=>x.n===q.n);
      // Two questions may read alike: his own words say which line each is about.
      const quote=el('small','',one,'cw-muted');row.before(quote);
      refresh.push(view=>{const x=now(view);text.textContent=x.text;quote.hidden=!isText(x.quote)||x.text.includes(x.quote);quote.textContent=quote.hidden?'':'«'+x.quote+'»';});
      for(const c of q.choices){
        const b=press(c.text,row,'answer '+q.n+' '+c.code,()=>{last={question:q.n};flow.answer(q.n,now(flow.view()).answer===c.code?null:c.code);});
        refresh.push(view=>{const x=now(view);b.textContent=x.choices.find(k=>k.code===c.code)?.text||c.text;b.setAttribute('aria-pressed',String(x.answer===c.code));});
      }
      // A type that is none of these is among the chips above his words.
      if(q.why==='type_unknown')press(TEXT.otherType,row,'other '+q.n,()=>dialog.close('type'));
      // Nothing to press answers it: his own words do.
      if(!q.choices.length)press(TEXT.complete,row,'complete '+q.n,()=>dialog.close('edit'));
      const leave=press(TEXT.leave,row,'leave '+q.n,()=>{last={question:q.n};flow.leave(q.n);},'cw-reading-leave');
      const left=el('small','',one,'cw-muted');
      refresh.push(view=>{const x=now(view);leave.setAttribute('aria-pressed',String(x.left));left.textContent=leftNote(x,clashes);left.hidden=!left.textContent;});
    }
  }
  function row(l,ul,lead){
    const li=el('li','',ul,l.dropped?'cw-reading-dropped':''),line=el('div','',li,'cw-reading-line'),words=el('div','',line);
    const text=el('span','',words,'cw-reading-text'),mark=el('span','',words,'cw-reading-mark'),quote=el('small','',words,'cw-muted');
    refresh.push(view=>{
      const x=lineIn(view,l.key)||l,own=isText(x.quote)&&x.quote.trim()!==x.text.trim();
      text.textContent=lead+(x.hisWords&&!own?'«'+x.text+'»':x.text);mark.textContent=x.mark;mark.hidden=!x.mark;
      quote.textContent=own?'«'+x.quote+'»':'';quote.hidden=!own;
    });
    if(l.asks!==null){
      const to=el('p',TEXT.raised+' ',li,'cw-reading-raised');
      press(TEXT.toQuestion,to,'to '+l.asks,()=>{const q=body.querySelector('#cwReadingQ'+l.asks)?.parentElement;q?.scrollIntoView({block:'center'});q?.querySelector('button')?.focus({preventScroll:true});});
    }
    const can=l.can,type=!!lead;if(!type&&!can.drop&&!can.state&&!can.value&&!l.mark)return;
    if(l.dropped){named(press(TEXT.undo,line,'undo '+l.key,()=>{focused='change '+l.key;put(l,null);}),TEXT.undo,l);return;}
    // What can not be corrected here (the land, a wish, the type) says so, and leads to where it can.
    const on=open===l.key,here=can.state||!!can.value,verb=here?TEXT.change:TEXT.wrong,shown=!on?verb:can.value?TEXT.done:TEXT.shut,b=press(shown,line,'change '+l.key,()=>{if(open===l.key){if(settle())shut(true);return;}open=l.key;was=sure=flow.changeAt(l.n);list('same');
      const to=body.querySelector('.cw-reading-box');to?.querySelector('[data-key]')?.focus({preventScroll:true});to?.scrollIntoView({block:'nearest'});});
    named(b,shown,l);b.setAttribute('aria-expanded',String(on));if(on)b.className='cw-reading-done';
    if(on)change(l,li,verb,here?'':type?TEXT.writeType:TEXT.write);
  }
  const named=(b,verb,l)=>refresh.push(view=>b.setAttribute('aria-label',verb+': '+(lineIn(view,l.key)||l).text));

  // «غيّر», open under its line, and its button says «تم». A press on − or + is taken at once; «تم» or
  // Enter closes it, and Esc puts the number back as it was when he opened it.
  let settle=()=>true;
  function change(l,li,verb,write){
    const to=el('div','',li,'cw-reading-box');to.setAttribute('role','group');named(to,verb,l);
    settle=()=>true;
    if(l.can.value){
      const {min,max}=l.can.value,row=el('div','',to,'cw-reading-number');
      const now=view=>flow.changeAt(l.n)?.value??lineIn(view,l.key)?.can.value?.now??l.can.value.now;
      const less=press('−',row,'less '+l.key,()=>set(now(flow.view())-1)),field=el('input','',row);
      const more=press('+',row,'more '+l.key,()=>set(now(flow.view())+1)),wrong=el('p','',to,'cw-reading-wrong');
      less.setAttribute('aria-label',TEXT.less);more.setAttribute('aria-label',TEXT.more);
      Object.assign(field,{type:'text',inputMode:'numeric',autocomplete:'off',maxLength:6});field.dataset.key='number '+l.key;
      wrong.setAttribute('role','alert');wrong.hidden=true;wrong.id='cwReadingWrong';field.setAttribute('aria-describedby',wrong.id);
      const refusal=on=>{wrong.textContent=on?rangeText(min,max):'';wrong.hidden=!on;field.setAttribute('aria-invalid',String(on));};
      const set=n=>{n=Math.min(max,Math.max(min,n));field.value=String(n);refusal(false);sure={value:n};put(l,sure,true);};
      const typed=()=>{const n=wholeNumber(field.value);return n!==null&&n>=min&&n<=max?n:null;};
      // What he typed, taken when it is a number the line can hold.
      settle=()=>{const n=typed();if(!field.value.trim()&&now(flow.view())===null){refusal(false);return true;}refusal(n===null);if(n!==null&&n!==now(flow.view()))put(l,{value:n},true);return n!==null;};
      // 4, 40, 400: a number he only passed on the way to one that is refused is not his.
      field.addEventListener('input',()=>{if(typed()!==null)settle();else if(JSON.stringify(flow.changeAt(l.n))!==JSON.stringify(sure))put(l,sure,true);});
      field.addEventListener('blur',()=>{if(field.isConnected&&field.value.trim()&&settle())sure=flow.changeAt(l.n);});
      field.addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();if(settle())shut(true);}});
      refresh.push(view=>{
        field.setAttribute('aria-label',(lineIn(view,l.key)||l).text);
        const n=now(view);if(document.activeElement!==field)field.value=String(n??'');less.setAttribute('aria-disabled',String(n<=min));more.setAttribute('aria-disabled',String(n>=max));
      });
    }
    const row=el('div','',to,'cw-reading-choices'),take=what=>{open=null;focused='change '+l.key;put(l,what);};
    if(write)press(write,row,'write '+l.key,()=>dialog.close(write===TEXT.writeType?'type':'edit'));
    if(l.can.state)press(l.ruledOut?TEXT.want:TEXT.refuse,row,'state '+l.key,()=>take({state:l.ruledOut?'asked':'ruled_out'}));
    if(l.can.drop)press(TEXT.drop,row,'drop '+l.key,()=>{open=null;focused='undo '+l.key;put(l,{drop:true});});
    const back=press(TEXT.undo,row,'back '+l.key,()=>take(null));refresh.push(()=>{back.hidden=!flow.changeAt(l.n);});
    to.addEventListener('keydown',e=>{
      if(e.key!=='Escape')return;
      e.preventDefault();e.stopPropagation();
      if(l.can.value&&JSON.stringify(flow.changeAt(l.n))!==JSON.stringify(was))put(l,was);
      shut(true);
    });
  }
  return {
    open:attach,
    command:()=>flow.command(),
    clashes:()=>openClashes(clashes,flow.view().questions).map(c=>c.said),     // sent as he saw them
    stale:e=>flow.stale(e),
    // What the page says when he closed it without starting.
    left:how=>how==='type'?TEXT.toTypes:flow.phase==='waiting'?TEXT.stopped:flow.phase==='failed'?TEXT.kept:TEXT.notStarted,
    get refused(){return flow.refused;},
  };
}
