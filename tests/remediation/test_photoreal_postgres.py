#!/usr/bin/env python3
"""AI photoreal renders on real PostgreSQL (owner 2026-11-30, acs_photoreal).

Applies every migration in supabase/migrations, including
20261130180000_acs_photoreal_renders.sql, to an isolated socket-less cluster
with the synthetic auth/storage stubs of test_plan_rpc_membership_postgres, then
writes renders as synthetic members: an owner or editor starts one RUNNING with
only the columns the server sends (no back-dated or finished row); a viewer and
a stranger cannot; members read, strangers do not; one runs per project; the
starter updates it while it runs, the request id is written once and a finished
render is no longer changed; acs_photoreal_usage counts the caller's renders
that did not fail and every account's price except the exempt accounts and
renders fal never took; acs_photoreal_release_stale frees a render past 15
minutes, for owners and editors only; the project's deletion lists the render
objects in acs-design-files. Never touches a configured database. Missing
PostgreSQL is a FAILURE, never a skip.

The single-user backend does not enforce row security (as
test_plan_source_delete_postgres notes), so each row-policy check evaluates the
migration's own predicate, read back from pg_policy, for that row as that caller;
privileges, constraints, the unique index and the trigger are enforced for real.

    PG_BINDIR=/usr/lib/postgresql/16/bin python tests/remediation/test_photoreal_postgres.py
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

OWNER, EDITOR, VIEWER, STRANGER = M.OWNER, M.EDITOR, M.VIEWER, M.STRANGER
PROJECT, OTHER = M.PROJECT, "77777777-7777-4777-8777-777777777777"
R = ["bbbbbbbb-bbbb-4bbb-8bbb-%012d" % n for n in range(1, 12)]
q = M.quote


def insert(render, project, extra_columns="", extra_values=""):
    return ("insert into public.acs_photoreal_renders(id,project_id,model,unit_price_usd,lighting,view_source,"
            "capture_path%s) values (%s,%s,'fal-ai/nano-banana-2/edit',0.08,'day','approved',%s%s);"
            % (extra_columns, q(render), q(project), q(project + "/" + render + "/capture"), extra_values))


def refused(sql, label, states=("42501",)):
    """The statement is refused with one of ``states`` (42501: privilege or row
    policy; 23505: unique; 23514: check; P0001: the write-once trigger)."""
    M.count += 1
    allowed = " or ".join("sqlstate = %s" % q(s) for s in states)
    return ("do $t$ declare refused boolean := false; begin begin %s exception when others then "
            "if not (%s) then raise; end if; refused := true; end; "
            "if not refused then raise exception 'SECURITY_REGRESSION: %s'; end if; "
            "raise notice 'PASS %s'; end $t$;" % (sql, allowed, label, label))


def unique_refused(sql, label):
    M.count += 1
    return ("do $t$ declare refused boolean := false; begin begin %s exception when unique_violation then "
            "if sqlerrm not like '%%acs_photoreal_renders_one_running%%' then raise; end if; refused := true; end; "
            "if not refused then raise exception 'REGRESSION: %s'; end if; "
            "raise notice 'PASS %s'; end $t$;" % (sql, label, label))


def policy(name, column, row_sql, expected, label):
    """The policy ``name`` admits (``expected``) the row ``row_sql`` as the
    caller: its USING (polqual) or WITH CHECK (polwithcheck) predicate, read
    back from pg_policy and evaluated over that row."""
    M.count += 1
    return ("do $t$ declare expr text; ok boolean; begin "
            "select pg_get_expr(%s, polrelid) into strict expr from pg_policy where polname = %s; "
            "execute format('select coalesce((%%s), false) from (%s) acs_photoreal_renders', expr) into ok; "
            "if ok is distinct from %s then raise exception 'SECURITY_REGRESSION: %s'; end if; "
            "raise notice 'PASS %s'; end $t$;" % (column, q(name), row_sql.replace("'", "''"),
                                                    "true" if expected else "false", label, label))


def candidate(render, project, creator, state="RUNNING", request_id=None):
    """A row as an insert would write it (an image: the album and video
    columns of 20261130210000 at their defaults)."""
    return ("select %s::uuid id, %s::uuid project_id, %s::uuid created_by, %s::text state, %s::text fal_request_id, "
            "null::timestamptz submitted_at, null::text result_path, null::text error_code, null::timestamptz finished_at, "
            "'image'::text kind, null::uuid album_id, null::smallint album_index, null::text view_name, "
            "null::smallint duration_s, null::uuid source_render_id, null::uuid end_render_id, 'day'::text lighting, "
            "'approved'::text view_source"
            % (q(render), q(project), q(creator), q(state), "null" if request_id is None else q(request_id)))


def stored(render):
    return "select * from public.acs_photoreal_renders where id = %s" % q(render)


def age(render, interval):
    return "update public.acs_photoreal_renders set created_at = now() - interval %s where id = %s;" % (
        q(interval), q(render))


def state_of(render):
    return "(select state from public.acs_photoreal_renders where id = %s)" % q(render)


def main():
    binary = M.bindir()
    owner = M.cluster_owner()
    as_owner = ({} if owner is None else {"user": owner.pw_uid, "group": owner.pw_gid, "extra_groups": []})
    base = None if owner is None else ("/var/tmp" if os.path.isdir("/var/tmp") else "/tmp")
    with tempfile.TemporaryDirectory(prefix="acs-photoreal-", dir=base) as temp:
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
        assert any(p.name == "20261130180000_acs_photoreal_renders.sql" for p in paths)
        for path in paths:
            if not execute(path.read_text(encoding="utf-8"), path.name):
                return 1
        fixtures = "insert into auth.users values %s;" % ",".join("(%s)" % q(x) for x in (OWNER, EDITOR, VIEWER, STRANGER))
        for project in (PROJECT, OTHER):
            fixtures += "insert into public.acs_projects(id,owner_id,name) values (%s,%s,'Synthetic');" % (q(project), q(OWNER))
            fixtures += ("insert into public.acs_project_members(project_id,user_id,role) values (%s,%s,'editor'),(%s,%s,'viewer');"
                         % (q(project), q(EDITOR), q(project), q(VIEWER)))
        if not execute(fixtures, "synthetic fixtures"):
            return 1
        a, b, c, d, e, g, h = R[:7]
        p = q(PROJECT)
        visible = "(select count(*) from public.acs_photoreal_renders where project_id=%s)" % p

        # Who may start one, and with what.
        ins, read, upd = "acs_photoreal_render_insert", "acs_photoreal_render_read", "acs_photoreal_render_update"
        sql = M.as_user(EDITOR, insert(a, PROJECT))
        sql += M.expect("(select created_by=%s and state='RUNNING' and fal_request_id is null and created_at > now() - "
                        "interval '1 minute' from public.acs_photoreal_renders where id=%s)" % (q(EDITOR), q(a)),
                        "an editor starts a render: RUNNING, created by the editor, now")
        sql += M.as_user(OWNER, policy(ins, "polwithcheck", candidate(b, OTHER, OWNER), True, "the owner may start one"))
        sql += M.as_user(VIEWER, policy(ins, "polwithcheck", candidate(b, OTHER, VIEWER), False,
                                        "a viewer cannot start a render"))
        sql += M.as_user(STRANGER, policy(ins, "polwithcheck", candidate(b, OTHER, STRANGER), False,
                                          "a stranger cannot start a render"))
        sql += M.as_user(OWNER, policy(ins, "polwithcheck", candidate(b, OTHER, EDITOR), False,
                                       "a render cannot be written for another account"))
        sql += M.as_user(OWNER, policy(ins, "polwithcheck", candidate(b, OTHER, OWNER, "SUCCEEDED"), False,
                                       "a render cannot start finished"))
        sql += M.as_user(OWNER, policy(ins, "polwithcheck", candidate(b, OTHER, OWNER, request_id="req-0000000009"),
                                       False, "nor with a request id of its own"))
        sql += M.as_user(OWNER, refused(insert(b, OTHER, ",created_at", ",now() - interval '2 days'"),
                                        "a render cannot be back-dated out of the day counts"))
        sql += M.as_user(OWNER, refused(insert(b, OTHER, ",state", ",'SUCCEEDED'"), "the state is not the member’s to write"))
        sql += M.as_user(OWNER, refused(insert(b, OTHER, ",created_by", "," + q(EDITOR)),
                                        "nor the account that started it"))
        sql += M.as_user(OWNER, refused(
            "insert into public.acs_photoreal_renders(id,project_id,model,unit_price_usd,lighting,view_source,capture_path) "
            "values (%s,%s,'fal-ai/nano-banana-2/edit',0.08,'day','approved',%s);" % (q(b), q(OTHER), q(PROJECT + "/x/capture")),
            "the capture path is the render’s own", ("23514",)))
        sql += M.as_user(OWNER, refused(
            "insert into public.acs_photoreal_renders(id,project_id,model,unit_price_usd,lighting,view_source,capture_path) "
            "values (%s,%s,'fal-ai/nano-banana-2/edit',0.08,'dusk','approved',%s);" % (q(b), q(OTHER), q(OTHER + "/" + b + "/capture")),
            "only day, sunset or night", ("23514",)))
        # One at a time per project; other projects are not held.
        sql += M.as_user(OWNER, unique_refused(insert(b, PROJECT), "a second render of the project waits for the first"))
        sql += M.as_user(OWNER, insert(b, OTHER))
        sql += M.expect("%s='RUNNING'" % state_of(b), "another project renders at the same time")
        # Who reads them.
        sql += M.as_user(VIEWER, policy(read, "polqual", stored(a), True, "a viewer sees the project’s renders"))
        sql += M.as_user(STRANGER, policy(read, "polqual", stored(a), False, "a stranger sees none"))
        # The starter follows it; the request id is written once; a finished render stays.
        sql += M.as_user(EDITOR, policy(upd, "polqual", stored(a), True, "the starter updates the render it runs"))
        sql += M.as_user(OWNER, policy(upd, "polqual", stored(a), False, "another member cannot close it"))
        sql += M.as_user(VIEWER, policy(upd, "polqual", stored(a), False, "nor a viewer"))
        sql += M.as_user(EDITOR, "update public.acs_photoreal_renders set fal_request_id='req-0000000001', "
                                 "submitted_at=now() where id=%s;" % q(a))
        sql += M.as_user(EDITOR, refused("update public.acs_photoreal_renders set fal_request_id='req-0000000002' "
                                         "where id=%s;" % q(a), "the request id is written once", ("P0001",)))
        sql += M.as_user(EDITOR, refused("update public.acs_photoreal_renders set submitted_at=now() - interval '1 day' "
                                         "where id=%s;" % q(a), "and the time it was sent", ("P0001",)))
        sql += M.as_user(EDITOR, refused("update public.acs_photoreal_renders set unit_price_usd=0 where id=%s;" % q(a),
                                         "its price cannot be rewritten"))
        sql += M.as_user(EDITOR, refused("update public.acs_photoreal_renders set created_at=now() - interval '3 days' "
                                         "where id=%s;" % q(a), "nor its time"))
        sql += M.as_user(EDITOR, refused("update public.acs_photoreal_renders set state='SUCCEEDED' where id=%s;" % q(a),
                                         "SUCCEEDED needs the stored image", ("23514",)))
        sql += M.as_user(EDITOR, "update public.acs_photoreal_renders set state='SUCCEEDED', result_path=%s, "
                                 "finished_at=now() where id=%s;" % (q(PROJECT + "/" + a + "/render"), q(a)))
        sql += M.as_user(EDITOR, policy(upd, "polqual", stored(a), False, "a finished render is no longer changed"))
        sql += M.as_user(EDITOR, refused("delete from public.acs_photoreal_renders where id=%s;" % q(a),
                                         "nobody deletes a render"))
        # The counts of the limits.
        sql += M.as_user(EDITOR, insert(c, PROJECT))
        sql += M.as_user(EDITOR, "update public.acs_photoreal_renders set state='FAILED', error_code='PHOTOREAL_TIMEOUT', "
                                 "fal_request_id='req-0000000003' where id=%s;" % q(c))
        sql += M.as_user(EDITOR, insert(d, PROJECT))
        sql += M.as_user(EDITOR, "update public.acs_photoreal_renders set state='FAILED', "
                                 "error_code='PHOTOREAL_PROVIDER_KEY' where id=%s;" % q(d))
        sql += M.as_user(OWNER, insert(e, PROJECT))   # the owner’s, running
        sql += M.as_user(EDITOR, M.expect("(public.acs_photoreal_usage()->>'account')::int = 1",
                                          "the editor’s day: one render, the failed ones not counted"))
        sql += M.as_user(OWNER, M.expect("(public.acs_photoreal_usage()->>'account')::int = 2",
                                         "the owner’s day: the other project’s and the running one"))
        spend = "(public.acs_photoreal_usage(%s)->>'spend_usd')::numeric"
        sql += M.as_user(EDITOR, M.expect(spend % "'{}'::uuid[]" + " = 0.32",
                                          "every account’s price, a render fal took and then failed included"))
        sql += M.as_user(EDITOR, M.expect(spend % ("array[%s]::uuid[]" % q(OWNER)) + " = 0.16",
                                          "the exempt account’s renders are not in the shared cap"))
        sql += age(c, "25 hours")
        sql += M.as_user(EDITOR, M.expect(spend % "'{}'::uuid[]" + " = 0.24", "only the last 24 hours count"))
        sql += M.as_user("", M.denied("public.acs_photoreal_usage()", "an anonymous caller has no count"), role="anon")
        # A render no server can still finish no longer holds the project.
        sql += M.as_user(OWNER, M.expect("public.acs_photoreal_release_stale(%s)=0" % p, "a live render is not released"))
        for who, label in ((VIEWER, "viewer"), (STRANGER, "non-member")):
            sql += M.as_user(who, M.denied("public.acs_photoreal_release_stale(%s)" % p, label + " cannot release it"))
        sql += age(e, "16 minutes")
        sql += M.as_user(EDITOR, M.expect("public.acs_photoreal_release_stale(%s)=1" % p,
                                          "an editor releases the owner’s render past 15 minutes"))
        sql += M.expect("(select state='FAILED' and error_code='PHOTOREAL_TIMEOUT' and finished_at is not null "
                        "from public.acs_photoreal_renders where id=%s)" % q(e), "it is failed as timed out")
        sql += M.as_user(OWNER, insert(g, PROJECT))
        sql += M.expect("%s='RUNNING'" % state_of(g), "the next render starts")
        # A revision named must be the project’s.
        sql += M.as_user(OWNER, "update public.acs_photoreal_renders set state='FAILED' where id=%s;" % q(b))
        sql += M.as_user(OWNER, refused(insert(h, OTHER, ",revision_id", ",'plan_missing'"),
                                        "a revision of no project is refused", ("23503",)))
        # The project’s deletion lists the render objects with the designer's files.
        sql += ("insert into storage.objects(id,name,bucket_id) values (gen_random_uuid(),%s,'acs-design-files'),"
                "(gen_random_uuid(),%s,'acs-design-files');" % (q(PROJECT + "/" + a + "/capture"),
                                                                q(PROJECT + "/" + a + "/render")))
        sql += M.expect("(select count(*) from storage.buckets where id='acs-design-files' and 'image/png' = any(allowed_mime_types))=1",
                        "the private bucket takes the PNG capture and render")
        if not execute(sql, "photoreal renders"):
            return 1
        # Deletion is refused while a job runs; only renders here (none of acs_workspace_jobs).
        sql = M.as_user(OWNER, M.expect(
            "(select %s = any(n) and %s = any(n) from (select public.acs_project_delete_prepare(%s) n) s)"
            % (q("acs-design-files:" + PROJECT + "/" + a + "/capture"), q("acs-design-files:" + PROJECT + "/" + a + "/render"), p),
            "deleting the project lists the capture and the render for removal"))
        if not execute(sql, "photoreal project deletion"):
            return 1
        print("ACS photoreal renders: PASS (%d assertions; real PostgreSQL, synthetic users)" % M.count)
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
