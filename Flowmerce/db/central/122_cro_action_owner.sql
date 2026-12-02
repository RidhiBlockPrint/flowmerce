-- =====================================================================================
-- Flowmerce central database · 122 · CRO: who does each action, and by when
-- Safe to run more than once. Needs 114 (cro.recommendation_status). Never writes ops.*, seo.* or public.*.
--
--   cro.recommendation_status + owner     a team or role name typed by the team ("Design team", "Ads")
--                             + due_date  the day the action should be live
--
-- The CRO page keeps working before this file is run: owners and due dates simply cannot be saved
-- yet, and the page says which file to run. No personal data: owner is free text for a team or role.
-- =====================================================================================

alter table cro.recommendation_status add column if not exists owner text
  check (owner is null or length(owner) <= 200);
alter table cro.recommendation_status add column if not exists due_date date;
comment on column cro.recommendation_status.owner is 'Team or role that does this action (free text, no personal data).';
comment on column cro.recommendation_status.due_date is 'The day this action should be live; past it and not done = overdue.';
