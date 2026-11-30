#!/usr/bin/env python3
"""«ألبوم صور واقعية» and «جولة فيديو» on real PostgreSQL (owner 2026-11-30, acs_photoreal).

Applies every migration in supabase/migrations, including
20261130210000_acs_photoreal_album_video.sql, to an isolated socket-less
cluster with the synthetic auth/storage stubs of
test_plan_rpc_membership_postgres, then writes albums and videos as synthetic
members: an album’s six views run together as one job while nothing else runs
in the project (the same refusal name as the old unique index); a later view
joins only the album its own member opened, as it was opened, within 10
minutes; the kind, album and video columns hold together (checks), a video’s
stills are finished renders of the same project (foreign keys and the insert
policy) and its file is <project>/<render>/video.mp4; acs_photoreal_usage
counts images, albums (once, unless every view failed) and videos per account
and every kind’s price for the day’s cap; acs_photoreal_release_stale waits 25
minutes for an album and 15 for the rest; the private bucket takes video/mp4
and the video name; the project’s deletion lists the MP4 and removes the rows.
Never touches a configured database. Missing PostgreSQL is a FAILURE, never a
skip.

As in test_photoreal_postgres, the single-user backend does not enforce row
security, so each row-policy check evaluates the migration’s own predicate,
read back from pg_policy, for that row as that caller; privileges,
constraints, foreign keys, indexes and triggers are enforced for real.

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
    return ("insert into public.acs_photoreal_renders(id,project_id,model,unit_price_usd,lighting,view_source,"
            "capture_path,kind,album_id,album_index,view_name) values (%s,%s,'fal-ai/nano-banana-2/edit',0.08,%s,%s,"
            "%s,'album_item',%s,%s,%s);" % (q(render), q(project), q(lighting), q(source),
                                            q(project + "/" + render + "/capture"), q(album), index,
                                            q(view or VIEWS[index])))


def video_row(render, project, source_render, duration=5, end=None, price="0.35", extra_columns="", extra_values=""):
    return ("insert into public.acs_photoreal_renders(id,project_id,model,unit_price_usd,lighting,view_source,"
            "kind,duration_s,source_render_id%s%s) values (%s,%s,'fal-ai/kling-video/v2.6/pro/image-to-video',%s,'day',"
            "'approved','video',%s,%s%s%s);" % (",end_render_id" if end else "", extra_columns, q(render), q(project),
                                                price, duration, q(source_render), "," + q(end) if end else "",
                                                extra_values))


def finish(render, project, part="render", request="req-0000000100"):
    return ("update public.acs_photoreal_renders set fal_request_id=%s, submitted_at=now(), state='SUCCEEDED', "
            "result_path=%s, finished_at=now() where id=%s;" % (q(request + render[-4:]), q(project + "/" + render + "/" + part),
                                                               q(render)))


def fail_row(render, sent=True):
    return ("update public.acs_photoreal_renders set state='FAILED', error_code='PHOTOREAL_FAILED'%s where id=%s;"
            % (", fal_request_id=%s" % q("req-0000000200" + render[-4:]) if sent else "", q(render)))


def item(render, project, creator, album, index, lighting="day", source="approved", kind="album_item"):
    """An album view as an insert would write it."""
    return ("select %s::uuid id, %s::uuid project_id, %s::uuid created_by, 'RUNNING'::text state, "
            "null::text fal_request_id, null::timestamptz submitted_at, null::text result_path, null::text error_code, "
            "null::timestamptz finished_at, %s::text kind, %s::uuid album_id, %s::smallint album_index, "
            "%s::text view_name, null::smallint duration_s, null::uuid source_render_id, null::uuid end_render_id, "
            "%s::text lighting, %s::text view_source"
            % (q(render), q(project), q(creator), q(kind), q(album), index, q(VIEWS[index]), q(lighting), q(source)))


def clip(render, project, creator, source_render, end=None):
    """A video as an insert would write it."""
    return ("select %s::uuid id, %s::uuid project_id, %s::uuid created_by, 'RUNNING'::text state, "
            "null::text fal_request_id, null::timestamptz submitted_at, null::text result_path, null::text error_code, "
            "null::timestamptz finished_at, 'video'::text kind, null::uuid album_id, null::smallint album_index, "
            "null::text view_name, 5::smallint duration_s, %s::uuid source_render_id, %s::uuid end_render_id, "
            "'day'::text lighting, 'approved'::text view_source"
            % (q(render), q(project), q(creator), q(source_render), "null" if end is None else q(end)))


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
        ins = "acs_photoreal_render_insert"
        v = R[:6]                      # the album’s six views
        img, img2, vid, vid2, vid3 = R[6:11]
        sql = ""

        # ── an album is one job ─────────────────────────────────────────────
        sql += M.as_user(EDITOR, view_row(v[0], PROJECT, ALBUM, 0, lighting="sunset"))
        sql += M.expect("(select kind='album_item' and album_index=0 and view_name='front' and state='RUNNING' "
                        "from public.acs_photoreal_renders where id=%s)" % q(v[0]), "an editor opens an album: its first view runs")
        for index in (1, 2):
            sql += M.as_user(EDITOR, view_row(v[index], PROJECT, ALBUM, index, lighting="sunset"))
        sql += M.expect("(select count(*)=3 from public.acs_photoreal_renders where album_id=%s and state='RUNNING')"
                        % q(ALBUM), "its later views run beside it: one job")
        sql += M.as_user(EDITOR, P.unique_refused(P.insert(img, PROJECT), "a single image waits for the album"))
        sql += M.as_user(OWNER, P.unique_refused(view_row(R[20], PROJECT, ALBUM2, 0), "so does another album"))
        sql += M.as_user(EDITOR, P.unique_refused(video_row(vid, PROJECT, v[0]), "and a video (the same refusal name)"))
        sql += M.as_user(OWNER, P.insert(R[21], OTHER))
        sql += M.expect("%s='RUNNING'" % P.state_of(R[21]), "another project is not held by the album")
        sql += M.as_user(OWNER, "update public.acs_photoreal_renders set state='FAILED' where id=%s;" % q(R[21]))
        # Who may join it, and how.
        sql += M.as_user(EDITOR, P.policy(ins, "polwithcheck", item(v[3], PROJECT, EDITOR, ALBUM, 3, "sunset"), True,
                                          "its member adds a later view"))
        sql += M.as_user(OWNER, P.policy(ins, "polwithcheck", item(v[3], PROJECT, OWNER, ALBUM, 3, "sunset"), False,
                                         "another member cannot add to it"))
        sql += M.as_user(EDITOR, P.policy(ins, "polwithcheck", item(v[3], PROJECT, EDITOR, ALBUM, 3, "night"), False,
                                          "nor with another time of day"))
        sql += M.as_user(EDITOR, P.policy(ins, "polwithcheck", item(v[3], PROJECT, EDITOR, ALBUM, 3, "sunset", "designer"),
                                          False, "nor from the other model"))
        sql += M.as_user(EDITOR, P.policy(ins, "polwithcheck", item(v[3], OTHER, EDITOR, ALBUM, 3, "sunset"), False,
                                          "nor in another project"))
        sql += M.as_user(EDITOR, P.policy(ins, "polwithcheck", item(v[3], PROJECT, EDITOR, ALBUM3, 3, "sunset"), False,
                                          "a later view needs its album’s first"))
        sql += M.as_user(VIEWER, P.policy(ins, "polwithcheck", item(R[22], PROJECT, VIEWER, ALBUM3, 0), False,
                                          "a viewer cannot open an album"))
        sql += M.as_user(EDITOR, P.refused(view_row(R[23], PROJECT, ALBUM, 1, lighting="sunset"),
                                           "one view per place in the album", ("23505",)))
        sql += M.as_user(EDITOR, P.refused(view_row(R[23], PROJECT, ALBUM, 6, lighting="sunset", view="front"),
                                           "six views at most", ("23514",)))
        sql += M.as_user(EDITOR, P.refused(view_row(R[23], PROJECT, ALBUM, 3, lighting="sunset", view="roof"),
                                           "only the six named views", ("23514",)))
        sql += M.as_user(EDITOR, P.refused(
            "insert into public.acs_photoreal_renders(id,project_id,model,unit_price_usd,lighting,view_source,"
            "capture_path,kind) values (%s,%s,'fal-ai/nano-banana-2/edit',0.08,'day','approved',%s,'album_item');"
            % (q(R[23]), q(OTHER), q(OTHER + "/" + R[23] + "/capture")), "an album view has its album", ("23514",)))
        sql += M.as_user(EDITOR, P.refused(
            "insert into public.acs_photoreal_renders(id,project_id,model,unit_price_usd,lighting,view_source,"
            "capture_path,album_id,album_index,view_name) values (%s,%s,'fal-ai/nano-banana-2/edit',0.08,'day','approved',"
            "%s,%s,3,'aerial');" % (q(R[23]), q(PROJECT), q(PROJECT + "/" + R[23] + "/capture"), q(ALBUM)),
            "an image belongs to no album", ("23514",)))
        sql += M.as_user(EDITOR, P.refused(
            "insert into public.acs_photoreal_renders(id,project_id,model,unit_price_usd,lighting,view_source,"
            "capture_path,kind) values (%s,%s,'fal-ai/nano-banana-2/edit',0.08,'day','approved',%s,'panorama');"
            % (q(R[23]), q(OTHER), q(OTHER + "/" + R[23] + "/capture")), "three kinds only", ("23514",)))
        sql += M.as_user(EDITOR, P.refused("update public.acs_photoreal_renders set album_index=4 where id=%s;" % q(v[1]),
                                           "a view’s place is written once"))
        sql += M.as_user(EDITOR, P.refused("update public.acs_photoreal_renders set kind='image' where id=%s;" % q(v[1]),
                                           "and its kind"))
        sql += age(v[0], "11 minutes")
        sql += M.as_user(EDITOR, P.policy(ins, "polwithcheck", item(v[3], PROJECT, EDITOR, ALBUM, 3, "sunset"), False,
                                          "no view joins an album after 10 minutes"))
        sql += "update public.acs_photoreal_renders set created_at=now() where id=%s;" % q(v[0])
        for index in (3, 4, 5):
            sql += M.as_user(EDITOR, view_row(v[index], PROJECT, ALBUM, index, lighting="sunset"))
        # Partial failure: four views finish, two fail; the album counts once.
        for index in (0, 1, 2, 4):
            sql += M.as_user(EDITOR, finish(v[index], PROJECT))
        sql += M.as_user(EDITOR, fail_row(v[3]))
        sql += M.as_user(EDITOR, fail_row(v[5], sent=False))
        sql += M.as_user(EDITOR, P.refused("update public.acs_photoreal_renders set result_path=%s where id=%s;"
                                           % (q(PROJECT + "/" + v[0] + "/video.mp4"), q(v[0])),
                                           "a view’s file is its render, never a video", ("23514",)))

        # ── a video starts from finished stills of the project ──────────────
        sql += M.as_user(EDITOR, P.policy(ins, "polwithcheck", clip(vid, PROJECT, EDITOR, v[0]), True,
                                          "a video starts from a finished view"))
        sql += M.as_user(EDITOR, P.policy(ins, "polwithcheck", clip(vid, PROJECT, EDITOR, v[0], end=v[2]), True,
                                          "and may end on another (start and end frames)"))
        sql += M.as_user(EDITOR, P.policy(ins, "polwithcheck", clip(vid, PROJECT, EDITOR, v[3]), False,
                                          "not from a failed one"))
        sql += M.as_user(EDITOR, P.policy(ins, "polwithcheck", clip(vid, PROJECT, EDITOR, v[0], end=v[5]), False,
                                          "nor ending on a failed one"))
        sql += M.as_user(VIEWER, P.policy(ins, "polwithcheck", clip(vid, PROJECT, VIEWER, v[0]), False,
                                          "a viewer cannot start a video"))
        sql += M.as_user(EDITOR, P.refused(video_row(vid, OTHER, v[0]), "nor from another project’s still", ("23503",)))
        sql += M.as_user(EDITOR, P.refused(video_row(vid, PROJECT, v[0], duration=7, price="0.49"),
                                           "5 or 10 seconds", ("23514",)))
        sql += M.as_user(EDITOR, P.refused(video_row(vid, PROJECT, v[0], end=v[0]), "it ends elsewhere than it starts",
                                           ("23514",)))
        sql += M.as_user(EDITOR, P.refused(video_row(vid, PROJECT, v[0], extra_columns=",capture_path",
                                                     extra_values="," + q(PROJECT + "/" + vid + "/capture")),
                                           "a video has no capture of its own", ("23514",)))
        sql += M.as_user(EDITOR, P.refused(
            "insert into public.acs_photoreal_renders(id,project_id,model,unit_price_usd,lighting,view_source,kind) "
            "values (%s,%s,'fal-ai/kling-video/v2.6/pro/image-to-video',0.35,'day','approved','video');"
            % (q(vid), q(PROJECT)), "a video has its still and duration", ("23514",)))
        sql += M.as_user(EDITOR, video_row(vid, PROJECT, v[0], end=v[2]))
        sql += M.expect("(select kind='video' and duration_s=5 and capture_path is null and end_render_id=%s "
                        "from public.acs_photoreal_renders where id=%s)" % (q(v[2]), q(vid)), "an editor starts a 5 s video")
        sql += M.as_user(OWNER, P.unique_refused(P.insert(img, PROJECT), "an image waits for the video"))
        sql += M.as_user(EDITOR, P.refused(finish(vid, PROJECT, "render"), "a video’s file is video.mp4", ("23514",)))
        sql += M.as_user(EDITOR, finish(vid, PROJECT, "video.mp4"))
        sql += M.as_user(EDITOR, P.policy(ins, "polwithcheck", clip(vid2, PROJECT, EDITOR, vid), False,
                                          "a video is not made from a video"))
        sql += M.as_user(EDITOR, video_row(vid2, PROJECT, v[1], duration=10, price="0.70"))
        sql += M.as_user(EDITOR, fail_row(vid2))                 # fal took it, then failed: not counted, price kept
        sql += M.as_user(OWNER, P.insert(img, PROJECT))
        sql += M.as_user(OWNER, finish(img, PROJECT))
        # Another album of the editor’s: every view failed, so it is not counted.
        sql += M.as_user(EDITOR, view_row(R[24], PROJECT, ALBUM2, 0))
        sql += M.as_user(EDITOR, view_row(R[25], PROJECT, ALBUM2, 1))
        sql += M.as_user(EDITOR, fail_row(R[24]))
        sql += M.as_user(EDITOR, fail_row(R[25], sent=False))

        # ── the counts of the limits, per kind ──────────────────────────────
        usage = "(public.acs_photoreal_usage(%s)->>%s)"
        none = "'{}'::uuid[]"
        sql += M.as_user(EDITOR, M.expect("(%s)::int = 0" % (usage % (none, q("account"))),
                                          "the editor made no single image"))
        sql += M.as_user(EDITOR, M.expect("(%s)::int = 1" % (usage % (none, q("albums"))),
                                          "one album: counted once although two of its views failed; the all-failed one not"))
        sql += M.as_user(EDITOR, M.expect("(%s)::int = 1" % (usage % (none, q("videos"))),
                                          "one video: the failed one not counted"))
        sql += M.as_user(OWNER, M.expect("(%s)::int = 1 and (%s)::int = 0 and (%s)::int = 0"
                                         % (usage % (none, q("account")), usage % (none, q("albums")),
                                            usage % (none, q("videos"))), "the owner’s day: one image"))
        # 0.08 x (4 finished + 1 failed after sending + the other album’s sent one) + 0.35 + 0.70 + the owner’s 0.08
        sql += M.as_user(EDITOR, M.expect("(%s)::numeric = 1.61" % (usage % (none, q("spend_usd"))),
                                          "every kind’s price in the day’s cap (views fal never took excluded)"))
        sql += M.as_user(EDITOR, M.expect("(%s)::numeric = 0.08" % (usage % ("array[%s]::uuid[]" % q(EDITOR), q("spend_usd"))),
                                          "the exempt account’s albums and videos are not in it"))

        # ── a job no server can still finish ────────────────────────────────
        for index, render in enumerate(R[26:29]):
            sql += M.as_user(EDITOR, view_row(render, PROJECT, ALBUM3, index))
        for render in R[26:29]:
            sql += age(render, "20 minutes")
        sql += M.as_user(EDITOR, M.expect("public.acs_photoreal_release_stale(%s)=0" % q(PROJECT),
                                          "an album waiting 20 minutes is still live"))
        for render in R[26:29]:
            sql += age(render, "26 minutes")
        sql += M.as_user(OWNER, M.expect("public.acs_photoreal_release_stale(%s)=3" % q(PROJECT),
                                         "after 25 minutes its views are released"))
        sql += M.as_user(EDITOR, video_row(vid3, PROJECT, v[4]))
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
        sql = M.as_user(OWNER, M.expect(
            "(select %s = any(n) from (select public.acs_project_delete_prepare(%s) n) s)"
            % (q("acs-design-files:" + PROJECT + "/" + vid + "/video.mp4"), q(PROJECT)),
            "deleting the project lists the video for removal"))
        sql += "delete from storage.objects where bucket_id='acs-design-files';"
        sql += "delete from public.acs_projects where id=%s;" % q(PROJECT)
        sql += M.expect("(select count(*)=0 from public.acs_photoreal_renders where project_id=%s)" % q(PROJECT),
                        "its albums and videos leave with it (the video’s still references included)")
        if not execute(sql, "photoreal album/video project deletion"):
            return 1
        print("ACS photoreal albums and videos: PASS (%d assertions; real PostgreSQL, synthetic users)" % M.count)
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
