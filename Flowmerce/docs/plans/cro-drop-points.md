# Plan: CRO "Where visitors drop" (several sources, one answer per page)

Status: **written 7 Dec 2026. Phase 1 built 7 Dec 2026** (owner's yes the same day): `cro/clarity.py`,
`cro/behaviour.py`, `new-database-sql/cro_behaviour_daily.sql`, switch `CRO_CLARITY_READ`. It is unit-tested, the
owner ran the SQL, and the first real reads for both stores were saved on 7 Dec 2026. **Updated 7 Dec 2026** (owner):
the screen is step cards and a page grid starting at impressions, compared with our usual, last year, typical home
stores and competitors' public signals (section 5), and Clarity is stored one row per page (section 6;
built 7 Dec 2026). **Phase 2 built 8 Dec 2026** (owner's yes the same day): GA4's page report in `cro/behaviour.py`
behind `CRO_GA4_PAGE_READ`, asked through `google.ga4_run_report`. Switched on in the local app on 8 Dec 2026 (owner's
yes); the first saved read stored 1,525 Ridhi and 1,014 Cotton Print Club rows, and a repeat read left the counts
unchanged. Still off on Render. **Drop points screen built 8 Dec 2026** (owner chose "funnel screen now", so the
screen came before phase 3's votes and causes): CRO > Drop points, `cro/drop_funnel.py`, `GET /api/cro/drop-points`,
`components/croDropPoints.jsx`. Step cards Seen → Visits → Viewed product → Added to cart → Reached checkout → Bought,
each against our usual 28 days and the same days last year; a page grid of 15 pages worst first, by device, with GA4
scroll and engaged time. Seen shows Meta ad impressions and Google search impressions **for blog pages only** (owner's
choice; search for product and collection pages is a later change). Benchmarks, competitor signals, votes and causes
are left out until about 28 Dec, when Clarity has 21 days. Checked on demo data and on live data for both stores
(read only); uncommitted. Every phase below waits for the owner's yes. Facts about outside services were checked
against their documentation on 7 Dec 2026; items marked *(to confirm)* were not.

## 1. The goal

Owner, 7 Dec 2026: find the places on both stores (Ridhi and Cotton Print Club) where shoppers leave most often,
give the **real reason** for each drop, and a **fix written for that page**, not general advice. Use **several
sources** rather than relying on one, so the answer is more accurate. Microsoft Clarity is already installed on both
stores.

What changes for the team: a new CRO page lists the pages that lose shoppers, worst first. Each page has an evidence
card: what each source shows, the likely cause, the fix, and how we will know the fix worked.

Read-only towards Shopify, Clarity, GA4, Meta and Search Console, like the rest of CRO.

**This changes an earlier decision.** On 21 Nov 2026 the owner chose GA4 over Clarity for product views, and
`docs/02-connectors-and-apis.md` §4.4 marks Clarity as "not used yet". That section planned for Clarity to add rage
clicks, dead clicks and scroll depth to Site health, stored in `cro.page_attribute_snapshot.extra`. This plan keeps
GA4 for product views and adds Clarity as a third source of behaviour data.
- **Why a new table instead of that home:** `cro.page_attribute_snapshot` exists only in the design file
  `db/schema.sql`. No code uses it and no `new-database-sql/` file creates it (the live database was not checked).
  It also holds one snapshot per page, while drop points need daily rows by device and channel.
- **Why a new CRO tab instead of extending Site health or Landing pages:** both are about Shopify's figures. The
  "Drop points" tab is built from what those tabs already compute and links back to them, so nothing is copied.

## 2. Sources and what each one is trusted for

The tools count visits differently (Shopify leaves bots out, GA4 only sees visitors who accept its cookie, Clarity
may sample). Their numbers will never match, so **figures are never averaged or mixed**. Each figure keeps its
source label. Accuracy comes from **agreement in direction**: several independent sources saying the same page is
worse than usual.

| Source | In Flowmerce today | Trusted for | Not trusted for |
|---|---|---|---|
| **Shopify** (ShopifyQL) | Yes: `cro/landing.py` (bounce and conversion by device and source), `landing_detail.py` (`funnel_pages` for each page's funnel, and the single-page view by device and source), `site_health.py` | Sales funnel for each landing page (visits, bounce, viewed product, add to cart, checkout, purchase), and the split by device and source. Page speed (LCP, INP, CLS). Searches that found nothing | Pages after the first one in a visit |
| **GA4** (Data API) | Yes, the connection exists: `seo/integrations/google.py`, `cro/products.py` | Every page, not only the first: views, engagement rate, time engaged, 90% scroll, product viewed vs added to cart, by device and channel | Exact sales (Shopify wins) |
| **Microsoft Clarity** (Data Export API) | Yes since 7 Dec 2026: `cro/clarity.py`, `cro/behaviour.py` (daily read, switch `CRO_CLARITY_READ`) | Why people struggle: rage clicks, dead clicks, quick backs, excessive scrolling, script errors, scroll depth, time engaged, by page, device and channel | Sales. Element names (the API gives counts, not which button) |
| **Meta ads** | Yes: `cro/ads_landing.py` | Which ads send paid visitors to a weak page, and what the lost visits cost | Behaviour on the page |
| **Search Console** | Yes: SEO module | Which searches land on a page, to spot pages that don't match what people searched for | Behaviour on the page |
| **Industry figures** (Littledata, built 8 Dec 2026: `cro/industry.py`) and **competitors' public signals** (not built) | Industry: yes, a fixed table | An "Industry" line on three cards and competitor context (section 5) | Anything about our own pages; never a vote |

Shopify, GA4 and Clarity are the three **witnesses**: they measure behaviour independently. Meta and Search Console
are **context**: they explain why the visitors came.

## 3. What the outside services allow (checked 7 Dec 2026)

**Clarity Data Export API**
(learn.microsoft.com/en-us/clarity/setup-and-installation/clarity-data-export-api):
- `GET https://www.clarity.ms/export-data/api/v1/project-live-insights` with a Bearer token. A project admin makes
  the token in Clarity → Settings → Data Export.
- **10 requests a day per project.** Only the **last 1, 2 or 3 days** (24, 48 or 72 hours, UTC). Up to **3
  dimensions** per call (URL, Device, Source, Medium, Campaign, Channel, Browser, OS, Country/Region). At most
  **1,000 rows**, no paging.
- Heatmap pictures and recordings are not offered through the API. They stay in Clarity, and Flowmerce links to
  them.
- *(to confirm)*: the exact fields returned for each behaviour metric. The documentation only shows Traffic. Phase 1
  starts with one recorded test call per brand.

- *(to confirm)*: there is no date dimension. `numOfDays` returns **one total for the last 24, 48 or 72 hours
  counted back from the moment of the call**, not a calendar day.
- *(to confirm)*: the hour at which the 10-call allowance resets.
- *(to confirm)*: which 1,000 rows are returned when there are more (busiest first or not).

What this means for us:
- **Each read is stored as one 24-hour window with its exact start and end time** (UTC), not as a calendar day.
- **A missed window is lost.** A read with `numOfDays=2` or `3` would return a sum over several days, not the missing
  day, so it is not used to fill gaps. The page shows the gap and never estimates it.
- **The 1,000-row limit:** if a read returns exactly 1,000 rows it was probably cut off. This is logged and shown in
  the Updates drawer. Phase 1 checks the real row counts, and splits the read (for example product pages and other
  pages separately) if the limit is hit.
- History starts on the day the reader is switched on.
- Only one copy of the app (Render) reads Clarity, so the two copies never share out the 10 calls a day between
  them.

**GA4 Data API** (developers.google.com/analytics/devguides/reporting/data/v1/api-schema):
- These names are confirmed: `pagePath`, `landingPage`, `deviceCategory`, `sessionDefaultChannelGroup`, `eventName`,
  `percentScrolled`, `engagementRate`, `bounceRate`, `engagedSessions`, `eventCount`.
- *(to confirm)*: the scroll event's name (expected `scroll`) and that enhanced measurement is switched on in both
  GA4 properties.
- *(to confirm)*: an "exits" metric was **not** found, so this plan does not promise an exit rate. Pages after the
  first one are judged by engagement, scroll and product-view → add-to-cart.

## 4. How a drop point is decided (rules in code, not left to Claude)

1. **Compared with our own normal.** Each page is compared with **its own trailing 28 days** and with **pages of
   the same type** in the same store (product, collection, home, blog, other). This uses the same idea as Ads
   Diagnosis (`ads/diagnosis.py`). Benchmarks from outside (typical home stores, competitor signals; section 5) are
   shown for context only and never decide a drop point.
2. **Each witness gives a vote for each page and device**: worse, normal, better, or too little data. Minimum
   visits are named constants, for example `MIN_PAGE_VISITS`.
   - **Warm-up:** a witness votes only when the page has at least `MIN_HISTORY_DAYS` (21) days of its own history
     in the last 28. Until then its vote is "too little data".
   - Shopify has years of history. GA4's page report started on 5 Dec 2026 and reads 31 days back once
     (`behaviour.ga4_ranges`, built 8 Dec 2026), so GA4 votes at once. Clarity starts on the day its reader was
     switched on (7 Dec 2026), so **until about 28 Dec 2026 a page can only become a drop point if both Shopify and
     GA4 say "worse".** The page says this.
   - Known limit: GA4's 31-day read is repeated only when the oldest stored day of the last 31 is too recent. A gap
     inside them (the read switched off for a week or two) is not read again; those pages vote "too little data"
     until the gap ages out, which is safe but slower.
   - **What each witness measures (built 8 Dec 2026, `cro/drop_points.py`):** Shopify: orders out of the visits
     that started on the page. GA4: add-to-carts out of the sessions that viewed the page. Clarity: the share of
     visits with a rage click, a dead click or a quick back (there, higher is worse). Script errors and scroll depth
     are clues for the cause, not votes.
3. **Drop point = at least 2 of the 3 witnesses say "worse"** for the same page and device. A page with one witness
   is shown under "Watch" and is not called a drop point. Two "worse" win over one "better" (owner, 9 Dec 2026).
   When the witnesses disagree (exactly one says "worse", another "better"), the card says so and gives no cause.
4. **Money at stake** = the page's orders lost against its usual × the store's average order over the same days
   (Shopify), in cents, rounded once; 0 when the page sold more than usual. It decides the order of the list.
   (Changed 8 Dec 2026: Shopify gives no revenue per landing page in our reads, so the average order is used.)
   - **Pages without a usual show "no money figure"** and are listed after the priced ones, most visits first. No
     figure is estimated.
5. **Likely cause from a fixed table of patterns.** Each pattern names its evidence:

| Pattern (evidence needed) | Likely cause | The fix names, from the page's own data |
|---|---|---|
| Quick backs high + low scroll + visits mostly from one ad or search term | The page doesn't match what the ad or search promised | The ad's headline or search term next to the page title and first image |
| Rage or dead clicks high on one device only + script errors | Something broken on that device | The device and browser, the error count, a link to those recordings |
| Dead clicks high, no errors | Something looks clickable and isn't (photo, swatch, size chart) | A link to the recordings. The API can't name the element, so the card says "watch 5 recordings" rather than guess |
| Drop on mobile only + mobile LCP or INP poor | Page too slow on phones | The page's own LCP or INP against Google's limit |
| Good scroll and time engaged, low product-view → add-to-cart | Shoppers like the page but don't buy: price, shipping, a missing size or colour, out of stock | The product's price against its group, stock, sizes sold out (Shopify product data) |
| Cart → checkout drop above normal | Cost surprise at cart (shipping or tax) | The cart-step figures by device and country |
| Many searches found nothing | **Left out (8 Dec 2026):** Shopify's searches that found nothing are not tied to a page, so they can't explain one page's drop | — |
| None of the above | **Unclear** | A link to recordings for that page and device. No made-up reason |

6. **Claude writes the words, not the cause.** The cards go into the existing CRO action plan (`cro/ai_advice.py`).
   Its prompt already forbids advice that isn't backed by a figure. Claude may phrase the cause and suggest the
   wording of the fix, but may not choose a cause the rules did not find. This uses the existing weekly Claude
   budget (`src/flowmerce/modules/seo/services/ai_budget.py`). There are no extra calls, but each run reads more
   (up to 15 cards), so **each action plan costs somewhat more**. The cost per run is measured and reported in
   phase 5.
7. **Proof the fix worked**: from a card, the team can start an experiment in CRO's existing Experiments
   (`cro/experiments.py`). The card hands a draft over through the existing `onExperiment` link in `Cro.jsx`, and
   then shows the page's figures before and after.

## 5. The screen

**What the head person sees (owner, 7 Dec 2026):** "where the customers are dropping on our pages and what is the
reason for it", shown as a funnel so it is understood at a glance.

- **The journey, top to bottom:** Seen (impressions) → Visits → Viewed a product → Added to cart → Reached checkout →
  Bought. One funnel for the store, or for one page when a page is picked. Shopify gives the steps from Visits down
  (`landing_detail.funnel_pages`, as the Landing pages tab already shows).
- **Seen (impressions), added by the owner on 7 Dec 2026:** Google search impressions per page (the SEO module's
  `gsc_page_daily`) and Meta ad impressions per landing page (the ads' links, as `cro/ads_landing.py` already
  matches them). Rules, so the step is not misread:
  - Impressions count showings, not people. The page says so.
  - The drop from Seen to Visits is worked out only for the visits that have impressions behind them: search
    impressions against search clicks, ad impressions against ad landing-page views. Visits from direct, email,
    Instagram posts and other places are shown beside it as "from other places", never subtracted from impressions.
  - *(to confirm)*: whether our Google Ads data has each ad's landing page. If not, Google Ads joins this step later.
  - Why people saw us but didn't click: for search, the page's position and its click rate against our usual rate at
    that position; for ads, the ad's click rate and how often each person saw it.
- **How the steps are drawn (owner's choice, 7 Dec 2026): step cards on top, a page grid below.** A bar funnel
  made the cart and checkout bars too thin to compare, so both views show rates, not raw counts:
  - **Step cards:** one card per step ("of those who reached the step before, how many went on"), with how many
    were lost against our usual (for example "348 fewer carts"). The card furthest below its own usual is marked.
  - **Page grid:** rows are pages (worst first, by device), columns are the steps; each cell is coloured worse,
    usual or better against that page's own usual. Picking a row switches the cards to that page.
- **Comparisons on every card and cell (owner, 7 Dec 2026):**
  - **Our usual:** the same store or page over the trailing 28 days (already the rule in section 4).
  - **Same period last year:** from Shopify's history (seasonal products such as Christmas linens). Clarity has
    no history before 7 Dec 2026, so its last-year figures start in December 2027; until then the card says so.
  - **Industry line (built 8 Dec 2026, owner):** a muted line under three of the whole store's cards, for
    context only. It never decides a drop point, never votes, and is never shown as our figure. Source: Littledata's
    medians for Home & Furniture Shopify stores (78 stores, 31 Aug - 28 Nov 2026, checked 8 Dec 2026), named and
    linked in the funnel heading. Each line puts our own share beside it, counted the same way:
    - Visits: 1.0% of visits buy (mobile 1.1%, desktop 1.3%);
    - Added to cart: 5.9% of visits add to cart (all devices only);
    - Bought: 44% of checkouts buy (all devices only; Littledata's device split looks reversed, so it is left out).
    The best fifth of stores (1.9%, 9.6%, 63%) shows on hover, all devices only. Viewed a product, Reached checkout,
    Seen and tablets have no published figure, so they get no line; a figure is never estimated. Single landing pages
    get no line. The table is fixed in `cro/industry.py` and updated by hand when Littledata publishes a new period.
    Left out: Shopify Benchmarks (no API; inside the Shopify admin only), Dynamic Yield and IRP (not Shopify stores
    or not per visit), Baymard's cart abandonment (counts carts, not visits).
  - **Competitor brands, public signals only.** Another brand's add-to-cart or checkout figures are private to its
    own Shopify, so they are never shown or estimated. What is shown, for the brands the owner chooses (section 12):
    - On the "Seen" step: how often our Google ads were shown against theirs (Google Ads auction insights,
      *(to confirm)* whether our Google Ads connection can read it) and their ads in the Meta Ad Library (how many,
      how long they run).
    - In the "why" card: their public prices, review counts and free-shipping threshold for comparable products,
      read from their store pages by hand or at a slow, polite rate *(how, to decide in phase 3)*.
    - Paid traffic estimates (Similarweb and similar) are not used unless the owner approves the cost.
- **Click a drop to see why:** the evidence card for that step (section 4): what Shopify, GA4 and Clarity each saw,
  their votes, the likely cause and the fix for that page.
- **Pages that lose the most at that step**, worst first, by device. Picking one switches the funnel to that page.
- A new CRO tab in the sidebar: **"Drop points"**, as `{ to: '/cro', tab: 'drop-points' }` in `routes.mjs`, like
  every other CRO entry. It follows the sidebar-only rule, with no tab strip on the page.
- It is a `DropPointsTab` inside `views/Cro.jsx`, with its parts in `components/croDropPoints.jsx` (like
  `croLanding.jsx`). It uses CRO's shared date bar. On "All" it shows CRO's usual `OneBrandOnly` message, because
  drop points are worked out per store.
- The list shows 15 rows, worst money at stake first: page, device, the 3 witness votes as small coloured marks,
  money at stake, and the likely cause in one line. "Show more" pages further on the server.
- Opening a row shows the evidence card: each source's figures with its label, the cause, the fix, links to Clarity
  recordings and heatmap for that page, and a "Start experiment" button.
- Missing data (a Clarity gap, GA4 not connected) goes to the Updates drawer (`<Notice>`), never as a box on the
  page. So does a range that ends after the last day Google's search figures cover (they arrive 2-3 days late;
  built 8 Dec 2026, `service._search_late`).
- **Light pages:** one combined request when the page opens (`GET /api/cro/drop-points`), and the card loads only
  when opened. `/api/cro/drop-points` is **not** added to CRO's background warm-up (`CRO_WARM_VIEWS`), because
  of Render's 512 MB. Every request is aimed at under 0.5 s locally. The completion report states the request count and the
  slowest request.

## 6. Storage

New table `flowmerce.cro_behaviour_daily` in the ERP database. SQL goes in `new-database-sql/`, with a rollback
file, for the owner to run.
- One row per store, period, source (`clarity`, `ga4`), URL, device and channel. The period is a GA4 calendar
  day (YYYY-MM-DD) or a Clarity 24-hour window (start and end in UTC). Metrics are kept in a
  `jsonb` column, so a field Clarity adds later needs no new column.
- **One row per page (owner's yes and built, 7 Dec 2026).** Phase 1 first stored each URL exactly as
  Clarity sent it. The first real reads showed why that is wrong: ad tags split one page into hundreds of rows
  (about 1,700-2,000 rows a read for Ridhi), and the funnel needs one Clarity row per page to set beside Shopify and
  GA4. The reader merges a page's URL variants before saving: counts are added up, click shares are worked out
  over all the page's sessions, and averages (scroll depth, time engaged, pages per session) are weighted by each
  variant's visits. A figure with no merge rule is left out and logged. URLs over 2,000 characters are still skipped and counted.
- **Ridhi's Clarity figures are a sample.** Ridhi hits Clarity's 1,000-row limit, and each metric's 1,000 rows are
  a different set of URLs. The page labels Ridhi's Clarity figures as a sample; votes still compare a page with its
  own usual, so a steady sample is still a fair witness.
- A unique key on (store, period start, source, URL, device, channel), so a repeated read overwrites the same row
  and doesn't add a second one.
- Only pages whose URL variants together have at least 5 visits (`MIN_PAGE_SESSIONS`) in the period are stored. Rows are kept for 400 days (13 months, owner's decision of 8 Dec 2026). Estimated size:
  a few MB a year for both brands *(to confirm after 2 weeks of real data)*.
- Shopify, Meta and Search Console figures are read live by the existing code, not copied again.

## 7. Background work and Render

- **Clarity reader:** once a day on Render, at a fixed hour (`numOfDays=1`), so the windows sit end to end. At most
  3 calls per brand: URL × Device, URL × Channel, and URL alone for totals. That leaves 7 spare calls for retries
  and manual checks. A read that failed with a timeout or 5xx is retried within the same hour, and the window is
  stored with its real start and end. Every attempt is logged in `flowmerce.cro_clarity_call`, and at most 8
  attempts are made in any 24 hours per brand. Because the hour when Clarity resets its count is unknown, Flowmerce
  counts over the last 24 hours rather than by calendar day, and 2 of Clarity's 10 calls stay free for a manual
  check. After a refused token or Clarity's limit, the reads stop for 24 hours.
- **GA4 reader:** once a day, the last 3 settled days. GA4 finishes a day within about 48 hours, as `products.py`
  already allows for. **US visitors only** since 11 Dec 2026 (owner): GA4 kept about 20,000 bot visits from
  Singapore, Brazil and other countries on Cotton Print Club (19 Nov-9 Dec, 2-4 seconds each), which can move a
  page's "usual". Rows stored before the change (Ridhi 18,326 from 7 Nov, CPC 8,099 from 19 Nov) still count every
  country. **Still to do, with the owner's yes, once the live server runs the new code** (local and live share one
  database, so older code would write the bots back): back up the GA4 rows to `Flowmerce/data/`, show a dry-run
  count, remove them, and let the next read fill the last 31 days again (it does so by itself when the history is
  short).
- **Reading stored rows:** `drop_funnel._read_stored` pages 1,000 rows at a time in a unique order (day, page address,
  device), so no row repeats or goes missing between pages (fixed 11 Dec 2026; before, it was ordered by day alone).
- Memory and processor cost: two short HTTP reads a day and a few thousand rows, with no in-memory cache. Local
  stays off (memory note: only Render runs jobs).
- **Clarity's figures cover a 24-hour window, not the store's day.** The window is stored as it is, and the page
  explains this. Shopify and GA4 figures keep the store's own day.

## 8. Error strategy (stated once, for the whole feature)

- **Loud to the user:** nothing here saves money, stock or shipping. "Start experiment" uses the existing
  Experiments save and its messages.
- **Quiet fallback:** a source that is not connected (no token, no GA4 property) or fails is shown as "not
  available". The other witnesses still vote, and a page needs 2 witnesses, so one missing source means fewer drop
  points, never wrong ones. The reason goes to the log and the Updates drawer.
- **Log only:** each daily read logs calls used, rows stored and any refusal (429 means Clarity's daily limit). Logs
  name the store and day, and never the token or any customer details.
- **Outside calls:** go through one helper per service, with a time limit, up to 3 retries with growing waits for
  timeouts and 5xx only, and no retry on 401, 403 or 429. The existing GA4 call (`google.py` `_post`) has a time
  limit but no retries. The new GA4 page report gets this retry rule, and existing GA4 reports are left unchanged.

## 9. Switches and going live

- `CRO_DROP_POINTS` (screen + API) and `CRO_CLARITY_READ` (daily Clarity read). Both are off by default.
- Order: local with demo data → local on live data (reading only) → Render reader on → screen on, on Render.
- Way back: switch both off. The table can stay or be dropped with the rollback SQL. No other screen changes.

## 10. Phases (each one needs its own yes)

| Phase | What | Owner does |
|---|---|---|
| 0 | Setup | Makes a Clarity API token for each store and puts them in `.env` and Render as `<BRAND>_CLARITY_TOKEN` (the same prefix as `<BRAND>_GA4_PROPERTY_ID`). Checks that GA4 enhanced measurement (scrolls) is on. Answers section 12 |
| 1 | Clarity reader + table + one recorded test call per brand. Tests with a fake Clarity | Runs the SQL |
| 2 | GA4 page-behaviour report (new function beside `ga4_report`), stored in the same table. **Built 8 Dec 2026.** Each GA4 day is placed in the GA4 property's own time zone (Ridhi: New York; Cotton Print Club: Los Angeles, which may differ from the store's) | Switches `CRO_GA4_PAGE_READ` on |
| 2b | Google search for every page (owner, 8 Dec 2026): `cro/search_pages.py` stores Search Console's clicks and impressions per page and Pacific day (`source='gsc'`), the first read 400 days back so last year works at once; Drop points' Seen uses them instead of the SEO module's blog pages; only the store's own hosts count (the Search Console properties are whole domains). **Built 8 Dec 2026.** Going live: (1) run `new-database-sql/cro_search_pages.sql`; (2) set `CRO_GSC_PAGE_READ=true` in the local `.env` and restart; (3) wait for one CRO round whose `search_pages` answer is `ok` (the 400-day back-fill; until then "last year" can be partial while the label already says "Google search"); (4) check Drop points; (5) Render only with the owner's yes. Way back: switch off, then `cro_search_pages_rollback.sql` | Runs the SQL, then switches `CRO_GSC_PAGE_READ` on |
| 3 | Witness votes, money at stake and the cause patterns, as plain functions with tests. **Built 8 Dec 2026** (`cro/drop_points.py`, rules only, not on the screen yet), with the GA4 page report's one-time 31-day read | — |
| 4 | "Drop points" screen, demo data first, then live. Browser check. **Funnel part built 8 Dec 2026, before phase 3** (owner); **votes, money at stake, causes and the Why card built 9 Dec 2026** (`cro/drop_cards.py`, `/api/cro/drop-points/why`), unit-tested, checked on demo and live Ridhi at desktop and 390 px; uncommitted | — |
| 5 | Cards go into Claude's CRO action plan, plus the "Start experiment" link | — |
| Later | Optional: Shopify custom pixel for the whole journey of each visit (`cro.web_event` design in `db/schema.sql`). Hotjar or Lucky Orange if installed | Approval needed: it adds something to the stores |

## 11. Files

| File | New / changed | Why |
|---|---|---|
| `src/flowmerce/modules/cro/clarity.py` | New | The only place that calls Clarity: time limit, retries, daily call counter |
| `src/flowmerce/modules/cro/behaviour.py` | New | Daily reads of Clarity and GA4 into `cro_behaviour_daily`, safe to repeat |
| `src/flowmerce/modules/cro/drop_cards.py` | New (phase 4, built 9 Dec 2026) | One page's Why from the figures read for it: verdict, votes with figures, money at stake, cause (pure) |
| `src/flowmerce/modules/cro/drop_points.py` | New (phase 3, built 8 Dec 2026; wired to the screen by `drop_cards.py` in phase 4) | Witness votes, money at stake, cause patterns, evidence cards (pure functions) |
| `src/flowmerce/modules/cro/drop_funnel.py` | New (built 8 Dec 2026) | The step cards and page grid: Shopify sessions per step, verdicts against usual and last year, GA4 page figures |
| `src/flowmerce/modules/ads/service.py`, `cro/ads_landing.py`, `seo/services/analytics.py` | Changed (8 Dec 2026) | Ad impressions passed on per page; `search_pages` gives Search Console impressions per page (blog pages) |
| `src/flowmerce/modules/seo/integrations/google.py` | Changed | A GA4 page-behaviour report beside `ga4_report` |
| `src/flowmerce/modules/cro/config.py`, `scheduler.py`, `service.py`, `api.py`, `ai_advice.py` | Changed | Switches and tokens, the daily job, `/api/cro/drop-points`, the cards passed to Claude |
| `new-database-sql/cro_behaviour_daily.sql` + `_rollback.sql` | New | The table |
| `frontend/src/components/croDropPoints.jsx` | New | The list and the evidence card |
| `frontend/src/views/Cro.jsx`, `src/lib/routes.mjs`, `src/lib/cro.js`, `src/demo/modules/cro.js` | Changed | The `DropPointsTab`, its sidebar entry, labels, demo data |
| `tests/unit/cro/test_clarity.py`, `test_drop_points.py`, `test_behaviour.py`, `frontend/tests/cro-drop-points.test.mjs` | New | Tests (section 13) |
| `docs/02-connectors-and-apis.md` (§4.4), `FILE_REGISTRY.md`, `roadmap.md`, `setup.md`, `CHANGELOG.md` | Changed | Documentation |

## 12. Open questions for the owner

1. **Which pages first?** Product pages, collections, home, cart, or the landing pages for ads. The default if not
   answered: all, ordered by money at stake.
2. **Per page, not per person?** This plan works per page and per device, and Clarity visitors are anonymous.
   Following named customers is not in this plan.
3. **Other tools?** Is anything besides Clarity installed (Hotjar, Lucky Orange)?
4. **Cotton Print Club's Clarity traffic:** the first read saw about 31 visits a day. Is that normal for the store,
   or is Clarity missing from some of its pages?
5. **Which competitor brands?** Competitors to watch (owner's competitor playbook, page 6, given 8 Dec 2026; the
   direct competitors in block-print and printed table linens): John Robshaw, Pomegranate, Marigold Living, Heather
   Taylor Home, India Amory, August Table, Saffron Marigold, Ya Living, Les Indiennes, D'Ascoli, Furbish Studio,
   Maison d'Hermine, Juliska, Kim Seybert, Le Jacquard Francais, Amanda Lindroth. Also found on 7 Dec 2026: McGee &
   Co., Block Shop, Sustainable Threads, Sweet Us. The playbook's ad counts are marked "not verified". Still open:
   the owner picks 3-5 to follow first, and says which ones also compete with Cotton Print Club.
6. **Clarity masking:** please confirm Clarity's masking is on ("Balanced" or "Strict"), so recordings hide what
   shoppers type.

## 13. Tests (with teeth)

- Clarity helper: the 429 and 401 responses are not retried, a timeout is retried at most 3 times, the call counter
  stops at the daily cap, and a repeated read of the same day leaves the same rows.
- Votes: exactly 2 witnesses "worse" → drop point. 1 → Watch. 0 visits, an empty day, or under `MIN_PAGE_VISITS` →
  "too little data". Disagreement gives no cause.
- Each cause pattern fires only with its full evidence. A broken copy (one piece of evidence removed) gives
  "Unclear".
- Days and windows: a Clarity window crossing the store's midnight. The last day of the month. A missed Clarity
  window shown as a gap, never filled. Exactly 1,000 rows flagged as cut off. Under `MIN_HISTORY_DAYS` → "too
  little data".
- Money: a page with no Shopify revenue per visit shows "no money figure" and is listed after the priced pages.
- Money: whole cents, rounded once.
- Screen: request count on open, 15 rows, the card loads only when opened, a missing source goes to Updates. Browser
  check in `frontend-demo`.

## 13a. Read in 5 seconds (built 25 Dec 2026)

Owner: "a person ... can understand in 5 sec or less", "what usuals means". Words and layout only; the rules, figures and
requests above are unchanged.

- One sentence above the cards gives the answer: "Biggest drop: only 34 of 79 carts reached checkout (43.0%). Normal is 58.5%."
- The screen says "normal" instead of "usual", and the line above the cards says what it is, with its dates.
- Each card says its % in counts. Sessions shows how far visits a day are from normal, as arithmetic, with no verdict.
- The verdict "usual" reads "No clear change": it also covers big differences on few visits (52.9% against 67.1% on 34
  checkouts), which "As usual" hid.
- The Why card: the verdict as a sentence, the question each tool answers, then a small table of Now beside Normal.

### "Compare to" (owner, 25 Dec 2026)
The tab has the shared "Compare to". It opens with "28 days before (normal)"; other picks take the place of those days, the
words then say "before", and a tool votes with the same share of days (21 of 28: `min_history`). "No comparison" is not
offered: the page is a comparison. Days far apart are read as two windows, never the days between.

## 14. Undo

Switch `CRO_DROP_POINTS` and `CRO_CLARITY_READ` off (Render, then local), revert the commit, and run
`cro_behaviour_daily_rollback.sql` if the table should go. Nothing is written to Shopify, Clarity, GA4 or Meta, so
there is nothing to undo there.
