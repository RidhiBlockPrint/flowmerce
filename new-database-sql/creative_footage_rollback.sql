-- =====================================================================================
-- Flowmerce · new database · UNDO creative_footage.sql
-- Removes the four columns WITH which files and products were chosen on briefs. The files stay in Dropbox and the
-- products in Shopify. Switch CREATIVE_FOOTAGE off first.
-- Written 2026-12-22.
-- =====================================================================================

begin;
alter table flowmerce.creative_card
  drop column if exists footage,
  drop column if exists product_handle;
alter table flowmerce.creative_product
  drop column if exists facts,
  drop column if exists facts_at;
notify pgrst, 'reload schema';
commit;
