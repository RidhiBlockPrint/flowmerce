-- =====================================================================================
-- Flowmerce · new database · UNDO of ads_claims.sql
-- Removes the confirmed claims column. Every claim then counts as not confirmed again, which is
-- how Flowmerce judged ad words before 17 Dec 2026. Switch ADS_CLAIMS_GUARD off first.
-- Written 2026-12-17.
-- =====================================================================================

begin;

alter table flowmerce.ads_offer_facts drop column if exists claims;

notify pgrst, 'reload schema';

commit;
