// FB-02, the general manager's decision of 2026-12-15: the line of a paid path.
// A start the day's AI spending limit refused names the member's place in line
// («أنت رقم N في الانتظار»). While the page is open it asks again by itself every
// 30 seconds, and the member can stop waiting. The server keeps a place only
// while it is asked again within two minutes (acs_spend_ledger.QUEUE_TTL_MIN).
// A refused start wrote nothing and sent nothing (a design's description may have been read before it, ui/brief-list.mjs), so asking again sends the same
// request (the same job or render id), never a second one. Nothing here reads
// the page's state; the caller passes its status line.

export const WAIT_MS=30000;
// The refusals of the day's limit: the ledger's own, and a photo's path.
const LIMITS=new Set(['SPEND_DAILY_CAP_REACHED','PHOTOREAL_DAILY_CAP_REACHED']);
const PLACE=/أنت رقم (\d+) في الانتظار/;

// The member's place in a refusal of the day's limit, or 0 when it names none.
export const placeIn=e=>LIMITS.has(e?.code)&&typeof e?.message==='string'?Number(PLACE.exec(e.message)?.[1])||0:0;

export const waitText=n=>'أنت رقم '+n+' في الانتظار: بلغ إنفاق اليوم على الذكاء الاصطناعي حدّه، فلم يبدأ طلبك بعد. '
  +'نعيد المحاولة تلقائيًا كل 30 ثانية ما دامت هذه الصفحة مفتوحة، ويبدأ طلبك حين يحين دورك ويتسع الحد.';
// FB-02 round 3: a design paused at its cost step whose next step the day's limit
// refused (the job's progress.spend_wait). Its session spends nothing until the
// limit has room; the server gives the step by itself then, page open or not.
export const DESIGN_WAIT='بلغ إنفاق اليوم على الذكاء الاصطناعي حدّه، فتوقف المصمم مؤقتًا عند حد تكلفته الحالي ولم يُنفق شيئًا بعده. '
  +'عملك محفوظ، ويكمل المصمم وحده حين يتسع الحد ولو أغلقت هذه الصفحة؛ يتجدد الحد يوميًا الساعة 3 فجرًا بتوقيت السعودية.';
export const STOP_LABEL='أوقف الانتظار';
export const STOPPED='أوقفت الانتظار، فلم يبدأ طلبك. يبقى مكانك محفوظًا إن أعدت المحاولة خلال دقيقتين.';

// Shows the place (show: the caller's status line) and «أوقف الانتظار» after `near`
// (the workspace's status line by default) until the next try. Resolves true to ask
// again; false when the refusal names no place, or when the member stopped (the
// refusal then says so, for the caller's usual refusal message).
export function inLine(e,show,{near,doc=globalThis.document,wait=WAIT_MS,later=globalThis.setTimeout,cancel=globalThis.clearTimeout}={}){
  const n=placeIn(e);
  if(!n)return Promise.resolve(false);
  return new Promise(resolve=>{
    const at=near||doc?.getElementById?.('cwStatus'),stop=at?.after&&doc?.createElement?doc.createElement('button'):null;
    let timer=null;
    const end=again=>{cancel(timer);stop?.remove?.();if(!again)e.message=STOPPED;resolve(again);};
    if(stop){stop.type='button';stop.className='cw-quiet cw-stop-wait';stop.textContent=STOP_LABEL;stop.onclick=()=>end(false);at.after(stop);}
    show(waitText(n));
    timer=later(()=>end(true),wait);
  });
}
