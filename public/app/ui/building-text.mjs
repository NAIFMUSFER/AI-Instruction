/* ACS · the building in words: storeys, rooms, sizes, notes and one plan a storey.
   ---------------------------------------------------------------------------
   For a visitor who cannot read the 3D (index.html #acsA11yAlt). Everything here is asked of its
   owner, nothing is worked out again: a room's size and area of core/room-dimensions.mjs roomFacts
   (clear between the wall faces, as on the plan and on the room's card), its name of
   core/plan-labels.mjs spaceName, a storey's name and its drawing of ui/guest-floor-plan.mjs.
   Before, this page measured the rooms on the wall centrelines, drew the first storey of the list
   alone (the basement, under the name of the ground floor) and wrote the names over the rooms. */
import { roomFacts } from '../core/room-dimensions.mjs';
import { spaceName } from '../core/plan-labels.mjs';
import { flatName, levelLabel, renderGuestFloorSVG } from './guest-floor-plan.mjs';

const figures = new Intl.NumberFormat('ar-SA-u-nu-latn', {maximumFractionDigits: 2, useGrouping: false});
const number = value => figures.format(value);
const esc = text => String(text ?? '').replace(/[&<>"']/g, c => (
  {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const english = text => `<span lang="en" dir="ltr">${text}</span>`;
const count = list => (Array.isArray(list) ? list.length : 0);

function roomRow(room, rooms, model) {
  const size = roomFacts(room, rooms, model), [w, d] = size?.clear || [size?.w ?? null, size?.d ?? null];
  return {id: room.id, name: spaceName(room.name, room.id, room.role), unit: flatName(model, room), w, d,
    area: size?.area ?? null,
    doors: count(room.doors), windows: count(room.windows), points: count(room.points)};
}
/* The roof this page adds over a building is one place; its rectangles are how it is drawn. */
function roofRow(name, rooms) {
  const rects = rooms.map(room => room?.rect).filter(r => Array.isArray(r) && r.length === 4 && r.every(Number.isFinite));
  const area = rects.reduce((sum, r) => sum + r[2] * r[3], 0);
  const side = i => Math.max(...rects.map(r => r[i] + r[i + 2])) - Math.min(...rects.map(r => r[i]));
  const [w, d] = rects.length ? [side(0), side(1)] : [0, 0], whole = area > 0 && Math.abs(w * d - area) < .01 * area;
  return {id: 'roof', name, unit: null, w: whole ? w : null, d: whole ? d : null, area: area > 0 ? area : null,
    roof: true, doors: 0, windows: 0, points: 0};
}

/* Whether the design was given its land. Flats, a warehouse and an opened file keep what was stated of
   it; without that their `site` is only the ground the building was drawn on. */
function landGiven({acs_apartment: flats, acs_warehouse: store, acs_land: opened, acs_dxf_import: drawing} = {}) {
  if (flats) return flats.plot_given === true || [flats.on_plot, flats.understanding?.plot].some(plot => plot?.w > 0 && plot?.d > 0);
  if (store?.plot_source) return ['text', 'form'].includes(store.plot_source);
  return opened ? opened === 'given' : !drawing;
}

/* What the page says, from the model alone: {empty, land, levels: [{index, name, rooms}], issues}.
   A size the model does not give is null, never a guess. The automatic roof (core/roof.mjs: its
   level is `auto`) is one row: its pieces are how it is drawn, not rooms. */
export function buildingText(model) {
  if (!model || typeof model !== 'object') return {empty: true, land: {w: null, d: null}, levels: [], issues: []};
  const side = value => (typeof value === 'number' && Number.isFinite(value) && value > 0 ? value : null);
  const site = landGiven(model.meta || {}) ? model.site : null, land = {w: side(site?.w), d: side(site?.d)};
  const levels = (Array.isArray(model.levels) ? model.levels : []).filter(level => level && typeof level === 'object')
    .map(level => {
      const rooms = (model.floors?.[level.template]?.rooms || []).filter(room => room && typeof room === 'object');
      const name = levelLabel(level);
      if (level.kind === 'roof' && level.auto === true) {
        return {index: level.index, name, rooms: rooms.length ? [roofRow(name, rooms)] : []};
      }
      return {index: level.index, name, rooms: rooms.map(room => roomRow(room, rooms, model))};
    }).sort((a, b) => a.index - b.index);
  const issues = [];
  if (!levels.length) {
    issues.push({severity: 'ERROR', ar: 'لا يوجد أي دور في هذا التصميم.', en: 'The design has no storeys.'});
  } else if (!levels.some(level => level.rooms.length)) {
    issues.push({severity: 'INFO', ar: 'لا توجد غرف في هذا التصميم بعد.', en: 'The design has no rooms yet.'});
  }
  for (const level of levels) for (const room of level.rooms) {
    if (room.area !== null) continue;
    issues.push({severity: 'WARNING', ar: `مقاس «${room.name}» في ${level.name} غير محدد في هذا التصميم.`,
      en: `The size of space ${room.id} is not specified in the design.`});
  }
  return {empty: false, land, levels, issues};
}

/* The land in words; a side the design does not give is said to be unknown. */
function landText({w, d}) {
  if (w === null && d === null) return 'مقاس الأرض غير محدد في هذا التصميم.';
  return `الأرض: العرض ${w === null ? 'غير محدد' : number(w) + ' م'}، والعمق ${d === null ? 'غير محدد' : number(d) + ' م'}.`;
}

function table(levels) {
  const unknown = '<span class="unk" lang="ar">غير محدد</span><span class="unk en" lang="en" dir="ltr">Not specified</span>';
  const say = value => (value === null ? unknown : number(value));
  const rows = levels.flatMap(level => level.rooms.map(room => `<tr><td>${esc(level.name)}</td>`
    + `<th scope="row">${esc(room.name)}${room.unit ? ' · ' + esc(room.unit) : ''}</th>`
    + [say(room.w), say(room.d), say(room.area), room.doors, room.windows, room.points].map(v => `<td>${v}</td>`).join('') + '</tr>'));
  const roof = levels.some(level => level.rooms.some(room => room.roof));
  return '<div class="acs-a11y-scroll" tabindex="0" role="region" aria-labelledby="acsA11yElH">'
    + '<table class="acs-a11y-tbl"><caption>المقاسات والمساحات صافية بين أوجه الجدران، كما في المخطط'
    + (roof ? '، ومقاس السطح على محاور جدرانه' : '') + '. '
    + 'نقاط الخدمات: الإنارة والفيش والمفاتيح والتكييف وما يشبهها في الغرفة. '
    + 'وما لم يُحدَّد بعدُ يُكتب «غير محدد». على الجوال اسحب الجدول جانبيًا لترى بقية الأعمدة. '
    + english('/ Sizes are clear, between the wall faces. An unknown value is shown as Not specified, never as zero or an estimate.')
    + '</caption><thead><tr>'
    + ['الدور', 'الفراغ', 'العرض (م)', 'العمق (م)', 'المساحة (م²)', 'أبواب', 'نوافذ', 'نقاط الخدمات']
      .map(head => `<th scope="col">${head}</th>`).join('')
    + `</tr></thead><tbody>${rows.join('')}</tbody></table></div>`;
}

/* One storey's plan, the visitor's own drawing of it (ui/guest-floor-plan.mjs), named by its storey. */
function plan(level, model, packet) {
  const id = `acsA11yPlan${String(level.index).replace(/[^0-9-]/g, '')}`;
  let drawing = '';
  try { drawing = renderGuestFloorSVG(packet(level.index), model, {schedule: false}); } catch { drawing = ''; }
  return `<figure><figcaption id="${id}">${esc(level.name)}</figcaption>`
    + (drawing ? `<div class="acs-a11y-plan">${drawing}</div>` : '<p lang="ar">تعذّر رسم مسقط هذا الدور.</p>') + '</figure>';
}

const SEVERITY = {ERROR: 'خطأ', WARNING: 'تنبيه', INFO: 'للعلم'};
function notes(issues) {
  if (!issues.length) return '<li lang="ar">لا ملاحظات على هذا التصميم.</li>';
  return issues.map(issue => `<li data-sev="${esc(issue.severity)}"><b>${SEVERITY[issue.severity] || 'ملاحظة'}</b> `
    + `<b lang="en" dir="ltr">${esc(issue.severity)}</b> <span lang="ar">${esc(issue.ar)}</span> ${english(esc(issue.en))}</li>`).join('');
}

/* Write the description of `model` into `host`; packet(index) gives a storey's drawing data
   (window.ACS.floorPlan2D). Returns what was said (buildingText). */
export function showBuildingText(host, model, packet) {
  const said = buildingText(model);
  if (said.empty) {
    host.innerHTML = '<p lang="ar">لا يوجد مشروع محمَّل بعد. ولّد مبنى أو افتح مثالاً، ثمّ عُد إلى هنا.</p>'
      + `<p>${english('No project is loaded yet. Generate a building or open an example, then return here.')}</p>`;
    return said;
  }
  const levels = said.levels;
  host.innerHTML = `<p lang="ar" id="acsA11yLand">${landText(said.land)}</p>` + (levels.length
    ? `<h3 id="acsA11yTreeH" lang="ar">الأدوار والغرف ${english('· Project tree')}</h3>`
      + '<ul role="tree" aria-labelledby="acsA11yTreeH" class="acs-a11y-tree">'
      + levels.map(level => `<li role="treeitem" aria-expanded="true"><span>${esc(level.name)}</span><ul role="group">`
        + level.rooms.map(room => `<li role="treeitem">${esc(room.name)}${room.unit ? ' · ' + esc(room.unit) : ''}</li>`).join('')
        + '</ul></li>').join('') + '</ul>'
      + `<h3 id="acsA11yElH" lang="ar">الغرف ومقاساتها ${english('· Element list and properties')}</h3>` + table(levels)
      + `<h3 lang="ar">مخطط كل دور ${english('· Floor plans')}</h3>`
      + `<div id="acsA11yPlans">${levels.map(level => plan(level, model, packet)).join('')}</div>` : '')
    + `<h3 id="acsA11yIsH" lang="ar">الملاحظات ${english('· Issues')}</h3>`
    + `<ul aria-labelledby="acsA11yIsH" class="acs-a11y-iss">${notes(said.issues)}</ul>`;
  // Each drawing is an image named by its storey; the drawing's own title has one id for all of them.
  for (const figure of host.querySelectorAll('#acsA11yPlans figure')) {
    const svg = figure.querySelector('svg');
    if (!svg) continue;
    svg.querySelector('title')?.removeAttribute('id');
    svg.setAttribute('role', 'img');
    svg.setAttribute('aria-labelledby', figure.querySelector('figcaption').id);
  }
  return said;
}
