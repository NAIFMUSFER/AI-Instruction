// FB-07 (D3-16): the page refuses, at step 1 and for free, a warehouse whose confirmed rooms add
// up to more than the building's area, naming the rooms (tests/remediation/test_warehouse_rooms_exceed.py
// holds the server to the same check before any paid request).
import assert from 'node:assert/strict';
import {buildBriefProgram,hardRoomMinima,roomsExceedMessage,warehouseRequirementsPreflight} from '../../public/app/core/brief-program.mjs';

const brief='مستودع لوجستي على أرض 50 في 100 متر، مساحة المبنى 2,000 م².';
const form=rooms=>({brief,type:'warehouse',width:'50',depth:'100',levels:'1',savedRequirements:[],
  rows:[{metric:'building_target_area_m2',expected:'2000'},...rooms.map(([role,expected])=>({metric:'min_space_area_by_role_m2',role,expected}))]});

let error=null;
try{buildBriefProgram(form([['storage','1500'],['receiving','400'],['مكتب الإدارة','200']]));}catch(e){error=e;}
assert.ok(error,'rooms of 2100 m² in a 2000 m² building are refused at step 1');
assert.equal(error.code,'WAREHOUSE_ROOMS_EXCEED_BUILDING');
for(const words of ['مخزن 1500 م²','الاستلام 400 م²','مكتب الإدارة 200 م²','2100 م²','2000 م²','قلّل مساحة غرفة','لم يُرسل أي طلب مدفوع'])
  assert.ok(error.message.includes(words),'the refusal says «'+words+'»: '+error.message);
assert.doesNotMatch(error.message.replace('ACS',''),/[A-Za-z]{3,}/,'no role id reaches the owner');

assert.doesNotThrow(()=>buildBriefProgram(form([['storage','1400'],['receiving','400'],['office','200']])),'rooms that fit exactly pass');
assert.doesNotThrow(()=>buildBriefProgram(form([['storage','1500'],['office','200']])),'rooms under the building pass');

// The largest minimum of one use counts once, as the server's fit holds it.
const two=[{metric:'building_target_area_m2',expected:2000},{metric:'min_space_area_by_role_m2',role:'storage',expected:1500},
  {metric:'min_space_area_by_role_m2',role:'Storage',expected:1000},{metric:'min_space_area_by_role_m2',role:'office',expected:200}];
assert.deepEqual(hardRoomMinima(two).map(([,a])=>a).sort((a,b)=>a-b),[200,1500]);
assert.equal(warehouseRequirementsPreflight(two).may_generate_layout,true);
const over=warehouseRequirementsPreflight([{metric:'building_target_area_m2',expected:100},{metric:'min_space_area_by_role_m2',role:'cold_x',expected:120.456}]);
assert.equal(over.status,'INFEASIBLE_HARD_PROGRAM');
assert.ok(roomsExceedMessage(over).includes('«cold_x» 120.46 م²'),'an unknown use is quoted as written');
console.log('WAREHOUSE ROOMS EXCEED: PASS');
