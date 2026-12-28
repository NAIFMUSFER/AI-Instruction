"""Synthetic 20 × 25 m plot, east street. Approval, browser primitives, sheets and glTF."""
import copy
import json
import subprocess
import unittest
from pathlib import Path

from acs_plan_bridge import existing_geometry_verifier
from acs_plan_lock_binding import PlanLockWorkspace
from acs_plan_projection import project
from acs_plan_review import PlanError
from acs_site_features import access_findings, access_layout, survey
from test_site_features_3d import boxes, compile_gltf, overlap, plan_rect
from tools.generate_delivery_fixtures import fixtures

BRIEF = "Synthetic total canonical room area 192 square metres. مع سور ٢٫٤ م وبوابتين للمشاة وبوابة سيارات وموقفين"
ROOT = Path(__file__).resolve().parents[2]


def sample():
    model = fixtures()["villa"]
    for floor in model["floors"].values():
        for room in floor["rooms"]:
            room["rect"] = [room["rect"][0] + 3, room["rect"][1] + 4, *room["rect"][2:]]
    model["site"] = {"w": 20, "d": 25, "streets": ["E"], "boundary_wall": True, "boundary_wall_h": 2.4,
                     "features": [
                         {"kind": "gate", "id": "ped1", "name": "بوابة مشاة", "rect": [19.8, 3, .2, 1.2]},
                         {"kind": "gate", "id": "ped2", "name": "بوابة مشاة", "edge": "E", "span": [9, 10.2]},
                         {"kind": "gate", "id": "car", "name": "بوابة سيارات", "edge": "E", "x": 20, "width": 5.6},
                         {"kind": "parking", "name": "موقفان", "id": "lot", "rect": [13.8, 17.2, 5.5, 5.6],
                          "stalls": [[13.8, 17.2, 5.5, 2.8], [13.8, 20, 5.5, 2.8]]}]}
    return model


def propose(model, brief=BRIEF):
    ws = PlanLockWorkspace(existing_geometry_verifier)
    rev = ws.propose(model, brief=brief, requirements=[{"id": "area", "metric": "building_target_area_m2",
                     "expected": 192, "source": "requested", "evidence": "192"}],
                     expected_head=None, note="Synthetic boundary fixture")
    return ws, rev


class AccessContract(unittest.TestCase):
    def test_measured_and_compiled(self):
        model = sample()
        before = copy.deepcopy(model)
        plan = access_layout(model["site"])
        self.assertEqual(plan["problems"], [])
        self.assertEqual(len(plan["walls"]), 7)
        self.assertEqual([g["use"] for g in plan["gates"]], ["pedestrian", "pedestrian", "car"])
        self.assertEqual(len(plan["stalls"]), 2)
        self.assertEqual([g["width"] for g in survey(model["site"])[1]], [1.2, 1.2, 5.6])
        self.assertEqual(model, before)
        _, doc = compile_gltf(model)
        parts = boxes(doc)
        self.assertEqual(doc["scenes"][0]["extras"]["acs_site"]["access"], plan)
        walls = [box for name, box in parts.items() if name.startswith("SITE|boundary_wall|")]
        self.assertEqual(len(walls), 7)
        gates = [box for name, box in parts.items() if name.startswith("SITE|gate|")]
        self.assertEqual(len(gates), 3)
        self.assertEqual(sum(name.startswith("SITE|parking_stall|") for name in parts), 8)
        for wall in walls:
            self.assertAlmostEqual(wall[1][1]-wall[0][1], 2.4, places=4)
            self.assertFalse(any(overlap(plan_rect(wall), plan_rect(gate)) for gate in gates))
        self.assertAlmostEqual(sum(plan_rect(b)[2]*plan_rect(b)[3] for b in walls),
                               20*25 - 19.6*24.6 - .2*(1.2+1.2+5.6), places=4)

    def test_approval_and_projection(self):
        model = sample()
        ws, rev = propose(model)
        result = ws.review(rev.id)
        self.assertTrue(result["can_approve"], result["issues"])
        self.assertTrue(any(f["code"] == "SITE_BOUNDARY_ASSUMPTION" for f in result["advisories"]))
        self.assertNotIn("site_access", project(rev, 1))
        p = project(rev, 0)
        self.assertEqual(p["site_access"], access_layout(model["site"]))
        marks = json.loads(subprocess.check_output(["node", "--input-type=module", "-e", DRAW],
                           cwd=ROOT, input=json.dumps(p).encode()))
        self.assertEqual(marks["stalls"], p["site_access"]["stalls"])
        self.assertEqual(marks["walls"], [wall["rect"] for wall in p["site_access"]["walls"]])
        for gate, expected in zip(marks["gates"], [[20, 3, 20, 4.2], [20, 9, 20, 10.2], [20, 17.2, 20, 22.8]], strict=True):
            self.assertLess(max(abs(a-b) for a, b in zip(gate, expected)), .001)
        model["site"]["features"][0].update(width=1.5)
        ws, rev = propose(model)
        result = ws.review(rev.id)
        self.assertFalse(result["can_approve"])
        self.assertIn("SITE_GATE_NOT_MEASURED", [f["code"] for f in result["issues"]])

    def test_no_wall_and_missing_data(self):
        model = sample()
        site = model["site"]
        self.assertTrue(any(f["code"] == "SITE_BOUNDARY_UNWANTED" for f in access_findings(site, "بدون سور")))
        site["boundary_wall"] = False
        self.assertFalse(access_layout(site)["walls"])
        self.assertFalse(access_findings(site, "بدون سور"))
        self.assertFalse(access_findings(site, "ما أبي سور"))
        for words in ("سور خارجي", "أريد سورًا على حدود الأرض مع بوابات عند المداخل", "بسور حول الأرض"):
            self.assertIn("SITE_BOUNDARY_MISSING", [v["code"] for v in access_findings(site, words)])
        for words in ("جسور خارجية", "مع ممشى ١ م جهة السور.", "مسبح بمحاذاة السور"):
            self.assertFalse(access_findings(site, words))
        _, doc = compile_gltf(model)
        self.assertFalse(any(n["name"].startswith("SITE|boundary_wall|") for n in doc["nodes"]))
        missing = {f["code"] for f in access_findings({"w": 20, "d": 25}, BRIEF)}
        self.assertEqual(missing, {"SITE_BOUNDARY_MISSING", "SITE_GATES_PEDESTRIAN", "SITE_GATES_CAR", "SITE_STALL_COUNT"})
        site["boundary_wall"] = True
        site["boundary_wall_h"] = 1.2
        self.assertIn("SITE_BOUNDARY_MISMATCH", [f["code"] for f in access_findings(site, BRIEF)])
        self.assertFalse(any(f["severity"] == "error" for f in access_findings(site, BRIEF, advisory_only=True)))
        del site["boundary_wall_h"]
        self.assertIn("BOUNDARY_HEIGHT", access_layout(site)["problems"])

    def test_reference_gate_and_projected_rows_are_not_new_site_items(self):
        from test_floor_program import owner_model, rules
        from acs_plot_rules import stamp
        model = stamp(owner_model(), rules())
        site = model['site']
        report = access_findings(site, "موقفان متجاوران، المدخل قريب من بوابة المشاة", model=model)
        self.assertEqual([(r["code"], r["severity"]) for r in report], [("SITE_GATE_PROXIMITY", "advisory")])
        for brief, code in [("٣ مواقف", "SITE_STALL_COUNT"), ("بوابة مشاة", "SITE_GATES_PEDESTRIAN"),
                            ("سور ٢٫٤ م وموقفان", "SITE_STALL_COUNT")]:
            self.assertIn(code, [r["code"] for r in access_findings(site, brief, model=model)
                                 if r["severity"] == "error"])
        none = "بوابات السيارات: بدون بوابة سيارات."
        self.assertEqual(access_findings(site, none), [])
        self.assertIn("SITE_GATES_CAR", [r["code"] for r in access_findings(sample()["site"], none)])

    def test_numeric_cards_reach_approval_with_their_units_and_gate_types(self):
        # Generate the actual plain-text card answers, including older saved
        # answers with just a number. Change one requirement at a time.
        script = """
        import {decide} from './public/app/core/brief-decisions.mjs';
        const choice=(height,people,cars)=>[['boundary','أريد سورًا على حدود الأرض مع بوابات عند المداخل'],
          ['height',height],['people',people],['cars',cars]].reduce((s,[k,v])=>decide(s,k,v),
          'Synthetic total canonical room area 192 square metres.');
        console.log(JSON.stringify([choice('٢٫٤','۲','١'),choice('٣','٢','١'),
          choice('٢،٤','١','١'),choice('٢٫٤','٢','٠')]));
        """
        valid, taller, fewer, none = json.loads(subprocess.check_output(
            ["node", "--input-type=module", "-e", script], cwd=ROOT))
        for brief, issue in [
            (valid, None), (taller, "SITE_BOUNDARY_MISMATCH"), (fewer, "SITE_GATES_PEDESTRIAN"),
            (none, "SITE_GATES_CAR"), (valid.replace("2.4 م", "٣"), "SITE_BOUNDARY_MISMATCH"),
            (valid.replace("بوابتان للمشاة", "١"), "SITE_GATES_PEDESTRIAN"),
            (valid.replace("بوابة سيارات واحدة", "٢"), "SITE_GATES_CAR"),
        ]:
            with self.subTest(brief=brief):
                ws, rev = propose(sample(), brief)
                report = ws.review(rev.id)
                self.assertEqual(report["can_approve"], not issue, report["issues"])
                self.assertEqual([f["code"] for f in report["issues"]], [issue] if issue else [])

    def test_boundary_wording_and_unrelated_measurements(self):
        site = sample()["site"]
        def errors(brief, plot=site):
            return [r["code"] for r in access_findings(plot, brief) if r["severity"] == "error"]

        for text in ("سور خارجي بارتفاع ٣ م", "أبي سورًا على حدود الأرض بارتفاع ٣ م",
                     "ارتفاع السور: ٣ م.", "سياج ارتفاعه ٣٠٠ سم", "boundary wall height 3 m"):
            self.assertEqual(errors(text), ["SITE_BOUNDARY_MISMATCH"], text)
        for text in ("بيت بدون سياج", "ما أبي سور", "مابي سور", "ما أبغى سياج", "من غير سور", "أرض مفتوحة"):
            self.assertEqual(errors(text), ["SITE_BOUNDARY_UNWANTED"], text)
        for text in ("بيت ما أبغى بوابة سيارات", "بدون بوابه للمركبات", "عدد بوابات السيارات: ٢"):
            self.assertEqual(errors(text), ["SITE_GATES_CAR"], text)
        for text in ("بيت بسور و٣ مواقف", "فيلا مع سياج وموقفين"):
            self.assertIn("SITE_BOUNDARY_MISSING", errors(text, {}), text)
        for text in ("سور ٢٤٠٠ مم", "ارتفاع السور ٢٫٤ مترًا", "سور على حدود الأرض بارتفاع ٢٤٠ سم",
                     "سور مع بوابة سيارات عرضها ٣ م", "مستودع بسور وارتفاع صافٍ ١٠ م",
                     "المسبح على بعد ٣ م من السور", "أرض مفتوحة على شارعين"):
            self.assertEqual(errors(text), [], text)
        for text in ("بدون سياج للمسبح", "سور حول المسبح", "سور السطح بارتفاع ١ م", "سور حول الدرج"):
            self.assertEqual(errors(text), [], text)
            self.assertEqual(errors(text, {}), [], text)

    def test_partial_boundary_cannot_be_met_by_a_full_perimeter(self):
        model = sample()
        site = model["site"]
        for request in ("حدود الأرض: أريد سورًا جزئيًا.", "سور على ثلاث جهات", "سياج على جهتين",
                        "من غير سور أمامي", "partial boundary wall"):
            with self.subTest(request=request):
                ws, rev = propose(model, "Synthetic total canonical room area 192 square metres.\n" + request)
                report = ws.review(rev.id)
                found = [r for r in report["issues"] if r["code"] == "SITE_BOUNDARY_PARTIAL_FULL"]
                self.assertEqual(len(found), 1)
                approve = lambda *keys: ws.approve(rev.id, expected_head=rev.id, actor_label="t", confirmed=True,
                                                   acknowledge_concept_only=True, acknowledge_unmet=keys)
                if request.startswith("حدود الأرض:"):          # the page's own question: his answer holds
                    self.assertFalse(report["can_approve"] or found[0].get("ask"))
                    with self.assertRaises(PlanError):
                        approve()
                else:                                          # read in a sentence: asked before he approves
                    self.assertTrue(report["can_approve"])
                    with self.assertRaises(PlanError) as refused:
                        approve()
                    self.assertEqual(refused.exception.code, "UNMET_ACKNOWLEDGEMENT_REQUIRED")
                    self.assertEqual(len(approve(found[0]["ask"]["key"]).accepted), 1)
                self.assertFalse(any(r["severity"] == "error" for r in access_findings(site, request, True)))
                pending = access_findings(dict(site, boundary_wall=False), request)
                self.assertEqual([(r["code"], r["severity"]) for r in pending],
                                 [("SITE_BOUNDARY_PARTIAL_PENDING", "advisory")])
        for request in ("سور كامل", "ما أبي سور جزئي، أبي سور كامل", "مع سور و٣ بوابات"):
            self.assertFalse(any(r["severity"] == "error" for r in access_findings(site, request)))
            self.assertIn("SITE_BOUNDARY_MISSING", [r["code"] for r in access_findings({}, request)])

    def test_ground_room_obstruction_and_aliases(self):
        model = sample()
        gate = model["site"]["features"][2]
        gate["center"] = gate.pop("x")
        self.assertEqual(survey(model["site"])[1][2]["a"], [20., 17.2])
        model["floors"]["home"]["rooms"][0]["rect"] = [12, 14, 8, 8]
        codes = {f["code"] for f in access_findings(model["site"], BRIEF, model=model)}
        self.assertIn("SITE_BOUNDARY_ROOM", codes)
        self.assertIn("SITE_STALL_ROOM", codes)
        del gate["width"]
        self.assertEqual(len(survey(model["site"])[1]), 2)
        self.assertFalse(access_layout(model["site"])["walls"])

    def test_overlaps_and_missing_coordinates(self):
        for i, delta, code in [(1, {"span": [3.4, 5]}, "GATE_OVERLAP"), (2, {"x": 24}, "GATE_OUTSIDE"),
                               (1, {"span": [0, 2]}, "GATE_CORNER"), (3, {"stalls": 2}, "STALL_NOT_MEASURED"),
                               (3, {"stalls": [[13.8, 17.2, 5, 3]]*2}, "STALL_OVERLAP"),
                               (3, {"stalls": [[14, 22, 5, 4]]}, "STALL_OUTSIDE")]:
            site = sample()["site"]
            site["features"][i].update(delta)
            self.assertIn(code, access_layout(site)["problems"])
            self.assertIn("SITE_"+code, [f["code"] for f in access_findings(site, BRIEF) if f["severity"] == "error"])

    def test_conflict_message_locates_the_two_spans_without_moving_them(self):
        for side, label, start in (("W", "الغربي", "الشمالي"), ("E", "الشرقي", "الشمالي"),
                                   ("N", "الشمالي", "الغربي"), ("S", "الجنوبي", "الغربي")):
            with self.subTest(side=side):
                site = {"w": 26, "d": 34, "boundary_wall": True, "boundary_wall_h": 2.4,
                        "features": [{"kind": "gate", "edge": side, "span": span, "name": "same_name"}
                                     for span in ([15.4, 20], [3.5, 8.5], [11.8, 15.4])]}
                before = copy.deepcopy(site)
                self.assertFalse(access_layout(site)["walls"])
                note, = access_findings(site, "")
                self.assertEqual((note["code"], note["severity"]), ("SITE_GATE_OVERLAP", "error"))
                self.assertIn("الضلع " + label, note["message"])
                self.assertIn("الطرف " + start, note["message"])
                self.assertIn("من 11.8 إلى 15.4 م والثانية من 15.4 إلى 20 م", note["message"])
                self.assertNotIn("same_name", note["message"])
                self.assertEqual(access_findings(site, "", True)[0]["severity"], "advisory")
                self.assertEqual(site, before)
                site["features"][0]["span"] = [15, 20]
                self.assertIn("الثانية من 15 إلى 20 م", access_findings(site, "")[0]["message"])
                site["features"][0]["span"] = [16, 20]
                self.assertTrue(access_layout(site)["walls"])
                self.assertNotIn("SITE_GATE_OVERLAP", [f["code"] for f in access_findings(site, "")])


DRAW = """
const marks={walls:[],gates:[],stalls:[]};
class Element {
  constructor(tag){this.tag=tag;}
  setAttribute(k,v){this[k]=v;}
  append(el){
    const {x,y,width,height,x1,y1,x2,y2}=el;
    if(el['data-site-feature']==='boundary_wall')marks.walls.push([x,y,width,height].map(Number));
    if(el['data-site-feature']==='gate')marks.gates.push([x1,y1,x2,y2].map(Number));
    if(this['data-site-feature']==='parking-stalls'&&el.tag==='rect')marks.stalls.push([x,y,width,height].map(Number));
  }
}
const plan=new Element('svg');
globalThis.window=new EventTarget();
globalThis.document=Object.assign(new EventTarget(),{
  body:{classList:{contains:()=>false}},getElementById:id=>id==='cwPlan'?plan:null,
  createElementNS:(_,tag)=>new Element(tag)
});
const {drawSiteFeatures}=await import('./public/app/ui/connected-workspace.mjs');
let input='';
for await(const chunk of process.stdin.setEncoding('utf8'))input+=chunk;
const p=JSON.parse(input);
drawSiteFeatures(p.site,25,p.primitives.map(i=>i.rect_xz_m),p.site_access);
process.stdout.write(JSON.stringify(marks));
"""


if __name__ == "__main__":
    unittest.main(verbosity=2)
