#!/usr/bin/env python3
"""A plan uploaded as a DXF is accepted by the database, on real PostgreSQL (owner 2026-11-30).

Applies every migration in supabase/migrations, including
20261130120000_acs_plan_source_dxf.sql, to an isolated socket-less cluster with
the synthetic auth/storage stubs of test_plan_rpc_membership_postgres, then
checks: a DXF row is accepted with and without its drawn view (cad_view); a
picture cannot carry a cad_view; a DWG media type stays refused; an oversized
cad_view is refused; the private bucket accepts the DXF original. Missing
PostgreSQL is a FAILURE, never a skip. Never touches a configured database.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_plan_rpc_membership_postgres as H  # noqa: E402

ROOT = H.ROOT
OWNER = "11111111-1111-4111-8111-111111111111"
PROJECT = "55555555-5555-4555-8555-555555555555"
VIEW = {"v": 1, "version": "AC1032", "label": "الجزء 1 من 2", "units": {"code": "mm", "source": "file", "insunits": 4},
        "rect": [0.0, 0.0, 25000.0, 36000.0], "image": [-1080.0, -1080.0, 26080.0, 37080.0], "px": [1792, 2576],
        "note": "وحدة الرسم مذكورة في الملف: المليمتر. مقاس هذا الرسم 25.0 × 36.0 م."}
count = 0


def row(source_id, media, cad_view="null"):
    q = H.quote
    return ("insert into public.acs_plan_sources(id,project_id,created_by,name,media_type,byte_size,sha256,page,"
            "page_count,preview_sha256,preview_media_type,cad_view) values (%s,%s,%s,'villa.dxf',%s,100,%s,2,3,%s,"
            "'image/png',%s);" % (q(source_id), q(PROJECT), q(OWNER), q(media), q("a" * 64), q("b" * 64), cad_view))


def refused(sql, label):
    """The statement fails its check constraint; anything else is a failure."""
    global count
    count += 1
    return ("do $t$ begin begin %s raise exception 'SCHEMA_REGRESSION: %s'; "
            "exception when check_violation then raise notice 'PASS %s'; end; end $t$;" % (sql, label, label))


def main():
    binary = H.bindir()
    owner = H.cluster_owner()
    as_owner = ({} if owner is None else {"user": owner.pw_uid, "group": owner.pw_gid, "extra_groups": []})
    base = None if owner is None else ("/var/tmp" if os.path.isdir("/var/tmp") else "/tmp")
    with tempfile.TemporaryDirectory(prefix="acs-source-dxf-", dir=base) as temp:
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
                print("\n".join(l for l in output.splitlines() if "ERROR:" in l or "FATAL:" in l)[:3000] or output[-3000:])
                return False
            for line in output.splitlines():
                if "NOTICE:  PASS" in line:
                    print("  PASS", line.split("NOTICE:  PASS ", 1)[1])
            return True

        if not execute(H.SETUP, "synthetic auth/storage setup"):
            return 1
        paths = list((ROOT / "supabase/migrations").glob("*.sql"))
        paths.sort(key=lambda p: (0, H.EARLY.index(p.name)) if p.name in H.EARLY else (1, p.name))
        assert any(p.name == "20261130120000_acs_plan_source_dxf.sql" for p in paths)
        for path in paths:
            if not execute(path.read_text(encoding="utf-8"), path.name):
                return 1
        q = H.quote
        view = q(json.dumps(VIEW, ensure_ascii=False)) + "::jsonb"
        sql = "insert into auth.users values (%s);" % q(OWNER)
        sql += "insert into public.acs_projects(id,owner_id,name) values (%s,%s,'Synthetic');" % (q(PROJECT), q(OWNER))
        sql += row("a1a1a1a1-0000-4000-8000-000000000001", "image/vnd.dxf", view)
        sql += row("a1a1a1a1-0000-4000-8000-000000000002", "image/vnd.dxf")
        sql += row("a1a1a1a1-0000-4000-8000-000000000003", "application/pdf")
        sql += H.expect("(select cad_view->'units'->>'code' = 'mm' and cad_view->>'label' = %s from public.acs_plan_sources "
                        "where id = 'a1a1a1a1-0000-4000-8000-000000000001')" % q(VIEW["label"]),
                        "a DXF part is saved with its drawn view")
        sql += H.expect("(select count(*) = 3 from public.acs_plan_sources)", "a DXF without a view and a PDF are saved")
        sql += refused(row("a1a1a1a1-0000-4000-8000-000000000004", "image/png", view), "a picture carries no cad_view")
        sql += refused(row("a1a1a1a1-0000-4000-8000-000000000005", "image/vnd.dwg"), "a DWG is not a stored plan")
        sql += refused(row("a1a1a1a1-0000-4000-8000-000000000006", "image/vnd.dxf", "'[1,2]'::jsonb"),
                       "cad_view is an object")
        big = "jsonb_build_object('note', (select string_agg(md5(i::text), '') from generate_series(1, 4000) i))"
        sql += refused(row("a1a1a1a1-0000-4000-8000-000000000007", "image/vnd.dxf", big), "cad_view stays small")
        sql += H.expect("(select 'image/vnd.dxf' = any(allowed_mime_types) and 'application/pdf' = any(allowed_mime_types) "
                        "from storage.buckets where id = 'acs-plan-sources')", "the private bucket accepts a DXF original")
        if not execute(sql, "plan source DXF schema"):
            return 1
        print("ACS plan source DXF: PASS (%d assertions; real PostgreSQL)" % (count + H.count))
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
