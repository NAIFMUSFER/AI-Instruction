"""Every free design ACS itself shows or recommends passes ACS's own review (night audit 2026-12-23).

An architect sent what a visitor sees without an account to the review a signed-in project gets, and
the review stopped it: the ready villa (a dining room 2.70 m clear, a driver's room without a window,
gates and stalls nobody had measured), the ready apartment building (no guest way from the majlis to
the dining room), and the 18 × 22 m building the page proposes for a plot of 18 × 28 m (dining rooms
of 11.08 m² clear, the least is 11.2). The same audit found the stair two flats share 0.914 m wide,
flats named «الشقة «west»», and a building with no plot said to stand 0.09 m from its neighbour.

The plans are written by the page's own modules (node); the review is PlanLockWorkspace.review.
No provider is called and nothing is stored.
"""
import copy
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import acs_dwelling_zoning as ZONING  # noqa: E402
import acs_plot_rules as PLOT  # noqa: E402
from acs_plan_bridge import existing_geometry_verifier  # noqa: E402
from acs_plan_lock_binding import PlanLockWorkspace  # noqa: E402

SCRIPT = """
import {apartmentFromBrief,apartmentSample} from './public/app/core/local-apartment.mjs';
import {villaSample} from './public/app/core/villa-sample.mjs';
const out={ready:{'the villa':villaSample(),'the apartment building':apartmentSample({withSite:true}),
  'the apartment building without its plot':apartmentSample()},recommended:{},sizes:{},bare:{}};
// What the page proposes for each plot, drawn as its «اعتمد مبنى …» button draws it.
for(const [w,d] of [[18,28],[20,30],[22,28],[25,30],[30,35],[40,40]]) {
  const brief=`عمارة سكنية ثلاثة أدوار على أرض ${w} × ${d} م`;
  let proposal=null;
  try { apartmentFromBrief(brief); } catch(error) { proposal=error.proposal; }
  if(!proposal) throw Error('no size is proposed for a plot of '+w+' × '+d);
  const name=`${proposal.width} × ${proposal.depth} for a plot of ${w} × ${d}`;
  out.recommended[name]=apartmentFromBrief(brief,{width:proposal.width,depth:proposal.depth});
}
// Buildings with no plot: the narrowest, the shallowest, the smallest from each side, and a courtyard.
for(const [name,text] of Object.entries({
  '18 × 22 north':'عمارة سكنية عرض المبنى 18 م وعمقه 22 م ثلاثة أدوار',
  '20 × 25 on a plot known by its area':'عمارة سكنية عرض المبنى 20 م وعمقه 25 م ثلاثة أدوار على أرض مساحتها 900 م²',
  '18 × 36 north':'عمارة سكنية عرض المبنى 18 م وعمقه 36 م دورين',
  '32 × 22 north':'عمارة سكنية عرض المبنى 32 م وعمقه 22 م ثلاثة أدوار',
  '22 × 22 east':'عمارة سكنية عرض المبنى 22 م وعمقه 22 م ثلاثة أدوار المدخل شرقي',
  '18 × 22 south':'عمارة سكنية عرض المبنى 18 م وعمقه 22 م ثلاثة أدوار المدخل جنوبي',
  '18 × 22 west':'عمارة سكنية عرض المبنى 18 م وعمقه 22 م ثلاثة أدوار المدخل غربي',
  '24 × 30 courtyard':'عمارة سكنية عرض المبنى 24 م وعمقه 30 م ثلاثة أدوار بفناء داخلي 4 × 5 م'}))
  out.sizes[name]=apartmentFromBrief(text);
// Buildings whose brief rules the lift out, on four storeys too, where the review asks for a second stair of every draft.
for(const [name,text] of Object.entries({
  '18 × 22 north':'عمارة سكنية عرض المبنى 18 م وعمقه 22 م ثلاثة أدوار بدون مصعد',
  '18 × 22 west':'عمارة سكنية عرض المبنى 18 م وعمقه 22 م ثلاثة أدوار المدخل غربي بدون مصعد',
  '20 × 25 east':'عمارة سكنية عرض المبنى 20 م وعمقه 25 م دورين المدخل شرقي بدون مصعد',
  '32 × 36 south':'عمارة سكنية عرض المبنى 32 م وعمقه 36 م ثلاثة أدوار المدخل جنوبي بدون مصعد',
  '24 × 30 courtyard':'عمارة سكنية عرض المبنى 24 م وعمقه 30 م ثلاثة أدوار بفناء داخلي 4 × 5 م، بدون مصعد',
  '28 × 28 courtyard east':'عمارة سكنية عرض المبنى 28 م وعمقه 28 م ثلاثة أدوار المدخل شرقي بفناء داخلي 4 × 5 م، بدون مصعد',
  '18 × 22 of four storeys':'عمارة 18 في 22 متر، أربعة أدوار، شقتين في الدور، بدون مصعد'}))
  out.bare[name]=apartmentFromBrief(text);
console.log(JSON.stringify(out));
"""
# The room a 1.20 m stair stands in between its walls at 3.4 m a floor: two flights and the gap
# between them, and two landings with nine treads of 0.28 m.
STAIR_CLEAR = (2 * 1.2 + 0.1, 2 * 1.2 + 9 * 0.28)
# What the review measures against a land.
LAND = {"PLOT_OUTSIDE_ENVELOPE", "PLOT_COVERAGE_EXCEEDED", "PLOT_WINDOW_TOO_CLOSE",
        "PLOT_WINDOW_BELOW_DEFAULT", "PLOT_OPENING_ON_BOUNDARY"}


def reviewed(model):
    """The server's review of a plan: {can_approve, issues (blocking), advisories}."""
    area = sum(r["rect"][2] * r["rect"][3] for level in model["levels"]
               for r in model["floors"][level["template"]]["rooms"])
    ws = PlanLockWorkspace(existing_geometry_verifier)
    rev = ws.propose(copy.deepcopy(model), brief="Synthetic total room area %s square metres." % area,
                     requirements=[{"id": "area", "metric": "building_target_area_m2", "expected": area,
                                    "source": "requested", "evidence": str(area)}],
                     expected_head=None, note="free design; no provider call")
    return ws.review(rev.id)


def said(items):
    return ["%s %s" % (i["code"], i["message"][:160]) for i in items]


class FreeDesigns(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        done = subprocess.run(["node", "--input-type=module", "-e", SCRIPT], cwd=ROOT, text=True,
                              capture_output=True, stdin=subprocess.DEVNULL)
        if done.returncode:
            raise AssertionError(done.stderr[-2000:])
        cls.plans = json.loads(done.stdout)
        cls.reviews = {(kind, name): reviewed(model) for kind, models in cls.plans.items()
                       for name, model in models.items()}

    def each(self, *kinds):
        return [(name, model, self.reviews[kind, name]) for kind in kinds
                for name, model in self.plans[kind].items()]

    def test_no_design_acs_offers_is_stopped_by_its_own_review(self):
        self.assertGreaterEqual(len(self.reviews), 15)
        stopped = {name: said(review["issues"]) for name, _, review in self.each("ready", "recommended", "sizes")
                   if review["issues"] or not review["can_approve"]}
        self.assertEqual(stopped, {})

    def test_a_building_drawn_without_a_lift_passes_too(self):
        # Visitor check 2026-12-29: «بدون مصعد» still drew one. Four storeys are stopped by the second stair alone,
        # as they are with a lift, and never by a room, a door or a window of the plan.
        stopped = {name: sorted({i["code"] for i in review["issues"]}) for name, _, review in self.each("bare") if review["issues"]}
        self.assertEqual(stopped, {"18 × 22 of four storeys": ["EXIT_COUNT"]})
        for name, model, review in self.each("bare"):
            rooms = [r for floor in model["floors"].values() for r in floor["rooms"]]
            self.assertFalse([r["id"] for r in rooms if r["role"] == "elevator"], name)
            # The same notes as the same building with its lift: nothing new is said of a room.
            text = " ".join(i["message"] for i in review["issues"] + review["advisories"])
            self.assertNotRegex(text, "حيّز المصعد", name)

    def test_the_page_still_proposes_18_by_22_for_a_plot_of_18_by_28(self):
        self.assertIn("18 × 22 for a plot of 18 × 28", self.plans["recommended"])

    def test_the_shared_stair_has_the_room_a_flight_of_120_needs_or_says_it_has_not(self):
        narrow = 0
        for name, model, _ in self.each("recommended", "sizes"):
            own = model["meta"]["acs_apartment"]
            x, z, w, d = next(r["rect"] for r in model["floors"]["level_0"]["rooms"] if r["id"] == "stair")
            clear = sorted((w - model["wall_t"], d - model["wall_t"]))
            fits = clear[0] >= STAIR_CLEAR[0] - 1e-6 and clear[1] >= STAIR_CLEAR[1] - 1e-6
            notes = [t for t in own["assumptions"] if t.startswith("الدرج المشترك: ")]
            self.assertEqual(len(notes), 0 if fits else 1, (name, clear, notes))
            self.assertEqual("narrow_stair" in own, not fits, name)
            narrow += not fits
        self.assertEqual(narrow, 1, "only the building 18 m deep from its entrance keeps the narrow stair")

    def test_the_two_flats_of_a_floor_stay_equal(self):
        for plan, model, _ in self.each("recommended", "sizes", "bare"):
            for floor in model["floors"].values():
                sizes = {side: sorted((r["id"].split("_", 1)[1], sorted(r["rect"][2:]))
                                      for r in floor["rooms"] if r.get("unit_id") == side)
                         for side in ("west", "east")}
                self.assertEqual([n for n, _ in sizes["west"]], [n for n, _ in sizes["east"]], plan)
                for (name, a), (_, b) in zip(sizes["west"], sizes["east"]):
                    self.assertTrue(all(abs(p - q) < 0.0025 for p, q in zip(a, b)), (plan, name, a, b))

    def test_a_flat_is_named_as_the_plan_names_it(self):
        named = 0
        for name, _, review in self.each("ready", "sizes"):
            text = " ".join(i["message"] for i in review["issues"] + review["advisories"])
            self.assertNotRegex(text, r"«(?:west|east)»", name)
            named += "الشقة الغربية" in text or "الشقة الشمالية" in text
        self.assertGreater(named, 0)
        east = self.plans["sizes"]["22 × 22 east"]
        self.assertEqual(ZONING.unit_names(east), {"west": "الشقة الشمالية", "east": "الشقة الجنوبية"})
        self.assertEqual(ZONING._unit_ar("west", ZONING.unit_names(east)), "الشقة الشمالية")
        self.assertEqual([ZONING._unit_ar(u) for u in ("west", "east", "apartment_1", "unit_02", "u3", "owner", "flat_w")],
                         ["الشقة الغربية", "الشقة الشرقية", "الشقة 1", "الشقة 2", "الشقة 3", "مسكن المالك",
                          "الشقة «flat_w»"])

    def test_a_building_without_a_plot_is_told_so_once_and_not_measured_against_one(self):
        for name, model, review in self.each("sizes"):
            codes = [i["code"] for i in review["advisories"]]
            self.assertEqual(codes.count("PLOT_NOT_GIVEN"), 1, name)
            self.assertFalse(LAND & set(codes), name)
            self.assertIn("PLOT_PARKING_SHORTFALL", codes, "the parking the building needs is not the land's")
            self.assertEqual(sum(t.startswith("لم تذكر أبعاد الأرض") for t in
                                 model["meta"]["acs_apartment"]["assumptions"]), 1)

    def test_a_stated_plot_keeps_its_checks(self):
        agreed = 0
        for name, model, review in self.each("recommended"):
            codes = [i["code"] for i in review["advisories"]]
            self.assertNotIn("PLOT_NOT_GIVEN", codes, name)
            # The building the page proposes for a plot stands on that plot, inside its setbacks.
            width, depth = (int(n) for n in name.split(" for a plot of ")[1].split(" × "))
            self.assertEqual((model["site"]["w"], model["site"]["d"]), (width, depth), name)
            # Where the least building does not leave the setbacks, the page says so and the review measures it.
            warned = any(t.startswith("الارتدادات: المبنى أكبر") for t in model["meta"]["acs_apartment"]["assumptions"])
            self.assertEqual(bool(LAND & set(codes)), warned, (name, codes))
            agreed += not warned
            self.assertFalse([c for c in codes if c.startswith("SITE_") and c != "SITE_BOUNDARY_ASSUMPTION"], name)
        self.assertGreaterEqual(agreed, 4, "a plot with room for the building has no note about its land")
        model = self.plans["sizes"]["18 × 22 north"]
        self.assertTrue(PLOT.plot_not_given(model, []))
        # A land the owner confirmed, a recorded street or a larger site is a plot.
        land = [{"metric": "site_width_m", "expected": 18, "confirmed": True}]
        self.assertFalse(PLOT.plot_not_given(model, land))
        for change in ({"streets": ["N"]}, {"w": 25, "d": 30}):
            other = copy.deepcopy(model)
            other["site"].update(change)
            self.assertFalse(PLOT.plot_not_given(other, []), change)
        # A project saved before the mark keeps what was understood of its brief.
        saved = copy.deepcopy(model)
        own = saved["meta"]["acs_apartment"]
        del own["plot_given"]
        self.assertTrue(PLOT.plot_not_given(saved, []))
        own["understanding"]["plot"] = {"area": 600, "source": "text"}
        self.assertTrue(PLOT.plot_not_given(saved, []), "an area alone has no boundary to measure from")
        own["understanding"]["plot"] = {"w": 18, "d": 22}
        self.assertFalse(PLOT.plot_not_given(saved, []))
        self.assertFalse(PLOT.plot_not_given({"site": {"w": 18, "d": 22}, "meta": {}}, []))


if __name__ == "__main__":
    unittest.main(verbosity=2)
