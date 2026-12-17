#!/usr/bin/env python3
"""FB-23 (audit D4-02, D4-03) on real PostgreSQL: jobs finish and release on
the server (20261217120000_acs_design_finisher.sql).

Applies every migration in supabase/migrations to an isolated, socket-less
cluster (the harness of test_plan_rpc_membership_postgres), then, in
single-user mode:

  * privileges: the finisher's seven functions are anon's only (never a signed-in
    member's), SECURITY DEFINER with a fixed search_path; its helpers and the
    shared release are no caller's; without the registered ledger key every
    finisher call is refused (ACS_SPEND_REFUSED) and nothing is written;
  * D4-02, the delete path: a job left RUNNING past its limit (35 minutes; a
    design 3 hours) no longer blocks deleting its project: the owner's delete
    releases it (FAILED, PROVIDER_OUTCOME_UNKNOWN) and goes on; a job within its
    limit still refuses with ACS_PROJECT_BUSY and stays RUNNING; the account's
    delete, which deletes each project the same way, is no longer blocked;
  * acs_release_stale_job keeps its contract: owners and editors only, never
    null, the same rule (a design waiting on the day's limit is not stale);
  * the finisher lists the running designs (not other jobs, not finished
    ones), reads one design's project as the plan store does, and saves the
    design as the next version by the job's creator only on the head the job
    started from and only with the job's own note; a second save of the same
    job is refused (the head moved);
  * a job is written only while RUNNING and only in its own fields; the kind
    stays a design; a version is named only when it is the job's own; the end
    is stamped with the database's clock whatever the caller sent; the job's
    open hold settles at what it counts; a second end writes nothing;
  * a creator no longer an owner or editor of the project: nothing is read or
    saved for that job;
  * the periodic release: every project's stale rows at once, a fresh job left.

Never touches a configured database. Missing PostgreSQL is a FAILURE, never a skip.

    PG_BINDIR=/usr/lib/postgresql/16/bin python tests/remediation/test_fb23_finisher_postgres.py
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_plan_rpc_membership_postgres as M  # noqa: E402

OWNER, EDITOR, VIEWER, STRANGER = M.OWNER, M.EDITOR, M.VIEWER, M.STRANGER
P = M.PROJECT                                     # OWNER's project, deleted with a stale job in it
F = "77777777-7777-4777-8777-777777777777"        # OWNER's project, EDITOR's design finished in it
G = "88888888-8888-4888-8888-888888888888"        # OWNER's project, a design whose creator left
H = "99999999-9999-4999-8999-999999999999"        # EDITOR's project, the periodic release
I = "66666666-6666-4666-8666-666666666666"        # OWNER's project, a fresh job the release leaves
J = ["aaaaaaaa-0000-4000-8000-%012d" % n for n in range(1, 13)]
WORKER = "0000000a-0000-4000-8000-00000000000a"
KEY = "f" * 48
FINISHER = ("acs_finisher_designs(text,uuid)", "acs_finisher_project(text,uuid,integer)",
            "acs_finisher_revisions(text,uuid,integer[])", "acs_finisher_save(text,uuid,text,jsonb)",
            "acs_finisher_job(text,uuid,jsonb)", "acs_finisher_release_stale(text)")
PRIVATE = ("acs_private.acs_job_stale(uuid,jsonb,timestamptz)", "acs_private.acs_release_stale_rows(uuid)",
           "acs_private.acs_finisher_running_job(text,uuid,boolean)")
q = M.quote


def job(jid, project, actor, kind=None, expected=None, age=None, state="RUNNING"):
    checkpoint = {"kind": kind, "session_id": "sesn_" + "a" * 20} if kind else None
    sql = ("insert into public.acs_workspace_jobs(id,project_id,created_by,input_hash,worker_id,state,checkpoint,"
           "expected_head) values (%s,%s,%s,repeat('a',64),%s,%s,%s,%s);"
           % (q(jid), q(project), q(actor), q(WORKER), q(state),
              "null" if checkpoint is None else q(json.dumps(checkpoint)) + "::jsonb",
              "null" if expected is None else q(expected)))
    if age:
        sql += "update public.acs_workspace_jobs set created_at = now() - interval %s where id = %s;" % (q(age), q(jid))
    return sql


def doc(rid, number, parent, marker, note):
    return q(json.dumps({"revision_id": rid, "number": number, "parent_id": parent, "model_hash": marker * 64,
                         "content_hash": "c" * 63 + marker, "bound_content_hash": "b" * 63 + marker,
                         "created_at": "2026-12-17T00:00:00Z", "brief": "synthetic private text", "note": note},
                        separators=(",", ":"))) + "::jsonb"


def refused(statement, message, label):
    """``statement`` fails with SQLSTATE P0001 and exactly ``message``."""
    M.count += 1
    label = label.replace("'", "’")
    return ("do $t$ declare s text; m text; begin begin %s exception when others then s := sqlstate; m := sqlerrm; end; "
            "if s is distinct from 'P0001' or m is distinct from %s then "
            "raise exception 'REGRESSION: %s (%% %%)', s, m; end if; raise notice 'PASS %s'; end $t$;"
            % (statement, q(message), label, label))


def denied(statement, label):
    """``statement`` fails for want of privilege (42501)."""
    M.count += 1
    label = label.replace("'", "’")
    return ("do $t$ declare s text; begin begin %s exception when others then s := sqlstate; end; "
            "if s is distinct from '42501' then raise exception 'REGRESSION: %s (%%)', s; end if; "
            "raise notice 'PASS %s'; end $t$;" % (statement, label, label))


def answer(expr, label, test):
    """``expr`` (a jsonb answer) bound to r; ``test`` is a boolean over r."""
    M.count += 1
    label = label.replace("'", "’")
    return ("do $t$ declare r jsonb; begin r := %s; if not coalesce((%s), false) then "
            "raise exception 'ASSERT: %s (%%)', r; end if; raise notice 'PASS %s'; end $t$;"
            % (expr, test, label, label))


def expect(expr, label):
    return M.expect(expr, label.replace("'", "’"))


def anon(sql):
    return M.as_user("", sql, role="anon")


def state_of(jid):
    return "(select state || '/' || coalesce(error_code, '') from public.acs_workspace_jobs where id = %s)" % q(jid)


def main():
    binary = M.bindir()
    owner = M.cluster_owner()
    as_owner = ({} if owner is None else {"user": owner.pw_uid, "group": owner.pw_gid, "extra_groups": []})
    base = None if owner is None else ("/var/tmp" if os.path.isdir("/var/tmp") else "/tmp")
    with tempfile.TemporaryDirectory(prefix="acs-fb23-", dir=base) as temp:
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
        if paths[-1].name != "20261217120000_acs_design_finisher.sql" and not any(
                p.name == "20261217120000_acs_design_finisher.sql" for p in paths):
            M.fail("the finisher migration is missing")
        for path in paths:
            if not execute(path.read_text(encoding="utf-8"), path.name):
                return 1

        fixtures = "insert into auth.users values %s;" % ",".join("(%s)" % q(x) for x in (OWNER, EDITOR, VIEWER, STRANGER))
        for project, who in ((P, OWNER), (F, OWNER), (G, OWNER), (H, EDITOR), (I, OWNER)):
            fixtures += "insert into public.acs_projects(id,owner_id,name) values (%s,%s,'Synthetic');" % (q(project), q(who))
            other = EDITOR if who == OWNER else OWNER
            fixtures += ("insert into public.acs_project_members(project_id,user_id,role) values (%s,%s,'editor'),(%s,%s,'viewer');"
                         % (q(project), q(other), q(project), q(VIEWER)))
        if not execute(fixtures, "synthetic fixtures"):
            return 1

        # ── privileges ──────────────────────────────────────────────────────
        sql = ""
        for fn in FINISHER:
            name = "public." + fn
            sql += expect("has_function_privilege('anon', %s, 'execute')" % q(name), "anon may call " + fn)
            sql += expect("not has_function_privilege('authenticated', %s, 'execute')" % q(name),
                          "a signed-in member may not call " + fn)
            sql += expect("(select prosecdef and proconfig::text like '%%search_path=%%' from pg_proc "
                          "where oid = %s::regprocedure)" % q(name), fn + " is SECURITY DEFINER with a fixed path")
        for fn in PRIVATE + ("acs_private.acs_project_delete_check(uuid)",):
            for role in ("anon", "authenticated"):
                sql += expect("not has_function_privilege(%s, %s, 'execute')" % (q(role), q(fn)),
                              "%s may not call %s" % (role, fn))
        sql += expect("not has_function_privilege('anon', 'public.acs_release_stale_job(uuid)', 'execute')",
                      "anon may not release a project's jobs")
        sql += job(J[0], F, EDITOR, kind="designer")
        sql += anon(refused("perform public.acs_finisher_designs(%s, null);" % q(KEY), "ACS_SPEND_REFUSED",
                            "no ledger key registered: the finisher reads nothing"))
        sql += anon(refused("perform public.acs_finisher_job(%s, %s, '{\"state\":\"FAILED\"}'::jsonb);"
                            % (q(KEY), q(J[0])), "ACS_SPEND_REFUSED", "nor writes a job"))
        sql += anon(refused("perform public.acs_finisher_release_stale(%s);" % q(KEY), "ACS_SPEND_REFUSED",
                            "nor releases rows"))
        sql += expect("%s = 'RUNNING/'" % state_of(J[0]), "and the job is untouched")
        sql += "delete from public.acs_workspace_jobs where id = %s;" % q(J[0])
        sql += "insert into acs_private.acs_spend_writer(id, key_sha256) values (true, %s);" % q(
            hashlib.sha256(KEY.encode()).hexdigest())
        sql += anon(refused("perform public.acs_finisher_designs(%s, null);" % q("x" * 48), "ACS_SPEND_REFUSED",
                            "another key is refused"))
        if not execute(sql, "privileges"):
            return 1

        # ── D4-02: the delete path releases stale rows first ────────────────
        p = q(P)
        sql = job(J[1], P, EDITOR, age="10 minutes")
        sql += M.as_user(OWNER, refused("perform public.acs_project_delete_prepare(%s);" % p, "ACS_PROJECT_BUSY",
                                        "a job within its 35 minutes still refuses the delete"))
        sql += expect("%s = 'RUNNING/'" % state_of(J[1]), "and it keeps running")
        sql += M.as_user(OWNER, refused("perform public.acs_delete_project(%s);" % p, "ACS_PROJECT_BUSY",
                                        "the second step refuses too"))
        sql += "update public.acs_workspace_jobs set created_at = now() - interval '36 minutes' where id = %s;" % q(J[1])
        sql += M.as_user(EDITOR, refused("perform public.acs_project_delete_prepare(%s);" % p,
                                         "ACS_PROJECT_ACCESS_DENIED", "an editor still cannot delete the project"))
        sql += expect("%s = 'RUNNING/'" % state_of(J[1]), "and an editor's refused delete released nothing")
        sql += M.as_user(OWNER, "select public.acs_project_delete_prepare(%s);" % p)
        sql += expect("%s = 'FAILED/PROVIDER_OUTCOME_UNKNOWN'" % state_of(J[1]),
                      "a job a dead process left past 35 minutes is released by the owner's delete")
        sql += expect("(select finished_at is not null from public.acs_workspace_jobs where id = %s)" % q(J[1]),
                      "with its finish time")
        # A design: 40 minutes is a design at work; past 3 hours it is released.
        sql += job(J[2], P, EDITOR, kind="designer", age="40 minutes")
        sql += M.as_user(OWNER, refused("perform public.acs_delete_project(%s);" % p, "ACS_PROJECT_BUSY",
                                        "a 40-minute design still refuses the delete"))
        sql += "update public.acs_workspace_jobs set created_at = now() - interval '4 hours' where id = %s;" % q(J[2])
        sql += M.as_user(OWNER, answer("public.acs_delete_project(%s)" % p, "a design past 3 hours no longer blocks it",
                                       "r->>'deleted' = %s" % p))
        sql += expect("not exists (select 1 from public.acs_projects where id = %s)" % p, "the project is gone")
        if not execute(sql, "the delete path"):
            return 1

        # ── acs_release_stale_job keeps its contract ────────────────────────
        h = q(H)
        sql = job(J[3], H, OWNER, age="36 minutes")
        for who, label in ((VIEWER, "a viewer"), (STRANGER, "a non-member")):
            sql += M.as_user(who, M.denied("public.acs_release_stale_job(%s)" % h, label + " cannot release"))
        sql += M.as_user(EDITOR, M.denied("public.acs_release_stale_job(null)", "nobody releases every project"))
        sql += expect("%s = 'RUNNING/'" % state_of(J[3]), "nothing was released by the refused calls")
        sql += M.as_user(EDITOR, expect("public.acs_release_stale_job(%s) = 1" % h, "the project's editor releases it"))
        sql += expect("%s = 'FAILED/PROVIDER_OUTCOME_UNKNOWN'" % state_of(J[3]), "as before")
        if not execute(sql, "acs_release_stale_job"):
            return 1

        # ── the finisher reads a running design and saves it once ───────────
        f, k, j4 = q(F), q(KEY), q(J[4])
        mark = "تصميم ACS Designer · task:" + J[4]
        sql = M.as_user(OWNER, "select public.acs_save_plan_revision(%s, null, %s);" % (f, doc("rev-1", 1, None, "1", "first")))
        sql += job(J[4], F, EDITOR, kind="designer", expected="rev-1")
        sql += job(J[5], F, EDITOR, state="SUCCEEDED")                      # a finished job, not a design
        sql += job(J[6], H, OWNER)                                         # a running job, not a design
        sql += anon(answer("public.acs_finisher_designs(%s, null)" % k, "the running designs, and only they",
                           "jsonb_array_length(r->'designs') = 1 and r->'designs'->0->>'id' = %s "
                           "and r->'designs'->0->>'created_by' = %s and r->'designs'->0->>'expected_head' = 'rev-1' "
                           "and r->'designs'->0->'checkpoint'->>'kind' = 'designer'" % (j4, q(EDITOR))))
        sql += anon(answer("public.acs_finisher_project(%s, %s, 0)" % (k, j4), "its project as the plan store reads it",
                           "r->>'id' = %s and r->>'head_revision_id' = 'rev-1' and r->>'baseline_revision_id' is null "
                           "and r->'memberships' = jsonb_build_array(jsonb_build_object('user_id', %s, 'role', 'editor')) "
                           "and jsonb_array_length(r->'revisions') = 1 and r->'revisions'->0->>'revision_id' = 'rev-1' "
                           "and (r->'revisions'->0->>'number')::int = 1" % (f, q(EDITOR))))
        sql += anon(answer("public.acs_finisher_project(%s, %s, null)" % (k, j4), "without p_after, no revisions",
                           "r->'revisions' = 'null'::jsonb"))
        sql += anon(answer("public.acs_finisher_revisions(%s, %s, array[1])" % (k, j4), "and its revision rows",
                           "jsonb_array_length(r) = 1 and r->0->'revision_json'->>'revision_id' = 'rev-1' "
                           "and r->0 ? 'approval' and r->0->'approval' = 'null'::jsonb"))
        sql += anon(refused("perform public.acs_finisher_revisions(%s, %s, array[]::integer[]);" % (k, j4),
                            "ACS_FINISHER_INVALID", "an empty list of numbers is refused"))
        sql += anon(refused("perform public.acs_finisher_save(%s, %s, 'rev-1', %s);"
                            % (k, j4, doc("rev-x", 2, "rev-1", "x", "تصميم ACS Designer · task:" + J[5])),
                            "ACS_FINISHER_NOT_THIS_JOB", "a version with another job's note is refused"))
        sql += anon(refused("perform public.acs_finisher_save(%s, %s, null, %s);"
                            % (k, j4, doc("rev-x", 1, None, "x", mark)),
                            "ACS_STALE_REVISION", "a version on a head the job did not start from is refused"))
        sql += anon(refused("perform public.acs_finisher_save(%s, %s, 'rev-1', %s);"
                            % (k, j4, doc("rev-x", 3, "rev-1", "x", mark)),
                            "ACS_INVALID_REVISION_CHAIN", "a version out of the chain is refused"))
        sql += expect("(select head_revision_id = 'rev-1' from public.acs_projects where id = %s) and "
                      "(select count(*) = 1 from public.acs_plan_revisions where project_id = %s)" % (f, f),
                      "the refused saves wrote nothing")
        sql += anon(answer("public.acs_finisher_save(%s, %s, 'rev-1', %s)" % (k, j4, doc("rev-2", 2, "rev-1", "2", mark)),
                           "the design is saved as the next version", "r->>'revision_id' = 'rev-2'"))
        sql += expect("(select head_revision_id = 'rev-2' from public.acs_projects where id = %s) and "
                      "(select created_by = %s from public.acs_plan_revisions where project_id = %s and revision_id = 'rev-2')"
                      % (f, q(EDITOR), f), "by the job's creator, on the project's head")
        sql += anon(refused("perform public.acs_finisher_save(%s, %s, 'rev-1', %s);"
                            % (k, j4, doc("rev-3", 2, "rev-1", "3", mark)),
                            "ACS_STALE_REVISION", "the same job saved again is refused: the head moved"))
        # Its job: only its fields; its kind; its own version; the database's clock.
        for patch, label in (('{"input_hash":"%s"}' % ("b" * 64), "another column"),
                             ('{"state":"CANCELLED"}', "a state the table does not know"),
                             ('{"checkpoint":{"kind":"generated_version"}}', "another kind"),
                             ('{"state":"SUCCEEDED","revision_id":"rev-1"}', "a version that is not the job's"),
                             ('{"revision_id":"rev-2"}', "a version on a job still running")):
            sql += anon(refused("perform public.acs_finisher_job(%s, %s, %s::jsonb);" % (k, j4, q(patch)),
                                "ACS_FINISHER_INVALID", label + " is refused"))
        sql += anon(answer("public.acs_finisher_job(%s, %s, %s::jsonb)" % (k, j4, q('{"phase":"LAYOUT","progress":{"completed":12,"total":30}}')),
                           "its progress is written", "(r->>'updated')::int = 1 and r->>'state' = 'RUNNING'"))
        sql += expect("(select phase = 'LAYOUT' and (progress->>'completed')::int = 12 and finished_at is null "
                      "and state = 'RUNNING' from public.acs_workspace_jobs where id = %s)" % j4, "and nothing else")
        sql += ("insert into acs_private.acs_spend_holds(hold_key, path, bucket, day, actor, job_id, held_cents) values "
                "(%s, 'designer', 'public', (now() at time zone 'utc')::date, %s, %s, 700);" % (q("job:" + J[4]), q(EDITOR), j4))
        done = json.dumps({"state": "SUCCEEDED", "revision_id": "rev-2", "error_code": None, "phase": "SAVING",
                           "finished_at": "2000-01-01T00:00:00Z",
                           "checkpoint": {"kind": "designer", "session_id": "sesn_" + "a" * 20, "review": {"x": 1}}})
        sql += anon(answer("public.acs_finisher_job(%s, %s, %s::jsonb)" % (k, j4, q(done)), "its end is written",
                           "(r->>'updated')::int = 1 and r->>'state' = 'SUCCEEDED'"))
        sql += expect("(select state = 'SUCCEEDED' and revision_id = 'rev-2' and error_code is null "
                      "and finished_at > now() - interval '5 minutes' and checkpoint->'review' = '{\"x\":1}'::jsonb "
                      "from public.acs_workspace_jobs where id = %s)" % j4,
                      "with the database's clock as its finish time, never the caller's")
        sql += expect("(select state = 'SETTLED' and basis = 'reserved' and spent_cents = 700 "
                      "from acs_private.acs_spend_holds where hold_key = %s)" % q("job:" + J[4]),
                      "its hold, still open, settles at what it counts")
        sql += anon(answer("public.acs_finisher_job(%s, %s, %s::jsonb)" % (k, j4, q('{"state":"FAILED","error_code":"DESIGNER_FAILED"}')),
                           "a second end writes nothing", "(r->>'updated')::int = 0"))
        sql += expect("%s = 'SUCCEEDED/'" % state_of(J[4]), "the job stays as the first end left it")
        sql += anon(refused("perform public.acs_finisher_project(%s, %s, 0);" % (k, j4), "ACS_FINISHER_JOB_DONE",
                            "a finished design's project is not read"))
        sql += anon(refused("perform public.acs_finisher_save(%s, %s, 'rev-2', %s);"
                            % (k, j4, doc("rev-4", 3, "rev-2", "4", mark)),
                            "ACS_FINISHER_JOB_DONE", "nor saved again"))
        sql += anon(refused("perform public.acs_finisher_project(%s, %s, 0);" % (k, q(J[6])), "ACS_FINISHER_JOB_DONE",
                            "a job that is not a design is not the finisher's"))
        sql += anon(answer("public.acs_finisher_designs(%s, %s)" % (k, j4), "one job is listed whatever its state",
                           "r->'designs'->0->>'state' = 'SUCCEEDED' and r->'designs'->0->>'revision_id' = 'rev-2'"))
        sql += anon(answer("public.acs_finisher_designs(%s, %s)" % (k, q(J[6])), "but never a job that is not a design",
                           "r->'designs' = '[]'::jsonb"))
        if not execute(sql, "the finisher saves a design once"):
            return 1

        # ── a creator who left the project ──────────────────────────────────
        g, j7 = q(G), q(J[7])
        sql = job(J[7], G, EDITOR, kind="designer")
        sql += "delete from public.acs_project_members where project_id = %s and user_id = %s;" % (g, q(EDITOR))
        sql += anon(refused("perform public.acs_finisher_project(%s, %s, 0);" % (k, j7), "ACS_PROJECT_ACCESS_DENIED",
                            "a creator who left the project: nothing is read"))
        sql += anon(refused("perform public.acs_finisher_save(%s, %s, null, %s);"
                            % (k, j7, doc("rev-g", 1, None, "g", "تصميم ACS Designer · task:" + J[7])),
                            "ACS_PROJECT_ACCESS_DENIED", "nor saved"))
        sql += anon(refused("perform public.acs_finisher_job(%s, %s, '{\"phase\":\"LAYOUT\"}'::jsonb);" % (k, j7),
                            "ACS_PROJECT_ACCESS_DENIED", "nor written"))
        sql += expect("not exists (select 1 from public.acs_plan_revisions where project_id = %s)" % g, "no version")
        if not execute(sql, "a creator who left"):
            return 1

        # ── the periodic release, every project at once ─────────────────────
        sql = "update public.acs_workspace_jobs set state = 'FAILED' where id = %s;" % q(J[6])
        sql += job(J[8], H, OWNER, age="2 hours")                         # stale ordinary job in H
        sql += job(J[9], F, EDITOR, kind="designer", age="5 hours")       # stale design in F
        sql += job(J[10], I, OWNER, age="5 minutes")                      # a fresh job in I
        # G's design (J[7]) is younger than 3 hours: it stays.
        sql += anon(answer("public.acs_finisher_release_stale(%s)" % k, "the stale rows of every project are released",
                           "(r->>'released')::int = 2"))
        sql += expect("%s = 'FAILED/PROVIDER_OUTCOME_UNKNOWN' and %s = 'FAILED/PROVIDER_OUTCOME_UNKNOWN'"
                      % (state_of(J[8]), state_of(J[9])), "an ordinary job past 35 minutes and a design past 3 hours")
        sql += expect("%s = 'RUNNING/' and %s = 'RUNNING/'" % (state_of(J[10]), state_of(J[7])),
                      "a fresh job and a young design are left")
        sql += anon(answer("public.acs_finisher_release_stale(%s)" % k, "a second pass finds nothing",
                           "(r->>'released')::int = 0"))
        if not execute(sql, "the periodic release"):
            return 1

        print("ACS FB-23 finisher and stale release: PASS (%d assertions; real PostgreSQL, synthetic users)" % M.count)
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
