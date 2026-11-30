-- Owner 2026-11-30: an owner may upload the plan as an AutoCAD DXF file, not
-- only a picture or a PDF. The server checks the DXF with ezdxf and draws the
-- chosen part itself (acs_plan_dxf.py): the original DXF is stored like a PDF,
-- the drawn part as the PNG preview, and the part's rectangle, units and scale
-- in cad_view (only DXF rows carry it; the plan read and the designer use it).
--
-- Apply BEFORE deploying the server that accepts DXF: until then the bucket
-- and the media_type check refuse a DXF original, and the upload fails.

alter table public.acs_plan_sources drop constraint if exists acs_plan_sources_media_type_check;
alter table public.acs_plan_sources add constraint acs_plan_sources_media_type_check
  check (media_type in ('application/pdf','image/png','image/jpeg','image/webp','image/vnd.dxf'));

alter table public.acs_plan_sources add column if not exists cad_view jsonb;
alter table public.acs_plan_sources drop constraint if exists acs_plan_sources_cad_view_check;
alter table public.acs_plan_sources add constraint acs_plan_sources_cad_view_check
  check (cad_view is null
         or (media_type = 'image/vnd.dxf' and jsonb_typeof(cad_view) = 'object'
             and pg_column_size(cad_view) <= 16384));

update storage.buckets
   set allowed_mime_types = array['application/pdf','image/png','image/jpeg','image/webp','image/vnd.dxf']
 where id = 'acs-plan-sources';
