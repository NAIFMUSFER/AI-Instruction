"""Machine-readable drafting and dimensional standards for ACS plans.

One small table that the drawing exporters use today and that planners and
checks can import later. Every number is in SI units (metres, square metres,
millimetres on paper where named ``*_mm``) and carries its basis:

* ``CODE_REFERENCE`` values come from the model codes that the Saudi Building
  Code adapts (SBC 201 is based on the 2015 IBC; SBC 1101 is the residential
  code). They are cited, not certified: confirm against the adopted SBC text
  before a value is used as a pass/fail rule.
* ``PRACTICE`` values are common Saudi/Gulf construction practice (block sizes,
  nominal door leaves). They are planning defaults, not legal minimums.
* ``DRAFTING_CONVENTION`` values decide how a drawing looks (layers, pen
  widths, text heights, scales). They never change canonical geometry.

Research notes and source links: ``docs/research/cad_drafting_standards.md``.
Stdlib only, no I/O: safe to import from ``python -S`` export gates.
"""
from __future__ import annotations

import math
import re

SCHEMA = "acs.drafting-standards/1.0"

SOURCES = {
    "IBC2015": "International Building Code 2015 (basis of SBC 201-2018)",
    "IRC": "International Residential Code R304/R311 (residential model code)",
    "A117": "ICC A117.1 / 2010 ADA Standards 404.2.3 and 403.5.1",
    "SA_BLOCK": "Saudi block suppliers and BOQs: 200 mm external, 100/150 mm partitions",
    "NCS": "US National CAD Standard / AIA CAD Layer Guidelines (referenced by EXPRO)",
    "EXPRO": "EXPRO CAD Standards Procedure EPM-KE0-PR-000008 (ByLayer properties)",
    "ISO128": "ISO 128 line widths in the 1:sqrt(2) series",
    "ISO3098": "ISO 3098-0 lettering heights 1.8/2.5/3.5/5/7/10 mm",
    "ISO5455": "ISO 5455 recommended scales 1:2/1:5/1:10 x 10^n",
    "ISO5457": "ISO 5457 sheet sizes and frame (20 mm filing margin)",
    "PRACTICE": "ACS drafting default; adjustable per office standard",
    "MOMAH2024": "MoMAH residential building requirements, July 2024 (ACS's extraction, not the official file)",
}


def _rule(value, basis, source, **extra):
    row = {"value": value, "basis": basis, "source": source}
    row.update(extra)
    return row


# ---------------------------------------------------------------------------
# Dimensional standards for planners and checks
# ---------------------------------------------------------------------------
# Minimum *clear* opening widths (door open 90 degrees, face of leaf to stop).
# A nominal leaf is roughly 80-90 mm wider than its clear opening.
DOOR_CLEAR_WIDTH_MIN_M = {
    "egress": _rule(0.813, "CODE_REFERENCE", "IBC2015", note="IBC 1010.1.1: 32 in clear"),
    "dwelling_egress": _rule(0.813, "CODE_REFERENCE", "IRC", note="IRC R311.2: 32 in clear, 78 in high",
                             clear_height_min_m=1.981),
    "accessible": _rule(0.815, "CODE_REFERENCE", "A117", note="32 in clear; 915 mm for openings deeper than 610 mm"),
}

# Nominal leaf widths used when a planner must choose a door size by room use.
DOOR_NOMINAL_LEAF_M = {
    "main_entrance": _rule(1.0, "PRACTICE", "PRACTICE", range_m=[1.0, 1.2]),
    "apartment_entrance": _rule(1.0, "PRACTICE", "PRACTICE"),
    "habitable_room": _rule(0.9, "PRACTICE", "PRACTICE"),
    "bedroom": _rule(0.9, "PRACTICE", "PRACTICE"),
    "kitchen": _rule(0.9, "PRACTICE", "PRACTICE"),
    "bathroom": _rule(0.8, "PRACTICE", "PRACTICE"),
    "closet": _rule(0.7, "PRACTICE", "PRACTICE"),
    "accessible_room": _rule(0.9, "PRACTICE", "A117", note="0.9 m leaf gives about 0.815 m clear"),
}

WALL_THICKNESS_M = {
    "exterior": _rule(0.20, "PRACTICE", "SA_BLOCK", range_m=[0.20, 0.30],
                      note="200 mm insulated block typical; 250-300 mm with cladding or cavity"),
    "interior_partition": _rule(0.15, "PRACTICE", "SA_BLOCK", range_m=[0.10, 0.15]),
    "wet_or_shaft": _rule(0.15, "PRACTICE", "SA_BLOCK", range_m=[0.15, 0.20],
                          note="wet walls carry pipes; shafts and stair cores use 150-200 mm"),
}

STAIR = {
    "general": {
        "riser_max_m": _rule(0.178, "CODE_REFERENCE", "IBC2015", note="IBC 1011.5.2: 7 in maximum"),
        "riser_min_m": _rule(0.102, "CODE_REFERENCE", "IBC2015", note="4 in minimum"),
        "tread_min_m": _rule(0.279, "CODE_REFERENCE", "IBC2015", note="11 in minimum"),
        "width_min_m": _rule(1.118, "CODE_REFERENCE", "IBC2015", note="IBC 1011.2: 44 in; 36 in under 50 occupants"),
        "width_min_small_m": _rule(0.914, "CODE_REFERENCE", "IBC2015"),
        "headroom_min_m": _rule(2.032, "CODE_REFERENCE", "IBC2015", note="80 in"),
    },
    "dwelling": {
        "riser_max_m": _rule(0.196, "CODE_REFERENCE", "IRC", note="IRC R311.7.5.1: 7 3/4 in"),
        "tread_min_m": _rule(0.254, "CODE_REFERENCE", "IRC", note="IRC R311.7.5.2: 10 in"),
        "width_min_m": _rule(0.914, "CODE_REFERENCE", "IRC", note="IRC R311.7.1: 36 in"),
        "headroom_min_m": _rule(2.032, "CODE_REFERENCE", "IRC", note="IRC R311.7.2: 6 ft 8 in"),
    },
    # Blondel comfort rule 2R + T, used as a soft planning check only.
    "comfort_2r_plus_t_m": _rule([0.60, 0.65], "PRACTICE", "PRACTICE"),
}

# The main stair and its landings (FB-12, readiness D1-20/D1-62): clause 12-1-5 (2)
# of the MoMAH residential requirements asks a clear width of 0.9 m for a villa's
# main stair and landing (R3, SBC 1101), 1.2 m for an apartment building's (R2,
# SBC 201), and every landing at least as wide as its stair. The values are read
# from ACS's extraction of the requirements and await the licensed engineer's
# comparison with the Saudi text (D1-21). Whether their finding blocks is its row in
# acs_life_safety.RULES (STAIR_MAIN_WIDTH, readiness FB-10's table): unverified and
# held there, it is a planning note (acs_life_safety.stair_review); setting that
# row's "verified" True is the one change that makes it block approval. "shared" is
# a stair that serves more than one dwelling, "villa" one that serves one.
MAIN_STAIR_WIDTH_MIN_M = {
    "villa": _rule(0.9, "CODE_REFERENCE", "MOMAH2024", clause="12-1-5 (2)", code="SBC 1101",
                   note="villa main stair and landing clear width; a landing at least the stair width"),
    "shared": _rule(1.2, "CODE_REFERENCE", "MOMAH2024", clause="12-1-5 (2)", code="SBC 201",
                    note="apartment building main stair and landing clear width; a landing at least the stair width"),
}

# A lift door into a stair room (FB-13, readiness D1-29): IBC 2015 1023.4 limits an
# interior exit stairway's openings to the ways in from occupied spaces and out of it,
# and elevators do not open into it. The Saudi text is SBC 201 section 1023, which
# ACS holds as a locator only (acs_sources.json SBC201-TOC-1023), so the rule awaits
# the engineer's comparison (D1-21). Whether its finding blocks is its row in
# acs_life_safety.RULES (LIFT_OPENS_INTO_STAIR): unverified and held there, it is a
# planning note (acs_life_safety.stair_review); that row's "verified" True makes it
# block. It covers a stair several dwellings share and any stair of a building that
# is not a dwelling; a villa's own stair is outside it.
LIFT_DOOR_INTO_STAIR = _rule("not_allowed", "CODE_REFERENCE", "IBC2015", clause="1023.4", code="SBC 201",
                             intended="SBC 201 section 1023 (SBC201-TOC-1023)",
                             note="an elevator does not open into an interior exit stairway")

# The stair ACS draws or authors when the model states none (review 2026-12-01
# #6: drawings used the code limits themselves, riser 0.188-0.190 and tread 0.254,
# and the default stair object had a 0.25 tread and 0.90 flights, below the IRC).
# Comfortable values inside the code limits above: a dwelling riser of at most
# 0.17 (0.16-0.17 for a storey), any other at most the IBC 0.178; treads 0.28-0.30
# from 2R + T = 0.62; flights of at least the code width.
STAIR_COMFORT = {
    "dwelling": {
        "riser_max_m": _rule(0.17, "PRACTICE", "PRACTICE", range_m=[0.16, 0.17]),
        "tread_m": _rule([0.28, 0.30], "PRACTICE", "PRACTICE"),
        "flight_width_m": _rule(1.0, "PRACTICE", "PRACTICE", note="above the IRC 0.914 m minimum"),
    },
    "general": {
        "riser_max_m": _rule(0.178, "CODE_REFERENCE", "IBC2015", note="IBC 1011.5.2: 7 in maximum"),
        "tread_m": _rule([0.28, 0.30], "PRACTICE", "PRACTICE", note="at least the IBC 0.279 m"),
        "flight_width_m": _rule(1.2, "PRACTICE", "PRACTICE", note="above the IBC 1.118 m minimum"),
    },
    "two_r_plus_t_m": _rule(0.62, "PRACTICE", "PRACTICE", note="inside the 0.60-0.65 comfort band"),
}

CORRIDOR_WIDTH_MIN_M = {
    "general": _rule(1.118, "CODE_REFERENCE", "IBC2015", note="IBC Table 1020.2: 44 in"),
    "occupant_load_under_50": _rule(0.914, "CODE_REFERENCE", "IBC2015", note="36 in"),
    "within_dwelling": _rule(0.914, "CODE_REFERENCE", "IRC", note="IRC R311.6: 3 ft hallway"),
    "accessible_route": _rule(0.915, "CODE_REFERENCE", "A117", note="interior accessible route"),
    "bed_movement_healthcare": _rule(2.438, "CODE_REFERENCE", "IBC2015",
                                     note="Group I-2 areas for bed movement: 96 in; verify in SBC 201"),
}

HABITABLE_ROOM_MIN = {
    "area_m2": _rule(6.5, "CODE_REFERENCE", "IRC", note="IRC R304.1: 70 sq ft, kitchens excepted"),
    "dimension_m": _rule(2.134, "CODE_REFERENCE", "IRC", note="IRC R304.2: 7 ft in any horizontal direction"),
}

# ---------------------------------------------------------------------------
# Drafting conventions used by the SVG/PDF/DXF exporters
# ---------------------------------------------------------------------------
CUT_PLANE_HEIGHT_M = 1.2          # walls lower than this are drawn uncut (outline only)
DOUBLE_LEAF_MIN_WIDTH_M = 1.4     # openings this wide are drawn as double doors
ISO_LINE_WIDTHS_MM = (0.13, 0.18, 0.25, 0.35, 0.5, 0.7, 1.0, 1.4, 2.0)
ISO_TEXT_HEIGHTS_MM = (1.8, 2.5, 3.5, 5.0, 7.0, 10.0, 14.0, 20.0)
# Lettering height h is the capital-letter height (ISO 3098; AutoCAD TEXT height).
# SVG/PDF font sizes are em sizes, so they draw at h / CAP_HEIGHT_RATIO.
CAP_HEIGHT_RATIO = 0.72
TEXT_HEIGHT_MM = {
    "minimum": 1.8, "dimension": 2.5, "note": 2.0, "room_area": 2.5, "room_name": 3.5,
    "subtitle": 3.5, "title": 5.0, "sheet_title": 7.0,
}
PREFERRED_SCALES = (20, 50, 100, 200, 500, 1000, 2000)
PAPER_MM = {"A3": (420.0, 297.0), "A2": (594.0, 420.0), "A1": (841.0, 594.0), "A0": (1189.0, 841.0)}
SHEET_FRAME_MM = {"left": 20.0, "top": 10.0, "right": 10.0, "bottom": 10.0}
TITLE_BLOCK_WIDTH_MM = 90.0
# Preferred (paper, scale) order: a whole floor at 1:100 first, larger paper
# before a smaller scale, and 1:50 only when a small plan fits A3.
SHEET_CANDIDATES = (
    ("A3", 50), ("A3", 100), ("A2", 100), ("A1", 100), ("A3", 200), ("A2", 200),
    ("A1", 200), ("A1", 500), ("A0", 500), ("A0", 1000), ("A0", 2000),
)
DIMENSION = {
    "first_offset_mm": 10.0,   # building face to first dimension line
    "chain_spacing_mm": 7.0,   # between successive dimension lines
    "extension_gap_mm": 2.0,   # gap between object and extension line
    "extension_beyond_mm": 2.0,
    "tick_mm": 2.5,            # 45-degree architectural tick
    "line_overrun_mm": 1.5,
    "text_gap_mm": 1.0,
    "decimals": 2,             # metres to the centimetre
    "margin_mm": 28.0,         # room reserved around a plan for three chains
}

# NCS/AIA layer names (discipline-major-minor). Colour is the AutoCAD index used
# on screen; plotting relies on lineweight (EXPRO asks for ByLayer properties).
# ``svg`` is the paper colour used by the SVG/PDF renderers.
LAYERS = {
    "A-WALL": {"desc": "Walls cut by the plan plane", "aci": 7, "lw": 0.5, "lt": "CONTINUOUS", "svg": "#111111"},
    "A-WALL-PATT": {"desc": "Wall poche (solid fill)", "aci": 8, "lw": 0.13, "lt": "CONTINUOUS", "svg": "#8a8f98"},
    "A-WALL-PRHT": {"desc": "Partial-height walls and parapets (below cut)", "aci": 7, "lw": 0.25, "lt": "CONTINUOUS", "svg": "#111111"},
    "A-DOOR": {"desc": "Door leaves, swings and overhead doors", "aci": 3, "lw": 0.25, "lt": "CONTINUOUS", "svg": "#111111"},
    "A-DOOR-SWNG": {"desc": "Door swing arcs", "aci": 3, "lw": 0.13, "lt": "CONTINUOUS", "svg": "#333333"},
    "A-GLAZ": {"desc": "Windows and glazed partitions", "aci": 4, "lw": 0.25, "lt": "CONTINUOUS", "svg": "#111111"},
    "A-FLOR-STRS": {"desc": "Stair treads, landings, arrows", "aci": 6, "lw": 0.25, "lt": "CONTINUOUS", "svg": "#111111"},
    "A-FLOR-OVHD": {"desc": "Items above the cut plane", "aci": 8, "lw": 0.18, "lt": "DASHED", "svg": "#555555"},
    "A-FLOR-EVTR": {"desc": "Elevator shafts", "aci": 6, "lw": 0.18, "lt": "CONTINUOUS", "svg": "#333333"},
    "A-AREA": {"desc": "Canonical room rectangles (non-plotting, like room boundaries)", "aci": 8, "lw": 0.13,
               "lt": "CONTINUOUS", "svg": "#7b8794", "plot": False},
    "A-AREA-BNDY": {"desc": "Plotted space separation lines where no wall exists", "aci": 8, "lw": 0.18,
                    "lt": "DASHED", "svg": "#5b6b7a"},
    "A-AREA-IDEN": {"desc": "Room areas and clear dimensions", "aci": 2, "lw": 0.18, "lt": "CONTINUOUS", "svg": "#222222"},
    "A-FLOR-IDEN": {"desc": "Room names and numbers", "aci": 2, "lw": 0.25, "lt": "CONTINUOUS", "svg": "#111111"},
    "A-ANNO-DIMS": {"desc": "Dimensions", "aci": 1, "lw": 0.18, "lt": "CONTINUOUS", "svg": "#111111"},
    "A-ANNO-SYMB": {"desc": "North arrow, scale bar, symbols", "aci": 7, "lw": 0.25, "lt": "CONTINUOUS", "svg": "#111111"},
    "A-ANNO-TEXT": {"desc": "Drawing titles and labels", "aci": 7, "lw": 0.25, "lt": "CONTINUOUS", "svg": "#111111"},
    "A-ANNO-NOTE": {"desc": "General notes and disclaimers", "aci": 7, "lw": 0.18, "lt": "CONTINUOUS", "svg": "#111111"},
    "A-ANNO-TTLB": {"desc": "Sheet border and title block", "aci": 7, "lw": 0.35, "lt": "CONTINUOUS", "svg": "#111111"},
    "C-PROP": {"desc": "Canonical site rectangle", "aci": 1, "lw": 0.35, "lt": "PHANTOM", "svg": "#5b6b7a"},
}
# What the plot holds outside the building, drawn on the ground-floor sheet (owner
# 2026-11-29: the pool was missing from the PDF/SVG/DXF). Kept apart from LAYERS so
# a sheet without site features keeps its exact bytes: a renderer declares these
# only when it draws one. ``fill`` is the paper tone, the same as the page's plan
# (SITE_STYLE in public/app/ui/connected-workspace.mjs); in CAD the layer colour
# is a light tone so a solid hatch reads like the paper.
SITE_LAYERS = {
    "A-SITE-PAVE": {"desc": "Site: paths, paving and parking", "aci": 254, "lw": 0.18, "lt": "CONTINUOUS",
                    "svg": "#b5b2a8", "fill": "#ecebe6"},
    "A-SITE-DECK": {"desc": "Site: decks and terraces", "aci": 41, "lw": 0.18, "lt": "DASHED",
                    "svg": "#b8a27e", "fill": "#efe6d6"},
    "A-SITE-PLNT": {"desc": "Site: gardens, lawns and play areas", "aci": 81, "lw": 0.18, "lt": "DASHED",
                    "svg": "#8db27a", "fill": "#e2eed6"},
    "A-SITE-POOL": {"desc": "Site: pools (outline and water)", "aci": 141, "lw": 0.25, "lt": "CONTINUOUS",
                    "svg": "#2b7bb9", "fill": "#cfe6f5"},
    "A-SITE-GATE": {"desc": "Site: gates on the plot line", "aci": 7, "lw": 0.7, "lt": "CONTINUOUS", "svg": "#33463c"},
    "A-SITE-IDEN": {"desc": "Site: feature names and pool sizes", "aci": 2, "lw": 0.18, "lt": "CONTINUOUS",
                    "svg": "#14507a"},
    # Launch test 2026-12-02 (C-2): a ramp and steps are drawn as themselves, not as
    # planting: their own tone, the steps' treads and the way up as an arrow.
    "A-SITE-RAMP": {"desc": "Site: ramps (outline and the way up)", "aci": 33, "lw": 0.25, "lt": "CONTINUOUS",
                    "svg": "#8a6a3c", "fill": "#efe2c8"},
    "A-SITE-STRS": {"desc": "Site: steps (outline, treads and the way up)", "aci": 33, "lw": 0.25, "lt": "CONTINUOUS",
                    "svg": "#6e5a3e", "fill": "#e9dfcf"},
}
# Unlike the standard site table these layers are added only for measured
# geometry, preserving existing sheets' styles, DXF layer order and handles.
MEASURED_SITE_LAYERS = {
    "A-SITE-WALL": {"desc": "Site: perimeter wall", "aci": 7, "lw": 0.35, "lt": "CONTINUOUS", "svg": "#36495b"},
    "A-SITE-PARK": {"desc": "Site: parking stalls", "aci": 8, "lw": 0.18, "lt": "CONTINUOUS", "svg": "#5d6670"},
}
SITE_KIND_LAYERS = {"paving": "A-SITE-PAVE", "deck": "A-SITE-DECK", "green": "A-SITE-PLNT", "pool": "A-SITE-POOL"}
SITE_ACCESS_LAYERS = {"ramp": "A-SITE-RAMP", "steps": "A-SITE-STRS"}


def site_kind_layer(kind: str) -> str:
    """The A-SITE-* layer of a site feature kind: a surface, a ramp or steps."""
    return SITE_KIND_LAYERS[kind] if kind in SITE_KIND_LAYERS else SITE_ACCESS_LAYERS[kind]


def layer_spec(name: str) -> dict:
    """The drawing layer ``name``: a standard layer, else a site layer."""
    if name in MEASURED_SITE_LAYERS:
        return MEASURED_SITE_LAYERS[name]
    return LAYERS[name] if name in LAYERS else SITE_LAYERS[name]


# Dash patterns on paper (mm): dash, gap, ... (dot = 0).
LINETYPE_MM = {
    "CONTINUOUS": (),
    "DASHED": (3.0, 1.5),
    "PHANTOM": (12.0, 1.5, 1.5, 1.5, 1.5, 1.5),
}


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
def font_size_mm(cap_height_mm: float) -> float:
    """Em size (SVG font-size, PDF Tf) that gives the ISO lettering height."""
    return float(cap_height_mm) / CAP_HEIGHT_RATIO


def model_size_m(paper_mm: float, scale: int) -> float:
    """Model-space size (metres) that plots at ``paper_mm`` for 1:``scale``."""
    return float(paper_mm) * float(scale) / 1000.0


def scale_bar_length_m(scale: int) -> tuple[float, int]:
    """A round scale-bar length (metres) near 50 mm on paper, and its divisions."""
    for length in (1, 2, 5, 10, 20, 50, 100, 200, 500, 1000):
        if length * 1000.0 / scale >= 35.0:
            return float(length), (4 if length in (2, 20, 200) else 5)
    return 1000.0, 5


def choose_sheet(width_m: float, depth_m: float) -> dict:
    """Pick the preferred standard paper and scale that hold a plan of this size.

    ``width_m``/``depth_m`` are the plan extents. Room is reserved for three
    dimension chains on every side and for the drawing title below the plan.
    Falls back to A0 at a computed (non-standard) scale for very large plans.
    """
    if not all(isinstance(v, (int, float)) and math.isfinite(v) and v > 0 for v in (width_m, depth_m)):
        raise ValueError("Plan extents must be positive finite metres")
    margin = DIMENSION["margin_mm"]
    frame = SHEET_FRAME_MM
    for paper, scale in SHEET_CANDIDATES:
        pw, ph = PAPER_MM[paper]
        area_w = pw - frame["left"] - frame["right"] - TITLE_BLOCK_WIDTH_MM - 8.0
        area_h = ph - frame["top"] - frame["bottom"] - 8.0
        need_w = width_m * 1000.0 / scale + 2 * margin
        need_h = depth_m * 1000.0 / scale + 2 * margin + 18.0
        if need_w <= area_w and need_h <= area_h:
            return {"paper": paper, "scale": scale, "standard_scale": True,
                    "paper_mm": [pw, ph]}
    pw, ph = PAPER_MM["A0"]
    area_w = pw - frame["left"] - frame["right"] - TITLE_BLOCK_WIDTH_MM - 8.0 - 2 * margin
    area_h = ph - frame["top"] - frame["bottom"] - 8.0 - 2 * margin - 18.0
    scale = int(math.ceil(max(width_m * 1000.0 / area_w, depth_m * 1000.0 / area_h)))
    return {"paper": "A0", "scale": scale, "standard_scale": False, "paper_mm": [pw, ph]}


def door_clear_width_ok(clear_width_m: float, use: str = "egress") -> bool:
    """True when a clear opening meets the cited minimum for ``use``."""
    return float(clear_width_m) + 1e-9 >= DOOR_CLEAR_WIDTH_MIN_M[use]["value"]


def stair_ok(riser_m: float, tread_m: float, kind: str = "dwelling") -> dict:
    """Return riser/tread findings for a stair against the cited table row."""
    row = STAIR[kind]
    out = {"riser_ok": float(riser_m) <= row["riser_max_m"]["value"] + 1e-9,
           "tread_ok": float(tread_m) + 1e-9 >= row["tread_min_m"]["value"]}
    if "riser_min_m" in row:
        out["riser_ok"] = out["riser_ok"] and float(riser_m) + 1e-9 >= row["riser_min_m"]["value"]
    low, high = STAIR["comfort_2r_plus_t_m"]["value"]
    out["comfort_ok"] = low - 1e-9 <= 2 * float(riser_m) + float(tread_m) <= high + 1e-9
    return out


# Building types that name a dwelling, matched as whole words of meta.type
# (review 2026-12-01 #4: «warehouse» contains «house»).
RESIDENTIAL_TYPE_WORDS = frozenset({
    "residential", "residence", "residences", "villa", "villas", "apartment", "apartments", "flat", "flats",
    "house", "houses", "townhouse", "townhouses", "home", "homes", "dwelling", "dwellings",
    "سكني", "سكنية", "فيلا", "شقة", "شقق", "عمارة", "منزل", "بيت"})


# A building type that names flats: its common stair serves several dwellings.
APARTMENT_TYPE_WORDS = frozenset({"apartment", "apartments", "flat", "flats", "شقة", "شقق", "عمارة", "عمائر"})

# One that names one house: its stair serves one home, and its rooms are one dwelling. Letters as _folded writes them.
HOUSE_TYPE_WORDS = frozenset({
    "villa", "house", "townhouse", "duplex", "home", "فيلا", "فيله", "فله", "بيت", "منزل", "قصر", "دوبلكس", "دبلكس",
    "تاونهاوس", "هاوس"})
# What makes such a word a place for people who are no family: a guest house, a care home, a palace for weddings.
# Every other phrase that holds a house word is a house (26 December 2026: a list of what a house may say of itself
# refused a «luxury villa with elevator» and a «فيلا نجدية» of four storeys for their one stair).
_NO_FAMILY = re.compile(
    r"\b(?:guests?|nursing|care|elderly|senior|retirement|orphans?|staff|workers?|labou?r|employees?|students?|youth|clubs?|"
    r"community (?:house|home)|(?:villa|house) compound|cultural|coffee|tea|museum|hostels?|hotels?|events?|weddings?|conference|restaurant)\b|"
    r"\b(?:ال|لل|ل)?(?:ضيافه|ضيوف|شباب|طلاب|طالبات|مسنين|كبار السن|عجزه|ايتام|رعايه|تمريض|نقاهه|عمال|عماله|موظفين|موظفات|"
    r"افراح|زفاف|مناسبات|احتفالات|مؤتمرات|ثقافه|ثقافي|متحف|نادي|نزل|فندق|فندقي|فندقيه|قهوه|مقهي|شاي|مطعم)\b")
# Read before what the type says the house has beside it: «villa with staff quarters», «فيلا وملحق ضيافة» are houses.
_BESIDE = re.compile(r"\b(?:with|and|plus|in)\b|\b(?:مع|في)\b|\s(?:و|ب(?!يت\b))(?=\w)|[+&،,(]")
_FLATS = re.compile(r"\b(?:apartments?|flats?)\b|\bو?(?:ال)?(?:شقه|شقق|شقت[اي]ن|عماره|عمائر)\b")


def _folded(kind) -> str:
    """A building's type in lower case, its words parted by spaces and the letters people write in two ways made one."""
    return str(kind or "").lower().replace("_", " ").translate(str.maketrans("أإآةى", "اااهي"))


def _family_words(kind) -> set:
    """The words of a building's type, or none where it names a place for people who are no family (_NO_FAMILY)."""
    text = _folded(kind)
    return set() if _NO_FAMILY.search(_BESIDE.split(text, maxsplit=1)[0]) else set(re.findall(r"[^\W\d_]+", text))


def one_house_type(kind) -> bool:
    """True when a building's type names one house: «فيلا نجدية من دورين» does, «بيت ضيافة», "staff_house" and
    «فيلا وشقتان» do not."""
    return bool(_family_words(kind) & HOUSE_TYPE_WORDS) and not _FLATS.search(_folded(kind))


def plain_home_type(kind) -> bool:
    """True for no type at all and for one that names a dwelling: «سكني», «فيلا»."""
    return not _folded(kind).strip() or bool(_family_words(kind) & (HOUSE_TYPE_WORDS | RESIDENTIAL_TYPE_WORDS))


def residential_type(kind) -> bool:
    """True when a building type names a dwelling, word by word (never inside a word)."""
    words = re.findall(r"[^\W\d_]+", str(kind or "").lower())
    return any(word in RESIDENTIAL_TYPE_WORDS for word in words)


def comfortable_stair(rise_m: float, kind: str = "dwelling", even: bool = False) -> tuple[int, float, float]:
    """(risers, riser_m, tread_m) of a comfortable stair for one rise.

    The fewest risers no higher than STAIR_COMFORT's riser (an even count when
    ``even``: two equal flights), and the tread from 2R + T = 0.62 kept within
    0.28-0.30. Never below the code limits of STAIR for ``kind``."""
    comfort = STAIR_COMFORT[kind]
    step = comfort["riser_max_m"]["value"] * (2 if even else 1)
    count = max(1, int(math.ceil(float(rise_m) / step - 1e-9)))
    risers = max(2, count * 2 if even else count)
    riser = float(rise_m) / risers
    low, high = comfort["tread_m"]["value"]
    # On a 5 mm grid (the same arithmetic as the default stair in stairs.mjs).
    tread = math.floor((STAIR_COMFORT["two_r_plus_t_m"]["value"] - 2 * riser) * 200 + 0.5) / 200
    tread = max(min(high, max(low, tread)), STAIR[kind]["tread_min_m"]["value"])
    return risers, riser, tread


def corridor_ok(width_m: float, context: str = "within_dwelling") -> bool:
    return float(width_m) + 1e-9 >= CORRIDOR_WIDTH_MIN_M[context]["value"]
