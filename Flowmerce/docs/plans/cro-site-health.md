# Plan: CRO Site health in plain words, with Google's lab tests and visitor report

Status: **built 10 Dec 2026** (owner's "Yes, build A-B-C" the same day), unit-tested and checked in the browser on live
Shopify figures (part A) and demo answers (parts B and C). Committed and pushed to `main` on 11 Dec 2026 (owner's
"Push both"). The table SQL (`new-database-sql/cro_page_speed.sql`) was run in Supabase on 10 Dec 2026. Both Google
reads are switched on in the local `.env` and were run there by hand (10-11 Dec, see section 5); on the Droplet they
stay **off** until switched on there.

## 1. The goal

Owner, 10 Dec 2026: make CRO › Site health understandable to managers and the CEO at a glance, with facts only.

- **A. Plain words** for every speed measurement: a plain label with Google's full name underneath, a
  green / amber / red mark with a word (Good, Needs work, Poor), and one line on what it means for shoppers. Covers
  main content (LCP), reacting to a tap (INP), page jumps (CLS), first text or picture (FCP), the store starting to
  answer (TTFB), and the typical visit (Shopify's median main-content time). Phones and computers side by side,
  phones first. The words live in one place (`frontend/src/lib/speed.js`); Google's limits and the ratings live in one
  place on the server (`modules/cro/site_health.py` `LIMITS`, `speed_tests.py` `LAB_SCORE`).
- **B. Google's lab test per page** (PageSpeed Insights): score out of 100 and Google's top fixes, for the homepage
  and the busiest landing pages, once a day, stored, never when the page opens.
- **C. Google's visitor report** (Chrome UX Report API) for each store's website. The reader takes any website, so a
  competitor comparison (theme 3) can use it later; only our two stores are read now.
- Site health moved out of Advanced to right after Overview in the sidebar.

## 2. What the screen shows (one request: `GET /api/cro/site-health`)

1. **How fast the store is for shoppers**: Shopify's real visits for the chosen days, one row per measurement
   (words, Google's name and limits, shopper line), then phones and computers: the 75th percentile, Google's rating,
   the share of good and poor visits (LCP, INP, CLS only: Shopify gives no counts for FCP and TTFB) and the change
   against the comparison days. Under it the typical (median) visit's main-content time, with no mark: Google rates
   the 75th percentile.
2. **Phone loading time by day** (unchanged chart).
3. **Google's report of real Chrome visits**: the whole website, Google's last 28 days, same rows. A device Google
   has too few visits for says so.
4. **Google's lab test of the busiest pages**: per page the phone and computer score (90-100 Fast, 50-89 Could be
   faster, 0-49 Slow) and the biggest fix on phones in plain words with Google's own estimate of its biggest single
   saving. Only the newest test day is shown, so an older day's pages never look current. A test Google answered
   without a score (Lighthouse's own error) is shown as "Test failed" with Google's reason. A page opens to its lab
   timings and up to three fixes per device. The card says the test date and that
   lab scores move by a few points between tests.
5. Speed by page type and busiest phone pages, and site search (unchanged).

Missing parts (switched off, no key, table not created, nothing stored yet) are named in **Updates**, never as boxes
on the page.

### Figures next to a limit

Seconds and layout shift are shown with two decimals, **rounded up**. Every Google limit is a whole hundredth and a
figure equal to a limit counts as the better side, so rounding up keeps the figure on the same side as its mark:
2,501 ms is "Needs work" and shows 2.51 s, never 2.50 s. Tested at 2.5 s, 4.0 s, 0.1, 0.25, 1.8 s, 0.8 s and no data.

## 3. Google's limits (checked 10 Dec 2026 against web.dev)

| Measure | Good up to | Poor above |
|---|---|---|
| LCP, main content | 2.5 s | 4.0 s |
| INP, reacting to a tap | 0.2 s | 0.5 s |
| CLS, page jumps | 0.1 | 0.25 |
| FCP, first text or picture | 1.8 s | 3.0 s |
| TTFB, store starts answering | 0.8 s | 1.8 s |
| Lab score (Lighthouse) | 90 and up | below 50 |

## 4. The reads (`modules/cro/speed_tests.py`)

| | Lab tests | Visitor report |
|---|---|---|
| Google API | PageSpeed Insights v5 `runPagespeed`, performance only | Chrome UX Report `records:queryRecord` by origin |
| Switch | `CRO_LAB_TEST_READ` (off) | `CRO_CRUX_READ` (off) |
| Key | `GOOGLE_SPEED_API_KEY`, sent in the `X-Goog-Api-Key` header, never in the address | same |
| When | once per store's local day, in its own thread `cro-lab-tests` (checks every 30 min, first check 2 min after start) | once per store's local day, in the CRO round |
| What | homepage + `CRO_LAB_TEST_PAGES` (default 10, 1-25) busiest landing pages by visits over the last 7 complete days (one ShopifyQL query), each on mobile and desktop, one at a time | the store's website, phone and desktop |
| Time limit | 180 s per test; a time-out is **not** retried (stored as "did not finish"; the next page is tested) | 30 s; a time-out is not retried either (the read runs inside the CRO round) |
| Retries | network failure (including a connect time-out) or 5xx: 3 attempts, waits 5 s and 20 s | same |
| Stops the run | a refused key (403) waits for the next day; Google's quota (429) or a database failure waits an hour, then starts again from the homepage | same |
| Calls a day | 22 a store, 44 for both (default settings) | 2 a store, 4 for both |

Stored in `flowmerce.cro_page_speed` (one row per website, source, day, page and device; a repeat overwrites the
same row), kept 400 days. The screen reads the last 10 days in one database request alongside Shopify's figures.

### Quotas (to confirm in Google Cloud)

- **PageSpeed Insights**: 25,000 queries a day and 400 per 100 seconds per project, as published in secondary sources
  checked 10 Dec 2026 *(to confirm on Google Cloud → APIs & Services → PageSpeed Insights API → Quotas for project
  `flowmerce-514705`; not checked: needs the owner's Google Cloud sign-in)*. We use about 44 a day, under 0.2%.
- **Chrome UX Report**: 150 queries a minute per project (Google's CrUX API documentation). We use 4 a day.
- Both APIs are free; the key needs only these two APIs enabled.

### Cost on the server (Droplet runs all background jobs)

- **Memory**: one lab answer is about 1.1 MB of JSON (CPC's homepage, 10 Dec 2026), read and dropped one at a time.
  Measured on that answer: reading it and picking out the score, timings and fixes peaks at 3.1 MB of Python memory
  (plus httpx's copy of the 1.1 MB answer while it arrives). The visitor report answer is a few KB.
- **Processor**: reading that answer took 19 ms on the local machine (measured; the Droplet will be slower but of
  the same order). The rest of each test (25 s to 3 minutes) is waiting on Google, in a thread that holds no lock:
  about 10-60 minutes of waiting a day for both stores.
- Nothing runs when a page opens: the screen reads stored rows only.

## 5. Facts found while building

- CPC's homepage lab test (mobile) on 10 Dec 2026: score 61, later 49; top fix "Minimize main-thread work" (Google
  estimates 1.35 s less blocking time). It took 24.9 s.
- **Ridhi's homepage did not finish within 90 s or 180 s** (tried twice, 10 Dec 2026), while example.com took 6.4 s.
  The cause is not known (hypothesis only: the page is heavy enough that Google's test gives up). The screen shows it
  as "Did not finish", and the next day's read tries again.
- Shopify's real visits (2-9 Dec, phones): Ridhi TTFB 0.70 s, FCP 0.98 s, LCP 1.44 s (median 1.10 s); CPC TTFB 0.27 s,
  FCP 0.76 s, LCP 1.28 s (median 0.96 s). Google's visitor report for Ridhi on phones: LCP 1.32 s, INP 0.22 s (needs
  work), TTFB 0.44 s, FCP 1.06 s, CLS 0.

- First real reads, run by hand locally:
  - Chrome visitor report, 10 Dec 2026 (Google's 28 days to 8 Dec): all 4 reads answered (1.6 s Ridhi, 0.9 s CPC).
    Phones: Ridhi LCP 1.32 s, INP 218 ms, CLS 0, FCP 1.06 s, TTFB 438 ms; CPC LCP 1.36 s, INP 205 ms, CLS 0,
    FCP 0.94 s, TTFB 433 ms. Computers: Ridhi LCP 1.24 s, INP 132 ms; CPC LCP 1.12 s, INP 99 ms. The only measure
    over a "Good" limit is INP on phones in both stores.
  - Lab tests, 10-11 Dec 2026: **many pages did not finish within 180 s**. Ridhi 21 of 22 tests (the run was
    stopped before the last): 11 scored (48-78), 10 did not finish (the homepage and 4 product pages on both
    devices). CPC all 22 in 46 minutes: 14 scored (phones 67-85, computers 87-96), 8 did not finish. A full round
    therefore takes about 45 minutes per store. Why Google gives up on these pages is not known.

## 6. Turning it on (local first, then the Droplet)

1. Run `new-database-sql/cro_page_speed.sql` in Supabase (SQL editor, whole file). Undo:
   `cro_page_speed_rollback.sql`.
2. In the local `.env`: `GOOGLE_SPEED_API_KEY` (already set), then `CRO_CRUX_READ=true`, restart, check the Updates
   drawer and the Chrome report card. Then `CRO_LAB_TEST_READ=true`, restart (the lab thread starts with the job) and
   check the lab card after the first round (up to about an hour for both stores).
   The local app runs no background jobs (`SCHEDULER=false`), so for a local check the reads have to be run by hand
   or with the scheduler on for that check.
3. On the Droplet the same, one switch at a time, with the owner's yes for the push.

**Way back**: set the switch to `false` and restart: nothing more is read and the screen says the part is off.
Removing the table (rollback SQL) is only needed to drop the stored rows.

## 7. Not done (later)

- Competitor comparison through the visitor report (theme 3).
- Why phone taps are slow, what to fix and who fixes it: its own plan, `docs/plans/cro-tap-checks.md` (built 16 Dec
  2026 behind `CRO_TAP_CHECKS`).
- Lab tests for pages outside the busiest list, or on demand.
- The stale "Not shown yet… need Microsoft Clarity" notice on Site health is unchanged (cleanup waits for the
  owner's yes).
