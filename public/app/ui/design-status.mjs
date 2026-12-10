// Pure helpers of the signed-in workspace's design status, kept apart from
// connected-workspace.mjs so they are imported and unit-tested, not cut out of
// the page's source text (audit TC-06). Nothing here touches the page.

// ACS Designer's revision note: the server's marker (acs_designer_workspace),
// which finds the designer job behind a version.
export const DESIGN_NOTE=/^تصميم ACS Designer · (?:task|إعادة استيراد · reimport):([0-9a-f-]{36})$/;

// The designer run behind a version: its own, or that of the nearest designer
// version it was edited or restored from (audit UXAD-01: any edit or restore
// silently dropped the paid files and the designer's 3D model).
export function designOrigin(data){
  const history=Array.isArray(data?.history)?data.history:[];
  const byId=new Map(history.filter(h=>h&&typeof h.revision_id==='string').map(h=>[h.revision_id,h]));
  let row=byId.get(data?.revision_id);
  for(let steps=0;row&&steps<500;steps++){
    const job=DESIGN_NOTE.exec(typeof row.note==='string'?row.note:'')?.[1];
    if(job)return {job,direct:steps===0,version:Number.isInteger(row.version)?row.version:null};
    row=byId.get(row.parent_id);
  }
  return null;
}

// Owner journey 2026-11-30: back at step ٢ after a full design, the page showed the
// quick generator's A/B/C cards and nothing said the design had finished. The latest
// version's full design is said first, with its review one press away; the quick
// alternatives (a separate, new version) wait behind their own button.
export function designDoneText(data){
  // The latest version is the designer's own (an edit or another generation after it is a new step).
  const origin=data?.head?designOrigin({history:data.history,revision_id:data.head}):null;
  if(!origin?.direct)return null;
  const head=(data.history||[]).find(r=>r.revision_id===data.head);
  const version=Number.isInteger(head?.version)?' V'+head.version:'';
  return (/ · reimport:/.test(head?.note||'')?'أُعيد استيراد التصميم الكامل وحُفظ كنسخة':'اكتمل التصميم الكامل بالذكاء الاصطناعي وحُفظ كنسخة')+version+'.'
    +(head?.state==='APPROVED'?' النسخة معتمدة.':' راجعها واعتمدها في «المراجعة».');
}
// A 4xx answer with the server's code is a refusal: the server created no job (it
// checks the request before it saves one), so nothing is pending. A network loss,
// a timeout (408 included) or a 5xx may have left a job, which the owner follows instead.
export const refusedByServer=e=>Number.isInteger(e?.status)&&e.status>=400&&e.status<500&&e.status!==408&&typeof e?.code==='string'&&!!e.code;

// Live 2026-11-29: a passing failure of the job's status check (no answer, a
// timeout, 429, a 5xx) is asked again by itself; a refusal (401, 404…) stops.
export const transientPoll=e=>!Number.isInteger(e?.status)||e.status===0||e.status===408||e.status===429||e.status>=500;
