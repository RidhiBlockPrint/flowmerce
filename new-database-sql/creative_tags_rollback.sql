-- =====================================================================================
-- Flowmerce · new database · UNDO creative_tags.sql
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. One transaction: all or nothing.
--
-- Drops the six Creative tables that file added. Anything stored in them since is LOST: every product and
-- ad tag (Claude's and the team's), the season calendar, the rules, the collections and the designer briefs.
-- creative_concept (from cro_ads_creative_columns.sql) and every other table are not touched.
-- =====================================================================================

begin;

drop table if exists flowmerce.creative_brief;
drop table if exists flowmerce.creative_collection;
drop table if exists flowmerce.creative_rule;
drop table if exists flowmerce.creative_season;
drop table if exists flowmerce.creative_ad_tag;
drop table if exists flowmerce.creative_product;
drop function if exists flowmerce.creative_touch_updated_at();

notify pgrst, 'reload schema';

commit;

select 'Creative tag tables removed' as result;
