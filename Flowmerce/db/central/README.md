# db/central — the Flowmerce central database (Supabase)

**Easiest way:** open Supabase → SQL Editor, paste **`supabase_setup.sql`**, run it. Then add `ops` and `cro` under
Project Settings → Data API → Exposed schemas. Full guide: `docs/operations/shipping-supabase-setup.md`.

`supabase_setup.sql` is files 000–114 below joined in order (except 095 and 110) (generated; edit the numbered files, then rebuild it).
Every file is safe to run more than once, and none of them writes to the hub's `public.*` tables.

| File | What it does |
|---|---|
| `000_extensions_and_schemas.sql` | Schemas `ops` and `seo`, the `updated_at` helper, the migrations log |
| `010_ops_setup.sql` | stores, people, settings, carriers, **carrier_aliases**, carrier_services, shipping_accounts, **status_map** |
| `020_ops_orders_shipments.sql` | orders, items, shipments, stock, events |
| `030_ops_tracking.sql` | tracking_numbers (with team mark + freshness columns), tracking_scans, latest-status function, exceptions, claims, returns |
| `040_ops_costs_and_feeds.sql` | shipping_costs, rate_cards, webhook_inbox, sync_runs (duplicate-run lock) |
| `060_ops_views.sql` | design views + feed_freshness, shipment_diagnostics, diagnostics_list/summary, **shipment_list**, shipping_summary |
| `070_seo_tables.sql` | the 20 SEO tables, ported 1:1 from SQLite (SEO still runs on SQLite until Phase 4) |
| `080_security.sql` | RLS on everywhere; rights for Supabase `service_role` only; none for anon/authenticated |
| `090_seed.sql` | stores, carriers + every spelling seen in the live data, services, settings (write switches OFF), status map |
| `105_refresh_from_shopify_orders.sql` | `ops.refresh_from_shopify_orders()` (repeatable, reads `public.orders` / `public.sync_runs`, never writes `public`) and `ops.set_team_mark()`. Replaces the removed `100_tracker_refresh.sql` |
| `095_optional_supabase_auth.sql` | Phase 5 only (sign-in). Not in `supabase_setup.sql` |
| `110_validate.sql` | Read-only checks: A–C after setup, D–I after the first refresh |
| `112_cro.sql` | CRO module: schema `cro` with store_settings, alarm_rules (editable thresholds), alerts (no duplicate open alerts), change_log, view `daily_sales` from `ops.orders`; default rules for RBP and CPC. Reads `ops` only. Run 2026-11-19 |
| `113_cro_orders.sql` | CRO's own order copy: `cro.orders` (money breakdown), `cro.order_lines`, `cro.sync_state`; functions `save_orders`, `begin_sync`/`end_sync` (per-store lock), `delete_change_log`; drops 112's `daily_sales` view. **Not yet run** |
| `114_cro_tracking.sql` | CRO recommendation status, experiments log, free-shipping amount |
| `115_ads.sql` | Ads module: schema `ads` with accounts (+ sync state), campaigns, ad_sets, ads, daily (one row per ad per account day), fx_rates (INR starts at 88), rules, action_status, action_history; functions begin/end_sync, replace_daily, save_lifetime, reopen_action, account_days, ad_windows, store_days (reads `cro.orders`). Not in `supabase_setup.sql`: run it on its own, then expose `ads`. **Not yet run** |
| `117_ads_google.sql` | Ads module, Google Ads (phase 3): `ads.g_campaigns` (type, status, daily budget) and `ads.g_daily` (one row per campaign, ad or asset group, search term, keyword or product per account day: spend, impressions, clicks, purchases, value); functions g_replace, g_days, g_sum. Needs 115. Not in `supabase_setup.sql`: run it on its own. Run by the owner on 2026-11-27 |
| `119_amazon_mcf_aftn.sql` | Shipping, TikTok Shop parcels: `ops.amazon_mcf_aftn` links an Amazon AFTN number (the only number Shopify gets for a TikTok order shipped through MCF) to its MCF id + parcel, filled by the daily MCF sheet copy from an optional `AFTN` column. No personal data. Service role only. Not in `supabase_setup.sql`: run it on its own. Not run yet |
| `118_fedex_tracking.sql` | Shipping, FedEx's own tracking: `ops.fedex_tracking`, one row per FedEx tracking number (FedEx's status and code, label created, **received by FedEx** (the acknowledgement) with its place, delivered, expected date, newest scan, exception reason, up to 30 scans). Written hourly by the backend (`shipping/fedex.py`); checks logged in `ops.sync_runs` as source `fedex`, kind `poll`. No names or addresses. Service role only. Not in `supabase_setup.sql`: run it on its own. Run by the owner on 2026-11-27 |
| `120_creative_tags.sql` | Creative Strategist, what it monitors: `ads.ads` gains `primary_text`, `headline`, `link_url` (the Ads sync fills them); `creative.product` (Shopify products with print, color, category, season fit), `creative.ad_tag` (hook, visual, print, color per ad), `creative.season` and `creative.rule` (per store, seeded for RBP and CPC). Needs 115 and 116. Not in `supabase_setup.sql`: run it on its own. Run by the owner on 2026-11-28 (under its first name `118_creative_tags.sql`; renumbered because 118 and 119 are Shipping's) |
| `121_creative_collections.sql` | Creative Strategist: `creative.collection` (each store's Shopify collections and their product handles), `creative.ad_tag.category` and `.product_handle`. Needs 120. Not in `supabase_setup.sql`: run it on its own. **Not yet run** |
| `122_cro_action_owner.sql` | CRO Action plan: `cro.recommendation_status` gains `owner` (team or role, free text) and `due_date`. Needs 114. Additive; the page works before it is run (owners just cannot be saved yet). Not in `supabase_setup.sql`: run it on its own. **Not yet run** |
| `rollback/115_rollback_ads.sql` | Removes `ads` only; refuses while team-recorded Ads data exists (rules, action marks, rates). **Destructive, owner approval** |
| `rollback/117_rollback_ads_google.sql` | Removes the Google tables and functions from `ads` only (Meta, rules and marks stay); the Google figures are read again after 117 is re-run |
| `rollback/120_rollback_creative_tags.sql` | Removes 120's Creative tables and `ads.ads` copy columns; refuses while hand-set or confirmed tags exist. **Destructive, owner approval** |
| `rollback/121_rollback_creative_collections.sql` | Removes `creative.collection` and the ad category/product columns; refuses while hand-set ones exist. **Destructive, owner approval** |
| `rollback/999_rollback_central.sql` | Removes `ops` + `seo`; refuses while real data exists. **Destructive, owner approval** |
| `rollback/112_rollback_cro.sql` | Removes `cro` only (112 + 113); refuses while team-recorded CRO data exists. **Destructive, owner approval** |

Checked on 2026-11-17 against the live database: it has no tracker tables (`order_checks`, `manual_status`);
shipping data lives in `public.orders.raw → fulfillments`. `105` was tested on a local PostgreSQL 17 with a copy of
that data (fresh install and upgrade over the earlier setup; second run changes nothing).