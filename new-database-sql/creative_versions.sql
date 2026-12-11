-- =====================================================================================
-- Flowmerce · new database · Creative Strategist > Video briefs and Static briefs: one row per file to make
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
--
-- Adds two NEW tables and changes no existing data (owner, 9 Dec 2026, Phase 2 of the media buyer's sheets):
--   creative_version          one row per new video or static to make from a winning ad (e.g. video:CR396-C):
--                             its status (To do / In progress / Done / Uploaded to Meta), owner, due date, note,
--                             and its exact words: drafted by Claude or typed by a person, then approved by a person
--   creative_version_history  who changed what and when, newest first
-- A version without a row is "To do" with no words yet. Until this file is run, both brief pages still show every
-- winner and version and say that saving (and drafting words) is not ready.
-- Written 2026-12-09, not yet run anywhere. Undo: creative_versions_rollback.sql
-- =====================================================================================

begin;

create table if not exists flowmerce.creative_version (
  workspace_id  uuid not null references flowmerce.workspace (id),
  store_id      uuid not null references flowmerce.store (id),
  item_id       text not null check (item_id ~ '^(video|static):[A-Za-z0-9/_-]{1,80}$'),
  kind          text not null check (kind in ('video', 'static')),
  status        text check (status is null or status in ('todo', 'in_progress', 'done', 'uploaded')),  -- null: not set yet (the page shows To do, or Uploaded to Meta when the version is already in Meta)
  owner         text check (owner is null or length(owner) <= 100),
  due_date      date,
  note          text check (note is null or length(note) <= 2000),
  words         text check (words is null or length(words) <= 4000),
  words_status  text not null default 'none' check (words_status in ('none', 'draft', 'approved')),
  words_by      text check (words_by is null or length(words_by) <= 100),   -- 'claude' or the person who typed them
  approved_by   text,
  approved_at   timestamptz,
  updated_by    text,
  updated_at    timestamptz not null default now(),
  primary key (store_id, item_id),
  constraint creative_version_approved_has_approver check (
    words_status <> 'approved' or (approved_by is not null and approved_at is not null))
);
comment on table flowmerce.creative_version is
  'Flowmerce Creative Strategist > Video and Static briefs: the team''s status and the approved exact words per version to make.';

create table if not exists flowmerce.creative_version_history (
  id            bigint generated always as identity primary key,
  workspace_id  uuid not null references flowmerce.workspace (id),
  store_id      uuid not null references flowmerce.store (id),
  item_id       text not null,
  kind          text not null,
  status        text,
  owner         text,
  due_date      date,
  note          text,
  words         text,
  words_status  text not null,
  by_user       text,
  at            timestamptz not null default now()
);
create index if not exists creative_version_history_store_at on flowmerce.creative_version_history (store_id, at desc);
comment on table flowmerce.creative_version_history is 'Flowmerce Creative Strategist briefs: every change to a version, newest first.';

alter table flowmerce.creative_version         enable row level security;
alter table flowmerce.creative_version_history enable row level security;
revoke all on flowmerce.creative_version, flowmerce.creative_version_history from public, anon, authenticated;
grant select, insert, update, delete on flowmerce.creative_version, flowmerce.creative_version_history to service_role;

notify pgrst, 'reload schema';

commit;

-- ---------------------------------------------------------------- report: what is there now
select table_name as "table", count(*) as "columns"
from information_schema.columns
where table_schema = 'flowmerce' and table_name in ('creative_version', 'creative_version_history')
group by table_name
order by table_name;
