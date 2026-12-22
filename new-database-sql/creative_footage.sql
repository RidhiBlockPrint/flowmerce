-- =====================================================================================
-- Flowmerce · new database · Creative Strategist > footage and product facts on a brief
-- Run in Supabase → SQL Editor AFTER creative_cards.sql: paste the WHOLE file, press Run. Safe to run more than once.
--
-- Owner, 22 Dec 2026 (redesign step 4, part B; docs/plans/creative-material.md). Four NEW optional columns; no existing
-- value is changed, and the code that is live today does not notice them:
--   creative_card.footage          the Dropbox files attached to a brief: path, name, picture or video, who and when
--   creative_card.product_handle   the product a person chose for the brief
--   creative_product.facts         price (whole cents), sizes and up to 6 store photos, as Shopify gave them
--   creative_product.facts_at      when they were read
-- Until this file is run a brief says that material cannot be kept; everything else works.
--
-- Written 2026-12-22. NOT run yet. Undo: creative_footage_rollback.sql
-- =====================================================================================

begin;

alter table flowmerce.creative_card
  add column if not exists footage jsonb not null default '[]'
    constraint creative_card_footage_is_list check (jsonb_typeof(footage) = 'array'),
  add column if not exists product_handle text
    constraint creative_card_product_handle_shape check (product_handle is null or product_handle ~ '^[a-z0-9][a-z0-9-]*$');

alter table flowmerce.creative_product
  add column if not exists facts jsonb
    constraint creative_product_facts_is_object check (facts is null or jsonb_typeof(facts) = 'object'),
  add column if not exists facts_at timestamptz;

notify pgrst, 'reload schema';

commit;

-- ---------------------------------------------------------------- report: what is there now
select table_name as "table", column_name as "column"
from information_schema.columns
where table_schema = 'flowmerce'
  and (table_name, column_name) in (('creative_card', 'footage'), ('creative_card', 'product_handle'),
                                    ('creative_product', 'facts'), ('creative_product', 'facts_at'))
order by 1, 2;
