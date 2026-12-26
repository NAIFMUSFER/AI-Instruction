"""One local ACS drawing job with no provider access: the outside pictures (``views``), then
everything else and the checks of what was drawn."""
import json
from pathlib import Path
import sys


def not_drawn(kit, building):
    """Each door or window left out of the drawings because no wall stands under it, in
    plain Arabic. A wide passage on an open side is air already: nothing is missing there."""
    from acs_geometry_contract import open_passage
    design, out = kit.Design(building), []
    for level in design.levels:
        rooms = {r.get("id"): r for r in design.floor(level).rooms}
        for room, opening, _ in design.floor(level).skipped:
            room = rooms.get(room) or {}
            item = next((o for key in ("doors", "windows") for o in room.get(key) or []
                         if isinstance(o, dict) and o.get("id") == opening), {})
            window = item in (room.get("windows") or [])
            if not window and open_passage(item, design.industrial):
                continue
            out.append("لم ندرج في الرسم %s «%s» في %s: لا يوجد جدار بعرضه كاملًا." % (
                "نافذة" if window else "باب", room.get("name") or "فراغ بلا اسم", level["name"]))
    return list(dict.fromkeys(out))


def small(kit):
    # A 512 MiB service shares RAM with the HTTP process. The hosted
    # drawing kit normally renders 6.4 million supersampled pixels per view.
    # Keep vector sheets, DXF and GLB unchanged. Only PNG previews are smaller.
    kit.VIEW_PX = (960, 600)
    kit.VIEW_SAMPLES = 1
    kit.PNG_WIDTH_PX = 1400


def views(path):
    """The three outside pictures, in a process of their own and first. After the sheets, the
    DXF and the model they never had the memory left: every design drawn here lost them
    without a word (seen 25 Dec 2026 on six flats)."""
    import acs_designer_draw as kit
    small(kit)
    (path / "renders").mkdir(exist_ok=True)
    design = kit.Design(json.loads((path / "building.json").read_bytes()))
    kit.render_views(design, kit.build_model(design), str(path / "renders"))


def draw(path):
    import acs_designer_draw as kit
    import acs_drawing_text as text
    import acs_report_facts as facts
    import acs_validate
    import acs_type_review as review
    import acs_plan_integrity as plan
    building = json.loads((path / "building.json").read_bytes())
    small(kit)
    kit.draw(str(path), views=False)
    left_out = []
    pictures = list((path / "renders").glob("view_*.png"))
    if len(pictures) < 3:                       # the pictures ran before this and did not finish
        for png in pictures:
            png.unlink()
        left_out.append("لم نتمكن من رسم الصور الخارجية لهذا التصميم. افتح المجسّم لترى المبنى من الخارج.")
    if not list((path / "renders").glob("elevation_*.png")):
        left_out.append("لا واجهات لهذا التصميم، لأنه مفتوح بلا جدران.")
    # The files are the owner's either way: an opening with no wall to cut is told beside
    # them (24 Dec 2026: the drive-in openings of a covered car park, whose sides have no
    # wall, threw away every drawing of a paid design, and each later try did it again).
    left_out += not_drawn(kit, building)
    checks = [dict(module="acs_designer_draw", function="openings", blocking=[], advisory=left_out)]
    issues, _, advisories = acs_validate.review_building(building)
    checks.append(dict(module="acs_validate", function="review_building", blocking=issues, advisory=advisories))
    # The exits and stairs as the review reads them, never a second count.
    brief = path / "brief.txt"
    safety = review.ways_out(building, brief.read_text(encoding="utf-8") if brief.is_file() else "")
    checks.append(dict(module="acs_life_safety", function="check", blocking=safety[0], advisory=safety[1]))
    checks.append(dict(module="acs_plan_integrity", function="interior_voids",
                       blocking=plan.interior_voids(building), advisory=[]))
    checks.extend([text.check_outputs(str(path)), facts.check(str(path))])
    (path / "checks.json").write_text(json.dumps({"checks": checks}, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    import resource
    resource.setrlimit(resource.RLIMIT_CPU, (135, 150))
    resource.setrlimit(resource.RLIMIT_FSIZE, (40 << 20, 40 << 20))
    resource.setrlimit(resource.RLIMIT_AS, (320 << 20, 320 << 20))
    (views if sys.argv[2:] == ["views"] else draw)(Path(sys.argv[1]))
