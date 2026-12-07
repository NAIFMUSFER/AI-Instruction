"""The tester's villa (round 4) in both signed-in viewers: the designer's model and the approved model.

fixtures/designer/villa_kit.building is drawn by the ACS Designer's kit as model.glb, with
the room cameras the designer asked for and one more, «CAM_09_الصالة», that the designer put
in the family living room 15 cm from its north wall and facing it (L4-4: a phone saw an
interior view of «إطلاق2-فيلا» as one flat colour). The same building, read as the plan,
is approved in a workspace with the real geometry verifier and compiled by the shipped
handoff; the review packet's projections and the rooms' clear sizes are written beside it,
as the page hands them to the viewer. No provider is called.
"""
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import acs_designer_draw as K  # noqa: E402
import acs_room_dimensions as RD  # noqa: E402
from acs_designer_workspace import parsed_building  # noqa: E402
from acs_plan_bridge import existing_geometry_verifier  # noqa: E402
from acs_plan_lock_binding import PlanLockWorkspace  # noqa: E402
from acs_plan_projection import project  # noqa: E402
from tools.acs_plan_handoff import compile_approved_baseline, verify_compiled_artifact  # noqa: E402

SOURCE = ROOT / "tests" / "remediation" / "fixtures" / "designer" / "villa_kit.building"
# «الصالة العائلية» (level_1_living_1, 9.1..15.3 x 9.5..14.7 on the first floor at +3.2):
# the camera 0.25 m inside its north wall line, at eye height, looking at the wall.
BAD_CAMERA = ("CAM_09_الصالة", (12.2, 3.2 + 1.6, 9.75), (12.2, 3.2 + 1.6, 7.0))


def main(out):
    out.mkdir(parents=True, exist_ok=True)
    building = json.loads(SOURCE.read_text(encoding="utf-8"))
    design = K.Design(json.loads(SOURCE.read_text(encoding="utf-8")))
    model = K.build_model(design, ["level_0_majlis_1", "level_0_majlis_2", "level_0_dining_1"])
    model.cameras.insert(-1, BAD_CAMERA)
    K.write_glb(design, model, out / "model.glb")
    plan = parsed_building(SOURCE.read_bytes())
    area = round(sum(r["rect"][2] * r["rect"][3] for level in plan["levels"] if level.get("kind") != "roof"
                     for r in plan["floors"][level["template"]]["rooms"]), 3)
    ws = PlanLockWorkspace(existing_geometry_verifier)
    rev = ws.propose(plan, brief="Total canonical room area %g square metres." % area,
                     requirements=[{"id": "area", "metric": "building_target_area_m2", "expected": area,
                                    "source": "requested", "evidence": "%g" % area}],
                     expected_head=None, note="launch round 4 fixture; no provider call")
    ws.approve(rev.id, expected_head=rev.id, actor_label="launch-test", confirmed=True,
               acknowledge_concept_only=True)
    gltf = out / "villa.gltf"
    for stale in (gltf, Path(str(gltf) + ".receipt.json")):
        if stale.exists():
            stale.unlink()
    receipt = compile_approved_baseline(ws, rev.id, gltf, overwrite=True)
    assert verify_compiled_artifact(gltf)["ok"]
    record = {"revision": rev.id, "model_hash": rev.model_hash, "gltf": gltf.name, "glb": "model.glb",
              "receipt": receipt, "projections": [project(rev, level["index"]) for level in rev.model["levels"]],
              "room_sizes": RD.view(rev.model), "building": building,
              "bad_camera": {"name": BAD_CAMERA[0], "eye": BAD_CAMERA[1], "target": BAD_CAMERA[2]}}
    (out / "r4-viewers.json").write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
    print("r4 viewers fixture:", rev.id)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
