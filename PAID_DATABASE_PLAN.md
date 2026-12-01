# Flowmerce on the paid Supabase, as its owner: the move plan

Written 1 Dec 2026, based on read-only checks of both databases that day.

## What changed

- **Who fills the data:** Flowmerce (we) now owns schema `flowmerce` in the paid Supabase project (ERP TEST,
  `xkpktnsdmpkwaingvdbd`). We fill the data ourselves and add webhooks for live changes and live alerts. This
  replaces the 30 Nov decision that the database team fills everything.
- **What stays off limits:** the other schemas in the same project (ERP, HR, Sellora, `backend`, …) are still not
  ours.
- **Table shapes stay stable:** ERP views read our tables (`erp_order_link`, `erp_mcf_notes`, …), so renaming or
  dropping columns would break them.

## Who writes what today

| Data | Writer today | State |
|---|---|---|
| Shopify orders, lines, fulfilments, events, tracking, refunds | The database team's sync engine: Google Cloud Functions project `price-research-48ff3`, driven by `flowmerce.sync_job` (orders every 15 min, refunds every 30 min) plus 12 Shopify webhook topics per store | Live |
| Shopify catalogue, stock, analytics (`sq_*`) | Same engine (catalogue hourly, analytics every 6 h) | Live; landing pages still loading |
| Amazon MCF orders and parcels, FBA stock | Same engine (MCF every 5 min, FBA every 6 h) | Live. Amazon calls are split between the ERP's Amazon backend and an Apps Script (`backend.controls`, which also splits Amazon's API limits) |
| Meta and Google Ads | Nobody since Flowmerce's one copy on 27 Nov | Stale |
| Carrier tracking (scans, delivered dates from FedEx, USPS, DHL, UPS) | Nobody | Missing |
| Team entries (ticks, notes, alarms, experiments, concepts) | Flowmerce | In sync with the old database (rehearsed copy: 26 s) |
| Live alerts | None on the new database. The old app polls every 15 min | Missing |

**Decision (owner, 1 Dec): reuse, don't rebuild.** "We don't want to build from scratch, but if something is
missing from anywhere, build it only for the required purpose." So:
- the existing sync engine keeps filling everything it fills today, and we take over running it;
- the existing Shopify webhooks stay as they are;
- Flowmerce's existing code (the Ads copy, the FedEx check) is switched back on where it fills a gap;
- new code is written only for what nothing covers today: carrier tracking beyond FedEx, and the live-alert layer;
- gap 6 is built, because the new Creative features require it.

**The rule from here on: one writer per table.** Two programs writing the same table is how data goes wrong
silently. Every step below hands a table from one writer to the other on a set day, never with both running.

## Phase 0: take ownership safely (first, this week)

1. **Take over running the existing engine (nothing is rebuilt).** From the database team, get:
   - access to the Google Cloud project `price-research-48ff3`, with its Cloud Functions' code, schedules and
     secrets;
   - access to the Apps Script and the Google account that owns it, or a move of the script to an account we hold;
   - a short handover note: what each of the 14 `sync_job` jobs and the 12 webhook topics does, where it writes, and
     how to restart it.

   Until we hold these, the engine keeps running as it is. If it breaks, only they can fix it, so this comes first.
2. **Close the security gap (gap 4) now.** It is ours to fix. Re-check the API logs, then run
   `new-database-sql/security_lockdown.sql`, so the public key can no longer write orders or read ERP data.
3. **Backups before any change:**
   - turn on point-in-time recovery on the paid plan;
   - take a daily dump of schema `flowmerce`;
   - take one dump of the free database too.
4. **One place for keys:** the host's secret settings and Supabase Vault. `flowmerce.connection` already keeps
   only secret *names*. Keys never go into chat, the repository or the data-request page.

## Phase 1: fill what nobody fills (no clash with anyone)

5. **Meta and Google Ads.** Flowmerce's Ads copy already works on this database (it ran on 27 Nov), so:
   - switch its "database team fills this" gate back on for Ads;
   - run `new-database-sql/ads_keep_unlisted_ads.sql` (so archived and deleted ads keep their days);
   - load from 1 Jun 2026;
   - then run hourly (the last 3 days) and at least every 20 h (the last 28 days).

   The exact Meta rules are in the "Meta definitions" section of the data-request page. Meta's limit is shared
   with the live app until the switch.
6. **Carrier tracking.** It writes `tracking` (status, last scan, delivered) and `scan`, one row per carrier event.
   A delivery from any source is final. Two ways:
   - **A. Each carrier's own API.** FedEx is already built (`shipping/fedex.py`); USPS, UPS and DHL are new.
     Mostly polling: we ask every few hours.
   - **B. One tracking service** (for example AfterShip, 17TRACK or Ship24). One connection covers every carrier,
     and it **pushes** each new scan to a webhook, which is what live alerts need. It costs a monthly fee per parcel
     volume.

   **Recommended: B**, keeping the FedEx API as a backup.

## Phase 2: webhooks and live alerts (reuse what is live, add only the alert layer)

7. **Shopify webhooks already work: keep them.** Each store sends 12 kinds of events (orders, fulfilments, refunds,
   returns) to the engine's Cloud Functions. They land in `raw_webhook_event` (28,781 since 24 Nov) and reach the
   tables within minutes. Add a topic only if an alert needs one that is missing (for example
   `fulfillment_events/create` for scan-level alerts), through the same engine.
8. **New webhook receivers only where nothing exists:**
   - **The tracking service's scan pushes** (step 6). One small Supabase Edge Function checks the signature, stores
     the event in `raw_webhook_event`, and updates `tracking` and `scan`.
   - **Amazon MCF:** no new receiver. The engine already checks Amazon every 5 minutes, which is live enough for
     alerts.
9. **The safety net exists:** the engine's 15-minute order sync and 5-minute Amazon sync already fill anything a
   webhook misses.
10. **Live in Flowmerce:**
    - **Live pages:** Supabase Realtime on the tables the pages show (`tracking`, `shop_order`, `mcf_package`,
      `cro_alert`), so the Shipping board and alerts update without a refresh.
    - **Alerts:** alert rules (a parcel turns critical, delivered, undeliverable; CRO alarms; Ads spend jumps) write
      to `notification` (the table exists).
    - **Where alerts go:** Flowmerce shows them in the app, and sends them by email, WhatsApp or Slack (your
      choice).

## Phase 3: run the existing feeds as ours (no rebuild)

11. **Shopify and Amazon feeds stay on the engine.** Orders, refunds, catalogue, analytics, MCF and FBA keep running
    from the engine's 14 `sync_job` jobs. We only change a job when a Flowmerce requirement needs it, for example a
    shorter interval or an extra stream.
12. **Small fixes inside the engine, only when needed:**
    - tidy the duplicate Shopify connections (two per store today);
    - add any webhook topic an alert needs (step 7);
    - confirm that "a delivery stays delivered" holds in `ingest_shopify_orders`.
13. **Ads and carriers join the same run log.** Flowmerce's Ads job and the tracking writer record their runs in
    `sync_run`, like the engine's jobs, so one place shows every feed's health.

## Phase 4: move from the free database (the switch)

14. **The team's entries:** `copy_team_data.py`, rehearsal then `--write` (rehearsed 30 Nov: 26 s, all in sync).
15. **History that only the free database has:** see "Only in the free database" below. Copy what Flowmerce still
    uses. The SEO backup bucket (Litestream, `flowmerce-data`) moves to the paid project before the free one is
    retired.
16. **Code changes:**
    - the "database team fills this" gates become per-stream on/off settings, now that Flowmerce runs the jobs;
    - gap 6 (Creative's new features on this database) is built.

    Both follow the usual path: test folder → Main locally → GitHub.
17. **Hosting:** the paid host is built from GitHub `main`, as planned separately. **Only one scheduler** may run
    anywhere, because the SEO job writes to the live Shopify stores: the new host, Render and the local
    `run_seo.bat` app must never all have `SCHEDULER` on.
18. **Switch day:** follow `SWITCH_DAY.md`, updated for this plan: jobs and webhooks on, alerts checked.

## Phase 5: after the switch

19. Keep the free database's dump for 30 days, then retire the project.
20. Delete the old SQL folders (`db/central`, `supabase/`) from the repository.
21. Tell the ERP team the handover is complete, and which tables are now Flowmerce's.

## Only in the free database

Inventory of 1 Dec 2026 (row counts in the free database's schemas `ops`, `cro`, `ads`, `creative`). Most of it is
already in the paid database in a better form, or can be read again from its source. What still needs moving:

| Free database | Rows | What to do |
|---|---|---|
| `creative.ad_tag`, `rule`, `season`, `concept` | 121, 2, 10, 1 | **Copy.** The team's own Creative work (tags, rules, seasons). Do this together with gap 6, once its tables exist in the paid database |
| `ops.status_map` + `carrier_aliases` | 32 + 15 | **Merge.** Flowmerce's carrier-word rules. The paid `status_map` has only 15 rules, so add the missing words with the new tracking writer (phase 1, step 6) |
| `ops.shipping_exceptions` | 42 | Open ones are already copied by `copy_team_data.py`. Closed ones are history only |
| `ops.settings` | 14 | Flowmerce's own settings keys are copied by `copy_team_data.py`; check the rest once at the switch |
| `ads.*` (daily 15,290 rows, 27 Aug – 1 Dec, plus campaigns, ad sets, ads) | | **Don't copy:** re-read from Meta and Google, which is more correct (late purchases, archived ads). Only the FX rate (1 row) is already copied |
| `ops.fedex_tracking` | 188 | **Don't copy:** FedEx is asked again by the new tracking writer |
| `ops.tracking_scans`, `ops.events` | 69,401, 15,694 | **Don't copy:** the paid database has Shopify's own carrier events (`fulfillment_event`, 88,234 rows) |
| `ops.shopify_orders`, `orders`, `shipments`, `tracking_numbers`; `cro.orders`, `order_lines` | 9,519 – 10,922 each | **Don't copy:** the paid database has more and fresher (17,278 orders since 2021) |
| `ops.amazon_mcf_packages`, `amazon_mcf_sheet` | 7,397, 7,668 | **Done:** the paid database has 11,129 Amazon parcels, and the sheet history was copied on 30 Nov |
| `cro.alarm_rules`, `alerts`, `recommendation_status` | 3, 5, 1 | **Done:** copied by `copy_team_data.py` (in sync) |
| `creative.product`, `collection` | 1,088, 146 | **Don't copy:** the paid database has Shopify's catalogue (1,545 products, 135 collections) |
| Empty in the free database | | `rate_cards`, `shipping_costs`, `shipping_claims`, `return_cases`, `people`, `stock`, `webhook_inbox`, `experiments`, `change_log` and more: nothing to move |

Plus, outside the database tables: the SEO backup bucket (Litestream, `flowmerce-data`) in the free project's storage.

## Decisions needed from you

1. ~~The existing sync engine~~ **Decided 1 Dec:** reuse it and run it ourselves. Build only what is missing. Next:
   get access to its Google Cloud project and its Apps Script (phase 0, step 1).
2. **Carrier tracking:** each carrier's own API, or one tracking service with webhooks (recommended)?
3. **Where the one new webhook receiver runs** (for the tracking service): a Supabase Edge Function (recommended), or
   Flowmerce's backend on the paid host?
4. **Alert channels:** in-app only, or also email, WhatsApp or Slack?
5. **Amazon:** who calls Amazon for MCF data, given that the ERP's Amazon backend shares Amazon's limits?
6. **GitHub:** Phase 1 was pushed on 1 Dec. Is the "no push until the whole migration is done" rule still on?

## A rough order

| When | What |
|---|---|
| Week 1 | Phase 0 (access to the engine, security, backups); switch Flowmerce's Ads feed back on |
| Week 2 | Carrier tracking (the FedEx code plus a tracking service), the live-alert layer |
| Week 3 | Gap 6 (Creative), copy the team's Creative tags and rules, final rehearsal |
| Week 4 | Switch day, then retire the free database 30 days later |
