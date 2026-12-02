"""Approved 3D artifacts of the launch-test clinic and warehouse (round 1, 2026-12-02).

The models are the saved live revisions in tests/remediation/fixtures/launch_round1
(read by read-only SQL), with their automatic roof. Each is approved in a workspace
with the real geometry verifier and compiled by the shipped handoff; the review
packet's projections and the design's assumptions are written beside it, as the page
hands them to the viewer. No provider is called; nothing here is construction approval.
"""
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from acs_plan_bridge import existing_geometry_verifier  # noqa: E402
from acs_plan_lock_binding import PlanLockWorkspace  # noqa: E402
from acs_plan_projection import project  # noqa: E402
from acs_roof import with_default_roof  # noqa: E402
from tools.acs_plan_handoff import compile_approved_baseline, verify_compiled_artifact  # noqa: E402

FIXTURES = ROOT / "tests" / "remediation" / "fixtures" / "launch_round1"
ASSUMPTIONS = {
    # The designer's own street assumption (meta.assumptions of the live revisions).
    "clinic_v1": ["افتراض: الشارع من جهة الشمال بعرض 15 م (غير محدد في الوصف)."],
    "warehouse_v1": ["افتراض: الشارع من جهة الجنوب لأن أبواب التحميل جنوبية."],
}


def launch_model(name):
    model = json.loads((FIXTURES / (name + ".json")).read_text(encoding="utf-8"))
    model.pop("_source", None)
    return with_default_roof(model)[0]


def approved(model):
    ws = PlanLockWorkspace(existing_geometry_verifier)
    width = float(model["site"]["w"])
    rev = ws.propose(model, brief="Launch test round 1 fixture; plot width %g m." % width,
                     requirements=[{"id": "width", "metric": "site_width_m", "expected": width,
                                    "source": "requested", "evidence": "%g" % width}],
                     expected_head=None, note="launch test fixture; no provider call")
    ws.approve(rev.id, expected_head=rev.id, actor_label="launch-test", confirmed=True,
               acknowledge_concept_only=True)
    return ws, rev


def main(out):
    out.mkdir(parents=True, exist_ok=True)
    records = []
    for name in ("clinic_v1", "warehouse_v1"):
        ws, rev = approved(launch_model(name))
        file = out / (name + ".gltf")
        compile_approved_baseline(ws, rev.id, file)
        assert verify_compiled_artifact(file)["ok"]
        projections = [project(rev, level["index"]) for level in rev.model["levels"]]
        records.append({"name": name, "gltf": file.name, "revision": rev.id, "model_hash": rev.model_hash,
                        "projections": projections, "assumptions": ASSUMPTIONS[name]})
    (out / "launch_fixtures.json").write_text(json.dumps(records, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
