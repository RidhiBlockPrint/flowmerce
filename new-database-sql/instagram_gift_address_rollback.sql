-- =====================================================================================
-- Flowmerce · new database · UNDO instagram_gift_address.sql
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run.
--
-- Removes every address link and every received (encrypted) address: creators then have to send theirs again. Gift orders
-- are not touched. First switch INSTAGRAM_GIFT_ADDRESS_LINK off. No backup is needed: an address is only kept until its
-- gift is with Amazon.
-- =====================================================================================

begin;
drop table if exists flowmerce.ig_gift_address;
notify pgrst, 'reload schema';
commit;
