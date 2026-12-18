# Instagram module, part 3: Instagram sales and home-and-living creator suggestions: plan

**Status (18 Dec 2026):** approved as recommended (all ten decisions) by the owner on 18 Dec 2026. **Phase A built**,
switched off (`INSTAGRAM_SALES`), committed to `next`, not released; `instagram_sales.sql` run on the ERP database 18 Dec 2026 (totals checked), switched on locally only. Phase B waits for
the Instagram token. As built, phase A differs from the text below in these points:
- `ig_visit_daily` also carries one "all" row per store day, for the share of all orders (no second read).
- "Where they landed" asks for its data only when opened (a second request on demand, not on page open).
- The weekly chart reuses the existing line chart (two lines, ads and own) instead of a new bar chart.
- The shop line is absent until decision 4 names the channel (`sales.SHOP_CHANNELS` is empty).
- Tracked links are built on the screen and not saved, so they need no settings or SQL.
- Posts have no store-link field, so a post's "Copy tracked link" has an optional box for the shop page (home if empty).
- Landing pages added across two currencies show no money, as the brand figures do.
Phases B and C need a new Instagram token from the owner (the 17 Dec check found the two Meta tokens have only
`ads_read` and `public_profile`, and see no Instagram account).

The owner's requests of 17 Dec 2026 that this part covers:

- **"The sales that are coming from the Instagram profile of both the brands"**: a page showing what Instagram brings
  in for Ridhi and for Cotton Print Club.
- **"A legal and ethical way for finding the creators that we can barter with, so that our Instagram team don't have
  to search daily"**: Flowmerce prepares the list; the team reads why each creator fits, approves, and messages them
  directly from Instagram.
- **"Whether that creator's analytics suit us"**: the public numbers are filled in and checked by Flowmerce, with the
  same gates, red flags and score the team already uses (part 2).
- **"Add the creators in the content of home and living products"**: only creators who make home and living content
  are suggested (home decor, bedding and bedrooms, tables and hosting, kitchens and dining, interiors, slow and
  cottage living, textiles and craft, holidays at home).

Part 2's rules still hold: barter only, no paid posts or commission, Amazon MCF left out, the team edits every list,
no postal address or phone kept.

## 1. What is already there (checked 17 Dec 2026)

- **Orders know where the buyer came from.** The sync (`modules/sync/order_map.py`) stores every Shopify order in
  `flowmerce.shop_order` with Shopify's *first visit*: `referring_site`, `landing_site` and the link's
  `utm_source / utm_medium / utm_campaign / utm_content / utm_term`, plus `source_name` (the sales channel),
  `discount_codes`, `total` and `total_refunded` in the shop's currency.
- **What those orders show (last 90 days, counts only, read through the app on 17 Dec):**

  | | All orders | Instagram, ad-tagged links | Instagram, no ad tags | Facebook | No source recorded |
  |---|---|---|---|---|---|
  | Ridhi | 5,851 | 1,443 | 104 | 1,621 | 779 |
  | CPC | 2,830 | 626 | 19 | 902 | 402 |

  Ad-tagged Instagram orders carry `utm_source=facebook` with `utm_medium` `paid` or `ads`: Meta ads shown on
  Instagram. The brand's own posts, stories and bio link bring few *recorded* orders, partly because Instagram's
  in-app browser often hides the referrer (the "no source recorded" column).
- Two sales channels appear only as app numbers in `source_name` (2329312 and 3890849, about 3-5% of orders). One
  may be the "Facebook & Instagram" shop. Not confirmed.
- **Instagram ads in the Ads module.** Ads already shows Meta's own figures by placement (Audiences: Instagram feed,
  Reels, Stories). This page does not repeat them; it links there.
- **Creator codes.** Part 2's Collaborations page counts discount-code orders per gift round from
  `sq_discount_sales_daily`.
- **Shopify's own report.** `sq_sales_daily.referrer_source` has orders by referrer type (`social`, `search`,
  `email`), but not by platform, so it cannot tell Instagram from Facebook.
- **Creators (part 2).** `ig_creator` has niches (the team's list starts with Home decor, Hosting and tablescapes,
  Interiors, Slow living, Sustainable living, Family life, Textiles and craft), typed numbers, gates, ratings, red
  flags and the score; Do not work with and Forget are built.
- **Meta access.** The Ads tokens cannot read Instagram (check of 17 Dec 2026, recorded in memory). Phases B and C
  need a separate Instagram token.

## 2. Phase A: Instagram > Sales (no new access needed)

### 2.1 What the team sees

A new sidebar item **Instagram > Sales** (no in-page tabs), on the brand switch in the top bar (All shows both brands
added, with a Ridhi / CPC line under each figure, as SEO Overview does). Period: 7, 30 or 90 days, against the period
before.

- **Four figures:** orders and net sales from Instagram, the share of all orders, and the change against the period
  before.
- **Split by how Instagram brought the buyer's first visit** (each order counted once):
  1. **Instagram ads:** the first visit came from Instagram with ad tags (`utm_medium` paid, ads, cpc or
     paid_social).
  2. **Our own Instagram:** the first visit came from Instagram without ad tags (profile link, stories, posts,
     DMs), or a link tagged `utm_source=instagram` or `ig` with `utm_medium=social`.
  3. **Facebook & Instagram shop:** only if decision 4 confirms one of the channel numbers is that shop. It also
     carries Facebook shop orders and cannot be split, so it is shown as its own line and **not** added into the
     Instagram total.
- **Creator codes** (a separate line, not part of the split above): code orders **placed in the period**, like
  every other figure on this page. Which code orders belong to a creator is decided by part 2's one rule,
  `collabs.code_windows` over `sq_discount_sales_daily` (a code counts only inside its 60-day window from Gift sent,
  cut short when a later round reuses it); Sales then adds the code-days inside the chosen period. So a code order
  placed this week from a round gifted last month counts this week. Collaborations keeps its own view (rounds gifted
  in the period, each over its whole window); the two use the same windows, so over a round's whole window they add
  up to the same orders and money. A creator's code order may also appear in the split above (their follower came from
  Instagram), so the creator line is shown beside the Instagram total and is never added to it.
- **Week by week:** a small bar chart of the last 13 weeks, split as above.
- **Where they landed:** the top 10 store pages Instagram visitors first opened, with orders and net sales. Pages
  are grouped by their path only: everything after `?` (tracking values, `fbclid`, and anything personal a link may
  carry) is dropped before grouping and never stored or shown.
- **Honest notes** under the figures, in plain words: "Counted from the buyer's first visit, as Shopify records it.
  Instagram often hides where people came from, so both lines are a minimum. Our Meta ad links say
  `utm_source=facebook` even when the ad ran on Instagram, so an Instagram ad click whose referrer was hidden is not
  counted as Instagram. Meta's own count of ad sales is in Ads > Audiences and is usually higher (it also counts
  people who saw an ad and bought later). Test, cancelled and fully refunded orders are left out. Creator codes come
  from Shopify's discount report, which may count orders that were later refunded." (The last sentence is checked at
  build and dropped if that report already leaves them out.)

An order belongs to the day it was placed in the store's own time zone (`flowmerce.store.timezone`; Ridhi and CPC
differ), the way the other modules count days. Net sales = the order's total minus refunds, in the order's shop
currency (`shop_order.currency`; `flowmerce.store` also has `timezone` and `currency` columns on the ERP database,
checked 17 Dec 2026, made outside this repository), rounded once. A fully refunded or cancelled
order does not count (the rule SEO's blog revenue uses). Ridhi and CPC are never added across currencies; if their
currencies differ, All shows each brand's own amount.

### 2.2 Making our own Instagram visible: tracked links

Most of our own Instagram sales are hidden because the link carries no tag. Two free fixes, both outside Flowmerce:

- **Ads (in Meta Ads Manager, by whoever runs ads):** set the ads' URL parameters to use Meta's placement value
  (`utm_source={{site_source_name}}`, which Meta fills with `ig` for Instagram and `fb` for Facebook; to be confirmed in
  Ads Manager), so an Instagram ad click is counted as Instagram even when the referrer is hidden. Flowmerce changes
  nothing in Meta.
- **Our own Instagram:** the team uses a tagged link in the bio and in story link stickers, for example
`https://<store>/?utm_source=instagram&utm_medium=social&utm_campaign=bio`.

- Lists gets a small **Tracked links** card: the bio link and a story link per brand, ready to copy, built from the
  store address and the team's campaign word.
- A calendar post (part 1) with a link gets a **Copy tracked link** button: `utm_campaign` = the post's short name,
  `utm_content` = its format, so Sales can later show sales per post.
- Changing the bio on Instagram is the team's job; Flowmerce changes nothing on Instagram or Shopify.

### 2.3 How it reads data (light pages)

The page makes **one request** when it opens (`/api/instagram/sales?brand=&period=`). It must not download 90 days of
orders (about 6,000 rows for Ridhi). Two ways to keep it light (decision 1):

- **A (recommended): the database only counts, Python sorts.** A view `flowmerce.ig_visit_daily` groups orders by
  store, the store's day, the referrer's host name in small letters, `utm_source` and `utm_medium` in small letters,
  the sales channel, and three yes/no marks (test order, cancelled, fully refunded), with order count, total and
  refunds. The rules about which orders count (no test, cancelled or fully refunded orders; net = total minus refunds)
  are applied in Python, so they have offline tests. The one rule left in SQL is **the store's day** (each order's
  time turned into the date in `flowmerce.store.timezone`); it is checked once on the database at build, on orders
  just before and after midnight and on a month end, and the page tests take whole days as given. A second view, `ig_visit_pages`, adds the landing path (query string dropped) and carries the same three marks, so top pages leave out the same orders. The page reads
  the chosen period plus the period before (at most 180 days; an estimated 1,000-3,000 small rows per brand, to be
  measured at build) and a pure Python function (`instagram/sales.py`) decides which rows are Instagram ads, our own
  Instagram or the shop. The rule therefore has offline tests with teeth. No background job, no extra memory beyond
  the request. If the measured read is over 0.5 s, the build stops and asks before choosing B.
- **B: an hourly job** that sorts changed orders in Python and stores a daily summary table. Fastest page, but it adds
  a job and a second copy of the figures on the Droplet.

### 2.4 Switch, access and failures

- Behind `INSTAGRAM_SALES` (off), which needs `INSTAGRAM_CALENDAR` on. Access: the existing Instagram section in
  Settings → Team; money figures show only to roles with Full access to Instagram or Home (decision 5).
- **Loud:** nothing here saves, moves money or changes stock.
- **Quiet:** if the view is missing (SQL not run) or a read fails, the page shows a Notice saying what to run or that
  the figures could not be read, and the rest of Instagram works. The reason is logged.
- **Log only:** grouped rows with an amount that cannot be read are left out and counted in the log line (store and
  day, no customer data).

## 3. Phase B: suggested home-and-living creators (needs the Instagram token)

**Detailed plan:** `docs/plans/instagram-creator-suggestions.md` (18 Dec 2026), written while the token is awaited.

### 3.1 Where candidates come from: legal and ethical sources only

Every source uses Meta's official access, or the creator's own choice to be found. Flowmerce looks once a day, on
the Droplet (decision 10 states the job's cost). What Meta lets us read is stated as known today; points marked
*(confirm)* are checked in the token check before phase B is built.

1. **People who tag Ridhi or CPC in a photo.** Meta lets a business read the posts it is tagged in (the `tags` read),
   once a day. These people already own and like our products. Found via: "Tagged us".
   - **@mentions** in other people's captions and comments are **not** in phase B: Meta sends those only as they
     happen, through a webhook (a public address Flowmerce would listen on, plus a subscription in the Meta app). That
     is phase C, only with the owner's yes.
2. **Creators named by similar brands.** Meta's business discovery reads the public profile and the recent posts
   (captions, like and comment counts) of a business account we name. Flowmerce reads the brands on a **Brands to
   watch** list (starting with the brands ticked in CRO > Competitors; the team adds others in Lists) and picks out
   the **@handles written in those brands' own captions** (credits such as "styled by @..."). It cannot read those
   brands' Tagged tab or the people tagged in their photos *(confirm)*. Found via: "Named by a similar brand" (a new
   entry in the Found via list).
3. **Instagram's Creator Marketplace** (in the Instagram app). Creators there asked to be found by brands and share
   their own audience figures. The team searches it in the app and adds a find to Flowmerce by typing the handle
   (Found via: "Creator Marketplace"). If Meta opens its Marketplace access to our accounts, phase C reads it
   directly. Whether our accounts are eligible must be checked in the app.
4. **Later, optional: an opt-in link.** "Want to collaborate with us?" in the bio, leading to a short form where a
   creator gives their handle and agrees to be contacted. Built only if the owner wants it (phase C).

**Never used** (and stated in the module's header so no one adds them later):

- scraping Instagram, logging in as a person, or browser bots that search, follow or like. This breaks Meta's terms,
  and accounts get banned;
- bought lists of creators, emails or follower data;
- automatic first messages. Meta only lets software answer people who wrote first, so a person sends every first
  message;
- private details: no address, phone, personal email or followers' data. Only what a creator shows publicly on a
  business or creator account, plus what they send us themselves.

Personal (non-business) Instagram accounts cannot be read through Meta's access and are not suggested.

### 3.2 Only home and living

A candidate is suggested only when their public profile shows home and living content:

- **Topic words** in their bio and their last 12 captions and hashtags, from a team-edited **Home and living words**
  list in Lists. It starts with: home decor, homedecor, interior, bedroom, bedding, quilt, throw, cushion, tablescape,
  table setting, tablecloth, hosting, dinner party, kitchen, dining, cottage, cottagecore, farmhouse, slow living,
  vintage home, block print, textile, handmade, sustainable home, holiday table, Christmas table, Thanksgiving table.
- At least **3 of their last 12 posts** must use a word on the list (the team can change the 3). The niches matched
  are filled into the creator's niche tags (Home decor, Hosting and tablescapes, Interiors...).
- Profiles that do not match are not shown and not stored beyond the handle, so they are not read again for 90 days.
- **Optional, off by default (decision 8):** Claude looks at 6 recent photos and rates "would our prints look at home
  here?" 0-5, with one sentence. It only rates photos and never makes pictures. Estimated at roughly 1-2 cents per
  creator from the Claude budget; not measured.

### 3.3 Do their analytics suit us?

For each home-and-living candidate, Flowmerce fills in what business discovery shows publicly: followers, number of
posts, likes and comments on recent posts, how often they post, and how many recent captions say #ad, #gifted or
"paid partnership". **Reel views of other accounts are probably not readable** *(confirm)*; if not, part 2's "views
under 2% of followers" red flag stays blank until the team types views in, and the page says so. Then it applies
part 2's rules unchanged: engagement and view rates, the four red-flag
cut-offs, and the score from the team's weights. It also notes:

- **Size band** (decision 7): suggested by default from 5,000 to 100,000 followers, where barter usually works.
- **Already worked with us**, or **Do not work with**: Do not work with creators are never suggested again.
- **What cannot be read:** a creator's audience country, age and gender are visible only to the creator. The team
  asks a shortlisted creator for a screenshot (or reads it in the Creator Marketplace).

### 3.4 What the team does each day

**Instagram > Creators** gets a **Suggested** list above the creator list, best fit first, at most 20 new a day
(decision 6). Each row: handle (link to the profile), followers, engagement, the home-and-living topics matched, and
the reasons in plain words ("tagged Ridhi twice · 4.1% engagement · tablescapes and hosting").

- **Approve:** the creator moves into Creators with the numbers filled, "numbers from Meta" and the date, and Found
  via set. The team then does the usual gates and decision.
- **Not for us:** hidden for good, with an optional reason; only the handle and reason are kept so it never comes back.
- **Message:** opens the creator's Instagram chat (`ig.me/m/<handle>`) and copies the team's first-message template,
  filled with the creator's name and the brand (part 2's template fill-ins); the team picks the print to offer. A person pastes and sends. **I sent it** dates the gift
  round's Contacted stage, and part 2's follow-up reminders start.

Creators already in Creators are not read again automatically: part 2's 90-day re-check stays, and when it is due
the team presses **Fill from Instagram** (one read per press, at most once per creator per hour, as part 2's phase B
said).

### 3.5 Phase B also fills part 2's phase B

The same token fills in a typed creator's numbers when the team adds a handle by hand ("Fill from Instagram"), which
was part 2's phase B.

## 4. Phase C (later, each only with the owner's yes)

- Read the Creator Marketplace directly, if Meta gives our accounts access.
- @mentions through Meta's webhook (a public address and a subscription in the Meta app).
- The opt-in form.
- **Learning from results:** once about 30 gift rounds have finished, show which kinds of creator (size, engagement,
  topics, source) actually posted and brought code orders, and rank suggestions by that. Before then it would be
  guessing.
- Instagram profile figures (profile visits, link taps) on the Sales page.

## 5. Decisions for the owner (recommended first)

1. **How Sales reads data:** A database view (recommended) or B an hourly job (section 2.3).
2. **What counts as an Instagram sale:** the buyer's first visit, as Shopify records it (recommended; it is what we
   store), labelled as a minimum. The alternative, the last visit, would need the sync changed.
3. **Tracked links (2.2):** build them (recommended); the team updates the bio and story links themselves.
4. **The two unnamed sales channels:** the owner (or someone with Shopify admin) checks Settings → Apps and sales
   channels for 2329312 and 3890849. If one is the Facebook & Instagram shop, it is shown as its own "Facebook &
   Instagram shop" line, which is never added into the Instagram total (it also holds Facebook shop orders). Until
   then those orders are not shown on this page at all.
5. **Who sees Instagram money:** roles with Full access to Instagram or to Home (recommended); View-only Instagram roles
   see orders and shares, not amounts.
6. **Suggestions per day:** at most 20 new (recommended), so the list stays workable.
7. **Follower range for suggestions:** 5,000 to 100,000 (recommended), changeable in Lists.
8. **Claude photo check:** off (recommended) until the free checks have run for a month.
9. **The Instagram token (owner's action):** in Meta Business settings, a new system-user token with only what phase B
   needs: `instagram_basic`, `pages_show_list` and `pages_read_engagement`, plus `instagram_manage_comments` only if
   Meta requires it for the `tags` read *(confirm)*. `instagram_manage_insights` waits for phase C (profile figures).
   Both Instagram accounts and both Facebook Pages assigned to the system user. Kept separate from the Ads tokens, in
   `.env` as `RIDHI_INSTAGRAM_TOKEN` and `CPC_INSTAGRAM_TOKEN` (or one token for both). Whether the Meta app needs the
   Instagram product added, and whether Standard Access is enough for our own accounts or App Review is needed, is
   uncertain and is part of the token check. Hashtag reading needs Meta's Public Content Access approval and is left
   out.
10. **The daily creator job (phase B):** a new background job on the Droplet (recommended, because without it the team
   searches by hand again). Once a day at a quiet hour; estimated cost, to be measured at build:
   - **Meta calls:** about 1-2 `tags` reads per brand, 1 business-discovery read per watched brand (10 brands = 10),
     and 1 read per new candidate (profile and last 12 posts in one call), at most 60 candidates a day: about 75
     calls a day, far below Meta's hourly allowance. Retries only for network errors and Meta's server errors, at
     most 3 with growing waits; a "too many calls" answer stops the job for the day, so retries never use up the
     allowance.
   - **Droplet:** reads one profile at a time, keeps only what it stores; estimated under 20 MB and about 1-2 minutes
     a day. Behind its own switch `INSTAGRAM_CREATOR_SUGGESTIONS` (off), switched on locally first.
   - This changes part 2's phase B, which promised no background job; the team-pressed "Fill from Instagram" stays
     as part 2 planned it.

## 6. Files (phase A; phase B is listed when it is planned in detail after the token check)

- `src/flowmerce/modules/instagram/sales_service.py` (new): the Sales page answer from the view: figures, split,
  weeks, top pages, the period before, shares; brands never added across currencies.
- `src/flowmerce/modules/instagram/api.py`: `GET /instagram/sales`.
- `src/flowmerce/modules/instagram/config.py`: `sales_on()` (`INSTAGRAM_SALES`, needs the calendar switch).
- `src/flowmerce/modules/seo/api.py`: `pages_off` row `instagramSales`.
- `src/flowmerce/modules/instagram/service.py` or `creator_frame.py`: tracked-link settings in Lists.
- `src/flowmerce/modules/instagram/sales.py` (new): the pure sorting rule and the adding up.
- `new-database-sql/instagram_sales.sql` and `_rollback.sql` (new): the grouping views `ig_visit_daily` and
  `ig_visit_pages` (no business rule), read-only, server role only.
- `frontend/src/components/instagramSales.jsx` (new), `frontend/src/lib/instagramSales.js` (new): the page and its
  pure helpers (shares, changes, money text through the existing `money()`).
- `frontend/src/lib/routes.mjs`, `frontend/src/lib/instagram.js`, `frontend/src/views/Instagram.jsx`: the sidebar item
  and tab.
- `frontend/src/components/instagramPost.jsx` (Copy tracked link), `instagramLists.jsx` (Tracked links card).
- `frontend/src/demo/modules/instagramSales.js` (new): made-up demo figures.
- Tests: `tests/unit/instagram/test_sales.py` (new), `frontend/tests/instagram-sales.test.mjs` (new),
  `tests/routes.test.mjs`, `tests/access-on-screen.test.mjs`.
- Docs: CHANGELOG, FILE_REGISTRY, roadmap, setup (`INSTAGRAM_SALES`), folder structure, this plan's status.

## 7. Tests with teeth (phase A)

- The sorting rule (pure Python, `instagram/sales.py`, offline): Instagram referrer + `utm_medium=paid` is Ads;
  Instagram referrer with no tags is Our own; `utm_source=ig` or `instagram` with `utm_medium=social` is Our own even
  with no referrer; Facebook referrer with ad tags is not Instagram; `l.instagram.com` and `www.instagram.com` both
  count; capital letters (`Facebook`, `Paid`) do not matter; the shop channel is never added into the Instagram total.
- Creator codes: a code order placed in the period from a round gifted before it counts; a code-day outside its
  round's window does not count, nor one after a later round took the code over; over one round's whole window the
  Sales days add up to Collaborations' figure for that round (a test compares them).
- Landing pages: `/products/quilt?utm_source=ig&fbclid=...` and `/products/quilt` are one page; nothing after `?`
  reaches the answer.
- Money (Python, offline): a partly refunded order counts its total minus refunds; fully refunded, test and
  cancelled orders count neither orders nor money; rounding once.
- At build, on the database, once: the store's day around midnight and on a month end for both stores, and the
  views' totals against section 1's counts. These are not offline tests and are reported as such.
- Edges (offline, on whole store days): a period with no orders shows 0, not a blank; the first and last day of a
  period are both inside it; a period crossing a month end; a brand with no orders in the period before shows "new", not a
  division by zero; two currencies are never added.
- Light page: one request on open; the view is read once per request.
- The switch: off hides the sidebar item and the route answers 404; View-only roles get no amounts.
- Mutation check: breaking each rule (paid tags ignored, the shop added into Instagram, refunds ignored, the query
  string kept, the period one day short) must fail a test.

## 8. Build order (phase A)

1. SQL file and its rollback; run on the ERP database only with the owner's yes; check the views' totals against the
   90-day counts in section 1 and measure the page's read time.
2. Backend answer and tests; then the page, the demo and its tests; browser check at 1440 and 390 px.
3. Tracked links card and the post button.
4. Docs, reviewer, commit to `next` (one module commit), switch on locally only with the owner's yes.

Undo: switch off; revert the commit; run `instagram_sales_rollback.sql` (it drops only the two views; no stored data
is touched).
