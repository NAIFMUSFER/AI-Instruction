/* The building type a brief names, read as the server reads it (acs_programs.read_type),
   from the same registry (generated/building-words.mjs, written from acs_programs.json).
   Pure: no page, no storage, no network. A reading that is not sure, a low score or a tie
   with a type of another family, is asked about («هل تقصد … أم …؟»), never decided. */
import { buildingPrograms, typeDetection, quickGenerator } from '../generated/building-words.mjs';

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
export function readBuildingType(text, explicit = null) {
  const chosen = String(explicit ?? '').toLowerCase();
  if (chosen && chosen !== 'auto' && chosen !== 'none')
    return { type: chosen, treated_as: treatedAs(chosen), score: null, runner_up: null, runner_up_score: 0, confident: true, explicit: true };
  const t = String(text ?? '').toLowerCase();
  const scores = new Map(buildingPrograms.map(p => [p.id, score(t, p)]));
  const res = Math.max(...buildingPrograms.filter(p => p.categories === 'residential').map(p => scores.get(p.id)[0]));
  const min = typeDetection.industrial_min_score;
  const ranked = buildingPrograms.map(p => [scores.get(p.id)[0], -scores.get(p.id)[1], p.id, p])
    .filter(([s, , , p]) => s > 0 && (p.domain !== 'industrial' || (s >= min && s > res)))
    .sort((a, b) => b[0] - a[0] || b[1] - a[1] || (a[2] < b[2] ? 1 : a[2] > b[2] ? -1 : 0));
  let type = typeDetection.default_program, best = res;
  if (ranked.length && ranked[0][0] >= typeDetection.strong_weight) [best, , type] = ranked[0];
  const other = ranked.find(([, , id]) => family(id) !== family(type)) || [0, 0, null];
  return { type, treated_as: treatedAs(type), score: best, runner_up: other[2], runner_up_score: other[0],
    confident: best >= typeDetection.confident_score && other[0] < best, explicit: false };
}

// «هل تقصد «مسجد» أم «قاعة مناسبات»؟» for a reading that is not sure, else '' (as type_question).
export function typeQuestion(reading) {
  if (!reading || reading.confident) return '';
  if (!reading.runner_up) return 'لم نعرف نوع المبنى من وصفك. هل تقصد «' + (typeName(reading.type) || reading.type) + '» أم نوعًا آخر؟';
  return 'هل تقصد «' + (typeName(reading.type) || reading.type) + '» أم «' + (typeName(reading.runner_up) || reading.runner_up) + '»؟';
}
