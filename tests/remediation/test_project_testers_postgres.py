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
        W.S.clear_of_midnight(30)
        edits(query)
