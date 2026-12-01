-- =====================================================================================
-- Flowmerce · new database · UNDO amazon_tracking.sql
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. One transaction: all or nothing.
--
--   * drops the view flowmerce.amazon_mcf_packages
--   * drops the column flowmerce.mcf_sheet_row.last_scan_at (the scan times copied into it are lost)
--   * drops the unique key mcf_sheet_row_store_mcf_parcel_key, only if amazon_tracking.sql created it
--     (a key with another name, made by whoever built the database, is left alone)
--
-- Rows Flowmerce copied into mcf_sheet_row are KEPT. To remove them as well, run separately:
--   delete from flowmerce.mcf_sheet_row;
-- =====================================================================================

begin;

drop view if exists flowmerce.amazon_mcf_packages;
alter table flowmerce.mcf_sheet_row drop column if exists last_scan_at;
drop index if exists flowmerce.mcf_sheet_row_store_mcf_parcel_key;

notify pgrst, 'reload schema';

commit;

select 'amazon tracking changes undone (copied rows kept)' as result;
