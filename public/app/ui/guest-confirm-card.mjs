/* The visitor's one confirmation card, in the studio and in the simplified view.
   «فهمنا: …» before anything is drawn (owner decision 2): one tap on «ارسم» draws exactly the
   model summarised here; «عدّل» returns to the description. The same card asks for a missing
   value, and which value is meant when the description and a field disagree. Nothing is drawn
   and nothing is sent from here. */
import { apartmentConfirmation } from '../core/local-apartment.mjs';

const $ = id => document.getElementById(id);
const make = (tag, props = {}, ...children) => {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children);
  return node;
};
// Keep width × depth in the same order the visitor typed, even in an RTL
// paragraph. Isolate only the numbers, preserving the original text, events
// and Arabic unit. Never parse the visitor's words as HTML.
function isolateMeasurements(card) {
  const walker = document.createTreeWalker(card, NodeFilter.SHOW_TEXT);
  const queue = [];
  while (walker.nextNode()) {
    const node = walker.currentNode;
    if (node.data.includes('×') && !node.parentElement.closest('bdi')) queue.push(node);
  }
  for (const node of queue) {
    const pieces = node.data.split(/([0-9٠-٩۰-۹]+(?:[.٫][0-9٠-٩۰-۹]+)?\s*×\s*[0-9٠-٩۰-۹]+(?:[.٫][0-9٠-٩۰-۹]+)?)/u);
    if (pieces.length > 1)
      node.replaceWith(...pieces.map((textContent, i) => i % 2 ? make('bdi', { dir: 'ltr', textContent }) : document.createTextNode(textContent)));
  }
}

// The field a missing value belongs to.
const FIELD = { width: 'bldW', depth: 'bldD', levels: 'nFloors', plotWidth: 'siteW', plotDepth: 'siteD' };

// Each room size the visitor asked for beside the size the free draft will draw (UI review
// 2026-12-10: one run-on sentence hid them).
function roomSizesTable(sizes, proposed = false) {
  const table = make('table', { className: 'guest-confirm-sizes' });
  const head = table.createTHead().insertRow();
  for (const textContent of ['الغرفة', 'طلبت', proposed ? 'المقترح' : 'سيُرسم']) head.append(make('th', { scope: 'col', textContent }));
  const body = table.createTBody();
  for (const size of sizes) {
    const row = body.insertRow();
    row.insertCell().textContent = size.label;
    row.insertCell().textContent = size.asked;
    // A room drawn in two sizes (a living room in each flat's half) shows one size per line.
    row.insertCell().append(...[].concat(size.drawn).map(textContent => make('span', { textContent })));
  }
  return table;
}

function confirmRow(row) {
  const item = make('li', {}, make('strong', { textContent: row.label + ': ' }), make('span', { textContent: row.value }));
  item.dataset.key = row.key;
  if (row.assumed) {
    item.dataset.assumed = 'true';
    item.append(' ', make('em', { className: 'guest-confirm-assumed', textContent: 'افتراض' }));
  }
  // A building that does not leave the land's default setbacks is flagged before drawing (L3-3).
  if (row.warn) {
    item.dataset.warn = 'true';
    item.append(' ', make('em', { className: 'guest-confirm-warn', textContent: 'تنبيه' }));
  }
  if (row.note) item.append(make('small', { textContent: row.note }));
  return item;
}

// Keep the reviewed proposal available with the drawing, including on reload.
// Imported files may be missing the source. Never substitute another project's text.
export const westCore = a => a?.layout === 4 && a.variant === 'west_core';
export function showDraftReview(model, anchor) {
  $('guestDraftReview')?.remove();
  if (!westCore(model?.meta?.acs_apartment)) return;
  const panel = make('details', { id: 'guestDraftReview', className: 'guest-confirm', dir: 'rtl' },
    make('summary', { textContent: 'مراجعة المسودة وقيودها' }));
  try {
    const { rows, notDrawn = [], sizes = [] } = apartmentConfirmation(model);
    panel.append(make('ul', {}, ...rows.map(confirmRow)));
    if (notDrawn.length) panel.append(make('div', { className: 'guest-confirm-unsupported' },
      make('strong', { textContent: 'تفاصيل لم تُنفّذ بالكامل' }),
      make('ul', {}, ...notDrawn.map(textContent => make('li', { textContent })))));
    if (sizes.length) panel.append(roomSizesTable(sizes, true));
    isolateMeasurements(panel);
  } catch {
    panel.replaceChildren(make('summary', { textContent: 'مسودة أولية' }),
      make('p', { textContent: 'تعذّر استرجاع المراجعة من الملف. راجع وصفك قبل إعادة الرسم.' }));
  }
  anchor.after(panel);
}

export function editDraftBrief(a, field) {
  field.value = typeof a.brief === 'string' ? a.brief : '';
  field.dispatchEvent(new Event('input', { bubbles: true }));
  field.setSelectionRange(0, 0);
  field.scrollTop = 0;
  field.focus();
}

/* place(card): puts it in the page. description: the visitor's text field. again(): asks for the
   plan again, once a question is answered. said(text): the one line under the form; '' is the
   line it shows while nothing is asked. */
export function installConfirmCard({ place, description, again = () => {}, said = () => {} }) {
  const card = make('section', { id: 'guestConfirm', className: 'guest-confirm', dir: 'rtl', hidden: true });
  card.setAttribute('role', 'region');
  card.setAttribute('aria-labelledby', 'guestConfirmTitle');
  card.setAttribute('aria-live', 'polite');
  card.innerHTML = '<h3 id="guestConfirmTitle">فهمنا:</h3><p id="guestConfirmQuestion" hidden></p><ul id="guestConfirmRows"></ul>'
    + '<ul id="guestConfirmChoices" class="guest-confirm-choices" hidden></ul>'
    + '<div id="guestConfirmUnsupported" class="guest-confirm-unsupported" hidden><p>لن ترسمه المسودة المجانية:</p><ul></ul></div>'
    + '<label id="guestConfirmReview" hidden><input id="guestConfirmAccept" type="checkbox">راجعت المقاسات المقترحة وما لم يُنفّذ، وأرغب في رسم مسودة أولية للدراسة.</label>'
    + '<div class="guest-confirm-actions"><button id="guestConfirmDraw" type="button">ارسم</button><button id="guestConfirmEdit" type="button">عدّل</button></div>';
  place(card);
  const actions = card.querySelector('.guest-confirm-actions');
  const review = $('guestConfirmReview'), accept = $('guestConfirmAccept'), drawButton = $('guestConfirmDraw');
  accept.addEventListener('change', () => { drawButton.disabled = !review.hidden && !accept.checked; });
  let pending = null, asked = [];

  function hide() {
    card.hidden = true;
    pending = null;
  }
  function edit() {
    hide();
    said('');
  }
  // The card's parts for this turn: what is not given is not shown.
  function fill(mode, title, { question = '', rows = [], choices = [], notDrawn = [], sizes = [], draw = null, reviewRequired = false } = {}) {
    pending = draw;
    asked = [];
    review.hidden = !reviewRequired;
    accept.checked = false;
    drawButton.disabled = reviewRequired;
    $('guestConfirmTitle').textContent = title;
    $('guestConfirmQuestion').textContent = question;
    $('guestConfirmQuestion').hidden = !question;
    $('guestConfirmRows').replaceChildren(...rows);
    $('guestConfirmRows').hidden = !rows.length;
    $('guestConfirmChoices').replaceChildren(...choices);
    $('guestConfirmChoices').hidden = !choices.length;
    // What the visitor asked for that this generator cannot draw yet, before drawing.
    const unsupported = $('guestConfirmUnsupported');
    unsupported.querySelector('p').textContent = reviewRequired ? 'تفاصيل تحتاج مراجعة قبل الرسم' : 'لن ترسمه المسودة المجانية:';
    unsupported.querySelector('ul').replaceChildren(...notDrawn.map(textContent => make('li', { textContent })));
    unsupported.querySelector('.guest-confirm-sizes')?.remove();
    if (sizes.length) unsupported.append(roomSizesTable(sizes, reviewRequired));
    unsupported.hidden = !notDrawn.length && !sizes.length;
    $('guestConfirmDraw').hidden = !draw;
    $('guestConfirmSizesDesigner')?.remove();
    isolateMeasurements(card);
    card.dataset.mode = mode;
    card.hidden = false;
  }
  function confirm(model, draw) {
    const summary = apartmentConfirmation(model), sizes = summary.sizes || [];
    const reviewRequired = summary.reviewRequired === true;
    fill('confirm', summary.title, { rows: summary.rows.map(confirmRow), notDrawn: summary.notDrawn || [], sizes, draw, reviewRequired });
    drawButton.setAttribute('aria-describedby', 'guestConfirmTitle guestConfirmRows' + ($('guestConfirmUnsupported').hidden ? '' : ' guestConfirmUnsupported') + (reviewRequired ? ' guestConfirmReview' : ''));
    if (reviewRequired) {
      drawButton.textContent = 'ارسم المسودة المقترحة';
      said('راجع المقترح والقيود ثم أكّد رغبتك في الرسم، أو عدّل الوصف.');
      // A long summary must start at its first line, not below the limitations.
      const title = $('guestConfirmTitle');
      title.tabIndex = -1;
      title.focus({ preventScroll: true });
      card.scrollIntoView({ block: 'start' });
      return;
    }
    // Final audit 2026-12-11 (UX-5, P3-1): sizes the draft replaces are the visitor's to
    // accept; the button says so, and the way to the asked sizes is a button, not a sentence.
    const partial = Boolean(summary.notDrawn?.length);
    $('guestConfirmDraw').textContent = sizes.length ? 'ارسم بالمقاسات المقترحة' : partial ? 'ارسم المسودة الجزئية' : 'ارسم';
    if (sizes.length) {
      // Live check 2026-12-11: the line under the form named «ارسم» beside the renamed button.
      said('راجع ما فهمناه، ثم اضغط «ارسم بالمقاسات المقترحة» أو «صمّم بمقاساتي».');
      // The page's sign-in handler (audit UXF-08) carries the brief for this link too.
      actions.append(make('a', { id: 'guestConfirmSizesDesigner', href: '/?signin=1', className: 'guest-invite', textContent: 'صمّم بمقاساتي (حساب مجاني)' }));
    } else if (partial) {
      said('راجع ما لن يُطبّق، ثم اختر «ارسم المسودة الجزئية» أو «تابع مع المصمم».');
      actions.append(make('a', { id: 'guestConfirmSizesDesigner', href: '/?signin=1', className: 'guest-invite', textContent: 'تابع مع المصمم (حساب مجاني)' }));
    }
    // Final audit 524 (UX-1): the whole row of choices, «صمّم بمقاساتي» included, comes into
    // view; scrolling to «ارسم» alone left the third choice cut under the fold on a phone.
    actions.scrollIntoView({ block: 'nearest' });
    $('guestConfirmDraw').focus({ preventScroll: true });
  }
  // A question is asked once, in the card; the line under the form only points to it (launch
  // round 3, L3-20: the same question was shown twice).
  function asking() {
    said('لم يُرسم شيء بعد: أجب في البطاقة أعلاه.');
    const choices = $('guestConfirmChoices'), first = choices.querySelector('button, a') || $('guestConfirmEdit');
    choices.scrollIntoView({ block: 'nearest' });  // both answers, then the first of them
    first.scrollIntoView({ block: 'nearest' });
    first.focus({ preventScroll: true });
  }
  const choice = (props, take) => {
    const button = make('button', { type: 'button', ...props });
    button.addEventListener('click', () => { take(); hide(); again(); });
    return button;
  };
  const prefer = values => { window.ACS.guestFieldPreference = { ...window.ACS.guestFieldPreference, ...values }; };
  // proposal: a building size the visitor approves in one tap (it fills the size fields);
  // answers: a question with known answers, one press adds the answer to the brief;
  // designer: this free layout cannot draw it, and the way on is the AI designer (L3-3).
  function ask(message, missing = [], { proposal = null, answers = null, designer = false } = {}) {
    const choices = [];
    if (proposal) choices.push(make('li', {}, choice({ id: 'guestConfirmProposal',
      textContent: 'اعتمد مبنى ' + proposal.width + ' × ' + proposal.depth + ' م' + (proposal.smaller_setbacks ? ' بارتدادات أصغر' : '') }, () => {
      $('bldW').value = proposal.width;
      $('bldD').value = proposal.depth;
      // Review 2026-12-09: the size approved here wins over one written in the description
      // (a courtyard that needs a larger building), instead of asking which one is meant.
      prefer({ width: 'form', depth: 'form' });
    })));
    const unit = missing.includes('dimension_owner') ? ' م' : '';
    for (const answer of answers || []) choices.push(make('li', {}, choice({ className: 'guest-confirm-answer', textContent: answer + unit }, () => {
      description.value = description.value.trim().replace(/[.،,؛]?$/, '. ') + answer + unit + '.';
      description.dispatchEvent(new Event('input', { bubbles: true }));
    })));
    if (designer) choices.push(make('li', {}, make('a', { id: 'guestConfirmDesigner', href: '/?signin=1', className: 'guest-invite', textContent: 'سجّل مجانًا وصمّم بوصفك' })));
    fill('question', 'نحتاج معلومة قبل الرسم', { question: choices.length ? message : message + ' اكتبها في الوصف أو في الحقول.', choices });
    asked = missing;
    asking();
  }
  // The description and a field disagree: the visitor picks one value for each; nothing is preferred silently.
  function askConflict(conflicts) {
    fill('conflict', 'الوصف والحقول مختلفان', {
      question: 'اختر القيمة المقصودة لكل بند قبل الرسم.',
      choices: conflicts.map(conflict => {
        const item = make('li', {}, make('strong', { textContent: conflict.label + ': ' }));
        item.dataset.key = conflict.key;
        for (const [taken, value, source] of [['text', conflict.text, 'من الوصف'], ['form', conflict.form, 'من الحقل']]) {
          const button = choice({ textContent: value + (conflict.unit || '') + ' ' + source }, () => prefer({ [conflict.key]: taken }));
          button.dataset.choice = taken;
          item.append(button);
        }
        return item;
      }),
    });
    asking();
  }
  $('guestConfirmDraw').addEventListener('click', () => {
    if (!review.hidden && !accept.checked) return;
    const draw = pending;
    hide();
    draw?.();
  });
  $('guestConfirmEdit').addEventListener('click', () => {
    const target = $(FIELD[asked.find(key => key !== 'building_or_plot_size')]) || description;
    edit();
    target.focus();
  });
  return { hide, edit, confirm, ask, askConflict, get open() { return !card.hidden; } };
}
