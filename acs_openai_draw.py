"""One local ACS drawing job with no provider access."""
import json
from pathlib import Path
import sys


def draw(path):
    import acs_designer_draw as kit
    import acs_drawing_text as text
    import acs_report_facts as facts
    import acs_validate
    import acs_life_safety as life
    import acs_plan_integrity as plan
    building = json.loads((path / "building.json").read_bytes())
    # A 512 MiB service shares RAM with the HTTP process. The hosted
    # drawing kit normally renders 6.4 million supersampled pixels per view.
    # Keep vector sheets, DXF and GLB unchanged. Only PNG previews are smaller.
    kit.VIEW_PX = (960, 600)
    kit.VIEW_SAMPLES = 1
    kit.PNG_WIDTH_PX = 1400
    try:
        result = kit.draw(str(path))
    except MemoryError:
        # Optional perspective previews are last. Preserve the vector plans
        # and model if only those previews exhausted the child process.
        if not all((path / name).is_file() for name in ("plans.pdf", "plans.dxf", "model.glb")):
            raise
        for png in (path / "renders").glob("view_*.png"):
            png.unlink()
        design = kit.Design(building)
        result = {"openings_not_drawn": any(design.floor(level).skipped for level in design.levels)}
    if result["openings_not_drawn"]:
        raise ValueError("Undrawn opening")
    checks = []
    issues, _, advisories = acs_validate.review_building(building)
    checks.append(dict(module="acs_validate", function="review_building", blocking=issues, advisory=advisories))
    safety = life.check(building)
    checks.append(dict(module="acs_life_safety", function="check", blocking=life.summary_ar(safety),
                       advisory=[item["ar"] for item in safety if not item["blocking"]]))
    checks.append(dict(module="acs_plan_integrity", function="interior_voids",
                       blocking=plan.interior_voids(building), advisory=[]))
    checks.extend([text.check_outputs(str(path)), facts.check(str(path))])
    (path / "checks.json").write_text(json.dumps({"checks": checks}, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    import resource
    resource.setrlimit(resource.RLIMIT_CPU, (135, 150))
    resource.setrlimit(resource.RLIMIT_FSIZE, (40 << 20, 40 << 20))
    resource.setrlimit(resource.RLIMIT_AS, (320 << 20, 320 << 20))
    draw(Path(sys.argv[1]))
