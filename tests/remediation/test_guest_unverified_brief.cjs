'use strict';
// The shipped UI on a closed origin with an invented, out-of-library request.
// Observe the one-use handoff, cancelling navigation before login or any call.
const assert = require('node:assert/strict');
const PW = require('../../tools/pw_chromium.js');
const { SIZES, guestContext } = require('./lib_guest_browser.cjs');
const origin = 'https://acs-check.test';
const standard = 'عمارة سكنية بعرض 20 م وعمق 25 م، أرضي وأول. شقتان في كل دور، وفي كل شقة ثلاث غرف نوم وصالة ومطبخ';
const extra = 'أريد غرفة تأمّل معزولة ٣٫٢ × ٤.٧ م بجوار المكتبة';
const unknown = 'حاجز من زجاج يتغير لونه حسب الضوء';
const novel = standard+'، '+extra+'؛\n'+unknown+'.';
const warehouse = 'مستودع على أرض 50×70، المبنى 30×40، فيه مكتب ومنطقة استلام وتخزين وشحن';
const noStore = async page => page.evaluate(() => !localStorage.getItem('acs_carry_brief') && !sessionStorage.getItem('acs_carry_brief'));
async function transfer(link,text,href='/?signin=1') {
  assert.ok(await link.isVisible());
  assert.equal(await link.getAttribute('href'),href);
  assert.match(await link.innerText(),/الذكاء الاصطناعي/);
  assert.match(await link.innerText(),/النص فقط/);
  assert.ok(await link.evaluate((a,expected)=>{
    a.addEventListener('click',e=>e.preventDefault(),{once:true});
    a.click();
    const same=sessionStorage.getItem('acs_carry_brief')===expected&&!localStorage.getItem('acs_carry_brief');
    sessionStorage.removeItem('acs_carry_brief');sessionStorage.removeItem('acs_carry_origin');
    return same;
  },text));
}
async function run(browser, software, size) {
  const {context,backend}=await guestContext(browser,size,origin,{serviceWorkers:'block'});
  const page=await context.newPage(), errors=[];
  page.setDefaultTimeout(15000);
  const get=s=>page.locator(s), field=get('#descText'), direct=get('#guestDirectDesign');
  const submit=get(software?'#guestSoftwareSubmit':'#genText');
  const confirm=get('#guestConfirm[data-mode="confirm"]'), items=get('#guestConfirmRequirements');
  const drawn=()=>page.evaluate(()=>!!window.ACS.exportModel());
  const submitText=async text=>{
    await field.fill(text);
    await direct.waitFor();
    await submit.click();
    await confirm.waitFor();
  };
  const label=(software?'software-':'full-')+size.name;
  page.on('pageerror',e=>errors.push(e.message));
  try {
    await page.goto(origin+'/?guest=1&new=1');
    await get((software?'#guestSoftwareStudio':'#acsGuestBanner')+'[data-recovery=complete]').waitFor();
    await field.fill(standard);
    await direct.waitFor();
    assert.ok(await noStore(page));
    await transfer(direct,standard,'/?signin=1&signup=1');
    assert.ok(!await drawn());
    assert.match(await get('#guestClarifications').innerText(),/لا تستخدم الذكاء الاصطناعي/);
    await submit.click();
    await confirm.waitFor();
    assert.ok(await items.isHidden());
    assert.equal(await get('#guestConfirmDraw').textContent(),'ارسم');
    await get('#guestConfirmEdit').click();
    // All these numbers and rooms already occur somewhere in the candidate.
    // None of them proves a size or a private relationship in another scope.
    const scoped=['عرض المطبخ ٣ م','حمام بمساحة 20 × 25 متر','لكل غرفة نوم حمام خاص','لكل شقة مصعد خاص'];
    await submitText(standard+'؛ '+scoped.join('؛ '));
    assert.deepEqual(await items.locator('li > span').allTextContents(),scoped);
    assert.equal(await get('#guestConfirmDraw').textContent(),'ارسم المسودة الجزئية');
    assert.ok(await get('#guestConfirmSizesDesigner').isVisible());
    await get('#guestConfirmEdit').click();
    const one = 'غرفة نوم واحدة في كل شقة';
    await submitText('عمارة سكنية من 3 أدوار، أبعاد المبنى 24 × 26 متر، شقتان في كل دور. '+one);
    assert.ok((await items.innerText()).includes(one));
    await get('#guestConfirmEdit').click();
    await submitText(novel);
    assert.ok(!await drawn());
    assert.ok(await noStore(page));
    assert.deepEqual(await items.locator('li > span').allTextContents(),[extra,unknown]);
    assert.equal(await get('#guestConfirmDraw').textContent(),'ارسم المسودة الجزئية');
    assert.ok(await direct.isHidden());
    assert.ok(await confirm.evaluate(el=>el.scrollWidth<=el.clientWidth+1));
    await transfer(get('#guestConfirmSizesDesigner'),novel);
    assert.ok(!await drawn());
    await items.locator('li button').first().click();
    assert.ok(await confirm.isHidden());
    assert.equal(await field.inputValue(),novel);
    assert.equal(await field.evaluate(e=>e.value.slice(e.selectionStart,e.selectionEnd)),extra);
    assert.ok(await field.evaluate(e=>e===document.activeElement));
    assert.ok(await direct.isVisible());
    await submitText(standard+'، <img src="ignored" alt="safe">.'+('\n'+unknown).repeat(10));
    assert.equal(await items.locator('img').count(),0);
    assert.match(await items.locator('li > span').first().textContent(),/^<img/);
    await items.locator('.guest-more-requirements').click();
    assert.equal(await items.locator('li').count(),11);
    await items.locator('li button').last().click();
    assert.equal(await field.evaluate(e=>e.selectionStart===e.value.lastIndexOf(e.value.slice(e.selectionStart,e.selectionEnd))),true);
    await submitText(novel);
    await field.fill(standard);
    assert.ok(await confirm.isHidden());
    assert.equal(await items.locator('li').count(),0);
    assert.ok(!await drawn());
    await field.fill('عيادة أسنان من دورين على أرض 20 × 30 م');
    await submit.click();
    assert.ok(await direct.isHidden());
    if(!software){
      const office = 'المكاتب في الطابق الثاني';
      // On a phone a refusal closes the sheet and leaves its way on in the bar: back to his words.
      if(!await field.isVisible())await get('#guestNext button').first().click();
      await submitText(warehouse+'؛ '+office);
      assert.ok((await items.innerText()).includes(office));
      await get('#guestConfirmEdit').click();
      await submitText(warehouse+'؛ '+unknown);
      assert.deepEqual(await items.locator('li > span').allTextContents(),[unknown]);
      assert.ok(!await drawn());
      await items.locator('li button').click();
      assert.equal(await field.inputValue(),warehouse+'؛ '+unknown);
    }else{
      await submitText(novel);
      await get('#guestConfirmDraw').click();
      await get('#guestSoftwareResult').waitFor();
      assert.ok(await drawn());
      assert.equal(await page.evaluate(()=>window.ACS.exportModel().meta.acs_apartment.brief),novel);
    }
    assert.deepEqual(errors,[]);assert.deepEqual(backend,[]);
    console.log('PASS',label,'direct sign-in, edit, fallback, coverage, no external calls');
  }finally{await context.close();}
}
(async()=>{
  for(const software of [true,false]){
    const browser=await PW.launch(software?{args:['--disable-webgl']}:{});
    try{for(const size of SIZES)await run(browser,software,size);}
    finally{await browser.close();}
  }
})().catch(error=>{console.error(error);process.exitCode=1;});
