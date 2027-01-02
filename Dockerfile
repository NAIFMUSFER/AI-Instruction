# خادم محرّك الفهم — جاهز للنشر (Render / Railway / Fly.io / أي مزوّد يدعم Docker)
# Audit SSC-07: the base image is pinned to its digest, so a rebuild of the same commit
# uses the same base. python:3.11-slim resolved to this index on 2026-12-10 (3.11.18-slim-trixie).
# To update: read the tag's current digest from the registry and change this line in a pull request.
FROM python:3.11-slim@sha256:7032841967d07aa3353905945dc186901c89b6b319c61425f4439f677a4a8a34
WORKDIR /app
COPY requirements.txt .
# ACS does not use Pillow's optional ImageMath operations, which had CVE-2026-137940 until 13.1.0:
# the native module, its wrapper and the bytecode are left out of the image.
RUN pip install --no-cache-dir --require-hashes -r requirements.txt && cd "$(python -c 'import PIL; print(PIL.__path__[0])')" && rm _imagingmath*.so _imagingmath.pyi ImageMath.py && rm -f __pycache__/ImageMath.*.pyc
COPY acs_understand.py acs_understand_api.py acs_validate.py acs_room_shape.py acs_shape_apply.py acs_layout.py ./
# عقد الأخطاء الموحّد وعقد ميزانية المخرج — بلا هذين لا تقلع الواجهة (ImportError)
# وacs_plan_chunks عقد الخطّة المحدود (KI-24): يستورده acs_understand مباشرةً.
COPY acs_api_errors.py acs_auth.py acs_auth_gateway.py acs_generation.py acs_plan_chunks.py acs_provider.py ./
COPY acs_opening_identity.py ./
COPY acs_request_admission.py acs_rate_limit.py acs_ingress.py acs_geometry_contract.py acs_storey_geometry.py acs_requirement_metrics.py acs_requirement_metrics.json acs_room_words.json acs_room_minimums.json acs_facts.py acs_facts.json ./
# Plan-first backend companions are packaged with an explicit authenticated HTTP
# command boundary. Importing these modules needs no CAD/provider client.
# The connected workspace derives artifacts from approved canonical revisions;
# browser input cannot supply a replacement export model or approval receipt.
# acs_plan_store uses only stdlib SQLite; acs_plan_store_reload reconstructs
# validated lock-bound workspaces after restart without enabling a public route.
# acs_plan_store_port is the backend-neutral persistence contract shared by the
# SQLite compatibility adapter and the authenticated Supabase durable backend.
# The Supabase adapter and request-scoped session bridge bind the already-verified
# auth subject to the same request bearer without storing it or accepting actor
# authority from request data.
# acs_plan_commands and acs_plan_persisted_commands remain trusted-host command
# companions; acs_plan_http is the narrow production admission/routing layer.
# acs_plan_chat_job is proposal-only: its import performs no provider call and
# accepts no request/session/persistence authority; the worker target imports the
# provider only after canonical input validation. acs_plan_chat_orchestration is
# trusted-parent composition: it reloads the durable head before candidate admission
# and never serializes request/session authority into the worker.
# acs_plan_semantic_diff is deterministic canonical-model comparison only.
# acs_plan_integrity is the review's stdlib-only edit check (floor no room covers,
# a narrowed vehicle door) and the room-size editor's preflight.
COPY acs_plan_integrity.py ./
# Launch test round 4 (stdlib only, no provider call): storeys named as the storey list
# names them, each flat's rooms named by its flat, and interior voids closed for free.
# Owner 2026-12-08 (stdlib only, no provider call): a bedroom gets the bathroom it faces across a
# corridor's end as its own while the confirmed en-suite count is short.
COPY acs_storey_names.py acs_flat_names.py acs_plan_voids.py acs_ensuite_repair.py ./
# FB-35: the same free repairs on every path, each one recorded (acs_self_heal), and a lift
# or shaft put back over its place below (acs_core_align, also a designer check).
COPY acs_self_heal.py acs_core_align.py acs_door_junction.py acs_reach_door.py acs_setback_line.py ./
# Room sizes are clear between wall faces unless the owner says centreline (owner 2026-12-01).
COPY acs_room_dimensions.py ./
# The scorecard reads the program registry to measure a registered industrial type
# (a cold store) as a warehouse, so the registry is copied before the plan modules.
COPY acs_programs.py acs_programs.json ./
COPY acs_plan_review.py acs_brief_check.py acs_plan_bridge.py acs_plan_commands.py acs_plan_persisted_commands.py acs_plan_projection.py acs_plan_drafting.py acs_drafting_standards.py acs_site_features.py acs_plan_scorecard.py acs_plan_options.py acs_plan_semantic_locks.py acs_plan_semantic_diff.py acs_plan_lock_binding.py acs_plan_store.py acs_plan_store_port.py acs_plan_store_reload.py acs_supabase_plan_store.py acs_plan_session.py acs_plan_http.py acs_plan_chat_job.py acs_plan_chat_orchestration.py ./
# The command companion returns the same privacy-limited read-only review packet
# used by the browser reviewer and connected project workspace.
COPY tools/acs_plan_review_packet.py tools/acs_plan_review_packet.py
COPY acs_workspace_http.py acs_workspace_service.py acs_edit_preview.py acs_edit_changes.py acs_design_correct.py acs_brief_judge.py acs_failure_words.py acs_provider_budget.py acs_plan_overlap_repair.py acs_plan_sources.py acs_plan_read_repair.py ./
# An owner's plan uploaded as a DXF: checked and drawn with ezdxf (no DWG converter ships here).
COPY acs_plan_dxf.py ./
# #155 stage-aware warehouse draft admission; contains policy only, no defaults.
COPY warehouse_vertical_stage_gate.py ./
COPY warehouse_program_feasibility.py ./
COPY warehouse_soft_area_fit.py ./
# Deterministic dock layout, truck-court placement and cited, non-blocking review notes.
COPY warehouse_planning.py ./
COPY acs_workspace_progress.py acs_residential_generation.py acs_design_research.py acs_ai_usage.py acs_spend_ledger.py ./
COPY acs_warehouse_generation.py acs_pdf_text.py acs_roof.py acs_stairs.py acs_context_details.py ./
COPY assets/fonts/ assets/fonts/
COPY acs_residential_manifest.py acs_residential_access.py acs_residential_layout.py ./
# Plot rules (envelope, parking, residential basics) and their envelope fallback.
COPY acs_plot_rules.py acs_plot_layout.py ./
# Admission net: a pool or garden a candidate drew as a room or room object moves to the site.
COPY acs_site_admission.py ./
# Smart brief reading: one bounded provider call, strictly validated program.
COPY acs_brief_reader.py acs_brief_frame.py acs_design_rules.py acs_spatial_intent.py acs_layout_repair.py acs_swing_repair.py acs_gate_normalize.py acs_service_path.py acs_service_access.py acs_orchard.py acs_outdoor_dining.py acs_pedestrian_links.py acs_service_privacy.py acs_private_terrace.py acs_pool_view.py acs_spatial_review.py ./
# The reading of a description into facts: one bounded request (ACS_READING_FACTS, off).
COPY acs_facts_read.py acs_reading_exam.py ./
# ACS Designer (Managed Agents): the typology and healthcare packs ship as
# read-only checks the designer agent runs on its own design in its sandbox.
COPY acs_openai.py acs_anthropic_text.py acs_openai_design.py acs_openai_draw.py ./
COPY acs_agent_designer.py acs_designer_workspace.py acs_design_finisher.py acs_typology_common.py acs_typology_office.py acs_typology_retail.py ./
COPY acs_typology_school.py acs_typology_mosque.py acs_typology_hotel.py acs_healthcare_program.py ./
# Life-safety checks: uploaded to the designer and run on every import (audit ENG-01).
COPY acs_life_safety.py ./
# Dwelling zoning (guest zone, private zone, storeys not asked for): uploaded to the designer.
COPY acs_dwelling_zoning.py ./
# The designer's Arabic drawing text and report facts: uploaded to its sandbox,
# and read by ACS against every imported design's plans.pdf and report.md.
COPY acs_drawing_text.py acs_report_facts.py ./
# The designer's drawing kit: uploaded to the sandbox of a session that draws with it.
COPY acs_designer_draw.py acs_building_booklet.py ./
# AI photoreal stills of the 3D view (fal.ai queue; FAL_KEY in Render's environment).
COPY acs_photoreal.py ./
# Owner 2026-12-09: an example's ready design opens free in an empty project (no provider call, no job).
COPY acs_ready_examples.py ./
# Owner 2026-12-10: the library of reference designs (ACS_DESIGN_REFERENCES, off by default).
COPY acs_design_library.py acs_saudi_context.json ./
# The owner's private admin page (/admin/overview, /admin/balance): the Anthropic
# balance estimate (ACS_ANTHROPIC_ADMIN_KEY in Render's environment) and usage.
COPY acs_admin.py ./
# First-party journey events (POST /v1/events): the five steps, in our own database
# (ACS_JOURNEY_WRITE_KEY in Render's environment); the admin page reads them.
COPY acs_journey.py ./
# Operator alerts sent to the owner at once (ACS_ALERT_GITHUB_TOKEN in Render's environment).
COPY acs_alert_notify.py ./
# One villa or house: its confirmed program and livability checks (review and layout repair).
COPY acs_villa_program.py ./
# A confirmed per-floor program: its manifest, per-floor checks and target sizes, and its fallback.
COPY acs_floor_program.py acs_floor_layout.py ./
# Livable flats: living room against bedrooms, proportions, balance, lift (layout repair and review).
COPY acs_apartment_quality.py ./
# Approved artifacts are derived on demand from an authenticated frozen revision.
COPY acs_compiler.py acs_object_library.py acs_pbr.py acs_pbr.json acs_bim.py acs_bim.json acs_plan_ifc_elements.py ./
COPY tools/acs_plan_handoff.py tools/acs_plan_cad_export.py tools/acs_plan_pdf_export.py tools/acs_plan_ifc_export.py tools/acs_plan_obj_export.py tools/
RUN python -S -c "import sys, acs_plan_commands, acs_plan_persisted_commands, acs_supabase_plan_store, acs_plan_session, acs_plan_http, acs_plan_chat_job, acs_plan_chat_orchestration; assert 'acs_understand' not in sys.modules; assert 'acs_compiler' not in sys.modules; assert 'acs_bim' not in sys.modules"
# سجل البرامج (المصدر الوحيد للحقيقة) وطبقة المشروع — لازمة للتشغيل
COPY acs_project.py acs_relations.py acs_navigation.py acs_egress.py acs_distance.py ./
# What the review did not check for each building type (plan B1).
COPY acs_type_scopes.py acs_type_scopes.json ./
# The building type's own rules in every review, the same on every path (plan B7).
COPY acs_type_review.py acs_type_review.json ./
# سجلّ محرّك القواعد (بلا محتوى تنظيمي) — بيانات لا شيفرة
COPY acs_rules.py acs_rules.json ./
# خط استيراد المصادر والتحقّق من الحزم (تجهيزات اصطناعية فقط)
COPY acs_ingest.py acs_ingest.json acs_sources.json ./
# طبقة الإشغال النظامي وسياق الكود (تصنيفات اصطناعية فقط)
COPY acs_occupancy.py acs_occupancy.json ./
# تثبيت النتائج على مراجعة النموذج (تقنين + SHA-256)
COPY acs_revision.py acs_revision.json ./
# مصرِّف الهندسة المعمارية وغلاف المبنى (هندسة فقط — لا إنشاء ولا كود)
COPY acs_arch.py acs_arch.json ./
# النموذج الإنشائي (تمثيل فقط — لا تصميم ولا أحمال ولا مطابقة كود)
COPY acs_struct.py acs_struct.json ./
# أنظمة الكهروميكانيك (تمثيل فقط — لا تصميم ولا حسابات ولا مطابقة كود)
COPY acs_mep.py acs_mep.json ./
# الحريق وسلامة الأرواح (تمثيل وطوبولوجيا فقط — لا محرّك حريق ولا مطابقة)
COPY acs_fls.py acs_fls.json ./
# التنسيق بين التخصّصات (كشف وتتبّع فقط — لا إصلاح تلقائي ولا إعادة تصميم)
COPY acs_coord.py acs_coord.json ./
# العرض البصري والتقديم (تصوير يحفظ الهندسة — لا تعديل هندسي ولا توليد هندسة)
COPY acs_visual.py acs_visual.json ./
# ── طبقات المعالجة المضافة في تصحيح ثقة الإنتاج ──
# سلطة التغيير الهندسي: السجلّ الآليّ ومحرّك الاقتراحات (F-01)
COPY acs_engineering_authority.py acs_engineering_changes.json ./
# أمن الرفع (F-05/F-19)، الحدّ الموزّع (F-04)، إلغاء التوليد (F-06)
# KI-14/F-46: مجمّع العمل الحاسوبيّ — بلا هذا الملفّ لا يقلع الخادم.
COPY acs_upload_security.py acs_generation_job.py acs_cpu_pool.py acs_async_jobs.py ./
# السجلّ المنظَّم (F-18) وأصل البناء (provenance)
COPY acs_logging.py acs_build_info.py ./

# Stamp once while building, not when the service starts. Render provides
# RENDER_GIT_* as build arguments; other builders must supply ACS_GIT_SHA.
# Only public revision metadata is declared here, never API keys or secrets.
# A different commit invalidates this layer even when backend sources match.
COPY tools/write_build_info.py tools/write_build_info.py
ARG ACS_GIT_SHA
ARG ACS_GIT_BRANCH
ARG RENDER_GIT_COMMIT
ARG RENDER_GIT_BRANCH
RUN python tools/write_build_info.py --require-provenance > /dev/null
# Explicit migration for Docker only: ignore stale runtime identity overrides.
ENV ACS_BUILD_INFO_SOURCE=file

ENV ACS_LLM_MODEL=claude-sonnet-5
# F-25: بلا هذا يبقى ACS_ENV = "development" في الإنتاج، فيصير IS_PRODUCTION
# في acs_logging مساوياً False، وSTACK_TRACES = not IS_PRODUCTION أي True —
# فيُطبع أثر الاستدعاء كاملاً في سجلّ الإنتاج عند كل عطل غير معالَج، وهو
# بالضبط ما ادّعى F-18 إغلاقه. ويمنع أيضاً acs_rate_limit من رفع
# PRODUCTION_WITHOUT_DISTRIBUTED_BACKEND حين يعمل الحدّ على ذاكرة العملية وحدها.
ENV ACS_ENV=production
# F-26: بلا USER كانت كل عملية داخل الحاوية تعمل بـuid 0 — python:3.11-slim
# لا يحدّد مستخدماً. لا شيء هنا يحتاج الجذر بعد انتهاء pip install.
# Audit SSC-07: the code stays root's, so the service cannot rewrite it. It writes only to
# /tmp (exports), its home (font caches) and, when ACS_RAW_DUMP_ENABLED is set, to
# acs_raw_dumps under /app (acs_understand.RAW_DUMP_DIR_DEFAULT): that one folder is its.
# The bytecode is compiled here, since the service can no longer write __pycache__.
# On one line: the checks that read this file line by line (shlex) do not join continued lines.
RUN useradd --create-home --uid 10001 acs && python -m compileall -q /app && install -d -o acs -g acs -m 0700 /app/acs_raw_dumps
USER acs
EXPOSE 8000
# --no-access-log: acs_logging.RequestLine writes the request line without the
# client address or ids (audit PDPL-09, privacy page).
# D4-05 (FB-24): exec makes uvicorn the container's first process, so the deploy's
# SIGTERM reaches it (a shell kept in front may not pass it on) and the jobs drain
# (acs_workspace_http.release_on_shutdown). --timeout-graceful-shutdown bounds the wait
# for open requests before that drain's lifespan step: HTTP_DRAIN_S there, and the sum
# stays under render.yaml's maxShutdownDelaySeconds (test_fb24_deploy_drain.py).
CMD ["sh","-c","exec uvicorn acs_understand_api:app --host 0.0.0.0 --port ${PORT:-8000} --no-access-log --timeout-graceful-shutdown 20"]
