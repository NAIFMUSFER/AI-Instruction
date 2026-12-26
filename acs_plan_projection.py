"""Traceable projections and 2D drawings of a canonical ACS plan revision.

``project`` returns the provenance-bound SPACE_BOUNDARIES_ONLY primitive list
(room rectangles at wall centre lines). ``to_svg``/``to_dxf`` draw a plan sheet
from it plus the drafting layer in :mod:`acs_plan_drafting`: walls at the
canonical thickness, doors, windows, stairs, dimension chains, room tags, north
arrow, scale bar and title block. Every drawn fact comes from the canonical
model; door swing side/hand are disclosed drafting defaults. Structural grids,
columns and MEP are not drawn and nothing is invented. These are not working
drawings. DXF requires optional ezdxf; native AutoCAD/DWG opening and Arabic
display inside AutoCAD are not certified.

The provenance map is deliberately requirement-aware but never guesses links.
An entity is connected to a Program-of-Requirements item only through an explicit
``requirement_ids`` array stored on that canonical entity. Missing links remain
empty; unknown/malformed links fail closed at projection/handoff time. Canonical
nested elements with a stable explicit ``id`` still receive a plan provenance
identity even when no requirement link exists, so downstream 3D/export receipts
can preserve plan identity without fabricating requirement evidence.
"""
from __future__ import annotations
import hashlib
import io
import json
import math
import xml.etree.ElementTree as ET
import acs_room_shape as RS
from acs_plan_review import Revision, PlanError, _geometry, canonical, digest

SCOPE = 'SPACE_BOUNDARIES_ONLY'
PROVENANCE_SCHEMA = 'acs.plan-provenance/1.0'
_LINKED_ELEMENT_COLLECTIONS = (
    'racks', 'docks', 'lanes', 'stations', 'doors', 'windows',
    'objects', 'points', 'furniture',
)


def _text(value):
    # XML 1.0 printable scalar values; never render model text as markup.
    return ''.join(ch for ch in str(value) if ord(ch) in (9, 10, 13)
                   or 0x20 <= ord(ch) <= 0xD7FF or 0xE000 <= ord(ch) <= 0xFFFD
                   or 0x10000 <= ord(ch) <= 0x10FFFF)


def _stable_id(value):
    return isinstance(value, str) and bool(value.strip()) and len(value) <= 160


def _requirements(revision: Revision) -> tuple[list[dict], dict[str, dict]]:
    try:
        rows = json.loads(revision.requirements_json)
    except (AttributeError, json.JSONDecodeError) as exc:
        raise PlanError('INVALID_PROVENANCE', 'Revision requirements are unavailable') from exc
    if not isinstance(rows, list):
        raise PlanError('INVALID_PROVENANCE', 'Revision requirements must be an array')
    brief = getattr(revision, 'brief', None)
    if not isinstance(brief, str):
        raise PlanError('INVALID_PROVENANCE', 'Revision brief is unavailable')
    index = {}
    for row in rows:
        rid = row.get('id') if isinstance(row, dict) else None
        if not _stable_id(rid) or rid in index:
            raise PlanError('INVALID_PROVENANCE', 'Requirement identities must be unique and stable')
        source = row.get('source')
        if source not in ('requested', 'inferred', 'unknown'):
            raise PlanError('INVALID_PROVENANCE', 'Requirement provenance source is invalid')
        external_source = row.get('source_id')
        if external_source is not None and not _stable_id(external_source):
            raise PlanError('INVALID_PROVENANCE', 'Requirement source_id must be a bounded stable string')
        if 'source_span' in row:
            span = row['source_span']
            valid_span = (
                isinstance(span, dict)
                and set(span) == {'start', 'end'}
                and type(span.get('start')) is int
                and type(span.get('end')) is int
                and 0 <= span['start'] < span['end'] <= len(brief)
            )
            if not valid_span:
                raise PlanError('INVALID_PROVENANCE', 'Requirement source_span is malformed')
            evidence = row.get('evidence')
            if not isinstance(evidence, str) or brief[span['start']:span['end']] != evidence:
                raise PlanError('INVALID_PROVENANCE', 'Requirement source_span no longer matches its brief evidence')
        index[rid] = row
    return rows, index


def _requirement_refs(entity: dict, requirement_index: dict[str, dict]) -> list[dict]:
    raw = entity.get('requirement_ids')
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise PlanError('INVALID_PROVENANCE_LINK', 'requirement_ids must be an explicit array')
    if any(not _stable_id(rid) for rid in raw) or len(set(raw)) != len(raw):
        raise PlanError('INVALID_PROVENANCE_LINK', 'Requirement links must be unique stable ids')
    out = []
    for rid in raw:
        req = requirement_index.get(rid)
        if req is None:
            raise PlanError('INVALID_PROVENANCE_LINK', 'Canonical entity references an unknown requirement')
        ref = {
            'requirement_id': rid,
            'source': req['source'],
            # External source/document identity is preserved when supplied. It
            # is never fabricated from free text or from a standard registry.
            'source_id': req.get('source_id'),
        }
        if 'source_span' in req:
            ref['source_span'] = dict(req['source_span'])
        out.append(ref)
    return out


def _source_id(identity: dict) -> str:
    return 'plan_' + hashlib.sha256(canonical(identity).encode('utf-8')).hexdigest()


def provenance_map(revision: Revision) -> dict:
    """Return deterministic plan→requirement provenance without inference.

    Space instances are always listed so CAD/3D can retain a stable identity.
    Nested elements are listed whenever they carry a stable explicit canonical
    ``id``. Their requirement refs remain empty unless explicit ``requirement_ids``
    prove a link. Unidentified presentation-only nested elements are not promoted
    into engineering identities; a linked nested element without a stable id fails
    closed rather than receiving an invented identity. Duplicate explicit nested
    identities also fail closed; array position is never used to disambiguate them.
    """
    model = revision.model
    requirements, requirement_index = _requirements(revision)
    entries = []
    seen_element_identities = set()
    levels = model.get('levels')
    floors = model.get('floors')
    if not isinstance(levels, list) or not isinstance(floors, dict):
        raise PlanError('INVALID_PROVENANCE', 'Canonical level/floor identity is unavailable')
    for level in levels:
        if (not isinstance(level, dict) or type(level.get('index')) is not int
                or not _stable_id(level.get('template'))):
            raise PlanError('INVALID_PROVENANCE', 'Canonical level identity is malformed')
        template = level['template']
        floor = floors.get(template)
        rooms = floor.get('rooms') if isinstance(floor, dict) else None
        if not isinstance(rooms, list):
            raise PlanError('INVALID_PROVENANCE', 'Canonical level template has no rooms array')
        for room in rooms:
            if not isinstance(room, dict) or not _stable_id(room.get('id')):
                raise PlanError('INVALID_PROVENANCE', 'Canonical room identity is malformed')
            base = {'kind': 'space', 'level_index': level['index'],
                    'template': template, 'room_id': room['id']}
            entries.append({
                'source_id': _source_id(base),
                'source': base,
                'requirement_refs': _requirement_refs(room, requirement_index),
            })
            for collection in _LINKED_ELEMENT_COLLECTIONS:
                items = room.get(collection)
                if items is None:
                    continue
                if not isinstance(items, list):
                    raise PlanError('INVALID_PROVENANCE', 'Canonical nested element collection is malformed')
                for item in items:
                    if not isinstance(item, dict):
                        raise PlanError('INVALID_PROVENANCE', 'Canonical nested element is malformed')
                    refs = _requirement_refs(item, requirement_index)
                    item_id = item.get('id')
                    if not _stable_id(item_id):
                        if refs:
                            raise PlanError('AMBIGUOUS_PROVENANCE_TARGET',
                                            'Linked nested element requires a stable explicit id')
                        continue
                    identity = {'kind': 'element', 'level_index': level['index'],
                                'template': template, 'room_id': room['id'],
                                'collection': collection, 'element_id': item_id}
                    identity_key = canonical(identity)
                    if identity_key in seen_element_identities:
                        raise PlanError('AMBIGUOUS_PROVENANCE_TARGET',
                                        'Duplicate nested canonical element identity')
                    seen_element_identities.add(identity_key)
                    entries.append({'source_id': _source_id(identity), 'source': identity,
                                    'requirement_refs': refs})
    payload = {
        'schema': PROVENANCE_SCHEMA,
        'revision_id': revision.id,
        'model_hash': revision.model_hash,
        'requirements_hash': digest(requirements),
        'entries': entries,
    }
    payload['provenance_hash'] = digest(payload)
    return json.loads(canonical(payload))


def _admitted_model(revision):
    model = revision.model
    issues, _ = _geometry(model)
    # This projector is also the read-only 2D review surface. Warehouse drafts
    # may defer only unresolved floor/wall vertical values; horizontal geometry
    # still fails closed. Approved CAD remains protected by workspace.handoff().
    from warehouse_vertical_stage_gate import draft_geometry_admission
    admission = draft_geometry_admission(model, issues)
    if admission['blocking']:
        raise PlanError('INVALID_GEOMETRY', 'Resolve blocking geometry issues before 2D projection')
    return model


def _projection_sources(revision):
    provenance = provenance_map(revision)
    space_sources = {
        (e['source']['level_index'], e['source']['template'], e['source']['room_id']): e
        for e in provenance['entries'] if e['source']['kind'] == 'space'
    }
    return provenance, space_sources


def project(revision: Revision, level_index: int) -> dict:
    if type(level_index) is not int:
        raise PlanError('INVALID_LEVEL', 'An explicit integer level index is required')
    model = _admitted_model(revision)
    level = next((v for v in model['levels'] if v['index'] == level_index), None)
    if level is None:
        raise PlanError('LEVEL_NOT_FOUND', 'Requested level is absent')
    provenance, space_sources = _projection_sources(revision)
    return _project_level(revision, model, level, provenance, space_sources)


def review_projections(revision: Revision) -> list[dict]:
    """Project all floors of one immutable revision for its read-only packet.

    Geometry admission and provenance validate the *whole* revision, including
    every nested identity. Build them once here. Each floor in the packet only
    carries its own entries, in their original order. Single-sheet project()
    continues to carry the full source map for CAD and export consumers.
    """
    model = _admitted_model(revision)
    provenance, space_sources = _projection_sources(revision)
    by_level = {}
    for entry in provenance['entries']:
        by_level.setdefault(entry['source']['level_index'], []).append(entry)
    projections = []
    for level in model['levels']:
        view = _project_level(revision, model, level, provenance, space_sources)
        view['source_map'] = by_level.get(level['index'], [])
        projections.append(view)
    return projections


def _project_level(revision, model, level, provenance, space_sources):
    level_index = level['index']
    primitives = []
    for room in model['floors'][level['template']]['rooms']:
        key = (level_index, level['template'], room['id'])
        source_record = space_sources.get(key)
        if source_record is None:
            raise PlanError('PROVENANCE_MISMATCH', 'Projected space is missing its canonical provenance identity')
        x, z, w, d = room['rect']
        primitives.append({'source_id': source_record['source_id'],
            'source': source_record['source'],
            'requirement_refs': source_record['requirement_refs'],
            'rect_xz_m': list(room['rect']),
            # CAD Y points north; ACS Z increases south. Inverse is z=-y.
            'cad_polygon_xy_m': [[x, -z], [x + w, -z], [x + w, -(z + d)], [x, -(z + d)]],
            'label': _text(room.get('name') or room['id']),
            'space_rect_area_m2': w * d})
        if RS.has_shape(room):
            # Its outline with its bays and chamfers, as CAD (x, y, bulge): y = -z turns
            # every arc the other way, so its bulge changes sign (acs_room_shape.outline_loop).
            primitives[-1]['cad_path_xyb_m'] = [[px, -pz, -b] for px, pz, b in RS.outline_loop(room)]
    from acs_roof import roof_disclosure
    from acs_site_features import access_layout, is_industrial
    from acs_storey_names import own_name
    access = access_layout(model["site"]) if level_index == 0 else None
    # «الميزانين», «الملحق العلوي»: the page lists the storey as the sheet is titled.
    named = own_name(level, model['levels']) if level.get('kind') != 'roof' else None
    return {'scope': SCOPE, 'units': 'm', 'revision_id': revision.id,
            'model_hash': revision.model_hash, 'level_index': level_index,
            'level_kind': level.get('kind'), 'level_auto': level.get('auto') is True,
            **({'level_name': named} if named else {}),
            'roof_disclosure': roof_disclosure(model, level),
            'site': model['site'], 'primitives': primitives,
            **({'site_access': access} if access else {}),
            # The page paves an industrial building's yard, as the sheets do.
            **({'industrial': True} if level_index == 0 and is_industrial(model) else {}),
            'provenance_schema': provenance['schema'],
            'requirements_hash': provenance['requirements_hash'],
            'provenance_hash': provenance['provenance_hash'],
            'source_map': provenance['entries'],
            'not_projected': ['wall_thickness', 'doors', 'windows', 'structural_grid', 'MEP'],
            'construction_approved': False}


SVG_FONT = "'Noto Naskh Arabic','Noto Sans Arabic','DejaVu Sans','Segoe UI',Tahoma,Arial,sans-serif"


def is_approved(revision: Revision, approval) -> bool:
    """True only for an approval of this very revision: the workspace's ``Approval`` or the
    ``baseline`` its handoff returns (review 47). A Revision carries no approval of its own,
    so a sheet drawn without one, or with another revision's, is a draft and says so."""
    if approval is None:
        return False
    field = approval.get if isinstance(approval, dict) else (lambda name: getattr(approval, name, None))
    return (field('revision_id') == revision.id and field('content_hash') == revision.content_hash
            and field('model_hash') == revision.model_hash)


def _drafting(revision: Revision, level_index: int, p: dict):
    import acs_plan_drafting as D
    model = revision.model
    sheet = D.sheet_for(model)
    paper = D.Paper(sheet)
    draft = D.level_drafting(model, level_index, p['primitives'], p['source_map'])
    level = next(v for v in model['levels'] if v['index'] == level_index)
    # The sheet's Arabic title (round 5: the files' titles said «Level 0 floor plan»).
    title = D.level_title_ar(level, level_index, model['levels'])
    # Same sheet number as this level's page in the PDF set (A-101, A-102, ...).
    page = ([v['index'] for v in model['levels']].index(level_index) + 1, len(model['levels']))
    return D, sheet, paper, draft, title, page


def _is_rtl(text: str) -> bool:
    return any(0x0590 <= ord(ch) <= 0x08FF or 0xFB1D <= ord(ch) <= 0xFEFC for ch in text)


def _mm(value: float) -> str:
    out = ('%.3f' % value).rstrip('0').rstrip('.')
    return '0' if out in ('-0', '') else out


def _svg_d(loops, place, closed=True) -> str:
    """Path data of paths [[x, z, bulge]] placed on paper by ``place``: an arc
    as an SVG arc. Paper keeps the plan's turn (y grows as z), so the bulge's sign
    gives the sweep."""
    out = []
    for loop in loops:
        pts = [tuple(place(pt)) + ((pt[2] if len(pt) > 2 else 0.0),) for pt in loop]
        parts = ['M%s %s' % (_mm(pts[0][0]), _mm(pts[0][1]))]
        for i, (x1, y1, bulge) in enumerate(pts):
            if not closed and i == len(pts) - 1:
                break
            x2, y2, _ = pts[(i + 1) % len(pts)]
            if bulge:
                half = 2.0 * math.atan(abs(bulge))
                r = math.hypot(x2 - x1, y2 - y1) / (2.0 * math.sin(half))
                parts.append('A%s %s 0 %d %d %s %s' % (_mm(r), _mm(r), 1 if abs(bulge) > 1 else 0, 1 if bulge > 0 else 0,
                                                     _mm(x2), _mm(y2)))
            elif i < len(pts) - 1:
                parts.append('L%s %s' % (_mm(x2), _mm(y2)))
        out.append(''.join(parts) + ('Z' if closed else ''))
    return ''.join(out)


class _SvgPen:
    """Batches line work per layer into one path per layer (compact, CAD-like SVG)."""

    def __init__(self, parent, place):
        self.parent, self.place, self.paths = parent, place, {}

    def _d(self, layer):
        return self.paths.setdefault(layer, [])

    def line(self, layer, a, b):
        (x1, y1), (x2, y2) = self.place(a), self.place(b)
        self._d(layer).append('M%s %sL%s %s' % (_mm(x1), _mm(y1), _mm(x2), _mm(y2)))

    def loops(self, layer, loops):
        for loop in loops:
            pts = [self.place(pt) for pt in loop]
            self._d(layer).append('M' + 'L'.join('%s %s' % (_mm(x), _mm(y)) for x, y in pts) + 'Z')

    def path(self, layer, loops, closed=True):
        self._d(layer).append(_svg_d(loops, self.place, closed))

    def arc(self, layer, c, r, start, end, k):
        (cx, cy), (x1, y1), (x2, y2) = self.place(c), self.place(start), self.place(end)
        sweep = 1 if (x1 - cx) * (y2 - cy) - (y1 - cy) * (x2 - cx) > 0 else 0
        self._d(layer).append('M%s %sA%s %s 0 0 %d %s %s' % (_mm(x1), _mm(y1), _mm(r * k), _mm(r * k), sweep, _mm(x2), _mm(y2)))

    def flush(self):
        for layer, parts in self.paths.items():
            ET.SubElement(self.parent, 'path', {'class': layer, 'd': ''.join(parts)})
        self.paths = {}


def _svg_text(parent, op, place):
    x, y = place(op['at'])
    anchor = op['anchor']
    import acs_drafting_standards as STD
    attrs = {'x': _mm(x), 'y': _mm(y), 'font-size': _mm(STD.font_size_mm(op['size'])),
             'class': 'txt halo' if op.get('halo') else 'txt',
             'data-layer': op['layer']}
    if _is_rtl(op['text']):
        attrs['direction'] = 'rtl'
        anchor = {'start': 'end', 'end': 'start'}.get(anchor, anchor)
    attrs['text-anchor'] = anchor
    if op.get('rotate'):
        attrs['transform'] = 'rotate(%s %s %s)' % (_mm(-op['rotate']), _mm(x), _mm(y))
    ET.SubElement(parent, 'text', attrs).text = _text(op['text'])


def _sheet_layers(site):
    """Omit unused access layers, preserving older sheet styles and DXF handles."""
    import acs_drafting_standards as STD
    if not site:
        return STD.LAYERS
    access = site.get("access", {}) if isinstance(site, dict) else {}
    layers = dict(STD.LAYERS, **STD.SITE_LAYERS)
    if access.get("walls"):
        layers["A-SITE-WALL"] = STD.MEASURED_SITE_LAYERS["A-SITE-WALL"]
    if access.get("stalls"):
        layers["A-SITE-PARK"] = STD.MEASURED_SITE_LAYERS["A-SITE-PARK"]
    if any(f["kind"] == "area" for f in site.get("features") or []):
        layers["A-SITE-AREA"] = STD.MEASURED_SITE_LAYERS["A-SITE-AREA"]
    return layers


def _svg_style(site=None) -> str:
    """Layer styles; the site layers only when the sheet draws the site (else the same bytes)."""
    import acs_drafting_standards as STD
    rules = ['text{font-family:%s;fill:#111;stroke:none}' % SVG_FONT,
             '.halo{paint-order:stroke;stroke:#fff;stroke-width:0.6px;stroke-linejoin:round}',
             '.sheet{fill:#fff;stroke:none}', '.room-hit{fill:#fff;fill-opacity:0;stroke:none}']
    layers = _sheet_layers(site)
    for name, spec in layers.items():
        css = 'fill:none;stroke:%s;stroke-width:%s;stroke-linecap:round;stroke-linejoin:round' % (spec['svg'], spec['lw'])
        dash = STD.LINETYPE_MM[spec['lt']]
        if dash:
            css += ';stroke-dasharray:%s' % ' '.join(_mm(v if v else 0.2) for v in dash)
        rules.append('.%s{%s}' % (name, css))
    rules.append('.A-WALL-PATT{fill:%s;stroke:none}' % STD.LAYERS['A-WALL-PATT']['svg'])
    rules.append('.A-ANNO-TTLB.frame{stroke-width:0.7}')
    if site:
        rules += ['.%s.site-area{fill:%s}' % (name, spec['fill']) for name, spec in STD.SITE_LAYERS.items() if 'fill' in spec]
    return '\n'.join(rules)


def render_svg(revision: Revision, level_index: int, approval=None) -> dict:
    """Plan sheet SVG (1 user unit = 1 mm on paper) plus its drafting summary.

    The sheet says it is drawn from the approved model only when ``approval`` is this
    revision's approval (see :func:`is_approved`); any other sheet says it is a draft."""
    approved = is_approved(revision, approval)
    p = project(revision, level_index)
    D, sheet, paper, draft, title, page = _drafting(revision, level_index, p)
    pw, ph = sheet['paper_mm']
    root = ET.Element('svg', {'xmlns': 'http://www.w3.org/2000/svg',
        'width': '%smm' % _mm(pw), 'height': '%smm' % _mm(ph), 'viewBox': '0 0 %s %s' % (_mm(pw), _mm(ph)),
        'role': 'img', 'aria-labelledby': 'plan-title plan-description',
        'data-acs-drafting': D.SCHEMA, 'data-acs-drafting-hash': draft['drafting_hash'],
        'data-acs-scale': '1:%d' % sheet['scale'], 'data-acs-paper': sheet['paper']})
    # The tab title and the description a screen reader reads, in Arabic (round 5).
    ET.SubElement(root, 'title', {'id': 'plan-title'}).text = '%s · النسخة %d · ACS Cube' % (title, revision.number)
    ET.SubElement(root, 'desc', {'id': 'plan-description'}).text = _sheet_description(sheet, bool(draft.get('site')), approved)
    ET.SubElement(root, 'metadata').text = json.dumps({k2: v for k2, v in p.items() if k2 != 'primitives'}, ensure_ascii=False)
    ET.SubElement(root, 'style').text = _svg_style(site=draft.get('site'))
    _svg_sheet(root, revision, p, D, sheet, paper, draft, page, approved)
    return {'svg_text': ET.tostring(root, encoding='unicode'), 'drafting': D.summary(draft, sheet)}


def _sheet_description(sheet: dict, site: bool, approved: bool) -> str:
    # A draft's sheet says it is a draft: «من النموذج المعتمد» only for an approved revision (review 47).
    source, walls, ground = (('من النموذج المعتمد', 'بسماكتها المعتمدة', 'من الموقع المعتمد') if approved else
                             ('من مسودة لم تُعتمد بعد', 'بسماكتها في المسودة', 'من موقع المسودة'))
    return ('لوحة مخطط معماري مفاهيمي بمقياس 1:%d على ورق %s %s (وحدة SVG = 1 مم على الورق): '
            'الجدران %s والأبواب والنوافذ والدرج وسلاسل الأبعاد بالمتر ومساحة كل غرفة بالمتر المربع. '
            'اتجاه فتح الأبواب وجهة المفصلات افتراض رسم، ولا تُرسم شبكة المحاور الإنشائية ولا الأعمدة ولا التمديدات.'
            % (sheet['scale'], sheet['paper'], source, walls)
            + (' والموقع حول المبنى (المسابح والحدائق والأسطح الخارجية والأرضيات المرصوفة والبوابات) مرسوم %s.' % ground
               if site else '')
            + ' ليست للتنفيذ.')


def _svg_sheet(root, revision: Revision, p: dict, D, sheet: dict, paper, draft: dict, page, approved: bool) -> None:
    """One plan sheet (paper mm) drawn into ``root``: an <svg> or a set's <g>."""
    pw, ph = sheet['paper_mm']
    k = paper.k
    ET.SubElement(root, 'rect', {'class': 'sheet', 'x': '0', 'y': '0', 'width': _mm(pw), 'height': _mm(ph)})
    place_model = paper.to_paper

    def place_paper(pt):
        return pt[0], pt[1]

    x0, y0 = place_model((0.0, 0.0))
    ET.SubElement(root, 'rect', {'class': 'C-PROP', 'x': _mm(x0), 'y': _mm(y0),
                                 'width': _mm(p['site']['w'] * k), 'height': _mm(p['site']['d'] * k)})
    ops = D.plan_ops(draft, paper)
    pen = _SvgPen(root, place_model)
    if ops['site']:
        # The site outside the building, under everything else: one toned, outlined
        # area per pool, garden, deck or path, and gate markers on the plot line.
        site_group = ET.SubElement(root, 'g', {'class': 'site', 'data-acs-site': 'ground-floor'})
        gate_pen = _SvgPen(site_group, place_model)
        for op in ops['site']:
            if op['op'] == 'fill':
                g = ET.SubElement(site_group, 'g', {'data-site-feature': op['site_kind'], 'data-site-id': op['site_id']})
                ET.SubElement(g, 'title').text = _text(op['site_name'] or D.SITE_WORDS[op['site_kind']])
                path = ''.join('M' + 'L'.join('%s %s' % tuple(_mm(v) for v in place_model(pt)) for pt in loop) + 'Z'
                               for loop in op['loops'])
                ET.SubElement(g, 'path', {'class': op['layer'] + ' site-area', 'd': path, 'fill-rule': 'evenodd'})
            elif op['op'] == 'line':
                gate_pen.line(op['layer'], op['a'], op['b'])
        gate_pen.flush()
    for op in ops['areas']:
        pen.line(op['layer'], op['a'], op['b'])
    pen.flush()
    for op in ops['fills']:
        if op['op'] == 'path':          # a bay's or chamfer's walls: arcs as arcs
            path = _svg_d(op['loops'], place_model)
        else:
            path = ''.join('M' + 'L'.join('%s %s' % tuple(_mm(v) for v in place_model(pt)) for pt in loop) + 'Z'
                           for loop in op['loops'])
        ET.SubElement(root, 'path', {'class': op['layer'], 'd': path, 'fill-rule': 'evenodd'})
    for op in ops['lines']:
        if op['op'] == 'line':
            pen.line(op['layer'], op['a'], op['b'])
        elif op['op'] == 'loops':
            pen.loops(op['layer'], op['loops'])
        elif op['op'] == 'arc':
            pen.arc(op['layer'], op['c'], op['r'], op['from'], op['to'], k)
        elif op['op'] == 'path':
            pen.path(op['layer'], op['loops'], op.get('closed', True))
    pen.flush()
    dim_texts = []
    for op in ops['dims']:
        for part in D.expand_dim(op, paper):
            if part['op'] == 'line':
                pen.line(part['layer'], part['a'], part['b'])
            else:
                dim_texts.append(part)
    pen.flush()
    _svg_shapes(root, ops['symbols'], place_model, k)
    for op in dim_texts + ops['texts'] + ops['site_texts']:
        _svg_text(root, op, place_model)
    for op in ops['rooms']:
        x, z, w, d = op['rect']
        rx, ry = place_model((x, z))
        g = ET.SubElement(root, 'g', {'data-source-id': op['source_id'], 'data-room-number': op['number']})
        ET.SubElement(g, 'title').text = op['label']
        ET.SubElement(g, 'desc').text = _text(op['desc'])
        if op.get('path'):              # a room with bays or chamfers: its outline
            ET.SubElement(g, 'path', {'class': 'room-hit', 'd': _svg_d([op['path']], place_model)})
        else:
            ET.SubElement(g, 'rect', {'class': 'room-hit', 'x': _mm(rx), 'y': _mm(ry), 'width': _mm(w * k),
                                      'height': _mm(d * k)})
        for text in op['texts']:
            _svg_text(g, text, place_model)
    sheet_ops = D.sheet_ops(draft, sheet, paper, model=revision.model, page_number=page[0], page_count=page[1],
                            revision_id=revision.id, model_hash=revision.model_hash,
                            provenance_hash=p['provenance_hash'], schedule=True, approved=approved,
                            brief=revision.brief, crowded_dimensions=ops.get('crowded_dimensions', False),
                            version=D.version_line(revision.number, revision.created_at))
    pen = _SvgPen(root, place_paper)
    for op in sheet_ops:
        if op['op'] == 'line':
            pen.line(op['layer'], op['a'], op['b'])
    pen.flush()
    _svg_shapes(root, [op for op in sheet_ops if op['op'] in ('poly', 'circle')], place_paper, 1.0)
    for op in sheet_ops:
        if op['op'] == 'text':
            _svg_text(root, op, place_paper)


# ---------------------------------------------------------------------------
# All floors in one file (live QA 2026-11-29, E-4)
# ---------------------------------------------------------------------------
# The SVG and DXF exports covered only the floor on screen. The set draws every
# canonical level's own sheet (the same sheet as its single-floor file and its
# PDF page): the SVG stacks the sheets one under another, each in its own
# <g data-level-index>; the DXF lays them side by side in model space, each
# level's entities on its own prefixed layers (L0-A-WALL, L1-A-WALL, B1-...).
SET_GAP_MM = 20.0


def level_code(level_index: int) -> str:
    """CAD layer prefix of a level: L0, L1 ... above grade, B1, B2 ... below."""
    return ('L%d' % level_index) if level_index >= 0 else ('B%d' % -level_index)


def set_manifest(revision: Revision) -> tuple[list, dict]:
    """(per-level projections, the set's hash-bound manifest) for every canonical level."""
    projections = [project(revision, level['index']) for level in revision.model['levels']]
    first = projections[0]
    manifest = {'scope': SCOPE, 'units': 'm', 'revision_id': revision.id, 'model_hash': revision.model_hash,
                'provenance_schema': first['provenance_schema'], 'requirements_hash': first['requirements_hash'],
                'provenance_hash': first['provenance_hash'], 'site': first['site'],
                'level_indices': [p['level_index'] for p in projections],
                'levels': [{k2: v for k2, v in p.items() if k2 not in ('source_map', 'site')} for p in projections],
                'not_projected': first['not_projected'], 'construction_approved': False}
    return projections, manifest


def render_svg_set(revision: Revision, approval=None) -> dict:
    """Every level's plan sheet in one SVG, one sheet under another (``approval`` as render_svg's)."""
    approved = is_approved(revision, approval)
    projections, manifest = set_manifest(revision)
    sheets = []
    for p in projections:
        D, sheet, paper, draft, title, page = _drafting(revision, p['level_index'], p)
        sheets.append((p, D, sheet, paper, draft, title, page))
    D, sheet = sheets[0][1], sheets[0][2]
    pw, ph = sheet['paper_mm']
    total = len(sheets) * ph + (len(sheets) - 1) * SET_GAP_MM
    root = ET.Element('svg', {'xmlns': 'http://www.w3.org/2000/svg',
        'width': '%smm' % _mm(pw), 'height': '%smm' % _mm(total), 'viewBox': '0 0 %s %s' % (_mm(pw), _mm(total)),
        'role': 'img', 'aria-labelledby': 'plan-title plan-description',
        'data-acs-drafting': D.SCHEMA, 'data-acs-levels': ' '.join(str(i) for i in manifest['level_indices']),
        'data-acs-scale': '1:%d' % sheet['scale'], 'data-acs-paper': sheet['paper']})
    ET.SubElement(root, 'title', {'id': 'plan-title'}).text = 'مخططات كل الأدوار · النسخة %d · ACS Cube' % revision.number
    ET.SubElement(root, 'desc', {'id': 'plan-description'}).text = (
        'لوحات المخططات المعمارية المفاهيمية لهذه النسخة%s، وعددها %d، بمقياس 1:%d على ورق %s، لوحة تحت أخرى '
        '(وحدة SVG = 1 مم على الورق). كل لوحة هي لوحة دورها في ملفه المنفرد وصفحتها في ملف PDF: الجدران '
        '%s والأبواب والنوافذ والدرج والأبعاد بالمتر ومساحات الغرف بالمتر المربع. ليست للتنفيذ.'
        % ('' if approved else '، وهي مسودة لم تُعتمد بعد', len(sheets), sheet['scale'], sheet['paper'],
           'بسماكتها المعتمدة' if approved else 'بسماكتها في المسودة'))
    ET.SubElement(root, 'metadata').text = json.dumps(dict(manifest, levels=[
        {k2: v for k2, v in level.items() if k2 != 'primitives'} for level in manifest['levels']]), ensure_ascii=False)
    ET.SubElement(root, 'style').text = _svg_style(site=next((s[4]['site'] for s in sheets if s[4].get('site')), None))
    summaries = []
    for n, (p, D, sheet, paper, draft, title, page) in enumerate(sheets):
        group = ET.SubElement(root, 'g', {'class': 'acs-sheet', 'data-level-index': str(p['level_index']),
                                          'data-acs-drafting-hash': draft['drafting_hash'],
                                          'transform': 'translate(0 %s)' % _mm(n * (ph + SET_GAP_MM))})
        ET.SubElement(group, 'title').text = title
        _svg_sheet(group, revision, p, D, sheet, paper, draft, page, approved)
        summaries.append(dict(D.summary(draft, sheet), level_index=p['level_index']))
    return {'svg_text': ET.tostring(root, encoding='unicode'), 'manifest': manifest,
            'drafting': {'schema': D.SCHEMA, 'levels': summaries}}


def _svg_shapes(root, ops, place, k):
    for op in ops:
        if op['op'] == 'circle':
            cx, cy = place(op['c'])
            ET.SubElement(root, 'circle', {'class': op['layer'], 'cx': _mm(cx), 'cy': _mm(cy), 'r': _mm(op['r'] * k),
                                           'style': 'fill:#111' if op.get('fill') else 'fill:none'})
        elif op['op'] == 'poly':
            pts = ' '.join('%s,%s' % tuple(_mm(v) for v in place(pt)) for pt in op['pts'])
            cls = op['layer'] + (' frame' if op.get('weight') else '')
            ET.SubElement(root, 'polygon', {'class': cls, 'points': pts,
                                            'style': 'fill:#111' if op.get('fill') else 'fill:#fff' if op['layer'] == 'A-ANNO-SYMB' else 'fill:none'})


def to_svg(revision: Revision, level_index: int, approval=None) -> str:
    return render_svg(revision, level_index, approval)['svg_text']


def _dxf_setup(doc, sheet, site=False, prefixes=('',)):
    import acs_drafting_standards as STD
    scale = sheet['scale']
    factor = scale / 1000.0
    for name, pattern in STD.LINETYPE_MM.items():
        if pattern and name not in doc.linetypes:
            elements = [(v if i % 2 == 0 else -v) * factor for i, v in enumerate(pattern)]
            doc.linetypes.add(name, [sum(abs(v) for v in elements)] + elements,
                              description='ACS %s at 1:%d' % (name.lower(), scale))
    for prefix in prefixes:
        for name, spec in _sheet_layers(site).items():
            layer = doc.layers.add(prefix + name, color=spec['aci'],
                                   linetype=spec['lt'] if spec['lt'] != 'CONTINUOUS' else 'Continuous',
                                   lineweight=int(round(spec['lw'] * 100)))
            layer.description = spec['desc']
            if spec.get('plot') is False:
                layer.dxf.plot = 0
    doc.styles.add('ACS-ARABIC', font='arial.ttf')
    doc.dimstyles.add('ACS-ARCH', dxfattribs={
        'dimscale': float(scale), 'dimtxt': 0.0025, 'dimtsz': 0.0012, 'dimexe': 0.002, 'dimexo': 0.002,
        'dimdle': 0.0015, 'dimgap': 0.001, 'dimdec': 2, 'dimzin': 0, 'dimtad': 1, 'dimtih': 0, 'dimtoh': 0,
        'dimlunit': 2, 'dimdsep': ord('.'), 'dimtxsty': 'ACS-ARABIC', 'dimclrd': 0, 'dimclre': 0, 'dimclrt': 0})
    header = doc.header
    header['$INSUNITS'] = 6
    header['$MEASUREMENT'] = 1
    header['$LUNITS'] = 2
    header['$LUPREC'] = 3
    header['$LWDISPLAY'] = 1
    header['$LTSCALE'] = 1.0
    header['$DIMSCALE'] = float(scale)
    header['$TEXTSTYLE'] = 'ACS-ARABIC'
    header['$DIMSTYLE'] = 'ACS-ARCH'


def _dxf_entities(space, ops, to_cad, scale, prefix=''):
    from ezdxf.enums import TextEntityAlignment
    align = {'start': TextEntityAlignment.LEFT, 'middle': TextEntityAlignment.CENTER, 'end': TextEntityAlignment.RIGHT}
    for op in ops:
        attribs = {'layer': prefix + op['layer']}
        kind = op['op']
        made = []
        if kind == 'line':
            made.append(space.add_line(to_cad(op['a']), to_cad(op['b']), dxfattribs=attribs))
        elif kind == 'loops':
            for loop in op['loops']:
                pts = [to_cad(pt) for pt in loop]
                for a, b in zip(pts, pts[1:] + pts[:1]):
                    space.add_line(a, b, dxfattribs=attribs)
        elif kind == 'fill':
            if op.get('tone') is False:
                continue                       # an outline has no tone
            hatch = space.add_hatch(dxfattribs=attribs)
            hatch.set_solid_fill(color=256)
            for loop in op['loops']:
                hatch.paths.add_polyline_path([to_cad(pt) for pt in loop], is_closed=True)
        elif kind == 'path':
            # A bay's or chamfer's walls: polylines with bulges (an arc stays an arc). CAD's
            # y = -z turns every arc the other way, so each bulge changes sign.
            loops = [[tuple(to_cad(pt)) + (-(pt[2] if len(pt) > 2 else 0.0),) for pt in loop] for loop in op['loops']]
            if op.get('fill'):
                hatch = space.add_hatch(dxfattribs=attribs)
                hatch.set_solid_fill(color=256)
                for loop in loops:
                    hatch.paths.add_polyline_path(loop, is_closed=True)
            else:
                for loop in loops:
                    made.append(space.add_lwpolyline(loop, format='xyb', close=op.get('closed', True),
                                                     dxfattribs=attribs))
        elif kind == 'arc':
            c, a, b = to_cad(op['c']), to_cad(op['from']), to_cad(op['to'])
            start = math.degrees(math.atan2(a[1] - c[1], a[0] - c[0]))
            end = math.degrees(math.atan2(b[1] - c[1], b[0] - c[0]))
            if ((end - start + 540.0) % 360.0) - 180.0 < 0:
                start, end = end, start
            radius = math.hypot(a[0] - c[0], a[1] - c[1])
            made.append(space.add_arc(c, radius, start % 360.0, end % 360.0, dxfattribs=attribs))
        elif kind == 'circle':
            c = to_cad(op['c'])
            r = op['r'] * op.get('_k', 1.0)
            space.add_circle(c, r, dxfattribs=attribs)
            if op.get('fill'):
                hatch = space.add_hatch(dxfattribs=attribs)
                hatch.set_solid_fill(color=256)
                hatch.paths.add_edge_path().add_arc(c, r, 0, 360)
        elif kind == 'poly':
            pts = [to_cad(pt) for pt in op['pts']]
            if op.get('fill'):
                hatch = space.add_hatch(dxfattribs=attribs)
                hatch.set_solid_fill(color=256)
                hatch.paths.add_polyline_path(pts, is_closed=True)
            for a, b in zip(pts, pts[1:] + pts[:1]):
                space.add_line(a, b, dxfattribs=attribs)
        elif kind == 'text':
            # The DXF sets no text direction: its text is written without the sheet's
            # direction marks (round 5, acs_plan_drafting.room_area_label).
            import acs_plan_drafting as D
            text = space.add_text(D.plain_text(op['text']).replace('\n', ' ').replace('\r', ' '), height=op['size'] * scale / 1000.0,
                                  rotation=op.get('rotate') or 0.0, dxfattribs=dict(attribs, style='ACS-ARABIC'))
            text.set_placement(to_cad(op['at']), align=align[op['anchor']])
        for entity in made:
            ids = op.get('source_ids') or []
            if ids:
                entity.set_xdata('ACS_PLAN', [(1000, source_id) for source_id in ids[:8]])


def _dxf_sheet(space, revision: Revision, p: dict, D, sheet: dict, paper, draft: dict, page, approved: bool,
               dx: float = 0.0, prefix: str = '') -> tuple:
    """One level's sheet into the model space, shifted ``dx`` metres east, on ``prefix`` layers."""
    scale = sheet['scale']

    def model_to_cad(pt):
        return (pt[0] + dx, -pt[1])

    def paper_to_cad(pt):
        return model_to_cad(paper.to_model(pt))

    # Canonical space boundaries first, in projection order, with provenance XDATA.
    for item in p['primitives']:
        if item.get('cad_path_xyb_m'):          # a room with bays or chamfers: its outline, arcs as bulges
            entity = space.add_lwpolyline([(x + dx, y, b) for x, y, b in item['cad_path_xyb_m']], format='xyb',
                                          close=True, dxfattribs={'layer': prefix + 'A-AREA'})
        else:
            entity = space.add_lwpolyline([(x + dx, y) for x, y in item['cad_polygon_xy_m']], close=True,
                                          dxfattribs={'layer': prefix + 'A-AREA'})
        entity.set_xdata('ACS_PLAN', [(1000, item['source_id']), (1000, p['revision_id']),
                                     (1000, p['model_hash']), (1000, p['requirements_hash'])])
    site = p['site']
    corners = [(0.0, 0.0), (site['w'], 0.0), (site['w'], site['d']), (0.0, site['d'])]
    for a, b in zip(corners, corners[1:] + corners[:1]):
        space.add_line(model_to_cad(a), model_to_cad(b), dxfattribs={'layer': prefix + 'C-PROP'})
    ops = D.plan_ops(draft, paper)
    # The site outside the building (A-SITE-* layers): solid tone, outline, gate markers.
    _dxf_entities(space, ops['site'], model_to_cad, scale, prefix)
    for phase in ('areas', 'fills', 'lines'):
        _dxf_entities(space, ops[phase], model_to_cad, scale, prefix)
    for op in ops['symbols']:
        _dxf_entities(space, [op], model_to_cad, scale, prefix)
    _dxf_entities(space, ops['texts'] + ops['site_texts'], model_to_cad, scale, prefix)
    for op in ops['rooms']:
        _dxf_entities(space, op['texts'], model_to_cad, scale, prefix)
    for op in ops['dims']:
        a, b = op['a'], op['b']
        if op['axis'] == 'x':
            p1, p2, base, angle = (a + dx, -op['face']), (b + dx, -op['face']), (a + dx, -op['line']), 0
        else:
            p1, p2, base, angle = (op['face'] + dx, -a), (op['face'] + dx, -b), (op['line'] + dx, -a), 90
        space.add_linear_dim(base=base, p1=p1, p2=p2, angle=angle, dimstyle='ACS-ARCH',
                             dxfattribs={'layer': prefix + 'A-ANNO-DIMS'}).render()
    sheet_ops = D.sheet_ops(draft, sheet, paper, model=revision.model, page_number=page[0], page_count=page[1],
                            revision_id=revision.id, model_hash=revision.model_hash,
                            provenance_hash=p['provenance_hash'], schedule=False, approved=approved,
                            brief=revision.brief, crowded_dimensions=ops.get('crowded_dimensions', False),
                            version=D.version_line(revision.number, revision.created_at))
    for op in sheet_ops:
        if op['op'] == 'circle':
            op = dict(op, _k=1.0 / paper.k)
        _dxf_entities(space, [op], paper_to_cad, scale, prefix)
    return paper_to_cad((0.0, sheet['paper_mm'][1])), paper_to_cad((sheet['paper_mm'][0], 0.0))


def _dxf_text(doc) -> str:
    if doc.audit().has_errors:
        raise PlanError('CAD_EXPORT_INVALID', 'DXF audit failed; no file returned')
    output = io.StringIO()
    doc.write(output)
    return output.getvalue()


def _ezdxf():
    try:
        import ezdxf
    except ImportError as exc:
        raise PlanError('CAD_DEPENDENCY_UNAVAILABLE', 'DXF export needs optional ezdxf') from exc
    return ezdxf


def to_dxf(revision: Revision, level_index: int, approval=None) -> dict:
    """One level's sheet as DXF; its title block says draft unless ``approval`` is this
    revision's (see :func:`is_approved`)."""
    approved = is_approved(revision, approval)
    p = project(revision, level_index)
    ezdxf = _ezdxf()
    D, sheet, paper, draft, _title, page = _drafting(revision, level_index, p)
    doc = ezdxf.new('R2010', units=6)
    _dxf_setup(doc, sheet, site=draft.get('site'))
    doc.appids.new('ACS_PLAN')
    space = doc.modelspace()
    low, high = _dxf_sheet(space, revision, p, D, sheet, paper, draft, page, approved)
    from ezdxf import zoom
    # Open on the whole sheet (CAD viewers start from the active viewport).
    zoom.window(space, low, high)
    return {'dxf_text': _dxf_text(doc), 'manifest': p, 'drafting': D.summary(draft, sheet),
            'native_dwg': False, 'autocad_verified': False}


def to_dxf_set(revision: Revision, approval=None) -> dict:
    """Every level's sheet in one DXF: side by side, each on its own L0-/L1-/B1- layers
    (``approval`` as to_dxf's)."""
    approved = is_approved(revision, approval)
    projections, manifest = set_manifest(revision)
    ezdxf = _ezdxf()
    sheets = []
    for p in projections:
        sheets.append((p,) + _drafting(revision, p['level_index'], p))
    _, D, sheet, paper = sheets[0][:4]
    doc = ezdxf.new('R2010', units=6)
    _dxf_setup(doc, sheet, site=next((s[4]['site'] for s in sheets if s[4].get('site')), None),
               prefixes=[level_code(p['level_index']) + '-' for p in projections])
    doc.appids.new('ACS_PLAN')
    space = doc.modelspace()
    step = (sheet['paper_mm'][0] + SET_GAP_MM) / paper.k   # one sheet width plus a gap, in model metres
    corners = []
    summaries = []
    for n, (p, D, sheet, paper, draft, _title, page) in enumerate(sheets):
        corners += _dxf_sheet(space, revision, p, D, sheet, paper, draft, page, approved,
                              dx=n * step, prefix=level_code(p['level_index']) + '-')
        summaries.append(dict(D.summary(draft, sheet), level_index=p['level_index'],
                              layer_prefix=level_code(p['level_index']) + '-'))
    from ezdxf import zoom
    zoom.window(space, (min(c[0] for c in corners), min(c[1] for c in corners)),
                (max(c[0] for c in corners), max(c[1] for c in corners)))
    return {'dxf_text': _dxf_text(doc), 'manifest': manifest, 'drafting': {'schema': D.SCHEMA, 'levels': summaries},
            'native_dwg': False, 'autocad_verified': False}
