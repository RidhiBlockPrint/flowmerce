-- =====================================================================================
-- Flowmerce · new database · CRO Site health: "Why taps are slow on phones"
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
--
-- Adds ONE table (docs/plans/cro-tap-checks.md, owner approved 16 Dec 2026):
--   * flowmerce.cro_site_check: one row per store, overwritten as new reads come in.
--       - lab:  what Google's daily lab test found on our phone pages (tools and their processor
--               time, page elements, files loaded twice, pixel and Tag Manager ids), saved by the
--               daily lab test (CRO_LAB_TEST_READ) while CRO_TAP_CHECKS is on.
--       - home: what our own homepage loads (pixel and Tag Manager ids, chat, recorder and
--               affiliate apps) and whether each Meta pixel has automatic events on, saved by the
--               weekly homepage read (CRO_HOMEPAGE_READ) while CRO_TAP_CHECKS is on.
--     The checklist is worked out from these when the Site health tab opens; nothing is read from
--     the stores, Google or Meta then. Flowmerce never changes a store, pixel or tag.
-- Changes no existing table or data. The last statement prints a short report.
-- Written 2026-12-16. Undo: cro_site_check_rollback.sql
-- =====================================================================================

begin;

create table if not exists flowmerce.cro_site_check (
  workspace_id  uuid not null references flowmerce.workspace (id),
  store_id      uuid primary key references flowmerce.store (id),
  lab           jsonb not null default '{}',     -- the newest lab summary (pages, tools, elements, ...)
  lab_day       date,                            -- the store's day of that lab test
  home          jsonb not null default '{}',     -- the newest homepage summary and pixel settings
  home_day      date,                            -- the store's day of that homepage read
  updated_at    timestamptz not null default now()
);

comment on table flowmerce.cro_site_check is
  'Flowmerce CRO Site health: what slows taps on our phone pages (lab test and homepage summaries), one row per store.';

alter table flowmerce.cro_site_check enable row level security;
revoke all on flowmerce.cro_site_check from public, anon, authenticated;
grant select, insert, update, delete on flowmerce.cro_site_check to service_role;

notify pgrst, 'reload schema';

commit;

-- ---------------------------------------------------------------- report: what is there now
select table_name as "table", count(*) as "columns"
from information_schema.columns
where table_schema = 'flowmerce' and table_name = 'cro_site_check'
group by table_name;
