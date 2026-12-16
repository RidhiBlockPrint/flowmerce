# Plan: move the Flowmerce-Sync backend (Firebase) into the Flowmerce backend on the Droplet

Status: **plan and step 1 approved by the owner on 14 Dec 2026; steps 2-4 asked for on 15 Dec, step 5 (webhooks)
the same day.** Steps 1-5 are built (see each step for what is switched on where). Pointing the stores' webhooks at
Flowmerce changes Shopify settings and waits for the owner's go (section 5e).

## 1. What the owner asked for

> "this backend is now going to be closed soon … set up new code in the flowmerce main backend folder so that our
> daily sync of orders won't affect" (owner, 14 Dec 2026)

The Firebase project `price-research-48ff3` (codebase `flowmerce-sync`, folder `Flowmerce-Sync/` in
ravikumar7357/ridhi-apps) fills the shared database for Flowmerce. It will be closed. Its work must run on the
Droplet, inside the Flowmerce backend, before that happens.

## 2. What Firebase does today (read 14 Dec 2026)

Four Cloud Run functions, seven jobs. All were writing on 14 Dec (last run 05:49 UTC).

| Function | Job (`flowmerce.sync_job` stream) | Fills | Last 24 h |
|---|---|---|---|
| `flowmerceShopifyOrders`, every 15 min | `shopify.orders` incremental | orders, lines, parcels, tracking numbers, parcel scans | 96 runs, 1,845 orders |
| `flowmerceShopifyBackfill`, every 5 min | `shopify.orders` backfill | all older orders | finished 24 Nov; only skips now |
| (same 5-min timer) | `shopify.catalog` | shop, locations, collections, products, variants, stock per location; links order lines to products; attribution | ~7,000 rows |
| (same) | `shopify.refunds` | refunds and their lines, returns, return tracking | ~210 rows |
| (same) | `shopify.analytics` | the 11 `sq_*` ShopifyQL tables | ~26,000 rows |
| (same) | `amazon.mcf` | MCF orders, items, parcels, parcel tracking | ~2,750 rows |
| (same) | `amazon.fba` | FBA stock per SKU | **Ridhi: never finishes, ~768,000 rows a day** (CPC ~13,000) |
| `flowmerceShopifySetup`, every 30 min | — | keeps the app's 12 Shopify webhooks pointed at Firebase | — |
| `flowmerceShopifyWebhook` | — | re-reads an order the moment Shopify says it changed | ~2,350 messages a day |

Every write goes through a **database function** (`job_start`, `ingest_shopify_orders`, `job_finish`, `cat_ingest`,
`sq_ingest`, `mcf_*`, `webhook_*`). The functions keep the table logic, so moving the jobs needs **no SQL and no table
change**. They are granted to `service_role` only; Flowmerce's `SUPABASE_SERVICE_ROLE_KEY` is a secret key on the same
project, so it may call them.

`job_start` also takes a lock: while one copy of a job runs, a second copy is refused. So the Droplet and Firebase can
both run for a while without saving anything twice; they share one cursor in `flowmerce.sync_job`.

## 3. Approach

- New module `src/flowmerce/modules/sync/`, one file per job, Python (the TypeScript is rewritten, not copied).
- Shopify is read through the existing helper (`seo/integrations/shopify.py` `ask_once`), logged in with the
  **sync app** of each store (`FLOWMERCE_RBP_CLIENT_ID` / `_SECRET`, `FLOWMERCE_CPC_CLIENT_ID` / `_SECRET`, the same
  names as in Firebase). That app has `read_all_orders`, `read_reports` and stock access; the blog app does not.
  The store address is the existing `RIDHI_SHOPIFY_SHOP` / `CPC_SHOPIFY_SHOP`.
- The database through the existing client (`shipping/supabase.py` `client().rpc`).
- Each job is switched on by adding its stream name to the existing setting `NEW_DB_FLOWMERCE_FILLS`
  (today `ads,dhl,fedex`). Off by default.
- Each job runs in its own background thread, started with the other background jobs (`seo/app.py`
  startup). Only the Droplet lists the streams in `NEW_DB_FLOWMERCE_FILLS`, so only the Droplet runs them.

## 4. Steps

1. **Shopify orders, every 15 minutes** (`sync/orders.py`, `sync/order_map.py`, `sync/shopify_orders.py`). Built 14 Dec.
   The old-order backfill is not moved: it finished on 24 Nov.
2. **Refunds and returns; catalog with stock** (`shopify.refunds`, `shopify.catalog`; `sync/catalog.py`,
   `sync/shopify_catalog.py`, `sync/catalog_map.py`). Built 14 Dec, off until switched on.
3. **Amazon MCF orders and FBA stock** (`amazon.mcf`, `amazon.fba`; `sync/amazon.py`, `sync/amazon_sp.py`,
   `sync/amazon_map.py`). Built 14 Dec, off until switched on; needs the Amazon keys on the Droplet (section 5c).
4. **Shopify analytics** (`shopify.analytics`, the `sq_*` tables; `sync/analytics.py`, `sync/analytics_map.py`).
   Built 15 Dec, off until switched on (section 5d).
5. **Instant updates (webhooks)** (`shopify.webhooks`; `sync/webhooks.py`, `sync/webhook_setup.py`, `sync/api.py`).
   Built 15 Dec, off until switched on (section 5e).

Rollout for each step: switch on locally for one run, then on the Droplet beside Firebase, compare `flowmerce.sync_run`
counts for a day, then Ravi turns that Firebase job off.

## 5. Step 1 in detail

- Every 15 minutes (`SYNC_ORDERS_MINUTES`), for Ridhi then Cotton Print Club: `job_start` → read orders changed since
  the cursor (10-minute overlap, 25 a page, oldest change first) → `ingest_shopify_orders` once per page → move the
  cursor only after the page is saved → `job_finish` with counts. A round stops after 4 minutes a store and carries on
  next time.
- Privacy: no customer name, email, phone, street address or note text is passed on. The note gives only two facts
  (reship, "DONE"). Only city, state and country of the address are asked for.
- Shopify's limits: page size halves when a query is too expensive; waits when Shopify says slow down; keeps half the
  request allowance free for everything else.
- **Errors:** nothing here is shown to a person. A failed page is recorded as a failed or partial run in
  `flowmerce.sync_run` and logged; the next round starts from the last saved page. Missing sync-app keys: the job does
  not start and the log says which keys are missing.
- **Way back:** remove `shopify.orders` from `NEW_DB_FLOWMERCE_FILLS` and restart. Firebase keeps working meanwhile.

## 5b. Step 2 in detail (built 14 Dec 2026)

- Step 1 went live on the Droplet on 14 Dec at 07:16 UTC. Firebase stopped **all** its jobs at about 05:49 UTC the
  same day, so the catalog, refunds, analytics, MCF and FBA tables are stale until steps 2-4 are switched on.
- One background round every `SYNC_CATALOG_MINUTES` (5); each job decides itself whether it is due, exactly as in
  Firebase's catalog.ts: catalog after 55 minutes, a full pass after 24 hours (carried on next round when out of
  time, then products not seen are marked removed), refunds after 25 minutes. Both continue from Firebase's cursor.
- Shared with the orders job: `job_runs.py` (run log, lock, thread) and `shopify_store.py` (login, waits, retries).
- One change from Firebase: the refunds cursor moves after each saved page, so a failure part-way does not read the
  saved pages again (Firebase only moved it at the end).
- **Errors:** as step 1. In the catalog job each part (shop, locations, collections, products, links) fails on its
  own; the reasons are joined in the run's error.
- **Read-only check, 14 Dec** (blog app as a stand-in, nothing saved): 26 of 26 refunds identical to Firebase's rows;
  24 products identical in every field except three gaps Firebase had, all fixed (owner: "fix these gaps", 14 Dec):
  1. **Collections:** Firebase asked Shopify with API version 2025-07, which leaves out 12 Ridhi and 2 CPC
     collections (for example "Shop All", "Scallop & Ruffle Tablecloths"); Flowmerce asks with 2026-10, which lists
     all 95 and 61. Fixed by the move itself.
  2. **Stock held at Amazon:** Shopify lists its **Amazon Fulfillment** location (both stores) only when asked with
     `includeLegacy: true`, which Firebase never did, so that stock was dropped (for example 19 Coral Pink ruffle
     pillow covers). The job now asks for it and saves it with kind `amazon_fba`.
  3. **Shared pictures:** pictures used by two listings (the "-1" tablecloth copies) were kept under one product,
     because `product_image` was unique per media id. `new-database-sql/sync_catalog_pictures_locations.sql`
     makes it unique per product and lets `cat_ingest` keep the location kind; run it before switching the
     catalog job on (undo: the `_rollback.sql` beside it).
- **Way back:** remove `shopify.catalog` / `shopify.refunds` from `NEW_DB_FLOWMERCE_FILLS` and restart.

## 5c. Step 3 in detail (built 14 Dec 2026)

- **One background thread** (`sync-amazon`), every `SYNC_AMAZON_MINUTES` (default 5): for Ridhi then CPC, the MCF
  job (60 s a store), then the FBA job when due (every 6 hours, up to 180 s). Same database functions as Firebase
  (`mcf_ingest`, `mcf_need_detail`, `mcf_mark_detail`, `mcf_need_tracking`, `mcf_package_update`, `cat_ingest`
  kind `fba`): **no SQL to run**. Both carry on from Firebase's cursors.
- **Amazon keys:** `AMAZON_RBP_CLIENT_ID` / `_CLIENT_SECRET` / `_REFRESH_TOKEN` and `AMAZON_CPC_...`. In Firebase's
  Secret Manager they are `SP_CLIENT_ID` / `SP_CLIENT_SECRET` / `SP_REFRESH_TOKEN` (Ridhi) and `CPC_CLIENT_ID` /
  `CPC_CLIENT_SECRET` / `CPC_REFRESH_TOKEN` (CPC). Renamed so `CPC_CLIENT_ID` is not mistaken for the Shopify
  `CPC_SHOPIFY_CLIENT_ID`. Neither the Droplet nor this computer has them yet (checked 14 Dec).
- **Found and fixed, FBA stock (14 Dec):** in Firebase's last 2 days Ridhi's FBA job ran 568 times, never finished,
  and saved 1.55 million rows; `fba_stock` held **2 units** for Ridhi and 1,926 for CPC, while Shopify's Amazon
  Fulfillment location holds about 28,200 and 26,500. Two causes, read in `fba.ts`: (1) only the first page asked
  Amazon for the stock details, so every later page was saved as 0 units (confirmed 14 Dec by an 8-call read-only test
  approved by the owner: Ridhi page 1 = 2 units, exactly what `fba_stock` held; page 2 alone = 3,006; CPC page 1 =
  1,923 of its 1,926); (2) a 40-second limit for Ridhi's ~60 pages (about 2,960 SKUs), so the run never reached the end and started
  again every 5 minutes. Now every page asks for the details and the job has 180 seconds.
- **Not changed:** MCF reads, its to-do lists, and what is kept (no names or addresses; a scan place is city and
  state) are as in `mcf.ts`. MCF ran fine in Firebase (every run ok).
- **Way back:** remove `amazon.mcf` / `amazon.fba` from `NEW_DB_FLOWMERCE_FILLS` and restart.

## 5d. Step 4 in detail (built 15 Dec 2026)

- **One background thread** (`sync-shopify-analytics`), every `SYNC_ANALYTICS_MINUTES` (default 5): Ridhi then CPC,
  up to 120 s each (Firebase gave each store a share of what was left of its 5-minute run). Same questions, row shapes and database function (`sq_ingest`) as
  `analytics.ts`: **no SQL to run**. It needs the sync-app keys of step 1, which also need Shopify's `read_reports`.
- **Carries on from Firebase's cursor:** both stores had all 10 tables done to 10 Dec 2026 and refreshed on 14 Dec,
  so the first run reads 11 Dec as final and 12 Dec to today as the days still changing.
- **Per table:** 13 months of history in chunks, oldest first, up to 4 days ago (final, never read again); then the
  last 3 days and today again every 5.5 hours. A table fails on its own; it waits 24 hours before it is asked again
  (20 minutes when Shopify only said slow down). A failing required table (sales, sessions, hourly sessions,
  landing pages, product sales) makes the run partial; optional ones only keep their reason in the cursor.
- **Row limit (10,000 a question):** as in Firebase, a history chunk or a landing-page sales answer that reaches it
  fails the table; the refresh of the last 4 days is not checked (Ridhi's landing pages: 989 rows for 2 days).
- **Two small differences, on purpose:** a slow-down is recognised by "slow down" as well as "throttled" (the
  Python helper's wording); a cursor entry that is not an object starts that table again instead of stopping the run.
- **Reused:** the ShopifyQL reader is CRO's `shopifyql()`, through the sync app's shared waits and retries.
- **Days are UTC,** as in Firebase (the day boundary used to pick the spans, not the days Shopify reports).
- **Checked 15 Dec (read only, nothing saved):** 8-9 Dec asked again with the new code through the blog app, for
  sales, sessions, landing pages (with their sales), product sales and discount codes, both stores (12 Shopify
  calls). Rows, money totals and counts were identical to what Firebase saved, all 10 comparisons. Then hourly
  sessions, customer type, payments and web vitals: identical too (8 comparisons, 10 calls).
- **Site search fixed (owner, 15 Dec):** Shopify fills its site-search report in about 3 days late and keeps adding
  to it. Firebase marked a day final after 4 days and never read it again, so `sq_site_search_daily` was short (2 Dec:
  Ridhi 161 saved, 203 in Shopify; CPC 92 and 119) and 3 Dec and 6-10 Dec had no rows at all. Search days now stay
  open for 14 days (`SEARCH_FINAL_AFTER_DAYS`), the other 9 reports keep 4. The first refresh re-reads 2-15 Dec,
  which fills the missing days; no cursor edit needed.
- **Way back:** remove `shopify.analytics` from `NEW_DB_FLOWMERCE_FILLS` and restart.

## 5e. Step 5 in detail (built 15 Dec 2026)

- **The address:** `POST /api/hooks/shopify` (on the Droplet: `https://<host>/flowmerce/api/hooks/shopify`). It is the
  second address, after the workflow hook, that works without signing in, matched exactly (method and path) in both
  gates: the frontend's `middleware.js` and the API's guard in `seo/app.py`. Every other spelling still needs a
  session. While `NEW_DB_FLOWMERCE_FILLS` does not list `shopify.webhooks` it answers 404 and keeps nothing.
- **Each message proves itself:** Shopify's signature over the exact body must match the store's sync-app secret or
  its own webhook key from Shopify admin (`SHOPIFY_WEBHOOK_SECRET_RBP` / `_CPC`, optional). Otherwise 401.
- **Same database functions as Firebase** (`webhook_keep`, `webhook_done`, `ingest_shopify_orders`,
  `store_app_uninstalled`, `webhook_subscription_save`): **no SQL to run**. A resent message is answered and skipped.
- **Answered first, then saved:** Shopify gets 200 as soon as the message is kept; one background worker then reads
  that order again and saves it exactly as the 15-minute job does. If that fails, the reason is written on the kept
  message and the 15-minute job saves the order anyway. If the message cannot be kept, Shopify gets 500 and resends.
- **Deliberate difference: no customer details kept.** Firebase kept Shopify's whole message in
  `raw_webhook_event.payload` (name, email, address). Flowmerce keeps only the topic and the ids needed to find the
  order. Privacy messages (data request, customer and shop erasure) are kept and closed: nothing personal is stored.
- **Pointing the webhooks (`webhook_setup.py`), the one sync job that writes to Shopify:** every
  `SYNC_WEBHOOK_SETUP_MINUTES` (default 30) it makes sure the app's 12 webhooks (orders, refunds, parcels, returns,
  app uninstalled) point at `SYNC_WEBHOOK_URL`, moving the ones that still point at Firebase. It runs only with
  `shopify.webhooks` listed **and** `SYNC_WEBHOOK_URL` set. The 3 privacy webhooks are set by hand in the app's Dev
  Dashboard (Configuration, Compliance webhooks).
- **Switch-on order (each needs the owner's go, as it changes the live stores' webhook settings):** first list
  `shopify.webhooks` on the Droplet with `SYNC_WEBHOOK_URL` empty (the address answers, nothing moves); send one test
  message; then set `SYNC_WEBHOOK_URL` and restart, and the next round moves the 12 webhooks from Firebase. Firebase's
  `flowmerceShopifySetup` must be stopped first, or the two keep moving them back and forth.
- **Way back:** remove `SYNC_WEBHOOK_URL` and `shopify.webhooks` and restart; the webhooks then fail and Shopify drops
  them after its retries, while the 15-minute orders job keeps every order up to date. While Firebase still runs,
  Ravi starts its `flowmerceShopifySetup` again: within 30 minutes it points the 12 webhooks back at Firebase.
- **Body cap:** a message over 1 MB is refused (413) before it is read whole, as anyone can call the address.

## 6. Open questions for the owner

1. Ravi copies the sync-app logins (`FLOWMERCE_*_CLIENT_ID` / `_SECRET`) and, for step 3, the Amazon logins
   (`SP_*`, `CPC_*`) from Firebase Secret Manager into the Droplet's `.env`, as `AMAZON_RBP_*` / `AMAZON_CPC_*`
   (section 5c).
2. Instant updates: built (section 5e). Pointing the Shopify webhooks at the Droplet changes the stores' settings
   and needs its own go.
3. The date Firebase closes.
