-- =====================================================================================
-- Flowmerce · new database · Instagram content engine, part A: Monday's ideas with their proof
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
--
-- Owner, 22 Dec 2026 ("Yes, build part A"; Flowmerce/docs/plans/instagram-content-engine.md). Needs
-- instagram_calendar.sql first. Adds ONE NEW table and new OPTIONAL columns, and changes no existing row:
--   ig_research   one row a week: what Flowmerce read about US trends and similar brands, which findings it could
--                 confirm on the page itself, what it cost, and whether the week's ideas are ready. The row is also
--                 the lock: only the try named in try_id may finish it, so a late answer from an older try is ignored.
--   ig_idea       for an idea Flowmerce wrote: engine_state (proposed, approved, passed, or retired when a newer list
--                 took its place), the week, who it is for, why now, the pattern, our own figure, its source links,
--                 the team's suggestion, why it was passed, the proposed post date and the post it became. All empty
--                 for the team's own ideas, which stay exactly as they are.
-- Until this file is run, Content says which file to run and the rest of the page works as before. Run it BEFORE
-- switching INSTAGRAM_CONTENT_ENGINE on.
-- Written 2026-12-22. Undo: instagram_content_engine_rollback.sql
-- =====================================================================================

begin;

create table if not exists flowmerce.ig_research (
  id            uuid primary key default gen_random_uuid(),
  workspace_id  uuid not null references flowmerce.workspace (id),
  week          date not null check (extract(isodow from week) = 1),
  state         text not null default 'running' check (state in ('running', 'ready', 'failed')),
  try_id        uuid not null,
  tries         integer not null default 1,
  started_at    timestamptz not null default now(),
  finished_at   timestamptz,
  trend_notes   text,
  pattern_notes text,
  findings      jsonb check (findings is null or jsonb_typeof(findings) = 'array'),
  dropped       jsonb not null default '[]' check (jsonb_typeof(dropped) = 'array'),
  notes         jsonb not null default '[]' check (jsonb_typeof(notes) = 'array'),
  cost_usd      numeric(10, 4) not null default 0,
  error         text check (error is null or length(error) <= 1000),
  asked_by      text,
  unique (workspace_id, week)
);
comment on table flowmerce.ig_research is
  'Flowmerce Instagram: one US trend read a week (week = its Monday, India time). findings = what was confirmed on the '
  'source page itself; dropped = what was left out and why; notes = sources that were missing; try_id = the only try that may finish the row.';

alter table flowmerce.ig_idea add column if not exists engine_state text;
alter table flowmerce.ig_idea add column if not exists week         date;
alter table flowmerce.ig_idea add column if not exists who_for      text;
alter table flowmerce.ig_idea add column if not exists why_now      text;
alter table flowmerce.ig_idea add column if not exists pattern      text;
alter table flowmerce.ig_idea add column if not exists difference   text;
alter table flowmerce.ig_idea add column if not exists own_figure   text;
alter table flowmerce.ig_idea add column if not exists sources      jsonb;
alter table flowmerce.ig_idea add column if not exists suggestion   text;
alter table flowmerce.ig_idea add column if not exists pass_reason  text;
alter table flowmerce.ig_idea add column if not exists proposed_day date;
alter table flowmerce.ig_idea add column if not exists post_id      uuid;

alter table flowmerce.ig_idea drop constraint if exists ig_idea_engine_state_check;
alter table flowmerce.ig_idea add constraint ig_idea_engine_state_check
  check (engine_state is null or engine_state in ('proposed', 'approved', 'passed', 'retired'));
alter table flowmerce.ig_idea drop constraint if exists ig_idea_engine_text_check;
alter table flowmerce.ig_idea add constraint ig_idea_engine_text_check
  check (coalesce(length(who_for), 0) <= 500 and coalesce(length(why_now), 0) <= 1000
         and coalesce(length(pattern), 0) <= 1000 and coalesce(length(difference), 0) <= 1000
         and coalesce(length(own_figure), 0) <= 500 and coalesce(length(suggestion), 0) <= 1000
         and coalesce(length(pass_reason), 0) <= 500);
alter table flowmerce.ig_idea drop constraint if exists ig_idea_sources_check;
alter table flowmerce.ig_idea add constraint ig_idea_sources_check
  check (sources is null or jsonb_typeof(sources) = 'array');
alter table flowmerce.ig_idea drop constraint if exists ig_idea_post_fk;
alter table flowmerce.ig_idea add constraint ig_idea_post_fk
  foreign key (post_id) references flowmerce.ig_post (id) on delete set null;
create index if not exists ig_idea_engine on flowmerce.ig_idea (store_id, engine_state) where engine_state is not null;
comment on column flowmerce.ig_idea.engine_state is
  'Empty = an idea the team wrote. Otherwise one Flowmerce wrote: proposed, approved (post_id = its post), passed, or '
  'retired (nobody touched it and a newer list took its place).';

alter table flowmerce.ig_research enable row level security;
revoke all on flowmerce.ig_research from public, anon, authenticated;
grant select, insert, update, delete on flowmerce.ig_research to service_role;

notify pgrst, 'reload schema';

commit;

-- ---------------------------------------------------------------- report: what is there now
select (select count(*) from information_schema.columns
         where table_schema = 'flowmerce' and table_name = 'ig_research') as "research columns (16 expected)",
       (select count(*) from information_schema.columns
         where table_schema = 'flowmerce' and table_name = 'ig_idea'
           and column_name in ('engine_state', 'week', 'who_for', 'why_now', 'pattern', 'difference', 'own_figure',
                               'sources', 'suggestion', 'pass_reason', 'proposed_day', 'post_id'))
         as "new idea columns (12 expected)",
       (select count(*) from flowmerce.ig_idea) as "ideas (unchanged)";
