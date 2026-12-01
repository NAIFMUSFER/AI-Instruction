"""Authoritative supported requirement vocabulary. Source: acs_requirement_metrics.json."""
import json
from pathlib import Path
SPEC=json.loads(Path(__file__).with_name('acs_requirement_metrics.json').read_text(encoding='utf-8'))
METRICS=SPEC['metrics']
def unsupported_metrics(requirements):
    return sorted({str(r.get('metric')) for r in requirements if isinstance(r,dict) and r.get('metric') not in METRICS})
# Rows another module checks (review 2026-12-01): the owner's brief numbers
# (acs_brief_check) and his acceptance of a room finding (acs_residential_access),
# never acs_plan_review._program's own table.
CHECKED_ELSEWHERE=frozenset(k for k,v in METRICS.items() if v.get('checked_by'))
BRIEF_CHECKED=frozenset(k for k,v in METRICS.items() if v.get('checked_by')=='acs_brief_check')
