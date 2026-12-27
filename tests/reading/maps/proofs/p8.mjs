import {page,store,El} from './fake.mjs';
const A='/home/user/wt/r1/public/app/';
const {createBuildingType,typeToAsk}=await import(A+'ui/building-type.mjs');const {createResidentialOptions}=await import(A+'ui/residential-options.mjs');const {createBriefEditor}=await import(A+'ui/brief-review.mjs');const {typedLines}=await import(A+'core/typed-lines.mjs');
const start=()=>{store.clear();const p=page();const h=new El('h2');p.$('cwBriefForm').prepend(h);p.$('cwBriefForm').id='cwBriefForm';p.root.append(Object.assign(new El('div'),{dataset:{stepPanel:'2'}}));return p;};
// T1 his pressed type is set aside by a word
for(const text of ['مبنى مكاتب من دورين، وصالة استقبال، وجنبنا مدرسة بنات','نبي فيلا دورين فيها مجلس، والأرض جنب مدرسة عيالي']){
  const p=start();const ed=createBriefEditor(p.root,{storageKey:()=>'k',onError:e=>console.log('ERR',e.message)});let asked='';
  const t=createBuildingType(p.root,{storageKey:()=>'k',onAsk:m=>asked=m});t.update({designer_enabled:true});
  for(const pick of ['villa','office']){p.$('cwBrief').value='';p.$('cwBrief').dispatchEvent(new Event('input'));
   p.root.querySelector('[data-type="'+pick+'"]').click();const before=t.chosen();p.type(text);
   console.log('# T1 pressed',pick,'then wrote:',text,'\n   chosen',before,'→',t.chosen(),'| form type',p.$('cwType').value,'| note:',p.$('cwTypeRoute').hidden?'':p.$('cwTypeRoute').textContent,'| confirm line:',t.line());}
}
// T2 a question that stops both starts
for(const text of ['استراحة عائلية فيها مجلس، جنب مستودع أخوي','بيت لعائلتي فيه مجلس وصالة وعيادة قريبة منا']){const a=typeToAsk(text,null,false);console.log('# T2',text,'→',a?'STOPS, asks '+a.type+'/'+a.runner_up:'starts');}
// R1 «اقرأ الأرقام من وصفي» over typed villa boxes
{const p=start();const ed=createBriefEditor(p.root,{storageKey:()=>'k',onError:e=>console.log('ERR',e.message)});
 for(const id of ['cwUnits','cwUnitsScope','cwCity','cwBedrooms','cwBathrooms'])p.$(id)?.remove();for(const id of ['cwStreet','cwPlotParking']){const n=new El('select');n.id=id;n.value=id==='cwStreet'?'unknown':'auto';p.root.append(n);}
 const r=createResidentialOptions(p.root,{storageKey:()=>'k:r',api:async()=>({sources:[]}),onError:e=>console.log('ERR',e.message),issueNames:{},scopeNames:{}});
 const words='نبي فيلا فيها مجلس وصالة، وبيت خالي فيه 7 غرف نوم وغرفة خادمة وما نبي مثله';p.type(words);
 p.$('cwVillaBedrooms').value='4';p.$('cwVillaMaid').value='no';p.$('cwVillaMaid').dispatchEvent(new Event('change',{bubbles:true}));
 const glued=()=>{const t=typedLines(p.$('cwBrief').value,{...ed.boxes(),...r.boxes(ed.linked),dwelling:true},{});return JSON.stringify({lines:t.lines,clashes:t.clashes});};
 console.log('# R1 typed 4 bedrooms, no maid:',glued());p.$('cwReadBrief').click();console.log('   after «اقرأ الأرقام من وصفي»: bedrooms',p.$('cwVillaBedrooms').value,'maid',p.$('cwVillaMaid').value,glued());
 p.type('نبي فيلا فيها مجلس وصالة');console.log('   words corrected:',p.$('cwVillaBedrooms').value,p.$('cwVillaMaid').value,glued());}
