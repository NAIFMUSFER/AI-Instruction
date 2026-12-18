-- One accepted successor per checkpoint per account, even if the successor
-- failed and the one-RUNNING-job index has already freed the project.
-- A reservation refused before an insert consumes no checkpoint. A failed
-- successor can itself be resumed with its saved state and updated call count.
--
-- Before rollout, count historical duplicates on a private staging restore:
-- select count(*) from (
--   select 1 from public.acs_workspace_jobs
--   where length(resume_command->>'resume_job_id') = 36 and created_by is not null
--   group by project_id, created_by, (resume_command->>'resume_job_id')
--   having count(*) > 1
-- ) duplicate_groups;
-- If nonzero, stop for reconciliation. Never delete old receipts to apply this.
-- Schedule the index build while paid starts are paused (it blocks inserts).
-- Rollback with paid starts paused: drop index if exists public.acs_workspace_jobs_one_resume;
create unique index if not exists acs_workspace_jobs_one_resume
  on public.acs_workspace_jobs (project_id, created_by, (resume_command->>'resume_job_id'))
  where length(resume_command->>'resume_job_id') = 36;
