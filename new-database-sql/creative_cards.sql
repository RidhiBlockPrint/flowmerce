-- =====================================================================================
-- Flowmerce · new database · Creative Strategist > To make: the board's cards
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
--
-- Owner, 22 Dec 2026 (redesign step 3, part B; docs/plans/creative-winners-and-to-make.md). Two NEW tables; no existing
-- row is read or changed:
--   creative_card          one row per idea somebody started: its stage, its brief as it was when started, its words and
--                          who approved them, owner, due date, note, and the new ad when a person links it. Ideas that
--                          nobody started are worked out on the page and are not stored. No money figures are kept.
--   creative_card_history  who did what and when
-- The database holds the owner's rule too: a card in Making or Review has an owner and a due date.
-- Until this file is run the board shows the ideas and says that nothing can be started.
-- Security as for the other creative_* tables: row level security on, the server (service_role) only.
--
-- Written 2026-12-22. RUN on the live database (Ridhi Apps) 2026-12-22. Undo: creative_cards_rollback.sql
-- =====================================================================================

begin;

create table if not exists flowmerce.creative_card (
  id            uuid primary key default gen_random_uuid(),
  workspace_id  uuid not null references flowmerce.workspace (id),
  store_id      uuid not null references flowmerce.store (id),
  source        text not null check (source in ('version', 'concept', 'pack')),
  source_id     text not null check (length(source_id) between 1 and 100),   -- video:CR396-C, a saved idea's id, or the pack idea's fingerprint
  title         text not null check (length(title) between 1 and 300),
  stage         text not null default 'brief' check (stage in ('brief', 'making', 'review', 'dropped')),   -- Live is worked out: the ad is in Meta, or live_ad_id
  brief         jsonb not null check (jsonb_typeof(brief) = 'object'),
  words         text check (words is null or length(words) <= 4000),
  words_status  text not null default 'none' check (words_status in ('none', 'draft', 'approved')),
  words_by      text check (words_by is null or length(words_by) <= 200),
  approved_by   text check (approved_by is null or length(approved_by) <= 200),
  approved_at   timestamptz,
  owner_id      text check (owner_id is null or length(owner_id) <= 100),    -- flowmerce.auth id, or 'local' on a computer where nobody signs in
  owner_name    text check (owner_name is null or length(owner_name) <= 200),
  due_date      date,
  note          text check (note is null or length(note) <= 2000),
  live_ad_id    text check (live_ad_id is null or live_ad_id ~ '^[0-9]{1,30}$'),   -- ads_ad.external_id
  created_by    text not null default '' check (length(created_by) <= 200),
  created_at    timestamptz not null default now(),
  updated_by    text not null default '' check (length(updated_by) <= 200),
  updated_at    timestamptz not null default now(),
  constraint creative_card_one_per_idea unique (store_id, source, source_id),
  constraint creative_card_approved_has_approver check (
    words_status <> 'approved' or (words is not null and approved_by is not null and approved_at is not null)),
  constraint creative_card_making_is_ready check (
    stage not in ('making', 'review') or (owner_name is not null and due_date is not null))
);
create index if not exists creative_card_store_updated on flowmerce.creative_card (store_id, updated_at desc);
comment on table flowmerce.creative_card is
  'Flowmerce Creative Strategist > To make: one card per idea somebody started, with its brief as it was then.';

create table if not exists flowmerce.creative_card_history (
  id            bigint generated always as identity primary key,
  workspace_id  uuid not null references flowmerce.workspace (id),
  store_id      uuid not null references flowmerce.store (id),
  card_id       uuid not null references flowmerce.creative_card (id) on delete cascade,
  what          text not null check (length(what) <= 500),
  by_user       text not null default '' check (length(by_user) <= 200),
  at            timestamptz not null default now()
);
create index if not exists creative_card_history_card_at on flowmerce.creative_card_history (card_id, at desc);
comment on table flowmerce.creative_card_history is 'Flowmerce Creative Strategist > To make: every change of a card.';

alter table flowmerce.creative_card         enable row level security;
alter table flowmerce.creative_card_history enable row level security;
revoke all on flowmerce.creative_card, flowmerce.creative_card_history from public, anon, authenticated;
grant select, insert, update on flowmerce.creative_card to service_role;
grant select, insert on flowmerce.creative_card_history to service_role;

notify pgrst, 'reload schema';

commit;

-- ---------------------------------------------------------------- report: what is there now
select table_name as "table", count(*) as "columns"
from information_schema.columns
where table_schema = 'flowmerce' and table_name in ('creative_card', 'creative_card_history')
group by table_name
order by table_name;
