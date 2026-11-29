import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

// Audit 2026-11-29 (UXF-02): on the guest page a villa brief, even the product's
// own «فيلا عائلية» example, ended in a roof-engine error ('أضف غرفاً أو مناطق…').
// The generator on the device draws apartment buildings and warehouses; any other
// building is now invited to the AI designer, free with an account, and the brief
// the visitor wrote is carried into the signed-in description.
const guest=fs.readFileSync('public/app/ui/guest-workspace.js','utf8');
const line=guest.split('\n').find(l=>l.includes('const OTHER_BUILDING ='));
assert.ok(line,'the building test is found');
const OTHER_BUILDING=vm.runInNewContext(line.replace('const OTHER_BUILDING =','').trim().replace(/;$/,''));
for(const brief of ['فيلا دورين على أرض ٢٠×٣٠','فيلا عائلية: مجلس رجال ومطبخ','بيت شعبي','منزل صغير','دوبلكس','استراحة ومسبح','مدرسة ابتدائية','عيادة أسنان'])
  assert.ok(OTHER_BUILDING.test(brief),brief);
for(const brief of ['عمارة سكنية ٣ أدوار، شقتان بكل دور','مستودع ٤٠×٦٠ ارتفاع ١٢ م'])
  assert.ok(!OTHER_BUILDING.test(brief),'the device still draws: '+brief);
console.log('PASS: villas, houses and other buildings are told apart from what the device draws');

const start=guest.indexOf('  const designerInvite = brief => {'),end=guest.indexOf('\n  };\n',start)+5;
assert.ok(start>0&&end>start,'the invitation is found');
const store=new Map(),made=[];
const feedback={after:node=>made.push(node)};
const context=vm.createContext({feedback,inviteLink:null,
  feedbackMessage:text=>{context.message=text;},
  sessionStorage:{setItem:(k,v)=>store.set(k,v)},
  document:{getElementById:()=>null,createElement:tag=>({tag})}});
vm.runInContext(guest.slice(start,end).replace('const designerInvite','globalThis.designerInvite'),context);
context.designerInvite('فيلا عائلية: مجلس رجال ومطبخ');
assert.match(context.message,/يرسم المولّد على جهازك العمائر السكنية والمستودعات فقط/);
assert.ok(!/ROOF|السطح/.test(context.message),'no engine wording');
assert.equal(store.get('acs_carry_brief'),'فيلا عائلية: مجلس رجال ومطبخ');
assert.deepEqual(made.map(n=>[n.id,n.href,n.textContent]),[['guestDesignerInvite','/?signin=1','سجّل مجانًا وصمّم بوصفك']]);
console.log('PASS: the visitor is invited to sign up, and the brief is kept for the designer');

const workspace=fs.readFileSync('public/app/ui/connected-workspace.mjs','utf8');
assert.ok(workspace.includes("const carried=sessionStorage.getItem('acs_carry_brief')"),'the signed-in page reads the carried brief');
assert.ok(workspace.includes("if(carried&&brief&&!brief.value.trim()){brief.value=carried;"),'only into an empty description');
assert.ok(workspace.includes("sessionStorage.removeItem('acs_carry_brief')"),'and only once');
console.log('PASS: the carried brief fills an empty description once');
