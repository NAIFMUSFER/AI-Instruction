#!/usr/bin/env python3
"""Run the real server writer on private Unix-socket PostgreSQL.

Every RPC runs in a fresh process. All subjects, keys, jobs and spending
records are synthetic. No external database or model provider is contacted.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import os
import threading
from unittest.mock import patch

import test_server_writes_postgres as W
from test_server_writes_postgres import H, M, S, PlanError


MIGRATIONS = M.ROOT / "supabase/migrations"
UPGRADE = (MIGRATIONS / "20261219130000_acs_design_trial_admission.sql").read_text()
BASELINE = (MIGRATIONS / "20261218130000_acs_server_writes.sql").read_text()
RESTORE = BASELINE[BASELINE.index("create or replace function public.acs_server_start_job("):
                   BASELINE.index("-- Equivalent to the former update policy")]
SIGNATURE = """
  select jsonb_build_array(oid,proowner,proacl,prosecdef,proconfig,proargnames,prorettype)
    from pg_proc where oid = 'public.acs_server_start_job(text,uuid,uuid,jsonb,jsonb,uuid)'::regprocedure;
"""
DATA = """
  select md5(jsonb_build_array(
    (select jsonb_agg(to_jsonb(j) order by id) from public.acs_workspace_jobs j),
    (select jsonb_agg(to_jsonb(h) order by hold_key) from acs_private.acs_spend_holds h),
    (select jsonb_agg(to_jsonb(w) order by to_jsonb(w)) from acs_private.acs_rate_limit_windows w)
  )::text);
"""


def design(n, project, actor=M.OWNER):
    return dict(W.job(n, "design", project), created_by=actor, worker_id=f"bbbbbbbb-0000-4000-8000-{n:012d}",
                checkpoint={"kind": H.DESIGNER.KIND, "session_id": None})


def hold(query, row, *, release=False):
    ident = row["id"]
    key = "job:" + ident
    sql = S.release(key, key=W.KEY) if release else S.reserve(key, "designer", 1, job=ident, key=W.KEY)
    result = json.loads(query(M.as_user(row["created_by"], "select " + sql + ";")))
    assert result["ok"] and result["state"] == ("RELEASED" if release else "HELD")


def update(query, row, *, finish=None, **changes):
    body = {"checkpoint": dict(row["checkpoint"], **changes)}
    if finish:
        body.update(state="FAILED", error_code=finish, finished_at=datetime.now(timezone.utc).isoformat())
    client = W.store_for(query, row["created_by"])
    path = H._job_query(row["project_id"], row["id"]) + "&select=id,state&state=eq.RUNNING"
    result = client._request("PATCH", path, body, prefer="return=representation")
    assert result == [{"id": row["id"], "state": "FAILED" if finish else "RUNNING"}]


def race(query, limits, start, projects, *, lose_reply=False):
    """Skip the shared Python guard as two overlapping deployments would."""
    rows = [design(start + i, project) for i, project in enumerate(projects)]
    for row in rows:
        hold(query, row)
    gate = threading.Barrier(len(rows))

    def attempt(row):
        def overlap(sql):
            # Keep the first winner uncommitted while the other client starts.
            return query("begin;" + sql + "do $$ begin perform pg_sleep(0.12); end $$; commit;")

        client = W.store_for(overlap, row["created_by"])
        original = client._transport
        tokens = []

        def transport(**kwargs):
            tokens.append(json.loads(kwargs["body"])["p_attempt"])
            result = original(**kwargs)
            if lose_reply and len(tokens) == 1 and json.loads(result[1])["rows"]:
                raise PlanError("STORE_UNAVAILABLE", "synthetic lost COMMIT reply")
            return result

        gate.wait(10)
        with patch.object(client, "_transport", transport):
            try:
                assert H._server_start_job(client, row, limits) == [{"id": row["id"], "state": "RUNNING"}]
            except PlanError as exc:
                assert exc.code == "GENERATION_BUSY" and len(tokens) == 1
                hold(query, row, release=True)
                return None
        if lose_reply:
            assert len(tokens) == 2 and tokens[0] == tokens[1]
        return row

    with ThreadPoolExecutor(max_workers=len(rows)) as pool:
        return [r for r in pool.map(attempt, rows) if r]


def verify(query):
    # Start with the deployed writer contract, including signed writes.
    query(RESTORE)
    W.receipts(query)
    signature = query(SIGNATURE)
    owner = W.store_for(query, M.OWNER)
    limits = H._designer_job_limits(owner, M.OWNER, None)
    legacy = H._job_limits(owner, M.OWNER, "gen", None)
    projects = [M.PROJECT, M.MISSING]
    a, b = S.PROJECTS[:2]
    query(f"insert into public.acs_projects(id,owner_id,name) values ('{a}','{M.OWNER}','C'),"
          f"('{b}','{M.OWNER}','D');")
    assert limits["design_trial"]["limit"] == 1 and "design_trial" not in legacy
    originals = race(query, limits, 100, projects)
    assert len(originals) == 2 and W.windows(query)["gen_hour"] == 2
    print("PASS original RPC accepts extra keys and reproduces two admissions for one place")
    before = query(DATA)
    query(UPGRADE + UPGRADE)
    assert query(DATA) == before and query(SIGNATURE) == signature
    assert query("select acs_private.acs_member_writes_closed();") == "t"
    update(query, originals[0], finish="DESIGNER_START_FAILED", session_id="oai_prelaunch")
    update(query, originals[1], finish="OTHER", session_id="sesn_busy", provider_failure="DESIGNER_PROVIDER_BUSY")
    for row in originals:
        hold(query, row, release=True)
    print("PASS repeatable upgrade preserves jobs, holds, quotas, ownership and grants")

    # The same races now share one slot even during an ambiguous response.
    winner, = race(query, limits, 102, projects, lose_reply=True)
    assert W.windows(query) == {"gen_hour": 3, "gen_day": 3, "global_day": 3}
    assert query("select count(*) from acs_private.acs_spend_holds where state='HELD';") == "1"
    assert H._server_start_job(owner, winner, limits) == []  # a fresh attempt cannot claim the worker
    assert query("select count(*) from pg_locks where locktype='advisory';") == "0"
    print("PASS cross-project race, lost reply, fresh duplicate, one worker and one quota hit")

    def denied(row, code, policy=limits):
        before = W.windows(query)
        hold(query, row)
        W.blocked(code, H._server_start_job, owner, row, policy)
        hold(query, row, release=True)
        assert before == W.windows(query)
        assert query(f"select count(*) from public.acs_workspace_jobs where id='{row['id']}';") == "0"

    update(query, winner, start="unconfirmed")
    denied(design(104, a), "GENERATION_BUSY")
    update(query, winner, session_id="sesn_confirmed")
    denied(design(105, a), "DESIGNER_ACCOUNT_DAILY_LIMIT")
    denied(dict(design(106, b), expected_head="stale"), "STALE_REVISION")
    denied(design(107, a), "STORE_UNAVAILABLE", dict(limits, design_trial={"limit": 1}))
    print("PASS pending and confirmed refusals, stale head and invalid policy leave no job or quota hit")

    query(M.as_user(M.VIEWER, "select public.acs_server_start_job(null,null,null,null,null,null);", "anon"),
          "permission denied")
    for actor in (M.VIEWER, M.STRANGER):
        W.blocked("PROJECT_ACCESS_DENIED", H._server_start_job, W.store_for(query, actor),
                  design(108, M.PROJECT, actor), limits)
    update(query, winner, finish=H.DESIGNER.CLOSED_TYPE, session_id="sesn_paid")
    denied(design(109, b), "DESIGNER_ACCOUNT_DAILY_LIMIT")
    editor = W.store_for(query, M.EDITOR)
    other = design(110, M.PROJECT, M.EDITOR)
    hold(query, other)
    assert H._server_start_job(editor, other, limits)
    update(query, other, finish="SYNTHETIC", session_id="sesn_editor")
    print("PASS only authenticated members, independent editor quota, paid withheld output counted")

    # Mixed-version workers and exempt accounts send no policy. Old jobs still
    # occupy their place for the new worker while awaiting a session.
    old = design(111, a)
    hold(query, old)
    assert H._server_start_job(owner, old, legacy)
    free = dict(design(112, b), checkpoint={"kind": "designer", "reused_reading": {"same_project": True}})
    before = W.windows(query)
    assert H._server_start_job(owner, free, None)
    assert before == W.windows(query)
    with patch.dict(os.environ, {"ACS_DESIGNER_PER_ACCOUNT": "2"}):
        two = H._designer_job_limits(owner, M.OWNER, None)
    denied(design(113, M.MISSING), "GENERATION_BUSY", two)
    query(f"update public.acs_workspace_jobs set created_at=now()-interval '4 hours' where id='{old['id']}';")
    denied(design(118, M.MISSING), "GENERATION_BUSY", two)
    assert query(M.as_user(M.OWNER, f"select public.acs_release_stale_job('{a}');")) == "1"
    assert query(f"select state from public.acs_workspace_jobs where id='{old['id']}';") == "FAILED"
    assert query(f"select state from acs_private.acs_spend_holds where job_id='{old['id']}';") == "SETTLED"
    accepted = design(114, M.MISSING)
    hold(query, accepted)
    assert H._server_start_job(owner, accepted, two)
    update(query, accepted, finish=H.DESIGNER.SESSION_GONE, session_id="sesn_gone")
    update(query, free, finish="SYNTHETIC")
    print("PASS legacy and unlimited contract, free reuse, stale release returns trial place and settles hold")

    query(f"update public.acs_workspace_jobs set created_at=now()-interval '25 hours' where id='{winner['id']}';")
    denied(design(115, a), "DESIGNER_ACCOUNT_DAILY_LIMIT")
    with patch.dict(os.environ, {"ACS_DESIGNER_LIMIT_SINCE": "24h"}):
        rolling = H._designer_job_limits(owner, M.OWNER, None)
    denied(design(119, a), "DESIGNER_ACCOUNT_DAILY_LIMIT",
           dict(rolling, design_trial=dict(rolling["design_trial"], limit=0)))
    current = design(116, a)
    hold(query, current)
    with patch.dict(os.environ, {"ACS_SPEND_LEDGER_KEY": "x" * 64}):
        W.blocked("STORE_UNAVAILABLE", H._server_start_job, owner, current, rolling)
    strict = W.store_for(lambda sql: query("begin isolation level repeatable read;" + sql + "commit;"), M.OWNER)
    W.blocked("STORE_UNAVAILABLE", H._server_start_job, strict, current, rolling)
    before = W.windows(query)
    try:
        H._server_start_job(owner, current, dict(rolling, gen_day=1))
    except H.E.AcsApiError as exc:
        assert exc.code == H.E.ACS_RATE_LIMITED
    else:
        raise AssertionError("missing daily refusal")
    assert W.windows(query) == before
    assert H._server_start_job(owner, current, rolling)
    update(query, current, finish="SYNTHETIC", session_id="oai_current")
    print("PASS fixed trial, rolling window, session gone, wrong writer, isolation and daily refusal rollback")

    with patch.dict(os.environ, {"ACS_DESIGNER_LIMIT_SINCE": "24h", "ACS_DESIGNER_PER_ACCOUNT": "3"}):
        three = H._designer_job_limits(owner, M.OWNER, None)
    before = W.windows(query)
    group = race(query, three, 120, projects + [a, b])
    assert len(group) == 2
    assert W.windows(query) == {k: v + 2 for k, v in before.items()}
    for row in group:
        update(query, row, finish="DESIGNER_START_FAILED", session_id="oai_prelaunch")
        hold(query, row, release=True)
    print("PASS four projects compete for two remaining slots and only two consume quota")

    assert query("select count(*) from public.acs_workspace_jobs where state='RUNNING';") == "0"
    before = query(DATA)
    query(RESTORE)
    assert query(DATA) == before and query(SIGNATURE) == signature
    query(UPGRADE)
    assert query(DATA) == before and query(SIGNATURE) == signature
    denied(design(117, a), "DESIGNER_ACCOUNT_DAILY_LIMIT", rolling)
    print("PASS function-only rollback and re-upgrade preserve all recorded data and grants")


if __name__ == "__main__":
    env = {"ACS_ENV": "test", "ACS_SPEND_LEDGER_KEY": W.KEY, "ACS_DESIGNER_USER_IDS": "*",
           "ACS_DESIGNER_PER_ACCOUNT": "1", "ACS_DESIGNER_LIMIT_SINCE": "2001-01-01T00:00:00Z"}
    limiter = H.RL.RateLimiter(backend=H.RL.MemoryBackend(),
        limits={"gen_hour": 25, "gen_day": 50, "edit_hour": 30, "global_day": 400})
    with patch.dict(os.environ, env), patch.object(H.RL, "default_limiter", return_value=limiter), \
            patch.object(H.SPEND, "comparison_accounts", return_value={}), W.cluster() as run:
        S.clear_of_midnight(40)
        verify(run)
