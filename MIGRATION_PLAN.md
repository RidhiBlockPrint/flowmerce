# Moving Flowmerce to the new Supabase (ERP TEST): fit check and plan

Checked 30 Nov 2026, read-only. Nothing was written to either database.

- **Old database:** the free project `vohvfkkvrleibiyxopss` (erp@ridhihome.com's account). The live app uses it
  through schemas `ops`, `cro`, `ads`, `creative`.
- **New database:** ERP TEST, project `xkpktnsdmpkwaingvdbd` (the Supabase plugin is connected to this one).
  Flowmerce uses schema `flowmerce`. The same database also holds the ERP, HR, production, sales, stock and Sellora
  schemas, so Flowmerce must only ever change `flowmerce`.

## Short answer

**Yes, the new database fits the backend, but only with the code in this test folder.** The code the live app runs
today asks for `ops.*`, `cro.*`, `ads.*`, `creative.*`, and none of those exist in the new database. The test-folder
code has one switch, `SHIPPING_SCHEMA`: `ops` reads the old database, `flowmerce` reads the new one. I checked both
today with the same code.

Five gaps are left. Four of them need fixing before the switch, and none of them is a redesign:

| # | Gap | Effect | Fix | Size |
|---|---|---|---|---|
| 1 | Ads: when an ad set is archived or deleted, the daily figures of its ads are not saved | Ridhi's ad-level spend for 1–26 Nov is **10.9% low** (₹6.03M vs ₹6.77M). CPC is 0.15% low. Ads, Creative and Ads-actions pages undercount older ads. Account totals are right | **Code done 30 Nov.** **To do: you run `new-database-sql/ads_keep_unlisted_ads.sql`**, then the next Ads round re-reads 90 days | Small |
| 2 | Shipping: more parcels looked late on the new database | 166 parcels showed "critical" (old: 39), and only 6 "invalid tracking" (old: 117). Four causes, see "Gap 2: what was found" below. **Not FedEx:** the FedEx check works in neither database (both `.env` files hold FedEx test keys) | **Done 30 Nov:** Amazon history copied (755 parcels) and `shipping_board_evidence.sql` run. Now **38 critical vs 39** on the old database. Still suggest one data fix to the database owner (`status_map`) | Done |
| 3 | Shipping banner says "No refresh has finished yet" | False alarm. The shared Shopify sync updated orders 5 minutes before the check, but two failed test runs from 27 Nov hide it | **Done 30 Nov.** The banner now follows the shared sync whenever it is there (`board.py` `freshness()`) | Tiny |
| 4 | Security: 24 `SECURITY DEFINER` functions in `flowmerce` can be called with the **public anon key** (including `ingest_shopify_orders`, `set_team_mark`, `job_start`, `job_finish`, `refresh_from_tracker`), and 7 views skip row security (`erp_order_link`, `erp_sku_link`, `erp_mcf_notes`, `variant_cost`, `erp_amazon_stock`, `erp_sellora_sales_daily`, `ai_daily_spend`). The views even grant the public key insert, update and delete | Anyone with the anon key could add fake orders or read ERP links, stock and costs | **Written 30 Nov:** `new-database-sql/security_lockdown.sql` (undo: `_rollback.sql`). The API logs show that only the secret service key calls these (the shared sync and Flowmerce), so nothing that runs today is affected. **Deferred by the owner (30 Nov): not run until the full build is complete.** Before running it then, check the API logs and signatures again | **Open on purpose** |
| 5 | Ads data stopped on 27 Nov (no Ads job runs on the new database yet) | Budgets, lifetime totals and recent conversions are 3 days old. Google purchases for 1–26 Nov are 9% lower (304 vs 334), because Google adds conversions late. Spend matches | Nothing to build: it fills itself once the Ads job runs on the new database. Check it after the first run | — |

### Gap 2: what was found (30 Nov, read-only)

The same code ran on both databases. I matched each of the new board's 166 critical parcels to the same tracking
number on the old board, and checked the rows behind them in the new tables.

| Parcels | Old board | New board | Why | Fix |
|---|---|---|---|---|
| **103** (+ some of the 8 below) | Invalid tracking | Critical | Shopify only says `FULFILLED`: a label exists, but no carrier has said anything (0 events). The old import read a word missing from its status map as **"pending"**, which the board flags as invalid tracking after 3 days. The new import (`flowmerce.ingest_shopify_orders`) reads any word missing from `flowmerce.status_map` as **"in_transit"**, so the board ages it as a late parcel instead. 3,637 open tracking rows say `FULFILLED` / `MARKED_AS_FULFILLED` with no events (most are older than the board's 120 days) | **Ours:** in `flow_board`, treat `FULFILLED` / `MARKED_AS_FULFILLED` with no carrier event as pending. **Owner's call:** add those words to `status_map` as "pending" (the "in_transit" fallback is wrong for every app reading `tracking`) |
| **34** | Critical (33), on track (1) | Critical | **No scan times at all:** `tracking.last_scan_at` is empty on every open parcel. The import never writes it, and `scan` is empty. The board shows Shopify's last event **text**, but without its time the days are counted from dispatch. Example: # RBP8608 had a scan on 27 Nov, so the old board shows 2 days (on track) and the new one 12 days (critical) | **Ours:** `flow_board` takes the time and place of Shopify's newest tracking event (`fulfillment_event.happened_at`, city, province), as the old database did |
| **17** | Delivered | Critical | Amazon MCF parcels shipped in August. The old database still has their DELIVERED rows from earlier daily copies of the MCF sheet. Today's sheet starts on 29 Aug, so the new copy never had them. Every Amazon parcel the old database has and the new sheet copy lacks was looked up (see "Missing Amazon parcels" below) | **Copy** the 506 parcels that exist only in the old database into `mcf_sheet_row`, once now and again at the switch (an addition to `copy_team_data.py`) |
| **4** | Delivered | Critical | DHL parcels Shopify marked delivered on 8–12 Oct (`fulfillment.delivered_at` is set), which Shopify later relabelled `NOT_DELIVERED`. The old import kept the delivery. The new one drops it, because `tracking.delivered_at` stays empty and `NOT_DELIVERED` falls back to "in_transit" | **Ours:** in `flow_board`, a fulfilment Shopify ever marked delivered stays delivered ("nothing undoes a delivery", as the board already does for FedEx and Amazon) |
| **8** | Not there | Critical | The old database never had these tracking numbers; the new sync's history is more complete. They are real parcels, and most say only `FULFILLED`, so with the first fix they become "invalid tracking" | Nothing beyond the first fix |

#### Missing Amazon parcels: where each one is (30 Nov, read-only)

The old database has 757 Amazon MCF parcels (by tracking number) that the new sheet copy (`mcf_sheet_row`) does
not have. 648 of them are delivered. Each one was looked up in every new-database table that holds tracking
numbers or orders:
- Shopify's tracking, fulfilments, carrier events and orders.
- `mcf_order` / `mcf_package`, which are empty.
- The ERP's MCF notes (`sales.shopify_order_notes`).
- The ERP's sales orders (`sales.orders`).

The full list, one row per parcel with old and new status: `compare-old-new/amazon-missing/amazon_parcels_missing_in_new_db.csv`.

| Group | Parcels | In the new database | What to do |
|---|---|---|---|
| A | 251 (RBP 154, CPC 97) | Yes: Shopify itself shows them delivered (250 of 251) | Nothing for the board. Copy only to keep the Amazon history complete |
| B | 122 (RBP 75, CPC 47) | The tracking number is there, but Shopify has no delivery: only `FULFILLED`, or carrier events that stop before delivery. The old sheet copy is the only delivery record | Copy from the old database |
| C | 60 (RBP 46, CPC 14) | The Shopify order is there, but under a different tracking number (Amazon split or replaced the package) | Copy from the old database |
| D | 324 (CPC 274, RBP 50) | **Nowhere.** These are not Shopify orders and are not in the ERP's sales orders either. Order ids: 180 have 18 digits, 50 have 10 digits (both look like other marketplaces), 5 are Walmart (`WMT-`), 4 are `CONSUMER-`, and 85 were entered by hand under a customer's name | Copy from the old database: no other record exists |

So **506 parcels (B + C + D) exist only in the old database**, and 398 of them are delivered. 150 of the 506
shipped since 27 Nov and come back once the daily sheet copy runs on the new database. The rest, mostly shipped
before 29 Aug, are no longer on the sheet and are lost unless they are copied. The copy only adds rows the new
database lacks; it never changes a row the daily copy wrote.

Expected after the fixes: about 35–40 critical parcels (old: 39) and the "invalid tracking" checks back near the
old count. To be confirmed by running `compare-old-new/parity.py` again. Also seen: the new database calls many
Amazon (TBA…) and DHL parcels kind `own` where the old one said `mcf` / `india`. That changes labels, not
categories, so it is worth fixing in the same view.

### Delivered by any source = closed (owner's rule, 30 Nov)

**The rule:** a parcel that any source calls delivered is closed in Flowmerce, with no Critical and no check,
whatever the carrier. Sources include:
- Shopify: its status, its delivered time, or a carrier event.
- The carrier itself.
- Amazon: the MCF sheet, or Amazon's own tracking.
- Another parcel of the same order.

Only Flowmerce changes; no other schema and no order or tracking table is touched.

**Why parcels with a carrier and a tracking link sat under "Tracking missing" / "Checks":**
- The board lists an order once, under its worst section. One parcel of the order without a tracking number pulls
  the order's other, tracked parcels into "Tracking missing" (e.g. #5781, #5942).
- Amazon parcels show under Checks ("Amazon parcel not on the Shopify order" / "Add tracking") until Amazon's
  delivery reaches Flowmerce. The new database's sheet copy has not run since 27 Nov, so Amazon's 27–29 Nov
  deliveries were not in it yet.

**Every open parcel on the new board (580) was checked against every source** (`compare-old-new/delivery-proof/`):
- Shopify: tracking, fulfilments and carrier events.
- The Amazon MCF sheet copies in both databases.
- The old database's Shopify view.
- Amazon's own public tracking for all 204 open Amazon (TBA…) parcels on either board.

**Amazon's tracking answered for all 204:**

| Answer | Parcels |
|---|---|
| Delivered | 143. These include **104 August "invalid tracking" parcels** that no database had, because they shipped before the oldest sheet copy |
| Label only (not shipped yet) | about 40, late November |
| Still moving | 8 (6 in transit, 2 out for delivery) |
| Lost | 4 |
| Undeliverable | 2 |
| Delivery attempted | 1 |
| Delayed | 1 |

6 of the "delivered" answers carry a delivery date months before the parcel shipped (Amazon re-uses numbers). They
are not trusted and are listed for a person to check.

**Done (code, tested, not committed):**
1. `shipping/board.py`: "delivered" in any wording counts ("Package delivered near the front door", "Your package
   was delivered"), but not "not delivered", "out for delivery", "attempted", "will be delivered" or "to the sender".
2. `shipping/amazon_mcf.py`: Amazon's word also reaches fulfilment rows that read a shared tracking number.
3. `shipping/board.py`: a delivered parcel too old to be listed (over 100 days) still closes its order's other
   parcels. On the new board this closed 7 parcels at once (# 2761 and 6 August Amazon parcels).
4. `scripts/mark_carrier_delivered.py`: ticks as Delivered (Flowmerce's own team mark, the same tick a person gives)
   every parcel Amazon's tracking calls delivered, with a note naming the source and date.
   - It never changes a person's mark.
   - It never ticks lost, undeliverable or still-moving parcels.
   - It never ticks a delivery dated more than 10 days before the ship date.
   - `copy_team_data.py` keeps these ticks at the switch.
   - **Written 30 Nov with your OK: 132 parcels ticked** (07:20 UTC). A second run finds all of them "already
     marked". The switch-copy rehearsal keeps them (remove 0). The one mark a person had made is untouched.

**The new board, 30 Nov:**

| Section | This morning | After the code fix | After the ticks | After the Amazon sheet copy |
|---|---|---|---|---|
| Invalid tracking | 174 | 169 | 59 | **48** (46 hand checks) |
| Critical | 38 | 38 | 37 | **37** |
| Tracking missing | 9 | 9 | 9 | 9 |
| Checks | 31 | 31 | 31 | 33 |
| Yellow | 8 | 8 | 2 | 0 |
| On track | 320 | 318 | 280 | 281 |
| Open parcels | 580 | 573 | 418 | **408** |

**Amazon sheet copy, 30 Nov (with your OK):** Flowmerce's "Sync now" copied 6,375 rows from today's MCF sheet into
`mcf_sheet_row`, at 07:24 UTC.
- The new database now has 7,251 Amazon rows, 6,875 of them delivered (118 more than before). There are no
  duplicates, and the run is logged as OK.
- It closed 11 more parcels on the board (Amazon, USPS and UPS parcels that Amazon reports delivered).
- After the switch this copy runs by itself every day at 09:00 IST. It is off only in this test folder.

**Still needing attention: 127 parcels.**

| Carrier | Parcels |
|---|---|
| No carrier name | 40 |
| FedEx | 33 |
| Amazon | 23 |
| USPS | 20 |
| DHL | 10 |
| UPS | 1 |

The Amazon ones are mostly the lost, undeliverable, attempted, still-moving and re-used-number parcels listed by
the tick tool.

**Still open after that, and why:**
- **Amazon rows (8):** the 8 Amazon-only rows the ticks cannot reach close when the daily Amazon sheet copy runs on
  the new database.
- **The parcels still in hand checks:** about 50 invalid tracking, 37 critical, 27 checks and 9 tracking missing.
  By carrier: 40 with no carrier name, 32 FedEx, 22 USPS, 10 DHL and 20 Amazon. They need:
  - FedEx production keys (the FedEx check is built; the keys are sandbox keys);
  - USPS and DHL tracking keys, or a person to check them;
  - the tracking number added in Shopify for the "Unknown carrier" ones.

Small things, not blocking: the AOV comparison baseline is about 1.5% different (the new database keeps more order
history), shipment numbers (`seq`) on the Problems tab start at 2 for some parcels, and CRO alarm rules come back
in a different order.

## What was checked, and how

1. **Every read page of the backend on the new database:** 106 calls (Shipping, CRO, Ads and Creative, both
   brands). All returned 200. The one exception is CPC "search terms", which says "no Google Ads account for CPC",
   the same as today.
2. **Side by side:** the same code on the old database (port 8789) and the new one (port 8788), same pages, same
   dates (1–26 Nov). Scripts: `compare-old-new/` (`smoke.py`, `parity.py`, `run_olddb_8789.py`), so this can be
   run again after the fixes.
3. **Straight from the tables:** orders, ads and shipments added up in each database.

| Part | Result |
|---|---|
| Orders | **Same.** 1–26 Nov: CPC 776 orders / $70,323.23, RBP 1,556 / $170,634.97 in both. The shared sync keeps the new database current (last order synced minutes before the check) |
| CRO | **Same** on sales breakdown, trend, order health, discounts, products, customers and experiments. Only the AOV baseline differs (see above) |
| Ads, Meta, CPC | **Same** for every ad that is in both databases (1–15 Nov: spend, impressions, LPV, ATC, purchases, value all equal) |
| Ads, Meta, Ridhi | **Gap 1.** For 1 Nov alone, 16 ads with ₹26,094 of spend are missing; one of them is a still-active "Copy" ad with ₹13,240 |
| Ads, Google | Spend is the same (5,810.91 vs 5,806.53). Conversions are lower (gap 5) |
| Creative | Gets gap 1 from Ads (it reads the same per-ad figures) |
| Shipping | All screens load. The counts are not comparable yet: the new database has more history (shipments CPC 8,810 / RBP 9,675; old 3,419 / 7,362), and many more parcels look late (gap 2, cause still open) |
| Team entries | Alarms, alerts, recommendation marks, the rupee rate and the parcel mark were copied on 27 Nov (`TEAM_DATA_COPY_PLAN.md`) |

**Be careful with port 8787:** the server running there now is a **test-folder copy reading the new database** (jobs
off), not the main app. The real main app (old database) is not running on this PC. Stop the 8787 copy before
starting the main app, or the two will be mixed up.

## Who fills the data (owner's decision, 30 Nov)

**The database team fills and refreshes all source data**: Amazon, carriers, Meta, Google and Shopify, old and new.
Flowmerce does no data filling of its own. It changes only its own code and views, and writes only what people type
into it.

The request to that team is published at https://claude.ai/artifact/Ux6iW79bcsmN8jmU1hjSsA. It covers every table
Flowmerce reads that is empty or stale, the columns, how often to refresh, and the history needed. In short:

| Priority | Data | Tables | Today | History needed |
|---|---|---|---|---|
| 1 | Amazon MCF | `mcf_order`, `mcf_item`, `mcf_package` | empty | from 1 Jun 2026 |
| 1 | Carrier tracking | `tracking` scan columns, `scan` | no scan times, no scans | the last 120 days |
| 1 | Meta and Google Ads | `ads_*` | stale since 27 Nov | from 1 Jun 2026 |
| 2 | Shopify analytics for CRO | 11 `sq_*` tables | empty | 13 months |
| 2 | 3 fixes in the shared Shopify import | `status_map`, `ingest_shopify_orders` | — | — |

**Done 30 Nov: Flowmerce's own data jobs are off on the new database** (code, tested, not committed). With
`SHIPPING_SCHEMA=flowmerce`, three things never run, whatever the settings say:
- the Ads copy (Meta and Google);
- the Amazon MCF sheet copy;
- the FedEx check.

Their buttons ("Sync MCF sheet now", "Check FedEx now", `POST /api/ads/sync`) answer "off". The Shipping page's
data-source card says the database team fills the data. The old database keeps every job.

How it was checked:
- 873 unit tests pass.
- The jobs trial ran with every switch on: only the CRO alarms started, and no Ads, Amazon or FedEx run was
  written.
- The card was checked in the browser.

This replaces Phase 0 step 4 below: Flowmerce no longer runs the Ads job, the database team fills `ads_*`.

## The smarter way to move: switch the source, don't copy the database

A full database copy (`pg_dump` → restore) would not work here. The new database is a different design (uuid store
ids, split tables), and the outside Shopify sync already fills it. Every source can be read again:

- **Shopify orders, fulfilments, tracking:** already flowing into the new database by the shared sync. Flowmerce's
  own Shopify poll must stay **off** there (two writers).
- **Meta and Google:** Flowmerce reads 90 days again by itself (it did this once on 27 Nov).
- **FedEx and the Amazon MCF sheet:** asked again by the FedEx job and the daily sheet copy.
- **Only what people typed in** (alarms, notes, marks, experiments, rules, concepts) is copied, with
  `Flowmerce/scripts/copy_team_data.py`. It has a rehearsal mode and can be run as often as needed.
- **SEO & Blog** stays on its own local file (backed up by Litestream). It is not part of this move.

Because the same code works on both databases, the switch itself is just **three settings on the hosted app**,
and going back is the same three settings.

### Phase 0: close the gaps (in this test folder)

1. ~~Fix gap 1 and gap 3~~ **Done 30 Nov** (code and tests, see "Done on 30 Nov" below). **You:** run
   `new-database-sql/ads_keep_unlisted_ads.sql` in the Supabase SQL editor (undo:
   `ads_keep_unlisted_ads_rollback.sql`).
2. ~~Find the cause of gap 2~~ **Found 30 Nov** (see "Gap 2: what was found").
   - **Done 30 Nov:** the Amazon sheet history copy (`copy_team_data.py`) added 755 parcels, 647 of them
     delivered. Critical parcels on the new board went from 166 to 149 (the 17 August Amazon parcels). Run it
     again at the switch.
   - **Done 30 Nov:** `new-database-sql/shipping_board_evidence.sql` was run by you (undo: `_rollback.sql`, from
     the copy saved in `fm_backup.view_defs` at 06:56 UTC). It reported 3,763 label-only parcels now pending,
     14,670 with a scan time and 14,187 delivered, exactly as the read-only test predicted. The view's options and
     grants are unchanged.
   - **Gap 2 closed.** The same code on both databases, Shipping board, 30 Nov:

     | | Old DB | New DB |
     |---|---|---|
     | Critical | 39 | **38** |
     | Invalid tracking (hand checks) | 120 | 132 |
     | Other hand checks | 19 | 23 |
     | Exceptions | 147 | 162 |
     | Open parcels | 430 | 580 |
     | Delivered in the last 30 days | 2,992 | 3,326 |
     | Data banner | fresh | fresh |

   - **The extra open parcels on the new board are real.** 164 open parcels are not on the old board: 159 were
     dispatched 20–30 Nov (118 on track), and 127 are not in the old database at all. The old app's direct Shopify
     read per store last succeeded on **19 Nov** and has shown "running" since, so the old database has been
     missing part of each day's shipments for 11 days. The new database's shared sync has them. That is another
     reason to switch soon, and the old numbers should not be treated as the truth for late November.
3. Write gap 4's SQL into `new-database-sql/` (with a rollback file) for you to run, after checking who uses the anon
   key.
4. Run the Ads job once on the new database (`jobs-trial-new-db`). It re-reads 90 days for both brands, writes to the
   new database, and uses Meta's limit, which is shared with the live app. The FedEx check stays off until there are
   production keys.
5. Run `compare-old-new/parity.py` again. **Done when** every difference left has a known reason.

### Done on 30 Nov (in this test folder, not committed)

- **Gap 1, Ads:**
  - `ads/meta.py`: Meta's daily figures now also bring each ad's name, ad set and campaign (ids and names).
  - `ads/sync.py`: counts any ad-days the database still could not keep per ad, logs them, and returns them as
    `dropped`.
  - `new-database-sql/ads_keep_unlisted_ads.sql`: `ads_replace_daily` makes placeholders (status ARCHIVED) for
    campaigns, ad sets and ads that Meta's lists leave out. It never changes a row that is already there, and it
    adds what it still cannot keep to `rows_failed` on the run. It also marks both Meta accounts for a 90-day
    re-read.
  - The Ads page shows status ARCHIVED as "Archived or deleted".
  - The old database is not affected: its `replace_daily` ignores the new keys.
  - Tested: a read-only run of the new selects against the live new database (the missing Ridhi ad gets a
    placeholder under its real campaign; a row with no ad set is counted as dropped). The SQL file itself has not
    been run.
- **Gap 3, Shipping banner:** checked on a running server. It now says "fresh" and uses the shared sync's times
  from minutes earlier, where it used to say "No refresh has finished yet".
- **Tests:** 862 unit tests pass, 3 of them new. 9 tests were already failing before these changes, for reasons
  unrelated to them:
  - 8 read the old `db/central` SQL files, which are deleted in this folder.
  - 1 trips over a leftover `.next-quiet-8789` build folder.

### Phase 1: bring the code to the main folder (no change for the team)

5. Carry the test-folder changes into `D:\Flowmerce Main` (the file list is in `git status` here). Commit and push
   **from the main folder only**, never from this test folder.
6. Deploy the hosted app with its **current** settings (`SHIPPING_SCHEMA=ops`, old URL and key). The pages must look
   the same as before: today's check already ran this code on the old database.

### Phase 2: the switch (about 30 minutes, at a quiet hour)

7. Run `copy_team_data.py` (rehearsal, then write) so the team's latest entries are in the new database.
8. Change three settings on the hosted app (Render): `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`,
   `SHIPPING_SCHEMA=flowmerce`. Also set `SHIPPING_REFRESH_MINUTES=0` (the shared sync owns Shopify there), then
   restart.
9. Check: Shipping board and banner, CRO overview and alarms, Ads overview for both brands, Creative, and that the
   Ads and FedEx jobs finish their first rounds.

### Phase 3: after the switch

10. **Going back** in the first days = the three old settings. Entries typed into the new database in the meantime
    would then have to be copied back by hand, so decide within 1–2 days.
11. The old free project may pause when nothing uses it. Take one full backup (`pg_dump`) right after the switch
    and keep it for at least 30 days, then retire the old project.
12. Delete the old SQL folders (`Flowmerce/db/central`, `supabase/`; already deleted in this folder) from the main
    repo, so nobody runs them against the new database.

## Decisions needed from you

1. ~~Go-ahead for Phase 0 fixes 1 and 3~~ (given and done 30 Nov). **Run `ads_keep_unlisted_ads.sql`** when you are
   ready.
2. **Who owns the security change (gap 4)?** The new database is shared with the ERP, HR and Sellora apps, so the
   people running those must confirm that nothing of theirs calls these functions with the anon key.
3. **OK to run the Ads job once on the new database** (Phase 0, step 4), after the SQL file.
4. **FedEx production keys** (from the FedEx Developer project, Track API). Without them the FedEx check works in
   neither database.
5. **A date for the switch.**
