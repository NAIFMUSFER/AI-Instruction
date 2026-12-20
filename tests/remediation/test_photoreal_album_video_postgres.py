#!/usr/bin/env python3
"""«ألبوم صور واقعية» and «جولة فيديو» on real PostgreSQL (owner 2026-11-30, acs_photoreal).

Applies every migration in supabase/migrations, including
20261130210000_acs_photoreal_album_video.sql, 20261130231500_acs_photoreal_ledger.sql
and 20261220130000_acs_photoreal_claim_view.sql, to an isolated socket-less cluster
with the synthetic auth/storage stubs of test_plan_rpc_membership_postgres,
then starts albums and videos as synthetic members through
acs_photoreal_begin and moves them through acs_photoreal_record: an album’s six
views run together as one job while nothing else runs in the project (the same
refusal name as the old unique index); a later view joins only the album its
own member opened, as it was opened (its time of day and view source), within
10 minutes; the kind, album and video columns hold together (checks), a video’s
stills are finished renders of the same project (foreign keys and begin) and
its file is <project>/<render>/video.mp4, priced by its seconds;
acs_photoreal_usage counts images, albums (once, unless every view failed) and
videos per account, and the platform’s spend every kind’s price for the day’s
cap; acs_photoreal_release_stale waits 25 minutes for an album and 15 for the
rest; the private bucket takes video/mp4 and the video name; the project’s
deletion waits for a running or uncertain render, lists the MP4 and removes the
rows. Never touches a configured database. Missing PostgreSQL is a FAILURE,
never a skip.

Privileges, constraints, foreign keys, indexes and triggers are enforced for
real; a constraint or trigger is checked by a write of the table’s owner (the
role the functions run as), since members write no row.

    PG_BINDIR=/usr/lib/postgresql/16/bin python tests/remediation/test_photoreal_album_video_postgres.py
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
import test_photoreal_postgres as P  # noqa: E402

OWNER, EDITOR, VIEWER, STRANGER = M.OWNER, M.EDITOR, M.VIEWER, M.STRANGER
PROJECT, OTHER = M.PROJECT, P.OTHER
R = ["cccccccc-cccc-4ccc-8ccc-%012d" % n for n in range(1, 40)]
ALBUM, ALBUM2, ALBUM3 = ("dddddddd-dddd-4ddd-8ddd-%012d" % n for n in (1, 2, 3))
VIEWS = ("front", "rear", "pool", "aerial", "living", "entrance")
q = M.quote


def view_row(render, project, album, index, lighting="day", source="approved", view=None):
    """An album view as the table’s owner writes it (constraint checks)."""
    return ("insert into public.acs_photoreal_renders(id,project_id,created_by,model,unit_price_usd,lighting,view_source,"
            "capture_path,kind,album_id,album_index,view_name) values (%s,%s,%s,'fal-ai/nano-banana-2/edit',0.08,%s,%s,"
            "%s,'album_item',%s,%s,%s);" % (q(render), q(project), q(EDITOR), q(lighting), q(source),
                                            q(project + "/" + render + "/capture"), q(album), index,
                                            q(view or VIEWS[index])))


def video_row(render, project, source_render, duration=5, end=None, price="0.35", extra_columns="", extra_values=""):
    """A video as the table’s owner writes it (constraint checks)."""
    return ("insert into public.acs_photoreal_renders(id,project_id,created_by,model,unit_price_usd,lighting,view_source,"
            "kind,duration_s,source_render_id%s%s) values (%s,%s,%s,'fal-ai/kling-video/v2.6/pro/image-to-video',%s,'day',"
            "'approved','video',%s,%s%s%s);" % (",end_render_id" if end else "", extra_columns, q(render), q(project),
                                                q(EDITOR), price, duration, q(source_render),
                                                "," + q(end) if end else "", extra_values))


def open_view(render, project, album, index, lighting="day", source="approved", view=None):
    """An album view started through acs_photoreal_begin."""
    return P.begin(project, render, "album_item", lighting=lighting, source=source, album=album, index=index,
                   view=view or VIEWS[index])


def clip(render, project, source_render, duration=5, end=None):
    """A video started through acs_photoreal_begin."""
    extra = {"duration": duration, "source_render": source_render}
    if end:
        extra["end"] = end
    return P.begin(project, render, "video", lighting=None, source=None, **extra)


def finish(render, project, request="req-0000000100"):
    return P.run(P.record(project, render, "submitted", request + render[-4:])) + P.run(P.record(project, render, "succeeded"))


def fail_row(render, project, sent=True):
    out = P.run(P.record(project, render, "submitted", "req-0000000200" + render[-4:])) if sent else ""
    return out + P.run(P.record(project, render, "failed", code="PHOTOREAL_FAILED"))


def object_policy(actor, name, label, expected):
    """The bucket’s insert policy admits (``expected``) an object of this name
    for ``actor``: its WITH CHECK, read back from pg_policy and evaluated with
    that caller’s claim (the storage stub’s schema is the cluster owner’s)."""
    M.count += 1
    claim = "select set_config('request.jwt.claim.sub',%s,false);" % q(actor)
    row = "select 'acs-design-files'::text bucket_id, %s::text name" % q(name)
    return claim + ("do $t$ declare expr text; ok boolean; begin "
            "select pg_get_expr(polwithcheck, polrelid) into strict expr from pg_policy "
            "where polname = 'acs_design_file_objects_insert'; "
            "execute format('select coalesce((%%s), false) from (%s) objects', expr) into ok; "
            "if ok is distinct from %s then raise exception 'SECURITY_REGRESSION: %s'; end if; "
            "raise notice 'PASS %s'; end $t$;" % (row.replace("'", "''"), "true" if expected else "false", label, label))


def age(render, interval):
    return P.age(render, interval)


def claim_checks():
    """Only the creator may claim a later album view, once and before dispatch.

    Roll back these synthetic jobs so the daily spend and deletion fixtures
    below start with their original rows and no prior dispatches.
    """
    def claim(render, project=PROJECT):
        return "public.acs_photoreal_claim_view(p_project => %s::uuid, p_render => %s::uuid)" % (
            q(project), q(render))

    lead, first, second, sent, timed, closed, image, owner_lead, owner_view = R[29:38]
    sql = "begin;"
    sql += M.as_user(OWNER, P.started(P.begin(OTHER, image), "a standalone image starts"))
    sql += M.as_user(OWNER, M.expect(claim(image, OTHER) + " is false", "a single image cannot be claimed"))
    sql += M.as_user(OWNER, fail_row(image, OTHER, sent=False))
    for index, render in enumerate((lead, first, second, sent, timed, closed)):
        sql += M.as_user(EDITOR, P.run(open_view(render, PROJECT, ALBUM, index)))
    sql += M.expect("(select count(*)=6 and count(album_dispatch_at)=0 from public.acs_photoreal_renders "
                    "where album_id=%s and state='RUNNING')" % q(ALBUM), "all six views begin unclaimed")
    sql += M.as_user("", M.denied(claim(first), "anonymous access to claim RPC denied"), role="anon")
    sql += M.as_user("", M.denied(claim(first), "a missing user claim is denied"))
    sql += M.as_user(STRANGER, M.denied(claim(first), "a nonmember cannot claim a pending view"))
    sql += M.as_user(VIEWER, M.denied(claim(first), "a read-only member cannot dispatch a view"))
    sql += M.as_user(OWNER, M.expect(claim(first) + " is false", "an owner cannot claim an editor’s view"))
    sql += M.as_user(EDITOR, M.expect(claim(first, OTHER) + " is false", "a view is scoped to its own project"))
    sql += M.as_user(EDITOR, M.expect(claim(lead) + " is false", "the album lead has a separate dispatch path"))
    sql += M.as_user(EDITOR, M.expect(claim(first) + " is true", "the creator claims the first follow-up"))
    sql += M.expect("(select album_dispatch_at is not null and state='RUNNING' and fal_request_id is null "
                    "and submitted_at is null from public.acs_photoreal_renders where id=%s)" % q(first),
                    "dispatch is durable without pretending a provider accepted the request")
    sql += M.as_user(EDITOR, P.refused("update public.acs_photoreal_renders set album_dispatch_at=null where id=%s;"
                                       % q(first), "members cannot reset a dispatch directly"))
    sql += M.as_user(EDITOR, M.expect(claim(first) + " is false", "retry before provider response is not reclaimed"))
    sql += M.as_user(EDITOR, M.expect(claim(second) + " is true", "a sibling view has an independent claim"))
    # Check each dispatch guard separately. A normal submitted event writes both markers.
    sql += "update public.acs_photoreal_renders set fal_request_id='req-12345678' where id=%s;" % q(sent)
    sql += "update public.acs_photoreal_renders set submitted_at=now() where id=%s;" % q(timed)
    sql += M.as_user(EDITOR, M.expect(claim(sent) + " is false", "a provider request ID already exists"))
    sql += M.as_user(EDITOR, M.expect(claim(timed) + " is false", "a submission time already exists"))
    sql += M.as_user(EDITOR, fail_row(closed, PROJECT, sent=False))
    sql += M.as_user(EDITOR, M.expect(claim(closed) + " is false", "a failed unsent view is terminal"))
    sql += M.as_user(EDITOR, finish(first, PROJECT))
    sql += M.as_user(EDITOR, M.expect(claim(first) + " is false", "a completed view stays closed"))
    sql += M.expect("(select count(album_dispatch_at)=2 from public.acs_photoreal_renders where album_id=%s)"
                    % q(ALBUM), "rejected claims did not mark other views")
    sql += M.as_user(OWNER, P.run(open_view(owner_lead, OTHER, ALBUM2, 0)))
    sql += M.as_user(OWNER, P.run(open_view(owner_view, OTHER, ALBUM2, 1)))
    sql += M.as_user(EDITOR, M.expect(claim(owner_view, OTHER) + " is false", "an editor cannot claim the owner’s view"))
    sql += M.as_user(OWNER, M.expect(claim(owner_view, OTHER) + " is true", "an owner can claim their own view"))
    return sql + "rollback;"


def main():
    binary = M.bindir()
    owner = M.cluster_owner()
    as_owner = ({} if owner is None else {"user": owner.pw_uid, "group": owner.pw_gid, "extra_groups": []})
    base = None if owner is None else ("/var/tmp" if os.path.isdir("/var/tmp") else "/tmp")
    with tempfile.TemporaryDirectory(prefix="acs-photoreal-av-", dir=base) as temp:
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
        names = [p.name for p in paths]
        assert "20261130210000_acs_photoreal_album_video.sql" in names
        assert names.index("20261130210000_acs_photoreal_album_video.sql") > names.index(
            "20261130180000_acs_photoreal_renders.sql"), "applied after the renders table"
        assert names.index("20261220130000_acs_photoreal_claim_view.sql") > names.index(
            "20261130231500_acs_photoreal_ledger.sql"), "claim after the photoreal ledger"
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
        if not execute(claim_checks(), "photoreal album dispatch claims"):
            return 1
        v = R[:6]                      # the album’s six views
        img, img2, vid, vid2, vid3 = R[6:11]
        refused, started, answered, run = P.refused, P.started, P.answered, P.run
        sql = ""

        # ── an album is one job ─────────────────────────────────────────────
        sql += M.as_user(EDITOR, started(open_view(v[0], PROJECT, ALBUM, 0, lighting="sunset"), "an editor opens an album"))
        sql += M.expect("(select kind='album_item' and album_index=0 and view_name='front' and state='RUNNING' "
                        "and lighting='sunset' from public.acs_photoreal_renders where id=%s)" % q(v[0]),
                        "its first view runs, at sunset")
        for index in (1, 2):
            sql += M.as_user(EDITOR, run(open_view(v[index], PROJECT, ALBUM, index, lighting="sunset")))
        sql += M.expect("(select count(*)=3 from public.acs_photoreal_renders where album_id=%s and state='RUNNING')"
                        % q(ALBUM), "its later views run beside it: one job")
        sql += M.as_user(EDITOR, answered(P.begin(PROJECT, img), "PHOTOREAL_IN_PROGRESS", "a single image waits for the album"))
        sql += M.as_user(OWNER, answered(open_view(R[20], PROJECT, ALBUM2, 0), "PHOTOREAL_IN_PROGRESS", "so does another album"))
        sql += P.unique_refused(video_row(vid, PROJECT, v[0]), "and a video (the same refusal name, under any writer)")
        sql += M.as_user(OWNER, started(P.begin(OTHER, R[21]), "another project is not held by the album"))
        sql += M.as_user(OWNER, run(P.record(OTHER, R[21], "failed")))
        # Who may join it, and how.
        sql += M.as_user(OWNER, answered(open_view(v[3], PROJECT, ALBUM, 3), "PHOTOREAL_INVALID",
                                         "another member cannot add to it"))
        sql += M.as_user(EDITOR, answered(open_view(v[3], OTHER, ALBUM, 3), "PHOTOREAL_INVALID", "nor in another project"))
        sql += M.as_user(EDITOR, answered(open_view(v[3], PROJECT, ALBUM3, 3), "PHOTOREAL_INVALID",
                                          "a later view needs its album’s first"))
        sql += M.as_user(VIEWER, M.denied(open_view(R[22], PROJECT, ALBUM3, 0), "a viewer cannot open an album"))
        sql += M.as_user(EDITOR, answered(open_view(R[23], PROJECT, ALBUM, 1), "PHOTOREAL_INVALID",
                                          "one view per place in the album"))
        sql += refused(view_row(R[23], PROJECT, ALBUM, 1, lighting="sunset"), "and its unique index", ("23505",))
        sql += M.as_user(EDITOR, answered(open_view(R[23], PROJECT, ALBUM, 6, view="front"), "PHOTOREAL_INVALID",
                                          "six views at most"))
        sql += refused(view_row(R[23], PROJECT, ALBUM, 6, lighting="sunset", view="front"), "and its check", ("23514",))
        sql += M.as_user(EDITOR, answered(open_view(R[23], PROJECT, ALBUM, 3, view="roof"), "PHOTOREAL_INVALID",
                                          "only the six named views"))
        sql += refused(view_row(R[23], PROJECT, ALBUM, 3, lighting="sunset", view="roof"), "and its check", ("23514",))
        sql += M.as_user(EDITOR, answered(P.begin(OTHER, R[23], "album_item"), "PHOTOREAL_INVALID",
                                          "an album view has its album"))
        sql += refused(
            "insert into public.acs_photoreal_renders(id,project_id,created_by,model,unit_price_usd,lighting,view_source,"
            "capture_path,kind) values (%s,%s,%s,'fal-ai/nano-banana-2/edit',0.08,'day','approved',%s,'album_item');"
            % (q(R[23]), q(OTHER), q(EDITOR), q(OTHER + "/" + R[23] + "/capture")), "and its check", ("23514",))
        sql += M.as_user(EDITOR, answered(P.begin(PROJECT, R[23], album=ALBUM, index=3, view="aerial"), "PHOTOREAL_INVALID",
                                          "an image belongs to no album"))
        sql += refused(
            "insert into public.acs_photoreal_renders(id,project_id,created_by,model,unit_price_usd,lighting,view_source,"
            "capture_path,album_id,album_index,view_name) values (%s,%s,%s,'fal-ai/nano-banana-2/edit',0.08,'day','approved',"
            "%s,%s,3,'aerial');" % (q(R[23]), q(PROJECT), q(EDITOR), q(PROJECT + "/" + R[23] + "/capture"), q(ALBUM)),
            "and its check", ("23514",))
        sql += M.as_user(EDITOR, answered(P.begin(OTHER, R[23], "panorama"), "PHOTOREAL_INVALID", "three kinds only"))
        sql += refused(
            "insert into public.acs_photoreal_renders(id,project_id,created_by,model,unit_price_usd,lighting,view_source,"
            "capture_path,kind) values (%s,%s,%s,'fal-ai/nano-banana-2/edit',0.08,'day','approved',%s,'panorama');"
            % (q(R[23]), q(OTHER), q(EDITOR), q(OTHER + "/" + R[23] + "/capture")), "and its check", ("23514",))
        sql += M.as_user(EDITOR, refused("update public.acs_photoreal_renders set album_index=4 where id=%s;" % q(v[1]),
                                         "a view’s place is not the member’s to write"))
        sql += M.as_user(EDITOR, refused("update public.acs_photoreal_renders set kind='image' where id=%s;" % q(v[1]),
                                         "nor its kind"))
        sql += age(v[0], "11 minutes")
        sql += M.as_user(EDITOR, answered(open_view(v[3], PROJECT, ALBUM, 3), "PHOTOREAL_ALBUM_CLOSED",
                                          "no view joins an album after 10 minutes"))
        sql += "update public.acs_photoreal_renders set created_at=now() where id=%s;" % q(v[0])
        sql += M.as_user(EDITOR, started(open_view(v[3], PROJECT, ALBUM, 3, lighting="night", source="designer"),
                                         "its member adds a later view"))
        sql += M.expect("(select lighting='sunset' and view_source='approved' from public.acs_photoreal_renders "
                        "where id=%s)" % q(v[3]), "with the album’s time of day and view source, whatever is asked")
        for index in (4, 5):
            sql += M.as_user(EDITOR, run(open_view(v[index], PROJECT, ALBUM, index, lighting="sunset")))
        # Partial failure: four views finish, two fail; the album counts once.
        for index in (0, 1, 2, 4):
            sql += M.as_user(EDITOR, finish(v[index], PROJECT))
        sql += M.as_user(EDITOR, fail_row(v[3], PROJECT))
        sql += M.as_user(EDITOR, fail_row(v[5], PROJECT, sent=False))
        sql += refused("update public.acs_photoreal_renders set result_path=%s where id=%s;"
                       % (q(PROJECT + "/" + v[0] + "/video.mp4"), q(v[0])),
                       "a view’s file is its render, never a video", ("23514",))
        sql += M.expect("(select result_path=%s from public.acs_photoreal_renders where id=%s)"
                        % (q(PROJECT + "/" + v[0] + "/render"), q(v[0])), "as the database names it")

        # ── a video starts from finished stills of the project ──────────────
        sql += M.as_user(EDITOR, answered(clip(vid, PROJECT, v[3]), "PHOTOREAL_SOURCE_INVALID", "not from a failed one"))
        sql += M.as_user(EDITOR, answered(clip(vid, PROJECT, v[0], end=v[5]), "PHOTOREAL_SOURCE_INVALID",
                                          "nor ending on a failed one"))
        sql += M.as_user(VIEWER, M.denied(clip(vid, PROJECT, v[0]), "a viewer cannot start a video"))
        sql += M.as_user(EDITOR, answered(clip(vid, OTHER, v[0]), "PHOTOREAL_SOURCE_INVALID",
                                          "nor from another project’s still"))
        sql += refused(video_row(vid, OTHER, v[0]), "and its foreign key", ("23503",))
        sql += M.as_user(EDITOR, answered(clip(vid, PROJECT, v[0], duration=7), "PHOTOREAL_INVALID", "5 or 10 seconds"))
        sql += refused(video_row(vid, PROJECT, v[0], duration=7, price="0.49"), "and its check", ("23514",))
        sql += M.as_user(EDITOR, answered(clip(vid, PROJECT, v[0], end=v[0]), "PHOTOREAL_INVALID",
                                          "it ends elsewhere than it starts"))
        sql += refused(video_row(vid, PROJECT, v[0], end=v[0]), "and its check", ("23514",))
        sql += refused(video_row(vid, PROJECT, v[0], extra_columns=",capture_path",
                                 extra_values="," + q(PROJECT + "/" + vid + "/capture")),
                       "a video has no capture of its own", ("23514",))
        sql += M.as_user(EDITOR, answered(P.begin(PROJECT, vid, "video", lighting=None, source=None, source_render=v[0]),
                                          "PHOTOREAL_INVALID", "a video has its duration"))
        sql += refused(
            "insert into public.acs_photoreal_renders(id,project_id,created_by,model,unit_price_usd,lighting,view_source,kind) "
            "values (%s,%s,%s,'fal-ai/kling-video/v2.6/pro/image-to-video',0.35,'day','approved','video');"
            % (q(vid), q(PROJECT), q(EDITOR)), "and its still, by its check", ("23514",))
        sql += M.as_user(EDITOR, started(clip(vid, PROJECT, v[0], end=v[2]),
                                         "a video starts from a finished view and may end on another"))
        sql += M.expect("(select kind='video' and duration_s=5 and capture_path is null and end_render_id=%s "
                        "and unit_price_usd=0.35 and lighting='sunset' from public.acs_photoreal_renders where id=%s)"
                        % (q(v[2]), q(vid)), "an editor’s 5 s video at 5 x 0.07, its still’s time of day")
        sql += M.as_user(OWNER, answered(P.begin(PROJECT, img), "PHOTOREAL_IN_PROGRESS", "an image waits for the video"))
        sql += M.as_user(EDITOR, finish(vid, PROJECT))
        sql += M.expect("(select state='SUCCEEDED' and result_path=%s from public.acs_photoreal_renders where id=%s)"
                        % (q(PROJECT + "/" + vid + "/video.mp4"), q(vid)), "a video’s file is video.mp4")
        sql += refused("update public.acs_photoreal_renders set result_path=%s where id=%s;"
                       % (q(PROJECT + "/" + vid + "/render"), q(vid)), "and never a render", ("23514",))
        sql += M.as_user(EDITOR, answered(clip(vid2, PROJECT, vid), "PHOTOREAL_SOURCE_INVALID",
                                          "a video is not made from a video"))
        sql += M.as_user(EDITOR, run(clip(vid2, PROJECT, v[1], duration=10)))
        sql += M.expect("(select unit_price_usd=0.70 from public.acs_photoreal_renders where id=%s)" % q(vid2),
                        "10 s at 10 x 0.07")
        sql += M.as_user(EDITOR, fail_row(vid2, PROJECT))       # fal took it, then failed: not counted, price kept
        sql += M.as_user(OWNER, run(P.begin(PROJECT, img)))
        sql += M.as_user(OWNER, finish(img, PROJECT))
        # Another album of the editor’s: every view failed, so it is not counted.
        sql += M.as_user(EDITOR, run(open_view(R[24], PROJECT, ALBUM2, 0)))
        sql += M.as_user(EDITOR, run(open_view(R[25], PROJECT, ALBUM2, 1)))
        sql += M.as_user(EDITOR, fail_row(R[24], PROJECT))
        sql += M.as_user(EDITOR, fail_row(R[25], PROJECT, sent=False))

        # ── the counts of the limits, per kind ──────────────────────────────
        usage = "(public.acs_photoreal_usage()->>%s)"
        sql += M.as_user(EDITOR, M.expect("(%s)::int = 0" % (usage % q("account")), "the editor made no single image"))
        sql += M.as_user(EDITOR, M.expect("(%s)::int = 1" % (usage % q("albums")),
                                          "one album: counted once although two of its views failed; the all-failed one not"))
        sql += M.as_user(EDITOR, M.expect("(%s)::int = 1" % (usage % q("videos")), "one video: the failed one not counted"))
        sql += M.as_user(OWNER, M.expect("(%s)::int = 1 and (%s)::int = 0 and (%s)::int = 0"
                                         % (usage % q("account"), usage % q("albums"), usage % q("videos")),
                                         "the owner’s day: one image"))
        # 0.08 x (4 finished + 1 failed after sending + the other album’s sent one) + 0.35 + 0.70 + the owner’s 0.08
        sql += M.expect("%s = 1.61" % P.SPEND, "every kind’s price in the day’s cap (views fal never took excluded)")
        sql += "update acs_private.acs_photoreal_settings set exempt_accounts = array[%s]::uuid[];" % q(EDITOR)
        sql += M.expect("%s = 0.08" % P.SPEND, "the exempt account’s albums and videos are not in it")
        sql += "update acs_private.acs_photoreal_settings set exempt_accounts = '{}';"

        # ── a job no server can still finish ────────────────────────────────
        for index, render in enumerate(R[26:29]):
            sql += M.as_user(EDITOR, run(open_view(render, PROJECT, ALBUM3, index)))
        for render in R[26:29]:
            sql += age(render, "20 minutes")
        sql += M.as_user(EDITOR, M.expect("public.acs_photoreal_release_stale(%s)=0" % q(PROJECT),
                                          "an album waiting 20 minutes is still live"))
        for render in R[26:29]:
            sql += age(render, "26 minutes")
        sql += M.as_user(OWNER, M.expect("public.acs_photoreal_release_stale(%s)=3" % q(PROJECT),
                                         "after 25 minutes its views are released"))
        sql += M.as_user(EDITOR, run(clip(vid3, PROJECT, v[4])))
        sql += age(vid3, "16 minutes")
        sql += M.as_user(EDITOR, M.expect("public.acs_photoreal_release_stale(%s)=1" % q(PROJECT),
                                          "a video after 15 minutes"))

        # ── storage: the MP4 in the private bucket ──────────────────────────
        sql += M.expect("(select 'video/mp4' = any(allowed_mime_types) and 'image/png' = any(allowed_mime_types) "
                        "and file_size_limit >= 41943040 from storage.buckets where id='acs-design-files')",
                        "the bucket takes video/mp4 (up to 40 MiB) besides what it took")
        sql += object_policy(EDITOR, PROJECT + "/" + vid + "/video.mp4", "a member stores video.mp4", True)
        sql += object_policy(EDITOR, PROJECT + "/" + v[0] + "/render", "and the renders as before", True)
        sql += object_policy(EDITOR, PROJECT + "/" + vid + "/video.mov", "no other dotted name", False)
        sql += object_policy(VIEWER, PROJECT + "/" + vid + "/video.mp4", "a viewer stores nothing", False)
        sql += ("insert into storage.objects(id,name,bucket_id) values (gen_random_uuid(),%s,'acs-design-files');"
                % q(PROJECT + "/" + vid + "/video.mp4"))
        if not execute(sql, "photoreal albums and videos"):
            return 1
        # The released album views and video have no request id: uncertain, they hold the project 30 minutes (#15).
        sql = M.as_user(OWNER, "do $t$ declare m text; begin begin perform public.acs_project_delete_prepare(%s); "
                               "exception when others then get stacked diagnostics m = message_text; end; "
                               "if m is distinct from 'ACS_PROJECT_BUSY' then raise exception 'REGRESSION: %%', m; end if; "
                               "raise notice 'PASS the project waits while a render is uncertain'; end $t$;" % q(PROJECT))
        M.count += 1
        for render in R[26:29] + [vid3]:
            sql += age(render, "31 minutes")
        sql += M.as_user(OWNER, M.expect(
            "(select %s = any(n) from (select public.acs_project_delete_prepare(%s) n) s)"
            % (q("acs-design-files:" + PROJECT + "/" + vid + "/video.mp4"), q(PROJECT)),
            "deleting the project lists the video for removal"))
        sql += "delete from storage.objects where bucket_id='acs-design-files';"
        sql += M.as_user(OWNER, M.expect("(public.acs_delete_project(%s))->>'deleted' = %s" % (q(PROJECT), q(PROJECT)),
                                         "the owner deletes the project once no render runs"))
        sql += M.expect("(select count(*)=0 from public.acs_photoreal_renders where project_id=%s)" % q(PROJECT),
                        "its albums and videos leave with it (the video’s still references included)")
        if not execute(sql, "photoreal album/video project deletion"):
            return 1
        print("ACS photoreal albums and videos: PASS (%d assertions; real PostgreSQL, synthetic users)" % M.count)
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
