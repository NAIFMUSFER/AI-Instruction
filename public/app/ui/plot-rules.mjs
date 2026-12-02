// Step ١ plot inputs: street side(s), setbacks, coverage and parking. Empty
// fields use labelled default assumptions that the server resolves and writes
// into the review; nothing here is a regulatory ruling.
import {AUTO_PLACEMENT,PLACEMENT_CHOICES,PLOT_ISSUE_NAMES,PLOT_SCOPE_NAMES,SIDES,SIDE_AR,SOURCE_TITLE,SOURCE_URL,overlay,parseNumber,plotCommand,plotPreflight,preview,summaryText,villaBrief} from '../core/plot-rules.mjs';

const sideOptions = first => first+SIDES.map(s => '<option value="'+s+'">'+SIDE_AR[s].replace('ال','')+'</option>').join('');

// issueNames/scopeNames: the review's label tables; the plot codes are added to them.
export function createPlotRules(root, {storageKey, issueNames, scopeNames}) {
  if (issueNames) Object.assign(issueNames, PLOT_ISSUE_NAMES);
  if (scopeNames) Object.assign(scopeNames, PLOT_SCOPE_NAMES);
  const $ = id => root.querySelector('#'+id);
  const section = document.createElement('section');
  section.className = 'cw-brief-review'; section.id = 'cwPlot';
  const own = !$('cwStreet');   // reuse the residential street select when it exists
  section.innerHTML = '<h3>الأرض والارتدادات والمواقف</h3>'
    + '<p class="cw-muted">اترك الحقل فارغًا ونفترض قيمة من <a id="cwPlotSource" target="_blank" rel="noopener"></a>، وتظهر في المراجعة لتعدّلها.</p>'
    + '<div class="cw-fields">'
    + (own ? '<label>جهة الشارع<select id="cwPlotStreet">'+sideOptions('<option value="">لا أعرف الآن (نفترض الشمال)</option>')+'</select></label>' : '')
    + '<label>شارع ثانٍ (أرض على زاويتين)<select id="cwPlotStreet2">'+sideOptions('<option value="">لا يوجد</option>')+'</select></label>'
    + '<label>عرض الشارع (م)<input id="cwPlotStreetWidth" inputmode="decimal" autocomplete="off" placeholder="غير معروف"></label></div>'
    + '<div class="cw-fields">'+SIDES.map(s => '<label>ارتداد '+SIDE_AR[s]+' (م)<input id="cwPlotSetback'+s+'" inputmode="decimal" autocomplete="off"></label>').join('')+'</div>'
    + '<div class="cw-fields"><label>نسبة البناء القصوى (٪)<input id="cwPlotCoverage" inputmode="decimal" autocomplete="off"></label>'
    + '<label>مكان المواقف<select id="cwPlotParking">'+Object.entries(PLACEMENT_CHOICES).map(([k, v]) => '<option value="'+k+'">'+v+'</option>').join('')+'</select></label>'
    + '<label>عدد المواقف<input id="cwPlotParkingCount" inputmode="numeric" autocomplete="off"></label></div>'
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
  const fields = ['cwPlotStreet','cwPlotStreet2','cwPlotStreetWidth',...SIDES.map(s => 'cwPlotSetback'+s),'cwPlotCoverage','cwPlotParking','cwPlotParkingCount','cwPlotLanding'];
  const value = id => { const n = $(id); return !n ? '' : n.type === 'checkbox' ? n.checked : n.value; };
  const primary = () => { const v = own ? value('cwPlotStreet') : value('cwStreet'); return SIDES.includes(v) ? v : ''; };
  const chosen = () => value('cwPlotParking') || AUTO_PLACEMENT;
  function inputs(placement) {
    return {streets:[primary(), value('cwPlotStreet2')].filter(Boolean), streetWidth:value('cwPlotStreetWidth'),
      setbacks:Object.fromEntries(SIDES.map(s => [s, value('cwPlotSetback'+s)])), coverage:value('cwPlotCoverage'),
      placement, count:value('cwPlotParkingCount'), landing:value('cwPlotLanding')};
  }
  function program(pilotis) {
    const levels = parseNumber(value('cwLevels')) || 1, units = parseNumber(value('cwUnits')) || null;
    const total = units && value('cwUnitsScope') === 'per_level' ? units * Math.max(1, levels - (pilotis ? 1 : 0)) : units;
    const villa = villaBrief(value('cwBrief'), total);
    return {levels, units:total, villa};
  }
  function current(placement = resolve().placement) {
    const parsed = plotCommand(inputs(placement)), at = parsed.parking.placement, {levels, units, villa} = program(at === 'pilotis');
    const bw = parseNumber(value('cwBldWidth')), bd = parseNumber(value('cwBldDepth'));
    const p = preview({villa, levels, units, width:parseNumber(value('cwWidth')), depth:parseNumber(value('cwDepth')),
      streets:parsed.streets, streetWidth:parsed.street_width_m ?? null, setbacks:parsed.setbacks_m,
      coverage:parsed.max_coverage ?? null, placement:at, count:parsed.parking.count ?? null,
      building:bw > 0 && bd > 0 ? [bw, bd] : null});
    return {p, parsed};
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
    if (!program(false).villa && (parseNumber(value('cwLevels')) || 1) >= 2) {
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
  function askQuestion(r) {
    const levels = parseNumber(value('cwLevels')) || 1;
    return 'أين المواقف؟ '+flats(r.asked)+' تحتاج '+stalls(r.front.required)+'، والارتداد الأمامي '
      +(r.front.capacity > 0 ? 'يتسع لـ'+stalls(r.front.capacity)+' فقط' : 'لا يتسع لأي موقف')+'. اختر: '
      +'«تحت المبنى (بيلوتي)»: الدور الأرضي للمواقف والمدخل، فتصبح '+flats(r.fewer)+' في الأدوار فوقه تحتاج '+stalls(r.under.required)
      +'؛ أو «في قبو»: تبقى '+flats(r.asked)+' على '+floors(levels)+'، والقبو لا يُرسم في هذا المقترح.';
  }
  function autoNote(r) {
    if (!r.auto || r.placement !== 'pilotis') return '';
    const units = program(true).units;
    return 'افتراض: المواقف تحت المبنى (بيلوتي)، لأن الارتداد الأمامي '+(r.front.capacity > 0 ? 'يتسع لـ'+r.front.capacity+' مواقف' : 'لا يتسع لأي موقف')
      +' من '+r.front.required+' مطلوبة؛ فالدور الأرضي للمواقف والمدخل'+(units ? '، و'+flats(units)+' في الأدوار فوقه' : '')
      +'. لإبقاء شقق في الأرضي اختر «في قبو» في «مكان المواقف».';
  }
  function refresh() {
    // A plan read from the owner's file is transcribed as drawn: no plot rules (U8).
    section.hidden = value('cwType') !== 'residential' || value('cwStartMode') === 'upload';
    let p;
    try {
      const r = resolve(), now = current(r.ask ? 'front_setback' : r.placement), stated = r.ask ? '' : autoNote(r); p = now.p;
      ask.hidden = section.hidden || !r.ask;
      if (r.ask) {
        askLine.textContent = askQuestion(r);
        underButton.textContent = 'المواقف تحت المبنى ('+flats(r.fewer)+')';
        basementButton.textContent = 'المواقف في قبو ('+flats(r.asked)+')';
      }
      $('cwPlotSummary').textContent = (r.ask ? askQuestion(r) : summaryText(p, r.placement) + (stated ? ' '+stated : ''))
        + (primary() ? '' : ' جهة الشارع غير محددة فنفترض الشمال.');
      const short = !r.ask && p.ready && p.capacity != null && p.required != null && p.capacity < p.required;
      if ($('cwPlotSummary').dataset) $('cwPlotSummary').dataset.parking = short ? 'short' : 'ok';
      alert.textContent = short ? p.warnings.find(w => w.includes('لا يتسع')) : '';
      note.textContent = stated;
    } catch (e) { $('cwPlotSummary').textContent = e.message; alert.textContent = ''; note.textContent = ''; ask.hidden = true; }
    alert.hidden = section.hidden || !alert.textContent;
    note.hidden = section.hidden || !note.textContent;
    for (const s of SIDES) $('cwPlotSetback'+s).placeholder = p?.setbacks ? 'افتراضي '+p.setbacks[s] : 'افتراضي';
    $('cwPlotCoverage').placeholder = p?.coverage ? 'افتراضي '+Math.round(p.coverage * 100) : 'افتراضي';
    $('cwPlotStreetWidth').placeholder = 'غير معروف — نفترض 15';
    $('cwPlotParkingCount').placeholder = p?.regulatory ? 'افتراضي '+p.regulatory : 'حسب عدد الشقق';
  }
  function save() {
    try { localStorage.setItem(storageKey(), JSON.stringify({...Object.fromEntries(fields.filter($).map(id => [id, value(id)])), v:2})); } catch (e) {}
    const confirmed = $('cwConfirmed'); if (confirmed) confirmed.checked = false;   // re-confirm, like the residential card
    refresh();
  }
  section.addEventListener('input', save); section.addEventListener('change', save);
  for (const id of ['cwWidth','cwDepth','cwLevels','cwBldWidth','cwBldDepth','cwUnits','cwUnitsScope','cwType','cwStreet','cwBrief','cwStartMode'])
    for (const kind of ['input','change']) $(id)?.addEventListener(kind, refresh);
  refresh();
  return {
    fill() {
      try { const data = JSON.parse(localStorage.getItem(storageKey()) || 'null');
        // A draft saved before «تلقائي» stored the old default «في الارتداد الأمامي»
        // whether or not the owner chose it: it reads as «تلقائي», which keeps the
        // front setback whenever the stalls fit there.
        if (data && data.v !== 2 && data.cwPlotParking === 'front_setback') data.cwPlotParking = AUTO_PLACEMENT;
        if (data) for (const id of fields) { const n = $(id); if (!n || !(id in data)) continue; if (n.type === 'checkbox') n.checked = data[id] === true; else if (typeof data[id] === 'string') n.value = data[id]; }
      } catch (e) {}
      refresh();
    },
    // The buildable footprint (m²) the preview derives, or null: sizes the villa cards.
    buildable() {
      if (value('cwType') !== 'residential') return null;
      try { const {p} = current(); return p.ready ? p.area : null; } catch (e) { return null; }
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
      section.scrollIntoView?.({block:'start', behavior:'smooth'});
    },
    draw(projection, summary, add) {
      for (const shape of overlay(summary, projection?.level_index)) add(shape.tag, shape.attrs);
    },
  };
}
