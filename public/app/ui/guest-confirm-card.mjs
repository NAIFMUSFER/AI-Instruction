import { briefWithChange, designerTakes, doablePart } from '../core/local-apartment.mjs';
import { splitChange } from '../core/written-change.mjs';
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
// The field a missing value belongs to.
const FIELD = { width: 'bldW', depth: 'bldD', levels: 'nFloors', plotWidth: 'siteW', plotDepth: 'siteD' };

// Each room size the visitor asked for beside the size the free draft will draw (UI review
// 2026-12-10: one run-on sentence hid them).
function roomSizesTable(sizes) {
  const table = make('table', { className: 'guest-confirm-sizes' });
  const head = table.createTHead().insertRow();
  for (const textContent of ['الغرفة', 'طلبت', 'سيُرسم']) head.append(make('th', { scope: 'col', textContent }));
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
    + '<div class="guest-confirm-actions"><button id="guestConfirmDraw" type="button">ارسم</button><button id="guestConfirmEdit" type="button">عدّل</button></div>';
  place(card);
  const actions = card.querySelector('.guest-confirm-actions');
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
  function fill(mode, title, { question = '', rows = [], choices = [], notDrawn = [], sizes = [], draw = null } = {}) {
    pending = draw;
    asked = [];
    $('guestConfirmTitle').textContent = title;
    $('guestConfirmQuestion').textContent = question;
    $('guestConfirmQuestion').hidden = !question;
    $('guestConfirmRows').replaceChildren(...rows);
    $('guestConfirmRows').hidden = !rows.length;
    $('guestConfirmChoices').replaceChildren(...choices);
    $('guestConfirmChoices').hidden = !choices.length;
    // What the visitor asked for that this generator cannot draw yet, before drawing.
    const unsupported = $('guestConfirmUnsupported');
    unsupported.querySelector('ul').replaceChildren(...notDrawn.map(textContent => make('li', { textContent })));
    unsupported.querySelector('.guest-confirm-sizes')?.remove();
    if (sizes.length) unsupported.append(roomSizesTable(sizes));
    unsupported.hidden = !notDrawn.length;
    $('guestConfirmDraw').hidden = !draw;
    $('guestConfirmSizesDesigner')?.remove();
    card.dataset.mode = mode;
    card.hidden = false;
  }
  function confirm(model, draw) {
    const summary = apartmentConfirmation(model), sizes = summary.sizes || [];
    fill('confirm', summary.title, { rows: summary.rows.map(confirmRow), notDrawn: summary.notDrawn || [], sizes, draw });
    // Final audit 2026-12-11 (UX-5, P3-1): sizes the draft replaces are the visitor's to
    // accept; the button says so, and the way to the asked sizes is a button, not a sentence.
    $('guestConfirmDraw').textContent = sizes.length ? 'ارسم بالمقاسات المقترحة' : 'ارسم';
    if (sizes.length) {
      // Live check 2026-12-11: the line under the form named «ارسم» beside the renamed button.
      said('راجع ما فهمناه، ثم اضغط «ارسم بالمقاسات المقترحة» أو «صمّم بمقاساتي».');
      // The page's sign-in handler (audit UXF-08) carries the brief for this link too.
      actions.append(make('a', { id: 'guestConfirmSizesDesigner', href: '/?signin=1', className: 'guest-invite', textContent: 'صمّم بمقاساتي (حساب مجاني)' }));
    }
    // A screen reader hears what it is asked to confirm with the button (A-4).
    $('guestConfirmDraw').setAttribute('aria-describedby', 'guestConfirmTitle guestConfirmRows' + ($('guestConfirmUnsupported').hidden ? '' : ' guestConfirmUnsupported'));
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
    for (const answer of answers || []) choices.push(make('li', {}, choice({ className: 'guest-confirm-answer', textContent: answer + ' م' }, () => {
      description.value = description.value.trim().replace(/[.،,؛]?$/, '. ') + answer + ' م.';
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
      question: 'اختر القيمة المقصودة لكل بند، ثم نعرض عليك ما فهمناه قبل الرسم.',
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

/* What he can press under a refusal: a button for each {text, press}, a link for each {text, href}. No refusal
   is shown without one (visitor check 2026-12-29). `place` is the empty element kept for them. */
export function showSteps(place, steps = []) {
  place.replaceChildren(...steps.map(({ press, ...props }) => {
    const step = make(props.href ? 'a' : 'button', { ...(props.href ? {} : { type: 'button' }), className: 'guest-step', textContent: props.text });
    if (props.id) step.id = props.id;
    if (props.href) step.href = props.href;
    if (props.target) Object.assign(step, { target: props.target, rel: 'noopener' });
    if (press) step.addEventListener('click', press);
    return step;
  }));
  place.hidden = !steps.length;
}
// His words could not be kept for the sign-in page: he copies them himself.
export const copySteps = (text, write) => [{ text: 'انسخ الوصف', press: async event => {
  const button = event.target;
  try { await navigator.clipboard.writeText(text); button.textContent = 'نُسخ الوصف'; } catch { write(text); }
} }, { text: 'الدخول في تبويب جديد', href: '/?signin=1', target: '_blank' }];
export const DESIGNER_STEP = { id: 'guestDesignerInvite', text: 'صمّم بالذكاء الاصطناعي (تسجيل مجاني)', href: '/?signin=1&signup=1' };
// A note beside a change that was made names what it left out (core/written-change.mjs changeNote).
export const undoneIn = note => /لا يشمل هذا التعديل|نفّذنا من /.test(note);
// Whole parts between the marks and lines, not letters: «أضف دور» does not stand in «أضف دورة مياه في السطح». A comma may have come between two of its
// words (core/written-change.mjs withChange).
const partsOf = text => splitChange(text).join('\n').split(/[،,؛;\n]+/).map(part => part.trim().split(/\s+/).join(' ')).filter(Boolean);
const holds = (text, words) => {
  const own = partsOf(words).join(' '), box = partsOf(text);
  return !!own && box.some((part, from) => { let run = ''; return box.slice(from).some(next => { run += (run && ' ') + next; return run === own; }); });
};
/* The refused changes this page wrote in the box that he has left there. */
export const stillThere = (box, changes) => changes.filter(one => holds(box, one));
/* The ways on from a change the free draft does not make: the part of it that it can, when there is one, then a new
   description and the AI designer, both with his description and the change after it. `text` is that description.
   apply(part, left), write(text, changes): what the page does; drawnFrom: the description of a building that keeps none; earlier: the
   changes refused before that still stand in his box, kept with this one. */
export function changeSteps(change, model, { apply, write, drawnFrom = '', earlier = [] }) {
  const textOf = changes => drawnFrom ? [drawnFrom, ...changes].join('\n') : briefWithChange(model, changes.join('، ')), alone = textOf([change]);
  const kept = [...earlier.filter(one => !holds(alone, one)), change], text = kept.length > 1 ? textOf(kept) : alone, { does, left } = doablePart(change, model);
  return { text, steps: [
    ...(does ? [{ id: 'guestDoablePart', text: 'نفّذ «' + does + '» فقط', press: () => apply(does, left) }] : []),
    { id: 'guestWriteNew', text: 'اكتب وصفًا جديدًا', press: () => write(text, kept) },
    ...(designerTakes(change) ? [DESIGNER_STEP] : [])] };
}
