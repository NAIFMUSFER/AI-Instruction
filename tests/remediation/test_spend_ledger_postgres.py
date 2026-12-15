#!/usr/bin/env python3
"""The money ledger of every paid path on real PostgreSQL (FB-02;
20261216120000_acs_spend_ledger.sql).

Applies every migration in supabase/migrations to an isolated cluster with the
synthetic auth stubs of test_plan_rpc_membership_postgres, then, in single-user
mode (`postgres --single`):

  * privileges: the holds, alerts and writer tables are no member's; the
    helpers are no member's; the server's five functions are a signed-in
    member's only (never anon), SECURITY DEFINER with a fixed search_path;
  * the ledger key: without a registered key, or with another key, every write
    is refused (ACS_SPEND_REFUSED) and nothing is written;
  * the start rule per path and for the total; the owner/QA team bucket
    counts against neither and has its own cap; a hold key counts once;
  * settle to the measured cost (never below what was reported), unknown cost
    kept at the held amount, release only of a hold never reported;
  * a designer hold raised during the run (never lowered), settled at its end;
    after a crash, acs_release_stale_job (3 h) and acs_release_dead_job settle
    the job's hold from progress.measure (the member's own row: believed only
    between the reported spend and the hold), or keep it at the held amount
    when the measure has no full price;
  * alerts at 50% and 80%, once per scope and day;
  * the line of refused members (20261216130000_acs_spend_queue.sql): one place
    per member and path, kept across clicks; nobody starts ahead of a member
    waiting on the same path, even when money comes free; other paths and the
    team bucket are apart; a place lapses after ten minutes without a retry,
    and at the end of the UTC day.

Then the same cluster runs as a server on a private Unix socket (no TCP):

  * 20 reserve calls at once across all six paths, from 20 connections, in
    three rounds where the path limits, the total and the team cap bind: each
    admits exactly what the caps leave, and no sum passes its cap;
  * the line under contention: 20 members refused at once take the places 1
    to 20; with money for one run, all 20 at once again: only the first starts
    and the line keeps the others' order;
  * acs_spend_ledger (the server's module) against the real functions with a
    member's token: reserve, report, settle, release and refusal.

Missing PostgreSQL is a FAILURE, never a skip.

    PG_BINDIR=/usr/lib/postgresql/16/bin python tests/remediation/test_spend_ledger_postgres.py
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import pwd
import signal
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1]))
import test_plan_rpc_membership_postgres as M  # noqa: E402

OWNER, EDITOR, VIEWER, STRANGER = M.OWNER, M.EDITOR, M.VIEWER, M.STRANGER
PROJECT = M.PROJECT
PROJECTS = ["66666666-0000-4000-8000-%012d" % n for n in range(1, 7)]    # one running job each
CROWD = ["99999999-0000-4000-8000-%012d" % n for n in range(20)]
KEY = "k" * 48
q = M.quote
PATHS = ("designer", "quick", "edit", "retry", "reading", "photo")
BIG = {"total": 1000000, "team": 1000000, "designer": 1000000, "quick": 1000000, "edit": 1000000,
       "retry": 1000000, "reading": 1000000, "photo": 1000000}


def hold(n, kind="job"):
    return "%s:aaaaaaaa-0000-4000-8000-%012d" % (kind, n)


def caps(**over):
    return dict(BIG, **over)


def jcaps(cap):
    return "%s::jsonb" % q(json.dumps(cap))


def reserve(h, path, cents, cap=None, team=False, job=None, key=KEY):
    return "public.acs_spend_reserve(%s, %s, %s, %s, %s, %s, %s)" % (
        q(key) if key is not None else "null", q(h), q(path), "true" if team else "false",
        "%s::uuid" % q(job) if job else "null", cents, jcaps(cap or BIG))


def raise_(h, spent, margin, cap=None, key=KEY):
    return "public.acs_spend_raise(%s, %s, %s, %s, %s)" % (q(key), q(h), spent, margin, jcaps(cap or BIG))


def settle(h, cents, cap=None, key=KEY):
    return "public.acs_spend_settle(%s, %s, %s, %s)" % (q(key), q(h), "null" if cents is None else cents,
                                                      jcaps(cap or BIG))


def release(h, key=KEY):
    return "public.acs_spend_release(%s, %s)" % (q(key), q(h))


def row(h, field):
    return "(select %s from acs_private.acs_spend_holds where hold_key = %s)" % (field, q(h))


def expect(expr, label):
    return M.expect(expr, label.replace("'", "’"))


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


def clear_of_midnight(margin=120):
    """The ledger's day is the UTC date: wait past midnight when it is near."""
    while 86400 - time.time() % 86400 < margin:
        time.sleep(1)


def main():
    binary = M.bindir()
    owner = M.cluster_owner()
    as_owner = ({} if owner is None else {"user": owner.pw_uid, "group": owner.pw_gid, "extra_groups": []})
    superuser = owner.pw_name if owner is not None else pwd.getpwuid(os.geteuid()).pw_name
    base = None if owner is None else ("/var/tmp" if os.path.isdir("/var/tmp") else "/tmp")
    with tempfile.TemporaryDirectory(prefix="acs-spend-ledger-", dir=base) as temp:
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
        fixtures = "insert into auth.users values %s;" % ",".join(
            "(%s)" % q(x) for x in [OWNER, EDITOR, VIEWER, STRANGER] + CROWD)
        for project in [PROJECT] + PROJECTS:
            fixtures += "insert into public.acs_projects(id,owner_id,name) values (%s,%s,'Synthetic');" % (q(project), q(OWNER))
            fixtures += ("insert into public.acs_project_members(project_id,user_id,role) values (%s,%s,'editor');"
                         % (q(project), q(EDITOR)))
        if not execute(fixtures, "synthetic fixtures"):
            return 1
        clear_of_midnight()

        # ── privileges ─────────────────────────────────────────────────────
        sql = ""
        for role in ("public", "anon", "authenticated"):
            for table in ("acs_spend_holds", "acs_spend_alerts", "acs_spend_writer"):
                sql += expect("not has_table_privilege(%s, 'acs_private.%s', 'select,insert,update,delete')"
                              % (q(role), table), "%s holds no privilege on acs_private.%s" % (role, table))
            for fn in ("acs_spend_key_ok(text)", "acs_spend_counted(date)", "acs_spend_note_alerts(date,jsonb)",
                       "acs_spend_settle_job(uuid,jsonb)", "acs_spend_lock()", "acs_spend_refuse_key(text)",
                       "acs_spend_caps_ok(jsonb)"):
                sql += expect("not has_function_privilege(%s, 'acs_private.%s', 'execute')" % (q(role), fn),
                              "%s cannot execute acs_private.%s" % (role, fn.split("(")[0]))
        for fn in ("acs_spend_reserve(text,text,text,boolean,uuid,numeric,jsonb)",
                   "acs_spend_raise(text,text,numeric,numeric,jsonb)", "acs_spend_settle(text,text,numeric,jsonb)",
                   "acs_spend_release(text,text)", "acs_spend_status()"):
            sql += expect("has_function_privilege('authenticated', 'public.%s', 'execute') and not "
                          "has_function_privilege('anon', 'public.%s', 'execute')" % (fn, fn),
                          "public.%s is a signed-in member's only" % fn.split("(")[0])
            sql += expect("(select prosecdef and proconfig::text like '%%search_path=pg_catalog%%' from pg_proc "
                          "where oid = 'public.%s'::regprocedure)" % fn,
                          "public.%s is SECURITY DEFINER with a fixed search_path" % fn.split("(")[0])
        sql += expect("(select relrowsecurity from pg_class where oid = 'acs_private.acs_spend_holds'::regclass)",
                      "row level security is on")
        sql += M.as_user(EDITOR, denied("perform (select count(*) from acs_private.acs_spend_holds);",
                                        "a member cannot read the holds"))
        sql += M.as_user(EDITOR, denied("insert into acs_private.acs_spend_writer values (true, repeat('0', 64));",
                                        "nor register a key"))
        sql += M.as_user("", denied("perform %s;" % reserve(hold(1), "quick", 260), "anon cannot reserve"),
                         role="anon")
        sql += M.as_user(EDITOR, denied("perform public.acs_spend_status();", "the status is the admins' only")
                         .replace("'42501'", "'P0001'"))
        if not execute(sql, "privileges"):
            return 1

        # ── the ledger key ──────────────────────────────────────────────────
        sql = M.as_user(EDITOR, refused("perform %s;" % reserve(hold(1), "quick", 260), "ACS_SPEND_REFUSED",
                                        "no key registered: a reserve is refused"))
        sql += "insert into acs_private.acs_spend_writer(id, key_sha256) values (true, %s);" % q(
            hashlib.sha256(KEY.encode()).hexdigest())
        for bad, label in (("x" * 48, "another key"), (None, "no key"), ("k" * 20, "a short key")):
            sql += M.as_user(EDITOR, refused("perform %s;" % reserve(hold(1), "quick", 260, key=bad),
                                             "ACS_SPEND_REFUSED", label + " is refused"))
        sql += M.as_user(EDITOR, refused("perform %s;" % settle(hold(1), 1, key="x" * 48), "ACS_SPEND_REFUSED",
                                         "a settle with another key is refused"))
        sql += M.as_user(EDITOR, refused("perform %s;" % release(hold(1), key="x" * 48), "ACS_SPEND_REFUSED",
                                         "a release with another key is refused"))
        sql += expect("not exists (select 1 from acs_private.acs_spend_holds)", "nothing was written")
        sql += M.as_user(EDITOR, refused("perform %s;" % reserve(hold(1), "drawing", 10), "ACS_SPEND_INVALID",
                                         "an unknown path is refused"))
        sql += M.as_user(EDITOR, refused("perform %s;" % reserve(hold(1), "quick", 0), "ACS_SPEND_INVALID",
                                         "a reservation of nothing is refused"))
        sql += M.as_user(EDITOR, refused("perform public.acs_spend_reserve(%s, %s, 'quick', false, null, 10, '{}');"
                                         % (q(KEY), q(hold(1))), "ACS_SPEND_INVALID", "caps missing are refused"))
        if not execute(sql, "the ledger key"):
            return 1

        # ── the start rule, the team bucket, settle and release ────────────
        small = caps(total=690, quick=520, edit=140, reading=40, team=300)
        sql = M.as_user(EDITOR, answer(reserve(hold(1), "quick", 260, small), "a quick run's ceiling is held",
                                       "(r->>'ok')::boolean and (r->>'held_cents')::numeric = 260"))
        sql += expect(row(hold(1), "actor") + " = %s::uuid and %s = 'public'" % (q(EDITOR), row(hold(1), "bucket")),
                      "the hold is the caller's, in the public bucket")
        sql += M.as_user(EDITOR, answer(reserve(hold(1), "quick", 260, small), "the same hold key counts once",
                                        "(r->>'again')::boolean"))
        sql += M.as_user(EDITOR, answer(reserve(hold(2), "quick", 260, small), "a second quick run fits (520)",
                                        "(r->>'ok')::boolean"))
        sql += M.as_user(EDITOR, answer(reserve(hold(3), "quick", 1, small), "the quick limit is full",
                                        "not (r->>'ok')::boolean and r->>'scope' = 'quick' "
                                        "and (r->>'counted_cents')::numeric = 520"))
        sql += M.as_user(EDITOR, answer(reserve(hold(4), "edit", 140, small), "an edit fits its own limit",
                                        "(r->>'ok')::boolean"))
        sql += M.as_user(EDITOR, answer(reserve(hold(5), "reading", 40, small), "a reading would pass the total",
                                        "not (r->>'ok')::boolean and r->>'scope' = 'total'"))
        sql += M.as_user(OWNER, answer(reserve(hold(6), "designer", 300, small, team=True),
                                       "the team bucket has its own cap, outside the total",
                                       "(r->>'ok')::boolean"))
        sql += M.as_user(OWNER, answer(reserve(hold(7), "reading", 20, small, team=True), "and it is full at 300",
                                       "not (r->>'ok')::boolean and r->>'scope' = 'team'"))
        sql += M.as_user(EDITOR, answer(reserve(hold(8), "reading", 20, small), "the team spent nothing of the total",
                                        "(r->>'ok')::boolean"))
        sql += expect("(select count(*) from acs_private.acs_spend_holds where hold_key in (%s, %s, %s))=0"
                      % (q(hold(3)), q(hold(5)), q(hold(7))), "a refusal writes no row")
        # settle: measured, unknown, never below what was reported
        sql += M.as_user(EDITOR, answer(settle(hold(1), 94.25, small), "settled to its real cost",
                                        "r->>'basis' = 'measured' and (r->>'spent_cents')::numeric = 94.25"))
        sql += M.as_user(EDITOR, answer(reserve(hold(3), "quick", 165.75, small), "which frees the rest of the ceiling",
                                        "(r->>'ok')::boolean"))
        sql += M.as_user(EDITOR, answer(settle(hold(1), 1, small), "a measured settlement is final",
                                        "(r->>'again')::boolean and (r->>'spent_cents')::numeric = 94.25"))
        sql += M.as_user(EDITOR, answer(settle(hold(2), None, small), "an unknown cost keeps the held amount",
                                        "r->>'basis' = 'reserved' and (r->>'spent_cents')::numeric = 260"))
        sql += M.as_user(EDITOR, answer(settle(hold(2), 120, small), "until the measured cost corrects it",
                                        "r->>'basis' = 'measured' and (r->>'spent_cents')::numeric = 120"))
        sql += M.as_user(EDITOR, answer(release(hold(4)), "a call never sent is released",
                                        "r->>'state' = 'RELEASED'"))
        sql += M.as_user(EDITOR, answer(release(hold(1)), "a settled hold is not released",
                                        "(r->>'again')::boolean and r->>'state' = 'SETTLED'"))
        sql += M.as_user(EDITOR, answer(reserve(hold(9), "edit", 140, small), "a released hold counts nothing",
                                        "(r->>'ok')::boolean"))
        sql += M.as_user(EDITOR, answer(raise_(hold(9), 30, 0, small), "a reported spend", "(r->>'ok')::boolean"))
        sql += M.as_user(EDITOR, answer(release(hold(9)), "is never released to zero",
                                        "r->>'state' = 'SETTLED' and (r->>'spent_cents')::numeric = 30"))
        sql += M.as_user(EDITOR, answer(settle(hold(99), 5, small), "an unknown hold is answered, not created",
                                        "not (r->>'ok')::boolean"))
        if not execute(sql, "the start rule, settle and release"):
            return 1

        # ── the designer: raised during the run, settled at its end ────────
        d1, d2, d3 = ("dddddddd-0000-4000-8000-%012d" % n for n in range(1, 4))
        where = dict(zip((d1, d2, d3), PROJECTS))
        sql = ""
        for job, kind in ((d1, "designer"), (d2, "designer"), (d3, None)):
            checkpoint = "'{\"kind\":\"designer\"}'::jsonb" if kind else "null"
            sql += ("insert into public.acs_workspace_jobs(id,project_id,created_by,input_hash,worker_id,state,checkpoint) "
                    "values (%s,%s,%s,repeat('a',64),%s,'RUNNING',%s);"
                    % (q(job), q(where[job]), q(EDITOR), q("0000000a-0000-4000-8000-00000000000a"), checkpoint))
        jh = {job: "job:" + job for job in (d1, d2, d3)}
        sql += M.as_user(EDITOR, answer(reserve(jh[d1], "designer", 500, job=d1), "a design holds 500",
                                        "(r->>'ok')::boolean"))
        sql += M.as_user(EDITOR, answer(raise_(jh[d1], 650, 200), "a poll reads 650: held 850",
                                        "(r->>'held_cents')::numeric = 850"))
        sql += M.as_user(EDITOR, answer(raise_(jh[d1], 100, 200), "an earlier, lower figure never lowers it",
                                        "(r->>'held_cents')::numeric = 850"))
        sql += expect(row(jh[d1], "reported_cents") + " = 650", "the highest report is kept")
        sql += M.as_user(EDITOR, answer(settle(jh[d1], 600), "the end settles never below the reported 650",
                                        "(r->>'spent_cents')::numeric = 650"))
        # crash: the 3-hour release settles from progress.measure, or keeps the hold
        sql += M.as_user(EDITOR, answer(reserve(jh[d2], "designer", 500, job=d2), "a second design", "(r->>'ok')::boolean"))
        sql += M.as_user(EDITOR, answer(raise_(jh[d2], 300, 200), "reported 300", "(r->>'ok')::boolean"))
        sql += ("update public.acs_workspace_jobs set created_at = now() - interval '4 hours', progress = "
                "'{\"measure\":{\"v\":1,\"requests\":5,\"cost_usd\":8.125,\"unpriced_requests\":0}}' where id = %s;"
                % q(d2))
        sql += M.as_user(EDITOR, answer(reserve(jh[d3], "quick", 260, job=d3), "a quick run", "(r->>'ok')::boolean"))
        sql += ("update public.acs_workspace_jobs set created_at = now() - interval '40 minutes', progress = "
                "'{\"measure\":{\"v\":1,\"requests\":2,\"cost_usd\":0.4,\"unpriced_requests\":1}}' where id = %s;"
                % q(d3))
        sql += M.as_user(EDITOR, expect("public.acs_release_stale_job(%s) = 0" % q(where[d1]),
                                        "a design younger than 3 hours is not released"))
        sql += M.as_user(EDITOR, expect("public.acs_release_stale_job(%s) = 1 and public.acs_release_stale_job(%s) = 1"
                                        % (q(where[d2]), q(where[d3])), "the stale release frees both stale jobs"))
        sql += expect(row(jh[d2], "state") + " = 'SETTLED' and " + row(jh[d2], "basis") + " = 'measured' and "
                      + row(jh[d2], "spent_cents") + " = 500",
                      "a measure (8.125 USD) the server never vouched for settles no higher than the hold (500)")
        sql += expect(row(jh[d3], "state") + " = 'SETTLED' and " + row(jh[d3], "basis") + " = 'reserved' and "
                      + row(jh[d3], "spent_cents") + " = 260",
                      "a measure with an unpriced request keeps the quick run at its ceiling")
        if not execute(sql, "the designer and the stale release"):
            return 1

        # ── the dead-worker release ─────────────────────────────────────────
        e1, e2 = ("eeeeeeee-0000-4000-8000-%012d" % n for n in range(1, 3))
        worker = "0000000b-0000-4000-8000-00000000000b"
        sql = ""
        for job in (e1, e2):
            sql += ("insert into public.acs_workspace_jobs(id,project_id,created_by,input_hash,worker_id,state) "
                    "values (%s,%s,%s,repeat('a',64),%s,'%s');"
                    % (q(job), q(PROJECTS[4] if job == e1 else PROJECTS[5]), q(EDITOR), q(worker),
                       "RUNNING" if job == e1 else "FAILED"))
        sql += M.as_user(EDITOR, answer(reserve("job:" + e1, "edit", 140, job=e1), "an edit", "(r->>'ok')::boolean"))
        sql += ("update public.acs_workspace_jobs set progress = "
                "'{\"measure\":{\"v\":1,\"requests\":1,\"cost_usd\":0.31}}' where id = %s;" % q(e1))
        sql += M.as_user(EDITOR, expect("public.acs_release_dead_job(%s, %s, %s) = 1" % (q(PROJECTS[4]), q(e1), q(worker)),
                                        "the dead worker's job is released"))
        sql += expect(row("job:" + e1, "spent_cents") + " = 31 and " + row("job:" + e1, "basis") + " = 'measured'",
                      "and its hold settles at the measured 0.31 USD")
        sql += M.as_user(EDITOR, answer(reserve("job:" + e2, "edit", 140, job=e2), "a hold without a measure",
                                        "(r->>'ok')::boolean"))
        sql += ("update public.acs_workspace_jobs set state = 'RUNNING', finished_at = null where id = %s;" % q(e2))
        sql += M.as_user(EDITOR, expect("public.acs_release_dead_job(%s, %s, %s) = 1" % (q(PROJECTS[5]), q(e2), q(worker)),
                                        "is released"))
        sql += expect(row("job:" + e2, "spent_cents") + " = 140 and " + row("job:" + e2, "basis") + " = 'reserved'",
                      "and kept at its held amount, never zero")
        sql += expect(row(hold(3), "state") + " = 'HELD'", "a hold of no released job is untouched")
        if not execute(sql, "the dead-worker release"):
            return 1

        # ── the line (item 9): refused members wait in order, per path ──────
        A, B, C, D = CROWD[0], CROWD[1], CROWD[2], CROWD[3]
        line = caps(quick=260, edit=140)
        sql = "delete from acs_private.acs_spend_holds; delete from acs_private.acs_spend_queue;"
        sql += M.as_user(EDITOR, denied("perform (select count(*) from acs_private.acs_spend_queue);",
                                        "a member cannot read the line"))
        sql += M.as_user(A, answer(reserve(hold(30), "quick", 260, line), "A starts: the quick limit is full",
                                   "(r->>'ok')::boolean"))
        sql += M.as_user(B, answer(reserve(hold(31), "quick", 260, line), "B is refused by money: first in line",
                                   "not (r->>'ok')::boolean and r->>'scope' = 'quick' and (r->>'position')::int = 1"))
        sql += M.as_user(C, answer(reserve(hold(32), "quick", 260, line), "C waits behind B: second",
                                   "not (r->>'ok')::boolean and r->>'scope' = 'queue' and (r->>'position')::int = 2"))
        sql += M.as_user(B, answer(reserve(hold(33), "quick", 260, line), "B's new click keeps first place",
                                   "(r->>'position')::int = 1"))
        sql += M.as_user(C, answer(reserve(hold(34), "quick", 260, line), "C's new click keeps second place",
                                   "(r->>'position')::int = 2"))
        sql += expect("(select count(*) from acs_private.acs_spend_queue) = 2", "one place per member, not per click")
        sql += M.as_user(D, answer(reserve(hold(35), "edit", 140, line), "another path has no line: D's edit starts",
                                   "(r->>'ok')::boolean"))
        sql += M.as_user(OWNER, answer(reserve(hold(36), "quick", 260, line, team=True),
                                       "the owner/QA bucket has its own line", "(r->>'ok')::boolean"))
        sql += M.as_user(A, answer(release(hold(30)), "A's run is released: money for one run",
                                   "(r->>'ok')::boolean"))
        sql += M.as_user(C, answer(reserve(hold(37), "quick", 260, line), "C may not jump ahead of B",
                                   "not (r->>'ok')::boolean and r->>'scope' = 'queue' and (r->>'position')::int = 2"))
        sql += M.as_user(D, answer(reserve(hold(38), "quick", 260, line), "nor may a new member, third",
                                   "r->>'scope' = 'queue' and (r->>'position')::int = 3"))
        sql += expect("not exists (select 1 from acs_private.acs_spend_holds where hold_key in (%s, %s))"
                      % (q(hold(37)), q(hold(38))), "no hold is written for a member who waits")
        sql += M.as_user(B, answer(reserve(hold(39), "quick", 260, line), "B, first in line, starts",
                                   "(r->>'ok')::boolean"))
        sql += expect("not exists (select 1 from acs_private.acs_spend_queue where actor = %s::uuid)" % q(B),
                      "B left the line on starting")
        sql += M.as_user(C, answer(reserve(hold(40), "quick", 260, line), "C is first now, refused by money only",
                                   "r->>'scope' = 'quick' and (r->>'position')::int = 1"))
        sql += ("update acs_private.acs_spend_queue set seen_at = clock_timestamp() - interval '11 minutes' "
                "where actor = %s::uuid;" % q(C))
        sql += M.as_user(D, answer(reserve(hold(41), "quick", 260, line), "C's place lapsed after ten minutes: D is first",
                                   "r->>'scope' = 'quick' and (r->>'position')::int = 1"))
        sql += ("update acs_private.acs_spend_queue set day = day - 1;")
        sql += M.as_user(C, answer(reserve(hold(42), "quick", 260, line), "places of an earlier day lapse",
                                   "(r->>'position')::int = 1"))
        sql += expect("(select count(*) from acs_private.acs_spend_queue) = 1", "only C's new place is left")
        if not execute(sql, "line"):
            return 1

        # ── alerts at 50% and 80%, once per scope and day ──────────────────
        sql = "delete from acs_private.acs_spend_holds; delete from acs_private.acs_spend_queue; delete from acs_private.acs_spend_alerts;"
        alerting = caps(reading=40)
        sql += M.as_user(EDITOR, answer(reserve(hold(20), "reading", 20, alerting), "half the reading limit",
                                        "r->'alerts' = '[{\"scope\":\"reading\",\"threshold\":50,"
                                        "\"counted_cents\":20,\"cap_cents\":40}]'::jsonb"))
        sql += M.as_user(EDITOR, answer(reserve(hold(21), "reading", 20, alerting), "all of it: only the 80 per cent alert is new",
                                        "jsonb_array_length(r->'alerts') = 1 and r->'alerts'->0->>'threshold' = '80'"))
        sql += M.as_user(EDITOR, answer(release(hold(21)), "released", "(r->>'ok')::boolean"))
        sql += M.as_user(EDITOR, answer(reserve(hold(22), "reading", 20, alerting), "crossed again: no repeat",
                                        "jsonb_array_length(r->'alerts') = 0"))
        sql += expect("(select count(*) from acs_private.acs_spend_alerts) = 2", "two alert rows today")
        sql += "insert into acs_private.acs_admin_accounts(user_id) values (%s);" % q(OWNER)
        sql += M.as_user(OWNER, answer("public.acs_spend_status()", "the owner's page reads today's ledger",
                                       "(r->'counted'->>'reading')::numeric = 40 and jsonb_array_length(r->'alerts') = 2 "
                                       "and (r->>'writer_registered')::boolean and r->>'writer_sha256' = %s" % q(
                                           hashlib.sha256(KEY.encode()).hexdigest())))
        if not execute(sql, "alerts"):
            return 1

        # ── a server on a private socket: concurrency ──────────────────────
        port = "55447"
        log = open(Path(temp) / "server.log", "w")
        server = subprocess.Popen([str(binary / "postgres"), "-D", str(data), "-k", temp, "-p", port,
                                   "-c", "listen_addresses=", "-c", "max_connections=60"],
                                  stdout=log, stderr=log, cwd=temp, **as_owner)
        try:
            for _ in range(100):
                ready = subprocess.run([str(binary / "pg_isready"), "-h", temp, "-p", port],
                                       capture_output=True, text=True)
                if ready.returncode == 0:
                    break
                time.sleep(0.2)
            else:
                M.fail("PostgreSQL did not start on its private socket")
            psql = [str(binary / "psql"), "-X", "-q", "-A", "-t", "-v", "ON_ERROR_STOP=1",
                    "-h", temp, "-p", port, "-U", superuser, "-d", "postgres"]

            def member_sql(actor, body):
                return ("set role authenticated; select set_config('request.jwt.claim.sub', %s, false) is null;\n%s\n"
                        % (q(actor), body))

            def owner_value(sql):
                done = subprocess.run(psql, input=sql, capture_output=True, text=True, check=True)
                return done.stdout.strip().splitlines()[-1]

            def at_once(jobs, label, expected):
                M.count += 1
                files = []
                for n, sql in enumerate(jobs):
                    path = Path(temp) / ("job-%d.sql" % n)
                    path.write_text(sql, encoding="utf-8")
                    files.append(str(path))
                procs = [subprocess.Popen(psql + ["-f", path], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                          stderr=subprocess.PIPE, text=True) for path in files]
                answers = []
                for proc in procs:
                    out, err = proc.communicate(timeout=120)
                    if proc.returncode:
                        print("FAIL", label, err[-500:])
                        return False
                    answers.append(out.strip().splitlines()[-1])
                admitted = answers.count("true")
                if admitted != expected:
                    print("FAIL %s: %d admitted, %d expected" % (label, admitted, expected))
                    return False
                print("  PASS", label)
                return True

            def sums_within(cap, label):
                M.count += 1
                counted = json.loads(owner_value(
                    "select acs_private.acs_spend_counted((now() at time zone 'utc')::date)::text;"))
                over = {s: counted[s] for s in cap if float(counted[s]) > cap[s]}
                if over:
                    print("FAIL %s: %s over %s" % (label, over, cap))
                    return False
                print("  PASS", label)
                return True

            def one(n, actor, h, path, cents, cap, is_team=False):
                return member_sql(actor, "select (%s)->>'ok';" % reserve(h, path, cents, cap, team=is_team))

            owner_value("delete from acs_private.acs_spend_holds; delete from acs_private.acs_spend_queue; delete from acs_private.acs_spend_alerts; select 1;")
            clear_of_midnight()
            # Round 1: the path limits bind (total large). 20 calls, every path.
            round1 = caps(designer=1000, quick=520, edit=280, retry=260, reading=40, photo=96)
            plan = ([("designer", 500)] * 4 + [("quick", 260)] * 4 + [("edit", 140)] * 3 + [("retry", 260)] * 3
                    + [("reading", 20)] * 3 + [("photo", 48)] * 3)
            jobs = [one(n, CROWD[n], hold(100 + n), path, cents, round1) for n, (path, cents) in enumerate(plan)]
            if not at_once(jobs, "20 calls at once across six paths: each path admits exactly its limit (11)", 11):
                return 1
            if not sums_within(round1, "no path passed its limit"):
                return 1
            # Round 1's refused members took places in their paths' lines (item 9);
            # each round below starts with empty lines.
            owner_value("delete from acs_private.acs_spend_queue; select 1;")
            # Round 2: the total binds (paths large): 1000 cents left, 20 × 100.
            counted = float(owner_value("select acs_private.acs_spend_counted((now() at time zone 'utc')::date)->>'total';"))
            round2 = caps(total=counted + 1000)
            jobs = [one(n, CROWD[n], hold(200 + n), PATHS[n % 6], 100, round2) for n in range(20)]
            if not at_once(jobs, "20 calls at once: the total admits exactly its last 10", 10):
                return 1
            if not sums_within(round2, "the total was not passed"):
                return 1
            owner_value("delete from acs_private.acs_spend_queue; select 1;")
            # Round 3: the team bucket beside the public total.
            round3 = caps(total=counted + 1000 + 300, team=500)
            jobs = [one(n, CROWD[n], hold(300 + n), PATHS[n % 6], 100, round3, is_team=n % 2 == 0) for n in range(20)]
            if not at_once(jobs, "10 team and 10 public calls at once: 5 fit the team, 3 the total", 8):
                return 1
            if not sums_within(round3, "neither the team cap nor the total was passed"):
                return 1

            # Round 4 (item 9): the line under contention. The quick path is full; 20
            # members refused at once each take a distinct place, 1 to 20. Money for
            # one run comes free and all 20 try again at once: only the first in line
            # starts, and the others keep their places.
            owner_value("delete from acs_private.acs_spend_holds; delete from acs_private.acs_spend_queue; select 1;")
            line = caps(quick=260)
            owner_value(member_sql(EDITOR, "select (%s)->>'ok';" % reserve(hold(400), "quick", 260, line)))

            def placed(jobs, label):
                M.count += 1
                files = []
                for n, sql in enumerate(jobs):
                    path = Path(temp) / ("line-%d.sql" % n)
                    path.write_text(sql, encoding="utf-8")
                    files.append(str(path))
                procs = [subprocess.Popen(psql + ["-f", path], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                          stderr=subprocess.PIPE, text=True) for path in files]
                out = []
                for proc in procs:
                    got, err = proc.communicate(timeout=120)
                    if proc.returncode:
                        print("FAIL", label, err[-500:])
                        return None
                    out.append(got.strip().splitlines()[-1])
                print("  PASS", label)
                return out

            def place(n, h):
                return member_sql(CROWD[n], "select coalesce((%s)->>'position', 'ok');" % reserve(h, "quick", 260, line))
            first = placed([place(n, hold(410 + n)) for n in range(20)], "20 refused at once: each answer names a place")
            if first is None:
                return 1
            M.count += 1
            if sorted(first, key=lambda v: int(v) if v.isdigit() else 0) != [str(i) for i in range(1, 21)]:
                print("FAIL 20 refused at once take the places 1 to 20 exactly once each: %s" % first)
                return 1
            print("  PASS 20 refused at once take the places 1 to 20 exactly once each")
            head = CROWD[first.index("1")]
            owner_value(member_sql(EDITOR, "select (%s)->>'ok';" % release(hold(400))))
            again = placed([place(n, hold(440 + n)) for n in range(20)], "all 20 try again at once")
            if again is None:
                return 1
            M.count += 1
            if again.count("ok") != 1 or CROWD[again.index("ok")] != head:
                print("FAIL money for one run: only the first in line starts: %s (head %s)" % (again, head))
                return 1
            print("  PASS money for one run: only the first in line starts, nobody jumps ahead")
            # Each answer is the place at its own instant: one place less once the head
            # had started, the same place before. The line itself keeps the order.
            M.count += 1
            moved = [n for n in range(20) if first[n] != "1"
                     and int(again[n]) not in (int(first[n]) - 1, int(first[n]))]
            if moved:
                print("FAIL a waiting member's place moved by more than the head's start: %s" % moved)
                return 1
            print("  PASS each waiting member keeps its place, one less once the head started")
            M.count += 1
            order = owner_value("select string_agg(actor::text, ',' order by ticket) from acs_private.acs_spend_queue "
                                "where path = 'quick';").split(",")
            if order != [CROWD[n] for n in sorted(range(20), key=lambda n: int(first[n])) if first[n] != "1"]:
                print("FAIL the line keeps the 19 in their first order: %s" % order)
                return 1
            print("  PASS the line keeps the 19 others in their first order")

            owner_value("delete from acs_private.acs_spend_queue; select 1;")
            # The server's module against the real functions, as a member.
            os.environ.update(ACS_ENV="production", ACS_SPEND_LEDGER_KEY=KEY, ACS_DESIGNER_USER_IDS="*," + OWNER,
                              ACS_SPEND_CAP_TOTAL_CENTS="1000000", ACS_SPEND_CAP_QUICK_CENTS="1000000",
                              ACS_SPEND_CAP_READING_CENTS="1000000", ACS_SPEND_CAP_EDIT_CENTS="1000000")
            import acs_spend_ledger as L

            class MemberStore:
                def __init__(self, actor):
                    self.actor = actor

                def _request(self, method, path, payload=None, **kwargs):
                    assert method == "POST" and path.startswith("/rest/v1/rpc/acs_spend_"), path

                    def lit(v):
                        if v is None:
                            return "null"
                        if isinstance(v, bool):
                            return "true" if v else "false"
                        if isinstance(v, (int, float)):
                            return repr(v)
                        if isinstance(v, dict):
                            return jcaps(v)
                        return q(v)
                    args = ", ".join("%s => %s" % (k, lit(v)) for k, v in sorted(payload.items()))
                    return json.loads(owner_value(member_sql(self.actor, "select public.%s(%s);"
                                                             % (path.rsplit("/", 1)[1], args))))

            M.count += 1
            store = MemberStore(EDITOR)
            held = L.reserve(store, "job:cccccccc-0000-4000-8000-000000000001", "quick", EDITOR, 260)
            L.report(store, held["hold"], 90.5, 0, path="quick")
            L.settle(store, held["hold"], 80, path="quick")
            spent = owner_value("select spent_cents from acs_private.acs_spend_holds where hold_key = %s;"
                                % q(held["hold"]))
            mine = L.reserve(MemberStore(OWNER), "job:cccccccc-0000-4000-8000-000000000002", "reading", OWNER, 20)
            bucket = owner_value("select bucket from acs_private.acs_spend_holds where hold_key = %s;" % q(mine["hold"]))
            if float(spent) != 90.5 or not mine["team"] or bucket != "team" or held["team"]:
                print("FAIL the module's reserve/report/settle:", spent, mine, bucket)
                return 1
            print("  PASS the server's module reserves, reports and settles (never below 90.5 reported); "
                  "a listed account books to the team")
            M.count += 1
            os.environ["ACS_SPEND_CAP_READING_CENTS"] = "1"
            try:
                L.reserve(store, "job:cccccccc-0000-4000-8000-000000000003", "reading", EDITOR, 20)
                print("FAIL a full limit was not refused")
                return 1
            except L.Refused as exc:
                if exc.code != L.REFUSED or exc.scope != "reading" or exc.position != 1 \
                        or "أنت رقم 1 في الانتظار" not in str(exc):
                    print("FAIL refusal:", exc.code, exc.scope, exc.position, str(exc))
                    return 1
            os.environ["ACS_SPEND_LEDGER_KEY"] = "z" * 48
            try:
                L.reserve(store, "job:cccccccc-0000-4000-8000-000000000004", "quick", EDITOR, 260)
                print("FAIL an unregistered key was not refused")
                return 1
            except L.Unavailable as exc:
                if exc.code != L.UNAVAILABLE:
                    print("FAIL unavailable:", exc.code)
                    return 1
            print("  PASS a full limit is refused with its scope and the member's place in line; an unregistered key fails closed")
        finally:
            server.send_signal(signal.SIGINT)
            try:
                server.wait(timeout=60)
            except subprocess.TimeoutExpired:
                server.kill()
            log.close()
        print("ACS spend ledger: PASS (%d assertions; real PostgreSQL, synthetic users)" % M.count)
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
