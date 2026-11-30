-- =====================================================================================
-- Flowmerce · new database · UNDO cro_experiment_aov.sql
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. One transaction: all or nothing.
--
-- Puts back the original check on cro_experiment.primary_metric (without 'aov').
-- It stops without changing anything if an "Average order value" experiment is already saved:
-- the old rule would refuse that row. Delete or change those experiments first (CRO page ->
-- Experiments), then run this again.
-- =====================================================================================

begin;

do $$
begin
  if exists (select 1 from flowmerce.cro_experiment where primary_metric = 'aov') then
    raise exception 'Undo stopped: % experiment(s) measure average order value (aov). Delete or change them first.',
      (select count(*) from flowmerce.cro_experiment where primary_metric = 'aov');
  end if;
end $$;

alter table flowmerce.cro_experiment
  drop constraint if exists cro_experiment_primary_metric_check;
alter table flowmerce.cro_experiment
  add constraint cro_experiment_primary_metric_check
  check (primary_metric in ('atc_rate', 'checkout_rate', 'conversion_rate', 'revenue_per_session', 'bounce_rate'));

commit;

notify pgrst, 'reload schema';

select conname, pg_get_constraintdef(oid) as rule
from pg_constraint
where conrelid = 'flowmerce.cro_experiment'::regclass and conname = 'cro_experiment_primary_metric_check';
