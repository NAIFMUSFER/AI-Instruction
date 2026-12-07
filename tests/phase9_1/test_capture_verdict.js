/* المرحلة 9.1 §25 — حكم كل زوج قبل/بعد في capture_reference.js، بلا متصفّح.

   Review 54: the harness never loaded a model. The bounds were null before
   and after every pair, null === null passed, and the run reported eight
   verified pairs of an empty page. A pair now verifies only when the
   canonical bounds exist on both sides (members > 0), the presentation
   config was applied and the bounds did not move; every scene loads a
   committed fixture with geometry. The real capture runs in the Chromium job. */
const path=require('path');
const HERE=__dirname;
const H=require(path.join(HERE,'capture_reference.js'));
let pass=0,fail=0;
const chk=(n,c,d)=>{c?(pass++,console.log('  ✓',n)):(fail++,console.log('  ✗',n,d===undefined?'':d))};

const box=(members,cx)=>JSON.stringify({cx:cx||0,cy:1.5,cz:0,min_y:0,radius:12,member_count:members});
const applied={applied:true,hash:'x'};

console.log('\n== A PAIR OF AN EMPTY SCENE VERIFIES NOTHING ==');
chk('no bounds before or after (the old pass: null === null) fails',
  typeof H.verdict==='function'&&!H.verdict('null','null',applied).ok,
  typeof H.verdict==='function'?H.verdict('null','null',applied).why:'no verdict function');
chk('bounds with no member fail', typeof H.verdict==='function'&&!H.verdict(box(0),box(0),applied).ok);
chk('bounds on one side only fail',
  typeof H.verdict==='function'&&!H.verdict(box(129),'null',applied).ok&&!H.verdict('null',box(129),applied).ok);

console.log('\n== A PAIR OF A REAL SCENE ==');
chk('the same bounds around an applied config verify the pair',
  typeof H.verdict==='function'&&H.verdict(box(129),box(129),applied).ok);
chk('bounds that moved fail as an immutability violation',
  typeof H.verdict==='function'&&!H.verdict(box(129,0),box(129,1),applied).ok
  &&/IMMUTABILITY/.test(H.verdict(box(129,0),box(129,1),applied).why));
chk('a config that was not applied verifies nothing',
  typeof H.verdict==='function'&&!H.verdict(box(129),box(129),{applied:false,issues:['x']}).ok);

console.log('\n== EVERY SCENE LOADS A COMMITTED MODEL ==');
const scenes=H.SCENES||[], fixtures=H.FIXTURES||{};
chk('eight scenes are declared', scenes.length===8, scenes.length);
for(const s of scenes){
  const m=fixtures[s.model];
  const rooms=m&&m.floors?Object.values(m.floors).reduce((n,f)=>n+((f&&f.rooms)||[]).length,0):0;
  chk(s.id+' loads the '+s.model+' fixture, which has levels and rooms',
    !!m&&Array.isArray(m.levels)&&m.levels.length>0&&rooms>0, s.model);
}
chk('the warehouse scene shows a warehouse',
  (scenes.find(s=>s.id==='warehouse')||{}).model==='warehouse');

console.log('\nCAPTURE VERDICT: '+pass+' passed, '+fail+' failed');
process.exit(fail?1:0);
