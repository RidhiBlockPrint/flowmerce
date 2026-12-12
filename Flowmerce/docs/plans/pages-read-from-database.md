# Plan: every page reads from the database, never from Shopify or Google

Status: **approach approved by the owner on 10 Dec 2026** (decision 1). Decisions 2-5 are still open. **Step 1 built
locally on 10 Dec** (not yet on the Droplet): time zone and product list read from the database. Cotton Print Club's
time zone was wrong in `flowmerce.store` (America/New_York; Shopify says America/Phoenix) and was corrected by the
database team on 10 Dec at 05:30 UTC.

## 1. What the owner asked for

> "make sure that apis are not being used again and again when we are opening a page or flowmerce" (owner, 9 Dec 2026)

Opening any Flowmerce screen should only read our own database. Outside services (Shopify, Google
Analytics, Search Console, Clarity, Meta, FedEx, DHL, Amazon, Claude) are called only by the
Droplet's background jobs, or by a button a person clicks on purpose ("Sync now", "Refresh",
"Generate", publishing).

## 2. Where we are today (checked 9-10 Dec 2026)

Already database-only when opened: **Ads** (except Diagnosis › Store), **Creative**, **SEO & Blog**,
the Ads and Shipping parts of **Home**.

Still calling outside services when someone opens them:

| Screen | Calls | Why it is slow or costly today |
|---|---|---|
| **CRO** (Overview, Conversion, Segments, Landing pages and their detail, Traffic changes, Where, Site health, Trends, Checkout extras, Buy heat-map, Discount codes, Customers, Products, Drop points, Recommendations, Experiments, Ads landing) | Shopify reports (ShopifyQL), about 27 kinds; GA4 product views on Products | Answers are kept only in the server's memory (5 min to 6 h), so every restart, every new date range and every landing page asks Shopify again. Each read uses Shopify's report allowance. |
| **Nearly every CRO request** | Shopify "shop information" for the time zone | Kept 6 h in memory, so asked again after every restart, every 6 h and after a failed ask. The time zone is already stored in `flowmerce.store.timezone`. |
| **CRO › Products**, Ads diagnosis | Shopify product list (up to 80 pages, kept 6 h) | The shared sync already keeps `flowmerce.product` and `flowmerce.variant` fresh every hour. |
| **Home** sales strip and period cards | Shopify reports through CRO | Same as CRO. |
| **Ads › Diagnosis › Store** | 5 CRO reports | Same as CRO. |
| **Shipping** board (all its pages) | Shopify order notes, tags and fulfilment details, 50 orders a request | Built by a background refresher every 20 min, but on a cold start the first person to open it waits while it asks Shopify. |
| **Shipping** order drawer | Shopify tracking events, only when a parcel has no stored scans | Called while the drawer opens. |
| **CRO › Action plan** | Claude | **Fixed 10 Dec** (PR #263): opening no longer asks Claude. The section is to be removed. |

Not changed by this plan: the **Dropbox picker** (it calls Dropbox only when a person opens the
picker to choose a picture, which is a deliberate action) and every button listed in section 1.

## 3. The approach

**One idea for all CRO reports: the background job asks Shopify, saves the answer in the
database, and the page reads the saved answer.**

Today `cro/conversion.py` `run` already sits between every CRO report and Shopify, with an
in-memory cache. The change keeps every report's question and arithmetic exactly as it is, and
only changes where the answer comes from:

1. A new table **`flowmerce.cro_saved_report`** holds each answer: store, the question's
   fingerprint, the first and last day it covers, the answer, when the job read it, and when the
   job last needed it. Only the job writes this table.
   - **Fixed dates before the fingerprint.** Some questions are written relative to today
     (`conversion.daily` uses `SINCE -{days+1}d UNTIL today`). Before the fingerprint is made, every
     question is rewritten with its real dates worked out in the store's time zone, so an answer
     saved on Monday is never reused for Tuesday's "last 7 days".
   - **Same freshness rules as today** (`conversion.ttl_for`): an answer whose last day ended less
     than 3 hours ago (`SETTLING_HOURS`), or that includes today, is read again on every round; a
     settled answer is read again after 6 hours (`FINAL_TTL`), so late refunds still reach the
     figures exactly as they do now. Only answers for days more than 7 days old are trusted without
     re-reading (a new rule; **owner decision 5**).
2. **The Droplet's CRO job** (already running every 15 min) fills it. It already "warms" 24 reads
   each round in `service.warm_views`; those reads now save to the table instead of memory. The
   list grows to cover the date-picker choices people use most (section 7, decision 4) for both
   stores. It keeps the existing rule of leaving 400 report points for Shopify's own limit and the
   2-second pause after each Shopify read.
   - **Cap per round:** at most 60 Shopify reads per round (both stores together, re-reads first,
     then the to-do list). At about 2-3 seconds a read that is a round of about 3 minutes inside the
     15-minute cycle. Step 2 logs the real points and seconds per read; if a round cannot finish in
     10 minutes or the points run low, the date-range list is cut before the switch goes on.
3. **A page request never calls Shopify.** If the answer is saved, it is shown with "Read at
   10:15". If it is not saved yet (a custom date range, a landing page nobody has opened, a fresh
   install), the page says *"Being read from Shopify, ready within 15 minutes"* (within 30 minutes
   when the to-do list is long) and no figure is invented while waiting.
   - **The to-do list** is a second table, **`flowmerce.cro_report_request`**, one row per store
     and question fingerprint, added with insert-or-ignore, so opening the same page ten times adds
     one row. Pages only add rows; the job removes a row once its answer is saved. At most 30 rows
     are worked per round, oldest first; rows older than 2 days are dropped. Because it is a table,
     a restart loses nothing.
4. **Clean-up:** answers the job has not needed (not in its range list and not requested) for 120
   days are removed by the job. Pages never write to the saved-report table, so the job remains its
   only writer.

Smaller pieces, same rule:

- **Time zone:** read `flowmerce.store.timezone` (already used as the fallback). Shopify's shop
  information is no longer asked on page requests (`service.store_timezone`, `conversion.ttl_for`,
  `products.ga4_ttl`).
- **Product list:** read `flowmerce.product` + `flowmerce.variant` instead of the Shopify product
  list. Checked 10 Dec: the shared sync keeps both stores' products there (Ridhi 1,060, Cotton Print
  Club 504; refreshed hourly, newest 04:23 UTC). `product.external_id` is Shopify's product id in
  the form `gid://shopify/Product/<number>`, so the number is taken from it to match today's key;
  `product_type`, `title` and `handle` are there; the price is `variant.price`, stored as dollars
  with cents (e.g. 11.99, currency USD), and the lowest active variant price gives "from $X", turned
  into whole cents once, where it is read. Removed products (`removed_at` set) are left out.
- **GA4 product views (CRO › Products):** asked by the job and saved in the same table, like the
  Shopify reports.
- **Shipping board:** only the background refresher builds it. After a restart, the page shows
  "Shipping board is being built (about a minute)" until the first build is done, instead of the
  first visitor's request asking Shopify. The order notes it needs stay in memory for 1 hour as
  today, asked only by the refresher.
- **Shipping order drawer:** shows the scans we store (FedEx, DHL, and the shared sync's 20
  latest per parcel). The Shopify fallback moves behind a "Load Shopify's tracking events" button
  in the drawer. **Owner decision needed** (section 7).

### Why not read the shared sync's `sq_*` tables instead?

The shared sync already copies some Shopify reports into `flowmerce.sq_sales_daily`,
`sq_sessions_daily`, `sq_landing_page_daily` and others (refreshed every 6 h, finished up to about
3 days ago, nothing for today). They are worth using later for long histories, but today they
cannot replace the CRO reports: they lack most of the groupings the screens show (landing page ×
referrer, viewed product, funnel steps per page, hourly orders, country with orders), and changing
CRO's arithmetic to fit them would change figures people already rely on. Nothing in Flowmerce reads
them today. This plan does not depend on them and leaves them to the shared sync.

## 4. Error strategy

- **Loud to the person:** nothing new; these are read-only screens.
- **Quiet fallback:** a missing saved answer shows "being read, ready within 15 minutes" with no
  figures; a failed background read keeps the last saved answer with its "Read at" time, so an old
  figure is always labelled with its age.
- **The database itself cannot be read** (saved-report table down or timing out): the page shows
  *"CRO figures could not be loaded from the database. Try again in a minute"*, the reason (store,
  report, error) goes to the log, and **it never falls back to asking Shopify**.
- **Log only:** each background read that fails (store, report name, Shopify's message), each
  round's read count, points and seconds, and each question added to the to-do list.

## 5. Safety and rollout

- **Behind switches, off by default:** `CRO_PAGES_FROM_DB` (CRO, Home strip, Ads diagnosis) and
  `SHIPPING_BOARD_BACKGROUND_ONLY` (Shipping). With a switch off, today's behaviour is unchanged.
- **Order:** on this computer first (switch on, compare figures with today's screens for both
  stores and the main date ranges), then on the Droplet, then remove the switches once settled.
- **Way back:** switch off and restart; the two new tables can stay or be dropped.
- **Database change:** two new tables (saved answers and the to-do list), created by one SQL file in `new-database-sql/` that the owner
  runs (with RLS on, as for the other Flowmerce tables). No existing table or column changes.
- **Shopify allowance:** the job asks the same questions the warm-up already asks, plus the extra
  date ranges, with today's freshness rules (section 3, point 1). Page openings and restarts no
  longer ask, but the extra ranges add reads, so the overall effect is not known yet: step 2 logs
  the real reads, points and seconds per round, and how many reads are left for the to-do list
  after the re-reads, and this is reported to the owner before the switch goes on.
- **Server load (Droplet, 1 GB):** answers move from the server's memory to the database, so
  memory use goes down. The job runs one read at a time with pauses, as today.
- **Cost:** no new service and no paid change. Table size is not yet measured: step 2 logs the
  average answer size, and the plan's table size (answers × average size) is reported to the owner
  before the switch goes on. Very large answers (Drop points asks for up to 5,000 rows) are the ones
  to watch.
- **Proof that pages never reach Shopify:** a test, written with step 2, replaces the Shopify helper
  with one that fails the test if called, then opens every CRO route with `CRO_PAGES_FROM_DB` on.

## 6. Work, in order (each step its own change, tests with teeth, browser check)

1. **Time zone and product list from the database** (small; removes two Shopify calls from almost
   every CRO request).
2. **Saved-report and to-do tables + `conversion.run` reads them** behind `CRO_PAGES_FROM_DB`,
   with the "being read" answer, fixed-date fingerprints and the no-Shopify test. SQL file for the
   owner to run.
3. **Job fills it:** `warm_views` saves to the table, covers the common date ranges for both
   stores, works through the to-do list, and removes answers unused for 120 days.
4. **GA4 product views** through the same table.
5. **Screens show "Read at …" and the "being read" note** (CRO, Home strip, Ads diagnosis), with
   phone checks at 390 px.
6. **Shipping:** background-only board, and the drawer button (after the owner's decision).
7. **Turn on locally, compare figures, then on the Droplet** (owner approves the PR and deploy).

Expected files: `modules/cro/conversion.py`, `service.py`, `scheduler.py`, `products.py`,
`shopify.py`, `data.py`, `config.py`; `modules/shipping/board.py` and its API; the CRO and
Shipping views that show the notes; tests under `tests/unit/cro` and `tests/unit/shipping`;
`new-database-sql/cro_saved_report.sql`; docs (`FILE_REGISTRY.md`, `roadmap.md`, `setup.md`,
`CHANGELOG.md`).

## 7. Decisions for the owner

1. **Approve the approach** (saved answers filled by the Droplet's job; pages never call Shopify).
2. **A custom date range nobody has opened before** shows "ready within 15 minutes". Is that
   acceptable, or should a person be able to press **"Read now"** (one Shopify read, on purpose)?
3. **Shipping drawer:** stored scans only, with a button for Shopify's events, or stored scans only
   with no button?
4. **Which date ranges to keep ready.** Proposed: Yesterday, Today, Last 7 / 30 / 90 days, Last
   week and Last month, each with its comparison period. Add Last quarter or Black Friday Cyber
   Monday? Each added range costs reads every round.
5. **Old days trusted without re-reading:** answers covering only days more than 7 days old are
   kept as they are (today they are re-read every 6 hours). A refund made more than 7 days after the
   sale would then never change those older saved figures. Acceptable, or keep re-reading every
   6 hours as today (more Shopify reads every round)?
