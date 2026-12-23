#!/usr/bin/env python3
"""The journey report from the trial's start, on real PostgreSQL (FB-03).

On the migrations applied to an isolated, socket-less cluster (the harness of
test_plan_rpc_membership_postgres, synthetic users): acs_admin_journey_since
answers only a listed admin; no row before p_since counts; the accounts in
p_exclude are left out, and with them every anonymous id one of them used (so
the owner's visitor rows from the same browser do not count); with nothing
excluded and no start it counts what acs_admin_journey counts; it deletes no
row (not even one older than 180 days) and changes nothing; and no anonymous
id, account or project leaves it. Never touches a configured database. Missing
PostgreSQL is a FAILURE, never a skip.

    PG_BINDIR=/usr/lib/postgresql/16/bin python tests/remediation/test_journey_trial_postgres.py
"""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_plan_rpc_membership_postgres as M  # noqa: E402

OWNER, QA, PERSON = M.OWNER, M.EDITOR, M.STRANGER
ANON = ["bbbbbbbb-0000-4000-8000-%012d" % n for n in range(1, 10)]
TESTER, OURS, EARLY = ["dddddddd-0000-4000-8000-%012d" % n for n in range(1, 4)]
TABLE = "acs_private.acs_journey_events"


def refused(expr, label, marker):
    """Only this refusal (or a missing privilege) counts; any other error fails."""
    M.count += 1
    return ("do $t$ declare refused boolean := false; begin begin perform %s; exception when others then "
            "if not (sqlstate = '42501' or (sqlstate = 'P0001' and sqlerrm = '%s')) then raise; end if; "
            "refused := true; end; "
            "if not refused then raise exception 'SECURITY_REGRESSION: %s'; end if; "
            "raise notice 'PASS %s'; end $t$;" % (expr, marker, label, label))


def row(anon, event, surface, *, kind=None, code=None, account=None, age="1 hour"):
    q = M.quote
    return ("insert into %s(event,surface,kind,code,anon_id,account_id,created_at) "
            "values (%s,%s,%s,%s,%s,%s,now() - interval %s);"
            % (TABLE, q(event), q(surface), "null" if kind is None else q(kind), "null" if code is None else q(code),
               q(anon), "null" if account is None else q(account), q(age)))


def main():
    binary = M.bindir()
    owner = M.cluster_owner()
    as_owner = ({} if owner is None else {"user": owner.pw_uid, "group": owner.pw_gid, "extra_groups": []})
    base = None if owner is None else ("/var/tmp" if os.path.isdir("/var/tmp") else "/tmp")
    with tempfile.TemporaryDirectory(prefix="acs-journey-trial-", dir=base) as temp:
        if owner is not None:
            os.chown(temp, owner.pw_uid, owner.pw_gid)
        data = Path(temp) / "data"
        init = subprocess.run([str(binary / "initdb"), "-D", str(data), "--auth=trust", "--no-locale",
                               "--encoding=UTF8"], capture_output=True, text=True, cwd=temp, **as_owner)
        if init.returncode:
            M.fail("PostgreSQL initdb failed: %s" % init.stderr[-1000:].strip())

        def execute(sql, label):
            sql = "\n".join(line for line in sql.splitlines() if line.strip()) + "\n\n"
            done = subprocess.run([str(binary / "postgres"), "--single", "-j", "-c", "log_min_messages=notice",
                                   "-D", str(data), "postgres"], input=sql, capture_output=True, text=True,
                                  cwd=temp, **as_owner)
            output = done.stdout + done.stderr
            if done.returncode or any(mark in output for mark in ("ERROR:", "FATAL:", "PANIC:")):
                print("FAIL", label)
                errors = [line for line in output.splitlines() if any(m in line for m in ("ERROR:", "FATAL:", "PANIC:"))]
                print("\n".join(errors[:5]) or output[-3000:])
                return False
            for line in output.splitlines():
                if "NOTICE:  PASS" in line:
                    print("  PASS", line.split("NOTICE:  PASS ", 1)[1])
            return True

        if not execute(M.SETUP, "synthetic auth/storage setup"):
            return 1
        paths = list((M.ROOT / "supabase/migrations").glob("*.sql"))
        paths.sort(key=lambda p: (0, M.EARLY.index(p.name)) if p.name in M.EARLY else (1, p.name))
        for path in paths:
            if not execute(path.read_text(encoding="utf-8"), path.name):
                return 1
        q = M.quote
        # Supabase's own column; the synthetic table has only the id.
        fixtures = "alter table auth.users add column if not exists created_at timestamptz default now();"
        fixtures += "insert into auth.users(id,created_at) values %s;" % ",".join(
            "(%s,now() - interval '1 day')" % q(x) for x in (OWNER, QA, PERSON, TESTER, OURS))
        fixtures += "insert into auth.users(id,created_at) values (%s,now() - interval '10 days');" % q(EARLY)
        fixtures += "insert into acs_private.acs_project_testers(actor) values (%s);" % q(TESTER)
        fixtures += "insert into acs_private.acs_internal_accounts(actor) values (%s);" % q(OURS)
        fixtures += "insert into public.acs_projects(id,owner_id,name) values ('%s',%s,'Synthetic private name');" % (
            "cccccccc-0000-4000-8000-000000000001", q(PERSON))
        a_owner, a_qa, a_person, a_old, a_worker, a_ancient = ANON[:6]
        # The owner's browser: a visitor row without an account, and his signed-in save.
        fixtures += row(a_owner, "brief_started", "visitor", age="1 day")
        fixtures += row(a_owner, "saved", "workspace", kind="approve", account=OWNER, age="1 day")
        # QA's signed-in run.
        fixtures += row(a_qa, "preview_shown", "workspace", account=QA, age="1 day")
        fixtures += row(a_qa, "failed", "workspace", code="QA_ONLY_CODE", account=QA, age="1 day")
        # A real visitor after the trial's start.
        fixtures += row(a_person, "visited", "visitor", age="1 day")
        fixtures += row(a_person, "brief_started", "visitor", age="1 day")
        # Someone who opened the page and left; an invited test account; an account of ours.
        fixtures += row(ANON[6], "visited", "visitor", age="1 day")
        fixtures += row(ANON[7], "visited", "workspace", account=TESTER, age="1 day")
        fixtures += row(ANON[8], "visited", "workspace", account=OURS, age="1 day")
        fixtures += row(a_person, "preview_shown", "visitor", age="1 day")
        # A visitor before the trial's start (10 days ago; the trial began 5 days ago).
        fixtures += row(a_old, "brief_started", "visitor", age="10 days")
        # A real member after the trial's start.
        fixtures += row(a_worker, "plan_drawn", "workspace", kind="quick", account=PERSON, age="2 days")
        fixtures += row(a_worker, "failed", "workspace", code="HEAD_CHANGED", account=PERSON, age="2 days")
        # A row older than 180 days: the report must not delete it.
        fixtures += row(a_ancient, "brief_started", "visitor", age="200 days")
        if not execute(fixtures, "synthetic fixtures"):
            return 1

        trial = "public.acs_admin_journey_since(now() - interval '5 days', array[%s, %s]::uuid[])" % (q(OWNER), q(QA))
        everything = "public.acs_admin_journey_since(null, null)"

        def part(report, days, surface, path):
            return "(%s->'windows'->%d->'surfaces'->'%s'%s)" % (report, 0 if days == 7 else 1, surface, path)

        sql = ""
        sql += M.as_user(OWNER, refused(trial, "an account not in the database list is refused", "ACS_ADMIN_NOT_LISTED"))
        sql += "insert into acs_private.acs_admin_accounts(user_id) values (%s);" % q(OWNER)
        sql += M.as_user(QA, refused(trial, "a signed-in account that is not an admin is refused", "ACS_ADMIN_NOT_LISTED"))
        sql += M.as_user("", refused(trial, "anon is refused", "ACS_ADMIN_NOT_LISTED"), role="anon")
        sql += "create temporary table before_rows as select count(*) as n from %s;" % TABLE
        sql += "grant select on before_rows to authenticated;"
        sql += M.as_user(OWNER, M.expect(
            "%s->'windows'->0->>'days' = '7' and %s->'windows'->1->>'days' = '30' and (%s->>'excluded')::int = 4"
            % (trial, trial, trial), "7 days, then 30, and the number of accounts left out"))
        sql += M.as_user(OWNER, M.expect(
            "%s = '{\"visited\":2,\"brief_started\":1,\"preview_shown\":1,\"plan_drawn\":0,\"saved\":0,\"failed\":0}'::jsonb and "
            "%s::int = 2 and %s::int = 1" % (part(trial, 7, "visitor", "->'reached'"), part(trial, 7, "visitor", "->>'ids'"),
                                             part(trial, 7, "visitor", "->'both'->>'visited>brief_started'")),
            "7 days, visitor: two visits, one of them went on; the browser of the owner is left out with his account"))
        sql += M.as_user(OWNER, M.expect(
            "%s->'windows'->0->'accounts' = '{\"signed_up\":1,\"started\":0,\"version\":0,\"approved\":0}'::jsonb and "
            "public.acs_admin_journey_since(null,null)->'windows'->1->'accounts'->>'signed_up' = '3'" % trial,
            "the outside accounts opened in the window: ours, the test accounts and the earlier one left out; a project alone is no step"))
        sql += M.as_user(OWNER, M.expect(
            "%s::int = 2 and %s::int = 0" % (part(trial, 30, "visitor", "->>'ids'"),
                                             part(trial, 30, "visitor", "->'reached'->>'saved'")),
            "30 days, visitor: the visitor of 10 days ago is before the start of the trial"))
        sql += M.as_user(OWNER, M.expect(
            "%s::int = 1 and %s = '{\"visited\":0,\"brief_started\":0,\"preview_shown\":0,\"plan_drawn\":1,\"saved\":0,\"failed\":1}'::jsonb"
            " and %s = '[{\"code\":\"HEAD_CHANGED\",\"events\":1,\"ids\":1}]'::jsonb"
            % (part(trial, 7, "workspace", "->>'ids'"), part(trial, 7, "workspace", "->'reached'"),
               part(trial, 7, "workspace", "->'failures'")),
            "the workspace: the member alone; the save of the owner and the run and failure code of QA are left out"))
        sql += M.as_user(OWNER, M.expect(
            "%s::int = 3 and %s::int = 2 and %s @> '[{\"code\":\"QA_ONLY_CODE\",\"events\":1,\"ids\":1}]'::jsonb"
            % (part(everything, 30, "visitor", "->>'ids'"), part(everything, 30, "workspace", "->>'ids'"),
               part(everything, 30, "workspace", "->'failures'")),
            "no list and no start: every row of 30 days counts, except from the admin, the test accounts and ours"))
        sql += M.as_user(OWNER, M.expect(
            "(%s->'surfaces') = (public.acs_admin_journey_since(null, '{}'::uuid[])->'windows'->1->'surfaces')"
            % ("(" + everything + "->'windows'->1)"), "an empty list is the same as none"))
        sql += M.as_user(OWNER, M.expect(
            " and ".join("position(%s in %s::text) = 0" % (q(x), trial) for x in (a_person, a_worker, OWNER, QA, PERSON)),
            "no anonymous id or account leaves the report"))
        sql += M.expect("(select count(*) from %s) = (select n from before_rows)" % TABLE,
                        "the report deleted no row")
        sql += M.expect("(select count(*) from %s where anon_id = %s) = 1" % (TABLE, q(a_ancient)),
                        "not even one older than 180 days")
        fn = "public.acs_admin_journey_since(timestamptz,uuid[])"
        sql += M.expect("has_function_privilege('authenticated','%s','execute') and "
                        "not has_function_privilege('anon','%s','execute')" % (fn, fn),
                        "the authenticated role may call it, anon may not")
        sql += M.expect("(select prosecdef and provolatile = 's' from pg_proc where proname = 'acs_admin_journey_since')",
                        "security definer, and declared as only reading")
        if not execute(sql, "the trial report"):
            return 1
        print("ACS journey trial report: PASS (%d assertions; real PostgreSQL, synthetic users)" % M.count)
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
