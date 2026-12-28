'use strict';
// Entire client brief through the two local studios. The helper fulfils requests
// from public/ and blocks external services. No upload and no activity on a real site.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const PW = require('../../tools/pw_chromium.js');
const { ROOT, SIZES, guestContext } = require('./lib_guest_browser.cjs');
const brief = fs.readFileSync(process.env.ACS_WEST_BRIEF || path.join(ROOT, 'tests/fixtures/briefs/west-core-apartment-ar.txt'), 'utf8').trim();
const origin = 'https://acs-guest.test';

async function run(browser, size, software) {
  const { context, backend } = await guestContext(browser, size, origin, { serviceWorkers: 'block' });
  const page = await context.newPage();
  const errors = [];
  const label = size.name + (software ? '-simplified' : '-full');
  const screenshot = async name => {
    const dir = process.env.ACS_WEST_EVIDENCE;
    if (!dir) return;
    fs.mkdirSync(dir, {recursive:true});
    await page.screenshot({ path: path.join(dir, label+'-'+name+'.png') });
  };
  const find = s => page.locator(s);
  const read = () => page.evaluate(() => window.ACS.exportModel()?.meta?.acs_apartment || null);
  async function download(selector) {
    const [file] = await Promise.all([page.waitForEvent('download'), find(selector).click()]);
    assert.equal(await file.failure(), null);
    return fs.readFileSync(await file.path());
  }
  async function menu() {
    if (!software && !await find('#guestOptions[open]').count()) await find('#guestTools').click();
  }
  const submit = software ? '#guestSoftwareSubmit' : '#genText';
  const ready = (software ? '#guestSoftwareStudio' : '#acsGuestBanner')+'[data-recovery="complete"]';
  page.on('pageerror', e => errors.push(e.message));
  try {
    await page.goto(origin+'/?guest=1&new=1');
    await find(ready).waitFor();
    const field = find('#descText');
    const confirm = find('#guestConfirm[data-mode="confirm"]');
    const draw = find('#guestConfirmDraw');
    const accept = find('#guestConfirmAccept');
    await field.fill(brief);
    assert.equal(await field.inputValue(), brief, 'the prompt must not be truncated');
    await find(submit).click();
    await confirm.waitFor({timeout:12000});
    assert.equal(await read(), null);
    assert.equal(await draw.isDisabled(), true);
    assert.ok(await accept.isVisible());
    assert.ok(await find('#guestConfirmUnsupported').isVisible());
    const review = await confirm.innerText();
    assert.equal(await confirm.locator('a[href*="signin="]:visible').count(),1);
    assert.match(await confirm.locator('#guestConfirmSizesDesigner').innerText(),/الذكاء الاصطناعي/);
    assert.equal(await find('#guestConfirmUnsupported tbody tr').count(),4);
    assert.match(await find('#guestConfirmRows [data-key="parking"]').innerText(),/المرسوم/);
    assert.doesNotMatch(review,/undefined|null|\[object Object\]|ثابت في المسودة المجانية|3 في كل شقة/);
    assert.match(review,/30\s*×\s*25/);
    assert.match(review,/الغرب/);
    assert.match(review,/الأمام/);
    assert.match(review,/الخلف/);
    assert.match(review,/درج.*(?:هروب|ثان)/);
    assert.ok(await find('#guestConfirm bdi[dir=ltr]').count()>0);
    assert.ok(await confirm.evaluate(el => el.scrollWidth <= el.clientWidth + 1));
    const title = await find('#guestConfirmTitle').boundingBox();
    assert.ok(title && title.y >= 0 && title.y + title.height < size.viewport.height);
    await screenshot('review');
    await accept.check();
    assert.equal(await draw.isEnabled(), true);
    await find('#guestConfirmEdit').click();
    assert.equal(await read(), null);
    assert.equal(await field.inputValue(), brief);
    await find(submit).click();
    await confirm.waitFor();
    assert.equal(await accept.isChecked(), false, 'prior consent is stale');
    assert.equal(await draw.isDisabled(), true);
    await accept.check();
    await draw.scrollIntoViewIfNeeded();
    await screenshot('accept');
    await draw.click();
    await page.waitForFunction(() => window.ACS.exportModel()?.meta?.acs_apartment?.variant==='west_core');
    const a = await read();
    assert.equal(a.layout, 4);
    assert.equal(a.source, 'local_brief');
    assert.equal(a.brief, brief);
    assert.deepEqual(a.bedrooms_by_unit, {west:3,east:2});
    assert.equal(a.occupied_levels,4);
    assert.equal(a.units_total,8);
    assert.ok(a.width_m<30 && a.depth_m<25);
    await page.waitForFunction(() => /محفوظ|حفظنا/.test(document.getElementById('guestSaveStatus').textContent));
    await screenshot('draft');
    await find('#guestPlan').click();
    const svg = find('#guestPlanViewport svg');
    await svg.waitFor();
    assert.match(await find('#guestPlanTitle').innerText(),/المقترح/);
    assert.equal(await svg.locator('[data-furniture=bed]').count(),5);
    assert.ok(await svg.locator('[data-furniture=chair]').count()>=12);
    assert.equal(await svg.locator('[data-lift]').count(),1);
    assert.ok(await svg.locator('[data-stair-object]').count());
    for (const unit of ['west','east']) {
      assert.ok(await svg.locator('[data-unit='+unit+']').count()>0);
      assert.ok((await find('#guestPlanRoom').textContent()).includes(a.unit_labels[unit]));
    }
    for (const floor of ['1','2','3','0']) {
      await find('#guestPlanFloor').selectOption(floor);
      assert.equal(await svg.getAttribute('data-level-index'),floor);
    }
    await screenshot('plan');
    const sheet = (await download('#guestPlanDownload')).toString('utf8');
    assert.match(sheet,/مسودة مقترحة/);
    assert.equal((sheet.match(/data-furniture="bed"/g)||[]).length,5);
    assert.ok(sheet.includes(a.unit_labels.west) && sheet.includes(a.unit_labels.east));
    assert.doesNotMatch(sheet,/\b(?:undefined|NaN)\b/);
    const image=await download('#guestPlanPicture');
    assert.equal(image.subarray(1,4).toString('ascii'),'PNG');
    await find('#guestPlanClose').click();
    await menu();
    const reviewLabel = find('#guestDraftReview summary');
    await reviewLabel.click();
    assert.match(await find('#guestDraftReview').innerText(), /الأمام/);
    await reviewLabel.click();
    const project = JSON.parse((await download('#guestExport')).toString('utf8'));
    assert.equal(project.meta.acs_apartment.variant,'west_core');
    assert.equal(project.meta.acs_apartment.brief,brief);
    await page.reload();
    await find(ready).waitFor();
    assert.equal((await read()).variant,'west_core');
    await menu();
    await find('#guestRevise').click();
    assert.equal(await field.inputValue(),brief);
    await field.fill(brief+'\nأريد مراجعة توزيع الغرف.');
    assert.equal((await read()).brief,brief);
    if (software) {
      await find('#guestReturnDraft').click();
      assert.equal((await read()).brief,brief);
      await find('#guestRevise').click();
    }
    await field.fill(brief);
    await find(submit).click();
    await confirm.waitFor({timeout:12000});
    assert.equal(await draw.isDisabled(), true);
    assert.equal((await read()).brief,brief);
    assert.deepEqual(backend,[]);
    assert.deepEqual(errors,[]);
    console.log('PASS',label,brief.length,'characters, review, consent, 4 floors, JSON/SVG/PNG, reload, edit');
  } catch (e) {
    await screenshot('failure').catch(()=>{});
    console.error(label,errors,backend,(await find('body').innerText()).slice(-700));
    throw e;
  } finally { await context.close(); }
}

(async()=>{
  for (const software of [true,false]) {
    const browser = await PW.launch(software ? {args:['--disable-webgl']} : {});
    try { for (const size of SIZES) await run(browser,size,software); }
    finally { await browser.close(); }
  }
})().catch(error=>{console.error(error);process.exitCode=1;});
