// The streets a design records beside its land, however it wrote them: letters, {side, width},
// one street. The twin of acs_site_features.street_sides and street_width, for every page and
// viewer: until 25 Dec 2026 each reader took some of the spellings, and a street the sheets drew
// was missing from the 3D.
const WORDS = {NORTH: 'N', SOUTH: 'S', EAST: 'E', WEST: 'W', N: 'N', S: 'S', E: 'E', W: 'W'};
const KEYS = ['streets', 'street_sides', 'street', 'street_side'];
const metres = v => typeof v === 'number' && Number.isFinite(v) && v > 0 ? v : null;
const object = v => v && typeof v === 'object' && !Array.isArray(v) ? v : null;

/** N, S, E or W of a stated side («S», «south», «S (15 m)»), or null. */
export function sideOf(value) {
  const word = typeof value === 'string' ? /^\s*([A-Za-z]+)/.exec(value)?.[1].toUpperCase() : null;
  return word && Object.hasOwn(WORDS, word) ? WORDS[word] : null;
}

function items(site) {
  const out = new Map();
  for (const key of KEYS) {
    const value = object(site)?.[key];
    for (const item of Array.isArray(value) ? value : [value]) {
      const side = sideOf(object(item) ? item.side || item.edge : item);
      if (side && !out.has(side)) out.set(side, item);
    }
  }
  return out;
}

/** The sides of the land a street runs along, the front one first. */
export const siteStreets = site => [...items(site).keys()];

/** The stated width of the street on one side in metres, or null. */
export function siteStreetWidth(site, side) {
  const all = items(site), item = object(all.get(side)), each = object(object(site)?.street_widths_m);
  const own = metres(each?.[side]) ?? metres(item?.width_m) ?? metres(item?.width);
  if (own != null || (each && [...all.keys()][0] !== side)) return own;
  return metres(site?.street_width_m) ?? metres(site?.street_width);
}
