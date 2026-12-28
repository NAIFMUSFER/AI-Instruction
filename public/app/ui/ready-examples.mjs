// «ابدأ بمثال» examples with a ready design (acs_ready_examples, owner 2026-12-09): opened free, no
// AI request, no job, not counted in the trial's designs. A project that holds nothing of his takes
// the design here. One with a design, a running job, or words and boxes he typed keeps them all: the
// example opens in a project of its own, named for it (audit 25 Dec 2026, page_ui2#2: it replaced the
// description he had typed, and member_journey#3: it hid the design he was waiting for).
//
// Both keys are of this tab, and go when the account does (boot/engine-guard.js forgetProject).
const READY_KEY='acs_open_example',LEFT_KEY='acs_left_running';
const READY_NOTE='مثال جاهز من ACS';
function keep(key,value){try{if(value)sessionStorage.setItem(key,JSON.stringify(value));else sessionStorage.removeItem(key);}catch(e){}}
function kept(key){try{const value=JSON.parse(sessionStorage.getItem(key)||'null');return value&&typeof value==='object'?value:null;}catch(e){return null;}}
const text=(value,max)=>typeof value==='string'?value.slice(0,max):'';

// A project left while its design runs ({id,name}), so the page he goes to can lead him back.
export function leftRunning(project){if(project?.id)keep(LEFT_KEY,{id:project.id,name:text(project.name,200)});}
// The line that says so, in every project but that one. back(project): the way there.
export function showLeftRunning(box,here,back){
  const left=kept(LEFT_KEY);
  if(!left?.id||left.id===here){keep(LEFT_KEY,null);box.hidden=true;box.replaceChildren();return;}
  const doc=box.ownerDocument,say=doc.createElement('span'),go=doc.createElement('button'),name=text(left.name,200);
  say.textContent='تركت تصميمًا جاريًا في مشروع «'+name+'». يكتمل ويُحفظ هناك وأنت هنا. ';
  go.type='button';go.id='cwLeftBack';go.textContent='ارجع إلى «'+name+'»';
  go.addEventListener('click',()=>back({id:left.id,name}));
  box.replaceChildren(say,go);box.hidden=false;
}

// The workspace gives what it holds: project() {id,name}, state(), running() (a job is under way),
// editor() (step 1), and how it acts: run, status, confirm, fetchExamples, openHere(id) (saves the
// design in this project and shows it), create(name) (a new project, kept as the one to open), land.
export function createReadyExamples({project,state,running,editor,run,status,confirm,fetchExamples,openHere,create,land}){
  let ids=[];
  // The labels of the examples already saved in this project (their versions' notes,
  // acs_ready_examples.NOTE): their note is not offered again here.
  const openedHere=()=>(state()?.history||[]).map(h=>String(h?.note||'')).filter(n=>n.startsWith(READY_NOTE))
    .map(n=>(n.match(/«([^«»]+)»\s*$/u)||[])[1]).filter(Boolean);
  const sync=()=>editor()?.setReadyExamples(ids,{opened:openedHere(),hasDesign:!!state()?.head,running:running()});
  async function here({id,label},waiting=''){
    status('جارٍ فتح التصميم الجاهز «'+label+'»…');
    await openHere(id);
    status('فُتح التصميم الجاهز «'+label+'» نسخةً أولى لمشروعك؛ راجعه وعدّله كما تريد. لم يُستدعَ الذكاء الاصطناعي، ولم يُحسب من تصاميمك.'
      +(waiting?' وما كتبته ينتظرك في مشروع «'+waiting+'».':''));
  }
  return {
    sync,
    async load(){
      try{const data=await fetchExamples();ids=(Array.isArray(data.examples)?data.examples:[]).map(e=>e?.id).filter(id=>typeof id==='string');}
      catch(e){ids=[];}
      sync();
    },
    open(starter){
      return run(async()=>{
        const {id,label}=starter,from=project(),own=editor()?.hasOwn(starter)===true;
        if(!state()?.head&&!running()&&!own){await here({id,label});land();return;}
        if(running()&&!await confirm('تصميمك في مشروع «'+from.name+'» ما زال جاريًا؛ يكتمل ويُحفظ فيه ولو فتحت غيره. يُفتح المثال في مشروع جديد باسم «مثال: '+label+'»، ويبقى أعلى الصفحة زر يعيدك إلى تصميمك.','افتح المثال في مشروع جديد','فتح «'+label+'» وتصميمك جارٍ؟')){
          status('بقيت في مشروعك، وتصميمك مستمر.');return;}
        status('جارٍ إنشاء مشروع جديد للمثال «'+label+'»؛ مشروعك الحالي لا يتغيّر…');
        const made=await create(('مثال: '+label).slice(0,200));
        // Asked again: the design may have ended while the question was open.
        if(running())leftRunning(from);
        keep(READY_KEY,{id,label,project:made?.id,...(own&&!running()?{from:from.name}:{})});
        location.reload();
      });
    },
    // The example chosen in the project left behind, taken by the new project it opened.
    async pending(){
      const next=kept(READY_KEY);keep(READY_KEY,null);
      if(!next||typeof next.id!=='string'||next.project!==project().id||state()?.head||running())return false;
      // A draft can be restored (or typed while the project loads) after the first decision.
      if(editor()?.hasOwn()){
        status('احتفظنا بوصفك ومدخلاتك في هذا المشروع. اختر المثال مرة أخرى لفتحه في مشروع مستقل.');
        return false;
      }
      await run(()=>here({id:next.id,label:text(next.label,120)},text(next.from,200)));
      return true;
    },
  };
}
