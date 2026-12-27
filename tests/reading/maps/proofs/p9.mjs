import {page,store,El} from './fake.mjs';
const A='/home/user/wt/r1/public/app/';
const {createBuildingType}=await import(A+'ui/building-type.mjs');const {createBriefEditor}=await import(A+'ui/brief-review.mjs');
store.clear();const p=page();p.$('cwBriefForm').prepend(new El('h2'));const ed=createBriefEditor(p.root,{storageKey:()=>'k',onError:()=>{}});
const t=createBuildingType(p.root,{storageKey:()=>'k'});t.update({designer_enabled:true});
for(const text of ['نبي مبنى جنب مدرسة عيالي فيه مجلس وصالة ومطبخ وغرف نوم']){p.$('cwBrief').value='';p.root.querySelector('[data-type="villa"]').click();p.$('cwBrief').value='';p.type('نبي');const b=t.chosen();p.type(text);
 console.log('# T1b pressed فيلا then wrote:',text,'\n  ',b,'→',t.chosen(),'|',p.$('cwTypeRoute').textContent,'|',t.line(),'| asks before start:',t.ask());}
