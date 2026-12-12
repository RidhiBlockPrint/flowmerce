-- =====================================================================================
-- Flowmerce · new database · CRO Homepage ideas (phase 1: read and compare)
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
--
-- Adds TWO tables (Flowmerce/docs/plans/cro-homepage-ideas.md, owner approved phase 1 on 11 Dec 2026):
--   * flowmerce.cro_homepage_read: one row per store, week and website: our own homepage and each brand we watch,
--     read once a week from the public page. `sections` holds the page's sections top to bottom (name, headings,
--     buttons, prices). Saving the same store, week and site again overwrites the row.
--   * flowmerce.cro_homepage_idea: one row per store and week: our homepage's own figures (GA4 next pages and
--     homepage visits, Clarity scroll), and from phase 2 Claude's ideas and the team's marks.
-- `week_start` is the Monday of the week in the store's own time zone. Rows older than 400 days are removed by the job.
-- Read only with CRO_HOMEPAGE_READ=true. Changes no existing table or data. The last statement prints a short report.
-- Written 2026-12-11. Undo: cro_homepage_rollback.sql
-- =====================================================================================

begin;

create table if not exists flowmerce.cro_homepage_read (
  workspace_id  uuid not null references flowmerce.workspace (id),
  store_id      uuid not null references flowmerce.store (id),
  week_start    date not null,                                          -- Monday, store's own time
  site          text not null check (length(site) between 3 and 200),   -- the host, e.g. 'brooklinen.com'
  is_ours       boolean not null default false,                         -- our own store's homepage
  url           text not null check (length(url) <= 500),               -- the address read, after redirects
  status        text not null check (status in ('read', 'refused', 'not_readable', 'failed')),
  message       text not null default '' check (length(message) <= 500),
  sections      jsonb not null default '[]',                            -- the sections, top to bottom
  read_at       timestamptz not null default now(),
  primary key (store_id, week_start, site)
);

comment on table flowmerce.cro_homepage_read is
  'Flowmerce CRO Homepage ideas: our homepage and the watched brands'' homepages, read once a week from the public page.';

create table if not exists flowmerce.cro_homepage_idea (
  workspace_id  uuid not null references flowmerce.workspace (id),
  store_id      uuid not null references flowmerce.store (id),
  week_start    date not null,                                          -- Monday, store's own time
  figures       jsonb not null default '{}',                            -- our homepage's GA4 and Clarity figures
  ideas         jsonb not null default '[]',                            -- Claude's ideas (phase 2)
  marks         jsonb not null default '{}',                            -- the team's Done / Not for us (phase 3)
  cost_usd      numeric(8, 4),                                          -- Claude's cost for the week (phase 2)
  made_at       timestamptz not null default now(),
  primary key (store_id, week_start)
);

comment on table flowmerce.cro_homepage_idea is
  'Flowmerce CRO Homepage ideas: our homepage''s own figures per week, later Claude''s ideas and the team''s marks.';

alter table flowmerce.cro_homepage_read enable row level security;
alter table flowmerce.cro_homepage_idea enable row level security;
revoke all on flowmerce.cro_homepage_read from public, anon, authenticated;
revoke all on flowmerce.cro_homepage_idea from public, anon, authenticated;
grant select, insert, update, delete on flowmerce.cro_homepage_read to service_role;
grant select, insert, update, delete on flowmerce.cro_homepage_idea to service_role;

notify pgrst, 'reload schema';

commit;

-- ---------------------------------------------------------------- report: what is there now
select table_name as "table", count(*) as "columns"
from information_schema.columns
where table_schema = 'flowmerce' and table_name in ('cro_homepage_read', 'cro_homepage_idea')
group by table_name
order by table_name;
