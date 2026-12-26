import {DESIGN_WAIT,inLine} from './spend-wait.mjs';
// Pure helpers of the signed-in workspace's design status, kept apart from
// connected-workspace.mjs so they are imported and unit-tested, not cut out of
// the page's source text (audit TC-06). Nothing here touches the page.

// ACS Designer's revision note: the server's marker (acs_designer_workspace),
// which finds the designer job behind a version.
export const DESIGN_NOTE=/^تصميم ACS Designer · (?:task|إعادة استيراد · reimport):([0-9a-f-]{36})$/;

// The designer run behind a version: its own, or that of the nearest designer
// version it was edited or restored from (audit UXAD-01: any edit or restore
// silently dropped the paid files and the designer's 3D model). direct: this version
// holds the designer's own plan. Only the server knows (plan_version, by the plan itself):
// a version that accepted a value or saved a lock is a later one with the same plan
// (audit 25 December: its files were called «قبل تعديلاتك» though nothing had changed).
export function designOrigin(data){
  const history=Array.isArray(data?.history)?data.history:[];
  const byId=new Map(history.filter(h=>h&&typeof h.revision_id==='string').map(h=>[h.revision_id,h]));
  const shown=byId.get(data?.revision_id);let row=shown,nearest=null;
  for(let steps=0;row&&steps<500;steps++){
    const job=DESIGN_NOTE.exec(typeof row.note==='string'?row.note:'')?.[1];
    if(job){
      const direct=steps===0||Number.isInteger(row.plan_version)&&row.plan_version===shown.plan_version;
      const found={job,direct,version:Number.isInteger(row.version)?row.version:null};
      if(direct)return found;
      nearest||=found;   // an earlier design may be the one this version was restored from
    }
    row=byId.get(row.parent_id);
  }
  return nearest;
}

// A ready design as it was saved: its project's own first draft (acs_ready_examples.py NOTE).
// Its card promises a model to walk in at once (owner 2026-12-24).
const READY_NOTE='مثال جاهز من ACS';
export function readyDraft(data){
  const row=Array.isArray(data?.history)&&data.history.find(v=>v?.revision_id===data.revision_id);
  return !!row&&row.state==='DRAFT'&&!row.parent_id&&String(row.note||'').startsWith(READY_NOTE);
}
// A draft that is no designer's own: its model is one press away on its review. A full design's
// draft is drawn from its saved plan too, beside the designer's files (member-studio.mjs).
export function ownDraft(data){
  const row=Array.isArray(data?.history)&&data.history.find(v=>v?.revision_id===data.revision_id);
  return !!row&&row.state==='DRAFT'&&!designOrigin(data)?.direct;
}

// Owner journey 2026-11-30: back at step ٢ after a full design, the page showed the
// quick generator's A/B/C cards and nothing said the design had finished. The latest
// version's full design is said first, with its review one press away; the quick
// alternatives (a separate, new version) wait behind their own button.
export function designDoneText(data){
  // The latest version holds the designer's own plan (an edit or another generation after it is a new step).
  const origin=data?.head?designOrigin({history:data.history,revision_id:data.head}):null;
  if(!origin?.direct)return null;
  const head=(data.history||[]).find(r=>r.revision_id===data.head);
  // Audit AR-12: «النسخة 2», not «V2», in the owner's words.
  const version=Number.isInteger(head?.version)?' في النسخة '+head.version:' كنسخة';
  return (/ · reimport:/.test(head?.note||'')?'أُعيد استيراد التصميم الكامل وحُفظ':'اكتمل التصميم الكامل بالذكاء الاصطناعي وحُفظ')+version+'.'
    +(head?.state==='APPROVED'?' النسخة معتمدة.':' راجعها واعتمدها في «المراجعة».');
}
// A 4xx answer with the server's code is a refusal: the server created no job (it
// checks the request before it saves one), so nothing is pending. A network loss,
// a timeout (408 included) or a 5xx may have left a job, which the owner follows instead.
// FB-02: the money ledger answers before any job is written, so its two refusals are
// clean whatever their status: the day's limit reached (409) and the ledger not
// answering (503) start nothing and send nothing to the AI.
// A server draining or already at capacity refuses before reserving a job (503).
const CLEAN_REFUSALS=new Set(['SPEND_DAILY_CAP_REACHED','SPEND_LEDGER_UNAVAILABLE','SERVER_RESTART','GENERATION_BUSY']);
export const refusedByServer=e=>Number.isInteger(e?.status)&&typeof e?.code==='string'&&!!e.code
  &&(CLEAN_REFUSALS.has(e.code)&&e.status>0||e.status>=400&&e.status<500&&e.status!==408);
// D4-05 (FB-24): a job a deploy cut (SERVER_RESTART) was not the owner's doing. Without
// saved stages to resume, the way on is the same request again, unchanged.
export function restartNext(job){
  if(job?.error_code!=='SERVER_RESTART'||job.can_resume)return '';
  if(job.kind==='chat_edit')return 'الخطوة التالية: أرسل التعديل مرة أخرى كما هو؛ لا يلزمك تغييره.';
  return job.kind==='generate'?'الخطوة التالية: أرسل الطلب مرة أخرى بالوصف نفسه؛ لا يلزمك تغيير شيء.':'';
}
// The line of a refused paid start (FB-02): asked again every 30 s, in its own module.
export {DESIGN_WAIT,inLine};

// Live 2026-11-29: a passing failure of the job's status check (no answer, a
// timeout, 429, a 5xx) is asked again by itself; a refusal (401, 404…) stops.
export const transientPoll=e=>!Number.isInteger(e?.status)||e.status===0||e.status===408||e.status===429||e.status>=500;

// Audit SC-08: the wait before asking about a running job again. The server moves a
// design on at most every 15 s, so after its first minute a design is asked about every
// 15 s; a hidden tab asks once a minute, enough for its title to say the job ended
// (UXD-07), and asks at once when shown again.
export function pollDelay(job,hidden=false,now=Date.now()){
  if(hidden)return 60000;
  if(job?.kind!=='design')return 4000;
  const age=now-Date.parse(job?.created_at);
  return Number.isFinite(age)&&age<60000?4000:15000;
}

// How long one workspace call may take. A file is read whole; a design's start opens
// the designer's session before the server answers (audit UXD-13: 20 s was too short).
export const callTimeout=action=>action==='artifact'||action==='designer_file'||action==='designer_booklet'?90000:action==='design'?60000:20000;

// Audit FA-10: the job key this browser's tabs share is cleared only while it still
// names this tab's job; another tab may have written its own job there since.
export function forgetJob(storage,key,id){
  try{if(JSON.parse(storage.getItem(key)||'null')?.jobId===id)storage.removeItem(key);}catch(e){}
}

// Audit FA-12: a downloaded file's link stays this long, for a slow phone to save it.
export const DOWNLOAD_KEEP_MS=60000;

// Audit AR-07/VB-12: the workspace writes its numbers in Western digits, dates too
// («27 نوفمبر 2026»), where the browser's plain «ar» gave «٢٧ نوفمبر ٢٠٢٦». '' for no date.
export const WHEN={day:'numeric',month:'long',hour:'2-digit',minute:'2-digit'};
export function dayText(at,options={day:'numeric',month:'long'}){
  const d=new Date(typeof at==='string'?at:NaN);
  if(Number.isNaN(d.getTime()))return '';
  try{return d.toLocaleString('ar-u-nu-latn',options);}catch(e){return d.toISOString().slice(0,10);}
}

// Audit V-05: a scroll the page asks for moves at once for a reader who asked for reduced motion.
export const scrollMotion=()=>globalThis.matchMedia?.('(prefers-reduced-motion: reduce)')?.matches?'auto':'smooth';

// Audit UXAD-13: a PDF, DXF or floor picture refused for a value the model lacks was
// worded for the 3D model («يحتاجها المجسّم», «للتحويل إلى 3D»). The refusal names the file asked for.
const FILE_WORDS={pdf:'ملف PDF',svg:'صورة الدور',dxf:'ملف DXF',ifc:'ملف IFC'};
export function modelRefusal(code,format){
  const file=FILE_WORDS[format],what=file||'المجسّم';
  return {
    DOWNSTREAM_GEOMETRY_NOT_SPECIFIED:'تنقص بعض عناصر هذه النسخة قيمٌ لازمة لإعداد '+what+' (مادة الباب، جلسة النافذة، اسم قطعة الأثاث ومادتها، أو موضع العنصر وأبعاده). اضغط «إكمال قيم المجسّم» لنحفظ نسخة جديدة تُكمَل فيها القيم الناقصة للأبواب والنوافذ والأثاث والعناصر بقيم افتراضية معلنة، وتُزال العناصر الناقصة التي لا أبعاد لها، ثم اعتمدها '+(file?'ونزّل '+file:'واعرض المجسّم')+'.',
    DOWNSTREAM_PROVENANCE_NOT_SPECIFIED:'بعض عناصر هذه النسخة بلا معرّف ثابت، فلا يمكن إعداد '+what+' منها. اطلب تصميمًا جديدًا أو تواصل مع الدعم لإصلاح النسخة.',
    DOWNSTREAM_GEOMETRY_INVALID:'توجد أبعاد غير صالحة لإعداد '+what+'. راجع العناصر وعدّلها في نسخة جديدة.',
  }[code]||null;
}
