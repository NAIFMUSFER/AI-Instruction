#!/usr/bin/env python3
"""No ordinary account moves a count that every customer shares.

Audit database1#0: a signed-in browser token could call acs_rate_limit_check
and the photo functions by itself, and use up the platform's quick requests and
the day's photo budget for everybody. Real PostgreSQL, every migration,
synthetic accounts, no TCP and no configured database. Missing PostgreSQL is a
FAILURE, never a skip.

The list below is every function a signed-in account may run that can write,
once the owner has closed the member's own paths. A new one fails here until it
either asks for the server's key or is written down with the reason it can
touch nothing but the caller's own things.

    PG_BINDIR=/usr/lib/postgresql/16/bin python tests/remediation/test_member_counters_postgres.py
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1]))
import test_plan_rpc_membership_postgres as M  # noqa: E402
import test_server_writes_postgres as W  # noqa: E402
import acs_photoreal as P  # noqa: E402
import acs_supabase_plan_store as STORE  # noqa: E402

q, KEY = M.quote, W.KEY
R = ["bbbbbbbb-bbbb-4bbb-8bbb-%012d" % n for n in range(1, 9)]

# Writes with the member's own token and no key: each one's reach.
OWN = {
    "acs_private.acs_photoreal_claim_view": "marks a view of the caller's own album as being sent",
    "public.acs_photoreal_claim_view": "the public door to the same",
    "public.acs_photoreal_release_stale": "ends renders of the caller's project past their deadline; both still count",
    "public.acs_release_stale_job": "ends a job of the caller's project past its deadline",
    "public.acs_release_dead_job": "ends the caller's own job; its quota and its money stay counted",
    "public.acs_project_delete_prepare": "the owner's own project",
    "public.acs_delete_project": "the owner's own project",
    "public.acs_delete_my_account": "the caller's own account",
    "public.acs_design_reference_share": "one approved design of the caller's own project",
    "public.acs_design_reference_withdraw": "the same, taken back",
    "public.acs_admin_journey": "accounts on the database's admin list only",
    "public.acs_admin_set_balance": "accounts on the database's admin list only",
}
# Every function a member may run that is not declared read-only, and whether
# its body asks for the server's key.
WRITERS = """
select coalesce(json_object_agg(name, keyed), '{}') from (
  select n.nspname || '.' || p.proname as name,
         bool_and(p.prosrc ~ 'acs_(spend_key_ok|spend_refuse_key|check_writer)\\(|acs_journey_writer') as keyed
    from pg_proc p join pg_namespace n on n.oid = p.pronamespace
   where n.nspname in ('public', 'acs_private') and p.provolatile = 'v'
     and p.prorettype <> 'trigger'::regtype
     and has_schema_privilege('authenticated', n.oid, 'USAGE')
     and has_function_privilege('authenticated', p.oid, 'EXECUTE')
   group by 1) f;
"""
SPEND = "acs_private.acs_photoreal_spend(null, null, null)"
DAY = ("(select coalesce(max(hits), 0) from acs_private.acs_rate_limit_windows"
       " where limit_name = 'global_day' and subject = 'ALL')")


def passed(label):
    print("PASS", label)


def literal(value):
    return "null" if value is None else str(value) if isinstance(value, (int, float)) else q(value)


def photo_store(query, actor, seen, missing=()):
    """The production adapter; its calls run as ``actor`` in the cluster. A name
    in ``missing`` answers as PostgREST does for a function not installed."""
    def transport(*, method, url, body, headers, **kwargs):
        name, payload = url.split("/")[-1], json.loads(body)
        assert method == "POST" and KEY not in url and KEY not in str(headers)
        seen.append(name)
        if name in missing:
            return 404, json.dumps({"code": "PGRST202", "message": "Could not find the function public." + name}).encode()
        args = ", ".join("%s => %s" % (k, literal(v)) for k, v in payload.items())
        try:
            return 200, query(M.as_user(actor, "select public.%s(%s);" % (name, args))).encode()
        except RuntimeError as exc:
            if "permission denied" in str(exc):
                return 403, b"{}"
            marker = next((m for m in ("ACS_PROJECT_ACCESS_DENIED", "ACS_SPEND_REFUSED") if m in str(exc)), None)
            if marker is None:
                raise
            return 400, json.dumps({"message": marker}).encode()
    return STORE.SupabasePlanStore("https://synthetic.invalid", "public", "synthetic", actor_id=actor,
                                   transport=transport)


def main():
    with W.cluster() as query:
        query("insert into auth.users values " + ",".join("(%s)" % q(u) for u in (M.OWNER, M.EDITOR, M.STRANGER)))
        query("insert into public.acs_projects(id, owner_id, name) values (%s, %s, 'A'), (%s, %s, 'B');"
              % (q(M.PROJECT), q(M.OWNER), q(M.MISSING), q(M.STRANGER)))

        # As applied, before the switch: a member's token still moves both counts,
        # so an older server keeps working. This is the fault, and what the switch ends.
        check = "select public.acs_rate_limit_check('edit');"
        begin = "select public.acs_photoreal_begin(%s, %s, 'image', 'day', 'approved');"
        query(M.as_user(M.STRANGER, check + begin % (q(M.MISSING), q(R[0]))))
        assert query("select %s >= 1 and %s > 0;" % (DAY, SPEND)) == "t"
        assert query("select acs_private.acs_member_counters_closed();") == "f"
        passed("before the switch the member's own token still moves the shared counts")

        close = "select acs_private.acs_close_member_counters();"
        query(close, "ACS_WRITER_UNREGISTERED")
        query("insert into acs_private.acs_spend_writer(key_sha256) values (%s);"
              % q(hashlib.sha256(KEY.encode()).hexdigest()))
        query(M.as_user(M.OWNER, close), "permission denied")
        query("select acs_private.acs_enforce_server_writes();" + close + close)
        assert query("select acs_private.acs_member_counters_closed();") == "t"
        passed("the switch needs the database owner and a registered key, and may be run twice")

        writers = json.loads(query(WRITERS))
        unknown = sorted(name for name, keyed in writers.items() if not keyed and name not in OWN)
        assert not unknown, "a member's token may write through: " + ", ".join(unknown)
        assert not set(OWN) - set(writers), "no longer a member's: " + str(sorted(set(OWN) - set(writers)))
        assert not [name for name in OWN if writers[name]], "asks for the key now: drop it from OWN"
        passed("every other function a member may write with asks for the server's key (%d listed, %d keyed)"
               % (len(OWN), sum(writers.values())))

        before = query("select jsonb_build_array(%s, %s);" % (DAY, SPEND))
        record = "select public.acs_photoreal_record(%s, %s, 'failed');" % (q(M.MISSING), q(R[0]))
        for sql in (check, begin % (q(M.MISSING), q(R[1])), record):
            query(M.as_user(M.STRANGER, sql), "permission denied")
        for bad in ("null", "''", q("z" * 64)):
            query(M.as_user(M.STRANGER, "select public.acs_server_photoreal_begin(%s, %s, %s, 'image');"
                            % (bad, q(M.MISSING), q(R[1]))), "ACS_SPEND_REFUSED")
            query(M.as_user(M.STRANGER, "select public.acs_server_photoreal_record(%s, %s, %s, 'failed');"
                            % (bad, q(M.MISSING), q(R[0]))), "ACS_SPEND_REFUSED")
        assert query("select jsonb_build_array(%s, %s);" % (DAY, SPEND)) == before
        passed("after it, one account can no longer spend the platform's day or its photo budget")

        # The server's own path: the key opens the function, the member's token
        # still decides whose project it is.
        with patch.dict(W.os.environ, {"ACS_ENV": "production", "ACS_SPEND_LEDGER_KEY": KEY}):
            seen = []
            owner = photo_store(query, M.OWNER, seen)
            fields = dict(lighting="day", view_source="approved")
            row, created = P._begin(owner, M.PROJECT, M.OWNER, R[2], "image", False, **fields)
            assert created and row["state"] == "RUNNING" and row["created_by"] == M.OWNER
            assert P._record(owner, M.PROJECT, R[2], "submitted", "request-0001")["fal_request_id"] == "request-0001"
            assert P._record(owner, M.PROJECT, R[2], "succeeded")["state"] == "SUCCEEDED"
            assert seen == ["acs_server_photoreal_begin"] + ["acs_server_photoreal_record"] * 2
            try:
                P._begin(photo_store(query, M.EDITOR, seen), M.PROJECT, M.EDITOR, R[3], "image", False, **fields)
                raise AssertionError("a stranger to the project started a render")
            except P.PlanError as exc:
                assert exc.code == "PROJECT_ACCESS_DENIED", exc.code
            passed("the server starts and settles a member's photo with its key, never for a stranger")

            # A database this migration has not reached yet.
            query("grant execute on function public.acs_photoreal_begin(uuid, uuid, text, text, text, text, uuid, integer,"
                  " text, integer, uuid, uuid, integer, numeric, integer, integer, integer),"
                  " public.acs_photoreal_record(uuid, uuid, text, text, text) to authenticated;")
            seen.clear()
            older = photo_store(query, M.OWNER, seen, missing={"acs_server_photoreal_begin",
                                                               "acs_server_photoreal_record"})
            assert P._begin(older, M.PROJECT, M.OWNER, R[4], "image", False, **fields)[1]
            assert P._record(older, M.PROJECT, R[4], "failed", None, "PHOTOREAL_FAILED")["state"] == "FAILED"
            assert seen == ["acs_server_photoreal_begin", "acs_photoreal_begin",
                            "acs_server_photoreal_record", "acs_photoreal_record"]
            passed("until this file is applied the same server uses the member's functions")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
