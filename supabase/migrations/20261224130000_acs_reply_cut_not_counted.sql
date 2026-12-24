-- ACS 2026-12-24: a design whose reply our own limit cut (DESIGNER_REPLY_CUT) is not one of
-- the account's designs. The server already says so in the policy it sends; this is the
-- default the database uses by itself, when a project is deleted with its jobs. Without it,
-- deleting the project would have counted the cut design against the account.
--
-- Requires 20261219140000_acs_account_trial_usage. The function is otherwise the same.
-- It changes no row, and is safe before or after the code.
-- Keep in sync with acs_designer_workspace.trial_admission.
create or replace function acs_private.acs_trial_slot(
  cp jsonb, err text, job_state text, policy jsonb)
returns text language sql immutable security invoker
set search_path = pg_catalog, pg_temp as $$
  select case
    when cp->>'kind' is distinct from 'designer' or cp ? 'reused_reading' then null
    when coalesce(policy->'skip_errors',
       '["DESIGNER_PROVIDER_BUSY","DESIGNER_PROVIDER_CREDIT","DESIGNER_PROVIDER_LIMIT",
         "DESIGNER_NOT_CONFIGURED","DESIGNER_START_FAILED","DESIGNER_SESSION_GONE",
         "DESIGNER_REPLY_CUT"]'::jsonb) ? err then null
    when coalesce(policy->'skip_failures',
       '["DESIGNER_PROVIDER_BUSY","DESIGNER_PROVIDER_CREDIT","DESIGNER_PROVIDER_LIMIT",
         "DESIGNER_NOT_CONFIGURED"]'::jsonb) ? (cp->>'provider_failure') then null
    when jsonb_typeof(cp->'session_id') = 'string' and cp->>'session_id' <> '' then 'used'
    when job_state = 'RUNNING' then 'pending'
  end
$$;
revoke all on function acs_private.acs_trial_slot(jsonb,text,text,jsonb) from public, anon, authenticated;
