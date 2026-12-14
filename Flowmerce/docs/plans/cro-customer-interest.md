# Plan: CRO Customer interest (what our shoppers want, and what to push)

Status: **phase 1 built** (owner's "Yes, build it", 14 Dec 2026), unit-tested and checked in the demo at 390 and
1280 px; uncommitted. `new-database-sql/cro_interest.sql` was run by the owner and `CRO_INTEREST_READ` switched on
locally on 14 Dec 2026 (8 weeks read for each store, page checked on live data at 1280 and 390 px); off on the
Droplet. Later phases (section 7) are not approved.

Differences from the plan the owner approved: `cro/config.py` was not changed (the switch is read in `interest.py`, as
the other weekly reads do); the sidebar entry is in `lib/routes.mjs` as well as `lib/cro.js` (the sidebar list lives
there), so `tests/routes.test.mjs` names the new page too.

## 1. The goal

Owner, 14 Dec 2026: "muje apne flowmerce me customer interest bhi add karna hai taki pata lage customer ka interest
kisme hai take hamara software bata sake ki ispe jada jor diya jaye for our business". Flowmerce should say which
kinds of product shoppers are turning to, and so where to put more effort: ads, the homepage, stock and new designs.

## 2. The trial (14 Dec 2026, read-only)

Eight weeks of Ridhi (19 Oct - 13 Dec 2026) from GA4 (product views, add-to-carts, site search), Search Console and
the CRO order copy, grouped by words in the product names. Findings that shaped the build:
- Category and colour can be read from the names (99% and 94% of views); the print only for 29% (the Shopify tags are
  empty), so the page says how much of the print view is known.
- GA4 does not give purchases per product for this store (`itemsPurchased` was 0), so sales come from our orders.
- Black Friday lifted every group's sales by about 40%, so groups are compared by their **share** of views and of
  pieces sold, never by raw counts.
- GA4 gave no product rows for the same weeks of 2025, so there is no last-year comparison.

## 3. What the page shows (CRO › Customer interest, after Homepage ideas)

1. **What our shoppers want:** the four weeks compared, and the store's views, pieces sold, sales and pieces sold per
   1,000 views.
2. Four cards, each line with its proof (share of views and of pieces sold, now and before; sold per 1,000 views
   against the whole store) and one "What to do":
   - **Push these:** the share of views or of pieces sold rose by a fifth or more, and it sells at least as well as
     the store;
   - **Few see them, but they sell:** it sells 1.3 times the store's rate or better, with less than an even share of
     the views;
   - **Looked at, not bought:** at least 0.25% of all views, selling 0.6 times the store's rate or worse; most sales
     at stake first;
   - **Searched for, we don't sell:** site searches (15 or more in four weeks) or Google searches (50 or more
     showings) whose words are in none of our product names, allowing a small typo and a few other words for the
     same thing; questions and our own name are left out.
3. **All the figures:** one table per way of looking (category, tablecloth shape, edge, colour, print), with a tag on
   each judged group (also "Fading": its share of pieces sold fell by a fifth and its share of views fell too).

A week counts only when GA4 was read and gave product views; a week without them is left out of the figures, sales
included (Cotton Print Club's GA4 has product views only from 16 Nov 2026, so its cards show from about mid-January
2027). A group is judged only with 200 views or more in the four weeks. The cards wait until eight whole weeks are stored
with GA4 read; until then the page shows what it has and says how many weeks are read.

## 4. How it works

- `modules/cro/interest.py`: once a week per store (from Thursday noon store time, so Search Console has Sunday), from
  the CRO round, behind `CRO_INTEREST_READ` (off): for each whole week not yet read (the first read goes eight weeks
  back) one row in `flowmerce.cro_interest_week`: products (title, category words, GA4 views and add-to-carts of US
  visitors; units and sales in cents from the week's orders, every country, at the lines' prices before
  discounts and refunds, cancelled left out), site search terms and Google
  searches. A part (GA4 or Search Console) that failed is read again 6 hours later, alone, leaving the
  rest of the row as it was; a round stops at the first week that fails, so a broken Google never holds up
  the CRO round. A part saved as "not set up" by a copy of the app without Google is read once it is set up. Rows older than 400 days are
  removed. Saving a week twice overwrites it.
- `modules/cro/interest_words.py`: the word rules (groups, search words, "do we sell this?").
- `GET /api/cro/interest`: reads the newest 8 rows once and sums them up; no outside call.
- Frontend: `components/croInterest.jsx`, words in `lib/croInterest.js`, demo answer in `demo/modules/cro.js`.

Cost (measured on Ridhi, 14 Dec 2026): about 2 seconds and 4 GA4 calls plus 1 Search Console call per week; a row is
about 70-90 KB. The page's answer takes about 0.1 s to build on this computer the first time (0.04 s after), plus
reading 8 rows from Supabase (not yet measured: the table does not exist yet). The page makes **one** request when it
opens.

## 5. Error strategy

Nothing fails loudly: no save, money or stock depends on this page. Falls back quietly (logged): switch off, the store's time zone not readable (no read, never UTC), table
missing (the page names the SQL to run), GA4 or Search Console not read (that part is empty and the newest week's
state says why), fewer than eight weeks (cards wait). The weekly read never raises.

## 6. Switching on, and the way back

1. Run `new-database-sql/cro_interest.sql` in Supabase (owner).
2. Set `CRO_INTEREST_READ=on` locally and restart; the next CRO round reads eight weeks per store (about 20 s).
3. Check CRO › Customer interest for Ridhi and CPC; then set the same on the Droplet.

Way back: set `CRO_INTEREST_READ` off (the page then shows the weeks already read, with a note); to remove everything,
revert the commit and run `cro_interest_rollback.sql`.

## 7. Later (not approved)

- Claude's weekly summary of the four cards.
- Comparing with the same weeks last year (needs a year of stored weeks).
- Print tags in Shopify, so every product's print is known.
- Google Trends for the search words.
