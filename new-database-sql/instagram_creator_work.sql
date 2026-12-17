-- =====================================================================================
-- Flowmerce · new database · Instagram, part 2: creator research and barter gift rounds
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
--
-- Owner, 17 Dec 2026 (plan approved "as recommended": Flowmerce/docs/plans/instagram-creators.md). Needs
-- instagram_calendar.sql first. Adds TWO NEW tables and changes no existing row:
--   ig_creator   one row per Instagram account the team researches: fit, typed numbers, four gates (pass, fail or
--                not known), ratings 0-5 per criterion, the decision and the re-check date. Shared by both brands.
--   ig_collab    one row per barter gift round with one creator for one brand: dated stages (each can be skipped),
--                the owner, the gifted prints, the post, rights for ads, the tracking code and the gift's cost.
-- It also WIDENS three allowed-value lists of part 1's tables (drops each check and adds it back with more values;
-- nothing is renamed, no row changes):
--   ig_history.entity    + creator, collab
--   ig_list_item.kind    + niche, found_via, channel
--   ig_setting.key       + creator_scoring, creator_timings, creator_templates, creator_lists
-- No postal address and no phone number is ever stored (gifts go out through Amazon MCF, outside Flowmerce).
-- Until this file is run, Instagram > Creators and Collaborations say the tables are missing. Run it BEFORE
-- switching INSTAGRAM_CREATOR_WORK on.
-- Written 2026-12-17. Undo: instagram_creator_work_rollback.sql
-- =====================================================================================

begin;

create table if not exists flowmerce.ig_creator (
  id                 uuid primary key default gen_random_uuid(),
  workspace_id       uuid not null references flowmerce.workspace (id),
  handle             text not null check (handle ~ '^[a-z0-9._]{1,30}$'),
  display_name       text check (display_name is null or length(display_name) <= 60),
  region             text check (region is null or length(region) <= 60),
  brands             text not null default 'both' check (brands in ('ridhi', 'cpc', 'both')),
  niche_tags         jsonb not null default '[]' check (jsonb_typeof(niche_tags) = 'array'),
  found_via          text check (found_via is null or length(found_via) <= 40),
  contact_channel    text check (contact_channel is null or length(contact_channel) <= 40),
  contact_email      text check (contact_email is null or length(contact_email) <= 200),
  follows_us         boolean not null default false,
  is_customer        boolean not null default false,
  gates              jsonb not null default '{}' check (jsonb_typeof(gates) = 'object'),
  ratings            jsonb not null default '{}' check (jsonb_typeof(ratings) = 'object'),
  red_flag_ticks     jsonb not null default '[]' check (jsonb_typeof(red_flag_ticks) = 'array'),
  decision           text not null default 'found' check (decision in ('found', 'proceed', 'conditional', 'drop')),
  decision_note      text check (decision_note is null or length(decision_note) <= 500),
  recheck_on         date,
  do_not_work        boolean not null default false,
  do_not_work_reason text check (do_not_work_reason is null or length(do_not_work_reason) <= 300),
  followers          integer check (followers is null or followers >= 0),
  median_likes       integer check (median_likes is null or median_likes >= 0),
  median_comments    integer check (median_comments is null or median_comments >= 0),
  median_reel_views  integer check (median_reel_views is null or median_reel_views >= 0),
  sponsored_share    integer check (sponsored_share is null or sponsored_share between 0 and 100),
  past_partners      text check (past_partners is null or length(past_partners) <= 300),
  audience_us_share  integer check (audience_us_share is null or audience_us_share between 0 and 100),
  numbers_read_at    date,
  numbers_source     text not null default 'typed' check (numbers_source in ('typed', 'meta')),
  notes              text check (notes is null or length(notes) <= 2000),
  owner_id           uuid references flowmerce.auth (id) on delete set null,
  archived           boolean not null default false,
  version            integer not null default 1,
  created_by         text,
  created_at         timestamptz not null default now(),
  updated_by         text,
  updated_at         timestamptz not null default now()
);
create unique index if not exists ig_creator_handle on flowmerce.ig_creator (workspace_id, handle);
create index if not exists ig_creator_list on flowmerce.ig_creator (workspace_id, archived, updated_at desc);
comment on table flowmerce.ig_creator is
  'Flowmerce Instagram creators the team researches (part 2). handle = lower case, no @. gates = {gate: pass|fail|'
  'unknown}; ratings = {criterion: 0-5}, the score is worked out from the team''s weights, never stored; shares are '
  'whole percents. Forget deletes the row and its history for good; do_not_work keeps only handle, flag and reason.';

create table if not exists flowmerce.ig_collab (
  id                   uuid primary key default gen_random_uuid(),
  workspace_id         uuid not null references flowmerce.workspace (id),
  creator_id           uuid references flowmerce.ig_creator (id) on delete set null,
  store_id             uuid not null references flowmerce.store (id),
  round                integer not null default 1 check (round between 1 and 99),
  stage                text not null default 'shortlisted' check (length(stage) between 1 and 40),
  stages               jsonb not null default '{}' check (jsonb_typeof(stages) = 'object'),
  owner_id             uuid references flowmerce.auth (id) on delete set null,
  channel              text check (channel is null or length(channel) <= 40),
  products             jsonb not null default '[]' check (jsonb_typeof(products) = 'array'),
  gift_sent_on         date,
  content_due_on       date,
  posted_url           text check (posted_url is null or length(posted_url) <= 500),
  posted_format        text check (posted_format is null or length(posted_format) <= 60),
  disclosure_ok        boolean not null default false,
  partnership_label_ok boolean not null default false,
  not_posted_reason    text check (not_posted_reason is null or length(not_posted_reason) <= 300),
  reshare_post_id      uuid references flowmerce.ig_post (id) on delete set null,
  rights_until         date,
  ad_code_received     boolean not null default false,
  close_outcome        text check (close_outcome is null or close_outcome in ('repeat', 'one_off', 'do_not_work')),
  discount_code        text check (discount_code is null or discount_code ~ '^[A-Za-z0-9-]{2,40}$'),
  gift_cost_cents      integer check (gift_cost_cents is null or gift_cost_cents between 0 and 10000000),
  notes                text check (notes is null or length(notes) <= 2000),
  kept_code_orders     integer check (kept_code_orders is null or kept_code_orders >= 0),
  kept_code_net_cents  bigint,
  kept_currency        text check (kept_currency is null or length(kept_currency) <= 3),
  archived             boolean not null default false,
  version              integer not null default 1,
  created_by           text,
  created_at           timestamptz not null default now(),
  updated_by           text,
  updated_at           timestamptz not null default now()
);
create index if not exists ig_collab_store on flowmerce.ig_collab (store_id, archived, stage);
create index if not exists ig_collab_creator on flowmerce.ig_collab (creator_id);
create index if not exists ig_collab_gift on flowmerce.ig_collab (store_id, gift_sent_on);
comment on table flowmerce.ig_collab is
  'Flowmerce Instagram barter gift rounds (part 2): products for content, never money. stages = {stage: {on: date} or '
  '{skipped: true}}; stage = the latest dated one; gift_sent_on copies stages.gift_sent so results can ask by date; '
  'content_due_on empty = worked out from the team''s timings. creator_id empty = the creator was forgotten: the '
  'round keeps its results in kept_code_orders / kept_code_net_cents / kept_currency.';

-- Part 1's allowed values, widened (the names are Postgres's own for part 1's column checks).
alter table flowmerce.ig_history drop constraint if exists ig_history_entity_check;
alter table flowmerce.ig_history add constraint ig_history_entity_check
  check (entity in ('post', 'step', 'idea', 'list', 'setting', 'creator', 'collab'));
alter table flowmerce.ig_list_item drop constraint if exists ig_list_item_kind_check;
alter table flowmerce.ig_list_item add constraint ig_list_item_kind_check
  check (kind in ('purpose', 'pillar', 'format', 'niche', 'found_via', 'channel'));
alter table flowmerce.ig_setting drop constraint if exists ig_setting_key_check;
alter table flowmerce.ig_setting add constraint ig_setting_key_check
  check (key in ('lead_times', 'days_off', 'lists', 'creator_scoring', 'creator_timings', 'creator_templates',
                 'creator_lists'));

alter table flowmerce.ig_creator enable row level security;
alter table flowmerce.ig_collab  enable row level security;
revoke all on flowmerce.ig_creator, flowmerce.ig_collab from public, anon, authenticated;
grant select, insert, update, delete on flowmerce.ig_creator, flowmerce.ig_collab to service_role;

notify pgrst, 'reload schema';

commit;
