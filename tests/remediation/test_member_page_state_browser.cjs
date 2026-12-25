'use strict';
// The signed-in page never freezes, never loses what was typed and never acts on another project
// (whole-product audit, 25 December). Each case is a member's own steps on the shipped page.
// ACS_MEMBER_CASES: the names of the cases to run; ACS_MEMBER_OUTPUT: a folder for screenshots.
const assert=require('node:assert/strict');
const {cases,delay}=require('./lib_member_browser.cjs');
const BRIEF='فيلا دورين على أرض 20 × 30 م، مجلس رجال قرب المدخل، صالة عائلية، أربع غرف نوم.';

// What a press would reach: a modal dialog with nothing on screen takes every press of the page.
const pressable=(page,targets)=>page.evaluate(targets=>{
 const under=n=>{const r=n.getBoundingClientRect();return document.elementFromPoint(r.left+r.width/2,r.top+r.height/2);};
 return {hiddenModal:[...document.querySelectorAll('dialog')].filter(d=>d.matches(':modal')&&!d.getClientRects().length).map(d=>d.id||d.className),
  blocked:targets.filter(s=>{const n=document.querySelector(s),e=n&&under(n);return !e||!(n===e||n.contains(e));})};
},targets);

async function questionOpenWhenTheDesignEnds(K,studio){
 const context=await K.device({width:393,height:852,phone:true,studio}),page=await context.newPage();
 await K.signIn(page);await K.design(page,BRIEF);await K.running(page);
 await page.locator('#designWorkspace .cw-ask-start').click();
 await page.locator('#designWorkspace dialog.cw-ask details summary').click();
 await page.locator('#designWorkspace dialog.cw-ask details input').fill('سور حجري منخفض');
 const question=await page.locator('#designWorkspace dialog.cw-ask h2').innerText();
 await K.op('finish');
 if(studio)await K.studio(page);else await page.locator('#cwReviewContent').waitFor({state:'visible',timeout:60000});
 await delay(1200);
 const seen=await pressable(page,studio?['#memberBack','#panelToggle']:['[data-step="1"]','[data-step="3"]']);
 assert.deepEqual(seen.hiddenModal,[],'no question stays open behind the screen');
 assert.deepEqual(seen.blocked,[],'the page takes presses');
 await K.shot(page,'question-'+(studio?'studio':'steps'));
 // his unsent answer waits where he left it
 if(studio)await page.evaluate(()=>document.querySelector('#memberBack').click());
 await page.waitForFunction(()=>!document.querySelector('#designWorkspace').hidden);
 await page.locator('[data-step="1"]').click();
 await page.locator('#designWorkspace .cw-ask-start').click();
 assert.equal(await page.locator('#designWorkspace dialog.cw-ask h2').innerText(),question,'the same question');
 assert.equal(await page.locator('#designWorkspace dialog.cw-ask details input').inputValue(),'سور حجري منخفض','with the answer he was typing');
 assert.deepEqual(context.errors,[]);
}

// His session ends (it was closed on another device) while a question is open: the page hides the
// project behind the sign-in, and the question must not stay modal behind it.
async function questionOpenWhenTheSessionEnds(K){
 let ended=false;
 const context=await K.device({studio:false,change:action=>ended&&/refresh/.test(action)?{status:401,body:{error:{code:'AUTH_INVALID',message_ar:'انتهت الجلسة.'}}}:null}),page=await context.newPage();
 await K.signIn(page);await K.design(page,BRIEF);await K.running(page);
 await page.locator('#designWorkspace .cw-ask-start').click();
 await page.locator('#designWorkspace dialog.cw-ask details summary').click();
 await page.locator('#designWorkspace dialog.cw-ask details input').fill('سور حجري منخفض');
 ended=true;await page.evaluate(async()=>{(await window.ACS_AUTH.freshSession()).expires_at=1;});
 await page.waitForFunction(()=>document.querySelector('#designWorkspace').hidden,null,{timeout:60000});await delay(600);
 await K.shot(page,'session-over');const seen=await pressable(page,['#lgEmail','#lgGo']);
 assert.deepEqual([seen.hiddenModal,seen.blocked],[[],[]],'he can sign in again');
 // he signs in on the same page: the running design is followed again, and his unsent answer waits
 ended=false;await page.locator('#lgPassword').fill('fixture-password');await page.locator('#lgGo').click();
 await page.waitForFunction(()=>!document.querySelector('#designWorkspace').hidden);await K.running(page);
 await page.locator('[data-step="1"]').click();await page.locator('#designWorkspace .cw-ask-start').click();
 assert.equal(await page.locator('#designWorkspace dialog.cw-ask details input').inputValue(),'سور حجري منخفض');
 await K.op('finish');await page.locator('#cwReviewContent').waitFor({state:'visible',timeout:60000});
 assert.deepEqual(context.errors,[]);
}

cases('MEMBER PAGE STATE BROWSER',9160,[
 ['question-studio','a design that ends while a question is open leaves the page usable, and the answer unsent is kept',K=>questionOpenWhenTheDesignEnds(K,true)],
 ['question-steps','the same where the 3D studio cannot run and the page stays on its steps',K=>questionOpenWhenTheDesignEnds(K,false)],
 ['question-session','a session that ends while a question is open leaves the sign-in usable',questionOpenWhenTheSessionEnds],
]);
