"""Offline read-only view packets derived from the existing canonical workspace.

This does not approve a plan, authenticate an actor, generate a model, or create
production routes. An exported hash detects corruption, not a forged issuer.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from acs_plan_review import PlanError
from acs_geometry_contract import plan_north_deg
from acs_plan_projection import project
from acs_plan_scorecard import measure_plan

FILE_SCHEMA = 'acs.plan-review-file/1.0'
VIEW_SCHEMA = 'acs.plan-review-view/1.0'
# The browser's own limits (public/app/core/plan-review-packet.mjs): a packet
# it would refuse is refused here, before a revision is saved that the owner
# could not open.
MAX_PAYLOAD_BYTES = 4 * 1024 * 1024
MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_PRIMITIVES = 10000


def _level_rows(projection):
    """The projection with the provenance rows of its own level only.

    Each projection of acs_plan_projection.project carries the whole building's
    source map, so a packet grew with levels x rooms: a six-storey hospital of
    1,080 rooms passed 4 MB though its model was 0.5 MB. The browser checks each
    primitive against its own level's rows and gathers element targets across
    projections, so the union is the whole map, once. A one-level projection is
    unchanged."""
    level = projection['level_index']
    return dict(projection, source_map=[e for e in projection['source_map']
                                        if (e.get('source') or {}).get('level_index') == level])
REQUIREMENT_FIELDS = ('id', 'source', 'source_id', 'source_span', 'metric',
                      'expected', 'by_use', 'role', 'edge', 'kind', 'room', 'template', 'confirmed')


def _held_rows(rev):
    """The revision's requirement rows as its review holds them: a row read from
    the brief is the brief as read now (acs_brief_check.current_rows), as the
    review's own findings and the workspace view (acs_workspace_service.view) hold
    them. The owner's warehouse (2026-12-06) stored «طلبتَ 2» for «ورصيفان للاستلام
    ورصيفان للشحن»; its review found four docks met, and this packet still listed 2.
    Nothing stored changes."""
    import acs_brief_check
    return acs_brief_check.current_rows(json.loads(rev.requirements_json), rev.brief)


def _refs_now(projections, rows):
    """Projections whose requirement references carry the provenance of ``rows``
    (the browser checks each reference against its packet row: plan-review-packet.mjs).
    A row read again has new words of the brief; a reference to a row no longer
    held is dropped."""
    held = {r.get('id'): r for r in rows if isinstance(r, dict)}

    def now(refs):
        out = []
        for ref in refs:
            row = held.get(ref.get('requirement_id'))
            if row is None:
                continue
            ref = {'requirement_id': ref['requirement_id'], 'source': row.get('source'),
                   'source_id': row.get('source_id')}
            if 'source_span' in row:
                ref['source_span'] = dict(row['source_span'])
            out.append(ref)
        return out

    out = []
    for projection in projections:
        changed = dict(projection)
        changed['source_map'] = [dict(e, requirement_refs=now(e.get('requirement_refs') or []))
                                 for e in projection['source_map']]
        changed['primitives'] = [dict(p, requirement_refs=now(p.get('requirement_refs') or []))
                                 if 'requirement_refs' in p else p for p in projection['primitives']]
        out.append(changed)
    return out


def _json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(',', ':'), allow_nan=False)


# Live 2026-12-07: the review listed the six flats' entrances as «مدخل المبنى: 51.8».
# A flat's own entrance (role entrance or foyer, in a building of several flats) is
# counted under its own use, which the owner reads as «مدخل الشقة».
FLAT_ENTRANCE = 'flat_entrance'
FLAT_ENTRANCE_ROLES = ('entrance', 'foyer')


def _flat_rooms(model):
    """{(template, room id)} of the rooms that belong to a flat, when the building has
    several flats (a villa's rooms are its own, whatever they carry)."""
    floors = model.get('floors') if isinstance(model.get('floors'), dict) else {}
    rows = [(template, room) for template, floor in floors.items() if isinstance(floor, dict)
            for room in floor.get('rooms') or [] if isinstance(room, dict)
            and isinstance(room.get('unit_id'), str) and room['unit_id'].strip()]
    if len({room['unit_id'].strip() for _, room in rows}) < 2:
        return set()
    return {(template, room.get('id')) for template, room in rows}


def _storey_facts(model, projections):
    """Each storey's areas and the stairs between storeys, from the drafting that
    draws the delivered sheets (acs_plan_drafting.level_drafting), so the review
    states the plans' own numbers (launch test L3-7: the villa's review gave no
    built-up area and called its drawn stair missing).

    The gross area runs to the outer faces of the walls; the net areas are clear
    room areas between wall faces. A stair link is one the sheets draw: a stair
    room's flights (from drafting standards when the design gave no sizes) or a
    declared U-stair object. None when a level cannot be drafted: the review
    then shows only the scorecard, as before."""
    import acs_plan_drafting
    import acs_stairs
    storeys, links, seen = [], [], set()
    try:
        flats = _flat_rooms(model)
        for projection in projections:
            sheet = acs_plan_drafting.level_drafting(
                model, projection['level_index'], projection['primitives'], projection['source_map'])
            sources = {p.get('source_id'): p.get('source') or {} for p in projection['primitives']}
            by_role, counts = {}, {}
            for tag in sheet['tags']:
                role, area = tag.get('role'), tag.get('net_area_m2')
                source = sources.get(tag.get('source_id')) or {}
                if role in FLAT_ENTRANCE_ROLES and (source.get('template'), source.get('room_id')) in flats:
                    role = FLAT_ENTRANCE
                if role and isinstance(area, (int, float)):
                    by_role[role] = round(by_role.get(role, 0.0) + area, 3)
                    counts[role] = counts.get(role, 0) + 1
            storeys.append({'level_index': projection['level_index'], 'level_kind': sheet.get('level_kind'),
                            'gross_area_outer_faces_m2': sheet['gross_area_outer_faces_m2'],
                            'net_area_total_m2': sheet['net_area_total_m2'],
                            'net_area_by_role_m2': by_role, 'space_count_by_role': counts})
            for stair in sheet['stairs']:
                above = (stair.get('connects') or {}).get('above')
                key = (projection['level_index'], above, stair.get('room_id'))
                if stair.get('basis') != 'STAIR_ROOM' or above is None or key in seen:
                    continue
                seen.add(key)
                links.append({'from_level_index': projection['level_index'], 'to_level_index': above,
                              'room_id': stair.get('room_id'), 'core_id': stair.get('core_id'),
                              'risers': stair['risers_total'], 'riser_m': stair['riser_m'],
                              'tread_m': stair['tread_m'], 'flight_width_m': stair['flight_width_m'],
                              'from_drafting_standards': bool(stair['drafting_defaults']),
                              'fitted': bool(stair['fitted'])})
        for link in acs_stairs.stair_connections(model) if acs_stairs.has_u_stairs(model) else []:
            key = (link['source_level_index'], link['target_level_index'], link['room_id'])
            if key in seen:
                continue
            seen.add(key)
            stair, obj = link['object']['stair'], link['object']
            risers = 2 * int(stair['risers_per_flight'])
            links.append({'from_level_index': link['source_level_index'],
                          'to_level_index': link['target_level_index'],
                          'room_id': link['room_id'], 'core_id': link['core_id'], 'risers': risers,
                          'riser_m': round((stair['target_elevation_m'] - stair['source_elevation_m']) / risers, 4),
                          'tread_m': stair['tread_m'], 'flight_width_m': stair['flight_width_m'],
                          'from_drafting_standards': (obj.get('stair_provenance') or {}).get('source') == 'system_default',
                          'fitted': False})
    except (PlanError, ValueError, KeyError, TypeError, ZeroDivisionError):
        return None
    return storeys, links


def build_review_packet(workspace, revision_id: str) -> dict:
    """Project an exact revision; never use an unbound current-model variable.

    Only presentation metadata is exported. The canonical Building stays in the
    workspace, and raw brief/evidence/notes/actor names are not copied here.
    """
    rev = workspace.get(revision_id)
    receipt = getattr(rev, 'bound_content_hash', rev.content_hash)
    report = workspace.review(revision_id)
    if (report.get('revision_id') != rev.id or report.get('model_hash') != rev.model_hash
            or report.get('content_hash') != rev.content_hash):
        raise PlanError('REVIEW_REVISION_CHANGED', 'Review does not match the selected revision')
    projections = [_level_rows(project(rev, level['index'])) for level in rev.model['levels']]
    stored, rows = json.loads(rev.requirements_json), _held_rows(rev)
    if rows != stored:
        projections = _refs_now(projections, rows)
    if sum(len(p['primitives']) for p in projections) > MAX_PRIMITIVES:
        raise PlanError('REVIEW_VIEW_LIMIT', 'View packet exceeds its presentation budget')
    manifest = getattr(rev, 'semantic_lock_manifest', None)
    selectors = [] if manifest is None else [r['selector'] for r in manifest['locks']]
    payload = {
        'schema': VIEW_SCHEMA, 'read_only': True,
        'revision': {'id': rev.id, 'version': rev.number,
                     'model_hash': rev.model_hash, 'content_hash': rev.content_hash},
        'review': {
            'revision_id': rev.id, 'model_hash': rev.model_hash,
            'content_hash': rev.content_hash, 'scopes': report['scopes'],
            'issues': [{k: item[k] for k in ('code', 'severity', 'requirement_id') if k in item}
                       for item in report['issues']],
            # Deliberately no can_approve, approval state, or authority token.
        },
        'scorecard': measure_plan(rev.model),
        'requirements': [{k: r[k] for k in REQUIREMENT_FIELDS if k in r} for r in rows],
        'locks': {'rooms': [list(r) for r in rev.locked_rooms], 'semantic': selectors},
        'projections': projections,
        # Round 5: the sheets' north arrow, degrees clockwise from the top of the plan
        # (acs_geometry_contract.plan_north_deg; 0 when the owner stated none), for the
        # marker the 3D views from above show beside the plan.
        'plan_north_deg': plan_north_deg(rev.model) or 0,
    }
    facts = _storey_facts(rev.model, projections)
    if facts is not None:
        payload['storeys'], payload['stair_links'] = facts
    vertical = (report.get('coverage') or {}).get('vertical_circulation') or {}
    geometry = vertical.get('geometry')
    if geometry in ('PRESENT', 'MISSING', 'NOT_APPLICABLE', 'NOT_VERIFIED'):
        # The reader needs the reported geometry status, never assessor notes or
        # the private fault records. Alignment and traversal have separate scopes.
        payload['review']['coverage'] = {'vertical_circulation': {
            'geometry': geometry, 'physical_traversal': 'NOT_VERIFIED'}}
    now = workspace.get(revision_id)
    if getattr(now, 'bound_content_hash', now.content_hash) != receipt:
        raise PlanError('REVIEW_REVISION_CHANGED', 'Selected revision changed during projection')
    raw = _json(payload)
    if len(raw.encode('utf-8')) > MAX_PAYLOAD_BYTES:
        raise PlanError('REVIEW_VIEW_LIMIT', 'View packet exceeds its presentation budget')
    packet = {'schema': FILE_SCHEMA, 'payload_json': raw,
              'payload_sha256': hashlib.sha256(raw.encode('utf-8')).hexdigest()}
    if len(_json(packet).encode('utf-8')) > MAX_FILE_BYTES:
        raise PlanError('REVIEW_VIEW_LIMIT', 'Encoded view packet is too large')
    return packet


def write_review_packet(workspace, revision_id: str, destination: Path) -> None:
    packet = build_review_packet(workspace, revision_id)
    # Never silently replace a previously exported review file.
    with Path(destination).open('x', encoding='utf-8') as stream:
        stream.write(_json(packet))


def main(argv=None):
    parser = argparse.ArgumentParser(description='Export a draft ACS 2D review packet; never approve or generate.')
    parser.add_argument('input', type=Path, help='JSON with building, brief and requirements')
    parser.add_argument('output', type=Path, help='New .acs-review.json file')
    args = parser.parse_args(argv)
    from acs_plan_review import MAX_BYTES
    from acs_plan_lock_binding import PlanLockWorkspace
    from acs_plan_bridge import existing_geometry_verifier
    with args.input.open('rb') as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise PlanError('INPUT_LIMIT', 'Input exceeds the canonical input ceiling')
    data = json.loads(raw)
    ws = PlanLockWorkspace(verifier=existing_geometry_verifier)
    rev = ws.propose(data['building'], brief=data['brief'], requirements=data['requirements'],
                     expected_head=None, note='Explicit offline draft review export')
    write_review_packet(ws, rev.id, args.output)
    print('Read-only draft packet exported. No approval, generation, upload or cloud save occurred.')


if __name__ == '__main__':
    main()
