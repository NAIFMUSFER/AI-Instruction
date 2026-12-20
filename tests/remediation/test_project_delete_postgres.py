#!/usr/bin/env python3
"""Audit DB-01 on real PostgreSQL: a project and an account can be deleted.

Applies every migration in supabase/migrations to an isolated, socket-less
cluster (the harness of test_plan_rpc_membership_postgres), builds two projects
with revisions, an approval, a handoff, jobs, plan sources and stored objects
(plan files, and the designer's deliverables kept in acs-design-files, audit
DB-02), then deletes them the way the server does:

- the design-files bucket is private and takes a detailed model; its Storage
  policies, read from pg_policy and evaluated as each user (postgres --single
  does not apply row security), let members read, owners and editors write and
  delete under the fixed names, and nobody replace an object;
- only the owner may delete a project, never while a job runs, and never while
  a stored plan file or designer file is left (the server removes files
  through Storage, each from its own bucket);
- the project goes with every row in it;
- an account goes once its owner deleted their projects; its rows in someone
  else's project stay there without its id;
- an account deleted directly (the dashboard) takes its projects with it;
- a member still cannot remove the owner's membership by hand;
- review 2026-11-30 (#16): freeing the files marks the plan-source rows instead
  of deleting them, so a Storage error never leaves stored originals that no
  list shows; the marked rows let the owner delete their objects, and go only
  with the project, once no object is left;
- review 2026-11-30 (#14): a render the account made in someone else's project
  no longer stops its deletion (23503) after its own projects were deleted;
  acs_account_delete_blockers names what would, before anything is deleted,
  and acs_delete_my_account says ACS_ACCOUNT_HAS_DEPENDENCIES, never 23503;
- review 2026-11-30 (#3): freeing the files lists the drawings a design run
  left at the AI provider, as provider-file:<id>, for the server to delete.

Never touches a configured database. Missing PostgreSQL is a FAILURE, never a skip.

    PG_BINDIR=/usr/lib/postgresql/16/bin python tests/remediation/test_project_delete_postgres.py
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
P = M.PROJECT                                   # OWNER's project; EDITOR edits it, VIEWER views it
Q = "77777777-7777-4777-8777-777777777777"      # EDITOR's project; OWNER edits it
R = "88888888-8888-4888-8888-888888888888"      # OWNER's empty second project
JOB = "99999999-9999-4999-8999-999999999999"    # a saved design of P
JOB_Q = "99999999-9999-4999-8999-000000000002"  # a saved design of Q
RENDER = "cccccccc-cccc-4ccc-8ccc-000000000001"  # OWNER's render in Q (#14)
DESIGN = "acs-design-files"
q = M.quote


def refused(expr, message, label):
    """Only the named refusal counts; any other error fails the check."""
    M.count += 1
    return ("do $t$ declare refused boolean := false; begin begin perform %s; exception when others then "
            "if sqlerrm not like %s then raise; end if; refused := true; end; "
            "if not refused then raise exception 'DB-01 REGRESSION: %s'; end if; "
            "raise notice 'PASS %s'; end $t$;" % (expr, q("%" + message + "%"), label, label))


def statement_refused(sql, message, label):
    M.count += 1
    return ("do $t$ declare refused boolean := false; begin begin %s exception when others then "
            "if sqlerrm not like %s then raise; end if; refused := true; end; "
            "if not refused then raise exception 'DB-01 REGRESSION: %s'; end if; "
            "raise notice 'PASS %s'; end $t$;" % (sql, q("%" + message + "%"), label, label))


def source(project, sid, actor, marker):
    return ("insert into public.acs_plan_sources(id,project_id,created_by,name,media_type,byte_size,sha256,page,page_count,"
            "preview_sha256,preview_media_type) values (%s,%s,%s,'plan.png','image/png',10,repeat(%s,64),1,1,repeat(%s,64),'image/png');"
            % (q(sid), q(project), q(actor), q(marker), q(marker)))


def stored(project, sid):
    return ("insert into storage.objects(id,name,bucket_id) values (gen_random_uuid(),%s,'acs-plan-sources'),"
            "(gen_random_uuid(),%s,'acs-plan-sources');" % (q(project + "/" + sid + "/preview"), q(project + "/" + sid + "/original")))


def designed(project, jid):
    """A saved design's deliverables as acs_designer_workspace.mirror stores them."""
    return ("insert into storage.objects(id,name,bucket_id) values (gen_random_uuid(),%s,%s),(gen_random_uuid(),%s,%s);"
            % (q(project + "/" + jid + "/file_model00000001"), q(DESIGN), q(project + "/" + jid + "/manifest.json"), q(DESIGN)))


def policy(cmd, actor, name, allowed, label, bucket=DESIGN):
    """Every permissive storage.objects policy for ``cmd`` (pg_policy letters: r
    select, a insert, w update, d delete; * all), evaluated as ``actor`` on one
    object: postgres --single does not apply row security."""
    M.count += 1
    return ("select set_config('request.jwt.claim.sub',%s,false);\n"
            "do $t$ declare quals text; n int; begin "
            "select string_agg('(' || pg_get_expr(case when polcmd = 'a' then polwithcheck else polqual end, polrelid) || ')',"
            " ' or ') into quals from pg_policy "
            "where polrelid = 'storage.objects'::regclass and polpermissive and polcmd in (%s, '*'); "
            "execute format('select count(*) from (values (%%L::text, %%L::text)) as objects(bucket_id, name) where %%s', "
            "%s, %s, coalesce(quals, 'false')) into n; "
            "if n <> %d then raise exception 'DB-02 REGRESSION: %s'; end if; raise notice 'PASS %s'; end $t$;\n"
            % (q(actor), q(cmd), q(bucket), q(name), 1 if allowed else 0, label, label))


def job(jid, project, actor, state, rid):
    finished = "now()" if state != "RUNNING" else "null"
    return ("insert into public.acs_workspace_jobs(id,project_id,created_by,input_hash,worker_id,state,revision_id,finished_at) "
            "values (%s,%s,%s,repeat('a',64),gen_random_uuid(),%s,%s,%s);"
            % (q(jid), q(project), q(actor), q(state), "null" if rid is None else q(rid), finished))


def rows(table, project, column="project_id"):
    return "(select count(*) from public.%s where %s=%s)" % (table, column, q(project))


def main():
    binary = M.bindir()
    owner = M.cluster_owner()
    as_owner = ({} if owner is None else {"user": owner.pw_uid, "group": owner.pw_gid, "extra_groups": []})
    base = None if owner is None else ("/var/tmp" if os.path.isdir("/var/tmp") else "/tmp")
    with tempfile.TemporaryDirectory(prefix="acs-project-delete-", dir=base) as temp:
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
        fx += "insert into public.acs_projects(id,owner_id,name) values (%s,%s,'P'),(%s,%s,'Q'),(%s,%s,'R');" % (
            q(P), q(OWNER), q(Q), q(EDITOR), q(R), q(OWNER))
        fx += ("insert into public.acs_project_members(project_id,user_id,role) values (%s,%s,'editor'),(%s,%s,'editor'),"
               "(%s,%s,'viewer');" % (q(P), q(EDITOR), q(Q), q(OWNER), q(P), q(VIEWER)))
        if not execute(fx, "synthetic users and projects"):
            return 1
        # History written through the RPCs, by the owner and by an editor of each project.
        sql = M.as_user(OWNER, "select public.acs_save_plan_revision(%s,null,%s);" % (q(P), M.revision("r1", 1, None, "1")))
        sql += M.as_user(EDITOR, "select public.acs_save_plan_revision(%s,'r1',%s);" % (q(P), M.revision("r2", 2, "r1", "2")))
        sql += M.as_user(OWNER, "select public.acs_save_plan_approval(%s,'r2',%s);" % (q(P), M.approval("r2", "2")))
        sql += M.as_user(OWNER, "select public.acs_save_plan_revision(%s,null,%s);" % (q(Q), M.revision("q1", 1, None, "3")))
        sql += M.as_user(OWNER, "select public.acs_save_plan_approval(%s,'q1',%s);" % (q(Q), M.approval("q1", "3")))
        sql += ("insert into public.acs_plan_handoffs(project_id,revision_id,artifact_kind,handoff_json,provenance_hash) "
                "values (%s,'r2','3d','{}',repeat('a',64)),(%s,'q1','dxf','{}',repeat('b',64));" % (q(P), q(Q)))
        sql += job("aaaaaaaa-aaaa-4aaa-8aaa-000000000001", P, EDITOR, "SUCCEEDED", "r2")
        sql += job("aaaaaaaa-aaaa-4aaa-8aaa-000000000002", P, OWNER, "RUNNING", None)
        sql += job("aaaaaaaa-aaaa-4aaa-8aaa-000000000003", Q, OWNER, "SUCCEEDED", "q1")
        sql += source(P, "bbbbbbbb-bbbb-4bbb-8bbb-000000000001", EDITOR, "c")
        sql += source(Q, "bbbbbbbb-bbbb-4bbb-8bbb-000000000002", OWNER, "d")
        sql += stored(P, "bbbbbbbb-bbbb-4bbb-8bbb-000000000001") + stored(Q, "bbbbbbbb-bbbb-4bbb-8bbb-000000000002")
        sql += designed(P, JOB) + designed(Q, JOB_Q)
        # A design run of P whose drawing the provider could not delete when it ended (#3).
        sql += ("update public.acs_workspace_jobs set checkpoint = jsonb_build_object('kind','designer','session_id',"
                "'sesn_0000000001','plan_files',jsonb_build_array('file_left00000001','not a file id')) "
                "where id='aaaaaaaa-aaaa-4aaa-8aaa-000000000001';")
        # #14: OWNER, an editor of Q, made a render there.
        sql += ("insert into public.acs_photoreal_renders(id,project_id,created_by,model,unit_price_usd,lighting,view_source,"
                "capture_path) values (%s,%s,%s,'fal-ai/nano-banana-2/edit',0.08,'day','approved',%s);"
                % (q(RENDER), q(Q), q(OWNER), q(Q + "/" + RENDER + "/capture")))
        if not execute(sql, "project history"):
            return 1

        # Audit DB-02: the bucket that keeps the designer's deliverables, and who may do what in it.
        obj, manifest = P + "/" + JOB + "/file_model00000001", P + "/" + JOB + "/manifest.json"
        sql = M.expect("exists (select 1 from storage.buckets where id=%s and name=%s and public=false "
                       "and file_size_limit >= 41943040 and 'model/gltf-binary' = any(allowed_mime_types))" % (q(DESIGN), q(DESIGN)),
                       "the design-files bucket is private and takes a 40 MB model")
        for actor, allowed, who in ((OWNER, True, "the owner"), (EDITOR, True, "an editor"), (VIEWER, True, "a viewer"),
                                    (STRANGER, False, "a stranger")):
            sql += policy("r", actor, obj, allowed, who + (" reads" if allowed else " cannot read") + " a stored designer file")
        sql += policy("r", VIEWER, Q + "/" + JOB_Q + "/manifest.json", False,
                      "a member of one project cannot read the designs of another")
        # Review 65: the designer's names are stored only by the member who ran
        # the job (EDITOR ran job ...0001 of P, OWNER ran ...0002); any member
        # stored them before, the manifest of another member's design included.
        mine, theirs = P + "/aaaaaaaa-aaaa-4aaa-8aaa-000000000002/", P + "/aaaaaaaa-aaaa-4aaa-8aaa-000000000001/"
        for actor, name, allowed, label in (
                (OWNER, mine + "file_model00000001", True, "the owner stores a deliverable of a job they ran"),
                (EDITOR, theirs + "manifest.json", True, "an editor stores the manifest of a job they ran"),
                (EDITOR, theirs + "file_model00000001", True, "and its deliverables"),
                (OWNER, theirs + "manifest.json", False, "the owner cannot store the manifest of a job an editor ran"),
                (OWNER, theirs + "file_model00000001", False, "nor one of its deliverables"),
                (EDITOR, mine + "manifest.json", False, "an editor cannot store the manifest of a job the owner ran"),
                (OWNER, manifest, False, "nobody stores a designer file for a job that is not in the project"),
                (OWNER, Q + "/aaaaaaaa-aaaa-4aaa-8aaa-000000000002/file_model00000001", False,
                 "the files of a job sit under its own project"),
                (EDITOR, theirs + "capture", True, "the photoreal names stay as they were for an editor"),
                (OWNER, theirs + "video.mp4", True, "and for the owner"),
                (VIEWER, mine + "file_model00000001", False, "a viewer cannot store a designer file"),
                (STRANGER, mine + "file_model00000001", False, "a stranger cannot store a designer file"),
                (OWNER, M.MISSING + "/aaaaaaaa-aaaa-4aaa-8aaa-000000000002/file_model00000001", False,
                 "nobody stores under a project they are not in"),
                (OWNER, mine + "model.glb", False, "a file name is not an object name"),
                (OWNER, mine + "manifest.json.bak", False, "only manifest.json is named so"),
                (OWNER, mine + "sub/file_model00000001", False, "no deeper folders"),
                (OWNER, mine + "../x", False, "no path segments"),
                (OWNER, P + "/file_model00000001", False, "every object sits in the folder of its job")):
            sql += policy("a", actor, name, allowed, label)
        sql += policy("a", OWNER, obj, False, "designer file names are refused in the plan-source bucket",
                      bucket="acs-plan-sources")
        for actor, allowed, who in ((OWNER, True, "the owner"), (EDITOR, True, "an editor"), (VIEWER, False, "a viewer"),
                                    (STRANGER, False, "a stranger")):
            sql += policy("d", actor, obj, allowed, who + (" deletes" if allowed else " cannot delete") + " a stored designer file")
        sql += policy("w", OWNER, obj, False, "nobody replaces a stored designer file (no update policy)")
        if not execute(sql, "design-files bucket and its policies"):
            return 1

        pp = q(P)
        prepare, delete = "public.acs_project_delete_prepare(%s)" % pp, "public.acs_delete_project(%s)" % pp
        sql = ""
        for who, label in ((STRANGER, "a stranger"), (EDITOR, "an editor")):
            sql += M.as_user(who, M.denied(prepare, label + " cannot free the files of the project"))
            sql += M.as_user(who, M.denied(delete, label + " cannot delete the project"))
            sql += M.as_user(who, M.denied("acs_private.acs_project_delete_check(%s)" % pp, label + " cannot run the private check")
                             .replace("sqlstate = '42501' or", "sqlstate = '42501' or sqlstate = '42883' or"))
        sql += M.as_user("", M.denied(delete, "an anonymous caller cannot delete it"), role="anon")
        sql += M.as_user(OWNER, refused(prepare, "ACS_PROJECT_BUSY", "a running job keeps the project"))
        sql += M.as_user(OWNER, refused(delete, "ACS_PROJECT_BUSY", "and its deletion"))
        sql += M.expect(rows("acs_plan_sources", P) + "=1", "a refused deletion removed nothing")
        sql += "update public.acs_workspace_jobs set state='FAILED', finished_at=now() where id='aaaaaaaa-aaaa-4aaa-8aaa-000000000002';"
        plan_object = P + "/bbbbbbbb-bbbb-4bbb-8bbb-000000000001/original"
        sql += policy("d", OWNER, plan_object, False, "a plan file a source row refers to cannot be deleted",
                      bucket="acs-plan-sources")
        sql += M.as_user(OWNER, M.expect("cardinality(%s)=5" % prepare,
                                         "the owner frees the four stored files and the drawing left at the provider"))
        sql += M.as_user(OWNER, M.expect("(%s) @> array[%s,%s,%s,%s,%s]" % (
            prepare, q(plan_object),
            q(P + "/bbbbbbbb-bbbb-4bbb-8bbb-000000000001/preview"), q(DESIGN + ":" + obj), q(DESIGN + ":" + manifest),
            q("provider-file:file_left00000001")),
            "plan files by their name, designer files prefixed with their bucket, provider files by their id"))
        sql += M.expect(rows("acs_plan_sources", P) + "=1 and " + rows("acs_plan_sources", Q) + "=1"
                        " and (select deleting_at is not null from public.acs_plan_sources where project_id=%s)"
                        " and (select deleting_at is null from public.acs_plan_sources where project_id=%s)" % (q(P), q(Q)),
                        "#16 the plan-source rows of this project stay, marked, until their files are gone")
        sql += policy("d", OWNER, plan_object, True, "#16 a marked row lets the owner delete its file",
                      bucket="acs-plan-sources")
        sql += policy("d", OWNER, Q + "/bbbbbbbb-bbbb-4bbb-8bbb-000000000002/original", False,
                      "#16 a row of another project still protects its file", bucket="acs-plan-sources")
        sql += M.as_user(OWNER, refused(delete, "ACS_PROJECT_FILES_REMAIN", "the project stays while a stored file is left"))
        sql += M.expect(rows("acs_plan_sources", P) + "=1", "#16 a Storage error leaves the list of what is still stored")
        sql += M.as_user(OWNER, M.expect("cardinality(%s)=5" % prepare, "#16 and the deletion can be tried again"))
        # The server deletes the objects through the Storage API, each from its own
        # bucket (the stub table stands in): the plan files first here.
        sql += "delete from storage.objects where bucket_id='acs-plan-sources' and name like %s;" % q(P + "/%")
        sql += M.as_user(OWNER, refused(delete, "ACS_PROJECT_FILES_REMAIN", "the project stays while a designer file is left"))
        sql += M.expect(rows("acs_projects", P, "id") + "=1", "a refused deletion keeps the project")
        sql += "delete from storage.objects where bucket_id=%s and name like %s;" % (q(DESIGN), q(P + "/%"))
        sql += M.as_user(OWNER, M.expect("(%s)->>'revisions'='2'" % delete, "the owner deletes the project"))
        checks = " and ".join("%s=0" % rows(t, P) for t in ("acs_project_members", "acs_plan_revisions", "acs_plan_approvals",
                                                              "acs_plan_handoffs", "acs_workspace_jobs", "acs_plan_sources"))
        sql += M.expect(checks + " and %s=0" % rows("acs_projects", P, "id"), "nothing of the project is left")
        sql += M.expect("%s=1 and %s=1" % (rows("acs_plan_revisions", Q), rows("acs_projects", Q, "id")),
                        "the other project is untouched")
        # A member cannot remove the owner's membership by hand.
        sql += statement_refused("delete from public.acs_project_members where project_id=%s and user_id=%s;" % (q(Q), q(EDITOR)),
                                 "owner membership is immutable", "the membership row of the owner stays protected")
        # The account: refused while it owns a project, then deleted.
        sql += M.as_user(OWNER, refused("public.acs_delete_my_account()", "ACS_ACCOUNT_HAS_PROJECTS",
                                        "an account that still owns a project is kept"))
        sql += M.as_user(OWNER, refused("public.acs_account_delete_blockers()", "ACS_ACCOUNT_JOB_RUNNING",
                                        "a live shared render delays self-service deletion before deleting any projects"))
        sql += "update public.acs_photoreal_renders set state='FAILED',finished_at=now() where id=%s;" % q(RENDER)
        sql += M.as_user(OWNER, M.expect("public.acs_account_delete_blockers() = '{}'::text[]",
                                         "#14 its completed render in another project does not hold the account"))
        # Anything that would still hold an account is named before anything is deleted.
        sql += ("create table public.acs_hold_probe(id int, user_id uuid references auth.users(id));"
                "insert into public.acs_hold_probe values (1, %s);" % q(STRANGER))
        sql += M.as_user(STRANGER, M.expect("public.acs_account_delete_blockers() = array['acs_hold_probe']",
                                            "#14 a reference that neither cascades nor goes null is named"))
        sql += M.as_user(STRANGER, refused("public.acs_delete_my_account()", "ACS_ACCOUNT_HAS_DEPENDENCIES",
                                           "#14 and the account says so, never a bare foreign-key error"))
        sql += M.expect("exists (select 1 from auth.users where id=%s)" % q(STRANGER), "#14 that account is kept")
        sql += "drop table public.acs_hold_probe;"
        sql += M.as_user("", M.denied("public.acs_account_delete_blockers()", "an anonymous caller asks nothing"),
                         role="anon")
        sql += M.as_user(OWNER, "select public.acs_project_delete_prepare(%s); select public.acs_delete_project(%s);" % (q(R), q(R)))
        sql += M.as_user(OWNER, M.expect("(public.acs_delete_my_account())->>'deleted'=%s" % q(OWNER), "the owner deletes their account"))
        sql += M.expect("not exists (select 1 from auth.users where id=%s)" % q(OWNER), "the account is gone")
        sql += M.expect("(select created_by is null from public.acs_plan_revisions where project_id=%s)" % q(Q)
                        + " and (select approved_by is null from public.acs_plan_approvals where project_id=%s)" % q(Q)
                        + " and (select created_by is null from public.acs_workspace_jobs where project_id=%s)" % q(Q)
                        + " and (select created_by is null from public.acs_plan_sources where project_id=%s)" % q(Q)
                        + " and (select created_by is null from public.acs_photoreal_renders where id=%s)" % q(RENDER),
                        "its work in the project of another stays, without its id (its render too, #14)")
        sql += M.expect("(select array_agg(user_id::text||':'||role) from public.acs_project_members where project_id=%s)=array[%s]"
                        % (q(Q), q(EDITOR + ":owner")), "and its membership there is gone")
        # The dashboard path: an owner with revisions, an approval, a handoff, a job and a source.
        sql += "delete from auth.users where id=%s;" % q(EDITOR)
        sql += M.expect("not exists (select 1 from public.acs_projects) and not exists (select 1 from public.acs_plan_revisions)",
                        "deleting an account directly takes its projects with it")
        if not execute(sql, "project and account deletion"):
            return 1
        print("ACS project and account deletion: PASS (%d assertions; real PostgreSQL, synthetic users)" % M.count)
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
