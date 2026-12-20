#!/usr/bin/env python3
"""KI-39 and atomic admission. Real PostgreSQL, synthetic JWT subjects, no TCP.

Drive the production adapter with a transport translating each named RPC to
an independent psql session. Exercise the actual cutover, row locks, grants,
receipts, spend reservations and quota windows. No remote calls or provider.
"""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import pwd
import secrets
import subprocess
import sys
import tempfile
import threading
from types import SimpleNamespace
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1]))
import test_plan_rpc_membership_postgres as M
import test_spend_ledger_postgres as S
import test_one_running_job_postgres as J
import acs_workspace_http as H
from acs_plan_review import digest, PlanError
from acs_supabase_plan_store import SupabasePlanStore

KEY = secrets.token_hex(32)
PROJECT = M.PROJECT
q = M.quote


@contextmanager
def cluster(*, include_psql=False):
    binary, owner = M.bindir(), M.cluster_owner()
    run_as = {} if owner is None else {"user": owner.pw_uid, "group": owner.pw_gid, "extra_groups": []}
    user = pwd.getpwuid(os.geteuid()).pw_name if owner is None else owner.pw_name
    with tempfile.TemporaryDirectory(prefix="acs-guard-", dir=None if owner is None else "/tmp") as tmp:
        if owner:
            os.chown(tmp, owner.pw_uid, owner.pw_gid)
        data = Path(tmp) / "data"
        opts = dict(**run_as, check=True, cwd=tmp, stdout=subprocess.DEVNULL)
        subprocess.run([binary / "initdb", "-D", data, "--auth=trust", "--no-locale", "--encoding=UTF8"], **opts)
        ctl = [binary / "pg_ctl", "-D", data, "-w"]
        subprocess.run(ctl + ["-l", str(Path(tmp) / "pg.log"), "-o",
                              f"-c listen_addresses='' -k {tmp} -p 55450", "start"], **opts)
        try:
            cmd = [binary / "psql", "-X", "-qAt", "-v", "ON_ERROR_STOP=1", "-h", tmp,
                   "-p", "55450", "-U", user, "-d", "postgres"]

            def query(sql, error=None):
                result = subprocess.run(cmd, text=True, input=sql, capture_output=True, timeout=30)
                if result.returncode:
                    message = result.stderr.replace(KEY, "[test key]")[:400]
                    if error and error in message:
                        return
                    raise RuntimeError(message)
                assert not error, "expected rejection: " + str(error)
                return (result.stdout.strip().splitlines() or [""])[-1]

            query(M.SETUP)
            files = sorted((M.ROOT / "supabase/migrations").glob("*.sql"),
                           key=lambda p: (0, M.EARLY.index(p.name)) if p.name in M.EARLY else (1, p.name))
            query("\n".join(migration.read_text() for migration in files))
            print("PASS applied all", len(files), "migrations to private Unix socket PostgreSQL")
            # A few admission tests need a second transaction held open at
            # an exact statement boundary. Use the same private socket.
            yield (query, cmd) if include_psql else query
        finally:
            subprocess.run(ctl + ["-m", "fast", "stop"], **opts)


def store_for(query, actor):
    def transport(*, method, url, body, headers, **kwargs):
        assert method == "POST" and KEY not in url and KEY not in str(headers)
        assert headers["Authorization"] == "Bearer synthetic"
        name = url.split("/")[-1]
        if name in {"acs_project_tester", "acs_project_tester_unlimited"}:
            # The self RPC receives no actor ID and PostgREST returns JSON
            # booleans, not the t/f spelling of a raw psql column.
            assert json.loads(body) == {}
            result = query(M.as_user(actor, f"select to_json(public.{name}());"))
            assert result in {"true", "false"}
            return 200, result.encode()
        assert name in {"acs_server_start_job", "acs_server_patch_job", "acs_server_plan_write",
                        "acs_server_design_usage"}
        payload = json.loads(body)
        assert all(k.startswith("p_") and k.replace("_", "").isalpha() for k in payload)

        def lit(value):
            if value is None:
                return "null"
            return q(json.dumps(value)) + "::jsonb" if isinstance(value, dict) else q(value)

        args = ",".join(k + " => " + lit(v) for k, v in payload.items())
        try:
            result = query(M.as_user(actor, f"select public.{name}({args});"))
            assert KEY not in result
            return 200, result.encode()
        except RuntimeError as exc:
            for marker in ("ACS_WRITE_UNAVAILABLE", "ACS_PROJECT_ACCESS_DENIED", "ACS_STALE_REVISION",
                           "ACS_APPROVAL_EXISTS", "ACS_APPROVAL_RECEIPT_CHANGED"):
                if marker in str(exc):
                    return 400, json.dumps({"message": marker}).encode()
            for index in (H.STORE.RUNNING_JOB_INDEX, H.STORE.RESUME_JOB_INDEX):
                if index in str(exc):
                    return 409, json.dumps({"message": index}).encode()
            raise

    return SupabasePlanStore("https://synthetic.invalid", "public", "synthetic",
                             actor_id=actor, transport=transport)


def blocked(code, fn, *args, **kwargs):
    try:
        fn(*args, **kwargs)
    except PlanError as exc:
        assert exc.code == code and KEY not in str(exc), exc.code
    else:
        raise AssertionError("unexpected success: " + code)


def receipts(query):
    users = (M.OWNER, M.EDITOR, M.VIEWER, M.STRANGER)
    query("insert into auth.users values " + ",".join(f"('{u}')" for u in users))
    query(f"insert into public.acs_projects(id,owner_id,name) values ('{PROJECT}','{M.OWNER}','A'),"
          f"('{M.MISSING}','{M.OWNER}','B');"
          f"insert into public.acs_project_members(project_id,user_id,role) values "
          f"('{PROJECT}','{M.EDITOR}','editor'),('{PROJECT}','{M.VIEWER}','viewer');")
    # A previous, immutable baseline survives cutover. It gets no retroactive witness.
    query(M.as_user(M.OWNER,
        f"select public.acs_save_plan_revision('{PROJECT}',null,{M.revision('old',1,None,'1')});"
        f"select public.acs_save_plan_approval('{PROJECT}','old',{M.approval('old','1')});"))
    activate = "select acs_private.acs_enforce_server_writes();"
    query(activate, "ACS_WRITER_UNREGISTERED")
    query(f"insert into acs_private.acs_spend_writer(key_sha256) values ('{hashlib.sha256(KEY.encode()).hexdigest()}');")
    owner, editor = store_for(query, M.OWNER), store_for(query, M.EDITOR)
    model = {"floors": {}, "levels": []}
    model_hash = digest(model)
    content = digest({"model": model, "requirements": [], "brief": {}, "locks": []})
    bound = digest({"schema": "acs.plan-lock-binding/1.0", "revision_id": "new",
                    "revision_content_hash": content, "model_hash": model_hash,
                    "semantic_lock_manifest_hash": None})
    props = dict(bound_content_hash=bound, model_hash=model_hash, semantic_lock_manifest_hash=None,
                 semantic_lock_count=0)
    revision = SimpleNamespace(id="new", number=2, parent_id="old", model=model, brief={},
        requirements_json="[]", locked_rooms=(), note="", created_at="2026-12-18T00:00:00Z",
        semantic_lock_manifest=None, content_hash=content, **props)
    approval = SimpleNamespace(revision_id="new", revision_content_hash=content,
        actor_label="synthetic label", approved_at="2026-12-18T00:01:00Z",
        scope="CONCEPTUAL_DESIGN_ONLY", **props)
    write = dict(actor_id=M.OWNER, revision=revision, expected_head="old")
    blocked("STORE_UNAVAILABLE", owner.save_revision, PROJECT, **write)
    query(M.as_user(M.OWNER, activate), "permission denied")
    query(activate + activate)
    assert query("select acs_private.acs_member_writes_closed();") == "t"
    for schema in ("public", "acs_private"):
        for kind in ("approval", "revision"):
            query(M.as_user(M.EDITOR,
                f"select {schema}.acs_save_plan_{kind}('{PROJECT}',null,'{{}}');"), "permission denied")
    query(M.as_user(M.EDITOR, J.insert(J.JOBS[0], PROJECT, M.EDITOR, J.WORKER_A)), "permission denied")
    query(M.as_user(M.OWNER, "update public.acs_workspace_jobs set checkpoint='{}';"), "permission denied")
    query(M.as_user(M.OWNER, "select * from acs_private.acs_approval_witnesses;"), "permission denied")
    query(M.as_user(M.OWNER, "select public.acs_server_plan_write(null,null,null,null,null);", "anon"),
          "permission denied")
    print("PASS activation requires owner and registered key, repeatable, old paths closed")
    for bad in ("", "short", "z" * 64):
        with patch.dict(os.environ, {"ACS_ENV": "production", "ACS_SPEND_LEDGER_KEY": bad, "ANTHROPIC_API_KEY": ""}):
            blocked("STORE_UNAVAILABLE", owner.save_revision, PROJECT, **write)
    for subject in (M.VIEWER, M.STRANGER):
        blocked("PROJECT_ACCESS_DENIED", store_for(query, subject).save_revision, PROJECT,
                **dict(write, actor_id=subject))
    assert owner.save_revision(PROJECT, **write)["revision_id"] == "new"
    blocked("STALE_REVISION", owner.save_revision, PROJECT, **write)
    save = dict(actor_id=M.EDITOR, expected_head="new", approval=approval)
    changed = SimpleNamespace(**dict(vars(approval), model_hash="0" * 64))
    blocked("APPROVAL_RECEIPT_CHANGED", editor.save_approval, PROJECT, **dict(save, approval=changed))
    assert query("select origin from acs_private.acs_approval_witnesses;") == "historical"
    assert editor.save_approval(PROJECT, **save)["revision_id"] == "new"
    blocked("APPROVAL_EXISTS", editor.save_approval, PROJECT, **save)
    assert query("select count(*) from public.acs_plan_approvals;") == "2"
    assert query("select a.approved_by from public.acs_plan_approvals a "
                 "join acs_private.acs_approval_witnesses w using(project_id,revision_id) "
                 "where w.origin='server' and w.receipt_sha256=sha256(convert_to(jsonb_build_array(a.approved_by,a.approval_json)::text,'UTF8')) "
                 "and w.revision_id='new';") == M.EDITOR
    read = "select count(*) from public.acs_plan_approvals;"
    assert query(M.as_user(M.VIEWER, read)) == "2"
    assert query(M.as_user(M.STRANGER, read)) == "0"
    query("begin; update acs_private.acs_approval_witnesses set receipt_sha256=sha256('altered') "
          "where origin='server';" + M.as_user(M.OWNER, read), "ACS_APPROVAL_RECEIPT_CHANGED")
    print("PASS authenticated editor, immutable receipt and matching witness, historical baseline unchanged")
    query("grant update (checkpoint) on public.acs_workspace_jobs to authenticated;")
    blocked("STORE_UNAVAILABLE", editor.save_approval, PROJECT, **save)
    query(activate)
    print("PASS grant drift, missing/wrong key, stale head, wrong role, altered receipt refused")


def job(n, action="generate", project=PROJECT):
    ident = S.hold(n)[4:]
    return dict(id=ident, project_id=project, created_by=M.OWNER, worker_id=J.WORKER_A, state="RUNNING",
                input_hash=hashlib.sha256(ident.encode()).hexdigest(),
                expected_head="new" if project == PROJECT else None,
                resume_command={"job_id": ident, "action": action}, phase="UNDERSTANDING")


def reserve(query, row, path="quick"):
    ident = row["id"]
    result = query(M.as_user(M.OWNER, "select " + S.reserve("job:" + ident, path, 1, job=ident, key=KEY) + ";"))
    assert json.loads(result)["ok"] is True


def windows(query):
    return json.loads(query("select jsonb_object_agg(limit_name,n) from "
                              "(select limit_name,sum(hits) n from acs_private.acs_rate_limit_windows "
                              "group by limit_name) s;"))


def jobs(query):
    owner, editor = store_for(query, M.OWNER), store_for(query, M.EDITOR)
    group = [job(i) for i in range(12)]
    barrier = threading.Barrier(len(group))
    limits = H._job_limits(owner, M.OWNER, "gen", None)
    blocked("STORE_UNAVAILABLE", H._insert_job, owner, PROJECT, group[0], limits)
    for row in group:
        reserve(query, row)

    def attempt(row):
        # Separate client connection and transaction for each request.
        client = store_for(query, M.OWNER)
        barrier.wait(20)
        try:
            H._server_start_job(client, row, limits)
            return row
        except PlanError as exc:
            assert exc.code == "GENERATION_IN_PROGRESS"
            query(M.as_user(M.OWNER, "select " + S.release("job:" + row["id"], key=KEY) + ";"))

    with ThreadPoolExecutor(max_workers=len(group)) as pool:
        winner, = [r for r in pool.map(attempt, group) if r]
    assert query("select count(*) from acs_private.acs_spend_holds where state='HELD';") == "1"
    assert query("select count(*) from acs_private.acs_spend_holds where state='RELEASED';") == "11"
    assert H._insert_job(owner, PROJECT, winner, limits) == []
    initial = {"global_day": 1, "gen_hour": 1, "gen_day": 1}
    assert windows(query) == initial
    assert H.RL.default_limiter().peek("gen_hour", "actor:" + M.OWNER) == 1
    with patch.dict(H.RL.default_limiter().limits, {"gen_hour": 1}):
        try:
            H._job_limits(owner, M.OWNER, "gen", None)
        except H.E.AcsApiError as exc:
            assert exc.code == H.E.ACS_RATE_LIMITED
        else:
            raise AssertionError("local hourly preflight did not refuse")
    assert windows(query) == initial
    print("PASS local single-instance hourly refusal leaves shared quota untouched")
    print("PASS 12 concurrent transactions, 1 admission, 11 releases, 1 hit per window, no hit on replay")
    path = H._job_query(PROJECT, winner["id"])
    patch_row = {"phase": "SAVING", "checkpoint": {"test": 1}, "provider_calls": 1}
    blocked("PROJECT_ACCESS_DENIED", editor._request, "PATCH", path, patch_row)
    blocked("STORE_UNAVAILABLE", owner._request, "PATCH", path, {"created_by": M.EDITOR})
    blocked("STORE_UNAVAILABLE", owner._request, "PATCH", path + "&state=eq.FAILED", patch_row)
    assert owner._request("PATCH", path, patch_row) is None
    terminal = {"state": "FAILED", "error_code": "SYNTHETIC", "finished_at": "2026-12-18T00:02:00Z"}
    def finish(job_path):
        return owner._request("PATCH", job_path + "&select=id,state&state=eq.RUNNING",
                              terminal, prefer="return=representation")
    assert finish(path) == [{"id": winner["id"], "state": "FAILED"}]
    assert finish(path) == []
    assert query("select checkpoint->>'test' from public.acs_workspace_jobs;") == "1"
    print("PASS job creator only, checkpoint saved, terminal replay ignored, conditional update preserved")
    other = job(20)
    reserve(query, other)
    blocked("STALE_REVISION", H._insert_job, owner, PROJECT, dict(other, expected_head="old"), limits)
    try:
        H._insert_job(owner, PROJECT, other, dict(limits, gen_day=1))
    except H.E.AcsApiError as exc:
        assert exc.code == H.E.ACS_RATE_LIMITED
    else:
        raise AssertionError("daily refusal missing")
    assert query("select count(*) from public.acs_workspace_jobs;") == "1"
    assert windows(query) == initial
    assert H.RL.default_limiter().peek("gen_hour", "actor:" + M.OWNER) == 1
    assert H.RL.default_limiter().shared.status()["checks"] == 2
    print("PASS late daily refusal rolls back the INSERT and hourly hit, local and shared counts agree")
    free = dict(job(21, "design"), checkpoint={"kind": "designer", "reused_reading": {"same_project": True}})
    assert H._insert_job(owner, PROJECT, free)
    assert finish(H._job_query(PROJECT, free["id"]))
    assert windows(query) == initial
    print("PASS reused design consumes neither a reservation nor a rate window")
    edits = [job(22, "read_brief"), job(23, "chat_edit", M.MISSING)]
    for row, path in zip(edits, ("reading", "edit")):
        reserve(query, row, path)

    def edit(row):
        try:
            H._insert_job(owner, row["project_id"], row, dict(limits, edit_day=1))
            return True
        except H.E.AcsApiError as exc:
            assert exc.code == H.E.ACS_RATE_LIMITED
            return False
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sum(pool.map(edit, edits)) == 1
    assert windows(query) == dict(initial, edit_hour=1, global_day=2)
    print("PASS concurrent brief read and edit on two projects share one rolling daily slot")

    # Simulate losing the HTTP reply after an actual database COMMIT.
    running = query("select id from public.acs_workspace_jobs where state='RUNNING';")
    assert finish(H._job_query(next(r["project_id"] for r in edits if r["id"] == running), running))
    lost = job(24)
    reserve(query, lost)
    original = owner._transport
    attempts = []

    def after_commit(**kwargs):
        result = original(**kwargs)
        attempts.append(json.loads(kwargs["body"])["p_attempt"])
        if len(attempts) == 1:
            raise PlanError("STORE_UNAVAILABLE", "synthetic lost reply")
        return result
    with patch.object(owner, "_transport", after_commit):
        assert H._insert_job(owner, PROJECT, lost, limits)
    assert len(attempts) == 2 and attempts[0] == attempts[1]
    assert windows(query) == {"gen_hour": 2, "gen_day": 2, "edit_hour": 1, "global_day": 3}
    assert H._insert_job(owner, PROJECT, lost, limits) == []
    print("PASS lost COMMIT reply recovered once, same attempt, one worker receipt and one quota hit")


def rollback(query):
    """Isolated maintenance window. Preserve attestation and attempt data."""
    # Close the synthetic job first. Never switch writer versions mid-job.
    query("update public.acs_workspace_jobs set state='FAILED',finished_at=now() where state='RUNNING';")
    summary = """
      select md5(jsonb_build_array(
        (select jsonb_agg(to_jsonb(j) order by id) from public.acs_workspace_jobs j),
        (select jsonb_agg(to_jsonb(a) order by revision_id) from public.acs_plan_approvals a),
        (select jsonb_agg(to_jsonb(w) order by revision_id) from acs_private.acs_approval_witnesses w),
        (select jsonb_agg(to_jsonb(r) order by revision_id) from public.acs_plan_revisions r)
      )::text);
    """
    before = query(summary)
    # Revert only the surface that the previous application requires. Never
    # discard the private witnesses or nullable attempt column on rollback.
    query("""
      begin;
      drop policy acs_read_intact_approval on public.acs_plan_approvals;
      drop function public.acs_server_plan_write(text,uuid,text,text,jsonb);
      drop function public.acs_server_start_job(text,uuid,uuid,jsonb,jsonb,uuid);
      drop function public.acs_server_patch_job(text,uuid,uuid,jsonb);
      drop function acs_private.acs_enforce_server_writes();
      drop function acs_private.acs_check_writer(text,uuid);
      drop function acs_private.acs_member_writes_closed();
      drop function acs_private.acs_approval_intact(uuid,text,uuid,jsonb);
      grant execute on function public.acs_save_plan_revision(uuid,text,jsonb),
        public.acs_save_plan_approval(uuid,text,jsonb), acs_private.acs_save_plan_revision(uuid,text,jsonb),
        acs_private.acs_save_plan_approval(uuid,text,jsonb) to authenticated;
      grant insert, update (state,revision_id,error_code,finished_at,phase,progress,checkpoint,provider_calls)
        on public.acs_workspace_jobs to authenticated;
      drop index public.acs_workspace_jobs_one_resume;
      commit;
    """)
    assert query("select to_regclass('public.acs_workspace_jobs_one_resume') is null;") == "t"
    query(M.as_user(M.OWNER, "begin;" + J.insert(J.JOBS[0], PROJECT, M.OWNER, J.WORKER_A) + "rollback;"))
    assert query(summary) == before
    for suffix in ("120000_acs_one_resume_per_job", "130000_acs_server_writes"):
        query((M.ROOT / "supabase/migrations" / ("20261218" + suffix + ".sql")).read_text())
    query("select acs_private.acs_enforce_server_writes();")
    assert query("select acs_private.acs_member_writes_closed();") == "t"
    assert query("select to_regclass('public.acs_workspace_jobs_one_resume') is not null;") == "t"
    assert query(summary) == before
    print("PASS both migrations rolled back and reapplied, revisions, jobs, historical and server proofs identical")


if __name__ == "__main__":
    with patch.dict(os.environ, {"ACS_ENV": "test", "ACS_SPEND_LEDGER_KEY": KEY}), cluster() as run:
        receipts(run)
        S.clear_of_midnight(45)
        limiter = H.RL.RateLimiter(backend=H.RL.MemoryBackend(),
            limits={"gen_hour": 8, "gen_day": 25, "edit_hour": 30, "global_day": 400})
        with patch.object(H.RL, "default_limiter", return_value=limiter):
            jobs(run)
        rollback(run)
