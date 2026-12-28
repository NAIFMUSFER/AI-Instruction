#!/usr/bin/env python3
"""Journey events on real PostgreSQL (20261208120000_acs_journey_events.sql).

On the migrations applied to an isolated, socket-less cluster (the harness of
test_plan_rpc_membership_postgres, synthetic users): acs_journey_record stores
rows only with the server's write key, at most 20 a call, leaves out what is
not one of the five steps or does not fit its step, keeps an account only when
it exists and a project only for a member of it; the rows are no role's but
their owner's; rows older than 180 days are deleted a few at a time; an account
deleted later leaves its rows without the id and is not held by them; and
acs_admin_journey answers only a listed admin, with the distinct ids per step,
the pairs of steps, and the failure codes, for 7 and 30 days per surface, and
never an account, project or anonymous id. Never touches a configured
database. Missing PostgreSQL is a FAILURE, never a skip.

    PG_BINDIR=/usr/lib/postgresql/16/bin python tests/remediation/test_journey_events_postgres.py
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

ADMIN, MEMBER = M.OWNER, M.EDITOR
PROJECT, OTHER = M.PROJECT, "77777777-7777-4777-8777-777777777777"
LEAVER = "88888888-8888-4888-8888-888888888888"           # an account deleted later
NOBODY = "99999999-9999-4999-8999-999999999999"           # no such account
KEY = "k" * 16 + "journey-write-key-for-tests-only"       # 48 characters
ANON = ["aaaaaaaa-0000-4000-8000-%012d" % n for n in range(1, 12)]
TABLE = "acs_private.acs_journey_events"


def refused(expr, label, marker):
    """Only this refusal (or a missing privilege) counts; any other error fails."""
    M.count += 1
    return ("do $t$ declare refused boolean := false; begin begin perform %s; exception when others then "
            "if not (sqlstate = '42501' or (sqlstate = 'P0001' and sqlerrm = '%s')) then raise; end if; "
            "refused := true; end; "
            "if not refused then raise exception 'SECURITY_REGRESSION: %s'; end if; "
            "raise notice 'PASS %s'; end $t$;" % (expr, marker, label, label))


def check_refuses(statement, label):
    """The table's own constraints refuse the row (even the owner's own insert)."""
    M.count += 1
    return ("do $t$ declare refused boolean := false; begin begin %s; exception when check_violation "
            "or not_null_violation then refused := true; end; "
            "if not refused then raise exception 'ASSERT: %s'; end if; "
            "raise notice 'PASS %s'; end $t$;" % (statement, label, label))


def record(events, *, key=KEY, anon=ANON[0], account=None):
    q = M.quote
    return "public.acs_journey_record(%s, %s, %s, %s::jsonb)" % (
        "null" if key is None else q(key), q(anon), "null" if account is None else q(account),
        q(json.dumps(events)))


def row(anon, event, surface, *, kind=None, code=None, age="1 hour"):
    q = M.quote
    return ("insert into %s(event,surface,kind,code,anon_id,created_at) values (%s,%s,%s,%s,%s,now() - interval %s);"
            % (TABLE, q(event), q(surface), "null" if kind is None else q(kind), "null" if code is None else q(code),
               q(anon), q(age)))


def main():
    binary = M.bindir()
    owner = M.cluster_owner()
    as_owner = ({} if owner is None else {"user": owner.pw_uid, "group": owner.pw_gid, "extra_groups": []})
    base = None if owner is None else ("/var/tmp" if os.path.isdir("/var/tmp") else "/tmp")
    with tempfile.TemporaryDirectory(prefix="acs-journey-", dir=base) as temp:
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
        retention = (HERE / "journey_retention.sql").read_text(encoding="utf-8")
        if not execute("set acs.test_database = 'disposable';\n" + retention,
                       "idle expiry and admin backward compatibility"):
            return 1
        q = M.quote
        fixtures = "insert into auth.users values %s;" % ",".join("(%s)" % q(x) for x in (ADMIN, MEMBER, M.STRANGER, LEAVER))
        for project in (PROJECT, OTHER):
            fixtures += "insert into public.acs_projects(id,owner_id,name) values (%s,%s,'Synthetic private name');" % (
                q(project), q(ADMIN))
        fixtures += "insert into public.acs_project_members(project_id,user_id,role) values (%s,%s,'editor');" % (
            q(PROJECT), q(MEMBER))
        if not execute(fixtures, "synthetic fixtures"):
            return 1

        sql = ""
        # ── the table is no role's ──────────────────────────────────────────────
        for table in (TABLE, "acs_private.acs_journey_writer"):
            for role in ("anon", "authenticated"):
                for privilege in ("select", "insert", "update", "delete"):
                    sql += M.expect("not has_table_privilege('%s','%s','%s')" % (role, table, privilege),
                                    "%s may not %s %s" % (role, privilege, table))
            sql += M.expect("(select relrowsecurity from pg_class where oid='%s'::regclass)" % table,
                            table + " has row level security")
        # ── the write key ───────────────────────────────────────────────────────
        good = [{"event": "brief_started", "surface": "visitor"}]
        sql += M.as_user("", refused(record(good), "no write key installed: nothing is stored", "ACS_JOURNEY_REFUSED"),
                         role="anon")
        sql += "insert into acs_private.acs_journey_writer(id,key_sha256) values (true,%s);" % q(
            hashlib.sha256(KEY.encode()).hexdigest())
        for key, label in (("x" * 48, "a wrong key"), (KEY[:31], "a key shorter than 32 characters"),
                           (None, "no key"), (KEY + " ", "the key with one more character")):
            sql += M.as_user("", refused(record(good, key=key), label + " stores nothing", "ACS_JOURNEY_REFUSED"),
                             role="anon")
        sql += M.expect("(select count(*) from %s) = 0" % TABLE, "nothing was stored by a refused call")
        sql += M.as_user("", M.expect("(%s->>'stored')::int = 1" % record(good), "the server key stores the row"),
                         role="anon")
        sql += M.expect("(select count(*) from %s where account_id is null and project_id is null and anon_id = %s) = 1"
                        % (TABLE, q(ANON[0])), "a visitor row: the anonymous id alone")
        sql += M.as_user("", M.expect("(%s->>'stored')::int = 1" % record([{"event": "visited", "surface": "visitor"},
            {"event": "visited", "surface": "visitor", "kind": "quick"}, {"event": "visited", "surface": "visitor", "code": "X1"}],
            anon=ANON[7]), "a visit is a step, with neither a kind nor a code"), role="anon")
        # ── what a call keeps ───────────────────────────────────────────────────
        mixed = [
            {"event": "preview_shown", "surface": "visitor"},                          # kept
            {"event": "plan_drawn", "surface": "visitor", "kind": "quick"},            # kept
            {"event": "saved", "surface": "workspace", "kind": "approve"},             # kept
            {"event": "failed", "surface": "workspace", "code": "ACS_UPSTREAM_BILLING"},  # kept
            {"event": "page_viewed", "surface": "visitor"},                            # not a step
            {"event": "plan_drawn", "surface": "visitor"},                             # no kind
            {"event": "plan_drawn", "surface": "visitor", "kind": "save"},             # another step's kind
            {"event": "saved", "surface": "visitor", "kind": "approve", "code": "X1"},  # a code on a save
            {"event": "failed", "surface": "visitor", "code": "lower_case"},           # not a code
            {"event": "failed", "surface": "visitor", "code": "تعذّر الحفظ"},           # a message, not a code
            {"event": "failed", "surface": "visitor"},                                 # no code
            {"event": "brief_started", "surface": "admin"},                            # not a surface
            {"event": "brief_started", "surface": "visitor", "kind": "quick"},         # a kind on a start
            "brief_started", ["brief_started"], None,                                  # not objects
            {"event": "failed", "surface": "visitor", "code": "A" * 65},               # too long
            {"event": "brief_started", "surface": "workspace"},                        # kept (18th)
            {"event": "preview_shown", "surface": "workspace"},                        # kept (19th)
            {"event": "plan_drawn", "surface": "workspace", "kind": "designer"},       # kept (20th)
            {"event": "saved", "surface": "workspace", "kind": "save"},                # 21st: past the bound
            {"event": "saved", "surface": "workspace", "kind": "save"},                # 22nd
        ]
        sql += M.as_user("", M.expect("(%s->>'stored')::int = 7" % record(mixed, anon=ANON[1]),
                                      "of 22 elements: the 7 valid ones among the first 20"), role="anon")
        sql += M.expect("(select count(*) from %s where anon_id = %s and event = 'saved' and kind = 'save') = 0"
                        % (TABLE, q(ANON[1])), "the 21st and 22nd are not stored")
        sql += M.expect("(select count(*) from %s where anon_id = %s and code is not null) = 1 and "
                        "(select code from %s where anon_id = %s and event = 'failed') = 'ACS_UPSTREAM_BILLING'"
                        % (TABLE, q(ANON[1]), TABLE, q(ANON[1])), "the one well-formed failure code is kept")
        sql += M.as_user("", M.expect("(%s->>'stored')::int = 0" % record({"event": "brief_started"}, anon=ANON[1]),
                                      "a body that is not a list stores nothing, without an error"), role="anon")
        # ── the account and the project ─────────────────────────────────────────
        with_project = [{"event": "saved", "surface": "workspace", "kind": "save", "project": PROJECT},
                        {"event": "saved", "surface": "workspace", "kind": "save", "project": OTHER},
                        {"event": "saved", "surface": "workspace", "kind": "save", "project": "not-a-uuid"}]
        sql += M.as_user("", M.expect("(%s->>'stored')::int = 3" % record(with_project, anon=ANON[2], account=MEMBER),
                                      "a batch of a member is stored"), role="anon")
        sql += M.expect("(select count(*) from %s where anon_id = %s and account_id = %s) = 3" % (TABLE, q(ANON[2]), q(MEMBER)),
                        "the verified account is kept")
        sql += M.expect("(select array_agg(project_id::text order by project_id nulls last) from %s where anon_id = %s)"
                        " = array[%s, null, null]" % (TABLE, q(ANON[2]), q(PROJECT)),
                        "the project only where the account is a member of it")
        sql += M.as_user("", M.expect("(%s->>'stored')::int = 1" % record(with_project[:1], anon=ANON[3], account=NOBODY),
                                      "an account that does not exist"), role="anon")
        sql += M.expect("(select account_id is null and project_id is null from %s where anon_id = %s)" % (TABLE, q(ANON[3])),
                        "is not kept, nor its project")
        sql += M.as_user("", M.expect("(%s->>'stored')::int = 1" % record(with_project[:1], anon=ANON[4]),
                                      "a project without an account"), role="anon")
        sql += M.expect("(select project_id is null from %s where anon_id = %s)" % (TABLE, q(ANON[4])),
                        "is not kept")
        sql += M.as_user(MEMBER, refused(record(good, anon=ANON[5]),
                                        "a session token cannot call the writer even with its key", "ACS_JOURNEY_REFUSED"))
        # ── an account deleted later ────────────────────────────────────────────
        sql += M.as_user("", M.expect("(%s->>'stored')::int = 1" % record(good, anon=ANON[6], account=LEAVER),
                                      "the row of the leaver is stored"), role="anon")
        sql += M.as_user(LEAVER, M.expect("not ('%s' = any(public.acs_account_delete_blockers()))" % TABLE,
                                          "the rows do not hold the deletion of the account"))
        sql += "delete from auth.users where id = %s;" % q(LEAVER)
        sql += M.expect("(select account_id is null from %s where anon_id = %s)" % (TABLE, q(ANON[6])),
                        "an account deleted later leaves its rows without the id")
        sql += M.expect("(select bool_and(confdeltype = 'n') from pg_constraint where conrelid = '%s'::regclass "
                        "and contype = 'f')" % TABLE, "a deleted project also leaves its rows without the id")
        # ── the rows' own checks hold even for the owner's own insert ───────────
        for columns, values, label in (
                ("event,surface,anon_id", "'plan_drawn','visitor'", "a drawing without its kind"),
                ("event,surface,kind,anon_id", "'brief_started','visitor','quick'", "a start with a kind"),
                ("event,surface,code,anon_id", "'failed','visitor','not a code'", "a failure whose code is words"),
                ("event,surface,anon_id", "'failed','visitor'", "a failure without a code"),
                ("event,surface,anon_id", "'page_viewed','visitor'", "a sixth step"),
                ("event,surface,anon_id", "'saved','admin'", "another surface")):
            sql += check_refuses("insert into %s(%s) values (%s,%s)" % (TABLE, columns, values, q(ANON[7])),
                                 label + " is refused by the table itself")
        if not execute(sql, "the write"):
            return 1

        sql = ""
        # ── old rows ────────────────────────────────────────────────────────────
        sql += "delete from %s;" % TABLE
        sql += "insert into %s(event,surface,anon_id,created_at) select 'brief_started','visitor',%s,now() - interval '200 days' " \
               "- n * interval '1 minute' from generate_series(1, 70) n;" % (TABLE, q(ANON[8]))
        sql += row(ANON[8], "brief_started", "visitor", age="179 days")
        sql += M.as_user("", M.expect("(%s->>'expired')::int = 64" % record(good, anon=ANON[9]),
                                      "a write deletes 64 rows older than 180 days"), role="anon")
        sql += M.expect("(select count(*) from %s where created_at < now() - interval '180 days') = 6" % TABLE,
                        "the rest wait for the next call")
        # ── the owner's report ──────────────────────────────────────────────────
        report = "public.acs_admin_journey()"
        sql += M.as_user(ADMIN, refused(report, "an account not in the database list is refused", "ACS_ADMIN_NOT_LISTED"))
        sql += "insert into acs_private.acs_admin_accounts(user_id) values (%s);" % q(ADMIN)
        for who, label in ((MEMBER, "a member"), (M.STRANGER, "a signed-in stranger")):
            sql += M.as_user(who, refused(report, label + " is refused the journey", "ACS_ADMIN_NOT_LISTED"))
        sql += M.as_user("", refused(report, "anon is refused the journey", "ACS_ADMIN_NOT_LISTED"), role="anon")
        sql += M.as_user(ADMIN, M.expect("(%s->>'expired')::int = 6" % report, "reading the report deletes the rest"))
        sql += M.expect("(select count(*) from %s where anon_id = %s) = 1" % (TABLE, q(ANON[8])),
                        "a row of 179 days is kept")
        sql += "delete from %s;" % TABLE
        v1, v2, v3, v4, v5, w1 = ANON[0], ANON[1], ANON[2], ANON[3], ANON[4], ANON[5]
        for event, kind in (("brief_started", None), ("preview_shown", None), ("plan_drawn", "quick"), ("saved", "save")):
            sql += row(v1, event, "visitor", kind=kind, age="1 day")
        sql += row(v1, "brief_started", "visitor", age="2 days")                  # twice: one id
        sql += row(v2, "brief_started", "visitor", age="1 day") + row(v2, "preview_shown", "visitor", age="1 day")
        sql += row(v3, "brief_started", "visitor", age="20 days")
        sql += row(v4, "failed", "visitor", code="LOCAL_GENERATION_FAILED", age="2 days") * 2
        sql += row(v4, "failed", "visitor", code="LOCAL_PROGRAM_UNSUPPORTED", age="3 days")
        sql += row(v5, "failed", "visitor", code="LOCAL_PROGRAM_UNSUPPORTED", age="25 days")
        sql += row(v5, "brief_started", "visitor", age="40 days")                 # outside both windows
        sql += row(w1, "preview_shown", "workspace", age="1 day")
        sql += row(w1, "plan_drawn", "workspace", kind="designer", age="1 day")
        sql += row(w1, "saved", "workspace", kind="approve", age="1 day")
        r = report

        def part(days, surface, path):
            return "(%s->'windows'->%d->'surfaces'->'%s'%s)" % (r, 0 if days == 7 else 1, surface, path)

        sql += M.as_user(ADMIN, M.expect(
            "%s->'windows'->0->>'days' = '7' and %s->'windows'->1->>'days' = '30'" % (r, r), "7 days, then 30"))
        sql += M.as_user(ADMIN, M.expect(
            "%s = '{\"brief_started\":2,\"preview_shown\":2,\"plan_drawn\":1,\"saved\":1,\"failed\":1}'::jsonb and "
            "%s::int = 3" % (part(7, "visitor", "->'reached'"), part(7, "visitor", "->>'ids'")),
            "7 days, visitor: distinct ids per step (one id counted once)"))
        sql += M.as_user(ADMIN, M.expect(
            "%s = '{\"brief_started>preview_shown\":2,\"preview_shown>plan_drawn\":1,\"plan_drawn>saved\":1}'::jsonb"
            % part(7, "visitor", "->'both'"), "and the ids that reached both steps of each pair"))
        sql += M.as_user(ADMIN, M.expect(
            "%s = '[{\"code\":\"LOCAL_GENERATION_FAILED\",\"events\":2,\"ids\":1},"
            "{\"code\":\"LOCAL_PROGRAM_UNSUPPORTED\",\"events\":1,\"ids\":1}]'::jsonb"
            % part(7, "visitor", "->'failures'"), "the failure codes, most frequent first"))
        sql += M.as_user(ADMIN, M.expect(
            "%s::int = 3 and %s::int = 5 and %s->0->>'events' = '2' and %s->1 = "
            "'{\"code\":\"LOCAL_PROGRAM_UNSUPPORTED\",\"events\":2,\"ids\":2}'::jsonb"
            % (part(30, "visitor", "->'reached'->>'brief_started'"), part(30, "visitor", "->>'ids'"),
               part(30, "visitor", "->'failures'"), part(30, "visitor", "->'failures'")),
            "30 days, visitor: the older rows count, a row of 40 days does not"))
        sql += M.as_user(ADMIN, M.expect(
            "%s = '{\"brief_started\":0,\"preview_shown\":1,\"plan_drawn\":1,\"saved\":1,\"failed\":0}'::jsonb and "
            "%s = '[]'::jsonb" % (part(7, "workspace", "->'reached'"), part(7, "workspace", "->'failures'")),
            "the workspace is counted apart"))
        sql += M.as_user(ADMIN, M.expect(
            " and ".join("position(%s in %s::text) = 0" % (q(x), r) for x in (v1, v2, v3, v4, w1, MEMBER, PROJECT)),
            "no anonymous id, account or project leaves the report"))
        for fn, roles in (("public.acs_journey_record(text,uuid,uuid,jsonb)", ("anon",)),
                          ("public.acs_admin_journey()", ("authenticated",))):
            for role in ("anon", "authenticated"):
                allowed = role in roles
                sql += M.expect("%shas_function_privilege('%s','%s','execute')" % ("" if allowed else "not ", role, fn),
                                "%s %s call %s" % (role, "may" if allowed else "may not", fn))
        sql += M.expect("not has_function_privilege('anon','acs_private.acs_journey_expire(integer)','execute') and "
                        "not has_function_privilege('authenticated','acs_private.acs_journey_expire(integer)','execute')",
                        "the delete itself is not callable")
        sql += M.expect("(select bool_and(prosecdef) from pg_proc where proname in "
                        "('acs_journey_record','acs_admin_journey','acs_journey_expire'))", "all are security definer")
        if not execute(sql, "the expiry and the owner's report"):
            return 1
        print("ACS journey events: PASS (%d assertions; real PostgreSQL, synthetic users)" % M.count)
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
