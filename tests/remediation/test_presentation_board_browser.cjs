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
    window.cases={requests:0,price:'0.12 دولار',valid:true,fault:false,shots:[],marks:[]};
    const stage={colliders:[{floor:'F0',minX:4,maxX:5,minZ:1,maxZ:2}]};
    const original=CanvasRenderingContext2D.prototype.fillText;
    CanvasRenderingContext2D.prototype.fillText=function(text,...args){
      if(/مقترح للعرض فقط/.test(text))cases.marks.push(this.canvas.width);
      return original.call(this,text,...args);
    };
    window.board=({reference=true,fromDrawing=false,furnished=false}={})=>{
      model.meta.acs_plan_source=reference;
      rooms[0].furniture=furnished?[{rect:[.2,.2,2,1]}]:[];
      return openPresentationBoard({
      exportModel:()=>model,
      floorPlan2D:level_index=>({level_index,walls:[],openings:[],spaces:rooms.map(({id,rect:[x,z,w,d]})=>({
        name:id,id,boundary_basis:'rectangle_edges',x,z,w,d,area_m2:w*d
      }))})
    },{
      current:()=>cases.valid,lighting:'نهار',price:()=>cases.price,fromDrawing,
      enhance:async blob=>{
        if(blob.type!=='image/png')throw Error('invalid');
        cases.requests++;
        return blob;
      }
    },(level,room,angle,rows,illustration)=>{
      if(cases.fault)throw Error('تعذّر تصوير المجسّم.');
      cases.shots.push(illustration===stage);
      const c=document.createElement('canvas');c.width=640;c.height=420;
      const g=c.getContext('2d');g.fillStyle='#dee7db';g.fillRect(0,0,c.width,c.height);
      g.fillStyle='#18473f';g.font='36px sans-serif';g.fillText([level.name,room?.name,angle].join(' '),30,85);
      return c;
    },()=>stage);};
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
    const fitsAngles=()=>field('زاوية التصوير').evaluate(select=>select.clientWidth>=155);
    const calls=()=>page.evaluate(()=>cases.requests);
    const stage=b.getByRole('checkbox',{name:'إظهار أثاث مقترح'});
    assert.equal(await stage.count(),0,'a reference model never offers staging');
    assert.ok(await fits());
    assert.ok(await fitsAngles());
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
    assert.ok(await fitsAngles());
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
    await b.waitFor({state:'detached'});
    for(const excluded of [{fromDrawing:true},{furnished:true}]){
      await page.evaluate(config=>board({reference:false,...config}),excluded);
      assert.equal(await stage.count(),0);
      await click('إغلاق');await b.waitFor({state:'detached'});
    }
    await page.evaluate(()=>{cases.shots=[];return board({reference:false});});
    assert.equal(await stage.isChecked(),false);
    assert.deepEqual(await page.evaluate(()=>cases.shots),[false,false,false,false]);
    await click('صورة تخيلية للمنظور');
    await page.evaluate(()=>window.oldConfirm=[...document.querySelectorAll('#acsPresentationBoard button')].find(b=>b.textContent==='تأكيد صورة واحدة'));
    await stage.check();
    await b.locator(':scope > canvas').waitFor({state:'visible'});
    await page.evaluate(()=>oldConfirm.click());
    assert.ok(await fits());assert.equal(await calls(),1);
    assert.match(await b.getByRole('status').textContent(),/أثاث مقترح/);
    assert.equal(await b.getByText('صورة تخيلية للمنظور').isVisible(),false);
    assert.deepEqual(await page.evaluate(()=>cases.shots.slice(4)),[true,true,true,true]);
    assert.ok(await page.evaluate(()=>cases.marks.includes(2160)),'the exported board discloses the suggestion');
    const [shot]=await Promise.all([page.waitForEvent('download'),click('حفظ المنظور')]);
    assert.match(shot.suggestedFilename(),/-Illustration\.png$/);
    assert.ok(await page.evaluate(()=>cases.marks.includes(640)),'the standalone room image carries the same disclosure');
    await select('الدور','1');
    assert.equal(await stage.isVisible(),false,'no staged pieces upstairs');
    assert.deepEqual(await page.evaluate(()=>cases.shots.slice(-4)),[false,false,false,false]);
    await select('الدور','0');
    await stage.uncheck();
    await b.locator(':scope > canvas').waitFor({state:'visible'});
    assert.ok(await b.getByText('صورة تخيلية للمنظور').isVisible());
    assert.deepEqual(await page.evaluate(()=>cases.shots.slice(-4)),[false,false,false,false]);
    assert.equal(await calls(),1,'the optional preview never calls a provider');
    // A previously confirmed photograph belongs to the source view. Do not
    // silently put it in an illustrated board or lose it on return.
    await click('صورة تخيلية للمنظور');
    await click('تأكيد صورة واحدة');
    await b.getByText('استرجع لقطة المجسّم').waitFor();
    assert.equal(await calls(),2);
    await stage.check();
    await b.locator(':scope > canvas').waitFor({state:'visible'});
    assert.equal(await b.locator('img').count(),0);
    const [illustrated]=await Promise.all([page.waitForEvent('download'),click('حفظ اللوحة PNG')]);
    assert.equal(illustrated.suggestedFilename(),'ACS-Board-0-Illustration.png');
    await stage.uncheck();
    await b.getByText('استرجع لقطة المجسّم').waitFor();
    assert.equal(await b.locator('img').count(),1);
    assert.equal(await calls(),2,'the confirmed photograph is reused');
    await click('إغلاق');
    assert.deepEqual(errors,[]);
    assert.deepEqual(backend,[]);
    console.log('PASS free board, consent, price drift, image reuse, floor history, stale revision, retry, disclosed local-only preview and 320px width');
  }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
