"""The measured checks between a plan's rooms, doors, furniture, lanes and outdoor places.

Every plan is told what they find. They stop only a design admitted under them (``mark``),
first or later, imported again or edited; a version saved before them goes on as it was.
A relation read in his sentences stops nothing: he is asked about it once (acs_brief_check.ask).
Only a version marker is kept, never a provider's verdict. Recompute findings
from the same revision the review, the sheets and the model use. No networking.
"""
from collections import Counter

import acs_spatial_intent as intent
from acs_pool_view import findings as pool_view_notes
from acs_api_errors import ar_count
from acs_brief_check import ASK_WORDS, _cut_words, ask
from acs_designer_draw import DrawingError, TOL, _f

VERSION_KEY = "acs_spatial_review"
VERSION = "acs.spatial/1"
SWING = "FURNITURE_IN_DOOR_SWING"
LANE_OVERLAP = "PEDESTRIAN_FORKLIFT_OVERLAP"
ERRORS = (KeyError, IndexError, ValueError, TypeError, AttributeError, ArithmeticError, DrawingError)
_ITEMS = ("objects", "furniture", "equipment", "racks", "stations")


def enabled(model):
    meta = model.get("meta")
    return isinstance(meta, dict) and meta.get(VERSION_KEY) == VERSION


def _placed(model):
    """Whether the plan's furniture has places that can be measured."""
    try:
        return (model.get("meta") or {}).get("acs_item_anchor") == "centre" and _furnished(model)
    except ERRORS:
        return False


def concerns(model, brief):
    """Whether a plan has anything this review can stop: furniture beside its doors, marked
    lanes, or a relation between rooms the description asks for."""
    return bool(_placed(model) or intent.extract(brief) or _has_lanes(model))


def mark(model, brief):
    """A design ACS draws is held to this review from its admission on; one with nothing to check
    is saved as it is. A plan read from the owner's file is his drawing: told what the review
    finds, never stopped by it."""
    meta = model.get("meta") or {}
    if not isinstance(meta, dict) or meta.get("acs_plan_source") or not concerns(model, brief):
        return model
    return dict(model, meta={**meta, VERSION_KEY: VERSION})


def carry(before, after, brief):
    """An edited plan is held to the review its version was held to: a reply neither drops it nor
    puts it on an older design. Where that version had nothing to check, all there is to check is
    the edit's own work."""
    kept = enabled(before) or not concerns(before, brief)
    meta = after.get("meta")
    if isinstance(meta, dict) and VERSION_KEY in meta and not kept:
        after = dict(after, meta={k: v for k, v in meta.items() if k != VERSION_KEY})
    return mark(after, brief) if kept else after


def told(issues):
    """What the review finds in a version it does not stop: one saved before the review, or a plan
    read from the owner's file. Each with the way to go on."""
    return [dict({k: v for k, v in i.items() if k != "ask"}, severity="advisory",
                 message=i["message"].rstrip(". ") + ". هذه ملاحظة لا تمنع الاعتماد. لتصحيحها اكتب التعديل المطلوب.")
            for i in issues]


def _bounded(model):
    """Avoid expanding repeated tower layouts or scanning unbounded fixture arrays."""
    try:
        levels = model["levels"]
        if not levels or len(levels) > 32 or not any(l.get("kind") != "roof" for l in levels):
            return False
        rooms = items = doors = openings = 0
        for level in levels:
            if level.get("kind") == "roof":
                continue
            floor = model["floors"][level["template"]]
            rooms += len(floor["rooms"])
            if rooms > 256:
                return False
            for room in floor["rooms"]:
                doors += len(room.get("doors") or [])
                openings += len(room.get("doors") or []) + len(room.get("windows") or [])
                if openings > 512 or len(room.get("docks") or []) > 512 - openings:
                    return False
                # Upper bounds match draw.dock_doors and draw.room_item_boxes.
                for dock in room.get("docks") or []:
                    n = dock.get("count")
                    openings += max(1, min(n, 24)) if type(n) is int else 1
                for key in _ITEMS + ("lanes",):
                    entries = room.get(key) or []
                    if len(entries) > 1500 - items:
                        return False
                    items += len(entries)
                    if key in ("objects", "stations"):
                        for item in entries:
                            if _f(item.get("pitch"), 0) > 0:
                                items += max(1, min(int(_f(item.get("count"), 1)), 60)) - 1
                if openings > 512 or items > 1500 or items * doors > 120000:
                    return False
        return True
    except ERRORS:
        return False


def _furnished(model):
    return any(room.get(k) for k in _ITEMS
               for floor in model.get("floors", {}).values() if isinstance(floor, dict)
               for room in floor.get("rooms") or [] if isinstance(room, dict))


def _has_lanes(model):
    return any(room.get("lanes") for floor in model.get("floors", {}).values() if isinstance(floor, dict)
               for room in floor.get("rooms") or [] if isinstance(room, dict))


def _room(model, template, rid):
    return next((r for r in model["floors"][template]["rooms"] if r.get("id") == rid), {})


def _place(model, template, rid):
    """The room and its storey, as every line of the record names them."""
    from acs_self_heal import _storey
    storey = _storey(model, [template])
    return "في %s، «%s»: " % (storey, _called(_room(model, template, rid))), storey


def _disclose(result):
    from acs_self_heal import stamp
    model, rows, places = result["building"], [], {}
    for step in result["moves"]:
        places.setdefault((step["template"], step["room"], "rotation_after" in step), []).append(step)
    for (template, rid, turned), steps in places.items():
        room = _room(model, template, rid)
        what = _pieces(_piece(room, s["collection"], s["index"]) for s in steps)
        where, storey = _place(model, template, rid)
        said = where + ("أُدير %s ٩٠ درجة ليخلو مسار الباب ويبقى فراغ بين السريرين، والمقاسات كما هي."
                        if turned else "نُقل %s ليخلو مسار فتح الباب، والمقاس والاتجاه كما هما.") % what
        moved = [{k: s[k] for k in ("item", "collection", "before", "after", "rotation_before", "rotation_after") if k in s}
                 for s in steps]
        rows.append(dict(step="furniture", finding=SWING, status="applied",
                         kind="shifted", rule="إخلاء مسار فتح الباب", room_ref=[template, rid],
                         room=_called(room), storey=storey, text=said,
                         **(moved[0] if len(moved) == 1 else {"moves": moved})))
    return stamp(model, rows)


def start(model, brief):
    """Called by server-side admission only, after a new description is normalized."""
    meta = model.get("meta") or {}
    if not isinstance(meta, dict) or meta.get("acs_plan_source"):
        return model
    from acs_gate_normalize import normalize_site_gates
    from acs_service_path import join_thresholds, join_pool_access
    model = normalize_site_gates(model)
    model = join_pool_access(model, brief)
    if any(r["kind"] == "connection" and not r["deny"] and "service" in (r["a"], r["b"])
           for r in intent.extract(brief)):
        try:
            model = join_thresholds(model, brief)
        except ERRORS:
            pass  # missing or inconsistent geometry cannot justify a move
    # Outdoor work runs once at admission on the same normalized model as
    # the drawings. Reserve service access before landscaping, then preserve
    # both walking networks when checking possible screen extensions.
    from acs_service_privacy import findings as privacy_notes
    from acs_private_terrace import findings as terrace_notes, repair as terrace
    site_review = False
    if model.get("site") and _bounded(model):
        from acs_site_features import record_neighbor_lots
        from acs_service_access import repair as service
        from acs_orchard import repair as planting, repair_perimeter
        from acs_pedestrian_links import repair as walking
        from acs_outdoor_dining import repair as dining
        from acs_service_privacy import repair as privacy
        for repair in (record_neighbor_lots, service, planting, walking, terrace, privacy, repair_perimeter, dining):
            try:
                updated = repair(model, brief)
                site_review |= updated is not model
                model = updated
            except ERRORS:
                pass
        if not site_review:
            site_review = bool(privacy_notes(model, brief) or terrace_notes(model, brief) or pool_view_notes(model, brief))
    if not site_review and not concerns(model, brief):
        return model
    if _placed(model) and _bounded(model):
        from acs_layout_repair import repair_generated_layout
        try:
            result = repair_generated_layout(model, brief, is_new=True)
            if result["moves"]:
                model = _disclose(result)
            if result["after"]:
                from acs_swing_repair import repair_swings
                from acs_self_heal import stamp
                swing = repair_swings(model, brief, is_new=True)
                if swing["moves"]:
                    rows = [dict(step="interior_swing", kind="shifted", status="applied", finding=SWING,
                                 rule="جهة فتح الباب الداخلي", room_ref=[s["template"], s["room"]],
                                 room=_called(_room(model, s["template"], s["room"])),
                                 storey=_place(model, s["template"], s["room"])[1], door=s["door"], before=s["before"],
                                 after=s["after"], text=_place(model, s["template"], s["room"])[0] + s["text"])
                            for s in swing["moves"]]
                    model = stamp(swing["building"], rows)
        except ERRORS:
            pass  # incomplete geometry is checked by admission and reported below
    return dict(model, meta={**(model.get("meta") or {}), VERSION_KEY: VERSION})


def _hits(model):
    if not _furnished(model) or (model.get("meta") or {}).get("acs_item_anchor") != "centre":
        return []
    if not _bounded(model):
        return None
    from acs_layout_repair import analyze_layout
    try:
        return analyze_layout(model)
    except ERRORS:
        return None


def _runs(rect):
    """The way a lane is travelled: along its longer side."""
    return "x" if rect[2] >= rect[3] else "z"


def _shared(walk, drive):
    """What a pedestrian lane and a forklift lane share: None (they touch at most), "crossing" (they
    run across each other, so a person is on the forklifts' way for its width alone), or (length,
    width) of the strip both travel along."""
    w = min(walk[0] + walk[2], drive[0] + drive[2]) - max(walk[0], drive[0])
    d = min(walk[1] + walk[3], drive[1] + drive[3]) - max(walk[1], drive[1])
    if min(w, d) <= TOL:
        return None
    if _runs(walk) != _runs(drive):
        return "crossing"
    return (w, d) if _runs(walk) == "x" else (d, w)


def _lane_state(model):
    """(paths, {room: strips shared along the lanes}, {room: crossings}, complete). Compare only
    explicit markings in one room. Never infer routed access."""
    from acs_designer_draw import room_item_boxes
    from acs_layout_repair import _protected
    paths, strips, crossings = Counter(), {}, {}
    if not _has_lanes(model):
        return paths, strips, crossings, True
    try:
        levels = model["levels"]
        if not 0 < len(levels) <= 256:
            return paths, strips, crossings, False
        locked = {l["template"] for l in levels if _protected(l)}
        meta = model.get("meta") or {}
        fixed = _protected(model) or _protected(meta)
        rooms = entries = pairs = 0
        complete = True
        # Repeated levels share one layout; two distinct levels never intersect.
        for key in dict.fromkeys(l["template"] for l in levels if l.get("kind") != "roof"):
            floor = model["floors"][key]
            rooms += len(floor["rooms"])
            if rooms > 256:
                return paths, strips, crossings, False
            for room in floor["rooms"]:
                lanes = room.get("lanes") or []
                if not lanes:
                    continue
                entries += len(lanes)
                if entries > 1500 or not isinstance(lanes, list):
                    return paths, strips, crossings, False
                hold = fixed or key in locked or _protected(floor) or _protected(room)
                groups = {"pedestrian": [], "forklift": []}
                # As in build_lanes, x/z denote the north-west corner even on
                # a model whose furniture anchor is its centre.
                for lane, rect in room_item_boxes(meta, room, "lanes"):
                    kind = lane.get("kind")
                    if kind not in groups:
                        continue
                    groups[kind].append(rect)
                    anchor = rect[:2] if hold or _protected(lane) else None
                    paths[key, room.get("id"), kind, lane.get("id"), rect[2:], lane.get("dir"), anchor] += 1
                if sum(map(len, groups.values())) != sum(l.get("kind") in groups for l in lanes):
                    complete = False
                pairs += len(groups["pedestrian"]) * len(groups["forklift"])
                if pairs > 120000:
                    return paths, strips, crossings, False
                shared = [_shared(a, b) for a in groups["pedestrian"] for b in groups["forklift"]]
                along = [s for s in shared if isinstance(s, tuple)]
                if along:
                    strips[key, room.get("id")] = along
                if "crossing" in shared:
                    crossings[key, room.get("id")] = shared.count("crossing")
        return paths, strips, crossings, complete
    except ERRORS:
        return paths, strips, crossings, False


def _called(room):
    """What a message calls a room: its own name, else its use in Arabic."""
    from acs_storey_names import role_label
    return str(room.get("name") or "").strip() or role_label(room.get("role")) or "غرفة بلا اسم"


def _piece(room, collection, index):
    """What a drawn piece is called in Arabic."""
    from acs_object_library import arabic_name
    drawn = {"racks": "رفوف التخزين", "stations": "محطة العمل"}
    item = room[collection][index]
    return arabic_name({"name": item.get("name")} if collection in drawn else item, drawn.get(collection, "قطعة أثاث"))


def _pieces(names):
    """«كرسي طعام» (عدد 3) و«طاولة»: each kind once, with its count."""
    return " و".join("«%s»%s" % (name, " (عدد %d)" % n if n > 1 else "") for name, n in Counter(names).items())


def _swing_rows(model, hits):
    """One finding for each room and weight, naming each door and what stops it. It blocks when no
    person passes or a piece that stays is in the way (acs_layout_repair._door_state)."""
    doors, rooms = {}, {}
    for h in hits:
        key = h["template"], h["room"], h["door_room"], h["door"], h["way_to"], h["way"]
        _, pieces = doors.setdefault(key, (h, []))
        pieces.append((_piece(_room(model, h["template"], h["room"]), h["collection"], h["index"]), h["stays"]))
    for (template, rid, *_), (state, pieces) in doors.items():
        to = _room(model, template, state["way_to"]) if state["way_to"] else None
        door = "الباب بينها وبين «%s»" % _called(to) if to else "بابها إلى الخارج"
        what = _pieces(name for name, _ in pieces)
        fixed, loose = [name for name, stays in pieces if stays], [name for name, stays in pieces if not stays]
        if state["blocks"] and fixed:
            said = ("%s يصطدم عند فتحه ب%s ثابتة في مكانها: %s%s. انقل الباب أو غيّر جهة فتحه، أو اختر لها موضعًا آخر."
                    % (door, "قطعة" if len(fixed) == 1 else "قطع", _pieces(fixed),
                       "، ومعها " + _pieces(loose) if loose else ""))
        elif state["blocks"]:
            said = ("%s لا يُفتح بما يكفي لمرور شخص، إذ يوقفه %s ويبقى %.2f م فقط. أخلِ مسار الباب من الأثاث، أو انقل الباب أو غيّر جهة فتحه."
                    % (door, what, state["way"]))
        elif state["turn"]:
            said = ("%s يصطدم بـ%s كما رُسم. جهة المفصلات افتراض رسم، وتعليق الباب على الجهة الأخرى يفتح الطريق." % (door, what))
        else:
            said = ("%s يلامس %s قبل أن يُفتح كاملًا، ويبقى المرور ممكنًا (%.2f م). أزِح الأثاث قليلًا إن أردت فتحه كاملًا."
                    % (door, what, state["way"]))
        rooms.setdefault((template, rid, state["blocks"]), []).append(said)
    return [dict(code=SWING, severity="error" if blocks else "advisory", room_ref=[template, rid],
                 message="في «%s»: %s" % (_called(_room(model, template, rid)), " ".join(said)))
            for (template, rid, blocks), said in rooms.items()]


def findings(model, brief):
    from acs_brief_judge import indexed_rooms
    rooms = indexed_rooms(model)
    issues, notes = [], []
    _, strips, crossings, complete = _lane_state(model)
    for (template, rid), shared in strips.items():
        length, width = max(shared)
        issues.append(dict(code=LANE_OVERLAP, severity="error", room_ref=[template, rid],
                           message=("في «%s»: مسار المشاة ومسار الرافعة الشوكية مرسومان في شريط واحد طوله %.2f م وعرضه %.2f م، "
                                    "فيسير الناس في طريق الرافعات. باعد بين المسارين داخل المنطقة مع إبقاء عرض كل منهما "
                                    "وما ثُبّت في مكانه.") % (_called(_room(model, template, rid)), length, width)))
    for (template, rid), count in crossings.items():
        notes.append(dict(code=LANE_OVERLAP, severity="advisory", room_ref=[template, rid],
                          message=("في «%s»: يعبر مسار المشاة مسار الرافعة الشوكية في %s. ميّز موضع العبور بعلامة على الأرض.")
                          % (_called(_room(model, template, rid)),
                             ar_count(count, "موضع واحد", "موضعين", "مواضع", "موضعًا"))))
    if not complete:
        notes.append(dict(code="LANE_OVERLAP_NOT_VERIFIED", severity="advisory",
                          message="لم نستطع قياس تقاطع مسارات المشاة والرافعات المرسومة. راجعها في الرسم."))
    for check in intent.evaluate(model, brief):
        if check["status"] == "met":
            continue
        issue = dict(code="SPATIAL_RELATION", message=check["requirement"] + ". " + check["message"])
        refs = [rooms[r] for r in check["rooms"] if r in rooms]
        if refs:
            template, room = refs[0]
            issue["room_ref"] = [template, room.get("id")]
        if check["status"] == "unmet":
            # Read by patterns in his sentences, so a difference is asked about once before approval,
            # like every other one: as a stop with no answer, a misread sentence closed a design for good.
            issues.append(dict(issue, severity="error", ask=ask(
                intent.wanted(check["requirement"]), check["message"].rstrip(". "),
                _cut_words(intent.said(brief, check), ASK_WORDS))))
        else:
            notes.append(dict(issue, severity="advisory"))
    hits = _hits(model)
    if hits is None:
        notes.append(dict(code="SWING_NOT_VERIFIED", severity="advisory",
                          message="لم نستطع فحص الأبواب كلها مع الأثاث في هذا المخطط. راجع في الرسم أن كل باب يُفتح ولا يوقفه شيء."))
    for row in _swing_rows(model, hits or ()):
        (issues if row["severity"] == "error" else notes).append(row)
    if model.get("site") and _bounded(model):
        from acs_service_privacy import findings as privacy_notes
        from acs_private_terrace import findings as terrace_notes
        notes.extend(privacy_notes(model, brief))
        notes.extend(terrace_notes(model, brief))
        notes.extend(pool_view_notes(model, brief))
    return issues, notes


def _kept_contents(before, after, hits, brief):
    """Clearing a clash by deleting a fixture or its door is not a correction."""
    from acs_layout_repair import _movable, _protected
    from acs_designer_draw import room_item_boxes
    from acs_geometry_contract import INDUSTRIAL_TYPES, open_passage
    industrial = before["meta"].get("type") in INDUSTRIAL_TYPES
    frozen = _protected(before) or _protected(before["meta"])
    locked = {l["template"] for l in before["levels"] if _protected(l)}
    affected = {(h["template"], h["room"]) for h in hits}
    affected.update((h["template"], h["door_room"]) for h in hits)
    for template, rid in affected:
        a, b = _room(before, template, rid), _room(after, template, rid)
        if not a or not b:
            return False
        hold = frozen or template in locked or _protected(before["floors"][template]) or _protected(a)
        for key in _ITEMS + ("doors",):
            def identity(item):
                if key == "doors":
                    return item.get("id"), open_passage(item, industrial)
                return tuple(item.get(k) for k in ("id", "kind", "type", "w", "d", "h", "pitch", "count"))

            old, new = a.get(key) or [], b.get(key) or []
            if old == new and a["rect"] == b["rect"]:
                continue
            if not Counter(map(identity, old)) <= Counter(map(identity, new)):
                return False
            if key != "doors":
                # The record can survive while an out-of-room or unsupported
                # rotation silently drops the footprint from the drawing.
                shown = Counter(identity(i) for i, _ in room_item_boxes(before["meta"], a, key))
                kept = Counter(identity(i) for i, _ in room_item_boxes(after["meta"], b, key))
                if not shown <= kept:
                    return False
            for item in old:
                if a["rect"] == b["rect"] and item in new:
                    continue
                fixed = _protected(item) if key == "doors" else not _movable(item, brief or "")
                if hold or fixed:
                    return False
    return True


def preserved(before, after, brief):
    """A correction may not trade a proven connection for missing evidence."""
    if not enabled(before):
        return True
    if not enabled(after):
        return False
    paths, _, _, complete = _lane_state(before)
    kept, strips, _, verified = _lane_state(after)
    if strips or complete and (not verified or not paths <= kept):
        return False
    if not complete and before.get("floors") != after.get("floors"):
        return False
    first = intent.evaluate(before, brief)
    now = {r["key"]: r["status"] for r in intent.evaluate(after, brief)}
    if any(now.get(r["key"]) not in ("met", r["status"]) for r in first):
        return False
    prior, current = _hits(before), _hits(after)
    if prior is None:
        return True
    if current is None:
        return False
    if prior:
        try:
            if (before["meta"].get("acs_item_anchor") != after["meta"].get("acs_item_anchor")
                    or not _bounded(after) or not _kept_contents(before, after, prior, brief)):
                return False
        except ERRORS:
            return False
    def footprint(hits):
        return Counter((h["template"], h["room"], h["item"], h["door_room"], h["door"]) for h in hits)
    return footprint(current) <= footprint(prior)
