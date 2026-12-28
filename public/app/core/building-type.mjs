/* The building type a brief names, read as the server reads it (acs_programs.read_type),
   from the same registry (generated/building-words.mjs, written from acs_programs.json).
   Pure: no page, no storage, no network. A reading that is not sure, a low score or a tie
   with a type of another family, is asked about («هل تقصد … أم …؟»), never decided. */
import { buildingPrograms, typeDetection, quickGenerator, trialClosed } from '../generated/building-words.mjs';

const BY_ID = new Map(buildingPrograms.map(p => [p.id, p]));
const QUICK = new Set(quickGenerator);

export const programOf = id => BY_ID.get(String(id ?? '').toLowerCase()) || null;
export const typeName = id => programOf(id)?.name_ar || '';
export const treatedAs = id => String(programOf(id)?.treated_as || id || '').toLowerCase();
// «residential» for every dwelling program (house, villa, apartments), else what it is treated as.
export const family = id => programOf(id)?.categories === 'residential' ? 'residential' : treatedAs(id);
// 'residential' or 'warehouse' when the quick generator draws the type, else null (the AI designer).
export const quickRoute = id => QUICK.has(family(id)) ? family(id) : null;

// First index of the word its guard allows («قصر» not before «أفراح», «جامع» not in «جامعة»).
function found(text, word, guard) {
  const after = guard?.not_followed_by || [], before = guard?.not_preceded_by || [];
  for (let i = text.indexOf(word); i >= 0; i = text.indexOf(word, i + 1)) {
    const end = i + word.length;
    if (!after.some(a => text.startsWith(a, end)) && !before.some(b => text.slice(0, i).endsWith(b))) return i;
  }
  return -1;
}

function score(text, p) {
  let s = 0, first = null;
  const guards = p.guards || {};
  for (const word of p.strong || []) {
    const i = found(text, word, guards[word]);
    if (i >= 0) { s += typeDetection.strong_weight; first = first === null ? i : Math.min(first, i); }
  }
  for (const word of p.weak || []) if (found(text, word, guards[word]) >= 0) s += typeDetection.weak_weight;
  return [s, first === null ? 1e6 : first];
}

// {type, treated_as, score, runner_up, runner_up_score, confident, explicit}, as read_type.
// byName false ranks by points alone, as the trial gate of closed types reads (acs_programs.read_type).
export function readBuildingType(text, explicit = null, byName = true) {
  const chosen = String(explicit ?? '').toLowerCase();
  if (chosen && chosen !== 'auto' && chosen !== 'none')
    return { type: chosen, treated_as: treatedAs(chosen), score: null, runner_up: null, runner_up_score: 0, confident: true, explicit: true };
  const t = String(text ?? '').toLowerCase();
  const scores = new Map(buildingPrograms.map(p => [p.id, score(t, p)]));
  const res = Math.max(...buildingPrograms.filter(p => p.categories === 'residential').map(p => scores.get(p.id)[0]));
  const min = typeDetection.industrial_min_score;
  // [named, score, -position, id]: a type the brief names comes before one only its rooms suggest.
  const ranked = buildingPrograms.map(p => [byName && scores.get(p.id)[1] < 1e6, scores.get(p.id)[0], -scores.get(p.id)[1], p.id, p])
    .filter(([, s, , , p]) => s > 0 && (p.domain !== 'industrial' || (s >= min && s > res)))
    .sort((a, b) => b[0] - a[0] || b[1] - a[1] || b[2] - a[2] || (a[3] < b[3] ? 1 : a[3] > b[3] ? -1 : 0));
  let type = typeDetection.default_program, best = res, named = byName && scores.get(type)[1] < 1e6;
  if (ranked.length && ranked[0][1] >= typeDetection.strong_weight) [named, best, , type] = ranked[0];
  const other = ranked.find(([, , , id]) => family(id) !== family(type)) || [false, 0, 0, null];
  return { type, treated_as: treatedAs(type), score: best, runner_up: other[3], runner_up_score: other[1],
    confident: best >= typeDetection.confident_score && (other[0] < named || (other[0] === named && other[1] < best)),
    explicit: false };
}

// «هل تقصد «مسجد» أم «قاعة مناسبات»؟» for a reading that is not sure, else '' (as type_question).
export function typeQuestion(reading) {
  if (!reading || reading.confident) return '';
  if (!reading.runner_up) return 'لم نعرف نوع المبنى من وصفك. هل تقصد «' + (typeName(reading.type) || reading.type) + '» أم نوعًا آخر؟';
  return 'هل تقصد «' + (typeName(reading.type) || reading.type) + '» أم «' + (typeName(reading.runner_up) || reading.runner_up) + '»؟';
}

// The brief before the form's «نوع المشروع:» line: what the owner wrote (acs_programs.owner_words).
const ownerWords = text => String(text ?? '').replace(/^[ \t]*نوع المشروع[ \t]*:[\s\S]*/m, '').trimEnd();
// Types closed during the trial (acs_programs.json trial_closed, readiness FB-01): never
// offered, and refused by the server on every path (acs_type_scopes.closed_request).
const CLOSED = new Set(trialClosed.types);
export const trialClosedType = id => CLOSED.has(String(id ?? '').toLowerCase());
// Their closed vocabulary (acs_programs.closed_vocabulary): the words that name a closed type
// whatever words the reader weighs («مستوصف», «مركز صحي», «عياده», «عيادتين», «مستشفي»), read on
// folded text (ى→ي, ة→ه, أ/إ/آ→ا: acs_programs.fold, one letter for one).
const VOCAB = trialClosed.vocabulary.map(v => ({ type: v.type, pattern: new RegExp(v.pattern, 'giu'),
  after: v.after ? new RegExp('^(?:' + v.after + ')', 'iu') : null, before: v.before ? new RegExp(v.before, 'iu') : null,
  served: v.served ? new RegExp(v.served, 'iu') : null }));
const FOLDS = Object.keys(trialClosed.fold || {}).join('');
const fold = text => FOLDS ? String(text ?? '').replace(new RegExp('[' + FOLDS + ']', 'gu'), c => trialClosed.fold[c]) : String(text ?? '');
// What owns the building, not its type («تابع لوزارة الصحة»: acs_programs.closed_owner).
const OWNER = trialClosed.owner ? new RegExp(trialClosed.owner, 'giu') : null;
// [match, type, aside] of each closed word in ``text`` its following words allow; aside: named
// as a place («المجاور للمستشفى») or as whom the building serves («تخدم المستشفيات») (acs_type_scopes._hits).
function hits(text) {
  const f = fold(text), out = [];
  for (const v of VOCAB) for (const m of f.matchAll(v.pattern)) {
    const end = m.index + m[0].length;
    if (!v.after?.test(f.slice(end))) out.push([m, v.type, !!(v.before?.test(f.slice(0, m.index)) || v.served?.test(f.slice(0, end)))]);
  }
  return out;
}
// [index, type] of each closed word in ``text`` (lower case) its guards allow, first first:
// not a home or school clinic, not a gym, not a place, not whom it serves (acs_type_scopes.closed_hits).
export function closedHits(text, id = null) {
  return hits(text).filter(([, type, aside]) => !aside && (!id || type === id)).map(([m, type]) => [m.index, type])
    .sort((a, b) => a[0] - b[0] || trialClosed.types.indexOf(a[1]) - trialClosed.types.indexOf(b[1]));
}
// ``text`` with each closed word named as a place or as whom the building serves, and what owns
// the building, blanked, the same length: a hospital beside it is not asked for (acs_type_scopes._unplaced).
export function unplaced(text) {
  let out = String(text ?? '');
  const spans = hits(out).filter(h => h[2]).map(([m]) => [m.index, m.index + m[0].length]);
  if (OWNER) for (const m of fold(out).matchAll(OWNER)) spans.push([m.index, m.index + m[0].length]);
  for (const [a, b] of spans) out = out.slice(0, a) + ' '.repeat(b - a) + out.slice(b);
  return out;
}
// The plain words of another building the type reader does not weigh («مكاتب»، «محل»: trial_closed.beside).
const BESIDE = Object.entries(trialClosed.beside || {}).map(([type, pattern]) => [type, new RegExp(pattern, 'iu')]);
// The open type his words name beside a closed one, or null (acs_type_scopes.beside_closed): «مجمع مكاتب
// لشركة تدير عيادات أسنان» is asked about, never refused as a clinic.
function besideClosed(text) {
  const own = ownerWords(unplaced(text)), read = readBuildingType(own, null, false);
  if (CLOSED.has(read.type) && read.runner_up && !CLOSED.has(read.runner_up) && read.runner_up_score >= typeDetection.confident_score)
    return read.runner_up;
  const folded = fold(own).toLowerCase();
  return BESIDE.map(([type, re]) => [re.exec(folded)?.index ?? -1, type]).filter(([at]) => at >= 0)
    .sort((a, b) => a[0] - b[0] || (a[1] < b[1] ? -1 : 1))[0]?.[1] ?? null;
}
// The reading to ask about when his words name a closed type beside another building, else null.
export function closedBeside(text) {
  const closed = closedNamed(text), beside = closed && besideClosed(text);
  return beside ? { type: beside, runner_up: closed, confident: false } : null;
}
// The closed type a brief resolves to, as the server reads it: the owner's choice, else
// his words, sure or tied only with another closed type, else, when no open type is
// sure, a word of the closed vocabulary (his words first). null otherwise, and beside
// another building (closedBeside), which is asked.
export function closedRequest(text, explicit = null) {
  const closed = closedNamed(text, explicit);
  return closed && !programOf(explicit) && besideClosed(text) ? null : closed;
}
function closedNamed(text, explicit = null) {
  const sure = typeDetection.confident_score;
  text = unplaced(text);
  let r = readBuildingType(ownerWords(text), programOf(explicit) ? explicit : null, false);
  if (!r.explicit && !(r.score >= sure)) r = readBuildingType(text, null, false);
  if (CLOSED.has(r.type)) return r.explicit || (r.score >= sure && (r.confident || CLOSED.has(r.runner_up))) ? r.type : null;
  if (r.explicit || r.score >= sure) return null;
  return (closedHits(ownerWords(text).toLowerCase())[0] || closedHits(String(text ?? '').toLowerCase())[0])?.[1] ?? null;
}
// The owner's words that name the type: the clause holding its first word, at most
// words_max characters, cut at a word with «…» (acs_type_scopes._words). '' when none.
export function closedWords(text, id) {
  const own = ownerWords(text);
  const low = unplaced(own.toLowerCase().length === own.length ? own.toLowerCase() : own), p = programOf(id) || {};
  const at = Math.min(...[...(p.strong || []), ...(p.weak || [])].map(w => found(low, w.toLowerCase(), p.guards?.[w])).filter(i => i >= 0),
    ...closedHits(low, id).map(h => h[0]));
  if (!Number.isFinite(at)) return '';
  const stops = /[\n.،,؛;!?؟]/g;
  let start = 0, end = own.length, m;
  while ((m = stops.exec(own))) { if (m.index < at) start = m.index + 1; else { end = m.index; break; } }
  let segment = own.slice(start, end);
  const lead = segment.length - segment.trimStart().length;
  segment = segment.trim();
  const here = at - start - lead, limit = trialClosed.words_max;
  if (segment === typeName(id) || segment === 'ال' + typeName(id)) return '';   // not «مستشفى («مستشفى»)»
  if (segment.length <= limit) return segment;
  const begin = here < limit - 20 ? 0 : segment.lastIndexOf(' ', Math.max(0, here - 15) - 1) + 1;
  let piece = segment.slice(begin, begin + limit);
  if (begin + limit < segment.length && piece.lastIndexOf(' ') > here - begin) piece = piece.slice(0, piece.lastIndexOf(' '));
  return (begin ? '…' : '') + piece.trim() + (begin + piece.length < segment.length ? '…' : '');
}
// «طلبت تصميم عيادة («…»)، وهذا النوع غير متاح …» in the server's words, with the
// owner's words that name the type.
export function closedMessage(text, id) {
  const words = closedWords(text, id);
  return trialClosed.visitor_ar.replace('%s', typeName(id)).replace('%s', words ? ' («' + words + '»)' : '');
}
// «نوع «عيادة» غير متاح في الفترة التجريبية بعد.» for an answer the page does not offer.
export const closedAnswer = id => trialClosed.answer_ar.replace('%s', typeName(id));
// The question for a reading that is not sure; a closed type is said, never offered:
// «هل تقصد «فيلا» أم نوعًا آخر؟ نوع «عيادة» غير متاح…» (acs_type_scopes.closed_question).
export function closedQuestion(reading) {
  const pair = [reading?.type, reading?.runner_up].filter(Boolean), shut = pair.filter(trialClosedType);
  const open = pair.find(id => !trialClosedType(id));
  if (shut.length && open) return trialClosed.tie_ar.replace('%s', typeName(open)) + ' ' + shut.map(closedAnswer).join(' ');
  return [typeQuestion(reading), ...shut.map(closedAnswer)].join(' ').trim();
}

// The type a description names for sure, or null: what wins over a type chosen before it was written.
export function namedType(text) {
  const read = readBuildingType(text);
  return read.confident && read.score > 0 ? read.type : null;
}
