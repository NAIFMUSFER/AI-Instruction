/* ============================================================================
   tools/verify-provenance-browser.js — the manual console check must not
   report more than it measured (review 33).

     node tests/remediation/test_verify_provenance_script.js

   The script is pasted into the browser console on the deployed site. It
   used to print "PROVENANCE INTEGRITY = VERIFIED" while rows of its own table
   were PARTIAL, read whatever report was already on the page when a new
   generation produced none, and called a present <canvas> "renders".

   Here the script runs unchanged in a vm context against a minimal fake page
   (the same element ids, a report box the fake generator fills, a JSON export
   the script captures). No browser and no network: this pins the script's own
   verdict logic, not the deployed application.
   ========================================================================== */
'use strict';
const fs = require('fs'), path = require('path'), vm = require('vm');

const ROOT = path.resolve(__dirname, '..', '..');
const SRC = fs.readFileSync(path.join(ROOT, 'tools', 'verify-provenance-browser.js'), 'utf8');

let pass = 0, fail = 0;
const chk = (n, c, d) => { c ? (pass++, console.log('  ✓', n))
  : (fail++, console.log('  ✗', n, d === undefined ? '' : String(d).slice(0, 300))); };

const GOOD = 'عدد الأدوار الذي طلبته: 2\n◇ أضافه النظام تلقائياً: سطح تقني\n'
  + 'لم يُنفَّذ تحقّق مطابقة لأي كود';
// the exclusion is listed before the system additions, as the report orders them
const GOOD_NO_LIFT = 'مُستبعَد: مصعد\n' + GOOD;
const JSON_EXPORT = {
  meta: { requirements: [{ source: 'user' }] },
  floors: { g: { rooms: [{ objects: [{ kind: 'car', count: 2 }, { kind: 'stairs', count: 1 }] }] } },
  levels: [{}]
};

/* page: { initial, reply(prompt) → report text or null (no new report) } */
async function runScript(page) {
  const out = { logs: [], errors: [], table: null };
  class El {
    constructor(id) { this.id = id; this._html = ''; this.value = ''; this.onclick = null; }
    set innerHTML(v) { this._html = String(v); }
    get innerHTML() { return this._html; }
    get innerText() { return this._html; }
    click() { if (this.onclick) this.onclick(); }
  }
  class HTMLAnchorElement { click() { out.downloaded = true; } }
  const els = {};
  ['reportBox', 'descText', 'genText', 'genLLM', 'bJson', 'engineWarn']
    .forEach(id => { els[id] = new El(id); });
  els.reportBox.innerHTML = page.initial || '';
  const ctx = {
    console: {
      log: (...a) => out.logs.push(a.join(' ')),
      error: (...a) => out.errors.push(a.join(' ')),
      table: rows => { out.table = rows; }
    },
    document: {
      getElementById: id => els[id] || null,
      querySelector: sel => (sel === 'canvas' ? {} : null),
      querySelectorAll: sel => (sel === 'canvas' ? [{}] : [])
    },
    getComputedStyle: () => ({ display: 'none' }),
    HTMLAnchorElement,
    Blob,
    URL: { createObjectURL: () => 'blob:fake' },
    JSON,
    Promise,
    // every wait in the script resolves on the next turn: the test is fast,
    // and the fake generator below still answers after the click returns.
    setTimeout: fn => setImmediate(fn)
  };
  ctx.window = ctx;
  ctx.window.ACS = { ready: true };
  els.genText.onclick = () => setImmediate(() => {
    const r = page.reply(els.descText.value);
    if (r !== null) els.reportBox.innerHTML = r;
  });
  els.bJson.onclick = () => {
    ctx.URL.createObjectURL(new Blob([JSON.stringify(JSON_EXPORT)]));
    new HTMLAnchorElement().click();
  };
  vm.createContext(ctx);
  await vm.runInContext(SRC, ctx);
  out.verdict = out.logs.filter(l => /PROVENANCE INTEGRITY|FAILED CHECKS/.test(l)).pop() || '';
  return out;
}

(async () => {
  const isNoLift = p => /بدون مصعد/.test(p);

  console.log('\n== the harness reaches the VERIFIED verdict when every check passes ==');
  const ok = await runScript({ reply: p => (isNoLift(p) ? GOOD_NO_LIFT : GOOD) });
  chk('every row PASS → VERIFIED', /PROVENANCE INTEGRITY = VERIFIED/.test(ok.verdict)
      && (ok.table || []).every(r => r.status === 'PASS'),
      ok.verdict + ' ' + JSON.stringify((ok.table || []).filter(r => r.status !== 'PASS')));
  chk('the JSON export was captured, not downloaded', !ok.downloaded
      && (ok.table || []).some(r => /JSON provenance exported/.test(r.check) && r.status === 'PASS'));

  console.log('\n== a PARTIAL row is never reported as VERIFIED ==');
  const noDisclosure = GOOD.replace('لم يُنفَّذ تحقّق مطابقة لأي كود', '');
  const part = await runScript({
    reply: p => (isNoLift(p) ? 'مُستبعَد: مصعد\n' + noDisclosure : noDisclosure) });
  const partialRows = (part.table || []).filter(r => r.status === 'PARTIAL');
  chk('precondition: the table holds a PARTIAL row and no FAIL',
      partialRows.length === 1 && !(part.table || []).some(r => r.status === 'FAIL'),
      JSON.stringify(part.table));
  chk('the verdict says PARTIAL and names the row, not VERIFIED',
      /PROVENANCE INTEGRITY = PARTIAL/.test(part.verdict)
      && part.verdict.indexOf(partialRows.length ? partialRows[0].check : '?') >= 0
      && !/VERIFIED \(all checks passed/.test(part.verdict), part.verdict);

  console.log('\n== a report left from an earlier generation is not read as the new one ==');
  // The page already shows a passing villa report; the new villa generation
  // produces nothing, the second one answers. Read the old way, the stale
  // report passed the first half and the whole run printed VERIFIED.
  const stale = await runScript({
    initial: GOOD, reply: p => (isNoLift(p) ? GOOD_NO_LIFT : null) });
  chk('no verdict of VERIFIED is printed', !/= VERIFIED/.test(stale.verdict)
      && !stale.logs.some(l => /= VERIFIED/.test(l)), stale.verdict);
  chk('the script reports that no new report appeared',
      stale.errors.some(e => /لم يظهر تقرير التغطية/.test(e)), JSON.stringify(stale.errors));
  const secondMissing = await runScript({ reply: p => (isNoLift(p) ? null : GOOD) });
  chk('a second generation that produces nothing is a FAIL row of its own',
      (secondMissing.table || []).some(r => /Second report appeared/.test(r.check)
        && r.status === 'FAIL') && /FAILED CHECKS/.test(secondMissing.verdict),
      secondMissing.verdict);

  console.log('\n== a present canvas is not called a rendering ==');
  chk('no check claims the canvas "renders"',
      (ok.table || []).every(r => !/renders/i.test(r.check))
      && (ok.table || []).some(r => /canvas present/.test(r.check)),
      JSON.stringify((ok.table || []).map(r => r.check)));

  console.log('\n──────────────────────────────────────────────');
  console.log('VERIFY PROVENANCE SCRIPT: ' + pass + ' passed, ' + fail + ' failed');
  if (fail) process.exit(1);
})().catch(e => { console.error(e && e.stack || e); process.exit(1); });
