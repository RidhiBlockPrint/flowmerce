-- =====================================================================================
-- Flowmerce · new database · UNDO team_tasks.sql
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. One transaction: all or nothing.
--
-- Drops flowmerce.team_task, flowmerce.team_task_history and flowmerce.team_person with every row in them (the
-- tasks given from the CRO Action plan, their history and the team list). Change log lines and before/after checks
-- that Done already started stay (they live in cro_change_log and cro_experiment). Copy the rows out first if they
-- are wanted: select * from flowmerce.team_task; (and the other two). The Action plan then works as before 10 Dec
-- 2026, and Assign says the tables are missing. Switch CRO_TEAM_TASKS off first.
-- =====================================================================================

begin;

drop table if exists flowmerce.team_task_history;
drop table if exists flowmerce.team_task;
drop table if exists flowmerce.team_person;

notify pgrst, 'reload schema';

commit;
