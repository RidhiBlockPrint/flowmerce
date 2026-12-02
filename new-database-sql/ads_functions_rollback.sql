-- =====================================================================================
-- Flowmerce · new database · UNDO ads_functions.sql
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. One transaction: all or nothing.
--
-- Drops the Ads functions that file added and the table ads_google_item_daily WITH ALL ITS ROWS
-- (Google's daily figures per campaign, ad group, search term, keyword and product). Removes the
-- starting rupee rate that file added, unless it was changed since.
-- NOT touched: the rows Flowmerce saved through those functions in the new design's own tables
-- (ads_account, ads_campaign, ads_group, ads_ad, ads_creative, ads_daily, sync_run, connection).
-- The Ads page in Flowmerce stops working on the new database after this.
-- =====================================================================================

begin;

drop function if exists flowmerce.ads_begin_sync(uuid);
drop function if exists flowmerce.ads_end_sync(uuid, boolean, text, boolean, date, integer);
drop function if exists flowmerce.ads_save_campaigns(uuid, jsonb);
drop function if exists flowmerce.ads_save_groups(uuid, jsonb);
drop function if exists flowmerce.ads_save_ads(uuid, jsonb);
drop function if exists flowmerce.ads_save_lifetime(uuid, timestamptz, jsonb);
drop function if exists flowmerce.ads_replace_daily(uuid, date, date, jsonb);
drop function if exists flowmerce.ads_account_days(uuid, date, date);
drop function if exists flowmerce.ads_ad_windows(uuid, date, date, date, date);
drop function if exists flowmerce.ads_store_days(text, text, date, date, numeric);
drop function if exists flowmerce.ads_g_replace(uuid, text, date, date, jsonb);
drop function if exists flowmerce.ads_g_days(uuid, date, date);
drop function if exists flowmerce.ads_g_sum(uuid, text, date, date);
drop function if exists flowmerce.ads_rate_on(uuid, text, date);

drop table if exists flowmerce.ads_google_item_daily;

delete from flowmerce.fx_rate
where from_currency = 'USD' and to_currency = 'INR' and valid_from = date '2000-01-01' and rate = 88
  and note = 'Starting rate (Daily sheet, 24 Oct 2026), as in the old database';

notify pgrst, 'reload schema';

commit;

select count(*) as "Ads functions still there"
from pg_proc
where pronamespace = 'flowmerce'::regnamespace and proname like 'ads\_%'
  and proname in ('ads_rate_on', 'ads_begin_sync', 'ads_end_sync', 'ads_save_campaigns', 'ads_save_groups',
                  'ads_save_ads', 'ads_save_lifetime', 'ads_replace_daily', 'ads_account_days', 'ads_ad_windows',
                  'ads_store_days', 'ads_g_replace', 'ads_g_days', 'ads_g_sum');
