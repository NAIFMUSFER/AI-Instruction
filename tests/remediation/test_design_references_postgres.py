#!/usr/bin/env python3
"""The library of reference designs on real PostgreSQL (owner 2026-12-10, option «أ»;
20261211120000_acs_design_references.sql).

Applies every migration in supabase/migrations to an isolated, socket-less cluster
(the harness of test_plan_rpc_membership_postgres, with Supabase's default grants
opened first), then:

  * a visitor (anon) reads nothing and calls nothing;
  * a member cannot write the table directly, nor read who shared what, nor call
    the copying function;
  * acs_design_reference_share copies only the caller's own APPROVED version: not a
    version still in review, not another account's project; asking again keeps one row;
  * what any signed-in account reads holds no owner, project, version, brief, note,
    project name, place, room name or e-mail of the plan it came from;
  * withdrawing deletes the reference at once; deleting the project or the account
    deletes it too;
  * the general manager's SQL for ACS's ready examples (tools/seed_design_references.py)
    writes them once, and again without a second row;
  * the SQL copy and acs_design_library.sanitize give the same document for every
    plan fixture in the repository and for a plan built to trip them.

Never touches a configured database. Missing PostgreSQL is a FAILURE, never a skip.

    PG_BINDIR=/usr/lib/postgresql/16/bin python3 tests/remediation/test_design_references_postgres.py
"""
from __future__ import annotations

import glob
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1]))
import test_plan_rpc_membership_postgres as H  # noqa: E402
import acs_design_library as L  # noqa: E402

ROOT = H.ROOT
MIGRATION = "20261211120000_acs_design_references.sql"
OWNER, OTHER, STRANGER = H.OWNER, H.EDITOR, H.STRANGER
P = H.PROJECT                                   # OWNER's project
Q = "77777777-7777-4777-8777-777777777777"      # OTHER's project
APPROVED, REVIEW, OTHERS = "rev-approved-7f3a", "rev-in-review-2b9c", "rev-other-5d1e"
q = H.quote

SUPABASE_DEFAULTS = """
alter default privileges in schema public grant all on tables to anon, authenticated;
alter default privileges in schema public grant all on sequences to anon, authenticated;
alter default privileges in schema public grant all on functions to anon, authenticated;
"""

# Words that must never reach the library: the brief, the note, the project name,
# the place, the owner's room names and an e-mail.
SECRETS = ("فيلا أبو فهد", "حي الملقا", "ملاحظة خاصة", "مشروع العائلة السري", "جدة",
           "غرفة نوم أم فهد", "fahad@example.com", "مجلس أبو سعود", "Riyadh", "plot 1234")


def fixture_models():
    """Every plan model in the repository's fixtures, by name."""
    out = {}
    patterns = ("tests/remediation/fixtures/**/*.layout", "tests/remediation/fixtures/**/*.building",
                "tests/fixtures/**/*model*.json", "tests/remediation/fixtures/**/*model*.json",
                "tests/remediation/fixtures/**/job_*.json")
    for pattern in patterns:
        for path in sorted(glob.glob(str(ROOT / pattern), recursive=True)):
            try:
                doc = json.loads(Path(path).read_text(encoding="utf-8"))
            except (ValueError, UnicodeDecodeError):
                continue
            model = doc.get("model", doc) if isinstance(doc, dict) else None
            if isinstance(model, dict) and isinstance(model.get("floors"), dict) \
                    and isinstance(model.get("levels"), list) and isinstance(model.get("site"), dict):
                out[os.path.relpath(path, ROOT)] = model
    return out


def private_villa():
    """A real villa with the owner's private words written into it."""
    model = json.loads((ROOT / "tests/remediation/fixtures/designer/villa_kit.building").read_text(encoding="utf-8"))
    model["meta"].update({"name": "مشروع العائلة السري", "city": "جدة", "client": "fahad@example.com",
                          "assumptions": ["أرض في حي الملقا", "plot 1234"],
                          "brief_ref": "فيلا أبو فهد في حي الملقا"})
    model["site"].update({"city": "Riyadh", "address": "حي الملقا", "coordinates": [24.7, 46.6],
                          "north": "-z", "setbacks_m": {"N": 3}})
    rooms = model["floors"][model["levels"][0]["template"]]["rooms"]
    rooms[0]["name"] = "مجلس أبو سعود"
    rooms[0]["notes"] = "fahad@example.com"
    rooms[1]["name"] = "غرفة نوم أم فهد"
    rooms[1]["id"] = "room_of_fahad"
    return model


def tricky():
    """A plan built to trip the two copies apart."""
    return {
        "meta": {"type": "Residential Flats", "units": 4.0, "name": "x"},
        "site": {"w": 20.0, "d": 1e1 * 2.5, "streets": ["N", {"side": "E", "width": 12}, "N", {"side": "Q"}, 7]},
        "floor_height": 3.2, "wall_h": 3.0, "wall_t": 0.2,
        "levels": [
            {"id": "x", "index": 1.0, "template": "Typical", "name": "الأول"},
            {"index": 0, "template": "ground"},
            {"index": 0, "template": "Typical"},            # a second storey 0: the first wins
            {"index": True, "template": "ground"},          # a boolean is not an index
            {"index": 2, "template": "missing"},
            {"index": 3, "template": "roof", "kind": "roof", "elevation": 9.6},
            "not a level",
        ],
        "floors": {
            "ground": {"name": "الأرضي", "rooms": [
                {"id": "Stair_L0", "role": "stairs", "name": "درج", "rect": [0, 0, 3, 5.5], "core_id": "core A",
                 "walls": ["N", "N", "E", "up", "S"], "stair": {"type": "U", "risers": 20, "flight_w": 1.2,
                                                                 "first_flight": "N", "to": "roof", "note": "x",
                                                                 "target_level_index": 1.0, "run": "E-W"},
                 "doors": [{"id": "a", "edge": "E", "offset": 1.0, "w": 0.9, "h": 2.1, "kind": "hinged",
                            "material": "wood oak", "to": "lobby", "main": False}]},
                {"id": "صالة", "role": "Living Room", "rect": [3, 0, 5.25, 4.0], "walls": "full",
                 "doors": [{"edge": "W", "offset": 2, "width": 0.9, "height": 2.1, "main": True},
                           {"edge": "X", "offset": 2, "width": 0.9, "height": 2.1}],
                 "windows": [{"edge": "N", "offset": 1, "width": 1.5, "height": 1.2, "sill": 0.9},
                             {"edge": "S", "offset": 1, "width": 0, "height": 1.2}]},
                {"id": "bad rect", "role": "bedroom", "rect": [0, 0, "3", 4]},
                {"id": "", "role": "bedroom", "rect": [0, 0, 3, 4]},
                {"id": "lobby_g", "role": "lobby", "rect": [8.25, 0, 3, 4.0], "unit_id": "A",
                 "doors": [{"edge": "N", "offset": 1, "width": 1.2, "height": 2.4}], "wall_h": 500,
                 "docks": [{"x": 1, "z": 2, "width": 3, "count": 2.0, "name": "R1", "edge": "S"},
                           {"x": 1, "width": 3}]},
            ]},
            "Typical": {"rooms": [
                {"id": "stair_l1", "role": "stairs", "rect": [0, 0, 3, 5.5], "core_id": "core A"},
                {"id": "STAIR", "role": "stairs", "rect": [20, 20, 1, 1]},
                {"id": "bed one", "role": "bedroom", "rect": [3, 0, 4.0, 4.0], "unit_id": "B"},
                {"id": "bed-one", "role": "bedroom", "rect": [7.0, 0, 4.0, 4.0], "unit_id": "A"},
            ]},
            "roof": {"rooms": [{"id": "roof_deck", "role": "roof_deck", "rect": [0, 0, 11.25, 5.5],
                                "walls": "none"}]},
            "missing": "not a floor",
        },
    }


def refused(sql, state, label, message=None):
    """The statement is refused with this SQLSTATE (and message, when given)."""
    H.count += 1
    check = "sqlstate = %s" % q(state) + ("" if message is None else " and sqlerrm = %s" % q(message))
    return ("do $t$ declare refused boolean := false; begin begin execute %s; exception when others then "
            "if not (%s) then raise; end if; refused := true; end; "
            "if not refused then raise exception 'SECURITY_REGRESSION: %s'; end if; "
            "raise notice 'PASS %s'; end $t$;" % (q(sql), check, label, label))


def same(model, label):
    """The SQL copy equals the Python copy of the same plan."""
    H.count += 1
    expected = L.sanitize(model)
    lit = q(json.dumps(model, ensure_ascii=False)) + "::jsonb"
    want = "null::jsonb" if expected is None else q(json.dumps(expected, ensure_ascii=False)) + "::jsonb"
    return ("do $t$ declare a jsonb := acs_private.acs_design_reference_of(%s); b jsonb := %s; begin "
            "if a is distinct from b then raise exception 'ASSERT: %s differs in %%', "
            "coalesce((select string_agg(k, ',') from (select jsonb_object_keys(coalesce(a, '{}')) as k union "
            "select jsonb_object_keys(coalesce(b, '{}'))) as u where a -> k is distinct from b -> k), 'null'); "
            "end if; raise notice 'PASS %s'; end $t$;" % (lit, want, label, label))


def revision_row(project, rid, number, model, marker):
    doc = {"schema": "acs.plan-revision/1", "revision_id": rid, "number": number, "parent_id": None,
           "model": model, "brief": "فيلا أبو فهد في حي الملقا، fahad@example.com",
           "note": "ملاحظة خاصة", "requirements": [{"metric": "site_width_m", "expected": 20,
                                                   "evidence": "plot 1234 في حي الملقا"}]}
    return ("insert into public.acs_plan_revisions(project_id, revision_id, revision_number, revision_json, "
            "model_hash, content_hash, bound_content_hash) values (%s, %s, %d, %s::jsonb, %s, %s, %s);"
            % (q(project), q(rid), number, q(json.dumps(doc, ensure_ascii=False)), q(marker * 64),
               q("c" * 63 + marker), q("b" * 63 + marker)))


def approval_row(project, rid, actor, marker):
    return ("insert into public.acs_plan_approvals(project_id, revision_id, approval_json, revision_content_hash, "
            "bound_content_hash, model_hash, approved_by) values (%s, %s, '{}'::jsonb, %s, %s, %s, %s);"
            % (q(project), q(rid), q("c" * 63 + marker), q("b" * 63 + marker), q(marker * 64), q(actor)))


def seed_sql():
    done = subprocess.run([sys.executable, str(ROOT / "tools/seed_design_references.py")],
                          capture_output=True, text=True, cwd=str(ROOT))
    if done.returncode:
        H.fail("tools/seed_design_references.py failed: %s" % done.stderr[-500:])
    return done.stdout


def main():
    binary = H.bindir()
    owner = H.cluster_owner()
    as_owner = ({} if owner is None else {"user": owner.pw_uid, "group": owner.pw_gid, "extra_groups": []})
    base = None if owner is None else ("/var/tmp" if os.path.isdir("/var/tmp") else "/tmp")
    with tempfile.TemporaryDirectory(prefix="acs-design-references-", dir=base) as temp:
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
                errors = [line for line in output.splitlines() if any(m in line for m in ("ERROR:", "FATAL:", "PANIC:"))]
                print("\n".join(errors[:5]) or output[-3000:])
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
        for path in paths:
            if not execute(path.read_text(encoding="utf-8"), path.name):
                return 1

        villa = private_villa()
        fixtures = "insert into auth.users values %s;" % ",".join("(%s)" % q(x) for x in (OWNER, OTHER, STRANGER))
        fixtures += ("insert into public.acs_projects(id, owner_id, name) values (%s, %s, 'مشروع العائلة السري'), "
                     "(%s, %s, 'Other');" % (q(P), q(OWNER), q(Q), q(OTHER)))
        fixtures += revision_row(P, APPROVED, 1, villa, "1") + approval_row(P, APPROVED, OWNER, "1")
        fixtures += revision_row(P, REVIEW, 2, villa, "2")
        fixtures += revision_row(Q, OTHERS, 1, villa, "3") + approval_row(Q, OTHERS, OTHER, "3")
        fixtures += ("insert into public.acs_ready_examples(id, label, brief, requirements, model, made_by) values "
                     "('poolvilla', 'فيلا بمسبح', 'فيلا أبو فهد في حي الملقا', '[]'::jsonb, %s::jsonb, 'designer'), "
                     "('foodstore', 'مستودع', 'مستودع', '[]'::jsonb, %s::jsonb, 'designer'), "
                     "('apartments', 'عمارة', 'عمارة', '[]'::jsonb, '{\"site\": {}}'::jsonb, 'designer');"
                     % (q(json.dumps(villa, ensure_ascii=False)),
                        q((ROOT / "tests/remediation/fixtures/designer/baiti_warehouse.building").read_text(encoding="utf-8"))))
        if not execute(fixtures, "synthetic projects, versions and ready examples"):
            return 1

        T = "public.acs_design_references"
        share = "select public.acs_design_reference_share(%s, %s)"
        # Who may do what.
        sql = H.as_user("", refused("select count(*) from %s" % T, "42501", "a visitor reads no reference"), "anon")
        sql += H.as_user("", refused(share % (q(P), q(APPROVED)), "42501", "a visitor cannot share"), "anon")
        sql += H.as_user("", refused("select public.acs_design_reference_status(%s, %s)" % (q(P), q(APPROVED)),
                                     "42501", "a visitor cannot ask a status"), "anon")
        sql += H.as_user("", refused("select public.acs_design_reference_counts()", "42501",
                                     "a visitor cannot count the references"), "anon")
        sql += H.as_user(OWNER, refused(
            "insert into %s (source, building_type, levels_count, plot_w, plot_d, gross_area, program, adjacency, "
            "model) values ('member', 'residential', 1, 1, 1, 1, '{}', '[]', '{}')" % T, "42501",
            "a member cannot insert a reference directly"))
        sql += H.as_user(OWNER, refused("update %s set plot_w = 2" % T, "42501", "a member cannot update a reference"))
        sql += H.as_user(OWNER, refused("delete from %s" % T, "42501", "a member cannot delete a reference directly"))
        sql += H.as_user(OWNER, refused("select * from acs_private.acs_design_reference_members", "42501",
                                        "a member cannot read who shared what"))
        sql += H.as_user(OWNER, refused("select acs_private.acs_design_reference_of('{}'::jsonb)", "42501",
                                        "a member cannot call the copying function"))
        sql += H.expect("(select count(*) = 1 from pg_policy where polrelid = %s::regclass and polcmd = 'r' "
                        "and polroles = array[(select oid from pg_roles where rolname = 'authenticated')])"
                        " and (select count(*) = 1 from pg_policy where polrelid = %s::regclass)"
                        " and (select relrowsecurity from pg_class where oid = %s::regclass)"
                        % (q(T), q(T), q(T)), "row security on, one read policy for signed-in accounts")
        sql += H.expect("(select relrowsecurity from pg_class where oid = "
                        "'acs_private.acs_design_reference_members'::regclass)", "the owners table has row security on")
        sql += H.expect("(not exists (select 1 from information_schema.columns where table_schema = 'public' "
                        "and table_name = 'acs_design_references' and column_name in "
                        "('owner_id', 'project_id', 'revision_id', 'brief', 'note', 'name', 'city', 'created_by')))",
                        "the readable table has no owner, project, version, brief or name column")
        # Only the caller's own approved version.
        sql += H.as_user(OWNER, refused(share % (q(P), q(REVIEW)), "P0001", "a version in review is not shared",
                                        "ACS_REFERENCE_NOT_APPROVED"))
        sql += H.as_user(OWNER, refused(share % (q(P), q("rev-missing")), "P0001", "a missing version is not shared",
                                        "ACS_REFERENCE_NOT_APPROVED"))
        sql += H.as_user(OTHER, refused(share % (q(P), q(APPROVED)), "P0001",
                                        "another account cannot share the version of the owner", "ACS_PROJECT_ACCESS_DENIED"))
        sql += H.as_user(STRANGER, refused(share % (q(P), q(APPROVED)), "P0001",
                                           "a stranger cannot share it", "ACS_PROJECT_ACCESS_DENIED"))
        sql += H.as_user(OWNER, H.expect("(select public.acs_design_reference_status(%s, %s) = "
                                         "'{\"shared\": false, \"owner\": true}')" % (q(P), q(APPROVED)),
                                         "nothing is shared before the box is ticked, and the owner is offered it"))
        sql += H.as_user(OWNER, H.expect("(%s) = '{\"shared\": true}'" % (share % (q(P), q(APPROVED))),
                                         "the owner shares the approved version"))
        sql += H.as_user(OWNER, H.expect("(%s) = '{\"shared\": true}'" % (share % (q(P), q(APPROVED))),
                                         "sharing again is accepted"))
        sql += H.expect("(select count(*) = 1 from %s where source = 'member')" % T, "one reference per version")
        sql += H.as_user(OWNER, H.expect("(select public.acs_design_reference_status(%s, %s) ->> 'shared' = 'true')"
                                         % (q(P), q(APPROVED)), "the owner sees it shared"))
        sql += H.as_user(OTHER, H.expect("(select public.acs_design_reference_status(%s, %s) = "
                                         "'{\"shared\": false, \"owner\": false}')" % (q(P), q(APPROVED)),
                                         "another account is told nothing about it, nor offered it"))
        sql += H.expect("(select created_at = date_trunc('day', created_at) from %s where source = 'member')" % T,
                        "the reference keeps the day only")
        # What a signed-in account reads.
        readable = "(select string_agg(row_to_json(r)::text, ' ') from %s r)" % T
        for secret in SECRETS + (P, OWNER, APPROVED):
            sql += H.expect("(position(%s in %s) = 0)" % (q(secret), readable),
                            "the readable copy never holds a private word (%d)" % (SECRETS + (P, OWNER, APPROVED)).index(secret))
        sql += H.expect("(select model = %s::jsonb from %s where source = 'member')"
                        % (q(json.dumps(L.sanitize(villa)["model"], ensure_ascii=False)), T),
                        "the stored plan is the cleaned copy")
        sql += H.expect("(select levels_count = 2 and building_type = 'residential' and typology = 'villa' "
                        "and plot_w = 20 and plot_d = 30 and program ->> 'bedroom' = '4' from %s where source = 'member')" % T,
                        "the stored numbers describe the villa")
        # Withdrawal.
        sql += H.as_user(OTHER, H.expect("(select public.acs_design_reference_withdraw(%s, %s) = '{\"shared\": false}')"
                                         % (q(P), q(APPROVED)), "another account asks to withdraw"))
        sql += H.expect("(select count(*) = 1 from %s where source = 'member')" % T,
                        "another account cannot withdraw the reference of the owner")
        sql += H.as_user(OWNER, H.expect("(select public.acs_design_reference_withdraw(%s, %s) = '{\"shared\": false}')"
                                         % (q(P), q(APPROVED)), "the owner withdraws"))
        sql += H.expect("(select count(*) = 0 from %s) and (select count(*) = 0 from "
                        "acs_private.acs_design_reference_members)" % T, "withdrawal deletes the reference at once")
        sql += H.as_user(OWNER, H.expect("(%s) = '{\"shared\": true}'" % (share % (q(P), q(APPROVED))),
                                         "the owner may share it again"))
        sql += H.as_user(OTHER, H.expect("(%s) = '{\"shared\": true}'" % (share % (q(Q), q(OTHERS))),
                                         "another account shares its own approved version"))
        sql += H.as_user(OTHER, H.expect("(select count(*) = 2 from %s)" % T,
                                         "every signed-in account reads every reference"))
        sql += H.as_user(OWNER, H.expect("(select public.acs_design_reference_counts() = "
                                         "'{\"example\": 0, \"member\": 2}')",
                                         "the owner page counts the references by source"))
        if not execute(sql, "consent, reading and withdrawal"):
            return 1

        # Deleting the project, then the account, deletes their references.
        sql = H.as_user(OTHER, H.expect("(select (public.acs_delete_project(%s)) ->> 'deleted' = %s)" % (q(Q), q(Q)),
                                        "the other account deletes its project"))
        sql += H.expect("(select count(*) = 1 from %s)" % T, "its reference went with the project")
        sql += "delete from auth.users where id = %s;" % q(OWNER)
        sql += H.expect("(select count(*) = 0 from %s) and (select count(*) = 0 from "
                        "acs_private.acs_design_reference_members)" % T, "a deleted account leaves no reference")
        # The general manager's SQL for ACS's ready examples.
        sql += seed_sql()
        sql += H.expect("(select count(*) = 2 from %s where source = 'example') and "
                        "(select array_agg(example_id order by example_id) = array['foodstore', 'poolvilla'] from %s)"
                        % (T, T), "the ready examples are written, an unusable one is left out")
        sql += seed_sql()
        sql += H.expect("(select count(*) = 2 from %s where source = 'example')" % T,
                        "running the SQL of the examples again writes no second row")
        sql += H.expect("(select building_type = 'industrial' and typology = 'warehouse' from %s "
                        "where example_id = 'foodstore')" % T, "the warehouse example is filed as industrial")
        for secret in SECRETS:
            sql += H.expect("(position(%s in %s) = 0)" % (q(secret), readable),
                            "an example keeps no private word either (%d)" % SECRETS.index(secret))
        if not execute(sql, "deletion and the ready examples"):
            return 1

        # The SQL copy and the Python copy agree.
        sql = same(tricky(), "a plan built to trip the copies")
        sql += same(villa, "the villa with private words")
        sql += same({"site": {"w": 10, "d": 10}, "levels": [{"index": 0, "template": "g", "kind": "roof"}],
                     "floors": {"g": {"rooms": [{"id": "a", "rect": [0, 0, 1, 1]}]}}}, "a roof alone is no reference")
        sql += same({"site": {"w": 0, "d": 10}, "levels": [], "floors": {}}, "a plot without width is no reference")
        sql += same(["not", "a", "plan"], "a list is no reference")
        for name, model in sorted(fixture_models().items()):
            sql += same(model, "fixture " + name.replace("'", ""))
        if not execute(sql, "the two copies agree"):
            return 1
        print("ACS design references: PASS (%d assertions; real PostgreSQL, synthetic users)" % H.count)
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
