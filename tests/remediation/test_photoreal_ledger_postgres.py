#!/usr/bin/env python3
"""The photoreal cost ledger on real PostgreSQL after review round 5 (#4, #18,
#19, #15; 20261130231500_acs_photoreal_ledger.sql).

Applies every migration in supabase/migrations to an isolated socket-less
cluster with the synthetic auth/storage stubs of
test_plan_rpc_membership_postgres, then, as synthetic members:

  #4  a member cannot write the renders table at all (no INSERT/UPDATE/DELETE
      privilege, no write policy left); a render is started by
      acs_photoreal_begin, which sets the model and the price from the
      database's settings, for owners and editors only, and moved by
      acs_photoreal_record, the starter's own row only, along RUNNING ->
      SUCCEEDED | FAILED | UNCERTAIN, with fal's request id written once and
      carried by one render only; an
      account that forges priced rows through those functions counts in the
      spend the cap is checked against for no more than its allowance.
  #18 acs_photoreal_usage() returns the caller's own counts and nothing else;
      the old acs_photoreal_usage(uuid[]) is gone; the spend function and the
      settings are not a member's to call or read; the accounts left out of the
      cap are the settings', never the caller's.
  #19 a start whose answer was lost is UNCERTAIN: counted in the cap, not for
      the account, not holding the project; it settles with fal's answer
      (SUCCEEDED, or FAILED with the request id) or after 30 minutes (FAILED,
      still counted); a RUNNING render past its deadline without a request id
      becomes UNCERTAIN; only a render never sent leaves the cap.
  #15 the project's deletion is refused (ACS_PROJECT_BUSY, an Arabic hint)
      while an image, an album view or a video runs, or a render is uncertain
      within 30 minutes; it proceeds once they are past.

Every refusal is checked by its own SQLSTATE or message, never as "some error".
Never touches a configured database. Missing PostgreSQL is a FAILURE, never a
skip. On the schema before 20261130231500 the first #4 check fails (a member
inserts a priced row of their own).

    PG_BINDIR=/usr/lib/postgresql/16/bin python tests/remediation/test_photoreal_ledger_postgres.py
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
import test_photoreal_postgres as PR  # noqa: E402

OWNER, EDITOR, VIEWER, STRANGER = M.OWNER, M.EDITOR, M.VIEWER, M.STRANGER
ATTACKER = "99999999-9999-4999-8999-999999999999"
PROJECT = M.PROJECT                                     # OWNER's; EDITOR edits, VIEWER views
ATT = "88888888-8888-4888-8888-888888888888"           # ATTACKER's own project
CAPPED = "77777777-7777-4777-8777-777777777777"         # OWNER's, for the cap checks
SPARE = "66666666-6666-4666-8666-666666666667"           # OWNER's, for deletion under an uncertain render
R = ["dddddddd-dddd-4ddd-8ddd-%012d" % n for n in range(1, 60)]
F = ["eeeeeeee-eeee-4eee-8eee-%012d" % n for n in range(1, 40)]
ALBUM = "abababab-abab-4bab-8bab-000000000001"
q = M.quote
IMAGE_MODEL, VIDEO_MODEL = "fal-ai/nano-banana-2/edit", "fal-ai/kling-video/v2.6/pro/image-to-video"


# The calls of 20261130231500, shared with the other photoreal suites.
begin, record, run = PR.begin, PR.record, PR.run


def refusal(expr, code):
    """The begin call answers {"refused": code} and writes nothing."""
    return "(%s)->>'refused' = %s" % (expr, q(code))


def state(render):
    return "(select state from public.acs_photoreal_renders where id = %s)" % q(render)


def age(render, interval):
    return "update public.acs_photoreal_renders set created_at = now() - interval %s where id = %s;" % (
        q(interval), q(render))


def busy(project, label):
    """The owner's deletion of ``project`` is refused as ACS_PROJECT_BUSY with
    the Arabic hint naming a render (prepare and delete alike)."""
    M.count += 1
    checks = ""
    for call in ("public.acs_project_delete_prepare(%s)" % q(project), "public.acs_delete_project(%s)" % q(project)):
        checks += ("m := null; h := null; begin perform %s; exception when others then "
                   "get stacked diagnostics m = message_text, h = pg_exception_hint; end; "
                   "if m is distinct from 'ACS_PROJECT_BUSY' or coalesce(h, '') not like '%%صور واقعية%%' then "
                   "raise exception 'REGRESSION #15: %s (%%, %%)', m, h; end if; " % (call, label))
    return M.as_user(OWNER, "do $t$ declare m text; h text; begin %s raise notice 'PASS %s'; end $t$;" % (checks, label))


def main():
    binary = M.bindir()
    owner = M.cluster_owner()
    as_owner = ({} if owner is None else {"user": owner.pw_uid, "group": owner.pw_gid, "extra_groups": []})
    base = None if owner is None else ("/var/tmp" if os.path.isdir("/var/tmp") else "/tmp")
    with tempfile.TemporaryDirectory(prefix="acs-photoreal-ledger-", dir=base) as temp:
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
        fx = "insert into auth.users values %s;" % ",".join("(%s)" % q(x) for x in (OWNER, EDITOR, VIEWER, STRANGER, ATTACKER))
        for project, who in ((PROJECT, OWNER), (ATT, ATTACKER), (CAPPED, OWNER), (SPARE, OWNER)):
            fx += "insert into public.acs_projects(id,owner_id,name) values (%s,%s,'Synthetic');" % (q(project), q(who))
        fx += ("insert into public.acs_project_members(project_id,user_id,role) values (%s,%s,'editor'),(%s,%s,'viewer');"
               % (q(PROJECT), q(EDITOR), q(PROJECT), q(VIEWER)))
        if not execute(fx, "synthetic fixtures"):
            return 1

        # ── #4: a member writes no row; begin and record do, by their rules ──
        a, b, c, d, e, g = R[:6]
        sql = M.as_user(ATTACKER, PR.refused(
            "insert into public.acs_photoreal_renders(id,project_id,model,unit_price_usd,lighting,view_source,capture_path) "
            "values (%s,%s,%s,5,'day','approved',%s);" % (q(a), q(ATT), q(IMAGE_MODEL), q(ATT + "/" + a + "/capture")),
            "#4 a member cannot insert a render row of their own, at a price of their choice"))
        sql += "insert into public.acs_photoreal_renders(id,project_id,created_by,model,unit_price_usd,lighting,view_source," \
               "capture_path) values (%s,%s,%s,%s,0.08,'day','approved',%s);" % (
                   q(a), q(ATT), q(ATTACKER), q(IMAGE_MODEL), q(ATT + "/" + a + "/capture"))
        sql += M.as_user(ATTACKER, PR.refused(
            "update public.acs_photoreal_renders set state='FAILED', fal_request_id='forged-00000001', error_code='X', "
            "finished_at=now() where id=%s;" % q(a), "#4 nor update its state or request id"))
        sql += M.as_user(ATTACKER, PR.refused("update public.acs_photoreal_renders set unit_price_usd=5 where id=%s;" % q(a),
                                              "#4 nor its price"))
        sql += M.as_user(ATTACKER, PR.refused("delete from public.acs_photoreal_renders where id=%s;" % q(a),
                                              "#4 nor delete one"))
        sql += "delete from public.acs_photoreal_renders where id=%s;" % q(a)
        for column, verb in (("unit_price_usd", "INSERT"), ("state", "UPDATE"), ("fal_request_id", "UPDATE"),
                             ("submitted_at", "UPDATE"), ("result_path", "UPDATE"), ("kind", "INSERT")):
            sql += M.expect("not has_column_privilege('authenticated', 'public.acs_photoreal_renders', %s, %s)"
                            % (q(column), q(verb)), "#4 no %s privilege on %s for members" % (verb, column))
        sql += M.expect("has_table_privilege('authenticated', 'public.acs_photoreal_renders', 'SELECT') and not "
                        "has_table_privilege('anon', 'public.acs_photoreal_renders', 'SELECT')",
                        "#4 members keep the read (the gallery); anonymous callers have none")
        sql += M.expect("not exists (select 1 from pg_policy where polrelid = 'public.acs_photoreal_renders'::regclass "
                        "and polcmd in ('a','w','d','*')) and exists (select 1 from pg_policy where polname = "
                        "'acs_photoreal_render_read' and polcmd = 'r')", "#4 no write policy is left; the read policy is")
        # begin: the database's model and price; owners and editors only.
        sql += M.as_user(EDITOR, M.expect("(%s)->>'created' = 'true'" % begin(PROJECT, b, lighting="sunset"),
                                          "#4 an editor starts a render through acs_photoreal_begin"))
        sql += M.expect("(select model = %s and unit_price_usd = 0.08 and state = 'RUNNING' and created_by = %s and "
                        "lighting = 'sunset' and capture_path = %s and fal_request_id is null "
                        "from public.acs_photoreal_renders where id = %s)" % (
                            q(IMAGE_MODEL), q(EDITOR), q(PROJECT + "/" + b + "/capture"), q(b)),
                        "#4 the model and the price are the database’s, the account the caller’s")
        sql += M.as_user(EDITOR, M.expect("(%s)->>'created' = 'false' and (%s)->'render'->>'id' = %s"
                                          % (begin(PROJECT, b), begin(PROJECT, b), q(b)),
                                          "#4 the same start sent again returns the render unchanged"))
        for who, label in ((VIEWER, "a viewer"), (STRANGER, "a stranger")):
            sql += M.as_user(who, M.denied(begin(PROJECT, c), "#4 %s cannot start a render" % label))
        sql += M.as_user("", M.denied(begin(PROJECT, c), "#4 nor an anonymous caller"), role="anon")
        sql += M.as_user(EDITOR, M.expect(refusal(begin(PROJECT, c), "PHOTOREAL_IN_PROGRESS"),
                                          "#4 one job per project, said before the trigger"))
        # record: the starter's own row, valid moves, request id once.
        sql += M.as_user(EDITOR, M.expect("%s is null" % record(PROJECT, b, "succeeded"),
                                          "#4 SUCCEEDED needs fal’s request id"))
        sql += M.as_user(OWNER, M.expect("%s is null" % record(PROJECT, b, "submitted", "req-owner-0001"),
                                         "#4 another member cannot move the editor’s render"))
        sql += M.as_user(VIEWER, M.denied(record(PROJECT, b, "failed"), "#4 a viewer moves nothing"))
        sql += M.as_user(EDITOR, M.expect("(%s)->>'fal_request_id' = 'req-0000000001'"
                                          % record(PROJECT, b, "submitted", "req-0000000001"),
                                          "#4 the starter records fal’s request id"))
        sql += M.as_user(EDITOR, M.expect("%s is null" % record(PROJECT, b, "submitted", "req-0000000002"),
                                          "#4 written once"))
        sql += M.as_user(EDITOR, M.expect("%s is null" % record(PROJECT, b, "succeeded", "req-0000000002"),
                                          "#4 and not replaced on the way to SUCCEEDED"))
        sql += M.as_user(EDITOR, PR.refused("perform %s;" % record(PROJECT, b, "submitted", "bad id!"),
                                            "#4 a request id is fal’s shape", ("P0001",)))
        sql += M.as_user(EDITOR, M.expect("(%s)->>'result_path' = %s" % (record(PROJECT, b, "succeeded"),
                                                                         q(PROJECT + "/" + b + "/render")),
                                          "#4 SUCCEEDED, with the stored result the database names"))
        sql += M.as_user(EDITOR, M.expect("%s is null" % record(PROJECT, b, "failed"),
                                          "#4 a finished render is no longer moved"))
        sql += M.expect("%s = 'SUCCEEDED'" % state(b), "#4 it stays SUCCEEDED")
        # A video: from the finished still, priced by its seconds.
        sql += M.as_user(EDITOR, M.expect("(%s)->'render'->>'unit_price_usd' = '0.3500'"
                                          % begin(PROJECT, d, "video", duration=5, source_render=b),
                                          "#4 a 5 s video is priced by the database: 5 x 0.07"))
        sql += M.expect("(select model = %s and lighting = 'sunset' and capture_path is null from "
                        "public.acs_photoreal_renders where id = %s)" % (q(VIDEO_MODEL), q(d)),
                        "#4 with the video model and its still’s time of day")
        sql += M.as_user(EDITOR, M.expect("%s is null" % record(PROJECT, d, "submitted", "req-0000000001"),
                                          "#4 a request id another render carries is refused: one fal request, one render"))
        sql += M.expect("(select fal_request_id is null from public.acs_photoreal_renders where id = %s)" % q(d),
                        "#4 so a real id cannot be copied onto a forged album’s first view")
        sql += M.as_user(EDITOR, run(record(PROJECT, d, "failed", code="PHOTOREAL_REFUSED")))
        sql += M.as_user(EDITOR, M.expect(refusal(begin(PROJECT, e, "video", duration=5, source_render=d),
                                                  "PHOTOREAL_SOURCE_INVALID"), "#4 a video starts from a finished still only"))
        if not execute(sql, "#4 writes"):
            return 1

        # ── #4/#18: the spend the cap is checked against, and who sees it ────
        cap = dict(images=5, albums=2, videos=2)
        sql = ""
        for n in range(20):                                    # forged by the attacker, with its own token
            sql += M.as_user(ATTACKER, run(begin(ATT, F[n])))
            sql += M.as_user(ATTACKER, run(record(ATT, F[n], "submitted", "forged-%08d" % n)))
            sql += M.as_user(ATTACKER, run(record(ATT, F[n], "failed")))
        sql += M.expect("(select count(*) = 20 and sum(unit_price_usd) = 1.60 from public.acs_photoreal_renders "
                        "where created_by = %s and state = 'FAILED' and fal_request_id is not null)" % q(ATTACKER),
                        "the attacker forged 20 counted renders at the real price, 1.60")
        sql += M.as_user(OWNER, M.expect(refusal(begin(CAPPED, g, limit=5, cap=1.0), "PHOTOREAL_DAILY_CAP_REACHED"),
                                         "unbounded, they would close a 1.00 cap for everyone"))
        sql += M.as_user(OWNER, M.expect("(%s)->>'created' = 'true'" % begin(CAPPED, g, limit=5, cap=1.0, **cap),
                                         "#4 each account counted for at most its allowance (the attacker 5 x 0.08, "
                                         "the editor 0.08; its video never sent): 0.48 + 0.08 fits"))
        sql += M.as_user(OWNER, run(record(CAPPED, g, "failed")))
        sql += M.as_user(OWNER, M.expect(refusal(begin(CAPPED, R[6], limit=5, cap=0.5, **cap), "PHOTOREAL_DAILY_CAP_REACHED"),
                                         "#4 and the cap still holds: 0.48 + 0.08 > 0.50"))
        # #18: the settings' exempt accounts, never the caller's.
        sql += "update acs_private.acs_photoreal_settings set exempt_accounts = array[%s]::uuid[];" % q(ATTACKER)
        sql += M.as_user(OWNER, M.expect("(%s)->>'created' = 'true'" % begin(CAPPED, R[6], limit=5, cap=0.5, **cap),
                                         "#18 the accounts the cap leaves out are the database’s own list"))
        sql += M.as_user(OWNER, run(record(CAPPED, R[6], "failed")))
        sql += "update acs_private.acs_photoreal_settings set exempt_accounts = '{}';"
        sql += M.as_user(EDITOR, M.expect("(select array_agg(k order by k) = array['account','albums','videos'] "
                                          "from jsonb_object_keys(public.acs_photoreal_usage()) k)",
                                          "#18 acs_photoreal_usage() returns the caller’s own counts, nothing else"))
        sql += M.as_user(EDITOR, M.expect("public.acs_photoreal_usage() = '{\"account\": 1, \"albums\": 0, \"videos\": 0}'",
                                          "#18 the editor’s day: one image (its failed video not counted)"))
        sql += M.as_user(STRANGER, M.expect("public.acs_photoreal_usage() = '{\"account\": 0, \"albums\": 0, \"videos\": 0}'",
                                            "#18 a stranger learns nothing of anyone else"))
        sql += M.as_user(STRANGER, PR.refused("perform public.acs_photoreal_usage(array[%s]::uuid[]);" % q(ATTACKER),
                                              "#18 the old acs_photoreal_usage(uuid[]) is gone", ("42883",)))
        sql += M.as_user(STRANGER, PR.refused("perform acs_private.acs_photoreal_spend(5, 2, 2);",
                                              "#18 the platform’s spend is not a member’s to call"))
        sql += M.as_user(EDITOR, PR.refused("perform acs_private.acs_photoreal_spend(null, null, null);",
                                            "#18 not even a member of a project"))
        sql += M.as_user(STRANGER, PR.refused("perform acs_private.acs_photoreal_own(%s::uuid, 'image');" % q(ATTACKER),
                                              "#18 nor another account’s counts"))
        sql += M.as_user("", M.denied(record(PROJECT, b, "failed"), "#4 an anonymous caller moves nothing"), role="anon")
        sql += M.as_user(STRANGER, PR.refused("perform (select exempt_accounts from acs_private.acs_photoreal_settings);",
                                              "#18 nor the settings to read"))
        sql += M.as_user("", M.denied("public.acs_photoreal_usage()", "#18 an anonymous caller has no count"), role="anon")
        sql += M.expect("(select image_model = %s and image_price_usd = 0.08 and video_model = %s and "
                        "video_usd_per_second = 0.07 from acs_private.acs_photoreal_settings)" % (q(IMAGE_MODEL), q(VIDEO_MODEL)),
                        "the settings hold the server’s models and prices")
        if not execute(sql, "#4/#18 spend"):
            return 1

        # ── #19: UNCERTAIN ───────────────────────────────────────────────────
        h, i, j, k = R[10:14]
        sql = M.as_user(EDITOR, run(begin(PROJECT, h)))
        sql += M.as_user(EDITOR, M.expect("(%s)->>'state' = 'UNCERTAIN'" % record(PROJECT, h, "uncertain",
                                                                             code="PHOTOREAL_TIMEOUT"),
                                          "#19 a lost answer is recorded UNCERTAIN"))
        sql += M.expect("(select fal_request_id is null and submitted_at is not null and finished_at is not null and "
                        "error_code = 'PHOTOREAL_TIMEOUT' from public.acs_photoreal_renders where id = %s)" % q(h),
                        "#19 sent, no request id")
        sql += M.as_user(EDITOR, M.expect("(public.acs_photoreal_usage()->>'account')::int = 1",
                                          "#19 not counted for the account"))
        sql += M.as_user(EDITOR, M.expect("(%s)->>'created' = 'true'" % begin(PROJECT, i),
                                          "#19 and it does not hold the project"))
        sql += M.as_user(EDITOR, run(record(PROJECT, i, "failed")))
        sql += M.expect("(select state = 'FAILED' and submitted_at is null from public.acs_photoreal_renders where id = %s)"
                        % q(i), "#19 a render never sent fails with no time sent")
        # The cap: a project of the owner's with nothing else in it today but h (EDITOR, 0.08) and the rest.
        sql += M.as_user(OWNER, M.expect(refusal(begin(CAPPED, R[14], limit=5, cap=0.6, **cap),
                                                 "PHOTOREAL_DAILY_CAP_REACHED"),
                                         "#19 the uncertain render is in the cap (0.48 + 0.08 + 0.08 > 0.60)"))
        sql += "update public.acs_photoreal_renders set created_at = now() - interval '25 hours' where id = %s;" % q(h)
        sql += M.as_user(OWNER, M.expect("(%s)->>'created' = 'true'" % begin(CAPPED, R[14], limit=5, cap=0.6, **cap),
                                         "#19 until its 24 hours are over"))
        sql += M.as_user(OWNER, run(record(CAPPED, R[14], "failed")))
        sql += "update public.acs_photoreal_renders set created_at = now() where id = %s;" % q(h)
        sql += M.as_user(EDITOR, M.expect("%s is null" % record(PROJECT, h, "failed"),
                                          "#19 an uncertain render settles only with fal’s answer or its time"))
        sql += M.expect("%s = 'UNCERTAIN'" % state(h), "#19 it stays UNCERTAIN")
        sql += M.as_user(EDITOR, M.expect("%s is null" % record(PROJECT, h, "uncertain"), "#19 and is uncertain once"))
        sql += M.as_user(EDITOR, run(record(PROJECT, h, "submitted", "req-0000000019")))
        sql += M.as_user(EDITOR, M.expect("(%s)->>'state' = 'SUCCEEDED'" % record(PROJECT, h, "succeeded"),
                                          "#19 its request id known after all: settled by fal’s answer"))
        # Deadlines: release_stale.
        sql += M.as_user(EDITOR, run(begin(PROJECT, j)))
        sql += age(j, "16 minutes")
        sql += M.as_user(EDITOR, M.expect("public.acs_photoreal_release_stale(%s) = 1" % q(PROJECT),
                                          "#19 a RUNNING render past its deadline is released"))
        sql += M.expect("%s = 'UNCERTAIN'" % state(j), "#19 without a request id: UNCERTAIN (it may have been sent)")
        sql += M.as_user(EDITOR, run(begin(PROJECT, k)))
        sql += M.as_user(EDITOR, run(record(PROJECT, k, "submitted", "req-0000000020")))
        sql += age(k, "16 minutes")
        sql += M.as_user(EDITOR, M.expect("public.acs_photoreal_release_stale(%s) = 1" % q(PROJECT),
                                          "#19 the next one past its deadline too"))
        sql += M.expect("%s = 'FAILED'" % state(k), "#19 with a request id: FAILED as timed out, counted")
        sql += age(j, "31 minutes")
        sql += M.as_user(OWNER, M.expect("public.acs_photoreal_release_stale(%s) = 0" % q(PROJECT),
                                         "#19 no RUNNING render left to release"))
        sql += M.expect("%s = 'FAILED'" % state(j), "#19 an uncertain render settles after 30 minutes")
        sql += M.expect("(select submitted_at is not null and fal_request_id is null from public.acs_photoreal_renders "
                        "where id = %s)" % q(j), "#19 settled as sent: it stays in the cap")
        sql += M.as_user(STRANGER, M.denied("public.acs_photoreal_release_stale(%s)" % q(PROJECT),
                                            "a stranger releases nothing"))
        if not execute(sql, "#19 uncertain"):
            return 1

        # ── #15: no deletion under a running render ──────────────────────────
        m, n, o, s, t = R[20:25]
        sql = M.as_user(EDITOR, run(begin(PROJECT, m)))
        sql += busy(PROJECT, "#15 an image running keeps the project")
        sql += M.expect("(select count(*) from public.acs_projects where id = %s) = 1" % q(PROJECT), "#15 nothing deleted")
        sql += M.as_user(EDITOR, run(record(PROJECT, m, "failed")))
        sql += M.as_user(EDITOR, run(begin(PROJECT, n, "album_item", album=ALBUM, index=0, view="front")))
        sql += M.as_user(EDITOR, run(begin(PROJECT, o, "album_item", album=ALBUM, index=1, view="rear")))
        sql += M.as_user(EDITOR, run(record(PROJECT, n, "submitted", "req-0000000030")))
        sql += M.as_user(EDITOR, run(record(PROJECT, n, "succeeded")))
        sql += busy(PROJECT, "#15 an album’s view running keeps it")
        sql += age(o, "20 minutes")
        sql += busy(PROJECT, "#15 an album’s view waits 25 minutes")
        sql += M.as_user(EDITOR, run(record(PROJECT, o, "failed")))
        sql += M.as_user(EDITOR, run(begin(PROJECT, s, "video", duration=10, source_render=n)))
        sql += busy(PROJECT, "#15 a video running keeps it")
        sql += age(s, "16 minutes")
        sql += M.as_user(OWNER, M.expect("cardinality(public.acs_project_delete_prepare(%s)) = 0" % q(PROJECT),
                                         "#15 a render past its deadline no longer keeps it"))
        sql += M.as_user(OWNER, run(begin(SPARE, t)))
        sql += M.as_user(OWNER, run(record(SPARE, t, "uncertain")))
        sql += busy(SPARE, "#15 an uncertain render keeps it for 30 minutes")
        sql += age(t, "31 minutes")
        sql += M.as_user(OWNER, M.expect("(public.acs_delete_project(%s))->>'deleted' = %s" % (q(SPARE), q(SPARE)),
                                         "#15 then the project is deleted"))
        sql += M.expect("not exists (select 1 from public.acs_photoreal_renders where project_id = %s)" % q(SPARE),
                        "#15 with its renders")
        sql += M.as_user(EDITOR, M.denied("public.acs_project_delete_prepare(%s)" % q(PROJECT),
                                          "#15 an editor still cannot delete the project"))
        if not execute(sql, "#15 deletion"):
            return 1
        print("ACS photoreal ledger: PASS (%d assertions; real PostgreSQL, synthetic users)" % M.count)
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
