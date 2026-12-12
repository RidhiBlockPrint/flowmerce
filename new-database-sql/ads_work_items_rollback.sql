-- =====================================================================================
-- Flowmerce · new database · UNDO ads_work_items.sql
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. One transaction: all or nothing.
--
-- Drops flowmerce.ads_work_item, flowmerce.ads_work_item_history and flowmerce.ads_offer_facts with every row in
-- them (the team's status, owners, due dates, notes and new texts on Ads > Tests and the plan pages, their history,
-- and the live offer facts). Nothing else is touched. The pages then show their figures again but say saving is not
-- ready.
-- =====================================================================================

begin;

drop table if exists flowmerce.ads_offer_facts;
drop table if exists flowmerce.ads_work_item_history;
drop table if exists flowmerce.ads_work_item;

notify pgrst, 'reload schema';

commit;
