// One reading of the dock words in a brief, in every reader (owner's decision,
// round 6): «تحميل وتفريغ» / «تحميل/تفريغ» said together are a dock count with no
// side; «تفريغ» alone is receiving; «تحميل» alone is a dock count with no side,
// except where the brief also gives a receiving count of its own and no shipping
// count («٣ أرصفة استلام و٢ أرصفة تحميل»), where it is the shipping side.
// The viewer read «تفريغ» as receiving and «تحميل» as shipping; brief-program read
// «تحميل/تفريغ» as any dock but «تفريغ» alone as no side; the review's reader
// (warehouse_planning.brief_docks) never made «تحميل» the shipping side. The cases
// are shared with tests/remediation/test_dock_count_by_use.py (DockWords).
//   node tests/remediation/test_dock_words.mjs
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createRequire} from 'node:module';
import vm from 'node:vm';
import {analyzeBrief} from '../../public/app/core/brief-program.mjs';

const require=createRequire(import.meta.url);
const APP=require('../lib/app_source.js');
const here=new URL('.',import.meta.url);
const {cases}=JSON.parse(readFileSync(new URL('fixtures/brief_check/dock_words.json',here),'utf8'));
const owner=JSON.parse(readFileSync(new URL('fixtures/brief_check/receiving_shipping_docks.json',here),'utf8'));
const ctx={structuredClone,TextEncoder};vm.createContext(ctx);
vm.runInContext(APP.nodeBundle(['core/stairs.mjs','core/context-details.mjs','core/viewer.js','core/standards.js','core/disciplines.js']),ctx);
const viewer=brief=>{ctx.__brief=brief;return JSON.parse(JSON.stringify(vm.runInContext('warehouseBriefFacts(__brief)',ctx)));};
let checks=0;
const ok=(name,fn)=>{fn();checks++;console.log('PASS '+name);};

for(const c of cases){
  const sided=c.receiving!=null&&c.shipping!=null;
  ok('brief reader: '+c.brief,()=>{
    const docks=analyzeBrief(c.brief).candidates.filter(d=>/dock/.test(d.metric));
    // Counts of both sides are summed into one total to confirm; any other count is read as said.
    assert.deepEqual(docks.map(d=>[d.metric,d.expected,d.source]),[['dock_count',c.total,sided?'inferred':'requested']]);
  });
  ok('local warehouse: '+c.brief,()=>{
    const f=viewer(c.brief);
    if(c.receiving==null&&c.shipping==null)
      assert.deepEqual([f.generic,f.shipping.count],[c.total,null],'a count with no side');
    else assert.deepEqual([f.generic,f.receiving.count,f.shipping.count],[null,c.receiving,c.shipping]);
  });
}
ok('local warehouse: eleven to nineteen in words are not ten, and «12 رصيفا للشحن» is twelve',()=>{
  for(const [said,generic,receiving,shipping] of [['مستودع خمسة عشر رصيف تحميل',15,null,null],['مستودع أحد عشر رصيف شحن',null,null,11],
    ['مستودع فيه ثلاثة عشر رصيفًا للاستلام واثنا عشر رصيفا للشحن',null,13,12],['مستودع فيه 15 رصيفًا للاستلام و12 رصيفا للشحن',null,15,12],
    ['مستودع عشرة أرصفة تحميل',10,null,null],['مكاتب خمسة\nعشرة أرصفة تحميل',10,null,null],['مستودع لحد عشر أرصفة شحن',null,null,10],['مستودع فيه رصيفا تفريغ ورصيفا للشحن',null,2,1],
    ['مستودع دور واحد عشرة أرصفة تحميل',10,null,null],['مستودع 60×40 رصيفا شحن ورصيفا استلام',null,2,2],['مستودع مساحته 2000 م2 رصيفا للشحن',null,null,1],
    ['مستودع 60 في 40 رصيفا للشحن ورصيفا للاستلام',null,1,1]]){
    const f=viewer(said);
    assert.deepEqual([f.generic,f.receiving.count,f.shipping.count],[generic,receiving,shipping],said);
  }
});
ok('local warehouse: the owner\'s «ورصيفان للاستلام ورصيفان للشحن» is two of each',()=>{
  const f=viewer(owner.brief);
  assert.deepEqual([f.generic,f.receiving.count,f.shipping.count],[null,2,2]);
});
ok('local warehouse: a loading dock beside a receiving one takes its own side',()=>{
  const f=viewer('مستودع على أرض 80×50 م، ٣ أرصفة استلام من الشمال و٢ أرصفة تحميل من الجنوب');
  assert.deepEqual([f.receiving.side,f.shipping.side],['N','S']);
});
console.log('DOCK WORDS: '+checks+' passed');
