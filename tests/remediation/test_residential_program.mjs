import assert from 'node:assert/strict';
import {readResidential,readCity,residentialOptions} from '../../public/app/core/residential-program.mjs';
// Launch test round 2 (A-101): the city a description names, for «المدينة».
assert.equal(readCity('عمارة سكنية في الرياض على أرض 20 × 25'),'الرياض');
assert.equal(readCity('فيلا بمدينة جدة، الشارع من الشمال'),'جدة');
assert.equal(readCity('فيلا في مكة المكرمة'),'مكة المكرمة');
assert.equal(readCity('غرفة في الدور الأرضي، والمطبخ في الخلف'),'');
assert.equal(readCity('حي الرياضيين'),'');assert.equal(readCity(null),'');
assert.deepEqual(readResidential('عمارة من دورين بإجمالي ٤ شقق'),{units:4,scope:'total',unitEvidence:'4 شقق',levels:2});
assert.equal(readResidential('عمارة ٣ أدوار، ٤ شقق في كل دور').scope,'per_level');
const total=residentialOptions({units:4,levels:2,width:20,depth:25});
assert.deepEqual(total[0].distribution,[2,2]);assert.equal(total[1].bedrooms,3);assert.equal(total[2].majlis,1);
assert.equal(residentialOptions({units:4,scope:'per_level',levels:3,width:20,depth:25})[0].total,12);
assert.equal(residentialOptions({units:4,levels:2,width:5,depth:5})[0].feasible,false);
assert.ok(residentialOptions({units:4,levels:2,width:20,depth:25,bedrooms:4,bathrooms:3,guests:'none'}).every(x=>x.bedrooms===4&&x.bathrooms===3&&x.majlis===0));
assert.throws(()=>residentialOptions({units:0,levels:2,width:20,depth:25}));
assert.throws(()=>residentialOptions({units:4,levels:2,width:20,depth:25,bedrooms:2.5}));
// FB-43: per-flat counts said with sizes are not reduced before generation.
{const b='عمارة سكنية من 4 أدوار، شقتان في كل دور. كل شقة: غرفة نوم رئيسية 4.0 × 4.5 م صافي بحمام خاص، وغرفتا نوم كل واحدة 3.5 × 4.0 م صافي، ومجلس 4.0 × 5.0 م صافي قريب من مدخل الشقة.';
const r=readResidential(b);assert.equal(r.bedrooms,3);assert.equal(r.guests,'separate');
assert.equal(readResidential('عمارة 3 أدوار، شقتان في كل دور. كل شقة: 3 غرف نوم بدون مجلس.').guests,undefined);
assert.equal(readResidential('عمارة 3 أدوار ومجلس رجال في الدور الأرضي. كل شقة: غرفتا نوم وصالة.').guests,undefined);
assert.ok(residentialOptions({...r,width:20,depth:25}).every(x=>x.bedrooms===3&&x.majlis===1));}
console.log('PASS residential totals, floor distribution, explicit requirements and area rejection');
