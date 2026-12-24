# Setup

The project runs on **Python 3.14** only, the same version on this computer, in CI and in the hosted container ([ADR 0010](../decisions/0010-one-python-version.md)); `.python-version` names it and the launcher stops on any other version.

## Install (Windows PowerShell, from the repository root)

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev,seo]"
copy .env.example .env
```

On macOS/Linux use `source .venv/bin/activate` and `cp .env.example .env`.

## Dependencies

Runtime dependencies of the core package: none (standard library only). The `seo` extra (fastapi, uvicorn, httpx, openpyxl, anthropic, google-auth, requests; carried over from blog-ops) is needed for the SEO module. Dev tools: `pytest` (tests), `ruff` (lint and format), `mypy` (strict type checking). Add any new dependency to `pyproject.toml` and record the reason here.

- `tzdata` (in the `seo` extra, added 2026-11-19 with the owner's approval): the IANA timezone database for Python's `zoneinfo`. Windows ships none, so without it `ZoneInfo("America/Los_Angeles")` fails. The CRO module needs it to split orders into each store's local days (US Pacific, with daylight saving). Data only, no code; maintained by the Python core team.

### CRO module (optional settings)

| Variable | Default | What it does |
|---|---|---|
| `CRO_SYNC_MINUTES` | `15` | How often the background job copies new Shopify orders into schema `cro` and checks the alarms; `0` turns it off |
| `CRO_CACHE_SECONDS` | `600` | How long a ShopifyQL answer (sessions, conversion rate, funnel) is reused |
| `CRO_CACHE_MAX` | `4000` | How many ShopifyQL answers are kept in memory at most (hosted image: `500`) |
| `CRO_WARM_VIEWS` | `true` | After each round, read the CRO pages' default views so visits answer from the cache (hosted image: `false`) |
| `CRO_READ_WORKERS` | `8` | How many ShopifyQL queries one CRO report runs at the same time, 1-16 (hosted image: `3`) |
| `CRO_SNAPSHOT_SECONDS` | `120` | How long the in-memory order snapshot is reused between syncs |
| `CRO_BRIEF_EMAIL_TO` | (empty) | Who gets the CRO morning brief by email, comma separated; empty = no email is sent |
| `CRO_BRIEF_HOUR` | `8` | Store-local hour from which the day's brief is emailed (once a day per store) |
| `SMTP_HOST` / `SMTP_PORT` / `SMTP_USER` / `SMTP_PASSWORD` / `SMTP_FROM` | (empty) / `587` | Mail server for the brief (STARTTLS); `SMTP_FROM` defaults to `SMTP_USER` |
| `FLOWMERCE_SUPABASE_URL` / `FLOWMERCE_SUPABASE_SECRET_KEY` | (empty) | Hosted copy only. Both set: each person signs in against Flowmerce's own table `flowmerce.auth` (ADR 0014, `accounts.py`), read with the project's secret key, which lives only in the host's settings. Either empty: the owner key and the server's local accounts sign in (ADR 0011), and the server says so at start. Careful: a missing or mistyped key line brings the owner key (`FLOWMERCE_LOGIN_PASSWORD`) back as a full admin, even after the owner has set a password. (`FLOWMERCE_SIGN_IN` and `FLOWMERCE_SUPABASE_KEY` are no longer read since 14 Dec 2026.) |
| `FLOWMERCE_APP_URL` | (empty) | The app's address, for the "Open the action plan" link at the end of the brief |
| `CRO_CLARITY_READ` | `false` | Once a day per store, read the last 24 hours of Microsoft Clarity behaviour figures per page into `flowmerce.cro_behaviour_daily` (needs `new-database-sql/cro_behaviour_daily.sql` run). Switch on in one copy of the app only (Render, which runs the jobs) |
| `CRO_GSC_PAGE_READ` | `false` | Once per store's local day, read Search Console's clicks and impressions for every page into `flowmerce.cro_behaviour_daily` as `source='gsc'` (the first read goes back 400 days; later reads re-read the last 3 stored days). Drop points then shows Google search for every page instead of blog pages only. Needs `new-database-sql/cro_search_pages.sql` run first. Uses the SEO module's Google service account and the brand's Search Console property. Safe in both copies (a repeat overwrites the same rows), but one is enough |
| `CRO_GA4_PAGE_READ` | `false` | Once per store's local day, read GA4's page report for the last 3 days (per page, page x device, page x channel) into `flowmerce.cro_behaviour_daily` as `source='ga4'`. Uses the SEO module's Google service account and `<BRAND>_GA4_PROPERTY_ID`. Safe in both copies (a repeat overwrites the same rows), but one is enough |
| `RIDHI_CLARITY_TOKEN` / `CPC_CLARITY_TOKEN` | (empty) | Each store's Clarity Data Export token (Clarity → Settings → Data Export → Generate new API token). Without it that store is not read. Secret: `.env` and Render only |
| `CRO_HOMEPAGE_READ` | `false` | Once a week (store's Monday to Sunday, from Tuesday noon), on its own background thread, read our homepage and up to 6 watched brands' public homepages (plain web request named `FlowmerceHomepageCheck/1.0`, `robots.txt` obeyed on every host reached, public addresses only, redirects checked hop by hop, no browser, no sign-in) into `flowmerce.cro_homepage_read`, and our homepage's figures (GA4 next pages and homepage visits for US visitors, the four whole weeks before; stored Clarity rows for `/`) into `flowmerce.cro_homepage_idea`. A failed site or GA4 read is tried again after 6 hours. Shown on CRO › Homepage ideas. Needs `new-database-sql/cro_homepage.sql` run first. Read in `cro/homepage_ideas.py` (`switched_on`), not in `config.py`. See `docs/plans/cro-homepage-ideas.md` |
| `CRO_HOMEPAGE_IDEAS` | `false` | Claude's weekly homepage ideas (spends money): once a store's weekly homepage read is complete, one Claude call (kind `cro_homepage` in the Claude budget, about $0.10-0.15) makes at most 5 ideas, each kept only if its brand quotes and our figures match what is stored; saved in `flowmerce.cro_homepage_idea.ideas`. The page's "Make new ideas" button may ask again once a day per store. Needs `CRO_HOMEPAGE_READ` on, `ANTHROPIC_API_KEY`, and at least 2 watched brands read in the last 4 weeks. Read in `cro/homepage_claude.py` (`switched_on`). See `docs/plans/cro-homepage-ideas.md` section 17 |
| `CRO_INTEREST_READ` | `false` | CRO › Customer interest (`docs/plans/cro-customer-interest.md`): once a week per store (from Thursday noon, store time), from the CRO round, read each whole week's GA4 product views, add-to-carts and site search (US visitors), Search Console searches and the week's orders into `flowmerce.cro_interest_week` (run `new-database-sql/cro_interest.sql` first); the first read goes eight weeks back (about 2 s and 5 Google calls per week). Off: no read, and the page shows what is stored with a note. |
| `CRO_JOURNEY_READ` | `false` | Once per store's local day, in the CRO round, read the visitor journey for the last 28 complete days into `flowmerce.cro_journey`: 3 ShopifyQL reports (store, device, 15 busiest landing pages) and 2 GA4 `runFunnelReport` calls (v1alpha) for the "viewed a product" step. GA4 failing stores the journey without that step. Shown on CRO › Landing pages › 8. Visitor journey. Needs `new-database-sql/cro_journey.sql` run first. See `docs/plans/cro-journey.md` |
| `RIDHI_CLARITY_PROJECT_ID` / `CPC_CLARITY_PROJECT_ID` | (empty) | Each store's Clarity project id (Clarity → Settings → Overview, or the id in the project's address). Shows the Open heatmap / Watch recordings buttons on CRO › Landing pages › 7. Page attention and under the Drop points Why card. Not a secret; no Clarity call is made with it |
| `CRO_CRUX_READ` | `false` | Once per store's local day, in the CRO round, read Google's Chrome UX Report (real Chrome visits, Google's last 28 days) for the store's website on phones and computers into `flowmerce.cro_page_speed` (`source='field'`). Shown on CRO › Site health. Needs `GOOGLE_SPEED_API_KEY` and `new-database-sql/cro_page_speed.sql` run first. 4 calls a day for both stores |
| `CRO_LAB_TEST_READ` | `false` | Once per store's local day, in its own background thread (`cro-lab-tests`), run Google PageSpeed Insights lab tests on the homepage and the busiest landing pages, mobile and desktop, into `flowmerce.cro_page_speed` (`source='lab'`). Each test can take up to 3 minutes; about 44 calls a day for both stores with the default page count. Read when the job starts, so switching it on needs a restart. Needs `GOOGLE_SPEED_API_KEY` and the same SQL. See `docs/plans/cro-site-health.md` |
| `CRO_LAB_TEST_PAGES` | `10` | How many of the busiest landing pages (last 7 complete days) get a lab test each day besides the homepage, 1-25 |
| `GOOGLE_SPEED_API_KEY` | (empty) | Google Cloud API key for PageSpeed Insights and the Chrome UX Report (project `flowmerce-514705`; enable only those two APIs on the key). Sent in a request header, never in an address or a log. Secret: `.env` and the Droplet only |
| `CRO_CODE_HEALTH` | `false` | Promo code health on the Sales tab's Discount codes card (managers, 10 Dec 2026): each code's revenue (net sales, $ and % of all), its orders and revenue against the comparison period, codes that stopped, and live campaign codes with no orders. Reads the store's active code discounts once an hour (Admin API, `read_discounts`, which both stores' apps already have), alongside the card's sales reports: the first open in an hour takes 3-6 s, later opens about 0.7 s; a failed read is tried again at most every 10 minutes. Keeps up to 3,000 small records per store in memory for an hour (under 1 MB). Undo: set it to `false` and restart |
| `CRO_BUNDLES` | `false` | Bundles on CRO > Products (managers, 10 Dec 2026): support, confidence both ways, lift and revenue per pair of products and per pair of product types, and bundle ideas (pairs in 5+ orders together, above chance) ranked by lift or by revenue. Worked out from the orders the tab already reads: no new request or read, no cache (measured 10 Dec: 24 ms for 3,900 orders). Undo: set it to `false` and restart; the old Bought together card comes back |
| `CRO_BASKET_RULES` | `false` | Trust check on the Bundles card (owner, 14 Dec 2026; `docs/plans/cro-basket-analysis.md` phase 1): each pair's label (Real link: 5+ orders and 95% sure not even one listed real link is luck; Looks linked, could be luck; Could be chance; Too few orders) and extra orders beyond chance; bundle ideas need a real link. Needs `CRO_BUNDLES`. Pure Python (`cro/basket_stats.py`), no new request or read (measured 14 Dec: 116 ms instead of 66 ms for 10,138 orders). Undo: set it to `false` and restart; the Bundles card returns to exactly what it was |
| `CRO_CHECKOUT_WHY` | `false` | CRO > Cart & checkout > "Why checkouts are left" (owner, 17 Dec 2026; `docs/plans/cro-checkout-why.md` Phase A): one card loaded only when opened; reads Shopify's abandoned checkouts (pages of 100, at most 10 pages and 25 s), 4 ShopifyQL reports and the order copy for at most the last 30 complete days, kept 5 minutes like every CRO answer; nothing stored, no background job. Measured 17 Dec 2026: 1-6 s per open. Undo: set it to `false` and restart; the card and `/api/cro/checkout-why` go away |
| `CRO_GOAL_PACE` | `false` | Weekly and monthly pace on the CRO Overview's Monthly goal card (managers, 10 Dec 2026): the goal split over the days by the same month a year ago (same weekday), else the last 12 weeks' weekday pattern, else evenly; this week's and this month's target, sales through yesterday, on pace or behind by $X, and the projected month end. One Shopify daily-sales read of about a year per store, kept 6 hours (about 400 numbers; measured 10 Dec: 1.5 s, then instant). Undo: set it to `false` and restart; the straight-line bar comes back |
| `CRO_COMPETITORS` | `false` | CRO > Competitors (owner, 10 Dec 2026; `docs/plans/competitors.md`): our two stores beside the competitors the team ticks "compare speed" on (phone and desktop LCP, INP, CLS from Google's Chrome UX Report, a weekly trend), and the competitor list (the playbook's 90 brands) edited in its drawer. Also starts the weekly read in the CRO job (about 2 calls a website a week after Google's Monday update; a few hundred small rows). Needs `new-database-sql/competitors.sql` run and `GOOGLE_SPEED_API_KEY`. Undo: set it to `false` and restart; stored figures stay (rollback: `competitors_rollback.sql`) |
| `CRO_DECISIONS` | `false` | CRO > Action plan > "What to do now" (owner, 18 Dec 2026; `docs/plans/cro-decisions.md`): what to do, why and who, from the store's own figures, plus the gaps against other stores the team marks as Fixed. Read only, rules only (no Claude), no SQL; kept 15 minutes with the Action plan. Measured 18 Dec 2026: 3-4 s for a store's first read, then at once. Undo: set it to `false` and restart; the card and `/api/cro/decisions` answer off |
| `CRO_TAP_CHECKS` | `false` | CRO > Site health's "Why taps are slow on phones" (owner, 16 Dec 2026; `docs/plans/cro-tap-checks.md`): what makes our phone pages slow to react to a tap (heavy tools, two chats, two Meta pixels, two Tag Manager containers, Meta automatic events, scripts run twice, two session recorders, two affiliate apps, too many page elements), what to fix, where and who; red items become Action plan cards judged on the phone tap trend. Facts come from the daily lab test (`CRO_LAB_TEST_READ`) and the weekly homepage read (`CRO_HOMEPAGE_READ`), plus one read a week of Meta's public pixel settings file; nothing changes a store. Needs `new-database-sql/cro_site_check.sql` run. Undo: set it to `false` and restart (rollback: `cro_site_check_rollback.sql`) |
| `CREATIVE_COMPETITOR_ADS` | `false` | Creative Strategist > Competitor ads (owner, 10 Dec 2026): the team logs competitors' ads by hand (link, screenshot, the playbook's fields) and sees their hook types and product types beside our own ad tags. Screenshots go to the private Supabase bucket `competitor-ads` (shrunk in the browser to about 100-200 KB). Needs `new-database-sql/competitors.sql` run. Undo: set it to `false` and restart |
| `CRO_TEAM_TASKS` | `false` | Team tasks (managers, 10 Dec 2026; `docs/plans/cro-team-tasks.md`): Assign on each Action plan card (role, person, due date), CRO > Team tasks (a week calendar by person and the list, filters for role, person and status, both brands on All) and the team list. Marking a task Done writes one Change log line and starts the before/after check from the Done day. Needs `new-database-sql/team_tasks.sql` run on the new database; without it the page says so and the Action plan works as before. Keeps the board for 60 seconds in memory (a few KB). Undo: set it to `false` and restart; the tables can stay (rollback: `team_tasks_rollback.sql`) |

CRO uses Shipping's `SUPABASE_URL` / `SUPABASE_SERVICE_ROLE_KEY` and each brand's existing Shopify keys (`RIDHI_SHOPIFY_*`, `CPC_SHOPIFY_*`). Supabase must expose the `cro` schema (Data API → Exposed schemas), and `db/central/112_cro.sql`, `113_cro_orders.sql` and `114_cro_tracking.sql` (recommendation status, experiments, free-shipping amount) must have been run. Conversion figures need each store's app to have the `read_reports` scope and Level 2 protected customer data access. The Products tab's views and product groups use GA4 through the SEO module's Google service account (`GOOGLE_SERVICE_ACCOUNT_FILE`, `RIDHI_GA4_PROPERTY_ID`, `CPC_GA4_PROPERTY_ID`); without them the tab still shows sales, refunds, price bands and products bought together.

### Ads module (Meta Ads and Google Ads)

| Variable | Default | What it does |
|---|---|---|
| `RIDHI_META_AD_ACCOUNT_ID`, `CPC_META_AD_ACCOUNT_ID` | none | Each brand's Meta ad account (with or without `act_`). A brand without one is skipped |
| `RIDHI_META_ACCESS_TOKEN`, `CPC_META_ACCESS_TOKEN` | none | A token with the `ads_read` permission (read-only). The page shows how many days it has left |
| `ADS_SYNC_MINUTES` | `60` | How often the background job reads the Meta and Google accounts into schema `ads`; `0` turns it off. On the new database (`SHIPPING_SCHEMA=flowmerce`) only when `NEW_DB_FLOWMERCE_FILLS` lists `ads`; otherwise the job does not start and "sync now" answers `off`. Only one copy should run it: on 9 Dec 2026 two copies kept Meta's request limit full, so this computer has `0` and Render reads the accounts |
| `ADS_SHEET_TEST_RULE` | (off) | `on` judges test ads by the media buyer's sheet (owner, 9 Dec 2026): from the test spend ($110) up to the proven spend ($220) a test ad wins at ROAS 2.2 (Rules: "Win"), gets 2 more days of budget between 1.8 and 2.2, and is stopped under 1.8; under $110 and from $220 the Daily sheet's rules stand. Changes every verdict (Creatives, Today, Gap). Off: the Daily sheet as before. Switch it on locally first, then on Render; to undo, remove it. The live offer on Ads > Rules is saved only after `new-database-sql/ads_work_items.sql` is run (undo: `ads_work_items_rollback.sql`) |
| `ADS_CLAIMS_GUARD` | (off) | `on` switches on the offer and claims guard (owner, 17 Dec 2026; `docs/plans/ads-claims-guard.md`): the claims list on Ads > Rules (ticked per brand), unconfirmed claims in live ads on Checks and Today, and no approving brief words or Creative agent ideas that make one. Needs `new-database-sql/ads_claims.sql` run (undo: `ads_claims_rollback.sql`). Off: the briefs warn about claims as before. Undo: remove the setting (`modules/ads/claims_guard.py`). |
| `ADS_AD_RULES` | (off) | `on` switches on rules for specific ads (owner, 17 Dec 2026; `docs/plans/ads-ad-rules.md`): the "Rules for specific ads" card on Ads > Rules, own numbers for an ad, ad set, campaign or product line in every verdict and campaign call, and rule conditions on Checks and Today. Needs `new-database-sql/ads_ad_rules.sql` run (undo: `ads_ad_rules_rollback.sql`). Off: every ad follows the brand rules. Undo: remove the setting (`modules/ads/config.py`, `ad_rules_on`). |
| `ADS_CHECK_FIX` | (off) | `on` switches on Mark fixed, Not fixed and Read again now on Ads > Checks (owner, 17 Dec 2026; `docs/plans/ads-check-fixed.md`): a marked problem waits under Clear until a Meta read that started after the mark, and comes back if that read still finds it; Read again reads one ad from Meta (once per ad every 5 minutes) and works only where `NEW_DB_FLOWMERCE_FILLS` lists `ads`. No SQL: the marks are Ads > Today's. Off: Checks shows every problem found, whatever its mark, and Today's Done holds 7 days. |
| `ADS_LIGHT_CREATIVES` | (off) | `on` makes an hourly Meta copy read an ad's creative (picture, text, link) only when the ad is new or its creative changed (owner, 9 Dec 2026); every other ad keeps its saved creative, and status, name and ad set still come from Meta's cheap ad list. The full round (about once a day) still reads every creative, because Meta's picture links expire 1.3-4.5 days after reading. Measured 9 Dec: reading all 1,050 CPC creatives used 86% of Meta's hourly processing time, the cheap list about 1%. Does nothing on the old database (it keeps no creative ids). On locally, off on Render until checked there. Undo: remove the setting (`modules/ads/light_ads.py`). |
| `ADS_TODAY`, `ADS_ACTION_CHECKS`, `ADS_BUYER_PLAN` | (none) | Retired 11 Dec 2026, when the owner had the old Ads pages deleted (`docs/plans/ads-today.md`, step 2): Ads > Today, its old-sale-text and fair-test cards and Home's Ad funnel box (which comes with the Home change) are always on. Left in an `.env` they do nothing and can be deleted. The live offer on Ads > Rules still needs `new-database-sql/ads_work_items.sql` (run 10 Dec 2026). |
| `CREATIVE_VERSION_BRIEFS` | (off) | `on` shows Creative Strategist > Video briefs and Static briefs (owner, 9 Dec 2026): one row per new version of each winning ad, with status, words and approvals. Saving and Claude's "Draft words" need `new-database-sql/creative_versions.sql` run in Supabase; drafting is capped at $3 a week per brand. Off: the pages say they are switched off. |
| `ADS_FIRST_LOAD_DAYS` | `90` | How many days an ad account's first copy reads (28 to 730). The new database was first loaded from 1 Jun 2026 (184 days); older days are added with `scripts/ads_backfill.py` (below) |
| `NEW_DB_FLOWMERCE_FILLS` | (empty) | New database only: the data streams Flowmerce copies itself, comma separated: `ads`, `dhl`, `fedex`, and from 14 Dec 2026 `shopify.orders`, `shopify.catalog`, `shopify.refunds`, `amazon.mcf` and `amazon.fba`, and from 15 Dec `shopify.analytics` and `shopify.webhooks` (the jobs moved from the Firebase backend). One writer per table: list a stream only once nothing else writes its tables; the Shopify streams share `job_start`'s lock with Firebase, so both may run while it is being moved |
| `SYNC_ORDERS_MINUTES` | `15` | How often the Shopify orders job copies changed orders into the shared database (needs `shopify.orders` in `NEW_DB_FLOWMERCE_FILLS`); `0` turns it off |
| `SYNC_CATALOG_MINUTES` | `5` | How often the Shopify catalog and refunds jobs check whether they are due (catalog about hourly with a full pass daily, refunds about every 25 minutes; needs `shopify.catalog` and/or `shopify.refunds` in `NEW_DB_FLOWMERCE_FILLS`); `0` turns both off |
| `SYNC_ANALYTICS_MINUTES` | `5` | How often the Shopify reports job looks at the `sq_*` tables: history up to 4 days ago once, then the last days again every 5.5 hours, up to 120 s a store a round (needs `shopify.analytics` in `NEW_DB_FLOWMERCE_FILLS`); `0` turns it off |
| `SYNC_WEBHOOK_URL` | (empty) | The public address Shopify sends its instant messages to, e.g. `https://<host>/flowmerce/api/hooks/shopify`. Set, with `shopify.webhooks` in `NEW_DB_FLOWMERCE_FILLS`, it makes the webhook job point the stores' 12 webhooks there: **a change to the live stores' settings, owner's go first** (plan section 5e) |
| `SYNC_WEBHOOK_SETUP_MINUTES` | `30` | How often the webhook job checks the stores' webhooks; `0` turns it off |
| `SHOPIFY_WEBHOOK_SECRET_RBP` / `_CPC` | (empty) | Optional: the store's own webhook key (Shopify admin, Notifications, Webhooks), for webhooks made there by hand. Webhooks the sync app made are checked with `FLOWMERCE_*_CLIENT_SECRET` |
| `SYNC_AMAZON_MINUTES` | `5` | How often the Amazon jobs run: MCF orders, items, parcels and tracking every round; FBA stock when due, every 6 hours (needs `amazon.mcf` and/or `amazon.fba` in `NEW_DB_FLOWMERCE_FILLS`); `0` turns both off |
| `AMAZON_RBP_CLIENT_ID`, `AMAZON_RBP_CLIENT_SECRET`, `AMAZON_RBP_REFRESH_TOKEN`, `AMAZON_CPC_...` (same three) | (empty) | Each store's Login-with-Amazon keys for the Selling Partner API (read only). In the Firebase backend's Secret Manager they are `SP_*` (Ridhi) and `CPC_CLIENT_ID` / `CPC_CLIENT_SECRET` / `CPC_REFRESH_TOKEN` (CPC). Server only. A store without them is skipped by the Amazon jobs, and the log says so |
| `FLOWMERCE_RBP_CLIENT_ID`, `FLOWMERCE_RBP_CLIENT_SECRET`, `FLOWMERCE_CPC_CLIENT_ID`, `FLOWMERCE_CPC_CLIENT_SECRET` | (empty) | Each store's own sync app in Shopify (read all orders, reports, stock), the same names as in the Firebase backend's Secret Manager. Server only. A store without them is skipped by the sync jobs, and the log says so |
| `META_APP_ID`, `META_APP_SECRET`, `META_BUSINESS_ID` | none | Not used yet (kept in `.env` for a system-user token later) |
| `GOOGLE_ADS_CLIENT_ID`, `GOOGLE_ADS_CLIENT_SECRET`, `GOOGLE_ADS_REFRESH_TOKEN` | none | One Google login (OAuth, scope `adwords`) that can read the brands' Google Ads accounts. Read-only use only |
| `RIDHI_GOOGLE_ADS_CUSTOMER_ID`, `CPC_GOOGLE_ADS_CUSTOMER_ID` | none | Each brand's Google Ads account (10 digits, dashes allowed). A brand without one shows Meta only |
| `GOOGLE_ADS_DEVELOPER_TOKEN` | none | Optional: Google answered this login without one (27 Nov 2026). Set it if Google starts asking |
| `GOOGLE_ADS_LOGIN_CUSTOMER_ID` | none | Optional: a manager account to read the brand accounts through (when the login reaches them only via a manager) |

**Ads back-fill.** The hourly sync never reaches further back than an account's first copy. To add older days, run
from the `Flowmerce` folder `.venv\Scripts\python.exe scripts\ads_backfill.py --since 2025-12-01` (dry run: reads Meta
and Google, prints rows and spend, writes nothing), then the same with `--write`. It is read-only toward Meta and
Google, takes about 5 minutes, and uses each account's sync lock (an account busy with a sync is skipped: run it
again). Running it twice gives the same rows. **Undo:** in Supabase delete the account's rows dated before its old
first day from `flowmerce.ads_daily` (its store and platform; Meta and Google both keep their daily totals there)
and, for Google, from `flowmerce.ads_google_item_daily`, then set
`flowmerce.ads_account.first_day` back to that day (`2026-06-01` for the 8 Dec 2026 run).

Ads uses Shipping's `SUPABASE_URL` / `SUPABASE_SERVICE_ROLE_KEY`. Before the page can show anything:
1. run `db/central/115_ads.sql` in Supabase (SQL Editor), then `117_ads_google.sql` for Google;
2. add `ads` under Project Settings -> Data API -> Exposed schemas (next to `ops` and `cro`);
3. restart Flowmerce. A minute later the job reads both Meta accounts; the first read loads 90 days and takes about
   5 to 10 minutes per account. Until it finishes, the page says so.
Store sales come from CRO's order copy (`cro.orders`, files 112-113), so CRO's sync must be running too.

### Creative Strategist

Reads the Ads module's own synced figures (schema `ads`: `accounts`, `ads`, `daily`), so it needs no Meta or Google
credential of its own, only Supabase access.

| Variable | Default | What it does |
|---|---|---|
| `CREATIVE_DEMO` | on while neither brand's Meta account is configured | Sample insights and concepts instead of the Ads module's real figures. `DEMO_MODE=true` forces it on and `false` cannot defeat that |
| `CREATIVE_INSIGHT_DAYS` | `28` | How many complete days one round of insights reads by default, before the page's own date picker overrides it (7-180) |
| `CREATIVE_CREATORS` | (off) | `on` shows Creative Strategist > My creatives (owner, 14 Dec 2026): video editors and graphic designers see the ads they made (hook rate, average watch, a still-watching graph, click and conversion rate, first and last day shown, a link to the ad) beside the team's usual, with **no money** anywhere. Also adds Made by to Ad tags (one maker per ad, picked from Settings → Team). Needs `new-database-sql/creative_makers.sql` (the Made by table) and `access_creators_section.sql` (the "Creative · My creatives" access section) run first. Off: the page leaves the sidebar, its addresses answer 404 and Settings → Team does not list the section. Undo: remove it and restart; the rollback SQL files remove the table and the section. A role saved in Settings → Team while it is off loses its My creatives level: give it again after switching back on. |
| `CREATIVE_TAG_DETAILS` | (off) | `on` turns on step 2 of the Creative redesign (owner, 22 Dec 2026): copies of an ad share their tags, ads get a product type, an offer and an audience, the season is the day the ad was made, ads tagged "other" are no finding, and Ad tags opens with Fix first. Needs `new-database-sql/creative_tag_details.sql` run first; without it, saving tags says the file is missing. Undo: remove it and restart; saved tags stay. `creative_tag_details_rollback.sql` removes the two columns and what was saved in them. |
| `CREATIVE_REVIEWS`, `RIDHI_JUDGEME_TOKEN`, `CPC_JUDGEME_TOKEN` | (off) | `on` shows Creative Strategist > Customer words (owner, 22 Dec 2026; `docs/plans/creative-material.md`, part C): the stores' reviews from Judge.me, without names, and Claude's themes by product type, also on To make briefs. Run `new-database-sql/creative_reviews.sql` first and add each store's private Judge.me key. Reading is free; one sorting costs at most $1 inside the shared Claude limit |
| `CREATIVE_IN_DOLLARS` | (off) | `on` shows Creative Strategist in US dollars (owner, 11 Dec 2026): Ridhi's rupee ad figures are turned into dollars at the rupee rate on Ads > Rules, and the briefs drop their "(₹…)" brackets. The stored minimum spend stays in rupees. With no rate set, the page keeps rupees and the log says why. Undo: remove it and restart. |

Claude writes the creative packs and the trend recommendations through the SEO module's existing connection: the same
`ANTHROPIC_API_KEY`, the same model and the same daily limit (`seo/services/ai_budget.py`), recorded under the kinds
`creative_pack` (about $0.60 a call), `creative_variations` (about $0.20) and `creative_recommendations` (about $0.30;
a live test on 2026-11-26 cost $0.054). No new key and no new package. A request that does not fit in what is left of
today's limit is refused before anything is sent. Nothing runs by itself: opening the Creative page never spends, and
a new pack or recommendations round is only written when asked.

Creative uses Shipping's `SUPABASE_URL` / `SUPABASE_SERVICE_ROLE_KEY`. Supabase must expose the `ads` and `creative`
schemas (Data API -> Exposed schemas), and `db/central/115_ads.sql` and `116_creative.sql` must have been run; both
have been run in Supabase as of 2026-11-26, so the Creative page reads real figures once `CREATIVE_DEMO` allows it.
Hook-level comparison still answers "not enough data": the Ads sync does not yet store an ad's own headline or
primary text, which is what grouping by hook needs.

### Instagram (post calendar)

The post calendar and the work behind each post (owner, 17 Dec 2026; `docs/plans/instagram-calendar.md`). No outside
service, no Claude spend, no background job: it reads and writes its own six `flowmerce.ig_*` tables through Shipping's
`SUPABASE_URL` / `SUPABASE_SERVICE_ROLE_KEY`, and reads the Team list for step owners.

| Variable | Default | What it does |
|---|---|---|
| `INSTAGRAM_CALENDAR` | (off) | `on` shows Instagram in the sidebar (Today, Calendar, Ideas, Scripting, Shoot & edit, Verification, Lists) and answers its `/api/instagram/*` routes. Needs `new-database-sql/instagram_calendar.sql` (the tables and the 22 starting ideas) and `access_instagram_section.sql` (the "Instagram" access section) run first. Off: the module leaves the sidebar, its addresses answer 404 and Settings → Team does not list the section. Undo: remove it and restart; stored posts stay (rollback: `instagram_calendar_rollback.sql`, `access_instagram_section_rollback.sql`). A role saved in Settings → Team while it is off loses its Instagram level: give it again after switching back on. |
| `INSTAGRAM_SALES` | (off) | `on` (with `INSTAGRAM_CALENDAR` on) adds Instagram > Sales to the sidebar, the Tracked links card to Lists and "Copy tracked link" to each post, and answers `/api/instagram/sales` and `/api/instagram/sales/pages` (owner, 18 Dec 2026; `docs/plans/instagram-sales-and-creator-finder.md`, phase A). Needs `new-database-sql/instagram_sales.sql` run first; until then the page says which file to run. Reads stored orders through two views and, with `INSTAGRAM_CREATOR_WORK` on, the stored code sales; no outside service, no background job. Off: the page leaves the sidebar and its addresses answer 404. Undo: remove it and restart; `instagram_sales_rollback.sql` drops only the views. |
| (no switch) Instagram post extras | — | Props, pinned comment, story frames, month counts and "Print brief" (18 Dec 2026; `docs/plans/instagram-calendar-sheet-gaps.md`) need `new-database-sql/instagram_post_extras.sql` run first, locally and on the Droplet: opening a post and the work lists read the new columns. Then `scripts/move_calendar_notes.py` (rehearsal; `--write` at the owner's yes) moves the imported posts' lines out of Notes. |
| `INSTAGRAM_NEW_LOOK` | (off) | `on` (with `INSTAGRAM_CALENDAR` on) shows the Flowmerce look for Instagram (owner, 21 Dec 2026; `docs/plans/instagram-look.md`, phases A to D): Today's plan card and figures, and format icons, step dots and person chips on the work rows; on the Calendar (with `INSTAGRAM_STAGE_PANEL` on), step dots on cards, the Filters button, folded past weeks and the Feed view; on the full post, the phone-shaped preview; on Creators, the creator ring, followers bar and engagement dots; on Collaborations, the results tiles and rates; on Sales, the "Sales from our own links" card (`/api/instagram/sales/links`, read when opened; its view `new-database-sql/instagram_sales_links.sql` was run on the ERP database on 21 Dec 2026). The work lists then also read each post's steps, and the creators list counts each creator's gifted rounds. No SQL, no new request. Off: the pages look as before. Undo: remove it and restart. |
| `INSTAGRAM_CONTENT_PAGE` | (off) | `on` (with `INSTAGRAM_CALENDAR` on) shows Instagram > Content (owner, 21 Dec 2026; `docs/plans/instagram-content-board.md`): one board with Ideas, Script, Shoot & edit and Verification side by side, opened with one request (`/api/instagram/content`), each column paged on its own; the four old sidebar items leave and their addresses open Content at that column. No SQL, nothing stored. Off: the four pages as before (the route answers 404). Undo: remove it and restart. |
| `INSTAGRAM_GIFT_ORDERS` | (off) | `on` (with `INSTAGRAM_CREATOR_WORK` on) adds Instagram > Gift orders and a "Send a gift" button on each open round, TEST ONLY (owner, 21 Dec 2026; `docs/plans/instagram-gift-orders.md`), and answers `/api/instagram/gift-orders*`. Needs `new-database-sql/instagram_gift_orders.sql` (run on the ERP database 21 Dec 2026; run it on any other database first); until then the page says which file to run. No Amazon call, no outside service, no background job: an order is checked, its address and note are dropped, and it is stored as a test in `flowmerce.ig_gift_order`. Off: the page and button leave and the routes answer 404; stored test orders stay. Undo: remove it and restart; `instagram_gift_orders_rollback.sql` drops the table and view (after a backup and a count). |
| `INSTAGRAM_GIFT_AMAZON` | (off) | `on` (with `INSTAGRAM_GIFT_ORDERS` on) also shows Shipping > Shipments > Gift items and finds gifts in Shipping's order search (part 3), and lets Gift orders ask Amazon for stock now, today's listed prices and the fee and arrival per speed (owner, 22 Dec 2026; `docs/plans/instagram-gift-go-live.md`, part 1). Places nothing. Needs `new-database-sql/instagram_gift_go_live.sql` (run 22 Dec 2026) and the store's `AMAZON_*` keys; without the keys the stored stock is shown and Compare speeds says why. Adds one read when the form opens and one small job every 5 minutes where the jobs run. Keep it on once a real gift was sent: the list reads those gifts' states with it. Undo: remove it and restart. |
| `INSTAGRAM_GIFT_SEND` | (off) | `on` (with `INSTAGRAM_GIFT_AMAZON` on) turns the test form into REAL gifts: Amazon packs, ships and charges. Needs `GIFT_ADDRESS_KEY`; without it a send is refused before anything is saved. Undo: remove it and restart; gifts already with Amazon stay listed and can still be cancelled while Amazon allows it. |
| `INSTAGRAM_GIFT_RESULTS` | (off) | `on` (with `INSTAGRAM_GIFT_AMAZON` on) shows what gifts cost and brought in: totals, Amazon links, the weekly Attribution report, results by creator. Run `new-database-sql/instagram_gift_results.sql` first. |
| `INSTAGRAM_GIFT_ADDRESS_LINK` | (off) | `on` (with `INSTAGRAM_GIFT_ORDERS` on) adds Copy address link to each open gift round, and opens the page `/gift-address` and its two calls **without signing in** (owner, 22 Dec 2026; ADR 0016). Needs `GIFT_ADDRESS_KEY`. Run `new-database-sql/instagram_gift_address.sql` first. The API and the frontend server both read it. Off, every link stops working at once; addresses already received are still deleted on time |
| `GIFT_ADDRESS_KEY` | (empty) | Encrypts a creator's address and packing-slip note while their gift is being sent (`instagram/gift_hold.py`, with the `cryptography` package, added to the `[seo]` extras for this). Made on the server, kept only in its `.env`. Changing it makes addresses still held unreadable, so settle or cancel open gifts first. |
| `INSTAGRAM_CONTENT_ENGINE` | (off) | `on` (with `INSTAGRAM_CALENDAR`, `INSTAGRAM_CONTENT_PAGE` and `INSTAGRAM_STAGE_PANEL` on) adds This week's ideas to Instagram > Content (owner, 22 Dec 2026; `docs/plans/instagram-content-engine.md`, part A): every Monday from 8:00 India time the copy of Flowmerce that runs the jobs studies US trends with Claude's web search and writes up to 8 ideas a store; a person approves, changes or passes. Run `new-database-sql/instagram_content_engine.sql` first. Needs `ANTHROPIC_API_KEY` and both brand guides (`seo/knowledge/`, not in the repo) on that computer: without them nothing is written or spent. Up to about $3 a read, $10 a week, blogs first. Part B (22 Dec 2026): approving also writes the post's script and shot plan, about $0.22 each; run `new-database-sql/instagram_script.sql` first (without it the post says so and works as before). Part C (22 Dec 2026): saving a post's final cut closes the steps before it and writes the final pack, about $0.10 each; run `new-database-sql/instagram_final_pack.sql` first (without it the post says so). Month's focus and balanced days (22 Dec 2026): ideas are written for the open days of each store's weekly series, Write ideas again costs about $0.40; run `new-database-sql/instagram_month_plan.sql` first (without it the ideas come without a focus and the page says so). Off: Content and posts are as before |
| `INSTAGRAM_GEMINI_SCRIPT` | (off) | `on` (with `INSTAGRAM_CALENDAR` and `INSTAGRAM_STAGE_PANEL` on) lets Google Gemini write a post's script and camera angles as text in its boxes (owner, 24 Dec 2026; `docs/plans/instagram-gemini-script.md`). Needs `GEMINI_API_KEY` and the brand guides on this server. At most $0.18 a question, two a press, $10 a week. Undo: remove it and restart; the words stay. |
| `INSTAGRAM_EDIT_BRIEF` | (off) | `on` (with `INSTAGRAM_CALENDAR`, `INSTAGRAM_CONTENT_PAGE` and `INSTAGRAM_STAGE_PANEL` on) adds the Edit brief box to a Reel (owner, 22 Dec 2026; `docs/plans/instagram-edit-brief.md`). Run `new-database-sql/instagram_edit_brief.sql` first. Needs `GEMINI_API_KEY`, `ANTHROPIC_API_KEY` and the Dropbox keys; sends the confirmed clips, with their sound, to Google. Undo: `off` and restart; a brief being written stops at its next step |
| `INSTAGRAM_STAGE_PANEL` | (off) | `on` (with `INSTAGRAM_CALENDAR` on) opens a post on its current stage, with "Open full post" for every field, and shows stage cards on the calendar (owner, 18 Dec 2026; `docs/plans/instagram-post-panel.md`, phases A and B; screen only). Phase C, on the server: a new Story (New post and Fill month) starts with Script Skipped, and Send back needs a note. No SQL, no new request. Off: the old panel, chips and rules. Undo: remove it and restart; Stories made while on keep Script Skipped (the team can set it back to To do). |
| `INSTAGRAM_CREATOR_WORK` | (off) | `on` (with `INSTAGRAM_CALENDAR` on) adds Creators and Collaborations to the Instagram sidebar, the creator lists to Lists and a Creators card to Today, and answers `/api/instagram/creator-work/*` (owner, 17 Dec 2026; `docs/plans/instagram-creators.md`). Needs `new-database-sql/instagram_creator_work.sql` run first; until then the pages say which file to run. Reads the Sync job's stored discount-code sales (`sq_discount_sales_daily`) for results; no outside service, no Claude, no background job. Off: the pages leave the sidebar and their addresses answer 404. Undo: remove it and restart; stored creators stay (rollback: `instagram_creator_work_rollback.sql`, after a backup and a count). |

### Shipping: FedEx tracking (FedEx Track API)

Flowmerce asks FedEx itself about every open FedEx parcel on the Shipping board (`shipping/fedex.py`), so the board
knows whether FedEx has received each parcel (the acknowledgement), its real scans and FedEx's own delivery time.
Without the two keys the Shipping page works as before, on Shopify's information only.

| Variable | Default | What it does |
|---|---|---|
| `FEDEX_API_KEY` | (none) | The API key of a FedEx Developer project (developer.fedex.com) with the **Track API** turned on. Production keys: sandbox keys only return FedEx's sample parcels |
| `FEDEX_SECRET_KEY` | (none) | That project's secret key |
| `FEDEX_CHECK_MINUTES` | `60` | How often the open FedEx parcels are checked; `0` turns the background check off ("Check FedEx now" still works). **Never on the new database**: the database team fills carrier tracking there |
| `FEDEX_API_URL` | `https://apis.fedex.com` | `https://apis-sandbox.fedex.com` for FedEx's test data; any other address is ignored, so the keys only ever go to FedEx |
| `FEDEX_TIMEOUT_SECONDS` | `20` | How long one FedEx request may take |
| `SHIPPING_MCF_ONE_TRACKING` | (off) | `on` shows a box Amazon (MCF) handed to a delivery partner as one parcel with the partner's tracking number (owner, 12 Dec 2026), instead of two parcels (Amazon's number and the partner's). Amazon's number stays on the parcel as a reference. Switch it on locally first, then on the Droplet; to undo, remove it |
| `SHIPPING_ORDER_JOURNEY` | (off) | `on` turns on the Shipping order desk (owner, 12 Dec 2026): In production orders open the shipped orders' panel with the team's Cancelled / Refunded / Moved / On hold buttons, stage filters and a "Received, not started" figure; Shipments gets a Delivered section (last 60 days); the Overview gets an order search that opens any order's whole journey. Off: every page is as before. The actions are saved in the app's own database (`shipping_order_marks.production_*`), never in Shopify. Switch it on locally first, then on the Droplet; to undo, remove it |
| `NEXT_PUBLIC_BASE_PATH` | (empty) | The sub-path the frontend is served under. Read when the frontend is **built**: leave empty on this computer; the Droplet image is built with `--build-arg NEXT_PUBLIC_BASE_PATH=/flowmerce`. Not a line for `Flowmerce/.env` |
| `SHIPPING_MCF_PAGE` | (on) | Shows Shipping > Send to Amazon: open Shopify orders Amazon's stock can ship, Amazon's MCF prices and the tracking of every MCF order (18 Dec 2026; on by default, owner). New database only. `off`: the page leaves the sidebar and reads nothing |
| `SHIPPING_MCF_SEND` | (on) | Lets an administrator (permission `shipping:mcf_send`) send an order to Amazon MCF from that page, after typing the order number (on by default, owner, 18 Dec 2026). **Each send is a real Amazon order with Amazon's fee.** `off`: prices and tracking only |
| `SHIPPING_PRODUCTION_PAGE` | (off) | `on` shows Shipping > In production (orders not dispatched yet, by days waiting; owner, 7 Dec 2026). Off: the page says it is switched off and reads nothing. Switch it on locally first, then on Render; to undo, remove it |

FedEx's answers are saved in Supabase, so `db/central/118_fedex_tracking.sql` must have been run (Shipping's
`SUPABASE_URL` / `SUPABASE_SERVICE_ROLE_KEY`). The check runs in the shipping refresher's process; on the hosted app
the same two keys go into the Render environment settings. No new package: it uses `httpx`.

## Configuration

| Variable | Default | Allowed values |
|---|---|---|
| `FLOWMERCE_ENV` | `development` | development, test, production |
| `FLOWMERCE_LOG_LEVEL` | `INFO` | DEBUG, INFO, WARNING, ERROR, CRITICAL |

Settings are read from the process environment. The code does not load `.env` itself; export the variables in your shell (or add a loader via an approved ADR).

## Run

```powershell
python -m flowmerce version
python -m flowmerce health
```

## Test and check

```powershell
pytest
ruff check .
ruff format --check .
mypy
```

The same checks run automatically on GitHub (see [CI/CD](../operations/ci-cd.md), which also lists the frontend commands and the local smoke test, `python scripts/ci_smoke.py`). CI runs `ruff check .` but not `ruff format --check .`, because the migrated SEO code is not formatted yet.

## Running Flowmerce locally

```powershell
python scripts\run_flowmerce.py             # API on 127.0.0.1:8787 + web interface on 127.0.0.1:3000, opens the browser
python scripts\run_flowmerce.py --dev       # frontend in Next.js development mode
python scripts\run_flowmerce.py --no-browser
```

`scripts\run_seo.py` and `scripts\run_seo.bat` still work and forward to the same launcher. The launcher creates `.venv` if needed, installs `".[seo]"`, runs `npm install` in `frontend\` when `node_modules` is missing, builds the web interface when it is missing or older than its sources, starts both services, opens `http://127.0.0.1:3000` and stops both on Ctrl+C. It needs **Python 3.14** and **Node.js with npm** (Next.js 15 needs Node 18.18+; the project was last built with v26.13.0); it prints a clear message if Node.js/npm is missing, a package install or build fails, or port 8787 or 3000 is already in use.

Credentials and options are in `.env` (see the SEO section of `.env.example`). The module reads `.env` from the repository root and keeps its SQLite database in `data/` (`data/blog-ops.sqlite`).

**Two services.** The **API** is the Python FastAPI app (`flowmerce.modules.seo.main:app`); it returns JSON only and serves no pages. The **web interface** is the Next.js app in `frontend\` (React, JavaScript/JSX only, App Router). `frontend\next.config.mjs` forwards `/api/*` to `http://127.0.0.1:8787` (override at build time with `FLOWMERCE_API_ORIGIN`). The frontend holds no credentials.

**Local operator mode (no sign-in).** The dashboard opens without credentials. The web interface listens on `127.0.0.1` only, and the API answers only connections from this computer (loopback addresses); any other address gets HTTP 403 for every API path, even if the API's `HOST` is changed. Run it on `127.0.0.1` (the default) and do not expose it to a network or put a proxy or tunnel in front of it. The single exception is `POST /api/hooks/workflow`, the external workflow webhook, which has its own `X-Workflow-Secret` check and is reachable from other computers if the API is reachable. Local requests act as the first active administrator record, which the server creates at startup if none exists (no password is generated, shown or saved; `ADMIN_PASSWORD` is ignored). The old `/api/auth/login` and `/api/auth/password` endpoints answer 410. An existing `data/initial-admin.txt` is not deleted and is no longer used. Scripts that call the API from this computer still need the `X-Requested-With: blog-ops` header for mutating requests. See [ADR 0005](../decisions/0005-local-operator-mode.md).

**AI pictures for blog featured images (optional).** Set `GEMINI_API_KEY` (a key from Google AI Studio with billing on; Nano Banana Pro, about $0.13 a picture) or `OPENAI_API_KEY` (from the OpenAI API platform; the organization may need verifying). A ChatGPT Plus or Gemini app subscription does not include an API key. With both set, `IMAGE_PROVIDER=gemini` or `openai` picks one; `IMAGE_MODEL` overrides the model. Flowmerce then makes, checks and attaches each new draft's picture by itself (SEO & Blog, Automatic pictures: switches and daily/monthly limits). Pictures are stored in the store's Shopify Files, which needs the Shopify scope `write_files`.

**AI jobs (Flowmerce <-> Claude).** Choose how jobs are executed with `AI_EXECUTION_MODE` in `.env` (see `.env.example`). `anthropic_api`: set `ANTHROPIC_API_KEY` (an API key from the Anthropic Console; a Claude.ai subscription does not include one) and Claude is called from this server. `external_worker`: **all three** of `AI_WORKER_URL` (https), `AI_WORKER_TOKEN` and `WORKFLOW_WEBHOOK_SECRET` are required (without the secret Flowmerce cannot authenticate the worker's callbacks, so no job can be created and waiting jobs are not sent). The worker must implement the contract in [ADR 0009](../decisions/0009-ai-job-bridge.md) and you must put the **same** webhook secret into the worker's own environment yourself, through a secure channel: Flowmerce never sends it. `AI_CALLBACK_URL` (the public HTTPS URL of the webhook) is sent to the worker as `callback_url`; leave it empty only if the worker already knows where to call back. Topic research and content generation on the Automation page, and the topic page's "Draft with Claude" button, now queue background AI jobs in either mode ("Queue AI job"); the request returns at once and the job's progress is shown under **AI jobs**. Until the chosen method is configured, **Automation → AI jobs** says "API not configured" or "Worker not configured" and no job can be created. Run one Flowmerce process per database file. For a worker on another machine the webhook must be reached through a secured HTTPS gateway that forwards only `POST /api/hooks/workflow`, with rate limiting and monitoring; do not expose the dev server or the whole app. Nothing in this feature publishes: results become proposed topics or draft articles.

**Claude daily limit and brand knowledge.** `CLAUDE_MONTHLY_BUDGET_USD` (default 90, and never more than the $90 ceiling) is the starting monthly budget; a warning shows on the SEO & Blog pages once 80% of the day or the month is used; admins change it on **SEO & Blog → Content calendar**, and the saved value wins. Each day may spend at most budget / days in the month (estimated from list prices; calls made by an external worker are not counted). The day follows `CLAUDE_BUDGET_UTC_OFFSET_MINUTES` (default 330, India). What Claude knows about each brand is the files in `src/flowmerce/modules/seo/knowledge/<brand>/`; edit them and restart Flowmerce.

**AI jobs: manual test** (no real Claude or worker needed). 1) In `.env` set `AI_EXECUTION_MODE=external_worker`, `AI_WORKER_URL=http://127.0.0.1:9100`, `AI_WORKER_TOKEN=test-token`, `WORKFLOW_WEBHOOK_SECRET=test-secret`, then start Flowmerce. 2) Start a stand-in worker that answers `{"status":"accepted"}` on `POST /v1/jobs` at that address (for example a few lines of Python with `http.server`). 3) In Automation → AI jobs click **New AI job** (topic research): the job appears as Pending, then Queued after the stand-in accepts it. 4) Act as the worker with curl, using the job id shown in the list (the same pattern works for each step):

```bash
curl -X POST http://127.0.0.1:8787/api/hooks/workflow -H "X-Workflow-Secret: test-secret" -H "Content-Type: application/json" -d '{"event_id":"manual-0001","job_id":"<JOB ID>","event_type":"started","sequence":1}'
curl -X POST http://127.0.0.1:8787/api/hooks/workflow -H "X-Workflow-Secret: test-secret" -H "Content-Type: application/json" -d '{"event_id":"manual-0002","job_id":"<JOB ID>","event_type":"progress","sequence":2,"progress":45,"message":"Researching"}'
curl -X POST http://127.0.0.1:8787/api/hooks/workflow -H "X-Workflow-Secret: test-secret" -H "Content-Type: application/json" -d '{"event_id":"manual-0003","job_id":"<JOB ID>","event_type":"succeeded","sequence":3,"result":{"topics":[{"title":"Test topic","primary_keyword":"test keyword","secondary_keywords":[],"intent":"informational","rationale":"manual test"}]}}'
```

The job moves Running (45%) then Succeeded, and the topic appears under Topics as proposed. For a failure send `{"event_id":"manual-0004","job_id":"<JOB ID>","event_type":"failed","sequence":3,"error":"test failure"}` instead of the success, then use **Retry**. Re-sending an `event_id` is ignored; sending a lower `sequence` is refused with 409. Remove the test topic afterwards.

**Checking and repairing stored data** (run from the repository root with the project's Python, `.venv\Scripts\python.exe`):

```powershell
python -m flowmerce.modules.seo.maintenance db-report          # read-only summary: integration status, articles, stored GSC/GA4 coverage
python -m flowmerce.modules.seo.maintenance backup             # verified copy of data/blog-ops.sqlite into backups/
python -m flowmerce.modules.seo.maintenance resync-preview --source gsc --brand ridhi --from 2025-08-01 --to 2026-11-10
python -m flowmerce.modules.seo.maintenance resync-apply   --source gsc --brand ridhi --from 2025-08-01 --to 2026-11-10 --confirm
```

`db-report` opens the database read-only and changes nothing. `resync-preview` reads from Google and shows how many stored days would be added or changed; it writes nothing. `resync-apply` first makes a verified backup, then replaces only the live-API rows of the range (demo and imported rows are never touched) and writes an audit line. Run `resync-apply` only after the preview has been reviewed and approved. Routine syncs re-read only the last 10 days (Search Console) or 7 days (GA4); when the computer was off longer, the Integrations page and `db-report` show the gap and these commands fill it.

**Moving from the original blog-ops folder** (done 2026-10-29; the folder no longer exists): `.env`, `data/` and `backups/` now live in the repository root. Both are git-ignored; keep your own copy of `.env` and back up `data/` and `backups/`.

**Building the UI** (needs Node.js; `frontend\.next` and `frontend\node_modules` are git-ignored, so a fresh clone must install and build): from `frontend\` run `npm ci` (installs exactly what `package-lock.json` specifies) and `npm run build` (the Next.js build). There is no TypeScript type check: the frontend is JavaScript/JSX only. There is no frontend lint or test suite yet; `python scripts\ci_smoke.py --web` starts the built frontend and checks its routes.

**Changing the UI**: start the API (`python scripts\run_flowmerce.py --dev` does both), edit files in `frontend\src\`, and the page reloads. Routes are folders under `frontend\src\app\`; page implementations are in `frontend\src\views\`. The original `README` is archived at `docs/architecture/legacy-blog-ops-README.md`.

## The new database: who fills the data

With `SHIPPING_SCHEMA=flowmerce` (the new ERP TEST database), Flowmerce runs none of its own copy jobs **unless
`NEW_DB_FLOWMERCE_FILLS` lists the stream**. On 30 Nov 2026 the owner decided the database team fills every source
there; on 1 Dec Flowmerce took ownership of schema `flowmerce` and takes streams over one at a time (the Ads copy
first). Whatever `SCHEDULER`, `AMAZON_MCF_SYNC`, `ADS_SYNC_MINUTES` or `FEDEX_CHECK_MINUTES` say:

| Flowmerce job | On the new database |
|---|---|
| Ads copy (Meta and Google) | Runs as on the old database when `NEW_DB_FLOWMERCE_FILLS` lists `ads` (set from 1 Dec 2026); otherwise does not start, and a round or `POST /api/ads/sync` answers `state: "off"` |
| Amazon MCF sheet copy | Does not start; "Sync MCF sheet now" answers `state: "off"`; the Shipping page says the database team fills it |
| FedEx check | Does not start; "Check FedEx now" answers `state: "off"`; the Shipping page says the database team fills it |
| Shopify read and merge | Never ran there: the shared sync fills the orders; the board only reloads |
| CRO alarms | Still run: they read and write only Flowmerce's own alerts |
| Shopify orders copy (`modules/sync/orders.py`) | Runs only when `NEW_DB_FLOWMERCE_FILLS` lists `shopify.orders` (built 14 Dec 2026; on on the Droplet since 14 Dec 07:16 UTC). Plan: `docs/plans/sync-backend-move.md` |
| Shopify catalog, stock, refunds and returns copy (`modules/sync/catalog.py`) | Runs only when `NEW_DB_FLOWMERCE_FILLS` lists `shopify.catalog` and/or `shopify.refunds` (built 14 Dec 2026, not yet switched on anywhere). Firebase stopped filling these tables at about 05:49 UTC on 14 Dec |
| Shopify reports copy (`modules/sync/analytics.py`) | Runs only when `NEW_DB_FLOWMERCE_FILLS` lists `shopify.analytics` and the store's sync-app keys (`FLOWMERCE_*_CLIENT_ID` / `_SECRET`) are set (built 15 Dec 2026, not switched on). Fills the 10 `sq_*` tables from Shopify's own reports; Firebase left them complete up to 10 Dec 2026 |
| Shopify instant messages (`modules/sync/webhooks.py`, `webhook_setup.py`, `api.py`) | `POST /api/hooks/shopify` answers only when `NEW_DB_FLOWMERCE_FILLS` lists `shopify.webhooks` (built 15 Dec 2026, not switched on); it checks Shopify's signature, keeps ids only (no customer details) and saves the order again in the background. The webhook job also needs `SYNC_WEBHOOK_URL` and is the one sync job that changes Shopify (the stores' webhook addresses) |
| Amazon MCF orders and FBA stock copy (`modules/sync/amazon.py`) | Runs only when `NEW_DB_FLOWMERCE_FILLS` lists `amazon.mcf` and/or `amazon.fba` and the store's `AMAZON_*` keys are set (built 14 Dec 2026, not yet switched on anywhere). Firebase stopped filling these tables at about 05:49 UTC on 14 Dec |

The old database (`SHIPPING_SCHEMA=ops`) keeps every job as before. What the database team fills, and how often:
the "Flowmerce Data Request" page (link in `MIGRATION_PLAN.md`).
