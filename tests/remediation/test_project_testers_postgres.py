#!/usr/bin/env python3
"""Synthetic tester projects and personal edit limits on an isolated PostgreSQL cluster."""
import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch

import test_server_writes_postgres as W
from test_server_writes_postgres import M

TESTERS = "acs_private.acs_project_testers"
CHECK = "select public.acs_project_tester();"
UNLIMITED = "select public.acs_project_tester_unlimited();"
FULL = "ACS_PROJECT_TEST_LIMIT"


def projects(query):
    # W.receipts made two projects owned by OWNER, one shared with EDITOR.
    query(f"insert into {TESTERS}(actor) values ('{M.EDITOR}'), ('{M.STRANGER}');")
    assert query(f"select relrowsecurity from pg_class where oid='{TESTERS}'::regclass;") == "t"
    for role in ("anon", "authenticated"):
        assert query(f"select has_table_privilege('{role}','{TESTERS}',"
                     "'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER');") == "f"
        query(M.as_user(M.OWNER, f"select * from {TESTERS};", role), "permission denied")
    query(M.as_user(M.EDITOR, CHECK, "anon"), "permission denied")
    assert query(M.as_user(M.EDITOR, CHECK)) == "t"
    assert query(M.as_user(M.OWNER, CHECK)) == "f"
    assert query(M.as_user("", CHECK)) == "f"
    query(f"delete from auth.users where id='{M.STRANGER}';")
    assert query(f"select count(*) from {TESTERS};") == "1"

    create = "insert into public.acs_projects(owner_id,name) values (auth.uid(),'Example');"
    query(M.as_user(M.OWNER, create))  # ordinary owner can create a third
    query(M.as_user(M.EDITOR, create))
    query(f"update public.acs_projects set created_at=now()-interval '2 days' where owner_id='{M.EDITOR}';")
    query(M.as_user(M.EDITOR, "insert into public.acs_projects(owner_id,name) values "
                              "(auth.uid(),'Two'),(auth.uid(),'Three');"), FULL)
    gate = Barrier(8)

    def race(_):
        gate.wait(20)
        try:
            query("begin;" + M.as_user(M.EDITOR, create) + "select pg_sleep(0.1); commit;")
            return True
        except RuntimeError as exc:
            assert FULL in str(exc), str(exc)
            return False

    with ThreadPoolExecutor(max_workers=8) as pool:
        assert sum(pool.map(race, range(8))) == 1
    query(M.as_user(M.EDITOR, create), FULL)
    query(f"update public.acs_projects set owner_id='{M.EDITOR}' where id='{M.MISSING}';", FULL)
    query(f"delete from public.acs_projects where owner_id='{M.EDITOR}' and created_at<now()-interval '1 day';")
    query(M.as_user(M.EDITOR, create))
    assert query(f"select count(*) from public.acs_projects where owner_id='{M.EDITOR}';") == "2"
    query(f"delete from public.acs_projects where owner_id='{M.OWNER}' and name='Example';")
    print("PASS private tester role, ownership, shares, third project, transfer, deletion, 8-way race")


def unlimited_projects(query):
    # Existing testers keep ordinary limits and cannot grant this to themselves.
    actor = M.VIEWER
    query(f"insert into {TESTERS}(actor,unlimited_access) values ('{actor}',true);")
    query(M.as_user(actor, UNLIMITED, "anon"), "permission denied")
    query(M.as_user(M.EDITOR, f"update {TESTERS} set unlimited_access=true;"), "permission denied")
    assert query(M.as_user("", UNLIMITED)) == "f"
    assert query(M.as_user(M.EDITOR, UNLIMITED)) == "f"
    assert query(M.as_user(M.OWNER, UNLIMITED)) == "f"
    assert query(M.as_user(actor, UNLIMITED)) == "t"
    assert query(M.as_user(actor, CHECK)) == "t"
    create = "insert into public.acs_projects(owner_id,name) values (auth.uid(),'Next');"
    query(M.as_user(actor, "insert into public.acs_projects(owner_id,name) "
                           "select auth.uid(),'Pilot '||i from generate_series(1,30) i;"))
    query(M.as_user(actor, create))
    query(f"update {TESTERS} set unlimited_access=false where actor='{actor}';")
    assert query(M.as_user(actor, UNLIMITED)) == "f"
    query(M.as_user(actor, create), "ACS_PROJECT_DAILY_LIMIT")
    query(f"update public.acs_projects set created_at=now()-interval '2 days' where owner_id='{actor}';")
    query(M.as_user(actor, create), FULL)
    assert query(f"select count(*) from public.acs_projects where owner_id='{actor}';") == "31"
    print("PASS self-only unlimited status, project 31, downgrade restores both caps and preserves projects")


def unlimited_windows(query):
    # A rolled-back transaction keeps all calls in the same clock window.
    def hit(kind, scope=None, ceiling=99):
        call = f"public.acs_rate_limit_check('{kind}',1,1,1,{ceiling})"
        check = f"({call}->>'scope')='{scope}'" if scope else f"({call}->>'allowed')::boolean"
        return M.as_user(M.VIEWER, M.expect(check, kind + " " + (scope or "accepted")))

    query("begin; update acs_private.acs_rate_limit_settings set global_day=6;"
          + hit("gen") + hit("gen", "gen_hour") + hit("edit") + hit("edit", "edit_hour")
          + f"update {TESTERS} set unlimited_access=true where actor='{M.VIEWER}';"
          + hit("gen", "global_day", ceiling=2)
          + hit("gen") + hit("gen") + hit("edit")
          + f"update {TESTERS} set unlimited_access=false where actor='{M.VIEWER}';"
          + hit("gen", "gen_hour") + hit("edit", "edit_hour")
          + f"update {TESTERS} set unlimited_access=true where actor='{M.VIEWER}';"
          + hit("edit") + hit("gen", "global_day") + hit("edit", "global_day")
          + M.expect("(select jsonb_object_agg(limit_name,hits) from acs_private.acs_rate_limit_windows)"
                     """ = '{"global_day":6,"gen_hour":1,"gen_day":1,"edit_hour":1}'::jsonb""",
                     "personal counters paused while global caps hold") + "rollback;")
    print("PASS grant and revocation, daily and hourly counters, both global ceilings retained")


def edits(query):
    client = W.store_for(query, M.OWNER)
    limits = dict(gen_hour=8, gen_day=25, edit_hour=1, edit_day=1, global_day=10)
    # A single edit fills both personal windows for an ordinary actor.
    def attempt(n, action, policy, refusal=None):
        row = W.job(n, action)
        W.reserve(query, row, "reading" if action == "read_brief" else "edit")
        result = client.start_job(row, policy)
        if refusal:
            assert not result["rows"] and result["decision"]["scope"] == refusal
        else:
            assert result["decision"]["allowed"] and result["rows"][0]["id"] == row["id"]
            query(f"update public.acs_workspace_jobs set state='FAILED',error_code='SYNTHETIC',"
                  f"finished_at=now() where id='{row['id']}';")

    attempt(101, "chat_edit", limits)
    attempt(102, "chat_edit", dict(limits, tester_edit=True), "edit_day")
    attempt(103, "chat_edit", dict(limits, edit_day=None, tester_edit=True), "edit_hour")
    query(f"insert into {TESTERS}(actor) values ('{M.OWNER}');")
    W.blocked("STORE_UNAVAILABLE", client.start_job, W.job(104, "chat_edit"), limits)
    attempt(105, "chat_edit", limits)
    attempt(106, "read_brief", limits, "edit_day")
    attempt(107, "read_brief", dict(limits, edit_day=None), "edit_hour")
    attempt(108, "chat_edit", dict(limits, global_day=2), "global_day")
    query("update acs_private.acs_rate_limit_settings set global_day=2;")
    attempt(109, "chat_edit", limits, "global_day")
    query(f"delete from {TESTERS} where actor='{M.OWNER}';")
    attempt(110, "chat_edit", limits, "edit_day")
    assert W.windows(query) == {"edit_hour": 1, "global_day": 2}
    assert query("select count(*) from public.acs_workspace_jobs;") == "2"
    print("PASS tester edits only, spend hold required, both global caps, rollback and revocation")


if __name__ == "__main__":
    with patch.dict(os.environ, {"ACS_ENV": "test", "ACS_SPEND_LEDGER_KEY": W.KEY}), W.cluster() as query:
        W.receipts(query)
        projects(query)
        unlimited_projects(query)
        unlimited_windows(query)
        W.S.clear_of_midnight(30)
        edits(query)
