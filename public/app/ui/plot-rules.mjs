// Step ١ plot inputs: street side(s), setbacks, coverage and parking. Empty
// fields use labelled default assumptions that the server resolves and writes
// into the review; nothing here is a regulatory ruling.
import {AUTO_PLACEMENT,PLACEMENT_CHOICES,NO_BASEMENT_CHOICE,basementRuledOut,noBasementWhy,placementName,PLOT_ISSUE_NAMES,PLOT_SCOPE_NAMES,SIDES,SIDE_AR,SOURCE_TITLE,SOURCE_URL,briefPlot,frontStreet,overlay,parseNumber,plotCommand,plotPreflight,preview,summaryText,villaBrief,villaWithUnits} from '../core/plot-rules.mjs';
import {SPATIAL_ISSUE_NAMES,TYPE_ISSUE_NAMES,TYPE_SCOPE_NAMES,WAREHOUSE_ISSUE_NAMES} from './review-words.mjs';
import {restoreFields,typedFields} from './step-one.mjs';

const sideOptions = first => first+SIDES.map(s => '<option value="'+s+'">'+SIDE_AR[s].replace('ال','')+'</option>').join('');
// A land on one, two or more streets (owner 2026-12-08: «إذا أرض العميل على شارع أو شارعين أو
// أكثر»): one row a side, its «شارع» toggle and that street's own width; then the entrance street.
const streetRows = () => '<div class="cw-streets" id="cwPlotStreets">'+SIDES.map(s => '<div class="cw-street">'
  +'<label class="cw-check"><input id="cwPlotStreet'+s+'" type="checkbox"> شارع '+SIDE_AR[s]+'</label>'
  +'<label class="cw-street-width" id="cwPlotStreetWidthBox'+s+'" hidden>العرض (م)<input id="cwPlotStreetWidth'+s+'" inputmode="decimal" autocomplete="off" aria-label="عرض شارع '+SIDE_AR[s]+' بالمتر"></label>'
  +'</div>').join('')+'</div>';

// issueNames/scopeNames: the review's label tables; the plot codes are added to them, and the
// building type's and the warehouse's rules (review-words.mjs), which the workspace module has no room left for.
export function createPlotRules(root, {storageKey, issueNames, scopeNames}) {
  if (issueNames) Object.assign(issueNames, PLOT_ISSUE_NAMES, TYPE_ISSUE_NAMES, WAREHOUSE_ISSUE_NAMES, SPATIAL_ISSUE_NAMES);
  if (scopeNames) Object.assign(scopeNames, PLOT_SCOPE_NAMES, TYPE_SCOPE_NAMES);
  const $ = id => root.querySelector('#'+id);
  const section = document.createElement('section');
  section.className = 'cw-brief-review'; section.id = 'cwPlot';
  // The residential card's «جهة الشارع» (cwStreet) is the entrance street: kept in step with
  // «المدخل على شارع» here, both ways. Without it this section stands alone.
  const own = !$('cwStreet');
  section.innerHTML = '<h3>الأرض والارتدادات والمواقف</h3>'
    + '<p class="cw-muted">اترك الحقل فارغًا ونفترض قيمة من <a id="cwPlotSource" target="_blank" rel="noopener"></a>، وتظهر في المراجعة لتعدّلها.</p>'
    + '<p class="cw-muted">الشوارع حول الأرض: علّم كل جهة عليها شارع واكتب عرضه.</p>' + streetRows()
    + '<div class="cw-fields"><label class="cw-wide">المدخل على شارع<select id="cwPlotFront">'+sideOptions('<option value="">تلقائي: الشارع الأعرض</option>')+'</select></label></div>'
    + '<div class="cw-fields">'+SIDES.map(s => '<label>ارتداد '+SIDE_AR[s]+' (م)<input id="cwPlotSetback'+s+'" inputmode="decimal" autocomplete="off"></label>').join('')+'</div>'
    + '<div class="cw-fields"><label>نسبة البناء القصوى (٪)<input id="cwPlotCoverage" inputmode="decimal" autocomplete="off"></label>'
    + '<label>عدد المواقف<input id="cwPlotParkingCount" inputmode="numeric" autocomplete="off"></label>'
    + '<label class="cw-wide">مكان المواقف<select id="cwPlotParking">'+Object.entries(PLACEMENT_CHOICES).map(([k, v]) => '<option value="'+k+'">'+v+'</option>').join('')+'</select></label></div>'
    + '<label class="cw-check"><input id="cwPlotLanding" type="checkbox"> مدخل كل شقة من بسطة الدرج مباشرة</label>'
    + '<p id="cwPlotSummary" class="cw-muted" role="status" aria-live="polite"></p>';
  const anchor = $('cwResidential') || $('cwBuildingFields') || $('cwLevels')?.closest('.cw-fields');
  if (anchor) anchor.after(section); else $('cwBriefForm')?.append(section);
  const link = $('cwPlotSource'); link.href = SOURCE_URL; link.textContent = SOURCE_TITLE;
  // The plot section sits in the folded «تفاصيل إضافية»: a parking shortfall is also
  // shown above the confirmation, so it is seen before any paid request.
  const alert = document.createElement('p');
  alert.id = 'cwPlotAlert'; alert.className = 'cw-warning'; alert.hidden = true;
  alert.setAttribute?.('role', 'alert');
  $('cwConfirmed')?.closest?.('label')?.before?.(alert);
  // «تلقائي» moved the parking under the building: said where it is seen, before the cards.
  const note = document.createElement('p');
  note.id = 'cwParkingNote'; note.className = 'cw-muted'; note.hidden = true;
  $('cwConfirmed')?.closest?.('label')?.before?.(note);
  // Owner launch test 2026-12-02 (A-2): «3 أدوار، شقتان في كل دور» became 4 flats over pilotis
  // parking without a word. When parking under the building would take the ground floor's
  // flats, the page asks: under the building (fewer flats) or in a basement (every flat kept).
  const ask = document.createElement('div');
  ask.id = 'cwParkingAsk'; ask.className = 'cw-warning'; ask.hidden = true;
  ask.setAttribute?.('role', 'group');
  const askLine = document.createElement('p'); askLine.id = 'cwParkingAskText'; ask.append(askLine);
  const choice = (id, placement) => {
    const button = document.createElement('button'); button.id = id; button.type = 'button';
    button.addEventListener('click', () => { const select = $('cwPlotParking'); if (select) select.value = placement; save(); });
    ask.append(button); return button;
  };
  const underButton = choice('cwParkingAskPilotis', 'pilotis'), basementButton = choice('cwParkingAskBasement', 'none');
  $('cwConfirmed')?.closest?.('label')?.before?.(ask);
  const fields = [...SIDES.flatMap(s => ['cwPlotStreet'+s, 'cwPlotStreetWidth'+s]),'cwPlotFront',...SIDES.map(s => 'cwPlotSetback'+s),'cwPlotCoverage','cwPlotParking','cwPlotParkingCount','cwPlotLanding'];
  const value = id => { const n = $(id); return !n ? '' : n.type === 'checkbox' ? n.checked : n.value; };
  // The entrance street the owner chose here or in the residential card, or ''.
  const picked = () => [value('cwPlotFront'), own ? '' : value('cwStreet')].find(v => SIDES.includes(v)) || '';
  // Every side with a street: the toggled ones and the entrance street chosen.
  const sides = () => SIDES.filter(s => value('cwPlotStreet'+s) === true || s === picked());
  const primary = () => { try { return plotCommand(inputs('none')).streets[0] || ''; } catch (e) { return picked() || sides()[0] || ''; } };
  const chosen = () => value('cwPlotParking') || AUTO_PLACEMENT;
  function inputs(placement) {
    return {streets:sides(), streetWidths:Object.fromEntries(sides().map(s => [s, value('cwPlotStreetWidth'+s)])), front:picked(),
      setbacks:Object.fromEntries(SIDES.map(s => [s, value('cwPlotSetback'+s)])), coverage:value('cwPlotCoverage'),
      placement, count:value('cwPlotParkingCount'), landing:value('cwPlotLanding')};
  }
  // One line on the entrance when the land has more than one street.
  function entranceNote(parsed) {
    if (parsed.streets.length < 2) return '';
    const widths = {[parsed.streets[0]]:parsed.street_width_m, ...parsed.street_widths_m};
    const {why} = frontStreet(parsed.streets, widths, picked());
    return ' المدخل على شارع '+SIDE_AR[parsed.streets[0]]+(why === 'widest' ? ' (الأعرض)' : why === 'first' ? ' (اختر «المدخل على شارع» إن كان غيره)' : '')+'.';
  }
  function program(pilotis) {
    const levels = parseNumber(value('cwLevels')) || 1, units = parseNumber(value('cwUnits')) || null;
    const total = units && value('cwUnitsScope') === 'per_level' ? units * Math.max(1, levels - (pilotis ? 1 : 0)) : units;
    const villa = villaBrief(value('cwBrief'), total);
    // B10: a villa with rental flats keeps the villa's plot rules and parks every unit.
    const villaUnits = villaWithUnits(value('cwBrief'), Number.isInteger(total) ? total : null);
    return {levels, units:total, villa, villaUnits};
  }
  function current(placement = resolve().placement) {
    const parsed = plotCommand(inputs(placement)), at = parsed.parking.placement, {levels, units, villa, villaUnits} = program(at === 'pilotis');
    const bw = parseNumber(value('cwBldWidth')), bd = parseNumber(value('cwBldDepth'));
    // An empty field takes what the description says of the land, as the server does.
    const filled = briefPlot(value('cwBrief'), {streets:parsed.streets, streetWidth:parsed.street_width_m ?? null,
      streetWidths:parsed.street_widths_m || {}, setbacks:parsed.setbacks_m});
    const p = preview({villa, villaUnits, levels, units, width:parseNumber(value('cwWidth')), depth:parseNumber(value('cwDepth')),
      streets:filled.streets, streetWidth:filled.streetWidth, streetWidths:filled.streetWidths, setbacks:filled.setbacks,
      coverage:parsed.max_coverage ?? null, placement:at, count:parsed.parking.count ?? null,
      building:bw > 0 && bd > 0 ? [bw, bd] : null, noBasement:basementRuledOut(value('cwBrief'))});
    return {p, parsed, filled};
  }
  const fits = p => p.ready && p.ok && !(p.capacity != null && p.required != null && p.capacity < p.required);
  // «تلقائي» (the default, owner QA 2026-11-29, R-3): the front setback when the
  // stalls fit there; else, for an apartment building of two storeys or more,
  // pilotis parking when it holds the stalls for the flats above it; else the
  // front setback, whose shortfall step ١ then states before the option cards.
  // {placement, auto, front, under}: front/under are the two previews compared.
  function resolve() {
    const pick = chosen();
    if (pick !== AUTO_PLACEMENT) return {placement:pick, auto:false};
    const front = current('front_setback').p;
    if (fits(front)) return {placement:'front_setback', auto:true};
    // Pilotis is an apartment building's answer; a villa (with or without flats) is never moved there unasked.
    if (!program(false).villa && !program(false).villaUnits && (parseNumber(value('cwLevels')) || 1) >= 2) {
      const under = current('pilotis').p;
      // The flats on every floor were stated: parking under the building would leave the ground
      // floor without them. That is the owner's choice, never «تلقائي»'s.
      const asked = program(false).units, fewer = program(true).units;
      if (fits(under) && asked != null && fewer != null && fewer < asked) return {placement:'pilotis', auto:true, ask:true, front, under, asked, fewer};
      if (fits(under)) return {placement:'pilotis', auto:true, front, under};
    }
    return {placement:'front_setback', auto:true};
  }
  const flats = n => n === 1 ? 'شقة واحدة' : n === 2 ? 'شقتان' : n >= 3 && n <= 10 ? n+' شقق' : n+' شقة';
  const stalls = n => n === 1 ? 'موقف واحد' : n === 2 ? 'موقفان' : n >= 3 && n <= 10 ? n+' مواقف' : n+' موقفًا';
  const floors = n => n === 1 ? 'دور واحد' : n === 2 ? 'دورين' : n >= 3 && n <= 10 ? n+' أدوار' : n+' دورًا';
  // One set of numbers: the flats asked for and the stalls they need, what the front setback
  // holds, and what each of the two answers keeps.
  // S0-03: a basement the brief rules out («بدون قبو») is never offered; the choice that
  // draws no parking is then named for what it does, and the page says why.
  function askQuestion(r) {
    const levels = parseNumber(value('cwLevels')) || 1, noBasement = basementRuledOut(value('cwBrief'));
    return 'أين المواقف؟ '+flats(r.asked)+' تحتاج '+stalls(r.front.required)+'، والارتداد الأمامي '
      +(r.front.capacity > 0 ? 'يتسع لـ'+stalls(r.front.capacity)+' فقط' : 'لا يتسع لأي موقف')+'. اختر: '
      +'«تحت المبنى (بيلوتي)»: الدور الأرضي للمواقف والمدخل، فتصبح '+flats(r.fewer)+' في الأدوار فوقه تحتاج '+stalls(r.under.required)
      +(noBasement ? '؛ أو «'+NO_BASEMENT_CHOICE+'»: تبقى '+flats(r.asked)+' على '+floors(levels)
        +' ولا تُرسم المواقف، وتظهر ملاحظة في المراجعة'+noBasementWhy(noBasement)+'.'
        : '؛ أو «في قبو»: تبقى '+flats(r.asked)+' على '+floors(levels)+'، والقبو لا يُرسم في هذا المقترح.');
  }
  function autoNote(r) {
    if (!r.auto || r.placement !== 'pilotis') return '';
    const units = program(true).units, noBasement = basementRuledOut(value('cwBrief'));
    return 'افتراض: المواقف تحت المبنى (بيلوتي)، لأن الارتداد الأمامي '+(r.front.capacity > 0 ? 'يتسع لـ'+r.front.capacity+' مواقف' : 'لا يتسع لأي موقف')
      +' من '+r.front.required+' مطلوبة؛ فالدور الأرضي للمواقف والمدخل'+(units ? '، و'+flats(units)+' في الأدوار فوقه' : '')
      +'. لإبقاء شقق في الأرضي اختر «'+(noBasement ? NO_BASEMENT_CHOICE : 'في قبو')+'» في «مكان المواقف»'+noBasementWhy(noBasement)+'.';
  }
  // «مكان المواقف» names «none» as a basement only when the brief does not rule one out.
  function nameChoices() {
    const noBasement = basementRuledOut(value('cwBrief'));
    for (const option of Array.from($('cwPlotParking')?.options || []))
      if (option.value === 'none') option.textContent = placementName('none', noBasement);
  }
  function refresh() {
    // A plan read from the owner's file is transcribed as drawn: no plot rules (U8).
    section.hidden = value('cwType') !== 'residential' || value('cwStartMode') === 'upload';
    nameChoices();
    let p, told = {};
    try {
      const r = resolve(), now = current(r.ask ? 'front_setback' : r.placement), stated = r.ask ? '' : autoNote(r); p = now.p;
      told = Object.fromEntries(SIDES.filter(s => now.parsed.setbacks_m?.[s] == null && now.filled.setbacks[s] != null).map(s => [s, now.filled.setbacks[s]]));
      ask.hidden = section.hidden || !r.ask;
      if (r.ask) {
        askLine.textContent = askQuestion(r);
        underButton.textContent = 'المواقف تحت المبنى ('+flats(r.fewer)+')';
        basementButton.textContent = (basementRuledOut(value('cwBrief')) ? 'المواقف لا تُرسم (' : 'المواقف في قبو (')+flats(r.asked)+')';
      }
      $('cwPlotSummary').textContent = (r.ask ? askQuestion(r) : summaryText(p, r.placement) + (stated ? ' '+stated : ''))
        + (primary() ? entranceNote(now.parsed) : now.filled.streets.length ? ' الشارع من '+SIDE_AR[now.filled.streets[0]]+' كما في وصفك.'
          : ' جهة الشارع غير محددة فنفترض الشمال.');
      const short = !r.ask && p.ready && p.capacity != null && p.required != null && p.capacity < p.required;
      if ($('cwPlotSummary').dataset) $('cwPlotSummary').dataset.parking = short ? 'short' : 'ok';
      alert.textContent = short ? p.warnings.find(w => w.includes('لا يتسع')) : '';
      note.textContent = stated;
    } catch (e) { $('cwPlotSummary').textContent = e.message; alert.textContent = ''; note.textContent = ''; ask.hidden = true; }
    alert.hidden = section.hidden || !alert.textContent;
    note.hidden = section.hidden || !note.textContent;
    for (const s of SIDES) $('cwPlotSetback'+s).placeholder = told[s] != null ? 'من وصفك '+told[s] : p?.setbacks ? 'افتراضي '+p.setbacks[s] : 'افتراضي';
    $('cwPlotCoverage').placeholder = p?.coverage ? 'افتراضي '+Math.round(p.coverage * 100) : 'افتراضي';
    for (const s of SIDES) {
      const on = sides().includes(s), box = $('cwPlotStreetWidthBox'+s), toggle = $('cwPlotStreet'+s);
      if (toggle && on && !toggle.checked) toggle.checked = true;   // the entrance street is a street
      if (box) box.hidden = !on;
      $('cwPlotStreetWidth'+s).placeholder = 'غير معروف — نفترض 15';
    }
    $('cwPlotParkingCount').placeholder = p?.regulatory ? 'افتراضي '+p.regulatory : 'حسب عدد الشقق';
  }
  function save() {
    try { localStorage.setItem(storageKey(), JSON.stringify({...Object.fromEntries(fields.filter($).map(id => [id, value(id)])), v:3})); } catch (e) {}
    const confirmed = $('cwConfirmed'); if (confirmed) confirmed.checked = false;   // re-confirm, like the residential card
    refresh();
  }
  // «المدخل على شارع» and the residential «جهة الشارع» are one choice, kept equal both ways.
  let syncing = false;
  function setStreet(side) {
    const street = $('cwStreet'), next = side || 'unknown';
    if (own || !street || street.value === next) return;
    syncing = true;
    try { street.value = next; street.dispatchEvent?.(new Event('change', {bubbles:true})); } finally { syncing = false; }
  }
  function streetsChanged(e) {
    const id = e?.target?.id || '', side = id.slice('cwPlotStreet'.length);
    if (id === 'cwPlotFront') {
      const front = value('cwPlotFront');
      if (SIDES.includes(front)) $('cwPlotStreet'+front).checked = true;
      setStreet(front);
    } else if (SIDES.includes(side) && id === 'cwPlotStreet'+side && !value(id)) {
      // A street switched off is not the entrance any more.
      if (value('cwPlotFront') === side) $('cwPlotFront').value = '';
      if (!own && value('cwStreet') === side) setStreet('');
    }
  }
  section.addEventListener('input', save);
  section.addEventListener('change', e => { streetsChanged(e); save(); });
  $('cwStreet')?.addEventListener('change', () => {
    if (syncing) return;
    const side = value('cwStreet');
    $('cwPlotFront').value = SIDES.includes(side) ? side : '';
    if (SIDES.includes(side)) $('cwPlotStreet'+side).checked = true;
    try { localStorage.setItem(storageKey(), JSON.stringify({...Object.fromEntries(fields.filter($).map(id => [id, value(id)])), v:3})); } catch (e) {}
  });
  for (const id of ['cwWidth','cwDepth','cwLevels','cwBldWidth','cwBldDepth','cwUnits','cwUnitsScope','cwType','cwStreet','cwBrief','cwStartMode'])
    for (const kind of ['input','change']) $(id)?.addEventListener(kind, refresh);
  refresh();
  return {
    // The land's boxes he filled (ids), for whatever would replace them.
    typed: () => typedFields($, fields),
    fill() {
      let data = null; try { data = JSON.parse(localStorage.getItem(storageKey()) || 'null'); } catch (e) {}
      if (data && typeof data === 'object') {
        // A draft saved before «تلقائي» stored the old default «في الارتداد الأمامي»
        // whether or not the owner chose it: it reads as «تلقائي», which keeps the
        // front setback whenever the stalls fit there.
        if (!(data.v >= 2) && data.cwPlotParking === 'front_setback') data.cwPlotParking = AUTO_PLACEMENT;
        // A draft from before a land could front up to four streets (v < 3): its main street
        // (own select or the residential card), its second street and the main street's width.
        if (!(data.v >= 3)) {
          const first = [data.cwPlotStreet, own ? '' : value('cwStreet')].find(v => SIDES.includes(v));
          if (first) { data['cwPlotStreet'+first] = true; data.cwPlotFront = first; if (data.cwPlotStreetWidth) data['cwPlotStreetWidth'+first] = data.cwPlotStreetWidth; }
          if (SIDES.includes(data.cwPlotStreet2)) data['cwPlotStreet'+data.cwPlotStreet2] = true;
        }
      }
      restoreFields($, fields, data);
      refresh();
    },
    // The buildable footprint (m²) the preview derives, or null: sizes the villa cards.
    buildable() {
      if (value('cwType') !== 'residential') return null;
      try { const {p} = current(); return p.ready ? p.area : null; } catch (e) { return null; }
    },
    // FB-42: what that footprint assumes that neither the owner nor the brief stated, in
    // Arabic ('' when nothing is assumed): the default setbacks and coverage are an
    // assumption, never a rule of the owner's land.
    assumed() {
      if (value('cwType') !== 'residential') return '';
      try {
        const {p, parsed} = current();
        if (!p.ready && !p.setbacks) return '';
        const sides = SIDES.filter(s => p.sources?.[s] === 'default');
        const parts = sides.map(s => 'ارتداد '+SIDE_AR[s]+' '+String(Math.round(p.setbacks[s] * 100) / 100)+' م');
        if (parsed.max_coverage == null) parts.push('نسبة بناء '+Math.round(p.coverage * 100)+'٪');
        return parts.join('، ');
      } catch (e) { return ''; }
    },
    // The setbacks that footprint takes from his words alone, in Arabic ('' when none): a card it leaves no
    // room for says so, and that his boxes win.
    fromWords() {
      if (value('cwType') !== 'residential') return '';
      try {
        const {parsed, filled} = current();
        return SIDES.filter(s => filled.setbacks?.[s] != null && parsed.setbacks_m?.[s] == null)
          .map(s => SIDE_AR[s]+' '+String(Math.round(filled.setbacks[s] * 100) / 100)+' م').join('، ');
      } catch (e) { return ''; }
    },
    // FB-42: the owner drops those assumptions in one press: every setback field still empty
    // (and not stated in the brief) takes 0 m and an empty coverage 100 %, as their own entry.
    dropAssumed() {
      let changed = false;
      try {
        const {p, parsed} = current();
        for (const s of SIDES) if (p.sources?.[s] === 'default' && !String(value('cwPlotSetback'+s)).trim()) { $('cwPlotSetback'+s).value = '0'; changed = true; }
        if (parsed.max_coverage == null && !String(value('cwPlotCoverage')).trim()) { $('cwPlotCoverage').value = '100'; changed = true; }
      } catch (e) { return false; }
      if (changed) save();
      return changed;
    },
    // What the land's boxes hold, for a full design (core/typed-lines.mjs) and the server's comparison
    // with the description, for every type of building: the land is the same land. The place of the
    // cars is said only when he chose one: «تلقائي» is no wish. Throws on a value no box takes, as
    // command() does, so he is led to the box; off the page there is no box to lead him to, so the
    // value is left out and named (``unread``).
    boxes() {
      const place = chosen() === AUTO_PLACEMENT ? '' : chosen(), typed = inputs(place || 'front_setback'), unread = [];
      const readable = (part, label, text) => {
        if (section.hidden) try { plotCommand(part); } catch (e) { unread.push(label+' «'+String(text).trim()+'»'); return ''; }
        return text;
      };
      for (const s of SIDES) {
        if (typed.streetWidths[s] != null) typed.streetWidths[s] = readable({streets:[s], streetWidths:{[s]:typed.streetWidths[s]}}, 'عرض شارع '+SIDE_AR[s], typed.streetWidths[s]);
        typed.setbacks[s] = readable({setbacks:{[s]:typed.setbacks[s]}}, 'ارتداد '+SIDE_AR[s], typed.setbacks[s]);
      }
      typed.coverage = readable({coverage:typed.coverage}, 'نسبة البناء', typed.coverage);
      typed.count = readable({count:typed.count}, 'عدد المواقف', typed.count);
      return {plot:plotCommand(typed), front:picked(), place, unread};
    },
    // {plot} for a residential generation from the description; {} otherwise.
    // «تلقائي» is resolved here: the server receives the placement the page stated.
    command() {
      if (value('cwType') !== 'residential') return {};
      const r = resolve();
      if (r.ask) throw new Error(askQuestion(r));
      return {plot:plotCommand(inputs(r.placement))};
    },
    // The parking placement a request would send now ('front_setback', 'pilotis' or 'none'),
    // or null while the owner has not answered where the parking goes.
    placement() {
      try { const r = resolve(); return r.ask ? null : r.placement; } catch (e) { return chosen() === AUTO_PLACEMENT ? 'front_setback' : chosen(); }
    },
    // The question step ١ asks before the option cards, or '' (A-2).
    question() {
      if (value('cwType') !== 'residential' || section.hidden) return '';
      try { const r = resolve(); return r.ask ? askQuestion(r) : ''; } catch (e) { return ''; }
    },
    // The server's deterministic plot refusal for this exact request, or null:
    // checked before the paid confirmation ({brief, requirements, plot, program}).
    preflight(request) {
      return request?.plot ? plotPreflight(request) : null;
    },
    // Open the plot inputs where the owner fixes a refusal.
    show() {
      const more = section.closest?.('details'); if (more) more.open = true;
      $('cwPlotParking')?.focus?.();
      // Audit V-05: no smooth scroll for a reader who asked for reduced motion (as design-status.scrollMotion;
      // this module is evaluated before that one, so it does not import it).
      section.scrollIntoView?.({block:'start', behavior:globalThis.matchMedia?.('(prefers-reduced-motion: reduce)')?.matches?'auto':'smooth'});
    },
    draw(projection, summary, add) {
      for (const shape of overlay(summary, projection?.level_index)) add(shape.tag, shape.attrs);
    },
  };
}
