-- =====================================================================================
-- Flowmerce · new database · the claims each brand's ads may make (Ads > Rules, claims guard)
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
--
-- Why (owner, 17 Dec 2026; docs/plans/ads-claims-guard.md): before an ad text or brief goes out,
-- Flowmerce checks it against the live offer and the claims the owner has confirmed. Which claims
-- are confirmed is ticked on Ads > Rules, per brand, instead of being written into the code.
--
-- What it does, in one transaction (if any step fails, nothing at all is changed):
--   1. NEW column ads_offer_facts.claims: {claim key: true} for each claim confirmed for that
--      store, e.g. {"free_shipping": true}. Empty or missing = nothing beyond the always-allowed
--      product facts (100% cotton, hand block printed in Jaipur, ...) is confirmed, which is how
--      Flowmerce has judged words until now.
-- Changes no existing rows. The last statement shows what is there.
-- Written 2026-12-17. Undo: ads_claims_rollback.sql
-- =====================================================================================

begin;

alter table flowmerce.ads_offer_facts add column if not exists claims jsonb not null default '{}'::jsonb;
comment on column flowmerce.ads_offer_facts.claims is
  'Flowmerce Ads claims guard: {claim key: true} for each claim the owner confirmed for this store (Ads > Rules).';

notify pgrst, 'reload schema';

commit;

-- ---------------------------------------------------------------- report: what is there now
select column_name, data_type, column_default
from information_schema.columns
where table_schema = 'flowmerce' and table_name = 'ads_offer_facts'
order by ordinal_position;
