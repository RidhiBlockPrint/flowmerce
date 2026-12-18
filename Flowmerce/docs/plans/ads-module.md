# Plan: Ads module (Meta Ads + Google Ads, both brands)

Status: **phase 1 built (2026-11-24); phase 2 built 2026-11-24, waiting for `db/central/115_ads.sql` to be run in Supabase; phase 3 (Google Ads) built 2026-11-27 and live for Ridhi (117_ads_google.sql run the same day); Cotton Print Club's Google Ads account is not reachable by the Google login yet (see Things to fix, 1).** Phase 2 also covers what phase 4 listed (rules, Actions, the gap), because the screens already ask for them.

Phase 1 status: The owner approved phase 1 on 2026-11-24: the `/ads`
screens run on sample numbers in the demo copy (`frontend/src/demo/modules/ads.js`) and say "not connected yet" on live
data until phase 2 is live. Besides the phase 1 files, phase 1 changed only 14 key lines in `Flowmerce/.env`
(owner's request, 2026-11-24). Phase 2's files are listed in `docs/FILE_REGISTRY.md` and the changelog.

Changes made while building phase 1, which phase 2 should keep: the Overview shows no combined ROAS when both platforms
are chosen (each platform's ROAS instead) and adds "ad cost per store order" (all ad spend divided by store orders);
the ABO to CBO gap uses the lifetime rule (spend, ROAS and purchases since the ad started); the "weakest step" limits
in the sample data (hook under 20%, CTR under 2.5%, cart rate under 9%, purchases under 8% of carts) are placeholders
still to be agreed.

Roadmap item: E3 "Meta & Google Ads Performance", code name `ads` (`docs/development/roadmap.md`).

## Why

Today the ad numbers are put together by hand into spreadsheets. Three of them define what the team looks at:

| Sheet (24 Oct 2026, Ridhi, Meta only) | What it holds |
|---|---|
| `Ridhi_Meta_Daily_2026-10-24.xlsx` | Summary by period, Road to $20k, Actions, CBO health, Campaigns, Ad sets, Ads, Creative tests ($110), Winners bench, Daily trend 14D, Funnel, Action history, Rules |
| `Ridhi_Creative_Scorecard_24Oct26.xlsx` | Timeline, per-ad Scorecard with video drop-off, New ads under 7 days, Brief, Actions, Competitor ads, D2C inspiration, Glossary |
| `ABO-to-CBO-gap-24-Oct-2026.xlsx` | Proven ads in the testing (ABO) campaigns that are missing from the scaling (CBO) campaigns |

The module shows the same information, comparisons and filters as a live page, for both brands and for Google Ads
as well, so nobody has to rebuild the sheets.

## Decisions already made by the owner (24 Nov 2026)

1. Data comes live from the **Meta Ads API and the Google Ads API, for both brands**. No sheet uploads.
2. Meta and Google live in **one Ads module** with a platform switch, not two modules.
3. Cotton Print Club's Meta ad account is **"Vishwa Brands"**.

## What the accounts return today (read-only check, 2026-11-24)

Run from this computer with the keys in `.env`. Only read requests were made. No tokens were shown or stored
anywhere else.

| Account | Name on the platform | Currency | Account time zone | Result |
|---|---|---|---|---|
| Ridhi Meta | Ridhi Shopify Current | INR | India | Reads. 82 campaigns (13 active), 326 ad sets (81 active), 647 ads (162 active) |
| CPC Meta | Vishwa Brands | USD | Chicago | Reads. 38 campaigns (10 active), 309 ad sets (57 active), 976 ads (126 active) |
| Ridhi Google Ads | RIdhi Block Print, 135-111-7947 | USD | India | Reads. Mostly Performance Max, one brand Search campaign, two Display campaigns; Shopping paused or removed |
| CPC Google Ads | not filled in | n/a | n/a | **Not checked.** The Google login reaches four accounts and none is named Cotton Print Club |

Last 7 days (17 to 23 Nov 2026): Ridhi Meta Rs 1,954,464 spend, 320 purchases, ROAS 1.72. CPC Meta $9,806 spend,
139 purchases, ROAS 1.25. Ridhi Google $855 spend, 54 purchases worth $7,257.

**The API reproduces the sheet.** Re-reading 17 to 23 Oct 2026 for Ridhi Meta gave: spend Rs 1,982,438 ($20,868 at
Rs 95, sheet $20,866), impressions 415,775 (sheet 415,753), outbound clicks 14,393, purchases 297, landing page
views 14,665, ROAS 1.67, add to cart 1,824 and checkouts started 591. Purchases, clicks, page views, carts and
checkouts are identical to the sheet; spend and impressions differ by about 0.01%.

Available from **Meta**: campaigns, ad sets and ads with status and budgets; the attribution setting (7-day click,
1-day view); creative thumbnail, text and video id; daily and per-ad figures; video drop-off at 25/50/75/95/100%,
ThruPlays and average watch time; **3-second video views** (the Scorecard says Meta gives none; it does); split by
placement; the account's change history; history back to October 2023.

Available from **Google Ads**: daily totals; campaigns with type, budget and bid strategy; ad groups; ads;
Performance Max asset groups; keywords; search terms; per-product figures; conversion actions; change history;
history back to at least February 2023.

Not available with the present access: Meta business-level details (needs the `business_management` permission).
The dashboard does not need them.

## Version 1 scope

**In:** one page `/ads` ("Ads" in the sidebar) with brand and platform switches and the tabs below. **Read-only:**
version 1 never changes a budget, a status or anything else in Meta or Google.

**Out (later, each needs its own approval):** the written Brief, Competitor ads and D2C inspiration tabs and the
written "Improvement" advice (these are judgement, not data: Creative Strategist module or a Claude step); alerts
by Slack or email; any action that changes an ad account.

### Switches and tabs

Brand: Ridhi / Cotton Print Club (the page's own switch when the top bar says "All", as on CRO).
Platform: All / Meta / Google. A tab that belongs to one platform is hidden when the other is selected.

| Tab | Platform | What it shows | Replaces |
|---|---|---|---|
| Overview | All, Meta, Google | Spend, Shopify sales, MER, platform ROAS, purchases, orders, AOV, CPA for the chosen period and its comparison; the scaling gate (red / amber / green) with the recommended daily spend; daily trend with each day coloured; progress to the daily sales goal ("Road to $20k"); Meta and Google side by side. Since 17 Dec 2026 (owner): Today's plan in one band, four headline figures, Meta against Google in one table (share of spend, spend, claimed sales, ROAS, purchases, cost per purchase, CTR, CPM, CPC, 14-day ROAS) with a store total row and up to three "What it means" lines (`metrics.platform_lines`), spend and ROAS a day by platform | Daily: Summary, Road to $20k, Daily trend. Scorecard: Timeline |
| Checks | Meta | Set-up mistakes on live ads and new ABO ad sets (team feedback, 12 Dec 2026): the landing page against the product the ad set or campaign name names, the offer and codes against the live offer and Shopify's live codes, a new ABO ad set above $20 a day. Point 7 (owner, 12 Dec 2026): ads built but not live yet get the same checks, plus a vertical (9:16) version, a video and still mix and at least 3 live ads per CBO scaling campaign and ad set, a new ad per product line every 30 days, and clicks reaching the page (30+ clicks, under 70%: to look at). To fix / To look at / Clear; page, budget, ads-per-ad-set, fresh creative and page-load problems also become Today cards. Rules in `ads/setup_checks.py`, numbers on Rules | Team feedback, not a sheet |
| Campaigns | All, Meta, Google | Meta: campaign, then ad set, then ad, with CBO health (delivering ads, top-ad share of spend, budget call). Google: campaign, then ad group or asset group, split by Search / Performance Max / Display / Shopping, brand campaigns marked. Since 12 Dec 2026 (team feedback) the table has column sets Money, Delivery and Funnel, with the same figures on ad set and ad group rows | Daily: Campaigns, Ad sets, Ads, CBO health |
| Creatives | Meta | Every ad with its verdict, 7-day / 3-day / 14-day / lifetime ROAS, CTR, add-to-cart rate, hook rate and video drop-off; new ads under 7 days with the weakest step; the $110 tests; the winners bench | Scorecard: Scorecard, New ads. Daily: Creative tests, Winners bench |
| Today | All | One ranked list a day of what the media buyer should change (owner, 11 Dec 2026; `docs/plans/ads-today.md`). It replaced Search terms, Funnel, Actions and Tests, which were deleted that day; the funnel is a folded box on Home | Actions, Tests, Search terms |
| Audiences | Meta | Whole account first (point 6, 12 Dec 2026): device (tablets together), placement, full combination and age and gender judged against the account; flagged device, placement and age rows are also Today cards ("Placement or audience"); rows Meta could not name are never flagged. Then per product line (team feedback, 12 Dec 2026, point 5): who buys (Meta's 30-day age and gender, and platform, placement and device split, `flowmerce.ads_audience`), segments to look at (spent 1.5× the line's cost per purchase with no sale, or ROAS under half the line's), US states by items sold (Shopify's sales report; Meta gives none by state) and proven winners of a related line to remake, tested against the line's best running ad. Rules in `ads/audiences.py`. Clearer page (owner, 18 Dec 2026): "All products" (was Whole account), four answers first (best age group, best placement, biggest waste, best device or top buyer state), age and gender as a coloured grid, the other lists with a Meta ROAS bar, "Needs attention" (was To look at) | Team feedback, not a sheet |
| ABO → CBO | Meta | Live test-campaign ads with at least 8 purchases and ROAS above 1.9 (team feedback, 12 Dec 2026; was "ABO to CBO gap" under Advanced) that are not in the matching scaling campaign: Add / Watch / Already in / Stop / Too early. "Changes to make" per scaling campaign: weakest ads to pause above its most ads, winners to add from their existing post, one budget step | Gap file, team feedback |
| Rules | All | Every threshold, target and the rupee rate in one editable place, per brand; the glossary | Daily: Rules. Scorecard: Glossary |

### Filters

Date range with quick picks (Yesterday, Last 3 / 7 / 14 / 28 / 30 days, Month to date, custom) kept in the page
address; campaign; campaign type (Meta: CBO / ABO / catalog / retargeting. Google: Search / Performance Max /
Display / Shopping); product line; status (active / paused / ad set paused); verdict; video or image; minimum
spend; search by ad name, CR code or ad ID.

Product line (quilt, rectangle tablecloth, round, stripe, ...) is read from campaign and ad names. The two brands
name ads differently (Ridhi "CR291 | ...", CPC "Q32 | ...", "TC4 | ..."), so the mapping is a small editable list
per brand, not fixed in code.

### Comparisons

This period against the previous one of the same length; 3-day against 7-day ROAS (direction); lifetime against
the last 7 days (fatigue); Meta against Google; platform-reported sales against Shopify sales; figures with and
without bulk orders; each ad against the account average.

## How each figure is worked out

| Figure | Rule |
|---|---|
| Meta spend, impressions, purchases, purchase value, ROAS | As Meta reports them, 7-day click and 1-day view. Purchases = the `purchase` action |
| Meta add to cart, checkouts started | Meta's combined website + in-app counts (`omni_add_to_cart`, `omni_initiated_checkout`). These are the ones that match the sheets |
| Meta CTR | Outbound clicks divided by impressions (the Scorecard's definition). The Daily sheet uses link clicks; one definition is used everywhere |
| Hook rate | 3-second video views divided by impressions. The old proxy (watched 25%) stays as a second column so old and new numbers can be compared |
| Hook rate and hold rate on the work lists (owner, 10 Dec 2026) | The media buyer's sheet: hook = watched 25% divided by impressions; hold = ThruPlays divided by impressions, counted only over days that carry ThruPlays (read from 10 Dec 2026, "-" before). The classic Creatives tab keeps its 3-second hook rate |
| Funnel cost each (work lists) | Spend divided by the people who reached that step (impressions, link clicks, landing page views, add to cart, checkout, purchases) |
| Google spend | Cost as Google reports it |
| Google purchases and value | **Only the purchase conversion action.** Google's own "conversions" total also counts a click action ("Ridhi Shopify (web) click": 17 of 71 in the week checked) |
| Brand search | Shown separately. In the week checked, $5,683 of Ridhi's $7,274 Google conversion value came from the brand Search campaign on $100 of spend, so one blended Google ROAS misleads |
| Shopify sales, orders, AOV | From the store, not from the ad platforms. Planned source: the order copy CRO already keeps in Supabase (`cro.orders`). Which money field equals the sheet's "total sales" is **to be verified at build** |
| MER | Shopify sales divided by **total** ad spend (Meta + Google). The sheets divide by Meta spend only, so the module's MER will be lower than the sheet's |
| Platform sales | Never added together. Meta and Google can both claim the same order; the total is always Shopify's |
| Money | Each account's own currency is stored. Reporting is in US dollars. Only Ridhi Meta is in rupees |
| Days | Each platform's day is that account's own day (Ridhi Meta and Ridhi Google: India. CPC Meta: Chicago). Shopify's day is the store's. The page says so wherever a day's MER is shown |

### Rules (starting point: the Daily sheet's Rules tab)

- **Scaling gate:** green when 3-day MER is at least 2.2 and 7-day at least 2.0 (raise spend up to 20% over 72 hours);
  amber 1.8 to 2.2 (hold, move budget); red below 1.8 (cut 10 to 20%).
- **CBO budget:** raise 10 to 20% when 7-day ROAS is at least 2.2 and 3-day at least 1.8; lower 10 to 20% when 7-day
  is under 1.6 or 3-day under 1.4; otherwise hold; hold when the budget changed in the last 72 hours.
- **$110 test:** under $110 spent = in test; no purchase at $110 = stop; one or more = continue to $220; at $220:
  ROAS under 1.5 stop, at least 2.2 with 3 or more purchases graduate, otherwise iterate.
- **Proven ads ($220 or more lifetime):** scale when 7-day ROAS is at least 2.2 with 5 or more purchases, 3-day at
  least 1.8 and steady frequency; stop when 7-day ROAS is under 1.5 on $110 or more of 7-day spend; iterate between 1.5 and 2.2.
- **Campaign policy:** never suggest pausing a campaign; each CBO keeps 4 to 8 delivering ads.
- **Targets:** Meta ROAS 2.2 or more; MER 2.5 or more (floor 2.2 while scaling).

- **Ads > Tests (owner, 9 Dec 2026, the media buyer's sheet, phase 1; page deleted 11 Dec 2026, its answers and next tests are cards on Today and winners go to the product's CBO that spent the most):** where each product's new versions are
  tested and which scaling campaign its winners move to (the team may choose; Gap and Actions follow the choice); copy
  tests (winner with 3 texts, judged after 3 days on ROAS with 5+ purchases) and audience tests (CONTROL against TEST
  with one setting changed, $50 a day for 5 days, 2 at a time, TEST wins at +15% ROAS with 10+ purchases). Tests are
  found by their ad set names. Status, owner and due date per row in `flowmerce.ads_work_item`.
- **The media buyer's judging rule (behind `ADS_SHEET_TEST_RULE`):** between $110 and $220, ROAS 2.2+ wins, 1.8-2.2
  gets 2 more days, under 1.8 stops.
- **Phase 2, Creative briefs (owner, 9 Dec 2026; behind `CREATIVE_VERSION_BRIEFS`):** Creative Strategist > Video
  briefs and Static briefs, one row per new version of each winner; Claude drafts the words on a press ($3 a week per
  brand) and a person approves them. Saving needs `new-database-sql/creative_versions.sql` (not run). Phase 3 (offer
  and claims guard) built 17 Dec 2026 behind `ADS_CLAIMS_GUARD`: `docs/plans/ads-claims-guard.md`. Rules for specific
  ads (an ad, ad set, campaign or product line with its own numbers or conditions) built 17 Dec 2026 behind
  `ADS_AD_RULES`: `docs/plans/ads-ad-rules.md`. Mark fixed and Read again now on Checks built 17 Dec 2026 behind
  `ADS_CHECK_FIX`: `docs/plans/ads-check-fixed.md`.
- **The media buyer's plan, steps 1, 2 and 6 (owner, 10 Dec 2026; deleted with `ADS_BUYER_PLAN` on 11 Dec 2026: losing ads are Stop cards on Today and the live offer is on Rules):** Ads > Start here,
  Fix old text, Re-tests, Stop losing ads and Live offer facts. Old text: a live ad naming a sale that is over, a
  discount above the highest live one, or an old code the team named, one item per post; Claude drafts the new text on
  a press (about $0.02, the briefs' $3 a week per brand). Re-tests: starved versions grouped at most 4 per new ad set,
  $110 each over 3 days. Losing ads: $500+ in 7 days at ROAS under 1.50 in a scaling campaign. The team's rows share
  `flowmerce.ads_work_item`; the offer facts are `flowmerce.ads_offer_facts` (both in `ads_work_items.sql`, run 10 Dec 2026).
  Steps 3 to 5 are Ads > Tests; the Creative briefs cover the editor and designer sheets.
  Part A of the work-lists plan (built 10 Dec 2026): all six steps in the menu and on Start here, steps 3 to 5 as their
  own pages, Text A/B/C on copy tests, "Write all empty texts", Ad IDs on losing ads, re-tests after 7 days.
- **Work lists per person (owner, 10 Dec 2026, plan `docs/plans/ads-work-lists.md`, part A approved and built):** the media
  buyer, video editor and static designer each get a list built like the sheets, with Ad IDs, ready words and hand-offs.
- **Old sale text and fair tests (owner, 9 Dec 2026; always on as cards on Ads > Today since 11 Dec 2026):** a live ad whose words name a sale day that is
  over (Thanksgiving, Black Friday, Cyber Monday, Christmas) or offer more than the highest live discount (70%) gets an
  "Old sale text" card; a live ABO test ad 3 days or more under the $110 test spend gets "Needs a fair test" (newest 10).

Every number above is a setting on the Rules tab, per brand. No Google rules exist yet (see open decisions).

## Open decisions (the default applies until the owner says otherwise)

| # | Decision | Proposed default |
|---|---|---|
| 1 | Rupee rate for Ridhi Meta. The sheets disagree: Rs 88 (Daily) and Rs 95 (Scorecard), an 8% difference in MER, CPA and the $110 line | One rate the owner sets on the Rules tab, saved with its start date so past figures do not change when it is updated |
| 2 | Which thresholds are official. The three sheets use ROAS 2.2, 2.5 and 2.0 for "good" | The Daily sheet's Rules tab (above). The Scorecard and Gap labels are mapped onto it so an ad never has two verdicts |
| 3 | Bulk orders. The $8,907 left out on 23 Oct was a manual call | Orders above an amount set on the Rules tab are left out of the "excl. bulk" figures |
| 4 | Cotton Print Club's targets and goal | Start with Ridhi's rule set; its own targets and daily sales goal editable |
| 5 | Google rules and screens. No Google sheet exists | Standard screens as listed above; no automatic Google suggestions until rules are agreed |
| 6 | How much history to load first | 90 days of daily figures per ad, plus each ad's lifetime totals |
| 7 | Screens first or live first | Screens first with sample numbers, so the look is approved before the data work |

## Things to fix or confirm (owner)

1. **Cotton Print Club's Google Ads customer ID** is blank in `.env`, and the Google login may need to be given
   access to that account.
2. **The Meta tokens expire on 20 January 2027.** They are personal login tokens (apps "ERP token" and "ERP Token
   (CPC)") and need renewing about every 60 days. A system-user token from Business Manager does not expire. The
   module will show the days left and warn before expiry.
3. **Ridhi's Meta account reports status code 9**, not the normal 1. Ads are delivering. Check Billing in Ads
   Manager.
4. **Google answered with the developer-token line left blank.** That was not expected; what daily limit applies
   is unknown and must be checked before relying on it.
5. **The "Ads" tab of the Meta Daily sheet is damaged** and could not be read. Not needed for the build (the API
   gives the same data); re-export it only if it holds columns not listed in this plan.
6. **Hosted copy:** the same keys must be added to Render's Environment page before the module works there
   (`docs/operations/hosting-render.md`).

## Tester review (18 Dec 2026)

A workflow test of the whole module found about 25 problems. Those that needed no business decision were fixed the
same day (see CHANGELOG, "Ads: fixes from the tester review"). These wait for the owner and were not changed:
1. A Stop card and an Add card can name the same ad on Today (which wins?).
2. ABO → CBO: whether a newly moved winner may be paused by the rules, and how a budget raise there relates to the
   Campaigns call and its 72 hours.
3. A proven winner is stopped after one weak week (should lifetime results protect it?).
4. Diagnosis waits 3 settled days; 7 would be steadier but slower.
5. Diagnosis can raise false alarms on small numbers (no statistical test).
6. Ridhi's ad account time zone is not confirmed on the live account.
7. Per-ad rules are not applied to Today's Stop cards or campaign totals.
8. The Today / Checks split of offer cards (owner-approved 12 Dec) and the "fixed" mark on a vertical video never
   expiring.
9. Audiences: luck on small groups, and age and placement lists counting the same sale twice.
10. Remakes skip paused winners (reading them costs Meta calls).
11. Hook rate: its name and its 20% threshold.
12. Google brand campaigns: misspelt brand names are not counted as brand.
13. "Quilt + Pillow" bundles count under the first product line only.
14. Comparing an unfinished today with a full day.
15. The company view (both brands) uses Ridhi's "today".
16. Shared frame: the back button, filters in links, and opening a link with `?brand=` (all modules).

**Owner's answers (18 Dec 2026: "Go with suggestions").** Built the same day unless marked otherwise:
1. Stop wins: an Add card is dropped when a Stop card names the same ad (`today.stop_wins`).
2. An ad added in the last 72 hours is never the one an ABO → CBO move pauses (`metrics.is_new_ad`); the move's
   budget raise is held when the campaign's budget changed in the last 72 hours ("Leave its budget for now").
3. A proven winner (proven spend reached, lifetime ROAS at the scale line) is stopped only after two weak weeks in a
   row (`metrics.proven_winner_kept`; Today's losing-ad card follows the same verdict); one weak week makes it Hold.
4. Diagnosis keeps 3 settled days; a finding resting on purchases from days Meta is still filling (the last 7 days)
   is marked **Early** (`diagnosis.is_early`).
5. Diagnosis "proven worse" is shared over its six funnel steps: z about 2.39 instead of 1.645 (`FALSE_ALARM`).
6. Ridhi's Meta ad account is on India time (Asia/Kolkata), read through the local app's settings on 18 Dec;
   CPC's is America/Chicago. Stores count days in New York (Ridhi) and Phoenix (CPC). Not changed: the effect on
   the last day's store sales is a separate question for the owner.
7. An ad with its own rule (Ads > Rules) gets the losing-ad Stop card only when its own rule says Stop.
8. The offer split stays. A vertical-video "fixed" mark shows again after 30 days without "Read again now".
9. Audiences marks groups with 1 to 4 sales "few sales" (could be luck) and says lists split the same sales.
10, 11, 13, 15: no change.
12. "riddhi" counts as Ridhi's brand (the one misspelling in a year of Ridhi's Google search terms, read 18 Dec;
    owner: "Add riddhi"). CPC has no Google Ads account set in the local app, so its terms were not read.
14. A range that includes today compares its finished days with as many days of the comparison (tiles, platform
    table, company view); the shown figure keeps today, and the tile names both ("before today …, was …"). The
    funnel and Campaigns comparisons still include today (not part of this answer).
16. Being planned in its own session (shared frame, all modules).

## How it would be built

Same shape as the CRO module. Keys stay in `.env` (and Render's environment), are never stored in Supabase and
never sent to the browser. No personal data is involved: ad accounts hold none, and no customer fields are read.

- **Storage:** a new schema `ads` in the central Supabase database. The page reads from Supabase, never from Meta or
  Google directly, so it stays fast and the hosted copy (512 MB) needs no large in-memory caches.
- **Sync:** a background job reads each account. Proposed: today and yesterday every hour; the last 28 days again
  once a night, because both platforms keep revising recent days as late purchases are attributed.
- **Volume:** about 290 active ads across both Meta accounts, so a few hundred rows a day.
- **No new packages:** both APIs were read with `httpx`, which the project already uses.
- **API versions pinned in settings:** Meta Graph API v27.0 (calls without a version are refused), Google Ads API
  v26.

### Phases and files

Each phase is approved separately. File names follow the existing modules and may be adjusted when the phase is
presented for approval.

**Phase 1: screens with sample numbers (frontend only).**

| File | Change | Why |
|---|---|---|
| `frontend/src/app/ads/page.jsx` | new | the `/ads` route |
| `frontend/src/views/Ads.jsx` | new | the page: switches, tabs, filters |
| `frontend/src/components/ads.jsx` | new | tiles, tables, verdict pills, drop-off bars |
| `frontend/src/lib/ads.js` | new | tab list, formats, filter helpers |
| `frontend/src/demo/modules/ads.js` | new | sample data in the shape the API will return, taken from the sheets |
| `frontend/src/demo/index.js`, `frontend/src/lib/routes.mjs` | edit | register the sample data; add "Ads" to the sidebar |
| `frontend/tests/demo-ads.test.mjs`, `frontend/tests/routes.test.mjs` | new / edit | tests |
| `docs/FILE_REGISTRY.md`, `CHANGELOG.md`, `docs/development/roadmap.md` | edit | documentation |

**Phase 2: database and Meta, both brands.**

| File | Change | Why |
|---|---|---|
| `db/central/115_ads.sql` (+ rollback file, `db/central/README.md`) | new / edit | schema `ads`: accounts, campaigns, ad sets, ads, daily figures, rupee rates, rules, action status, sync state. The owner runs it in Supabase |
| `src/flowmerce/modules/ads/__init__.py`, `config.py` | new | module description; account and key settings per brand |
| `src/flowmerce/modules/ads/meta.py` | new | read-only Meta client |
| `src/flowmerce/modules/ads/data.py`, `sync.py`, `scheduler.py` | new | Supabase reads and writes; the sync; the background job |
| `src/flowmerce/modules/ads/metrics.py`, `service.py`, `api.py` | new | formulas (pure); page answers; `/api/ads/*` routes |
| `src/flowmerce/modules/seo/app.py` | edit | mount the routes and start the job, as done for CRO |
| `tests/unit/ads/` | new | unit tests (no network, no real keys) |
| `docs/development/setup.md`, `docs/operations/hosting-render.md`, `docs/architecture/system-overview.md`, `docs/architecture/folder-structure.md`, a new ADR in `docs/decisions/`, registry, changelog, roadmap | edit / new | documentation |

**Phase 3: Google Ads.** `src/flowmerce/modules/ads/google_ads.py` (new, read-only client), additions to `sync.py`,
`service.py`, `api.py`, the Search terms tab and the combined Overview, tests and documentation.

**Phase 4: rules, Actions and the gap tab.** `src/flowmerce/modules/ads/rules.py` and `gap.py` (new, pure), the
Actions, ABO to CBO gap and Rules tabs, tests and documentation.

**Later:** Claude-written advice and briefs, competitor ads, alerts, and (only with separate approval and wider
token permissions) actions that change an ad account.

## Risks

- **Token expiry** stops the Meta sync on 20 January 2027 unless renewed or replaced (see above).
- **Platform numbers move.** A day's purchases keep changing for up to a week or more; the nightly re-read covers
  this, and the page shows when each account was last read.
- **API versions retire.** Meta and Google each withdraw old versions; the pinned versions need updating a few
  times a year.
- **Ad names carry meaning** (CR code, product, date). Ridhi reuses CR codes across products, so ads are always
  matched by ad ID and post ID, never by CR code alone.
- **Shared database limits.** The central Supabase project's plan limits apply to the new tables as well.

## What was and was not verified

Verified on 2026-11-24 with real read-only requests: both Meta accounts and Ridhi's Google Ads account answer; the
fields listed under "What the accounts return today"; the 17 to 23 Oct figures against the sheet; token type and
expiry; that the app still loads its settings after the `.env` change.

Not verified: Cotton Print Club's Google Ads account; Google's request limits without a developer token; how
Shopify sales in `cro.orders` compare with the sheet's Shopify figures; behaviour on the hosted copy; anything
about the screens, database tables or sync, which do not exist yet.
