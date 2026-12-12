# Flowmerce: connectors and APIs

Status: planning draft v0.1, 2026-10-28.

Each connector lives in `flowmerce/connectors/<provider>/` and does only five things: authenticate, call the API within its limits, paginate, store the raw response in `raw.*`, and expose typed methods to the modules. It contains no business logic.

**How to read the "Verified" column.** Shopify details were checked against shopify.dev on 2026-10-28. Web search was not available for this draft, so details for every other provider come from working knowledge and are marked **Verify**: check the current API version, quotas and endpoint names in that provider's docs before building the connector. API versions are never hard-coded; each connector reads its pinned version from config.

---

## 1. Connector map

| Provider | Category | Used by modules | Read / write | Sync mode | Verified |
|---|---|---|---|---|---|
| Shopify Admin GraphQL API | Commerce | all six | Read + limited write | Webhooks + polling + bulk operations | Yes |
| Shopify Web Pixel (custom pixel) | Analytics | cro, page, ads | Events in | Push to collector | Yes (concept) |
| Meta Marketing API | Ads | ads, creative | Read + approved write | Polling (async insight jobs) | Verify |
| Google Ads API | Ads | ads, creative, seo (optional) | Read + approved write | Polling (GAQL search stream) | Verify |
| Google Search Console API | SEO | seo, cro | Read | Daily polling | Verify |
| Google Analytics 4 Data API | Analytics | cro, seo, ads | Read | Daily polling | Verify |
| PageSpeed Insights + CrUX API | Performance | cro, page | Read | Daily polling (built 2026-12-10, off until switched on) | Verify |
| Microsoft Clarity Data Export | Behaviour | cro | Read | Daily polling | Verify |
| Amazon SP-API (Fulfillment Outbound, FBA Inventory, Notifications) | Fulfilment | ship | Read + approved write | Polling + notifications | Verify |
| AfterShip Tracking API **or** 17TRACK API | Tracking | ship | Read (register trackings) | Webhooks + polling fallback | Verify |
| Shiprocket API | India shipping | ship | Read | Webhooks + polling | Verify |
| Delhivery API | India shipping | ship | Read | Polling | Verify |
| Semrush API | SEO | seo, creative | Read | Daily | Verify |
| Google Trends | SEO | seo, creative | Read | Daily | Verify |
| Judge.me API | Reviews | seo, creative, cro, page | Read | Daily | Verify |
| Claude API (Anthropic) | AI | seo, creative, page, cro, ads | Generate | On demand | Verify |
| Slack API | Messaging | ops | Send + approval buttons | Push + interactivity webhook | Verify |
| Email (Gmail API, SES or Postmark) | Messaging | ops | Send | Push | Verify |
| WhatsApp Business Cloud API | Messaging | ops (ship alerts) | Send templates | Push | Verify |
| GitHub API | DevOps | page | Branch, commit, PR | Push | Verify |
| S3-compatible object storage | Storage | creative, page | Read + write | On demand | n/a |

---

## 2. Commerce

### 2.1 Shopify Admin GraphQL API  (source of truth for products, orders, stock, pages)

- **Auth**: custom app installed on the store; Admin API access token kept in the secret manager.
- **Version**: quarterly versions (for example `2026-10`). Pin one in config and upgrade quarterly.
- **Limits**: cost-based throttling. Read the `extensions.cost` block on every response and let the rate limiter wait when the bucket is low. Use **bulk operations** (`bulkOperationRunQuery`) for backfills of orders and products.
- **Scopes (least privilege)**: `read_products`, `read_orders`, `read_fulfillments`, `read_inventory`, `read_locations`, `read_content`, `write_content`, `read_themes`, `read_reports`, `read_discounts` (CRO promo code health reads active code discounts, `codeDiscountNodes`, once an hour per store; both apps had it on 10 Dec 2026). `shopifyqlQuery` needs `read_reports` **and** Level 2 protected customer data access. CRO reads new vs returning customers from ShopifyQL `new_or_returning_customer`; `read_customers` is deliberately not requested (owner decision 2026-11-21). Add `write_themes` only if Shopify grants the theme-file exemption (see 2.3).

| Data | GraphQL resources | Lands in | Module |
|---|---|---|---|
| Products, variants, SKUs, prices, tags | `products`, `productVariants` | `core.product`, `core.product_variant` | all |
| Collections | `collections` | `core.collection`, `core.product_collection` | seo, cro |
| Inventory by location | `inventoryItems` → `inventoryLevels` | `core.inventory_level`, `ship.inventory_snapshot` | ship, ads, page, cro |
| Orders, lines, landing site, UTMs | `orders` (with customer journey summary) | `core.order`, `core.order_line` | ads, ship, cro, seo |
| Fulfillment orders, fulfillments, tracking | `fulfillmentOrders`, order `fulfillments` | `ship.fulfillment_order`, `ship.shipment` | ship |
| Pages, blogs, articles | `pages`, `blogs`, `articles` | `core.web_page`, `seo.content_item` | seo, page, cro |
| Theme files (read) | `themes`, theme files | `cro.page_attribute_snapshot` (template info) | page, cro |
| Sessions and funnel by landing page | `shopifyqlQuery` with `FROM sessions ... GROUP BY landing page` | `cro.page_metric_daily` (`source = 'shopifyql'`) | cro, page, ads |

| Writes (always through `ops.action`) | Mutation | Approval |
|---|---|---|
| Hidden blog draft | `articleCreate` with `isPublished: false` | Policy allows without approval (matches current blog rules) |
| Publish article | `articleUpdate` (publish) | Required |
| Landing page shell | `pageCreate` (hidden) with `templateSuffix`, plus `metaobjectCreate` / metafields for content | Required |
| Images for pages and blogs | `stagedUploadsCreate` + `fileCreate` | Part of the page/article action |

**Webhooks** (verified by HMAC, stored in `raw.webhook_event` keyed by the webhook id):
`orders/create`, `orders/updated`, `orders/paid`, `orders/cancelled`, `orders/fulfilled`, `fulfillments/create`, `fulfillments/update`, `inventory_levels/update`, `products/create`, `products/update`, `app/uninstalled`.

### 2.2 Shopify Web Pixel (custom pixel)

- A custom pixel added in Shopify admin (Customer events) subscribes to the standard events `page_viewed`, `product_viewed`, `product_added_to_cart`, `checkout_started` and `checkout_completed`. It posts them to Flowmerce's collector endpoint (`POST /collect`).
- Stored in `cro.web_event` (partitioned by month) and rolled up to `cro.page_metric_daily` with `source = 'pixel'`.
- Respects the store's customer privacy (consent) settings; sends a hashed client id only.
- Why it is needed: it gives event-level funnels per landing page and per experiment, which ShopifyQL daily rollups do not.

### 2.3 Shopify theme changes (for the Landing Page Builder)

Shopify's `themeFilesUpsert` mutation needs `write_themes` **and an exemption granted by Shopify**. So Flowmerce uses two routes that do not need it:

1. **Section templates + pages (default).** A developer adds a library of landing-page sections and page templates to the theme once. Each new landing page is then created with `pageCreate` + `templateSuffix`, and its content is stored in metaobjects. No per-page theme edit.
2. **GitHub route (new layouts).** The theme is connected to a GitHub repository through Shopify's GitHub integration. Flowmerce commits new section code to a branch and opens a pull request (`github.theme_pr.open`). The branch is connected to an unpublished preview theme for review. Merging (`github.theme_pr.merge`, approval required) deploys it.

---

## 3. Advertising

### 3.1 Meta Marketing API  (Checked against the live documentation on 2026-11-25)

- **Auth**: Business Manager **System User** token with `ads_read` (and `ads_management` only on the write connection) plus `business_management`. Token reference in the secret manager; expiry tracked. Flowmerce reads only, so it asks for `ads_read` + `business_management` and nothing more.
- **Version**: Graph API versions are released a few times a year and retired roughly two years later. Pin in config. Flowmerce pins the Marketing API release **v25.0** (released 2026-02-18); `META_API_VERSION` overrides it.
- **Throttling**: every insights response carries `x-fb-ads-insights-throttle` with `app_id_util_pct`, `acc_id_util_pct` and `ads_api_access_tier`; back off as those approach 100%. Insights calls also count against the ad account limits in `x-ad-account-usage`. `modules/ads/meta.py` reads the first header on every response.
- **Async reports**: a long pull is `POST <object>/insights`, which returns a `report_run_id` (valid 30 days), then polling `async_status` and `async_percent_completion`, then reading `<report_run_id>/insights`. Flowmerce does not use this path yet: a 90-day ad-level pull over two accounts stays inside the synchronous limits. If it starts timing out, the async path is the fix, not a longer timeout.
- **Reads**:
  - Structure: `/act_{id}/campaigns`, `/adsets`, `/ads`, `/adcreatives`, ad images and videos.
  - Insights: `/act_{id}/insights` at `level=ad`, `time_increment=1`. Fields include spend, impressions, reach, frequency, clicks, inline link clicks, actions (landing page view, add to cart, initiate checkout, purchase), action values and video plays. Large pulls use **async report runs** (create the job, then poll it).
  - Breakdowns: age, gender, publisher platform, platform position, device platform, region.
  - Change history: account activities.
- **Writes (approved)**: ad set or campaign `daily_budget`; ad, ad set and campaign `status`; create ads in `PAUSED` status from an approved creative concept.
- **Limits**: business use case rate limits; read the usage headers and back off before the limit.
- **Lands in**: `ads.ad_account`, `ads.campaign`, `ads.ad_group (kind='ad_set')`, `ads.ad`, `ads.daily_metric`, `ads.breakdown_metric`, `ads.change_history`, `creative.asset (source='meta')`.
- **UTM template on every ad**: `utm_source=meta&utm_medium=paid_social&utm_campaign={{campaign.id}}&utm_content={{ad.id}}`. This is what joins ads to Shopify orders.
- **Conversions API**: Shopify's Facebook & Instagram sales channel normally sends server events already. Flowmerce does not send a second copy, to avoid double counting.

### 3.2 Google Ads API  (Checked against the live documentation on 2026-11-25)

> **Developer tokens are gone.** They were sunset on 2026-09-09 and API access levels now belong to the **Google Cloud project** that issued the OAuth credentials. The `developer-token` header is still accepted but ignored, and Google says it will be rejected in a future major version, so Flowmerce does not send one (`modules/ads/google.py`). The levels are Test (test accounts only), Explorer (2,880 operations a day on production accounts), Basic (15,000 a day, needs brand verification) and Standard (unlimited, needs an audit). A project still at Test level answers `CLOUD_PROJECT_NOT_APPROVED_FOR_PRODUCTION` when it reads a real account. Sources: `developers.google.com/google-ads/api/docs/api-policy/access-levels` and `.../docs/deprecations`.

- **Auth**: OAuth 2.0 refresh token exchanged for an access token at `https://www.googleapis.com/oauth2/v3/token`, sent as `Authorization: Bearer`, plus `login-customer-id` (digits only) when the account is reached through a manager (MCC) account. No developer token.
- **REST shape**: `POST https://googleads.googleapis.com/<version>/customers/<id>/googleAds:searchStream` with `{"query": "<GAQL>"}`; the answer is a JSON **array of batches**, each holding its own `results`. `googleAds:search` is the paged alternative (10,000 rows a page, `nextPageToken`). `GET /customers:listAccessibleCustomers` needs no customer id, so it proves the OAuth half on its own.
- **Version**: several versions a year, each retired after roughly a year. Pin in config. Flowmerce pins **v26** (v26.2 was the current release on 2026-11-11); `GOOGLE_ADS_API_VERSION` overrides it.
- **Reads** with GAQL through `GoogleAdsService.SearchStream`: `campaign`, `campaign_budget`, `ad_group`, `ad_group_ad`, `asset_group` (Performance Max), `keyword_view`, `search_term_view`, and `segments.date` metrics: cost (micros), impressions, clicks, conversions, conversions value.
- **Writes (approved)**: campaign budget amount, ad group / ad status, negative keywords.
- **Optional for SEO**: `KeywordPlanIdeaService.GenerateKeywordIdeas` for keyword ideas. It needs an active Google Ads account but no spend. The current blog rules forbid creating campaigns or spending, so this stays off unless the owner allows it.
- **Lands in**: same `ads.*` tables with `platform = 'google'`, plus `ads.keyword` and `ads.search_term_daily`.
- **Tracking template**: `{lpurl}?utm_source=google&utm_medium=cpc&utm_campaign={campaignid}&utm_content={creative}&utm_term={keyword}`.

---

## 4. Search, analytics and page performance

### 4.1 Google Search Console API  (Verify)

- **Auth**: Google service account added as a user on the Search Console property.
- **Reads**: `searchanalytics.query` with dimensions `date, page, query` (plus `device`, `country` for some reports), paged through `startRow`; URL Inspection API for index status of new articles (low daily quota per property); sitemaps list.
- **Schedule**: daily, re-pulling the last 4 days because data arrives late.
- **Lands in**: `seo.gsc_page_query_daily`, `seo.keyword_metric_daily (source='gsc')`; new URLs register in `core.web_page`.
- **In use (CRO drop points, built 2026-12-08, off until switched on)**: the SEO module reads blog pages only (`gsc_query`). Once a day per store, `cro/search_pages.py` asks `searchAnalytics.query` for EVERY page by `date` and `page`, `type=web`, `dataState=final`, paged 25,000 rows at a time, through `google.gsc_search_analytics` (60 s time limit, up to 3 attempts only for a network failure or a 5xx, as GA4). The first read goes back 400 days in 31-day pieces (Search Console keeps 16 months); later reads re-read the 3 newest stored days. Days are Search Console's Pacific days. Measured 2026-12-08: about 230 pages a day for Ridhi and 190 for Cotton Print Club. Lands in `flowmerce.cro_behaviour_daily` (`source='gsc'`, metrics `Search.clicks/impressions`), read back per period by `flowmerce.cro_search_by_page`. Switch: `CRO_GSC_PAGE_READ`.

### 4.2 Google Analytics 4 Data API  (Verify)

- **Auth**: service account with Viewer on the GA4 property.
- **Reads**: `runReport` by `date`, `landingPagePlusQueryString`, `sessionDefaultChannelGroup`, `deviceCategory`; metrics such as `sessions`, `engagedSessions`, `addToCarts`, `checkouts`, `ecommercePurchases`, `purchaseRevenue`.
- **Use**: cross-check of ShopifyQL and pixel funnels, plus channel grouping. Not the primary source.
- **In use (CRO, 2026-11-21)**: product views and add-to-carts per product (`itemsViewed`, `itemsAddedToCart` by `itemId`, read live and cached 10 minutes) for the Products tab's groups; GA4's item id `shopify_<country>_<product id>_<variant id>` matches Shopify products by id. Shopify itself has no per-product page views. Money and orders stay on Shopify.
- **In use (CRO drop points, phase 2, built 2026-12-08, off until switched on)**: once a day per store, `cro/behaviour.py` asks `runReport` for the last 3 finished days (`3daysAgo` to `yesterday`, in the GA4 property's own time zone) by `date` and `pagePath`, three times: page alone, page by `deviceCategory`, page by `sessionDefaultChannelGroup`, each counting visitors in the United States only (`country` filter, `behaviour.GA4_COUNTRY`, owner 2026-12-11: GA4 keeps bot visits from abroad that Shopify leaves out). Metrics (checked live 2026-12-08): `screenPageViews`, `sessions`, `engagedSessions`, `userEngagementDuration`, `totalUsers`, `scrolledUsers`, `addToCarts`, `checkouts`, `ecommercePurchases`. Paths that are empty, `(not set)`, `(other)`, without a leading `/` or too long are left out. The call goes through `google.ga4_run_report`: 60 s time limit, up to 3 attempts (waits 5 s and 20 s) only for a network failure or a 5xx; a refusal (401/403) or GA4's quota (429) is not retried within the call; after a refusal GA4 is asked again the store's next day, after a quota answer or any other failure an hour later. Switch: `CRO_GA4_PAGE_READ` (off by default).
- **In use (CRO homepage ideas, built 2026-12-11, off until switched on)**: once a week per store (from Tuesday noon, store time), `cro/homepage_ideas.py` asks `runReport` (the four whole weeks, Monday to Sunday, before the read's week; US visitors only) for the pages opened right after our homepage (`pageReferrer` = the homepage with or without `www`, with or without a query; by `deviceCategory` and `pagePath`, 250 rows) and for visits and orders by device, once for visits that started on `/` and once for the whole store. GA4 shows the next page, not the link pressed. Lands in `flowmerce.cro_homepage_idea.figures`; a failed read is tried again after 6 hours.
- **In use (CRO visitor journey, built 2026-12-11, off until switched on)**: once per store's day, `cro/journey.py` asks `runFunnelReport` (Data API **v1alpha**, `POST /v1alpha/properties/{id}:runFunnelReport`) through `google.ga4_run_funnel_report` (60 s time limit, up to 3 attempts for a network failure or a 5xx) twice: a closed funnel `session_start → view_item` over the last 28 complete days, broken down by `deviceCategory`, then by `landingPage` filtered (`inListFilter`) to Shopify's 15 busiest landing pages; both calls count visitors in the United States only (`country` filter, owner 2026-12-11), because GA4 keeps bot visits from abroad that Shopify leaves out (CPC, 19 Nov-9 Dec 2026: about 20,000 computer visits of 2-4 s from Singapore, Brazil and others). Only `activeUsers` per step is kept (people). Measured 2026-12-11: about 2 tokens a call (6-8 with the filter) out of 200,000 a day per property. GA4's funnel failing is logged and the journey is stored without the product step. Lands in `flowmerce.cro_journey` (`source='ga4'`). Switch: `CRO_JOURNEY_READ`.
- **Lands in**: `flowmerce.cro_behaviour_daily` with `source='ga4'`, one row per GA4 day, page, device and channel (a repeat overwrites). `cro.page_metric_daily` in `db/schema.sql` is the older design; no code fills it.

### 4.3 PageSpeed Insights API and Chrome UX Report API  (CrUX History built 2026-12-10, not yet called live)

- **Auth**: Google API key.
- **Reads**: PSI `runPagespeed` (lab data: performance score, LCP, CLS, TBT) for mobile and desktop; CrUX `queryRecord` for real-user field data (LCP, CLS, INP) where the URL or origin has enough traffic.
- **Lands in**: `cro.speed_audit`, `page.validation_check (check_name='lighthouse')` (older design; no code fills them).
- **In use (CRO Site health, built 2026-12-10, off until switched on; `docs/plans/cro-site-health.md`)**: through `seo/integrations/google.py`, key `GOOGLE_SPEED_API_KEY` in the `X-Goog-Api-Key` header. `pagespeed_run`: GET `pagespeedonline/v5/runPagespeed` with `url`, `strategy=mobile|desktop`, `category=performance`; 180 s time limit, a time-out is not retried, a network failure or 5xx gets 3 attempts (waits 5 s, 20 s). Kept per test: the performance score, lab LCP, FCP, TBT, CLS, Speed Index and server response time, and up to 3 failing `insights` / `diagnostics` audits by Google's biggest single estimated saving (Lighthouse 13.7.0, checked 2026-12-10). `crux_record`: POST `records:queryRecord` with `origin` and `formFactor=PHONE|DESKTOP`, 30 s time limit (not retried after a time-out: it runs in the CRO round); a 404 means too few visits and is stored as `no_data`. Both read by `cro/speed_tests.py` once per store's day (switches `CRO_LAB_TEST_READ`, `CRO_CRUX_READ`) into `flowmerce.cro_page_speed`. Quotas: PageSpeed 25,000 a day and 400 per 100 s per project (secondary sources, to confirm in Google Cloud); CrUX 150 a minute. Measured 2026-12-10: CPC's homepage test took 24.9 s; Ridhi's homepage did not finish within 180 s twice (cause unknown).
- **In use (CRO Competitors, built 2026-12-10, off until switched on; `docs/plans/competitors.md`)**: the same key; CrUX **History API** `records:queryHistoryRecord` (`google.crux_history`) for a whole website (origin), PHONE and DESKTOP: the 75th percentile of LCP, INP and CLS per weekly 28-day window (about 25 weeks a call; CLS comes as text). Free, 150 calls a minute; Google adds a week on Mondays around 04:00 UTC. A site with too few Chrome visitors answers 404. Read weekly by `cro/competitor_speed.py` into `flowmerce.competitor_speed_weekly` and `competitor_speed_check` (`new-database-sql/competitors.sql`).

### 4.4 Microsoft Clarity Data Export API  (documentation checked 2026-12-07; first real reads the same day)

- **Auth**: one Data Export token per Clarity project (`RIDHI_CLARITY_TOKEN`, `CPC_CLARITY_TOKEN`), sent as `Authorization: Bearer`.
- **Endpoint**: `GET https://www.clarity.ms/export-data/api/v1/project-live-insights?numOfDays=1&dimension1=URL[&dimension2=...]`.
- **Limits**: 10 requests a day per project; only the last 1-3 days counted back from the call; up to 3 dimensions; at most 1,000 rows, no paging; UTC. Heatmap pictures and recordings are not offered.
- **Reads**: rage clicks, dead clicks, quick backs, excessive scrolling, script errors, scroll depth, engagement time and traffic per page, per page x device and per page x channel.
- **Seen in the first real read (2026-12-07)**: the page comes back as `Url` (not `URL`); metric names have no spaces (`DeadClickCount`, `RageClickCount`, `QuickbackClick`, `ExcessiveScroll`, `ScriptErrorCount`, `ErrorClickCount`, `ScrollDepth`, `Traffic`, `EngagementTime`); figures are numbers. The click metrics give `sessionsCount`, `sessionsWithMetricPercentage`, `pagesViews`, `subTotal`; ScrollDepth only `averageScrollDepth`; EngagementTime `totalTime`, `activeTime`; Traffic `totalSessionCount` (bots counted apart), `totalBotSessionCount`, `distinctUserCount`. URLs keep their ad tags (utm, fbclid, ad ids), so one page is many rows; Shopify theme previews (`*.shopifypreview.com`) appear too and are skipped. Ridhi hit the 1,000-row limit on the plain page read, and **each metric's 1,000 URLs were a different set** (Traffic and the click metrics shared none), so Ridhi's figures are partial samples. Rows are not ordered by traffic.
- **Lands in**: `flowmerce.cro_behaviour_daily` (one 24-hour window per read, one row per page: a page's ad-tagged web addresses are merged, counts added up, averages weighted by visits; whether `totalTime`/`activeTime` are averages or totals is still to confirm), calls logged in `flowmerce.cro_clarity_call`. Code: `cro/clarity.py`, `cro/behaviour.py`. Switch `CRO_CLARITY_READ`.
- **History**: the owner chose GA4 over Clarity for product views on 2026-11-21 (that stays). On 2026-12-07 the owner approved Clarity as a third source of behaviour data for CRO drop points (`docs/plans/cro-drop-points.md`). The earlier idea of storing it in `cro.page_attribute_snapshot.extra` was dropped: that table was never created in the new database and holds one snapshot per page, not daily rows.

---

## 5. Shipping and fulfilment

### 5.1 Amazon Selling Partner API  (Verify)

- **Auth**: self-authorised private application; Login with Amazon (LWA) refresh token exchanged for access tokens. North America endpoint for the US marketplace.
- **Fulfillment Outbound API (MCF)**: `getFulfillmentPreview` (can this order ship from FBA stock, at what speed and fee), `createFulfillmentOrder` (approved action only), `getFulfillmentOrder`, `listAllFulfillmentOrders`, `getPackageTrackingDetails`.
- **FBA Inventory API**: `getInventorySummaries` for fulfillable, inbound and reserved quantities.
- **Notifications API**: subscribe to fulfilment order status changes through an SQS or EventBridge destination to avoid constant polling.
- **Limits**: per-operation rate limits with burst; respect the rate-limit headers.
- **Identity**: Shopify variant ↔ Amazon seller SKU / ASIN / FNSKU in `core.product_identifier`.
- **Lands in**: `core.inventory_level` (location kind `amazon_fba`), `ship.mcf_eligibility`, `ship.fulfillment_order (source='amazon_mcf')`, `ship.shipment`, `ship.tracking_event`.

### 5.2 Tracking aggregator: AfterShip or 17TRACK  (Verify; choose one)

- **AfterShip**: API key header; create a tracking for each new fulfilment (carrier slug + tracking number); webhooks signed with HMAC; normalised statuses (pending, info received, in transit, out for delivery, attempt fail, delivered, available for pickup, exception, expired). API versions are date-based.
- **17TRACK**: API key header; register tracking numbers, then receive push notifications; quota depends on plan.
- **Mapping**: the aggregator status maps to `ship.shipment.status`; every checkpoint becomes a `ship.tracking_event`. "Stuck" is decided by Flowmerce rules (no new event for N hours, per carrier and route), not by the aggregator.

### 5.3 Shiprocket  (Verify)

- **Auth**: API user login returns a bearer token that expires after several days; the connector refreshes it.
- **Reads**: orders and shipments; tracking by AWB or shipment id; courier status webhooks configured in the Shiprocket panel.
- **Use**: India-side shipments, and domestic legs if any.

### 5.4 Delhivery  (Verify)

- **Auth**: API token.
- **Reads**: package tracking by waybill.
- **Use**: only if Delhivery is used directly and not through Shiprocket.

### 5.5 Production data

There is no external API for block-printing production. Production batches and lead times are entered in Flowmerce (`ship.production_batch`) or imported from a shared sheet. `core.product_variant.is_make_to_order` and `production_lead_days` drive the shortfall logic.

---

## 6. SEO, reviews and research

| Provider | Auth | What we pull | Lands in | Notes |
|---|---|---|---|---|
| Semrush API (Verify) | API key | Keyword overview, related keywords, organic positions for the domain and named competitors | `seo.keyword`, `seo.keyword_metric_daily (source='semrush')` | Paid API units. Volumes are estimates and labelled as such. Never start a paid trial. |
| Google Trends (Verify) | n/a | Relative interest over time for tracked keywords | `seo.keyword_metric_daily (source='google_trends')` | There is no generally available official API yet (Google announced a limited alpha). Use approved exports until access exists; do not rely on unofficial scrapers. |
| Judge.me API (Verify) | Shop domain + API token | Review counts, ratings, review text, questions | `core.product_review_stats`; text used by SEO (questions), Creative (customer language), CRO (social proof) | Review text is untrusted data. |

---

## 7. AI, messaging, code and storage

| Provider | Auth | Use | Notes |
|---|---|---|---|
| Claude API (Verify) | API key | Blog drafts, content scoring explanations, concepts and hooks, briefs, page section copy, diagnosis explanations | One `llm` gateway: versioned prompts, JSON schemas for structured output, every call logged in `ops.llm_call`. The model id is set in config. |
| Slack API (Verify) | Bot token + signing secret | Alerts, daily digests, **approval buttons** (Block Kit) | Button clicks hit `POST /slack/interactivity`; the signature is verified, then an `ops.approval` row is written. |
| Email (Verify) | Gmail API, SES or Postmark | Digests, approval links for people without Slack | Approval links are single-use and expire. |
| WhatsApp Business Cloud API (Verify) | System user token | Critical shipping alerts to the ops team | Only pre-approved message templates can start a conversation. |
| GitHub API (Verify) | GitHub App (preferred) or fine-grained token | Theme branch, commits, pull requests for new landing page layouts | Merge is an approved action. |
| Object storage | Access key / workload identity | Creative files, page code bundles, screenshots | Private bucket; signed URLs for previews. |

---

## 8. Connector contract (what every connector implements)

```python
class Connector(Protocol):
    provider: str
    def authenticate(self, connection: Connection) -> Session: ...
    def fetch(self, stream: str, cursor: dict) -> Iterator[Page]: ...      # paginated, rate-limited
    def land(self, page: Page) -> None: ...                                 # writes raw.api_payload
    def verify_webhook(self, headers: dict, body: bytes) -> bool: ...       # HMAC / signature
    def execute(self, action: Action) -> ActionResult: ...                  # writes only; called by ops executor
    def snapshot(self, target: dict) -> dict: ...                           # before_state for rollback
```

Rules:
- `execute` is only ever called by the `ops` executor, after an approved `ops.action`, and it always calls `snapshot` first.
- Every connector has contract tests that run against recorded responses, so an API change shows up as a failing test, not as bad data.
- Retries use exponential backoff with jitter, and only for errors marked retryable (429, 5xx, timeouts).

---

## 9. Before building each connector

1. Confirm the current API version, scopes and rate limits in the provider's docs (all items marked Verify).
2. Create the credential with the narrowest scopes; record it as an `integration.connection` with `can_write = false` unless writes are needed.
3. Record 3 to 5 real responses for contract tests (with personal data removed).
4. Backfill 90 days into `raw`, run the transforms, and reconcile totals against the platform's own UI (for example, spend within 2% of Ads Manager).
