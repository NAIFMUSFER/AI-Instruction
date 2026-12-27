/* The phone's Back button closes what is open on the visitor's page before it leaves the site
   (audit 2026-12-25). Whatever covers the building (the project sheet, a dialog, a room's card,
   the walk) takes one step of the tab's history when it opens; Back takes that step away and the
   thing on top closes. A thing closed by its own ✕ leaves its step behind: Back passes over it,
   so one press still leaves the page when nothing is open. No address changes and nothing is
   navigated from here. */
const MARK = 'acsBack';

// layers: [{open(), close(), element?}], the lowest first. Native dialogs are found by themselves.
export function installBackStep(layers, { win = window, doc = document } = {}) {
  const history = win.history;
  const steps = () => Number(history.state?.[MARK]) || 0;
  let stack = [], last = steps(), at = win.location.href, waiting = false;

  const isOpen = layer => { try { return Boolean(layer.open()); } catch { return false; } };
  // What is open now, in the order it was opened.
  function opened() {
    const now = [...layers.filter(isOpen), ...doc.querySelectorAll('dialog[open]')];
    stack = [...stack.filter(item => now.includes(item)), ...now.filter(item => !stack.includes(item))];
    return stack;
  }
  function note() {
    waiting = false;
    const open = opened().length;
    // A browser passes over the steps of a page nobody has touched yet: they are taken at the
    // first press instead.
    if (win.navigator?.userActivation?.hasBeenActive === false) return;
    try { while (steps() < open) history.pushState({ ...history.state, [MARK]: steps() + 1 }, ''); } catch { /* the browser's own limit */ }
    last = steps(); at = win.location.href;
  }
  function soon() {
    if (waiting) return;
    waiting = true;
    win.setTimeout(note, 0);
  }

  win.addEventListener('popstate', () => {
    const here = steps(), was = last, elsewhere = win.location.href !== at;
    last = here; at = win.location.href;
    // Forward, or a link inside the page: not the visitor's Back.
    if (elsewhere || here >= was) return;
    const open = opened();
    if (open.length <= here) { history.back(); return; }   // it was closed by its own button
    try { open[open.length - 1].close(); } catch { /* the page stays; the next Back goes on */ }
    soon();
  });
  for (const event of ['click', 'keyup']) doc.addEventListener(event, soon, true);
  for (const event of ['acs:guest-view', 'acs:guest-walk']) win.addEventListener(event, soon);
  if (typeof win.MutationObserver === 'function') {
    const seen = new win.MutationObserver(soon);
    seen.observe(doc.documentElement, { subtree: true, attributes: true, attributeFilter: ['open'] });
    for (const { element } of layers) if (element) seen.observe(element, { attributes: true, attributeFilter: ['class', 'hidden'] });
  }
  soon();
  return { opened: () => opened().length, steps };
}
