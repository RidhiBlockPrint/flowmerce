-- =====================================================================================
-- Flowmerce · new database · Creative Strategist: the offer and audience of our own ads
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
--
-- Owner, 22 Dec 2026 (Creative redesign, step 2 "fix the tags").
-- Adds two optional columns to flowmerce.creative_ad_tag and changes no existing row:
--   offer      the deal the ad makes, in the same words as Competitor ads
--   audience   who the ad speaks to
-- Run this BEFORE switching CREATIVE_TAG_DETAILS on: without the columns, saving tags says this file is missing.
--
-- Written 2026-12-22. Undo: creative_tag_details_rollback.sql
-- =====================================================================================

begin;

alter table flowmerce.creative_ad_tag add column if not exists offer text;
alter table flowmerce.creative_ad_tag add column if not exists audience text;

alter table flowmerce.creative_ad_tag drop constraint if exists creative_ad_tag_offer_check;
alter table flowmerce.creative_ad_tag add constraint creative_ad_tag_offer_check
  check (offer is null or offer in ('percent_off','money_off','free_shipping','gift_or_bundle','buy_one_get_one',
                                    'no_offer','other'));
alter table flowmerce.creative_ad_tag drop constraint if exists creative_ad_tag_audience_check;
alter table flowmerce.creative_ad_tag add constraint creative_ad_tag_audience_check
  check (audience is null or audience in ('host','gift_buyer','home_decorator','new_home','existing_customer','everyone'));

notify pgrst, 'reload schema';

commit;

-- ---------------------------------------------------------------- report: what is there now
select count(*) as "tagged ads", count(offer) as "with an offer", count(audience) as "with an audience"
from flowmerce.creative_ad_tag;
