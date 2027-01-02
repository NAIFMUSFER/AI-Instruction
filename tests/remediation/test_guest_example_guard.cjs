'use strict';
// Review 12: in the visitor's own draft («/»), an example opened from «ابدأ من مثال» or from
// the panel's example cards replaced his design unasked, and autosave then wrote over it.
// Audit 2026-12-25: the protection is in the save (trust/saved-design.mjs, tried in a real
// browser by test_guest_saved_design.cjs), so nothing is asked here: this page only has to tell
// the save what is an example and what is his. The shipped guest entry runs here with a fake
// DOM that keeps the real order of a click.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const guestReview = require('../lib/guest_review.js');
const { stripModuleSyntax } = require('../lib/app_source.js');
// Run the imported review inside the same simulated DOM as the guest page.
const source = ['brief-decisions.mjs','guest-workspace.js'].map(file =>
  stripModuleSyntax(fs.readFileSync('public/app/ui/'+file,'utf8'),file)).join('\n');

const OWN = () => ({ meta: { name: 'بيتي' }, site: { w: 24, d: 30 }, floors: { ground: { rooms: [{ id: 'r1', rect: [0, 0, 5, 4] }] } } });
const RESIDENTIAL = () => ({ meta: { acs_apartment: { source: 'synthetic_sample' } }, site: { w: 20, d: 25 } });
const WAREHOUSE = () => ({ meta: { acs_warehouse: { sample: true } }, site: { w: 120, d: 80 } });
// The first sample a visitor sees is the villa on its plot (owner IMG_1070).
const VILLA = () => ({ meta: { acs_sample: { kind: 'villa', source: 'synthetic_sample', storeys_drawn: 1 } }, site: { w: 25, d: 36, boundary_wall: true, features: [] } });

async function guest({ recovery, scope = 'acs_guest_project_v2', projectId = null }) {
  const nodes = new Map(), capture = [];
  let boot, release, model = null;
  const drawn = [], restored = [], notes = [], events = new Map();
  function element(id) {
    if (nodes.has(id)) return nodes.get(id);
    const listeners = {};
    const node = {
      id, value: '', dataset: {}, classList: { add() {}, remove() {} }, open: false, returnValue: '',
      setAttribute() {}, removeAttribute() {}, remove() { nodes.delete(id); }, before() {}, after() {}, append() {}, replaceChildren() {},
      focus() {},
      closest(selector) { return selector.split(',').includes('#' + id) ? node : null; },
      getBoundingClientRect: () => ({ left: 0, right: 1e4, top: 0, bottom: 1e4 }),
      addEventListener(name, fn, options) { (listeners[name] ||= []).push({ fn, once: options?.once === true }); },
      dispatch(name, event = {}) {
        for (const listener of [...(listeners[name] || [])]) {
          if (listener.once) listeners[name].splice(listeners[name].indexOf(listener), 1);
          listener.fn(event);
        }
      },
      click() {
        let stopped = false;
        const event = { target: node, clientX: 1, clientY: 1, preventDefault() {}, stopPropagation() { stopped = true; } };
        for (const fn of capture) fn(event);
        if (stopped) return;
        node.onclick?.(event);
        node.dispatch('click', event);
      },
      showModal() { node.open = true; },
      close() { node.open = false; },
    };
    nodes.set(id, node);
    return node;
  }
  const document = {
    readyState: 'loading',
    documentElement: { classList: { contains: () => false } },   // not the first page
    body: { classList: { add() {} }, append(banner) { nodes.set(banner.id, banner); }, prepend(banner) { nodes.set(banner.id, banner); } },
    // No skip links in this page: the bar goes first in the body (guest-workspace.js, FX-06).
    querySelectorAll: () => [],
    createElement: () => element('created-' + nodes.size),
    getElementById: id => id === 'acsGuestBanner' ? nodes.get(id) : element(id),
    querySelector: () => null,
    addEventListener(name, fn, useCapture) {
      if (name === 'DOMContentLoaded') boot = fn;
      if (name === 'click' && useCapture === true) capture.push(fn);
      if (name.startsWith('acs:')) events.set(name, fn);
    },
    removeEventListener() {},
  };
  const ACS = {
    guest: true,
    exportModel: () => model,
    showExample() { drawn.push('residential'); this.setModel(RESIDENTIAL()); },
    showVillaExample() { drawn.push('villa'); this.setModel(VILLA()); },
    setModel(value) { model = value; notes.length = 0; this.guestWorkspace?.modelChanged(); },
    engineerNotes: () => notes,
    sampleCopy: kind => (kind === 'villa' ? VILLA() : RESIDENTIAL()),
    restoreProject(project, options) { restored.push([project, options]); this.setModel(project.model); },
    persistence: { recover: () => new Promise(resolve => { release = resolve; }) },
  };
  // The workspace's own handlers (workspace-ui-wiring.js), in place before this page loads.
  element('loadExample').onclick = () => ACS.showExample();
  element('loadWarehouse').onclick = () => { drawn.push('warehouse'); ACS.setModel(WAREHOUSE()); };
  const { carryGuestBrief, returnGuestBrief } = await import('../../public/app/ui/guest-brief-transfer.mjs');
  const { decide, reviewBrief, splitDecisions } = await import('../../public/app/core/brief-decisions.mjs');
  // What a refused change is answered with (review 2026-12-29); the buttons themselves are the browser suites'.
  const ways = { ...await import('../../public/app/core/written-change.mjs'), ...await import('../../public/app/ui/guest-confirm-card.mjs') };
  vm.runInNewContext(source, { document, CHANGE_SCOPE: '', ...ways, ...await guestReview(document), showSteps() {}, installBackStep() {}, installConfirmCard: () => ({ hide() {}, edit() {}, confirm() {}, ask() {}, askConflict() {}, open: false }), carryGuestBrief, returnGuestBrief, decide, reviewBrief, splitDecisions, window: { history: {state:null}, addEventListener() {}, ACS, ACS_AUTH: { storageScope: () => scope, guestProjectId: projectId } }, innerWidth: 1440, setTimeout, clearTimeout,
    journey: () => false, CHANGES_HERE: 'ما غيّرته هنا لم يُحفظ بعد.' });   // core/journey.mjs, an import of the module
  const ready = boot();
  release(recovery);
  await ready;
  drawn.length = 0;   // the example the page opens with is drawn at boot
  return { ACS, element, drawn, restored, notes, model: () => model, send: (name, detail) => events.get(name)({ detail }) };
}

(async () => {
  // The visitor's own design, recovered in the default scope.
  const g = await guest({ recovery: { ok: true, project: { model: OWN() } } });
  assert.deepEqual(g.model(), OWN());
  assert.equal(g.ACS.guestWorkspace.savedSubject(), 'draft', "the bar names the visitor's own design as his draft");

  // An example is looked at: it is drawn at once, without a question, and it is an example to
  // the save (trust/saved-design.mjs), which leaves his design where it is.
  for (const [button, kind, model] of [['guestExample', 'residential', RESIDENTIAL], ['guestVilla', 'villa', VILLA], ['guestWarehouse', 'warehouse', WAREHOUSE],
    ['loadExample', 'residential', RESIDENTIAL], ['loadWarehouse', 'warehouse', WAREHOUSE]]) {
    g.ACS.setModel(OWN());
    assert.equal(g.ACS.guestWorkspace.savedSubject(), 'draft');
    g.drawn.length = 0;
    g.element(button).click();
    assert.deepEqual(g.drawn, [kind], button + ' draws its example once');
    assert.deepEqual(g.model(), model());
    assert.equal(g.ACS.guestWorkspace.savedSubject(), 'example', button + ' is an example, not his design');
    assert.equal(g.ACS.guestWorkspace.untouched(g.model()), true);
    assert.equal(g.ACS.guestWorkspace.untouched(OWN()), false);
  }
  // A changed example, or one he wrote a note on, is his.
  const changed = WAREHOUSE(); changed.site.w = 100;
  g.ACS.setModel(changed);
  assert.equal(g.ACS.guestWorkspace.savedSubject(), 'draft', "a changed example is the visitor's draft");
  g.element('guestWarehouse').click();
  g.notes.push({ text: 'وسّع الرصيف' });
  assert.equal(g.ACS.guestWorkspace.savedSubject(), 'draft', "an example with the visitor's note is his");

  // The example the page opens with.
  const fresh = await guest({ recovery: { ok: false, code: 'NO_RECORDS' } });
  assert.equal(fresh.ACS.guestWorkspace.savedSubject(), 'example');

  // What came back from the device comes back whole, under its own name.
  assert.deepEqual(JSON.parse(JSON.stringify(g.restored)), [[{ model: OWN() }, { saved: true }]]);
  const noted = await guest({ recovery: { ok: true, project: { model: VILLA(), notes: [{ text: 'وسّع هذه الغرفة' }] } } });
  assert.equal(noted.restored.length, 1, 'an example with his note on it is put back, not today\'s sample');
  const kept = await guest({ recovery: { ok: true, project: { model: VILLA() } } });
  assert.equal(kept.restored.length, 0, 'an example saved untouched is not his project');

  // What the save says, said in the bar (trust/wiring.js sends these).
  g.send('acs:design-kept', { count: 1 });
  assert.match(g.element('guestFeedback').textContent, /حفظنا تصميمك السابق.*مشاريعي على هذا الجهاز/);
  g.send('acs:design-behind');
  assert.match(g.element('guestFeedback').textContent, /تصميمك محفوظ كما هو/);
  g.element('guestDraftChanged').hidden = true;
  g.send('acs:draft-changed', { here: true });
  assert.equal(g.element('guestDraftChanged').hidden, false, 'the two ways on are shown');
  assert.match(g.element('guestFeedback').textContent, /نافذة أخرى.*فلم نحفظ فوقه.*لم يُحفظ بعد/);
  g.send('acs:draft-changed', { here: false });
  assert.doesNotMatch(g.element('guestFeedback').textContent, /لم يُحفظ بعد/);
  console.log('PASS an example is looked at, never saved over the visitor\'s own design, and the save line names what it saves');
})().catch(error => { console.error(error); process.exitCode = 1; });
