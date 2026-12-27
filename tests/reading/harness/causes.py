# -*- coding: utf-8 -*-
"""The verdict of a person who read each stopped text beside its building, by text and by a piece of the finding.
harm.py counts the causes from here; a stop that is not here is printed as NOT READ YET and is counted under no cause.
CAUSE[key] = (words, where in /home/user/wt/r1, whose fault: reader | measure | policy | question | open)."""

CAUSE = {
    "part": ("a number he gave to one flat, home, storey, floor or section is read as the whole building's",
             "acs_brief_check.py:1546,1558,1742,1895 (stated_room_count written without its owner; compared with the whole building at 5364)", "reader"),
    "part_of_sum": ("the first of two numbers that add up is read as the total",
                    "acs_brief_check.py:1558,1895", "reader"),
    "above": ("storeys said to be repeated, over the shops or over the villa are read as all the storeys",
              "acs_brief_check.py:785-830 (level_count; compared at acs_plan_review.py:868)", "reader"),
    "unasked": ("a thing he ruled out, cancelled, left to his budget or to the designer, or saw at another man's house is read as asked for",
                "acs_brief_check.py:2532,2566 (stated_space_present), 830 (level_count), 1493 (stated_room_size_m)", "reader"),
    "every": ("«every storey n flats» is held against the storey to which he gave its own number",
              "acs_brief_check.py:2473 (stated_units_per_level; compared at 5477)", "reader"),
    "list_size": ("the size of the last item of a «+» list is given to the first item",
                  "acs_brief_check.py:1493 (stated_room_size_m)", "reader"),
    "newline": ("a number at the end of one line is joined to the first word of the next line",
                "acs_brief_check.py:2384 (stated_dock_count)", "reader"),
    "other_word": ("a word of another meaning: lanes that wash cars read as a laundry room",
                   "acs_brief_check.py:2532 (stated_space_present)", "reader"),
    "beds": ("beds are counted from ward, isolation and intensive-care rooms alone, never from beds in a hotel room or an open hall",
             "acs_room_words.json:91-92, acs_brief_check.py:5364-5388", "measure"),
    "nothing_said": ("refused before the start as «does not say what to design to» though he said storeys, rooms, flats or sizes in words",
                     "acs_designer_workspace.py:725-737 (details_question), raised at 862", "reader"),
    "fair": ("refused before the start and he truly named no storeys, no number of rooms and no plot: a question may be fair, a refusal still stops him",
             "acs_designer_workspace.py:725-737", "question"),
    "closed": ("clinics are closed in the trial period: a rule of the product, not a reading",
               "acs_type_scopes.py:321-326", "policy"),
    "type": ("the type is read from one of its rooms: a mall with clinics, an optician with an eye clinic",
             "acs_designer_workspace.py:603", "reader"),
}

# text id -> [(a piece of the finding's words or message, cause)]
VERDICT = {
    "own-002": [("", "unasked")], "own-004": [("", "part")], "own-006": [("", "part")], "own-012": [("", "above")],
    "home-002": [("", "unasked")], "home-008": [("", "part")], "home-023": [("", "unasked")], "home-031": [("", "part")],
    "home-041": [("", "part")], "home-044": [("", "unasked")], "home-050": [("", "part")], "home-082": [("", "unasked")],
    "home-086": [("", "above")], "home-096": [("", "part")], "home-097": [("", "unasked")], "home-100": [("", "unasked")],
    "home-105": [("", "unasked")], "home-106": [("", "part")],
    "flats-001": [("", "part")], "flats-002": [("", "above")], "flats-006": [("شقتين", "every"), ("غرف نوم", "part")], "flats-008": [("", "above")],
    "flats-014": [("", "above")], "flats-016": [("", "part")], "flats-022": [("", "part")], "flats-023": [("", "every")], "flats-025": [("", "above")],
    "flats-033": [("", "unasked")], "flats-034": [("", "list_size")], "flats-039": [("", "every")], "flats-041": [("", "above")],
    "flats-046": [("", "part")], "flats-058": [("", "beds")], "flats-073": [("", "part")], "flats-084": [("", "part")], "flats-086": [("", "list_size")],
    "flats-089": [("", "part")], "flats-097": [("", "above")], "flats-098": [("", "part")],
    "work-007": [("", "newline")], "work-028": [("", "other_word")], "work-031": [("", "part")], "work-044": [("", "part_of_sum")],
    "work-053": [("", "type")], "work-079": [("", "unasked")], "work-080": [("", "part")],
    "work-088": [("", "closed")], "work-089": [("", "closed")], "work-092": [("", "closed")], "work-093": [("", "closed")],
    "work-094": [("TRIAL", "closed"), ("سرير", "beds")], "work-095": [("", "type")],
}
for i in ("home-034 home-039 home-045 home-049 home-063 home-065 home-073 home-092 home-093 home-098 home-102 "
          "flats-049 flats-063 flats-066 flats-080 flats-087 flats-093 flats-094 flats-101 flats-103 "
          "work-006 work-040 work-063 work-078 work-102 work-108").split():
    VERDICT[i] = [("BRIEF_NEEDS_DETAILS", "nothing_said")]
for i in "home-064 home-076 flats-021 flats-069".split():
    VERDICT[i] = [("BRIEF_NEEDS_DETAILS", "fair")]

# stops whose words the writer of the label called unclear: a fair reading may differ from the building drawn
UNCLEAR = {"home-044", "home-076", "home-082", "home-100", "flats-025"}


def cause_of(text_id, finding):
    """The cause of one stop, or None when no one has read it."""
    said = " ".join(str(finding.get(k) or "") for k in ("code", "said", "message"))
    for piece, cause in VERDICT.get(text_id, ()):
        if piece in said:
            return cause
    return None
