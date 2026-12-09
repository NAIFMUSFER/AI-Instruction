-- ACS 2026-12-09: ready examples (owner: «المشاريع الأمثلة … المفروض تكون جاهزة»).
--
-- «ابدأ بمثال وعدّله» filled the description only: seeing an example's design
-- meant a new paid design that counted against the trial's two. An example
-- listed here opens its ready design as V1 of an empty project instead
-- (acs_ready_examples.py, workspace action open_example):
--   - no AI provider call;
--   - no job row, so the trial's two designs are not touched.
--
-- Rows are ACS's own content. They are written by the general manager with SQL,
-- never by the server or a page:
--   - the design of an example brief, checked and approved once;
--   - copied with its brief and requirements;
--   - nothing of the account or project it was made in.
--
-- Any signed-in account reads them. The server reads them with the user's own
-- token; it holds no service key (20261207120000_acs_admin_page.sql).

create table if not exists public.acs_ready_examples (
  id            text primary key check (id ~ '^[a-z][a-z0-9_]{0,39}$'),
  label         text not null check (char_length(label) between 1 and 120),
  brief         text not null check (char_length(brief) between 1 and 20000),
  requirements  jsonb not null default '[]'::jsonb check (jsonb_typeof(requirements) = 'array'),
  model         jsonb not null check (jsonb_typeof(model) = 'object'),
  made_by       text not null check (made_by in ('designer', 'quick')),
  updated_at    timestamptz not null default now()
);

alter table public.acs_ready_examples enable row level security;

revoke all on public.acs_ready_examples from anon, authenticated;
grant select on public.acs_ready_examples to authenticated;

drop policy if exists acs_ready_examples_read on public.acs_ready_examples;
create policy acs_ready_examples_read on public.acs_ready_examples
  for select to authenticated using (true);

comment on table public.acs_ready_examples is
  'ACS ready example designs (owner 2026-12-09): opened free as V1 of an empty project, no AI call, not counted in the trial.';
