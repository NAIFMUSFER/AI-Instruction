'use strict';
// Launch test round 4 (2026-12-06, L4-7): on the desktop, step ٣'s «الغرف والمساحات»
// list showed V1's rooms with their second line («… م² صافية») running over each card's
// border. The list scrolls (a flex column with a fixed height): each card shrank to its
// 44 px minimum. The shipped stylesheet is laid out by Chromium here with V1's room
// labels, as the page writes them; no server, no provider.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const PW=require('../../tools/pw_chromium.js');
const ROOT=path.resolve(__dirname,'../..');
const CSS=fs.readFileSync(path.join(ROOT,'public/app/styles/connected-workspace.css'),'utf8');
// V1's first floor (fixtures/launch/r4_apartments_v1.layout), named as a new generation
// names it, with the clear size and area the list shows.
const V1=JSON.parse(fs.readFileSync(path.join(__dirname,'fixtures/launch/r4_apartments_v1.layout'),'utf8')).model;
const ar=n=>String(Math.round(n*100)/100).replace(/[0-9]/g,d=>'٠١٢٣٤٥٦٧٨٩'[d]);
const labels=V1.floors.residential_2.rooms.map(r=>{
  // acs_flat_names.flat_name: «مطبخ الشقة 1»، «ممر الشقة 1»، «غرفة نوم 1 - شقة 1».
  const n=r.unit_id?r.unit_id.slice(-1):null,name=!n?r.name:r.name.endsWith('الشقة')?r.name+' '+n:!r.name.includes(' ')?r.name+' الشقة '+n:r.name+' - شقة '+n;
  const [w,d]=[r.rect[2]-.2,r.rect[3]-.2];
  return name+' · '+ar(w)+' × '+ar(d)+' م · '+ar(w*d)+' م² صافية';
});

(async()=>{
  const browser=await PW.launch();
  let failed=0;
  try{
    for(const width of [1280,1440]){
      const page=await browser.newPage({viewport:{width,height:900}});
      await page.setContent('<!doctype html><html dir="rtl" lang="ar"><head><meta charset="utf-8"><style>'+CSS+'</style></head><body>'+
        '<div id="designWorkspace"><section data-step-panel="3"><div id="cwReviewContent"><div class="cw-review">'+
        '<div class="cw-card cw-plan-card"><div class="cw-drawing" style="height:600px"></div></div>'+
        '<aside class="cw-card cw-rooms"><details id="cwSpacesBox" class="cw-spaces-box" open><summary>الغرف والمساحات</summary>'+
        '<div id="cwSpaces" class="cw-space-list"></div></details><p class="cw-hint">اضغط غرفة في المخطط لتعديل مقاسها.</p></aside>'+
        '</div></div></section></div></body></html>');
      await page.evaluate(labels=>{for(const text of labels){const b=document.createElement('button');b.type='button';b.textContent=text;document.getElementById('cwSpaces').append(b);}},labels);
      const out=await page.evaluate(()=>{
        const list=document.getElementById('cwSpaces'),card=list.closest('aside').getBoundingClientRect();
        return {scrolls:list.scrollHeight>list.clientHeight,cards:[...list.children].map(b=>{const r=b.getBoundingClientRect();
          return {text:b.textContent,height:b.clientHeight,content:b.scrollHeight,overX:b.scrollWidth-b.clientWidth,
            outside:Math.max(0,card.left-r.left,r.right-card.right)};})};
      });
      const bad=out.cards.filter(c=>c.content>c.height+1||c.overX>1||c.outside>1);
      try{
        assert.ok(out.scrolls,'the list scrolls, as V1\'s 22 rooms did');
        assert.equal(bad.length,0,width+' px: '+bad.length+' of '+out.cards.length+' cards spill their text: '+
          bad.slice(0,3).map(c=>'«'+c.text+'» '+c.content+' px of text in '+c.height+' px').join('; '));
        console.log('PASS: '+width+' px: every card of «الغرف والمساحات» holds its two lines ('+out.cards.length+' rooms, the list scrolls)');
      }catch(error){failed++;console.log('FAIL: '+error.message.split('\n')[0]);}
      await page.close();
    }
  }finally{await browser.close();}
  if(failed){console.log('R4 ROOM LIST BROWSER: '+failed+' failed');process.exit(1);}
  console.log('R4 ROOM LIST BROWSER: passed; each room card keeps its height in the scrolling list, its text inside its border');
})().catch(error=>{console.error(error);process.exit(1);});
