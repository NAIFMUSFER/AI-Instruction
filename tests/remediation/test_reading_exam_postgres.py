#!/usr/bin/env python3
"""The exam of the reading on real PostgreSQL (20261229150000_acs_reading_exam.sql and the later
20270101090000_acs_reading_exam_ceiling.sql).

On every migration applied to an isolated, socket-less cluster (the harness of
test_plan_rpc_membership_postgres, synthetic users): only a listed account with
the server's key reads or writes; a request leaves once and never past the
ceiling; what each record counts; a text is asked again only when the service
took nothing. Missing PostgreSQL is a FAILURE, never a skip.

    PG_BINDIR=/usr/lib/postgresql/16/bin python tests/remediation/test_reading_exam_postgres.py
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
from test_admin_report_postgres import refused  # noqa: E402

KEY = "synthetic-ledger-key-0123456789abcdef"
STATE = "public.acs_reading_exam(%s)" % M.quote(KEY)
q = M.quote


def write(place, record, key=KEY, exam="one"):
    return "public.acs_reading_exam_write(%s,%s,%d,%s::jsonb)" % (q(key), q(exam), place, q(json.dumps(record)))


def sent(worst=8.0, id="a"):
    return {"state": "sent", "id": id, "worst_cents": worst}


def done(worst=8.0, cents=None, error=None, raw="{}", id="a"):
    return {"state": "done", "id": id, "worst_cents": worst, "raw": None if error else raw,
            "usage": None if cents is None else {"cents": cents}, "seconds": 1.0, "error": error}


def checks():
    owner = lambda expr, label: M.as_user(M.OWNER, M.expect(expr, label))
    ok = lambda place, record, label: owner("%s = '{\"ok\": true}'::jsonb" % write(place, record), label)
    no = lambda place, record, why, label: owner("%s->>'why' = %s" % (write(place, record), q(why)), label)
    state = lambda label, **now: owner(" and ".join("(%s->>%s)::numeric = %s" % (STATE, q(k), v) for k, v in now.items()), label)
    following = lambda place, label: owner("(%s->'next'->>'place')::int = %d" % (STATE, place), label)
    sql = "insert into acs_private.acs_spend_writer(id, key_sha256) values (true, %s);" % q(hashlib.sha256(KEY.encode()).hexdigest())
    sql += "insert into acs_private.acs_reading_exam(exam, place, words) select 'one', n, 'text ' || n from generate_series(1, 6) n;"
    # who
    sql += M.as_user(M.OWNER, refused(STATE, "an account not in the list is refused, with the key"))
    sql += "insert into acs_private.acs_admin_accounts(user_id) values (%s);" % q(M.OWNER)
    for who, role, label in ((M.EDITOR, "authenticated", "a member"), ("", "anon", "anon")):
        sql += M.as_user(who, refused(STATE, label + " reads nothing"), role=role)
        sql += M.as_user(who, refused(write(1, sent()), label + " writes nothing"), role=role)
    sql += M.as_user(M.OWNER, refused("public.acs_reading_exam('another-key-0123456789abcdef-0123456789')", "his browser has no key", "ACS_SPEND_REFUSED"))
    sql += M.as_user(M.OWNER, refused(write(1, sent(), key="another-key-0123456789abcdef-0123456789"), "and writes nothing", "ACS_SPEND_REFUSED"))
    # one text after the other
    sql += state("six texts wait, nothing is spent", texts=6, read=0, waiting=6, spent_cents=0, ceiling_cents=1150)
    sql += following(1, "the first is next") + ok(1, sent(), "its request may leave")
    sql += state("on its way it counts at the most it can cost", waiting=5, read=0, spent_cents=8)
    sql += no(1, sent(), "taken", "it may not leave twice") + ok(1, done(cents=3.5), "its answer is kept")
    sql += state("and counts at what it cost", waiting=5, read=1, spent_cents=3.5)
    sql += no(1, done(cents=0), "taken", "an answer is kept once") + no(1, sent(), "taken", "an answered text is never asked again")
    sql += no(2, done(cents=1), "taken", "no answer without its request")
    sql += ok(2, sent(), "the second leaves") + ok(2, done(error={"code": "X", "sent": False}), "and was not taken")
    sql += state("so it costs nothing and waits", waiting=5, read=1, spent_cents=3.5) + following(3, "after those not asked yet")
    sql += ok(2, sent(id="b"), "it leaves again")
    sql += no(2, done(error={"code": "X", "sent": False}), "taken", "a late answer to the earlier request is not taken for this one")
    sql += no(2, done(cents=1), "taken", "whatever it says") + state("the second request still counts", waiting=4, spent_cents=11.5)
    sql += ok(2, done(error={"code": "X"}, id="b"), "and nobody knows what became of it")
    sql += state("which counts at the most", waiting=4, read=1, spent_cents=11.5) + following(3, "and is not asked again")
    sql += ok(3, done(worst=0, error={"code": "FACTS_TOO_LONG", "sent": False}), "a text no request can hold is a failure")
    sql += state("it costs nothing and does not wait", waiting=3, read=1, spent_cents=11.5)
    # the ceiling, over every exam of the table
    sql += "insert into acs_private.acs_reading_exam(exam, place, words, record) values ('before', 1, 'x', %s::jsonb);" % q(json.dumps(done(cents=1130.5)))
    sql += state("an earlier exam counts too", spent_cents=1142) + no(4, sent(8.1), "ceiling", "a request that could pass the ceiling does not leave")
    sql += following(4, "and nothing is written of it") + ok(4, sent(8.0), "one that reaches it exactly may")
    sql += no(5, sent(0.1), "ceiling", "after it nothing leaves") + state("the ceiling is reached", spent_cents=1150)
    for record, label in (({"state": "sent"}, "a request without its price"), ({"state": "sent", "worst_cents": -1}, "a price under nothing"),
                          ({"state": "other", "worst_cents": 1}, "another state"), ({"worst_cents": 1}, "no state")):
        sql += M.as_user(M.OWNER, refused(write(5, record), label + " is refused", "ACS_SPEND_INVALID"))
    sql += M.as_user(M.OWNER, refused(write(99, sent()), "a text that is not there is refused", "ACS_SPEND_INVALID"))
    # closed to members
    sql += M.expect("not has_table_privilege('authenticated','acs_private.acs_reading_exam','select')", "members cannot read the texts")
    sql += M.expect("(select relrowsecurity from pg_class where oid='acs_private.acs_reading_exam'::regclass)", "row level security is on")
    for fn in ("public.acs_reading_exam(text)", "public.acs_reading_exam_write(text,text,integer,jsonb)"):
        sql += M.expect("not has_function_privilege('anon','%s','execute')" % fn, "anon may not call " + fn)
    for fn in ("acs_reading_exam_ceiling()", "acs_reading_exam_cents(jsonb)", "acs_reading_exam_waits(jsonb)", "acs_reading_exam_owner()"):
        sql += M.expect("not has_function_privilege('authenticated','acs_private.%s','execute')" % fn, "members may not call " + fn)
    return sql


def main():
    binary, owner = M.bindir(), M.cluster_owner()
    as_owner = {} if owner is None else {"user": owner.pw_uid, "group": owner.pw_gid, "extra_groups": []}
    base = None if owner is None else ("/var/tmp" if os.path.isdir("/var/tmp") else "/tmp")
    with tempfile.TemporaryDirectory(prefix="acs-reading-exam-", dir=base) as temp:
        if owner is not None:
            os.chown(temp, owner.pw_uid, owner.pw_gid)
        data = Path(temp) / "data"
        run = lambda args, **more: subprocess.run([str(binary / args[0]), *args[1:]], capture_output=True, text=True, cwd=temp, **as_owner, **more)
        init = run(["initdb", "-D", str(data), "--auth=trust", "--no-locale", "--encoding=UTF8"])
        if init.returncode:
            M.fail("PostgreSQL initdb failed: %s" % init.stderr[-1000:].strip())

        def execute(sql, label):
            out = run(["postgres", "--single", "-j", "-c", "log_min_messages=notice", "-D", str(data), "postgres"],
                      input="\n".join(line for line in sql.splitlines() if line.strip()) + "\n\n")
            said = (out.stdout + out.stderr).splitlines()
            wrong = [line for line in said if any(mark in line for mark in ("ERROR:", "FATAL:", "PANIC:"))]
            if out.returncode or wrong:
                print("FAIL", label, *(wrong[:5] or said[-20:]), sep="\n")
                return False
            print(*("  PASS " + line.split("NOTICE:  PASS ", 1)[1] for line in said if "NOTICE:  PASS" in line), sep="\n", end="")
            return True

        paths = sorted((M.ROOT / "supabase/migrations").glob("*.sql"), key=lambda p: (0, M.EARLY.index(p.name)) if p.name in M.EARLY else (1, p.name))
        steps = [(M.SETUP, "synthetic auth/storage setup"), *((p.read_text(encoding="utf-8"), p.name) for p in paths),
                 ("insert into auth.users values %s;" % ",".join("(%s)" % q(x) for x in (M.OWNER, M.EDITOR)), "synthetic users"),
                 (checks(), "the exam of the reading")]
        if not all(execute(*step) for step in steps):
            return 1
        print("\nACS reading exam: PASS (%d assertions; real PostgreSQL, synthetic users)" % M.count)
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
