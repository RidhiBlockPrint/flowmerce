-- =====================================================================================
-- Flowmerce · new database · Ads > Rules: rules for specific ads
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
--
-- Why (owner, 17 Dec 2026, docs/plans/ads-ad-rules.md): besides the brand's rules, the team keeps
-- rules for one ad, an ad set, a campaign or a product line: their own numbers (test spend, stop
-- and scale ROAS, budget steps and so on) and/or their own conditions ("spend over the last 3 days
-- above $50 and no purchase: stop"). Flowmerce only suggests; it never changes anything in Meta.
--
-- What it does, all in one transaction (if any step fails, nothing at all is changed):
--   1. NEW table flowmerce.ads_ad_rule, one row per rule (history goes to the audit log).
--   2. Row level security on, readable and writable by the server only.
-- Changes no existing table. Until this file is run, the "Rules for specific ads" card says to
-- run it, and no rule is used. The last statement shows the table's columns.
-- Written 2026-12-17. Undo: ads_ad_rules_rollback.sql
-- =====================================================================================

begin;

create table if not exists flowmerce.ads_ad_rule (
  id           uuid primary key default gen_random_uuid(),
  workspace_id uuid not null references flowmerce.workspace (id),
  store_id     uuid not null references flowmerce.store (id),
  name         text not null check (length(name) between 1 and 80),
  scope_kind   text not null check (scope_kind in ('ad', 'ad_set', 'campaign', 'line')),
  scope_id     text not null check (length(scope_id) between 1 and 100),
  scope_label  text check (scope_label is null or length(scope_label) <= 300),
  numbers      jsonb not null default '{}'::jsonb,
  conditions   jsonb not null default '[]'::jsonb,
  action       text check (action is null or action in ('stop', 'lower', 'raise', 'look', 'fix')),
  note         text check (note is null or length(note) <= 300),
  enabled      boolean not null default true,
  updated_by   text,
  updated_at   timestamptz not null default now(),
  created_at   timestamptz not null default now()
);
create index if not exists ads_ad_rule_store on flowmerce.ads_ad_rule (store_id);
comment on table flowmerce.ads_ad_rule is
  'Flowmerce Ads > Rules: rules for one ad, ad set, campaign or product line (scope_kind + scope_id); numbers override the brand rules, conditions + action make Today and Checks cards.';

alter table flowmerce.ads_ad_rule enable row level security;
revoke all on flowmerce.ads_ad_rule from public, anon, authenticated;
grant select, insert, update, delete on flowmerce.ads_ad_rule to service_role;

notify pgrst, 'reload schema';

commit;

-- ---------------------------------------------------------------- report: what is there now
select column_name::text as "column", data_type::text as type, column_default::text as "default"
from information_schema.columns
where table_schema = 'flowmerce' and table_name = 'ads_ad_rule'
order by ordinal_position;
