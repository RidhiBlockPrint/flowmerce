# Old database → new database: table-by-table map

Tested 2026-11-27 against the new Supabase project in `Flowmerce/.env`. This covers every table, view and function the
Flowmerce backend code reads, writes or calls. "Old" means the design in `Flowmerce/db/central/` (git `HEAD`). "New"
means what the new database exposes through its API.

## Summary

The code uses **56** objects: 21 for Shipping, 13 for CRO, 21 for Ads, 1 for Creative. SEO still runs on the local
SQLite file and is not part of this.

| Status | Count | Meaning |
|---|---|---|
| ✅ Ready | 10 | Same name in the `flowmerce` schema, and every column the code uses is there (checked live) |
| ⚠️ Same name, columns missing | 2 | Exists, but a column the code asks for is missing, so that request fails |
| 🔁 Different name or shape | 32 | The new design holds the same information under another name, split across tables, or stored differently |
| ❌ No match | 12 | Nothing in the new database does this job |

All 10 ready objects are Shipping views. **Nothing for CRO, Ads or Creative works as it is.** Their tables exist in
the new design under new names (`cro_*`, `ads_*`), with a different layout, and they are empty.

## What changed across the whole design

These differences apply almost everywhere, whichever way the gap is bridged:

1. **Stores are ids, not codes.** Old tables say `store = 'RBP'` (or `brand = 'ridhi'`, or an ad account `key`). New
   tables say `store_id = <uuid>` plus `workspace_id = <uuid>`. The new `store` table links the two (`code` = `RBP` /
   `CPC`). The new Shipping views already turn ids back into `store = 'RBP'`, which is why they work.
2. **Every new row needs `workspace_id` and `store_id`.** There is 1 workspace and 2 stores in the new database.
3. **Parsed columns instead of raw Shopify JSON.** Old `ops.shopify_orders` kept Shopify's raw `fulfillments` JSON.
   The new design splits it into `shop_order`, `fulfillment`, `fulfillment_event` and `order_line`, and keeps raw
   payloads separately in `raw_api_payload`.
4. **Ads figures have new names and a new key.** Old `ads.daily` has one row per ad per day with short names. New
   `ads_daily` has one row per `level` + `entity_id` per day, with long names: `lpv` → `landing_page_views`, `atc` →
   `add_to_cart`, `ic` → `initiate_checkout`, `value` → `purchase_value`, `v3` → `video_3s_views`, `p25/p50/p75` →
   `video_p25/p50/p75`, `plays` → `thruplays`. Old `p95` and `watch_s` have no equivalent.
5. **Generic jobs and locks instead of per-module ones.** Old CRO and Ads each have their own `begin_sync` /
   `end_sync` lock functions. The new design has shared ones: `try_lock`, `release_lock`, `job_start`, `job_finish`,
   plus `sync_job` / `sync_run` tables.

## Shipping (old schema `ops`, plus `public.orders`)

| Old object | What the code does with it | New database | Status | Gap |
|---|---|---|---|---|
| `shipping_summary` | reads (`service.py:71`) | `flowmerce.shipping_summary` | ✅ | — |
| `feed_freshness` | reads (`board.py:204`, `service.py:72`) | `flowmerce.feed_freshness` | ✅ | — |
| `diagnostics_summary` | reads (`service.py:73`) | `flowmerce.diagnostics_summary` | ✅ | — |
| `diagnostics_list` | reads, Problems tab (`service.py:202`) | `flowmerce.diagnostics_list` | ✅ | — (22,800 rows returned) |
| `carrier_performance` | reads, Carriers tab (`service.py:210`) | `flowmerce.carrier_performance` | ✅ | — |
| `carriers` | reads `id,name` (`service.py:212`) | `flowmerce.carriers` | ✅ | Old `kind`, `shopify_name`, `tracking_slug`, `active` are gone; the code doesn't read them |
| `shipment_list` | reads, list and parcel detail (`service.py:162`) | `flowmerce.shipment_list` | ✅ | — (all 36 columns present) |
| `events` | reads, parcel history (`service.py:179`) | `flowmerce.events` (read-only) | ✅ | Unused old columns gone (`item_id`, `level`, `reason`, `escalated_at`, …) |
| `shipping_exceptions` | reads (`service.py:185`) | `flowmerce.shipping_exceptions` (read-only) | ✅ | Unused old `order_id`, `alert_event_id`, `resolved_at` gone |
| `set_team_mark()` | calls, team "checked" mark (`service.py:258`) | `flowmerce.set_team_mark()` | ✅ | Same 4 arguments. Not called in the test, because it writes |
| `tracking_scans` | reads scan history (`board.py:1365`, `service.py:176`) | `flowmerce.tracking_scans` | ⚠️ | **No `province` column.** `board.py:1365` fails (the board's scan history); `service.py:176` works. The underlying `scan` table calls it `state` |
| `sync_runs` | reads and writes the run log for Shopify poll, FedEx and Amazon (`fedex.py:479`, `mcf_sync.py:59`, `shopify_source.py:289`, +12) | `flowmerce.sync_runs` (writable view) | ⚠️ | **No `cursor`, `rows_failed`, `lock_key`.** Fails at `shopify_source.py:230` and `mcf_sync.py:107`, and any write that sets `cursor` |
| `flow_board` | reads; **the main Shipping board** (Overview, Shipments, Analytics, Checks) (`board.py:283`) | — | ❌ | No such view. Its 38 columns could be built from `shop_order` + `shipment` + `tracking` + `team_mark` + `ship_exception` + `mcf_order`/`mcf_package` |
| `shipments` | reads `order_id`, filtered by `origin` (`board.py:240`, `shopify_source.py:252`) | `flowmerce.shipment` | 🔁 | `store` → `store_id`; no `origin` column; `carrier` → `carrier_code`; no `tracking`, `eta`, `delivered_at`, `last_scan_*` (those moved to `tracking`) |
| `shopify_orders` | reads and upserts raw Shopify orders (`shopify_source.py:240`, `:328`, +3) | `flowmerce.shop_order` + `fulfillment` (+ `raw_api_payload`) | 🔁 | Raw `fulfillments` JSON → separate parsed tables. `sales.shopify_orders` has the same name but is an ERP table, not a match |
| `public.orders` (tracker) | reads `id,name,note,placed_at,store,tags` (`board.py:255`) | `flowmerce.shop_order` | 🔁 | `placed_at` → `src_created_at`, `store` → `store_id`; **no `note`** (closest: `note_done`). `public` is empty in the new database |
| `refresh_from_shopify_orders()` | calls, "Refresh now" button (`service.py:237`) | `flowmerce.refresh_from_tracker()` (no arguments) | 🔁 | Different name and arguments. What it does is unverified: not called, because it writes |
| `stores` | reads timezone by `id = 'RBP'` (`cro/service.py:119`) | `flowmerce.store` | 🔁 | Look up by `code = 'RBP'`, not `id`; works when filtered that way (checked) |
| `amazon_mcf_packages` | reads one view of MCF orders and parcels (`amazon_mcf.py:61`) | `flowmerce.mcf_order` + `mcf_package` + `mcf_item` | 🔁 | No single view. Parcel events (`events`, `last_event_*`, `tracking_status_text`) have no home |
| `amazon_mcf_sheet` | upserts the daily Amazon sheet copy (`mcf_sync.py:93`) | `flowmerce.mcf_sheet_row` | 🔁 | Renamed columns (`sfo_id` → `mcf_id`, `tracking_number` → `tracking`, `received_on` → `received_at`, …); no `package_key`, so the upsert key differs |
| `fedex_tracking` | reads and upserts FedEx answers (`fedex.py:434`, `:530`) | `flowmerce.tracking` + `scan` + `carrier_call` | 🔁 | No FedEx table: the answers would land in `tracking` columns (`picked_up_at`, `delivered_at`, `signed_by`, …) and `scan` rows. Old definition (`118_fedex_tracking.sql`) isn't in git |

## CRO (old schema `cro`)

| Old object | What the code does with it | New database | Status | Gap |
|---|---|---|---|---|
| `orders` | reads CRO's order copy, money breakdown (`cro/data.py:291`) | `flowmerce.shop_order` | 🔁 | Good fit: `subtotal`, `discounts`, `shipping`, `tax`, `total`, `total_refunded`, `currency`, `financial_status`, `cancelled_at` all there. `placed_at` → `src_created_at`, `refunded` → `total_refunded` |
| `sync_state` | reads and updates the per-store copy lock and cursor (`cro/data.py:343`, `cro/sync.py:56`) | `flowmerce.sync_job` | 🔁 | `cursor`, `locked_until`, `last_run_at`, `last_ok_at`; no `last_error` / `last_orders` (those go to `sync_run`) |
| `store_settings` | reads and upserts `alarms_enabled`, `free_shipping_threshold` (`cro/data.py:355`) | `flowmerce.setting` (key/value per store) | 🔁 | One row per setting instead of one column per setting |
| `alarm_rules` | reads, creates, updates (`cro/data.py:382`, `:408`) | `flowmerce.cro_alarm_rule` | 🔁 | `kind`/`title` → `code`/`description` + `metric`/`comparison`/`window_days`/`severity`; no `product_keyword`, `last_checked_at` |
| `alerts` | reads, creates, resolves (`cro/data.py:436`, `:465`) | `flowmerce.cro_alert` | 🔁 | `message` → `title`, `triggered_at` → `opened_at`; no `period_date` (new has `dedupe_key`) |
| `change_log` | reads and adds entries (`cro/data.py:491`, `:507`) | `flowmerce.cro_change_log` | 🔁 | `entry_date` → `changed_at`, `change` → `description`; no `owner` |
| `experiments` | reads, creates, updates (`cro/data.py:591`, `:620`) | `flowmerce.cro_experiment` | 🔁 | `name`/`metric`/`start_date`/`end_date`/`rec_key` → `hypothesis`/`primary_metric`/`started_at`/`ended_at`/`recommendation_id`; no `owner` |
| `recommendation_status` | reads and upserts done/dismissed marks (`cro/data.py:552`, `:566`) | `flowmerce.cro_recommendation` | 🔁 | `rec_key` → `code`, `updated_by/at` → `status_by/at` |
| `save_orders()` | calls to store a batch of orders (`cro/sync.py:44`) | `flowmerce.ingest_shopify_orders(p_orders, p_run, p_store)` | 🔁 | Likely replacement (same idea, extra run/store arguments); not called in the test |
| `begin_sync()` | calls to take the copy lock (`cro/sync.py:106`) | `flowmerce.try_lock(p_job, p_minutes, p_owner)` | 🔁 | Generic lock instead of a CRO one |
| `end_sync()` | calls to release the lock and record the run (`cro/sync.py:133`) | `flowmerce.release_lock()` + `job_finish()` | 🔁 | Split into two shared functions |
| `delete_change_log()` | calls (`cro/data.py:513`) | plain delete on `flowmerce.cro_change_log` | 🔁 | The new table allows delete directly |
| `delete_experiment()` | calls (`cro/data.py:636`) | plain delete on `flowmerce.cro_experiment` | 🔁 | Same |

## Ads (old schema `ads`)

| Old object | What the code does with it | New database | Status | Gap |
|---|---|---|---|---|
| `accounts` | reads and upserts accounts plus sync state (`ads/data.py:107`, `:116`; also Creative) | `flowmerce.ads_account` (+ `sync_job`, `connection`) | 🔁 | Keyed by uuid, not `key`; sync state (`running_since`, `last_*`) and `token_expires_at` move to `sync_job` / `connection` |
| `campaigns` | reads budgets (`ads/data.py:167`) | `flowmerce.ads_campaign` | 🔁 | Close: 8 of 11 columns; `account_key` → `ad_account_id`; no `budget_changed_at` (closest: `ads_change`) |
| `ads` | reads ad name and format (`creative/service.py:144`) | `flowmerce.ads_ad` + `ads_creative` | 🔁 | `format`, `video_id`, `thumbnail_url` are on `ads_creative`; lifetime totals (`lt_*`) have no home |
| `daily` | reads daily figures per ad (`ads/data.py:311`; also Creative) | `flowmerce.ads_daily` (`level = 'ad'`) | 🔁 | New key and metric names (see "What changed" point 4); no `p95`, `watch_s` |
| `g_campaigns` | reads and upserts Google campaigns (`ads/data.py:470`) | `flowmerce.ads_campaign` (`platform = 'google'`) | 🔁 | Meta and Google share one table; no `channel` column (closest: `objective`) |
| `g_daily` | reads Google daily rows by kind (`ads/data.py:541`) | `flowmerce.ads_daily` / `ads_search_term_daily` / `ads_keyword` | 🔁 | One old table with a `kind` column → several new tables |
| `fx_rates` | reads and sets currency rates (`ads/data.py:331`, `:354`) | `flowmerce.fx_rate` | 🔁 | `currency` → `from_currency` + `to_currency`; `set_by/at` → `created_by` |
| `rules` | reads and saves the team's changed thresholds as one JSON blob per brand (`ads/data.py:388`) | `flowmerce.ads_target` | 🔁 | One row per metric target (`target_value`, `breakeven_value`, `warn_value`) instead of one JSON blob |
| `begin_sync()` | calls (`ads/data.py:122`) | `flowmerce.try_lock()` | 🔁 | Shared lock |
| `end_sync()` | calls (`ads/data.py:136`) | `flowmerce.release_lock()` + `job_finish()` | 🔁 | Shared lock and run log |
| `store_days()` | calls for store sales per day next to spend (`ads/data.py:291`) | `flowmerce.ads_vs_store_daily` (view) | 🔁 | A view with `store_orders`, `store_net_sales` per day, instead of a function |
| `action_status` | reads and saves "done / skipped" on suggestions (`ads/data.py:408`, `:420`) | — | ❌ | `flowmerce.action` is for changes sent to Meta/Google with approval, a different job |
| `action_history` | reads and adds the history of those marks (`ads/data.py:433`, `:453`) | — | ❌ | Closest: `audit_log` |
| `reopen_action()` | calls (`ads/data.py:418`) | — | ❌ | |
| `replace_daily()` | calls to swap a date range of Meta rows in one step (`ads/data.py:189`) | — | ❌ | Would become delete + insert on `ads_daily` |
| `save_lifetime()` | calls to store lifetime totals per ad (`ads/data.py:180`) | — | ❌ | No lifetime-total columns anywhere |
| `g_replace()` | calls to swap a date range of Google rows (`ads/data.py:483`) | — | ❌ | |
| `g_days()` | calls (`ads/data.py:517`) | — | ❌ | Summary query; would become a view or query over `ads_daily` |
| `g_sum()` | calls (`ads/data.py:527`) | — | ❌ | Same |
| `account_days()` | calls (`ads/data.py:255`) | — | ❌ | Same |
| `ad_windows()` | calls, this period vs the last (`ads/data.py:272`) | — | ❌ | Same |

## Creative (old schema `creative`)

| Old object | What the code does with it | New database | Status | Gap |
|---|---|---|---|---|
| `concept` | reads and saves creative concepts (`creative/service.py:480`, `:542`) | — | ❌ | No concept/brief table. Creative also reads `ads.accounts`, `ads.ads`, `ads.daily` (see Ads) |

## What this means for the two ways of bridging the gap

- **Shipping is close.** 10 of 21 already work. Two columns (`province` on `tracking_scans`, `cursor` on `sync_runs`)
  and one new view (`flow_board`) would bring back the main board. Adding those in the database is small, and would
  match how the new database already handles the older Shipping screens.
- **CRO, Ads and Creative are far.** They write a lot, often through bulk functions (`replace_daily`, `g_replace`,
  `save_lifetime`), and the new tables are shaped differently (uuids, one row per metric, split tables).
  Old-name views in the database would need write triggers for nearly every table. Changing the code's data layer
  (`cro/data.py`, `cro/sync.py`, `ads/data.py`, `creative/service.py`) to the new tables is the more natural fit.
- **Data state:** orders, shipments and tracking are filled and syncing from Shopify. But `scan` is empty: no
  carrier has confirmed a delivery yet. Every Ads, CRO, SEO, product and Creative table is empty, so those screens
  will show nothing until their syncs are moved over.

## How this was checked

- Old objects: parsed from the SQL files in git `HEAD` (`Flowmerce/db/central/000`–`117`).
- Code usage: every Supabase call in `src/flowmerce/modules/{shipping,cro,ads,creative}`.
- New objects: the new database's API description, per schema.
- Live checks (read-only): the code's exact column lists for the matched Shipping views, run against the new
  database. Nothing was written. Functions that write (`set_team_mark`, `refresh_from_tracker`,
  `ingest_shopify_orders`, the locks) were **not** called, so their behaviour is unverified.
