#!/usr/bin/env python3
"""Hold genuine writer transactions open on private synthetic PostgreSQL.

Check both project deletion RPCs, shared-account preflight and final closure
without relying on network requests or timing races.
"""
from contextlib import contextmanager, ExitStack
import json
import os
import subprocess
from unittest.mock import patch

import test_account_trial_postgres as A
import test_photoreal_postgres as P
from test_account_trial_postgres import H, M, S, T, W

GUARD = (T.MIGRATIONS / "20261219150000_acs_delete_admission_guard.sql").read_text()


@contextmanager
def uncommitted(psql, sql):
    """Keep the transaction open until the other connection has checked it."""
    with subprocess.Popen(psql, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, text=True) as conn:
        try:
            conn.stdin.write("begin; set local statement_timeout='20s'; "
                             "set local idle_in_transaction_session_timeout='30s';\n"
                             + sql + "\n\\echo HOLDING\n")
            conn.stdin.flush()
            result = ""
            while True:
                line = conn.stdout.readline()
                if not line:
                    raise AssertionError(conn.stderr.read().replace(W.KEY, "[test key]")[:400])
                if line.strip() == "HOLDING":
                    break
                result = line.strip()
            yield result
            _, err = conn.communicate("commit;\n", timeout=20)
            assert conn.returncode == 0, err.replace(W.KEY, "[test key]")[:400]
        finally:
            if conn.poll() is None:
                conn.kill()


def project(actor, project, prepare=False):
    fn = "acs_project_delete_prepare" if prepare else "acs_delete_project"
    return M.as_user(actor, f"select public.{fn}('{project}');")


def account(actor, prepare=False):
    fn = "acs_account_delete_blockers" if prepare else "acs_delete_my_account"
    return M.as_user(actor, f"select public.{fn}();")


def guard(query, psql):
    owner, editor, shared = M.OWNER, M.EDITOR, M.MISSING
    query(f"insert into public.acs_project_members(project_id,user_id,role) values ('{shared}','{editor}','editor');")
    query(GUARD + GUARD)
    for role in ("anon", "authenticated"):
        query(M.as_user(editor, f"select acs_private.acs_guard_shared_work('{owner}');", role), "permission denied")
    for actor in (editor, M.VIEWER, M.STRANGER):
        query(project(actor, shared), "ACS_PROJECT_ACCESS_DENIED")
    begin = "begin isolation level repeatable read;"
    query(begin + project(owner, shared), "ACS_PROJECT_BUSY")
    query(begin + account(editor), "ACS_ACCOUNT_BUSY")
    with uncommitted(psql, f"select 1 from public.acs_project_members where project_id='{shared}' "
                           f"and user_id='{editor}' for share;"):
        query(project(owner, shared, True), "ACS_PROJECT_BUSY")
        query(project(owner, shared), "ACS_PROJECT_BUSY")
        query(account(editor), "ACS_ACCOUNT_BUSY")
    print("PASS role checks, snapshot isolation refusal, account and project retries while membership held")

    # One uncommitted design insert between the two owner calls. The final
    # delete cannot trust the read during preparation. Holds survive untouched.
    query(project(owner, shared, True))
    row = T.design(742, shared, editor)
    T.hold(query, row)
    with ExitStack() as transactions:
        writer = W.store_for(lambda sql: transactions.enter_context(uncommitted(psql, sql)), editor)
        limits = H._designer_job_limits(writer, editor, None)
        result = H._server_start_job(writer, row, limits)
        assert result == [{"id": row["id"], "state": "RUNNING"}]
        assert query(f"select count(*) from public.acs_workspace_jobs where id='{row['id']}';") == "0"
        for prep in (True, False):
            query(project(owner, shared, prep), "ACS_PROJECT_BUSY")
        query(account(editor), "ACS_ACCOUNT_BUSY")
    assert query(f"select state from public.acs_workspace_jobs where id='{row['id']}';") == "RUNNING"
    assert query(f"select state from acs_private.acs_spend_holds where job_id='{row['id']}';") == "HELD"
    for prep in (True, False):
        query(account(editor, prep), "ACS_ACCOUNT_JOB_RUNNING")
        query(project(owner, shared, prep), "ACS_PROJECT_BUSY")
    assert query(account(M.VIEWER, True)) == "{}"
    print("PASS both project delete phases refuse an overlapping admission, no missing job or lost hold")

    # The finisher acquires jobs before projects. An owner must not wait on
    # that lock while holding the project and deadlock the finisher.
    with uncommitted(psql, f"select 1 from public.acs_workspace_jobs where id='{row['id']}' for update;"):
        query(project(owner, shared), "ACS_PROJECT_BUSY")
    # Simulate a live design continuing after the daily spending reset.
    T.update(query, row, session_id="sesn_synthetic")
    query(f"update public.acs_workspace_jobs set created_at=now()-interval '6 hours' where id='{row['id']}';"
          f"update acs_private.acs_spend_holds set wait_until=now()-interval '20 minutes',refused_at=null "
          f"where job_id='{row['id']}';")
    for prep in (True, False):
        query(account(editor, prep), "ACS_ACCOUNT_JOB_RUNNING")
    query(f"update acs_private.acs_spend_holds set wait_until=now()-interval '4 hours',"
          f"refused_at=now()-interval '5 hours' where job_id='{row['id']}';")
    query("begin;" + account(editor, True) + account(editor) + "rollback;")
    A.finish(query, row, "SYNTHETIC")
    query(A.remove(shared))
    assert query(account(editor, True)) == "{}"
    print("PASS resumed design remains protected, bounded abandoned-wait delay and normal post-finish retry")

    # The photoreal RPC uses an FK lock rather than the server job writer.
    # A single transaction held open exercises both deletion phases.
    photo = "dddddddd-dddd-4ddd-8ddd-000000000861"
    query(project(owner, M.PROJECT, True))
    with uncommitted(psql, M.as_user(editor, "select " + P.begin(M.PROJECT, photo) + ";")) as result:
        assert json.loads(result)["created"] is True
        for prep in (True, False):
            query(project(owner, M.PROJECT, prep), "ACS_PROJECT_BUSY")
        query(account(editor), "ACS_ACCOUNT_BUSY")
    assert query(f"select state from public.acs_photoreal_renders where id='{photo}';") == "RUNNING"
    for prep in (True, False):
        query(account(editor, prep), "ACS_ACCOUNT_JOB_RUNNING")
        query(project(owner, M.PROJECT, prep), "ACS_PROJECT_BUSY")
    query(M.as_user(editor, P.run(P.record(M.PROJECT, photo, "uncertain"))))
    query(f"update public.acs_photoreal_renders set created_at=now()-interval '29 minutes' "
          f"where id='{photo}';")
    query(account(editor), "ACS_ACCOUNT_JOB_RUNNING")
    query(f"update public.acs_photoreal_renders set created_at=now()-interval '31 minutes' where id='{photo}';")
    assert query(account(editor, True)) == "{}"
    query(account(editor))
    assert query(f"select created_by is null from public.acs_photoreal_renders where id='{photo}';") == "t"
    assert query(f"select count(*) from {A.MARKERS} where actor='{editor}';") == "0"
    query(A.remove(M.PROJECT))
    assert query("select count(*) from public.acs_projects;") == "0"
    print("PASS overlapping photo, uncertain status window, account removal and project cascade")

    # Replace exactly the pre-upgrade function definitions for rollback, then
    # reinstall and verify grants and owner identity remain the same.
    def signatures():
        return query("select jsonb_agg(jsonb_build_array(oid,proowner,proacl,proconfig,proargnames) order by oid) "
                     "from pg_proc where proname in ('acs_project_delete_check','acs_account_delete_blockers',"
                     "'acs_delete_my_account');")
    previous = signatures()
    old = (T.MIGRATIONS / "20261217120000_acs_design_finisher.sql").read_text()
    project_check = old[old.index("create or replace function acs_private.acs_project_delete_check"):
                        old.index("-- ── 3. The server")]
    old = (T.MIGRATIONS / "20261130230000_acs_delete_dependencies.sql").read_text()
    end = "grant execute on function public.acs_delete_my_account() to authenticated;"
    accounts = old[old.index("create or replace function public.acs_account_delete_blockers"):old.index(end)+len(end)]
    query("begin;" + project_check + accounts + "commit;")
    assert previous == signatures()
    query("begin;" + GUARD + "commit;")
    assert previous == signatures()
    query(account(owner))
    print("PASS rollback, re-installation, signature and grant parity")


if __name__ == "__main__":
    env = {"ACS_ENV": "test", "ACS_SPEND_LEDGER_KEY": W.KEY, "ACS_DESIGNER_USER_IDS": "*",
           "ACS_DESIGNER_PER_ACCOUNT": "1", "ACS_DESIGNER_LIMIT_SINCE": "2001-01-01T00:00:00Z"}
    limiter = H.RL.RateLimiter(backend=H.RL.MemoryBackend(),
        limits={"gen_hour": 25, "gen_day": 50, "edit_hour": 30, "global_day": 400})
    with patch.dict(os.environ, env), patch.object(H.RL, "default_limiter", return_value=limiter), \
            patch.object(H.SPEND, "comparison_accounts", return_value={}), W.cluster(include_psql=True) as (run, cmd):
        S.clear_of_midnight(60)
        W.receipts(run)
        guard(run, cmd)
