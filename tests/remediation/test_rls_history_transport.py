"""Regression for authenticated reload across separate PostgREST read transactions."""
import copy
import json
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from acs_plan_lock_binding import PlanLockWorkspace
from acs_plan_review import PlanError
from acs_plan_store import revision_document
from acs_plan_store_reload import load_workspace
import acs_supabase_plan_store
from acs_supabase_plan_store import SupabasePlanStore

ACTOR = "11111111-1111-4111-8111-111111111111"
PROJECT = "22222222-2222-4222-8222-222222222222"


def revision_history(count, size):
    workspace = PlanLockWorkspace()
    receipts = []
    for number in range(count):
        # A list gives each revision its own size.
        fixture = "x" * (size[number] if isinstance(size, list) else size)
        model = {"floors": {"g": {"rooms": [{"id": "r", "rect": [0, 0, 4, 4]}]}},
                 "levels": [{"index": 0, "template": "g"}], "fixture": fixture}
        revision = workspace.propose(model, brief="Synthetic", requirements=[],
                                     expected_head=workspace.head, note=str(number))
        receipts.append(revision_document(revision))
    return receipts


class HistoryTransport:
    """Simulates member-filtered table reads with a fixed response ceiling."""
    def __init__(self, revisions):
        self.revisions = revisions
        self.role = "editor"
        self.present = True
        self.on_document = lambda: None
        self.baseline = None
        self.max_bytes = 0
        self.pages = []
        self.reads = []
        self.hidden = set()
        self.rewrite = lambda response, asked: response

    def __call__(self, *, method, url, body, **kwargs):
        path = urlsplit(url)
        query = {k: v[0] for k, v in parse_qs(path.query).items()}
        if path.path.endswith("/rpc/acs_plan_workspace_snapshot"):
            response = {"schema": "acs.plan-store-workspace-snapshot/1.0", "project_id": PROJECT,
                        "head_revision_id": self.revisions[-1]["revision_id"], "baseline_revision_id": None,
                        "revisions": self.revisions, "approvals": []}
        elif path.path.endswith("/acs_projects"):
            assert method == "GET" and body is None
            assert query["id"] == "eq." + PROJECT and query["memberships.user_id"] == "eq." + ACTOR
            row = {"id": PROJECT, "memberships": [{"user_id": ACTOR, "role": self.role}],
                   "head_revision_id": self.revisions[-1]["revision_id"] if self.revisions else None,
                   "baseline_revision_id": self.baseline}
            if "revisions:" in query["select"]:
                offset = int(query["revisions.revision_number"].removeprefix("gt."))
                limit = int(query["revisions.limit"])
                assert query["revisions.order"] == "revision_number.asc" and limit <= 25
                self.pages.append(offset)
                row["revisions"] = [{k: doc[k] for k in
                                     ("revision_id", "number", "parent_id", "content_hash", "bound_content_hash")}
                                    for doc in self.revisions[offset:offset + limit]]
            response = [row] if self.present else []
        elif path.path.endswith("/acs_plan_revisions"):
            assert method == "GET" and body is None and query["project_id"] == "eq." + PROJECT
            self.on_document()
            wanted = query["revision_number"]
            if wanted.startswith("eq."):
                asked = [int(wanted.removeprefix("eq."))]
            else:
                asked = [int(n) for n in wanted.removeprefix("in.(").removesuffix(")").split(",")]
                assert query["order"] == "revision_number.asc"
            assert int(query["limit"]) == len(asked)
            self.reads.append(asked)
            response = [{"project_id": PROJECT, "revision_number": n, "revision_json": self.revisions[n - 1],
                         "approval": None} for n in asked if n not in self.hidden] if self.present else []
            if "revision_number" not in query["select"].split(","):
                for row in response:
                    del row["revision_number"]
            response = self.rewrite(copy.deepcopy(response), asked)
        else:
            raise AssertionError("unexpected database route")
        body = json.dumps(response, ensure_ascii=False, separators=(",", ":")).encode()
        self.max_bytes = max(self.max_bytes, len(body))
        return 200, body

    def store(self):
        return SupabasePlanStore("https://fixture.invalid", "test-key", "test-token",
                                 actor_id=ACTOR, transport=self)


class HistoryReads(unittest.TestCase):
    def test_five_large_receipts_reopen(self):
        receipts = revision_history(5, 650_000)
        transport = HistoryTransport(receipts)
        restored = load_workspace(transport.store(), PROJECT, actor_id=ACTOR)
        self.assertEqual(restored.head, receipts[-1]["revision_id"])
        self.assertEqual([restored.get(d["revision_id"]).model_hash for d in receipts],
                         [d["model_hash"] for d in receipts])
        self.assertGreater(sum(len(json.dumps(d)) for d in receipts), 3_000_000)
        self.assertLess(transport.max_bytes, 700_000)

    def test_next_page_and_view_only_role(self):
        transport = HistoryTransport(revision_history(26, 10))
        transport.role = "viewer"
        self.assertEqual(len(transport.store().project_state(PROJECT, actor_id=ACTOR)["revisions"]), 26)
        self.assertEqual(transport.pages, [0, 25])
        with self.assertRaises(PlanError) as ctx:
            transport.store().workspace_snapshot(PROJECT, actor_id=ACTOR)
        self.assertEqual(ctx.exception.code, "PROJECT_ACCESS_DENIED")

    def test_approval_changed_during_recovery(self):
        transport = HistoryTransport(revision_history(1, 10))
        transport.on_document = lambda: setattr(transport, "baseline", transport.revisions[0]["revision_id"])
        with self.assertRaises(PlanError) as ctx:
            transport.store().workspace_snapshot(PROJECT, actor_id=ACTOR)
        self.assertEqual(ctx.exception.code, "STALE_REVISION")

    def test_removal_during_recovery(self):
        transport = HistoryTransport(revision_history(1, 10))
        transport.on_document = lambda: setattr(transport, "present", False)
        with self.assertRaises(PlanError) as ctx:
            transport.store().workspace_snapshot(PROJECT, actor_id=ACTOR)
        self.assertEqual(ctx.exception.code, "PROJECT_ACCESS_DENIED")

    def test_many_revisions_reopen_in_a_few_reads(self):
        """Review 28: one request per revision (N+1); now several to a request."""
        receipts = revision_history(60, 10)
        transport = HistoryTransport(receipts)
        snapshot = transport.store().workspace_snapshot(PROJECT, actor_id=ACTOR)
        self.assertEqual(snapshot["revisions"], receipts)
        self.assertEqual([n for read in transport.reads for n in read], list(range(1, 61)), "each once, in order")
        self.assertEqual([len(read) for read in transport.reads], [1, 25, 25, 9])

    def test_an_answer_past_the_ceiling_is_asked_again_in_halves(self):
        receipts = revision_history(7, [10] + [200_000] * 6)
        transport = HistoryTransport(receipts)
        with patch.object(acs_supabase_plan_store, "_MAX_RESPONSE_BYTES", 700_000):
            snapshot = transport.store().workspace_snapshot(PROJECT, actor_id=ACTOR)
        self.assertEqual(snapshot["revisions"], receipts)
        self.assertEqual(transport.reads, [[1], [2, 3, 4, 5, 6, 7], [2, 3, 4], [5, 6, 7]])

    def test_one_revision_past_the_ceiling_fails_as_before(self):
        transport = HistoryTransport(revision_history(2, 800_000))
        with patch.object(acs_supabase_plan_store, "_MAX_RESPONSE_BYTES", 700_000):
            with self.assertRaises(PlanError) as ctx:
                transport.store().workspace_snapshot(PROJECT, actor_id=ACTOR)
        self.assertIs(type(ctx.exception), PlanError)
        self.assertEqual((ctx.exception.code, str(ctx.exception)),
                         ("STORE_UNAVAILABLE", "Supabase response exceeded the bounded store contract"))
        self.assertEqual(transport.reads, [[1]])

    def test_a_revision_missing_from_a_shared_read_is_refused_as_alone(self):
        transport = HistoryTransport(revision_history(5, 10))
        transport.hidden = {4}
        with self.assertRaises(PlanError) as ctx:
            transport.store().workspace_snapshot(PROJECT, actor_id=ACTOR)
        self.assertEqual((ctx.exception.code, str(ctx.exception)),
                         ("PROJECT_ACCESS_DENIED", "Revision is no longer available to this actor"))

    def test_a_shared_read_out_of_shape_is_refused(self):
        def duplicate(response, asked):
            if len(asked) > 1:
                response[1]["revision_number"] = response[0]["revision_number"]
            return response

        def unasked(response, asked):
            if len(asked) > 1:
                response[1]["revision_number"] = 99
            return response

        def not_a_number(response, asked):
            response[0]["revision_number"] = True
            return response

        def past_the_limit(response, asked):
            return response + [dict(response[-1])]
        for rewrite in (duplicate, unasked, not_a_number, past_the_limit):
            transport = HistoryTransport(revision_history(5, 10))
            transport.rewrite = rewrite
            with self.assertRaises(PlanError) as ctx:
                transport.store().workspace_snapshot(PROJECT, actor_id=ACTOR)
            self.assertEqual((ctx.exception.code, str(ctx.exception)),
                             ("STORED_PROJECT_TAMPERED", "Invalid revision response"), rewrite.__name__)

    def test_corrupt_receipt_fails_closed(self):
        docs = copy.deepcopy(revision_history(1, 10))
        docs[0]["model"]["fixture"] = "altered"
        with self.assertRaises(PlanError) as ctx:
            HistoryTransport(docs).store().workspace_snapshot(PROJECT, actor_id=ACTOR)
        self.assertEqual(ctx.exception.code, "STORED_MODEL_TAMPERED")


if __name__ == "__main__":
    unittest.main()
