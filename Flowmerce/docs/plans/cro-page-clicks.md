# CRO › Page clicks

Owner, 14 Dec 2026: "each page tracking click rate product page landing page … make it more reliable and scalable and
give important insights for our business". Phase 1 was approved the same day ("Yes, build phase 1").

## What it answers

1. **Product pages:** of 100 views of a product page, how many end in an Add to cart click? Each product is compared with
   products of its own kind (a quilt with quilts), never with the whole store.
2. **Listing pages** (collections, the homepage, search, our own pages): how many product pages are opened per 100 views?
   Each collection is compared with all collections.
3. **Phone against computer**, for each kind of product and for the collections.
4. **What a weak product page costs:** about how much in sales it misses against its kind.

## How it is made reliable

| Rule | Why |
|---|---|
| Compare with the same kind | In the 14 Dec trial, comparing with the store average put six quilts in the "worst seven", only because quilts as a whole add to cart less (higher price). |
| Leave the page itself out | A page is compared with the *other* pages of its kind, so a big page (or a kind of only 3 products) does not pull the yardstick towards itself (reviewer, 15 Dec). |
| A verdict needs 100 views in 28 days | Ridhi: 202 product pages pass, 86% of product page views. Smaller pages still count in their kind's figures. |
| A verdict needs the whole 95% range on one side | So chance alone never marks a page. Wilson range for a share (add-to-cart clicks per view); a Poisson range for product pages opened per view, which can pass 100. |
| Clicks, not pieces | GA4's item figure counts pieces added: a set of 6 napkins added once counts 6, which made CPC's napkins look three times better than they were. The page-level `addToCarts` event counts clicks. |
| One page, one name | `/collections/x/products/y`, `/products/y/`, a market folder (`/en-us/…`), page 2, filters and ad tags (`utm_…`, `fbclid`) are all the same page (`homepage_attention.same_page`). |
| Read in full | A collection's ad-tagged addresses make about 20,000 referrer rows on Ridhi; the busiest 10,000 held only 80% of the product opens, so every row is read, in a fixed order. Our address counts with or without www, and the myshopify.com address too. If no product page is found opened from any collection, the page says so. |
| Finished days only | The 28 days end 2 days before today (GA4 settles a day within about 48 hours), so the figures do not move while you look. |
| US visitors | As the rest of CRO: GA4 keeps bot visits from other countries (CPC had about 20,000). |
| Money from Shopify | Orders per add-to-cart from Shopify's sessions report (bots left out), and the product's lowest price from our product list. GA4's purchase figures are missing for Ridhi's products. |
| Each number says where it is from | GA4 for views and clicks, Shopify for orders and prices; never one divided by the other in a single rate. |

## How it scales and stays light

- **One request** when the page opens: `GET /api/cro/page-clicks`.
- **Four GA4 reads** run at the same time, together with one Shopify read and the product list. The long read fetches its
  first two pages together. Measured on 14 Dec 2026, cold: Ridhi 3.0 s, CPC 1.5 s.
- **Kept in memory** per store for its days (at most 24 hours): about 25 KB per store, never GA4's rows. After the first
  opening of the day, the page answers in a few milliseconds. An answer with a note (a part could not be read) is kept 15
  minutes, so a lasting failure does not re-read GA4 and Shopify at every opening.
- New products and new collections join by themselves: a page's kind comes from its address, and a product's kind from its
  title and type (`products.category`).

## Built in phase 1

- `src/flowmerce/modules/cro/page_clicks.py`: the reads, the judging and the kept answer.
- `GET /api/cro/page-clicks` in `cro/api.py`.
- `frontend/src/components/croPageClicks.jsx`, the screen. It has five cards: the store's own figures, "Fix these product
  pages first" (most money first), "Show these product pages more", "Collections that do not lead on", and "Phone and
  computer".
- Sidebar: CRO › Page clicks, after Customer interest (`lib/cro.js`, `lib/routes.mjs`). Its wording helpers are in
  `lib/cro.js`.
- Demo answer in `demo/modules/cro.js`.
- Tests: `tests/unit/cro/test_page_clicks.py` and `frontend/tests/cro-page-clicks.test.mjs`.

## Phase 2: "Did the fix work?" (owner's "Yes, build it", 16 Dec 2026)

Why: the team changes a weak page (the first one: "Shop all", 16 Dec 2026), and we need to know whether it helped.

- **No new table.** GA4 keeps the old weeks and can read them again at any time (trial 16 Dec 2026: 13 weeks of one page
  in 0.6-1.7 s), so nothing has to be saved in advance.
- **"We changed this page"** under each weak product page and collection: the day it went live and what changed. It is
  saved as one line of the CRO change log that starts with the page, "[/collections/all] Sorted by best selling". The
  owner chose this on 16 Dec 2026 over a new column: no SQL to run. Nothing is written to Shopify.
- **"Did our changes work?"** card: each page marked in the last 120 days (the newest 10). The 28 days before the change
  are set against the days since; the change day itself is left out.
- **Allowing for the season.** The page is compared with how the whole shop moved in the same days: all product pages
  for a product page, all collections for the others. "Better" needs the page's 95% range after the change to sit
  above its range before, moved by the shop's change; "Worse" is the mirror. Anything else is "Not clear yet". Under a
  full week or 100 views since the change it is "Too early"; under 100 views in the 28 days before, "Too few views".
- **"Week by week"** under any weak page or change: its last 13 weeks (Monday to Sunday) against the whole shop. It is
  read only when opened (`GET /api/cro/page-clicks/weeks`).
- **Load:**
  - The page still makes one request when it opens. The changes come in the same answer and are read alongside the rest.
  - Measured 16 Dec 2026, cold: 3 to 6 s (GA4's speed varies). Then a few ms.
  - A new or removed mark reads all followed pages again, about 2-6 s. Only one such read runs per store at a time,
    with at most 2 GA4 requests at once, so that together with the rest of Page clicks it stays under GA4's limit of 10.
  - Week by week takes 0.6-1.7 s.
  - No background job.
- **Code:**
  - `cro/page_changes.py`;
  - `frontend/src/components/croPageChanges.jsx`;
  - the `page` of `POST /api/cro/change-log` in `cro/service.py`;
  - tests `tests/unit/cro/test_page_changes.py` and `frontend/tests/cro-page-clicks.test.mjs`.
- **Limits:** a before and after is not a fair test. An ad, a sale or a new product in the same days also moves a page,
  and the Christmas weeks are odd. The shop's own change takes out the season, not everything else.

## What the 14 Dec 2026 read showed

These are the days 15 Nov – 12 Dec, add-to-cart clicks per 100 product page views.

**Ridhi**
- The whole store: 6.7.
- By kind: tablecloths 7.8, quilts 4.5, napkins 8.1.
- On a phone, clearly lower than on a computer for tablecloths, quilts and napkins.
- About $7,112 in sales missed on 24 weak product pages (each compared with the other pages of its kind).
- Collections lead to 43.7 product pages per 100 views.
- `/collections/all` leads to only 17, and `/collections/all-pillow-covers` to 28.

**CPC**
- The whole store: 3.7.
- On a phone, tablecloths and napkins add to cart clearly more than on a computer.
- About $1,955 in sales missed on 9 weak product pages; `/collections/all-products` leads to only 10.6 product
  pages per 100 views.

## Known limits

- **The money is rough and likely high.** GA4 counts every Add to cart click; Shopify's orders per add-to-cart is per
  visit that added to cart. A shopper who clicks twice counts twice on the GA4 side. Use it to rank pages, not as a sum to
  bank.
- **The collections' range is a little narrow.** It treats every product opened as independent, though one visitor may
  open several, so a collection is marked "below" a little more readily than pure chance allows.
- US visitors only; the homepage and search are shown, not judged; phone against computer for collections is shown for
  all collections together, not each one.
- The first read after the day changes takes about 3 s (Ridhi).

## Any dates (owner, 25 Dec 2026)
The calendar and "Compare to": up to 92 days, ending two days ago. The days compared with come as plain rates in a second
request ("was 7.1%"), without verdicts; pages with under 100 views then have none. One day is usually too little: on 22 Dec
2026 no CPC product page had 100 views, and the page says so.

## Not built yet (planned, needs its own approval)

- Clarity's dead clicks and rage clicks shown on the product pages.
- Visitors from Meta ads against visitors from Google.
- One line a week in Updates: "the 3 pages that changed most".
- **Which button or photo is clicked:** not in GA4's data.
  - Clarity's heatmap shows it, but has to be looked at by hand.
  - A Shopify custom pixel would be a change to the store. The stores are read-only, so this is the owner's decision, with
    Ravi or Aditya.
