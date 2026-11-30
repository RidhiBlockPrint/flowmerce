-- =====================================================================================
-- Flowmerce central database · ROLLBACK of 121_creative_collections.sql
-- Removes creative.collection and the category / product_handle columns of creative.ad_tag.
-- Collections are read again from Shopify after 121 is run again; categories and products set by
-- hand on ads would be lost, so this refuses while any exist.
--
-- DESTRUCTIVE. Needs the owner's explicit approval every time.
-- =====================================================================================
do $$
begin
  if exists (select 1 from creative.ad_tag
             where source = 'manual' and (category is not null or product_handle is not null)) then
    raise exception 'Refusing: creative.ad_tag holds categories or products the team set by hand. Export them first.';
  end if;
end $$;

drop table if exists creative.collection;
alter table creative.ad_tag drop constraint if exists ad_tag_category_allowed;
alter table creative.ad_tag drop constraint if exists ad_tag_product_handle_shape;
alter table creative.ad_tag drop column if exists category;
alter table creative.ad_tag drop column if exists product_handle;

delete from ops.schema_migrations where file = '121_creative_collections.sql';

notify pgrst, 'reload schema';
