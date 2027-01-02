-- =====================================================================================
-- Flowmerce · new database · make way for creative_tags.sql (run THIS first, then creative_tags.sql)
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
--
-- Why (1 Dec 2026): two versions of Creative Strategist on the new database were written the same day. The code kept
-- on GitHub (commit 8568fef, merged in 510838e) uses the tables of creative_tags.sql. The earlier main_catch_up.sql
-- had already created some Creative tables in another shape:
--   creative_ad_tag       ad_id is a uuid here; the kept code saves Meta's ad id (text)            -> drop, recreate
--   creative_brief        uuid id + store columns here; the kept code uses a bigint id, no store   -> drop, recreate
--   creative_product_tag  not used by the kept code (it uses creative_product)                     -> drop
--   creative_season, creative_rule   same shape in both versions                                   -> kept, with rows
-- The three dropped tables were EMPTY when checked (1 Dec 2026, 16:30 IST). This file refuses to run (and changes
-- nothing) if any of them has a row by now.
-- Then run creative_tags.sql: it creates creative_product, creative_ad_tag, creative_collection and creative_brief in
-- the kept shape, and leaves creative_season and creative_rule (and their rows) as they are.
-- =====================================================================================

begin;

do $$
declare
  t text;
  n bigint;
begin
  foreach t in array array['creative_product_tag', 'creative_ad_tag', 'creative_brief'] loop
    if to_regclass('flowmerce.' || t) is not null then
      execute format('select count(*) from flowmerce.%I', t) into n;
      if n > 0 then
        raise exception 'flowmerce.% has % rows: not dropped. Nothing was changed; ask before going on.', t, n;
      end if;
    end if;
  end loop;
end $$;

drop table if exists flowmerce.creative_product_tag;
drop table if exists flowmerce.creative_ad_tag;
drop table if exists flowmerce.creative_brief;
drop trigger if exists creative_rule_touch on flowmerce.creative_rule;   -- creative_tags.sql adds its own
drop function if exists flowmerce.fm_creative_touch();

notify pgrst, 'reload schema';

commit;

select table_name as "Creative tables left (creative_tags.sql adds the rest)"
from information_schema.tables
where table_schema = 'flowmerce' and table_name like 'creative%'
order by 1;
