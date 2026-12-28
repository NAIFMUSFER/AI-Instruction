"""P10: a kind of room asked for and NOT ONE drawn: asked in a home, only told elsewhere (acs_brief_check._measured, not _lived_in)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tiny import *
import acs_brief_check as B
for kind, drawn in (("villa", beds(2)), ("office", [r("h", "بهو", "lobby")]), ("warehouse", [r("h", "صالة", "warehouse", 20, 10)]), ("school", [r("h", "بهو", "lobby")])):
    m = plan([GROUND], {"g": drawn}, kind=kind)
    for family, n in (("meeting_room", 2), ("office", 6), ("majlis", 1), ("bathroom", 2), ("classroom", 12), ("shop", 3)):
        block, notes = B.check(m, [count(family, n, source_id="brief:text")], "نص")
        print("%-10s lived_in=%-5s %-13s %2d asked, 0 drawn -> %s" % (kind, B._lived_in(m), family, n, "ASKED" if block else "TOLD only" if notes else "nothing"))
