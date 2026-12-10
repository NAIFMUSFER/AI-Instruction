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
    sessionStorage:{setItem:(k,v)=>store.set(k,v)},localStorage:{setItem:(k,v)=>kept.set(k,v)},Date,JSON,
    document:{getElementById:()=>null,createElement:tag=>({tag,focus(){focused.push(this.id);}})}});
  vm.runInContext(guest.slice(start,end).replace('const designerInvite','globalThis.designerInvite'),context);
  context.designerInvite('فيلا عائلية: مجلس رجال ومطبخ');
  return {context,store,kept,made,panel,focused};
};
const wide=invite(1440);
assert.match(wide.context.message,/يرسم المولّد على جهازك العمائر السكنية والمستودعات فقط/);
assert.ok(!/ROOF|السطح/.test(wide.context.message),'no engine wording');
assert.equal(wide.store.get('acs_carry_brief'),'فيلا عائلية: مجلس رجال ومطبخ');
// Round 4, C: a sign-up confirmed from the e-mail opens a new tab, where this tab's session
// storage is gone; a dated copy in local storage carries the brief there for one day.
const keptBrief=JSON.parse(wide.kept.get('acs_carry_brief'));
assert.equal(keptBrief.brief,'فيلا عائلية: مجلس رجال ومطبخ');
assert.ok(Math.abs(Date.now()-keptBrief.at)<60e3,'the copy is dated');
assert.deepEqual(wide.made.map(n=>[n.id,n.href,n.textContent]),[['guestDesignerInvite','/?signin=1','سجّل مجانًا وصمّم بوصفك']]);
assert.deepEqual([wide.panel,wide.focused],[[],[]],'beside the model, the project panel stays as it is');
console.log('PASS: the visitor is invited to sign up, and the brief is kept for the designer');

// On a phone the open project sheet covered the banner: one cut line and no way on.
const phone=invite(393);
assert.deepEqual(phone.panel,[false],'the sheet closes');
assert.deepEqual(phone.focused,['guestDesignerInvite'],'and the way on takes the focus');
assert.equal(phone.store.get('acs_carry_brief'),'فيلا عائلية: مجلس رجال ومطبخ');
console.log('PASS: on a phone the invitation is shown, not hidden under the project sheet');

// The owner's phone, 2026-12-04: «مجلس 5×4، غرفة نوم 4×4، مطبخ 3×4، حمام 2×3» was drawn as
// the rooms in a row, repeated on every storey above a lobby nobody asked for, each with a
// door opening onto a drop. A list of rooms is no longer drawn on the device: the generator
// says what it draws, and the page invites whatever it has no plan for, named or not.
const wiring=fs.readFileSync('public/app/ui/workspace-ui-wiring.js','utf8');
const from=wiring.indexOf('function buildLocal(txt,W,D,nF,form=localFormValues()){'),to=wiring.indexOf("document.getElementById('genText').onclick");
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
assert.ok(once.includes("? 'لم يُرسم شيء: ' + reason : 'لم يُرسم شيء: السبب في الشريط أعلى الصفحة.';"),'the status line points to the bar');
// Re-verify 2026-12-09 (N6): on a phone the open sheet covers the bar, so the sheet's own
// line says the reason; an invite closes the sheet, so it points to the bar there.
assert.ok(once.includes("innerWidth <= 820 && reason && !inviteLink"),'on a phone the reason is said in the sheet');
assert.ok(once.includes("if (refusalShown && event.target?.closest?.('#genText')) { refusalShown = false; feedbackMessage(''); }")&&once.includes('}, true);'),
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
assert.ok(workspace.includes("const carried=carriedBrief(),brief=$('cwBrief');"),'the signed-in page reads the carried brief');
assert.ok(workspace.includes("if(carried&&brief&&!brief.value.trim()){brief.value=carried;"),'only into an empty description');
// Round 4, C: read from this tab or, for one day, from the tab a confirmation e-mail opened; read once.
const carryFrom=workspace.indexOf('function carriedBrief(){'),carryTo=workspace.indexOf('\n}\n',carryFrom)+3;
assert.ok(carryFrom>0&&carryTo>carryFrom,'the carried brief is read in one place');
const readCarry=({session,local})=>{
  const stores={session:new Map(session?[['acs_carry_brief',session]]:[]),local:new Map(local?[['acs_carry_brief',local]]:[])};
  const storage=map=>({getItem:k=>map.has(k)?map.get(k):null,removeItem:k=>map.delete(k)});
  const context=vm.createContext({sessionStorage:storage(stores.session),localStorage:storage(stores.local),JSON,Date,Number});
  vm.runInContext(workspace.slice(carryFrom,carryTo).replace('function carriedBrief','globalThis.carriedBrief=function'),context);
  return {brief:context.carriedBrief(),left:stores.session.size+stores.local.size};
};
assert.deepEqual(readCarry({session:'عمارة على أرض ٢٠×٢٥'}),{brief:'عمارة على أرض ٢٠×٢٥',left:0});
assert.deepEqual(readCarry({local:JSON.stringify({brief:'عمارة على أرض ٢٠×٢٥',at:Date.now()-3600e3})}),{brief:'عمارة على أرض ٢٠×٢٥',left:0},'the tab opened from the e-mail');
assert.deepEqual(readCarry({local:JSON.stringify({brief:'قديم',at:Date.now()-2*864e5})}),{brief:'',left:0},'a copy older than a day is dropped');
assert.deepEqual(readCarry({local:'{not json'}),{brief:'',left:0},'a damaged copy is dropped');
assert.deepEqual(readCarry({}),{brief:'',left:0});
console.log('PASS: the carried brief fills an empty description once, in this tab or the one a confirmation e-mail opens');

// Audit UXF-08: a visitor who wrote a brief and signed up from the top «دخول» or the ways
// list lost it; only the designer's invitation carried it. Any sign-in link now does, unless
// it opens an example; an empty box carries nothing, and other links are left alone.
{
  const from=guest.indexOf('  // Audit UXF-08'),to=guest.indexOf("  const upload = $('impFile');",from);
  assert.ok(from>0&&to>from,'the sign-in carry is found');
  const run=(brief,href)=>{
    const store=new Map(),kept=new Map();let listener=null;
    const link={getAttribute:()=>href};
    const context=vm.createContext({Date,JSON,
      $:id=>id==='descText'?{value:brief}:null,
      sessionStorage:{setItem:(k,v)=>store.set(k,v)},localStorage:{setItem:(k,v)=>kept.set(k,v)},
      document:{addEventListener:(type,fn,capture)=>{assert.equal(type,'click');assert.equal(capture,true,'it runs before the link leaves');listener=fn;}}});
    vm.runInContext(guest.slice(from,to),context);
    listener({target:{closest:selector=>href&&href.startsWith('/?signin=1')&&selector==='a[href^="/?signin=1"]'?link:null}});
    return {store,kept};
  };
  const top=run('  فيلا دورين: مجلس رجال ومطبخ مفتوح  ','/?signin=1');
  assert.equal(top.store.get('acs_carry_brief'),'فيلا دورين: مجلس رجال ومطبخ مفتوح');
  assert.equal(JSON.parse(top.kept.get('acs_carry_brief')).brief,'فيلا دورين: مجلس رجال ومطبخ مفتوح','a dated copy for the confirmation e-mail tab');
  assert.equal(run('عمارة سكنية','/?signin=1&signup=1').store.get('acs_carry_brief'),'عمارة سكنية','«ابدأ مجانًا» carries it too');
  assert.equal(run('عمارة سكنية','/?signin=1&example=apartment-20x25').store.size,0,'a link that opens an example carries none');
  assert.equal(run('   ','/?signin=1').store.size,0,'an empty box carries nothing');
  assert.equal(run('عمارة سكنية','/privacy/').store.size,0,'other links are left alone');
  assert.equal(run('x'.repeat(9000),'/?signin=1').store.get('acs_carry_brief').length,8000,'held to the designer brief size');
  console.log('PASS: a brief written before any sign-in link reaches the designer (audit UXF-08)');
}
