// Which room a written edit means, read on the page before the paid request
// (launch test round 4, L4-2). «وسّع المطبخ في الدور الأول إلى 4 × 3» spent a request
// and changed nothing: the first floor held two flats' kitchens, and the reply asked
// which one. When the plan itself shows the room the request names is several rooms
// on that storey, the page asks first and sends nothing; when anything is unsure
// (no room matched, the flat or a side already named, «كل»، «جميع», two storeys) it
// does not ask. Pure functions; no DOM, no network.
import { arabicOrdinal, floorLabel } from './plan-labels.mjs';

const AR_DIGITS = '٠١٢٣٤٥٦٧٨٩';
const latin = text => String(text ?? '').replace(/[٠-٩]/g, d => String(AR_DIGITS.indexOf(d)));
// A word: anything between spaces and punctuation («المطبخ»، «4»، «×»).
const WORD = /[^\s«»"'()[\]{}.,،؛:!?؟]+/g;
const PREFIX = /^(?:[وف]?[بكل]?ال|[وف]?لل)/;

// One spelling for comparison: no diacritics, one alef, ة as ه, ى as ي, and the
// article with any conjunction or preposition before it left out («بالمطبخ» → «مطبخ»).
export function wordKey(word) {
  let w = latin(word).replace(/[ً-ٰٟـ]/g, '').replace(/[أإآ]/g, 'ا').replace(/ة/g, 'ه').replace(/ى/g, 'ي');
  const prefix = w.match(PREFIX);
  if (prefix && w.length - prefix[0].length >= 2) w = w.slice(prefix[0].length);
  return w;
}

function words(text) {
  const out = [];
  for (const m of latin(text).matchAll(WORD)) out.push({ at: m.index, end: m.index + m[0].length, raw: m[0], key: wordKey(m[0]) });
  return out;
}

// A name without the flat it carries: «مطبخ الشقة 1» → «مطبخ»، «غرفة نوم 1 - شقة 2» → «غرفة نوم 1».
export function baseName(name) {
  return String(name ?? '').replace(/\s*[-–—]?\s*(?:ال)?شق[ةه]\s*[0-9٠-٩]+\s*$/, '').trim();
}

const ALL = new Set(['كل', 'لكل', 'بكل', 'كلا', 'كلتا', 'كلتي', 'جميع', 'لجميع', 'شقتين', 'شقتان', 'كلاهما', 'كلتاهما']);
const SIDES = new Set(['شرقي', 'غربي', 'شمالي', 'جنوبي', 'شرقيه', 'غربيه', 'شماليه', 'جنوبيه', 'يمين', 'يسار', 'امامي', 'خلفي', 'اماميه', 'خلفيه']);
const FLOOR_WORDS = new Set(['دور', 'طابق']);
const ORDINALS = (() => {
  const out = [];
  for (let n = 1; n <= 30; n++) out.push({ n, keys: arabicOrdinal(n).split(' ').map(wordKey) });
  return out.sort((a, b) => b.keys.length - a.keys.length);
})();

// The storeys a request names, as level indices: «الدور الأرضي» 0، «الدور الأول» 1،
// «الطابق 2» 2، «القبو» -1. «السطح» is a storey too (not asked about here: null).
export function namedStoreys(text) {
  const ws = words(text), found = new Set();
  for (let i = 0; i < ws.length; i++) {
    const k = ws[i].key;
    if (k === 'ارضي') { found.add(0); continue; }
    if (k === 'قبو' || k === 'بدروم' || k === 'بيسمنت') { found.add(-1); continue; }
    if (k === 'سطح') { found.add('roof'); continue; }
    if (!FLOOR_WORDS.has(k) || i + 1 >= ws.length) continue;
    const next = ws[i + 1].key;
    if (/^\d+$/.test(next)) { found.add(Number(next)); continue; }
    const ordinal = ORDINALS.find(o => o.keys.every((key, j) => ws[i + 1 + j]?.key === key));
    if (ordinal) found.add(ordinal.n);
  }
  return [...found];
}

function sideOf(rect, others) {
  const cx = r => r[0] + r[2] / 2, cz = r => r[1] + r[3] / 2;
  const dx = cx(rect) - others.reduce((s, r) => s + cx(r), 0) / others.length;
  const dz = cz(rect) - others.reduce((s, r) => s + cz(r), 0) / others.length;
  if (Math.max(Math.abs(dx), Math.abs(dz)) < 0.5) return null;
  // Plan x grows east from the plot's west edge; z grows south from its north edge.
  return Math.abs(dx) >= Math.abs(dz) ? (dx > 0 ? 'في الجهة الشرقية' : 'في الجهة الغربية') : (dz > 0 ? 'في الجهة الجنوبية' : 'في الجهة الشمالية');
}

/**
 * The answer, among those the review's questions carry (finding.answer), that a written text is
 * and nothing more: the words its note gives him, its button's own, or a short way of writing them
 * («نعم»، «لا»), in one spelling (wordKey). Such a text is kept as the button keeps it, at no cost; it is
 * not sent to the AI. null for an edit, or for a question of his.
 */
export function answerIn(text, findings) {
  const said = String(text ?? '').trim();
  const bare = t => (t.match(/[\p{L}\p{M}\p{N}]+/gu) || []).map(wordKey).join(' ');
  const same = own => typeof own === 'string' && bare(own) !== '' && (said === own || !/[?؟]/.test(said) && bare(said) === bare(own));
  return (Array.isArray(findings) ? findings : []).flatMap(f => [f?.answer, f?.answer?.no]).find(a => a && [a.words, a.label, ...(a.short || [])].some(same)) || null;
}

/**
 * The question to ask before a written edit is sent, or null.
 *
 * rooms: [{level, name, rect:[x, z, w, d]}] for the occupied storeys of the version
 * the edit is on, named as the plan and «الغرف والمساحات» show them.
 * Returns {phrase, level, where, options:[{name, text}]}: each option's text is the
 * request with the room named as the plan names it; null when nothing needs asking.
 */
export function ambiguousTarget(text, rooms) {
  const request = String(text ?? '');
  const ws = words(request);
  if (!ws.length || !Array.isArray(rooms) || !rooms.length) return null;
  if (ws.some(w => ALL.has(w.key) || SIDES.has(w.key) || /^شقه/.test(w.key))) return null;
  const storeys = namedStoreys(request);
  if (storeys.length > 1 || storeys.includes('roof')) return null;
  const level = storeys.length ? storeys[0] : null;
  const levels = new Set(rooms.map(r => r.level));
  if (level !== null && !levels.has(level)) return null;
  const pool = rooms.filter(r => (level === null || r.level === level) && typeof r.name === 'string' && r.name.trim());
  // Each room's name without its flat, as words; where it first stands in the request.
  let best = null;
  for (const room of pool) {
    const keys = words(baseName(room.name)).map(w => w.key);
    if (!keys.length) continue;
    for (let i = 0; i + keys.length <= ws.length; i++) {
      if (!keys.every((key, j) => ws[i + j].key === key)) continue;
      const span = { start: i, length: keys.length, key: keys.join(' ') };
      // The longest name wins («مخزن المطبخ» over «مطبخ»); then the first in the request.
      if (!best || span.length > best.length || (span.length === best.length && span.start < best.start)) best = span;
      break;
    }
  }
  if (!best) return null;
  const matches = pool.filter(room => words(baseName(room.name)).map(w => w.key).join(' ') === best.key);
  if (matches.length < 2 || matches.length > 8) return null;
  const first = ws[best.start], last = ws[best.start + best.length - 1];
  const phrase = request.slice(first.at, last.end);
  const keep = (first.raw.match(PREFIX)?.[0] || '').replace(/ال$/, '').replace(/^([وف]?)ل$/, '$1ل');
  const byLevel = new Map();
  for (const room of matches) byLevel.set(room.level, [...(byLevel.get(room.level) || []), room]);
  const options = [];
  for (const room of matches) {
    const same = byLevel.get(room.level);
    const twins = same.filter(r => r.name.trim() === room.name.trim());
    let name = room.name.trim(), label = name;
    if (twins.length > 1) {
      // The same name twice on one storey (a version saved before flats were named):
      // told apart by where each stands on the plan.
      const side = Array.isArray(room.rect) ? sideOf(room.rect, twins.filter(r => r !== room).map(r => r.rect)) : null;
      if (!side) return null;
      name = phrase + ' (' + side + ')';
      label = room.name.trim() + ' ' + side;
    } else {
      name = keep + name;
    }
    const where = level === null && levels.size > 1 ? ' في ' + floorLabel(room.level) : '';
    options.push({ name: label + (where ? ' —' + where : ''), text: request.slice(0, first.at) + name + where + request.slice(last.end) });
  }
  if (new Set(options.map(o => o.text)).size !== options.length) return null;
  return { phrase, level, where: level === null ? 'في المبنى' : 'في ' + floorLabel(level), options };
}
