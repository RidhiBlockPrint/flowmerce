-- =====================================================================================
-- Flowmerce · new database · Ads > Tests and the media buyer's plan: the team's status on each item, and the live
-- offer facts
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
--
-- Adds three NEW tables and changes no existing data (owner, 9 Dec 2026, Phase 1 of the media buyer's sheets;
-- widened 10 Dec 2026 for the plan's Fix old text, Re-tests and Stop losing ads pages):
--   ads_work_item          one row per item the team works on: its status (To do / In progress / Done / Skipped),
--                          owner, due date, a note, for a launch the scaling campaign winners move to, and for an
--                          old-text fix the new primary text
--   ads_work_item_history  who changed what and when, newest first
--   ads_offer_facts        one row per store: the live offer, the old sale codes and whether they still work
-- An item without a row is "To do". Until this file is run, the Tests page still shows every figure and says that
-- saving is not ready.
-- Written 2026-12-09, widened 2026-12-10, run in the ERP database by the owner on 2026-12-10.
-- Undo: ads_work_items_rollback.sql
-- =====================================================================================

begin;

create table if not exists flowmerce.ads_work_item (
  workspace_id uuid not null references flowmerce.workspace (id),
  store_id     uuid not null references flowmerce.store (id),
  item_id      text not null check (length(item_id) between 1 and 200),
  kind         text not null check (kind in ('launch', 'copy_test', 'audience_test', 'fix_text', 'retest', 'stop_loser')),
  status       text not null default 'todo' check (status in ('todo', 'in_progress', 'done', 'skipped')),
  owner        text check (owner is null or length(owner) <= 100),
  due_date     date,
  note         text check (note is null or length(note) <= 2000),
  target       text check (target is null or length(target) <= 200),
  new_text     text check (new_text is null or length(new_text) <= 2000),
  updated_by   text,
  updated_at   timestamptz not null default now(),
  primary key (store_id, item_id)
);
comment on table flowmerce.ads_work_item is
  'Flowmerce Ads > Tests: the team''s status, owner, due date and note per item; target = the scaling campaign id a launch sends winners to.';

create table if not exists flowmerce.ads_work_item_history (
  id           bigint generated always as identity primary key,
  workspace_id uuid not null references flowmerce.workspace (id),
  store_id     uuid not null references flowmerce.store (id),
  item_id      text not null,
  kind         text not null,
  status       text not null,
  owner        text,
  due_date     date,
  note         text,
  target       text,
  new_text     text,
  by_user      text,
  at           timestamptz not null default now()
);
create index if not exists ads_work_item_history_store_at on flowmerce.ads_work_item_history (store_id, at desc);
comment on table flowmerce.ads_work_item_history is 'Flowmerce Ads > Tests: every change to an item, newest first.';

-- Where the 9 Dec version already made the tables, "create table if not exists" skipped them: bring them up to the
-- 10 Dec shape (each line changes nothing when it is already there).
alter table flowmerce.ads_work_item add column if not exists new_text text
  check (new_text is null or length(new_text) <= 2000);
alter table flowmerce.ads_work_item_history add column if not exists new_text text;
alter table flowmerce.ads_work_item drop constraint if exists ads_work_item_kind_check;
alter table flowmerce.ads_work_item add constraint ads_work_item_kind_check
  check (kind in ('launch', 'copy_test', 'audience_test', 'fix_text', 'retest', 'stop_loser'));

create table if not exists flowmerce.ads_offer_facts (
  workspace_id   uuid not null references flowmerce.workspace (id),
  store_id       uuid primary key references flowmerce.store (id),
  live_offer     text check (live_offer is null or length(live_offer) <= 200),
  old_codes      text check (old_codes is null or length(old_codes) <= 200),
  old_codes_work boolean,
  updated_by     text,
  updated_at     timestamptz not null default now()
);
comment on table flowmerce.ads_offer_facts is
  'Flowmerce Ads plan: the live offer in words, the old sale codes (comma-separated) and whether they still work (null = not known).';

alter table flowmerce.ads_work_item         enable row level security;
alter table flowmerce.ads_work_item_history enable row level security;
alter table flowmerce.ads_offer_facts       enable row level security;
revoke all on flowmerce.ads_work_item, flowmerce.ads_work_item_history, flowmerce.ads_offer_facts from public, anon, authenticated;
grant select, insert, update, delete on flowmerce.ads_work_item, flowmerce.ads_work_item_history, flowmerce.ads_offer_facts to service_role;

notify pgrst, 'reload schema';

commit;

-- ---------------------------------------------------------------- report: what is there now
select table_name as "table", count(*) as "columns"
from information_schema.columns
where table_schema = 'flowmerce' and table_name in ('ads_work_item', 'ads_work_item_history', 'ads_offer_facts')
group by table_name
order by table_name;
