"""Ready examples: an example's design opens free in an empty project.

Owner 2026-12-09: «المشاريع الأمثلة تأخذ تصميم جديد واستخدام الذكاء برصيد،
والمفروض تكون جاهزة».

Before this, «ابدأ بمثال وعدّله» filled the description only. To see an
example's design, the user started a new design. That design counted against
the trial's two and spent AI credit.

An example listed in public.acs_ready_examples now opens its ready design as V1
of an empty project. The design was made, checked and approved once. Opening
it:
  - makes no AI provider call;
  - writes no job row, so the trial's two designs are not touched;
  - runs the same geometry admission and 2D review gates as any other save.

The rows are ACS's own content, written with SQL by the general manager
(supabase/migrations/20261209150000_acs_ready_examples.sql). Any signed-in
account reads them with its own token; the server holds no service key.
"""
from __future__ import annotations

import copy
import re

from acs_plan_review import PlanError, _geometry

TABLE = "/rest/v1/acs_ready_examples"
ID = re.compile(r"^[a-z][a-z0-9_]{0,39}$")
LIST_MAX = 50
LABEL_MAX = 120
META_KEY = "acs_ready_example"
NOTE = "مثال جاهز من ACS، فُتح بلا استدعاء للذكاء الاصطناعي"
NOT_READY = "لا يوجد تصميم جاهز لهذا المثال بعد. يمكنك تصميمه من وصفه بالذكاء الاصطناعي."
NOT_EMPTY = ("يُفتح المثال الجاهز في مشروع جديد فارغ، حتى لا يختلط بتصميمك. "
             "أنشئ مشروعًا جديدًا ثم افتح المثال؛ لم يتغيّر شيء في هذا المشروع.")
NOT_AN_EXAMPLE = "هذه النسخة ليست تصميمًا جاهزًا من ACS؛ مجسّمها متاح بعد اعتماد مخططها."
UNREADABLE = "تعذّر قراءة الأمثلة الجاهزة الآن. حاول مجددًا بعد قليل؛ لم يتغيّر شيء في مشروعك."


def listed(store):
    """[{id, label}] of the ready examples. An unreadable list is an empty one:
    the examples then fill the description as before, and nothing fails."""
    try:
        rows = store._request("GET", TABLE + "?select=id,label&order=id.asc&limit=" + str(LIST_MAX))
    except PlanError:
        return []
    out = []
    for row in rows if isinstance(rows, list) else []:
        if (isinstance(row, dict) and isinstance(row.get("id"), str) and ID.fullmatch(row["id"])
                and isinstance(row.get("label"), str) and row["label"].strip()):
            out.append({"id": row["id"], "label": row["label"].strip()[:LABEL_MAX]})
    return out


def _load(store, example_id):
    if not isinstance(example_id, str) or not ID.fullmatch(example_id):
        raise PlanError("EXAMPLE_NOT_READY", NOT_READY)
    try:
        rows = store._request("GET", TABLE + "?id=eq." + example_id
                              + "&select=id,label,brief,requirements,model&limit=1")
    except PlanError:
        raise PlanError("STORE_UNAVAILABLE", UNREADABLE) from None
    row = rows[0] if isinstance(rows, list) and rows and isinstance(rows[0], dict) else None
    if (row is None or row.get("id") != example_id or not isinstance(row.get("model"), dict)
            or not isinstance(row.get("brief"), str) or not row["brief"].strip()
            or not isinstance(row.get("requirements"), list)):
        raise PlanError("EXAMPLE_NOT_READY", NOT_READY)
    return row


def open_example(store, project_id, actor_id, example_id):
    """Save the example's ready design as V1 of this empty project; its revision id.

    The design is saved as it was approved: its own stairs, roof, site and
    assumptions are not redrawn. Its brief and requirements come with it, so the
    review checks it against the example's own words. meta.acs_ready_example
    names the example. A project with any version is refused (nothing is
    written), so an example never lands on top of a design.
    """
    import acs_workspace_service as SERVICE
    from acs_plan_commands import _view_result
    from warehouse_vertical_stage_gate import draft_geometry_admission
    row = _load(store, example_id)
    # An example of a type closed during the trial (FB-01) is not opened.
    import acs_type_scopes as TS
    closed = TS.closed_plan(row["model"], row["brief"]) or (TS.closed_request(row["brief"]) or {}).get("type")
    if closed:
        raise PlanError("TRIAL_TYPE_CLOSED", TS.example_message(closed))
    ws = SERVICE.workspace(store, project_id, actor_id)
    if ws.head is not None:
        raise PlanError("EXAMPLE_PROJECT_NOT_EMPTY", NOT_EMPTY)
    label = str(row.get("label") or "").strip()[:LABEL_MAX]
    building = copy.deepcopy(row["model"])
    meta = building.get("meta") if isinstance(building.get("meta"), dict) else {}
    building["meta"] = dict(meta, **{META_KEY: {"id": row["id"], "label": label}})
    # A stored example the current checks no longer admit (its model, the geometry
    # admission or the 2D review) is not ready: nothing is saved, and the example
    # stays a description to design from.
    try:
        revision = ws.propose(building, brief=row["brief"], requirements=copy.deepcopy(row["requirements"]),
                              expected_head=None, note=NOTE + (" · «" + label + "»" if label else ""))
        issues, _ = _geometry(revision.model)
        if draft_geometry_admission(revision.model, issues)["blocking"]:
            raise PlanError("EXAMPLE_NOT_READY", NOT_READY)
        _view_result(ws, "generate", revision.id)
    except PlanError as exc:
        if exc.code == "EXAMPLE_NOT_READY":
            raise
        raise PlanError("EXAMPLE_NOT_READY", NOT_READY) from None
    store.save_revision(project_id, actor_id=actor_id, revision=revision, expected_head=None)
    return revision.id


def example_model(store, project_id, actor_id, revision_id):
    """The model of a ready design's own draft, for the 3D view before its approval.

    Owner 2026-12-24: the example's card promises a model to walk in at once, and
    the design opened on its 2D plan, its 3D only after an approval. Only the
    version an example was saved as is answered (meta.acs_ready_example, no
    parent): ACS's own content, which every signed-in account may read. Any other
    draft keeps the rules of its own preview (acs_edit_preview).
    """
    import acs_workspace_service as SERVICE
    if not isinstance(revision_id, str) or not 0 < len(revision_id) <= 160:
        raise PlanError("INVALID_PLAN_COMMAND", "النسخة غير محددة.")
    revision = SERVICE.workspace(store, project_id, actor_id).get(revision_id)
    meta = revision.model.get("meta")
    if revision.parent_id or not isinstance(meta, dict) or not isinstance(meta.get(META_KEY), dict):
        raise PlanError("EXAMPLE_MODEL_UNAVAILABLE", NOT_AN_EXAMPLE)
    return {"revision_id": revision.id, "model_hash": revision.model_hash, "building": revision.model}
