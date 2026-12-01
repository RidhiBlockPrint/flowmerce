-- =====================================================================================
-- Flowmerce · new database · columns and tables CRO, Ads and Creative need
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
--
-- Adds only what the new tables have no equivalent for (see NEW_DATABASE_COLUMNS_NEEDED.md, sections C-E).
-- Columns the new design already has under another name are NOT added twice.
--
-- On its own this does not make CRO, Ads or Creative work: the Flowmerce code still asks for the old tables
-- (cro.alerts, ads.daily, creative.concept, ...) and has to be switched to these new ones.
--
-- People: the new design keeps people as user ids (uuid), but Flowmerce writes names / e-mails, so the
-- "updated_by", "owner" and "by_user" columns added here are text.
--
-- What it does, all in one transaction (if any step fails, nothing at all is changed):
--   C. CRO       cro_alarm_rule +4, cro_alert +1, cro_change_log +1, cro_experiment +4 columns
--   D. Ads       ads_account +2, ads_campaign +3, ads_ad +5, ads_daily +3, fx_rate +1 columns;
--                NEW tables ads_action_status, ads_action_history
--   E. Creative  NEW table creative_concept
-- Changes no existing data. The last statement prints a short report.
-- Written 2026-11-27 from the API description, without SQL access: NOT yet run anywhere.
-- Undo: cro_ads_creative_columns_rollback.sql
-- =====================================================================================

begin;

-- ================================================================ C. CRO
alter table flowmerce.cro_alarm_rule
  add column if not exists product_keyword text,
  add column if not exists last_checked_at timestamptz,
  add column if not exists updated_by      text,
  add column if not exists updated_at      timestamptz not null default now();
comment on column flowmerce.cro_alarm_rule.product_keyword is 'Flowmerce CRO: the product words a product alarm watches (1-100 characters).';
comment on column flowmerce.cro_alarm_rule.last_checked_at is 'Flowmerce CRO: when the alarm was last checked.';
comment on column flowmerce.cro_alarm_rule.updated_by      is 'Flowmerce CRO: who last changed the rule (name or e-mail).';

alter table flowmerce.cro_alert
  add column if not exists period_date date;
comment on column flowmerce.cro_alert.period_date is 'Flowmerce CRO: the store-local day that dropped (conversion-rate alarm); empty for other kinds.';

alter table flowmerce.cro_change_log
  add column if not exists owner text;
comment on column flowmerce.cro_change_log.owner is 'Flowmerce CRO: who made the change on the store (name).';

alter table flowmerce.cro_experiment
  add column if not exists name       text,
  add column if not exists owner      text,
  add column if not exists rec_key    text,
  add column if not exists updated_at timestamptz not null default now();
comment on column flowmerce.cro_experiment.name    is 'Flowmerce CRO: the experiment''s name (1-200 characters).';
comment on column flowmerce.cro_experiment.owner   is 'Flowmerce CRO: who runs it (name).';
comment on column flowmerce.cro_experiment.rec_key is 'Flowmerce CRO: the key of the recommendation it came from (text key; recommendation_id is the uuid link).';

-- ================================================================ D. Ads
alter table flowmerce.ads_account
  add column if not exists last_full_at timestamptz,
  add column if not exists first_day    date;
comment on column flowmerce.ads_account.last_full_at is 'Flowmerce Ads: last full re-read (28 days + lifetime totals).';
comment on column flowmerce.ads_account.first_day    is 'Flowmerce Ads: the oldest day loaded.';

alter table flowmerce.ads_campaign
  add column if not exists src_created_at    timestamptz,
  add column if not exists budget_changed_at timestamptz,
  add column if not exists channel           text;
comment on column flowmerce.ads_campaign.src_created_at    is 'Flowmerce Ads: when the campaign was created on the ad platform.';
comment on column flowmerce.ads_campaign.budget_changed_at is 'Flowmerce Ads: the last budget change seen (activity log or a sync).';
comment on column flowmerce.ads_campaign.channel           is 'Flowmerce Ads (Google): campaign type: SEARCH, PERFORMANCE_MAX, DISPLAY, SHOPPING, VIDEO, DEMAND_GEN.';

alter table flowmerce.ads_ad
  add column if not exists post_id      text,
  add column if not exists lt_spend     numeric(14,2),
  add column if not exists lt_purchases numeric(12,2),
  add column if not exists lt_value     numeric(14,2),
  add column if not exists lt_at        timestamptz;
comment on column flowmerce.ads_ad.post_id      is 'Flowmerce Ads (Meta): the Facebook post; the same post in two campaigns is one creative.';
comment on column flowmerce.ads_ad.lt_spend     is 'Flowmerce Ads: lifetime spend, account currency (refreshed by the full re-read).';
comment on column flowmerce.ads_ad.lt_purchases is 'Flowmerce Ads: lifetime purchases.';
comment on column flowmerce.ads_ad.lt_value     is 'Flowmerce Ads: lifetime purchase value, account currency.';
comment on column flowmerce.ads_ad.lt_at        is 'Flowmerce Ads: when the lifetime totals were read.';

alter table flowmerce.ads_daily
  add column if not exists video_p95           bigint        not null default 0,
  add column if not exists video_plays         bigint        not null default 0,
  add column if not exists video_watch_seconds numeric(16,1) not null default 0;
comment on column flowmerce.ads_daily.video_p95           is 'Flowmerce Ads: video watched to 95%.';
comment on column flowmerce.ads_daily.video_plays         is 'Flowmerce Ads: video plays.';
comment on column flowmerce.ads_daily.video_watch_seconds is 'Flowmerce Ads: average watch time x plays, so days can be added up.';

alter table flowmerce.fx_rate
  add column if not exists created_at timestamptz not null default now();
comment on column flowmerce.fx_rate.created_at is 'When the rate was set.';

create table if not exists flowmerce.ads_action_status (
  workspace_id uuid not null references flowmerce.workspace (id),
  store_id     uuid not null references flowmerce.store (id),
  action_id    text not null check (length(action_id) between 1 and 200),
  status       text not null check (status in ('done', 'skipped')),
  updated_by   text,
  updated_at   timestamptz not null default now(),
  primary key (store_id, action_id)
);
comment on table flowmerce.ads_action_status is
  'Flowmerce Ads: suggestions the team marked done or skipped. A suggestion without a row is open.';

create table if not exists flowmerce.ads_action_history (
  id           bigint generated always as identity primary key,
  workspace_id uuid not null references flowmerce.workspace (id),
  store_id     uuid not null references flowmerce.store (id),
  action_id    text not null,
  title        text not null default '',
  grp          text not null default '',
  status       text not null check (status in ('open', 'done', 'skipped')),
  by_user      text,
  at           timestamptz not null default now()
);
create index if not exists ads_action_history_store_at on flowmerce.ads_action_history (store_id, at desc);
comment on table flowmerce.ads_action_history is 'Flowmerce Ads: the history of the team''s done / skipped / reopened marks.';

-- ================================================================ E. Creative
create table if not exists flowmerce.creative_concept (
  id            uuid primary key default gen_random_uuid(),
  workspace_id  uuid not null references flowmerce.workspace (id),
  store_id      uuid not null references flowmerce.store (id),
  title         text not null check (length(btrim(title)) between 1 and 300),
  hook          text check (hook is null or length(hook) <= 500),
  angle         text check (angle is null or length(angle) <= 500),
  message       text check (message is null or length(message) <= 1000),
  offer         text check (offer is null or length(offer) <= 500),
  funnel_stage  text not null default 'tof' check (funnel_stage in ('tof', 'mof', 'bof')),
  persona       text check (persona is null or length(persona) <= 300),
  insight_id    uuid,                                   -- the finding it came from (no link: no insight table yet)
  evidence      jsonb not null default '[]'::jsonb,
  origin        text not null default 'ai' check (origin in ('ai', 'human', 'mixed')),
  status        text not null default 'idea'
                check (status in ('idea', 'approved', 'in_production', 'live', 'retired', 'rejected')),
  created_by    text,
  created_at    timestamptz not null default now(),
  updated_at    timestamptz not null default now()
);
create index if not exists creative_concept_store_created on flowmerce.creative_concept (store_id, created_at desc);
comment on table flowmerce.creative_concept is 'Flowmerce Creative Strategist: creative concepts (AI or team written).';

-- ================================================================ security for the new tables (as for the rest)
alter table flowmerce.ads_action_status  enable row level security;
alter table flowmerce.ads_action_history enable row level security;
alter table flowmerce.creative_concept   enable row level security;
revoke all on flowmerce.ads_action_status, flowmerce.ads_action_history, flowmerce.creative_concept
  from public, anon, authenticated;
grant select, insert, update, delete
  on flowmerce.ads_action_status, flowmerce.ads_action_history, flowmerce.creative_concept to service_role;

notify pgrst, 'reload schema';

commit;

-- ---------------------------------------------------------------- report: what is there now
select t.table_name as "table", count(*) as "columns Flowmerce added", string_agg(t.column_name, ', ' order by t.column_name) as "which"
from information_schema.columns t
where t.table_schema = 'flowmerce'
  and (t.table_name, t.column_name) in (
    ('cro_alarm_rule', 'product_keyword'), ('cro_alarm_rule', 'last_checked_at'), ('cro_alarm_rule', 'updated_by'), ('cro_alarm_rule', 'updated_at'),
    ('cro_alert', 'period_date'), ('cro_change_log', 'owner'),
    ('cro_experiment', 'name'), ('cro_experiment', 'owner'), ('cro_experiment', 'rec_key'), ('cro_experiment', 'updated_at'),
    ('ads_account', 'last_full_at'), ('ads_account', 'first_day'),
    ('ads_campaign', 'src_created_at'), ('ads_campaign', 'budget_changed_at'), ('ads_campaign', 'channel'),
    ('ads_ad', 'post_id'), ('ads_ad', 'lt_spend'), ('ads_ad', 'lt_purchases'), ('ads_ad', 'lt_value'), ('ads_ad', 'lt_at'),
    ('ads_daily', 'video_p95'), ('ads_daily', 'video_plays'), ('ads_daily', 'video_watch_seconds'),
    ('fx_rate', 'created_at'))
group by t.table_name
union all
select table_name, null, 'new table'
from information_schema.tables
where table_schema = 'flowmerce' and table_name in ('ads_action_status', 'ads_action_history', 'creative_concept')
order by 1;
