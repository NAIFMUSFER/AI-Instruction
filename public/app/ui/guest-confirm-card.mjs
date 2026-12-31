import { briefWithChange, designerTakes, doablePart } from '../core/local-apartment.mjs';
import { splitChange } from '../core/written-change.mjs';
/* The visitor's one confirmation card, in the studio and in the simplified view.
   «فهمنا: …» before anything is drawn (owner decision 2): one tap on «ارسم» draws exactly the
   model summarised here; «عدّل» returns to the description. The same card asks for a missing
   value, and which value is meant when the description and a field disagree. Nothing is drawn
   and nothing is sent from here. */
import { apartmentConfirmation } from '../core/local-apartment.mjs';
import { previewRoute } from './guest-brief-transfer.mjs';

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


// Keep offsets in the textarea's original UTF-16 string. This is a conservative
// review filter, not a compliance score: recognise ordinary shell vocabulary and
// names present in the candidate. A new word, qualification or relationship must
// not disappear just because the sentence also mentioned a recognised room.
const plain = value => String(value).toLowerCase().replace(/[ً-ْٰـ]/gu, '')
  .replace(/[أإآ]/gu,'ا').replace(/ة/gu,'ه').replace(/٫/gu,'.')
  .replace(/[٠-٩۰-۹]/gu, d => String(d.charCodeAt(0) & 15));
const tokens = text => plain(text).match(/[\p{L}]+|\d+(?:\.\d+)?/gu) || [];
const common = new Set(tokens('السلام عليكم ورحمة الله وبركاته مرحبا مساء صباح الخير شكرا فضلا لو سمحت أريد أبغى ابغا ابي احتاج حط لي ارسم صمم تصميم مخطط عندي على مع من في لكل كل فيه فيها بها به يوجد تتكون مكونة يتكون مكون عدد اجمالي المجموع و إلى هذا هذه هو هي عبارة مقاس مقاسه أبعاد مساحة مساحته عرض عرضه عمق عمقه م متر امتار x ارض مبنى بناء أرضي دور أدوار ادواره طابق طوابق دوران دورين طابقين اول ثان ثاني ثالث رابع خامس شامل شاملة غير فوقه واحد واحدة اثنان اثنين اثنتين ثلاث ثلاثة اربع اربعة خمس خمسة ست ستة'));
const flats = tokens('عمارة عماره بناية بنايه سكني سكنية شقق شقة شقتان شقتين الشقتين شققها نبي نبغى ابغى نريد');
// «بدون مصعد», «ما نبي مسبح ولا قبو»: what he ruled out, when the drawing holds none of it, is done and asks for no review.
const NO_ROOM = '(?:ال)?(?:ملحق|قبو|بدروم|مسبح|نافوره|مصعد)';
const RULED_OUT = new RegExp(`(^|\\s)و?(?:بدون|بلا|(?:ما|لا)\\s+(?:[نا]?ب[يى]|[نا]?بغ[يىا]|[نا]ريد|[نا]حتاج))\\s+(${NO_ROOM}(?:\\s+و(?:لا\\s+|بدون\\s+)?${NO_ROOM})*)(?!\\p{L})`, 'gu');
const warehouse = tokens('مستودع هنجر مخزن توزيع ارتفاع ارتفاعه الصافي صاف تحميل منطقة مناطق كلها');
const forms = word => {
  const stem = word.replace(/^و/u,'');
  return [word,stem,stem.replace(/^(?:ب|ل)?(?:ال)?/u,''),stem.replace(/^لل/u,'')];
};
const has = (words, word) => forms(word).some(v => words.has(v));

// A floor count, plot dimension or bedroom count is not evidence for a
// dimension inside a room. Likewise, the existence of a lift or bathroom
// cannot prove it belongs to each individual unit or bedroom.
function localScopeReview(phrase) {
  const room = /(?:مطبخ|مطابخ|مجلس|مجالس|غرف|صاله|حمام|دور(?:ه|ات)\s+مياه|مكتب|مخزن|مصعد|درج|غسيل|مقلط|طعام|مدخل)/u;
  if (!room.test(phrase)) return '';
  // Scope the measurement to the room. A building size followed by
  // «ومكتب واحد» is not the size of the office.
  const measure = /عرض|عمق|ارتفاع|طول|مساحه|مساحت|ابعاد|مقاس|صافي|\d\s*(?:م(?:تر|ترا)?|امتار|[×*x]|في\s*\d)(?!\p{L})/u;
  for (const part of phrase.split(/\s+و(?=\s*(?:ال)?(?:مطبخ|مطابخ|مجلس|غرف|صاله|حمام|دور|مكتب|مخزن|مصعد|درج|مقلط|مدخل|مبني|ارض|شقت|في\s|ب?ارتفاع))/u)) {
    if (room.test(part) && /\d/u.test(part) && measure.test(part))
      return 'راجع قياس الفراغ نفسه وتأكد من المقاس الصافي';
  }
  if (/(?:ل?كل\s+(?:ال)?غرف|(?:دور|طابق)\s+(?:ال)?(?:ارضي|اول|ثاني|ثالث|رابع|خامس)|(?:مصعد|درج|مدخل).{0,20}خاص|خاص.{0,20}(?:مصعد|درج|مدخل))/u.test(phrase)
    || (/(?:كل\s+(?:ال)?(?:شقه|دور|طابق))/u.test(phrase) && /(?:مصعد|درج|خاص|مشترك|واحد|غسيل)/u.test(phrase)))
    return 'راجع توزيع الفراغات وما يخصّ كل غرفة أو شقة أو دور';
  return '';
}

export function unverifiedRequirements(text, model) {
  const a = model?.meta?.acs_apartment, w = model?.meta?.acs_warehouse;
  if ((!a && !w) || !text) return [];
  const known = new Set([...common, ...(w ? warehouse : flats)]);
  const rooms = Object.values(model.floors || {}).flatMap(f => f.rooms || []);
  const roles = new Set(rooms.map(r => r.role));
  const add = value => { for (const token of tokens(value)) known.add(token.replace(/^ال/u, '')); };
  // A room name alone says nothing about adjacency, access, materials or
  // privacy. Do not build a vocabulary of qualifiers from the customer's text.
  if (a) {
    for (const [role, nouns] of Object.entries({
      bedroom:'غرفة غرف نوم', kitchen:'مطبخ', living:'صالة معيشة عائلية', bathroom:'حمام عائلي خاص مشترك دورة مياه للضيوف',
      majlis:'مجلس ضيوف', laundry:'غسيل', dining:'طعام', stairs:'درج', elevator:'مصعد', entrance:'مدخل'
    })) if (roles.has(role)) add(nouns);
    if (a.understanding?.entrance?.source === 'text') add({N:'شمال شمالي', E:'شرق شرقي', W:'غرب غربي', S:'جنوب جنوبي'}[a.street_edge] || '');
    if (a.understanding?.courtyard?.value) add('فناء داخلي');
  }
  if (w) {
    if (w.receiving) add('استلام وارد');
    if (w.shipping) add('شحن صادر');
    if (w.receiving || w.shipping) add('رصيف أرصفة');
    if (rooms.some(r => /office/.test(r.id))) add('مكتب مكاتب إداري');
    if (rooms.some(r => /storage|rack/.test(r.id))) add('تخزين أرفف رفوف بالتات');
    for (const room of rooms) if (room.id !== 'envelope') add(room.name || '');
  }
  const pairs = [[a?.width_m,a?.depth_m], [model.site?.w,model.site?.d], w?.building_rect?.slice(2),
    [a?.understanding?.courtyard?.value?.w,a?.understanding?.courtyard?.value?.d]].filter(p => p?.every(Number.isFinite));
  const values = new Set([...pairs.flat(), a?.occupied_levels, a?.occupied_levels-1, a?.units_per_floor, a?.units_total,
    a?.bedrooms_per_unit, w?.shipping?.count, w?.receiving?.count, model.wall_h, 1]);
  const result = [];
  const things = {'ملحق':/ملحق|annex/, 'قبو':/قبو|بدروم|basement/, 'بدروم':/قبو|بدروم|basement/, 'مسبح':/مسبح|pool/, 'نافوره':/نافوره|fountain/, 'مصعد':/مصعد|elevator|lift/};
  function absent(word) {
    const occupied = (model.levels || []).filter(l => l.kind !== 'roof');
    return occupied.length > 0 && occupied.length === a.occupied_levels && occupied.every(l => Number.isInteger(l.index) && l.index >= 0)
      && ![...model.levels,...rooms,...(model.site?.features || [])].some(item => things[word].test(plain([item.name,item.kind,item.role,item.template].join(' '))));
  }
  function check(start, end) {
    const raw = text.slice(start, end), phrase = raw.trim();
    if (!/[\p{L}\p{N}]/u.test(phrase)) return;
    // An exclusion is already satisfied if this apartment really holds no such thing.
    // Keep questions, qualifiers and what else the phrase says visible.
    const listed = plain(phrase).replace(/^((?:ال)?(?:ملحق|قبو|بدروم|مسبح|نافوره|مصعد))\s*[:：]\s*(?:بدون|لا|لا يوجد)$/u, 'بدون $1');
    const normal = a ? listed.replace(RULED_OUT, (all, lead, names) => names.match(/ملحق|قبو|بدروم|مسبح|نافوره|مصعد/gu).every(absent) ? lead : all).trim() : listed;
    if (!/[\p{L}\p{N}]/u.test(normal)) return;
    const parts = tokens(normal);
    const numbers = parts.filter(word => /^\d/u.test(word));
    const dimensions = [...normal.matchAll(/(?<![\d.])(\d+(?:\.\d+)?)\s*(?:م(?:تر)?\s*)?(?:×|x|\*|في)\s*(\d+(?:\.\d+)?)/gu)];
    const counts = /(?:^|\s)(?:و)?(?:\d+|اثنان|اثنين|اثنتين|ثلاثه?|اربعه?|خمسه?|سته?)\s*(?:مطابخ|مطبخ|مجلس|مجالس|صاله|صالات|دور(?:ه|ات)\s+مياه|حمام|مكتب|مدخل|درج|مصعد)/u;
    const scoped = localScopeReview(normal);
    let why;
    if (w?.clear_height_verified===false && /ارتفاع.{0,14}صاف|صافي.{0,8}ارتفاع/u.test(normal)) why = 'لم نتحقق من الارتفاع الصافي';
    else if (w && /(?:مكاتب|مكتب|ادار)/u.test(normal) &&
      /(?:طابق|دور|ميزانين|علوي|فوق|اول|ثان|ثالث)/u.test(normal))
      why = 'راجع الدور المطلوب للمكاتب';
    else if (scoped) why = scoped;
    else if (counts.test(normal)
      || dimensions.some(([,x,y]) => !pairs.some(([width,depth]) => width === +x && depth === +y))
      || numbers.some(n => !values.has(+n))) why = 'راجع المقاس أو العدد';
    else if (/غرف(?:ه|تين|تان|تي)?\s+(?:ال)?نوم/u.test(normal) &&
      (a?.understanding?.not_drawn?.some(r => r.key === 'bedrooms') || a?.understanding?.bedrooms?.source === 'proposal' ||
       (a?.bedrooms_per_unit !== 1 && /غرفه\s+(?:ال)?نوم\s+(?:واحده|1)(?![\p{L}\d])/u.test(normal))))
      why = 'راجع عدد غرف النوم وتوزيعها';
    else if (/(?:بدون|بلا\s|(?:^|\s)و?لا\s|تجنب|ممنوع|استبع|دون\s|غير\s+(?!الارضي)|ما\s+(?:ابي|ابغ)|لازم|ضروري)/u.test(normal)) why = 'راجع الشرط أو الاستبعاد';
    else if (/(?:ملاصق|بجوار|بالقرب|مجاور|خصوصي|يفتح|يطل|يصل|وصول|تهوي|اناره|اضاء|عزل|مسار|امام|خلف|بعيد|بجانب|متصل|مقابل|بين\s)/u.test(normal)) why = 'راجع الموضع أو العلاقة بين الفراغات';
    else if (parts.some(word => !/^\d/u.test(word) && !has(known,word))) why = 'لم نتحقق من كل تفاصيل العبارة';
    if (!why) return;
    const offset = start + raw.length - raw.trimStart().length;
    result.push({ start:offset, end:offset + phrase.length, text:phrase, reason:why });
  }
  let cursor = 0;
  for (const split of text.matchAll(/[\r\n؛;!?؟•]|(?<!\p{N})[.،,]|[.،,](?!\p{N})/gu)) {
    check(cursor, split.index);
    cursor = split.index + 1;
  }
  check(cursor, text.length);
  return result;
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
    + '<div id="guestConfirmRequirements" hidden></div>'
    + '<div class="guest-confirm-actions">'
    + '<label id="guestConfirmReview" hidden><input id="guestConfirmAccept" type="checkbox">راجعت المقاسات المقترحة وما لم يُنفّذ، وأرغب في رسم مسودة أولية للدراسة.</label>'
    + '<button id="guestConfirmDraw" type="button">ارسم</button><button id="guestConfirmEdit" type="button">عدّل</button></div>';
  place(card);
  const actions = card.querySelector('.guest-confirm-actions');
  const isolated = !!globalThis.ACS_API?.previewSignIn;
  const review = $('guestConfirmReview'), accept = $('guestConfirmAccept'), drawButton = $('guestConfirmDraw');
  accept.addEventListener('change', () => { drawButton.disabled = !review.hidden && !accept.checked; });
  let pending = null, asked = [], source = null;

  function hide() {
    card.hidden = true;
    pending = null;
    source = null;
    showRequirements([]);
  }
  function edit() {
    hide();
    said('');
  }
  // The card's parts for this turn: what is not given is not shown.
  function fill(mode, title, { question = '', rows = [], choices = [], notDrawn = [], sizes = [], draw = null, reviewRequired = false, items = [] } = {}) {
    pending = draw;
    source = description.value;
    showRequirements(items);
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
    actions.querySelector('.guest-preview-route')?.remove();
    isolateMeasurements(card);
    card.dataset.mode = mode;
    card.hidden = false;
  }
  function showRequirements(items) {
    const area = $('guestConfirmRequirements');
    area.hidden = !items.length;
    area.replaceChildren();
    if (!items.length) return;
    const original = description.value;
    const heading = make('h4', { id:'guestRequirementsTitle', tabIndex:-1, textContent:'عبارات تحتاج مراجعتك ('+items.length+')' });
    const list = make('ol'), more = make('button', { type:'button', className:'guest-more-requirements' });
    let next = 0;
    function appendBatch() {
      const first = next;
      for (const item of items.slice(first,first+8)) {
        const quote = make('span', { dir:'auto', textContent:item.text });
        const button = make('button', { type:'button', textContent:'عدّل العبارة' });
        button.setAttribute('aria-label','عدّل العبارة رقم '+(++next));
        button.addEventListener('click', () => {
          edit();
          description.focus();
          if (description.value === original) description.setSelectionRange(item.start,item.end);
          description.scrollIntoView({ block:'center' });
        });
        list.append(make('li', {}, quote, make('small', { textContent:item.reason }), button));
      }
      more.hidden = next === items.length;
      more.textContent = 'اعرض المزيد ('+(items.length-next)+' متبقية)';
      if (first) {
        isolateMeasurements(list);
        list.children[first].querySelector('button').focus();
      }
    }
    appendBatch();
    more.addEventListener('click', appendBatch);
    area.append(heading, make('p', { textContent:'لم نتحقق من تنفيذ هذه العبارات بالكامل في المسودة المحلية. يمكنك تعديل أي عبارة في وصفك الأصلي. لا تعني هذه القائمة أن بقية الشروط مطابقة.' }), list, more);
  }
  function confirmWarehouse(model, draw) {
    const items = unverifiedRequirements(description.value, model);
    if (!items.length) { draw(); return; }
    const w = model.meta.acs_warehouse;
    const rows = [{key:'building', label:'مبنى المستودع', value:w.building_rect.slice(2).join(' × ')+' م'},
      {key:'site', label:'الأرض', value:[model.site.w,model.site.d].join(' × ')+' م', assumed:w.plot_source==='derived_from_building'}];
    for (const [key,label] of [['receiving','أرصفة الاستلام'],['shipping','أرصفة الشحن']]) {
      if (w[key]) rows.push({key,label,value:String(w[key].count),assumed:w[key].count_source!=='brief'});
    }
    present({ title:'راجع مسودة المستودع', rows }, items, draw);
  }
  function confirm(model, draw) {
    present(apartmentConfirmation(model), unverifiedRequirements(description.value,model), draw);
  }
  function present(summary, items, draw) {
    const sizes = summary.sizes || [], reviewRequired = summary.reviewRequired === true;
    const partial = Boolean(items.length || summary.notDrawn?.length || sizes.length || reviewRequired);
    fill('confirm', summary.title, { rows: summary.rows.map(confirmRow), notDrawn: summary.notDrawn || [], sizes, draw, reviewRequired, items });
    drawButton.setAttribute('aria-describedby', 'guestConfirmTitle guestConfirmRows' + ($('guestConfirmUnsupported').hidden ? '' : ' guestConfirmUnsupported') + (items.length ? ' guestRequirementsTitle' : '') + (reviewRequired ? ' guestConfirmReview' : ''));
    if (partial && isolated) {
      actions.prepend(previewRoute(description, true));
    } else if (partial) {
      const designer = make('a', {id:'guestConfirmSizesDesigner',href:'/?signin=1',className:'guest-invite'},
        make('strong', {textContent:sizes.length ? 'صمّم بمقاساتي بالذكاء الاصطناعي' : 'تابع مع المصمم بالذكاء الاصطناعي'}),
        make('small', {textContent:'بعد الدخول راجع الوصف والتكلفة قبل التأكيد. ينتقل النص فقط، فاكتب فيه المقاسات.'}));
      actions.prepend(designer);
    }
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
    drawButton.textContent = sizes.length ? 'ارسم بالمقاسات المقترحة' : partial ? 'ارسم المسودة الجزئية' : 'ارسم';
    if (sizes.length) said('راجع ما فهمناه، ثم اضغط «ارسم بالمقاسات المقترحة» أو «صمّم بمقاساتي».');
    else if (partial) said('راجع ما لم نتحقق منه، ثم اختر «ارسم المسودة الجزئية» أو «تابع مع المصمم».');
    const route = $('guestConfirmSizesDesigner') || actions.querySelector('.guest-copy-brief');
    // Avoid keyboard activation of a partial drawing by default.
    actions.scrollIntoView({ block:'nearest' });
    if (route?.getClientRects().length) route.focus({preventScroll:true});
    else if (partial) {
      $('guestConfirmTitle').tabIndex = -1;
      $('guestConfirmTitle').focus({preventScroll:true});
    } else drawButton.focus({preventScroll:true});
  }
  // A question is asked once, in the card; the line under the form only points to it (launch
  // round 3, L3-20: the same question was shown twice).
  function asking() {
    said('لم يُرسم شيء بعد: أجب في البطاقة أعلاه.');
    const choices = $('guestConfirmChoices');
    const first = [...choices.querySelectorAll('button, a')].find(node => node.getClientRects().length) || $('guestConfirmEdit');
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
    if (designer) choices.push(make('li', {}, isolated ? previewRoute(description) :
      make('a', { id: 'guestConfirmDesigner', href: '/?signin=1', className: 'guest-invite', textContent: 'صمّم بالذكاء الاصطناعي بعد الدخول' })));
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
    if (description.value !== source) { edit(); description.focus(); return; }
    const draw = pending;
    hide();
    draw?.();
  });
  $('guestConfirmEdit').addEventListener('click', () => {
    const target = $(FIELD[asked.find(key => key !== 'building_or_plot_size')]) || description;
    edit();
    target.focus();
  });
  return { hide, edit, confirm, confirmWarehouse, ask, askConflict, get open() { return !card.hidden; } };
}

/* What he can press under a refusal: a button for each {text, press}, a link for each {text, href}. No refusal
   is shown without one (visitor check 2026-12-29). `place` is the empty element kept for them. */
export function showSteps(place, steps = []) {
  const main = globalThis.ACS_API?.previewSignIn;   // a preview build has no accounts of its own: the main site opens beside it
  place.replaceChildren(...steps.map(({ press, ...props }) => {
    if (main && props.href?.startsWith('/?signin=1')) Object.assign(props, { href: main, target: '_blank' });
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
