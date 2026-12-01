-- =====================================================================================
-- Flowmerce · new database · let CRO experiments measure "Average order value"
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
--
-- Why: Flowmerce's CRO page offers four experiment metrics: conversion rate, added-to-cart rate,
-- bounce rate and average order value. The new table flowmerce.cro_experiment only accepts
-- atc_rate, checkout_rate, conversion_rate, revenue_per_session and bounce_rate, so saving an
-- "Average order value" experiment is refused. (Added-to-cart rate is saved as atc_rate; nothing to
-- add for that one.)
--
-- What it does, in one transaction: replaces the check on cro_experiment.primary_metric with the
-- same list plus 'aov'. Changes no rows. The last statement shows the new rule.
-- Written 2026-11-27 (CRO move to the new database). Undo: cro_experiment_aov_rollback.sql
-- =====================================================================================

begin;

alter table flowmerce.cro_experiment
  drop constraint if exists cro_experiment_primary_metric_check;
alter table flowmerce.cro_experiment
  add constraint cro_experiment_primary_metric_check
  check (primary_metric in ('atc_rate', 'checkout_rate', 'conversion_rate', 'revenue_per_session', 'bounce_rate',
                            'aov'));

commit;

notify pgrst, 'reload schema';

select conname, pg_get_constraintdef(oid) as rule
from pg_constraint
where conrelid = 'flowmerce.cro_experiment'::regclass and conname = 'cro_experiment_primary_metric_check';
