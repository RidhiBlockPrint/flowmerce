# Plan: Meta Ads root-cause diagnosis ("Why is this not profitable, and what do we do?")

Status: written 2 Dec 2026. **Phases 1 to 3 built 2 Dec 2026**: engine `src/flowmerce/modules/ads/diagnosis.py`,
page answer `service.diagnosis` (`GET /api/ads/diagnosis`, `PATCH /api/ads/diagnosis/{id}`), screen Ads > Diagnosis
(phases 1-2 on main as 47b8f74). Phase 3 needs `new-database-sql/ads_snapshot.sql` run in Supabase before its checks show.

## 1. The goal

The Ads module today answers *what* is happening (spend, ROAS, MER, verdicts such as stop / scale / iterate, and
`metrics.weakest()`'s one-word "where the ad loses people first"). It does not answer *why* a number went bad, how
much money that cause is costing, and what exactly to do about it.

This plan adds a **Diagnosis** layer that, for the account, each campaign, each ad set and each ad:

1. finds the step of the buying journey that is broken (ad, auction, click, page, cart, checkout, order value,
   tracking, audience, product or margin);
2. proves it against the brand's **own normal** (not a generic internet benchmark);
3. puts a **dollar figure** on it ("this leak cost about $1,840 in the last 7 days");
4. tells the team the **specific action**, who owns it (media buyer, creative, website, ops) and how to check
   that the fix worked.

Read-only towards Meta and Shopify, like the rest of the module (owner rules).

## 2. The method serious e-commerce teams use

The approach below is the one used, in one form or another, by the performance teams and tools most DTC brands
rely on: Common Thread Collective's contribution-margin / aMER model, the driver-tree or "metric decomposition"
used in Triple Whale, Northbeam and Motion, Meta's own funnel diagnostics (ad relevance diagnostics, delivery
insights) and classic CRO funnel analysis. They all rest on four ideas.

### 2.1 Every profit number breaks into a chain of rates (the driver tree)

```
ROAS  = Revenue / Spend
      = (Purchases x AOV) / Spend
      = AOV x CVR / CPC                         CVR = purchases per link click
      = AOV x CVR x CTR x 1000 / CPM            CPC = CPM / (1000 x CTR)
```

and the click-to-purchase rate itself splits along the journey:

```
CVR = (LPV / Click) x (ATC / LPV) x (IC / ATC) x (Purchase / IC)
       page loads     page persuades  cart -> checkout  checkout completes
```

So a ROAS change is always explained by some mix of: **CPM** (auction cost), **hook / CTR** (the ad), **page load**
(click to landing page view), **add-to-cart rate** (product page), **cart to checkout** (cart, shipping cost shock),
**checkout completion** (payment, trust), **AOV** (bundles, price) and **tracking** (Meta not seeing sales). Every
one of these is already in our Meta daily rows (`daily_row`: impressions, inline and outbound clicks, `lpv`, `atc`,
`ic`, purchases, value, video steps) apart from reach / frequency and breakdowns (section 5).

### 2.2 Compare with your own normal, not the internet

Industry averages differ hugely by product, price and country. Ridhi's last 7 days of October had a CPM of about
$50, which would be a "red" on a generic benchmark, yet the account was making sales at ROAS 1.67. The useful
question is "is this step worse than *it usually is for us*, for this product line and this campaign type?"

Baseline = the same entity's (or the same product line's) trailing 28 days, excluding the window being judged.
Generic ranges (section 4) are only used before an entity has enough history.

### 2.3 Attribute the change, then rank by money

When ROAS moves from 2.1 to 1.6 the system splits that drop into its drivers with a **log decomposition** (each
driver's share = ln(this / baseline) of that driver over ln(this / baseline) of ROAS). Example output:
"ROAS fell 24%: CPM +18% explains 55%, add-to-cart rate -12% explains 40%, AOV explains 5%."

Then each broken step gets a **money at stake** figure: the revenue the window would have made if only that step
had been at its baseline, everything else unchanged. The Diagnosis list is sorted by that figure, so the team fixes
the most expensive leak first, not the loudest one.

### 2.4 Never call a problem on too little data

Rates on small numbers jump around. Every finding needs a minimum sample (for example 300 impressions for CTR, 100
landing page views for add-to-cart rate, 30 carts for checkout rate) and must be statistically different from the
baseline (a two-proportion test or a Wilson interval, 90% confidence). Otherwise it is shown as "watch", never as a
call to act. This matches the module's existing rule that a missing figure must never read as "cut back".

## 3. The diagnosis tree (symptom -> cause -> action)

Each row is one rule. "vs base" means compared with the entity's own baseline (2.2).

### A. Is the number even real? (checked first, it overrides everything below)

| # | Symptom | Likely cause | Action | Owner |
|---|---|---|---|---|
| A1 | Meta purchases fall but Shopify orders from paid social / total orders hold | Tracking: pixel or Conversions API broken, Event Match Quality dropped, iOS / consent loss | Check Events Manager, CAPI status, dedup; do **not** cut budget on this signal | Tech |
| A2 | Meta purchase value / Shopify revenue ratio moves outside its normal band | Over or under-attribution (view-through inflating, discount codes, bulk orders) | Judge on MER and Shopify, not platform ROAS, until it settles | Media buyer |
| A3 | Landing page views > outbound clicks, or ATC with zero LPV | Event firing twice / on the wrong page | Fix event setup | Tech |

### B. Auction and delivery (you are paying too much to be seen)

| # | Symptom | Likely cause | Action |
|---|---|---|---|
| B1 | CPM up vs base, CTR and CVR steady | Auction pressure (BFCM, Q4, competitor spend), narrow audience | Accept if MER holds; otherwise broaden targeting / Advantage+, move budget to days and placements with cheaper CPM, prepare for January CPM drop |
| B2 | CPM up and frequency > 3 (prospecting) or > 6 (retargeting) over 7 days | Audience saturation | Broaden audience, add new creative angles, cap retargeting budget |
| B3 | Spend well below budget, ad set "learning limited" | Too little budget per ad set or too many ad sets | Consolidate ad sets (the existing CBO rules: 4-8 ads), raise budget or move to a higher-volume event |
| B4 | One ad takes > 70% of a CBO's spend and its ROAS is below the campaign | Meta favouring a cheap-click ad that does not sell | Move that ad out, or test it alone |

### C. The ad itself (people see it and do not stop or click)

| # | Symptom | Likely cause | Action |
|---|---|---|---|
| C1 | Hook rate (3-s views / impressions) low vs base | First 3 seconds weak | New opening: product in motion, pattern-break, text hook in frame 1 |
| C2 | Hook fine, hold rate (ThruPlay or 50% watched / 3-s views) low | Middle of the video drags | Shorter edit, show product and price earlier |
| C3 | Watched but CTR (outbound) low | Weak offer or call to action, no reason to click now | Clear CTA, offer, price anchor, end card |
| C4 | CTR falling day by day while frequency rises, ad older than 14 days | Creative fatigue | Refresh: same concept, new first frame / format / copy; retire after 2 refreshes |
| C5 | Very high CTR but very low ATC | Clickbait / mismatch between ad promise and page | Align ad and page (same product, same price, same visual) |

### D. Click to page (people click but the page does not arrive)

| # | Symptom | Likely cause | Action |
|---|---|---|---|
| D1 | LPV / link click below base (or below about 70%) | Slow page, redirect chain, broken link, app scripts | Check page speed on mobile, remove redirects and heavy apps, check the link |
| D2 | Bounce high on the paid landing page (CRO ads x landing join) | Page does not match the ad, above-the-fold weak | Send to the page that shows exactly what the ad shows |

### E. Page to cart (the user's example: "visitors come, nobody adds to cart")

| # | Symptom | Likely cause | Action |
|---|---|---|---|
| E1 | ATC / LPV low vs base while CTR is fine | **Landing / product page problem**: photos, price, sizes missing, no reviews, slow, variant confusion | Fix page: imagery, size guide, reviews near the button, delivery date, sticky add-to-cart on mobile |
| E2 | ATC rate low only on one product line | Price or product-market fit for that line, or stock (sizes out) | Check price vs competitors, inventory of best variants; pause ads for out-of-stock items |
| E3 | ATC rate fell for **all** ads on the same day | Site-wide change (theme, app, price change, shipping banner) | Compare with the site's change log; roll back |

### F. Cart to checkout to order

| # | Symptom | Likely cause | Action |
|---|---|---|---|
| F1 | IC / ATC low vs base (good cart rate, few checkouts) | Shipping cost or delivery time shown in cart, minimum order, no express pay | Show shipping early / free-shipping threshold, Shop Pay / Apple Pay in cart |
| F2 | Purchase / IC low vs base | Checkout friction, payment failures, surprise duties or taxes (international), trust | Check payment errors, duties display, discount code field behaviour |
| F3 | Good conversion, ROAS low | **AOV problem**: single cheap items | Bundles, "complete the table" upsells, free-shipping threshold just above AOV |

### G. Audience and customer mix

| # | Symptom | Likely cause | Action |
|---|---|---|---|
| G1 | ROAS fine, MER poor, new-customer share falling | Ads mostly reaching existing buyers (retargeting cannibalising) | Exclude recent buyers from prospecting, judge prospecting on new-customer cost (nCAC) |
| G2 | One placement / age band / country takes spend at far worse ROAS (needs breakdowns, section 5) | Meta spending into a cheap but non-buying segment | Exclude or separate it |

### H. Profit (ROAS looks fine but money is still lost)

| # | Symptom | Likely cause | Action |
|---|---|---|---|
| H1 | Platform ROAS above target but contribution margin after ads negative | Break-even ROAS is higher than the target (product cost, shipping, discounts, returns) | Set target ROAS per product line from its margin: break-even ROAS = 1 / gross margin % after shipping and fees |
| H2 | Bulk orders inflate a day | Already handled ("MER without bulk orders"); keep excluding them from diagnosis |

## 4. Starting reference ranges (only until there is own history)

Rough ranges for US-facing home textile / home decor DTC on Meta. They are a fallback, not targets, and are replaced
per entity by the brand's own 28-day baseline as soon as the minimum sample exists.

| Step | Weak below | Healthy around |
|---|---|---|
| Hook rate (3-s views / impressions) | 20% | 25-35% |
| Hold rate (ThruPlay / 3-s views) | 15% | 20-30% |
| Link CTR | 1.0% | 1.5-3% (link clicks, not outbound: Meta's outbound clicks can be below the page views) |
| LPV / link click | 70% | 80-90% |
| ATC / LPV | 6% | 8-14% |
| IC / ATC | 35% | 40-60% |
| Purchase / IC | 40% | 45-65% |
| Frequency, 7-day prospecting | > 3 | 1.3-2.5 |

Worked example from the real October week in `ads-module.md` (Ridhi Meta, 17-23 Oct): CPM about $50, outbound CTR
3.5%, ATC / LPV 12.4%, IC / ATC 32%, purchase / IC 50%, ROAS 1.67. On this reading the ad and the page are doing
their job; the two leaks are the **auction cost** (CPM) and **cart to checkout** (32%). The diagnosis would put
"cart -> checkout" at the top with its money at stake: lifting it to 40% with everything else unchanged gives about
24% more purchases (about 70 orders at the week's $117 average), roughly $8,000 more revenue that week. That is the kind of sentence the module should produce.

## 5. Data we still need from Meta (all read-only, same token)

| Add | Why | Where |
|---|---|---|
| `reach`, `frequency` per ad / ad set per day | Saturation and fatigue rules (B2, C4) | `INSIGHT_FIELDS` |
| `video_thruplay_watched_actions` | Hold rate (C2) | `INSIGHT_FIELDS` |
| `view_content`, `add_payment_info` actions | Splits page and checkout steps finer | `daily_row` |
| `quality_ranking`, `engagement_rate_ranking`, `conversion_rate_ranking` (ad level, last 7 days) | Meta's own view of the ad vs competitors in the auction | new weekly read |
| Breakdowns: `publisher_platform` + `platform_position`, `age`, `gender`, `country`, `impression_device` | Segment leaks (G2) | new table, weekly, last 28 days, ad set level to stay within request limits |
| Account activity log (budget, bid, status, creative changes) | "What changed just before it broke" | already available, read only |

From Shopify / CRO (already in Flowmerce): orders and revenue per day, new vs returning, landing page conversion,
GA4 product views and add-to-carts, payments, site health. Missing and worth adding: **product cost / margin per
product line** (an owner-maintained table) for H1, and **inventory of advertised products** for E2.

The 512 MB Render limit and "Ads read from this computer only" rules still hold: breakdowns are fetched by the
local app and saved; Render only reads them.

## 6. How it shows in Flowmerce

Per owner rules, a new **sidebar entry under Ads: "Diagnosis"** (added in `routes.mjs`, no in-page tab strip), no
empty space in the layout.

1. **Health strip (top):** one tile per journey step (Auction, Ad, Click->Page, Page->Cart, Cart->Checkout,
   Checkout->Order, Order value, Tracking) for the chosen brand and period: value, own baseline, change, and green /
   amber / red only when statistically significant.
2. **"Why ROAS moved" bar:** the log decomposition from 2.3 for the account, as one stacked bar with sentences.
3. **Leaks list (main body):** every finding sorted by money at stake. Each card: the entity (account, campaign,
   ad set, ad), the rule (for example E1 "Landing page"), the evidence figures, money at stake, the action steps,
   owner, and a status (open / doing / done / not a problem) using the existing `action_status` store, so the
   history and "did it work" check come for free.
4. **Drill-down:** clicking an entity shows its funnel next to its baseline and next to the account, the daily
   trend of the broken step, and what changed in the activity log in the 3 days before it broke.
5. **Fix check:** 7 days after a card is marked done, the system re-runs the rule and marks it "fixed" or "still
   leaking", with the before / after figures.
6. Existing **Creatives** and **Funnel** screens get the same step labels, so `weakest()` and the Diagnosis use
   one language.

Optional later step (needs owner approval): a Claude-written weekly "doctor's note" summarising the top three leaks
in plain words, fed only with the computed findings, never with raw customer data.

## 7. How it is built

| Phase | What | Files |
|---|---|---|
| 1. Engine on data we have | Pure functions: baselines, significance test, driver tree, log decomposition, money at stake, rules A1-A3, B1, B4, C1, C3-C5, D1, E1-E3, F1-F3, H2 (store side passed in without bulk orders). Unit tests with fixed numbers (including the October worked example). **Done.** B3 (learning limited) moved to phase 3: it needs Meta's learning status, which is not read yet | new `modules/ads/diagnosis.py`, `tests/unit/ads/test_diagnosis.py` |
| 2. API and screen | `/api/ads/diagnosis?brand&days=7/14/28` (or from/to) and the Diagnosis page; demo data in `frontend/src/demo/modules/ads.js`. **Done.** Window ends 3 days ago by default (attribution). Ads and campaigns use outbound clicks (the only clicks saved per ad), so click-to-page-view is judged on the account only. A campaign's or ad's CPM / average-order finding is dropped when the whole account has it. "What moved ROAS" shows each driver's own effect; shares only when ROAS moved 5%+. Marks share the Actions history (group `diagnosis`). Opens with 2 own requests; 0.3-0.5 s first answer, 3 ms kept | `ads/api.py`, `ads/service.py`, new `views/AdsDiagnosis.jsx`, `routes.mjs` |
| 3. More Meta fields | reach, frequency, ThruPlay, rankings; rules B2, C2, C4 (full). **Built.** Once a day the sync reads a 7-day snapshot (account, ad sets, ads; the 7 days ending 3 days ago, the page's default window) into `flowmerce.ads_snapshot` (`new-database-sql/ads_snapshot.sql`, kept 120 days, ~350 rows a day per brand, about 30 s of Meta reads a day). B2 saturation (account and ad sets with $110+ spend: frequency over 3, or 6 for retargeting; act when CPM or CTR moved too), B3 learning limited (one account finding; act when those ad sets take 20%+ of ad set spend), C2 video hold (ThruPlays / 3-s views), C4 also for young ads seen 2.5+ times; frequency and below-average Meta rankings added as evidence. A snapshot failure never fails the sync. Dry run on real data 2 Dec: Ridhi frequency 3.4 with CPM $73 to $92 (B2 act), 25 of 69 ad sets learning limited | `meta.py`, `sync.py`, `data.py`, `diagnosis.py`, `service.py` + `new-database-sql/ads_snapshot.sql` |
| 4. Breakdowns and Shopify joins | placement / age / country tables; tracking check vs Shopify (A1-A2), new-customer rule (G1), CRO landing join (D2) | `meta.py`, `data.py`, `cro/ads_landing.py` reuse |
| 5. Margin and fix-check | product-line margin table on the Rules screen, break-even ROAS (H1), 7-day fix verification | `metrics.py`, Rules screen |

Every threshold lives on the existing per-brand **Rules** screen, like today's `WEAK_*` placeholders, so the team
can tune them without code changes.

## 8. Decisions for the owner

1. Baseline window: trailing **28 days** (proposed) or 14 days?
2. Should Diagnosis be its own sidebar entry (proposed) or replace the current Funnel page?
3. Who maintains product-line margins (needed for the profit rules)?
4. Confidence level for a "red": 90% (proposed) or 95% (fewer, surer calls)?
5. Phase 1 first, on the data already saved, before any new Meta fields are fetched?

## 9. Risks

* Meta's attributed numbers are modelled and delayed (7-day click window): the last 2-3 days are always
  incomplete. Rules judge windows that end 3 days ago, or mark recent days "still filling".
* Correlation is not cause: the tool says "most likely cause" and shows the evidence; the fix-check (6.5) is what
  proves it.
* Too many cards make people ignore all of them: only significant findings with money at stake above a minimum
  (for example $100 a week) become cards; the rest stay in the drill-down.

## Store-fitted advice (built 2 Dec 2026)

`ads/store_fit.py` checks each rule's advice against the store's own figures for the same settled days
(the CRO reports: payments, order values, discount codes, products, page speed, ad landing pages) and the
account's set-up (Advantage+ ad sets, the team's CBO rule). It adds "From your store" facts, drops advice
the data rules out (payments that succeed, express pay already on, Advantage+ already used) and names the
store's own products, codes, pages and a free-shipping amount. Served by `GET /api/ads/diagnosis/store`,
read by the Diagnosis page at the same time as the leaks (cold about 5 s, then kept). A sale week (code use
40%+ and 1.5x the days before) is flagged at the top, because the 28-day normal has no sale in it.
