-- =====================================================================================
-- Flowmerce · new database · Shopify sync: shared pictures and Amazon locations
-- Run in Supabase → SQL Editor (project ERP): paste the WHOLE file, press Run. One transaction: all or nothing.
-- Undo: sync_catalog_pictures_locations_rollback.sql
--
-- Two gaps found on 14 Dec 2026 while moving the Shopify catalog job from Firebase into Flowmerce:
--
-- 1. Pictures shared by two listings were kept under one product only. Shopify gives a picture one media id even
--    when two products use it (the "-1" tablecloth copies), and product_image was unique per (store, media id), so
--    each save moved the picture to whichever product was saved last. Now unique per (product, media id): each
--    product keeps all its own pictures. Nothing but cat_ingest reads or writes product_image.
-- 2. Locations: cat_ingest saved every location as 'shopify_location'. It now keeps the kind the sync job sends
--    ('amazon_fba' for Shopify's Amazon Fulfillment location, '3pl' for another fulfilment service), so stock held
--    at Amazon can be told apart. Any other or missing kind is 'shopify_location', as before.
--    Shopify is the only source of a Shopify location's kind: each catalog run sets it again.
--
-- Nothing else in cat_ingest changes: same name, arguments, security definer, search path and grants
-- (CREATE OR REPLACE keeps them). No rows are changed or deleted; the "-1" copies get their pictures back the next
-- time the catalog job saves them (at the latest at its daily full pass).
-- =====================================================================================

begin;

alter table flowmerce.product_image drop constraint product_image_store_id_external_id_key;
alter table flowmerce.product_image add constraint product_image_product_id_external_id_key unique (product_id, external_id);

CREATE OR REPLACE FUNCTION flowmerce.cat_ingest(p_store text, p_kind text, p_rows jsonb)
 RETURNS integer
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO ''
AS $function$
declare
  st uuid; ws uuid; n integer := 0; k integer; r jsonb; v_pid uuid; v_vid uuid; v jsonb;
  v_rows jsonb := coalesce(p_rows, '[]'::jsonb);
begin
  select s.id, s.workspace_id into st, ws from flowmerce.store s where s.code = p_store;
  if st is null then raise exception 'unknown store %', p_store; end if;

  if p_kind = 'shop' then
    insert into flowmerce.shop_info as t (store_id, workspace_id, external_id, name, myshopify_domain, primary_domain, timezone, currency, plan_name, synced_at)
    select st, ws, x.external_id, x.name, x.myshopify_domain, x.primary_domain, x.timezone, x.currency, x.plan_name, now()
      from jsonb_to_recordset(v_rows) as x(external_id text, name text, myshopify_domain text, primary_domain text, timezone text, currency text, plan_name text)
    on conflict (store_id) do update set external_id = excluded.external_id, name = excluded.name, myshopify_domain = excluded.myshopify_domain,
      primary_domain = excluded.primary_domain, timezone = excluded.timezone, currency = excluded.currency, plan_name = excluded.plan_name, synced_at = now();
    get diagnostics n = row_count;

  elsif p_kind = 'location' then
    insert into flowmerce.location as t (workspace_id, store_id, external_id, name, kind, country, is_active)
    select ws, st, x.external_id, x.name, case when x.kind in ('amazon_fba', '3pl') then x.kind else 'shopify_location' end,
           left(x.country, 2), coalesce(x.is_active, true)
      from jsonb_to_recordset(v_rows) as x(external_id text, name text, kind text, country text, is_active boolean)
    on conflict (store_id, external_id) do update set name = excluded.name, kind = excluded.kind, country = excluded.country, is_active = excluded.is_active;
    get diagnostics n = row_count;

  elsif p_kind = 'collection' then
    insert into flowmerce.collection as t (workspace_id, store_id, external_id, handle, title, kind, seo_title, seo_description, removed_at, synced_at)
    select ws, st, x.external_id, x.handle, x.title, case when x.kind in ('smart', 'custom') then x.kind end, x.seo_title, x.seo_description, null, now()
      from jsonb_to_recordset(v_rows) as x(external_id text, handle text, title text, kind text, seo_title text, seo_description text)
    on conflict (store_id, external_id) do update set handle = excluded.handle, title = excluded.title, kind = excluded.kind,
      seo_title = excluded.seo_title, seo_description = excluded.seo_description, removed_at = null, synced_at = now();
    get diagnostics n = row_count;

  elsif p_kind = 'product' then
    for r in select * from jsonb_array_elements(v_rows) loop
      insert into flowmerce.product as p (workspace_id, store_id, external_id, handle, title, product_type, vendor, tags, status, online_store_url,
                                          featured_image_url, seo_title, seo_description, src_created_at, src_updated_at, removed_at, synced_at)
      values (ws, st, r ->> 'external_id', coalesce(r ->> 'handle', ''), coalesce(r ->> 'title', ''), r ->> 'product_type', r ->> 'vendor',
              coalesce(array(select jsonb_array_elements_text(coalesce(r -> 'tags', '[]'::jsonb))), '{}'),
              case when (r ->> 'status') in ('active', 'draft', 'archived', 'unlisted') then r ->> 'status' else 'active' end,
              r ->> 'online_store_url', r ->> 'featured_image_url', r ->> 'seo_title', r ->> 'seo_description',
              (r ->> 'src_created_at')::timestamptz, (r ->> 'src_updated_at')::timestamptz, null, now())
      on conflict (store_id, external_id) do update set handle = excluded.handle, title = excluded.title, product_type = excluded.product_type,
        vendor = excluded.vendor, tags = excluded.tags, status = excluded.status, online_store_url = excluded.online_store_url,
        featured_image_url = excluded.featured_image_url, seo_title = excluded.seo_title, seo_description = excluded.seo_description,
        src_created_at = excluded.src_created_at, src_updated_at = excluded.src_updated_at, removed_at = null, synced_at = now()
      returning p.id into v_pid;
      n := n + 1;

      for v in select * from jsonb_array_elements(coalesce(r -> 'variants', '[]'::jsonb)) loop
        insert into flowmerce.variant as t (workspace_id, store_id, product_id, external_id, inventory_item_id, sku, barcode, title, price, compare_at_price,
                                            cost, currency, weight_grams, removed_at, synced_at)
        values (ws, st, v_pid, v ->> 'external_id', v ->> 'inventory_item_id', nullif(v ->> 'sku', ''), nullif(v ->> 'barcode', ''), coalesce(v ->> 'title', ''),
                (v ->> 'price')::numeric, (v ->> 'compare_at_price')::numeric, (v ->> 'cost')::numeric, left(v ->> 'currency', 3),
                (v ->> 'weight_grams')::numeric::integer, null, now())
        on conflict (store_id, external_id) do update set product_id = excluded.product_id, inventory_item_id = excluded.inventory_item_id, sku = excluded.sku,
          barcode = excluded.barcode, title = excluded.title, price = excluded.price, compare_at_price = excluded.compare_at_price,
          cost = coalesce(excluded.cost, t.cost), currency = excluded.currency, weight_grams = excluded.weight_grams, removed_at = null, synced_at = now()
        returning t.id into v_vid;

        insert into flowmerce.inventory_level as il (variant_id, location_id, workspace_id, store_id, available, on_hand, committed, incoming, as_of)
        select v_vid, l.id, ws, st, x.available, x.on_hand, x.committed, x.incoming, now()
          from jsonb_to_recordset(coalesce(v -> 'levels', '[]'::jsonb)) as x(location_external_id text, available integer, on_hand integer, committed integer, incoming integer)
          join flowmerce.location l on l.store_id = st and l.external_id = x.location_external_id
        on conflict (variant_id, location_id) do update set available = excluded.available, on_hand = excluded.on_hand,
          committed = excluded.committed, incoming = excluded.incoming, as_of = now();
      end loop;
      update flowmerce.variant t set removed_at = now()
       where t.product_id = v_pid and t.removed_at is null
         and t.external_id <> all (array(select x ->> 'external_id' from jsonb_array_elements(coalesce(r -> 'variants', '[]'::jsonb)) x));

      insert into flowmerce.product_image as pi (workspace_id, store_id, product_id, external_id, url, alt_text, position)
      select ws, st, v_pid, x.external_id, x.url, x.alt_text, x.position
        from jsonb_to_recordset(coalesce(r -> 'images', '[]'::jsonb)) as x(external_id text, url text, alt_text text, position integer)
       where coalesce(x.url, '') <> ''
      on conflict (product_id, external_id) do update set url = excluded.url, alt_text = excluded.alt_text, position = excluded.position;
      delete from flowmerce.product_image pi
       where pi.product_id = v_pid
         and pi.external_id <> all (array(select x ->> 'external_id' from jsonb_array_elements(coalesce(r -> 'images', '[]'::jsonb)) x));

      delete from flowmerce.product_collection pc where pc.product_id = v_pid;
      insert into flowmerce.product_collection (product_id, collection_id, workspace_id, store_id)
      select v_pid, c.id, ws, st
        from jsonb_array_elements_text(coalesce(r -> 'collections', '[]'::jsonb)) x
        join flowmerce.collection c on c.store_id = st and c.external_id = x
      on conflict do nothing;
    end loop;

  elsif p_kind = 'sweep' then
    for r in select * from jsonb_array_elements(v_rows) loop
      update flowmerce.product set removed_at = now() where store_id = st and removed_at is null and synced_at < (r ->> 'before')::timestamptz;
      get diagnostics k = row_count; n := n + k;
      update flowmerce.variant set removed_at = now() where store_id = st and removed_at is null and synced_at < (r ->> 'before')::timestamptz;
      update flowmerce.collection set removed_at = now() where store_id = st and removed_at is null and synced_at < (r ->> 'before')::timestamptz;
    end loop;

  elsif p_kind = 'link' then
    update flowmerce.order_line ol set product_id = p.id
      from flowmerce.product p
     where ol.store_id = st and ol.product_id is null and p.store_id = st and p.external_id = ol.product_external_id;
    get diagnostics n = row_count;
    update flowmerce.order_line ol set variant_id = v.id
      from flowmerce.variant v
     where ol.store_id = st and ol.variant_id is null and v.store_id = st and v.external_id = ol.variant_external_id;
    get diagnostics k = row_count; n := n + k;

  elsif p_kind = 'refund' then
    for r in select * from jsonb_array_elements(v_rows) loop
      insert into flowmerce.refund as f (workspace_id, store_id, order_id, external_id, src_created_at, amount, currency, reason)
      select ws, st, so.id, r ->> 'external_id', coalesce((r ->> 'created_at')::timestamptz, now()), (r ->> 'amount')::numeric,
             coalesce(left(r ->> 'currency', 3), 'USD'), r ->> 'reason'
        from flowmerce.shop_order so where so.store_id = st and so.external_id = r ->> 'order_external_id'
      on conflict (store_id, external_id) do update set amount = excluded.amount, reason = excluded.reason, src_created_at = excluded.src_created_at
      returning f.id into v_pid;
      if v_pid is not null then
        n := n + 1;
        insert into flowmerce.refund_line (refund_id, order_line_id, workspace_id, store_id, quantity, subtotal, restock_type)
        select v_pid, ol.id, ws, st, greatest(coalesce(x.quantity, 0), 0), x.subtotal, x.restock_type
          from jsonb_to_recordset(coalesce(r -> 'lines', '[]'::jsonb)) as x(line_external_id text, quantity integer, subtotal numeric, restock_type text)
          join flowmerce.order_line ol on ol.store_id = st and ol.external_id = x.line_external_id
        on conflict (refund_id, order_line_id) do update set quantity = excluded.quantity, subtotal = excluded.subtotal, restock_type = excluded.restock_type;
      end if;
      v_pid := null;
    end loop;

  elsif p_kind = 'return' then
    insert into flowmerce.order_return as t (workspace_id, store_id, order_id, external_id, status, reason, return_tracking_number, return_carrier, src_created_at, closed_at)
    select ws, st, so.id, x.external_id, lower(coalesce(x.status, 'open')), x.reason, upper(replace(x.return_tracking_number, ' ', '')), x.return_carrier,
           x.created_at, x.closed_at
      from jsonb_to_recordset(v_rows) as x(external_id text, order_external_id text, status text, reason text, return_tracking_number text, return_carrier text,
                                          created_at timestamptz, closed_at timestamptz)
      join flowmerce.shop_order so on so.store_id = st and so.external_id = x.order_external_id
    on conflict (store_id, external_id) do update set status = excluded.status, reason = excluded.reason,
      return_tracking_number = coalesce(excluded.return_tracking_number, t.return_tracking_number),
      return_carrier = coalesce(excluded.return_carrier, t.return_carrier), closed_at = excluded.closed_at;
    get diagnostics n = row_count;

  elsif p_kind = 'attribution' then
    insert into flowmerce.order_attribution (order_id, workspace_id, store_id, platform, campaign_id, method, matched_at)
    select so.id, ws, st,
           case when lower(so.utm_source) ~ '(^|[^a-z])(facebook|fb|instagram|ig|meta)([^a-z]|$)' then 'meta'
                when lower(so.utm_source) ~ '(^|[^a-z])(google|gads|adwords)([^a-z]|$)' then 'google' end,
           (select c.id from flowmerce.ads_campaign c where c.workspace_id = ws and (c.external_id = so.utm_campaign or lower(c.name) = lower(so.utm_campaign)) limit 1),
           'utm', now()
      from flowmerce.shop_order so
     where so.store_id = st and so.utm_source is not null
       and lower(so.utm_source) ~ '(^|[^a-z])(facebook|fb|instagram|ig|meta|google|gads|adwords)([^a-z]|$)'
       and not exists (select 1 from flowmerce.order_attribution oa where oa.order_id = so.id)
     limit 20000
    on conflict (order_id) do nothing;
    get diagnostics n = row_count;

  elsif p_kind = 'fba' then
    insert into flowmerce.fba_stock as t (workspace_id, store_id, seller_sku, variant_id, fnsku, asin, fulfillable, inbound, reserved, unfulfillable, as_of)
    select ws, st, x.seller_sku, (select v.id from flowmerce.variant v where v.store_id = st and v.sku = x.seller_sku and v.removed_at is null limit 1),
           x.fnsku, x.asin, x.fulfillable, x.inbound, x.reserved, x.unfulfillable, now()
      from jsonb_to_recordset(v_rows) as x(seller_sku text, fnsku text, asin text, fulfillable integer, inbound integer, reserved integer, unfulfillable integer)
     where coalesce(x.seller_sku, '') <> ''
    on conflict (store_id, seller_sku) do update set variant_id = coalesce(excluded.variant_id, t.variant_id), fnsku = excluded.fnsku, asin = excluded.asin,
      fulfillable = excluded.fulfillable, inbound = excluded.inbound, reserved = excluded.reserved, unfulfillable = excluded.unfulfillable, as_of = now();
    get diagnostics n = row_count;

  else
    raise exception 'unknown kind %', p_kind;
  end if;
  return n;
end $function$;

commit;
