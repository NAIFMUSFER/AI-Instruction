// Step 01 smart reading: one paid, confirmed provider read of the brief, shown in
// an editable Arabic «فهمنا» card. Nothing reaches the step-01 fields until the
// owner confirms the card. When the read fails or is unavailable, the free
// local reader («اقرأ الأرقام من وصفي») runs instead with a clear message.
// All program text is shown with textContent/value only.
import {SCHEMA,SIDE_AR,POSITION_AR,ROLE_AR,OUTDOOR_AR,STAIR_AR,OUTPUT_AR,OUTPUT_READY,programChecks,programTextChecks,villaAllocation,checkProgram,programFields,levelSummary,dwellingLabel,programKey,clone} from '../core/brief-reader.mjs';
import {normalizeNumberText} from '../core/brief-program.mjs';
import {flatHomes} from '../core/floor-program.mjs';
import {AUTO_PLACEMENT} from '../core/plot-rules.mjs';
import {readGuests,villaFields} from '../core/residential-program.mjs';
import {fromList,typedText} from './brief-review.mjs';

const POLL_MS = 3000;
// Review 95: the words that say one dwelling spans floors (a duplex), as the reader's instructions list them.
const DUPLEX_WORDS = /دوبلكس|دوبليكس|دبلكس|duplex|(?:شق[ةه]|يمتد|تمتد|ممتد[ةه]?)\s+(?:من|عل[ىي])\s+(?:ال)?(?:دورين|الدورين|طابقين)/iu;
// Owner-facing reasons when the service answers without Arabic text.
export const READ_FAILURES = {
  BRIEF_READ_INVALID_JSON:'لم يرجع الذكاء الاصطناعي برنامجًا مقروءًا بالصيغة المطلوبة.',
  BRIEF_PROGRAM_INVALID:'رجع برنامج فيه قيم خارج الحدود المدعومة، فلم نعرضه.',
  BRIEF_PROGRAM_INCONSISTENT:'رجع برنامج بأبعاد متعارضة، فلم نعرضه. راجع أرقام وصفك.',
  ACS_PROVIDER_BUDGET_EXHAUSTED:'احتاجت القراءة أكثر من الطلب الواحد المسموح، فتوقفت دون تكلفة إضافية.',
  ACS_UPSTREAM_NOT_CONFIGURED:'خدمة الذكاء الاصطناعي غير متاحة الآن.',
  GENERATION_IN_PROGRESS:'توجد مهمة جارية لهذا المشروع؛ انتظر انتهاءها ثم أعد القراءة.',
  PROVIDER_OUTCOME_UNKNOWN:'توقف الخادم أثناء القراءة.',
  SERVER_RESTART:'توقفت القراءة قبل أن تكتمل لأن الخادم أُعيد تشغيله لتحديثه. وصفك كما هو؛ أعد القراءة الذكية.',
};

export function createBriefReader(root, {api, confirmPaid, briefEditor, storageKey, jobKey, localDraftKeys = () => [], onError = () => {}, chosenType = () => null}) {
  const $ = id => root.querySelector('#' + id);
  const el = (tag, text, parent, cls) => {const n = document.createElement(tag); if (text != null) n.textContent = text; if (cls) n.className = cls; if (parent) parent.append(n); return n;};
  const store = {
    get(key) {try {return JSON.parse(localStorage.getItem(key) || 'null');} catch (e) {return null;}},
    set(key, value) {try {localStorage.setItem(key, JSON.stringify(value));} catch (e) {}},
    drop(key) {try {localStorage.removeItem(key);} catch (e) {}},
  };
  const smart = el('button', 'قراءة ذكية بالذكاء الاصطناعي', null, 'cw-smart-read'); smart.type = 'button'; smart.id = 'cwSmartRead';
  const note = el('p', 'طلب واحد للذكاء الاصطناعي، مجانًا في الفترة التجريبية، من دقيقة إلى ثلاث دقائق. تراجع النتيجة قبل أن نعبّئ الحقول.', null, 'cw-muted cw-smart-note'); note.id = 'cwSmartReadNote';
  const progress = el('p', null, null, 'cw-program-status'); progress.id = 'cwProgramStatus';
  progress.setAttribute('role', 'status'); progress.setAttribute('aria-live', 'polite'); progress.hidden = true;
  $('cwReadBrief').after(smart, note, progress);
  const card = el('section', null, null, 'cw-brief-review cw-program'); card.id = 'cwProgramCard'; card.hidden = true;
  card.setAttribute('aria-labelledby', 'cwProgramTitle');
  ($('cwBriefReview') || progress).after(card);
  // Card edits are not step-01 field edits: they stay in the card until confirmed.
  for (const kind of ['input', 'change']) card.addEventListener(kind, e => e.stopPropagation());

  let program = null, confirmed = false, confirmedKey = null, source = null, readBrief = null, jobId = null, startedAt = 0, timer = null, ticker = null;
  // Review 37: the brief the running read was sent; its card belongs to that text, not to the text when it returns.
  let sentBrief = null, epoch = 0, asking = false;
  // The words themselves, whatever their spacing.
  const words = text => String(text ?? '').replace(/\s+/g, ' ').trim();
  const stale = () => !!readBrief && words(readBrief) !== words(value('cwBrief'));
  const changed = 'تغيّر وصفك بعد بطاقة «فهمنا من وصفك»، فلن تُرسل مع الوصف الجديد. اضغط «قراءة ذكية بالذكاء الاصطناعي» لنقرأه من جديد، أو «إلغاء البطاقة» لتتابع بدونها.';
  const value = id => $(id)?.value ?? '';
  const number = text => {const t = normalizeNumberText(text); return t === '' ? null : Number(t);};
  const save = () => {if (program) store.set(storageKey(), {program, confirmed, key:confirmedKey, source, brief:readBrief});};
  const say = (text, bad = false) => {progress.hidden = !text; progress.textContent = text || ''; progress.classList.toggle('bad', bad);};
  const sync = () => {const residential = value('cwType') === 'residential'; smart.hidden = note.hidden = !residential; card.hidden = !program || !residential;};

  // ── editable fields inside the card ──────────────────────────────────────
  function field(parent, label, current, onValue, {kind = 'decimal', id} = {}) {
    const wrap = el('label', null, parent, 'cw-program-field');
    el('span', label, wrap);
    const input = el('input', null, wrap); input.type = 'text'; input.inputMode = kind; input.autocomplete = 'off';
    if (id) input.id = id;
    input.value = current == null ? '' : String(current);
    input.addEventListener('input', () => {
      const n = number(input.value);
      onValue(input.value.trim() === '' ? null : Number.isFinite(n) ? n : NaN);
      refreshChecks();
    });
    return input;
  }
  function choice(parent, label, current, options, onValue, id) {
    const wrap = el('label', null, parent, 'cw-program-field');
    el('span', label, wrap);
    const select = el('select', null, wrap); if (id) select.id = id;
    for (const [key, text] of options) {const o = el('option', text, select); o.value = key;}
    select.value = current ?? '';
    select.addEventListener('change', () => {onValue(select.value || null); refreshChecks();});
    return select;
  }
  function tag(parent, text, cls = 'cw-badge') {return el('span', text, parent, cls);}

  function renderSite(box) {
    const site = program.site;
    const group = el('div', null, box, 'cw-program-group'); el('h4', 'الأرض والشارع', group);
    const grid = el('div', null, group, 'cw-program-grid');
    field(grid, 'عرض الأرض (م)', site.width_m, v => {site.width_m = v;}, {id:'cwProgramWidth'});
    field(grid, 'عمق الأرض (م)', site.depth_m, v => {site.depth_m = v;}, {id:'cwProgramDepth'});
    const sides = [['', 'غير محددة'], ...Object.entries(SIDE_AR).map(([k, v]) => [k, v.replace('ال', '')])];
    // A land may front up to four streets (owner 2026-12-08): the two first are edited here and a
    // third or fourth street read from the brief is kept; a width only stays on a street that is kept.
    const streets = (at, v) => {
      const next = [...site.street_sides]; next[at] = v || '';
      site.street_sides = next.filter((s, i) => s && next.indexOf(s) === i);
      if (site.street_widths_m) for (const s of Object.keys(site.street_widths_m)) if (!site.street_sides.slice(1).includes(s)) delete site.street_widths_m[s];
      if (site.street_widths_m && !Object.keys(site.street_widths_m).length) delete site.street_widths_m;
    };
    choice(grid, 'جهة الشارع (المدخل)', site.street_sides[0] || '', sides, v => streets(0, v), 'cwProgramStreet');
    choice(grid, 'شارع ثانٍ', site.street_sides[1] || '', [['', 'لا يوجد'], ...sides.slice(1)], v => streets(1, v));
    if (site.street_sides.length > 2) el('p', 'وشارع ' + site.street_sides.slice(2).map(s => SIDE_AR[s]).join(' وشارع ') + ' كما في وصفك.', group, 'cw-muted');
    if (site.area_m2 != null) {
      const ok = site.width_m != null && site.depth_m != null && Math.abs(site.width_m * site.depth_m - site.area_m2) <= Math.max(0.5, site.area_m2 * 0.01);
      el('p', 'مساحة الأرض في الوصف ' + site.area_m2 + ' م²' + (ok ? ' — تطابق العرض × العمق.' : '.'), group, 'cw-muted');
    }
    el('h4', 'الارتدادات حول المبنى', group);
    const setbacks = el('div', null, group, 'cw-program-grid cw-program-setbacks');
    for (const s of ['N', 'E', 'S', 'W']) {
      const cell = el('div', null, setbacks);
      const input = field(cell, 'ارتداد ' + SIDE_AR[s] + ' (م)', site.setbacks_m[s], v => {site.setbacks_m[s] = v; mark();}, {id:'cwProgramSetback' + s});
      const badge = tag(cell, '');
      const mark = () => {const given = site.setbacks_m[s] != null; badge.textContent = given ? 'من وصفك' : 'افتراض: يحسبه ACS من الاشتراطات'; badge.dataset.assumed = String(!given);};
      mark();
    }
    el('h4', 'كتلة المبنى', group);
    const block = el('div', null, group, 'cw-program-grid');
    field(block, 'عرض المبنى (م)', site.footprint.width_m, v => {site.footprint.width_m = v;}, {id:'cwProgramBldWidth'});
    field(block, 'عمق المبنى (م)', site.footprint.depth_m, v => {site.footprint.depth_m = v;}, {id:'cwProgramBldDepth'});
    if (site.footprint.position) el('p', 'موضعه في الأرض: ' + POSITION_AR[site.footprint.position] + '. يتحدد الموضع في المخطط من الارتدادات.', group, 'cw-muted');
  }

  function renderRoom(list, unit, room, index) {
    const row = el('li', null, list, 'cw-program-room');
    const head = el('div', null, row, 'cw-program-room-head');
    const name = el('input', null, head); name.type = 'text'; name.value = room.name; name.maxLength = 40; name.setAttribute('aria-label', 'اسم الفراغ');
    name.addEventListener('input', () => {room.name = name.value; refreshChecks(); refreshSummaries();});
    const role = el('select', null, head); role.setAttribute('aria-label', 'استخدام الفراغ');
    for (const [key, text] of Object.entries(ROLE_AR)) {const o = el('option', text, role); o.value = key;}
    role.value = room.role; role.addEventListener('change', () => {room.role = role.value; refreshChecks(); refreshSummaries();});
    const size = el('div', null, row, 'cw-program-room-size');
    field(size, 'العدد', room.count, v => {room.count = v; refreshSummaries();}, {kind:'numeric'});
    // A stated size is clear between the wall faces unless the brief said centreline (owner 2026-12-01).
    const basis = room.basis === 'centreline' ? 'المحوري' : 'الصافي';
    field(size, 'العرض ' + basis + ' (م)', room.width_m, v => {room.width_m = v;});
    field(size, 'العمق ' + basis + ' (م)', room.depth_m, v => {room.depth_m = v;});
    const remove = el('button', '✕', size); remove.type = 'button'; remove.setAttribute('aria-label', 'حذف ' + room.name); remove.title = 'حذف الفراغ';
    remove.addEventListener('click', () => {unit.rooms.splice(index, 1); render();});
    const extra = [room.approx ? 'مقاس تقريبي' : null, room.basis === 'centreline' ? 'مقاس محوري (على محاور الجدران)' : null,
      room.ensuite ? 'بحمام خاص' : null, room.note].filter(Boolean);
    if (extra.length) el('small', extra.join(' · '), row);
  }

  function renderLevels(box) {
    const group = el('div', null, box, 'cw-program-group'); el('h4', 'الأدوار وبرامجها', group);
    program.levels.forEach((level, i) => {
      const details = el('details', null, group, 'cw-program-level'); details.open = i === 0;
      const summary = el('summary', null, details); summary.dataset.level = String(i);
      el('strong', level.name, summary); el('span', ' · ' + levelSummary(level, i, program), summary);
      if (level.note) el('p', level.note, details, 'cw-muted');
      level.units.forEach((unit, u) => {
        const label = () => dwellingLabel(program, i, u) || unit.name || 'الشقة ' + (u + 1);
        if (level.units.length > 1 || unit.name) headings.push([el('h5', label(), details), label]);
        // Review 95: the upper part of the unit of the same name on the floor below
        // (a duplex) is one flat with it; the owner can say so or undo it here.
        // A villa is one dwelling already (programFields), so it is not asked.
        // Asked only when the brief speaks of one (or the flag is set): floors of a
        // building whose flats share their names («شقة 1» on every floor) are not asked.
        const below = i > 0 && unit.name && program.levels[i - 1].units.some(v => v.name === unit.name);
        const asked = unit.continues_below === true || (below && DUPLEX_WORDS.test(readBrief || value('cwBrief')));
        if (program.building_type !== 'villa' && asked) {
          const wrap = el('label', null, details, 'cw-check cw-program-check');
          const joined = el('input', null, wrap); joined.type = 'checkbox'; joined.checked = unit.continues_below === true;
          joined.dataset.continues = i + ':' + u;
          joined.addEventListener('change', () => {
            if (joined.checked) unit.continues_below = true; else delete unit.continues_below;
            for (const [node, text] of headings) node.textContent = text();
            refreshSummaries(); renderSummary(null);
          });
          wrap.append(' ' + (below ? 'يكمل «' + unit.name + '» في ' + program.levels[i - 1].name + ': شقة واحدة على أكثر من دور'
            : 'يكمل شقة في الدور الأسفل، ولا شقة فيه بالاسم نفسه؛ فيُحسب شقة مستقلة'));
        }
        if (unit.bedrooms != null || unit.bathrooms != null)
          el('p', 'المذكور في الوصف: ' + [unit.bedrooms != null ? unit.bedrooms + ' غرف نوم' : null, unit.bathrooms != null ? unit.bathrooms + ' حمامات' : null].filter(Boolean).join('، ') + '.', details, 'cw-muted');
        const list = el('ul', null, details, 'cw-program-rooms');
        unit.rooms.forEach((room, r) => renderRoom(list, unit, room, r));
        const add = el('button', '+ إضافة فراغ', details); add.type = 'button';
        add.addEventListener('click', () => {unit.rooms.push({role:'other', name:'فراغ جديد', count:1, width_m:null, depth_m:null, approx:false, ensuite:false, note:null}); render(); details.open = true;});
      });
      if (!level.units.length) el('p', program.building_type === 'villa' ? 'لم تُوزّع الفراغات بعد.' : 'لا شقق في هذا الدور.', details, 'cw-muted');
    });
  }

  function renderRest(box) {
    const core = program.core, parking = program.parking;
    const group = el('div', null, box, 'cw-program-group'); el('h4', 'الدرج والمواقف', group);
    const grid = el('div', null, group, 'cw-program-grid');
    choice(grid, 'الدرج', core.stair || '', [['', 'غير محدد'], ...Object.entries(STAIR_AR)], v => {core.stair = v;});
    for (const [key, text] of [['elevator', 'مصعد'], ['landing_entries', 'أبواب الشقق من بسطة مشتركة']]) {
      const wrap = el('label', null, grid, 'cw-check cw-program-check');
      const box = el('input', null, wrap); box.type = 'checkbox'; box.checked = core[key] === true;
      box.addEventListener('change', () => {core[key] = box.checked;}); wrap.append(' ' + text);
    }
    field(grid, 'عدد المواقف', parking.count, v => {parking.count = v;}, {kind:'numeric', id:'cwProgramParking'});
    if (parking.stall_width_m != null)
      el('p', 'مقاس الموقف في وصفك ' + parking.stall_width_m + ' × ' + parking.stall_depth_m + ' م' + (parking.note ? ' (' + parking.note + ')' : '') + '.', group, 'cw-muted');
    if (program.outdoor.length) {
      const outdoor = el('div', null, box, 'cw-program-group'); el('h4', 'الأحواش والعناصر الخارجية', outdoor);
      const list = el('ul', null, outdoor, 'cw-program-list');
      for (const item of program.outdoor) {
        const li = el('li', null, list);
        el('strong', item.name, li);
        el('span', ' · ' + [OUTDOOR_AR[item.kind], item.width_m != null ? item.width_m + ' × ' + item.depth_m + ' م' : null, item.location ? POSITION_AR[item.location] : null].filter(Boolean).join(' · '), li);
        // What of the outdoors is drawn is the server's line's to say (acs_brief_reader, #cwProgramUnsupported).
        if (item.note) el('small', item.note, li);
      }
    }
    if (program.facade.materials.length || program.facade.notes.length) {
      const facade = el('div', null, box, 'cw-program-group'); el('h4', 'الواجهة', facade);
      el('p', [...program.facade.materials, ...program.facade.notes].join('، ') + '.', facade);
    }
    const wanted = Object.entries(program.outputs).filter(([, on]) => on);
    if (wanted.length) {
      const outputs = el('div', null, box, 'cw-program-group'); el('h4', 'المخرجات المطلوبة', outputs);
      const list = el('ul', null, outputs, 'cw-program-list');
      for (const [key] of wanted) {const li = el('li', OUTPUT_AR[key] + ' — ', list); tag(li, OUTPUT_READY.has(key) ? 'متاح' : 'غير متاح بعد', OUTPUT_READY.has(key) ? 'cw-badge' : 'cw-badge cw-later');}
    }
  }

  let checksBox = null, summaries = [], headings = [];
  function refreshChecks() {
    if (!checksBox) return;
    checksBox.replaceChildren();
    if (program.building_type === 'villa') renderSummary();
    let notes;
    try {notes = programChecks(program);} catch (e) {notes = [];}
    // The card held to the words of the brief it was read from (not a program opened from the cloud).
    try {if (readBrief) notes = [...notes, ...programTextChecks(program, readBrief)].slice(0, 24);} catch (e) {/* the plain checks stay */}
    // The server's note that it fitted odd values of the read (READ_ADJUSTED) stays until the card is confirmed.
    const adjusted = (Array.isArray(program?.checks) ? program.checks : []).find(c => ['READ_ADJUSTED','ANSWERS_APPLIED'].includes(c?.code) && typeof c.message === 'string');
    if (adjusted && !confirmed) notes = [adjusted, ...notes];
    if (!notes.length) return;
    el('h4', 'تحقق من الأرقام', checksBox);
    const list = el('ul', null, checksBox); for (const n of notes) el('li', n.message, list);
  }
  function refreshSummaries() {
    for (const summary of root.querySelectorAll('#cwProgramCard summary[data-level]')) {
      const level = program.levels[Number(summary.dataset.level)];
      if (level) summary.lastChild.textContent = ' · ' + levelSummary(level, Number(summary.dataset.level), program);
    }
  }

  // A plain summary of what was read: land, building block, floors, parking.
  function renderSummary(box) {
    const site = program.site, rows = [];
    const allocation = villaAllocation(program, readBrief);
    if (allocation) rows.push('غرف النوم الموزّعة في الفيلا '+allocation.count+' من '+allocation.total);
    if (site.width_m != null && site.depth_m != null) rows.push('الأرض ' + site.width_m + ' × ' + site.depth_m + ' م' + (site.street_sides.length ? '، الشارع من ' + site.street_sides.map(s => SIDE_AR[s]).join(' و') : ''));
    if (site.footprint.width_m != null && site.footprint.depth_m != null) rows.push('المبنى ' + site.footprint.width_m + ' × ' + site.footprint.depth_m + ' م');
    program.levels.forEach((level, i) => rows.push(level.name + ': ' + levelSummary(level, i, program)));
    // Review 95: a dwelling over several floors is one flat in the total; B10: a villa owner's own dwelling is none.
    const homes = flatHomes(program);
    if (program.building_type !== 'villa' && homes.length !== program.levels.reduce((n, level) => n + level.units.length, 0)) rows.push('إجمالي الشقق: ' + homes.length);
    if (program.parking.count != null) rows.push('المواقف: ' + program.parking.count);
    if (!rows.length) return;
    // Without a box: the card's summary again, after the owner changed which flats are one.
    const list = box ? el('ul', null, box, 'cw-program-summary') : card.querySelector('#cwProgramSummary');
    if (!list) return;
    list.id = 'cwProgramSummary'; list.replaceChildren();
    for (const text of rows) el('li', text, list);
  }

  // Let the owner place unallocated bedrooms without a second paid read.
  // Detailed rooms stay in the editor. Never overwrite a named room or size.
  function distributeBedrooms(box) {
    const allocation = villaAllocation(program, readBrief);
    if (!allocation?.issue) return;
    const group = el('div', null, box, 'cw-program-group');
    el('h4', 'وزّع غرف النوم على الأدوار', group);
    const hint = el('p', 'لتغيير الغرف المدرجة افتح «تعديل التفاصيل».', group, 'cw-muted');
    const inputs = [], grid = el('div', null, group, 'cw-program-grid');
    program.levels.forEach((level, i) => {
      if (level.units.length > 1 || ['parking','services'].includes(level.use)) return;
      const unit = level.units[0] ?? {name:'الفيلا', bedrooms:null, bathrooms:null, rooms:[]};
      if (unit.bedrooms || unit.rooms.some(r => r.role === 'bedroom') || unit.rooms.length >= 40) return;
      const room = {role:'bedroom', name:'غرفة نوم', count:1, width_m:null, depth_m:null, approx:false, ensuite:false, note:null};
      inputs.push(field(grid, level.name, null, n => {
        if (n === 0 || n == null) {
          unit.rooms = unit.rooms.filter(r => r !== room);
        } else {
          if (!level.units.length) level.units.push(unit);
          room.count = n;
          if (!unit.rooms.includes(room)) unit.rooms.push(room);
        }
        refreshSummaries();
      }, {kind:'numeric', id:'cwBedroomsOnLevel'+i}));
    });
    if (!inputs.length) return;
    hint.textContent = 'اكتب عدد الغرف في كل دور. '+hint.textContent;
    // Only offer a draft on entirely unallocated programs, and never apply
    // it on the owner's behalf. Spare rooms go to the upper floors first.
    if (allocation.count || allocation.total > 12 * inputs.length) return;
    const suggest = el('button', 'اقترح توزيعًا قابلًا للتعديل', el('div', null, group, 'cw-actions'));
    suggest.type = 'button'; suggest.id = 'cwSuggestBedrooms';
    const hide = () => {suggest.hidden = true;};
    for (const input of inputs) input.addEventListener('input', hide);
    suggest.addEventListener('click', () => {
      if (villaAllocation(program, readBrief)?.count !== 0) return;
      const per = Math.floor(allocation.total / inputs.length), extra = allocation.total % inputs.length;
      inputs.forEach((input, i) => {
        input.value = String(per + Number(i >= inputs.length - extra));
        input.dispatchEvent(new Event('input', {bubbles:true}));
      });
      hint.textContent = 'هذا توزيع مقترح. عدّل الأعداد أو أكّد البطاقة إذا ناسبك.';
      inputs[0].focus?.();
    });
  }

  function render() {
    card.replaceChildren(); sync(); headings = [];
    if (!program) return;
    const head = el('div', null, card, 'cw-program-head');
    el('h3', 'فهمنا من وصفك:', head).id = 'cwProgramTitle';
    tag(head, confirmed ? (source === 'cloud' ? 'مؤكد ومحفوظ مع النسخة' : 'مؤكد') : 'راجعها قبل التأكيد');
    if (source === 'device' && !confirmed) el('p', 'قراءة محفوظة من جهاز آخر.', card, 'cw-muted');
    if (stale()) el('p', changed, card, 'cw-program-warning');
    renderSummary(card);
    checksBox = el('div', null, card, 'cw-program-checks'); checksBox.id = 'cwProgramChecks'; refreshChecks();
    const later = [...(program.cannot_do || []).map(c => c.message), ...program.other_requests.map(t => 'طلب يُرسل وصفًا: ' + t)];
    if (later.length) {
      // B6: open, never folded away: what ACS will not do from his request is read before he confirms.
      const box = el('details', null, card, 'cw-program-unsupported'); box.id = 'cwProgramUnsupported'; box.open = true;
      el('summary', 'ما لا ينفذه ACS بعد (' + later.length + ')', box);
      const list = el('ul', null, box); for (const text of later) el('li', text, list);
    }
    distributeBedrooms(card);
    const edit = el('details', null, card, 'cw-program-edit'); edit.id = 'cwProgramEdit';
    el('summary', 'تعديل التفاصيل', edit);
    el('p', confirmed ? 'عدّل ثم أكّد من جديد.' : 'لا تتغير حقولك قبل أن تؤكد.', edit, 'cw-muted');
    renderSite(edit); renderLevels(edit); renderRest(edit);
    const actions = el('div', null, card, 'cw-actions');
    const go = el('button', confirmed ? 'تأكيد التعديلات وتعبئة الحقول' : 'تأكيد البرنامج وتعبئة الحقول', actions, 'cw-primary'); go.type = 'button'; go.id = 'cwProgramConfirm';
    const hide = el('button', 'إلغاء البطاقة', actions); hide.type = 'button'; hide.id = 'cwProgramDismiss';
    go.addEventListener('click', confirmCard);
    hide.addEventListener('click', () => {program = null; confirmed = false; store.drop(storageKey()); render(); say('أُلغيت بطاقة البرنامج؛ لن تُرسل مع التوليد. حقولك كما هي.');});
  }

  // ── confirmation: fill the existing step-01 fields ────────────────────────
  function setField(id, next, kind = 'input') {
    const node = $(id);
    if (!node || next == null || next === '') return false;
    const text = String(next);
    if (node.value !== text) {node.value = text; node.dispatchEvent(new Event(kind, {bubbles:true}));}
    return true;
  }
  function fillFields(f, {requirements = true} = {}) {
    const filled = [];
    if (requirements) {
      for (const [id, v, label] of [['cwWidth', f.width, 'عرض الموقع'], ['cwDepth', f.depth, 'عمق الموقع'], ['cwLevels', f.levels, 'عدد الأدوار'],
        ['cwBldWidth', f.buildingWidth, 'عرض المبنى'], ['cwBldDepth', f.buildingDepth, 'عمق المبنى']]) if (setField(id, v)) filled.push(label);
    }
    if (f.units && setField('cwUnits', f.units.units)) {setField('cwUnitsScope', f.units.scope, 'change'); filled.push('عدد الشقق');}
    if (f.villa) {
      const villa = [['cwVillaBedrooms', f.villa.bedrooms, 'input'], ['cwVillaBathrooms', f.villa.bathrooms, 'input'],
        ['cwVillaMaster', f.villa.master, 'change'], ['cwVillaMaid', f.villa.maid, 'change'], ['cwVillaDriver', f.villa.driver, 'change']]
        .filter(([id, v, kind]) => setField(id, v, kind));
      if (villa.length) filled.push('برنامج الفيلا');
    }
    if (setField('cwBedrooms', f.bedrooms)) filled.push('غرف النوم');
    if (setField('cwBathrooms', f.bathrooms)) filled.push('دورات المياه');
    if (f.guests) setField('cwGuests', f.guests, 'change');
    if (setField('cwCity', f.city)) filled.push('المدينة');
    // Every street side with its own width, then the entrance street (owner 2026-12-08).
    // The streets stated are the land's streets: a side left from an earlier fill is cleared
    // (final audit FA-5: the version's plot input wins over the card it was made from).
    if ((f.streets || []).length) for (const side of ['N', 'E', 'S', 'W']) {
      const toggle = $('cwPlotStreet' + side), on = f.streets.includes(side);
      if (toggle && toggle.checked !== on) {toggle.checked = on; toggle.dispatchEvent(new Event('change', {bubbles:true}));}
    }
    for (const [side, width] of Object.entries(f.streetWidths || {})) setField('cwPlotStreetWidth' + side, width);
    if (f.street && setField('cwStreet', f.street, 'change')) filled.push('جهة الشارع');
    if (f.street) setField('cwPlotFront', f.street, 'change');
    if ((f.streets || []).length > 1) filled.push('الشوارع (' + f.streets.map(s => SIDE_AR[s]).join('، ') + ')');
    const setbacks = ['N', 'E', 'S', 'W'].filter(s => setField('cwPlotSetback' + s, f.setbacks[s]));
    if (setbacks.length) filled.push('الارتدادات (' + setbacks.map(s => SIDE_AR[s]).join('، ') + ')');
    if (setField('cwPlotCoverage', f.coverage)) filled.push('نسبة البناء');
    if (f.parking.placement) setField('cwPlotParking', f.parking.placement, 'change');
    if (setField('cwPlotParkingCount', f.parking.count)) filled.push('عدد المواقف');
    const landing = $('cwPlotLanding');
    if (f.landing && landing && !landing.checked) {landing.checked = true; landing.dispatchEvent(new Event('change', {bubbles:true}));}
    if (requirements && f.rows.length) {briefEditor.useValues(f.rows); filled.push('إجمالي ' + f.rows.map(r => r.role === 'bedroom' ? 'غرف النوم' : 'الحمامات').join(' و'));}
    return filled;
  }
  function confirmCard() {
    try {
      if(stale())throw new Error(changed);
      const finite = v => v == null || Number.isFinite(v);
      const bad = JSON.stringify(program, (k, v) => typeof v === 'number' && !finite(v) ? '\u0000' : v).includes('\\u0000');
      if (bad) throw new Error('في البطاقة رقم غير صالح. اكتب الأرقام بالأرقام العربية أو اللاتينية.');
      checkProgram(program, readBrief);
      program.checks = programChecks(program);
      if (value('cwType') !== 'residential') setField('cwType', 'residential', 'change');
      const f = programFields(program), filled = fillFields(f);
      confirmed = true; confirmedKey = programKey(program); save(); render();
      say('عبّأنا من البرنامج المؤكد: ' + (filled.join('، ') || 'لا حقول جديدة') + '. ' + f.notes.join(' ') + ' راجع المتطلبات ثم أكّدها للمتابعة.');
    } catch (e) {say(e.message, true);}
  }

  // ── the paid read ─────────────────────────────────────────────────────────
  const elapsed = () => {const s = Math.max(0, Math.floor((Date.now() - startedAt) / 1000)); return Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0');};
  function reading(on) {
    smart.disabled = on; smart.setAttribute('aria-busy', String(on));
    clearInterval(ticker); ticker = on ? setInterval(() => {if (jobId) say('جارٍ قراءة الوصف بالذكاء الاصطناعي… ' + elapsed() + ' — يمكنك متابعة الكتابة أو مغادرة الصفحة؛ نتابع الطلب نفسه.');}, 1000) : null;
  }
  function finishJob() {clearTimeout(timer); timer = null; jobId = null; sentBrief = null; store.drop(jobKey()); reading(false);}
  function fallback(code, message) {
    finishJob();
    const reason = typeof message === 'string' && message.length <= 300 && /[؀-ۿ]/.test(message) ? message : READ_FAILURES[code] || 'تعذّرت القراءة الذكية الآن.';
    $('cwReadBrief').click();   // the free local reader
    say(reason + ' عرضنا ما قرأه القارئ المحلي المجاني من وصفك؛ راجع القيم واستخدمها، أو أعد القراءة الذكية لاحقًا.', true);
  }
  function handle(job) {
    // An answer about no job or another job: keep following this one, never resend.
    if (!job || job.id !== jobId) {if (jobId) {clearTimeout(timer); timer = setTimeout(poll, POLL_MS);} return;}
    if (job.state === 'SUCCEEDED') {
      const took = elapsed(), sent = sentBrief; finishJob();
      if (sent == null || sent !== value('cwBrief').trim()) {
        say('اكتملت قراءة وصف سابق ولم نطبّقها على النص الحالي. لم نرسل طلبًا إضافيًا.', true);
        return;
      }
      if (!job.program || job.program.schema !== SCHEMA) return fallback('BRIEF_PROGRAM_INVALID');
      program = clone(job.program); confirmed = false; confirmedKey = null; source = 'ai'; readBrief = sent ?? value('cwBrief').trim();
      save(); render();
      say('اكتملت القراءة الذكية في ' + took + '. راجع البطاقة ثم أكّدها لتعبئة الحقول.');
      card.scrollIntoView?.({block:'start'});
      return;
    }
    if (['FAILED', 'INTERRUPTED', 'CANCELLED'].includes(job.state)) return fallback(job.error_code, job.error_message);
    timer = setTimeout(poll, POLL_MS);
  }
  async function poll() {
    if (!jobId) return;
    const id = jobId, revision = epoch;
    try {
      const response = await api({action:'job', job_id:id});
      if (epoch === revision && jobId === id) handle(response.job);
    }
    catch (e) {
      if (epoch !== revision || jobId !== id) return;
      if (e?.status === 404) return fallback(e.code);
      say('انقطع الاتصال أثناء متابعة القراءة. نعيد المحاولة على الطلب نفسه…', true);
      clearTimeout(timer); timer = setTimeout(poll, POLL_MS * 3);
    }
  }
  async function start() {
    const brief = value('cwBrief').trim();
    if (jobId || asking) return;
    const revision = epoch;
    if (value('cwType') !== 'residential') throw new Error('القراءة الذكية متاحة حاليًا للمشاريع السكنية. للمستودعات استخدم «اقرأ الأرقام من وصفي».');
    if (brief.length < 20) throw new Error('اكتب وصفًا أطول (20 حرفًا على الأقل) قبل القراءة الذكية.');
    let approved;
    asking = true;
    try { approved = await confirmPaid('سنرسل وصفك إلى الذكاء الاصطناعي في طلب واحد ليستخرج برنامج المشروع: الأرض والارتدادات والأدوار والغرف والمواقف والعناصر الخارجية. يستغرق عادةً من دقيقة إلى ثلاث دقائق، التكلفة: طلب واحد للذكاء الاصطناعي، مجانًا في الفترة التجريبية. لن تتغير حقولك قبل أن تراجع البطاقة وتؤكدها.',
      'ابدأ القراءة', 'قراءة الوصف بالذكاء الاصطناعي؟'); }
    finally {if (epoch === revision) asking = false;}
    if (epoch !== revision || jobId) return;
    if (brief !== value('cwBrief').trim() || value('cwType') !== 'residential') {say('تغيّر الوصف قبل أن تبدأ القراءة، فلم نرسل شيئًا. راجعه ثم اضغط «قراءة ذكية بالذكاء الاصطناعي» من جديد.',true);return;}
    if (!approved) {say('لم تبدأ القراءة الذكية، ولم يُستخدم أي طلب للذكاء الاصطناعي.'); return;}
    jobId = crypto.randomUUID(); startedAt = Date.now(); sentBrief = brief; store.set(jobKey(), {jobId, startedAt, brief});
    reading(true); say('جارٍ إرسال الوصف…');
    // The type the owner chose above the description goes with it, as generation sends it (FB-01).
    const type = chosenType();
    try {const response = await api({action:'read_brief', job_id:jobId, brief, confirmed:true, max_provider_calls:1, ...(type ? {building_type:type} : {})});
      if (epoch === revision) handle(response.job);
    }
    catch (e) {
      if (epoch !== revision) return;
      // A refusal started nothing; an unknown outcome is followed, never resent.
      if (e?.status > 0) return fallback(e.code, e.message);
      say('لم يصل تأكيد الطلب. نتابع الطلب نفسه دون إرسال طلب جديد…', true);
      timer = setTimeout(poll, POLL_MS);
    }
  }
  smart.addEventListener('click', () => {start().catch(e => {reading(false); say(e.message, true);});});
  $('cwType').addEventListener('change', sync);
  $('cwBrief').addEventListener('input', () => {if (program && !card.hidden && stale() !== !!card.querySelector('.cw-program-warning')) render();});

  // ── restore: this device, then the revision, then another device's read ──
  const hasLocal = () => localDraftKeys().some(key => {try {return localStorage.getItem(key) !== null;} catch (e) {return false;}});
  // The plot block the version was made with (streets, street width, setbacks, parking).
  function plotFields(data) {
    const plot = data?.plot_input, f = {setbacks:{}, parking:{}, rows:[], notes:[]};
    if (plot) {
      f.streets = plot.streets || []; f.street = f.streets[0];
      f.setbacks = plot.setbacks_m || {}; f.streetWidth = plot.street_width_m;
      f.streetWidths = {...plot.street_widths_m, ...(f.street && plot.street_width_m != null ? {[f.street]:plot.street_width_m} : {})};
      // «تلقائي» is sent as the front setback, and comes out as it again on the same land.
      const place = plot.parking?.placement;
      f.parking = {placement:place === 'front_setback' ? AUTO_PLACEMENT : place, count:plot.parking?.count}; f.landing = plot.landing_entries === true;
      if (Number.isFinite(plot.max_coverage)) f.coverage = Math.round(plot.max_coverage * 100);
    }
    return f;
  }
  // What a version states of step 01's boxes, for a browser that never held them (field_links#3): the
  // plot block it was made with, its flat counts, and the quick generator's own lines for the villa,
  // the guests' majlis and the city. What it does not state stays blank: nothing is added for him.
  function versionFields(data) {
    const f = plotFields(data), brief = String(data?.brief || '');
    const req = metric => (data?.requirements || []).find(r => r?.metric === metric && !r.role)?.expected;
    const perUnit = role => (data?.requirements || []).find(r => r?.metric === 'room_count_per_unit' && r.role === role)?.expected;
    if (req('unit_count_per_level') != null) f.units = {units:req('unit_count_per_level'), scope:'per_level'};
    else if (req('unit_count') != null) f.units = {units:req('unit_count'), scope:'total'};
    f.bedrooms = perUnit('bedroom'); f.bathrooms = perUnit('bathroom');
    f.villa = villaFields(brief, data?.requirements);
    const chosen = /\nتصور الفيلا المختار: ([^\n]*)/.exec(brief)?.[1], flats = /\nالخيار المختار: [^\n]* و([0-9]+) مجلس مستقل/.exec(brief)?.[1];
    f.guests = chosen ? readGuests(chosen) : Number(flats) > 0 ? 'separate' : '';
    const city = /\nالمدينة: ([^؛\n]{1,60})؛ جهة الشارع:/.exec(brief)?.[1];
    if (city && city !== 'غير محددة') f.city = city;
    return f;
  }
  async function latestRead() {
    let data;
    const revision = epoch, initial = value('cwBrief');
    try {data = await api({action:'brief_read_latest'});} catch (e) {return;}
    if (revision !== epoch || initial !== value('cwBrief')) return;
    const read = data?.read;
    if (!read?.program || program || jobId) return;
    const current = value('cwBrief').trim();
    if (current && current !== read.brief.trim()) return;
    if (!current) {$('cwBrief').value = read.brief; $('cwBrief').dispatchEvent(new Event('input', {bubbles:true}));}
    program = clone(read.program); confirmed = false; source = 'device'; readBrief = read.brief.trim(); save(); render();
  }

  return {
    fill(data) {
      epoch++; asking = false;
      clearTimeout(timer); reading(false); jobId = null; sentBrief = null; program = null; confirmed = false; confirmedKey = null; source = null; readBrief = null; say('');
      const local = hasLocal(), saved = store.get(storageKey());
      // The words a version's card was read from: a later description is not them (page_ui1#4).
      const from = data?.brief ? typedText(data.brief, fromList(data.requirements)) || null : null;
      if (saved?.program?.schema === SCHEMA) {
        ({program, confirmed, key:confirmedKey, source, brief:readBrief} = saved); confirmed = !!confirmed;
        if (source === 'cloud' && readBrief == null) readBrief = from;   // kept by an earlier page without them
      } else if (data?.brief_program?.schema === SCHEMA) {
        program = clone(data.brief_program); confirmed = true; confirmedKey = programKey(program); source = 'cloud'; readBrief = from;
        // Final audit FA-5: in a new browser the card came back but the plot block the owner
        // confirmed (street width 20, a second street, 6 stalls) read empty: the card holds
        // what was read, the version's plot input what was sent. The sent values win.
        if (!local) {fillFields(programFields(program), {requirements:false}); fillFields({...versionFields(data), units:null, bedrooms:null, bathrooms:null}, {requirements:false});}   // the flats are the card's
        save();
      } else if (data && !local && value('cwType') === 'residential') fillFields(versionFields(data), {requirements:false});   // no card: its boxes still come back
      render();
      const pending = store.get(jobKey());
      if (typeof pending?.jobId === 'string' && pending.jobId) {
        jobId = pending.jobId; startedAt = Number(pending.startedAt) || Date.now(); sentBrief = typeof pending.brief === 'string' ? pending.brief : null; reading(true); poll();
      } else if (!program && !data?.head && !local) latestRead();
    },
    // {program} for a generation from the description; {} when no card is confirmed.
    command() {
      if (!program || !confirmed || value('cwType') !== 'residential') return {};
      if (stale()) throw new Error(changed);
      const answer = villaAllocation(program, readBrief);
      if (answer) {
        checkProgram(program, readBrief);
        if (number(value('cwVillaBedrooms')) !== answer.total)
          throw new Error('تغيّر إجمالي غرف النوم بعد التأكيد. راجع البطاقة أو ألغها قبل التوليد.');
      }
      const fixed = JSON.parse(confirmedKey || '[]'), now = ['cwWidth', 'cwDepth', 'cwLevels', 'cwBldWidth', 'cwBldDepth'].map(id => number(value(id)));
      if (fixed.some((v, i) => v != null && v !== now[i])) throw new Error('تغيّرت أبعاد الأرض أو المبنى أو عدد الأدوار بعد تأكيد بطاقة البرنامج. أكّد البطاقة من جديد أو ألغها قبل التوليد.');
      const {checks, cannot_do, ...sent} = program;
      return {program:sent};
    },
    current() {return program ? {program:clone(program), confirmed, source} : null;},
  };
}
