-- ACS 2026-12-25: a design that saved no version is not one of the account's designs.
-- Until now every failure used one, unless its code had been added to a list of exceptions,
-- so an unreadable reply, a lost connection or a stopped server did too. A failed design now
-- counts only when its end is in the policy's count_failed: it was finished, and the member's
-- own act keeps it out (its type is closed during the trial, or he saved another version while
-- it ran). A running or saved design counts as before.
--
-- Requires 20261224130000_acs_reply_cut_not_counted; the function keeps its name and arguments.
-- Safe before or after the code: a server that sends no count_failed gets the list below, the
-- one the database also uses by itself when a project is deleted with its jobs. It changes no
-- row. An account whose failed design was counted before has that design back.
-- Keep in sync with acs_designer_workspace.counts_as_design and COUNTED_ENDS.
create or replace function acs_private.acs_trial_slot(
  cp jsonb, err text, job_state text, policy jsonb)
returns text language sql immutable security invoker
set search_path = pg_catalog, pg_temp as $$
  select case
    when cp->>'kind' is distinct from 'designer' or cp ? 'reused_reading' then null
    when job_state = 'FAILED' and not coalesce(
       coalesce(policy->'count_failed', '["STALE_REVISION","TRIAL_TYPE_CLOSED"]'::jsonb) ? err, false) then null
    when jsonb_typeof(cp->'session_id') = 'string' and cp->>'session_id' <> '' then 'used'
    when job_state = 'RUNNING' then 'pending'
  end
$$;
revoke all on function acs_private.acs_trial_slot(jsonb,text,text,jsonb) from public, anon, authenticated;
