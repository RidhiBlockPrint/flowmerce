# Competitors view (CRO > Competitors, Creative Strategist > Competitor ads)

Status (10 Dec 2026): **Phase 1 built locally with the playbook changes, uncommitted, both switches off.** The owner
said "Yes, build it" on 10 Dec 2026. `new-database-sql/competitors.sql` was run on the new database on 10 Dec 2026 at the owner's request (report: 90 brands, 0 speed rows, 0 ads, private bucket, one hook-type check); read back through the app's own code the same day. Phase 2 (paid traffic
estimates) is dropped: the owner wants no paid system (16 Dec 2026). Phase 1 is live on the Droplet with
`CRO_COMPETITORS` and `CREATIVE_COMPETITOR_ADS` on (checked 16 Dec 2026).

## Built (10 Dec 2026)
- **Database** (`new-database-sql/competitors.sql`, undo `competitors_rollback.sql`): `flowmerce.competitor` (seeded
  with the playbook's 90 brands; block print group marked direct, the rest inspiration; none ticked "compare speed"),
  `competitor_speed_weekly`, `competitor_speed_check`, `creative_competitor_ad`, the private bucket `competitor-ads`
  (2 MB, JPEG/PNG/WebP) and the three new hook types on `creative_ad_tag`. **Run it before the code goes live**: the
  hook list in `creative/taxonomy.py` (and so Claude's ad tagger) already offers the three new hook types, with no
  switch in front of them.
- **Our stores' addresses**: both stores serve on the plain address (`https://ridhiblockprint.com`,
  `https://cottonprintclub.com`; `www.` answers 301 to it, checked 10 Dec 2026), so that is the address Google reports
  on and the one the speed read asks for. Not yet confirmed with a real CrUX call (no key yet).
- **The screenshot upload** reads at most 2 MB and stops there, and talks to Supabase off the server's main loop, so a
  slow upload never makes other pages wait. A retry refused as a duplicate means the first try stored it: saved.
- **Backend**: `cro/competitors.py` (the list), `cro/competitor_speed.py` (weekly CrUX read in the CRO job, the page's
  answer), `creative/competitor_ads.py` (the log and shares), `creative/screenshots.py` (private bucket, own retries;
  split out of the ad log so each file has one job), `seo/integrations/google.py` `crux_history`.
- **Routes**: `GET /api/cro/competitors?brand=`, `GET /api/cro/competitors/list`, `POST /api/cro/competitors`,
  `PATCH /api/cro/competitors/{id}`; `GET /api/creative/competitor-ads?brand=&page=`,
  `GET /api/creative/competitor-ads/competitors?brand=`, `POST /api/creative/competitor-ads?brand=`,
  `PATCH /api/creative/competitor-ads/{id}?brand=`, `POST /api/creative/competitor-ads/screenshot?brand=` (the body is
  the picture), `GET /api/creative/competitor-ads/screenshot/{folder}/{name}`. Each answers 404 `switched_off` while
  its switch is off; both saves leave an audit line.
- **Screens**: `components/croCompetitors.jsx`, `components/creativeCompetitorAds.jsx`, helpers in
  `lib/competitors.js`; made-up demo data in `demo/modules/competitors.js` (".invalid" addresses, invented brands).
- **Requests on open**: Competitors 1 (`/cro/competitors`), Competitor ads 1 (`/creative/competitor-ads`); the Edit
  list drawer and the Log an ad form load their lists only when opened.
- **Not built in Phase 1**: deleting a logged ad (add and change only); an uploaded screenshot whose ad is never saved
  stays in the bucket (no clean-up yet); revenue figures and active-ad counts.
- **Go-live order**: run the SQL in Supabase; set `GOOGLE_SPEED_API_KEY` on the Droplet (the free Google Cloud key Site health
  already uses; restrict it to both the PageSpeed Insights API and the Chrome UX Report API, never to one alone, or
  Site health's lab tests stop; already set locally, so switching `CRO_COMPETITORS` on there starts the weekly reads); switch `CRO_COMPETITORS` / `CREATIVE_COMPETITOR_ADS` on locally, then on the Droplet;
  the team ticks 3-5 brands per store in Edit list and adds their websites.


## Objective
In managers' meetings, show Ridhi and Cotton Print Club side by side with 3-5 named competitor brands: how fast each site is for real shoppers (free, Phase 1), what kind of ads competitors run beside our own ads (team-entered, Phase 1), and later, if the owner pays for it, estimated traffic (Phase 2).

## What exists today
- **Site health (CRO > Advanced > Site health)** reads page speed from **Shopify** (ShopifyQL `web_performance`), our two stores only: `modules/cro/site_health.py` (LIMITS and `rating()` hold Google's good/poor limits). Shopify cannot measure other companies' sites.
- **No Chrome UX Report (CrUX) reader exists.** `docs/02-connectors-and-apis.md` section 4.3 and `db/schema.sql` (`cro.speed_audit`) describe one, but no code fills it and that table was never created in the new database.
- **No Google API key** is set (only the service account for Search Console/GA4 and the Google Ads keys). CrUX needs a plain Google Cloud API key with the "Chrome UX Report API" enabled. Free.
- **Google calls with time limit + retries** already exist: `seo/integrations/google.py` (`_ask_with_retries`, `Hooks`, `GoogleApiError`), used by CRO drop points. CrUX will use it.
- **Creative's ad tags** live in `flowmerce.creative_ad_tag` (new-database-sql/creative_tags.sql): one row per ad, with hook type, hook line, visual style, print, colour, **category (product type)**. The word lists are in `modules/creative/taxonomy.py` (HOOK_TYPES, FORMATS, CATEGORIES ...). There is **no "offer" tag** for our ads; "offer_discount" is one of the hook types.
- **No file upload** anywhere in the app (no Supabase Storage use yet).
- Sidebar switches: a menu item with `switch: '<name>'` is hidden while `pages_off()` (`seo/api.py`) lists that name.
- Weekly job home: the CRO background job (`cro/scheduler.py`), which runs on the Droplet.

## Approach
### 1. Competitor list (one place, editable by the team)
- New table `flowmerce.competitor`: name, website (stored as its origin, `https://www.example.com`), competes with (Ridhi / CPC / both), active, note, who changed it and when. Our own two stores are not rows: their web addresses come from the existing store settings.
- Edited on the Competitors tab in a small "Edit list" drawer (loads only when opened). No delete: "Stop tracking" sets active = false, so stored history keeps its name. Every change keeps who and when.

### 2. Speed comparison (CrUX), weekly
- Reads Google's CrUX **History API** for each website (ours + competitors), phone and desktop: p75 LCP, INP, CLS per weekly period. First read brings ~25 weeks of history at once, so the page has a trend from day one. Later reads (weekly, after Google's Monday 04:00 UTC update) re-read and overwrite the recent weeks.
- Cost: 7 sites x 2 devices = 14 calls a week. Google's limit: 150 calls a minute, free.
- Fair comparison: every brand, ours included, is measured by the same CrUX figures, so the page explains why its Ridhi number can differ from Site health (Shopify measures all browsers, CrUX Chrome only).
- A site with too few Chrome visitors gets no CrUX figures. The row then says "Google publishes no speed for this site (too few Chrome visitors)" instead of a 0.
- Ratings reuse `site_health.rating()` (Google's limits), not a second copy.

### 3. Competitor ads log (Creative Strategist)
- New table `flowmerce.creative_competitor_ad`: competitor, which of our brands it is compared with, ad link (e.g. a Meta Ad Library link), screenshot, date seen, hook type, offer, format, product type, the hook line as written, note, who added it.
- Hook type, format and product type use **the same word lists as our own ad tags**, so a side-by-side strip can show "Our ads by hook / Competitors' ads by hook" (and by format and product type) as shares.
- Offer: a new short list (percent off, money off, free shipping, gift or bundle, buy-one-get-one, no offer, other). Our own ads have no offer tag today, so offer shows competitors only.
- Manual entry only. No scraping, no automatic Ad Library reads.

### Page layout (owner's screen rules)
- **CRO > Competitors** (sidebar item, hidden while switched off). Answer first: one line, e.g. "On phones, Ridhi loads in 2.1 s; 2 of 4 competitors are faster." Then a 12-column table: one row per brand, phone and desktop LCP / INP / CLS with good/needs work/poor colours; then a weekly trend of phone loading time. Top-bar brand: Ridhi shows Ridhi + its competitors, CPC likewise, All shows both. Checked at desktop and 390 px.
- **Creative > Competitor ads** (sidebar item, hidden while switched off; one brand at a time like the rest of Creative). Comparison strip first, then the log (15 rows, paged), "Add competitor ad" form with link, screenshot paste/upload and the tags.
- Requests on open: Competitors tab 1 (list + speed in one route); Competitor ads tab 1 (log + our tag shares in one route); the add form and the edit drawer load their lists only when opened.

### Switches (off by default)
- `CRO_COMPETITORS`: the Competitors tab and the weekly CrUX read.
- `CREATIVE_COMPETITOR_ADS`: the Competitor ads tab.
- `GOOGLE_SPEED_API_KEY`: the Google key; without it the read stays quiet and the tab says the key is missing.
Two switches so the speed comparison and the ad log can go live separately.

### Error strategy
- Loud to the user: saving a competitor or a competitor ad (message names the competitor and what to do next); a screenshot that is not a picture or too large.
- Quiet fallback: the weekly CrUX read (switched off, no key, Google refuses, quota) logs why and tries again next round; the page shows the last stored week and when it was read.
- Log only: each CrUX call's result per site.

### Database SQL for the owner to run (Supabase SQL Editor)
`new-database-sql/competitors.sql` (+ `competitors_rollback.sql`):
- `flowmerce.competitor`, `flowmerce.competitor_speed_weekly` (keyed by website, device, week end; ours and competitors in one table), `flowmerce.creative_competitor_ad`.
- A **private** storage bucket `competitor-ads` for screenshots (only the server can read or write it; the app shows pictures through its own API).
- Row-level security on, access for the server only, same as the other new tables. Safe to run twice. Changes no existing table.

### Costs
- Phase 1: **$0**. CrUX API is free (Google: "offered without charge"; 150 calls/minute). It uses the shared free Google Cloud key `GOOGLE_SPEED_API_KEY` that Site health already uses, restricted to both the PageSpeed Insights API and the Chrome UX Report API. Screenshots: shrunk in the browser to about 100-200 KB each before upload, so 500 screenshots are about 50-100 MB of Supabase storage (inside the plan's included storage; not checked against the plan's exact allowance). No Claude spend. Droplet: one small weekly read.

## Files to create or modify (each with its reason)
Create:
- `new-database-sql/competitors.sql`, `competitors_rollback.sql`: the three tables and the private screenshot bucket; the undo.
- `Flowmerce/src/flowmerce/modules/cro/competitors.py`: the competitor list (read, add, change, stop tracking) with its checks.
- `Flowmerce/src/flowmerce/modules/cro/competitor_speed.py`: the weekly CrUX read, turning Google's answer into weekly rows, and the stored figures for the page.
- `Flowmerce/src/flowmerce/modules/creative/competitor_ads.py`: the ad log (save, list), screenshot upload to the private bucket, our-vs-their tag shares.
- `Flowmerce/frontend/src/components/croCompetitors.jsx`: the Competitors tab (Cro.jsx is already 2,223 lines).
- `Flowmerce/frontend/src/components/creativeCompetitorAds.jsx`: the Competitor ads tab.
- `Flowmerce/frontend/src/lib/competitors.js`: plain helpers (answer line, ratings display, tag shares) that node tests can check.
- `Flowmerce/docs/plans/competitors.md`: this plan, kept in the repo.
- Tests: `Flowmerce/tests/unit/cro/test_competitors.py`, `test_competitor_speed.py`, `Flowmerce/tests/unit/creative/test_competitor_ads.py`, `Flowmerce/tests/unit/seo/test_google_crux.py` (or the existing Google test file if one covers `_ask_with_retries`), `Flowmerce/frontend/tests/competitors.test.mjs`.

Modify:
- `seo/integrations/google.py`: one CrUX call (`crux_history`) reusing the existing time limit and retries; API-key sign-in instead of the service account.
- `cro/config.py`: read `CRO_COMPETITORS` and `GOOGLE_SPEED_API_KEY` (one place).
- `cro/scheduler.py`: add the weekly speed read after the per-store reads.
- `cro/api.py`: routes for the Competitors tab and the list edits.
- `creative/config.py`: read `CREATIVE_COMPETITOR_ADS`.
- `creative/taxonomy.py`: the new OFFERS list (and in `as_dict`).
- `creative/api.py`: routes for the ad log and screenshots.
- `seo/api.py` (`pages_off`): hide the two sidebar items while their switches are off.
- `frontend/src/lib/routes.mjs`: two sidebar items with `switch`.
- `frontend/src/views/Cro.jsx`, `frontend/src/views/Creative.jsx`: one line each to show the new tab.
- `frontend/src/demo/modules/cro.js` and the Creative demo data file: made-up demo figures so `frontend-demo` shows the tabs.
- `frontend/tests/routes.test.mjs`: the two new items.
- Docs: `docs/FILE_REGISTRY.md`, `CHANGELOG.md`, `docs/development/roadmap.md`, `docs/development/setup.md` (key + switches), `docs/02-connectors-and-apis.md` section 4.3 (CrUX now real, lands in the new table, not `cro.speed_audit`), `docs/operations/hosting-digitalocean.md` (Droplet settings).
- `globals.css` only if existing classes cannot do the layout (will ask first if so).

Risk: routes.mjs, Creative.jsx, Cro.jsx and the docs already have other sessions' uncommitted changes (Ads buyer's plan). My edits would be small and additive; nothing in `modules/ads/buyer_*`, `adsPlan.jsx`, `adsTests.jsx` is touched. Commit scope to be agreed later.

## Cleanup opportunities (separate; not part of this work)
1. `db/schema.sql` `cro.speed_audit` and `cro.page_attribute_snapshot`: old design, never created in the new database, no code fills them.
2. `seo/integrations/google.py` has two call paths: the older `_post` (no retries) and `_ask_with_retries`; the older SEO reports could move to the retrying one.
3. `Cro.jsx` is 2,223 lines; Site health and other tabs could move to their own component files like Drop points did.
4. Five `.env` backup copies in `Flowmerce/` (`.env.bak-20261209-switch`, `.env.before-*`) hold secrets; owner to decide whether to keep them. I will not touch them.

## Phase 2 (paid): not going ahead
**Owner, 16 Dec 2026: "in the competitors phase 2 we dont want any paid system to be used."** No vendor below is
bought, trialled or connected. Phase 2 stays limited to free sources: the competitor list, Google's free speed data
(CrUX, needs only a free Google key), the team's manual ads log, and the Meta Ad Library where it covers the ad. The
table is kept only as a record of what was looked at.

Prices read on the vendors' own pages on 10 Dec 2026. "Not seen" = not shown on the page.

| Vendor | What we'd get for competitor traffic | Real monthly cost seen | Data feed / API | Free trial |
|---|---|---|---|---|
| Similarweb | Visits, sources, countries, top pages (its main product). Small-site coverage not stated. | **No prices shown** ("Talk to sales"). The $125-649 in the brief could not be confirmed. | API in Business/Enterprise plans or standalone; credit-based; price by quote. | "Start free trial" button; length and card not seen. |
| Semrush | Traffic & Market toolkit: traffic overview, channel mix, top pages, up to 100 competitors. | Traffic & Market **$289/mo billed annually** (monthly price not seen). Base SEO plans $139-549/mo monthly; whether T&M needs one not seen. | Traffic & Market API **$2,000/mo** billed annually. | 7 days; card requirement not seen. |
| SE Ranking | AI-estimated organic clicks, competitors' top pages and keywords. Visits by all sources and by country not seen. | Core **$129/mo** monthly ($103.20 billed annually); Growth $279/mo. | API add-on from $29/mo (monthly); standalone API from $179/mo, annual only. | 14 days, no card. |
| Ahrefs | Traffic Explorer add-on: "any competitor's traffic sources, not just organic", 10+ channels, countries. | Lite **$129/mo** + Traffic Explorer **$99/mo** = **$228/mo**. Traffic & Market reports $299/mo marked "Soon". | "API and MCP access" listed on Lite and up; price not shown separately. | No free trial seen (free plan and $29 Starter exist). |
| Attention Insight (AI attention maps) | Predicted heatmap of where eyes go on a page or screenshot; works from a live URL. A prediction model, not real visitors. | Basic **$31/mo** (40 credits), Pro $129/mo (200 credits, API), Hero $324/mo; ~20% less yearly. | API on Pro and Hero. | 14 days, no card. |

Notes:
- Every traffic figure from these tools is an **estimate** from panels and clickstream data, not the competitor's real analytics. Small home-textile sites may show no data or rough figures.
- Best test before paying: in a free trial, look up **ridhiblockprint.com and cottonprintclub.com first** and compare with our own GA4/Shopify visits. That shows how far off the estimate is for sites our size, before trusting it for competitors.
- Attention Insight's pricing page states no accuracy figure; any accuracy claim (e.g. vs eye-tracking) comes from the seller, not independent tests.
- Meta Ad Library API covers ads delivered in the EU/UK (plus political ads), so US-only competitor ads will not appear there; that is why Phase 1 is manual entry.

## Questions for the owner
1. **Which module?** ANSWERED 10 Dec 2026: CRO + Creative, i.e. CRO > "Competitors" (speed now, traffic later) and Creative Strategist > "Competitor ads".
2. **The competitor list:** 3-5 names, their websites, and whether each competes with Ridhi, Cotton Print Club or both.

Defaults the yes would also cover (say if you want them different): screenshots stored in a private Supabase bucket (alternative: a link only, no upload); the offer list above; two switches; the owner creates the free Google Cloud key.

## Addendum 10 Dec 2026: the owner's "Competitor creative playbook V2" (PDF, 9 pages)
The PDF lists **90 brands to follow in 5 groups**: D2C performance (20), home textile & bedding (20), home & lifestyle D2C (16), premium home retailers (18), direct block print & table linen (16). Most are creative inspiration, not competitors. It names no 3-5 for the speed comparison and no websites.

Proposed changes to the plan (wait for the owner's yes):
1. **Competitor list holds all 90**, each with: group (the 5 above), "direct competitor" or "inspiration", competes with (Ridhi / CPC / both), website (optional), Meta Ad Library search link (the PDF links each brand to a US Meta search), specialty line from the PDF. A one-off seed in the SQL file loads the 90 names, groups and specialty lines; the team adds websites in the edit drawer.
2. **Speed comparison only for brands ticked "compare speed"** (3-5 per our brand). Suggested start: the direct block print & table linen group; owner/team picks.
3. **Competitor ad log fields follow the playbook's handoff list**: reference ad link, screenshot, 3-second hook (type + words), angle, proof, offer, CTA, format, product type, landing page, date first seen running (so "running 30-90 days" ads can be filtered, as the playbook asks), note.
4. **Hook types**: three of the playbook's six directions have no word in our list: price & value, hosting / table setting, mix & match (reversible). Proposal: add them to the shared hook list so our ads and competitors' ads use the same words. This also changes our own ad tags: `creative/taxonomy.py` and an extra statement in the SQL file widening `creative_ad_tag`'s hook check; Claude's tagger then may use them.
5. **Not built**: the PDF's revenue figures and active-ad counts (third-party, mixed-scope; the PDF itself warns against ranking by them). If wanted later: a dated manual "active ads (source, date)" field, never treated as 0 when missing.

## Undo
1. Switch `CRO_COMPETITORS` and `CREATIVE_COMPETITOR_ADS` off (tabs vanish, weekly read stops) and restart.
2. Revert the listed files, at least `creative/taxonomy.py`'s three new hook types, and restart: no switch hides those
   hook types, and once the SQL undo has run the database refuses them, so Claude's tagger must stop offering them first.
3. Run `new-database-sql/competitors_rollback.sql`: it drops the four tables and turns our tags that use a new hook type
   into `other`. It does **not** remove the screenshots: empty and delete the `competitor-ads` bucket by hand in
   Supabase → Storage.
4. The old-schema copy of the tag table (`db/central/120_creative_tags.sql`) was not widened: the local and live apps
   have read the new database's `flowmerce` schema since 1 Dec 2026.
