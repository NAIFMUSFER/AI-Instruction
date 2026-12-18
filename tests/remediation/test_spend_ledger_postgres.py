#!/usr/bin/env python3
"""The money ledger of every paid path on real PostgreSQL (FB-02;
20261216120000_acs_spend_ledger.sql, 20261216130000_acs_spend_queue.sql,
20261216140000_acs_spend_extend.sql, 20261216150000_acs_spend_designer_steps.sql,
20261216160000_acs_spend_reserve_once.sql and 20261216170000_acs_spend_design_day_wait.sql).

Applies every migration in supabase/migrations to an isolated cluster with the
synthetic auth stubs of test_plan_rpc_membership_postgres, then, in single-user
mode (`postgres --single`):

  * privileges: the holds, alerts and writer tables are no member's; the
    helpers are no member's; the server's five functions are a signed-in
    member's only (never anon), SECURITY DEFINER with a fixed search_path;
    the watcher's four functions are anon's only (never a member's), with the
    ledger key;
  * the ledger key: without a registered key, or with another key, every write
    is refused (ACS_SPEND_REFUSED) and nothing is written;
  * the start rule per path and for the total; the owner/QA team bucket
    counts against neither and has its own cap; a hold key counts once;
  * settle to the measured cost (never below what was reported), unknown cost
    kept at the held amount, release only of a hold never reported;
  * a designer hold raised during the run (never lowered), settled at its end;
    after a crash, acs_release_stale_job (3 h) and acs_release_dead_job keep
    the job's hold at what it counts (never below the reported spend) and never
    read progress.measure, which the member's token writes (20261216170000);
    a live worker's measured end still corrects it;
  * alerts at 50% and 80%, once per scope and day;
  * the line of refused members (20261216130000_acs_spend_queue.sql): one place
    per member and path, kept across clicks; nobody starts ahead of a member
    waiting on the same path, even when money comes free; other paths and the
    team bucket are apart; a place lapses after two minutes without a retry,
    and at the end of the UTC day;
  * a job held as it goes (20261216140000_acs_spend_extend.sql): a hold grows
    only within its path's limit and the total (or the team cap), never
    lowers, and a hold no longer open does not grow;
  * a design started before the step rule, nobody watching it (no poll for
    ten minutes), counts at its session budget: it blocks a start a watched
    design allows, a poll brings it back to its spend and margin, and an
    unknown end settles at the budget;
  * a design in steps (20261216150000): its session cap is its hold, so it
    counts at its hold watched or not; a poll's margin stops at the cap; the
    request that crossed it is counted; a step grows the hold within the
    limits or is refused, the hold unchanged; a hold of an earlier day that
    must grow is checked on today's figure, all of it, and moves to today;
  * a hold key used again (20261216160000): only a hold still held on the same
    path and day is the same request sent twice; released, settled, of another
    path or of an earlier day it is refused, and nothing is held or booked;
  * the server's watcher (anon, with the key): it lists the open designs no
    poll touched for a while, with their running jobs' sessions, and raises,
    extends and settles designer holds only;
  * the owner's page: per path, the members waiting now and the places taken
    today; the designs counted at their budget;
  * a design waiting on the day's limit (20261216170000): its refused step
    records a wait to the next reset plus 60 minutes, never moved later; the
    3-hour rule leaves it while it waits and, once its wait has ended, until
    it is asked again; refused again then, it ends with DESIGNER_DAY_LIMIT; a
    design that resumed is stale 3 hours after the end of its wait.

Then the same cluster runs as a server on a private Unix socket (no TCP):

  * concurrent attempts to resume the same checkpoint commit once, and
    the receipt remains private even from another editor of the project;
  * 20 reserve calls at once across all six paths, from 20 connections, in
    three rounds where the path limits, the total and the team cap bind: each
    admits exactly what the caps leave, and no sum passes its cap;
  * the line under contention: 20 members refused at once take the places 1
    to 20; with money for one run, all 20 at once again: only the first starts
    and the line keeps the others' order;
  * 20 running jobs raising their holds at once, in three rounds where the
    path limit, the total and the team cap bind: each admits exactly what the
    caps leave, and no sum passes its cap;
  * acs_spend_ledger (the server's module) against the real functions with a
    member's token: reserve, report, extend, settle, release and refusal; the
    owner's page reads the real status;
  * the designs watcher of acs_designer_workspace after a restart (nothing in
    the process's memory), as anon against the real functions, with a fake
    provider that pauses sessions at their caps: it finds the paused design in
    the database and gives it its step, and a refused step leaves it paused;
  * 20 watcher steps at once: the designer limit admits exactly what it leaves.

Missing PostgreSQL is a FAILURE, never a skip.

    PG_BINDIR=/usr/lib/postgresql/16/bin python tests/remediation/test_spend_ledger_postgres.py
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import pwd
import shlex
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
WAITING = ["66666666-0000-4000-8000-%012d" % n for n in range(11, 14)]   # designs waiting on the day's limit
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


def extend(h, spent, need, cap=None, key=KEY):
    return "public.acs_spend_extend(%s, %s, %s, %s, %s)" % (q(key), q(h), spent, need, jcaps(cap or BIG))


def settle(h, cents, cap=None, key=KEY):
    return "public.acs_spend_settle(%s, %s, %s, %s)" % (q(key), q(h), "null" if cents is None else cents,
                                                      jcaps(cap or BIG))


def release(h, key=KEY):
    return "public.acs_spend_release(%s, %s)" % (q(key), q(h))


def watch(fn, h, *numbers, cap=None, key=KEY):
    """public.acs_spend_watch_<fn> (raise, extend: spent, margin or need; settle: cents)."""
    return "public.acs_spend_watch_%s(%s, %s, %s, %s)" % (
        fn, q(key) if key is not None else "null", q(h),
        ", ".join("null" if n is None else str(n) for n in numbers), jcaps(cap or BIG))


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


def literal(v):
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return repr(v)
    if isinstance(v, dict):
        return jcaps(v)
    return q(v)


def run_watcher(L, MemberStore, owner_value, at_once, sums_within, wa, wb, sessions, on):
    """The designs watcher of acs_designer_workspace against the real functions
    as the server runs it (anon, the ledger key, no member's token), after a
    restart, with a fake provider that pauses each session at its cap. 0 when
    every check passed."""
    os.environ.update(ACS_SPEND_LEDGER_KEY=KEY, ACS_DESIGNER_RESERVE_CENTS="500", ACS_DESIGNER_STEP_CENTS="500",
                      ACS_DESIGNER_SESSION_BUDGET_CENTS="2000", ACS_DESIGNER_DAILY_CAP_CENTS="4000",
                      ACS_DESIGNER_RESERVE_MARGIN_CENTS="200")
    import acs_designer_workspace as DW
    from designer_fake_api import BudgetAPI

    class AnonStore:
        """PostgREST as the server's watcher reaches it: the anon role."""
        acs_server = True

        def __init__(self):
            self.calls = []

        def _request(self, method, path, payload=None, **kwargs):
            assert method == "POST" and path.startswith("/rest/v1/rpc/acs_spend_watch_"), path
            name = path.rsplit("/", 1)[1]
            self.calls.append(name)
            args = ", ".join("%s => %s" % (k, literal(v)) for k, v in sorted(payload.items()))
            return json.loads(owner_value("set role anon;\nselect public.%s(%s);" % (name, args)))

    def held(job):
        return float(owner_value("select held_cents from acs_private.acs_spend_holds where hold_key = %s;"
                                 % q("job:" + job)))

    def quiet():
        owner_value("update acs_private.acs_spend_holds set updated_at = now() - interval '2 minutes' "
                    "where state = 'HELD'; select 1;")

    owner_value("delete from acs_private.acs_spend_holds; delete from acs_private.acs_spend_queue; select 1;")
    member = MemberStore(EDITOR)
    for job in (wa, wb):
        L.reserve(member, "job:" + job, "designer", EDITOR, DW.first_hold_cents(), job_id=job)
    api = BudgetAPI()
    sa, sb = sessions[wa], sessions[wb]
    api.open(sa, 500, on[wa], wa, actor=EDITOR)
    api.open(sb, 500, on[wb], wb, actor=EDITOR)
    while api.work(sa, 120):
        pass                                      # 600: paused at its cap of 500
    api.work(sb, 200)
    quiet()
    # A restart: nothing of either design in this process's memory.
    DW._LOCKS.clear()
    DW._LAST.clear()
    DW._MISSING.clear()
    store = AnonStore()
    M.count += 1
    counts = DW.watch_once(store=store, client=api.client(), quiet_s=60)
    if counts != {"raised": 1, "running": 1} or api.cap(sa) != 1100 or held(wa) != 1100 \
            or api.sessions[sa]["status"] != "running" or held(wb) != 500 or api.cap(sb) != 500 \
            or set(store.calls) - {"acs_spend_watch_designs", "acs_spend_watch_raise", "acs_spend_watch_extend"}:
        print("FAIL the watcher after a restart:", counts, api.cap(sa), held(wa), api.sessions[sa]["status"],
              held(wb), store.calls)
        return 1
    print("  PASS after a restart the watcher finds the paused design in the database, raises its hold to "
          "1100 and its session cap to the same; a running one keeps its hold within its cap")
    M.count += 1
    while api.work(sa, 120):
        pass                                      # 1200: paused again
    spent = api.cost(sa)
    quiet()
    os.environ["ACS_DESIGNER_DAILY_CAP_CENTS"] = "1700"
    try:
        counts = DW.watch_once(store=store, client=api.client(), quiet_s=60)
    finally:
        os.environ["ACS_DESIGNER_DAILY_CAP_CENTS"] = "4000"
    if counts != {"refused": 1, "running": 1} or api.cap(sa) != 1100 or api.sessions[sa]["status"] != "idle" \
            or held(wa) != spent or api.work(sa, 120) or api.cost(sa) != spent:
        print("FAIL a refused step:", counts, api.cap(sa), api.sessions[sa]["status"], held(wa), spent)
        return 1
    print("  PASS refused by the day's limit, the session stays paused at its cap and spends nothing more")
    M.count += 1
    quiet()
    counts = DW.watch_once(store=store, client=api.client(), quiet_s=60)
    if counts != {"raised": 1, "running": 1} or api.cap(sa) != spent + 500 or api.sessions[sa]["status"] != "running":
        print("FAIL room again:", counts, api.cap(sa), api.sessions[sa]["status"])
        return 1
    print("  PASS with room again, the next pass gives it its step and the work resumes")

    # 20 watcher steps at once, as the server's anon role: the designer limit
    # admits exactly what it leaves.
    owner_value("delete from acs_private.acs_spend_holds; select 1;")
    holds = [hold(900 + n) for n in range(20)]
    owner_value(("set role authenticated; select set_config('request.jwt.claim.sub', %s, false) is null;\n" % q(EDITOR))
                + "".join("select (%s)->>'ok';\n" % reserve(h, "designer", 100) for h in holds) + "select 1;")
    room = caps(designer=2000 + 500)
    steps = ["set role anon;\nselect (%s)->>'ok';\n" % watch("extend", h, 0, 150, cap=room) for h in holds]
    if not at_once(steps, "20 watcher steps at once (100 to 150): the designer limit admits exactly 10", 10):
        return 1
    if not sums_within(room, "no watcher step passed the designer limit"):
        return 1
    return 0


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

        # Bootstrap the fresh cluster in normal server mode. A cluster first
        # used via --single may give application tables OIDs below 16384.
        # PostgreSQL treats these as system objects and skips row security.
        ctl = [str(binary / "pg_ctl"), "-D", str(data), "-w"]
        options = "-c listen_addresses='' -k %s -p 55447" % shlex.quote(temp)
        subprocess.run(ctl + ["-l", str(Path(temp) / "init.log"), "-o", options, "start"],
                       check=True, cwd=temp, **as_owner)
        try:
            subprocess.run([str(binary / "psql"), "-X", "-q", "-v", "ON_ERROR_STOP=1", "-U", superuser,
                            "-h", temp, "-p", "55447", "-d", "postgres"], input=M.SETUP, text=True, check=True)
        finally:
            subprocess.run(ctl + ["-m", "fast", "stop"], check=True, cwd=temp, **as_owner)
        paths = list((M.ROOT / "supabase/migrations").glob("*.sql"))
        paths.sort(key=lambda p: (0, M.EARLY.index(p.name)) if p.name in M.EARLY else (1, p.name))
        for path in paths:
            if not execute(path.read_text(encoding="utf-8"), path.name):
                return 1
        fixtures = "insert into auth.users values %s;" % ",".join(
            "(%s)" % q(x) for x in [OWNER, EDITOR, VIEWER, STRANGER] + CROWD)
        for project in [PROJECT] + PROJECTS + WAITING:
            fixtures += "insert into public.acs_projects(id,owner_id,name) values (%s,%s,'Synthetic');" % (q(project), q(OWNER))
            fixtures += ("insert into public.acs_project_members(project_id,user_id,role) values (%s,%s,'editor');"
                         % (q(project), q(EDITOR)))
        if not execute(fixtures, "synthetic fixtures"):
            return 1
        clear_of_midnight()

        # ── privileges ─────────────────────────────────────────────────────
        sql = ""
        for role in ("public", "anon", "authenticated"):
            for table in ("acs_spend_holds", "acs_spend_alerts", "acs_spend_writer", "acs_spend_queue",
                          "acs_spend_queue_day"):
                sql += expect("not has_table_privilege(%s, 'acs_private.%s', 'select,insert,update,delete')"
                              % (q(role), table), "%s holds no privilege on acs_private.%s" % (role, table))
            for fn in ("acs_spend_key_ok(text)", "acs_spend_counted(date)", "acs_spend_note_alerts(date,jsonb)",
                       "acs_spend_settle_job(uuid,jsonb)", "acs_spend_lock()", "acs_spend_refuse_key(text)",
                       "acs_spend_caps_ok(jsonb)", "acs_spend_open_cents(text,numeric,numeric,timestamptz)"):
                sql += expect("not has_function_privilege(%s, 'acs_private.%s', 'execute')" % (q(role), fn),
                              "%s cannot execute acs_private.%s" % (role, fn.split("(")[0]))
        for fn in ("acs_spend_reserve(text,text,text,boolean,uuid,numeric,jsonb)",
                   "acs_spend_raise(text,text,numeric,numeric,jsonb)", "acs_spend_settle(text,text,numeric,jsonb)",
                   "acs_spend_release(text,text)", "acs_spend_status()",
                   "acs_spend_extend(text,text,numeric,numeric,jsonb)"):
            sql += expect("has_function_privilege('authenticated', 'public.%s', 'execute') and not "
                          "has_function_privilege('anon', 'public.%s', 'execute')" % (fn, fn),
                          "public.%s is a signed-in member's only" % fn.split("(")[0])
            sql += expect("(select prosecdef and proconfig::text like '%%search_path=pg_catalog%%' from pg_proc "
                          "where oid = 'public.%s'::regprocedure)" % fn,
                          "public.%s is SECURITY DEFINER with a fixed search_path" % fn.split("(")[0])
        for role in ("public", "anon", "authenticated"):
            sql += expect("not has_function_privilege(%s, 'acs_private.acs_spend_designer_hold(text)', 'execute')"
                          % q(role), "%s cannot execute acs_private.acs_spend_designer_hold" % role)
        for fn in ("acs_spend_watch_designs(text,integer)", "acs_spend_watch_raise(text,text,numeric,numeric,jsonb)",
                   "acs_spend_watch_extend(text,text,numeric,numeric,jsonb)",
                   "acs_spend_watch_settle(text,text,numeric,jsonb)"):
            sql += expect("has_function_privilege('anon', 'public.%s', 'execute') and not "
                          "has_function_privilege('authenticated', 'public.%s', 'execute')" % (fn, fn),
                          "public.%s is the server watcher's only (anon with the key)" % fn.split("(")[0])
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
        sql += M.as_user("", denied("perform %s;" % extend(hold(1), 0, 300), "nor extend with the member's function"),
                         role="anon")
        sql += M.as_user(EDITOR, denied("perform public.acs_spend_watch_designs(%s, 60);" % q(KEY),
                                        "a member cannot call the watcher's list"))
        sql += M.as_user(EDITOR, denied("perform %s;" % watch("extend", hold(1), 0, 300),
                                        "nor the watcher's step"))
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
        sql += M.as_user(EDITOR, refused("perform %s;" % extend(hold(1), 0, 300, key="x" * 48), "ACS_SPEND_REFUSED",
                                         "a raise with another key is refused"))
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
        # crash: the 3-hour release keeps the hold; progress.measure (written with
        # the member's token) is never read (20261216170000)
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
        sql += expect(row(jh[d2], "state") + " = 'SETTLED' and " + row(jh[d2], "basis") + " = 'reserved' and "
                      + row(jh[d2], "spent_cents") + " = 500",
                      "a measure (8.125 USD) the server never vouched for is not read: the hold (500) is kept")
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
        # the member's own token may write its running job's progress and read its worker id
        sql += M.as_user(EDITOR, "update public.acs_workspace_jobs set progress = "
                                 "'{\"measure\":{\"v\":1,\"requests\":1,\"cost_usd\":0.31}}' where id = %s;" % q(e1))
        sql += M.as_user(EDITOR, expect("(select worker_id::text from public.acs_workspace_jobs where id = %s) = %s"
                                        % (q(e1), q(worker)), "a member reads the worker id of its running job"))
        sql += expect("(select progress->'measure'->>'cost_usd' from public.acs_workspace_jobs where id = %s) = '0.31'"
                      % q(e1), "and writes a measure of its own")
        sql += M.as_user(EDITOR, expect("public.acs_release_dead_job(%s, %s, %s) = 1" % (q(PROJECTS[4]), q(e1), q(worker)),
                                        "the dead worker's job is released"))
        sql += expect(row("job:" + e1, "spent_cents") + " = 140 and " + row("job:" + e1, "basis") + " = 'reserved'",
                      "and its hold is kept (140): a measure the member could write (0.31 USD) is not read")
        sql += M.as_user(EDITOR, answer(settle("job:" + e1, 31), "a live worker's measured end still corrects it",
                                        "r->>'basis' = 'measured' and (r->>'spent_cents')::numeric = 31"))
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
        sql += ("update acs_private.acs_spend_queue set seen_at = clock_timestamp() - interval '90 seconds' "
                "where actor = %s::uuid;" % q(C))
        sql += M.as_user(D, answer(reserve(hold(44), "quick", 260, line), "C retried 90 seconds ago: C keeps first place",
                                   "r->>'scope' = 'queue' and (r->>'position')::int = 2"))
        sql += ("update acs_private.acs_spend_queue set seen_at = clock_timestamp() - interval '3 minutes' "
                "where actor = %s::uuid;" % q(C))
        sql += M.as_user(D, answer(reserve(hold(41), "quick", 260, line), "C's place lapsed after two minutes: D is first",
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

        # ── a job held as it goes: acs_spend_extend ─────────────────────────
        grow = caps(total=700, quick=500, team=300)
        sql = "delete from acs_private.acs_spend_holds; delete from acs_private.acs_spend_queue;"
        sql += M.as_user(EDITOR, answer(reserve(hold(50), "quick", 260, grow), "a quick run holds its first 260",
                                        "(r->>'ok')::boolean"))
        sql += M.as_user(EDITOR, answer(extend(hold(50), 100, 200, grow), "a need within the hold is answered at once",
                                        "(r->>'ok')::boolean and (r->>'held_cents')::numeric = 260 "
                                        "and jsonb_array_length(r->'alerts') = 0"))
        sql += expect(row(hold(50), "reported_cents") + " = 100", "and the spend so far is kept")
        sql += M.as_user(EDITOR, answer(extend(hold(50), 245, 400, grow), "the hold grows to 400 within the quick limit",
                                        "(r->>'ok')::boolean and (r->>'held_cents')::numeric = 400"))
        sql += M.as_user(EDITOR, answer(extend(hold(50), 400, 501, grow), "past the quick limit (500) it is refused",
                                        "not (r->>'ok')::boolean and r->>'scope' = 'quick' "
                                        "and (r->>'held_cents')::numeric = 400"))
        sql += M.as_user(EDITOR, answer(reserve(hold(51), "edit", 250, grow), "an edit takes 250 of the total",
                                        "(r->>'ok')::boolean"))
        sql += M.as_user(EDITOR, answer(extend(hold(50), 400, 460, grow), "then the total (700) refuses 460",
                                        "not (r->>'ok')::boolean and r->>'scope' = 'total' "
                                        "and (r->>'counted_cents')::numeric = 650"))
        sql += expect(row(hold(50), "held_cents") + " = 400 and " + row(hold(50), "updated_at")
                      + " is not null", "a refused raise changes nothing")
        sql += M.as_user(EDITOR, answer(extend(hold(50), 400, 450, grow), "450 fits the total exactly",
                                        "(r->>'ok')::boolean and (r->>'held_cents')::numeric = 450"))
        sql += M.as_user(OWNER, answer(reserve(hold(52), "quick", 260, grow, team=True), "a team run",
                                       "(r->>'ok')::boolean"))
        sql += M.as_user(OWNER, answer(extend(hold(52), 0, 300, grow), "grows within the team cap only, whatever the total",
                                       "(r->>'ok')::boolean and (r->>'held_cents')::numeric = 300"))
        sql += M.as_user(OWNER, answer(extend(hold(52), 0, 301, grow), "and is refused past it",
                                       "not (r->>'ok')::boolean and r->>'scope' = 'team'"))
        sql += M.as_user(EDITOR, answer(settle(hold(50), 380, grow), "settled at 380", "(r->>'ok')::boolean"))
        sql += M.as_user(EDITOR, answer(extend(hold(50), 380, 420, grow), "a settled hold does not grow",
                                        "not (r->>'ok')::boolean and r->>'scope' = 'hold' and r->>'state' = 'SETTLED'"))
        sql += M.as_user(EDITOR, answer(extend(hold(59), 0, 10, grow), "nor an unknown one",
                                        "not (r->>'ok')::boolean and r->>'scope' = 'hold'"))
        sql += M.as_user(EDITOR, refused("perform %s;" % extend(hold(51), 0, 0, grow), "ACS_SPEND_INVALID",
                                         "a need of nothing is invalid"))
        sql += M.as_user(EDITOR, refused("perform %s;" % extend(hold(51), -1, 10, grow), "ACS_SPEND_INVALID",
                                         "a negative spend is invalid"))
        sql += M.as_user(EDITOR, answer(extend(hold(51), 0, 260, caps(total=10000, edit=260)),
                                        "a raise past 80 per cent of a limit notes its alerts",
                                        "(r->>'ok')::boolean and r->'alerts' @> '[{\"scope\":\"edit\",\"threshold\":80}]'::jsonb"))
        if not execute(sql, "a job held as it goes"):
            return 1

        # ── a design started before the step rule, nobody watching it, ─────
        # counts at its session budget (max_cents 2000 above its hold).
        design = caps(designer=3000, designer_session=2000)
        today = "acs_private.acs_spend_counted((now() at time zone 'utc')::date)->>'designer'"
        sql = "delete from acs_private.acs_spend_holds;"
        sql += M.as_user(EDITOR, answer(reserve(hold(60), "designer", 500, design), "a design holds 500",
                                        "(r->>'ok')::boolean"))
        sql += expect(row(hold(60), "max_cents") + " = 2000", "carrying its session budget")
        sql += M.as_user(EDITOR, answer(reserve(hold(69), "quick", 260, design), "a quick run",
                                        "(r->>'ok')::boolean"))
        sql += expect(row(hold(69), "max_cents") + " is null", "carries none")
        sql += expect("(%s)::numeric = 500" % today, "watched, the design counts its hold")
        sql += ("update acs_private.acs_spend_holds set updated_at = now() - interval '11 minutes' where hold_key in (%s, %s);"
                % (q(hold(60)), q(hold(69))))
        sql += expect("(%s)::numeric = 2000" % today, "not raised for ten minutes, it counts its budget")
        sql += expect("(acs_private.acs_spend_counted((now() at time zone 'utc')::date)->>'quick')::numeric = 260",
                      "a quick run left alone counts its hold only")
        sql += M.as_user(EDITOR, answer(reserve(hold(61), "designer", 1500, design),
                                        "so a start a watched design allows (500 + 1500) is refused",
                                        "not (r->>'ok')::boolean and r->>'scope' = 'designer' "
                                        "and (r->>'counted_cents')::numeric = 2000"))
        sql += M.as_user(EDITOR, answer(raise_(hold(60), 640, 300, design), "a poll reads 640: held 940",
                                        "(r->>'held_cents')::numeric = 940"))
        sql += expect("(%s)::numeric = 940" % today, "the poll brings it back to its spend and margin")
        sql += M.as_user(EDITOR, answer(reserve(hold(61), "designer", 1500, design), "and the same start is allowed",
                                        "(r->>'ok')::boolean"))
        sql += ("update acs_private.acs_spend_holds set updated_at = now() - interval '11 minutes' where hold_key = %s;"
                % q(hold(60)))
        sql += M.as_user(EDITOR, answer(extend(hold(61), 0, 1600, design), "a raise counts the unwatched design at its budget",
                                        "not (r->>'ok')::boolean and r->>'scope' = 'designer' "
                                        "and (r->>'counted_cents')::numeric = 3500"))
        sql += M.as_user(OWNER, answer("public.acs_spend_status()", "the owner's page counts it as unwatched",
                                       "exists (select 1 from jsonb_array_elements(r->'rows') x where x->>'path' = 'designer' "
                                       "and (x->>'unwatched')::int = 1 and (x->>'open')::int = 2)"))
        sql += M.as_user(EDITOR, answer(settle(hold(60), None, design), "ended with no known cost: settled at its budget",
                                        "r->>'basis' = 'reserved' and (r->>'spent_cents')::numeric = 2000"))
        d4 = "dddddddd-0000-4000-8000-000000000004"
        sql += M.as_user(EDITOR, answer(reserve(hold(62), "designer", 500, caps(designer=100000, designer_session=2000),
                                                job=d4), "a design whose worker dies",
                                        "(r->>'ok')::boolean"))
        sql += ("update acs_private.acs_spend_holds set updated_at = now() - interval '11 minutes', reported_cents = 700 "
                "where hold_key = %s;" % q(hold(62)))
        sql += expect("acs_private.acs_spend_settle_job(%s::uuid, null) = 1" % q(d4), "is released by the database")
        sql += expect(row(hold(62), "spent_cents") + " = 2000 and " + row(hold(62), "basis") + " = 'reserved'",
                      "at its budget too, never below the reported 700")
        if not execute(sql, "a design nobody watches"):
            return 1

        # ── a design in steps (20261216150000): its session cap is its hold ──
        step = caps(designer=3000, designer_session=500)
        new_day = "(now() at time zone 'utc')::date"
        sql = "delete from acs_private.acs_spend_holds;"
        sql += M.as_user(EDITOR, answer(reserve(hold(80), "designer", 500, step), "a design starts at its first hold",
                                        "(r->>'ok')::boolean"))
        sql += expect(row(hold(80), "max_cents") + " = 500", "its session cap is that hold")
        sql += ("update acs_private.acs_spend_holds set updated_at = now() - interval '11 minutes' where hold_key = %s;"
                % q(hold(80)))
        sql += expect("(%s)::numeric = 500" % today, "nobody watching, it still counts its hold, not more")
        sql += M.as_user(OWNER, answer("public.acs_spend_status()",
                                       "the owner's page names the migration and counts it as no unwatched design",
                                       "r->>'migration' = '20261216170000' and exists (select 1 from "
                                       "jsonb_array_elements(r->'rows') x where x->>'path' = 'designer' "
                                       "and (x->>'unwatched')::int = 0 and (x->>'open')::int = 1)"))
        sql += M.as_user(EDITOR, answer(raise_(hold(80), 300, 400, step),
                                        "a poll at 300 with a margin of 400 stops at the session cap (500)",
                                        "(r->>'held_cents')::numeric = 500"))
        sql += M.as_user(EDITOR, answer(raise_(hold(80), 530, 400, step),
                                        "the request that crossed the cap is counted (530)",
                                        "(r->>'held_cents')::numeric = 530"))
        sql += M.as_user(EDITOR, answer(reserve(hold(81), "quick", 260, step), "a quick run", "(r->>'ok')::boolean"))
        sql += M.as_user(EDITOR, answer(raise_(hold(81), 100, 300, step),
                                        "a hold with no session cap is raised as before (400)",
                                        "(r->>'held_cents')::numeric = 400"))
        sql += M.as_user(EDITOR, answer(extend(hold(80), 530, 1030, step), "the next step: 1030",
                                        "(r->>'ok')::boolean and (r->>'held_cents')::numeric = 1030"))
        sql += ("update acs_private.acs_spend_holds set updated_at = now() - interval '11 minutes' where hold_key = %s;"
                % q(hold(80)))
        sql += expect("(%s)::numeric = 1030" % today, "nobody watching, a stepped design counts its hold")
        sql += M.as_user(EDITOR, answer(extend(hold(80), 1030, 1530, caps(designer=1200)),
                                        "a step past the designer limit is refused",
                                        "not (r->>'ok')::boolean and r->>'scope' = 'designer' "
                                        "and (r->>'counted_cents')::numeric = 1030"))
        sql += expect(row(hold(80), "held_cents") + " = 1030", "and the hold is unchanged")
        sql += M.as_user(EDITOR, answer(extend(hold(80), 1030, 1530, caps(total=1400)),
                                        "so is a step past the total", "r->>'scope' = 'total'"))
        sql += "update acs_private.acs_spend_holds set day = day - 1 where hold_key = %s;" % q(hold(80))
        sql += expect("(%s)::numeric = 0" % today, "a hold of yesterday is not in today's figure")
        sql += M.as_user(EDITOR, answer(extend(hold(80), 1030, 1530, caps(designer=1200)),
                                        "on a new day the step is checked on today's figure with all of it (1530)",
                                        "not (r->>'ok')::boolean and r->>'scope' = 'designer' "
                                        "and (r->>'day')::date = %s" % new_day))
        sql += expect(row(hold(80), "day") + " < " + new_day, "refused, it stays on its day")
        sql += M.as_user(EDITOR, answer(extend(hold(80), 1030, 1530, caps(designer=2000)), "granted, it moves to today",
                                        "(r->>'ok')::boolean and (r->>'held_cents')::numeric = 1530 "
                                        "and (r->>'day')::date = %s" % new_day))
        sql += expect("(%s)::numeric = 1530 and %s = %s" % (today, row(hold(80), "day"), new_day),
                      "and today's figure holds all of it")
        sql += M.as_user(EDITOR, answer(reserve(hold(82), "designer", 500, step), "another design",
                                        "(r->>'ok')::boolean"))
        sql += "update acs_private.acs_spend_holds set day = day - 1 where hold_key = %s;" % q(hold(82))
        sql += M.as_user(EDITOR, answer(extend(hold(82), 100, 400, step), "a hold that need not grow stays on its day",
                                        "(r->>'ok')::boolean and (r->>'day')::date < %s" % new_day))
        if not execute(sql, "a design in steps"):
            return 1

        # ── a hold key used again (20261216160000): only an open hold is the same request ──
        used = "not (r->>'ok')::boolean and r->>'scope' = 'hold' and r->>'state' = %s"
        sql = "delete from acs_private.acs_spend_holds;"
        sql += M.as_user(EDITOR, answer(reserve(hold(90), "quick", 260), "a quick run", "(r->>'ok')::boolean"))
        sql += M.as_user(EDITOR, answer(reserve(hold(90), "quick", 260), "sent twice, still held: the same request",
                                        "(r->>'again')::boolean and r->>'state' = 'HELD' and r->>'path' = 'quick'"))
        sql += M.as_user(EDITOR, answer(reserve(hold(90), "edit", 140), "the same key on another path is refused",
                                        used % "'HELD'" + " and r->>'path' = 'quick'"))
        sql += M.as_user(EDITOR, answer(release(hold(90)), "its start refused after the hold: released",
                                        "r->>'state' = 'RELEASED'"))
        sql += M.as_user(EDITOR, answer(reserve(hold(90), "quick", 260), "a released hold is never admitted again",
                                        used % "'RELEASED'" + " and r->>'again' is null"))
        sql += expect(row(hold(90), "state") + " = 'RELEASED' and " + row(hold(90), "held_cents") + " = 260",
                      "and the refusal changes nothing")
        sql += M.as_user(EDITOR, answer(reserve(hold(91), "quick", 260), "another run", "(r->>'ok')::boolean"))
        sql += M.as_user(EDITOR, answer(settle(hold(91), 120), "settled", "r->>'state' = 'SETTLED'"))
        sql += M.as_user(EDITOR, answer(reserve(hold(91), "quick", 260), "a settled hold is never admitted again",
                                        used % "'SETTLED'"))
        sql += expect(row(hold(91), "spent_cents") + " = 120", "its booking stays as it was")
        sql += M.as_user(EDITOR, answer(reserve(hold(92), "edit", 140), "an edit", "(r->>'ok')::boolean"))
        sql += "update acs_private.acs_spend_holds set day = day - 1 where hold_key = %s;" % q(hold(92))
        sql += M.as_user(EDITOR, answer(reserve(hold(92), "edit", 140), "a hold of an earlier day is not today's request",
                                        used % "'HELD'" + " and (r->>'day')::date < (now() at time zone 'utc')::date"))
        sql += expect("(select count(*) from acs_private.acs_spend_holds) = 3", "no refusal wrote a hold")
        sql += expect("not exists (select 1 from acs_private.acs_spend_queue where day = (now() at time zone 'utc')::date"
                      " and actor = %s::uuid)" % q(EDITOR), "nor a place in a line")
        if not execute(sql, "a hold key used again"):
            return 1

        # ── a design waiting on the day's limit (20261216170000) ─────────────
        x1, x2, x3 = ("e7e7e7e7-0000-4000-8000-%012d" % n for n in range(1, 4))
        wait_on = dict(zip((x1, x2, x3), WAITING))
        job_row = "(select %s from public.acs_workspace_jobs where id = %s)"
        released = lambda job: "public.acs_release_stale_job(%s)" % q(wait_on[job])
        next_reset = "(((now() at time zone 'utc')::date + 1)::timestamp + interval '60 minutes') at time zone 'utc'"
        sql = "delete from acs_private.acs_spend_holds;"
        for job in (x1, x2, x3):
            sql += ("insert into public.acs_workspace_jobs(id,project_id,created_by,input_hash,worker_id,state,checkpoint,"
                    "created_at) values (%s,%s,%s,repeat('a',64),%s,'RUNNING','{\"kind\":\"designer\"}'::jsonb,"
                    "now() - interval '4 hours');"
                    % (q(job), q(wait_on[job]), q(EDITOR), q("0000000e-0000-4000-8000-00000000000e")))
        tight = caps(designer=600, designer_session=500)
        sql += M.as_user(EDITOR, answer(reserve("job:" + x1, "designer", 500, tight, job=x1), "a design started 4 hours "
                                        "ago holds 500", "(r->>'ok')::boolean"))
        sql += M.as_user(EDITOR, answer(extend("job:" + x1, 500, 1000, tight),
                                        "its step is refused by the day's limit: it waits to the next reset plus 60 "
                                        "minutes", "not (r->>'ok')::boolean and r->>'scope' = 'designer' and "
                                        "(r->>'wait_until')::timestamptz = " + next_reset))
        sql += expect(row("job:" + x1, "refused_at") + " is not null and " + row("job:" + x1, "wait_until") + " = "
                      + next_reset, "the hold records the wait")
        sql += M.as_user(EDITOR, expect(released(x1) + " = 0", "a waiting design is not released by the 3-hour rule"))
        sql += ("update acs_private.acs_spend_holds set wait_until = now() - interval '1 minute', "
                "refused_at = now() - interval '2 hours' where hold_key = %s;" % q("job:" + x1))
        sql += M.as_user(EDITOR, expect(released(x1) + " = 0", "its wait ended, nobody asked again: left for the next "
                                        "poll or the watcher"))
        sql += M.as_user(EDITOR, answer(extend("job:" + x1, 500, 1000, tight), "refused again after its wait",
                                        "not (r->>'ok')::boolean and (r->>'wait_until')::timestamptz < now()"))
        sql += M.as_user(EDITOR, expect(released(x1) + " = 1", "then the stale rule ends it"))
        sql += expect(job_row % ("error_code", q(x1)) + " = 'DESIGNER_DAY_LIMIT' and " + job_row % ("state", q(x1))
                      + " = 'FAILED'", "with the day's limit as its reason")
        sql += expect(row("job:" + x1, "state") + " = 'SETTLED' and " + row("job:" + x1, "spent_cents") + " = 500",
                      "its hold settles at what it held: nothing more charged")
        room = caps(designer=1100, designer_session=500)
        sql += M.as_user(EDITOR, answer(reserve("job:" + x2, "designer", 500, room, job=x2), "another design",
                                        "(r->>'ok')::boolean"))
        sql += M.as_user(EDITOR, answer(extend("job:" + x2, 500, 1000, room), "refused its step",
                                        "not (r->>'ok')::boolean"))
        sql += M.as_user(EDITOR, answer(extend("job:" + x2, 500, 1000, caps(designer_session=500)),
                                        "given it when the limit has room", "(r->>'ok')::boolean"))
        sql += expect(row("job:" + x2, "refused_at") + " is null and " + row("job:" + x2, "wait_until") + " = "
                      + next_reset, "no longer waiting; the end of its wait is kept")
        sql += M.as_user(EDITOR, expect(released(x2) + " = 0", "started 4 hours ago, it resumed: the 3 hours count from "
                                        "the end of its wait"))
        sql += ("update acs_private.acs_spend_holds set wait_until = now() - interval '4 hours' where hold_key = %s;"
                % q("job:" + x2))
        sql += M.as_user(EDITOR, expect(released(x2) + " = 1", "3 hours after it, it is stale as before"))
        sql += expect(job_row % ("error_code", q(x2)) + " = 'PROVIDER_OUTCOME_UNKNOWN'", "with the usual reason")
        sql += M.as_user(EDITOR, answer(reserve("job:" + x3, "designer", 500, caps(designer=2100), job=x3),
                                        "a third design", "(r->>'ok')::boolean"))
        sql += M.as_user("", answer(watch("extend", "job:" + x3, 500, 1000, cap=caps(designer=2100)),
                                    "the watcher's step refused with no page open", "not (r->>'ok')::boolean and "
                                    "(r->>'wait_until')::timestamptz = " + next_reset), role="anon")
        sql += M.as_user(EDITOR, expect(released(x3) + " = 0", "records the wait too: not released"))
        sql += M.as_user(EDITOR, answer(reserve(hold(95), "quick", 260, caps(quick=300)), "a quick run", "(r->>'ok')::boolean"))
        sql += M.as_user(EDITOR, answer(extend(hold(95), 0, 600, caps(quick=300)), "refused its growth",
                                        "not (r->>'ok')::boolean and r->>'wait_until' is null"))
        sql += expect(row(hold(95), "wait_until") + " is null", "only a design waits")
        if not execute(sql, "a design waiting on the day's limit"):
            return 1

        # ── the server's watcher: anon with the ledger key, designs only ─────
        wa, wb, wc, wd, we = ("ffffffff-0000-4000-8000-%012d" % n for n in range(1, 6))
        sessions = {wa: "sesn_watchA0000001", wb: "sesn_watchB0000001", wc: "sesn_watchC0000001"}
        on = {wa: PROJECTS[1], wb: PROJECTS[5], wc: PROJECTS[2], wd: PROJECTS[3], we: PROJECTS[4]}
        sql = "delete from acs_private.acs_spend_holds;"
        for job in (wa, wb, wc, wd, we):
            checkpoint = ({"kind": "designer", "session_id": sessions[job]} if job in sessions
                          else {"kind": "designer"} if job == we else None)
            sql += ("insert into public.acs_workspace_jobs(id,project_id,created_by,input_hash,worker_id,state,checkpoint) "
                    "values (%s,%s,%s,repeat('a',64),%s,%s,%s);"
                    % (q(job), q(on[job]), q(EDITOR), q("0000000c-0000-4000-8000-00000000000c"),
                       q("FAILED" if job == wc else "RUNNING"),
                       "null" if checkpoint is None else jcaps(checkpoint)))
            sql += M.as_user(EDITOR, answer(reserve("job:" + job, "quick" if job == wd else "designer",
                                                    260 if job == wd else 500, step, job=job),
                                            "a hold for job %s" % job[-1], "(r->>'ok')::boolean"))
        sql += ("update acs_private.acs_spend_holds set updated_at = now() - interval '2 minutes' where hold_key <> %s;"
                % q("job:" + wb))
        listed = "public.acs_spend_watch_designs(%s, 60)" % q(KEY)
        sql += M.as_user("", answer(listed, "the watcher lists the one open design no poll touched for a minute, "
                                            "with its running job's session",
                                    "jsonb_array_length(r->'designs') = 1 and r->'designs'->0 @> %s"
                                    % jcaps({"hold": "job:" + wa, "job_id": wa, "project_id": on[wa],
                                             "session_id": sessions[wa], "held_cents": 500, "max_cents": 500})),
                         role="anon")
        for bad, label in (("x" * 48, "another key"), (None, "no key")):
            sql += M.as_user("", refused("perform public.acs_spend_watch_designs(%s, 60);"
                                         % ("null" if bad is None else q(bad)), "ACS_SPEND_REFUSED",
                                         "the watcher's list with %s is refused" % label), role="anon")
            sql += M.as_user("", refused("perform %s;" % watch("extend", "job:" + wa, 0, 900, key=bad),
                                         "ACS_SPEND_REFUSED", "the watcher's step with %s is refused" % label),
                             role="anon")
        sql += M.as_user("", refused("perform public.acs_spend_watch_designs(%s, 5);" % q(KEY), "ACS_SPEND_INVALID",
                                     "a quiet time under ten seconds is invalid"), role="anon")
        sql += M.as_user("", answer(watch("raise", "job:" + wd, 100, 300), "the watcher cannot raise a quick run",
                                    "not (r->>'ok')::boolean and r->>'scope' = 'hold'"), role="anon")
        sql += M.as_user("", answer(watch("extend", "job:" + wd, 100, 900), "nor extend it",
                                    "not (r->>'ok')::boolean and r->>'scope' = 'hold'"), role="anon")
        sql += M.as_user("", answer(watch("settle", "job:" + wd, 100), "nor settle it",
                                    "not (r->>'ok')::boolean and r->>'scope' = 'hold'"), role="anon")
        sql += expect(row("job:" + wd, "held_cents") + " = 260 and " + row("job:" + wd, "state") + " = 'HELD'",
                      "the quick run is untouched")
        sql += M.as_user("", answer(watch("raise", "job:" + wa, 300, 200), "the watcher raises a design within its cap",
                                    "(r->>'ok')::boolean and (r->>'held_cents')::numeric = 500"), role="anon")
        sql += M.as_user("", answer(watch("extend", "job:" + wa, 520, 1020), "and gives it its step",
                                    "(r->>'ok')::boolean and (r->>'held_cents')::numeric = 1020"), role="anon")
        sql += M.as_user("", refused("perform %s;" % watch("settle", "job:" + wa, None), "ACS_SPEND_INVALID",
                                     "the watcher settles a known cost only"), role="anon")
        sql += M.as_user("", answer(watch("settle", "job:" + wa, 640), "a design that ended settles at its cost",
                                    "r->>'state' = 'SETTLED' and (r->>'spent_cents')::numeric = 640"), role="anon")
        sql += ("update acs_private.acs_spend_holds set updated_at = now() - interval '2 minutes' where hold_key = %s;"
                % q("job:" + wb))
        sql += M.as_user("", answer(listed, "settled, it leaves the list; the waiting design joins it",
                                    "jsonb_array_length(r->'designs') = 1 and r->'designs'->0->>'job_id' = %s" % q(wb)),
                         role="anon")
        if not execute(sql, "the server's watcher"):
            return 1

        # ── the owner's page: each line, now and today ─────────────────────
        A, B = CROWD[0], CROWD[1]
        wait = caps(edit=140)
        sql = ("delete from acs_private.acs_spend_holds; delete from acs_private.acs_spend_queue; "
               "delete from acs_private.acs_spend_queue_day;")
        sql += M.as_user(EDITOR, answer(reserve(hold(70), "edit", 140, wait), "the edit limit is full", "(r->>'ok')::boolean"))
        sql += M.as_user(A, answer(reserve(hold(71), "edit", 140, wait), "A takes a place", "(r->>'position')::int = 1"))
        sql += M.as_user(B, answer(reserve(hold(72), "edit", 140, wait), "B takes the next", "(r->>'position')::int = 2"))
        sql += M.as_user(A, answer(reserve(hold(73), "edit", 140, wait), "A's retry keeps its place",
                                   "(r->>'position')::int = 1"))
        sql += M.as_user(OWNER, answer("public.acs_spend_status()", "two wait now, two places taken today",
                                       "r->'waiting' = '[{\"path\":\"edit\",\"bucket\":\"public\",\"now\":2,\"today\":2}]'::jsonb"))
        sql += ("update acs_private.acs_spend_queue set seen_at = clock_timestamp() - interval '3 minutes' where actor = %s::uuid;"
                % q(B))
        sql += M.as_user(OWNER, answer("public.acs_spend_status()", "B did not retry for two minutes: one waits now",
                                       "r->'waiting' = '[{\"path\":\"edit\",\"bucket\":\"public\",\"now\":1,\"today\":2}]'::jsonb"))
        sql += M.as_user(B, answer(reserve(hold(74), "edit", 140, wait), "B comes back: a new place, behind A",
                                   "(r->>'position')::int = 2"))
        sql += M.as_user(OWNER, answer("public.acs_spend_status()", "and today counts it again",
                                       "r->'waiting'->0->>'today' = '3' and r->'waiting'->0->>'now' = '2'"))
        if not execute(sql, "the owner's page: the lines"):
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

            # Verify receipt privacy on real connections. Finish the child
            # within its insert transaction so the one-RUNNING guard cannot
            # mask a missing one-resume constraint.
            import test_one_running_job_postgres as J
            project, parent = J.OTHER, J.JOBS[0]

            def finish(job):
                return "update public.acs_workspace_jobs set state='FAILED', finished_at=now() where id=%s;" % q(job)

            owner_value("insert into public.acs_projects(id,owner_id,name) values (%s,%s,'Synthetic');"
                        "insert into public.acs_project_members(project_id,user_id,role) values "
                        "(%s,%s,'editor'),(%s,%s,'viewer'); select 1;" %
                        (q(project), q(OWNER), q(project), q(EDITOR), q(project), q(VIEWER)))
            owner_value(member_sql(OWNER, J.insert(parent, project, OWNER, J.WORKER_A) + finish(parent)))
            if owner_value(member_sql(EDITOR, "select row_security_active('public.acs_workspace_jobs');")) != "t":
                M.fail("the job isolation checks require an RLS-enabled test table")
            attempts = []
            for child in J.JOBS[1:]:
                write = J.insert(child, project, OWNER, J.WORKER_B, resume=parent) + finish(child)
                attempts.append(member_sql(OWNER,
                    "do $t$ begin %s exception when unique_violation then "
                    "if sqlerrm not like '%%acs_workspace_jobs_one_resume%%' then raise; end if; end $t$;"
                    "select exists(select 1 from public.acs_workspace_jobs where id=%s)::text;" % (write, q(child))))
            if not at_once(attempts, "only one server commits a successor to a checkpoint", 1):
                return 1
            for actor, count in ((OWNER, "1"), (EDITOR, "0"), (VIEWER, "0"), (STRANGER, "0")):
                M.count += 1
                seen = owner_value(member_sql(actor, "select count(*) from public.acs_workspace_jobs "
                    "where project_id=%s and resume_command->>'resume_job_id'=%s;" % (q(project), q(parent))))
                if seen != count:
                    M.fail("the successor receipt must be visible only to its creator")
            print("  PASS owner sees one successor, editor, viewer and non-member see none")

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

            # Rounds 5 to 7: 20 running jobs raise their holds at once, as each asks
            # before its next request. Each admits exactly what the caps leave.
            owner_value("delete from acs_private.acs_spend_holds; delete from acs_private.acs_spend_queue; select 1;")

            def held_now(holds, path, cents, is_team=lambda n: False):
                body = "".join("select (%s)->>'ok';\n" % reserve(h, path(n), cents, team=is_team(n))
                               for n, h in enumerate(holds))
                answers = owner_value(member_sql(EDITOR, body) + "select 'done';")
                return answers == "done"

            def raising(holds, need, cap):
                return [member_sql(CROWD[n], "select (%s)->>'ok';" % extend(h, 0, need, cap)) for n, h in enumerate(holds)]

            five = [hold(500 + n) for n in range(20)]
            held_now(five, lambda n: "quick", 50)
            round5 = caps(quick=2000)
            if not at_once(raising(five, 150, round5), "20 raises at once (50 to 150): the quick limit admits exactly 10", 10):
                return 1
            if not sums_within(round5, "no raise passed the quick limit"):
                return 1
            six = [hold(600 + n) for n in range(20)]
            held_now(six, lambda n: ("edit", "retry", "reading", "quick")[n % 4], 20)
            counted = float(owner_value("select acs_private.acs_spend_counted((now() at time zone 'utc')::date)->>'total';"))
            round6 = caps(total=counted + 500)
            if not at_once(raising(six, 70, round6), "20 raises at once across paths: the total admits exactly 10", 10):
                return 1
            if not sums_within(round6, "no raise passed the total"):
                return 1
            seven = [hold(700 + n) for n in range(20)]
            held_now(seven, lambda n: "edit", 20, is_team=lambda n: n % 2 == 0)
            got = json.loads(owner_value("select acs_private.acs_spend_counted((now() at time zone 'utc')::date)::text;"))
            round7 = caps(total=float(got["total"]) + 250, team=float(got["team"]) + 150)
            if not at_once(raising(seven, 70, round7), "10 team and 10 public raises at once: 3 fit the team, 5 the total", 8):
                return 1
            if not sums_within(round7, "neither the team cap nor the total was passed by a raise"):
                return 1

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
                    args = ", ".join("%s => %s" % (k, literal(v)) for k, v in sorted(payload.items()))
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
            run = L.reserve(store, "job:cccccccc-0000-4000-8000-000000000005", "quick", EDITOR, 260)
            grown = L.extend(store, run["hold"], 240, 276.8, path="quick")
            os.environ["ACS_SPEND_CAP_QUICK_CENTS"] = "300"
            stopped = L.extend(store, run["hold"], 280, 316.8, path="quick")
            os.environ["ACS_SPEND_CAP_QUICK_CENTS"] = "1000000"
            design = L.reserve(store, "job:cccccccc-0000-4000-8000-000000000006", "designer", EDITOR, 500)
            budget = owner_value("select max_cents from acs_private.acs_spend_holds where hold_key = %s;"
                                 % q(design["hold"]))
            if not grown.get("ok") or float(grown["held_cents"]) != 276.8 or stopped.get("ok") \
                    or stopped.get("stop") != L.REFUSED or stopped.get("scope") != "quick" or float(budget) != 500:
                print("FAIL the module's extend:", grown, stopped, budget)
                return 1
            print("  PASS the server's module raises a running job's hold, is refused past the limit, "
                  "and a design's session budget is its first hold")
            M.count += 1
            owner_value("insert into acs_private.acs_admin_accounts(user_id) values (%s) on conflict do nothing; select 1;"
                        % q(OWNER))
            import acs_admin as ADMIN
            page = ADMIN.spend_section(MemberStore(OWNER), OWNER)
            if page["error"] is not None or "waiting_now" not in page["scopes"][0]:
                print("FAIL the owner's page against the real status:", page["error"])
                return 1
            print("  PASS the owner's page reads the real status (lines and unwatched designs)")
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
            if run_watcher(L, MemberStore, owner_value, at_once, sums_within, wa, wb, sessions, on) != 0:
                return 1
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
