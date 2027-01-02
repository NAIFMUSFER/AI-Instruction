import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import { OTHER_BUILDING } from '../../public/app/generated/building-words.mjs';

// Audit 2026-11-29 (UXF-02): on the guest page a villa brief, even the product's
// own «فيلا عائلية» example, ended in a roof-engine error ('أضف غرفاً أو مناطق…').
// The generator on the device draws apartment buildings and warehouses; any other
// building is now invited to the AI designer, free with an account, and the brief
// the visitor wrote is carried into the signed-in description.
const guest=fs.readFileSync('public/app/ui/guest-workspace.js','utf8');
// The words are the server's list (acs_programs.json building_words), imported as the page imports them.
assert.ok(guest.includes("import { OTHER_BUILDING } from '../generated/building-words.mjs';"),'the visitor page reads the shared list');
for(const brief of ['فيلا دورين على أرض ٢٠×٣٠','فيلا عائلية: مجلس رجال ومطبخ','بيت شعبي','منزل صغير','دوبلكس','استراحة ومسبح','مدرسة ابتدائية','عيادة أسنان',
  'مسجد جامع لـ500 مصلٍ','قصر أفراح بقسم رجال وقسم نساء','فرع بنك مع قسم كبار العملاء','معرض سيارات مع ورشة','مبنى مكاتب أربعة أدوار'])
  assert.ok(OTHER_BUILDING.test(brief),brief);
for(const brief of ['عمارة سكنية ٣ أدوار، شقتان بكل دور','مستودع ٤٠×٦٠ ارتفاع ١٢ م','مستودع تبريد ٣٠×٤٠','مكتبة في الدور الأرضي','جامعة'])
  assert.ok(!OTHER_BUILDING.test(brief),'the device still draws: '+brief);
console.log('PASS: villas, houses and other buildings are told apart from what the device draws');

const start=guest.indexOf('  const designerInvite = brief => {'),end=guest.indexOf('\n  };\n',start)+5;
assert.ok(start>0&&end>start,'the invitation is found');
const invite=innerWidth=>{
  const store=new Map(),kept=new Map(),made=[],panel=[],focused=[];
  const feedback={after:node=>made.push(node)};
  const context=vm.createContext({feedback,inviteLink:null,innerWidth,
    A:{setProjectPanelOpen:open=>panel.push(open)},
    feedbackMessage:text=>{context.message=text;},
    sessionStorage:{removeItem:k=>store.delete(k),setItem:(k,v)=>store.set(k,v)},localStorage:{setItem:(k,v)=>kept.set(k,v)},Date,JSON,
    document:{getElementById:()=>null,createElement:tag=>({tag,focus(){focused.push(this.id);}})}});
  vm.runInContext(guest.slice(start,end).replace('const designerInvite','globalThis.designerInvite'),context);
  context.designerInvite('فيلا عائلية: مجلس رجال ومطبخ');
  return {context,store,kept,made,panel,focused};
};
const wide=invite(1440);
assert.match(wide.context.message,/يرسم المولّد على جهازك العمائر السكنية والمستودعات فقط/);
assert.ok(!/ROOF|السطح/.test(wide.context.message),'no engine wording');
assert.equal(wide.store.size+wide.kept.size,0,'no carry until sign-in is actually chosen');
assert.deepEqual(wide.made.map(n=>[n.id,n.href,n.textContent]),[['guestDesignerInvite','/?signin=1','سجّل مجانًا وصمّم بوصفك']]);
assert.deepEqual([wide.panel,wide.focused],[[],[]],'beside the model, the project panel stays as it is');
console.log('PASS: the visitor is invited to sign up, and the brief is kept for the designer');

// On a phone the open project sheet covered the banner: one cut line and no way on.
const phone=invite(393);
assert.deepEqual(phone.panel,[false],'the sheet closes');
assert.deepEqual(phone.focused,['guestDesignerInvite'],'and the way on takes the focus');
assert.equal(phone.store.size+phone.kept.size,0);
console.log('PASS: on a phone the invitation is shown, not hidden under the project sheet');

// The owner's phone, 2026-12-04: «مجلس 5×4، غرفة نوم 4×4، مطبخ 3×4، حمام 2×3» was drawn as
// the rooms in a row, repeated on every storey above a lobby nobody asked for, each with a
// door opening onto a drop. A list of rooms is no longer drawn on the device: the generator
// says what it draws, and the page invites whatever it has no plan for, named or not.
const wiring=fs.readFileSync('public/app/ui/workspace-ui-wiring.js','utf8');
const from=wiring.indexOf('function buildLocal(txt,W,D,nF,form=localFormValues(),resize=null){'),to=wiring.indexOf("document.getElementById('genText').onclick");
assert.ok(from>0&&to>from,'the local generator is found');
const local=wiring.slice(from,to);
assert.ok(!local.includes('parseDescription('),'a list of rooms is not packed into a building');
assert.match(local,/error\.code='LOCAL_PROGRAM_UNSUPPORTED';\s*throw error;\s*}\s*$/,'what the device cannot design ends in a named refusal');
assert.match(local,/يرسم المولّد على جهازك العمائر السكنية والمستودعات فقط/);
assert.ok(wiring.includes("||error.code==='LOCAL_PROGRAM_UNSUPPORTED')return error.message;"),'the refusal is shown in its own words');
assert.ok(wiring.includes("unsupported:error.code==='LOCAL_PROGRAM_UNSUPPORTED'"),'and the page is told which refusal it was');
assert.ok(guest.includes('if (result?.unsupported || OTHER_BUILDING.test(brief)) { refusal(() => designerInvite(brief)); return; }'),'the invitation answers it');
// Review 2026-12-08 (FM-6): said once (the status line under the form points to the bar
// instead of repeating it), and gone when the next request starts.
const once=guest.slice(guest.indexOf('  const refusal = show => {'),guest.indexOf("  window.addEventListener('acs:local-generation'"));
assert.ok(once.includes("$('status').textContent = 'لم يُرسم شيء: السبب في الشريط أعلى الصفحة.';"),'the status line points to the bar');
// Visitor check 2026-12-29: on a phone the open sheet covered the bar, and the reason stood small at its foot with nothing to
// press. The sheet closes, the bar says it, and the first way on takes the focus.
assert.ok(once.includes("if (innerWidth <= 820 && !document.querySelector('#left .guest-preview-route')?.offsetParent) {\n      A.setProjectPanelOpen?.(false);\n      (inviteLink || $('guestNext').firstElementChild)?.focus?.();"),'on a phone the bar is in view, with its way on');
assert.ok(once.includes("if (refusalShown && event.target?.closest?.('#genText')) { refusalShown = false; refusedText = ''; feedbackMessage(''); $('status').textContent = briefGuide; }")&&once.includes('}, true);'),
  'a new request clears it before the generator answers (capture phase)');
assert.ok(guest.includes('refusal(() => { designerInvite(brief); feedback.textContent = result.message; });'),'a size this layout cannot draw, the same way');
for(const brief of ['مجلس 5×4، غرفة نوم 4×4، مطبخ 3×4، حمام 2×3','مبنى من أربعة أدوار على أرض ٢٠×٣٠'])
  assert.ok(!OTHER_BUILDING.test(brief),'invited by the refusal, not by its name: '+brief);
console.log('PASS: a list of rooms is refused by name and invited, never drawn as a row of boxes');

// The page no longer asks for what the device cannot draw.
assert.ok(!guest.includes('اكتب وصف بيتك'),'the device is not offered as a house designer');
assert.ok(guest.includes('<b>اكتب وصف مبناك</b><span>عمارة سكنية أو مستودع بكلماتك، ونرسم المخطط والمجسّم على جهازك.</span>'));
assert.ok(guest.includes('<a id="guestDesignHome" class="guest-way" href="/?signin=1"><b>صمّم بيتك أو فيلتك</b>'),'a house has its own way in from the start');
assert.ok(guest.includes("dwelling.textContent = 'عمارة سكنية'"),'the building list names what the device draws');
console.log('PASS: the start sheet says what the device draws and where a house is designed');

const workspace=fs.readFileSync('public/app/ui/connected-workspace.mjs','utf8');
assert.ok(workspace.includes('const offerGuest=bindGuestBrief(projectId);'),'the signed-in page claims a transfer for its opening project');
// Test the live offer and its acceptance callback independently. Merely
// displaying an offer must not select a design path or start the designer.
const offerCode=workspace.match(/offerGuest\?\.\(briefEditor,\(\)=>\{[\s\S]*?\n\s*\}\);/u)?.[0];
assert.ok(offerCode,'the signed-in page offers the transfer explicitly');
for(const enabled of [true,false,undefined]){
  const calls=[], editor={}, state={designer_enabled:enabled};
  let accept;
  vm.runInNewContext(offerCode,{
    briefEditor:editor,state,
    offerGuest:(actual,next)=>{assert.equal(actual,editor);accept=next;},
    quickOpen:flag=>calls.push(['quick',flag]),
    editRequest:()=>calls.push(['edit'])
  });
  assert.deepEqual(calls,[],'no action until the owner accepts');
  assert.equal(typeof accept,'function');
  accept();
  assert.deepEqual(calls,enabled===true?[['quick',false],['edit']]:[['edit']]);
}
const transfer=fs.readFileSync('public/app/ui/guest-brief-transfer.mjs','utf8').replaceAll('export function','function');
const readCarry=({session,local,stamp=JSON.stringify({at:Date.now()}),opener})=>{
  const stores={session:new Map(session?[['acs_carry_brief',session],['acs_carry_origin',stamp]]:[]),local:new Map(local?[['acs_carry_brief',local]]:[])};
  const storage=map=>({getItem:k=>map.has(k)?map.get(k):null,removeItem:k=>map.delete(k)});
  const context=vm.createContext({sessionStorage:storage(stores.session),localStorage:storage(stores.local),JSON,Date,Number,opener});
  vm.runInContext(transfer,context);
  const brief=context.takeGuestBrief()?.text||'';
  assert.equal(context.takeGuestBrief(),null,'cannot replay the same transfer');
  return {brief,left:stores.session.size+stores.local.size};
};
for(const stamp of [null,'{','{}',JSON.stringify({at:Date.now()-16*60*1000}),JSON.stringify({at:Date.now()+60*1000}),JSON.stringify({at:Date.now(),entry:'foreign'})]){
  assert.deepEqual(readCarry({session:'وصف',stamp}),{brief:'',left:0},'expired, future, unrelated or damaged stamp');
}
assert.deepEqual(readCarry({session:'وصف',opener:{}}),{brief:'',left:0},'a copied window cannot use the transfer');
assert.deepEqual(readCarry({session:'عمارة على أرض ٢٠×٢٥'}),{brief:'عمارة على أرض ٢٠×٢٥',left:0});
assert.deepEqual(readCarry({local:JSON.stringify({brief:'عمارة على أرض ٢٠×٢٥',at:Date.now()-3600e3})}),{brief:'',left:0},'an unrelated tab must not consume the brief');
assert.deepEqual(readCarry({local:JSON.stringify({brief:'قديم',at:Date.now()-2*864e5})}),{brief:'',left:0},'a copy older than a day is dropped');
assert.deepEqual(readCarry({local:'{not json'}),{brief:'',left:0},'a damaged copy is dropped');
assert.deepEqual(readCarry({}),{brief:'',left:0});
console.log('PASS: the sign-in tab claims a recent brief only once, without any cross-tab fallback');

// Outside check 2026-12-29: the sign-in card says a description is waiting only when the project
// will take it. The two rules are written apart (the card is drawn before any module loads), so
// they answer the same cases here.
{
  const guard=fs.readFileSync('public/app/boot/engine-guard.js','utf8');
  const from=guard.indexOf('  var CARRY_KEY='),to=guard.indexOf('  function showKept(){',from);
  assert.ok(from>0&&to>from,'the card\'s own check is found');
  const site='https://acs.test',entry=(key,url)=>({key,url:site+url});
  const written=entry('w','/?guest=1'),card=entry('c','/?signin=1&signup=1'),now=entry('n','/?signin=1');
  const cases=[
    ['the card he opened from his description',[written,card],{},true],
    ['sign-in after sign-up',[written,card,now],{},true],
    ['he read the terms first',[written,card,entry('t','/terms.html'),now],{},true],
    ['he read the prices and the help first',[written,card,entry('t','/pricing.html'),entry('h','/help.html'),now],{},true],
    ['the same pages by their published names',[written,card,entry('t','/terms'),entry('p','/privacy#contact'),entry('r','/pricing'),entry('h','/help'),now],{},true],
    ['he went back to the first page before its studio opened',[written,card,entry('t','/pricing.html'),entry('h','/?intro=1'),now],{},true],
    ['a page of another kind lies between',[written,card,entry('x','/plan-review?token=1'),now],{},false],
    ['a tab that never held the description',[now],{},false],
    ['back from Google with the answer to his own request',[now],{google:77,trip:77},true],
    ['another answer from Google',[now],{google:77,trip:78},false],
    ['a request to Google that never came back',[now],{google:77,trip:0},false],
    ['no list of pages in this browser',null,{},true],
    ['a window opened by another page',[written,card],{opener:{}},false],
    ['sixteen minutes ago',[written,card],{age:16*60*1000},false],
    ['a time still to come',[written,card],{age:-60*1000},false]];
  for(const [name,entries,{google,trip=0,opener,age=0},taken] of cases){
    const store=new Map([['acs_carry_brief','فيلا'],['acs_carry_origin',JSON.stringify({at:Date.now()-age,entry:entries?'w':undefined,google})]]);
    const context=vm.createContext({JSON,Date,Number,URL,opener,guestEntry:false,officialSignin:'',ACS_AUTH:{googleTrip:()=>trip},
      navigation:entries?{entries:()=>entries,currentEntry:{index:entries.length-1}}:undefined,
      sessionStorage:{getItem:k=>store.get(k)??null,removeItem:k=>store.delete(k)},localStorage:{removeItem(){}}});
    context.window=context;
    vm.runInContext(guard.slice(from,to)+'\ngoogleTrip='+trip+';',context);
    const left=vm.runInContext('carriedFor()',context);
    assert.equal(left>0&&left<=15*60*1000,taken,name+': what the card says');
    assert.equal(store.size,2,name+': the card uses nothing up');
    vm.runInContext(transfer,context);
    assert.equal(context.takeGuestBrief()?.text==='فيلا',taken,name+': what the project takes');
  }
  console.log('PASS: the card says a description is kept exactly when the project will take it');
}

// Audit UXF-08: a visitor who wrote a brief and signed up from the top «دخول» or the ways
// list lost it; only the designer's invitation carried it. Any sign-in link now does, unless
// it opens an example; an empty box carries nothing, and other links are left alone.
{
  const from=guest.indexOf('  // Audit UXF-08'),to=guest.indexOf("  const upload = $('impFile');",from);
  assert.ok(from>0&&to>from,'the sign-in carry is found');
  const run=(brief,href,options={})=>{
    const store=new Map(),kept=new Map(),edits=[];let listener=null;
    const link={getAttribute:()=>href};
    const context=vm.createContext({Date,JSON,feedbackMessage:assert.fail,
      $:id=>id==='descText'?{value:brief,addEventListener:(type,fn)=>{assert.equal(type,'input');if(options.edited)edits.push(fn);}}:null,copySteps:()=>[],writeAgain:()=>{},
      sessionStorage:{removeItem:k=>store.delete(k),setItem:(k,v)=>store.set(k,v)},localStorage:{getItem:k=>options.account&&k==='acs_supabase_session_v1'?'{}':null,setItem:(k,v)=>kept.set(k,v)},
      document:{addEventListener:(type,fn,capture)=>{assert.equal(type,'click');assert.equal(capture,true,'it runs before the link leaves');listener=fn;}}});
    vm.runInContext(transfer,context);
    vm.runInContext(guest.slice(from,to),context);
    if(options.refused) vm.runInContext('refusedText='+JSON.stringify(options.refused),context);
    for(const edited of edits) edited();
    listener({...options,target:{closest:selector=>href&&href.startsWith('/?signin=1')&&selector==='a[href^="/?signin=1"]'?link:null}});
    return {store,kept};
  };
  const top=run('  فيلا دورين: مجلس رجال ومطبخ مفتوح  ','/?signin=1');
  assert.equal(top.store.get('acs_carry_brief'),'فيلا دورين: مجلس رجال ومطبخ مفتوح');
  assert.ok(JSON.parse(top.store.get('acs_carry_origin')).at>0,'time-bound');
  // An account already open in this browser may be another person's: its project asks before it takes the words.
  assert.deepEqual([false,true].map(account=>JSON.parse(run('فيلا','/?signin=1',{account}).store.get('acs_carry_origin')).open),[false,true]);
  for(const modified of [{ctrlKey:true},{metaKey:true},{shiftKey:true},{button:1},{defaultPrevented:true}]){
    assert.equal(run('وصف','/?signin=1',modified).store.size,0,'opening another tab leaves no copy in this one');
  }
  assert.equal(top.kept.size,0,'nothing in shared storage');
  assert.equal(run('عمارة سكنية','/?signin=1&signup=1').store.get('acs_carry_brief'),'عمارة سكنية','«ابدأ مجانًا» carries it too');
  assert.equal(run('عمارة سكنية','/?signin=1&example=apartment-20x25').store.size,0,'a link that opens an example carries none');
  assert.equal(run('   ','/?signin=1').store.size,0,'an empty box carries nothing');
  assert.equal(run('عمارة سكنية','/privacy/').store.size,0,'other links are left alone');
  // After a refused change the box holds the change alone: his description goes with it, until he writes again.
  const whole='عمارة 18 في 22 متر\nالتعديل المطلوب: كبّر المجلس';
  assert.equal(run('كبّر المجلس','/?signin=1&signup=1',{refused:whole}).store.get('acs_carry_brief'),whole,'never the change alone');
  assert.equal(run('فيلا دورين','/?signin=1',{refused:whole,edited:true}).store.get('acs_carry_brief'),'فيلا دورين','what he writes next is his brief');
  const long='x'.repeat(9000)+' بدون مسبح';
  assert.equal(run(long,'/?signin=1').store.get('acs_carry_brief'),long,'the trailing constraint survives sign-in');
  console.log('PASS: a brief written before any sign-in link reaches the designer (audit UXF-08)');
}
