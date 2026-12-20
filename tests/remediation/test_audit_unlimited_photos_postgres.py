"""The personal allowance never removes a tester image from the shared bill."""
from test_server_writes_postgres import M, cluster
from test_photoreal_postgres import begin, record


def check(query):
    query(f"insert into auth.users values ('{M.OWNER}');"
          f"insert into public.acs_projects(id,owner_id,name) values ('{M.PROJECT}','{M.OWNER}','photos');"
          f"insert into acs_private.acs_project_testers(actor,unlimited_access) values ('{M.OWNER}',true);")
    for role in ("anon", "authenticated"):
        query(M.as_user(M.OWNER, "select * from acs_private.acs_full_cost_photos;", role), "permission denied")
    for n in (1, 2):
        rid = f"aaaaaaaa-aaaa-4aaa-8aaa-{n:012d}"
        call = begin(M.PROJECT, rid, cap=1, images=1, albums=1)
        assert query(M.as_user(M.OWNER, f"select {call}->>'created';")) == "true"
        done = record(M.PROJECT, rid, "succeeded", rid)
        assert query(M.as_user(M.OWNER, f"select {done}->>'state';")) == "SUCCEEDED"
    spend = "select acs_private.acs_photoreal_spend(1,1,1) = 0.16;"
    assert query(spend) == "t"
    query(f"delete from acs_private.acs_project_testers where actor='{M.OWNER}';")
    assert query(spend) == "t"
    call = begin(M.PROJECT, "aaaaaaaa-aaaa-4aaa-8aaa-000000000003", images=1, albums=1, cap=0.20)
    assert query(M.as_user(M.OWNER, f"select {call}->>'refused';")) == "PHOTOREAL_DAILY_CAP_REACHED"
    print("PASS full shared cost across tester revocation, private grant metadata and cap refusal")


if __name__ == "__main__":
    with cluster() as query:
        check(query)
