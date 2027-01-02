"""Connect the authenticated UI to the existing canonical revision aggregate.

Only the trusted parent admits provider geometry. Browser commands contain user
requirements or narrow element changes, never a replacement model or approval
receipt. Derived artifacts always cross the existing frozen-baseline gate.
"""
from __future__ import annotations

import base64
from collections import OrderedDict
from contextlib import nullcontext
import copy
import hashlib
import json
import math
import re
import sys
from pathlib import Path
import tempfile
import threading

from acs_plan_review import EPS, GEOMETRY_MESSAGES, PlanError, canonical, digest, _geometry
from acs_plan_store_reload import ensure_history_capacity, load_workspace
from acs_plan_commands import _command, _view_result
from acs_plan_bridge import carry_roof_for_admission, existing_geometry_verifier, owner_notes, owner_words
from acs_supabase_plan_store import PATIENCE_S

SCHEMA = "acs.connected-workspace/1.0"
# The quick generator's description limit (the page keeps 58000 for the note it adds).
QUICK_BRIEF_MAX_CHARS = 60000
OPTIONS = {
    "A": "اقتراح يركز على استثمار المساحة ضمن المتطلبات المؤكدة.",
    "B": "اقتراح يركز على وضوح الحركة وقرب الأنشطة المرتبطة، بلا ادعاء قياس الإنتاجية.",
    "C": "اقتراح يركز على فصل الاستخدامات ومرونة التوسع ضمن القيود المؤكدة.",
}

# A paid result (a quick generation or a written edit) that finishes after a newer
# revision was saved (for example a manual edit from another tab) is neither discarded
# nor allowed to replace that revision. The receipt keeps it as a separate version; the
# owner then chooses explicitly. No choice makes another provider request.
CONFLICT_CODE = "GENERATION_CONFLICT"
GENERATED_VERSION = "generated_version"


# A paid result that is sound and could not be put in the history: another version came first,
# or the store stayed away longer than it was waited for (acs_workspace_http._finished_late).
NOT_SAVED = ("STALE_REVISION", "STORE_UNAVAILABLE")


class GeneratedVersionConflict(PlanError):
    def __init__(self, building, current_head):
        PlanError.__init__(self, CONFLICT_CODE, geometry_failure_message(CONFLICT_CODE))
        self.building, self.current_head = building, current_head

    def checkpoint(self):
        return {"kind": GENERATED_VERSION, "building": self.building, "current_head": self.current_head}


# FB-15 (D1-26): a quick generation whose saved plan its own review blocks, after the
# free repairs, never ends SUCCEEDED. The job ends FAILED with this code and the saved
# draft's revision id: the jobs table knows RUNNING, SUCCEEDED and FAILED only, and a
# new state would need a database change. The job route names the outcome
# «needs_repair» with the blocking list (acs_workspace_http._job_view), and the job is
# not counted against the account's generation limit, up to two a day (acs_workspace_http._repair_allowance).
NEEDS_REPAIR_CODE = "PLAN_NEEDS_REPAIR"
NEEDS_REPAIR_OUTCOME = "needs_repair"
NEEDS_REPAIR_MESSAGE = ("حُفظ المخطط مسودة لا يمكن اعتمادها بعد: وجدت مراجعة ACS فيه ما يمنع اعتماده، "
                        "وجرّبنا التصحيحات المجانية فلم تكفِ. المسودة في قائمة النسخ، "
                        "ولا تُحسب من حد التوليد أول محاولتين كهذه في اليوم.")
BLOCKING_SHOWN = 12


class PlanNeedsRepair(PlanError):
    """Raised after the draft is saved: its revision id and its blocking list go on the job."""

    def __init__(self, revision_id, blocking, total=None):
        PlanError.__init__(self, NEEDS_REPAIR_CODE, NEEDS_REPAIR_MESSAGE)
        self.revision_id, self.blocking = revision_id, blocking
        # How many findings block it in all; the list shows at most BLOCKING_SHOWN.
        self.total = total if type(total) is int and total >= len(blocking) else len(blocking)


def generated_version(row):
    """The kept proposal of a conflict receipt, or None."""
    kept = row.get("checkpoint") if isinstance(row, dict) else None
    if (row.get("state") != "FAILED" or row.get("error_code") != CONFLICT_CODE or not isinstance(kept, dict)
            or kept.get("kind") != GENERATED_VERSION or not isinstance(kept.get("building"), dict)):
        return None
    return kept


def adoption_marker(job_id):
    return "task:" + job_id


FOLLOW_LINE = "معرّف متابعة التعديل: "         # the line under a written edit that ends with its mark


def saved_by(ws, job_id, *marks):
    """The version a job left in this project, by the mark its note ends with, whatever became
    of the job's own answer; or None. ``marks``: others that count, the latest version wins."""
    marks = (adoption_marker(job_id), *marks)
    return next((r["revision_id"] for r in reversed(list(ws.history())) if (r.get("note") or "").endswith(marks)), None)


def spent_text(calls):
    """What an AI job used, said the same way everywhere (live QA 2026-12-02, rule 5:
    «مجاني» on one card, dollars on another, «الرصيد» never explained): the AI
    requests it used, free for the owner in the trial."""
    if type(calls) is not int or calls <= 0:
        return ""
    count = ("طلب واحد" if calls == 1 else "طلبان" if calls == 2
             else str(calls) + (" طلبات" if calls <= 10 else " طلبًا"))
    return " استُخدم في هذه المحاولة " + count + " للذكاء الاصطناعي، مجانًا لك في الفترة التجريبية."


def unchanged_chat_message(row):
    """A chat job whose reply left the plan as it was: what the owner reads,
    with the model's reason (kept in the receipt) and the requests it used."""
    from acs_plan_bridge import CHAT_UNCHANGED_CODE, chat_unchanged_message
    if not isinstance(row, dict) or row.get("error_code") != CHAT_UNCHANGED_CODE:
        return None
    kept = row.get("checkpoint") if isinstance(row.get("checkpoint"), dict) else {}
    reason = kept.get("reason") if kept.get("kind") == "chat_unchanged" else None
    text = chat_unchanged_message(reason if isinstance(reason, str) and 0 < len(reason) <= 200 else None, kept.get("question") is True)
    return text + spent_text(row.get("provider_calls"))


def unchanged_outcome(row):
    """already_done / no_space / not_possible / unclear for a chat job that changed nothing."""
    from acs_plan_bridge import CHAT_UNCHANGED_CODE, FOOTPRINT_CODE, outcome_of
    if isinstance(row, dict) and row.get("error_code") == FOOTPRINT_CODE:
        return "no_space"                                       # rooms that do not fit the building
    if not isinstance(row, dict) or row.get("error_code") != CHAT_UNCHANGED_CODE:
        return None
    kept = row.get("checkpoint") if isinstance(row.get("checkpoint"), dict) else {}
    return outcome_of(kept.get("reason"), kept.get("outcome"))


def proposal_of(row):
    """The kept «مقاس مقترح» of a chat job ({..., building}), or None."""
    from acs_plan_bridge import CHAT_PROPOSED_CODE
    kept = row.get("checkpoint") if isinstance(row, dict) else None
    if (not isinstance(row, dict) or row.get("error_code") != CHAT_PROPOSED_CODE or not isinstance(kept, dict)
            or kept.get("kind") != "proposed_size" or not isinstance(kept.get("proposal"), dict)):
        return None
    return kept


def public_proposal(proposal):
    """What the page shows of a proposal: the room and the sizes, never geometry."""
    if not isinstance(proposal, dict):
        return None
    sizes = {}
    for key in ("proposed", "requested", "before"):
        value = proposal.get(key)
        if isinstance(value, list) and len(value) == 2 and all(type(v) in (int, float) for v in value):
            sizes[key] = [round(float(v), 2) for v in value]
    if "proposed" not in sizes:
        return None
    name = proposal.get("room_name")
    return dict(sizes, room_name=name if isinstance(name, str) else None)


def proposed_message(row):
    """The owner's message of a kept «مقاس مقترح», with the requests it used."""
    from acs_plan_bridge import proposed_size_message
    kept = proposal_of(row)
    if kept is None:
        return None
    return proposed_size_message(kept["proposal"]) + spent_text(row.get("provider_calls"))


# A written edit that failed, said as an edit (live QA 2026-12-02: P-3's
# ACS_UPSTREAM_INVALID_JSON and A-3's 14-minute timeout said nothing or «احتُفظ
# بالمراحل», which an edit does not have): what happened, that nothing was saved,
# and what the attempt used. The page adds the way on.
CHAT_FAILURES = {
    "ACS_UPSTREAM_INVALID_JSON": "أعاد الذكاء الاصطناعي ردًا لا يمكن تطبيقه على مخططك، فلم يُطبّق التعديل.",
    "ACS_UPSTREAM_TRAILING_JSON": "أعاد الذكاء الاصطناعي ردًا لا يمكن تطبيقه على مخططك، فلم يُطبّق التعديل.",
    "ACS_UPSTREAM_TRUNCATED": "انقطع رد الذكاء الاصطناعي قبل أن يكمل المخطط، فلم يُطبّق التعديل.",
    "ACS_UPSTREAM_NO_VISIBLE_OUTPUT": "لم يُكمل الذكاء الاصطناعي رده على طلبك، فلم يُطبّق التعديل.",
    "ACS_UPSTREAM_EMPTY_RESPONSE": "لم يُعد الذكاء الاصطناعي ردًا على طلبك، فلم يُطبّق التعديل.",
    "ACS_UPSTREAM_TIMEOUT": "تأخر رد خدمة الذكاء الاصطناعي حتى انتهت مهلته، فلم يُطبّق التعديل.",
    "ACS_UPSTREAM_CONNECTION": "انقطع الاتصال بخدمة الذكاء الاصطناعي أثناء التعديل، فلم يُطبّق.",
    "PROVIDER_OUTCOME_UNKNOWN": "توقف التعديل قبل أن يكتمل (أُعيد تشغيل الخادم)، فلم يُطبّق.",
    # D4-05 (FB-24): a deploy cut the edit; the page adds «أرسل التعديل مرة أخرى كما هو».
    "SERVER_RESTART": "توقف التعديل قبل أن يكتمل لأن الخادم أُعيد تشغيله لتحديثه، فلم يُطبّق.",
    "GENERATION_WORKER_FAILED": "تعذّر إكمال التعديل بسبب خطأ داخلي في الخادم، فلم يُطبّق.",
    "GENERATION_FAILED": "تعذّر إكمال التعديل بسبب خطأ داخلي في الخادم، فلم يُطبّق.",
    "ACS_PROVIDER_BUDGET_EXHAUSTED": "بلغ التعديل حد طلبات الذكاء الاصطناعي (3) قبل أن يكتمل، فلم يُطبّق.",
    # Launch test round 4 (L4-3): «لم يجتز المخطط فحص الهندسة. تفاصيل هذه المحاولة القديمة غير
    # محفوظة» seconds after the edit, with no way on. What happened, plainly; the page adds the way on.
    "INVALID_GEOMETRY": ("أعاد الذكاء الاصطناعي مخططًا لم يجتز فحص الهندسة (غرف متداخلة، أو خارج حدود "
                         "الأرض، أو بمقاسات غير صالحة)، فلم يُطبّق التعديل."),
    # Phone QA 2026-12-08 (FV-2, FA-2): a resize the reply did by pushing rooms past
    # the building line or outside the building. The receipt's own words name the
    # rooms and the largest size that fits (acs_plan_bridge.footprint_proposal).
    "CHAT_EDIT_OUTSIDE_FOOTPRINT": ("لا يتسع ما طلبته داخل حدود المبنى وخط البناء: كان رد الذكاء الاصطناعي "
                                    "سيُخرج غرفة عنها، فلم يُطبّق التعديل."),
}


def chat_failure_message(row):
    """A failed written edit's message, or None for a code with its own."""
    if not isinstance(row, dict):
        return None
    text = CHAT_FAILURES.get(row.get("error_code"))
    from acs_plan_bridge import FOOTPRINT_CODE
    kept = row.get("checkpoint") if isinstance(row.get("checkpoint"), dict) else {}
    said = kept.get("reason") if kept.get("kind") == "chat_unchanged" else None
    if row.get("error_code") == FOOTPRINT_CODE and isinstance(said, str) and 0 < len(said) <= 520:
        return said + spent_text(row.get("provider_calls"))     # it says that nothing was saved
    stopped = kept.get("reason") if kept.get("kind") == "geometry_refused" else None
    if row.get("error_code") == "INVALID_GEOMETRY" and isinstance(stopped, str) and 0 < len(stopped) <= 520:
        # What stopped it (acs_plan_review.GeometryRefused); a job of before kept the code alone.
        return "لم يُطبّق التعديل: " + stopped + " نسختك كما هي." + spent_text(row.get("provider_calls"))
    if row.get("error_code") == "ACS_TIMEOUT":
        from acs_generation_job import DEFAULT_TIMEOUT_S
        text = ("لم يُنهِ الذكاء الاصطناعي التعديل خلال مهلته (" + str(max(1, round(DEFAULT_TIMEOUT_S / 60)))
                + " دقيقة)، فأوقفناه ولم يُطبّق.")
    if text is None:
        return None
    return text + " نسختك كما هي." + spent_text(row.get("provider_calls"))


def _m2(value):
    return ("%.2f" % value).rstrip("0").rstrip(".") + " م²"


def rooms_exceed_message(preflight):
    """FB-07 (D3-16): a warehouse whose confirmed room minima exceed its building area, in
    the owner's words: each room and its area, their total, the building's area, what to
    change. brief-program.mjs (roomsExceedMessage) says the same on the page, for free."""
    from acs_storey_names import role_label
    import re
    named = []
    for role, area in (preflight.get("rooms") or [])[:12]:
        words = role if re.search(r"[\u0600-\u06FF]", role) else role_label(role) or "«%s»" % role[:40]
        named.append("%s %s" % (words, _m2(area)))
    return ("مجموع أقل مساحات الغرف التي أكدتها في المستودع (%s) هو %s، وهو أكبر من مساحة المبنى المستهدفة %s. "
            "قلّل مساحة غرفة أو أكثر، أو كبّر مساحة المبنى، ثم أعد المحاولة؛ لن يصغّر ACS غرفة أكدتها دون "
            "موافقتك، ولم يُرسل أي طلب مدفوع." % ("، ".join(named), _m2(preflight.get("hard_indoor_area_m2") or 0),
                                                _m2(preflight.get("building_target_m2") or 0)))


def geometry_failure_message(code):
    messages = {
        # FB-07 (D3-16): the warehouse checks before any paid step, and the fit after the plan.
        "WAREHOUSE_ROOMS_EXCEED_BUILDING":"مجموع أقل مساحات الغرف التي أكدتها في المستودع أكبر من مساحة المبنى المستهدفة. "
                                          "قلّل مساحة غرفة أو أكثر، أو كبّر مساحة المبنى، ثم أعد المحاولة؛ لم يُرسل أي طلب مدفوع.",
        "INFEASIBLE_HARD_PROGRAM":"لم تتسع أقل مساحات الغرف التي أكدتها في المستودع داخل مساحة المبنى المستهدفة، فلم تُحفظ نسخة. "
                                  "قلّل مساحة غرفة أو أكثر، أو كبّر مساحة المبنى، ثم أعد المحاولة.",
        "WAREHOUSE_BUILDABLE_ENVELOPE_NOT_VERIFIED":"مساحة المبنى المستهدفة تستهلك كامل مساحة الموقع في مشروع من دور واحد. "
                                                    "أدخل مساحة مبنى أصغر أو موقعًا أكبر؛ لن يخترع ACS ارتدادات أو أبعادًا تنظيمية.",
        "WAREHOUSE_BUILDING_TARGET_INFEASIBLE":"مساحة المبنى المستهدفة أكبر من المساحة المتاحة في الموقع بعدد الأدوار المؤكد. "
                                               "عدّل مساحة المبنى أو أبعاد الموقع أو عدد الأدوار ثم أعد المحاولة.",
        "ACS_TIMEOUT":"انتهت مهلة المعالجة وحالة الطلب لدى المزود غير مؤكدة. لن يبدأ استدعاء مكرر تلقائيًا.",
        "ACS_UPSTREAM_TIMEOUT":"تأخر رد خدمة التوليد وحالة الطلب لدى المزود غير مؤكدة. لم يُعَد إرسال الطلب تلقائيًا.",
        "ACS_UPSTREAM_CONNECTION":"انقطع اتصال خدمة التوليد وحالة الطلب غير مؤكدة. لم يُعَد إرسال الطلب تلقائيًا.",
        "GENERATION_WORKER_FAILED":"تعذّر إكمال الطلب بسبب خطأ داخلي في الخادم. يمكنك إرساله مرة أخرى.",
        "PROVIDER_OUTCOME_UNKNOWN":"توقفت متابعة المهمة أو أُلغيت. لا يمكن الجزم بأن المزود لم ينفذها؛ لم تُعَد تلقائيًا، ولا تسمح هذه الحالة باستئناف مكرر.",
        # D4-05 (FB-24): the job route says more (acs_workspace_http._restart_message).
        "SERVER_RESTART":"توقف الطلب قبل أن يكتمل لأن الخادم أُعيد تشغيله لتحديثه، ونسختك كما هي.",
        # A job runs with the member's own sign-in; refused mid-job (live 2026-12-02:
        # the token ended), it saved nothing. Never «توقف الخادم».
        "PROJECT_ACCESS_DENIED":"انتهت جلسة دخولك أثناء المهمة، فتوقفت ولم تُحفظ منها نسخة جديدة. يمكنك إرسال الطلب مرة أخرى.",
        "GENERATION_BUSY":"كل مسارات التوليد مشغولة حاليًا. حاول بعد قليل.",
        "ROOF_PREFERENCE_CONFLICT":"أعاد المقترح سطحًا رغم اختيارك إزالة السطح. لم تُحفظ المحاولة وبقيت نسختك السابقة كما هي. يمكنك إعادة تفعيل السطح صراحة من أدوات المخطط إذا أردت إضافته.",
        "STAIR_RESOURCE_LIMIT":"تجاوز تفصيل الدرج الحد المدعوم لهذا الطلب. قلّل عدد الأدوار أو نوى الدرج ثم ابدأ طلبًا جديدًا؛ لم تُحفظ المحاولة ولم يُكرّر استدعاء المزود.",
        "CONTEXT_DETAILS_RESOURCE_LIMIT":"تجاوزت التفاصيل الافتراضية الحد المدعوم لهذا الطلب. قلّل عدد المساحات أو العناصر ثم ابدأ طلبًا جديدًا؛ لم تُحفظ المحاولة ولم يُكرّر استدعاء المزود.",
        "CONTEXT_DETAILS_PROVENANCE_INVALID":"تعذّر التحقق من مصدر التفاصيل الافتراضية؛ لم تُحفظ المحاولة. راجع بيانات المصدر قبل بدء طلب جديد.",
        "RESIDENTIAL_SHELL_ONLY":"المقترح لم يفصل الشقق إلى غرف داخلية. أعد المحاولة مع برنامج الغرف المختار.",
        "RESIDENTIAL_CORE_MISSING":"لم يكتمل اتصال الدرج بين الأدوار في المقترح.",
        "PLAN_DETAIL_INCOMPLETE":"لم يكتمل تفصيل الفتحات.",
        "PLAN_LAYOUT_INCOMPLETE":"لم يكتمل توزيع الغرف بعد محاولة التصحيح. راجع البرنامج والمساحة.",
        "PLAN_SOURCE_READ_MALFORMED":"لم يُعد الذكاء الاصطناعي قراءة صالحة للمخطط حتى بعد إعادة واحدة. لم تُحفظ نسخة، والملف محفوظ؛ أعد القراءة لاحقًا.",
        "PLAN_SOURCE_GEOMETRY_INCOMPLETE":"تعذّر استخراج حدود الغرف دون تداخل بعد مراجعة الصورة. راجع وضوح الصفحة والأبعاد المرجعية ثم أعد القراءة؛ الملف الأصلي محفوظ ولم يُعد ترتيب غرفه تلقائيًا.",
        NEEDS_REPAIR_CODE:NEEDS_REPAIR_MESSAGE,
        CONFLICT_CODE:"حُفظت نسخة أحدث بينما كان طلبك يعمل، فاحتفظنا بنتيجته منفصلة ولم نضعها فوقها. اختر ما تريده منهما؛ الآخر يبقى محفوظًا، ولن يُحسب طلب جديد.",
        "STALE_REVISION":"تغيّرت النسخة الحالية أثناء العملية، فلم تُحفظ نتيجتها فوق النسخة الأحدث. افتح آخر نسخة؛ لن يُعاد الطلب تلقائيًا.",
        "OPENING_IDENTITY_INVALID":"بعض أبواب أو نوافذ هذه النسخة بلا معرّف صالح، فلم يبدأ التعديل ولم يُرسل أي طلب إلى الذكاء الاصطناعي. نسختك بقيت كما هي.",
    }
    if code == "TRIAL_TYPE_CLOSED":
        import acs_type_scopes as TS
        return TS.file_job_message()
    if code in messages:
        return messages[code]
    from acs_plan_bridge import CHAT_UNCHANGED_CODE, chat_unchanged_message
    if code == CHAT_UNCHANGED_CODE:
        return chat_unchanged_message()
    import acs_api_errors as E
    if code in E.OPERATOR_ALERT_CODES:
        # The provider account's usage limit or credit (live 2026-11-29): on our
        # side, the team alerted, nothing charged. Never the provider's words.
        return E.OPERATOR_PAUSE_AR
    if code == "ACS_PROVIDER_BUDGET_EXHAUSTED":
        return "استُعملت كل طلبات الذكاء الاصطناعي المسموح بها لهذا التوليد قبل أن يكتمل المخطط."
    if code == "INVALID_GEOMETRY":
        # Launch test round 4 (L4-3): never «القديمة» (it was seconds old), and a way on.
        return ("لم يجتز المخطط الناتج فحص الهندسة (غرف متداخلة، أو خارج حدود الأرض، أو بمقاسات غير صالحة)، "
                "فلم يُحفظ ولم تتغير نسختك. أعد المحاولة بطلب أبسط: تغيير واحد في كل مرة.")
    if isinstance(code, str) and code.startswith("PLAN_GEOMETRY_"):
        return GEOMETRY_MESSAGES.get(code[len("PLAN_GEOMETRY_"):])
    from acs_floor_program import FLOOR_NOT_FITTED, floor_name
    if isinstance(code, str) and code.startswith(FLOOR_NOT_FITTED) and code[len(FLOOR_NOT_FITTED):].isdigit():
        return ("لم يكتمل مقترح الذكاء الاصطناعي، وتعذّر على التوزيع البديل الحتمي ترتيب غرف "
                + floor_name(int(code[len(FLOOR_NOT_FITTED):]))
                + " ببرنامجه ومقاساته داخل كتلة المبنى. لم تُحفظ نسخة بأدوار متطابقة. راجع برنامج هذا الدور ومقاساته "
                "أو ارفع حد طلبات الذكاء الاصطناعي ثم أعد المحاولة.")
    return None


def checked_command(command, allowed):
    _command(command)
    if set(command) - (set(allowed) | {"action"}):
        raise PlanError("INVALID_PLAN_COMMAND", "الطلب يحتوي حقولاً غير مدعومة.")
    return json.loads(canonical(command))


def plan_openings(model):
    """Doors, windows and loading doors of every level as plan lines for the page's
    2D review plan. Launch test 2026-12-02: the warehouse's four loading doors
    (W-1) were drawn in the 3D, PDF, DXF and IFC but not on screen; a dock row is a
    line per door, at its pitch, as the sheets draw it. An outside door named as an
    emergency exit carries ``exit`` and the side it opens to (C-3), so the page
    labels it «مخرج طوارئ» as the sheets do."""
    from acs_storey_geometry import exit_outward, is_emergency_exit
    import acs_room_shape as RS
    def finite(v):
        return type(v) in (int, float) and math.isfinite(v)
    from acs_residential_access import one_doorway
    model, openings = one_doorway(model), []
    for level in model["levels"]:
        rooms = [r for r in model["floors"][level["template"]]["rooms"] if isinstance(r, dict)]
        for room in rooms:
            x, z, w, d = room["rect"]
            def line(edge, offset, width):
                if edge in {"N", "S"}:
                    return [x+offset-width/2, z+(d if edge == "S" else 0), x+offset+width/2, z+(d if edge == "S" else 0)]
                return [x+(w if edge == "E" else 0), z+offset-width/2, x+(w if edge == "E" else 0), z+offset+width/2]
            for kind in ("doors", "windows"):
                for opening in room.get(kind, []) or []:
                    if not isinstance(opening, dict):
                        continue
                    edge, offset = opening.get("edge"), opening.get("offset")
                    width = opening.get("width", opening.get("w"))
                    if edge not in {"N", "S", "E", "W"} or not all(finite(v) for v in (offset, width)) or width <= 0:
                        continue
                    row = {"level_index": level["index"], "template": level["template"], "room_id": room["id"],
                           "kind": kind, "line": line(edge, offset, width)}
                    if kind == "doors" and is_emergency_exit(opening):
                        a, b = (row["line"][0], row["line"][2]) if edge in {"N", "S"} else (row["line"][1], row["line"][3])
                        fixed = row["line"][1] if edge in {"N", "S"} else row["line"][0]
                        outward = exit_outward(rooms, "x" if edge in {"N", "S"} else "z", fixed, a, b, opening, level["index"])
                        if outward is not None:
                            row.update({"exit": True, "outward": outward})
                    openings.append(row)
            # A bay's or a chamfer's door or window: a line across its facet at its centre
            # (acs_room_shape.feature_openings), a chord where the facet is an arc.
            for f in RS.feature_openings(room) if RS.has_shape(room) else ():
                width = f.get("width")
                if finite(width) and width > 0:
                    (px, pz), (nx, nz) = f["point"], f["normal"]
                    tx, tz = -nz * width / 2, nx * width / 2
                    openings.append({"level_index": level["index"], "template": level["template"], "room_id": room["id"],
                                     "kind": f["kind"], "line": [px - tx, pz - tz, px + tx, pz + tz]})
            for dock in room.get("docks") or []:
                if not isinstance(dock, dict) or dock.get("edge") not in {"N", "S", "E", "W"}:
                    continue
                if not all(finite(dock.get(k)) for k in ("offset", "width", "pitch")) or type(dock.get("count")) is not int \
                        or dock["width"] <= 0:
                    continue
                for i in range(max(1, min(dock["count"], 24))):
                    openings.append({"level_index": level["index"], "template": level["template"],
                                     "room_id": room["id"], "kind": "docks",
                                     "line": line(dock["edge"], dock["offset"] + dock["pitch"] * i, dock["width"])})
    return openings


def workspace(store, project_id, actor_id):
    return load_workspace(store, project_id, actor_id=actor_id, verifier=existing_geometry_verifier)


# Audit SC-05: one state request reviewed the same revision three times (view,
# _view_result and its review packet), and every later open of the project did
# it all again. A review reads only the revision's bound content (model, brief,
# rows, room and semantic locks), its parent's model and the verifier, all
# immutable, so the report is kept per process under exactly those. A report whose
# verifier failed (VERIFICATION_UNAVAILABLE) is never kept: the next open tries
# again. Approval never reads this cache.
REVIEW_CACHE_MAX = 64
_review_cache: OrderedDict = OrderedDict()
_review_cache_lock = threading.Lock()
# Concurrent tabs can all miss the same cold entry. Serialize just that build,
# with bounded lock storage. Packet builders call review, so use separate locks.
_review_builders = tuple(threading.Lock() for _ in range(64))


def _review_key(ws, revision_id):
    try:
        bound = ws.get(revision_id)
        parent_id = bound.parent_id
        parent = ws.get(parent_id).model_hash if parent_id else None
        # A version the owner approved is reviewed under the room minimums it was
        # approved under (acs_residential_access.approved_context, B13).
        approved = ws.approved(revision_id)
        # The verifier the workspace was built with (workspace() reads this name).
        return (revision_id, bound.bound_content_hash, parent_id, parent, approved, existing_geometry_verifier)
    except Exception:
        return None  # reviewed as before, and nothing is kept


def _keep_review(report) -> bool:
    return isinstance(report, dict) and not any(
        isinstance(i, dict) and i.get("code") == "VERIFICATION_UNAVAILABLE"
        for i in (report.get("issues") or []) + (report.get("advisories") or []))


def cached_reviews(ws):
    """Have this request's workspace read and fill the review cache (SC-05).

    Each caller gets its own copy, so no caller can change what another reads."""
    compute = ws.review

    def cached(key):
        with _review_cache_lock:
            kept = _review_cache.get(key)
            if kept is not None:
                _review_cache.move_to_end(key)
        return kept

    def review(revision_id):
        key = _review_key(ws, revision_id)
        if key is None:
            return compute(revision_id)
        # A ready item never waits for an unrelated cold build on its stripe.
        kept = cached(key)
        if kept is not None:
            return copy.deepcopy(kept)
        with _review_builders[hash(key) % len(_review_builders)]:
            kept = cached(key)
            if kept is not None:
                return copy.deepcopy(kept)
            report = compute(revision_id)
            if _keep_review(report):
                detached = copy.deepcopy(report)
                with _review_cache_lock:
                    _review_cache[key] = detached
                    _review_cache.move_to_end(key)
                    while len(_review_cache) > REVIEW_CACHE_MAX:
                        _review_cache.popitem(last=False)
            return report

    ws.review = review
    return ws


# Keep only read-only projections. The full response (membership, head,
# history, authority, object actions) is rebuilt from a fresh snapshot.
# Bound both account count and retained payload memory on the small host.
PACKET_CACHE_MAX = 32
PACKET_CACHE_BYTES = 8 * 1024 * 1024
_packet_cache: OrderedDict = OrderedDict()
_packet_lock = threading.Lock()
_packet_builders = tuple(threading.Lock() for _ in range(32))


def _state_projection(ws, revision_id, report, project_id, actor_id, model):
    from tools.acs_plan_review_packet import build_review_packet

    def build():
        packet = build_review_packet(ws, revision_id)
        # The dimensions, like the sheet, depend on this immutable revision.
        # As before, losing the optional measurement cannot hide the plan.
        try:
            import acs_room_dimensions as RD
            sizes = RD.view(model)
        except Exception:
            sizes = None
        return packet, sizes

    key = _review_key(ws, revision_id)
    # A failed verifier is retried on the next open. Match the exact review
    # rendered, including the parent, semantic locks and approval context.
    with _review_cache_lock:
        cacheable = key is not None and key in _review_cache
    if not cacheable or not _keep_review(report):
        return build()
    revision = ws.get(revision_id)
    try:
        key = (project_id, actor_id, key, revision.number, digest(report))
    except PlanError:
        return build()

    def read():
        with _packet_lock:
            cached = _packet_cache.get(key)
            if cached is not None:
                _packet_cache.move_to_end(key)
        if cached is not None:
            packet, raw_sizes, _ = cached
            return dict(packet), json.loads(raw_sizes)
        return None

    # Serialize duplicate cold builds across tabs, never the store read,
    # authorization, or the warm path. Recheck after acquiring a stripe.
    hit = read()
    if hit is not None:
        return hit
    with _packet_builders[hash(key) % len(_packet_builders)]:
        hit = read()
        if hit is not None:
            return hit
        packet, sizes = build()
        if sizes is None:
            return packet, sizes
        from acs_room_dimensions import complete_view
        if not complete_view(model, sizes):
            return packet, sizes
        # Store only immutable values, charged to the same 8 MiB budget.
        raw_sizes = json.dumps(sizes, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        size = sys.getsizeof(packet["payload_json"]) + sys.getsizeof(raw_sizes)
        if size <= PACKET_CACHE_BYTES and PACKET_CACHE_MAX > 0:
            with _packet_lock:
                _packet_cache[key] = (dict(packet), raw_sizes, size)
                total = sum(entry[2] for entry in _packet_cache.values())
                while len(_packet_cache) > PACKET_CACHE_MAX or total > PACKET_CACHE_BYTES:
                    _, older = _packet_cache.popitem(last=False)
                    total -= older[2]
        return packet, sizes


# Where a line stands in what he reads before he approves: his written edit first, then what the AI's
# reading confirms, the storeys, what he ruled out, the flats and rooms, what is missing, the sizes,
# the land, and the rest. A line the AI read another way comes last.
_ORDER = ({"level_count", "stated_level_max"},
          {"stated_units_per_level", "unit_count_per_level", "stated_room_count", "room_count", "room_count_by_level"},
          {"stated_space_present"},
          {"stated_room_size_m", "stated_room_area_m2", "stated_other_area_m2", "stated_pool_size_m", "stated_clear_height_m",
           "room_area_m2"},
          {"site_width_m", "site_depth_m", "stated_plot_m", "stated_plot_area_m2", "stated_setback_m", "stated_parking_count"})


def _place(line, metric, ask):
    if line["judged"] == "misread":
        return 9
    if line["edit"]:
        return 0
    if line["judged"] == "right":
        return 1
    storeys, homes, there, sizes, land = (metric in kinds for kinds in _ORDER)
    code = str(line["code"] or "")
    return (2 if storeys else 3 if ask["held_out"] else 4 if homes else 5 if there or code.endswith("_MISSING")
            else 6 if sizes or ask["size"] else 7 if land or code.startswith(("SITE_", "PLOT_")) else 8)


def differences(model, issues, items, rows):
    """What the plan does not do of what was read in his sentences, one line each and complete: he
    approves the plan by accepting these keys (acs_plan_review.approve). ``items`` are the review
    findings the page gets, in the order of ``issues``; ``rows`` the requirements by id."""
    import acs_brief_check as BRIEF
    judged, out = BRIEF.readings(model), []
    for issue, item in zip(issues, items):
        ask = issue.get("ask")
        if not isinstance(ask, dict):
            continue
        row = rows.get(issue.get("requirement_id"))
        state, meant = judged.get((BRIEF.finding_key(row, issue), issue.get("message"))) or (None, "")
        own = not ask["size"] and (ask["own"] or state == "right")
        why = {"right": "قرأها الذكاء الاصطناعي كما قرأناها، فالأرجح أنها طلبك.",
               "misread": "قرأ الذكاء الاصطناعي وصفك كاملًا، ويرى أن المقصود غير ذلك%s."
                          % (": " * bool(meant) + owner_words(meant, model).strip().rstrip(". "))}.get(state)
        line = {"key": ask["key"], "code": issue.get("code"), "requirement_id": issue.get("requirement_id"),
                "room_ref": item["room_ref"], "said": ask["said"], "understood": ask["understood"], "drawn": ask["drawn"],
                "group": "sizes" if ask["size"] else "own" if own else "common", "tick": ask["tick"] if own else None,
                "why": why, "judged": state, "edit": ask["edit"], "accept_design_value": item.get("accept_design_value") is True,
                "room_size": item.get("room_size"), "change": item.get("change")}
        out.append((_place(line, row.get("metric") if isinstance(row, dict) else None, ask), len(out), line))
    return [line for _, _, line in sorted(out, key=lambda entry: entry[:2])]


def view(store, project_id, actor_id, revision_id=None):
    ws = cached_reviews(workspace(store, project_id, actor_id))
    rid = revision_id or ws.head
    if rid is None:
        return {"schema": SCHEMA, "ok": True, "head": None, "baseline": None, "history": [], "revision_id": None}
    revision = ws.get(rid)
    # revision.model decodes the entire snapshot. Share one detached model
    # among the read-only projections within this call only.
    review_model = revision.model
    room_sizes = None

    def packet(current, selected, report):
        nonlocal room_sizes
        review_packet, room_sizes = _state_projection(current, selected, report, project_id, actor_id, review_model)
        return review_packet

    wall_pass = nullcontext()
    if len(revision.revision.model_json) <= 65536:
        from acs_room_dimensions import read_only_wall_pass
        wall_pass = read_only_wall_pass()
    with wall_pass:
        result = _view_result(ws, "state", rid, state_packet=packet)
    meta = review_model.get('meta')
    assumptions = meta.get('assumptions', []) if isinstance(meta,dict) else []
    assumptions = [v[:1000] for v in assumptions if isinstance(v,str)][:64] if isinstance(assumptions,list) else []
    # A line the AI wrote in another language is sent apart, as written, and opened from
    # its count line (D3-02): nothing the AI noted is dropped.
    assumptions, other_language = owner_notes(assumptions, review_model)
    openings = plan_openings(review_model)
    report = ws.review(rid)
    # The rows as the review holds them: a brief row read again from this version's
    # brief stands for its stored reading (acs_brief_check.current_rows). Shown only;
    # the stored rows, and so the version's hashes, do not change.
    import acs_brief_check as BRIEF
    rows = BRIEF.current_rows(json.loads(revision.requirements_json), revision.brief)
    stated = {r.get("id"): r for r in rows if isinstance(r, dict)}
    # A stated plot size or floor count the design misses is said with its remedy
    # (mismatch_message); every other mismatch carries its own words (FE-2).
    findings = _finding_rows(review_model, report.get("issues", [])[:512], stated)
    for item in findings:
        row = stated.get(item["requirement_id"])
        if item["code"] == "REQUIREMENT_MISMATCH" and isinstance(row, dict) \
                and designed_value(review_model, row.get("metric"), row, revision.brief) is not None:
            item["accept_design_value"] = True     # the owner may take the design's value instead (#1)
    for item, issue in zip(findings, report.get("issues", [])[:512]):
        if isinstance(issue.get("ask"), dict):     # read in his words: he accepts it, it does not hold the plan
            item["asked"] = True
            if BRIEF.ask_request(issue["ask"]):       # what «اطلب إصلاحها بالكتابة» asks for
                item["change"] = BRIEF.ask_request(issue["ask"])
        if isinstance(issue.get("accept"), str):
            item["accept_room"] = issue["accept"]  # «أقبل غرفة بلا نافذة/ضيقة», this room only (#7)
        if isinstance(issue.get("answer"), dict):  # a question only he can answer, and its button (street_answer)
            item["answer"] = issue["answer"]
        if isinstance(issue.get("change"), str):   # what «اطلب إصلاحها بالكتابة» asks for, where the note says more
            item["change"] = issue["change"]
        if isinstance(issue.get("place"), str):    # the storeys it is about, where its layout is drawn for others too
            item["place"] = issue["place"]
    # Owner 2026-12-01: a room size he stated that the design does not keep is his
    # to approve («مقاس مقترح»), or a new version grown to it (clear_sizes_version).
    from acs_room_dimensions import size_targets
    sized = {r.get("id"): r for r in brief_size_rows(revision)}
    for item in findings:
        row = sized.get(item["requirement_id"])
        if item["code"] == "REQUIREMENT_MISMATCH" and row is not None \
                and any(rooms for _, rooms in size_targets(review_model, [row])):     # a room that is not drawn does not grow
            item["room_size"] = "proposed" if isinstance(row.get("proposed"), list) else "short"
    approved = ws.approved(rid)
    result["differences"] = differences(review_model, report.get("issues", [])[:512], findings, stated) \
        if rid == ws.head and not approved else []
    if approved and ws.accepted(rid):
        result["accepted_differences"] = ws.accepted(rid)
    # Advisory plot findings are shown with the others but never block approval.
    findings += [{"code": item.get("code"), "severity": "advisory",
                  "message": ("ملاحظة استشارية لا تمنع الاعتماد: " + str(item.get("message") or ""))[:1000],
                  "requirement_id": None, "room_ref": item.get("room_ref")}
                 for item in BRIEF.unmeasured_once(report.get("advisories") or [])[:128]]
    result.update({"schema": SCHEMA, "ok": True, "brief": revision.brief,
                   "openings":openings,
                   "planning_assumptions":assumptions,
                   "assumptions_other_language": other_language,
                   "requirements": rows,
                   "review_findings": findings,
                   # B6: what ACS did not do from his request, in his words, pinned on the
                   # result card (a shape drawn straight, an element not drawn yet). A shape ACS
                   # draws (stage 4) is listed only where this plan does not have it.
                   # What the AI's own reading found missing has its own card («brief_judgement»).
                   "not_done": [r for r in BRIEF.not_done(rows, review_model, revision.brief) if not r.get("judged")],
                   # What the review did not check for this building type (B1).
                   "type_scope": report.get("type_scope")})
    from acs_edit_preview import edit_preview
    preview = edit_preview(ws, revision, result["history"])
    if preview:
        result["edit_preview"] = preview
    plot = meta.get("acs_plot_rules") if isinstance(meta, dict) else None
    if plot is not None:
        from acs_plot_rules import summary
        result["plot_rules"] = summary(review_model, plot)
    if isinstance(meta, dict) and isinstance(meta.get("acs_plan_source"), dict):
        from acs_plan_sources import review_view
        result["plan_source"] = review_view(meta)  # original beside the draft, suggested changes
    # Every room's clear size between the wall faces, as the sheets give it (owner 2026-12-01).
    result["room_sizes"] = room_sizes
    # Step-01 inputs travel with the revision, so another device restores them.
    # FB-35: what ACS repaired by itself when this version was made, in plain Arabic.
    import acs_self_heal as SH
    result["repairs"] = SH.view_rows(review_model)
    # His request item by item, as the AI read it against the design (acs_brief_judge).
    import acs_brief_judge as JUDGE
    # What ACS measured another way is in the findings above, so the card does not say that it was found.
    differing = [stated[i["requirement_id"]].get("evidence") for i in report.get("issues") or [] if i.get("requirement_id") in stated]
    judged = JUDGE.owner_view(review_model, revision.brief, [words for words in differing if isinstance(words, str)])
    unproved = ((result.get("authority") or {}).get("grader") or {}).get("why") in ("brief_review", "brief_changed")
    result["brief_judgement"] = judged and dict(judged, **({"unproved": True} if unproved else {}), demands=[
        dict(d, why=owner_words(d["why"], review_model).strip()) for d in judged["demands"]])
    import acs_brief_reader as BRIEF
    result["plot_input"] = BRIEF.plot_input(plot)
    result["brief_program"] = BRIEF.usable(meta.get(BRIEF.META_KEY)) if isinstance(meta, dict) and BRIEF.META_KEY in meta else None
    return result


# Review 2026-11-30 (#1): the plot and the floor count the client stated, against
# what a design holds. A mismatch blocks approval (REQUIREMENT_MISMATCH) and is
# said as «طلبت … · في التصميم …»; the owner corrects the design, or changes his
# own stated value to the design's in the review (accept_design_value).
DESIGNED_METRICS = {"site_width_m": "عرض الأرض", "site_depth_m": "عمق الأرض", "level_count": "عدد الأدوار"}


def designed_value(model, metric, row=None, brief="", rows=()):
    """What the design holds for one of DESIGNED_METRICS, or for a brief row the
    owner may settle by the design's value (acs_brief_check.ACCEPTABLE), or None."""
    import acs_brief_check as BRIEF
    if isinstance(row, dict) and BRIEF.acceptable(row):
        return BRIEF.design_value(model, row, brief, rows)
    if metric in ("site_width_m", "site_depth_m"):
        from acs_plan_review import land_axis
        site = model.get("site") if isinstance(model.get("site"), dict) else {}
        # Beside an east or west street the land's width may run north-south.
        axis = land_axis(model, metric, site.get, row.get("expected") if isinstance(row, dict) else None)
        value = site.get(axis)
        value = value if type(value) in (int, float) and math.isfinite(value) and value > 0 else None
        # A plan whose site is its building holds its land beside it (review 48):
        # the land, or the building where it is larger than its land.
        from acs_plan_review import recorded_land
        land = recorded_land(model).get(axis)
        if value is not None and type(land) in (int, float) and math.isfinite(land) and land > value:
            return land
        return value
    if metric == "level_count":
        count = sum(1 for lv in model.get("levels") or [] if isinstance(lv, dict) and lv.get("kind") != "roof")
        return count or None
    return None


def _shown(metric, value):
    text = ("%.2f" % value).rstrip("0").rstrip(".") if isinstance(value, float) else str(value)
    return text + ("" if metric == "level_count" else " م")


def mismatch_message(model, row, code):
    """«طلبت X، وفي التصميم Y» for a stated plot or floor count the design misses."""
    if code != "REQUIREMENT_MISMATCH" or not isinstance(row, dict) or row.get("metric") not in DESIGNED_METRICS:
        return None
    actual = designed_value(model, row["metric"], row)
    if actual is None or type(row.get("expected")) not in (int, float):
        return None
    who = "طلبتَ" if row.get("source") == "requested" else "المتطلب المؤكد"
    return "%s: %s %s، وفي التصميم %s. صحّح التصميم أو غيّر طلبك إلى ما في التصميم قبل الاعتماد." % (
        DESIGNED_METRICS[row["metric"]], who, _shown(row["metric"], row["expected"]), _shown(row["metric"], actual))


def in_words(row, value):
    """Whether ``value`` is what the design has of a line of his list, in words («3 في شقتين»), and no value of the row itself
    (the side of the main entrance is a word too)."""
    return isinstance(value, str) and isinstance(row.get("least"), dict)


def _owner_decision(model, brief, requirements, index, value, stated_row):
    """The owner's decision on requirement ``index`` in the review: the row now holds
    ``value`` (what the design draws), the brief carries his words as its evidence.
    Changes ``requirements`` in place; returns (brief, label, was, shown)."""
    import acs_brief_check as BRIEF
    row = requirements[index]
    if in_words(row, value):            # a line of his list compared only in part: what the design has of it, in words
        was = BRIEF.understood({k: v for k, v in row.items() if k != "taken"})
        shown = "كما في التصميم" + ("" if value == BRIEF.NONE_THERE else "، وفيه " + value)
        brief = brief + "\n" + "قرار المالك في المراجعة (بدل «%s»): %s" % (was, shown)
        requirements[index] = {**{k: v for k, v in row.items() if k not in ("open", "unmeasured")}, "label": was, "shown": shown,
                               "taken": value, "source": "requested", "source_id": "review:owner", "confirmed": True, "evidence": shown,
                               "source_span": {"start": len(brief) - len(shown), "end": len(brief)}}
        return brief, was, "«%s»" % was, shown
    # Docks he asked for by use: his decision takes the design's own split («4 (1 للاستلام و3 للشحن)»).
    built = BRIEF.docks_by_use(model) if row["metric"] == "stated_dock_count" and BRIEF.dock_uses(row) else None
    uses = {use: n for use, n in built.items() if n} if built else None
    label = row.get("label") if stated_row and isinstance(row.get("label"), str) else DESIGNED_METRICS.get(row["metric"])
    shown = (BRIEF.dock_shown(value, uses) if uses else BRIEF.shown(row, value)) if stated_row else _shown(row["metric"], value)
    fewer = None
    if isinstance(value, list) and type(row.get("count")) is int:
        from acs_room_dimensions import rooms_of
        drawn = len(rooms_of(model, row, requirements))
        if 0 < drawn < row["count"]:    # «5 غرف نوم مقاس …» and 4 drawn: he takes the four, and it says so
            fewer = drawn
            shown += "، والعدد %d بدل %d" % (drawn, row["count"])
    evidence = "%s: %s" % (label, shown)
    line = "قرار المالك في المراجعة (بدل %s): %s" % (row.get("shown") if stated_row else _shown(row["metric"], row.get("expected")), evidence)
    brief = brief + "\n" + line
    start = len(brief) - len(evidence)
    requirements[index] = {k: v for k, v in row.items() if k not in ("source_span", "by_use", "bound")}
    requirements[index].update(expected=value, source="requested", source_id="review:owner", confirmed=True,
                               evidence=evidence, source_span={"start": start, "end": len(brief)})
    if uses:                            # his docks as the design splits them
        requirements[index]["by_use"] = uses
    if stated_row:
        requirements[index]["shown"] = shown
    if isinstance(value, list):         # a room size (a «مقاس مقترح»): its two sides, his decision
        # Rooms of several sizes (the flats of a floor): the smallest is the row's size, the
        # others are sizes he accepted with it (acs_brief_check.keeps).
        first, others = (value[0], value[1:]) if isinstance(value[0], list) else (value, [])
        requirements[index].update(sides=first, expected=round(first[0] * first[1], 2))
        for key in ("proposed", "proposed_reason", "proposed_also", "accepted"):
            requirements[index].pop(key, None)
        if fewer:
            requirements[index]["count"] = fewer
        if others:
            requirements[index]["accepted"] = others
    was = row.get("shown") if stated_row else _shown(row["metric"], row.get("expected"))
    return brief, label, was, shown


def accept_design_value(store, project_id, actor_id, command):
    """The owner changes one stated plot size or floor count to what the design
    holds, explicitly, in the review: a new version with the same design, the
    brief carrying his decision as the requirement's evidence. Nothing else moves."""
    command = checked_command(command, {"expected_head", "requirement_id", "confirmed"})
    if command.get("confirmed") is not True:
        raise PlanError("EXPLICIT_CONFIRMATION_REQUIRED", "أكد أنك تغيّر طلبك إلى ما في التصميم.")
    ws = workspace(store, project_id, actor_id)
    expected = command.get("expected_head")
    if not expected or ws.head != expected:
        raise PlanError("STALE_REVISION", "افتح آخر نسخة قبل تغيير طلبك.")
    before = ws.get(expected)
    import acs_brief_check as BRIEF
    # The rows as the review held them (a brief row read again from the brief): the
    # new version keeps that reading, and his decision replaces the row he saw.
    requirements = BRIEF.current_rows(json.loads(before.requirements_json), before.brief)
    index = next((i for i, r in enumerate(requirements)
                  if isinstance(r, dict) and r.get("id") == command.get("requirement_id")), None)
    row = requirements[index] if index is not None else None
    stated_row = row is not None and BRIEF.acceptable(row)
    if row is None or (row.get("metric") not in DESIGNED_METRICS and not stated_row):
        raise PlanError("REQUIREMENT_NOT_FOUND", "هذا المتطلب ليس مما يمكن أخذه من التصميم.")
    value = designed_value(before.model, row["metric"], row, before.brief, requirements)
    if value is None:
        raise PlanError("REQUIREMENT_NOT_MEASURABLE", "التصميم لا يحدد هذه القيمة.")
    if stated_row and not BRIEF.check(before.model, [row], before.brief, absent=False)[0]:
        raise PlanError("REQUIREMENT_ALREADY_MET", "التصميم يطابق طلبك في هذه القيمة.")
    # A stated row is met when its check passes (above): docks of the total he asked for,
    # split otherwise between receiving and shipping, are still his to take.
    if not stated_row and type(row.get("expected")) in (int, float) and not isinstance(value, list) \
            and abs(row["expected"] - value) <= EPS:
        raise PlanError("REQUIREMENT_ALREADY_MET", "التصميم يطابق طلبك في هذه القيمة.")
    brief, label, was, shown = _owner_decision(before.model, before.brief, requirements, index, value, stated_row)
    revision = ws.propose(before.model, brief=brief, requirements=requirements, expected_head=expected,
                          note=("غيّر المالك %s إلى ما في التصميم (%s)" % (was, value) if in_words(row, value) else
                                "غيّر المالك %s المطلوب من %s إلى %s كما في التصميم" % (label, was, shown)))
    result = _view_result(ws, "accept_design_value", revision.id, reference_revision_id=expected)
    store.save_revision(project_id, actor_id=actor_id, revision=revision, expected_head=expected)
    return result


def accept_repair(store, project_id, actor_id, command):
    """FB-35: the owner's yes to a repair ACS held because it changes what he stated (a
    clear room size, a count, «بدون …») or his own drawing (a plan read from his file):
    a new version of the head with that change, each stated row it changes carrying his
    decision as accept_design_value records it, and one row of the record saying so; the
    version's other proposals still wait for him. No provider call; nothing else moves."""
    command = checked_command(command, {"expected_head", "repair_id", "confirmed"})
    if command.get("confirmed") is not True:
        raise PlanError("EXPLICIT_CONFIRMATION_REQUIRED", "أكّد أنك توافق على هذا التصحيح أولًا.")
    ws = workspace(store, project_id, actor_id)
    expected = command.get("expected_head")
    if not expected or ws.head != expected:
        raise PlanError("STALE_REVISION", "افتح آخر نسخة قبل الموافقة على التصحيح.")
    before = ws.get(expected)
    import acs_self_heal as SH
    held = SH.held(before.model, command.get("repair_id"))
    if held is None:
        raise PlanError("REPAIR_NOT_FOUND", "هذا التصحيح لم يعد مقترحًا في هذه النسخة.")
    candidate = SH.apply_patch(before.model, held["patch"])
    if candidate is None:
        raise PlanError("REPAIR_NOT_APPLICABLE", "تغيّرت الغرف التي يمسّها هذا التصحيح بعد اقتراحه؛ لم يُطبَّق.")
    import acs_brief_check as BRIEF
    brief = before.brief
    requirements = BRIEF.current_rows(json.loads(before.requirements_json), brief)
    missed = {f.get("requirement_id") for f in BRIEF.check(before.model, requirements, brief)[0]}
    for finding in BRIEF.check(candidate, requirements, brief)[0]:
        index = next((i for i, r in enumerate(requirements) if isinstance(r, dict)
                      and r.get("id") == finding.get("requirement_id")), None)
        if finding.get("requirement_id") in missed or index is None:
            continue
        row = requirements[index]
        stated_row = BRIEF.acceptable(row)
        value = designed_value(candidate, row.get("metric"), row, brief, requirements) \
            if stated_row or row.get("metric") in DESIGNED_METRICS else None
        if value is None:
            raise PlanError("REPAIR_CHANGES_REQUIREMENT",
                            "هذا التصحيح يخالف طلبك «%s» ولا يُؤخذ ذلك من التصميم؛ لم يُطبَّق. عدّل وصفك أو الغرفة بنفسك."
                            % str(row.get("evidence") or row.get("label") or "")[:80])
        brief, _, _, _ = _owner_decision(candidate, brief, requirements, index, value, stated_row)
    done = SH.one_row(held.get("step") or "owner", before.model, candidate)     # said as done, not proposed
    candidate = carry_roof_for_admission(before.model, SH.reset(candidate))
    SH.stamp(candidate, [dict({k: v for k, v in held.items() if k not in ("id", "patch", "why")},
                              status="applied", why="وافقتَ عليه في المراجعة.",
                              text=(done or held).get("text") or "")])
    note = ("وافق المالك على تصحيح: " + str((done or held).get("text") or ""))[:1000]
    own = bool(candidate["meta"].get("acs_plan_source"))
    if not own:
        SH.stamp(candidate, SH.waiting(before.model, candidate, but=held.get("id")))
    revision = ws.propose(candidate, brief=brief, requirements=requirements, expected_head=expected, note=note)
    if own:     # the others are worked out again: one of them named two storeys, which this one has just drawn apart
        revision, _, _ = review_gate(ws, revision, requirements, brief, note, locked=tuple(before.locked_rooms),
                                     repair=True, hold=True, edit=True)
    result = _view_result(ws, "accept_repair", revision.id, reference_revision_id=expected)
    result["edit_notes"] = [str((done or held).get("text") or "")]
    warnings = added_findings(ws.review(expected), ws.review(revision.id))
    if warnings:
        result["edit_warnings"] = warnings
    store.save_revision(project_id, actor_id=actor_id, revision=revision, expected_head=expected)
    return result


def accept_room_finding(store, project_id, actor_id, command):
    """Review 2026-12-01 (#7): the owner accepts one room as it is, explicitly, in
    the review: a habitable room without an exterior window, or narrower than the
    practical minimum. A new version with the same design; the brief carries his
    decision as its evidence (accepted_room_finding), so it travels with every
    later version of the design. Nothing else moves; no provider call."""
    from acs_residential_access import ROOM_FINDINGS, accept
    command = checked_command(command, {"expected_head", "room_ref", "code", "confirmed"})
    if command.get("confirmed") is not True:
        raise PlanError("EXPLICIT_CONFIRMATION_REQUIRED", "أكد قبولك لهذه الغرفة كما هي.")
    code, ref = command.get("code"), command.get("room_ref")
    if code not in ROOM_FINDINGS or not (isinstance(ref, list) and len(ref) == 2
                                         and all(isinstance(v, str) and v.strip() and len(v) <= 120 for v in ref)):
        raise PlanError("ROOM_NOT_FOUND", "اختر ملاحظة غرفة من المراجعة.")
    ws = workspace(store, project_id, actor_id)
    expected = command.get("expected_head")
    if not expected or ws.head != expected:
        raise PlanError("STALE_REVISION", "افتح آخر نسخة قبل قبول الغرفة.")
    before = ws.get(expected)
    if not any(i.get("code") == code and i.get("room_ref") == ref for i in ws.review(expected).get("issues") or []):
        raise PlanError("ROOM_FINDING_NOT_FOUND", "لا توجد هذه الملاحظة على هذه الغرفة في النسخة الحالية.")
    brief, requirements, evidence = accept(before.brief, json.loads(before.requirements_json), before.model, code, ref)
    revision = ws.propose(before.model, brief=brief, requirements=requirements, expected_head=expected,
                          note="قرار المالك: " + evidence)
    result = _view_result(ws, "accept_room_finding", revision.id, reference_revision_id=expected)
    store.save_revision(project_id, actor_id=actor_id, revision=revision, expected_head=expected)
    return result


def brief_size_rows(revision):
    """The room sizes the owner stated that ``revision`` is held to (acs_brief_check)."""
    import acs_room_dimensions as RD
    try:
        return RD.size_rows(json.loads(revision.requirements_json), revision.brief)
    except Exception:
        return []


def clear_sizes_version(store, project_id, actor_id, command):
    """Owner 2026-12-01: a new version of the head grown to the room sizes he
    stated, as clear sizes, where they fit inside the plot rules
    (acs_room_dimensions.enlarge, no provider call); a size that still does not
    fit is a «مقاس مقترح» on his stated row, for his approval. The head and every
    stored version keep their geometry. A design imported before his sizes were
    kept as rows gets them, read from its brief, so the new version is held to them."""
    import acs_room_dimensions as RD
    command = checked_command(command, {"expected_head", "confirmed"})
    if command.get("confirmed") is not True:
        raise PlanError("EXPLICIT_CONFIRMATION_REQUIRED", "أكد إنشاء نسخة جديدة بالمقاسات الصافية.")
    ws = workspace(store, project_id, actor_id)
    expected = command.get("expected_head")
    if not expected or ws.head != expected:
        raise PlanError("STALE_REVISION", "افتح آخر نسخة قبل إنشاء نسخة بالمقاسات الصافية.")
    before = ws.get(expected)
    requirements = json.loads(before.requirements_json)
    if not any(i.get("code") == "REQUIREMENT_MISMATCH" and i.get("requirement_id") in
               {r.get("id") for r in brief_size_rows(before)} for i in ws.review(expected).get("issues") or []):
        raise PlanError("ROOM_SIZES_ALREADY_MET", "كل مقاس غرفة ذكرته محقق صافيًا في هذه النسخة.")
    candidate, rows, notes = RD.enlarge(before.model, requirements, before.brief)
    candidate = carry_roof_for_admission(before.model, candidate)
    if _geometry(candidate)[0]:   # the free adjustment broke something: sizes proposed, geometry kept
        candidate, rows, notes = RD.enlarge(before.model, requirements, before.brief, grow=False)
    by_id = {r["id"]: r for r in rows}
    kept = [by_id.pop(r.get("id"), r) if isinstance(r, dict) else r for r in requirements]
    requirements = kept + list(by_id.values())        # rows read from the brief of an older import
    meta = candidate.setdefault("meta", {})
    lead = "مقاسات الغرف الصافية: "
    meta["assumptions"] = [lead + n for n in notes] + [a for a in meta.get("assumptions") or []
                                                       if not (isinstance(a, str) and a.startswith(lead))]
    revision = ws.propose(candidate, brief=before.brief, requirements=requirements, expected_head=expected,
                          note="نسخة بالمقاسات الصافية المطلوبة (بين أوجه الجدران)")
    result = _view_result(ws, "clear_sizes_version", revision.id, reference_revision_id=expected)
    result["edit_notes"] = notes
    store.save_revision(project_id, actor_id=actor_id, revision=revision, expected_head=expected)
    return result


SIZE_METRIC = "stated_room_size_m"


def _size_row_valid(row):
    import acs_brief_check as BC
    sides = row.get("sides")
    return (row.get("family") in BC.FAMILIES and isinstance(sides, list) and len(sides) == 2
            and all(type(v) in (int, float) and math.isfinite(v) and 0.5 <= v <= 60 for v in sides)
            and row.get("basis", "clear") in ("clear", "centreline")
            and all(type(row.get(k)) is int and row[k] >= 1 for k in ("count", "per_unit") if k in row))


def _same_size(a, b):
    """Two stated-size rows for one statement: the same words of the brief, or the same room and sides."""
    import acs_brief_check as BC
    sa, sb = a.get("source_span"), b.get("source_span")
    if isinstance(sa, dict) and isinstance(sb, dict) and a.get("source_id") in BC.READ_IDS and b.get("source_id") in BC.READ_IDS \
            and min(sa.get("end", 0), sb.get("end", 0)) > max(sa.get("start", 0), sb.get("start", 0)):
        return True
    return (a.get("family"), a.get("master") is True, sorted(a.get("sides") or [])) == \
        (b.get("family"), b.get("master") is True, sorted(b.get("sides") or []))


def stated_size_rows(command):
    """The command's requirements with every room size its brief states as a row.

    Owner launch test 2026-12-02 (A-1): «صالة 5 × 4 م، مطبخ 3.5 × 3 م، ثلاث غرف نوم منها
    رئيسية 4.5 × 4 م» reached quick generation as counts only (the free reader and the
    requirements table held no size), so the plan drew the option card's sizes and no
    «مقاس مقترح» was asked. A described residential generation now carries each stated
    size as the owner's requested row (acs_brief_check reads them as it does for a full
    design): the planner draws it (acs_residential_manifest), the layout fits it, the
    review holds it, and a size the plan cannot keep waits for him as «مقاس مقترح»
    (acs_room_dimensions.generated_proposals). Rows the page already sends for a size
    are kept as they are. In a building of flats a size is every flat's (``per_unit``).
    A confirmed floor program carries its own sizes; a plan read from a file is drawn
    as it is. Deterministic, the same rows for the worker and the parent.

    Live QA 2026-12-10 (H2): a warehouse's «مكتب استقبال 6 × 5 م … كل مقاسات الغرف صافية»
    reached quick generation as no row, so its offices, rest room and WCs were drawn
    6 × 5 m on the wall centrelines (4.8 × 5.8 m clear) and the review passed them.
    Every building type now carries the sizes its brief states, held the same way."""
    requirements = list(command.get("requirements") or [])
    brief = command.get("brief")
    if command.get("program") is not None or command.get("source_id") or not isinstance(brief, str):
        return requirements
    import acs_understand as U
    import acs_brief_check as BC
    if BC.read_by_ai(requirements):       # they are the whole reading of his words
        return requirements
    from acs_plot_rules import VILLA, _confirmed, dwelling
    have = [r for r in requirements if isinstance(r, dict) and r.get("metric") == SIZE_METRIC]
    ids = {r.get("id") for r in requirements if isinstance(r, dict)}
    units = _confirmed(requirements, "unit_count")
    flats = (U._is_residential(brief_type(command)) and dwelling(brief, requirements, command.get("building_type")) != VILLA
             and type(units) is int and units > 1)
    added = []
    for row in BC.extract(brief, requirements):
        if row.get("metric") != SIZE_METRIC or any(_same_size(row, r) for r in have + added):
            continue
        rid = row["id"]
        while rid in ids:
            rid = "read-" + rid
        ids.add(rid)
        row = dict(row, id=rid, role="master_bedroom" if row.get("master") else row["family"])
        if flats:
            each = row.get("count") if type(row.get("count")) is int else 1
            row.update(per_unit=each, count=each * units, shown=row["shown"] + "، في كل شقة")
        added.append(row)
    return requirements + added


def stated_sizes_text(requirements):
    """The rooms the owner sized, each as the wall-centreline rectangle to draw (live QA
    2026-12-10, H2): «مكتب استقبال 6 × 5 م» said clear is a 6.2 × 5.2 m rectangle with its
    0.2 m walls, as acs_residential_manifest plans a dwelling's stated sizes."""
    from acs_room_dimensions import stated_rect
    import acs_brief_check as BC
    lines = []
    for row in requirements or []:
        if not (isinstance(row, dict) and row.get("metric") == SIZE_METRIC and _size_row_valid(row)):
            continue
        a, b = row["sides"]
        w, d = stated_rect(a, b, row.get("basis", "clear"))
        count = row.get("count") if type(row.get("count")) is int and row["count"] > 1 else 1
        name = str(row.get("label") or "").replace("مقاس ", "", 1).strip() or "غرفة"
        lines.append("«%s»%s: ارسم مستطيلها %s × %s م على محاور الجدران (%s × %s م %s)." % (
            name, " (%d غرف)" % count if count > 1 else "", BC._f(w), BC._f(d), BC._f(a), BC._f(b),
            "على المحاور" if row.get("basis") == "centreline" else "صافيًا بين الوجوه الداخلية للجدران"))
    if not lines:
        return ""
    # A warehouse room with no "walls" is an open zone (acs_geometry_contract.wall_edges): its
    # clear size would be its whole rectangle, so each sized room is walled all round.
    return ("\nمقاسات غرف ذكرها المالك (يقيسها الفحص ±5 سم، ولا تصغّر أيًا منها؛ "
            "واجعل لكل غرفة منها \"walls\": \"full\"):\n" + "\n".join(lines[:16]))


ENTRANCE_METRIC = "stated_entrance_side"

# FB-06 (D1-03): the brief's numbers the designer's path holds (acs_agent_designer.
# requirements_for) and the quick path left out: «مسبح 8 × 4 م»، «غرفة نوم رئيسية بمساحة 24 م²»،
# «مواقف لسيارتين»، «بارتفاع صافٍ 10 م»، «4 أبواب تحميل»، «وغرفة خادمة». stated_rows adds each as
# the review's row, as the designer's path does, unless the command already holds the same thing
# another way (_held_otherwise). A room size is stated_size_rows'; a storey count is the levels
# field's (level_count) and its cap cap_rows'.
DESIGNER_METRICS = ("stated_plot_m", "stated_plot_area_m2", "stated_room_count", "stated_room_area_m2", "stated_setback_m",
                    "stated_parking_count", "stated_pool_size_m", "stated_dock_count", "stated_clear_height_m",
                    "stated_units_per_level", "stated_space_present", "stated_other_area_m2")


# The rows of the option he picked (residential-options.mjs): counts ACS starts from, his own only where he typed them.
_OPTION_SOURCES = ("brief:villa-program", "brief:selected-option")


def _only_assumed(held, row, command):
    """Whether ``held``, a room count of the option he picked, is ACS's own number and not what the brief
    row ``row`` states («7 غرف نوم» beside the villa's usual 4): it does not stand for his words, and the
    review asks about them. A box he typed stands: that difference was shown to him before the start. With
    flats, the option's count is the building's and his words may give one flat's, so it stands too."""
    if any(isinstance(r, dict) and r.get("metric") in ("room_count_per_unit", "unit_count") for r in command.get("requirements") or ()):
        return False
    if held.get("source_id") not in _OPTION_SOURCES or type(row.get("expected")) not in (int, float):
        return False
    if held.get("expected") == row["expected"] or row.get("bound") == "min" and (held.get("expected") or 0) >= row["expected"]:
        return False
    rooms = {"bedroom": ("غرف النوم",), "bathroom": ("الحمامات", "دورات المياه")}.get(held.get("role"), ())
    return not any(str(t).startswith("تعارض بين الوصف والحقول في " + word) for t in command.get("as_written") or () for word in rooms)


def _beside_the_option(row, requirements):
    """Whether ``row``, a room count only read in his words, stands beside another number of the option he
    pressed: the review asks him about it, and the paid request names one number, the option's."""
    import acs_brief_check as BC
    if not isinstance(row, dict) or row.get("metric") != "stated_room_count" or row.get("source_id") != BC.SOURCE_ID:
        return False
    roles = BC.FAMILIES.get(row.get("family"), (set(),))[0] | {row.get("family")}
    return any(isinstance(r, dict) and r.get("metric") == "room_count" and r.get("role") in roles
               and r.get("source_id") in _OPTION_SOURCES for r in requirements)


def _held_otherwise(row, requirements, command):
    """Whether the command already holds what the brief row ``row`` states: a row of the same
    metric about the same thing, the table's row for it (a room count by role, the dock count,
    the flats), or the plot the page sends (its size, its setbacks, its parking count). The
    page's own value is the owner's latest word, so the brief's is not added beside it."""
    import acs_brief_check as BC
    rows = [r for r in requirements if isinstance(r, dict)]
    metric = row["metric"]
    plot = command.get("plot") if isinstance(command.get("plot"), dict) else None
    same = [r for r in rows if r.get("metric") == metric]
    if metric == "stated_plot_m":
        return plot is not None or bool(same) or any(r.get("metric") in ("site_width_m", "site_depth_m") for r in rows)
    if metric == "stated_plot_area_m2":      # both sides held are its width × depth (acs_brief_check.plot_conflict)
        return bool(same) or {"site_width_m", "site_depth_m"} <= {r.get("metric") for r in rows}
    if metric == "stated_setback_m":
        import acs_plot_rules
        typed, brief = (plot or {}).get("setbacks_m") or {}, command.get("brief") or ""
        edges = acs_plot_rules.setback_edges(row.get("side"), acs_plot_rules.entrance_street(brief, plot) if typed else None)
        return bool(edges) and all(typed.get(e) is not None for e in edges) or any(r.get("side") == row.get("side") for r in same)
    if metric == "stated_parking_count":
        parking = (plot or {}).get("parking")
        return bool(same) or (isinstance(parking, dict) and parking.get("count") is not None)
    if metric == "stated_dock_count":
        return bool(same) or any(r.get("metric") in ("dock_count", "min_dock_count", "min_dock_count_by_zone_role")
                                 for r in rows)
    if metric == "stated_units_per_level":
        return bool(same) or any(r.get("metric") == "unit_count" for r in rows)
    if metric == "stated_room_count":
        roles = BC.FAMILIES.get(row.get("family"), (set(),))[0] | {row.get("family")}
        return (any(r.get("family") == row.get("family") for r in same)
                or any(r.get("metric") == "room_count" and r.get("role") in roles and not _only_assumed(r, row, command)
                       for r in rows))
    if metric == "stated_space_present":
        return any(r.get("key") == row.get("key") for r in rows) or any(
            r.get("metric") == "room_count" and r.get("role") == row.get("key") for r in rows)
    if metric in ("stated_room_area_m2", "stated_other_area_m2"):
        here = (row.get("source_span") or {}) if isinstance(row.get("source_span"), dict) else {}
        return any(r.get("label") == row.get("label") or (isinstance(r.get("source_span"), dict) and here
                   and r["source_span"].get("start") == here.get("start")) for r in same)
    return bool(same)      # pool size, clear height: one each


def stated_rows(command):
    """stated_size_rows, and the side the brief states for the main or guests' entrance
    as the owner's requested row (GM decision 07: «المدخل من الشمال»، «يدخل ضيف المجلس من
    الشرق»), the review holding the plan to it and the generators turning to it. The page
    sends it (brief-program.mjs entranceSides); a row it already sends for an entrance is
    kept as it is. A confirmed floor program places its rooms but states no entrance, so
    it gets the row too; a plan read from a file is drawn as it is. Deterministic.

    Every curved or angled shape the brief states («مجلس بواجهة نصف دائرية»، «أرض مثلثة»)
    is a row too (acs_brief_check._shapes), for every building type and a plan read from
    a file alike: ACS draws it with straight walls, and the review says so in a note that
    does not block approval. So is every element ACS does not draw yet («قبة»، «سقف جملون»،
    «دبل هايت», acs_brief_check._features, B6). A row the page sends for the same words is
    kept as it is.

    The everyday rooms («مشب»، «مجلس نساء»، «تأسيس مصعد»), counted kinds («مقلطين»، «15
    فصلاً»، «170 سريرًا») and capacity («يتسع 500 مصلٍ») the brief states are rows here as on
    the designer's path (acs_brief_check.every_path; the page sends the same rows,
    brief-program.mjs statedRooms); a plan read from a file is drawn as it is. What the
    brief rules out («بدون مسبح»، «مابي قبو», FB-04) is a row on every path, a plan read
    from a file too: the review blocks a design that draws it. So is the most storeys a storey
    it rules out by its order allows («بدون دور ثالث»: two at most, FB-04 round 2), unless a
    storey count of his is held (acs_brief_check.cap_rows)."""
    requirements = stated_size_rows(command)
    brief = command.get("brief")
    if not isinstance(brief, str):
        return requirements
    import acs_understand as U
    import acs_brief_check as BC
    if BC.read_by_ai(requirements):
        return requirements
    entrances = not command.get("source_id") and U._is_residential(brief_type(command))
    have = {r.get("role") or "main" for r in requirements if isinstance(r, dict) and r.get("metric") == ENTRANCE_METRIC}
    shapes = {BC.plain(str(r.get("label") or "")) for r in requirements
              if isinstance(r, dict) and r.get("metric") in BC.NOT_DONE_METRICS}
    ids = {r.get("id") for r in requirements if isinstance(r, dict)}
    span = lambda r: tuple((r.get("source_span") or {}).get(k) for k in ("start", "end")) \
        if isinstance(r.get("source_span"), dict) else None
    sent = {(r.get("metric"), r.get("key") or r.get("family"), span(r)) for r in requirements if BC.every_path(r)}
    # FB-04: what the brief rules out («بدون مسبح»، «مابي قبو») is held on every path, a plan
    # read from a file too; a row the page sends about the same thing is kept as it is.
    held = {r.get("key") for r in requirements if isinstance(r, dict)
            and r.get("metric") in ("stated_space_present", BC.ABSENT_METRIC)}
    added, counts = [], []
    from acs_agent_designer import brief_rows
    for row in brief_rows(brief, requirements, command.get("typed_lines")):
        if row.get("metric") in (BC.LEVEL_MAX_METRIC, "level_count"):
            counts.append(row)          # the cap is read below, against his count
            continue
        if row.get("metric") == ENTRANCE_METRIC:
            if not entrances or row.get("role") in have:
                continue
        elif row.get("metric") == BC.ABSENT_METRIC:
            if row.get("key") in held:
                continue
        elif BC.every_path(row):
            if command.get("source_id") or (row["metric"], row.get("key") or row.get("family"), span(row)) in sent:
                continue
        elif row.get("metric") in DESIGNER_METRICS:
            if command.get("source_id") or command.get("program") is not None or _held_otherwise(row, requirements, command):
                continue
        elif row.get("metric") not in BC.NOT_DONE_METRICS or BC.plain(row["label"]) in shapes:
            continue
        rid = row["id"]
        while rid in ids:
            rid = "read-" + rid
        ids.add(rid)
        added.append(dict(row, id=rid))
    if not any(isinstance(r, dict) and r.get("metric") == BC.LEVEL_MAX_METRIC for r in requirements):
        for row in BC.cap_rows(brief, requirements + counts):
            rid = row["id"]
            while rid in ids:
                rid = "read-" + rid
            ids.add(rid)
            added.append(dict(row, id=rid))
    return requirements + added


def brief_type(command):
    """The type the quick generator and its checks use: the owner's own choice
    (building_type: a type chip, an answer to «هل تقصد … أم …؟», or the form's
    «نوع المبنى»), else the type the brief names (acs_programs.detect_type). A
    closed type named as a place or as whom the building serves is not the type
    the brief names (acs_type_scopes._unplaced, the text the trial closure reads):
    «سكن عمال قرب المستشفى» is housing, not a hospital."""
    import acs_understand as U
    import acs_type_scopes as TS
    brief = command.get("brief")
    return U.detect_type(TS._unplaced(brief if isinstance(brief, str) else ""), command.get("building_type"))


def _building_type(out, ask=True):
    """A building_type is a known type id. Without one, the owner's own words (the
    brief before the form's «نوع المشروع:» line) that name two types of different
    families equally are asked about, before any paid call, never decided alone. A
    request already accepted (a resumed job, a kept version adopted) is not asked again."""
    import acs_programs as PROGRAMS
    chosen = out.get("building_type")
    if chosen is not None:
        if not isinstance(chosen, str) or PROGRAMS.program(chosen) is None:
            raise PlanError("INVALID_BUILDING_TYPE", "اختر نوع المبنى من القائمة.")
        out["building_type"] = chosen.lower()
        return
    if not ask or "source_id" in out or "resume_job_id" in out:
        return
    # The text the trial closure reads (FB-01 re-review): a hospital named as a place
    # («مسجد بجانب المستشفى العام») or as whom the building serves asks nothing.
    import acs_type_scopes as TS
    reading = TS.tie_reading(out["brief"])
    # A tie by points that the name he gave the building settles («شاليهات بمسبح وقاعة مناسبات») is no doubt,
    # as the page reads it: it asks nothing there, so nothing is refused here.
    if reading["score"] >= PROGRAMS._SURE and reading["runner_up_score"] == reading["score"] \
            and not PROGRAMS.read_type(PROGRAMS.owner_words(TS._unplaced(out["brief"])))["confident"]:
        # A type closed during the trial is said, never offered as an answer (FB-01).
        raise PlanError("TYPE_CHOICE_NEEDED", TS.closed_question(reading) + " اختر نوع المبنى فوق الوصف ثم أعد الطلب.")
    question = TS.closed_tie(out["brief"])      # a closed type beside another building: asked, never decided alone
    if question:
        raise PlanError("TYPE_CHOICE_NEEDED", question + " اختر نوع المبنى فوق الوصف ثم أعد الطلب.")


def _quick_draws(out):
    """FB-38 (D1-46): the quick generator draws homes and warehouses only
    (acs_programs.json "quick_generator"); a plan from a description of any other
    type is refused here, before any job, quota or paid call, as the page stops it.
    The type is the one the job would use (brief_type: the owner's choice, else the
    brief's type); an uploaded plan is read as drawn, whatever its type, and a job
    already accepted (resumed, or a kept version adopted) is not refused again."""
    import acs_programs as P
    import acs_type_scopes as TS
    detected = brief_type(out)
    if P.quick_route(detected):
        return
    chosen = out.get("building_type")
    name = TS.type_name(chosen or P.read_type(P.owner_words(TS._unplaced(out["brief"])))["type"]) or TS.type_name(detected)
    raise PlanError("QUICK_TYPE_NOT_DRAWN",
                    "التوليد السريع يرسم المباني السكنية والمستودعات فقط، ووصفك لمبنى من نوع «%s». "
                    "صمّمه بـ«صمّم بالذكاء الاصطناعي» إن كان متاحًا لحسابك، وإن كان وصفك لنوع آخر "
                    "فاختره فوق الوصف ثم أعد الطلب. لم يُحتسب أي طلب." % name)


def generation_command(command, *, kept=False):
    out = checked_command(command, {"job_id", "brief", "requirements", "expected_head", "option", "confirmed", "max_provider_calls", "source_id", "source_mode", "source_read", "resume_job_id", "plot", "program", "reread", "building_type", "as_written", "typed_lines"})
    if "reread" in out and (out["reread"] is not True or "source_id" not in out):
        raise PlanError("INVALID_PLAN_SOURCE", "«اقرأ الملف من جديد» يكون مع مخطط محفوظ.")
    if "source_id" in out:
        from acs_plan_sources import identity
        identity(out["source_id"])
        if out.get("source_mode") not in {"preserve", "revise", "complete"}:
            raise PlanError("INVALID_PLAN_SOURCE", "اختر قراءة المخطط كما هو أو طلب تعديله أو إكمال أبوابه.")
        from acs_plan_sources import read_options
        read_options(out)  # floors, confirmed floor count and budget, before any paid call
    elif "source_mode" in out or "source_read" in out:
        raise PlanError("INVALID_PLAN_SOURCE", "اختر ملف مخطط محفوظًا أولًا.")
    if out.get("confirmed") is not True:
        raise PlanError("EXPLICIT_CONFIRMATION_REQUIRED", "راجع المتطلبات وأكدها قبل التوليد.")
    from acs_designer_workspace import written_doubts
    written_doubts(out)   # the doubts he read before the start, word for word
    brief, requirements = out.get("brief"), out.get("requirements")
    if not isinstance(brief, str) or not brief.strip():
        raise PlanError("DESCRIPTION_REQUIRED", "اكتب وصف المشروع أولًا.")
    if len(brief.strip()) > QUICK_BRIEF_MAX_CHARS:
        raise PlanError("DESCRIPTION_TOO_LONG", "الوصف \u200e" + str(len(brief.strip())) + " حرف، والحد \u200e"
                        + str(QUICK_BRIEF_MAX_CHARS) + " حرف للتوليد السريع. اختصره ثم أرسله.")
    # A type closed during the trial (FB-01): refused by the type the request
    # resolves to, before any job, quota or paid call (a resumed job and a kept
    # version adopted included). A plan read from a file is held to its own type
    # when it is admitted (_admit_generated).
    import acs_type_scopes as TS
    TS.refuse_closed(brief, out.get("building_type"))
    if "source_id" in out and not kept and "resume_job_id" not in out:
        # «اقرأ ملفي» needs the owner's type first (FB-01 re-review): the file and
        # its brief may name none, and a clinic read from it would be saved.
        _building_type(out, ask=False)
        TS.refuse_untyped_upload(out.get("building_type"))
    from acs_designer_workspace import typed_lines_of
    typed = typed_lines_of(out, brief)     # the sentences his boxes wrote, kept in the command for stated_rows()
    if typed and not kept:
        from acs_agent_designer import typed_beside
        out["brief"] = brief = typed_beside(brief, typed)
    if not isinstance(requirements, list) or not requirements or len(requirements) > 100:
        raise PlanError("INVALID_PROGRAM", "أضف متطلبات مؤكدة للمشروع.")
    from acs_brief_check import from_a_request
    out["requirements"] = requirements = from_a_request(requirements)
    _building_type(out, ask=not kept)
    if not kept and "source_id" not in out and "resume_job_id" not in out:
        _quick_draws(out)  # a job already started is resumed as it was accepted
    if out.get("option") not in OPTIONS:
        raise PlanError("INVALID_OPTION", "اختر البديل A أو B أو C.")
    if type(out.get("max_provider_calls")) is not int or not 1 <= out["max_provider_calls"] <= 12:
        raise PlanError("INVALID_BUDGET", "اختر حدًّا من 1 إلى 12.")
    expected = out.get("expected_head")
    if expected is not None and (not isinstance(expected, str) or len(expected) > 160):
        raise PlanError("STALE_REVISION", "معرّف النسخة غير صالح.")
    from acs_requirement_metrics import unsupported_metrics
    if unsupported_metrics(requirements):
        raise PlanError("REQUIREMENT_METRIC_NOT_SUPPORTED", "يوجد مقياس متطلب غير مدعوم. راجعه قبل بدء أي استدعاء مدفوع.")
    if any(isinstance(r, dict) and r.get("metric") == SIZE_METRIC and not _size_row_valid(r) for r in requirements):
        raise PlanError("INVALID_PROGRAM", "مقاس غرفة في المتطلبات غير مكتمل. اكتبه بالعرض × العمق بالمتر، مثل 5 × 4.")
    from acs_plan_projection import _requirements
    from types import SimpleNamespace
    _requirements(SimpleNamespace(requirements_json=canonical(requirements), brief=brief))
    if not kept and "resume_job_id" not in out:
        # A job already started is resumed as it was checked then. What the words seem to say
        # against the boxes is asked once, in the page's confirmation, as a full design's is; his
        # yes covers the sentences he was shown (``as_written``), and only another one ends the start.
        import acs_brief_check as BC
        shown = out.get("as_written") or ()
        for code, text in quick_doubts(out):
            if not BC.was_told(text, shown):
                raise PlanError(code, text)
        if out.get("plot") is not None:
            import acs_plot_rules
            clash = acs_plot_rules.fields_conflict(brief, acs_plot_rules.validate_input(out["plot"]), shown)
            if clash:
                raise PlanError("BRIEF_FIELDS_CONFLICT", clash)
    if "source_id" not in out:  # an uploaded plan is read as drawn
        _villa_bathrooms_preflight(brief, requirements, out.get("building_type"))
    if "plot" in out:
        import acs_plot_rules
        rules = plot_rules(out)  # preflight: an impossible plot fails before any paid call
        left = next((t for t in (rules or {}).get("assumptions") or () if t.startswith(acs_plot_rules.SETBACKS_LEFT)), None)
        if left and not kept and "resume_job_id" not in out and not BC.was_told(left, shown):
            raise PlanError("BRIEF_SETBACKS_LEFT", left)      # setbacks read in his words and not taken are said first
    if "program" in out:
        if "source_id" in out:
            raise PlanError("INVALID_BRIEF_PROGRAM", "برنامج الوصف يُستخدم مع توليد مخطط من الوصف، لا مع قراءة ملف مخطط.")
        from acs_brief_reader import confirmed_program
        out["program"] = confirmed_program(out["program"], requirements, brief, building_type=out.get("building_type"))
    return out


def quick_doubts(command):
    """[(code, text)]: what the words of a quick generation seem to say against its confirmed
    rows, none of which ends the start by itself (generation_command; the free listing reads the
    same, acs_designer_workspace.held_rows). The boxes win."""
    import acs_brief_check as BC
    from acs_designer_workspace import NO_ROOM_LEFT, fit_refusal
    brief, rows, out = command["brief"], command["requirements"], []
    clash = BC.plot_conflict(brief, rows)      # the plot typed in the fields and the one the brief says
    if clash:
        out.append(("BRIEF_FIELDS_CONFLICT", clash))
    if command.get("source_id") is None:       # an uploaded plan is read as drawn
        # FB-41: a confirmed storey count that leaves out the annex or roof room the brief names.
        asked = BC.extra_level_conflict(brief, rows)
        if asked:
            out.append(("BRIEF_EXTRA_LEVEL_UNCLEAR", asked))
        # FB-08: the stated setbacks and clear room sizes, over the confirmed rows.
        refused = fit_refusal(brief, rows, "التوليد")
        # Setbacks that leave no room are the land block's (plot_rules): his own refuse there, and those
        # only read in his words are left and said so.
        if refused and not (refused[0] == NO_ROOM_LEFT and command.get("plot") is not None):
            out.append(refused)
    return out


def _villa_bathrooms_preflight(brief, requirements, chosen=None):
    """A villa whose confirmed bathroom count cannot serve its bedrooms is refused before
    any paid call (N8: the review refused such a draft after 8 paid requests)."""
    from acs_plot_rules import VILLA, dwelling
    if dwelling(brief, requirements, chosen) != VILLA:
        return
    from acs_villa_program import bathroom_shortfall
    levels = next((r.get("expected") for r in requirements if isinstance(r, dict) and r.get("confirmed") is True
                   and r.get("metric") == "level_count" and r.get("template") is None), None)
    message = bathroom_shortfall(requirements, levels)
    if message:
        # N10: the brief and the table must agree, so a count the brief states changes there too.
        raise PlanError("VILLA_BATHROOMS_TOO_FEW",
                        message + " عدّل عدد الحمامات في جدول المتطلبات (وفي الوصف إن ذكرته فيه) ثم أكّده.")


def plot_rules(command):
    """Resolved plot rules for a described residential generation, or None.

    Deterministic: the worker (prompt) and the parent (stamped revision) derive
    the same block from the same command, so the provider never authors it."""
    if "plot" not in command:
        return None
    import acs_plot_rules as P
    plot = P.validate_input(command["plot"])
    if command.get("source_id"):
        raise PlanError("INVALID_PLOT_RULES", "بيانات الأرض تُستخدم مع توليد مخطط من الوصف، لا مع قراءة ملف مخطط.")
    import acs_understand as U
    if not U._is_residential(brief_type(command)):
        raise PlanError("INVALID_PLOT_RULES", "بيانات الأرض والمواقف مدعومة حاليًا للمشاريع السكنية فقط.")
    program = None
    if command.get("program") is not None:
        import acs_brief_reader as BRIEF
        program = BRIEF.usable(command["program"])  # an invalid program is refused by generation_command
    # The street and setbacks the description states fill what the plot block and the
    # program leave empty (live job f5637e48: «من الشمال على شارع بعرض 15 م» was assumed).
    return P.resolve(plot, command["brief"], command["requirements"], command.get("option"), program=program,
                     brief_words=True, chosen=command.get("building_type"))


# The most AI requests one written edit may send (the general manager,
# 2026-12-15: the server decides, and a client's number may only lower it).
CHAT_MAX_PROVIDER_CALLS = 3


def chat_command(command):
    out = checked_command(command, {"job_id", "expected_head", "notes", "confirmed", "max_provider_calls"})
    if out.get("confirmed") is not True or type(out.get("max_provider_calls")) is not int or not 1 <= out["max_provider_calls"] <= 12:
        raise PlanError("EXPLICIT_CONFIRMATION_REQUIRED", "أكد طلب التعديل وعدد طلبات الذكاء الاصطناعي.")
    out = dict(out, max_provider_calls=min(out["max_provider_calls"], CHAT_MAX_PROVIDER_CALLS))
    notes = out.get("notes")
    if not isinstance(notes, list) or not 1 <= len(notes) <= 30 or any(
        not isinstance(n, dict) or set(n) != {"text"} or not isinstance(n["text"], str)
        or not n["text"].strip() or len(n["text"]) > 6000 for n in notes
    ):
        raise PlanError("INVALID_EDIT", "اكتب طلب تعديل واضحًا ضمن الحد المسموح.")
    from acs_plan_commands import validate_plan_chat_command
    validate_plan_chat_command({"action": "chat_edit", "expected_head": out.get("expected_head"), "notes": out.get("notes")}, actor_id="preflight")
    return out


def job_command(command):
    return chat_command(command) if command.get("action") == "chat_edit" else generation_command(command)


def read_words(command, reading=None):
    """CPU worker (acs_cpu_pool «read_words»): one command that carries the customer's own words,
    read and checked. Its readers take a second or more of a long description, and the server has one
    event loop: audit 25-12, one description of 20,000 characters kept every other customer waiting
    14 seconds. {"command"} is the checked command, or {"rows", "clashes", "doubts"} for the free listing;
    a refusal comes back as data, {"error"}, since an exception does not cross the process.
    ``reading``: the stored reading the command names (acs_facts_read.of_job), read by the server and never
    from the command; {"facts", "questions"} is that list with his answers and changes."""
    try:
        action = command.get("action")
        if action == "design_rows":
            import acs_designer_workspace as DESIGNER
            doubts = []
            rows, clashes = DESIGNER.held_rows(command, doubts), DESIGNER.land_clashes(command)
            return {"rows": rows, "clashes": clashes, "doubts": [text for _, text in doubts]}
        if action == "design":
            import acs_designer_workspace as DESIGNER
            return {"command": DESIGNER.design_command(command, reading) if reading else DESIGNER.design_command(command)}
        if action == "answer_reading":
            import acs_facts_read as FACTS_READ
            return FACTS_READ.answered(command, reading)
        if action == "read_brief":
            import acs_brief_reader as BRIEF
            return {"command": BRIEF.read_command(command)}
        return {"command": job_command(command)}
    except PlanError as exc:
        return {"error": {"code": exc.code, "message": str(exc)}}


def budgeted_chat_candidate(building, notes, max_provider_calls):
    from acs_plan_chat_job import generate_chat_candidate
    from acs_provider_budget import limited
    with limited(max_provider_calls):
        return generate_chat_candidate(building, notes)


def refuse_closed_head(ws):
    """An AI edit of a saved plan whose type is closed during the trial (FB-01):
    refused before any paid call. The saved versions stay as they are. A view
    that cannot hand back the head version is checked again by the job itself
    (chat_and_save), still before the paid edit."""
    get = getattr(ws, "get", None)
    if ws.head is None or get is None:
        return
    import acs_type_scopes as TS
    head = get(ws.head)
    # Read as every save reads it (closed_plan): the plan's own type first, then the
    # owner's choice, then his words, where a hospital named as a place is a place (S2).
    type_id = TS.closed_plan(head.model, head.brief)
    if type_id is not None:
        raise PlanError("TRIAL_TYPE_CLOSED", TS.edit_message(type_id))


def refuse_locked_head(ws):
    """A new design draws the whole building again, so it cannot keep a locked room as it is and
    its version would be refused after the request was paid for. Said before anything starts."""
    get = getattr(ws, "get", None)
    head = get(ws.head) if ws.head is not None and get else None
    locked = getattr(head, "locked_rooms", ())
    if not locked:
        return
    from acs_storey_names import floors_text, said_name
    rooms = []
    for template, room_id in locked:
        at = [lv.get("index") for lv in head.model.get("levels") or [] if lv.get("template") == template]
        room = next((r for r in head.model["floors"][template]["rooms"] if r.get("id") == room_id), {})
        rooms.append("«%s»%s" % (said_name(room) or "غرفة", " (%s)" % floors_text(at, head.model) if at else ""))
    more = " و%d غيرها" % (len(rooms) - 4) if len(rooms) > 4 else ""
    raise PlanError("LOCK_VIOLATION", "التصميم الجديد يرسم المبنى كله من أوله، وفي نسختك المفتوحة مقفل: %s%s. "
                    "ألغِ القفل أولًا ثم ابدأ، أو اكتب ما تريد تغييره في «تعديل بالكتابة» فيبقى المقفل كما هو. "
                    "لم يبدأ شيء ولم يُحتسب عليك شيء." % ("، ".join(rooms[:4]), more))


def chat_and_save(store, project_id, actor_id, command, *, on_progress=None):
    command = chat_command(command)
    ws = workspace(store, project_id, actor_id)
    refuse_closed_head(ws)                        # FB-01, before the paid edit
    if ws.head == command["expected_head"]:
        # «نعم», or the words the review's question gives him, and nothing more: kept as the button
        # under the question keeps it. Nobody is asked to read it, so no AI request is made.
        answered = _street_answered(ws, "chat_edit", "\n".join(note["text"] for note in command["notes"]),
                                    note_end="\n" + FOLLOW_LINE + adoption_marker(command["job_id"]))
        if answered is not None:
            store.save_revision(project_id, actor_id=actor_id, revision=answered[0], expected_head=command["expected_head"])
            return answered[0].id
    from acs_plan_chat_orchestration import execute_isolated_persisted_chat_edit
    from acs_generation_job import default_runner
    import acs_self_heal as SH
    runner = default_runner()

    paid = {}

    class BudgetRunner:
        def run(self, target, kwargs, **controls):
            if on_progress:
                controls["on_progress"] = on_progress
            controls["job_id"] = command["job_id"]    # on every AI log event of the edit (FB-03)
            from acs_plan_bridge import with_his_lines
            reply = SH.reset(runner.run("acs_workspace_service:budgeted_chat_candidate", {
                "building": kwargs["building"], "notes": with_his_lines(kwargs["notes"], ws.get(ws.head)),
                "max_provider_calls": command["max_provider_calls"],
            }, **controls))
            # A wall a few centimetres off its line is put back, as in a new design (_put_right).
            paid["building"] = SH.record("slip", reply, _on_line(reply, ws.get(ws.head).locked_rooms))
            store.patience_s = PATIENCE_S             # paid for: from here the store is waited for
            return paid["building"]

    notes = json.loads(canonical(command["notes"]))
    notes[-1]["text"] += "\n" + FOLLOW_LINE + adoption_marker(command["job_id"])
    try:
        result = execute_isolated_persisted_chat_edit(store, project_id, {
            "action": "chat_edit", "expected_head": command["expected_head"], "notes": notes,
        }, actor_id=actor_id, verifier=existing_geometry_verifier, runner=BudgetRunner(), after_admit=_chat_gate)
    except PlanError as exc:
        if exc.code not in NOT_SAVED or not isinstance(paid.get("building"), dict):
            raise
        raise GeneratedVersionConflict(paid["building"], None) from None
    return result["revision_id"]


def _chat_gate(ws, expected, result):
    """FB-35 (D1-63): an admitted chat edit is given the same free repairs and review as
    every path before it is saved, never on a room the edit itself changed; its record
    says only what was repaired when it was made."""
    import acs_self_heal as SH
    revision = ws.get(ws.head)
    if revision.id == expected or expected is None:
        return result
    requirements = json.loads(revision.requirements_json)
    model = revision.model
    carried = SH.rows(ws.get(expected).model)
    own = [r for r in SH.rows(model) if r.get("step") == "slip" and r not in carried]
    if SH.rows(model) != own:
        # A record carried from the head (or written by the provider) is not this version's.
        ws.withdraw(revision.id)
        revision = ws.propose(SH.stamp(SH.reset(model), own), brief=revision.brief, requirements=requirements,
                              expected_head=expected, note=revision.note)
    edited = tuple(sorted({(c["template"], c["room_id"]) for c in SH.changes(ws.get(expected).model, model)
                           if isinstance(c.get("template"), str) and isinstance(c.get("room_id"), str)}))
    revision, _, _ = review_gate(ws, revision, requirements, revision.brief, revision.note,
                                 locked=tuple(revision.locked_rooms) + edited, repair=True, edit=True)
    if revision.id == result.get("revision_id"):
        return result
    return _view_result(ws, "chat_edit", revision.id, reference_revision_id=expected)


def generate_plan_candidate(brief, requirements, option, max_provider_calls, resume=None, used_calls=0, plot=None,
                            program=None, reference=None, building_type=None):
    """Isolated worker: has no actor, bearer, project, store or approval input.

    ``plot`` is the client's plot block; it is resolved here exactly as the
    parent resolves it before stamping the revision. ``reference`` is one reference
    design of the library (acs_design_library.quick_block), given only while
    ACS_DESIGN_REFERENCES is "1"; without it the layout request is unchanged."""
    from acs_plan_bridge import generate_candidate, _reject_provider_authority_changes
    from acs_provider_budget import limited
    from acs_workspace_progress import resuming, emit, planning_policy
    import acs_understand as U
    # Every paid request, the layout's repair too, is told one number of a room; the review keeps both.
    requirements = [r for r in requirements if not _beside_the_option(r, requirements)]
    detected = brief_type({"brief": brief, "building_type": building_type})   # the owner's chosen type wins
    residential = U._is_residential(detected)
    warehouse = detected == 'warehouse'
    if warehouse:
        from acs_warehouse_generation import PLANNING_SYSTEM as WAREHOUSE_PLANNING_SYSTEM
        from warehouse_program_feasibility import warehouse_requirements_preflight
        preflight = warehouse_requirements_preflight(requirements)
        if not preflight.get('may_generate_layout', True):
            if preflight.get('status') == 'BUILDABLE_ENVELOPE_NOT_VERIFIED':
                raise PlanError(
                    'WAREHOUSE_BUILDABLE_ENVELOPE_NOT_VERIFIED',
                    'مساحة المبنى المستهدفة تستهلك كامل مساحة الموقع في مشروع من دور واحد. '
                    'لا يمكن اعتبار كامل الأرض غلافًا بنائيًا متحققًا أو ترك ساحات التشغيل الخارجية دون مساحة. '
                    'أدخل مساحة مبنى أصغر أو موقعًا أكبر؛ لن يخترع ACS ارتدادات أو أبعادًا تنظيمية.'
                )
            if preflight.get('status') == 'INFEASIBLE_HARD_PROGRAM':
                raise PlanError('WAREHOUSE_ROOMS_EXCEED_BUILDING', rooms_exceed_message(preflight))
            raise PlanError(
                'WAREHOUSE_BUILDING_TARGET_INFEASIBLE',
                'مساحة المبنى المستهدفة لا يمكن احتواؤها حسابيًا ضمن أبعاد الموقع وعدد الأدوار المؤكدة.'
            )
    floor_program = None
    if program is not None and residential:
        import acs_brief_reader as BRIEF
        floor_program = BRIEF.validate_program(program)
    rules = None
    if plot is not None and residential:
        rules = plot_rules({"plot": plot, "brief": brief, "requirements": requirements, "option": option,
                            "program": floor_program, "building_type": building_type})
    # A confirmed apartment program is planned floor by floor from a manifest
    # (acs_floor_program): its rooms reach each planning call with their own
    # zones, so the prompt keeps a short building summary and leaves out the
    # per-floor requirement rows the zones already carry.
    per_floor = None
    if floor_program is not None:
        import acs_floor_program as F
        per_floor = F.manifest(floor_program, brief, requirements, rules)
    shown = requirements if per_floor is None else [
        r for r in requirements if not (isinstance(r, dict) and r.get("metric") in F.PER_LEVEL_METRICS)]
    prompt = brief + "\n\nمتطلبات أكدها المستخدم:\n" + canonical(shown)
    prompt += "\nهدف المقترح " + option + ": " + OPTIONS[option]
    if floor_program is not None:
        prompt += F.prompt_text(floor_program) if per_floor is not None else BRIEF.prompt_summary(floor_program)
    confirmed = {r.get('metric'): r.get('expected') for r in requirements if isinstance(r, dict)}
    if (rules is None and confirmed.get('building_width_m') is not None
            and confirmed.get('building_depth_m') is not None):
        # The building's confirmed size is the envelope; the land is context only.
        prompt += ("\nغلاف المبنى المؤكد: اجعل site.w = " + str(confirmed['building_width_m']) + " وsite.d = "
                   + str(confirmed['building_depth_m']) + " (أبعاد المبنى). أبعاد الأرض "
                   + str(confirmed.get('site_width_m')) + " × " + str(confirmed.get('site_depth_m'))
                   + " مرجع فقط، ولا تملأها بالغرف.")
    if warehouse:
        targets=[r.get('expected') for r in requirements if isinstance(r,dict) and r.get('metric')=='building_target_area_m2']
        target=targets[0] if len(targets)==1 and type(targets[0]) in (int,float) else None
        if target is not None:
            prompt += ("\nقيد برنامج المستودع المؤكد: مساحة المبنى الداخلية المستهدفة = "+str(target)+" م². "
                       "اجعل مجموع مساحات مستطيلات الفراغات في جميع الأدوار المشغولة مساويًا للمساحة المستهدفة. احسب كل دور متكرر واستبعد السطح غير المشغول. "
                       "ساحات الشاحنات والمواقف والدوران الخارجي والتوسع المستقبلي عناصر موقع خارجية وليست غرفًا داخلية. "
                       "لا تخترع setbacks أو أبعاد حريق أو اشتراطات غير معطاة.")
        # QA 2026-12-08 (FE-3): the court the brief's trucks need, its street side and
        # the setbacks it states reach the planner; place_for_truck_court keeps them.
        import warehouse_planning as WP
        truck = WP.trucks(brief)
        street = WP.street_side(brief)
        import acs_brief_check as BRIEF_CHECK
        setbacks = BRIEF_CHECK.stated_setbacks({}, brief, requirements)
        prompt += stated_sizes_text(requirements)
        prompt += ("\nساحة الشاحنات: الشاحنة التصميمية " + truck['name'] + "؛ اترك أمام كل واجهة أرصفة ساحة داخل الأرض "
                   "بعمق " + WP._fmt(truck['court']) + " م، ولا تضع الأرصفة على حد الأرض أو على خط الشارع.")
        if street:
            prompt += " الشارع من الجهة " + WP.SIDE_AR[street] + "."
        if setbacks:
            prompt += (" الارتدادات المذكورة: " + "، ".join("من الجهة " + WP.SIDE_AR[e] + " " + WP._fmt(v) + " م"
                                                          for e, v in sorted(setbacks.items(), key=lambda i: WP.EDGES.index(i[0])))
                       + "؛ لا تضع غرفًا داخلها.")
        if confirmed.get('level_count') != 1:
            # A warehouse's stair room gets its size too: the paid drafts drew it for a house.
            from acs_life_safety import stair_room_text
            from acs_warehouse_generation import STAIR_ENTRY_TEXT
            prompt += "\n" + stair_room_text((4.0, 6.0, 8.0), "general") + " " + STAIR_ENTRY_TEXT
    # One villa or house: the livable-villa rules and the confirmed villa program
    # (step 01 villa fields) join the prompt and the planning policy. Apartment
    # buildings keep exactly their prompt and policy.
    from acs_plot_rules import VILLA, dwelling as brief_dwelling
    villa = residential and brief_dwelling(brief, requirements) == VILLA
    if residential:
        from acs_residential_generation import (ROOM_PROGRAM, ROOM_PROGRAM_PLOT, PLANNING_SYSTEM, prepare_layout,
                                                detail, _canonical_room_roles, VILLA_ROOM_PROGRAM,
                                                SINGLE_DWELLING_PLANNING, villa_program_text)
        prompt += "\n" + (ROOM_PROGRAM if rules is None else ROOM_PROGRAM_PLOT)
        if confirmed.get('level_count') != 1:
            # The stair room's clear size the review asks (N9, live 2026-12-09: a villa's
            # 3.80 m stair room at a 3.6 m storey height could not be approved).
            from acs_life_safety import stair_room_text
            prompt += "\n" + stair_room_text(served="villa" if villa else None)
        # Four or more storeys and no lift written: ACS's disclosed lift
        # assumption (acs_apartment_quality), in the prompt and the zones.
        import acs_apartment_quality as Q
        assumed_lift = (not villa and Q.lift_assumed(confirmed.get('level_count'), brief)
                        and not Q.lift_named(brief))
        if assumed_lift:
            prompt += "\n" + Q.LIFT_PROMPT
        elif not villa and Q.lift_named(brief) and not Q.lift_ruled_out(brief):
            # A lift the brief names gets the same planning size and door (FB-13, D1-27).
            prompt += "\n" + Q.LIFT_NAMED_PROMPT
        # Four storeys of flats and more: a second, separate stair (EXIT_COUNT blocks
        # without it, readiness FB-10); the manifests carry its zone. A lift, assumed
        # or named, stays beside the first stair.
        import acs_life_safety as LS
        if not villa and LS.second_stair_needed(confirmed.get('level_count')):
            prompt += "\n" + LS.SECOND_STAIR_PROMPT
        if villa:
            prompt += VILLA_ROOM_PROGRAM + villa_program_text(requirements)
        if resume is None or (isinstance(resume,dict) and resume.get('kind') == 'start'):
            from acs_residential_manifest import manifest
            resume = per_floor or manifest(brief, requirements, rules)
        if rules is not None:
            import acs_plot_rules as P
            levels = (resume or {}).get('envelope', {}).get('levels') if isinstance(resume, dict) else None
            names = list(dict.fromkeys(l['template'] for l in levels or []))
            typical = names[1] if len(names) > 1 and per_floor is None else None
            prompt += "\n" + P.prompt_text(rules, names[0] if names else None, typical)
    if isinstance(reference, str) and reference:
        prompt += "\n\n" + reference
    policy = PLANNING_SYSTEM if residential else WAREHOUSE_PLANNING_SYSTEM if warehouse else None
    if villa:
        policy += SINGLE_DWELLING_PLANNING
    if residential and rules is not None:
        policy += P.PLANNING_ADDENDUM
    if per_floor is not None:
        policy += F.PLANNING_ADDENDUM
    with limited(max_provider_calls, used_calls) as budget, resuming(resume), planning_policy(policy):
        detailed = isinstance(resume,dict) and resume.get("kind") == "details"
        saved_layout = isinstance(resume,dict) and resume.get("kind") in {"details","layout"}
        result = ({"building":resume["building"]} if saved_layout
                  else generate_candidate(prompt, btype=detected) if building_type else generate_candidate(prompt))
        _reject_provider_authority_changes({}, result["building"])
        if saved_layout:
            # A layout kept by an earlier run has a basement it numbered 0 counted as a new one's is.
            from acs_plan_chunks import normalise_levels
            levels, found = normalise_levels(result["building"].get("levels"), result["building"].get("floors"))
            if any(i["code"] == "PLAN_LEVELS_RECOUNTED" for i in found):
                result["building"] = dict(result["building"], levels=levels)
        if isinstance(result["building"].get("meta"), dict):
            # FB-41: only this worker records what a kept layout did not clear (unmet_stamp).
            result["building"]["meta"].pop("acs_layout_unmet", None)
            # FB-35: only ACS writes what it repaired (acs_self_heal), never the provider.
            result["building"]["meta"].pop("repairs", None)
            # Nor what the AI's own reading of the description found (acs_brief_judge).
            from acs_brief_check import JUDGED_KEY
            result["building"]["meta"].pop(JUDGED_KEY, None)
        if residential:
            try:
                before_layout = canonical(_canonical_room_roles(result["building"]))
                result["building"] = prepare_layout(result["building"], brief, requirements, budget, plot=rules,
                                                    program=floor_program)
                reuse_details = detailed and canonical(result["building"]) == before_layout
                # A confirmed floor program has no fallback that fits it, so once
                # every floor has its openings the plan is kept as a reviewable
                # draft rather than discarded with the calls already paid for.
                keep = floor_program is not None and not F.is_villa(floor_program, brief, requirements)
                result["building"] = detail(result["building"], brief, budget,
                                            resume.get("done") if reuse_details else None, requirements, plot=rules,
                                            program=floor_program, keep_unresolved=keep)
            except PlanError as exc:
                unmet_layout = getattr(exc, "layout", None)
                if exc.code not in {"PLAN_LAYOUT_INCOMPLETE", "PLAN_DETAIL_INCOMPLETE"} and not isinstance(unmet_layout, dict):
                    raise
                if floor_program is not None and not F.is_villa(floor_program, brief, requirements):
                    # Never the uniform-flat fallback for a confirmed floor program:
                    # it would draw identical floors. This one fits each floor's
                    # own program or names the floor it could not fit.
                    from acs_floor_layout import propose as propose_floors
                    try:
                        fallback = propose_floors(floor_program, brief, requirements, rules)
                    except PlanError:
                        # The paid layout, kept below as a draft that names what it lacks, is worth
                        # more than the name of a floor the free fallback could not fit.
                        if not isinstance(unmet_layout, dict) and not getattr(exc, "openings_drawn", False):
                            raise
                        fallback = None
                elif rules is None:
                    from acs_residential_layout import propose
                    fallback = propose(brief, requirements)
                else:
                    from acs_plot_layout import propose as propose_in_envelope
                    fallback = propose_in_envelope(brief, requirements, rules)
                if fallback is None and isinstance(unmet_layout, dict):
                    # FB-41 (live jobs 0d5f, b1a6, ca3d, d800): the paid layout whose hard
                    # findings no repair cleared is kept as a draft «غير قابل للاعتماد», with its
                    # openings as far as the budget still goes; its review names each finding.
                    result["building"] = unmet_draft(unmet_layout, exc.unmet, brief, budget, requirements,
                                                     rules, floor_program)
                elif fallback is None:
                    # No computed plan fits this brief. A plan whose every room has its openings
                    # is kept as a draft, and what its doors leave is a blocking finding in the
                    # review (live job 1a4ee46b: discarded after 12 requests, then again on the
                    # resume). A plan with rooms still to be opened is not a plan yet: it fails.
                    if not getattr(exc, "openings_drawn", False):
                        raise
                else:
                    result["building"] = fallback
                    from acs_residential_generation import _void_doors, detail_groups
                    _void_doors(fallback, rules, None, brief=brief)      # its storeys share one layout, street door and all
                    done = [t+':'+str(i) for t,f in fallback['floors'].items() for i,_ in detail_groups(f['rooms'])]
                    emit('ROOM_DETAILS',{'kind':'details','building':fallback,'done':done},
                         completed=len(done),total=len(done),provider_calls=budget['used'])
        else:
            dock_intents = []
            if warehouse:
                import warehouse_planning as WP
                # The typology is server-derived (detect_type), never left to the
                # provider: it switches on the warehouse scorecard, dock/rack
                # requirement measurement and the vertical stage gate.
                if not isinstance(result['building'].get('meta'), dict):
                    result['building']['meta'] = {}
                result['building']['meta']['type'] = 'warehouse'
                # Dock intents leave the rooms while their rectangles are fitted and
                # repaired position-only; they return as exact dock groups below.
                result['building'], dock_intents = WP.stash_dock_intents(result['building'])
                # A truck court, a car park, a canopy or a portico drawn as a room stands aside until
                # the building is placed.
                result['building'], aside = WP.ground_apart(result['building'], requirements)
                needs = WP.indoor_needs(requirements, aside)
            from acs_plan_overlap_repair import repair_overlap
            import acs_self_heal as SH
            # FB-35 (D1-65): every room the overlap repair moves is a row of the record.
            overlapping, clear = result["building"], False
            if warehouse:
                # Free, deterministic and disclosed. The planner's rectangles are a proposal, not
                # hard requirements: the rooms are fitted together to the stated area and to the
                # land, as one building (confirmed role minima remain hard and fail structured when
                # infeasible); then exact dock doors on the dock zones' exterior walls, and one
                # shift that keeps a truck court and the setbacks. Rooms that stand on each other are
                # parted by these free steps wherever they can be, before the paid correction.
                from warehouse_soft_area_fit import as_good, clear_free, fit_to_land, roof_ways
                laid, blocks = result["building"], lambda plan: _warehouse_blocks(plan, brief, requirements, confirmed, rules)

                def fitted(plan, roofs):
                    left = WP.drawn_margins(plan, brief, setbacks)
                    return *fit_to_land(plan, needs, target, dock_intents, setbacks, truck['court'],
                                        truck['length'], brief, left, WP.built_area(roofs)), left

                def parted(roofs):
                    return clear_free(laid, needs, target, lambda plan: fitted(plan, roofs)[0], WP.built_area(roofs))

                def stood(halls, roofs, spared, smaller):
                    """The plan of these rooms and roofs on the land, its doors and its notes in it, or the refusal."""
                    roofs, area = copy.deepcopy(roofs), -1.0
                    try:
                        while area != (area := target and WP.built_area(roofs)):    # a canopy cut to the free land leaves the halls more
                            plan, resized, margins = fitted(halls, roofs)
                            plan, notes = WP.layout_docks(plan, requirements, dock_intents, brief)
                            unshifted = copy.deepcopy(plan)
                            plan, moved = WP.place_for_truck_court(plan, requirements, setbacks, truck['court'], margins, resized or smaller)
                            plan = SH.record("truck_court", unshifted, plan)
                            plan, outside = WP.ground_back(plan, roofs, setbacks, truck['court'], target)
                    except PlanError as exc:
                        return exc
                    told = notes + moved + spared + outside + WP.margins_note(plan, brief, setbacks)
                    # QA 2026-12-08 (FE-4): personnel exits, room doors and windows.
                    plan, opened = WP.place_openings(plan, requirements)
                    WP.disclose(plan, told + opened)
                    # A stair or lift of several storeys carries one core id, whether the planner wrote it or not.
                    from acs_core_align import tie_cores
                    tie_cores(plan)
                    return plan

                def way(roofs, spared, overlapping, halls, smaller):
                    return stood(SH.record("overlap", copy.deepcopy(overlapping), copy.deepcopy(halls)), roofs, spared, smaller)
                outside_ids = {item['room']['id'] for item in aside}
                *longer, (aside, spared) = roof_ways(laid, aside, needs, requirements, target, dock_intents)
                overlapping, result["building"], clear, smaller = parted(aside)
                kept = None if clear else next((plan for plan in (way(*roofs, *again[:2], again[3]) for roofs in longer
                                                                  for again in [parted(roofs[0])] if again[2])
                                                if isinstance(plan, dict) and blocks(plan) == {}), None)
            overlapping = copy.deepcopy(overlapping)
            if not clear and not (warehouse and kept):
                result["building"] = repair_overlap(result["building"], prompt, budget)
            if not warehouse:
                result["building"] = SH.record("overlap", overlapping, result["building"])
            elif kept:                              # with its canopies longer it needed no paid correction
                result["building"] = kept
            else:
                # The canopies as short as the least areas and the docks leave them; longer ones only
                # where the plan is as good with them (26 Dec 2026).
                kept = way(aside, spared, overlapping, result["building"], smaller)
                for roofs in longer:
                    again = parted(roofs[0]) if clear else (overlapping, result["building"], True, smaller)
                    plan = way(*roofs, *again[:2], again[3]) if again[2] else None
                    if isinstance(plan, dict) and (as_good(plan, kept, outside_ids, requirements, target, blocks, brief) if isinstance(kept, dict)
                                                   else blocks(plan) == {}):
                        kept = plan
                        break
                if isinstance(kept, PlanError):
                    raise kept
                result["building"] = kept
        emit("REVIEW",provider_calls=budget["used"])
    candidate = result["building"]
    _land_beside(candidate, confirmed, rules)
    if residential or building_type:
        # Server-derived like the warehouse type above (detect_type of the brief),
        # never left to the provider. Without it a residential revision had no
        # typology, so the revision comparison the page asks for after every job
        # was refused (OPTION_TYPOLOGY_UNKNOWN: a 400 on /plan/commands, R-20).
        # A type the owner chose is kept on the saved revision whatever its family.
        if not isinstance(candidate.get('meta'), dict):
            candidate['meta'] = {}
        candidate['meta'].setdefault('type', detected)
    if residential and assumed_lift:
        Q.disclose_lift(candidate)
    if rules is not None:
        import acs_plot_rules as P
        P.stamp(candidate, rules)
    if residential:
        # Launch test round 4 (free, no provider call). L4-2: in a storey of
        # several flats each flat's room says its flat («مطبخ الشقة 1»), as the
        # ground storey did, so «المطبخ في الدور الأول» can be told apart.
        # L4-1: interior floor no room covers is joined to a neighbour whose
        # size was not stated, or made a «مخزن المطبخ»/«مخزن» (acs_plan_voids);
        # a draft is never saved with a void this closes. Both are disclosed.
        if not villa:
            from acs_flat_names import name_flats
            name_flats(candidate)
        from acs_plan_voids import close_voids
        import acs_self_heal as SH
        before_step = candidate
        candidate, _ = close_voids(candidate, requirements, brief)
        candidate = SH.record("void", before_step, candidate)     # FB-35: each change, a record row
        # Owner 2026-12-08: a bedroom facing a bathroom across a corridor's end gets it
        # as its own while the confirmed en-suite count is short (acs_ensuite_repair).
        from acs_ensuite_repair import pull_ensuite
        before_step = candidate
        candidate, _ = pull_ensuite(candidate, requirements, brief)
        candidate = SH.record("ensuite", before_step, candidate)
    _reject_provider_authority_changes({}, candidate)
    unmet = (candidate.get("meta") or {}).get("acs_layout_unmet") if isinstance(candidate.get("meta"), dict) else None
    if isinstance(unmet, dict):
        # FB-41: measured again on the rooms as they are saved (the free steps above may move them).
        from acs_plan_review import layout_digest
        unmet["layout"] = layout_digest(candidate)
    return {"building": candidate, "provider_calls": budget["used"], "stage": "PLAN_DRAFT"}


def _finding_rows(model, issues, stated):
    """Blocking review issues in the owner's words, as the review page shows them: a
    stated plot size or floor count the design misses with its remedy (mismatch_message),
    every other finding with its own words (FE-2)."""
    return [{"code": issue.get("code"),
             "message": str(mismatch_message(model, stated.get(
                     issue.get("requirement_id")), issue.get("code")) or issue.get("message") or "")[:1000],
             "requirement_id": issue.get("requirement_id"),
             "room_ref": issue.get("room_ref") or issue.get("room")}
            for issue in issues if isinstance(issue, dict)]


def blocking_issues(model, report):
    """FB-15: the review's issues that stop approval as a defect of the plan. A warehouse
    draft's vertical values (floor height, wall height and thickness) are unknown by
    design until its vertical stage (warehouse_vertical_stage_gate): not a defect here."""
    from warehouse_vertical_stage_gate import draft_geometry_admission
    issues = [i for i in report.get("issues") or [] if isinstance(i, dict)]
    return draft_geometry_admission(model, issues)["blocking"]


def _plain_finding(text, model):
    """A finding's words for the job card, without the plan's raw ids: a leading
    «[template/room]» goes when the words name that room anyway, else it reads as the
    room's name and a colon (as the review page says it); other ids by owner_words."""
    text = str(text or "")
    lead = re.match(r"\[([^\]\s]+)\]\s*", text)
    if lead:
        named, rest = owner_words(lead.group(1), model).strip(), text[lead.end():]
        text = rest if not named or named in rest else named + ": " + rest
    return owner_words(text, model).strip()


def _asked(issue):
    """Does this finding wait for his one answer before approval (``ask``: it rests on what a machine
    read in his sentences), and not for a change of the plan?"""
    return isinstance(issue.get("ask"), dict)


def _from_words(revision, blocking):
    """[(issue, its requirement or None, its word_findings row)] for the findings of ``blocking``
    that rest on his words."""
    import acs_brief_check as BRIEF
    rows = {r.get("id"): r for r in BRIEF.rows_for(json.loads(revision.requirements_json), revision.brief)}
    rows.setdefault(BRIEF.FLEET_ID, {"id": BRIEF.FLEET_ID})
    out = []
    for issue in blocking:
        rid, said = issue.get("requirement_id"), issue.get("message")
        row = rows.get(rid)
        if _asked(issue):
            key = BRIEF.finding_key(row, issue)
        elif issue.get("code") == "REQUIREMENT_MISMATCH" and row is not None:
            key = BRIEF.judged_key(row, said)
        else:
            continue
        out.append((issue, row, {"key": key, "id": rid, "said": said, "message": _plain_finding(said, revision.model)}))
    return out


def word_findings(revision, blocking):
    """The findings of ``blocking`` that rest on what a machine read in the description:
    [{"key", "id", "message", "said"}]. ``key`` is what the AI's own reading of one is known by
    (acs_brief_check.finding_key): every finding he is asked about (``ask``) has one, whatever it
    measures. None for one that no reading may settle and nobody asks him about. What he put in a
    box, pressed or decided is never handed to a reader: its finding carries no ``ask``."""
    return [found for _, _, found in _from_words(revision, blocking)]


# What no correction may change (acs_design_correct.same_building): the land and the storeys.
_NEVER_CORRECTED = ("stated_plot_m", "stated_plot_area_m2", "stated_level_max")


def judge_gate(ws, revision, report, blocking, requirements, brief, note, judge, *, again=None):
    """The AI's own reading of the description against the measured design, kept on the
    version (acs_brief_judge): what it says of each finding that rests on his words (right,
    misread, or nothing when unsure), and what he asked for and the design misses.
    ``judge(model, findings, again)`` gives the judgement, or None: then nothing changes.
    ``again``: the judgement this design was corrected on, whose demands are read again.
    Returns (revision, report, blocking, judgement)."""
    import acs_brief_judge as JUDGE
    asked = [f for f in word_findings(revision, blocking) if f["key"]]
    found = judge(revision.model, asked, again["demands"] if again else ())
    if found is None:
        return revision, report, blocking, None
    if again:
        found = JUDGE.continued(again, found)
    return (*_judged(ws, revision, blocking, JUDGE.stamped(revision.model, found), requirements, brief, note), found)


def _judged(ws, revision, blocking, model, requirements, brief, note):
    """``revision`` with the judgement on ``model``, reviewed again: only its notes may differ, and what
    he is asked. A line judged misread may give way to another check's word on the same thing (the car
    spaces of the site rules): that is asked in its place, and is no reason to drop the judgement."""
    first = ws.withdraw(revision.id)
    trial = ws.propose(model, brief=brief, requirements=requirements, expected_head=first.parent_id, note=note)
    report = ws.review(trial.id)
    left = blocking_issues(trial.model, report)
    if not _no_worse(*([i for i in issues if not _asked(i)] for issues in (left, blocking))):
        raise PlanError("JUDGEMENT_CHANGES_REVIEW", "لم تُحفظ مراجعة الوصف مع التصميم")
    return trial, report, left


def correctable(revision, report, judgement=None):
    """What stops approval of ``revision`` and moving walls or doors can settle, as the
    review words it, each with its room (acs_design_correct). Left out: what the owner
    settles himself (his program, a size he may take as designed), what the review asks him
    (``asks``: is this storey on a street?) with the same room's door on the other storeys of
    that layout, a stated count the design misses, which would need a room added, and what
    stands on the land. A missing entrance is sent although the review asks which storey meets
    the street: a design may simply have forgotten its door. With the AI's ``judgement`` of the
    description, what he asked for and the design misses is sent too. A finding he is asked about
    (``ask``) is sent only when that judgement calls it right: nobody pays to change a design for a
    sentence that may have been misread, nor for the land and the storeys, which stay as they are."""
    import acs_brief_judge as JUDGE
    blocking = blocking_issues(revision.model, report)
    out = JUDGE.findings(judgement)
    right = JUDGE.right(judgement)
    from_words = _from_words(revision, blocking) if judgement is not None or any(map(_asked, blocking)) else []
    # A requirement with no row here is the storeys or the land's own width and depth (acs_brief_check.METRICS).
    unsent = {id(issue) for issue, row, f in from_words if _asked(issue) and (
        (f["key"], f["said"]) not in right or f["id"] and (row is None or row.get("metric") in _NEVER_CORRECTED))}
    if judgement is not None:
        said = " ".join(f["message"] for f in out)
        out += [{"code": "REQUIREMENT_MISMATCH", "room_ref": None, "message": f["message"]}
                for issue, _, f in from_words if issue.get("code") == "REQUIREMENT_MISMATCH"
                and id(issue) not in unsent and f["message"] not in said]
    asked = [(i.get("code"), i.get("room_ref")) for i in blocking if i.get("asks") and i.get("code") != "NO_EXTERIOR_DOOR"]
    for issue in blocking:
        code = str(issue.get("code") or "")[:80]
        # The review's question about the street, as what to draw where the answer is no; and a note
        # that also tells him how to have an entrance there, without that offer.
        words = (issue.get("answer") or {}).get("change") or issue.get("change") or finding_words(issue)
        if not words or id(issue) in unsent or issue.get("requirement_id") or (issue.get("code"), issue.get("room_ref")) in asked \
                or isinstance(issue.get("accept"), str) or code.startswith(("SITE_", "GATE_", "PLOT_PARKING")):
            continue
        out.append({"code": code, "room_ref": issue.get("room_ref"), "message": words})
    return out


def blocking_list(revision, report, every=False):
    """FB-15: what stops approval of ``revision``, for the job card: each finding's code and
    its plain Arabic words, without the plan's raw ids (owner_words; the page names a
    finding without words by its code's title). ``decision`` marks one the owner settles
    in the review with no new request: a stated value he may take as designed (a
    proposed room size, a plot or floor count), a room he may accept as it is, or a
    question he answers there. ``asks`` marks a question that has no free answer for
    one of its two cases yet: a door is then to be drawn or moved. ``asked`` marks a line
    that rests on what a machine read in his sentences: it is his decision too, and the
    page lists it apart, for he reads it before he approves and it stops nothing.

    What shown_blocking keeps of it, or with ``every`` the whole list."""
    import acs_brief_check as BRIEF
    rows = BRIEF.current_rows(json.loads(revision.requirements_json), revision.brief)
    stated = {r.get("id"): r for r in rows if isinstance(r, dict)}
    model = revision.model
    issues = blocking_issues(model, report)
    out = []
    for item, issue in zip(_finding_rows(model, issues, stated), issues):
        code = str(item.get("code") or "")[:80]
        message = whole_words(_plain_finding(BRIEF.ask_line(issue["ask"]) if _asked(issue) else item["message"], model))
        if any(o["code"] == code and o["message"] == message for o in out):
            continue
        row = stated.get(item.get("requirement_id"))
        answer = issue.get("answer") if isinstance(issue.get("answer"), dict) else None
        asked = _asked(issue)
        asks = answer is not None and not answer.get("no") and not asked
        decision = asked or answer is not None or isinstance(issue.get("accept"), str) or (
            code == "REQUIREMENT_MISMATCH" and isinstance(row, dict)
            and designed_value(model, row.get("metric"), row, revision.brief) is not None)
        out.append({"code": code, "message": message, **({"decision": True} if decision else {}),
                    **({"asks": True} if asks else {}), **({"asked": True} if asked else {})})
    return out if every else shown_blocking(out)


def only_decisions(every):
    """Does all that blocks this plan wait for the owner's own word, at no cost (blocking_list, every=True)?
    A question of the review is that where both of its answers are one free press («هل الدور الأول على
    شارع؟» with its «لا»); where one of them still needs a door drawn or moved (``asks``), it is not."""
    return bool(every) and all(item.get("decision") and not item.get("asks") for item in every)


def shown_blocking(items):
    """The card's list: at most BLOCKING_SHOWN lines that hold, then as many that are only asked,
    each kind of finding first (in the review's order) so none is hidden behind many of another."""
    out = []
    for asked in (False, True):
        kinds, first, rest = set(), [], []
        for item in items:
            if (item.get("asked") is True) is asked:
                (rest if item["code"] in kinds else first).append(item)
                kinds.add(item["code"])
        out += (first + rest)[:BLOCKING_SHOWN]
    return out


def blocking_card(every):
    """(the lines the card shows, how many findings there are in all) of the whole list
    ``every``. An asked line past the card's room is not in that number, so what is left of
    it without the asked lines shown is how many findings hold the approval."""
    shown = shown_blocking(every)
    return shown, len(every) - sum(i.get("asked") is True for i in every) + sum(i.get("asked") is True for i in shown)


def _land_beside(plan, confirmed, rules):
    """Review 48: the site is the confirmed building (the planner's prompt), and the land is recorded beside it,
    as the manifests do, so the review measures the land the plan was made for instead of taking «the building
    fits» for it."""
    if (rules is None and all(type(confirmed.get(k)) in (int, float) and confirmed[k] > 0
                              for k in ("building_width_m", "building_depth_m", "site_width_m", "site_depth_m"))):
        if not isinstance(plan.get('meta'), dict):
            plan['meta'] = {}
        plan['meta']['acs_plot'] = {'w': confirmed["site_width_m"], 'd': confirmed["site_depth_m"]}
    return plan


def _warehouse_blocks(plan, brief, requirements, confirmed, rules):
    """What the review would stop ``plan`` for, by code, or None for a plan it cannot read."""
    from acs_plan_voids import _blocking
    seen = _land_beside(copy.deepcopy(plan), confirmed, rules)
    if rules is not None:
        import acs_plot_rules as P
        P.stamp(seen, rules)
    return _blocking(seen, brief, requirements)


def _free_repairs(model, requirements, brief, locked, *, hold=False, edit=False):
    """FB-15, FB-35: the free steps a blocked plan is given before it is saved, on every
    path (quick generation, the designer, an imported or uploaded drawing, a chat edit,
    the room editor), with no provider call: acs_self_heal.heal, at most REPAIR_ROUNDS
    rounds of a lift or shaft put over its place below, a stair door slid onto its
    landing, floor no room covers closed and a bathroom made a bedroom's own. Each
    change is kept only when the review blocks on fewer findings and on no new kind;
    one that would change what the owner stated waits for his yes. Every change is a
    row of the version's record (meta.repairs), in plain Arabic. ``hold``: ``model`` is
    the owner's own drawing (read from his file), so every change waits for his yes.
    ``edit``: it is a saved plan with a change of his (a chat edit, the room editor).
    Returns (model, notes); no notes: nothing was applied."""
    import acs_self_heal as SH
    healed, notes, rows, _ = SH.heal(model, requirements, brief, locked=locked, hold=hold, edit=edit)
    if rows:
        healed = SH.stamp(copy.deepcopy(healed) if healed is model else healed, rows)
    meta = healed.get("meta") if isinstance(healed, dict) else None
    if notes and isinstance(meta, dict) and isinstance(meta.get("acs_layout_unmet"), dict):
        # FB-41: the kept findings are measured on the rooms as they are saved.
        from acs_plan_review import layout_digest
        meta["acs_layout_unmet"]["layout"] = layout_digest(healed)
    return healed, notes


def _fewer(after, before):
    """True when ``after`` has fewer blocking findings than ``before`` and none of a kind it had less of."""
    from collections import Counter
    a = Counter(str(i.get("code")) for i in after)
    b = Counter(str(i.get("code")) for i in before)
    return sum(a.values()) < sum(b.values()) and all(n <= b.get(code, 0) for code, n in a.items())


def _no_worse(after, before):
    """True when ``after`` blocks on no kind more often than ``before`` does."""
    from collections import Counter
    a = Counter(str(i.get("code")) for i in after)
    b = Counter(str(i.get("code")) for i in before)
    return all(n <= b.get(code, 0) for code, n in a.items())


def _drawn_apart(ws, first, trial, blocking, requirements, brief, note):
    """What ``trial``, the head, is judged against: ``blocking``, what stops ``first``; or, where the repairs gave a
    storey a layout of its own, what stops ``first`` with that storey drawn apart (acs_self_heal.drawn_apart)."""
    from acs_self_heal import drawn_apart
    plan = drawn_apart(first.model, trial.model)
    if plan is None:
        return blocking
    ws.withdraw(trial.id)
    plain = None
    try:
        plain = ws.propose(plan, brief=brief, requirements=requirements, expected_head=first.parent_id, note=note)
        return blocking_issues(plan, ws.review(plain.id))
    finally:
        if plain is not None:
            ws.withdraw(plain.id)
        ws.restore(trial)


def _geometry_stops(model):
    """What the drawing's own rules refuse in ``model``. Warehouse Design Options are allowed
    to reach read-only 2D review while vertical engineering facts remain explicitly unknown:
    only those three unknowns are deferred; every other defect is listed."""
    from warehouse_vertical_stage_gate import draft_geometry_admission
    return draft_geometry_admission(model, _geometry(model)[0])["blocking"]


def _on_line(model, locked):
    """``model`` with its slips closed (close_slips): itself when it has none, or when it is not
    a plan at all, which its own check then says."""
    from acs_residential_generation import close_slips
    try:
        return close_slips(model, fixed=set(map(tuple, locked))) or model
    except Exception:                               # noqa: BLE001
        return model


def _put_right(ws, revision, stops, proposed, correct, locked):
    """A new plan whose rooms cross each other or the land's edge, put right before it is
    refused for it (audit 25 Dec 2026: one wall 2 mm over the next room threw away a paid
    design): a slip goes back to its line, whatever the rooms are (close_slips); anything more
    is the design's one correction (``correct``); what that leaves is trimmed up to the
    generator's own limit, and the review then says what a room lost. Each change is a row of
    the version's record.
    Returns (revision, what still stops it, the correction when it was not spent)."""
    import acs_design_correct as CORRECT
    import acs_self_heal as SH
    from acs_plan_bridge import _reject_provider_authority_changes
    from acs_residential_generation import _trim_overlaps
    fixed = set(map(tuple, locked))

    def attempt(step, build):
        nonlocal revision, stops
        try:
            before = revision.model
            model = build(before)
            if model is None or model is before:
                return
            _reject_provider_authority_changes(before, model)
            model = carry_roof_for_admission(before, SH.record(step, before, model))
        except Exception as exc:                    # noqa: BLE001 - the plan stands as it was
            _repair_refused(exc)
            return
        first = ws.withdraw(revision.id)
        try:
            trial = proposed(model)
            left = _geometry_stops(trial.model)
            if len(left) < len(stops):
                revision, stops = trial, left
                return
        except Exception as exc:                    # noqa: BLE001 - e.g. a locked room: as it was
            _repair_refused(exc)
        if ws.head != first.parent_id:
            ws.withdraw(ws.head)
        ws.restore(first)

    def trimmed(model):
        out = model
        for issue in stops:                         # one that cannot be trimmed leaves the others theirs
            if issue.get("code") == "ROOM_OVERLAP":
                out = _trim_overlaps(out, [tuple(issue["path"][:3])], fixed=fixed) or out
        return out

    attempt("slip", lambda model: _on_line(model, locked))
    if stops and correct is not None:
        findings = [{"code": str(i.get("code"))[:80], "room_ref": _stop_room(i), "message": finding_words(i)}
                    for i in stops if finding_words(i)]
        if findings:
            attempt(CORRECT.STEP, lambda model: correct(model, findings))
            correct = None
    if stops:
        attempt("overlap", trimmed)
    return revision, stops, correct


def _repair_refused(exc):
    from acs_logging import LOG
    LOG.warn("design_geometry_repair_refused", cause=type(exc).__name__, error_code=str(getattr(exc, "code", ""))[:80])


def _stop_room(issue):
    """[layout, room] of a drawing rule's finding, or None."""
    path = issue.get("path")
    if isinstance(path, list):
        return path[:2] if len(path) >= 2 else None
    parts = str(path or "").split("/")              # /floors/<layout>/rooms/<room>
    return [parts[2], parts[4]] if len(parts) >= 5 and parts[1] == "floors" else None


def finding_words(issue):
    """A finding in the review's words, with the rooms a drawing rule names by id."""
    words = str(issue.get("message") or GEOMETRY_MESSAGES.get(str(issue.get("code") or "")) or "").strip()
    if words and not issue.get("message") and isinstance(issue.get("path"), list):     # [template, room, the other room]
        words += " (%s)" % "، ".join(str(p) for p in issue["path"])
    return words


def _admissible(ws, revision):
    if _geometry_stops(revision.model):
        return False
    _view_result(ws, "generate", revision.id)
    return True


def review_gate(ws, revision, requirements, brief, note, *, locked=(), repair=False, hold=False, edit=False):
    """FB-15 (D1-26): the full plan review (PlanWorkspace.review, the one the review page
    and approval use) of a generated revision before it is saved. While it blocks and
    ``repair`` is set, the free repairs are tried on a second proposal, kept only when
    it blocks on fewer findings and on none it did not; else the first stands. ``hold``
    (FB-35): the revision is the owner's own drawing; the repairs are only proposed, for
    his yes (accept_repair), and its rooms are saved as read. ``edit``: it is a change to a
    saved plan, not one that arrives whole (acs_self_heal.heal). Returns (revision, report,
    blocking) for the revision to save."""
    report = ws.review(revision.id)
    blocking = blocking_issues(revision.model, report)
    if not blocking or not repair:
        return revision, report, blocking
    model, notes = _free_repairs(revision.model, requirements, brief, locked, **{
        way: True for way, on in (("hold", hold), ("edit", edit)) if on})
    from acs_self_heal import rows as record
    recorded = record(model) != record(revision.model)
    if not notes and not recorded:
        return revision, report, blocking
    first = ws.withdraw(revision.id)
    trial = None
    try:
        trial = ws.propose(model, brief=brief, requirements=requirements,
                           expected_head=first.parent_id, note=note)
        if _admissible(ws, trial):
            after = ws.review(trial.id)
            left = blocking_issues(trial.model, after)
            # FB-35: a record of proposals only (nothing applied) is kept when the review is the same.
            was = _drawn_apart(ws, first, trial, blocking, requirements, brief, note)
            from acs_spatial_review import preserved
            if (_fewer(left, was) or (not notes and _no_worse(left, was))) and preserved(first.model, trial.model, brief):
                return trial, after, left
    except PlanError:
        pass
    if trial is not None and ws.head == trial.id:
        ws.withdraw(trial.id)
    ws.restore(first)
    return revision, report, blocking


def correction_gate(ws, revision, report, blocking, requirements, brief, note, correct, *, locked=(), judge=None):
    """One paid correction of a new design that still blocks after the free repairs, or
    misses something its owner asked for (acs_design_correct, acs_brief_judge).
    ``correct(model, findings)`` gives the changed plan, or None. It is reviewed like any
    other and kept only when it blocks on nothing the design did not, on fewer findings or
    with less of his request missing, and changes nothing else the owner stated (as the free
    repairs are held to, acs_self_heal._held_reasons); else the design stands. With
    ``judge``, the description is read again on the corrected plan, so a correction that lost
    something he asked for is not kept. Returns what review_gate returns."""
    import acs_brief_judge as JUDGE
    import acs_design_correct as CORRECT
    import acs_self_heal as SH
    from acs_plan_bridge import _reject_provider_authority_changes
    was = JUDGE.of(revision.model) if judge is not None else None
    findings = correctable(revision, report, was)
    model = correct(revision.model, findings) if findings else None
    if model is None:
        return revision, report, blocking
    first = ws.withdraw(revision.id)
    try:
        before, stated = revision.model, requirements if isinstance(requirements, list) else []
        _reject_provider_authority_changes(before, model)
        keep = SH._stated_rooms(before, stated, brief)
        if was is not None:             # a room whose stated size the design missed may take it now
            keep -= _missed_rooms(before, stated, brief, blocking)
        # Compared as the patterns alone read them: a finding the reading settled is not newly
        # missed because the correction changed the number it tells.
        if SH._held_reasons(*(JUDGE.unjudged(m) for m in (before, model)), stated, brief, keep)[0]:
            raise PlanError("CORRECTION_CHANGES_REQUEST", "غيّر التصحيح ما ذكره المالك في وصفه")
        model = SH.record(CORRECT.STEP, before, model)
        # The automatic roof follows the rooms it covers, as after a written edit.
        model = carry_roof_for_admission(before, model)
        trial = ws.propose(model, brief=brief, requirements=requirements, expected_head=first.parent_id, note=note)
        if _admissible(ws, trial):
            trial, after, left = review_gate(ws, trial, requirements, brief, note, locked=locked, repair=True)
            now = None
            base = _drawn_apart(ws, first, trial, blocking, requirements, brief, note)
            if was is not None and _no_worse(_unread(trial, left, was), base):
                trial, after, left, now = judge_gate(ws, trial, after, left, requirements, brief, note, judge, again=was)
                if now is None:         # not read again: what it was asked to add is not claimed
                    if CORRECT.rooms_gone(before, trial.model):
                        raise PlanError("CORRECTION_NOT_READ", "أزال التصحيح غرفة ولم تُقرأ نتيجته")
                    trial, after, left = _judged(ws, trial, left, JUDGE.stamped(trial.model, JUDGE.unsettled(was), read=False),
                                                 requirements, brief, note)
            from acs_spatial_review import preserved
            if not preserved(before, trial.model, brief):
                raise PlanError("CORRECTION_CHANGES_REQUEST", "أفقد التصحيح التصميم اتصالاً مطلوباً أو أضاف تعارضاً.")
            stated_by = lambda issues: {i["requirement_id"] for i in issues if i.get("requirement_id")}
            if not stated_by(left) <= stated_by(blocking):
                raise PlanError("CORRECTION_CHANGES_REQUEST", "خالف التصحيح ما لم يخالفه التصميم من طلب المالك")
            if now is None and _fewer(left, base) or now is not None and _no_worse(left, base) \
                    and not JUDGE.lost(was, now) and (_fewer(left, base) or JUDGE.fewer(was, now)):
                return trial, after, left
    except Exception as exc:        # whatever a correction breaks, the paid design itself is saved
        from acs_logging import LOG
        LOG.warn("design_correction_refused", cause=type(exc).__name__, error_code=str(getattr(exc, "code", ""))[:80])
    if ws.head != first.parent_id:
        ws.withdraw(ws.head)
    ws.restore(first)
    return revision, report, blocking


def _unread(revision, blocking, judgement):
    """``blocking`` without the findings ``judgement`` had settled: a correction may change
    the number such a finding tells, so it is put to the next reading, not counted against it."""
    known = {m.get("key") for m in judgement.get("misread") or []}
    settled = [issue for issue, _, f in _from_words(revision, blocking) if f["key"] and f["key"] in known]
    ids = {i["requirement_id"] for i in settled if i.get("requirement_id")}
    return [i for i in blocking if i.get("requirement_id") not in ids and not any(i is s for s in settled)]


def _missed_rooms(model, requirements, brief, blocking):
    """(template, room id) of the rooms that do not have the size stated for them; a room
    that has it keeps it, though another of its kind does not."""
    import acs_brief_check as BRIEF
    import acs_room_dimensions as RD
    missed = {i.get("requirement_id") for i in blocking if i.get("code") == "REQUIREMENT_MISMATCH"}
    return {(t, r.get("id")) for row, rooms in RD.size_targets(model, RD.size_rows(requirements, brief))
            if row.get("id") in missed for t, r in rooms if not BRIEF.keeps(BRIEF.clear_room_size(r, model), row)}


def unmet_draft(layout, unmet, brief, budget, requirements, rules, floor_program):
    """FB-41: a paid layout kept with the hard findings no repair cleared. Its openings are
    asked for while the budget covers them (whatever they leave stays drawn as it is, for
    the review to judge); the findings are recorded on the plan (meta.acs_layout_unmet,
    with the room rectangles they were measured on) so its review blocks it and names
    each one, and an assumption says so in plain Arabic."""
    from acs_residential_generation import detail, _detail_calls, unmet_stamp
    import acs_api_errors as API
    building = layout
    if budget["limit"] - budget["used"] >= _detail_calls(building):
        try:
            building = detail(building, brief, budget, None, requirements, plot=rules, program=floor_program,
                              keep_unresolved=True)
        except (PlanError, API.AcsApiError) as err:
            if err.code not in {"PLAN_DETAIL_INCOMPLETE", "ACS_PROVIDER_BUDGET_EXHAUSTED"}:
                raise
    return unmet_stamp(building, unmet)


def _reject_fresh_stair_authority(model):
    """A new provider proposal cannot impersonate trusted default authoring.

    Inspect reserved fields independently of object kind/name aliases. Ordinary
    authored geometry stays admissible; this guard never rewrites an object.
    Only the fresh described-project branch calls it.
    """
    def reject():
        raise PlanError("PROVIDER_AUTHORITY_FIELD", "نسب المقترح تفاصيل افتراضية إلى النظام دون مصدر موثوق؛ لم تُحفظ المحاولة.")
    meta = model.get("meta")
    if isinstance(meta, dict) and {"acs_stairs", "acs_context_details"}.intersection(meta):
        reject()
    levels = model.get("levels")
    for level in levels if isinstance(levels, list) else []:
        if isinstance(level, dict) and {"stair_source_template", "stair_template_instance"}.intersection(level):
            reject()
    floors = model.get("floors")
    for floor in floors.values() if isinstance(floors, dict) else []:
        rooms = floor.get("rooms") if isinstance(floor, dict) else None
        for room in rooms if isinstance(rooms, list) else []:
            objects = room.get("objects") if isinstance(room, dict) else None
            for obj in objects if isinstance(objects, list) else []:
                if isinstance(obj, dict) and {"stair_provenance", "context_detail_provenance"}.intersection(obj):
                    reject()


def check_resume_binding(prior, command):
    """Check before claiming a checkpoint, and again at execution."""
    original = prior.get("resume_command") if prior else None
    bound_keys = ("brief", "requirements", "option", "expected_head", "source_id", "source_mode", "source_read",
                  "plot", "program", "building_type")
    if not isinstance(original, dict) or any(canonical(original.get(k)) != canonical(command.get(k)) for k in bound_keys):
        raise PlanError("INVALID_RESUME", "تغيّر وصف المهمة أو مرجعها. ابدأ طلبًا جديدًا.")


def generate_and_save(store, project_id, actor_id, command, *, runner=None, on_progress=None):
    command = generation_command(command)
    expected = command.get("expected_head")
    before = workspace(store, project_id, actor_id)
    if before.head != expected:
        raise PlanError("STALE_REVISION", "تغيّرت النسخة. افتح آخر نسخة قبل التوليد.")
    ensure_history_capacity(before, tester_edits=False)
    if runner is None:
        from acs_generation_job import default_runner
        runner = default_runner()
    kwargs = {
        k: command[k] for k in ("brief", "requirements", "option", "max_provider_calls")
    }
    kwargs["requirements"] = stated_rows(command)
    if "plot" in command:
        kwargs["plot"] = command["plot"]
    if "program" in command:
        kwargs["program"] = command["program"]
    if "building_type" in command and not command.get("source_id"):
        kwargs["building_type"] = command["building_type"]   # a file is read as drawn; its type is checked at admission
    source_receipt = None
    target = "acs_workspace_service:generate_plan_candidate"
    if command.get("source_id") and command.get("reread") is not True and not command.get("resume_job_id"):
        # The same file read before for the same request: that reading, free (#12).
        import acs_plan_sources as PS
        prior = PS.prior_reading(store, project_id, actor_id, command, PS.read_options(command), "generate",
                                 PS.read_options)
        if prior is not None:
            try:
                return admit_prior_reading(store, project_id, actor_id, command, prior,
                                           note=PS.REUSED_READING + " · " + adoption_marker(command["job_id"]),
                                           source_receipt=PS.source_receipt(store, project_id, command))
            except PlanError as exc:
                if exc.code in REUSE_STOP_CODES:
                    raise
                # Not savable here (locks, roof preference): the owner's paid read goes ahead.
    if command.get("source_id"):
        from acs_plan_sources import read_inputs
        kwargs["plan_source"], source_receipt = read_inputs(store, project_id, command)
        target = "acs_plan_sources:candidate"
    else:
        # The library's nearest reference design, only while ACS_DESIGN_REFERENCES is
        # "1" (owner 2026-12-10, option «أ»); at "0" nothing is read and kwargs stay as they were.
        import acs_design_library as LIB
        if LIB.enabled() and LIB.may_suggest(command):
            found = LIB.pick(store, command["brief"], kwargs["requirements"], 1)
            if found:
                kwargs["reference"] = LIB.quick_block(found[0])
    if command.get("resume_job_id"):
        from acs_workspace_http import _read_job, _id
        prior = _read_job(store, project_id, _id(command["resume_job_id"]))
        check_resume_binding(prior, command)
        kwargs.update(resume=prior.get("checkpoint"), used_calls=prior.get("provider_calls",0))
        if kwargs["used_calls"] >= command["max_provider_calls"]:
            raise PlanError("ACS_PROVIDER_BUDGET_EXHAUSTED", geometry_failure_message("ACS_PROVIDER_BUDGET_EXHAUSTED"))
    controls = {"on_progress":on_progress} if on_progress else {}
    from acs_generation_job import WORKSPACE_JOB_TIMEOUT_S
    controls["timeout_s"] = WORKSPACE_JOB_TIMEOUT_S
    result = runner.run(target, kwargs, request_id=command["job_id"], job_id=command["job_id"], **controls)
    store.patience_s = PATIENCE_S     # paid for: from here the store is waited for
    if not isinstance(result, dict) or not isinstance(result.get("building"), dict):
        raise PlanError("INVALID_PLAN", "لم يعد المزود بمخطط صالح.")
    from acs_plan_bridge import _reject_provider_authority_changes
    _reject_provider_authority_changes({}, result["building"])
    unmet = (result["building"].get("meta") or {}).get("acs_layout_unmet") \
        if isinstance(result["building"].get("meta"), dict) else None
    if on_progress and isinstance(unmet, dict) and isinstance(unmet.get("findings"), list):
        # FB-41: the job's receipt and log keep what the draft did not clear.
        on_progress({"unmet": unmet["findings"]})
    if command.get("source_id"):
        from acs_self_heal import reset
        reset(result["building"])       # FB-35: a reading of his file brings no record of repairs
    proposal = json.loads(canonical(result["building"]))
    # FB-15: a quick generation is reviewed in full before it is saved, given the free
    # repairs while it blocks, and ends «needs repair» when it still does. FB-35: a plan
    # read from the owner's file is his drawing: the same free repairs are proposed to him
    # (each a row of the record, applied only on his yes), and it is saved as read, as its
    # draft with its review; it never ends «needs repair».
    gate = {}
    try:
        # Re-read after provider work, then append with compare-and-swap. Existing
        # locks apply to every new option, and an approved baseline remains unchanged.
        ws = workspace(store, project_id, actor_id)
        if ws.head != expected:
            raise GeneratedVersionConflict(proposal, ws.head)
        revision_id = _admit_generated(store, project_id, actor_id, command, result["building"], ws,
                                       source_receipt=source_receipt, on_progress=on_progress,
                                       note=_generated_note(command) + " · " + adoption_marker(command["job_id"]), gate=gate)
    except PlanError as exc:
        if exc.code not in NOT_SAVED:
            raise
        # The head moved between the re-read and the compare-and-swap append.
        raise GeneratedVersionConflict(proposal, None) from None
    if gate.get("blocking") and not gate.get("decisions_only") and not command.get("source_id"):
        raise PlanNeedsRepair(revision_id, gate["blocking"], gate.get("total"))
    return revision_id


def spatial_admission(command, read_from_file=False):
    """How a building ACS drew enters the spatial review (acs_spatial_review), whether the project
    has a version already or not: "repair", drawn from the description, so its loose furniture, doors
    and outdoor paths are put right first; "mark", a resumed design or one drawn from an earlier
    version keeps its own layout. None: drawn from the owner's file, which is told, not stopped."""
    if read_from_file or any(command.get(k) for k in ("source_id", "source_mode", "plan_source", "plan_sources")):
        return None
    kept = any(command.get(k) for k in ("resume_job_id", "reference_revision_id", "revision_id", "reread"))
    return "mark" if kept else "repair"


def _spatially_reviewed(building, brief, head, *, repair):
    import acs_spatial_review as SPATIAL
    if not repair:
        return SPATIAL.mark(building, brief)
    ready = SPATIAL.start(building, brief)
    if head is None:
        return ready
    # What the owner locked, a room and what encloses it or one piece in it, stays as the design drew it.
    from acs_plan_review import lock_contents
    from acs_plan_semantic_locks import verify_lock_manifest
    rooms = head.locked_rooms
    touched = bool(rooms) and lock_contents(ready, rooms) != lock_contents(building, rooms)
    pieces = getattr(head, "semantic_lock_manifest", None)
    if pieces and not touched:
        try:
            verify_lock_manifest(head.model, ready, pieces)
        except PlanError:
            touched = True
    return SPATIAL.mark(building, brief) if touched else ready


def _admit_generated(store, project_id, actor_id, command, building, ws, *, source_receipt, on_progress, note,
                     fresh_defaults=True, unchanged=None, gate=None, correct=None, judge=None, require_brief_review=False,
                     spatial=None):
    """Admit one provider building on top of ``ws.head`` and append it (no provider call).

    ``fresh_defaults=False`` keeps an authored building's own stairs and context
    (the ACS Designer draws and checks its cores itself); the roof rules apply.
    ``unchanged(revision)`` true for the admitted revision: nothing is saved and
    None is returned (a re-import that would repeat the head).

    ``gate`` (a dict, FB-15): the revision is reviewed in full and given the free
    repairs before it is saved (review_gate); ``gate["blocking"]`` receives what still
    stops its approval, in plain Arabic (empty: nothing). ``judge``: the AI's own reading of
    the description against the design (judge_gate). ``correct``: one paid correction of what
    then still blocks or is missing (correction_gate). ``spatial``: how an authored building
    enters the spatial review (spatial_admission)."""
    expected = ws.head
    result = {"building": building}
    # The parent re-derives the plot rules from the validated command: the
    # stamped block never comes from the worker or the provider.
    import acs_plot_rules as P
    rules = plot_rules(command)
    P.stamp(result["building"], rules)
    if rules is not None and rules["parking"]["placement"] == "pilotis":
        # The flats stand on columns over the parking (A-6): concept columns, stated.
        result["building"] = P.with_pilotis_columns(result["building"])
    import acs_brief_reader as BRIEF
    BRIEF.stamp(result["building"], command.get("program"))
    # The last check of every admission (FB-01, B1): a plan whose own type is closed
    # during the trial is not saved, whatever its path (a plan read from the owner's
    # file, a design, a quick result, a re-import) and whatever the brief said.
    import acs_type_scopes as TS
    TS.refuse_closed_plan(result["building"], command.get("brief") or "", command.get("building_type"),
                          read_from_file=bool(source_receipt or "source_id" in command))
    if source_receipt:
        result["building"].setdefault("meta", {})["acs_plan_source"] = source_receipt
    # A pool or garden drawn as a room or a room object (quick generation, a plan
    # read from a file, an ACS Designer import) moves to the site and is
    # disclosed, before stairs and the default roof are added (acs_site_admission).
    from acs_site_admission import lift_outdoor
    result["building"] = lift_outdoor(result["building"])
    if on_progress:
        on_progress({"phase":"REVIEW"})
    # The deterministic stair default belongs only to a new described project.
    # Imports, resumed work and every existing revision keep their authored
    # objects and lock context. This runs after stale-head detection and before
    # canonical proposal/approval; it makes no provider request.
    fresh_describe = (fresh_defaults and expected is None and command.get("expected_head") is None
                     and "source_id" not in command and "resume_job_id" not in command)
    if fresh_describe:
        from acs_stairs import with_default_stairs
        _reject_fresh_stair_authority(result["building"])
        result["building"], _, stair_reason = with_default_stairs(result["building"])
        if stair_reason == "STAIR_RESOURCE_LIMIT":
            raise PlanError(stair_reason, geometry_failure_message(stair_reason))
    # Every generated building receives the same disclosed default roof: a flat
    # deck with a parapet, canonical model data recorded in meta.acs_roof as a
    # system default. It is added after the provider reply, so the provider never
    # authors it and it costs no provider call.
    #   - current head already has the automatic roof -> rebuild it over the new option;
    #   - current head has locked rooms and no roof    -> leave the option as it is,
    #     because room locks freeze levels/meta and a new level would be rejected;
    #   - otherwise (first generation, or an unlocked project) -> add the default.
    import acs_roof
    _head = ws.get(expected) if expected else None
    _head_model = _head.model if _head is not None else None
    if _head_model is not None and acs_roof._auto_roof_levels(_head_model):
        result["building"] = acs_roof.carry_auto_roof(_head_model, result["building"])
    elif _head_model is not None and acs_roof.roof_removed_by_user(_head_model):
        # A provider proposal cannot override the owner's persisted preference.
        # Reject the conflict before proposing/saving; stripping arbitrary roof
        # geometry here could silently remove authored elements or references.
        if acs_roof.has_roof_level(result["building"]):
            raise PlanError("ROOF_PREFERENCE_CONFLICT",
                            geometry_failure_message("ROOF_PREFERENCE_CONFLICT"))
        result["building"] = acs_roof.mark_roof_removed(result["building"])
    elif _head is not None and _head.locked_rooms and not acs_roof.has_roof_level(_head_model):
        pass
    else:
        result["building"], _, _ = acs_roof.with_default_roof(result["building"])
    if fresh_describe:
        from acs_context_details import with_context_details
        result["building"], _, detail_reason = with_context_details(result["building"])
        if detail_reason in {"CONTEXT_DETAILS_RESOURCE_LIMIT", "CONTEXT_DETAILS_PROVENANCE_INVALID"}:
            raise PlanError(detail_reason, geometry_failure_message(detail_reason))
    requirements = stated_rows(command)
    if command.get("program") is not None:
        # Owner 2026-12-01: a stated clear size the quick plan does not keep is his
        # stated row with the plan's size as «مقاس مقترح»; approval waits for him.
        from acs_floor_program import size_proposals
        try:
            requirements = requirements + size_proposals(result["building"], command["program"], requirements)
        except (KeyError, TypeError, ValueError, IndexError):
            pass    # a plan the review cannot measure: its program check says so, nothing is proposed
    elif any(isinstance(r, dict) and r.get("metric") == SIZE_METRIC for r in requirements):
        # The same for a size the brief states (A-1): the owner's row, the plan's size proposed on it.
        import acs_room_dimensions as RD
        try:
            requirements = RD.generated_proposals(result["building"], requirements, command["brief"])
        except (KeyError, TypeError, ValueError, IndexError):
            pass    # a plan the review cannot measure: its check says so, nothing is proposed
    if not command.get("source_id"):
        # Room shapes stage 4 (owner 2026-12-12): a curved or angled wall, a cut corner
        # or a bay window the brief asks for is drawn on an outside wall of its room
        # where it fits, its sizes said as ACS's assumption; the review says it when
        # it does not fit (acs_shape_apply). A plan read from a file keeps its own walls.
        from acs_shape_apply import apply_shapes
        result["building"], _ = apply_shapes(result["building"], requirements, command["brief"],
                                             locked=_head.locked_rooms if _head is not None else ())
    if fresh_defaults:
        spatial = spatial_admission(command, read_from_file=bool(source_receipt))
    if spatial:
        result["building"] = _spatially_reviewed(result["building"], command["brief"], _head, repair=spatial == "repair")
    unmet = result["building"].get("meta", {}).get("acs_layout_unmet") if isinstance(result["building"].get("meta"), dict) else None
    if isinstance(unmet, dict) and not command.get("source_id"):
        # FB-41: the kept layout's findings stand on the rooms as saved (the default roof,
        # the stairs and the shapes above are ACS's own, not an edit of the layout).
        from acs_plan_review import layout_digest
        unmet["layout"] = layout_digest(result["building"])
    proposed = lambda model: ws.propose(model, brief=command["brief"], requirements=requirements,
                                        expected_head=expected, note=note)
    if correct is not None:
        # The correction he paid for is a drawing of the service's as well: its slips are closed
        # before it is weighed, or a wall 2 mm off would lose him all of it.
        answered = correct

        def correct(model, findings):
            answer = answered(model, findings)
            return answer and _on_line(answer, _head.locked_rooms if _head is not None else ())
    revision = proposed(result["building"])
    stops = _geometry_stops(revision.model)
    if stops and not command.get("source_id") and not source_receipt:   # his own drawing is not changed
        revision, stops, correct = _put_right(ws, revision, stops, proposed, correct,
                                              _head.locked_rooms if _head is not None else ())
    if stops:
        # First blocking category in the canonical validator's deterministic order.
        reason = stops[0].get("code")
        code = "PLAN_GEOMETRY_" + reason if reason in GEOMETRY_MESSAGES else "INVALID_GEOMETRY"
        raise PlanError(code, geometry_failure_message(code))
    _view_result(ws, "generate", revision.id)  # stage-aware 2D projection admission before write
    if unchanged is not None and unchanged(revision):
        return None
    if gate is not None:
        revision, report, blocking = review_gate(
            ws, revision, requirements, command["brief"], note,
            locked=_head.locked_rooms if _head is not None else (), repair=True,
            hold=bool(command.get("source_id")))      # FB-35: his drawing changes only on his yes
        import acs_brief_judge as JUDGE
        judged = None
        if judge is not None:
            first = revision
            try:
                revision, report, blocking, judged = judge_gate(ws, revision, report, blocking, requirements,
                                                                command["brief"], note, judge)
            except Exception as exc:            # the design itself is sound: it is saved as it is
                from acs_logging import LOG
                LOG.warn("design_judgement_refused", cause=type(exc).__name__, error_code=str(getattr(exc, "code", ""))[:80])
                if ws.head != first.id:
                    if ws.head != first.parent_id:
                        ws.withdraw(ws.head)
                    ws.restore(first)
        if correct is not None and (blocking or JUDGE.missing(judged)):
            revision, report, blocking = correction_gate(
                ws, revision, report, blocking, requirements, command["brief"], note, correct,
                locked=_head.locked_rooms if _head is not None else (), judge=judge)
        if require_brief_review:
            # Seal the measured final version, never a proposal that a repair moved.
            first = revision
            try:
                checked = JUDGE.require_match(first.model, command["brief"], requirements,
                                              managed=require_brief_review == "managed")
                revision, report, blocking = _judged(
                    ws, first, blocking, checked, requirements, command["brief"], note)
            except Exception as exc:
                # A local comparison failure cannot discard a sound drawing, grant
                # sign-off, or trigger a second paid design. Persistence still fails
                # normally if it cannot store a reviewable draft.
                import acs_designer_workspace as DW
                from acs_logging import LOG
                LOG.warn("design_match_deferred", cause=type(exc).__name__)
                if ws.head != first.parent_id:
                    ws.withdraw(ws.head)
                draft = first.model
                meta = draft.setdefault("meta", {})
                meta[JUDGE.KEY] = {"v": 2, "demands": [], "layout": "", "match": {"pending": True}}
                if not DW.grader_state(draft):
                    meta[DW.GRADER_KEY] = DW.grader_verdict("brief_review")
                revision = ws.propose(draft, brief=command["brief"], requirements=requirements,
                                      expected_head=first.parent_id, note=note)
                report = ws.review(revision.id)
                blocking = blocking_issues(revision.model, report)
        every = blocking_list(revision, report, every=True) if blocking else []
        gate["blocking"], gate["total"] = blocking_card(every)
        # Only the owner's decisions left (a proposed size he accepts in the review, a room
        # he may accept as it is, a question with two free answers, a difference from what was
        # read in his sentences): the version is saved for his word, as the clear-size rule
        # asks; it is not a plan that needs repair.
        gate["decisions_only"] = only_decisions(every)
        gate["codes"] = sorted({str(i.get("code")) for i in blocking})
        if unchanged is not None and unchanged(revision):
            return None     # FB-35: repaired, it repeats the head (a re-import of the same design)
    if on_progress:
        on_progress({"phase":"SAVING"})
    store.save_revision(project_id, actor_id=actor_id, revision=revision, expected_head=expected)
    return revision.id


# An ambiguous write may have committed. Do not turn a lost receipt,
# inaccessible project or refused write into a second paid read.
REUSE_STOP_CODES = frozenset({
    "STALE_REVISION", "TRIAL_TYPE_CLOSED", "STORE_UNAVAILABLE", "PROJECT_ACCESS_DENIED",
    "PROJECT_NOT_FOUND", "STORE_INPUT_LIMIT", "REVISION_EXISTS", "STORED_REVISION_TAMPERED",
})


def admit_prior_reading(store, project_id, actor_id, command, prior, *, note, requirements=None,
                        source_receipt=None):
    """Save an earlier reading of the same file (acs_plan_sources.prior_reading)
    as a new revision of this project: no provider call (review 2026-12-01 #12).

    The earlier revision's model is taken as it was saved and checked again like
    any revision on this project's head; its plan receipt names this project's
    own sources. The reading is said first in the assumptions. Returns the new
    revision id; raises PlanError when it cannot be saved here."""
    import acs_plan_sources as PS
    ws = workspace(store, project_id, actor_id)
    expected = command.get("expected_head")
    if ws.head != expected:
        raise PlanError("STALE_REVISION", "تغيّرت النسخة. افتح آخر نسخة قبل القراءة.")
    earlier = ws if prior.get("same_project") else workspace(store, prior["project_id"], actor_id)
    building = json.loads(canonical(earlier.get(prior["revision_id"]).model))
    meta = building.setdefault("meta", {})
    if not isinstance(meta, dict):
        raise PlanError("INVALID_PLAN", "النموذج السابق غير صالح للنقل.")
    meta.pop("acs_plan_source", None)
    if source_receipt:
        meta["acs_plan_source"] = source_receipt
    notes = meta.get("assumptions") if isinstance(meta.get("assumptions"), list) else []
    meta["assumptions"] = [PS.reused_note(prior)] + [n for n in notes if not str(n).startswith(PS.REUSED_READING)]
    # An earlier reading of a plan of a type closed during the trial (FB-01) is not
    # saved; the callers stop on this code, so no paid reading follows.
    import acs_type_scopes as TS
    TS.refuse_closed_plan(building, command.get("brief") or "", command.get("building_type"))
    if callable(requirements):
        requirements = requirements(building)
    requirements = command["requirements"] if requirements is None else requirements
    from acs_self_heal import reset
    from acs_core_align import name_cores
    reset(building)      # FB-35: this version's record says what was repaired when it was made
    name_cores(building)      # a reading saved before a stair was read by its name, as a new reading is (acs_plan_sources)
    revision = ws.propose(building, brief=command["brief"], requirements=requirements,
                          expected_head=expected, note=note)
    _view_result(ws, "generate", revision.id)
    # FB-35: the same free repairs and review as every other path, proposed only: the
    # reading is the owner's drawing, saved as read (as its draft with its review while
    # it blocks); each repair is applied on his yes (accept_repair).
    revision, _, _ = review_gate(ws, revision, requirements, command["brief"], note,
                                 locked=ws.get(expected).locked_rooms if expected else (), repair=True,
                                 hold=True)
    store.save_revision(project_id, actor_id=actor_id, revision=revision, expected_head=expected)
    return revision.id


def _admit_kept_edit(store, project_id, actor_id, row, building, ws, said):
    """A written edit's kept result saved on ``ws.head`` with the admission, the free repairs and
    the review an edit always gets. No provider request."""
    from acs_plan_commands import admit_plan_chat_candidate
    expected = ws.head
    notes = json.loads(canonical(row["resume_command"].get("notes") or [{"text": said}]))
    notes[-1]["text"] += "\n" + said + " · " + adoption_marker(row["id"])
    _chat_gate(ws, expected, admit_plan_chat_candidate(
        ws, {"action": "chat_edit", "expected_head": expected, "notes": notes},
        actor_id=actor_id, candidate=json.loads(canonical(building))))
    store.save_revision(project_id, actor_id=actor_id, revision=ws.get(ws.head), expected_head=expected)
    return ws.head


def _generated_note(command):
    return "مقروء من ملفك" if command.get("source_id") else "البديل " + command["option"]


def adopt_generated_version(store, project_id, actor_id, row, expected_head):
    """Owner's explicit choice: append a kept result (a quick generation's or a written edit's)
    on top of the current head.

    No provider request and no quota: the version was paid for by its job. The
    current head (for example the owner's manual edit) stays in history and can
    be restored. Every canonical gate runs again against the current head
    (provider-authority fields, roof preference, room locks, geometry and 2D
    projection admission). Retrying the same choice returns the same revision.
    """
    kept = generated_version(row)
    original = row.get("resume_command") if isinstance(row.get("resume_command"), dict) else None
    if kept is None or original is None or original.get("action") not in ("generate", "chat_edit"):
        raise PlanError("GENERATED_VERSION_NOT_FOUND", "لا توجد نتيجة محفوظة لهذا الطلب.")
    ws = workspace(store, project_id, actor_id)
    saved = saved_by(ws, row["id"])
    if saved:
        return saved
    if ws.head != expected_head:
        raise PlanError("STALE_REVISION", "تغيّرت النسخة الحالية. افتح آخر نسخة ثم اختر من جديد.")
    newer = ws.head != row.get("expected_head")         # else only its save was late
    if original["action"] == "chat_edit":
        return _admit_kept_edit(store, project_id, actor_id, row, kept["building"], ws,
                                "اعتماد نتيجة التعديل المكتوب بعد نسخة أحدث" if newer else "نتيجة التعديل المكتوب")
    command = generation_command(dict(original, expected_head=expected_head), kept=True)
    from acs_plan_bridge import _reject_provider_authority_changes
    building = json.loads(canonical(kept["building"]))
    _reject_provider_authority_changes({}, building)
    source_receipt = None
    if command.get("source_id"):
        from acs_plan_sources import source_receipt as receipt
        source_receipt = receipt(store, project_id, command)
    return _admit_generated(store, project_id, actor_id, command, building, ws, source_receipt=source_receipt,
                            on_progress=None,
                            note=("اعتماد النسخة المولّدة (%s) بعد تعديل أحدث" if newer else "%s") % _generated_note(command)
                            + " · " + adoption_marker(row["id"]))


def adopt_proposed_size(store, project_id, actor_id, row, expected_head):
    """Owner's explicit choice: save a kept «مقاس مقترح» as a new draft revision.

    No provider request: the edit was paid for by its job. It is admitted exactly
    as the edit would have been (the same chat admission: provider-authority fields,
    roof, plot rules, locks, geometry), against the head the job started from,
    which must still be the current head. Retrying the same choice returns the
    same revision."""
    kept = proposal_of(row)
    original = row.get("resume_command") if isinstance(row.get("resume_command"), dict) else None
    if kept is None or original is None or original.get("action") != "chat_edit":
        raise PlanError("PROPOSAL_NOT_FOUND", "لا يوجد مقاس مقترح محفوظ لهذا الطلب.")
    ws = workspace(store, project_id, actor_id)
    saved = saved_by(ws, row["id"])
    if saved:
        return saved
    if expected_head is None or ws.head != expected_head or row.get("expected_head") != expected_head:
        raise PlanError("STALE_REVISION", "تغيّرت النسخة منذ اقتُرح هذا المقاس. افتح آخر نسخة واطلب التعديل من جديد.")
    return _admit_kept_edit(store, project_id, actor_id, row, kept["building"], ws, "مقاس مقترح وافق عليه المالك")


def add_boundary(store, project_id, actor_id, command):
    """Append a measured perimeter to an open plot. The client supplies
    openings only. Keep existing gates, the source file and all prior versions."""
    import acs_site_features as site_tools
    command = checked_command(command, {"expected_head", "height", "gates", "confirmed"})
    ws = workspace(store, project_id, actor_id)
    expected = command.get("expected_head")
    if not expected or ws.head != expected:
        raise PlanError("STALE_REVISION", "افتح آخر نسخة قبل إضافة السور.")
    before = ws.get(expected)
    model = before.model
    site = model.get("site")
    size = site_tools.plot_size(site)
    if not size or min(size) <= .4 or model.get("meta", {}).get("acs_plan_source"):
        raise PlanError("INVALID_GEOMETRY", "يلزم تصميم بأبعاد أرض واضحة. المخططات المنقولة تبقى كما رُفعت.")
    if site.get("boundary_wall") is True or (site.get("boundary_wall") is not False and site.get("boundary_wall_h")):
        raise PlanError("INVALID_GEOMETRY", "تتضمن النسخة سورًا بالفعل.")
    height, gates = command.get("height"), command.get("gates")
    def number(n):
        return type(n) in (int, float) and math.isfinite(n) and 0 < n <= 100000
    if (command.get("confirmed") is not True or not number(height) or height > 6
            or not isinstance(gates, list) or len(gates) > 16):
        raise PlanError("INVALID_PLAN_COMMAND", "راجع ارتفاع السور بالمتر وفتحات البوابات وأكّد إنشاء المسودة.")
    features = site.setdefault("features", [])
    if not isinstance(features, list):
        raise PlanError("INVALID_GEOMETRY", "تعذّرت قراءة عناصر الموقع.")
    w, d = size
    names = {"person": "بوابة مشاة", "vehicle": "بوابة سيارات", "service": "بوابة خدمة"}
    existing = {str(f.get("id")) for f in features if isinstance(f, dict)}
    for i, gate in enumerate(gates):
        if (not isinstance(gate, dict) or set(gate) != {"edge", "start", "width", "use"}
                or gate["edge"] not in ("N", "E", "S", "W") or gate["use"] not in tuple(names)
                or not number(gate["start"]) or not number(gate["width"])):
            raise PlanError("INVALID_GEOMETRY", "حدّد الضلع وبداية كل فتحة وعرضها بالمتر.")
        side, a, width = gate["edge"], gate["start"], gate["width"]
        rect = ([a, 0 if side == "N" else d-.2, width, .2] if side in ("N", "S")
                else [0 if side == "W" else w-.2, a, .2, width])
        key = "perimeter_gate_" + str(i+1)
        while key in existing:
            key += "_"
        features.append(dict(kind="gate", id=key, name=names[gate["use"]], edge=side,
                             span=[a, a+width], rect=rect))
    site.update(boundary_wall=True, boundary_wall_h=height)
    issues = site_tools.access_findings(site, "", model=model)
    for issue in issues:
        if issue["severity"] == "error":
            raise PlanError("INVALID_GEOMETRY", issue["message"])
    layout = site_tools.access_layout(site)
    if not layout.get("walls") or not layout.get("gates"):
        raise PlanError("INVALID_GEOMETRY", "لا يمكن حفظ سور مغلق دون فتحة واضحة على الحد.")
    fronts = set(site_tools.street_sides(site))
    for f in features:
        if not isinstance(f, dict) or f.get("kind") not in ("path","walkway","driveway","footpath","truck_court","apron"):
            continue
        rect = site_tools._rect(f.get("rect"))
        if not rect:
            continue
        if f["kind"] in ("truck_court", "apron"):
            # A wide court may have several narrower entries. At least one
            # non-pedestrian opening must reach it on a recorded street.
            x, z, dx, dz = rect
            sides = {e: (a, a+length) for e, gap, a, length in (
                ("N", z, x, dx), ("S", d-z-dz, x, dx), ("E", w-x-dx, z, dz), ("W", x, z, dz))
                if e in fronts and abs(gap) <= site_tools.BOUNDARY_T_M + 1e-6}
            if sides and not any(g["use"] != "pedestrian" and g["edge"] in sides
                                 and sides[g["edge"]][0] < g["x"] < sides[g["edge"]][1]
                                 for g in layout["gates"]):
                raise PlanError("INVALID_GEOMETRY", "السور يغلق ساحة المركبات. أضف فتحة للمركبات أو الخدمة على الشارع بمحاذاة الساحة.")
            continue
        # Only the end of an approach directed at the boundary, not a
        # sidewalk parallel to it. The width of that end must remain clear.
        for wall in layout["walls"]:
            end = rect[3] >= rect[2] if wall["edge"] in ("N", "S") else rect[2] >= rect[3]
            if end and site_tools._overlap(rect, wall["rect"]):
                raise PlanError("INVALID_GEOMETRY", "السور يغلق ممرًا عند حدود الأرض. حدّد فتحة بعرض الممر.")
    for record in site_tools.site_features(site):
        rect = record.get("rect")
        if record["kind"] in ("pool", "deck") and rect and any(
                site_tools._overlap(rect, wall["rect"]) for wall in layout["walls"]):
            raise PlanError("INVALID_GEOMETRY", "يتداخل السور مع المسبح أو منصته. راجع موضعهما أولًا.")
    note = "إضافة سور بارتفاع %g م وعدد فتحات %d" % (height, len(layout["gates"]))
    revision = ws.propose(model, brief=before.brief, requirements=json.loads(before.requirements_json),
                          expected_head=expected, note=note)
    result = _view_result(ws, "add_boundary", revision.id, reference_revision_id=expected)
    store.save_revision(project_id, actor_id=actor_id, revision=revision, expected_head=expected)
    return result


def set_roof(store, project_id, actor_id, command):
    """Remove or restore the automatic default roof as a new draft revision.

    No provider call. A user-authored roof is never removed here. Room locks
    freeze the level list, so the change is refused with an explanation while
    any room is locked.
    """
    command = checked_command(command, {"expected_head", "enabled"})
    ws = workspace(store, project_id, actor_id)
    expected = command.get("expected_head")
    if not expected or ws.head != expected:
        raise PlanError("STALE_REVISION", "افتح آخر نسخة قبل التعديل.")
    if type(command.get("enabled")) is not bool:
        raise PlanError("INVALID_PLAN_COMMAND", "حدّد إضافة السطح أو إزالته.")
    import acs_roof
    before = ws.get(expected)
    try:
        if command["enabled"]:
            candidate = acs_roof.restore_default_roof(before.model)
            note = "إضافة السطح الافتراضي"
        else:
            candidate = acs_roof.remove_auto_roof(before.model)
            note = "إزالة السطح الافتراضي"
    except ValueError as exc:
        messages = {"ROOF_LEVEL_EXISTS": "هذه النسخة فيها سطح بالفعل.",
                    "ROOF_NOT_AUTOMATIC": "لا يوجد سطح تلقائي لإزالته. السطح الذي أضفته بنفسك يُعدَّل كأي دور."}
        raise PlanError("INVALID_GEOMETRY", messages.get(str(exc), "تعذّرت إضافة السطح لهذه النسخة."))
    try:
        revision = ws.propose(candidate, brief=before.brief, requirements=json.loads(before.requirements_json),
                              expected_head=expected, note=note)
    except PlanError as exc:
        if exc.code == "LOCK_CONTEXT_CHANGED":
            raise PlanError("LOCK_CONTEXT_CHANGED", "فكّ أقفال الفراغات أولًا: إضافة السطح أو إزالته يغيّر أدوار المبنى.")
        raise
    result = _view_result(ws, "set_roof", revision.id, reference_revision_id=expected)
    store.save_revision(project_id, actor_id=actor_id, revision=revision, expected_head=expected)
    return result


def complete_note(counts) -> str:
    """The version note of «إكمال قيم المجسّم»: what this completion did, from its
    counts (live QA 2026-11-30, A4-3: «…وإزالة العناصر الناقصة» was said when
    nothing was removed)."""
    done = []
    if any((counts.get("filled") or {}).values()):
        done.append("بالقيم الافتراضية المعلنة")
    if counts.get("placed"):
        done.append("ووضع العناصر في مواضعها المرسومة" if done else "بوضع العناصر في مواضعها المرسومة")
    if counts.get("walled"):
        done.append("وإحاطة الفراغات المغلقة بجدرانها" if done else "بإحاطة الفراغات المغلقة بجدرانها")
    if any((counts.get("removed") or {}).values()):
        done.append("وإزالة العناصر الناقصة" if done else "بإزالة العناصر الناقصة")
    return " ".join(["إكمال قيم المجسّم"] + done)


def complete_openings(store, project_id, actor_id, command):
    """Complete the values the approved 3D needs, as a new draft revision
    («إكمال قيم المجسّم»; the action keeps its first name for compatibility).

    Owner 2026-11-29: designer versions saved before door defaults existed had
    doors without a material; live QA the same day found a warehouse steps
    object with only kind and name and clinic furniture without name or
    material. Their approved 3D was refused (DOWNSTREAM_GEOMETRY_NOT_SPECIFIED)
    with no way out but asking for a new design. The import's own completion
    (acs_agent_designer.fill_3d_defaults) applies: missing door, window,
    furniture and element values take stated defaults, and an element without
    its position or size is removed. No provider call; the approved version stays
    as it is, and every default and removal is stated in the new version's
    assumptions for its approval.

    Live QA 2026-11-30: a designer warehouse saved before the import walled its
    enclosed rooms kept them open here too (toilets without walls, 31 doors and
    windows without a host wall in the IFC). The import's walling
    (acs_agent_designer.state_enclosed_walls) applies first, stated the same way."""
    command = checked_command(command, {"expected_head"})
    ws = workspace(store, project_id, actor_id)
    expected = command.get("expected_head")
    if not expected or ws.head != expected:
        raise PlanError("STALE_REVISION", "افتح آخر نسخة قبل التعديل.")
    import acs_agent_designer as D
    before = ws.get(expected)
    candidate = before.model
    lead = "لم تكن محدّدة في النسخة السابقة"
    walled = D.state_enclosed_walls(candidate, lead=lead)
    counts = D.fill_3d_defaults(candidate, lead=lead)
    counts["walled"] = len(walled)
    if not walled and not counts["placed"] and not any(counts["filled"].values()) \
            and not any(counts["removed"].values()):
        raise PlanError("INVALID_GEOMETRY", "قيم المجسّم في هذه النسخة مكتملة؛ لا شيء لإكماله.")
    try:
        revision = ws.propose(candidate, brief=before.brief, requirements=json.loads(before.requirements_json),
                              expected_head=expected, note=complete_note(counts))
    except PlanError as exc:
        if exc.code == "LOCK_CONTEXT_CHANGED":
            raise PlanError("LOCK_CONTEXT_CHANGED", "فكّ أقفال الفراغات أولًا: إكمال قيم المجسّم يغيّر الفراغات المقفلة.")
        raise
    result = _view_result(ws, "complete_openings", revision.id, reference_revision_id=expected)
    result["completed_3d"] = counts
    result["completed_openings"] = {"door": counts["filled"]["doors"], "window": counts["filled"]["windows"]}
    store.save_revision(project_id, actor_id=actor_id, revision=revision, expected_head=expected)
    return result


def close_voids_version(store, project_id, actor_id, command):
    """«حوّل الفراغات إلى مخازن» (launch test round 4, L4-1): a new version of the
    head with each rectangular interior void no room covers joined to a neighbour
    whose size the owner did not state, or made a store («مخزن المطبخ» beside a
    kitchen), or, when a window or door opens onto it, named «منور» open to the sky,
    as a new generation now does (acs_plan_voids). No provider call; no
    stated size and no locked room changes; the head and every stored version keep
    their geometry. The new version is reviewed like any other."""
    command = checked_command(command, {"expected_head"})
    ws = workspace(store, project_id, actor_id)
    expected = command.get("expected_head")
    if not expected or ws.head != expected:
        raise PlanError("STALE_REVISION", "افتح آخر نسخة قبل التعديل.")
    before = ws.get(expected)
    requirements = json.loads(before.requirements_json)
    from acs_plan_voids import close_voids
    candidate, notes = close_voids(before.model, requirements, before.brief, locked=before.locked_rooms,
                                   disclose=False)
    if not notes:
        raise PlanError("PLAN_VOIDS_NOT_CLOSED",
                        "لم يُغلَق أي فراغ: لا يوجد في هذه النسخة فراغ داخلي مستطيل يمكن ضمّه أو جعله مخزنًا "
                        "أو تسميته «منورًا» دون تغيير مقاس غرفة ذكرتَه أو غرفة مقفلة. عدّل الغرفة المجاورة له "
                        "بالضغط عليها في المخطط.")
    candidate = carry_roof_for_admission(before.model, candidate)
    import acs_self_heal as SH      # FB-35: the owner's repair, one record row per change
    candidate = SH.record("void", before.model, SH.reset(candidate))
    try:
        revision = ws.propose(candidate, brief=before.brief, requirements=requirements, expected_head=expected,
                              note=("تحويل الفراغات إلى مخازن: " + " ".join(notes))[:1000])
    except PlanError as exc:
        if exc.code in ("LOCK_CONTEXT_CHANGED", "LOCK_VIOLATION"):
            raise PlanError("LOCK_CONTEXT_CHANGED", "فكّ أقفال الفراغات أولًا: تحويل الفراغات يغيّر دورًا فيه فراغ مقفل.")
        raise
    result = _view_result(ws, "close_voids", revision.id, reference_revision_id=expected)
    result["edit_notes"] = notes
    warnings = added_findings(ws.review(expected), ws.review(revision.id))
    if warnings:
        result["edit_warnings"] = warnings
    store.save_revision(project_id, actor_id=actor_id, revision=revision, expected_head=expected)
    return result


def ensuite_version(store, project_id, actor_id, command):
    """«اجعل للغرفة حمامًا خاصًّا» (owner, 2026-12-08): a new version of the head in
    which a bedroom with no private bathroom gets the bathroom it faces across the
    end of a corridor as its own, as a new generation now does (acs_ensuite_repair).
    No provider call; no stated size and no locked room changes; the head and every
    stored version keep their geometry. The new version is reviewed like any other."""
    command = checked_command(command, {"expected_head"})
    ws = workspace(store, project_id, actor_id)
    expected = command.get("expected_head")
    if not expected or ws.head != expected:
        raise PlanError("STALE_REVISION", "افتح آخر نسخة قبل التعديل.")
    before = ws.get(expected)
    requirements = json.loads(before.requirements_json)
    from acs_ensuite_repair import pull_ensuite
    candidate, notes = pull_ensuite(before.model, requirements, before.brief, locked=before.locked_rooms,
                                    disclose=False)
    if not notes:
        raise PlanError("PLAN_ENSUITE_NOT_FOUND",
                        "لم يتغير شيء: لا يوجد في هذه النسخة حمام يقابل غرفة نوم عبر نهاية ممر يمكن جعله خاصًّا "
                        "بها دون تغيير مقاس ذكرته أو غرفة مقفلة أو إضافة ملاحظة جديدة. اكتب طلبك في المحادثة، "
                        "مثل: «اجعل باب حمام الغرفة الرئيسية من داخل الغرفة».")
    candidate = carry_roof_for_admission(before.model, candidate)
    import acs_self_heal as SH      # FB-35: the owner's repair, one record row per change
    candidate = SH.record("ensuite", before.model, SH.reset(candidate))
    try:
        revision = ws.propose(candidate, brief=before.brief, requirements=requirements, expected_head=expected,
                              note=("حمام خاص للغرفة: " + " ".join(notes))[:1000])
    except PlanError as exc:
        if exc.code in ("LOCK_CONTEXT_CHANGED", "LOCK_VIOLATION"):
            raise PlanError("LOCK_CONTEXT_CHANGED", "فكّ أقفال الفراغات أولًا: هذا التعديل يغيّر دورًا فيه فراغ مقفل.")
        raise
    result = _view_result(ws, "ensuite_version", revision.id, reference_revision_id=expected)
    result["edit_notes"] = notes
    warnings = added_findings(ws.review(expected), ws.review(revision.id))
    if warnings:
        result["edit_warnings"] = warnings
    store.save_revision(project_id, actor_id=actor_id, revision=revision, expected_head=expected)
    return result


def stair_door_version(store, project_id, actor_id, command):
    """«انقل باب الدرج إلى البسطة» (FE-1, 2026-12-08): a new version of the head in
    which each stair door that opens onto the flights ACS draws slides along its own
    wall onto the floor landing, with the door of the room across, as a new
    generation's free step does (acs_residential_generation.land_stair_doors). A move
    is kept only when the review has nothing new. No provider call; no room changes
    size and no locked room changes; the head and every stored version keep their
    geometry. The new version is reviewed like any other."""
    command = checked_command(command, {"expected_head"})
    ws = workspace(store, project_id, actor_id)
    expected = command.get("expected_head")
    if not expected or ws.head != expected:
        raise PlanError("STALE_REVISION", "افتح آخر نسخة قبل التعديل.")
    before = ws.get(expected)
    requirements = json.loads(before.requirements_json)
    from acs_residential_generation import land_stair_doors
    candidate, notes = land_stair_doors(before.model, requirements, before.brief, locked=before.locked_rooms,
                                        disclose=False)
    if not notes:
        raise PlanError("PLAN_STAIR_DOOR_NOT_MOVED",
                        "لم يتغير شيء: لا يوجد في هذه النسخة باب درج يمكن نقله على جداره نفسه إلى بسطة الدور "
                        "دون تغيير غرفة مقفلة أو إضافة ملاحظة جديدة؛ قد يكون الجدار المشترك أقصر من أن يتسع "
                        "للباب، أو تكون بسطة الدور نفسها أقصر من حدها. اكتب طلبك في المحادثة، مثل: "
                        "«انقل باب الدرج إلى جهة بسطة الدور» أو «وسّع غرفة الدرج».")
    candidate = carry_roof_for_admission(before.model, candidate)
    import acs_self_heal as SH      # FB-35: the owner's repair, one record row per change
    candidate = SH.record("stair_door", before.model, SH.reset(candidate))
    try:
        revision = ws.propose(candidate, brief=before.brief, requirements=requirements, expected_head=expected,
                              note=("باب الدرج إلى البسطة: " + " ".join(notes))[:1000])
    except PlanError as exc:
        if exc.code in ("LOCK_CONTEXT_CHANGED", "LOCK_VIOLATION"):
            raise PlanError("LOCK_CONTEXT_CHANGED", "فكّ أقفال الفراغات أولًا: هذا التعديل يغيّر دورًا فيه فراغ مقفل.")
        raise
    result = _view_result(ws, "stair_door_version", revision.id, reference_revision_id=expected)
    result["edit_notes"] = notes
    warnings = added_findings(ws.review(expected), ws.review(revision.id))
    if warnings:
        result["edit_warnings"] = warnings
    store.save_revision(project_id, actor_id=actor_id, revision=revision, expected_head=expected)
    return result


def _street_questions(ws, revision_id):
    """What the review of one version asks about the street: the answers each note that asks carries."""
    return [a for i in ws.review(revision_id).get("issues") or [] if isinstance(i.get("answer"), dict)
            for a in (i["answer"], i["answer"].get("no")) if a]


def _street_answered(ws, action, text, note_end=""):
    """(the version of ``ws``'s head that keeps the customer's answer to a question of the review about the
    street, its result), not saved yet, or None where ``text`` is no such answer. What the answer does to the
    plan is acs_plot_rules.take_street_answer's; here it is put on the head as every free version is. The version
    is listed by the answer's own words, however he gave it: «نعم» alone says nothing among the versions.
    ``note_end``: what follows them, the job's mark of a written edit."""
    from acs_plot_rules import take_street_answer
    before = ws.get(ws.head)
    candidate = before.model
    question = take_street_answer(before.model, candidate, text, before.brief)
    if not question:
        return None
    label = next((a["label"] for a in _street_questions(ws, before.id) if a["question"] == question), text)
    was = (before.model.get("meta") or {}).get("assumptions") or []
    notes = [a for a in candidate["meta"]["assumptions"] if a not in was]
    candidate = carry_roof_for_admission(before.model, candidate)
    import acs_self_heal as SH      # his answer is no repair of ACS: the version's notes and its name say it
    requirements = json.loads(before.requirements_json)
    note = "جواب المالك: " + label + note_end
    try:
        revision = ws.propose(SH.reset(candidate), brief=before.brief, requirements=requirements,
                              expected_head=before.id, note=note)
    except PlanError as exc:
        if exc.code in ("LOCK_CONTEXT_CHANGED", "LOCK_VIOLATION"):
            raise PlanError("LOCK_CONTEXT_CHANGED", "فكّ أقفال الفراغات أولًا: هذا التعديل يغيّر دورًا فيه فراغ مقفل.")
        raise
    # The free repairs, as after every change to a saved plan, only proposed on his own drawing: «نعم» and «لا» are about
    # the first storey above the street, and the same door above it had nothing he could press to have it closed.
    revision, _, blocking = review_gate(ws, revision, requirements, before.brief, note, locked=tuple(before.locked_rooms),
                                        repair=True, hold=bool(candidate["meta"].get("acs_plan_source")), edit=True)
    # A locked room can refuse the repairs as a whole; what waited for his yes before the answer still waits then.
    left = SH.waiting(before.model, revision.model) if blocking and not SH.rows(revision.model) else []
    if left:
        first = ws.withdraw(revision.id)
        revision = ws.propose(SH.stamp(copy.deepcopy(first.model), left), brief=before.brief, requirements=requirements,
                              expected_head=before.id, note=note)
    result = _view_result(ws, action, revision.id, reference_revision_id=before.id)
    result["edit_notes"] = notes + [row["text"] for row in SH.rows(revision.model) if row.get("status") == "applied"]
    warnings = added_findings(ws.review(before.id), ws.review(revision.id))
    if warnings:
        result["edit_warnings"] = warnings
    return revision, result


def street_answer(store, project_id, actor_id, command):
    """The button under a question of the review («هل الدور الأول على شارع؟»، «أي الدورين على مستوى الشارع؟»,
    26 Dec 2026): a new version of the head in which only his answer is kept, in the names of its storeys or, for
    «لا، احذف هذا الباب», by taking the doors it is about away, and which is reviewed like any other. Until then the
    only way to answer was a written edit, a paid request to the AI, and the plan could not be approved before it. No
    provider call; besides it only the free repairs every change is given are made, and told (review_gate). The head and
    every stored version stay as they are. The question is the note's own (``answer``): one the review of this version
    does not ask is refused."""
    command = checked_command(command, {"expected_head", "question", "level_index"})
    ws = workspace(store, project_id, actor_id)
    expected = command.get("expected_head")
    if not expected or ws.head != expected:
        raise PlanError("STALE_REVISION", "افتح آخر نسخة قبل الإجابة.")
    answer = next((a for a in _street_questions(ws, expected) if a["question"] == command.get("question")
                   and type(command.get("level_index")) is int and a["level_index"] == command["level_index"]), None)
    answered = answer and _street_answered(ws, "street_answer", answer["words"])
    if not answered:
        raise PlanError("REVIEW_QUESTION_NOT_FOUND", "لا تسأل مراجعة النسخة الحالية هذا السؤال. حدّث الصفحة واقرأ ملاحظاتها.")
    revision, result = answered
    store.save_revision(project_id, actor_id=actor_id, revision=revision, expected_head=expected)
    return result


def edit_geometry(store, project_id, actor_id, command):
    command = checked_command(command, {"expected_head", "room_ref", "rect"})
    ws = workspace(store, project_id, actor_id)
    expected = command.get("expected_head")
    if not expected or ws.head != expected:
        raise PlanError("STALE_REVISION", "افتح آخر نسخة قبل التعديل.")
    ref, rect = command.get("room_ref"), command.get("rect")
    if not isinstance(ref, list) or len(ref) != 2 or any(not isinstance(v, str) for v in ref):
        raise PlanError("ROOM_NOT_FOUND", "اختر فراغًا من المخطط.")
    if not isinstance(rect, list) or len(rect) != 4 or any(type(v) not in (int, float) or not math.isfinite(v) for v in rect) or min(rect[2:]) <= 0:
        raise PlanError("INVALID_GEOMETRY", "أدخل موضعًا وأبعادًا صالحة بالمتر.")
    before = ws.get(expected)
    candidate = before.model
    floor = candidate["floors"].get(ref[0])
    room = next((r for r in floor["rooms"] if r["id"] == ref[1]), None) if floor else None
    if room is None:
        raise PlanError("ROOM_NOT_FOUND", "الفراغ غير موجود في هذه النسخة.")
    import acs_roof
    if acs_roof.is_auto_roof_template(candidate, ref[0]):
        raise PlanError("INVALID_GEOMETRY", "السطح يتبع الدور الأخير تلقائيًا. عدّل فراغات الدور الأخير وسيتبعه السطح.")
    # The review's own checks run before anything is saved (live QA E-9): an
    # opening left outside its wall, an overlap, leaving the site or an empty
    # gap refuses the edit with the sizes that work; a window that still fits
    # its shorter wall slides back inside, stated in the version note.
    from acs_plan_integrity import room_edit
    moved = room_edit(candidate, ref[0], ref[1], rect)
    # Keep the automatic roof over the edited top storey; a removed or
    # user-authored roof is never touched.
    candidate = carry_roof_for_admission(before.model, candidate)
    import acs_self_heal as SH
    SH.reset(candidate)
    name = room["name"].strip()[:120] if isinstance(room.get("name"), str) and room["name"].strip() else ref[1]
    note = "تعديل أبعاد وموضع " + name + ("؛ " + moved if moved else "")
    requirements = json.loads(before.requirements_json)
    revision = ws.propose(candidate, brief=before.brief, requirements=requirements, expected_head=expected, note=note)
    # FB-35: the same free repairs as every path, never on the room he just placed.
    revision, _, _ = review_gate(ws, revision, requirements, before.brief, note,
                                 locked=tuple(before.locked_rooms) + ((ref[0], ref[1]),), repair=True, edit=True)
    result = _view_result(ws, "edit_geometry", revision.id, reference_revision_id=expected)
    repaired = [row["text"] for row in SH.rows(revision.model) if row.get("status") == "applied"]
    if moved or repaired:
        result["edit_notes"] = ([moved] if moved else []) + repaired
    # Whatever else the new size breaks is said with the saved version, never silently.
    warnings = added_findings(ws.review(expected), ws.review(revision.id))
    if warnings:
        result["edit_warnings"] = warnings
    store.save_revision(project_id, actor_id=actor_id, revision=revision, expected_head=expected)
    return result


def _finding_key(item):
    import re
    code = item.get("code")
    ref = item.get("room_ref")
    if isinstance(ref, list) and ref:
        return (code, tuple(str(v) for v in ref))
    text = re.sub(r"[-+]?\d+(?:\.\d+)?", "#", str(item.get("message") or ""))
    return (code, item.get("requirement_id"), text, json.dumps(item.get("path"), ensure_ascii=False))


def whole_words(message, most=400):
    """``message`` within ``most`` characters: ended at a sentence, or at a word with «…», never inside a word."""
    if len(message) <= most:
        return message
    cut = message[:most]
    at = max(cut.rfind(end) for end in (". ", "؟ ", "\n"))
    if at >= most // 2:
        return cut[:at + 1].rstrip()
    return cut[:most - 1].rsplit(" ", 1)[0].rstrip(" ،؛:") + "…"


def added_findings(before, after):
    """Owner messages of blocking findings ``after`` has and ``before`` had not."""
    known = {_finding_key(i) for i in before.get("issues") or []}
    out = []
    for item in after.get("issues") or []:
        if _finding_key(item) in known:
            continue
        message = str(item.get("message") or "").strip()
        out.append(whole_words(message) if message else GEOMETRY_MESSAGES.get(str(item.get("code")), "ملاحظة جديدة تحتاج المراجعة"))
        if len(out) >= 6:
            break
    return out


def artifact(store, project_id, actor_id, command):
    command = checked_command(command, {"revision_id", "format", "level_index", "layout"})
    ws = workspace(store, project_id, actor_id)
    rid, fmt = command.get("revision_id"), command.get("format")
    if fmt not in {"svg", "dxf", "pdf", "ifc", "gltf", "obj", "review", "model"}:
        raise PlanError("INVALID_FORMAT", "صيغة التصدير غير مدعومة.")
    # The approved 3D file's layout (acs_compiler.GLTF_LAYOUTS): the page asks for
    # "legacy" once when its loader could not read the compact file. Same approved
    # version, same parts and numbers; nothing is generated or changed.
    layout = command.get("layout")
    if layout is not None and (fmt != "gltf" or layout not in ("compact", "legacy")):
        raise PlanError("INVALID_FORMAT", "تركيب ملف 3D المطلوب غير مدعوم.")
    if fmt == "review":
        from tools.acs_plan_review_packet import build_review_packet
        raw = canonical(build_review_packet(ws, rid)).encode("utf-8")
        return {"ok": True, "filename": "acs-review.json", "mime": "application/json", "data_base64": base64.b64encode(raw).decode("ascii")}
    if fmt == "model":
        # Owner 2026-12-02: a signed-in customer gets the visitor's model tools
        # (layers, section, sun study, exports) on his own design. They read the
        # approved version's own model: the same approval boundary as every other
        # approved file, nothing compiled, repaired or sent to a provider, and a
        # receipt the page checks before it shows anything.
        handoff = ws.handoff(rid)
        baseline = handoff["baseline"]
        raw = canonical(handoff["building"]).encode("utf-8")
        receipt = {"schema": "acs.plan-model-export/1.0", "format": "MODEL", "revision_id": rid,
                   "model_hash": baseline["model_hash"], "content_hash": baseline["content_hash"],
                   "approval_scope": baseline.get("approval_scope"),
                   "artifact_bytes": len(raw), "artifact_sha256": hashlib.sha256(raw).hexdigest(),
                   "provider_calls": 0, "replanning_calls": 0, "read_only": True,
                   "canonical_model_is_source_of_truth": True, "construction_document": False,
                   "regulatory_compliance": "NOT_VERIFIED"}
        return {"ok": True, "revision_id": rid, "filename": "acs-approved-model.json", "mime": "application/json",
                "data_base64": base64.b64encode(raw).decode("ascii"), "receipt": receipt}
    # All other formats must first resolve the exact stored approval receipt.
    ws.handoff(rid)
    with tempfile.TemporaryDirectory(prefix="acs-approved-") as directory:
        # OBJ comes as one ZIP: the model, its colours and a note on units and axes.
        path = Path(directory) / ("acs-approved-obj.zip" if fmt == "obj" else "acs-approved." + fmt)
        level = command.get("level_index")
        if fmt in {"svg", "dxf"}:
            from tools.acs_plan_cad_export import export_approved_cad
            receipt = export_approved_cad(ws, rid, level, path)
        elif fmt == "pdf":
            from tools.acs_plan_pdf_export import export_approved_pdf
            receipt = export_approved_pdf(ws, rid, path)
        elif fmt == "ifc":
            from tools.acs_plan_ifc_export import export_approved_ifc
            receipt = export_approved_ifc(ws, rid, path)
        elif fmt == "obj":
            # Owner 2026-12-11: for 3ds Max and the other modelling programs that open OBJ.
            from tools.acs_plan_obj_export import export_approved_obj
            receipt = export_approved_obj(ws, rid, path)
        else:
            from tools.acs_plan_handoff import compile_approved_baseline
            receipt = compile_approved_baseline(ws, rid, path, gltf_layout=layout)
        if path.stat().st_size > 12 * 1024 * 1024:
            raise PlanError("INPUT_LIMIT", "ملف التصدير أكبر من حد التسليم المباشر.")
        raw = path.read_bytes()
    return {"ok": True, "revision_id": rid, "filename": path.name, "mime": {
        "svg": "image/svg+xml", "dxf": "application/dxf", "pdf": "application/pdf", "ifc": "application/x-step", "gltf": "model/gltf+json",
        "obj": "application/zip",
    }[fmt], "data_base64": base64.b64encode(raw).decode("ascii"), "receipt": receipt}


class _SnapshotStore:
    """Immutable server-read snapshot for the isolated artifact compiler."""
    def __init__(self, snapshot):
        self.snapshot = snapshot

    def project_state(self, *args, **kwargs):
        raise PlanError("READ_ONLY", "Artifact workers cannot read mutable project state")

    def workspace_snapshot(self, project_id, *, actor_id):
        if project_id != self.snapshot.get("project_id"):
            raise PlanError("PROJECT_ACCESS_DENIED", "Artifact project changed")
        return self.snapshot

    def save_revision(self, *args, **kwargs):
        raise PlanError("READ_ONLY", "Artifact workers cannot write revisions")

    def save_approval(self, *args, **kwargs):
        raise PlanError("READ_ONLY", "Artifact workers cannot approve")


def artifact_from_snapshot(snapshot, command):
    """No access token, provider or database client crosses this worker boundary."""
    try:
        return artifact(_SnapshotStore(snapshot), snapshot["project_id"], "artifact-worker", command)
    except PlanError as exc:
        # Domain validation must survive process isolation. Generic worker errors
        # remain private and are handled by the runner, never copied here.
        return {"ok": False, "artifact_error": {"code": exc.code, "message": str(exc)}}


def isolated_artifact(store, project_id, actor_id, command):
    checked_command(command, {"revision_id", "format", "level_index", "layout"})
    snapshot = store.workspace_snapshot(project_id, actor_id=actor_id)
    from acs_generation_job import default_runner
    result = default_runner().run("acs_workspace_service:artifact_from_snapshot", {
        "snapshot": snapshot, "command": command,
    }, timeout_s=60)
    if isinstance(result, dict) and isinstance(result.get("artifact_error"), dict):
        error = result["artifact_error"]
        raise PlanError(error["code"], error["message"])
    return result


def size_decision(row):
    """An immutable question derived from the existing terminal edit checkpoint.

    The worker has STOPPED, so its legacy receipt stays terminal. The decision
    lives until a revision consumes it or the project head moves on. Use only
    the compact fields that a reopening reads, never expose the candidate model.
    """
    kept = proposal_of(row)
    if not kept or not row.get("expected_head") or row.get("state") != "FAILED":
        return None
    proposal = public_proposal(kept["proposal"])
    if not proposal:
        return None
    from decimal import Decimal, ROUND_HALF_UP
    areas = {}
    for key in ("requested", "proposed", "before"):
        sides = proposal.get(key)
        if sides:
            if not all(math.isfinite(n) and 0 < n < 1000000 for n in sides):
                return None
            proposal[key] = [float(side) for side in sides]
            area = Decimal(str(sides[0])) * Decimal(str(sides[1]))
            areas[key + "_area_m2"] = float(area.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
    if "requested_area_m2" in areas:
        areas["shortfall_m2"] = max(0, round(areas["requested_area_m2"] - areas["proposed_area_m2"], 2))
    identity = {"job_id": row["id"], "revision_id": row["expected_head"], "kind": "room_size"}
    return {**identity, **areas, "id": digest([identity, proposal]), "additional_cost_cents": 0,
            "state": ("RESOLVED" if row.get("adopted_revision_id") else
                      "SUPERSEDED" if row.get("superseded") else "WAITING_FOR_DECISION")}
