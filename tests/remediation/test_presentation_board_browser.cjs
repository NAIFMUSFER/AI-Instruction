'use strict';
// Real mobile DOM, canvas, SVG decoding and downloads under production CSP.
// The photographer and image enhancement are isolated deterministic stand-ins.
const assert=require('node:assert/strict');
const PW=require('../../tools/pw_chromium.js');
const G=require('./lib_guest_browser.cjs');
const origin='https://acs-presentation.test';

async function fixture(page){
  await page.evaluate(async()=>{
    const {openPresentationBoard}=await import('/app/ui/presentation-board.mjs');
    const rooms=[
      {id:'foyer',name:'مدخل',role:'entrance',rect:[0,0,3,5]},
      {id:'living',name:'غرفة المعيشة العائلية',role:'living',rect:[3,0,6,5]},
      {id:'study',name:'مكتب',role:'office',rect:[0,5,9,4]}
    ];
    const model={meta:{name:'تصوّر معماري',acs_plan_source:true},floors:{one:{rooms}},
      levels:[0,1].map(index=>({index,name:index?'الأول':'الأرضي',template:'one'}))};
    window.cases={requests:0,price:'0.12 دولار',valid:true,fault:false};
    window.board=()=>openPresentationBoard({
      exportModel:()=>model,
      floorPlan2D:level_index=>({level_index,walls:[],openings:[],spaces:rooms.map(({id,rect:[x,z,w,d]})=>({
        name:id,id,boundary_basis:'rectangle_edges',x,z,w,d,area_m2:w*d
      }))})
    },{
      current:()=>cases.valid,lighting:'نهار',price:()=>cases.price,
      enhance:async blob=>{
        if(blob.type!=='image/png')throw Error('invalid');
        cases.requests++;
        return blob;
      }
    },(level,room,angle)=>{
      if(cases.fault)throw Error('تعذّر تصوير المجسّم.');
      const c=document.createElement('canvas');c.width=640;c.height=420;
      const g=c.getContext('2d');g.fillStyle='#dee7db';g.fillRect(0,0,c.width,c.height);
      g.fillStyle='#18473f';g.font='36px sans-serif';g.fillText([level.name,room?.name,angle].join(' '),30,85);
      return c;
    });
    await window.board();
  });
}
(async()=>{
  const browser=await PW.launch();
  try{
    const {context,backend}=await G.guestContext(browser,G.SIZES[0],origin);
    const page=await context.newPage(),errors=[];
    page.on('pageerror',e=>errors.push(e.message));
    // Boot no application or WebGL renderer. Only local static modules can be loaded.
    await page.goto(origin+'/privacy.html');
    await fixture(page);
    const b=page.locator('#acsPresentationBoard');
    const click=name=>b.getByRole('button',{name,exact:true}).click();
    const field=name=>b.locator('select[aria-label="'+name+'"]');
    const select=async(name,value)=>{
      await field(name).selectOption(value);
      await b.locator(':scope > canvas').waitFor({state:'visible'});
    };
    const fits=()=>b.evaluate(d=>d.scrollWidth<=d.clientWidth+1);
    const calls=()=>page.evaluate(()=>cases.requests);
    assert.ok(await fits());
    assert.ok(await b.getByText('حفظ اللوحة PNG').isDisabled());
    await b.locator('input[type=checkbox]').check();
    await select('زاوية التصوير','B');
    await b.getByText('مكان 1 ·',{exact:false}).click();
    await click('صورة تخيلية للمنظور');
    await click('إلغاء');
    assert.equal(await calls(),0);
    await click('صورة تخيلية للمنظور');
    await page.evaluate(()=>cases.price='0.15 دولار');
    await click('تأكيد صورة واحدة');
    assert.equal(await calls(),0,'a changed price requires a new confirmation');
    await click('صورة تخيلية للمنظور');
    await click('تأكيد صورة واحدة');
    await b.getByText('استرجع لقطة المجسّم').waitFor();
    assert.equal(await calls(),1);
    const initial=await b.getByText('مكان 1 ·',{exact:false}).innerText();
    assert.match(initial,/02-B|03-B/);
    await click('استرجع لقطة المجسّم');
    await click('عرض الصورة التخيلية المحفوظة');
    assert.equal(await calls(),1);
    await select('الدور','1');
    assert.equal(await b.locator('img').count(),0);
    await select('الدور','0');
    assert.equal(await b.getByText('مكان 1 ·',{exact:false}).innerText(),initial);
    assert.equal(await field('زاوية التصوير').inputValue(),'B');
    assert.ok(await b.getByText('استرجع لقطة المجسّم').isVisible());
    assert.equal(await calls(),1,'the paid view and its slot persist without another charge');
    await page.setViewportSize({width:320,height:690});
    assert.ok(await fits());
    const [file]=await Promise.all([page.waitForEvent('download'),click('حفظ اللوحة PNG')]);
    assert.equal(file.suggestedFilename(),'ACS-Board-0.png');
    await page.evaluate(()=>cases.valid=false);
    await field('زاوية التصوير').selectOption('A');
    assert.ok(await b.getByText('حفظ اللوحة PNG').isDisabled());
    assert.ok(await b.locator(':scope > canvas').isHidden());
    await click('إغلاق');
    await b.waitFor({state:'detached'});
    await page.evaluate(async()=>{cases.valid=true;cases.fault=true;await board();});
    await b.getByText('إعادة المحاولة').waitFor();
    await page.evaluate(()=>cases.fault=false);
    await click('إعادة المحاولة');
    await b.locator(':scope > canvas').waitFor({state:'visible'});
    assert.equal(await calls(),1);
    await click('إغلاق');
    assert.deepEqual(errors,[]);
    assert.deepEqual(backend,[]);
    console.log('PASS free board, consent, cancellation, price drift, image reuse, floor history, stale revision, retry and 320px width');
  }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
