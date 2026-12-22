-- =====================================================================================
-- Flowmerce · new database · Instagram content engine, part B: a post's script and shot plan
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
--
-- Owner, 22 Dec 2026 ("Build part B"; Flowmerce/docs/plans/instagram-content-engine.md). Needs
-- instagram_calendar.sql first. Adds ONE NEW table and changes nothing that is there:
--   ig_script   at most one row a post: the Big Idea, theme and shots Flowmerce wrote (plan), the words it put in the
--               post's older boxes (filled), up to 6 earlier versions, whether it is being written, what it cost, and
--               who pressed "Good to shoot". try_id names the only try that may finish the row, so a late answer from
--               an older try is ignored. Deleting a post deletes its row.
-- Until this file is run, a post says which file to run and works as before; Approve still makes its post. Run it
-- BEFORE switching INSTAGRAM_CONTENT_ENGINE on.
-- Written 2026-12-22. Undo: instagram_script_rollback.sql
-- =====================================================================================

begin;

create table if not exists flowmerce.ig_script (
  post_id      uuid primary key references flowmerce.ig_post (id) on delete cascade,
  workspace_id uuid not null references flowmerce.workspace (id),
  state        text not null default 'none' check (state in ('none', 'writing', 'ready', 'failed')),
  kind         text not null default 'first' check (kind in ('first', 'rewrite')),
  ask          text check (ask is null or length(ask) <= 500),
  try_id       uuid not null,
  started_at   timestamptz,
  finished_at  timestamptz,
  plan         jsonb check (plan is null or jsonb_typeof(plan) = 'object'),
  filled       jsonb check (filled is null or jsonb_typeof(filled) = 'object'),
  earlier      jsonb not null default '[]' check (jsonb_typeof(earlier) = 'array'),
  notes        jsonb not null default '[]' check (jsonb_typeof(notes) = 'array'),
  rewrites     integer not null default 0 check (rewrites >= 0),
  cost_usd     numeric(10, 4) not null default 0,
  error        text check (error is null or length(error) <= 1000),
  good_at      timestamptz,
  good_by      text,
  version      integer not null default 1,
  updated_by   text,
  updated_at   timestamptz not null default now(),
  check (state <> 'ready' or plan is not null)
);
create index if not exists ig_script_open on flowmerce.ig_script (workspace_id, updated_at desc) where good_at is null;
comment on table flowmerce.ig_script is
  'Flowmerce Instagram: the script and shot plan of a post, the one master copy its older boxes (script, shot_list, '
  'voiceover ...) are filled from. state none = no plan counts, the boxes do. filled = the words last put in those boxes, '
  'so a change made by a person is noticed. version rises with every change, so a save from an older copy is refused.';

alter table flowmerce.ig_script enable row level security;
revoke all on flowmerce.ig_script from public, anon, authenticated;
grant select, insert, update, delete on flowmerce.ig_script to service_role;

notify pgrst, 'reload schema';

commit;

-- ---------------------------------------------------------------- report: what is there now
select (select count(*) from information_schema.columns
         where table_schema = 'flowmerce' and table_name = 'ig_script') as "script columns (20 expected)",
       (select count(*) from flowmerce.ig_script) as "scripts",
       (select count(*) from flowmerce.ig_post) as "posts (unchanged)";
