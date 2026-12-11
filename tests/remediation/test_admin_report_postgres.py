#!/usr/bin/env python3
"""The owner's admin page on real PostgreSQL (20261207120000_acs_admin_page.sql).

On the migrations applied to an isolated, socket-less cluster (the harness of
test_plan_rpc_membership_postgres, synthetic users): acs_admin_report and
acs_admin_set_balance answer only an account in acs_private.acs_admin_accounts,
never another member and never anon; the report counts what it says (designs
and quick generations by their job's kind, failures by code over 7 days, the
photoreal ledger's sent renders, the balance row) and carries no account,
project or brief; the balance is bounded; the two tables are closed to members.
Never touches a configured database. Missing PostgreSQL is a FAILURE, never a
skip.

    PG_BINDIR=/usr/lib/postgresql/16/bin python tests/remediation/test_admin_report_postgres.py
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

ADMIN, MEMBER = M.OWNER, M.EDITOR
PROJECT, OTHER = M.PROJECT, "77777777-7777-4777-8777-777777777777"
WORKER = "0000000a-0000-4000-8000-00000000000a"
JOBS = ["cccccccc-cccc-4ccc-8ccc-%012d" % n for n in range(1, 13)]
RENDERS = ["dddddddd-dddd-4ddd-8ddd-%012d" % n for n in range(1, 6)]
REPORT = "public.acs_admin_report(5,2,2)"


def refused(expr, label, marker="ACS_ADMIN_NOT_LISTED"):
    """Only this refusal (or a missing privilege) counts; any other error fails."""
    M.count += 1
    return ("do $t$ declare refused boolean := false; begin begin perform %s; exception when others then "
            "if not (sqlstate = '42501' or (sqlstate = 'P0001' and sqlerrm = '%s')) then raise; end if; "
            "refused := true; end; "
            "if not refused then raise exception 'SECURITY_REGRESSION: %s'; end if; "
            "raise notice 'PASS %s'; end $t$;" % (expr, marker, label, label))


def job(jid, project, actor, state, *, checkpoint=None, command=None, error=None, age=None):
    q = M.quote
    return ("insert into public.acs_workspace_jobs(id,project_id,created_by,input_hash,worker_id,state,checkpoint,"
            "resume_command,error_code,finished_at,created_at) values (%s,%s,%s,repeat('a',64),%s,%s,%s,%s,%s,%s,%s);"
            % (q(jid), q(project), q(actor), q(WORKER), q(state),
               "%s::jsonb" % q(checkpoint) if checkpoint else "null",
               "%s::jsonb" % q(command) if command else "null",
               q(error) if error else "null",
               "null" if state == "RUNNING" else "now()",
               "now() - interval %s" % q(age) if age else "now()"))


def render(rid, actor, price, state="SUCCEEDED", sent=True, age=None):
    q = M.quote
    return ("insert into public.acs_photoreal_renders(id,project_id,created_by,model,unit_price_usd,lighting,"
            "view_source,capture_path,state,fal_request_id,submitted_at,result_path,finished_at,created_at) "
            "values (%s,%s,%s,'fal-ai/test-model',%s,'day','approved',%s,%s,%s,%s,%s,%s,%s);"
            % (q(rid), q(PROJECT), q(actor), price, q(PROJECT + "/" + rid + "/capture"), q(state),
               q("req-" + rid[-8:]) if sent else "null", "now()" if sent else "null",
               q(PROJECT + "/" + rid + "/render") if state == "SUCCEEDED" else "null",
               "null" if state == "RUNNING" else "now()",
               "now() - interval %s" % q(age) if age else "now()"))


def main():
    binary = M.bindir()
    owner = M.cluster_owner()
    as_owner = ({} if owner is None else {"user": owner.pw_uid, "group": owner.pw_gid, "extra_groups": []})
    base = None if owner is None else ("/var/tmp" if os.path.isdir("/var/tmp") else "/tmp")
    with tempfile.TemporaryDirectory(prefix="acs-admin-report-", dir=base) as temp:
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
        fixtures = "insert into auth.users values %s;" % ",".join("(%s)" % q(x) for x in (ADMIN, MEMBER, M.STRANGER))
        for project in (PROJECT, OTHER):
            fixtures += "insert into public.acs_projects(id,owner_id,name) values (%s,%s,'Synthetic private name');" % (
                q(project), q(MEMBER))
        d = '{"kind":"designer","session_id":"sesn_secret0001"}'
        g = '{"action":"generate","brief":"synthetic private brief"}'
        fixtures += job(JOBS[0], PROJECT, MEMBER, "SUCCEEDED", checkpoint=d)
        fixtures += job(JOBS[1], OTHER, MEMBER, "SUCCEEDED", checkpoint=d, age="40 days")
        fixtures += job(JOBS[2], PROJECT, MEMBER, "FAILED", checkpoint=d, error="DESIGNER_PROVIDER_CREDIT")
        fixtures += job(JOBS[3], OTHER, MEMBER, "RUNNING", checkpoint=d)
        fixtures += job(JOBS[4], PROJECT, MEMBER, "SUCCEEDED", command=g)
        fixtures += job(JOBS[5], PROJECT, MEMBER, "SUCCEEDED", command=g)
        fixtures += job(JOBS[6], PROJECT, MEMBER, "FAILED", command=g, error="ACS_UPSTREAM_BILLING")
        fixtures += job(JOBS[7], PROJECT, MEMBER, "FAILED", command=g, error="ACS_UPSTREAM_BILLING")
        # 40 days: outside this month whatever today's date is (10 days fell inside it from the 11th on).
        fixtures += job(JOBS[8], PROJECT, MEMBER, "FAILED", command=g, error="OLD_FAILURE", age="40 days")
        fixtures += job(JOBS[9], PROJECT, MEMBER, "SUCCEEDED",
                        command='{"action":"generate","source_id":"src-1"}')
        fixtures += job(JOBS[10], PROJECT, MEMBER, "SUCCEEDED", command='{"action":"chat_edit"}')
        fixtures += render(RENDERS[0], MEMBER, "0.08")
        fixtures += render(RENDERS[1], MEMBER, "0.08")
        fixtures += render(RENDERS[2], MEMBER, "0.08", state="FAILED", sent=False)      # never sent: not spent
        fixtures += render(RENDERS[3], MEMBER, "0.08", state="FAILED")                  # sent, then failed: spent
        fixtures += render(RENDERS[4], MEMBER, "0.08", age="40 days")                   # outside the month
        if not execute(fixtures, "synthetic fixtures"):
            return 1

        sql = ""
        # Nobody before the list names them, not even the account Render lists.
        sql += M.as_user(ADMIN, refused(REPORT, "an account not in the database list is refused the report"))
        sql += M.as_user(ADMIN, refused("public.acs_admin_set_balance(1000, now())",
                                        "and may not set the balance"))
        sql += "insert into acs_private.acs_admin_accounts(user_id) values (%s);" % q(ADMIN)
        for who, label in ((MEMBER, "a member of the projects"), (M.STRANGER, "a signed-in stranger")):
            sql += M.as_user(who, refused(REPORT, label + " is refused the report"))
            sql += M.as_user(who, refused("public.acs_admin_set_balance(1000, now())", label + " may not set the balance"))
        sql += M.as_user("", refused(REPORT, "anon is refused the report"), role="anon")
        sql += M.as_user("", refused("public.acs_admin_set_balance(1000, now())", "anon may not set the balance"),
                         role="anon")
        for table in ("acs_private.acs_admin_accounts", "acs_private.acs_anthropic_balance"):
            sql += M.expect("not has_table_privilege('authenticated','%s','select')" % table,
                            "members cannot read " + table)
            sql += M.expect("not has_table_privilege('authenticated','%s','insert')" % table,
                            "nor write " + table)
            sql += M.expect("(select relrowsecurity from pg_class where oid='%s'::regclass)" % table,
                            table + " has row level security")
        # The listed account: no balance yet, then a bounded one.
        sql += M.as_user(ADMIN, M.expect(REPORT + "->'balance' = 'null'::jsonb", "no balance before one is entered"))
        for args, label in (("-1, now()", "a negative balance"), ("100000001, now()", "over USD 1,000,000"),
                            ("1000, timestamptz '2025-12-31 23:00:00+00'", "a time before the first day of the Cost API"),
                            ("1000, now() + interval '1 hour'", "a time in the future"), ("null, now()", "no amount")):
            sql += M.as_user(ADMIN, refused("public.acs_admin_set_balance(%s)" % args, label + " is refused",
                                            "ACS_ADMIN_BALANCE_INVALID"))
        sql += M.as_user(ADMIN, M.expect("(public.acs_admin_set_balance(12345, timestamptz '2026-12-01 09:00:00+00')"
                                         "->>'cents')::bigint = 12345", "the listed account sets the balance"))
        sql += M.as_user(ADMIN, M.expect("(public.acs_admin_set_balance(20000, timestamptz '2026-12-02 09:00:00+00')"
                                         "->>'cents')::bigint = 20000", "and replaces it"))
        sql += M.expect("(select count(*) from acs_private.acs_anthropic_balance)=1 and "
                        "(select updated_by from acs_private.acs_anthropic_balance)=%s" % q(ADMIN),
                        "one row, naming who set it")
        r = REPORT
        sql += M.as_user(ADMIN, M.expect("(%s->'balance'->>'cents')::bigint = 20000 and "
                                         "(%s->'balance'->>'as_of')::timestamptz = timestamptz '2026-12-02 09:00:00+00'"
                                         % (r, r), "the report carries the balance and its time"))
        sql += M.as_user(ADMIN, M.expect("(%s->'accounts'->>'total')::int = 3 and (%s->'accounts'->>'active_7d')::int = 1"
                                         % (r, r), "accounts: all of them, and those with a job this week"))
        sql += M.as_user(ADMIN, M.expect("(%s->'projects'->>'total')::int = 2" % r, "projects are counted"))
        sql += M.as_user(ADMIN, M.expect(
            "(%s->'designs'->>'finished')::int = 2 and (%s->'designs'->>'finished_month')::int = 1 and "
            "(%s->'designs'->>'running')::int = 1 and (%s->'designs'->>'failed_month')::int = 1" % (r, r, r, r),
            "designs: finished (all time and this month), running, failed"))
        sql += M.as_user(ADMIN, M.expect(
            "(%s->'quick'->>'finished')::int = 2 and (%s->'quick'->>'finished_today')::int = 2 and "
            "(%s->'quick'->>'failed_month')::int = 2" % (r, r, r),
            "quick generations: a plan read and a chat edit are not counted as one"))
        sql += M.as_user(ADMIN, M.expect(
            "%s->'failures_7d' @> '[{\"kind\":\"generate\",\"code\":\"ACS_UPSTREAM_BILLING\",\"count\":2},"
            "{\"kind\":\"design\",\"code\":\"DESIGNER_PROVIDER_CREDIT\",\"count\":1}]'::jsonb and "
            "jsonb_array_length(%s->'failures_7d') = 2" % (r, r),
            "failures by kind and code over 7 days; an older one is left out"))
        sql += M.as_user(ADMIN, M.expect(
            "(%s->'photoreal'->>'spend_24h_usd')::numeric = 0.24 and (%s->'photoreal'->>'spend_month_usd')::numeric = 0.24"
            " and (%s->'photoreal'->>'images_month')::int = 3" % (r, r, r),
            "photoreal: sent renders only, of this month"))
        sql += M.as_user(ADMIN, M.expect("(%s->'photoreal'->>'counted_24h_usd')::numeric = 0.24" % r,
                                         "and the spend of the day as the shared cap counts it"))
        sql += M.as_user(ADMIN, M.expect(
            "position('Synthetic private name' in %s::text) = 0 and position('synthetic private brief' in %s::text) = 0 "
            "and position(%s in %s::text) = 0 and position('sesn_secret0001' in %s::text) = 0"
            % (r, r, q(MEMBER), r, r), "no project name, brief, account id or session leaves the report"))
        # Removed from the list: refused again.
        sql += "delete from acs_private.acs_admin_accounts where user_id=%s;" % q(ADMIN)
        sql += M.as_user(ADMIN, refused(REPORT, "an account taken off the list is refused again"))
        for fn in ("public.acs_admin_report(integer,integer,integer)", "public.acs_admin_set_balance(bigint,timestamptz)"):
            sql += M.expect("has_function_privilege('authenticated','%s','execute')" % fn, "authenticated may call " + fn)
            sql += M.expect("not has_function_privilege('anon','%s','execute')" % fn, "anon may not call " + fn)
        sql += M.expect("not has_function_privilege('authenticated','acs_private.acs_is_admin()','execute')",
                        "the list check itself is not callable by members")
        sql += M.expect("(select bool_and(prosecdef) from pg_proc where proname in "
                        "('acs_admin_report','acs_admin_set_balance','acs_is_admin'))", "all are security definer")
        if not execute(sql, "the admin report"):
            return 1
        print("ACS admin report: PASS (%d assertions; real PostgreSQL, synthetic users)" % M.count)
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
