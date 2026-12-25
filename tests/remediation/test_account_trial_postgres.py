#!/usr/bin/env python3
"""A synthetic account lifecycle on local Unix-socket PostgreSQL, with the
real writer, project/account deletion functions, RLS roles and spend holds."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
import json
import os
from unittest.mock import patch

import test_design_trial_postgres as T
from test_design_trial_postgres import H, M, S, W

# In the order a database gets them: each of the later ones renews the first one's rule of
# what counts, which the deletion of a project uses by itself.
UPGRADE = "".join((T.MIGRATIONS / name).read_text() for name in (
    "20261219140000_acs_account_trial_usage.sql", "20261224130000_acs_reply_cut_not_counted.sql",
    "20261225150000_acs_unsaved_design_not_counted.sql"))
MARKERS = "acs_private.acs_deleted_trial_uses"
POLICY = H.DESIGNER.trial_admission


def usage(query, actor, used, pending=0):
    client = W.store_for(query, actor)
    assert H.DESIGNER.trial_usage(client, actor) == {"used": used, "pending": pending}
    assert H.DESIGNER.designs_counted(client, actor) == used
    balance = asyncio.run(H._trial_balance(client, actor, True, 1))
    assert balance == {"designer_remaining": max(0, 1 - used - pending), "designer_pending": pending}


def take(query, n, project, actor, refusal=None):
    row = T.design(n, project, actor)
    client = W.store_for(query, actor)
    limits = H._designer_job_limits(client, actor, None)
    T.hold(query, row)
    if refusal:
        before = W.windows(query)
        W.blocked(refusal, H._server_start_job, client, row, limits)
        assert W.windows(query) == before
        T.hold(query, row, release=True)
    else:
        assert H._server_start_job(client, row, limits) == [{"id": row["id"], "state": "RUNNING"}]
    return row


def finish(query, row, code, session="oai_synthetic"):
    T.update(query, row, finish=code, session_id=session)
    sql = S.settle("job:" + row["id"], 1, key=W.KEY)
    assert json.loads(query(M.as_user(row["created_by"], "select " + sql + ";")))["state"] == "SETTLED"


def remove(project):
    return M.as_user(M.OWNER, f"select public.acs_project_delete_prepare('{project}');"
                     f"select public.acs_delete_project('{project}');")


def private_surface(query):
    assert query(f"select string_agg(attname,',' order by attnum) from pg_attribute "
                 f"where attrelid='{MARKERS}'::regclass and attnum>0 and not attisdropped;") == "actor,started_at"
    assert query(f"select relrowsecurity from pg_class where oid='{MARKERS}'::regclass;") == "t"
    for role in ("anon", "authenticated"):
        assert query(f"select has_table_privilege('{role}','{MARKERS}',"
                     "'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER');") == "f"
        query(M.as_user(M.OWNER, f"select * from {MARKERS};", role), "permission denied")
        query(M.as_user(M.OWNER, "select * from acs_private.acs_trial_totals(null,null,null,null);", role),
              "permission denied")
    rpc = f"select public.acs_server_design_usage({W.q(W.KEY)}, {S.jcaps(POLICY())});"
    query(M.as_user(M.OWNER, rpc, "anon"), "permission denied")
    query(M.as_user("", rpc), "ACS_WRITE_UNAVAILABLE")
    query(M.as_user(M.OWNER, rpc.replace(W.KEY, "x" * 64)), "ACS_WRITE_UNAVAILABLE")
    W.blocked("PROJECT_ACCESS_DENIED", H.DESIGNER.trial_usage, W.store_for(query, M.OWNER), M.EDITOR)
    query(M.as_user(M.OWNER, "select public.acs_finisher_prune_trial(null);"), "permission denied")
    query(M.as_user("", "select public.acs_finisher_prune_trial(null);", "anon"), "ACS_SPEND_REFUSED")
    print("PASS aggregate requires the caller and writer, no client table, helper or cleanup authority")


def rollback(query):
    """Maintenance rollback keeps FK cleanup, data and the authenticated writer intact."""
    def snapshot():
        return (query(T.DATA), query(T.SIGNATURE),
                query(f"select jsonb_agg(to_jsonb(m) order by actor,started_at) from {MARKERS} m;"))

    before = snapshot()
    query("begin;" + T.UPGRADE + """
        alter table public.acs_projects disable trigger acs_keep_trial_use;
        revoke execute on function public.acs_server_design_usage(text,jsonb) from authenticated;
        revoke execute on function public.acs_finisher_prune_trial(text) from anon;
        commit;
    """)
    assert snapshot() == before
    assert query("select acs_private.acs_member_writes_closed();") == "t"
    query(M.as_user(M.OWNER, "select public.acs_server_design_usage(null,null);"), "permission denied")
    query("begin;" + UPGRADE + """
        alter table public.acs_projects enable trigger acs_keep_trial_use;
        commit;
    """)
    assert snapshot() == before
    usage(query, M.OWNER, 1)
    print("PASS maintenance rollback and re-upgrade preserve roles, counts, holds and marker data")


def lifecycle(query):
    second, shared = S.PROJECTS[:2]
    query(f"insert into public.acs_projects(id,owner_id,name) values ('{second}','{M.OWNER}','Second'),"
          f"('{shared}','{M.OWNER}','Shared');"
          f"insert into public.acs_project_members(project_id,user_id,role) values ('{shared}','{M.EDITOR}','editor');")
    # A historical settlement with no surviving job says nothing about trial usage.
    orphan = T.design(300, M.MISSING)
    T.hold(query, orphan)
    query(M.as_user(M.OWNER, "select " + S.settle("job:" + orphan["id"], 1, key=W.KEY) + ";"))
    query(UPGRADE + UPGRADE)
    usage(query, M.OWNER, 0)

    paid = take(query, 301, M.MISSING, M.OWNER)
    usage(query, M.OWNER, 0, 1)
    query(remove(M.MISSING), "ACS_PROJECT_BUSY")
    take(query, 302, second, M.OWNER, "GENERATION_BUSY")
    finish(query, paid, H.DESIGNER.CLOSED_TYPE)
    usage(query, M.OWNER, 1)
    take(query, 303, second, M.OWNER, "DESIGNER_ACCOUNT_DAILY_LIMIT")
    stamp = query(f"select created_at from public.acs_workspace_jobs where id='{paid['id']}';")
    query("begin;" + remove(M.MISSING) + "rollback;")
    assert query(f"select count(*) from {MARKERS};") == "0"
    usage(query, M.OWNER, 1)
    query(remove(M.MISSING))
    assert query(f"select count(*) from public.acs_workspace_jobs where id='{paid['id']}';") == "0"
    assert query(f"select started_at from {MARKERS} where actor='{M.OWNER}';") == stamp
    usage(query, M.OWNER, 1)
    usage(query, M.STRANGER, 0)
    take(query, 304, second, M.OWNER, "DESIGNER_ACCOUNT_DAILY_LIMIT")
    rollback(query)
    with patch.dict(os.environ, {"ACS_DESIGNER_PER_ACCOUNT": "2"}):
        limits = H._designer_job_limits(W.store_for(query, M.OWNER), M.OWNER, None)
        winner, = T.race(query, limits, 315, [M.PROJECT, second], lose_reply=True)
        T.update(query, winner, finish="DESIGNER_START_FAILED", session_id="oai_prelaunch")
        T.hold(query, winner, release=True)
    usage(query, M.OWNER, 1)
    print("PASS no historical inference, pending protection, hidden paid output, deletion and rollback")

    other = take(query, 305, shared, M.EDITOR)
    finish(query, other, "STALE_REVISION", "sesn_synthetic")
    usage(query, M.EDITOR, 1)
    query(M.as_user(M.OWNER, f"update public.acs_project_members set role='viewer' where "
                             f"user_id='{M.EDITOR}' and project_id='{shared}';"))
    assert query(M.as_user(M.EDITOR, "select count(*) from public.acs_workspace_jobs;")) == "0"
    usage(query, M.EDITOR, 1)
    take(query, 306, M.PROJECT, M.EDITOR, "DESIGNER_ACCOUNT_DAILY_LIMIT")
    query(remove(shared))
    usage(query, M.EDITOR, 1)
    take(query, 307, M.PROJECT, M.EDITOR, "DESIGNER_ACCOUNT_DAILY_LIMIT")
    assert query(f"select count(*) from {MARKERS};") == "2"
    with patch.dict(os.environ, {"ACS_DESIGNER_PER_ACCOUNT": "2"}):
        shared_job = take(query, 308, M.PROJECT, M.EDITOR)
        finish(query, shared_job, H.DESIGNER.CLOSED_TYPE)
    assert query(M.as_user(M.EDITOR, "select public.acs_account_delete_blockers();")) == "{}"
    query(M.as_user(M.EDITOR, "select public.acs_delete_my_account();"))
    assert query(f"select count(*) from {MARKERS} where actor='{M.EDITOR}';") == "0"
    assert query(f"select created_by is null from public.acs_workspace_jobs where id='{shared_job['id']}';") == "t"
    usage(query, M.OWNER, 1)
    print("PASS lost editor role and owner deletion retain only that editor's count, account deletion erases it")


def outcomes(query):
    """Exercise both policies on the same original rows in one transaction."""
    project = S.PROJECTS[2]
    query(f"insert into public.acs_projects(id,owner_id,name) values ('{project}','{M.OWNER}','Outcomes');")
    base = {"kind": "designer", "session_id": "sesn_synthetic"}
    cases = [(dict(base, session_id=None), "PROVIDER_OUTCOME_UNKNOWN"),
             (dict(base, session_id=None, reused_reading={}), None),
             (base, None), (base, "STALE_REVISION"),
             (base, "PROVIDER_OUTCOME_UNKNOWN"), (base, "A_CODE_ADDED_TOMORROW")]
    cases.extend((base, error) for error in POLICY()["skip_errors"])
    cases.extend((dict(base, provider_failure=reason), "OTHER") for reason in POLICY()["skip_failures"])
    rows = []
    for i, (cp, err) in enumerate(cases):
        code = W.q(err) if err else "null"
        state = "FAILED" if err else "SUCCEEDED"
        row = T.design(330 + i, project)
        rows.append(f"('{row['id']}','{project}','{M.OWNER}','{row['worker_id']}','{row['input_hash']}',"
                    f"'{state}',{code},{S.jcaps(cp)},now()-interval '25 hours')")
    query("insert into public.acs_workspace_jobs(id,project_id,created_by,worker_id,input_hash,state,"
          "error_code,checkpoint,created_at) values " + ",".join(rows) + ";")
    usage(query, M.OWNER, 3)
    query(remove(project))
    usage(query, M.OWNER, 3)
    assert query(f"select count(distinct started_at) from {MARKERS};") == "2"
    with patch.dict(os.environ, {"ACS_DESIGNER_LIMIT_SINCE": "24h"}):
        usage(query, M.OWNER, 1)
        query(M.as_user("", f"select public.acs_finisher_prune_trial({W.q(W.KEY)});", "anon"))
        usage(query, M.OWNER, 1)
    assert query(f"select count(*) from {MARKERS};") == "1"
    print("PASS saved, unsaved, same-timestamp, free and expired trial cases")


def simultaneous_deletes(query):
    """An editor closes their account while the owner deletes the project.
    Keep each transaction open in turn to catch opposite FK lock order."""
    for i, project in enumerate(S.PROJECTS[3:5]):
        actor = S.CROWD[i]
        query(f"insert into auth.users values ('{actor}');"
              f"insert into public.acs_projects(id,owner_id,name) values ('{project}','{M.OWNER}','Shared');"
              f"insert into public.acs_project_members(project_id,user_id,role) values ('{project}','{actor}','editor');")
        finish(query, take(query, 370 + i, project, actor), H.DESIGNER.CLOSED_TYPE)
        account_first = i == 0
        auth_sql = (f"select 1 from auth.users where id='{actor}' for update;select pg_sleep(0.60);"
                    if account_first else "select pg_sleep(0.15);")
        auth_sql += f"delete from auth.users where id='{actor}';"
        project_sql = ("select pg_sleep(0.15);" + remove(project) if account_first
                       else remove(project) + "select pg_sleep(0.60);")
        with ThreadPoolExecutor(max_workers=2) as pool:
            deleting = pool.submit(query, "begin;" + auth_sql + "commit;")
            try:
                query("begin;" + project_sql + "commit;")
            except RuntimeError as exc:
                # The owner can get an immediate retryable busy response if
                # the account is already closing. No other failure is safe.
                assert "ACS_PROJECT_BUSY" in str(exc), str(exc)
                deleting.result()
                assert query(f"select count(*) from public.acs_projects where id='{project}';") == "1"
                query(remove(project))
            deleting.result()
        assert query(f"select count(*) from auth.users where id='{actor}';") == "0"
        assert query(f"select count(*) from public.acs_projects where id='{project}';") == "0"
        assert query(f"select count(*) from {MARKERS} where actor='{actor}';") == "0"
    print("PASS simultaneous editor removal and project deletion in either order")


def cascade(query):
    # Model the provider dashboard deleting an owner directly via auth.users,
    # while a surviving editor still owns the trial use on the deleted project.
    me, other, project = M.OWNER, M.STRANGER, S.PROJECTS[0]
    query(f"insert into public.acs_project_members(project_id,user_id,role) values ('{project}','{other}','editor');")
    editor_job = take(query, 380, project, other)
    finish(query, editor_job, H.DESIGNER.CLOSED_TYPE)
    staff = T.design(381, project, M.VIEWER)
    query(f"insert into public.acs_project_members(project_id,user_id,role) values ('{project}','{M.VIEWER}','editor');")
    query(M.as_user(M.VIEWER, "select " + S.reserve("job:" + staff["id"], "designer", 1, team=True,
                                                       job=staff["id"], key=W.KEY) + ";"))
    client = W.store_for(query, M.VIEWER)
    assert H._server_start_job(client, staff, H._job_limits(client, M.VIEWER, "gen", None))
    finish(query, staff, "SYNTHETIC")
    usage(query, M.VIEWER, 0)
    # The owner also has a counted job on a still-live project.
    with patch.dict(os.environ, {"ACS_DESIGNER_PER_ACCOUNT": "2"}):
        finish(query, take(query, 382, project, me), H.DESIGNER.CLOSED_TYPE)
    query(f"delete from auth.users where id='{me}';")
    assert query(f"select count(*) from public.acs_projects where owner_id='{me}';") == "0"
    assert query(f"select count(*) from {MARKERS};") == "1"
    usage(query, other, 1)
    usage(query, M.VIEWER, 0)
    query(M.as_user(other, "select public.acs_delete_my_account();"))
    assert query(f"select count(*) from {MARKERS};") == "0"
    print("PASS auth.users owner cascade, surviving editor, exempt staff, final account removal")


if __name__ == "__main__":
    env = {"ACS_ENV": "test", "ACS_SPEND_LEDGER_KEY": W.KEY, "ACS_DESIGNER_USER_IDS": "*",
           "ACS_DESIGNER_PER_ACCOUNT": "1", "ACS_DESIGNER_LIMIT_SINCE": "2001-01-01T00:00:00Z"}
    limiter = H.RL.RateLimiter(backend=H.RL.MemoryBackend(),
        limits={"gen_hour": 25, "gen_day": 50, "edit_hour": 30, "global_day": 400})
    with patch.dict(os.environ, env), patch.object(H.RL, "default_limiter", return_value=limiter), \
            patch.object(H.SPEND, "comparison_accounts", return_value={}), W.cluster() as run:
        S.clear_of_midnight(40)
        W.receipts(run)
        private_surface(run)
        lifecycle(run)
        outcomes(run)
        simultaneous_deletes(run)
        cascade(run)
