-- =====================================================================================
-- Flowmerce · new database · UNDO cro_behaviour_daily.sql
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. One transaction: all or nothing.
--
-- Drops flowmerce.cro_behaviour_daily (every stored Clarity behaviour figure; Clarity cannot give old days
-- back) and flowmerce.cro_clarity_call (the call log). Nothing else is touched. Switch CRO_CLARITY_READ off
-- first, or the CRO job reports "failed" for the Clarity read each round.
-- =====================================================================================

begin;

drop table if exists flowmerce.cro_behaviour_daily;
drop table if exists flowmerce.cro_clarity_call;

notify pgrst, 'reload schema';

commit;
