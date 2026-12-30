"""The approved 3D model draws the plot's pools, gardens, decks and paths.

Owner 2026-11-29: «أضف مسبح» saved a pool in the villa's site. The ground-floor
plan shows it (tests/remediation/test_site_features.mjs), but the approved 3D
(acs_compiler, served as the gltf artifact) drew only the plot, so the pool was
missing. acs_site_features.site_features is the Python twin of siteFeatures() in
public/app/core/site-reading.mjs: it is pinned here against the same cases
and against the page's own function, then the owner's site is compiled.
"""
import copy
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "remediation"))

import acs_compiler as C  # noqa: E402
import acs_site_features as S  # noqa: E402

# The owner's edited villa (V2), as saved by the edit: garden, paths, gates.
OWNER_SITE = {"w": 20, "d": 25,
              "gates": [{"x": 9, "id": "gate_guest", "edge": "N", "name": "بوابة الضيوف", "width": 1.2},
                        {"x": 15, "id": "gate_car", "edge": "N", "name": "بوابة السيارات", "width": 5.4}],
              "paths": [{"id": "path_guest", "rect": [8.3, 0, 1.4, 6]}],
              "garden": [{"id": "garden_lawn", "name": "الحديقة الخلفية", "rect": [0.2, 18.2, 9.2, 6.6]},
                         {"id": "play_area", "name": "منطقة لعب الأطفال", "rect": [15.4, 18.6, 4.2, 6]},
                         {"id": "pool_1", "kind": "pool", "name": "مسبح", "rect": [9.6, 21.4, 5, 3], "depth_m": 1.4}]}
# The pilot villa's site.features: the pool deck is a deck, not a second pool.
PILOT_SITE = {"w": 20, "d": 30, "features": [
    {"id": "pool", "name": "مسبح", "role": "pool", "rect": [6, 23, 8, 4], "depth": 1.5},
    {"id": "pool_deck", "name": "سطح المسبح", "role": "deck", "rect": [4.5, 22, 11, 6]},
    {"id": "parking", "name": "موقف سيارتين (مظلة)", "role": "parking", "rect": [12.6, 0.4, 5.2, 5.3]},
    {"id": "gate_main", "name": "بوابة رئيسية", "role": "gate", "edge": "N", "x": 10.2, "width": 1.2}]}
# A destination in a caption does not change what occupies the rectangle.
# The canopy and seating share a deck. Their footprints are not extra slabs.
CAPTION_SITE = {"w": 20, "d": 25, "boundary_wall": False, "features": [
    {"id": "pool", "kind": "pool", "name": "مسبح قرب التراس", "rect": [1, 18, 8, 4]},
    {"id": "deck", "kind": "deck", "name": "أرضية الجلسة الخارجية", "rect": [10, 18, 5, 5]},
    {"id": "shade", "kind": "canopy", "name": "مظلة الجلسة الخشبية", "rect": [10, 18, 5, 5], "h": 2.8},
    {"id": "seat1", "kind": "seating", "name": "جلسة خارجية مطلة على المسبح", "rect": [10.5, 19, 4, 3]},
    {"id": "walkN", "kind": "path", "name": "ممشى المسبح", "rect": [2, 22, 7, 1]},
    {"id": "walkL", "role": "path", "name": "ربط التراس بالجلسة", "rect": [9, 22, 1, 1]},
    {"id": "garden", "kind": "garden", "name": "حديقة المسبح", "rect": [1, 23, 9, 1]},
    {"id": "drop", "kind": "dropoff", "name": "جيب إنزال", "rect": [1, 1, 2, 5]},
    {"id": "yard", "kind": "playground", "name": "فناء لعب مكشوف", "rect": [4, 1, 4, 4]},
    {"id": "shade5", "kind": "canopy", "name": "مظلة نوافذ دورات المياه", "rect": [9, 1, 4.6, .8]},
    {"id": "wall", "kind": "screen", "name": "حاجب رؤية المسبح", "rect": [0, 21, .1, 4]},
    {"id": "wg", "type": "path", "name": "ممشى البوابة", "rect": [14, 0, 1, 4], "edge": "N"},
]}
WAREHOUSE_SITE = {"w": 34, "d": 45, "features": [
    {"id": "truck_court", "kind": "truck_lane", "name": "ساحة مناورة الشاحنات", "rect": [2, 24, 30, 21]},
    {"id": "walk_barrier", "kind": "barrier", "name": "حاجز فاصل", "rect": [1.8, 24, .2, 21]},
    {"id": "cars", "role": "vehicle_lane", "name": "طريق المواقف", "rect": [0, 24, 1.8, 21]},
    {"id": "lane", "type": "traffic_lane", "name": "طريق المسبح", "rect": [32, 24, 2, 21]},
]}
# An accessory can mention a neighbouring surface in its caption, identifier
# or a compound type. Only the stated basin is excavated.
FIXTURES_SITE = {"w": 20, "d": 25, "features": [
    {"kind": "pool", "name": "مسبح الحديقة", "id": "water", "rect": [2, 1, 4, 3]},
    {"kind": "door", "id": "pool_access", "name": "باب جانبي", "rect": [1, 1, .2, 1]},
    {"role": "chair", "id": "seat", "name": "كرسي أمام الحديقة", "rect": [7, 2, .6, .6]},
    {"use": "fence", "id": "gate_fence", "name": "سياج", "edge": "N", "rect": [1, 0, 5, .1]},
    {"type": "garden_light", "id": "parking_lamp", "name": "مصباح المواقف", "rect": [10, 1, .4, .4]},
    {"kind": "counter", "id": "worktop", "name": "سطح تحضير", "rect": [11, 2, 1, .5]},
    {"kind": "باب المسبح", "id": "exit", "rect": [12, 5, .9, .1]},
    {"kind": "pool_deck", "name": "أرضية التراس", "id": "base", "rect": [2, 4, 4, 2]},
]}
MALFORMED = {"garden": [{"name": "x", "rect": [0, 0, -1, 2]}, None, "pool"], "features": "no"}

# Edge cases for the differential check against the page's own reader.
ODD_SITES = [
    None, [], "site", 5, {}, {"garden": "pool", "paths": {}, "gates": "N"},
    # G-65 (2026-12-10): a fountain or a tank is not drawn yet, never planted; a garden
    # named for its fountain stays a garden.
    {"garden": [{"name": "نافورة", "rect": [1, 1, 2, 2]}, {"name": "حديقة", "rect": [5, 5, 4, 4]}],
     "features": [{"kind": "water_tank", "name": "خزان مياه", "rect": [10, 10, 2, 2]},
                  {"kind": "garden", "name": "نافورة الحديقة", "rect": [14, 14, 3, 3]},
                  {"id": "fountain_1", "rect": [2, 2, 1, 1]}, {"role": "cistern", "rect": [3, 3, 1, 1]}]},
    {"features": [
        {"id": "g", "role": "gate", "edge": "N", "x": 3, "width": 1}, {"name": "بوابة", "edge": ""},
        {"name": "gate x", "rect": [1, 1, 2, 2], "edge": "S"}, {"edge": "W", "x": 2}, {"rect": [1, 1, 2, 2], "edge": 0},
        {"rect": 0, "edge": []}, {"rect": [1, 1, 2, 2]}, {"kind": "Terrace", "rect": [0, 0, 3, 3]},
        {"name": "POOL", "rect": [0, 0, True, 2]}, {"name": "ممر", "rect": [0, 0, "1", 2]},
        {"name": "موقف", "rect": [0, 0, 1, 2, 3]}, {"id": "parking_2", "rect": [1.5, 2, 3, 4.5]}, [], None,
        {"name": "x" * 70, "rect": [0, 0, 1, 1]}, {"name": "a" + "\U0001F600" * 35, "rect": [0, 0, 1, 1]},
        {"name": 12, "rect": [0, 0, 1, 1]}, {"kind": None, "role": ["pool"], "rect": [0, 0, 1, 1]},
        {"id": "WALKWAY", "rect": [0, 0, 1, 0]}, {"role": "Swimming Pool deck", "rect": [0, 0, 2, 2]}]},
    {"gates": [[], {}, [1, 2], {"name": "b", "edge": None}, None, "gate", 3],
     "paths": [{"rect": [0, 0, 1, 1], "name": "ignored"}, {"rect": [0, 0, 0, 1]}, [0, 0, 1, 1]],
     "garden": [{"id": "gate_garden", "edge": "N", "rect": [0, 0, 2, 2]}, {"role": "deck pool", "rect": [0, 0, 1, 1]},
                {"kind": "walkway", "rect": [0, 0, 1, 1]}, {"name": "سطح", "rect": [0, 0, 1, 1]}]},
]

# Every word a design uses for its land, said by the item's kind, by its name, or by the name of an item
# whose kind says nothing: the page and the server must read each of them alike.
WORDS = ("pool swimming_pool deck terrace garden lawn green planter tree yard courtyard paving path driveway parking carport garage "
         "porch platform landing steps stairs ramp canopy pergola screen fountain water_tank dock loading_dock truck_lane apron "
         "gate street kiosk electrical_room playground dropoff plants plant shrubs bushes hedge palms softscape greenery greenhouse plant_room "
         "court truck_court sign signage").split() + [
    "مسبح", "حمام سباحة", "سطح المسبح", "ممشى المسبح", "تراس", "حديقة", "حوض زراعة", "حوض سباحة", "تشجير", "فناء", "حوش", "ساحة",
    "بسطة", "بسطة المنحدر", "مصطبة", "درجات المدخل", "منحدر", "موقف سيارتين", "مواقف", "كراج", "مظلة سيارات", "نافورة", "خزان مياه",
    "غرفة كهرباء", "بوابة", "ممشى إلى موقف السيارة", "ممر ومواقف",
    "مسطح أخضر", "المسطحات الخضراء", "المجلس الأخضر", "أشجار", "نخيل", "شجيرات", "نجيلة", "زراعة", "نباتات", "سياج نباتي", "حدائق",
    "رصيف", "أرصفة", "بلاط", "أرضية مبلطة", "مدخل السيارات", "منحدر الرصيف", "لوحة", "لوحات إرشادية", "لوحة رصيف 1"]
# What each of these is, whichever place says it: planting and paving whose words were lost on 25 Dec 2026.
GREEN = ["plants", "plant", "shrubs", "bushes", "hedge", "palms", "softscape", "greenery", "lawn", "trees", "مسطح أخضر", "المسطحات الخضراء",
         "أشجار", "نخيل", "شجيرات", "نجيلة", "زراعة", "نباتات", "سياج نباتي", "حدائق", "عشب", "تشجير"]
PAVED = ["court", "truck_court", "رصيف", "أرصفة", "بلاط", "أرضية مبلطة", "مدخل السيارات"]
TOLD = ["sign", "signage", "لوحة", "لوحة رصيف 1", "fountain", "نافورة", "water_tank", "خزان مياه", "canopy", "مظلة"]
# Places a design names on its land that no word above names. Until 25 Dec 2026 all of them were lawn; for some
# hours after it none was drawn at all, not even the pitch of a school (the second check of this branch).
PITCHES = ["football_pitch", "pitch", "soccer field", "sports_field", "Football pitch", "ملعب", "ملعب كرة قدم", "الملاعب", "ملعب الطلاب"]
PAVED_PLACES = ["main entrance", "entry", "road", "service road", "asphalt", "concrete_pad", "interlock", "play_area", "loading_area", "unloading bay",
                "entrance of the pitch", "مدخل رئيسي", "مدخل العمارة", "مدخل الملعب", "مدخل الطلاب", "أسفلت", "اسفلت", "خرسانة", "انترلوك",
                "طريق", "الطريق الداخلي", "شارع داخلي", "منطقة ألعاب", "منطقة العاب", "منطقة تحميل", "التحميل والتنزيل",
                "ملعب كرة سلة", "ملعب تنس", "basketball pitch", "ملعب أطفال"]
OUTLINED = ["greenhouse", "plant_room", "electrical_room", "assembly_point", "pond", "بئر", "غرفة حارس", "غرفة كهرباء", "نقطة التجمع", "بركة",
            "بركة ماء", "مصلى خارجي", "display unit", "playbook store", "طريقة العرض"]

# Runs the shipped siteFeatures() on [[site, industrial], ...], as test_site_features.mjs imports it.
JS_READER = r"""
import fs from 'node:fs';import {pathToFileURL} from 'node:url';
const {siteFeatures}=await import(pathToFileURL('public/app/core/site-reading.mjs').href);
const cases=JSON.parse(fs.readFileSync(0,'utf8'));
process.stdout.write(JSON.stringify(cases.map(([site,industrial])=>siteFeatures(site,industrial))));
"""

GROUND = C.SITE_GROUND_TOP


def building(site):
    """A one-storey villa on the owner's 20 x 25 m plot; the site is the only variable."""
    return {"meta": {"type": "residential"}, "site": copy.deepcopy(site), "wall_h": 3.0, "wall_t": 0.2,
            "floor_height": 3.4, "levels": [{"index": 0, "template": "g"}],
            "floors": {"g": {"rooms": [{"id": "majlis", "name": "مجلس", "rect": [2, 7, 14, 10]}]}}}


def compile_gltf(model):
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp) / "model.gltf"
        C.compile_building(model, str(path))
        raw = path.read_bytes()
    return raw, json.loads(raw)


def boxes(doc):
    """node name -> (min xyz, max xyz, material name, extras); every node is an axis box."""
    out = {}
    for node in doc["nodes"]:
        primitive = doc["meshes"][node["mesh"]]["primitives"][0]
        accessor = doc["accessors"][primitive["attributes"]["POSITION"]]
        out[node["name"]] = (accessor["min"], accessor["max"],
                             doc["materials"][primitive["material"]]["name"], node.get("extras", {}))
    return out


def plan_rect(box):
    lo, hi = box[0], box[1]
    return [lo[0], lo[2], hi[0] - lo[0], hi[2] - lo[2]]


def overlap(a, b):
    return min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0]) > 1e-6 and min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1]) > 1e-6


BARRIERS_SITE = {"w": 20, "d": 25, "features": [
    {"id": "a", "kind": "screen", "rect": [2, 2, 6, .2], "h": 2.4},
    {"id": "b", "kind": "pool_fence", "rect": [8, 2, .1, 2], "height": 1.4},
    {"id": "c", "kind": "pool_door", "rect": [8, 4, .1, 1], "height_m": 1.4},
    {"id": "d", "kind": "fence", "rect": [8, 5, .1, 1], "height": 1.4, "h": 1.4},
]}

GLASS_SITE = dict(BARRIERS_SITE, features=[
    dict(feature, material=material) for feature, material in zip(
        BARRIERS_SITE["features"], ("clear glass", "زجاج أمان شفاف", "Transparent safety glass", "tinted glass"))
])


class SiteReaderTwin(unittest.TestCase):
    def test_only_measured_fences_and_pool_leaves_with_a_clear_material(self):
        sample = GLASS_SITE["features"][1]
        for raw in ("زجاج شفاف", "زجاج أمان شفاف", " clear   glass ", "Transparent safety glass"):
            self.assertEqual(S.measured_site_form(dict(sample, material=raw)),
                             dict(site_form="fence", height_m=1.4, clear_glass=True))
        for fields in (dict(name="clear glass", material=None), dict(material="زجاج غير شفاف"),
                       dict(material="not clear glass"), dict(material="opaque glass"), dict(material="glass"),
                       dict(material="clear glass or metal"), dict(material="clear tinted glass"),
                       dict(opaque=True), dict(tinted=True), dict(transparent=False), dict(mat="stone"),
                       dict(kind="screen"), dict(kind="playground_door"), dict(kind="canopy"),
                       dict(kind="unknown"), dict(height=None), dict(shape="circle"), dict(h=3)):
            self.assertNotIn("clear_glass", S.measured_site_form(dict(sample, **fields)) or {}, fields)
        for read in (S.site_features, S.site_plan):
            self.assertEqual([f.get("clear_glass") for f in read(GLASS_SITE)], [None, True, True, None])

    def test_same_cases_as_the_plan(self):
        kinds = [[f["kind"], f["name"]] for f in S.site_features(OWNER_SITE)]
        self.assertEqual(kinds, [["green", "الحديقة الخلفية"], ["green", "منطقة لعب الأطفال"], ["pool", "مسبح"],
                                 ["paving", ""], ["gate", "بوابة الضيوف"], ["gate", "بوابة السيارات"]])
        self.assertEqual([f["kind"] for f in S.site_features(PILOT_SITE)], ["pool", "deck", "paving", "gate"])
        self.assertEqual(S.site_features(MALFORMED), [])
        self.assertEqual(S.site_features(None), [])
        self.assertIs(C.site_features, S.site_features, "the compiler reads the site through the one reader")
        gates = S.site_gates(OWNER_SITE)
        self.assertEqual([(g["name"], g["edge"], g["a"], g["b"]) for g in gates],
                         [("بوابة الضيوف", "N", [8.4, 0.0], [9.6, 0.0]), ("بوابة السيارات", "N", [12.3, 0.0], [17.7, 0.0])])
        self.assertEqual(S.site_gates({"w": 20, "d": 25, "gates": [{"edge": "N", "x": "9"}, {"edge": "Q", "x": 3},
                                                                   {"x": 3}, {"edge": "E", "x": 24.8, "width": 2}]}),
                         [{"name": "", "edge": "E", "a": [20.0, 23.8], "b": [20.0, 25.0], "width": 1.2}])
        print("PASS: the Python reader reads the owner's and the pilot's sites as the plan does; «سطح المسبح» is the deck")

    def test_a_path_or_canopy_on_an_edge_does_not_cut_the_boundary(self):
        site = {"w": 20, "d": 25, "boundary_wall": True, "boundary_wall_h": 2.4, "features": [
            {"edge": "W", "x": 4, "width": 2},
            {"kind": "canopy", "edge": "N", "x": 5, "width": 2},
            {"kind": "path", "name": "ممشى البوابة", "edge": "E", "x": 6, "width": 2}]}
        self.assertEqual([g["edge"] for g in S.site_gates(site)], ["W"])
        self.assertEqual([g["edge"] for g in S.access_layout(site)["gates"]], ["W"])

    def test_matches_the_page_reader(self):
        node = shutil.which("node")
        self.assertIsNotNone(node, "node runs the page's own siteFeatures()")
        spoken = [{"w": 20, "d": 25, "features": [
            {"kind": word, "rect": [1, 1, 3, 3]}, {"name": word, "rect": [1, 1, 3, 3]}, {"id": word, "rect": [1, 1, 3, 3]},
            {"use": word, "name": "منطقة", "rect": [1, 1, 3, 3]}, {"kind": "zone", "name": word, "rect": [1, 1, 3, 3]},
            {"kind": word, "rect": [1, 1, 3, 3], "stalls": 2}, {"name": word, "edge": "S", "x": 5, "width": 3},
            {"kind": word, "edge": "N", "rect": [4, 0, 3, 0.2]}, {"role": "yard", "name": word, "rect": [1, 1, 3, 3]}],
            "garden": [{"kind": word, "rect": [1, 1, 3, 3]}, {"name": word, "rect": [1, 1, 3, 3]}]} for word in WORDS]
        placed = [{"w": 20, "d": 25, "gates": [gate], "features": [dict(gate, kind="gate")]} for gate in (
            {"edge": "S", "span": [3, 7]}, {"rect": [3, 24.8, 4, 0.2]}, {"rect": [0, 24.8, 4, 0.2]}, {"edge": "south", "rect": [3, 24.8, 4, 0.2]},
            {"edge": "S", "rect": [3, 10, 4, 0.2]}, {"edge": "S", "span": [3, 7], "width": 2}, {"edge": "E", "z": 8, "width_m": 2},
            {"edge": "N", "x": 5}, {"edge": "N", "x": 19.8, "width": 2}, {"span": [3, 7]}, {"rect": [6, 6, 2, 2]})]
        spoken += [{"w": 20, "d": 25, "features": [dict(item, rect=[1, 1, 3, 3])]} for word in PITCHES + PAVED_PLACES + OUTLINED
                   for item in ({"kind": word}, {"name": word}, {"id": word}, {"kind": "zone", "name": word}, {"kind": word, "name": "بلا"}, {"kind": "court", "name": word})]
        cases = [OWNER_SITE, PILOT_SITE, MALFORMED, CAPTION_SITE, WAREHOUSE_SITE, FIXTURES_SITE, BARRIERS_SITE, GLASS_SITE] + ODD_SITES + spoken + placed
        cases = [[site, industrial] for site in cases for industrial in (False, True)]
        result = subprocess.run([node, "--input-type=module", "-e", JS_READER], cwd=ROOT, check=True,
                                input=json.dumps(cases).encode(), stdout=subprocess.PIPE)
        page = json.loads(result.stdout)
        python = json.loads(json.dumps([S.site_features(site, industrial) for site, industrial in cases]))
        for site, expected, actual in zip(cases, page, python):
            self.assertEqual(actual, expected, json.dumps(site, ensure_ascii=False)[:200])
        print("PASS: site_features equals the page's siteFeatures on %d sites, malformed ones included" % len(cases))

    def test_an_item_nobody_knows_is_its_outline_and_name_and_told_and_never_a_lawn(self):
        site = {"w": 20, "d": 25, "features": [{"kind": "electrical_room", "name": "غرفة كهرباء", "rect": [1, 1, 3, 3]},
                                               {"rect": [5, 5, 3, 3]}]}
        self.assertEqual([(f["kind"], f["name"]) for f in S.site_features(site)], [("area", "غرفة كهرباء"), ("green", "")],
                         "only the item with no word is the ground beside the building")
        notes = S.undrawn_notes(site)
        self.assertEqual([(n["code"], n["severity"]) for n in notes], [("SITE_ITEM_OUTLINE_ONLY", "advisory")])
        self.assertIn("«غرفة كهرباء»", notes[0]["message"])

    def test_the_words_of_planting_and_paving_are_drawn_and_the_rest_told(self):
        def seen(item):
            site = {"w": 20, "d": 25, "features": [dict(item, rect=[1, 1, 3, 3])]}
            drawn = S.site_features(site)
            told = S.undrawn_notes(site)
            self.assertTrue(drawn or told, "drawn or told: %s" % item)
            self.assertEqual(bool(told), not drawn or drawn[0]["kind"] == "area", str(item))
            return drawn[0]["kind"] if drawn else None
        for words, kind in ((GREEN, "green"), (PAVED, "paving"), (TOLD, None), (PITCHES, "green"), (PAVED_PLACES, "paving"), (OUTLINED, "area")):
            for word in words:
                for item in ({"kind": word}, {"name": word}, {"kind": "zone", "name": word}):
                    self.assertEqual(seen(item), kind, str(item))
        self.assertEqual([seen({"name": n}) for n in ("منحدر الرصيف", "درج الممر", "لوحة توزيع الكهرباء")], ["ramp", "steps", "area"], "a distribution board is no sign")
        # «مدخل السيارات» with an edge and no rectangle is the gate, not a paved surface that is nowhere.
        gate = {"w": 20, "d": 25, "features": [{"name": "مدخل السيارات", "edge": "S", "x": 5, "width": 3}]}
        self.assertEqual([g["edge"] for g in S.site_gates(gate)], ["S"])

    def test_a_place_the_land_is_known_by_keeps_its_own_name(self):
        def drawn(**item):
            return S.site_features({"features": [dict(item, rect=[1, 1, 3, 3])]})[0]
        self.assertEqual(drawn(kind="entrance", name="مدخل الطلاب"), {"kind": "paving", "name": "مدخل الطلاب", "rect": [1, 1, 3, 3], "named": True})
        self.assertEqual(drawn(kind="بركة ماء"), {"kind": "area", "name": "بركة ماء", "rect": [1, 1, 3, 3], "named": True}, "its own kind is its name")
        self.assertTrue(drawn(kind="court", name="ملعب كرة سلة")["named"] and drawn(kind="playground", name="ساحة ألعاب")["named"])
        self.assertNotIn("named", drawn(kind="path", name="ممشى"))
        # A pond is not the swimming pool the customer asked for or ruled out: no basin, no depth nobody stated.
        self.assertEqual(S.survey({"w": 20, "d": 25, "features": [{"kind": "pond", "name": "بركة أسماك", "rect": [1, 1, 3, 3]}]})[0][0]["kind"], "area")

    def test_a_yard_is_the_same_ground_on_the_designers_sheet_and_model_as_in_the_approved_3d(self):
        """Third release's check, 26 Dec 2026: «ساحة التحميل» of a factory was paved in the approved 3D
        and a lawn on the site sheet and in the designer's own model."""
        import acs_designer_draw as kit
        read = {"grass": "green", "paving": "paving", "asphalt": "paving"}
        for kind, name in (("loading_area", "ساحة التحميل"), ("loading", "ساحة التحميل"), ("hardstanding", "ساحة"),
                           ("open_storage", "ساحة تخزين مكشوفة"), ("maneuvering", "ساحة المناورة")):
            for building_type in ("factory", "warehouse", "logistics", "residential"):
                with self.subTest(kind=kind, type=building_type):
                    model = building({"w": 30, "d": 30, "features": [
                        {"id": "yd", "kind": kind, "name": name, "rect": [1, 20, 25, 8]}]})
                    model["meta"]["type"] = building_type
                    approved = [f["kind"] for f in S.site_features(model["site"], S.is_industrial(model))]
                    if building_type != "residential":
                        self.assertEqual(approved, ["paving"])
                    design = kit.Design(model)
                    drawn = [b[1] for b in kit.build_model(design).boxes if b[0] == "SITE" and [b[2], b[4]] == [1, 20]]
                    self.assertEqual([read[m] for m in drawn], approved)
                    fills = []
                    with mock.patch.object(kit.Sheet, "poly", lambda self, points, **k: fills.append(k.get("fill"))):
                        kit.site_sheet(design, "1")
                    material = {fill: m for fill, m, _ in kit.SITE_STYLE.values()}
                    self.assertIn(approved[0], [read.get(material.get(fill)) for fill in fills])

    def test_one_list_of_garden_words_for_the_server_the_page_and_a_read_picture(self):
        import acs_plan_read_repair as REPAIR
        page = subprocess.run([shutil.which("node"), "--input-type=module", "-e",
                               "import {pathToFileURL} from 'node:url';const m=await import(pathToFileURL('public/app/core/site-reading.mjs').href);"
                               "process.stdout.write(m.GARDEN.source);"], cwd=ROOT, check=True, stdout=subprocess.PIPE).stdout.decode()
        self.assertEqual(page, S._GARDEN_OWN.pattern)
        self.assertTrue(S._GARDEN_OWN.pattern.startswith(S.GARDEN_WORDS) and REPAIR._GREEN.pattern.startswith(S.GARDEN_WORDS))
        for word in GREEN:
            self.assertEqual(REPAIR._outdoor_kind({"name": word}), "garden", word)
        for word in ("المجلس الأخضر", "غرفة خضروات", "plant room"):
            self.assertIsNone(REPAIR._outdoor_kind({"name": word}), word)

    def test_the_signs_of_the_site_are_one_note_that_names_them(self):
        signs = [{"kind": "sign", "name": name, "rect": [2 + 4 * i, 1, 1, 0.2]} for i, name in enumerate(("R01", "R02", "S01", "S02"))]
        site = {"w": 60, "d": 60, "features": signs[:2] + [{"kind": "tank", "name": "خزان", "rect": [1, 9, 3, 3]}] + signs[2:]}
        self.assertEqual(S.site_features(site), [])
        notes = S.undrawn_notes(site)
        self.assertEqual([n["severity"] for n in notes], ["advisory", "advisory"])
        self.assertIn("«خزان»", notes[0]["message"])
        self.assertEqual(notes[1]["message"], "لوحات الموقع لا تُرسم بعد، وعددها هنا 4: «R01»، «R02»، «S01»، «S02». لا يمنع ذلك الاعتماد.")

    def test_a_gate_known_by_its_span_or_rectangle_is_drawn_on_any_plan(self):
        for gate in ({"edge": "S", "span": [3, 7]}, {"rect": [3, 24.8, 4, 0.2]}, {"edge": "S", "x": 5, "width": 4}):
            for site in ({"gates": [gate]}, {"features": [dict(gate, kind="gate")]}):
                self.assertEqual([(g["edge"], g["a"], g["b"]) for g in S.site_gates({"w": 20, "d": 25, **site})],
                                 [("S", [3.0, 25.0], [7.0, 25.0])], str(site))
        self.assertEqual(S.site_gates({"w": 20, "d": 25, "gates": [{"edge": "S", "span": [3, 7], "width": 2}]}), [], "contradictory: not guessed")


class SiteFeaturesIn3D(unittest.TestCase):
    def test_transparent_barriers_keep_their_measured_compiled_envelope(self):
        original = boxes(compile_gltf(building(BARRIERS_SITE))[1])
        _, doc = compile_gltf(building(GLASS_SITE))
        rendered = boxes(doc)
        self.assertEqual(rendered.keys(), original.keys())
        for key, old in original.items():
            self.assertEqual(rendered[key][:2], old[:2], key)
            if key in ("SITE|fence|b", "SITE|leaf|c"):
                self.assertEqual(rendered[key][2], "clear_glass")
            else:
                self.assertEqual(rendered[key][2], old[2], key)
        glass = next(m for m in doc["materials"] if m["name"] == "clear_glass")
        self.assertEqual(glass["alphaMode"], "BLEND")
        alpha = glass["pbrMetallicRoughness"]["baseColorFactor"][3]
        self.assertTrue(0 < alpha < 1)

    def test_measured_barriers_and_closed_leaf_in_both_models(self):
        import acs_designer_draw as kit
        model = building(BARRIERS_SITE)
        self.assertEqual(S.undrawn_notes(model["site"]), [])
        self.assertEqual(S.survey(model["site"])[1:], ([], []))
        parts = boxes(compile_gltf(model)[1])
        drawing = kit.Design(model)
        solids = kit.build_model(drawing).boxes
        for f, k, height in zip(model["site"]["features"], ("screen", "fence", "leaf", "fence"), (2.4, 1.4, 1.4, 1.4)):
            part = parts["SITE|%s|%s" % (k, f["id"])]
            self.assertAlmostEqual(part[1][1] - part[0][1], height)
            self.assertNotEqual(kit._feature_style(f)[0], "none")
            x, z, w, d = f["rect"]
            self.assertIn(("SITE", "door" if k == "leaf" else "boundary", x, drawing.ground, z,
                           x+w, drawing.ground+height, z+d), solids)

    def test_canopy_top_is_measured_from_local_grade_not_a_solid_to_the_ground(self):
        import acs_designer_draw as kit
        model = building(dict(BARRIERS_SITE, features=[
            {"kind": "canopy", "id": "shade", "rect": [2, 3, 4, 2], "h": 3.1}]))
        part = boxes(compile_gltf(model)[1])["SITE|canopy|shade"]
        self.assertAlmostEqual(part[1][1] - C.site_ground_top(model["site"]), 3.1, places=5)
        self.assertAlmostEqual(part[1][1] - part[0][1], .15, places=5)
        drawing = kit.Design(model)
        roofs = [b for b in kit.build_model(drawing).boxes if b[:2] == ("SITE", "canopy")]
        self.assertEqual(len(roofs), 1)
        self.assertAlmostEqual(roofs[0][6] - drawing.ground, 3.1)
        self.assertAlmostEqual(roofs[0][6] - roofs[0][3], .15)

    def test_no_inferred_barrier_from_name_bad_height_or_off_plot(self):
        for fields in ({"h": True}, {"h": 0}, {"h": 7}, {"h": "2.1"}, {"h": 2, "height_m": 1.5},
                       {"h": 1.5, "shape": "circle"}, {"kind": "chair", "name": "screen", "h": 1}):
            self.assertIsNone(S.measured_site_form(dict(BARRIERS_SITE["features"][0], **fields)))
        off = dict(BARRIERS_SITE, features=[dict(BARRIERS_SITE["features"][0], rect=[19, 2, 6, .2])])
        self.assertEqual(S.undrawn_notes(off)[0]["code"], "SITE_ITEM_NOT_DRAWN")
        self.assertFalse(S.survey(off)[0])

    def test_a_pedestrian_connection_to_parking_adds_no_stalls(self):
        link = {"kind": "paving", "name": "ربط المشاة بجوار المواقف", "rect": [1, 1, 6, 1.5]}
        lot = {"kind": "parking", "name": "مواقف بجانب عبور المشاة", "rect": [1, 4, 5, 5.5], "bays": 2,
               "stall_rects": [[1, 4, 2.5, 5.5], [3.5, 4, 2.5, 5.5]]}
        site = {"w": 20, "d": 15, "features": [link, lot]}
        self.assertEqual([p["rect"] for p in S.parking(site)], [lot["rect"]])
        self.assertEqual([row.get("parking", False) for row in S.site_plan(site)], [False, True])
        self.assertEqual(len(S.drawn_stalls(site)), 2)
        self.assertEqual(S.parking({"features": [{"kind": "paving", "id": "parking_footpath", "rect": link["rect"]}]}), [])
        for keep in (dict(link, kind="parking"), dict(link, role="parking"), dict(link, bays=2),
                     dict(link, name="مواقف بجوار ممر المشاة"), dict(link, name="عبور المشاة ومواقف"),
                     dict(link, name="Parking lot near pedestrian entry")):
            self.assertEqual(len(S.parking({"features": [keep]})), 1)

    def test_access_routes_do_not_inflate_the_plan_or_report(self):
        import acs_report_facts as facts
        row = {"kind": "parking", "rect": [1, 1, 5, 5.5], "bays": 2,
               "stall_rects": [[1, 1, 2.5, 5.5], [3.5, 1, 2.5, 5.5]]}
        for name in ("طريق السيارات إلى المواقف", "مسار الوصول للمواقف", "ساحة مناورة المواقف",
                     "الرابط المظلل بين المواقف والبهو", "رابط بين البهو والمواقف", "وصلة بين الساحة والموقفين",
                     "Link from parking to reception", "Connector between reception and parking",
                     "Parking walkway", "Parking access path", "driveway to parking", "Access to garage",
                     "Parking pedestrian walkway", "walk to parking", "Route to garage"):
            link = {"kind": "paving", "name": name, "rect": [7, 1, 3, 6]}
            site = {"w": 20, "d": 20, "features": [row, link]}
            self.assertEqual([s["rect"] for s in S.parking(site)], [row["rect"]], name)
            self.assertEqual(len(S.drawn_stalls(site)), 2, name)
            self.assertNotIn("SITE_STALL_COUNT", [f["code"] for f in S.access_findings(
                site, "موقفان داخل الأرض", model={"site": site})], name)
            self.assertIn(("المواقف على الأرض", "2"), facts.summary_rows({"site": site}), name)
        for name in ("طريق ومواقف", "رابط ومواقف", "مواقف جانب الطريق", "Parking lot near footpath",
                     "Access and parking", "Connector and parking"):
            link = {"kind": "paving", "name": name, "rect": [7, 1, 3, 6]}
            self.assertEqual(len(S.parking({"features": [link]})), 1, name)
        for fields in ({"bays": 1}, {"stall_rects": [[7, 1, 3, 6]]}, {"kind": "parking"}, {"role": "parking"}):
            for name in ("مسار الوصول للمواقف", "رابط بين البهو والمواقف"):
                lot = {**link, "name": name, **fields}
                self.assertEqual(len(S.parking({"features": [lot]})), 1, fields)

    def test_planted_screen_references_a_lot_without_adding_an_indoor_bay(self):
        strip = dict(role="garden", walls="none", rect=[3, 2, 6, .6], name="ساتر المواقف")
        model = building({"w": 20, "d": 25})
        model["floors"]["g"]["rooms"].append(strip)
        for name in ("ساتر المواقف", "حاجز نباتي للمواقف", "Parking lot screen"):
            strip["name"] = name
            self.assertEqual(S.car_stalls(model)["drawn"], 0, name)
        for extra in (dict(bays=1), dict(use="parking"), dict(name="حديقة ومواقف")):
            item = dict(strip, **extra)
            self.assertEqual(len(S.parking({"features": [item]})), 1, extra)

    def test_fixture_neighbours_do_not_create_water_planting_gates_or_parking(self):
        model = building(FIXTURES_SITE)
        before = copy.deepcopy(model)
        site = model["site"]
        plan, gates, skipped = S.survey(site)
        self.assertEqual((gates, skipped, S.parking(site)), ([], [], []))
        self.assertEqual([row["kind"] for row in plan], ["pool"] + ["area"] * 6 + ["deck"])
        self.assertEqual(plan[-2]["name"], "باب المسبح")
        self.assertEqual([n["code"] for n in S.undrawn_notes(site)], ["SITE_ITEM_OUTLINE_ONLY"] * 6)
        _, doc = compile_gltf(model)
        parts = boxes(doc)
        self.assertEqual([n for n in parts if n.startswith("SITE|pool|") and n.endswith("|water")],
                         ["SITE|pool|water|water"])
        self.assertFalse(any(n.startswith(("SITE|green|", "SITE|gate|", "SITE|parking_stall|")) for n in parts))
        self.assertEqual({n.split("|")[2] for n in parts if n.startswith("SITE|area|")},
                         {f["id"] for f in site["features"][1:-1]})
        self.assertEqual(model, before)

    def test_every_named_place_stands_on_the_land_in_the_3d(self):
        site = {"w": 60, "d": 60, "features": [
            {"id": "pitch", "kind": "sports_field", "name": "ملعب كرة قدم", "rect": [30, 5, 20, 30]},
            {"id": "way", "kind": "entrance", "name": "مدخل الطلاب", "rect": [20, 5, 4, 2]},
            {"id": "play", "kind": "play_area", "name": "منطقة ألعاب", "rect": [30, 40, 8, 6]},
            {"id": "pond", "kind": "pond", "name": "بركة أسماك", "rect": [2, 30, 5, 4]}]}
        _, doc = compile_gltf(building(site))
        got = boxes(doc)
        self.assertEqual({n.split("|")[2]: got[n][2] for n in got if n.startswith(("SITE|green", "SITE|paving", "SITE|area"))},
                         {"pitch": "grass", "way": "paving", "play": "paving", "pond": C.SITE_ACCESS_MAT})
        line = [got[n] for n in got if n.startswith("SITE|area|pond|")]
        self.assertEqual(len(line), 4, "a line round it")
        self.assertAlmostEqual(sum((b[1][0] - b[0][0]) * (b[1][2] - b[0][2]) for b in line), 2 * (5 + 4) * .12 - 4 * .12 ** 2, places=4)
        self.assertEqual([min(b[0][0] for b in line), max(round(b[1][0], 5) for b in line)], [2, 7])
        self.assertEqual({b[3]["acs_site_feature"]["name"] for b in line}, {"بركة أسماك"})
        self.assertNotIn("not_drawn", {k for k, v in doc["scenes"][0].get("extras", {}).get("acs_site", {}).items() if v})

    def test_pool_captions_and_unsupported_structures_do_not_add_basins_or_grass(self):
        model = building(CAPTION_SITE)
        before = copy.deepcopy(model)
        plan, gates, omitted = S.survey(model["site"])
        self.assertEqual({r["id"]: r["kind"] for r in plan}, {
            "pool": "pool", "deck": "deck", "shade": "area", "garden": "green", "walkN": "paving",
            "walkL": "paving", "drop": "paving", "yard": "paving", "wg": "paving"})
        self.assertEqual(gates, [])
        self.assertEqual([r["id"] for r in omitted], ["seat1", "shade5", "wall"])
        self.assertTrue(all(r["reason"] == "NOT_DRAWN_YET" for r in omitted))
        notes = S.undrawn_notes(model["site"])
        self.assertEqual(len(notes), len(omitted))
        for note, row in zip(notes, omitted):
            self.assertEqual((note["severity"], note["code"]), ("advisory", "SITE_ITEM_NOT_DRAWN"))
            self.assertIn(row["name"], note["message"])
        _, doc = compile_gltf(model)
        report = doc["scenes"][0]["extras"]["acs_site"]
        self.assertEqual(report["not_drawn"], omitted)
        self.assertEqual(len(report["notes_ar"]), 1)
        self.assertIn("غير مدعوم", report["notes_ar"][0])
        self.assertNotIn("الأرض", report["notes_ar"][0])
        for row in omitted:
            self.assertIn(row["name"], report["notes_ar"][0])
        got = boxes(doc)
        self.assertEqual([n for n in got if n.startswith("SITE|pool|") and n.endswith("|water")],
                         ["SITE|pool|pool|water"])
        self.assertEqual([n for n in got if n.startswith("SITE|green|")], ["SITE|green|garden|0"])
        self.assertEqual(plan_rect(got["SITE|canopy|shade"]), [10, 18, 5, 5])
        self.assertEqual(plan_rect(got["SITE|paving|walkN|0"]), [2, 22, 7, 1])
        self.assertEqual(model, before)

    def test_owner_pool_gardens_and_path(self):
        model = building(OWNER_SITE)
        before = copy.deepcopy(model)
        _, doc = compile_gltf(model)
        self.assertEqual(model, before, "compiling never changes the approved model")
        got = boxes(doc)

        def check(name, rect, top, material, label):
            self.assertIn(name, got)
            lo, hi, mat, extras = got[name]
            for actual, expected in zip(plan_rect(got[name]), rect):
                self.assertAlmostEqual(actual, expected, places=5)
            self.assertAlmostEqual(lo[1], GROUND, places=5)
            self.assertAlmostEqual(hi[1], top, places=5)
            self.assertEqual(mat, material)
            self.assertEqual(extras.get("acs_site_feature", {}).get("name"), label)

        check("SITE|green|garden_lawn|0", [0.2, 18.2, 9.2, 6.6], GROUND + 0.04, "grass", "الحديقة الخلفية")
        check("SITE|green|play_area|0", [15.4, 18.6, 4.2, 6], GROUND + 0.04, "grass", "منطقة لعب الأطفال")
        check("SITE|paving|path_guest|0", [8.3, 0, 1.4, 6], GROUND + 0.02, "paving", "")

        pool = {name: box for name, box in got.items() if name.startswith("SITE|pool|pool_1|")}
        self.assertEqual(sorted(n.rsplit("|", 1)[1] for n in pool),
                         ["floor", "wall_E", "wall_N", "wall_S", "wall_W", "water"])
        x0 = min(b[0][0] for b in pool.values()); x1 = max(b[1][0] for b in pool.values())
        z0 = min(b[0][2] for b in pool.values()); z1 = max(b[1][2] for b in pool.values())
        for actual, expected in zip((x0, z0, x1 - x0, z1 - z0), (9.6, 21.4, 5, 3)):
            self.assertAlmostEqual(actual, expected, places=5)
        water = pool["SITE|pool|pool_1|water"]
        self.assertEqual(water[2], "water")
        self.assertAlmostEqual(water[1][1], GROUND - C.POOL_WATER_DROP_M, places=5)
        self.assertLess(water[1][1], GROUND, "the water surface is below the ground")
        self.assertAlmostEqual(water[0][1], GROUND - 1.4, places=5)       # depth_m 1.4
        self.assertAlmostEqual(pool["SITE|pool|pool_1|floor"][0][1], GROUND - 1.4 - C.POOL_FLOOR_M, places=5)
        for side in "NSEW":
            wall = pool["SITE|pool|pool_1|wall_" + side]
            self.assertEqual(wall[2], "pool_wall")
            self.assertAlmostEqual(wall[1][1], GROUND + C.POOL_COPING_M, places=5)
            self.assertAlmostEqual(wall[0][1], GROUND - 1.4, places=5)
        for actual, expected in zip(plan_rect(water), (9.6 + C.POOL_WALL_M, 21.4 + C.POOL_WALL_M,
                                                       5 - 2 * C.POOL_WALL_M, 3 - 2 * C.POOL_WALL_M)):
            self.assertAlmostEqual(actual, expected, places=5)

        ground = [plan_rect(b) for n, b in got.items() if n.startswith("SITE|GROUND|plane|")]
        self.assertAlmostEqual(sum(r[2] * r[3] for r in ground), 20 * 25 - 5 * 3, places=5)
        self.assertFalse(any(overlap(r, [9.6, 21.4, 5, 3]) for r in ground), "the ground is open over the basin")
        # Review 2026-11-30 (#12): this line said «gates are boundary lines, not drawn in
        # 3D» and the 3D said nothing of them. Each gate is now a low marker at its
        # position and width just inside the plot line, and the scene says so.
        gates = {name: box for name, box in got.items() if name.startswith("SITE|gate|")}
        self.assertEqual(sorted(gates), ["SITE|gate|gate_car|1", "SITE|gate|gate_guest|0"])
        for name, (x0, width) in (("SITE|gate|gate_guest|0", (8.4, 1.2)), ("SITE|gate|gate_car|1", (12.3, 5.4))):
            lo, hi, mat, extras = gates[name]
            for actual, expected in zip(plan_rect(gates[name]), (x0, 0.0, width, C.GATE_MARKER_T_M)):
                self.assertAlmostEqual(actual, expected, places=5)
            self.assertAlmostEqual(lo[1], GROUND, places=5)
            self.assertAlmostEqual(hi[1], GROUND + C.GATE_MARKER_H_M, places=5, msg="a low marker, no assumed height")
            self.assertEqual(mat, C.GATE_MARKER_MAT)
            self.assertEqual((extras["acs_site_feature"]["kind"], extras["acs_site_feature"]["drawn_as"]),
                             ("gate", "low_marker"))
        self.assertEqual(gates["SITE|gate|gate_car|1"][3]["acs_site_feature"]["name"], "بوابة السيارات")
        site = doc["scenes"][0]["extras"]["acs_site"]
        self.assertEqual(site["schema"], C.SITE_REPORT_SCHEMA)
        self.assertEqual([(g["id"], g["edge"], g["width_m"], g["drawn_as"]) for g in site["gates"]],
                         [("gate_guest", "N", 1.2, "low_marker"), ("gate_car", "N", 5.4, "low_marker")])
        self.assertEqual((site["not_drawn"], site["notes_ar"]), ([], [C.SITE_NOTES_AR["gates"]]))

        colours = {m["name"]: m["pbrMetallicRoughness"]["baseColorFactor"] for m in doc["materials"]}
        for name in ("water", "pool_wall", "grass", "paving"):
            self.assertEqual(colours[name], list(C.MAT[name][:4]))
        self.assertEqual(len({tuple(colours[n]) for n in ("water", "pool_wall", "grass", "paving", "floor")}), 5)

        # The building itself is drawn exactly as on a bare plot.
        _, bare = compile_gltf(building({"w": 20, "d": 25}))
        house = {n: b for n, b in got.items() if not n.startswith("SITE|")}
        self.assertEqual(house, {n: b for n, b in boxes(bare).items() if not n.startswith("SITE|")})
        print("PASS: the owner's pool (1.4 m basin, water below ground), both gardens and the path are in the 3D")

    def test_warehouse_traffic_lanes_are_paved_without_parking_or_planting(self):
        model = building(WAREHOUSE_SITE)
        plan, _, omitted = S.survey(model["site"])
        self.assertEqual([(f["id"], f["kind"]) for f in plan],
                         [("truck_court", "paving"), ("cars", "paving"), ("lane", "paving")])
        self.assertFalse(any(f.get("parking") for f in plan))
        self.assertFalse(S.parking(model["site"]))
        self.assertEqual([f["id"] for f in omitted], ["walk_barrier"])
        _, doc = compile_gltf(model)
        got = boxes(doc)
        court = got["SITE|paving|truck_court|0"]
        self.assertEqual(plan_rect(court), [2, 24, 30, 21])
        self.assertEqual(court[2], "paving")
        self.assertFalse(any(name.startswith(("SITE|green|", "SITE|pool|")) for name in got))

    def test_dock_aprons_are_paved_and_keep_their_original_footprint(self):
        site = {"w": 34, "d": 45, "features": [
            {"id": "dk1", "kind": "dock", "rect": [1, 24, 4, 3]},
            {"id": "dk2", "type": "loading_dock", "name": "رصيف بجوار المواقف", "rect": [8, 24, 4, 3]},
            {"id": "dk3", "role": "رصيف التحميل", "rect": [15, 24, 4, 3]}]}
        model = building(site)
        plan, _, omitted = S.survey(model["site"])
        self.assertFalse(omitted)
        self.assertFalse(S.parking(model["site"]))
        self.assertEqual([f["kind"] for f in plan], ["paving"] * 3)
        _, doc = compile_gltf(model)
        got = boxes(doc)
        for item in site["features"]:
            key = "SITE|paving|{}|0".format(item["id"])
            self.assertEqual(plan_rect(got[key]), item["rect"])

    def test_site_omission_notes_describe_only_their_own_reason(self):
        site = {"w": 20, "d": 25, "features": [
            {"kind": "pool", "name": "مسبح بعيد", "rect": [19, 20, 4, 3]},
            {"kind": "canopy", "name": "مظلة", "rect": [1, 2, 3, 4]},
            {"kind": "gate", "name": "بوابة غربية", "edge": "W"},
            {"kind": "barrier", "rect": [0, 4, 1, 3]}]}
        _, doc = compile_gltf(building(site))
        report = doc["scenes"][0]["extras"]["acs_site"]
        self.assertEqual(report["not_drawn"], S.site_not_drawn(site))
        outside, unsupported, gate = report["notes_ar"]
        self.assertIn("«مسبح بعيد»", outside)
        self.assertIn("تتجاوز حدود الأرض", outside)
        self.assertIn("«مظلة»", unsupported)
        self.assertIn("«عنصر غير مسمّى»", unsupported)
        self.assertIn("غير مدعوم", unsupported)
        self.assertIn("«بوابة غربية»", gate)
        self.assertIn("تحديد موضعها", gate)
        self.assertNotIn("مظلة", outside + gate)
        self.assertNotIn("الأرض", unsupported)
        self.assertNotIn("موضع", unsupported)

    def test_malformed_or_off_plot_site_adds_nothing(self):
        # Review 2026-11-30 (#12) changed this test's intent in two cases: a gates-only
        # site now adds its gate markers, and an item off the plot adds no geometry but
        # is listed in the scene's acs_site extras instead of being dropped silently.
        bare, bare_doc = compile_gltf(building({"w": 20, "d": 25}))
        raw, _ = compile_gltf(building({"w": 20, "d": 25, **MALFORMED}))
        self.assertEqual(raw, bare, "a malformed site adds nothing")
        for extra, listed in (
                ({"garden": [{"kind": "pool", "name": "مسبح", "rect": [18, 20, 5, 3], "depth_m": 1.4}]},
                 [{"kind": "pool", "id": "", "name": "مسبح", "reason": "OUTSIDE_PLOT"}]),
                ({"features": [{"role": "deck", "rect": [-2, 0, 3, 3]}, {"role": "pool", "rect": [0, 0, 2, float("inf")]}]},
                 [{"kind": "deck", "id": "", "name": "", "reason": "OUTSIDE_PLOT"}]),
                ({"gates": [{"id": "g", "name": "بوابة", "edge": "N", "x": "9"}]},
                 [{"kind": "gate", "id": "g", "name": "بوابة", "reason": "GATE_NOT_PLACED"}])):
            _, doc = compile_gltf(building({"w": 20, "d": 25, **extra}))
            label = json.dumps(extra, ensure_ascii=False)[:120]
            self.assertEqual(doc["nodes"], bare_doc["nodes"], label)
            self.assertEqual(doc["accessors"], bare_doc["accessors"], label)
            site = doc["scenes"][0]["extras"]["acs_site"]
            self.assertEqual((site["gates"], site["not_drawn"]), ([], listed), label)
            self.assertIn("لم تُرسم في المجسّم", site["notes_ar"][0])
        _, doc = compile_gltf(building({"w": 20, "d": 25, "gates": OWNER_SITE["gates"]}))
        added = [n["name"] for n in doc["nodes"] if n["name"].startswith("SITE|") and not n["name"].startswith("SITE|GROUND")]
        self.assertEqual(added, ["SITE|gate|gate_guest|0", "SITE|gate|gate_car|1"], "a gates-only site adds its markers only")
        _, doc = compile_gltf(building({"w": 0, "d": 0, "garden": OWNER_SITE["garden"]}))
        self.assertFalse([n["name"] for n in doc["nodes"] if n["name"].startswith("SITE|")], "no plot, no site")
        self.assertEqual({row["reason"] for row in doc["scenes"][0]["extras"]["acs_site"]["not_drawn"]}, {"NO_PLOT_SIZE"})
        self.assertIn("أبعاد صالحة للأرض", doc["scenes"][0]["extras"]["acs_site"]["notes_ar"][0])
        print("PASS: a malformed site adds nothing; an off-plot item adds no geometry and is listed; gates add markers")

    def test_stall_markings_sit_on_the_pavement_even_at_explicit_zero(self):
        for level in (-.25, 0, .15):
            site = {"w": 20, "d": 25, "boundary_wall": False, "ground_level_m": -.45,
                    "features": [{"id": "lot", "kind": "parking", "rect": [2, .5, 2.5, 5],
                                  "elev": level, "bays": 1}]}
            _, doc = compile_gltf(building(site))
            parts = boxes(doc)
            self.assertAlmostEqual(parts["SITE|paving|lot|0"][1][1], level, places=6)
            paint = [p for name, p in parts.items() if name.startswith("SITE|parking_stall|")]
            self.assertEqual(len(paint), 4)
            for lo, hi, _, _ in paint:
                self.assertAlmostEqual(lo[1], level, places=6)
                self.assertAlmostEqual(hi[1], level + .006, places=6)

    def test_pool_depth_and_the_pilot_deck(self):
        for depth, expected in (({}, S.POOL_DEPTH_DEFAULT_M), ({"depth": 2.1}, 2.1), ({"depth_m": 0.9, "depth": 3}, 0.9),
                                ({"depth_m": "deep"}, S.POOL_DEPTH_DEFAULT_M), ({"depth": 40}, S.POOL_DEPTH_DEFAULT_M),
                                ({"depth_m": True}, S.POOL_DEPTH_DEFAULT_M)):
            site = {"w": 20, "d": 25, "garden": [{"id": "p", "kind": "pool", "rect": [9, 20, 4, 3], **depth}]}
            _, doc = compile_gltf(building(site))
            self.assertAlmostEqual(boxes(doc)["SITE|pool|p|water"][0][1], GROUND - expected, places=5, msg=str(depth))

        _, doc = compile_gltf(building(PILOT_SITE))
        got = boxes(doc)
        pool = [9 - 3, 23, 8, 4]
        deck = [plan_rect(b) for n, b in got.items() if n.startswith("SITE|deck|pool_deck|")]
        self.assertAlmostEqual(sum(r[2] * r[3] for r in deck), 11 * 6 - 8 * 4, places=5)
        self.assertFalse(any(overlap(r, pool) for r in deck), "the deck rings the pool, it does not cover it")
        self.assertAlmostEqual(got["SITE|pool|pool|water"][0][1], GROUND - 1.5, places=5)
        self.assertEqual(got["SITE|paving|parking|0"][2], "paving")
        self.assertEqual(got["SITE|deck|pool_deck|0"][2], "deck_wood")
        print("PASS: depth_m / depth are used when sane (else %.1f m); the pilot's deck rings its pool" % S.POOL_DEPTH_DEFAULT_M)

    def test_approved_revision_with_site_keys_compiles(self):
        from tools.generate_delivery_fixtures import fixtures
        from acs_plan_lock_binding import PlanLockWorkspace
        from acs_plan_bridge import existing_geometry_verifier
        from tools.acs_plan_handoff import compile_approved_baseline, verify_compiled_artifact
        model = copy.deepcopy(fixtures()["villa"])
        model["site"] = copy.deepcopy(OWNER_SITE)
        area = sum(r["rect"][2] * r["rect"][3] for level in model["levels"]
                   for r in model["floors"][level["template"]]["rooms"])
        ws = PlanLockWorkspace(existing_geometry_verifier)
        rev = ws.propose(model, brief=f"Synthetic total canonical room area {area} square metres.",
                         requirements=[{"id": "area", "metric": "building_target_area_m2", "expected": area,
                                        "source": "requested", "evidence": str(area)}],
                         expected_head=None, note="Deterministic site fixture; no provider call")
        self.assertTrue(ws.review(rev.id)["can_approve"])
        ws.approve(rev.id, expected_head=rev.id, actor_label="site-features-test", confirmed=True,
                   acknowledge_concept_only=True)
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "approved.gltf"
            receipt = compile_approved_baseline(ws, rev.id, path)
            self.assertTrue(verify_compiled_artifact(path)["ok"])
            names = [n["name"] for n in json.loads(path.read_text(encoding="utf-8"))["nodes"]]
        self.assertEqual(receipt["provider_calls"], 0)
        self.assertIn("SITE|pool|pool_1|water", names)
        self.assertIn("SITE|green|garden_lawn|0", names)
        print("PASS: an approved revision carrying the owner's site compiles through the 3D handoff with its pool")


class TheGroundOverABasement(unittest.TestCase):
    """29 Dec 2026: the plot was one sheet 0.1 m under the ground floor, so the stair up from a basement
    was covered: nobody saw it from the ground floor, and nobody walked down it."""
    PLAN = ROOT / "tests" / "remediation" / "fixtures" / "viewer" / "office_basement.json"

    def ground(self, model):
        _, doc = compile_gltf(model)
        got = boxes(doc)
        return got, [plan_rect(b) for n, b in got.items() if n.startswith("SITE|GROUND|plane|")]

    def test_the_plot_is_open_over_the_stair_and_nowhere_else(self):
        model = json.loads(self.PLAN.read_text(encoding="utf-8"))
        got, ground = self.ground(model)
        treads = [plan_rect(b) for n, b in got.items() if n.startswith("OBJ|F-1|b_stair|stair_room|") and b[1][1] > -2]
        self.assertGreater(len(treads), 8)
        self.assertFalse([t for t in treads if any(overlap(t, r) for r in ground)])
        opened = 30 * 24 - sum(r[2] * r[3] for r in ground)
        self.assertGreater(opened, 6)
        self.assertLess(opened, 5.6 * 2.8, "no more than the stair room itself")

    def test_the_file_says_where_it_is_open(self):
        """A viewer that shows one storey alone hides the basement, and closes the plot there again."""
        model = json.loads(self.PLAN.read_text(encoding="utf-8"))
        _, doc = compile_gltf(model)
        said = doc["scenes"][0]["extras"]["acs_ground_openings"]
        ground = [plan_rect(b) for n, b in boxes(doc).items() if n.startswith("SITE|GROUND|plane|")]
        self.assertEqual(len(said), 1)
        x0, z0, x1, z1 = said[0]
        self.assertAlmostEqual((x1 - x0) * (z1 - z0), 30 * 24 - sum(r[2] * r[3] for r in ground), places=2)
        self.assertFalse([r for r in ground if overlap([x0, z0, x1 - x0, z1 - z0], r)])
        model["levels"] = [l for l in model["levels"] if l["index"] >= 0]
        self.assertNotIn("acs_ground_openings", compile_gltf(model)[1]["scenes"][0].get("extras") or {})

    def test_an_opening_past_the_plot_opens_nothing_of_it(self):
        model = json.loads(self.PLAN.read_text(encoding="utf-8"))
        x = compile_gltf(model)[1]["scenes"][0]["extras"]["acs_ground_openings"][0][0]
        model["site"] = {**model["site"], "w": x - 1}
        self.assertNotIn("acs_ground_openings", compile_gltf(model)[1]["scenes"][0].get("extras") or {})

    def test_a_pool_and_the_stair_are_both_open(self):
        model = json.loads(self.PLAN.read_text(encoding="utf-8"))
        _, before = self.ground(model)
        model["site"]["features"].append({"id": "pool", "kind": "pool", "name": "مسبح", "rect": [1, 1, 4, 3], "depth_m": 1.4})
        _, after = self.ground(model)
        area = lambda rects: sum(r[2] * r[3] for r in rects)
        self.assertAlmostEqual(area(before) - area(after), 4 * 3, places=4)

    def test_no_basement_leaves_the_plot_whole(self):
        model = json.loads(self.PLAN.read_text(encoding="utf-8"))
        model["levels"] = [l for l in model["levels"] if l["index"] >= 0]
        _, ground = self.ground(model)
        self.assertEqual(ground, [[0, 0, 30, 24]])


if __name__ == "__main__":
    unittest.main(verbosity=1)
