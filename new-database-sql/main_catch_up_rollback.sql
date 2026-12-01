-- =====================================================================================
-- Flowmerce · new database · UNDO main_catch_up.sql
-- Removes only what main_catch_up.sql added. Anything saved in these tables or columns is lost.
-- =====================================================================================

-- ads_save_ads goes back to the version in ads_functions.sql: run that file again after this one
-- (the ad text already saved in ads_creative stays; nothing reads it then).

begin;

drop table if exists flowmerce.amazon_mcf_aftn;

alter table flowmerce.cro_recommendation drop constraint if exists cro_recommendation_owner_len;
alter table flowmerce.cro_recommendation drop column if exists due_date;
alter table flowmerce.cro_recommendation drop column if exists owner;

notify pgrst, 'reload schema';

commit;
