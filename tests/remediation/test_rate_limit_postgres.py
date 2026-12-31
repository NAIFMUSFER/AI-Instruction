#!/usr/bin/env python3
"""The quick-request counters shared by every instance, on real PostgreSQL
(review 2026-11-30, finding #21; 20261201120000_acs_rate_limit_windows.sql).

Applies every migration in supabase/migrations to an isolated cluster with the
synthetic auth stubs of test_plan_rpc_membership_postgres, then, in single-user
mode (`postgres --single`):

  * privileges: the counters, the settings and the functions behind
    public.acs_rate_limit_check are no member's (no anon, no authenticated);
    anonymous callers and a token without a subject are refused;
  * the subject is the token's account: a call counts for its caller only,
    and no parameter names another subject;
  * a member's limits hold (8 generations an hour, 30 edits an hour), the
    server's lower limits are honoured and a higher one is held to the
    settings;
  * the limiter's order at fixed times (acs_private.acs_rate_limit_take): the
    platform's day read first and counted last, a refused member spending
    none of it; the hour starts again on the hour and the day at UTC
    midnight; Retry-After is the time to the window's end;
  * old windows are deleted a few at a time by later calls.

Then the same cluster runs as a server on a private Unix socket (no TCP):

  * atomicity: 24 connections of one member at once take exactly the hour's
    8 places, and 30 members at once exactly the platform's remaining places;
  * restart: acs_rate_limit.RateLimiter instances, each with its own empty
    memory, calling public.acs_rate_limit_check as the member: a new limiter
    keeps the count, a second instance shares it, where the process-local
    limiter alone would admit again.

Every refusal is checked by its own SQLSTATE. Never touches a configured
database. Missing PostgreSQL is a FAILURE, never a skip. On the schema before
20261201120000 the first check fails (no counters table).

    PG_BINDIR=/usr/lib/postgresql/16/bin python tests/remediation/test_rate_limit_postgres.py
"""
from __future__ import annotations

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
import acs_rate_limit as RL  # noqa: E402

A, B, C, D = M.OWNER, M.EDITOR, M.VIEWER, M.STRANGER
E = "77777777-7777-4777-8777-777777777777"           # the concurrent member
F = "88888888-8888-4888-8888-888888888888"           # the restarted member
CROWD = ["99999999-0000-4000-8000-%012d" % n for n in range(30)]
q = M.quote
CHECK = "public.acs_rate_limit_check"
TAKE = "acs_private.acs_rate_limit_take"


def expect(expr, label):
    return M.expect(expr, label.replace("'", "\u2019"))


def refused(statement, state, label):
    """``statement`` fails with exactly SQLSTATE ``state``."""
    M.count += 1
    label = label.replace("'", "\u2019")
    return ("do $t$ declare s text; begin begin %s exception when others then s := sqlstate; end; "
            "if s is distinct from %s then raise exception 'REGRESSION: %s (%%)', s; end if; "
            "raise notice 'PASS %s'; end $t$;" % (statement, q(state), label, label))


def calls(expr, times, label, allowed, scope=None, wait=None):
    """``expr`` called ``times`` times in one statement: ``allowed`` of them
    admitted, the last answer refused by ``scope`` (and waiting ``wait``)."""
    M.count += 1
    label = label.replace("'", "\u2019")
    last = ""
    if scope is not None:
        last = "or r->>'scope' is distinct from %s " % q(scope)
        last += ("or (r->>'retry_after')::int not between 1 and 86400 " if wait is None
                 else "or (r->>'retry_after')::int <> %d " % wait)
    return ("do $t$ declare r jsonb; n int := 0; begin for i in 1..%d loop r := %s; "
            "if (r->>'allowed')::boolean then n := n + 1; end if; end loop; "
            "if n <> %d %sthen raise exception 'ASSERT: %s (%% admitted, last %%)', n, r; end if; "
            "raise notice 'PASS %s'; end $t$;" % (times, expr, allowed, last, label, label))


def take(subject, kind, at, gen_hour=8, gen_day=25, edit_hour=30, global_day=400):
    return "%s(%s, %s, %d, %d, %d, %d, %s::timestamptz)" % (
        TAKE, q(subject), q(kind), gen_hour, gen_day, edit_hour, global_day, q(at))


def hits(name, subject, start=None):
    where = "limit_name = %s and subject = %s" % (q(name), q(subject))
    if start is not None:
        where += " and window_start = %s::timestamptz" % q(start)
    return "(select coalesce(max(hits), 0) from acs_private.acs_rate_limit_windows where %s)" % where


def clear_of_boundary(margin=20):
    """Wait past an hour's end when it is near: the server checks run on now()."""
    while 3600 - time.time() % 3600 < margin:
        time.sleep(1)


def main():
    binary = M.bindir()
    owner = M.cluster_owner()
    as_owner = ({} if owner is None else {"user": owner.pw_uid, "group": owner.pw_gid, "extra_groups": []})
    superuser = owner.pw_name if owner is not None else pwd.getpwuid(os.geteuid()).pw_name
    base = None if owner is None else ("/var/tmp" if os.path.isdir("/var/tmp") else "/tmp")
    with tempfile.TemporaryDirectory(prefix="acs-rate-limit-", dir=base) as temp:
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
        if not execute("insert into auth.users values %s;" % ",".join(
                "(%s)" % q(x) for x in [A, B, C, D, E, F] + CROWD), "synthetic users"):
            return 1

        # Repeat the ceiling migration on an older setting and a tighter one.
        migration = (M.ROOT / "supabase/migrations/20261228180000_acs_shared_daily_ceiling.sql").read_text()
        settings = "acs_private.acs_rate_limit_settings"
        sql = expect(f"(select global_day from {settings} where id) = 100",
                     "the shared daily default is 100")
        sql += "begin;\n"
        for value, ceiling in ((400, 100), (100, 100), (31, 31)):
            sql += f"update {settings} set global_day={value} where id;\n" + migration
            sql += expect(f"(select global_day from {settings} where id) = {ceiling}",
                          f"migration turns {value} into {ceiling} without raising a tighter ceiling")
        if not execute(sql + "rollback;", "daily ceiling migration"):
            return 1

        # ── privileges ─────────────────────────────────────────────────────
        sql = expect("to_regclass('acs_private.acs_rate_limit_windows') is not null",
                       "the counters table exists")
        for role in ("public", "anon", "authenticated"):
            for table in ("acs_rate_limit_windows", "acs_rate_limit_settings"):
                sql += expect("not has_table_privilege(%s, 'acs_private.%s', 'select,insert,update,delete')"
                                % (q(role), table), "%s holds no privilege on acs_private.%s" % (role, table))
            for fn in ("acs_rate_limit_take(text,text,integer,integer,integer,integer,timestamptz)",
                       "acs_rate_limit_hit(text,text,integer,integer,boolean,timestamptz)"):
                sql += expect("not has_function_privilege(%s, 'acs_private.%s', 'execute')" % (q(role), fn),
                                "%s cannot execute acs_private.%s" % (role, fn.split("(")[0]))
        sql += expect("has_function_privilege('authenticated', '%s(text,integer,integer,integer,integer)', 'execute')"
                        " and not has_function_privilege('anon', '%s(text,integer,integer,integer,integer)', 'execute')"
                        % (CHECK, CHECK), "the server's call is a signed-in member's only")
        sql += expect("(select prosecdef and proconfig::text like '%%search_path=pg_catalog%%' from pg_proc "
                        "where oid = '%s(text,integer,integer,integer,integer)'::regprocedure)" % CHECK,
                        "it is SECURITY DEFINER with a fixed search_path")
        sql += expect("not exists (select 1 from pg_proc where proname = 'acs_rate_limit_check' "
                        "and 'p_subject' = any(coalesce(proargnames, '{}')))",
                        "no parameter names a subject")
        sql += M.as_user(A, refused("perform %s('gen');" % CHECK, "42501", "an anonymous caller is refused"),
                         role="anon")
        sql += M.as_user("", refused("perform %s('gen');" % CHECK, "42501", "a token without a subject is refused"))
        sql += M.as_user(A, refused("perform (select count(*) from acs_private.acs_rate_limit_windows);", "42501",
                                    "a member cannot read the counters"))
        sql += M.as_user(A, refused("insert into acs_private.acs_rate_limit_windows values "
                                    "('gen_hour', %s, now(), 0);" % q("actor:" + A), "42501",
                                    "a member cannot write the counters"))
        sql += M.as_user(A, refused("perform (select gen_hour from acs_private.acs_rate_limit_settings);", "42501",
                                    "nor read the settings"))
        sql += M.as_user(A, refused("perform %s;" % take("actor:" + B, "gen", "2026-12-01 10:00+00"), "42501",
                                    "nor count for another subject through the private function"))
        sql += M.as_user(A, refused("perform %s('draw');" % CHECK, "22023", "an unknown kind is refused"))
        if not execute(sql, "privileges"):
            return 1

        # ── a member's limits, through the server's call ──────────────────
        clear_of_boundary(60)                            # these checks run on now()
        sql = M.as_user(A, calls("%s('gen', 8, 25, 30, 400)" % CHECK, 9,
                                 "a member's 9th generation in the hour is refused", 8, "gen_hour"))
        sql += expect("%s = 8 and %s = 8" % (hits("gen_hour", "actor:" + A), hits("gen_day", "actor:" + A)),
                        "the counts are the caller's own subject ('actor:' || auth.uid())")
        sql += M.as_user(B, calls("%s('gen', 8, 25, 30, 400)" % CHECK, 1,
                                  "another member's hour is untouched", 1))
        sql += M.as_user(A, calls("%s('edit', 8, 25, 30, 400)" % CHECK, 31,
                                  "edits have their own 30 an hour", 30, "edit_hour"))
        sql += M.as_user(C, calls("%s('gen', 1000, 1000, 1000, 100000)" % CHECK, 9,
                                  "a higher limit asked is held to the settings", 8, "gen_hour"))
        sql += M.as_user(D, calls("%s('gen', 2, 25, 30, 400)" % CHECK, 3,
                                  "the server's lower limit is honoured", 2, "gen_hour"))
        sql += M.as_user(D, calls("%s('gen')" % CHECK, 7,
                                  "no limit passed: the settings", 6, "gen_hour"))
        sql += expect("not exists (select 1 from acs_private.acs_rate_limit_windows where subject not in "
                        "('ALL', %s))" % ", ".join(q("actor:" + x) for x in (A, B, C, D)),
                        "no row for any other subject")
        sql += expect("%s = 8 + 1 + 30 + 8 + 8" % hits("global_day", "ALL"),
                        "the platform's day counts every admitted request once, and no refused one")
        if not execute(sql, "a member's limits"):
            return 1

        # ── the limiter's order and the windows, at fixed times ───────────
        day = "2026-12-01 00:00+00"
        sql = calls(take("s1", "gen", "2026-12-01 10:30:00+00", gen_hour=2, gen_day=3), 3,
                    "the hour's refusal waits until the hour ends", 2, "gen_hour", 1800)
        sql += calls(take("s1", "gen", "2026-12-01 10:59:59+00", gen_hour=2, gen_day=3), 1,
                     "a second before the hour ends: still refused, 1 s to wait", 0, "gen_hour", 1)
        sql += calls(take("s1", "gen", "2026-12-01 11:00:00+00", gen_hour=2, gen_day=3), 1,
                     "on the hour the hour starts again", 1)
        sql += calls(take("s1", "gen", "2026-12-01 11:00:00+00", gen_hour=2, gen_day=3), 1,
                     "the day kept counting: refused until UTC midnight", 0, "gen_day", 13 * 3600)
        sql += expect("%s = 2 and %s = 3" % (hits("gen_hour", "s1", "2026-12-01 11:00+00"),
                                               hits("gen_day", "s1", day)),
                        "as in the server's own check, an hour passed counts even when the day refuses")
        sql += calls(take("s1", "gen", "2026-12-02 00:00:00+00", gen_hour=2, gen_day=3), 1,
                     "at UTC midnight the day starts again", 1)
        at = "2026-12-01 12:00:00+00"
        sql += "insert into acs_private.acs_rate_limit_windows values ('global_day','ALL',%s::timestamptz,0) " \
               "on conflict do nothing;" % q(day)
        base = "(select hits from acs_private.acs_rate_limit_windows where limit_name='global_day' " \
               "and subject='ALL' and window_start=%s::timestamptz)" % q(day)
        sql += ("do $t$ declare g int := %s; r jsonb; n int := 0; begin "
                "for i in 1..4 loop r := %s(('g' || i)::text, 'gen', 8, 25, 30, g + 3, %s::timestamptz); "
                "if (r->>'allowed')::boolean then n := n + 1; end if; end loop; "
                "if n <> 3 or r->>'scope' <> 'global_day' or (r->>'retry_after')::int <> 12 * 3600 "
                "or exists (select 1 from acs_private.acs_rate_limit_windows where subject = 'g4') "
                "or %s <> g + 3 then raise exception 'ASSERT: the platform day (%%, %%)', n, r; end if; "
                "r := %s('h1', 'gen', 1, 25, 30, g + 100, %s::timestamptz); "
                "r := %s('h1', 'gen', 1, 25, 30, g + 100, %s::timestamptz); "
                "if r->>'scope' <> 'gen_hour' or %s <> g + 4 then raise exception 'ASSERT: refused spend'; end if; "
                "raise notice 'PASS the platform day is read first and counted last: a refused member spends "
                "none of it'; end $t$;" % (base, TAKE, q(at), base, TAKE, q(at), TAKE, q(at), base))
        M.count += 1
        sql += refused("perform %s;" % take("s2", "gen", at, gen_hour=0), "22023", "a limit below 1 is refused")
        if not execute(sql, "the order and the windows"):
            return 1

        # ── old windows go a few at a time ────────────────────────────────
        sql = ("insert into acs_private.acs_rate_limit_windows select 'gen_hour', 'old' || n, "
               "'2026-11-28 00:00+00'::timestamptz, 1 from generate_series(1, 40) n;"
               "insert into acs_private.acs_rate_limit_windows values "
               "('gen_day', 'recent', '2026-11-30 12:00+00', 1);")
        sql += calls(take("p1", "edit", "2026-12-01 10:00+00"), 1, "a later call", 1)
        sql += expect("(select count(*) from acs_private.acs_rate_limit_windows where subject like 'old%%') = 8",
                        "deletes 32 windows two days old")
        sql += calls(take("p1", "edit", "2026-12-01 10:00+00"), 1, "the next call", 1)
        sql += expect("not exists (select 1 from acs_private.acs_rate_limit_windows where subject like 'old%%') "
                        "and exists (select 1 from acs_private.acs_rate_limit_windows where subject = 'recent')",
                        "deletes the rest, and keeps a window younger than two days")
        if not execute(sql, "pruning"):
            return 1

        # ── a server on a private socket: concurrency and restarts ────────
        port = "55441"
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
                # Each connection reads its own file, so all of them start before
                # any is waited on (no stdin left to flush on any Python version).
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

            clear_of_boundary()
            one = member_sql(E, "select (%s('gen', 1000, 1000, 1000, 100000))->>'allowed';" % CHECK)
            if not at_once([one] * 24, "24 connections of one member at once take exactly the hour's 8", 8):
                return 1
            count = owner_value("select %s;" % hits("gen_hour", "actor:" + E))
            if count != "8":
                print("FAIL the counter holds %s, not 8" % count)
                return 1
            g = int(owner_value("select (select coalesce(max(hits), 0) from acs_private.acs_rate_limit_windows "
                                "where limit_name = 'global_day' and subject = 'ALL' and window_start = "
                                "to_timestamp(floor(extract(epoch from now()) / 86400) * 86400));"))
            crowd = [member_sql(x, "select (%s('gen', 8, 25, 30, %d))->>'allowed';" % (CHECK, g + 10)) for x in CROWD]
            if not at_once(crowd, "30 members at once take exactly the platform day's last 10 places", 10):
                return 1

            class MemberStore:
                """The member's store: public.acs_rate_limit_check with their own token."""

                def __init__(self, actor):
                    self.actor_id = actor

                def _request(self, method, path, payload=None, **kwargs):
                    if method != "POST" or path != RL.SHARED_PATH:
                        raise AssertionError(path)
                    args = ", ".join("%s => %s" % (k, q(v) if isinstance(v, str) else int(v))
                                     for k, v in sorted(payload.items()))
                    return json.loads(owner_value(member_sql(self.actor_id, "select %s(%s);" % (CHECK, args))))

            def instance():
                return RL.RateLimiter(backend=RL.MemoryBackend(), limits=dict(RL.DEFAULT_LIMITS, gen_day=3),
                                      fail_policy=RL.FAIL_CLOSED)

            while 86400 - time.time() % 86400 < 30:      # the day's window must not turn mid-check
                time.sleep(1)
            subject = "actor:" + F
            first = instance()
            results = [first.check(subject, "gen", store=MemberStore(F))["allowed"] for _ in range(2)]
            restarted = instance()                       # the process restarts: memory empty
            results += [restarted.check(subject, "gen", store=MemberStore(F)) for _ in range(2)]
            second = instance()                          # another instance beside it
            other = second.check(subject, "gen", store=MemberStore(F))
            alone = instance().check(subject, "gen")     # witness: memory alone admits again
            M.count += 1
            kept = (results[:2] == [True, True] and results[2]["allowed"] and not results[3]["allowed"]
                    and results[3]["scope"] == RL.SCOPE_GEN_DAY)
            shared = not other["allowed"] and other["scope"] == RL.SCOPE_GEN_DAY
            if not (kept and shared and alone["allowed"]):
                print("FAIL restart:", results, other, alone)
                return 1
            print("  PASS a restarted limiter keeps the day's count of 3, and a second instance shares it")
            health = RL.health_status(limiter=restarted, env={})
            M.count += 1
            if (health["store"], health["shared"]["state"]) != ("postgres", RL.SHARED_ACTIVE) \
                    or "PROCESS_LOCAL_RATE_LIMIT" in health["warnings"]:
                print("FAIL health:", health)
                return 1
            print("  PASS /health says the counts live in postgres")
        finally:
            server.send_signal(signal.SIGINT)
            try:
                server.wait(timeout=60)
            except subprocess.TimeoutExpired:
                server.kill()
            log.close()
        print("ACS rate limit windows: PASS (%d assertions; real PostgreSQL, synthetic users)" % M.count)
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
