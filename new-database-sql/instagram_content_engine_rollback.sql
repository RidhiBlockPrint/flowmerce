-- =====================================================================================
-- Flowmerce · new database · UNDO instagram_content_engine.sql
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. One transaction: all or nothing.
--
-- Removes the weekly research and what Flowmerce wrote about its ideas. Posts made from approved ideas stay (their
-- notes hold the idea's words). The ideas themselves stay stored but are shown nowhere: the idea bank leaves out
-- every idea whose source is Flowmerce (to show one there, set its source to 'team'). Switch INSTAGRAM_CONTENT_ENGINE off first, and look at what will be lost:
--   select engine_state, count(*) from flowmerce.ig_idea where engine_state is not null group by 1;
--   select week, state, cost_usd from flowmerce.ig_research order by week;
-- =====================================================================================

begin;

drop index if exists flowmerce.ig_idea_engine;
alter table flowmerce.ig_idea drop constraint if exists ig_idea_post_fk;
alter table flowmerce.ig_idea drop constraint if exists ig_idea_sources_check;
alter table flowmerce.ig_idea drop constraint if exists ig_idea_engine_text_check;
alter table flowmerce.ig_idea drop constraint if exists ig_idea_engine_state_check;
alter table flowmerce.ig_idea
  drop column if exists engine_state, drop column if exists week, drop column if exists who_for,
  drop column if exists why_now, drop column if exists pattern, drop column if exists difference,
  drop column if exists own_figure, drop column if exists sources, drop column if exists suggestion,
  drop column if exists pass_reason, drop column if exists proposed_day, drop column if exists post_id;
drop table if exists flowmerce.ig_research;

notify pgrst, 'reload schema';

commit;
