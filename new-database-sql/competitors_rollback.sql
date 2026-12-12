-- =====================================================================================
-- Flowmerce · new database · UNDO competitors.sql
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. One transaction: all or nothing.
--
-- First switch CRO_COMPETITORS and CREATIVE_COMPETITOR_ADS off (and restart the app), or the CRO job reports "failed"
-- for the speed read each round and the two tabs show "a table is missing".
-- ALSO FIRST: put the code back without the three new hook types (Flowmerce/src/flowmerce/modules/creative/taxonomy.py:
-- price_and_value, table_hosting, mix_and_match) and restart. No switch hides them: while the code still offers them,
-- Claude's ad tagger may pick one, and after this file runs the database refuses that tag save (money spent, tag lost).
--
-- Drops the competitor list, every stored CrUX speed row and check, and the Competitor ads log (Google keeps about
-- 25-40 weeks of speed history, so speed rows can be read again; the ads log and the list edits cannot).
-- Our own ad tags that use one of the three playbook hook types become 'other', then the old hook-type check returns.
-- Not done here: the screenshot bucket. Supabase does not let SQL delete stored files: open Supabase → Storage →
-- competitor-ads, empty it, then delete the bucket.
-- =====================================================================================

begin;

drop table if exists flowmerce.creative_competitor_ad;
drop table if exists flowmerce.competitor_speed_check;
drop table if exists flowmerce.competitor_speed_weekly;
drop table if exists flowmerce.competitor;

update flowmerce.creative_ad_tag set hook_type = 'other'
where hook_type in ('price_and_value', 'table_hosting', 'mix_and_match');
alter table flowmerce.creative_ad_tag drop constraint if exists creative_ad_tag_hook_type_check;
alter table flowmerce.creative_ad_tag add constraint creative_ad_tag_hook_type_check
  check (hook_type in ('problem_solution','craft_story','social_proof','offer_discount','gift_idea','seasonal_moment',
                       'question','before_after','product_feature','aesthetic_mood','other'));

notify pgrst, 'reload schema';

commit;
