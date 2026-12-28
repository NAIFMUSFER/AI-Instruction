"""What ACS's own tables know: the families, the present and absent keys, the counted kinds."""
import json
import acs_brief_check as B
print("FAMILIES")
for k, v in B.FAMILIES.items():
    print(" ", k, sorted(v[0]), "|", v[2])
print("PRESENT")
for k, v in B._PRESENT.items():
    print(" ", k, "| words", str(v[0])[:60], "| roles", sorted(v[1])[:6])
print("ABSENT", [(s[0], s[3]) for s in B.ABSENT_SPECS])
print("STOREY_KEYS", sorted(B.STOREY_KEYS), "WC", B._WC_FAMILIES, "EVERY_PATH", sorted(B._EVERY_PATH_FAMILIES))
print("MAJLIS_NAMED", list(B._MAJLIS_NAMED), "ASK_COUNTS", list(B._ASK_COUNTS))
print("ACCEPTABLE", B.ACCEPTABLE)
print("METRICS", B.METRICS)
