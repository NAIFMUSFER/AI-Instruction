#!/usr/bin/env python3
"""Three database hardenings on real PostgreSQL (audits DB-10 and SEC-AUTHZ-09,
2026-12-10; 20261210150000_acs_db_hardening.sql).

Applies every migration in supabase/migrations to an isolated socket-less
cluster with the synthetic auth/storage stubs of
test_plan_rpc_membership_postgres. Before the migrations it opens schema
public to anon and authenticated by default, as Supabase does. Then:

  * acs_projects has an index on owner_id;
  * a member keeps reading acs_plan_handoffs and can no longer write it;
  * a table, sequence or function created after the migrations is not open to
    anon or authenticated, while every table the migrations made keeps the
    grants it was given by hand.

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
MIGRATION = "20261210150000_acs_db_hardening.sql"

# Supabase opens schema public to its API roles by default (for objects the
# migration role creates); plain PostgreSQL does not, so the cluster does it here.
SUPABASE_DEFAULTS = """
alter default privileges in schema public grant all on tables to anon, authenticated;
alter default privileges in schema public grant all on sequences to anon, authenticated;
alter default privileges in schema public grant all on functions to anon, authenticated;
"""

PROBE = """
create table public.acs_probe_later (id int);
create sequence public.acs_probe_later_seq;
create function public.acs_probe_later_fn() returns int language sql as 'select 1';
"""


def main():
    binary = H.bindir()
    owner = H.cluster_owner()
    as_owner = ({} if owner is None else {"user": owner.pw_uid, "group": owner.pw_gid, "extra_groups": []})
    base = None if owner is None else ("/var/tmp" if os.path.isdir("/var/tmp") else "/tmp")
    with tempfile.TemporaryDirectory(prefix="acs-db-hardening-", dir=base) as temp:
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

        if not execute(H.SETUP + SUPABASE_DEFAULTS, "synthetic auth/storage setup with Supabase's default grants"):
            return 1
        paths = list((ROOT / "supabase/migrations").glob("*.sql"))
        paths.sort(key=lambda p: (0, H.EARLY.index(p.name)) if p.name in H.EARLY else (1, p.name))
        assert any(p.name == MIGRATION for p in paths), MIGRATION
        assert paths[-1].name >= MIGRATION, "a later migration must keep these defaults"
        for path in paths:
            if not execute(path.read_text(encoding="utf-8"), path.name):
                return 1
        q = H.quote
        sql = H.expect("(exists (select 1 from pg_indexes where schemaname = 'public' and tablename = 'acs_projects' "
                       "and indexdef like '%(owner_id)'))", "acs_projects has an index on owner_id")
        sql += H.expect("(has_table_privilege('authenticated', 'public.acs_plan_handoffs', 'select'))",
                        "a member keeps reading acs_plan_handoffs")
        for privilege in ("insert", "update", "delete"):
            sql += H.expect("(not has_table_privilege('authenticated', 'public.acs_plan_handoffs', %s))" % q(privilege),
                            "a member cannot %s acs_plan_handoffs" % privilege)
        sql += H.expect("(has_table_privilege('authenticated', 'public.acs_projects', 'select') and "
                        "has_column_privilege('authenticated', 'public.acs_projects', 'name', 'insert'))",
                        "a table the migrations opened by hand keeps its grants")
        sql += PROBE
        for role in ("anon", "authenticated"):
            sql += H.expect("(not has_table_privilege(%s, 'public.acs_probe_later', 'select'))" % q(role),
                            "a later table is closed to %s" % role)
            sql += H.expect("(not has_sequence_privilege(%s, 'public.acs_probe_later_seq', 'usage'))" % q(role),
                            "a later sequence is closed to %s" % role)
            sql += H.expect("(not exists (select 1 from pg_proc p, unnest(p.proacl) a "
                            "where p.proname = 'acs_probe_later_fn' and a::text like %s))" % q(role + "=%"),
                            "a later function is not granted to %s" % role)
        if not execute(sql, "database hardening"):
            return 1
        print("ACS database hardening: PASS (%d assertions; real PostgreSQL, synthetic users)" % H.count)
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
