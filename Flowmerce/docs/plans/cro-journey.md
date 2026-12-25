# Plan: CRO Page attention, Open in Clarity and the Visitor journey

Status: **built 11 Dec 2026** (the owner's "haan" the same day to the recommended options below). Unit-tested and
checked in the browser on the stored Clarity rows and on demo answers. The table SQL (`new-database-sql/cro_journey.sql`)
was run in Supabase on 11 Dec 2026; `CRO_JOURNEY_READ` is switched on in the local `.env` and the first real reads were
saved the same day (Ridhi 38 rows in 7.3 s, Cotton Print Club 39 rows in 5.1 s, GA4 answering for both) and checked on
screen. Both stores' Clarity project ids were added to the local `.env` the same day and the buttons checked on live
CPC pages (the Clarity page itself needs the owner's Clarity sign-in, so opening it was not checked here). **Pushed to
`main` on 11 Dec 2026** (owner's "Yes, push"); off on the Droplet until switched on there.

## 1. The goal

Managers' meeting of 10 Dec 2026: bring Microsoft Clarity's behaviour figures and the visitor's path into Flowmerce,
as far as Clarity and GA4 allow, with no extra Clarity calls:

1. A page attention card per landing page: scroll depth, rage clicks, dead clicks, quick backs, time on page, script
   errors, by device, from data already stored; the worst pages first.
2. Buttons that open a page in Clarity.
3. The visitor journey landing page → product → cart → checkout → purchase, split by device and by landing page, read
   once a day and stored, never on page open.
4. Checkout time: say exactly what can be measured.

## 2. What was decided (owner, 11 Dec 2026)

| Part | Option chosen | Why | Limit |
|---|---|---|---|
| 1. Page attention | Built from the Clarity rows `behaviour.py` already stores daily | 0 extra Clarity calls (Clarity allows 10 a day per project) | Clarity figures start 7 Dec 2026, so up to 7 days; pages under 30 Clarity visits in the 7 days are counted, not ranked |
| 2. Open in Clarity | Open the project's Heatmaps / Recordings page and copy the page's full address | Clarity documents no link that opens one page's heatmap or recordings (checked 11 Dec 2026) | One paste into Clarity's URL filter; needs each store's Clarity project id |
| 3. Journey | **A**: GA4 for the "viewed a product" step only (in people; US visitors only since the same day, section 5); Shopify for visits, cart, checkout, order | GA4 missed about half of Shopify's checkouts (section 5) | Two units on one screen (people, visits), labelled |
| 4. Checkout time | **A**: Shopify's average time to first purchase minus average time to first checkout, labelled an estimate | The only figure we can read | The two averages cover different visits; a negative gap is shown as "—" |

Not possible, and why:
- **Clarity in checkout**: neither store is on Shopify Plus, so Clarity's script never runs on Shopify's checkout.
- **GA4's time between steps**: the Data API's funnel report gives counts and completion rates, no times.
- **A deep link to one page in Clarity**: none documented; the project's own pages are the closest.

## 3. What the screens show

**CRO › Page attention** (its own sidebar page since 11 Dec 2026, owner; it was Landing pages › 7; one request on open: `GET /api/cro/page-attention?brand=`):
a table of up to 50 pages, worst first by the highest of quick backs, rage clicks and dead clicks (each as a share of
the visits Clarity counted for it), then busiest first. The device switch re-ranks on that device's own figures; a
page with fewer than 30 visits on that device goes last, without shares. Columns: visits, quick backs, rage clicks, dead clicks, script
errors (shown, never ranked: they mostly come from apps and tracking tags), scrolled, time on page (and the active
part). A device switch: all, phones, computers, tablets. With a project id, each row has **Open heatmap** and
**Watch recordings**; the same two buttons sit under the Drop points Why card for the page picked there (the Drop
points answer carries `clarity` and `home`, no extra request).

**CRO › Visitor journey** (its own sidebar page since 11 Dec 2026, owner; it was Landing pages › 8; one request on open: `GET /api/cro/journey?brand=`): the whole store's
28 complete days as tiles (visits, viewed a product, added to cart, reached checkout, ordered, in checkout ≈), then a
table per device (phones first) and one for Shopify's 15 busiest landing pages.

Notes (missing Clarity figures, no project id, journey not read, GA4 not read) go to Updates, never boxes on the page.

## 4. The reads

### Page attention (`modules/cro/attention.py`) — no background work
On page open, one paged read of `flowmerce.cro_behaviour_daily` (`source='clarity'`, `channel='all'`, only the seven
Clarity blocks used, 1,000 rows at a time, at most 6 pages, in the table's key order newest first so paging never
repeats or skips a row; past 6,000 rows the oldest days are left out and the log says so). Measured 11 Dec 2026 on the local app: Ridhi 0.35 s
(25 pages ranked, 539 too few, 31 KB answer), Cotton Print Club 0.23 s (19 ranked, 299 too few, 23 KB).

### Visitor journey (`modules/cro/journey.py`) — once per store's local day, in the CRO round
- **Shopify**: 3 ShopifyQL reports over `sessions` (bots left out): whole store, by `session_device_type`, by
  `landing_page_path` (top 15 by sessions). Fields: sessions, sessions with cart additions, sessions that reached
  checkout, sessions that completed checkout, `time_to_first_cart`, `time_to_first_checkout`,
  `time_to_first_purchase` (average seconds from the start of the visit).
- **GA4** (United States visitors only, see section 5): 2 calls to `runFunnelReport` (Data API **v1alpha**) through `google.ga4_run_funnel_report` (60 s time
  limit, up to 3 attempts for network failures and 5xx, as the other GA4 calls): a closed funnel `session_start →
  view_item`, broken down by `deviceCategory`, then by `landingPage` filtered to Shopify's 15 busiest pages. The
  filter matters: without it GA4 picks each step's top 15 on its own, and a page could miss its product step (seen on
  CPC's homepage, 11 Dec 2026). A step GA4 leaves out is stored as not known, never 0.
- **If GA4 fails** (v1alpha may change): logged, the journey is stored without the product step, Updates says so.
  **If Shopify fails**: nothing is stored; `DailyRead` tries again an hour later.
- Shopify's totals row (no split value) is skipped in the device and page reports, as everywhere in CRO; two
  spellings of one landing page are added together, each average time weighted by the visits it covers.
- **If Google's sign-in fails** it counts as a GA4 failure: Shopify's part is still stored.
- **Stored** in `flowmerce.cro_journey` (one row per store, period end, source, split and value), kept 90 days. Safe
  to repeat: a second read of the same days (after a restart) overwrites the first and removes the rows it no longer
  has (rows of that period with an older `read_at`). The screen reads the newest read in one query.

### Call budget
| Service | Calls a day (both stores) | Limit |
|---|---|---|
| Clarity | **0** extra | 10 a day per project |
| GA4 `runFunnelReport` | 4 (2 per store), about 2 tokens each (6-8 seen with the landing-page filter) | 200,000 tokens a day per property; funnel reports count separately |
| ShopifyQL | 6 (3 per store) | Shopify's analytics limits; already used by CRO for far more |

### Cost on the server
The journey read takes about 8-10 s per store, almost all waiting on Shopify and Google; about 40 rows and well under
1 MB of memory, freed after the read. No cache, no timer of its own (it rides the existing CRO round). Page attention
holds about 2,500 rows for the length of one request.

## 5. Facts found while building (11 Dec 2026)
- GA4 vs Shopify, 7 days: GA4 `begin_checkout` Ridhi 353 vs Shopify reached checkout 644; CPC 104 vs 210. GA4
  purchases vs Shopify orders: Ridhi 534 vs 491; CPC 185 vs 183.
- Ridhi, 28 days to 10 Dec: 48,353 people, 52% viewed a product; 67,150 Shopify visits, 7.7% added to cart, 4.4%
  reached checkout, 3.0% ordered; checkout about 2.8 min (phones 2.5, computers 3.9).
- First saved read (11 Dec 2026), Cotton Print Club, 12 Nov to 9 Dec: 30,338 Shopify visits, 55% viewed a product,
  5.7% added to cart, 3.8% reached checkout, 2.4% ordered, checkout about 3.1 min. All 15 busiest landing pages had
  GA4's product step once the funnel was filtered to Shopify's list.
- **CPC's GA4 counted far more computer visitors than Shopify** (27,678 people against 7,894 visits; 42,076 against
  30,338 in all). Checked 11 Dec 2026 with read-only GA4 reports, 12 Nov-9 Dec:
  - **Bot visits from abroad.** About 20,000 computer visits from Singapore (10,425), Brazil (4,072), Colombia,
    Argentina, Vietnam, Russia, Pakistan and Mexico, each 2-4 seconds long on average, on Windows or Linux Chrome,
    "direct" or "(not set)", each a first visit. Most came 19-24 Nov (9,111 visits on 21 Nov alone). Shopify leaves
    bots out; GA4 does not. Ridhi has the same pattern on a small scale (1,354 computer visits from Singapore).
  - **Not a doubled tag**: CPC's phone visits match (GA4 18,245, Shopify 19,919), `session_start` is below sessions,
    and only the store's own addresses send data.
  - **CPC's GA4 starts on 19 Nov 2026** (Ridhi's has data from 1 Sep), so until about 17 Dec its 28 days hold only
    the days since then.
  - **Decision (owner, 11 Dec 2026): GA4's product step counts US visitors only** (`journey.GA4_COUNTRY`), for both
    stores; both sell to the US. After the re-read: CPC computers 8,558 GA4 people against 7,686 Shopify visits;
    Ridhi 44,616 people (was 48,353; its India computer visits, probably the team, are left out too).
  - Drop points' GA4 votes read the same GA4 data. From the same day (owner's yes) `cro/behaviour.py` also asks GA4
    for US visitors only; the GA4 rows already stored (Ridhi 18,326 from 7 Nov, CPC 8,099 from 19 Nov) still hold
    the bots until they are removed and read again (see `cro-drop-points.md` section 7).
- In Clarity's stored week, rage and dead clicks were 0 on every ranked page; quick backs reached 49% (CPC `/search`);
  script errors were often 75-100% of visits.

## 6. Turning it on
1. Run `new-database-sql/cro_journey.sql` in Supabase (undo: `cro_journey_rollback.sql`). Done 11 Dec 2026.
2. Local `.env`: `CRO_JOURNEY_READ=true`; restart; the next CRO round reads each store once that store's day. Done
   11 Dec 2026 (first reads run by hand).
3. Each store's Clarity project id (Clarity → Settings → Overview, or the id in the project's address):
   `RIDHI_CLARITY_PROJECT_ID`, `CPC_CLARITY_PROJECT_ID`. Not secret. Added locally 11 Dec 2026.
4. Then the same on the Droplet.

**Way back**: set `CRO_JOURNEY_READ=false` (the daily read stops; since 25 Dec 2026 the screen then reads the days live, see 6b). Remove
the project ids to hide the buttons. Dropping the table: `cro_journey_rollback.sql`. Undoing the code: revert the
commit; nothing else depends on it.

## 6b. Any dates (owner, 25 Dec 2026)
Both pages have the calendar and "Compare to". Page attention: up to 31 days, from Clarity's first day (7 Dec 2026). Visitor
journey: the daily stored read is used when it has exactly the days asked; other days are read from Shopify (about 1-2 s) and
GA4's step comes in its own request (5-30 s), which the page does not wait for. Nothing of a picked period is stored.
With `CRO_JOURNEY_READ` off the page now works too: it reads the last 28 days live when someone opens it (about 6 ShopifyQL
reads and 4 GA4 funnel calls, GA4's kept for hours), where it used to say the read is switched off. The switch stops only the daily read.

## 7. Not done (later)
- The CPC GA4 device question in section 5: answered the same day (bots from abroad; US only).
- A per-page "attention" line inside the Drop points Why card (the buttons are there; the figures are on the
  Page attention view).
