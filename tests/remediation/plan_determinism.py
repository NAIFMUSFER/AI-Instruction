"""Fixed revision ids and dates, and an approval that skips the review, for tests that
compare exports byte for byte or read them back.

``acs_plan_review`` takes ``uuid.uuid4`` and ``datetime.now``; inside ``deterministic()``
they count from 1 and stand at FIXED_NOW. Kept apart from test_shape_byte_identity.py so
a test that needs only these does not pull in the drawing kit's matplotlib.
"""
from __future__ import annotations

import contextlib
import itertools
from pathlib import Path
import sys
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import acs_plan_review  # noqa: E402

FIXED_NOW = "2026-01-01T00:00:00+00:00"


class _Uuid:
    """acs_plan_review's uuid, counting: plan_00000000000000000000000000000001, ..."""

    def __init__(self):
        self._n = itertools.count(1)

    def uuid4(self):
        return type("U", (), {"hex": "%032x" % next(self._n)})()


class _Clock:
    @staticmethod
    def now(tz=None):
        from datetime import datetime
        return datetime.fromisoformat(FIXED_NOW)


@contextlib.contextmanager
def deterministic():
    with mock.patch.object(acs_plan_review, "uuid", _Uuid()), \
            mock.patch.object(acs_plan_review, "datetime", _Clock):
        yield


def _force_approve(ws, rid):
    """Approve ``rid`` whatever its review says: the exports, not the review, are measured here."""
    ready = {"can_approve": True}
    ws.review = lambda _rid: ready
    ws._workspace.review = lambda _rid: ready
    try:
        ws.approve(rid, expected_head=rid, actor_label="byte-identity", confirmed=True,
                   acknowledge_concept_only=True)
    finally:
        del ws.review
        del ws._workspace.review
