# What Flowmerce needs added to the new Supabase

Written 2026-11-27 from testing this folder against the new database (schema `flowmerce`). Every table name below is
in the `flowmerce` schema. Types are PostgreSQL types. "Old" means the current database design in git
(`Flowmerce/db/central/`).

**Where things stand**

- **Shipping works now** with section A, which you already ran. Section B is what is left for Shipping.
- **CRO, Ads and Creative do not work yet.** Their columns are listed in C, D and E. Adding them is needed, but
  **not enough on its own**: the Flowmerce code still asks for the old table names (`cro.alerts`, `ads.daily`, …), so
  it must also be changed to the new names. For these three modules, changing the code is the better fit than
  copying the old design into the database.

---

## A. Already added (the SQL files you ran): keep these in the official database design

If the database is ever rebuilt from its own scripts, these must be in them, or Shipping breaks again.

| Object | Added | Type / definition | Why |
|---|---|---|---|
| `sync_run` (table) | column `rows_failed` | `integer` | FedEx check records how many numbers failed |
| `sync_runs` (view) | column `cursor` | `sync_run.cursor_after` (jsonb) | Shopify poll and Amazon copy read it |
| `sync_runs` (view) | column `rows_failed` | `sync_run.rows_failed` | as above |
| `sync_runs` (view) | trigger `fm_sync_runs_update` (instead of update) + function `fm_sync_runs_update()` | passes updates to `sync_run` | Flowmerce finishes its own runs (ok/failed, row counts) |
| `tracking_scans` (view) | column `province` | `scan.state` (text) | the board's scan history asks for it |
| `flow_board` (view) | **new**, 38 columns | built from `shop_order`, `shipment`, `tracking`, `fulfillment`, `fulfillment_event`, `erp_mcf_notes` | the main Shipping board |
| `mcf_sheet_row` (table) | column `last_scan_at` | `timestamptz` | time of Amazon's last scan |
| `mcf_sheet_row` (table) | unique key `(store_id, mcf_id, parcel)` | `nulls not distinct` | the daily copy updates rows instead of duplicating |
| `amazon_mcf_packages` (view) | **new** | `mcf_sheet_row` in the shape the board reads | Amazon's DELIVERED reaches the board |

Source: `new-database-sql/shipping_fixes.sql`, `amazon_tracking.sql`, `run_log_updates.sql`.

---

## B. Still needed for Shipping

### B1. `sync_runs` insert (a change to the existing insert trigger, not a column)

- Copy the inserted `cursor` into `sync_run.cursor_after`. Today it is dropped.
- Start a new run with status `running`, not `failed` (today every run starts as `failed` until Flowmerce finishes it).

### B2. Amazon MCF straight from Amazon ("API later"), so the Google Sheet is no longer needed

`mcf_order` and `mcf_package` exist but are empty, and `mcf_package` has no tracking result. Add to **`mcf_package`**:

| Column | Type | What |
|---|---|---|
| `tracking_status` | `text` | Amazon's package status: DELIVERED, IN_TRANSIT, OUT_FOR_DELIVERY, DELAYED, UNDELIVERABLE, RETURNING… |
| `delivered_at` | `timestamptz` | when Amazon says it was delivered |
| `last_scan_at` | `timestamptz` | Amazon's latest tracking event |
| `last_scan_text` | `text` | its wording |
| `last_scan_place` | `text` | city, state (no street address) |
| `checked_at` | `timestamptz` | when Amazon was last asked |

Then whoever calls Amazon for MCF (today the Sellora Apps Script: `backend.controls` says `owner:mcf = apps-script`)
writes into `mcf_order` / `mcf_package` instead of only the sheet. Flowmerce's `amazon_mcf_packages` view would then
read `mcf_package` first and the sheet copy only as a fallback.

### B3. FedEx tracking (the "Check FedEx now" button) — pick one

**Option 1, Flowmerce unchanged:** a new table **`fedex_tracking`**, one row per tracking number:

| Column | Type | Column | Type |
|---|---|---|---|
| `tracking_number` | `text` **primary key** | `eta` | `date` |
| `found` | `boolean` | `last_event_at` | `timestamptz` |
| `status` | `text` | `last_event_text` | `text` |
| `code` | `text` | `last_event_city` | `text` |
| `status_text` | `text` | `last_event_state` | `text` |
| `service` | `text` | `last_event_country` | `text` |
| `label_at` | `timestamptz` | `exception_text` | `text` |
| `received_at` | `timestamptz` | `events` | `jsonb` (FedEx's scans: at, code, text, city, state, country) |
| `received_place` | `text` | `checked_at` | `timestamptz` |
| `delivered_at` | `timestamptz` | | |

**Option 2, fits the new design:** FedEx's answers go into `tracking` and `scan`, which already have almost
everything (`picked_up_at`, `delivered_at`, `eta`, `last_scan_at`, `last_scan_place`, `carrier_service`,
`exception_text`, `status_detail`). Add only these to **`tracking`**: `label_at timestamptz` (label created) and
`received_place text` (where FedEx first had it). Flowmerce's FedEx code then has to be changed to write there.

### B4. Nothing to add (code changes instead)

- "Refresh now" calls `refresh_from_shopify_orders()`, which the new database does not have: it syncs Shopify itself
  (`sync_runs` shows a run every few minutes). The button should be pointed at that sync or hidden.
- Reship detection read order notes; `shop_order` already has `is_reship` and `reship_of_order_name`.

---

## C. CRO

| New table | Add these columns | Type | Old column it replaces |
|---|---|---|---|
| `cro_alarm_rule` | `product_keyword` | `text` | `cro.alarm_rules.product_keyword` |
| | `last_checked_at` | `timestamptz` | same name |
| | `updated_by` | `text` | same name |
| | `updated_at` | `timestamptz not null default now()` | same name |
| `cro_alert` | `period_date` | `date` | the store-local day that dropped (CVR alarm) |
| `cro_change_log` | `owner` | `text` | who made the change on the store |
| `cro_experiment` | `name` | `text not null` | experiment name |
| | `owner` | `text` | same name |
| | `rec_key` | `text` | the recommendation it came from (old key is text; `recommendation_id` is a uuid) |
| | `updated_at` | `timestamptz not null default now()` | same name |

Already there under another name (nothing to add, the code must use the new name):

- `cro_alarm_rule`: `kind` → `code`, `title` → `description`
- `cro_alert`: `message` → `title`, `triggered_at` → `opened_at`
- `cro_change_log`: `entry_date` → `changed_at`, `change` → `description`
- `cro_experiment`: `metric` → `primary_metric`, `start_date` → `started_at`, `end_date` → `ended_at`
- `cro_recommendation`: `rec_key` → `code`, `updated_by` → `status_by`, `updated_at` → `status_at`

Nothing to add:

- **CRO's order copy** (`cro.orders`) → `shop_order` already has `subtotal`, `discounts`, `shipping`, `tax`, `total`,
  `total_refunded`, `currency`, `financial_status`, `cancelled_at`.
- **Settings** (`alarms_enabled`, `free_shipping_threshold`) → rows in `setting` (`key`, `value jsonb`).
- **Copy lock** (`cro.sync_state`) → `sync_job` + `sync_run`.
- **Old functions:** `begin_sync`/`end_sync` → `try_lock`/`release_lock`; `save_orders` → `ingest_shopify_orders`;
  `delete_change_log`/`delete_experiment` → a plain delete.

---

## D. Ads

| New table | Add these columns | Type | What |
|---|---|---|---|
| `ads_account` | `last_full_at` | `timestamptz` | last re-read of 28 days + lifetime totals |
| | `first_day` | `date` | oldest day loaded |
| `ads_campaign` | `src_created_at` | `timestamptz` | when the campaign was created (old `created_time`) |
| | `budget_changed_at` | `timestamptz` | last budget change seen (or work it out from `ads_change`) |
| | `channel` | `text` | Google's campaign type: SEARCH, PERFORMANCE_MAX, DISPLAY, SHOPPING, VIDEO, DEMAND_GEN |
| `ads_ad` | `post_id` | `text` | the Facebook post (same post in two campaigns = one creative) |
| | `lt_spend` | `numeric(14,2)` | lifetime spend, account currency |
| | `lt_purchases` | `numeric(12,2)` | lifetime purchases |
| | `lt_value` | `numeric(14,2)` | lifetime purchase value |
| | `lt_at` | `timestamptz` | when the lifetime totals were read |
| `ads_daily` | `video_p95` | `bigint not null default 0` | video watched to 95% |
| | `video_plays` | `bigint not null default 0` | video plays |
| | `video_watch_seconds` | `numeric(16,1) not null default 0` | average watch time × plays (so days add up) |
| `fx_rate` | `created_at` | `timestamptz not null default now()` | when the rate was set (old `set_at`) |

New tables (nothing like them exists):

| Table | Columns |
|---|---|
| `ads_action_status` — suggestions the team marked done or skipped | `workspace_id uuid`, `store_id uuid`, `action_id text`, `status text` (done / skipped), `updated_by text`, `updated_at timestamptz default now()`; primary key `(store_id, action_id)` |
| `ads_action_history` — the history of those marks | `id bigint identity`, `workspace_id uuid`, `store_id uuid`, `action_id text`, `title text`, `grp text`, `status text` (open / done / skipped), `by_user text`, `at timestamptz default now()` |

Already there under another name:

- `ads_daily`: `lpv` → `landing_page_views`, `atc` → `add_to_cart`, `ic` → `initiate_checkout`, `value` →
  `purchase_value`, `v3` → `video_3s_views`, `p25/p50/p75` → `video_p25/p50/p75`
- `ads_account`: `account_status` → `status`; sync state → `sync_job` / `sync_run`; `token_expires_at` → `connection`
- `ads_ad` + `ads_creative`: `format`, `video_id`, `thumbnail_url`, `video_length_s` → `video_seconds`
- `fx_rate`: `currency` → `from_currency` + `to_currency`

Nothing to add, but needs a decision:

- **The team's Ads thresholds** (`ads.rules`, one JSON per brand) → a row in `setting` (key `ads.rules`), or one row
  per metric in `ads_target`.
- **Google keyword and product figures per day** (old `ads.g_daily`, kinds keyword and product): `ads_daily` keys rows
  by `entity_id uuid`, so each keyword needs an `ads_keyword` row and each product a `product` row first.
  - `product` is empty today.
  - Or add `item text` to `ads_daily` for Google's own id.
- **Old functions** `replace_daily`, `g_replace`, `save_lifetime`, `account_days`, `ad_windows`, `store_days`,
  `g_days`, `g_sum`, `reopen_action`: no columns. The code would do these as plain reads and writes, or they are
  rebuilt as functions.

---

## E. Creative

New table **`creative_concept`** (nothing like it exists):

| Column | Type |
|---|---|
| `id` | `uuid default gen_random_uuid()` primary key |
| `workspace_id` | `uuid not null` |
| `store_id` | `uuid not null` |
| `title` | `text not null` |
| `hook` | `text` |
| `angle` | `text` |
| `message` | `text` |
| `offer` | `text` |
| `funnel_stage` | `text not null default 'tof'` (tof / mof / bof) |
| `persona` | `text` |
| `insight_id` | `uuid` (no link: the old insight table is not in the new database) |
| `evidence` | `jsonb not null default '[]'` |
| `origin` | `text not null default 'ai'` (ai / human / mixed) |
| `status` | `text not null default 'idea'` (idea / approved / in_production / live / retired / rejected) |
| `created_by` | `text` |
| `created_at` | `timestamptz not null default now()` |
| `updated_at` | `timestamptz not null default now()` |

Creative also reads the Ads tables (accounts, ads, daily figures), so it needs section D too.
