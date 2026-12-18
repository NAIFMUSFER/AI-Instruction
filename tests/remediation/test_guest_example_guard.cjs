'use strict';
// Review 12: in the visitor's own draft («/»), an example opened from «ابدأ من مثال» or from
// the panel's example cards replaced his design unasked, and autosave then wrote over it.
// It is asked first now, in the page's own dialog. The shipped guest entry runs here with a
// fake DOM that keeps the real order of a click: the document's capture listeners, then the
// button's own handler (set by the workspace before this page loads), then this page's.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const { stripModuleSyntax } = require('../lib/app_source.js');
// Run the imported review inside the same simulated DOM as the guest page.
const source = ['brief-decisions.mjs','guest-workspace.js'].map(file =>
  stripModuleSyntax(fs.readFileSync('public/app/ui/'+file,'utf8'),file)).join('\n');

const OWN = () => ({ meta: { name: 'بيتي' }, site: { w: 24, d: 30 }, floors: { ground: { rooms: [{ id: 'r1', rect: [0, 0, 5, 4] }] } } });
const RESIDENTIAL = () => ({ meta: { acs_apartment: { source: 'synthetic_sample' } }, site: { w: 20, d: 25 } });
const WAREHOUSE = () => ({ meta: { acs_warehouse: { sample: true } }, site: { w: 120, d: 80 } });
// The first sample a visitor sees is the villa on its plot (owner IMG_1070).
const VILLA = () => ({ meta: { acs_sample: { kind: 'villa', source: 'synthetic_sample', storeys_drawn: 1 } }, site: { w: 25, d: 36, boundary_wall: true, features: [] } });
const settle = () => new Promise(resolve => setImmediate(resolve));

async function guest({ recovery, scope = 'acs_guest_project_v2', projectId = null }) {
  const nodes = new Map(), capture = [];
  let boot, release, focused = null, downloads = 0, model = null;
  const drawn = [];
  function element(id) {
    if (nodes.has(id)) return nodes.get(id);
    const listeners = {};
    const node = {
      id, value: '', dataset: {}, classList: { add() {}, remove() {} }, open: false, returnValue: '',
      setAttribute() {}, before() {}, after() {}, append() {}, replaceChildren() {},
      focus() { focused = id; },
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
      // A native dialog closed by Escape keeps an empty returnValue.
      close(value) { if (!node.open) return; node.open = false; if (value !== undefined) node.returnValue = value; node.dispatch('close'); },
    };
    nodes.set(id, node);
    return node;
  }
  const document = {
    readyState: 'loading',
    body: { classList: { add() {} }, append(banner) { nodes.set(banner.id, banner); }, prepend(banner) { nodes.set(banner.id, banner); } },
    // No skip links in this page: the bar goes first in the body (guest-workspace.js, FX-06).
    querySelectorAll: () => [],
    createElement: () => element('created-' + nodes.size),
    getElementById: id => id === 'acsGuestBanner' ? nodes.get(id) : element(id),
    querySelector: () => null,
    addEventListener(name, fn, useCapture) {
      if (name === 'DOMContentLoaded') boot = fn;
      if (name === 'click' && useCapture === true) capture.push(fn);
    },
    removeEventListener() {},
  };
  const ACS = {
    guest: true,
    exportModel: () => model,
    showExample() { drawn.push('residential'); this.setModel(RESIDENTIAL()); },
    showVillaExample() { drawn.push('villa'); this.setModel(VILLA()); },
    setModel(value) { model = value; this.guestWorkspace?.modelChanged(); },
    persistence: { recover: () => new Promise(resolve => { release = resolve; }) },
  };
  // The workspace's own handlers (workspace-ui-wiring.js), in place before this page loads.
  element('loadExample').onclick = () => ACS.showExample();
  element('loadWarehouse').onclick = () => { drawn.push('warehouse'); ACS.setModel(WAREHOUSE()); };
  element('bJson').onclick = () => { downloads++; };
  const { carryGuestBrief } = await import('../../public/app/ui/guest-brief-transfer.mjs');
  const { decide, reviewBrief, splitDecisions } = await import('../../public/app/core/brief-decisions.mjs');
  vm.runInNewContext(source, { document, carryGuestBrief, decide, reviewBrief, splitDecisions, window: { history: {state:null}, addEventListener() {}, ACS, ACS_AUTH: { storageScope: () => scope, guestProjectId: projectId } }, innerWidth: 1440, setTimeout, clearTimeout,
    journey: () => false });   // core/journey.mjs, an import of the module
  const ready = boot();
  release(recovery);
  await ready;
  drawn.length = 0;   // the example the page opens with is drawn at boot
  return { ACS, element, drawn, model: () => model, focused: () => focused, downloads: () => downloads };
}

(async () => {
  // The visitor's own design, recovered in the default scope.
  const g = await guest({ recovery: { ok: true, project: { model: OWN() } } });
  const dialog = g.element('guestReplaceDialog');
  assert.deepEqual(g.model(), OWN());
  assert.equal(g.ACS.guestWorkspace.savedSubject(), 'draft', "the bar names the visitor's own design as his draft");

  g.element('guestExample').click();
  assert.equal(dialog.open, true, 'an example over his design is asked first');
  assert.equal(g.focused(), 'guestReplaceKeep', 'keeping the design is the default answer');
  assert.deepEqual(g.model(), OWN(), 'nothing is drawn before the answer');
  g.element('guestReplaceDownload').click();
  assert.equal(g.downloads(), 1, 'the design can be downloaded from the question');
  assert.equal(dialog.open, true, 'and the question stays open after the download');
  g.element('guestReplaceKeep').click();
  await settle();
  assert.equal(dialog.open, false);
  assert.deepEqual(g.model(), OWN(), 'keeping the design keeps it');
  assert.deepEqual(g.drawn, []);
  assert.equal(g.focused(), 'guestStart', 'the focus returns to «مشروع جديد»');
  // «فيلا بمسبح» is an example like the others: asked first, and kept by the default answer.
  g.element('guestVilla').click();
  assert.equal(dialog.open, true, 'the villa over his design is asked first');
  g.element('guestReplaceKeep').click();
  await settle();
  assert.deepEqual(g.model(), OWN(), 'keeping the design keeps it');
  assert.deepEqual(g.drawn, []);

  g.element('guestExample').click();
  dialog.close();   // Escape
  await settle();
  assert.deepEqual(g.model(), OWN(), 'Escape keeps the design');

  g.element('guestWarehouse').click();
  assert.equal(dialog.open, true);
  g.element('guestReplaceGo').click();
  await settle();
  assert.deepEqual(g.model(), WAREHOUSE(), 'a confirmed example is drawn');
  assert.deepEqual(g.drawn, ['warehouse']);
  assert.equal(g.ACS.guestWorkspace.savedSubject(), 'example', 'the bar then names the example');

  // Over an example nothing is asked: one example replaces the other at once, as before.
  g.element('guestExample').click();
  assert.equal(dialog.open, false, 'no question over an example');
  assert.deepEqual(g.model(), RESIDENTIAL());
  assert.deepEqual(g.drawn, ['warehouse', 'residential']);

  // The panel's example cards draw over the same draft: asked the same way.
  g.ACS.setModel(OWN());
  g.element('loadWarehouse').click();
  assert.equal(dialog.open, true, 'a panel card over his design is asked first');
  assert.deepEqual(g.drawn, ['warehouse', 'residential'], "the card's own handler waits for the answer");
  g.element('guestReplaceKeep').click();
  await settle();
  assert.deepEqual(g.model(), OWN());
  assert.equal(g.focused(), 'loadWarehouse');
  g.element('loadExample').click();
  g.element('guestReplaceGo').click();
  await settle();
  assert.deepEqual(g.model(), RESIDENTIAL(), 'a confirmed card draws its example');
  assert.equal(g.ACS.guestWorkspace.savedSubject(), 'example');
  g.element('loadWarehouse').click();
  assert.equal(dialog.open, false, 'a card over an example is not asked');
  assert.deepEqual(g.model(), WAREHOUSE());
  assert.equal(g.ACS.guestWorkspace.savedSubject(), 'example');

  // The example the page opens with: nothing asked; once changed, it is the visitor's draft.
  const fresh = await guest({ recovery: { ok: false, code: 'NO_RECORDS' } });
  assert.equal(fresh.ACS.guestWorkspace.savedSubject(), 'example');
  fresh.element('guestWarehouse').click();
  assert.equal(fresh.element('guestReplaceDialog').open, false, 'the opening example is replaced without a question');
  assert.deepEqual(fresh.model(), WAREHOUSE());
  const changed = WAREHOUSE(); changed.site.w = 100;
  fresh.ACS.setModel(changed);
  assert.equal(fresh.ACS.guestWorkspace.savedSubject(), 'draft', 'a changed example is the visitor\'s draft');
  fresh.element('guestExample').click();
  assert.equal(fresh.element('guestReplaceDialog').open, true, 'a changed example is asked for');

  // A named project is left as it was.
  const named = await guest({ recovery: { ok: true, project: { model: OWN() } }, scope: 'acs_guest_draft_0f8fad5b-d9cb-469f-a165-70867728950e', projectId: '0f8fad5b-d9cb-469f-a165-70867728950e' });
  named.element('loadWarehouse').click();
  assert.equal(named.element('guestReplaceDialog').open, false, 'a named project keeps its behaviour');
  assert.deepEqual(named.drawn, ['warehouse']);
  console.log('PASS an example never replaces the visitor\'s own design unasked, and the save line names what it saves');
})().catch(error => { console.error(error); process.exitCode = 1; });
