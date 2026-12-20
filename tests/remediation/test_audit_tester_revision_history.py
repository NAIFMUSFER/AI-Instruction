"""Offline tester history tests using real revision documents and pagination."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1]), str(HERE)]

import acs_plan_store_reload as recovery
from acs_plan_chat_orchestration import execute_isolated_persisted_chat_edit
from acs_plan_lock_binding import PlanLockWorkspace
from acs_plan_review import MAX_REVISIONS, PlanError
from acs_plan_store import MAX_STORE_BYTES, approval_document, revision_document
from acs_supabase_plan_store import SupabasePlanStore
from test_plan_store_reload import element, reqs, verifier, warehouse

ACTOR = "11111111-1111-4111-8111-111111111111"
PROJECT = "22222222-2222-4222-8222-222222222222"


class HistoryStore(SupabasePlanStore):
    """Use the production checks, paging and reload. No external transport."""

    def __init__(self, docs, approval):
        super().__init__("https://example.supabase.co", "sb_publishable_test", "test-access", actor_id=ACTOR)
        self.docs = list(docs)
        self.approval = approval
        self.tester = True

    def _request(self, method, path, *args, **kwargs):
        assert method == "POST" and path == "/rest/v1/rpc/acs_project_tester"
        return self.tester

    def uses_server_writes(self):
        return True

    def _project_read(self, project_id, *, after=None):
        keys = ("revision_id", "number", "parent_id", "content_hash", "bound_content_hash")
        pos = after or 0
        return {"head_revision_id": self.docs[-1]["revision_id"],
                "baseline_revision_id": self.approval["revision_id"],
                "memberships": [{"role": "owner"}],
                "revisions": [{k: doc[k] for k in keys} for doc in self.docs[pos:pos+25]]}

    def _revision_rows(self, project_id, numbers):
        return [{"project_id": project_id, "revision_number": n, "revision_json": self.docs[n-1],
                 "approval": {"approval_json": self.approval} if n == 1 else None} for n in numbers]

    def _plan_write(self, project_id, expected_head, kind, doc):
        assert kind == "revision" and self.docs[-1]["revision_id"] == expected_head
        assert doc["number"] == len(self.docs) + 1 and doc["parent_id"] == expected_head
        self.docs.append(doc)
        return doc


class Runner:
    calls = 0

    def run(self, target, kwargs, **controls):
        self.calls += 1
        candidate = kwargs["building"]
        rooms = candidate["floors"]["ground"]["rooms"]
        rooms[2]["rect"] = [20.0, 0.0, 10.0, 17.0]
        rooms[3]["rect"] = [20.0, 17.0, 10.0, 13.0]
        return candidate


class TesterHistory(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        ws = PlanLockWorkspace(verifier=verifier)
        cls.docs = []
        for i in range(MAX_REVISIONS-1):
            rev = ws.propose(warehouse(), brief="site width 30 warehouse",
                             requirements=reqs(), expected_head=ws.head, note=f"draft {i+1}")
            cls.docs.append(revision_document(rev))
            if i == 0:
                receipt = ws.approve(rev.id, expected_head=rev.id, actor_label="Engineer A",
                                     confirmed=True, acknowledge_concept_only=True)
                cls.approval = approval_document(receipt)
        last = ws.replace_semantic_locks([element("racks", "rack_a", "storage")],
                                         expected_head=ws.head, note="preserve racks")
        cls.docs.append(revision_document(last))

    def setUp(self):
        self.store = HistoryStore(self.docs, self.approval)
        self.runner = Runner()

    def reload(self):
        return recovery.load_workspace(self.store, PROJECT, actor_id=ACTOR, verifier=verifier)

    def chat(self):
        return execute_isolated_persisted_chat_edit(self.store, PROJECT, {
            "action": "chat_edit", "expected_head": self.store.docs[-1]["revision_id"],
            "notes": [{"text": "وسّع مساحة التجهيز"}],
        }, actor_id=ACTOR, verifier=verifier, runner=self.runner)

    def refused(self, fn):
        with self.assertRaises(PlanError) as got:
            fn()
        self.assertEqual(got.exception.code, "HISTORY_LIMIT")

    def test_chat_then_manual_lock_and_read_after_tester_removed(self):
        self.refused(lambda: recovery.ensure_history_capacity(self.reload(), tester_edits=False))
        result = self.chat()
        self.assertEqual(self.runner.calls, 1)
        self.assertEqual(len(self.store.docs), MAX_REVISIONS + 1)
        ws = self.reload()
        self.assertEqual(ws.get(result["head"]).semantic_lock_count, 1)
        rev = ws.replace_semantic_locks([], expected_head=ws.head, note="manual unlock")
        self.store.save_revision(PROJECT, actor_id=ACTOR, revision=rev, expected_head=result["head"])
        self.store.tester = False
        reopened = self.reload()
        self.assertEqual(len(reopened.history()), MAX_REVISIONS + 2)
        self.assertEqual(reopened.head, rev.id)
        self.assertEqual(reopened.baseline, self.approval["revision_id"])
        self.assertEqual(reopened.get(result["head"]).semantic_lock_count, 1)
        self.refused(lambda: reopened.replace_semantic_locks([], expected_head=rev.id, note="denied"))
        self.assertEqual(reopened.head, rev.id)

    def test_regular_actor_refused_before_provider(self):
        self.store.tester = "true"  # even a truthy response is not a verified grant
        self.refused(self.chat)
        self.assertEqual(self.runner.calls, 0)
        self.assertEqual(len(self.store.docs), MAX_REVISIONS)

    def test_reservation_exhaustion_does_not_strand_saved_versions(self):
        # Exactly enough initial capacity for one worst-case document.
        with patch.object(recovery, "EXTRA_HISTORY_BYTES", MAX_STORE_BYTES + recovery.HISTORY_ROW_OVERHEAD):
            self.chat()
            self.refused(self.chat)
            self.assertEqual(self.runner.calls, 1)
            self.assertEqual(self.reload().head, self.store.docs[-1]["revision_id"])
            self.assertEqual(len(self.store.docs), MAX_REVISIONS + 1)
        # The metadata pass and row materialization each enforce the byte budget.
        with patch.object(recovery, "EXTRA_HISTORY_BYTES", recovery.HISTORY_ROW_OVERHEAD):
            self.store.project_state(PROJECT, actor_id=ACTOR)
            self.refused(lambda: self.store.workspace_snapshot(PROJECT, actor_id=ACTOR))
        with patch.object(recovery, "EXTRA_HISTORY_BYTES", 0):
            self.refused(lambda: self.store.project_state(PROJECT, actor_id=ACTOR))


if __name__ == "__main__":
    unittest.main()
