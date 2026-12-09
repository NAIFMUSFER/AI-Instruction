#!/usr/bin/env python3
"""The day's caps on new projects and uploaded plan files, on real PostgreSQL
(audit SEC-02, 2026-12-09; 20261209200000_acs_daily_caps.sql).

Applies every migration in supabase/migrations to an isolated socket-less
cluster with the synthetic auth/storage stubs of
test_plan_rpc_membership_postgres, then, as signed-in members:

  * an account creates 30 projects in 24 hours; the 31st is refused with
    ACS_PROJECT_DAILY_LIMIT, which acs_auth_gateway turns into Arabic;
  * the cap is the account's own: another account still creates projects;
  * a row written without a signed-in account (a migration, the manager's SQL)
    is neither refused nor held back;
  * projects older than 24 hours no longer count;
  * 100 plan files in 24 hours are accepted and the 101st is refused with
    ACS_UPLOAD_DAILY_LIMIT, which acs_supabase_plan_store turns into Arabic;
  * the trigger functions are no member's to call.

Missing PostgreSQL is a FAILURE, never a skip. Never touches a configured
database.
"""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_plan_rpc_membership_postgres as H  # noqa: E402

ROOT = H.ROOT
MIGRATION = "20261209200000_acs_daily_caps.sql"
A = "11111111-1111-4111-8111-111111111111"
B = "22222222-2222-4222-8222-222222222222"
PROJECT = "55555555-5555-4555-8555-555555555555"
count = 0


def capped(sql, marker, label):
    """The statement is refused by the cap's own marker; any other outcome fails."""
    global count
    count += 1
    return ("do $t$ begin begin %s raise exception 'CAP_REGRESSION: %s'; "
            "exception when raise_exception then if sqlerrm <> %s then raise; end if; "
            "raise notice 'PASS %s'; end; end $t$;" % (sql, label, H.quote(marker), label))


def projects(owner, n, tag):
    return ("insert into public.acs_projects(owner_id,name) select %s,'%s '||i from generate_series(1,%d) i;"
            % (H.quote(owner), tag, n))


def sources(n, start):
    return ("insert into public.acs_plan_sources(id,project_id,created_by,name,media_type,byte_size,sha256,page,"
            "page_count,preview_sha256,preview_media_type) select gen_random_uuid(),%s,%s,'plan '||i||'.png','image/png',100,"
            "md5(i::text)||md5(i::text),1,1,md5('p'||i)||md5('p'||i),'image/png' from generate_series(%d,%d) i;"
            % (H.quote(PROJECT), H.quote(A), start, start + n - 1))


def main():
    binary = H.bindir()
    owner = H.cluster_owner()
    as_owner = ({} if owner is None else {"user": owner.pw_uid, "group": owner.pw_gid, "extra_groups": []})
    base = None if owner is None else ("/var/tmp" if os.path.isdir("/var/tmp") else "/tmp")
    with tempfile.TemporaryDirectory(prefix="acs-daily-caps-", dir=base) as temp:
        if owner is not None:
            os.chown(temp, owner.pw_uid, owner.pw_gid)
        data = Path(temp) / "data"
        init = subprocess.run([str(binary / "initdb"), "-D", str(data), "--auth=trust", "--no-locale",
                               "--encoding=UTF8"], capture_output=True, text=True, cwd=temp, **as_owner)
        if init.returncode:
            H.fail("PostgreSQL initdb failed: %s" % init.stderr[-1000:].strip())

        def execute(sql, label):
            sql = "\n".join(line for line in sql.splitlines() if line.strip()) + "\n\n"
            done = subprocess.run([str(binary / "postgres"), "--single", "-j", "-c", "log_min_messages=notice",
                                   "-D", str(data), "postgres"], input=sql, capture_output=True, text=True,
                                  cwd=temp, **as_owner)
            output = done.stdout + done.stderr
            if done.returncode or any(mark in output for mark in ("ERROR:", "FATAL:", "PANIC:")):
                print("FAIL", label)
                print("\n".join(l for l in output.splitlines() if "ERROR:" in l or "FATAL:" in l)[:3000] or output[-3000:])
                return False
            for line in output.splitlines():
                if "NOTICE:  PASS" in line:
                    print("  PASS", line.split("NOTICE:  PASS ", 1)[1])
            return True

        if not execute(H.SETUP, "synthetic auth/storage setup"):
            return 1
        paths = list((ROOT / "supabase/migrations").glob("*.sql"))
        paths.sort(key=lambda p: (0, H.EARLY.index(p.name)) if p.name in H.EARLY else (1, p.name))
        assert any(p.name == MIGRATION for p in paths), MIGRATION
        for path in paths:
            if not execute(path.read_text(encoding="utf-8"), path.name):
                return 1
        q = H.quote
        sql = "insert into auth.users values (%s),(%s);" % (q(A), q(B))
        # The first project's id is fixed for the uploads below; a member cannot
        # choose an id, so it is written without a signed-in account (and counts).
        sql += "insert into public.acs_projects(id,owner_id,name) values (%s,%s,'Villa');" % (q(PROJECT), q(A))
        sql += H.as_user(A, projects(A, 29, "A"))
        sql += H.expect("(select count(*) = 30 from public.acs_projects where owner_id = %s)" % q(A),
                        "an account creates 30 projects in a day")
        sql += H.as_user(A, capped(projects(A, 1, "A extra"), "ACS_PROJECT_DAILY_LIMIT",
                                   "the 31st project of the day is refused"))
        sql += H.as_user(B, projects(B, 2, "B"))
        sql += H.expect("(select count(*) = 2 from public.acs_projects where owner_id = %s)" % q(B),
                        "the cap counts each account alone")
        sql += ("select set_config('request.jwt.claim.sub','',false);"
                + projects(A, 1, "A by the manager"))
        sql += H.expect("(select count(*) = 31 from public.acs_projects where owner_id = %s)" % q(A),
                        "a row written without a signed-in account is not refused")
        sql += ("update public.acs_projects set created_at = now() - interval '2 days' "
                "where owner_id = %s and id <> %s;" % (q(A), q(PROJECT)))
        sql += H.as_user(A, projects(A, 2, "A tomorrow"))
        sql += H.expect("(select count(*) = 33 from public.acs_projects where owner_id = %s)" % q(A),
                        "projects older than 24 hours no longer count")
        sql += H.as_user(A, sources(100, 1))
        sql += H.expect("(select count(*) = 100 from public.acs_plan_sources where created_by = %s)" % q(A),
                        "100 plan files in a day are accepted")
        sql += H.as_user(A, capped(sources(1, 101), "ACS_UPLOAD_DAILY_LIMIT",
                                   "the 101st plan file of the day is refused"))
        sql += H.expect("(select count(*) = 100 from public.acs_plan_sources where created_by = %s)" % q(A),
                        "the refused file is not stored")
        for name in ("acs_project_daily_cap", "acs_upload_daily_cap"):
            for role in ("anon", "authenticated"):
                sql += H.expect("(not has_function_privilege(%s, 'acs_private.%s()', 'execute'))" % (q(role), name),
                                "%s cannot call %s" % (role, name))
        if not execute(sql, "daily caps"):
            return 1
        print("ACS daily caps: PASS (%d assertions; real PostgreSQL, synthetic users)" % (count + H.count))
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
