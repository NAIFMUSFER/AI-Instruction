// The phone's Back button closes what is open before it leaves the site (ui/back-step.mjs,
// audit 2026-12-25). A small history stands in for the browser's: pages before this one, a
// state per entry, and Back that calls popstate as a browser does.
import assert from 'node:assert/strict';
import { installBackStep } from '../../public/app/ui/back-step.mjs';

let passed = 0;
const check = (name, run) => { run(); passed++; console.log('  ok ' + name); };

function tab({ active = true, state = null } = {}) {
  const entries = [{ url: 'https://elsewhere.test/', state: null, page: 'before' }, { url: 'https://acs.test/', state, page: 'acs' }];
  let index = 1; const queue = [], listeners = {}, dialogs = [];
  const run = () => { while (queue.length) queue.shift()(); };
  const go = by => {
    const next = Math.max(0, Math.min(entries.length - 1, index + by)), left = entries[next].page !== entries[index].page;
    if (next === index) return;
    index = next;
    if (!left) (listeners.popstate || []).forEach(f => f({ state: entries[index].state }));
  };
  const win = {
    location: { get href() { return entries[index].url; } },
    navigator: { userActivation: { hasBeenActive: active } },
    setTimeout: f => { queue.push(f); return queue.length; },
    addEventListener: (name, f) => (listeners[name] ||= []).push(f),
    history: {
      get state() { return entries[index].state; },
      pushState(value) { entries.length = index + 1; entries.push({ ...entries[index], state: structuredClone(value) }); index++; },
      replaceState(value) { entries[index].state = structuredClone(value); },
      back: () => queue.push(() => go(-1)),
    },
  };
  const doc = { documentElement: {}, addEventListener: (name, f) => (listeners['doc:' + name] ||= []).push(f),
    querySelectorAll: () => dialogs.filter(d => d.shown) };
  return {
    win, doc, dialogs, entries,
    get page() { return entries[index].page; },
    get depth() { return entries[index].state?.acsBack || 0; },
    press() { (listeners['doc:click'] || []).forEach(f => f()); run(); },
    back() { go(-1); run(); },
    forward() { go(1); run(); },
    link(hash) { entries.length = index + 1; entries.push({ url: 'https://acs.test/' + hash, state: null, page: 'acs' }); index++;
      (listeners.popstate || []).forEach(f => f({ state: null })); run(); },
    run, touch() { win.navigator.userActivation.hasBeenActive = true; },
  };
}
const layer = name => { const it = { name, shown: false, close: () => { it.shown = false; } }; it.open = () => it.shown; return it; };

check('Back closes the sheet and stays on the page; the next one leaves', () => {
  const t = tab(), sheet = layer('sheet'); installBackStep([sheet], t); t.run();
  sheet.shown = true; t.press(); assert.equal(t.depth, 1);
  t.back(); assert.equal(sheet.shown, false); assert.equal(t.page, 'acs');
  t.back(); assert.equal(t.page, 'before');
});
check('two things open close one at a time, the last opened first', () => {
  const t = tab(), sheet = layer('sheet'), card = layer('card'); installBackStep([sheet, card], t);
  card.shown = true; t.press(); sheet.shown = true; t.press(); assert.equal(t.depth, 2);
  t.back(); assert.deepEqual([card.shown, sheet.shown], [true, false]);
  t.back(); assert.deepEqual([card.shown, t.page], [false, 'acs']);
  t.back(); assert.equal(t.page, 'before');
});
check('a dialog over the sheet closes first', () => {
  const t = tab(), sheet = layer('sheet'), plan = layer('plan'); installBackStep([sheet], t);
  sheet.shown = true; t.press(); t.dialogs.push(plan); plan.shown = true; t.press();
  t.back(); assert.deepEqual([sheet.shown, plan.shown], [true, false]);
});
check('a thing closed by its own ✕ costs no extra press', () => {
  const t = tab(), sheet = layer('sheet'); installBackStep([sheet], t);
  sheet.shown = true; t.press(); sheet.shown = false; t.press();
  t.back(); assert.equal(t.page, 'before');
});
check('opened and closed many times, the history does not grow', () => {
  const t = tab(), sheet = layer('sheet'); installBackStep([sheet], t);
  for (let i = 0; i < 20; i++) { sheet.shown = true; t.press(); sheet.shown = false; t.press(); }
  assert.equal(t.entries.length, 3); t.back(); assert.equal(t.page, 'before');
});
check('the dialog closed by ✕, the sheet still open: Back closes the sheet', () => {
  const t = tab(), sheet = layer('sheet'), plan = layer('plan'); t.dialogs.push(plan); installBackStep([sheet], t);
  sheet.shown = true; t.press(); plan.shown = true; t.press(); plan.shown = false; t.press();
  t.back(); assert.equal(sheet.shown, false); assert.equal(t.page, 'acs');
});
check('a link inside the page and Forward close nothing', () => {
  const t = tab(), sheet = layer('sheet'); installBackStep([sheet], t);
  sheet.shown = true; t.press(); t.link('#main'); assert.equal(sheet.shown, true);
  t.back(); sheet.shown = false; t.press(); t.back(); assert.equal(t.page, 'before');
  const f = tab(), menu = layer('menu'); installBackStep([menu], f);
  menu.shown = true; f.press(); f.back(); f.forward(); assert.equal(f.page, 'acs');
});
check('a sheet the page opened by itself takes its step at the first press', () => {
  const t = tab({ active: false }), sheet = layer('sheet'); sheet.shown = true; installBackStep([sheet], t); t.run();
  assert.equal(t.depth, 0); t.touch(); t.press(); assert.equal(t.depth, 1);
});
check('what the entry already holds (the description being written) stays in it', () => {
  const t = tab({ state: { acsDescription: 'عمارة' } }), sheet = layer('sheet'); installBackStep([sheet], t);
  sheet.shown = true; t.press(); assert.deepEqual(t.win.history.state, { acsDescription: 'عمارة', acsBack: 1 });
});
check('a page reloaded over an old step leaves with one press', () => {
  const t = tab(); t.entries.push({ ...t.entries[1], state: { acsBack: 1 } }); t.forward();
  installBackStep([layer('sheet')], t); t.run();
  t.back(); assert.equal(t.page, 'before');
});
console.log(`BACK STEP: ${passed} passed`);
