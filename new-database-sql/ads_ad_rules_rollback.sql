-- =====================================================================================
-- Flowmerce · new database · UNDO of ads_ad_rules.sql (rules for specific ads)
-- Run only to take the feature away: switch ADS_AD_RULES off first. Deletes every rule for
-- specific ads (their history stays in the audit log). Safe to run more than once.
-- Written 2026-12-17.
-- =====================================================================================

begin;
drop table if exists flowmerce.ads_ad_rule;
notify pgrst, 'reload schema';
commit;

select count(*) as "ads_ad_rule tables left"
from information_schema.tables
where table_schema = 'flowmerce' and table_name = 'ads_ad_rule';
