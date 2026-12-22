-- =====================================================================================
-- Flowmerce · new database · UNDO instagram_final_pack.sql
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. One transaction: all or nothing.
--
-- Removes the final packs Flowmerce wrote and the Amazon addresses the team pasted. The posts stay, with the caption,
-- hashtags, alt text and audio in their boxes. Switch INSTAGRAM_CONTENT_ENGINE off first, and look at what will be lost:
--   select state, count(*), sum(cost_usd) from flowmerce.ig_pack group by 1;
--   select store_id, handle, url from flowmerce.ig_amazon_link;
-- =====================================================================================

begin;

drop view if exists flowmerce.ig_amazon_listing;
drop table if exists flowmerce.ig_amazon_link;
drop table if exists flowmerce.ig_pack;

notify pgrst, 'reload schema';

commit;
