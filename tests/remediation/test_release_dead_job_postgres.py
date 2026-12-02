#!/usr/bin/env python3
"""acs_release_dead_job on real PostgreSQL (launch test 2026-12-02).

A chat edit's token ended mid-job; the row stayed RUNNING and the resend the
page offered was refused for 35 minutes. The server that ran the job can prove
it is over (its own worker_id, a job it no longer runs) and frees the project at
once with acs_release_dead_job. Here, on the migrations applied to an isolated,
socket-less cluster (the harness of test_plan_rpc_membership_postgres): it
releases exactly that job, of that project, of that worker, still RUNNING, not
a design, only for an owner or editor, never for anon; the next job then
starts. Never touches a configured database. Missing PostgreSQL is a FAILURE,
never a skip.

    PG_BINDIR=/usr/lib/postgresql/16/bin python tests/remediation/test_release_dead_job_postgres.py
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
from test_one_running_job_postgres import insert, refused  # noqa: E402

OWNER, EDITOR, VIEWER, STRANGER = M.OWNER, M.EDITOR, M.VIEWER, M.STRANGER
PROJECT, OTHER = M.PROJECT, "77777777-7777-4777-8777-777777777777"
JOBS = ["bbbbbbbb-bbbb-4bbb-8bbb-%012d" % n for n in range(1, 9)]
WORKER_A, WORKER_B = "0000000a-0000-4000-8000-00000000000a", "0000000b-0000-4000-8000-00000000000b"


def release(project, job, worker):
    return "public.acs_release_dead_job(%s,%s,%s)" % (M.quote(project), M.quote(job), M.quote(worker))


def state(job):
    return "(select state || ':' || coalesce(error_code,'') from public.acs_workspace_jobs where id=%s)" % M.quote(job)


def main():
    binary = M.bindir()
    owner = M.cluster_owner()
    as_owner = ({} if owner is None else {"user": owner.pw_uid, "group": owner.pw_gid, "extra_groups": []})
    base = None if owner is None else ("/var/tmp" if os.path.isdir("/var/tmp") else "/tmp")
    with tempfile.TemporaryDirectory(prefix="acs-dead-job-", dir=base) as temp:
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
        fixtures = "insert into auth.users values %s;" % ",".join("(%s)" % q(x) for x in (OWNER, EDITOR, VIEWER, STRANGER))
        for project in (PROJECT, OTHER):
            fixtures += "insert into public.acs_projects(id,owner_id,name) values (%s,%s,'Synthetic');" % (q(project), q(OWNER))
            fixtures += ("insert into public.acs_project_members(project_id,user_id,role) values (%s,%s,'editor'),(%s,%s,'viewer');"
                         % (q(project), q(EDITOR), q(project), q(VIEWER)))
        if not execute(fixtures, "synthetic fixtures"):
            return 1
        a, b, c, d, e, f, g, h = JOBS
        sql = M.as_user(EDITOR, insert(a, PROJECT, EDITOR, WORKER_A))
        sql += M.as_user(EDITOR, insert(b, OTHER, EDITOR, WORKER_A))
        # Witness: a job one minute old is not yet released by the 35-minute rule.
        sql += M.as_user(EDITOR, M.expect("public.acs_release_stale_job(%s)=0" % q(PROJECT),
                                          "a fresh job is not released by acs_release_stale_job"))
        sql += M.as_user(EDITOR, refused(insert(c, PROJECT, EDITOR, WORKER_A), "and it still holds the project"))
        # Nobody without the editor role, and nothing but that one row of that worker.
        for who, label in ((VIEWER, "viewer"), (STRANGER, "non-member")):
            sql += M.as_user(who, M.denied(release(PROJECT, a, WORKER_A), label + " cannot release the job"))
        sql += M.as_user("", M.denied(release(PROJECT, a, WORKER_A), "anonymous caller cannot release"), role="anon")
        sql += M.as_user(EDITOR, M.expect(release(PROJECT, a, WORKER_B) + "=0", "the id of another worker releases nothing"))
        sql += M.as_user(EDITOR, M.expect(release(PROJECT, a, "not-a-uuid") + "=0", "a malformed worker id releases nothing"))
        sql += M.as_user(EDITOR, M.expect(release(OTHER, a, WORKER_A) + "=0", "the job of another project is not released"))
        sql += M.as_user(EDITOR, M.expect(release(PROJECT, b, WORKER_A) + "=0", "nor through the id of another project"))
        sql += M.expect(state(a) + "='RUNNING:' and " + state(b) + "='RUNNING:'", "both jobs still run")
        # The dead job of this worker is released at once, also for an owner who did not start it.
        sql += M.as_user(OWNER, M.expect(release(PROJECT, a, WORKER_A) + "=1", "the dead job of this server is released at once"))
        sql += M.expect("(select state='FAILED' and error_code='PROVIDER_OUTCOME_UNKNOWN' and finished_at is not null "
                        "from public.acs_workspace_jobs where id=%s)" % q(a), "it is failed with an unknown provider outcome")
        sql += M.expect(state(b) + "='RUNNING:'", "the job of the other project is untouched")
        sql += M.as_user(EDITOR, M.expect(release(PROJECT, a, WORKER_A) + "=0", "a finished job is not released twice"))
        sql += M.as_user(EDITOR, insert(d, PROJECT, EDITOR, WORKER_B))
        sql += M.expect("(select count(*) from public.acs_workspace_jobs where project_id=%s and state='RUNNING')=1"
                        % q(PROJECT), "the resend starts at once")
        # A finished job keeps its outcome; a design is never released here.
        sql += M.as_user(EDITOR, "update public.acs_workspace_jobs set state='SUCCEEDED', finished_at=now() where id=%s;" % q(d))
        sql += M.as_user(EDITOR, M.expect(release(PROJECT, d, WORKER_B) + "=0", "a succeeded job stays succeeded"))
        sql += M.expect(state(d) + "='SUCCEEDED:'", "and says so")
        sql += M.as_user(EDITOR, insert(e, PROJECT, EDITOR, WORKER_B, kind="designer"))
        sql += M.as_user(OWNER, M.expect(release(PROJECT, e, WORKER_B) + "=0", "the run of a design is not released"))
        sql += M.as_user(OWNER, refused(insert(f, PROJECT, OWNER, WORKER_B), "and still holds the project"))
        sql += M.expect(state(e) + "='RUNNING:'", "the design still runs")
        sql += M.expect("(select count(*) from public.acs_workspace_jobs where id in (%s,%s))=0" % (q(c), q(f)),
                        "no refused write left a row")
        # Granted to authenticated only.
        sql += M.expect("has_function_privilege('authenticated','public.acs_release_dead_job(uuid,uuid,text)','execute')",
                        "authenticated may execute it")
        sql += M.expect("not has_function_privilege('anon','public.acs_release_dead_job(uuid,uuid,text)','execute')",
                        "anon may not")
        sql += M.expect("(select prosecdef from pg_proc where proname='acs_release_dead_job')", "it is security definer")
        if not execute(sql, "release a dead job"):
            return 1
        print("ACS release a dead job: PASS (%d assertions; real PostgreSQL, synthetic users)" % M.count)
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
