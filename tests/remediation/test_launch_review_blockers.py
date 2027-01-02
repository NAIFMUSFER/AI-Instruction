"""Launch test round 1 (2026-12-02): the review and approval blockers.

Each case is the live revision the testers met, read by read-only SQL into
tests/remediation/fixtures/launch_r1/ (each file says which revision and what
was kept):

V-1  The villa «إطلاق-فيلا» V1 drew «موقف مظلل لسيارتين» as a site feature with
     two stalls [x, z, w, d]: the review said no parking was drawn and blocked
     approval for good, and the plan drew an unlabelled grey box.
P-1  The plan villa «إطلاق-مخطط» V4: four rooms «not reached» whose doors the
     designer wrote on one side of a shared wall (three twins the import could
     not place to the bit, one 2.55 m opening spanning the hall and the lobby).
P-4  The same project's V2: the designer proposed a smaller kitchen (5.75 -> 4.50)
     and store (4.00 -> 2.75) in building.json meta.room_sizes; the owner's sizes
     were on his drawing, not in his brief, so the proposals were dropped and
     approval did not wait for him.
W-3/V-3  «أضف باب تحميل خامس» and «كبّر المطبخ إلى 5 × 4 م» were blocked against
     the very rows the owner's request changed.
P-8  The designer report says «لا توجد ملاحظة مانعة» while the review blocks.
C-6  Both majlis rows were called «مقاس المجلس».
"""
import copy
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

import acs_agent_designer as D  # noqa: E402
import acs_brief_check as BC  # noqa: E402
import acs_designer_workspace as DW  # noqa: E402
import acs_residential_access as A  # noqa: E402
import acs_room_dimensions as RD  # noqa: E402
import acs_site_features as SITE  # noqa: E402
import acs_workspace_service as S  # noqa: E402
import acs_plan_bridge as B  # noqa: E402
from acs_plan_bridge import admit_bound_chat_edit_candidate, existing_geometry_verifier  # noqa: E402
from acs_plan_lock_binding import PlanLockWorkspace  # noqa: E402
from acs_plan_store import SQLitePlanStore  # noqa: E402
from acs_plan_store_port import SQLitePlanStoreAdapter  # noqa: E402

FIXTURES = HERE / "fixtures" / "launch_r1"
PROJECT = "11111111-1111-4111-8111-111111111111"
ACTOR = "22222222-2222-4222-8222-222222222222"
JOB = "33333333-3333-4333-8333-333333333333"
SOURCE = (ROOT / "public" / "app" / "ui" / "connected-workspace.mjs").read_text(encoding="utf-8")


def fixture(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def node():
    path = shutil.which("node")
    assert path is not None, "node runs the page's own functions"
    return path


def run_page(script, payload):
    """Runs ``script`` in node over the page's own site functions, with a stub SVG document."""
    result = subprocess.run([node(), "--input-type=module", "-e", script], cwd=ROOT, check=True,
                            input=json.dumps(payload).encode(), stdout=subprocess.PIPE)
    return json.loads(result.stdout)


# The page's site reader, its parking twin, its legend and its plan drawing, run
# with a stub document that records the SVG it is asked to draw.
PAGE = r"""
import fs from 'node:fs';
import {siteParking} from './public/app/core/site-reading.mjs';
import {drawSiteFeatures,siteLegend} from './public/app/ui/site-drawing.mjs';
const made=[];
const node=tag=>({tag,attrs:{},kids:[],textContent:'',setAttribute(k,v){this.attrs[k]=v;},append(c){this.kids.push(c);}});
const plan=node('svg');
globalThis.document={createElementNS:(ns,tag)=>{const n=node(tag);made.push(n);return n;},getElementById:id=>plan};
const input=JSON.parse(fs.readFileSync(0,'utf8'));
const out={parking:input.sites.map(site=>siteParking(site))};
if(input.draw){
  out.kinds=drawSiteFeatures(input.draw,40);
  out.legend=siteLegend(out.kinds);
  out.texts=made.filter(n=>n.tag==='text').map(n=>n.textContent);
  out.stalls=made.filter(n=>n.tag==='rect'&&n.attrs.fill==='none').map(n=>[n.attrs.x,n.attrs.y,n.attrs.width,n.attrs.height]);
}
process.stdout.write(JSON.stringify(out));
"""


class V1CarportIsParking(unittest.TestCase):
    def test_the_carport_and_its_stalls_count_as_the_two_stalls_asked_for(self):
        villa = fixture("villa_carport.json")
        self.assertEqual(BC._stalls(villa["model"]), (2, 2, []),
                         "two 3.0 x 5.4 bays drawn in a 6.2 x 5.6 carport: drawn and usable")
        blocking, _ = BC.check(villa["model"], villa["requirements"], villa["brief"])
        self.assertEqual([b for b in blocking if b["requirement_id"] == "brief-parking-count"], [],
                         "«لا توجد مواقف مرسومة» no longer blocks this villa")
        self.assertEqual(blocking, [], "nothing of this brief blocks V1")

    def test_carport_canopy_and_path_do_not_add_parking(self):
        site = {"w": 20, "d": 25, "features": [
            {"kind": "parking", "name": "موقف مظلل لسيارتين", "rect": [0, 0, 6, 6],
             "stalls": [[0, 0, 3, 6], [3, 0, 3, 6]]},
            {"kind": "canopy", "id": "carport_canopy", "name": "مظلة", "rect": [0, 0, 6, 6]},
            {"kind": "path", "name": "ممشى المواقف", "rect": [6, 0, 3, 6]}]}
        self.assertEqual(BC._stalls({"site": site, "levels": [], "floors": {}}), (2, 2, []))
        self.assertEqual(len(SITE.parking(site)), 1)
        self.assertEqual(run_page(PAGE, {"sites": [site]})["parking"], [SITE.parking(site)])
        self.assertFalse(SITE.site_plan(site)[1].get("parking"))
        # A measured stall still participates in the existing overlap checks.
        site["boundary_wall"] = False
        site["features"][1]["stalls"] = [[0, 0, 3, 6]]
        self.assertIn("STALL_OVERLAP", SITE.access_layout(site)["problems"])

    def test_stalls_too_small_for_their_surface_still_say_so(self):
        site = {"w": 20, "d": 30, "features": [{"id": "carport", "kind": "paving", "name": "موقف",
                                                "rect": [0, 0, 5.0, 5.0], "stalls": [[0, 0, 2.5, 5.0], [2.5, 0, 2.5, 5.0]]}]}
        model = {"site": site, "levels": [], "floors": {}}
        drawn, usable, short = BC._stalls(model)
        self.assertEqual((drawn, usable), (2, 0), "a 5.0 m deep surface holds no 5.5 m stall")
        self.assertEqual(short, [(2.5, 5.0), (2.5, 5.0)])
        site["features"][0]["stalls"] = [{"rect": [0, 0, 2.5, 5.5]}, {"rect": [2.5, 0, 2.5, 5.5]}]
        site["features"][0]["rect"] = [0, 0, 5.0, 5.5]
        self.assertEqual(BC._stalls(model)[:2], (2, 2), "stalls written as objects with a rect are read too")

    def test_the_page_reads_the_same_parking_and_names_it_on_the_plan(self):
        villa = fixture("villa_carport.json")
        site = villa["model"]["site"]
        sites = [site, {"parking": [{"name": "مواقف الزوار", "rect": [0, 0, 5, 5.5], "bays": 2.0}],
                        "features": [{"id": "truck_parking", "rect": [0, 0, 20, 10]},
                                     {"name": "موقف", "stalls": [[1, 1, 2.5, 5.5], {"rect": [4, 1, 2.5, 5.5]}, [0, 0, -1, 2]]},
                                     {"role": "garage", "rect": [0, 0, True, 2]}, "carport", None]},
                 None, [], {"features": "carport"},
                 {"w": 24, "d": 30,
                  "features": [{"kind": "gate", "name": "فتحة المواقف الغربية", "edge": "N",
                                "rect": [0.8, 0, 10.4, 0.2]},
                               {"kind": "gate", "name": "Parking entrance", "rect": [15, 0, 6, 0.2]},
                               {"kind": "parking", "rect": [0.8, 0, 2.6, 5.5], "bays": 1},
                               {"kind": "path", "name": "ممر مشاة أمام المواقف", "rect": [0.8, 5.5, 10.4, 1]}],
                  "gates": [{"name": "Parking entrance", "rect": [3, 0, 2, 0.2]}]}]
        page = run_page(PAGE, {"sites": sites, "draw": site})
        self.assertEqual(page["parking"], json.loads(json.dumps([SITE.parking(s) for s in sites])),
                         "acs_site_features.parking and the page's siteParking read the same parking")
        self.assertEqual(len(page["parking"][-1]), 1, "gates named after parking and paths add no stall")
        self.assertEqual(BC._stalls({"site": sites[-1], "levels": [], "floors": {}})[:2], (1, 1))
        self.assertEqual(page["parking"][0], [{"name": "موقف مظلل لسيارتين", "rect": [12.9, 0.2, 6.2, 5.6],
                                               "stalls": [[13, 0.3, 3, 5.4], [16, 0.3, 3, 5.4]], "bays": None}])
        self.assertIn("موقف مظلل لسيارتين", page["texts"], "the carport is named on the plan")
        self.assertEqual(len(page["stalls"]), 2, "its two stalls are outlined")
        self.assertIn("parking", page["kinds"])
        self.assertIn("المواقف بالرمادي الداكن", page["legend"], "the legend explains the grey")
        self.assertIn("سطح المسبح والتراس بالبيج", page["legend"], "and the beige of the pool deck")
        self.assertNotIn("الممرات والأرضيات المرصوفة", page["legend"].split("المواقف")[0])


def door_twins(building):
    return {(r["id"], d["id"], d["edge"], d["offset"], d["width"]) for f in building["floors"].values()
            for r in f["rooms"] for d in r.get("doors") or [] if d["id"].endswith("_twin")}


class P1OneSidedDoors(unittest.TestCase):
    def test_every_room_of_the_live_plan_is_reached_through_its_doors_as_drawn(self):
        model = fixture("plan_v4_doors.json")["model"]
        self.assertEqual(A.issues_as_drawn(model), [],
                         "bedroom_2, bathroom_1, bathroom_2 and stair_w are reached as the designer drew them")
        model["floors"]["level_0"]["rooms"] = [r for r in model["floors"]["level_0"]["rooms"]
                                               if r["id"] != "level_0_lobby_1"]
        stair = next(r for r in model["floors"]["level_0"]["rooms"] if r["id"] == "level_0_stair_w")
        self.assertEqual(stair["doors"][0]["width"], 2.55)
        self.assertEqual(A.issues_as_drawn(model), [], "the stair's opening reaches the hall when the lobby is gone")
        stair["doors"][0]["offset"], stair["doors"][0]["width"] = 1.6, 2.0     # 0.45 m of it on the hall
        self.assertIn("level_0_stair_w", {i["room_ref"][1] for i in A.issues_as_drawn(model)},
                      "an opening that leaves less than 0.6 m on its neighbour is no way through")

    def test_the_import_pairs_the_same_doors_so_the_two_agree(self):
        building = D.normalise_building(fixture("plan_v4_doors.json")["model"])
        rooms = {r["id"]: r for r in building["floors"]["level_0"]["rooms"]}
        self.assertEqual({(rid, edge) for rid, _, edge, _, _ in door_twins(building)},
                         {("level_0_bedroom_1", "E"), ("level_0_living_1", "W"), ("level_0_lobby_1", "W")})
        bath, twin = rooms["level_0_bathroom_1"]["doors"][0], rooms["level_0_bedroom_1"]["doors"][1]
        self.assertEqual(twin["id"], "d1_twin")
        self.assertEqual(rooms["level_0_bathroom_1"]["rect"][1] + bath["offset"],
                         rooms["level_0_bedroom_1"]["rect"][1] + twin["offset"],
                         "one centre to the last bit (4.1 + 2.7 is never 2.1 + o: both moved 1e-15 m)")
        self.assertAlmostEqual(bath["offset"], 2.7, places=12)
        living = next(d for d in rooms["level_0_living_1"]["doors"] if d["id"].endswith("_twin"))
        lobby = next(d for d in rooms["level_0_lobby_1"]["doors"] if d["id"].endswith("_twin"))
        self.assertEqual((living["kind"], living["width"], lobby["width"]), ("opening", 0.95, 1.6),
                         "the stair's opening, cut to the part each neighbour holds")
        # Two doors stay one-sided: their walls are 1e-15 m apart (2.1 + 5.2 against
        # 7.3), so a twin would give the 3D a second leaf. The compiler opens the wall
        # behind from the door's room, and the review reads them by the same rule.
        self.assertEqual(A.issues_as_drawn(building), [])
        review = copy.deepcopy(building)
        self.assertEqual(A.mirror_shared_doors(review, exact=False), 2)
        self.assertEqual({(rid, edge) for rid, _, edge, _, _ in door_twins(review)} - {
            (rid, edge) for rid, _, edge, _, _ in door_twins(building)},
            {("level_0_corridor_1", "N"), ("level_0_bedroom_2", "W")})
        self.assertEqual(A.mirror_shared_doors(building), 0, "never twice")

    def test_the_review_reads_a_leafless_opening_as_the_compiler_does(self):
        """One reading in one place: the review's module kept a copy of it until 26 Dec 2026."""
        import acs_geometry_contract as G
        self.assertIs(A.open_passage, G.open_passage)
        cases = [{"kind": "opening", "width": 1.0}, {"width": 2.55}, {"width": 2.55, "kind": "sliding"},
                 {"width": 3.0, "material": "glass"}, {"leaf": False, "width": 0.9}, {"name": "فتحة"},
                 {"width": 0.9}, None, {"width": True}, {"width": 2.5, "type": "Garage door"}]
        self.assertEqual([G.open_passage(c) for c in cases], [True, True, False, False, True, True, False, False, False, False])

    def test_the_3d_of_the_imported_plan_keeps_one_leaf_per_door(self):
        import acs_compiler as C
        building = D.normalise_building(fixture("plan_v4_doors.json")["model"])

        def leaves(model):
            with tempfile.TemporaryDirectory() as tmp:
                C.compile_building(model, str(Path(tmp) / "m.gltf"))
                nodes = json.loads((Path(tmp) / "m.gltf").read_text(encoding="utf-8"))["nodes"]
            return sorted(n["name"] for n in nodes if str(n.get("name", "")).startswith("DOOR|"))
        unmirrored = copy.deepcopy(building)
        for room in unmirrored["floors"]["level_0"]["rooms"]:
            room["doors"] = [d for d in room["doors"] if not d["id"].endswith("_twin")]
        self.assertEqual(len(leaves(building)), len(leaves(unmirrored)), "twins add no door leaf")


class FlatsReadThroughTheirDoorsAsDrawn(unittest.TestCase):
    """Live 2026-12-25: a design of six flats could not be approved. Its rooms ended at
    5.6 + 3.3 = 8.899999999999999 and the next began at 8.9, so the import left six doors on
    their own room alone, and the review, which pairs them for every other building, did
    not for flats: fifteen rooms «with no way in» whose doors are on the plan. Two
    records of one door that do not meet stay a fault (test_workspace_recovery.py)."""

    def flats(self):
        def door(edge, offset, width=0.9, **more):
            return dict({"id": "d1", "edge": edge, "offset": offset, "width": width, "height": 2.1}, **more)

        def room(rid, role, rect, doors, unit=None):
            made = {"id": rid, "name": rid, "role": role, "rect": rect, "doors": doors, "windows": [], "objects": []}
            return dict(made, unit_id=unit) if unit else made
        rooms = [room("lobby", "lobby", [4.6, 5.6, 2, 5], [door("N", 1, 1.2)])]
        for unit, x, way in (("A", 0, "E"), ("B", 6.6, "W")):
            rooms += [room(unit + "_living", "living", [x, 5.6, 4.6, 3.3], [door("S", 2)], unit),
                      room(unit + "_hall", "entrance", [x, 8.9, 4.6, 1.7], [door(way, 0.85, 1)], unit),
                      room(unit + "_bed", "bedroom", [x, 10.6, 4.6, 3.4], [door("N", 2)], unit)]
        return {"meta": {"name": "flats", "type": "apartments"}, "wall_t": 0.2, "wall_h": 3, "floor_height": 3.2,
                "site": {"w": 15, "d": 20, "streets": ["N"]}, "floors": {"level_0": {"rooms": rooms}},
                "levels": [{"id": "L0", "name": "L0", "index": 0, "template": "level_0"}]}

    def unreached(self, building):
        return {i["room_ref"][1] for i in A.issues_as_drawn(building)}

    def test_walls_one_bit_apart_do_not_cut_a_flat_from_its_doors(self):
        self.assertNotEqual(5.6 + 3.3, 8.9)
        building = D.normalise_building(self.flats())
        self.assertEqual({i["room_ref"][1] for i in A.issues(building)}, {"A_living", "B_living"},
                         "the import leaves these two doors on one side, for the 3D's single leaf")
        kept = copy.deepcopy(building)
        self.assertEqual(self.unreached(building), set())
        self.assertEqual(building, kept, "the review changes a copy")
        verdict = existing_geometry_verifier(building)
        self.assertNotIn("RESIDENTIAL_ACCESS_DISCONNECTED", json.dumps(verdict, ensure_ascii=False, default=str))

    def test_two_records_of_one_door_that_do_not_meet_are_still_told(self):
        apart = self.flats()
        rooms = {r["id"]: r for r in apart["floors"]["level_0"]["rooms"]}
        rooms["A_hall"]["doors"].append({"id": "d2", "edge": "S", "offset": 2.4, "width": 0.9, "height": 2.1})
        self.assertEqual(rooms["A_hall"]["rect"][1] + rooms["A_hall"]["rect"][3], rooms["A_bed"]["rect"][1])
        self.assertIn("A_bed", self.unreached(apart), "the bedroom's door is 0.4 m from the hall's")
        # Clear of each other they are two doors, each cut through the wall on every sheet and in the
        # 3D, as the designer import and every building without flats already read them (25 Dec 2026).
        rooms["A_hall"]["doors"][-1]["offset"] = 3.4
        self.assertNotIn("A_bed", self.unreached(apart))

    def test_a_room_with_no_door_and_a_flat_entered_through_another_are_still_told(self):
        shut = D.normalise_building(self.flats())
        rooms = {r["id"]: r for r in shut["floors"]["level_0"]["rooms"]}
        rooms["A_living"]["doors"] = []
        self.assertEqual(self.unreached(shut), {"A_living"})
        through = self.flats()
        rooms = {r["id"]: r for r in through["floors"]["level_0"]["rooms"]}
        rooms["lobby"]["rect"], rooms["lobby"]["doors"] = [4.6, 5.6, 2, 3.3], [rooms["lobby"]["doors"][0]]
        rooms["B_hall"]["rect"] = [4.6, 8.9, 6.6, 1.7]              # flat B's hall runs to flat A's
        rooms["B_hall"]["doors"] = []
        rooms["A_hall"]["doors"] = [{"id": "d1", "edge": "E", "offset": 0.85, "width": 1, "height": 2.1}]
        self.assertTrue({"B_hall", "B_living", "B_bed"} <= self.unreached(D.normalise_building(through)),
                        "a door into the next flat is no entrance to either")


class P4ProposedSizes(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        db = SQLitePlanStore(Path(self.temp.name) / "p.sqlite3")
        db.create_project(PROJECT, owner_id=ACTOR)
        self.store = SQLitePlanStoreAdapter(db)
        self.case = fixture("plan_v2_proposed.json")

    def building(self):
        building = copy.deepcopy(self.case["model"])
        building["meta"]["room_sizes"] = copy.deepcopy(self.case["room_sizes"])
        return building

    def test_the_designers_proposals_become_rows_held_against_his_drawn_sizes(self):
        rows = copy.deepcopy(self.case["requirements"])
        RD.proposals(self.building(), rows)
        drawn = [r for r in rows if r.get("source_id") == RD.DRAWN_SOURCE]
        self.assertEqual([(r["room_id"], r["sides"], r["proposed"]) for r in drawn],
                         [("level_0_kitchen_1", [5.75, 5.0], [4.5, 5.0]), ("level_0_store_1", [4.0, 1.8], [2.75, 1.8])])
        self.assertEqual([r["evidence"] for r in drawn], ["مكتوب على مخططك: مطبخ 5.75 × 5.00",
                                                           "مكتوب على مخططك: مستودع 4.00"])
        blocking, _ = BC.check(self.building(), rows, self.case["brief"])
        kitchen = next(b["message"] for b in blocking if b["requirement_id"] == drawn[0]["id"])
        self.assertTrue(kitchen.startswith("مقاس مقترح — مقاس المطبخ: طلبتَ 5.75 × 5 م صافٍ"), kitchen)
        self.assertIn("المقترح 4.5 × 5 م صافٍ", kitchen, "the proposed size against the written one")
        store = next(b["message"] for b in blocking if b["requirement_id"] == drawn[1]["id"])
        self.assertIn("طلبتَ العرض 4 م صافٍ", store)

    def test_approval_waits_for_the_owners_yes_to_each_proposed_size(self):
        row = {"id": JOB, "expected_head": None, "resume_command": {"brief": self.case["brief"], "action": "design"}}
        head = DW.admit(self.store, PROJECT, ACTOR, row, self.building())
        view = S.view(self.store, PROJECT, ACTOR)
        sized = [f for f in view["review_findings"] if f.get("room_size")]
        self.assertEqual([(f["room_size"], f.get("accept_design_value")) for f in sized],
                         [("proposed", True), ("proposed", True)],
                         "each offers «أوافق على المقاس المقترح»")
        self.assertFalse(S.workspace(self.store, PROJECT, ACTOR).review(head)["can_approve"])
        kitchen = sized[0]["requirement_id"]
        result = S.accept_design_value(self.store, PROJECT, ACTOR,
                                       {"action": "accept_design_value", "expected_head": head,
                                        "requirement_id": kitchen, "confirmed": True})
        after = S.view(self.store, PROJECT, ACTOR, result["head"])
        self.assertNotIn(kitchen, {f["requirement_id"] for f in after["review_findings"]})
        self.assertEqual(len([f for f in after["review_findings"] if f.get("room_size")]), 1, "the store still waits")
        self.assertIn("قرار المالك في المراجعة (بدل 5.75 × 5 م صافٍ بين الوجوه الداخلية للجدران): مقاس المطبخ: "
                      "4.5 × 5 م صافٍ", after["brief"])


def lock_workspace(model, brief, requirements):
    ws = PlanLockWorkspace(verifier=existing_geometry_verifier)
    first = ws.propose(copy.deepcopy(model), brief=brief, requirements=copy.deepcopy(requirements),
                       expected_head=None, note="V1")
    return ws, first


def mismatches(review, rid):
    return [i for i in review["issues"] if i.get("code") == "REQUIREMENT_MISMATCH" and i.get("requirement_id") == rid]


class W3V3ChatChangesTheRequest(unittest.TestCase):
    def villa(self):
        case = fixture("villa_carport.json")
        candidate = copy.deepcopy(case["model"])
        for room in candidate["floors"]["level_0"]["rooms"]:
            room["rect"] = case["v2"]["rects"].get(room["id"], room["rect"])
        return case, candidate

    def test_the_kitchen_asked_for_in_the_chat_is_the_new_kitchen_row(self):
        case, candidate = self.villa()
        ws, first = lock_workspace(case["model"], case["brief"], case["requirements"])
        self.assertEqual(mismatches(ws.review(first.id), "brief-room-size-m-3"), [])
        notes = [{"text": case["v2"]["note"] + "\nمعرّف متابعة التعديل: task:a344fbf1-c041-442c-958b-f8f6a081b95d"}]
        edited = admit_bound_chat_edit_candidate(ws, notes, expected_head=first.id, candidate=candidate)
        self.assertEqual(mismatches(ws.review(edited.id), "brief-room-size-m-3"), [],
                         "«طلبتَ 4.5 × 4» no longer blocks the 5 × 4 kitchen the owner asked for")
        row = next(r for r in json.loads(edited.requirements_json) if r["id"] == "brief-room-size-m-3")
        self.assertEqual((row["sides"], row["source_id"], row["shown"]),
                         ([5.0, 4.0], BC.CHAT_SOURCE, "5 × 4 م صافٍ بين الوجوه الداخلية للجدران"))
        self.assertEqual(edited.brief[row["source_span"]["start"]:row["source_span"]["end"]], row["evidence"])
        self.assertTrue(edited.brief.endswith("\n" + BC.CHAT_LEAD + " (بدل 4.5 × 4 م صافٍ بين الوجوه الداخلية للجدران): "
                                              "مقاس المطبخ: 5 × 4 م صافٍ بين الوجوه الداخلية للجدران"))
        self.assertTrue(edited.model["meta"]["assumptions"][0].startswith(B.CHAT_FOLLOWED_LEAD + "مقاس المطبخ من 4.5 × 4"))
        others = {r["id"]: r for r in json.loads(edited.requirements_json)}
        self.assertEqual(others["brief-room-size-m"], case["requirements"][2], "the other rows are as they were")

    def test_the_fifth_dock_asked_for_in_the_chat_is_the_new_dock_count(self):
        case = fixture("warehouse_docks.json")
        candidate = copy.deepcopy(case["model"])
        candidate["floors"]["level_0"]["rooms"][0]["docks"][0]["count"] = case["v2"]["dock_count"]
        ws, first = lock_workspace(case["model"], case["brief"], case["requirements"])
        self.assertEqual(mismatches(ws.review(first.id), "brief-dock-count"), [])
        edited = admit_bound_chat_edit_candidate(ws, [{"text": case["v2"]["note"]}], expected_head=first.id,
                                                 candidate=candidate)
        self.assertEqual(mismatches(ws.review(edited.id), "brief-dock-count"), [],
                         "«طلبتَ 4، وفي التصميم 5» no longer blocks the fifth dock the owner asked for")
        row = next(r for r in json.loads(edited.requirements_json) if r["id"] == "brief-dock-count")
        self.assertEqual((row["expected"], row["shown"], row["evidence"]), (5, "5", "عدد أرصفة التحميل: 5"))

    def test_a_request_that_keeps_the_requirements_or_says_nothing_of_a_row_changes_none(self):
        case, candidate = self.villa()
        rows = case["requirements"]
        fix = "عالج الملاحظة التالية مع الحفاظ على المتطلبات المؤكدة والأقفال وعدم حذف الغرف: كبّر المطبخ إلى 5 × 4 م"
        self.assertEqual(BC.follow_chat_request(case["model"], candidate, case["brief"], rows, fix)[1:], (rows, []))
        self.assertEqual(BC.follow_chat_request(case["model"], candidate, case["brief"], rows, "انقل المطبخ شرقًا")[2], [])
        brief, rows2, changes = BC.follow_chat_request(case["model"], candidate, case["brief"], rows,
                                                       "كبّر المطبخ من 4.5 × 4 إلى 5 × 4 م")
        self.assertEqual(changes[0][2], "5 × 4 م صافٍ بين الوجوه الداخلية للجدران", "the new size, not the old one")
        # A size for one of several bedrooms of one row is not that row.
        self.assertEqual(BC.follow_chat_request(case["model"], candidate, case["brief"], rows,
                                                "كبّر غرفة النوم إلى 5 × 4")[2], [])
        warehouse = fixture("warehouse_docks.json")
        same = copy.deepcopy(warehouse["model"])
        self.assertEqual(BC.follow_chat_request(warehouse["model"], same, warehouse["brief"], warehouse["requirements"],
                                                warehouse["v2"]["note"])[2], [], "no dock added: the row stays")


class P8TheReviewDecides(unittest.TestCase):
    def test_the_report_viewer_says_the_review_is_acs_own(self):
        script = ("import {reportLead} from './public/app/ui/design-report.mjs';"
                  "process.stdout.write(JSON.stringify([reportLead([{code:'X'},{code:'Y',severity:'advisory'}]),"
                  "reportLead([]),reportLead(undefined)]));")
        lead, empty, missing = json.loads(subprocess.run([node(), "--input-type=module", "-e", script], cwd=ROOT, check=True,
                                                         stdout=subprocess.PIPE).stdout)
        self.assertIn("مراجعة ACS («ملاحظات المراجعة») فحص مستقل", lead)
        self.assertIn("فالمرجع المراجعة", lead)
        self.assertTrue(lead.endswith("ملاحظة واحدة تحتاج إصلاحًا."), lead)
        self.assertEqual(empty, missing)
        self.assertNotIn("تحتاج إصلاحًا.", empty)
        self.assertIn("findings:state?.review_findings", SOURCE)
        self.assertIn("el('p',reportLead(findings),box,'cw-report-lead')",
                      (ROOT / "public" / "app" / "ui" / "design-report.mjs").read_text(encoding="utf-8"))

    def test_the_designer_runs_the_reach_check_the_review_runs(self):
        self.assertIn("issues_as_drawn(b)", D.CHECKS_README)


class C6RowNames(unittest.TestCase):
    def test_two_majlis_rows_keep_their_own_names(self):
        brief = fixture("villa_carport.json")["brief"]
        labels = [r["label"] for r in BC.extract(brief) if r["metric"] == "stated_room_size_m"]
        self.assertEqual(labels, ["مقاس مجلس رجال", "مقاس مجلس نساء", "مقاس المطبخ", "مقاس غرفة النوم الرئيسية",
                                  "مقاس غرفة النوم", "مقاس صالة عائلية"])


if __name__ == "__main__":
    unittest.main()
