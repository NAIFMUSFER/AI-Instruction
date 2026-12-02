"""Opt-in adapters. Not registered on production routes in this foundation PR.

The hosting API must use its existing quota/body guards and isolated job runner.
No paid call may run on the request event loop. In particular, these functions
must NOT be called automatically merely because this module is imported.
"""
from __future__ import annotations
import json
import re
from acs_plan_review import PlanError, PlanWorkspace, canonical, _number, vertical_geometry_coverage


# These top-level Building fields describe facts/authority that ACS derives or
# records outside the model-proposal provider. A provider may preserve an
# already-present legacy value byte-for-byte, but it must never introduce,
# delete, or alter one while proposing geometry. Review/scorecard code remains
# the authority for measured metrics; approval/baseline authority remains in the
# authenticated canonical workspace.
_SERVER_DERIVED_BUILDING_FIELDS = frozenset({
    'scorecard', 'metrics', 'validation', 'review',
    'regulatory_compliance', 'structural_safety',
    'construction_approved', 'engineer_approved',
    'approval', 'approval_receipt', 'baseline', 'authority',
})


CHAT_UNCHANGED_CODE = 'CHAT_EDIT_NO_CHANGE'
_REASON_MAX_CHARS = 200


# A plan id the model wrote in its reply (live QA 2026-11-30: «residential_2_landing»
# in the owner's message): ASCII words joined by underscores.
_PLAN_ID = re.compile(r'(?<![A-Za-z0-9_])[A-Za-z][A-Za-z0-9]*(?:_[A-Za-z0-9]+)+(?![A-Za-z0-9_])')


# Live QA 2026-11-30 (A4-2): the designer's assumptions name elements and keys
# of the plan, not only rooms («وأُزيحت نقاط الإضاءة وlabel_at وcross_aisle»,
# «l0_cold_store/d_ante»، «z=30.0»). An element reads as its kind (of its room),
# a designer key as what it is, a coordinate in words; the page's ownerText
# (public/app/ui/connected-workspace.mjs) reads them with the same words.
ELEMENT_WORDS = {'doors': 'باب', 'windows': 'نافذة', 'docks': 'رصيف', 'lanes': 'ممر', 'racks': 'رفوف',
                 'stations': 'محطة عمل', 'furniture': 'قطعة أثاث', 'points': 'نقطة', 'objects': 'عنصر'}
ID_WORDS = {'label_at': 'موضع اسم الفراغ', 'cross_aisle': 'الممر العرضي', 'main_aisle': 'الممر الرئيسي',
            'side_aisle': 'الممر الجانبي', 'fire_lane': 'ممر الإطفاء', 'site_works': 'أعمال الموقع',
            'light_points': 'نقاط الإضاءة', 'floor_level': 'منسوب الأرضية', 'wall_h': 'ارتفاع الجدار',
            'floor_height': 'ارتفاع الدور'}
ID_KINDS = ((re.compile(r'^(?:st|stair|stairs|steps?|ramp)(?:_|\d|$)'), 'درج'),
            (re.compile(r'^(?:d|door)(?:_|\d|$)'), 'باب'), (re.compile(r'^(?:w|win|window)(?:_|\d|$)'), 'نافذة'),
            (re.compile(r'^(?:lt|light|lights|lamp)(?:_|\d|$)'), 'نقطة إضاءة'),
            (re.compile(r'^(?:dk|dock)(?:_|\d|$)'), 'رصيف'), (re.compile(r'^(?:rk|rack)(?:_|\d|$)'), 'رفوف'),
            (re.compile(r'^(?:ln|lane|aisle)(?:_|\d|$)'), 'ممر'), (re.compile(r'^(?:x|exit)(?:_|\d|$)'), 'مخرج'),
            (re.compile(r'^(?:conn|link|connection)(?:_|\d|$)'), 'اتصال'))
_PLAN_PATH = re.compile(r'(?<![A-Za-z0-9_/])([A-Za-z][A-Za-z0-9_-]*)/([A-Za-z][A-Za-z0-9_-]*)(?![A-Za-z0-9_/])')
_PLAN_PAIR = re.compile(r'(?<![A-Za-z0-9_-])([a-z][a-z0-9_]*)-([a-z][a-z0-9_]*)(?![A-Za-z0-9_-])')
_COORD_ASIDE = re.compile(r'\s*\([^()]*(?<![A-Za-z])[xyz]\s*=\s*[-+]?\d+(?:\.\d+)?[^()]*\)')
_COORD = re.compile(r'(?<![A-Za-z])([xyz])\s*=\s*([-+]?\d+(?:\.\d+)?)')
_AXIS_WORDS = {'x': 'من الطرف الغربي للمخطط', 'z': 'من الطرف الشمالي للمخطط', 'y': 'فوق الأرضية'}


def _kind_word(element_id: str, elements: dict) -> str | None:
    if element_id in ID_WORDS:
        return ID_WORDS[element_id]
    if element_id in elements:
        return ELEMENT_WORDS.get(elements[element_id][0], 'عنصر')
    return next((word for pattern, word in ID_KINDS if pattern.match(element_id)), None)


def owner_words(text: str, model: dict | None = None) -> str:
    """``text`` without the plan's raw ids: a room's id becomes its name when the
    text does not already say it, an element's or a designer key's id what it is
    (a door, a lane, the label's position…), any other id is left out; a
    coordinate («z=30.0») reads in metres, or goes with the aside that states it."""
    names, elements = {}, {}
    floors = model.get('floors') if isinstance(model, dict) and isinstance(model.get('floors'), dict) else {}
    for floor in floors.values():
        for room in (floor.get('rooms') if isinstance(floor, dict) else None) or []:
            if not isinstance(room, dict) or not isinstance(room.get('id'), str):
                continue
            if isinstance(room.get('name'), str) and room['name'].strip():
                names[room['id']] = room['name'].strip()
            for collection in ELEMENT_WORDS:
                for item in room.get(collection) if isinstance(room.get(collection), list) else []:
                    if isinstance(item, dict) and isinstance(item.get('id'), str):
                        elements.setdefault(item['id'], (collection, room['id']))

    def room_id(value):   # the room's id, or its id without the level prefix («cold_store»)
        if value in names:
            return value
        ends = [r for r in names if r.endswith('_' + value)]
        return ends[0] if len(ends) == 1 else None

    def room_word(value):
        found = room_id(value)
        return '«' + names[found] + '»' if found else None

    def pair(match):
        a, b = room_word(match.group(1)), room_word(match.group(2))
        return a + ' و' + b if a and b else match.group(0)

    def path(match):
        outer, inner = match.group(1), match.group(2)
        if not (re.search(r'[\d_]', outer + inner) or outer in names or inner in elements):
            return match.group(0)
        element = elements.get(inner)
        if room_id(outer) and element and element[1] == room_id(outer):
            return ELEMENT_WORDS.get(element[0], 'عنصر') + ' ' + room_word(outer)
        words = [w for w in (_kind_word(inner, elements) or room_word(inner),
                             room_word(outer) or _kind_word(outer, elements)) if w]
        return ' '.join(words)

    def named(match):
        found = room_id(match.group(0))
        name = names.get(found) if found else None
        if name:
            return '«' + name + '»' if name not in text else ''
        word = _kind_word(match.group(0), elements)
        return word if word and not match.string[:match.start()].rstrip().endswith(word) else ''
    out = _PLAN_PATH.sub(path, text)
    out = _PLAN_PAIR.sub(pair, out)
    out = _COORD_ASIDE.sub('', out)
    out = _COORD.sub(lambda m: '%s م %s' % (('%.2f' % float(m.group(2))).rstrip('0').rstrip('.'),
                                           _AXIS_WORDS[m.group(1)]), out)
    out = _PLAN_ID.sub(named, out)
    out = re.sub(r'(«|\()\s*(»|\))', '', out)
    out = re.sub(r'\s+([،؛:.!?»)])', r'\1', out)
    out = re.sub(r'[،؛:]+([.!?]|$)', r'\1', out)
    return re.sub(r'\s{2,}', ' ', out).strip(' ،؛:')


def chat_unchanged_message(reason: str | None = None) -> str:
    """Owner text for a chat edit whose reply left the plan as it was."""
    text = ('لم يتغيّر المخطط: أعاد الذكاء الاصطناعي المخطط نفسه دون أي تعديل في الغرف أو الأبواب '
            'أو النوافذ، فلم نحسب طلبك منفّذًا.')
    reason = owner_words(reason) if reason else None
    if reason:
        text += ' وذكر في رده: «' + reason + '».'
    return text


class ChatEditUnchanged(PlanError):
    """A chat edit whose provider reply is the base plan: no version, no success.

    Live QA 2026-11-29 (R-1): two paid edits reported «تم حفظ المخطط سحابيًا»
    while the plan and its review notes stayed exactly the same."""

    def __init__(self, reason: str | None = None):
        PlanError.__init__(self, CHAT_UNCHANGED_CODE, chat_unchanged_message(reason))
        self.reason = reason

    def checkpoint(self) -> dict | None:
        return {'kind': 'chat_unchanged', 'reason': self.reason} if self.reason else None


def _plan_body(model: dict) -> dict:
    """The plan without what an edit reply restates: meta (assumptions, issue
    counts, carried server blocks) and opening identity bookkeeping."""
    body = json.loads(canonical({k: v for k, v in model.items() if k not in ('meta', '_opening_identity')}))
    floors = body.get('floors') if isinstance(body.get('floors'), dict) else {}
    for floor in floors.values():
        rooms = floor.get('rooms') if isinstance(floor, dict) else None
        for room in rooms if isinstance(rooms, list) else []:
            for kind in ('doors', 'windows'):
                openings = room.get(kind) if isinstance(room, dict) else None
                for opening in openings if isinstance(openings, list) else []:
                    if isinstance(opening, dict):
                        opening.pop('id', None)
    return body


def _new_assumptions(before: dict, candidate: dict) -> str | None:
    """Lines the reply added to meta.assumptions: the model's own explanation."""
    def lines(model):
        meta = model.get('meta') if isinstance(model.get('meta'), dict) else {}
        values = meta.get('assumptions') if isinstance(meta.get('assumptions'), list) else []
        return [v.strip() for v in values if isinstance(v, str) and v.strip()]
    known = set(lines(before))
    added = [v for v in lines(candidate) if v not in known]
    text = owner_words('؛ '.join(dict.fromkeys(added)), before)
    if not text:
        return None
    return text if len(text) <= _REASON_MAX_CHARS else text[:_REASON_MAX_CHARS - 1].rstrip() + '…'


def reject_unchanged_chat_candidate(before: dict, candidate: dict) -> None:
    """Raise ChatEditUnchanged when the admitted candidate is the base plan."""
    a, b = _plan_body(before), _plan_body(candidate)
    # acs_understand.validate() fills these when the base lacked them.
    for key, default in (('floor_height', 3.2), ('wall_h', 3.0), ('wall_t', 0.15)):
        if key not in a and b.get(key) == default:
            b.pop(key, None)
    if canonical(a) == canonical(b):
        raise ChatEditUnchanged(_new_assumptions(before, candidate))


def carry_roof_for_admission(before: dict, candidate: dict) -> dict:
    """Preserve the owner's roof choice and expose a known admission failure."""
    import acs_roof
    try:
        return acs_roof.carry_auto_roof(before, candidate)
    except ValueError as exc:
        if str(exc) != 'ROOF_PREFERENCE_CONFLICT':
            raise
        raise PlanError(
            'ROOF_PREFERENCE_CONFLICT',
            'أعاد المقترح سطحًا رغم اختيارك إزالة السطح. لم تُحفظ المحاولة وبقيت نسختك السابقة كما هي.',
        ) from None


def _reject_provider_authority_changes(before: dict, candidate: dict) -> None:
    """Fail closed if provider output changes server-derived Building authority."""
    before_meta = before.get('meta') if isinstance(before.get('meta'), dict) else {}
    after_meta = candidate.get('meta') if isinstance(candidate.get('meta'), dict) else {}
    if canonical(before_meta.get('acs_plan_source')) != canonical(after_meta.get('acs_plan_source')):
        raise PlanError('PROVIDER_AUTHORITY_FIELD', 'Provider changed the stored plan-source receipt')
    for key in _SERVER_DERIVED_BUILDING_FIELDS:
        before_has = key in before
        candidate_has = key in candidate
        if before_has != candidate_has:
            raise PlanError(
                'PROVIDER_AUTHORITY_FIELD',
                'Provider candidate changed a server-derived review/approval field',
            )
        if before_has and canonical(before[key]) != canonical(candidate[key]):
            raise PlanError(
                'PROVIDER_AUTHORITY_FIELD',
                'Provider candidate changed a server-derived review/approval field',
            )


def generate_candidate(description: str, *, model=None, btype=None,
                       request_id=None) -> dict:
    """Run the existing bounded PLAN stage only, never details or 3D assembly."""
    if not isinstance(description, str) or not description.strip():
        raise PlanError('DESCRIPTION_REQUIRED', 'An engineer brief is required')
    if len(description) > 60_000:
        raise PlanError('INPUT_LIMIT', 'Brief exceeds the existing 60k character ceiling')
    import acs_understand as U
    kind = U.detect_type(description, btype)
    stages = []
    building = U._plan_bounded(description, model=model, btype=kind,
                               stages=stages, request_id=request_id)
    # Keep ALL planner disclosures/unresolved-space flags; never repair or hide.
    building = json.loads(canonical(building))
    return {'building': building, 'stage': 'PLAN_DRAFT',
            'engineer_approved': False, 'detail_stage_run': False,
            'model_compiled': False, 'stages': stages}


def propose_chat_edit(workspace: PlanWorkspace, notes: list[dict], *,
                      expected_head: str, model=None,
                      semantic_lock_manifest: dict | None = None):
    """One paid edit proposal, not a replacement of an approved 3D model.

    Workspace room locks and optional stable semantic locks are enforced after
    the provider reply, before revision admission. A rejected lock violation is
    NOT retried or switched to another provider here. The semantic manifest is a
    headless foundation artifact; the future authenticated host must persist and
    bind it to the project/revision before exposing cross-device editing.
    """
    if expected_head != workspace.head:
        raise PlanError('STALE_REVISION', 'The reviewed plan has changed')
    if not isinstance(notes, list) or not notes or any(
            not isinstance(n, dict) or not isinstance(n.get('text'), str)
            or not n['text'].strip() for n in notes):
        raise PlanError('INVALID_EDIT', 'Explicit engineer notes are required')
    canonical(notes)
    before = workspace.get(expected_head)
    import acs_understand as U
    candidate = U.apply_notes(before.model, json.loads(canonical(notes)), model=model)
    # Outdoor features drawn as rooms or room objects move to the site first,
    # so the roof below never covers a garden (acs_site_admission).
    from acs_site_admission import lift_outdoor
    candidate = lift_outdoor(candidate)
    # The automatic roof is rebuilt over the edited top storey before locks and
    # admission see the candidate; the provider is never trusted to maintain it.
    candidate = carry_roof_for_admission(before.model, candidate)
    import acs_plot_rules
    candidate = acs_plot_rules.carry(before.model, candidate)
    import acs_brief_reader
    candidate = acs_brief_reader.carry(before.model, candidate)
    if semantic_lock_manifest is not None:
        from acs_plan_semantic_locks import verify_lock_manifest
        verify_lock_manifest(before.model, candidate, semantic_lock_manifest)
    reject_unchanged_chat_candidate(before.model, candidate)
    return workspace.propose(candidate, brief=before.brief,
        requirements=json.loads(before.requirements_json), expected_head=expected_head,
        note='\n'.join(n['text'] for n in notes))


def _bound_chat_edit_context(workspace, notes: list[dict], expected_head: str):
    """Validate immutable Plan-first edit context without invoking a provider."""
    from acs_plan_lock_binding import PlanLockWorkspace
    if not isinstance(workspace, PlanLockWorkspace):
        raise PlanError('INVALID_WORKSPACE', 'Bound chat edits require PlanLockWorkspace')
    if expected_head != workspace.head:
        raise PlanError('STALE_REVISION', 'The reviewed plan has changed')
    if not isinstance(notes, list) or not notes or any(
            not isinstance(n, dict) or not isinstance(n.get('text'), str)
            or not n['text'].strip() for n in notes):
        raise PlanError('INVALID_EDIT', 'Explicit engineer notes are required')
    parsed_notes = json.loads(canonical(notes))
    # get() validates the stored revision-bound manifest before any candidate is
    # admitted or any provider work is started by the synchronous compatibility path.
    before = workspace.get(expected_head)
    return before, parsed_notes


def admit_bound_chat_edit_candidate(workspace, notes: list[dict], *,
                                    expected_head: str, candidate: dict):
    """Admit a precomputed chat candidate through canonical revision authority.

    This function intentionally performs **no provider work**. It is the parent-
    process seam needed by an isolated job runner: a worker may return proposed
    geometry, but only the authenticated host can re-check the expected head and
    ask ``PlanLockWorkspace`` to enforce inherited room/semantic locks before an
    immutable draft revision is created.

    Provider output also cannot manufacture measured scorecards, validation,
    compliance, approval, baseline, or other server-derived authority inside the
    Canonical Building. Those facts are preserved from the current canonical
    revision only when already present and unchanged; trusted ACS review and
    approval boundaries remain their source of truth.

    Approval is never copied to the new revision, an existing Frozen Baseline is
    never moved, and no CAD/BIM/3D/compiler path is invoked here.
    """
    before, parsed_notes = _bound_chat_edit_context(workspace, notes, expected_head)
    if not isinstance(candidate, dict):
        raise PlanError('INVALID_EDIT', 'Provider candidate must be a building object')
    detached_candidate = json.loads(canonical(candidate))
    _reject_provider_authority_changes(before.model, detached_candidate)
    # A pool or garden the provider drew as a room or a room object belongs to
    # the site (site.garden / site.paths): moved and disclosed here, before the
    # roof and the locks see the candidate (acs_site_admission).
    from acs_site_admission import lift_outdoor
    detached_candidate = lift_outdoor(detached_candidate)
    detached_candidate = carry_roof_for_admission(before.model, detached_candidate)
    # The revision's plot rules are server-derived: kept as they were, never
    # taken from the provider's reply.
    import acs_plot_rules
    detached_candidate = acs_plot_rules.carry(before.model, detached_candidate)
    import acs_brief_reader
    detached_candidate = acs_brief_reader.carry(before.model, detached_candidate)
    # The independent grader's verdict on a design stays with its edits (#2).
    from acs_designer_workspace import carry_grader
    detached_candidate = carry_grader(before.model, detached_candidate)
    # A reply that leaves the plan as it was is not a new version and not a
    # success: the owner is told nothing changed (and the model's reason).
    reject_unchanged_chat_candidate(before.model, detached_candidate)
    # Launch QA 2026-12-02 (W-3/V-3): a request that changes what the owner asked
    # for («أضف باب تحميل خامس», «كبّر المطبخ إلى 5 × 4 م») is his newer word: the
    # rows it names follow it, so the version is not blocked against his own request.
    import acs_brief_check
    brief, requirements, followed = acs_brief_check.follow_chat_request(
        before.model, detached_candidate, before.brief, json.loads(before.requirements_json),
        '\n'.join(n['text'] for n in parsed_notes))
    if followed:
        meta = detached_candidate.get('meta')
        if not isinstance(meta, dict):
            meta = detached_candidate['meta'] = {}
        said = '، '.join('%s من %s إلى %s' % change for change in followed)
        prior = meta.get('assumptions') if isinstance(meta.get('assumptions'), list) else []
        meta['assumptions'] = [CHAT_FOLLOWED_LEAD + said + '. تُراجع هذه النسخة على طلبك الجديد.'] + [
            a for a in prior if not (isinstance(a, str) and a.startswith(CHAT_FOLLOWED_LEAD))]
    return workspace.propose(
        detached_candidate,
        brief=brief,
        requirements=requirements,
        expected_head=expected_head,
        note='\n'.join(n['text'] for n in parsed_notes),
    )


CHAT_FOLLOWED_LEAD = 'غيّر تعديلك بالكتابة طلبك: '


def propose_bound_chat_edit(workspace, notes: list[dict], *,
                            expected_head: str, model=None):
    """Propose one synchronous chat edit against server-held revision-bound locks.

    This compatibility bridge still performs the provider call synchronously and
    therefore must not be wired directly to a production request loop. The
    provider only proposes geometry. Final admission is delegated to
    :func:`admit_bound_chat_edit_candidate`, which re-checks the current head and
    makes the canonical workspace enforce all inherited locks before history is
    extended. A successful edit is always a new draft revision; any approved
    baseline remains frozen and no 3D/compiler path is invoked here.
    """
    before, parsed_notes = _bound_chat_edit_context(workspace, notes, expected_head)
    import acs_understand as U
    candidate = U.apply_notes(before.model, parsed_notes, model=model)
    # Re-enter the provider-free admission seam after provider execution. This
    # intentionally re-checks expected_head so concurrent edits cannot be
    # admitted merely because provider work began against an older revision.
    return admit_bound_chat_edit_candidate(
        workspace, parsed_notes, expected_head=expected_head, candidate=candidate)


def existing_geometry_verifier(building: dict) -> dict:
    """Conservative bridge to ACS's existing validator, not code certification.

    Explicit door arrays or open-space intent are required for each space.
    Multi-floor core alignment additionally requires explicit role/core_id and
    an identical core rectangle on every level. Physical traversal is separately
    NOT_VERIFIED even when dimensioned core objects are present.
    All existing validator findings block conceptual approval in this first pass;
    no substring-based filtering suppresses an inconvenient finding. The
    validator itself classifies what never blocks (missing lighting points, and
    unseen doors/paths on a plan transcribed from the owner's file) by code.
    """
    import acs_validate as V
    findings, _, notes = V.review_building(building)
    from acs_residential_access import narrow_rooms, scoped
    if scoped(building):
        notes = notes + narrow_rooms(building)  # advisory: a width floor by role, never blocking
    # A plan transcribed from the owner's file draws only the doors visible in
    # it: missing doors and paths there are disclosed notes, not errors.
    transcription = V.transcribed(building)
    # Habitable rooms with no exterior window or too narrow block until the owner
    # accepts each in the review (#7, 2026-12-01; his decisions travel with the revision).
    from acs_residential_access import accepted_rooms, room_quality
    room_blocking, room_notes = room_quality(building, accepted_rooms(), transcription)
    notes = notes + room_notes
    floors, levels = building['floors'], building['levels']
    rooms = [r for f in floors.values() for r in f['rooms']]
    def openings_explicit(room):
        if room.get('walls') == 'none':
            return True
        if not isinstance(room.get('doors'), list) or not isinstance(room.get('windows'), list):
            return False
        def explicit(opening):
            if not isinstance(opening, dict):
                return False
            for short, long in (('w', 'width'), ('h', 'height')):
                value = opening.get(long, opening.get(short))
                if not _number(value) or value <= 0:
                    return False
                if short in opening and long in opening and opening[short] != opening[long]:
                    return False
            return opening.get('edge') in ('N', 'S', 'E', 'W') and _number(opening.get('offset'))
        return all(explicit(o) for o in room['doors'] + room['windows'])
    topology_known = all(openings_explicit(r) for r in rooms)
    from acs_residential_access import issues_as_drawn, opening_collisions
    if topology_known:
        # Every building's access, through its doors as drawn (#10, 2026-12-01).
        access = issues_as_drawn(building)
        if transcription:
            notes += [dict(item, code='PATH_NOT_VISIBLE') for item in access]
        else:
            findings += [item['message'] for item in access]
        findings += [item['message'] for item in opening_collisions(building)]
    # Vertical circulation is verified between occupied storeys. An explicit roof
    # level is an unoccupied deck: it needs no stair core to be a valid concept,
    # and nothing here claims that the roof is accessible.
    storeys = [level for level in levels if level.get('kind') != 'roof']
    vertical_known = len(storeys) == 1
    core_issue = False
    if len(storeys) > 1:
        stacks = []
        for level in storeys:
            cores = [r for r in floors[level['template']]['rooms']
                     if r.get('role') in ('stair', 'stairs', 'elevator')]
            ids = [r.get('core_id') for r in cores]
            if (not cores or any(not isinstance(i, str) or not i.strip() for i in ids)
                    or len(set(ids)) != len(ids)):
                stacks = []
                break
            stacks.append({r['core_id']: r['rect'] for r in cores})
        vertical_known = bool(stacks)
        core_issue = vertical_known and any(s != stacks[0] for s in stacks[1:])
    issues = [{'code': 'ACS_GEOMETRY_FINDING', 'message': str(x), 'severity': 'error'}
              for x in findings] + room_blocking
    if core_issue:
        issues.append({'code': 'VERTICAL_CORE_MISMATCH', 'severity': 'error'})
    vertical_state = ('FAIL' if core_issue or findings else 'PASS') if vertical_known else 'NOT_VERIFIED'
    topology = ('FAIL' if findings else 'PASS') if topology_known else 'NOT_VERIFIED'
    if topology == 'PASS' and any(n['code'] in ('DOOR_NOT_VISIBLE', 'PATH_NOT_VISIBLE') for n in notes):
        topology = 'NOT_VERIFIED'  # a transcription with unseen doors proves no path
    return {'scopes': {'topology': topology, 'vertical_circulation': vertical_state},
        'issues': issues, 'advisories': advisory_notes(notes, transcription),
        'coverage': {'vertical_circulation': vertical_geometry_coverage(building, vertical_state)}}


TRANSCRIPTION_NOTE = 'المخطط مقروء من ملفك؛ الأبواب والنوافذ المرئية فقط مرسومة.'


def advisory_notes(notes, transcription=False):
    """Review notes that never block approval, in a short owner-facing form.

    Missing lighting points are one note for the whole plan (a detail-stage
    choice). A transcription opens with its disclosure; its unseen doors and
    paths stay per room so the owner can open each one."""
    out = [{'code': 'PLAN_SOURCE_TRANSCRIPTION', 'severity': 'advisory', 'message': TRANSCRIPTION_NOTE}] if transcription else []
    lights = [n for n in notes if n.get('code') == 'LIGHTING_NOT_DECLARED']
    for note in notes:
        if note.get('code') != 'LIGHTING_NOT_DECLARED':
            out.append({'code': note.get('code'), 'severity': 'advisory', 'room_ref': note.get('room_ref'),
                        'message': str(note.get('message') or '')})
    if lights:
        out.append({'code': 'LIGHTING_NOT_DECLARED', 'severity': 'advisory',
                    'message': 'لم تُحدَّد نقاط الإنارة في %d من الفراغات بعد. الإنارة من تفاصيل المرحلة التالية ولا تمنع الاعتماد المبدئي.' % len(lights)})
    return out[:128]
