// What step 1 keeps on this device for a project, and how its boxes are filled from it. A project
// is opened, emptied or left through here, so a box can not keep what was typed for another one
// (audit 25 Dec 2026, field_links#4).
//
// What he typed: the description with its own boxes and table, the rooms' boxes, the land's boxes.
export const draftParts=key=>['',':residential',':plot'].map(part=>key+part);
export function hasDraft(key){return draftParts(key).some(k=>{try{return localStorage.getItem(k)!==null;}catch(e){return false;}});}
// With them go the card of the smart reading and the building type chosen for that description.
export function dropDraft(key){for(const k of [...draftParts(key),key+':program',key+':type'])try{localStorage.removeItem(k);}catch(e){}}

const isSelect=node=>node.tagName==='SELECT';
// What the box says before anyone touches it, as the page was written.
function blank(node){
  if(node.type==='checkbox')return node.defaultChecked===true;
  if(isSelect(node)){const options=[...node.options||[]];return (options.find(o=>o.defaultSelected)||options[0]||node).value??'';}
  return node.defaultValue??'';
}
const held=node=>node.type==='checkbox'?node.checked===true:node.value??'';
function put(node,value){
  if(node.type==='checkbox'){node.checked=value===true;return;}
  if(typeof value!=='string')return;
  node.value=value;
  // A choice the list no longer has leaves the list on its first word, not on nothing.
  if(isSelect(node)&&node.options?.length&&node.value!==value)node.value=blank(node);
}
// Every box back to its blank, then to what the draft holds. saved null: the blanks alone.
export function restoreFields($,ids,saved){
  for(const id of ids){const node=$(id);if(!node)continue;put(node,blank(node));if(saved&&typeof saved==='object'&&id in saved)put(node,saved[id]);}
}
// The boxes that hold something other than their blank.
export function typedFields($,ids){return ids.filter(id=>{const node=$(id);return node&&String(held(node)).trim()!==String(blank(node));});}

// Step 1 stays open while a design runs, and nothing said that what is changed there is not in it
// (audit 25 Dec 2026, member_journey#2). What the run was started with is remembered with the job
// (one text of every box), so the change is said when there is one, and only then.
const NOT_WORDS=/^cw(?:Confirmed|StartMode|Floor|Plan|Source)/;
const RUNNING={
  design:'يجري الآن تصميم بوصفك كما كان عند البدء. ما تغيّره هنا الآن لا يدخل فيه، ويبقى محفوظًا لتصميم جديد.',
  read_plan:'تجري الآن قراءة مخططك. ما تغيّره هنا الآن لا يدخل فيها، ويبقى محفوظًا لتصميم جديد.',
  chat_edit:'يجري الآن تنفيذ تعديلك على المخطط. ما تغيّره هنا الآن لا يدخل فيه، ويبقى محفوظًا لتصميم جديد.',
};
const CHANGED='غيّرت الوصف أو الخانات بعد البدء، وما غيّرته ليس في النسخة الجديدة. هو محفوظ هنا: ابدأ تصميمًا جديدًا إن أردته.';
export const CHANGED_AFTER=' غيّرت الوصف أو الخانات أثناء العمل، وما غيّرته ليس في هذه النسخة؛ هو محفوظ في الخطوة 1 لتصميم جديد.';
export const OTHER_WORDS=' بدأ هذا التصميم من جهاز آخر، فوضعنا وصفه في الخطوة 1 بدل الوصف الذي كان محفوظًا هنا.';
export function createRunWords(form,line){
  let words=null,touched=false,on=false,last=null;
  const stamp=()=>JSON.stringify([...form.querySelectorAll('input,select,textarea')].filter(n=>n.type!=='file'&&!NOT_WORDS.test(n.id))
    .map(n=>[n.id,typeof held(n)==='string'?held(n).replace(/\s+/g,' ').trim():held(n)]).filter(([,v])=>v!==''&&v!==false));
  const say=text=>{line.textContent=text;line.hidden=!text;};
  for(const kind of ['input','change'])form.addEventListener(kind,()=>{if(on)touched=true;});
  return {
    // given: what the job was started with, when this browser started it. Returns what to keep with the job.
    begin(kind,given=null){on=true;touched=false;last=null;words=typeof given==='string'?given:null;
      const started=words??stamp();if(words!==null)touched=started!==stamp();
      words={started,own:typeof given==='string'};say(RUNNING[kind]||RUNNING.design);return started;},
    // This browser starts the job now: its words are the ones on the page.
    start(kind){return this.begin(kind,stamp());},
    // A resumed run goes on with the words of the run before it.
    resume(kind){const before=last;return this.begin(kind,before??stamp());},
    // 'changed': he typed here after the start; 'other': the run came from elsewhere, with words this
    // browser does not hold; 'same': the words here are the version's own.
    end(done){if(!on)return 'same';on=false;last=words.started;
      const changed=touched&&stamp()!==words.started;say(done&&changed?CHANGED:'');
      return changed?'changed':words.own?'same':'other';},
    // Another project, version or description is in the boxes now.
    clear(){on=false;last=null;say('');},
  };
}
