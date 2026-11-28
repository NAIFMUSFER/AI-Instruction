import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import {designerCameraLabel} from '../../public/app/ui/approved-viewer.mjs';

// Live 2026-11-28: the owner approved the designer's warehouse and «عرض المجسّم
// ثلاثي الأبعاد» failed: its racks and fittings are in the designer's own form,
// so ACS cannot build its approved 3D yet. The page now shows the designer's own
// model (model.glb) for a designer version instead, with Arabic camera names.

// The designer's camera names, as the warehouse session wrote them.
const names=['CAM_01_Top_RoofHidden','CAM_02_Forklift_Driver_Aisle_A06_A07','CAM_03_Receiving_Dock_R03',
  'CAM_04_Overhead_Crane_Area','CAM_05_Exterior_SouthWest','CAM_06_Shipping_Dock_S05',''];
assert.deepEqual(names.map((name,index)=>designerCameraLabel(name,index)),
  ['من أعلى','داخل الممر','رصيف الاستلام','الرافعة الجسرية','من الخارج','رصيف الشحن','لقطة 7']);
// Cameras the designer names in Arabic, as its prompt now asks, keep their name.
assert.deepEqual(['CAM 01 من أعلى','CAM_03_المجلس','cam-4-الصالة الرئيسية'].map((name,index)=>designerCameraLabel(name,index)),
  ['من أعلى','المجلس','الصالة الرئيسية']);
console.log('PASS: the designer cameras get Arabic names, and an unknown one a number');

// The «عرض المجسّم» handler of the shipped page.
const source=fs.readFileSync('public/app/ui/connected-workspace.mjs','utf8');
const start=source.indexOf("$('cwShow3D').addEventListener('click',()=>run(async()=>{");
const end=source.indexOf('}));',start);
assert.ok(start>0&&end>start,'the 3D button handler is found');
const body=source.slice(start+"$('cwShow3D').addEventListener('click',()=>run(async()=>{".length,end);
async function press({error,job}){
  const shown=[];
  const context=vm.createContext({state:{revision_id:'R1'},
    exportFile:async()=>{if(error)throw error;},designJobOf:()=>job,
    showDesignerModel3D:async id=>{shown.push(id);}});
  const handler=vm.runInContext('(async()=>{'+body+'})',context);
  let thrown=null;try{await handler();}catch(e){thrown=e;}
  return {shown,thrown};
}
{
  const {shown,thrown}=await press({error:{code:'DOWNSTREAM_GEOMETRY_NOT_SPECIFIED'},job:'job-1'});
  assert.deepEqual([shown,thrown],[['job-1'],null],'a designer version shows the designer model');
  console.log('PASS: a designer version whose approved 3D cannot be built shows the designer model');
}
{
  const plain=await press({error:{code:'DOWNSTREAM_GEOMETRY_NOT_SPECIFIED'},job:null});
  assert.deepEqual([plain.shown,plain.thrown?.code],[[],'DOWNSTREAM_GEOMETRY_NOT_SPECIFIED'],'any other version keeps its error');
  const other=await press({error:{code:'APPROVAL_REQUIRED'},job:'job-1'});
  assert.deepEqual([other.shown,other.thrown?.code],[[],'APPROVAL_REQUIRED'],'other errors are not hidden');
  const fine=await press({error:null,job:'job-1'});
  assert.deepEqual([fine.shown,fine.thrown],[[],null],'the approved ACS 3D stays first when it builds');
  console.log('PASS: other versions and other errors are unchanged, and the approved 3D stays first');
}
