#!/usr/bin/env python3
"""Audit DB-05 on real PostgreSQL: nobody is added to a project without consent.

Applies every migration in supabase/migrations to an isolated, socket-less
cluster (the harness of test_plan_rpc_membership_postgres), then, as synthetic
signed-in users:

- an owner cannot add another account to their project (no sharing feature yet);
- a project is created with its owner and name only: no chosen id, no backdated
  times; its owner membership is still written by the seed trigger;
- a member who is not the owner can leave; the owner cannot be removed by a
  member, and still removes a member.

Never touches a configured database. Missing PostgreSQL is a FAILURE, never a skip.

    PG_BINDIR=/usr/lib/postgresql/16/bin python tests/remediation/test_membership_consent_postgres.py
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

OWNER, EDITOR, VIEWER, STRANGER, P = M.OWNER, M.EDITOR, M.VIEWER, M.STRANGER, M.PROJECT
q = M.quote


def refused(sql, label):
    """Only a missing privilege counts as the refusal."""
    M.count += 1
    return ("do $t$ declare refused boolean := false; begin begin %s exception when insufficient_privilege then "
            "refused := true; end; if not refused then raise exception 'DB-05 REGRESSION: %s'; end if; "
            "raise notice 'PASS %s'; end $t$;" % (sql, label, label))


def members(who):
    return "(select count(*) from public.acs_project_members where project_id=%s and user_id=%s)" % (q(P), q(who))


def main():
    binary = M.bindir()
    owner = M.cluster_owner()
    as_owner = ({} if owner is None else {"user": owner.pw_uid, "group": owner.pw_gid, "extra_groups": []})
    base = None if owner is None else ("/var/tmp" if os.path.isdir("/var/tmp") else "/tmp")
    with tempfile.TemporaryDirectory(prefix="acs-membership-consent-", dir=base) as temp:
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
        fx = "insert into auth.users values %s;" % ",".join("(%s)" % q(x) for x in (OWNER, EDITOR, VIEWER, STRANGER))
        fx += "insert into public.acs_projects(id,owner_id,name) values (%s,%s,'P');" % (q(P), q(OWNER))
        if not execute(fx, "synthetic users and project"):
            return 1

        sql = M.as_user(OWNER, refused(
            "insert into public.acs_project_members(project_id,user_id,role) values (%s,%s,'editor');" % (q(P), q(STRANGER)),
            "an owner cannot add another account to the project"))
        sql += M.expect(members(STRANGER) + "=0", "nobody was added")
        sql += M.as_user(OWNER, refused(
            "insert into public.acs_projects(id,owner_id,name) values (gen_random_uuid(),%s,'chosen id');" % q(OWNER),
            "a project id cannot be chosen"))
        sql += M.as_user(OWNER, refused(
            "insert into public.acs_projects(owner_id,name,created_at) values (%s,'backdated','2020-01-01');" % q(OWNER),
            "a project cannot be backdated"))
        sql += M.as_user(OWNER, "insert into public.acs_projects(owner_id,name) values (%s,'Second');" % q(OWNER))
        sql += M.expect("exists (select 1 from public.acs_projects p join public.acs_project_members m on m.project_id=p.id "
                        "and m.user_id=p.owner_id and m.role='owner' where p.name='Second' and p.owner_id=%s "
                        "and p.created_at > now() - interval '1 minute')" % q(OWNER),
                        "a project made with its owner and name has its owner membership and the time of now")
        # Members already in a project (added before this change, as the owner's
        # choice): a member leaves; the owner removes one; nobody removes the owner.
        if not execute(sql, "consent at creation"):
            return 1
        sql = "insert into public.acs_project_members(project_id,user_id,role) values (%s,%s,'editor'),(%s,%s,'viewer');" % (
            q(P), q(EDITOR), q(P), q(VIEWER))
        if not execute(sql, "members added before this change"):
            return 1
        # postgres --single does not apply row security, so the delete policies
        # themselves are read from pg_policy and evaluated as each user.
        sql = ""
        for actor, target, allowed, label in (
                (EDITOR, OWNER, 0, "a member cannot remove the owner"),
                (EDITOR, EDITOR, 1, "a member can leave the project"),
                (EDITOR, VIEWER, 0, "a member cannot remove another member"),
                (OWNER, VIEWER, 1, "the owner still removes a member"),
                (OWNER, OWNER, 0, "the owner cannot leave their own project"),
                (STRANGER, VIEWER, 0, "a stranger removes nobody")):
            M.count += 1
            sql += ("select set_config('request.jwt.claim.sub',%s,false);\n"
                    "do $t$ declare quals text; n int; begin "
                    "select string_agg('(' || pg_get_expr(polqual, polrelid) || ')', ' or ') into quals from pg_policy "
                    "where polrelid = 'public.acs_project_members'::regclass and polcmd = 'd'; "
                    "execute format('select count(*) from public.acs_project_members where project_id = %%L and user_id = %%L and (%%s)', "
                    "%s, %s, quals) into n; "
                    "if n <> %d then raise exception 'DB-05 REGRESSION: %s'; end if; raise notice 'PASS %s'; end $t$;"
                    % (q(actor), q(P), q(target), allowed, label, label))
        if not execute(sql, "who may delete a membership"):
            return 1
        print("ACS membership consent: PASS (%d assertions; real PostgreSQL, synthetic users)" % M.count)
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
