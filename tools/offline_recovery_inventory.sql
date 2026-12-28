-- Run only against an isolated, consistent database export (including object
-- metadata). Save the single JSON cell privately as inventory.json, never in Git.
-- Do not export account names, tokens, project descriptions or signed URLs.
select json_build_object(
  'objects', coalesce((select json_agg(bucket_id || '/' || name order by bucket_id,name)
    from storage.objects where bucket_id in ('acs-plan-sources','acs-design-files')), '[]'::json),
  'sources', coalesce((select json_agg(json_build_object(
    'project', project_id, 'source', id, 'original', sha256, 'preview', preview_sha256)
    order by project_id,id) from public.acs_plan_sources), '[]'::json)
) as inventory;
