"""One building, one set of facts, whatever file a customer opens (audit of 25 Dec 2026).

For nine synthetic buildings, one of each kind (facts_buildings.py), this makes every file
the product makes without a paid request, reads the plain facts back OUT OF those files
(output_readers.py, which knows the file formats and nothing of the product), and fails when
two of them disagree, or when one stops stating a fact it states today.

What is not compared, and why, is in GAPS. A gap closed by a later change is moved from
GAPS to STATES; nothing is taken out of STATES to make a red run green.

Run: ACS_ENV=test PYTHONPATH=.:tests/remediation python3 tests/remediation/test_same_facts_everywhere.py
"""
import contextlib
import copy
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools"), str(ROOT / "tests/remediation")]

import acs_brief_judge as J  # noqa: E402
import acs_designer_draw as DD  # noqa: E402
import acs_report_facts as RF  # noqa: E402
import facts_buildings as FB  # noqa: E402
import output_readers as R  # noqa: E402
from acs_core_align import core_kind  # noqa: E402
from acs_plan_cad_export import export_approved_cad  # noqa: E402
from acs_plan_handoff import compile_approved_baseline  # noqa: E402
from acs_plan_ifc_export import export_approved_ifc  # noqa: E402
from acs_plan_obj_export import export_approved_obj  # noqa: E402
from acs_plan_pdf_export import export_approved_pdf  # noqa: E402

# Which file states which fact. Each must state it for every storey of every building here.
STATES = {
    "storeys": "plan report judge svg dxf pdf ifc gltf kit_dxf kit_glb",
    "storey": "plan report judge svg dxf pdf ifc kit_dxf",
    "level": "plan ifc gltf kit_dxf kit_glb",
    "plot": "plan report judge svg dxf kit_dxf",
    "rooms": "plan report judge svg ifc kit_dxf",
    "words": "plan report judge svg dxf pdf ifc kit_dxf",
    "size": "report judge svg ifc kit_dxf",
    "area": "report judge svg ifc kit_dxf",
    "areas": "report judge svg pdf ifc kit_dxf",
    "built area": "report svg pdf",
    "stairs": "plan svg dxf ifc gltf obj kit_dxf",
    "lifts": "plan svg dxf",
    "doors": "plan ifc gltf obj kit_dxf",
    "ways": "plan svg dxf",
    "windows": "plan svg dxf ifc gltf obj kit_dxf kit_glb",
    "stalls outside": "report judge",
    "stalls in": "plan report judge",
    "stalls in by one": "plan kit_dxf",
    "stalls drawn": "plan svg dxf ifc gltf",
    "gates": "plan svg dxf gltf obj kit_dxf",
    "site": "plan judge kit_dxf",
    "pool": "plan svg dxf gltf obj",
    "green": "plan svg dxf gltf obj",
    "wall": "svg dxf ifc gltf obj kit_dxf",
    "column": "plan ifc gltf obj",
    "stall": "plan gltf obj",
    "rack": "plan gltf obj",
    "lane": "plan gltf obj",
    "station": "plan gltf obj",
    "furniture": "plan gltf obj",
    "things": "plan kit_dxf kit_glb",
}

GAPS = """
heights lane   how high a wall, a door's head, a slab and a parapet are, and which way a door opens
drawings       the façades are not in the DXF; the PDF's lines are not read (they are the SVG's)
pictures       the designer's sheets and outside views are images: what goes into them is held
               to the report by test_plain_facts.py, not read back from the picture
review         writes no numbers here (these buildings are sound): the storeys and stalls its
               notes name are held to the report by test_plain_facts.py
IFC            holds no lift of its own (the lift is a space and a hole in the slabs), and no rack,
               lane, station or furniture: its receipt says so
3D files       hold no name of a room or a storey, only their ids and indexes
stalls         a car park stated as a count, not stall by stall, is counted in words and drawn by none;
               the approved sheets, the PDF and the IFC draw no thing that stands in a room, so the
               stalls of a basement are drawn by the 3D files and the designer's drawings alone
"""

# How far two files may differ: they round, they do not disagree.
PLACE, ACROSS, WIDTH, SIZE = 0.05, 0.16, 0.03, 0.0101         # ACROSS: a door is drawn on either face of its wall
ONE_DECIMAL = {"judge", "kit_dxf"}


def make(kind, folder):
    """Every free file of one building: {source: its facts}."""
    model = FB.KINDS[kind]()
    ws, rid = FB.approved(model)
    kit = DD.Design(copy.deepcopy(model))
    kit_model = DD.build_model(kit)
    with contextlib.redirect_stdout(io.StringIO()):
        for name, export in (("a.svg", lambda p: export_approved_cad(ws, rid, "all", p)), ("a.dxf", lambda p: export_approved_cad(ws, rid, "all", p)),
                             ("a.pdf", lambda p: export_approved_pdf(ws, rid, p)), ("a.ifc", lambda p: export_approved_ifc(ws, rid, p)),
                             ("a.gltf", lambda p: compile_approved_baseline(ws, rid, p)), ("obj.zip", lambda p: export_approved_obj(ws, rid, p)),
                             ("kit.dxf", lambda p: DD.write_dxf(kit, str(p))), ("kit.glb", lambda p: DD.write_glb(kit, kit_model, str(p)))):
            export(folder / name)
    (folder / "report.md").write_text(RF.facts_markdown(model), encoding="utf-8")
    (folder / "judge.txt").write_text(J.facts(model), encoding="utf-8")
    return read(model, folder)


def read(model, folder):
    text = lambda name: (folder / name).read_text(encoding="utf-8")
    return {"plan": R.read_plan(model), "report": R.read_report(text("report.md")), "judge": R.read_judge(text("judge.txt")),
            "svg": R.read_svg(text("a.svg")), "dxf": R.read_dxf(folder / "a.dxf"), "pdf": R.read_pdf(folder / "a.pdf"),
            "ifc": R.read_ifc(text("a.ifc")), "gltf": R.read_gltf((folder / "a.gltf").read_bytes()),
            "obj": R.read_obj(folder / "obj.zip", sorted(level["index"] for level in model["levels"])),
            "kit_dxf": R.read_kit_dxf(folder / "kit.dxf"), "kit_glb": R.read_kit_glb((folder / "kit.glb").read_bytes())}


def same(fact, a, b, rounded):
    if isinstance(a, (int, float)) and not isinstance(a, bool):
        return abs(a - b) <= (0.0501 if rounded and fact in ("area", "areas") else SIZE)
    if isinstance(a, str) or not a or isinstance(a, list) and isinstance(a[0], str):
        return a == b
    if isinstance(a, tuple):
        if isinstance(a[0], str):              # an opening: the way it runs, its middle, its wall, its width
            return a[0] == b[0] and all(abs(p - q) <= tol for p, q, tol in zip(a[1:], b[1:], (PLACE, ACROSS, WIDTH)))
        return all(abs(p - q) <= (PLACE if len(a) == 4 else SIZE) for p, q in zip(a, b))
    if len(a) != len(b):
        return False
    left = list(b)
    for one in a:                              # each has its own partner, in whatever order the files list them
        partner = next((other for other in left if same(fact, one, other, rounded)), None)
        if partner is None:
            return False
        left.remove(partner)
    return True


def disagreements(facts):
    """[(fact, place, one source, its value, the other, its value)]; None is «says nothing»."""
    out = []
    for fact, sources in STATES.items():
        sources = sources.split()
        for place in sorted({p for s in sources for f, p in facts[s] if f == fact}, key=str):
            said = {s: facts[s].get((fact, place)) for s in sources}
            first = next(s for s in sources if said[s] is not None)
            for source in sources:
                silent = said[source] is None and source != "plan"           # a plan may leave a name to the product
                if silent or said[source] is not None and not same(fact, said[first], said[source], bool({first, source} & ONE_DECIMAL)):
                    out.append((fact, place, first, said[first], source, said[source]))
    return out


class SameFactsEverywhere(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.facts = {}
        for kind in FB.KINDS:
            (Path(cls.folder.name) / kind).mkdir()
            cls.facts[kind] = make(kind, Path(cls.folder.name) / kind)

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def test_every_file_states_the_same_facts(self):
        for kind, facts in self.facts.items():
            with self.subTest(kind=kind):
                found = disagreements(facts)
                if found:
                    self.fail("\n" + "\n".join("%s · %s %s: %s says %s, %s says %s" % ((kind,) + row) for row in found))

    def test_one_stair_is_in_every_file_whatever_its_hidden_ids(self):
        """26 December 2026: a stair approved as one, with two hidden ids or a few centimetres between
        its storeys, was drawn on the sheets; the U stair ACS writes was missing from the 3D and the files."""
        from acs_stairs import with_default_stairs
        for drawn in (False, True):
            model = FB.flats()
            for template, z in (("ground", 4), ("typical", 4.05)):
                stair = next(r for r in model["floors"][template]["rooms"] if r["role"] == "stairs")
                stair.update(core_id="core_of_" + template, rect=[12, z, 3, 10 - z])
            if drawn:
                model, report, _ = with_default_stairs(model)
                self.assertEqual(report["generated_connections"], 2)
            with self.subTest(u_stair=drawn), tempfile.TemporaryDirectory() as folder:
                FB.KINDS["one stair"] = lambda: copy.deepcopy(model)
                try:
                    facts = make("one stair", Path(folder))
                finally:
                    del FB.KINDS["one stair"]
                for source in STATES["stairs"].split():
                    self.assertEqual([facts[source][("stairs", i)] for i in range(3)], [1, 1, 0], source)

    def test_a_door_its_two_rooms_state_apart_is_one_door_in_every_file(self):
        """25 December 2026: 1 m in one room and 0.8 m in the other, or two records 1 cm apart, passed the
        review as one door and stood in the IFC, the 3D and the sheets as two, one over the other."""
        sources = {"svg": "ways", "dxf": "ways", "ifc": "doors", "gltf": "doors", "obj": "doors", "kit_dxf": "doors"}
        sound = {s: self.facts["flats"][s][(fact, 1)] for s, fact in sources.items()}
        for name, by, width in (("1 cm", .01, .9), ("5 cm", .05, .9), ("two widths", 0, .7), ("one jamb", .1, .7)):
            model = FB.flats()
            rooms = {r["id"]: r for r in model["floors"]["typical"]["rooms"]}
            door = rooms["w_bed"]["doors"][0]
            door.update(offset=door["offset"] + by, width=width)
            saved = copy.deepcopy(model)
            FB.KINDS["one door"] = lambda: model
            try:
                with self.subTest(name), tempfile.TemporaryDirectory() as folder:
                    facts = make("one door", Path(folder))
                    for source, fact in sources.items():
                        got = facts[source][(fact, 1)]
                        self.assertEqual(len(got), len(sound[source]), source)
                        self.assertEqual(sorted(round(d[3], 2) for d in got), sorted(round(d[3], 2) for d in sound[source]), source)
                    self.assertEqual([row for row in disagreements(facts) if "plan" not in (row[2], row[4])], [])
                    self.assertEqual(model, saved, "the plan the customer saved is not changed")
            finally:
                del FB.KINDS["one door"]

    def test_a_door_whose_two_rooms_stand_a_few_centimetres_apart_is_one_door_in_every_file(self):
        """26 December 2026: two walls up to 10 cm apart are one wall in the review, and the door through
        them stood in the files as two, one behind the other, while its note said it is drawn once."""
        def bath(by):
            model = FB.home()
            room = next(r for r in model["floors"]["first"]["rooms"] if r["id"] == "bath1")
            room["rect"][2] = round(room["rect"][2] - by, 4)
            room["doors"][0]["width"] = .8
            return model

        def stair():
            model = FB.office()
            for template in list(model["floors"])[1:]:
                for room in model["floors"][template]["rooms"]:
                    if core_kind(room) == "stairs":
                        x, z, w, d = room["rect"]
                        room["rect"] = [x, round(z + .05, 3), w, round(d - .05, 3)]
            return model
        sources = {"svg": "ways", "dxf": "ways", "ifc": "doors", "gltf": "doors", "obj": "doors", "kit_dxf": "doors"}
        for name, kind, storey, build in [("%s cm" % (by * 100), "home", 2, lambda by=by: bath(by)) for by in (.001, .005, .01, .05)] + [
                ("a stair 5 cm in", "office", 1, stair)]:
            model = build()
            saved = copy.deepcopy(model)
            FB.KINDS["one door"] = lambda: model
            try:
                with self.subTest(name), tempfile.TemporaryDirectory() as folder:
                    facts = make("one door", Path(folder))
                    for source, fact in sources.items():
                        self.assertEqual(len(facts[source][(fact, storey)]), len(self.facts[kind][source][(fact, storey)]), source)
                    self.assertEqual([row for row in disagreements(facts) if "plan" not in (row[2], row[4])], [])
                    self.assertEqual(model, saved, "the plan the customer saved is not changed")
            finally:
                del FB.KINDS["one door"]

    def test_a_stair_whose_only_door_is_written_in_the_hall_is_the_same_stair_everywhere(self):
        """The sheets start its flights from that door; the report counted 19 risers for the 17 drawn, and
        the drawing kit turned it the other way (26 Dec 2026)."""
        import acs_plan_drafting as DR
        from review_plans import door, house, room, rooms

        def said(model):
            sheet, = DR.level_drafting(model, 0, [], [])["stairs"]
            design = DD.Design(model)
            (_, layout), = design.stairs(design.levels[0])
            report = next(f for f in RF.stair_figures(model) if "الدور الأرضي" in f["levels"])
            return (sheet["risers_total"], sheet["floor_landing_end"]), report["risers"], (layout["risers"], layout["up"][0] < layout["up"][1])
        for name, edge, offset, beside in (("at its far end", "S", 1.5, [5, 9, 3, 3]), ("beside its landing", "E", 1.3, [8, 4, 4, 5])):
            with self.subTest(name):
                model = house()
                stair = rooms(model, "ground")["stair_g"]
                hall = room("way", "corridor", beside, door({"S": "N", "E": "W"}[edge], offset, .9))
                model["floors"]["ground"]["rooms"] = [stair, hall]
                stair["doors"] = [door(edge, offset, .9)]
                both = said(model)
                stair["doors"] = []
                before = copy.deepcopy(model)
                (sheet, end), report, (kit, down) = alone = said(model)
                self.assertEqual(alone, both)
                self.assertEqual((report, kit, down), (sheet, sheet, end == "N"))
                self.assertEqual(model, before, "a reader never writes in the plan")

    def altered(self, kind, name, change):
        """The facts found to disagree once one file is changed by hand."""
        folder = Path(self.folder.name) / kind
        path, model = folder / name, FB.KINDS[kind]()
        kept = path.read_bytes()
        try:
            change(path)
            return {(fact, source) for fact, _, first, _, other, _ in disagreements(read(model, folder)) for source in (first, other)}
        finally:
            path.write_bytes(kept)

    def test_a_file_that_strays_is_named(self):
        """The comparison sees a file that says something else, whichever kind of file it is."""
        def text(old, new, times=-1):
            def change(path):
                have = path.read_text(encoding="utf-8")
                self.assertIn(old, have)
                path.write_text(have.replace(old, new, times), encoding="utf-8")
            return change

        def door_not_swung(path):
            import ezdxf
            drawing = ezdxf.readfile(path)
            drawing.modelspace().delete_entity(next(iter(drawing.modelspace().query('ARC[layer=="L0-A-DOOR-SWNG"]'))))
            drawing.saveas(path)

        def post_moved(path):
            doc = json.loads(path.read_text(encoding="utf-8"))
            next(n for n in doc["nodes"] if n["name"].endswith("|column0"))["translation"] = [0.2, 0, 0]
            path.write_text(json.dumps(doc), encoding="utf-8")

        for kind, name, change, expected in (
                ("home", "report.md", text("القبو", "البدروم"), ("storey", "report")),
                ("home", "judge.txt", text("غرفة نوم ٣", "غرفة نوم"), ("words", "judge")),
                ("home", "a.dxf", door_not_swung, ("ways", "dxf")),
                ("warehouse", "a.gltf", post_moved, ("column", "gltf")),
                ("warehouse", "a.ifc", text("=IFCDOOR(", "=IFCWALL(", 1), ("doors", "ifc"))):
            with self.subTest(file=name, kind=kind):
                self.assertIn(expected, self.altered(kind, name, change))


if __name__ == "__main__":
    unittest.main(verbosity=2)
