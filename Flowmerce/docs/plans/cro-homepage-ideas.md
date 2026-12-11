# Plan: CRO Homepage ideas (our homepage against competitors and top D2C brands)

Status: **phase 1 built and committed** (11 Dec 2026; tables run in Supabase and switched on locally the same day) (owner's "Yes, build phase 1", 11 Dec 2026): read and compare, no Claude.
Phases 2 and 3 are not approved. Differences from this plan: the switch is read in `homepage_ideas.py`, not
`config.py`; `service.py` and `globals.css` were not changed; next-page shares are counted against all next-page
views (250 rows), not the top 30 of the trial, so they read lower (tablecloths 21.7% rather than 30% on phones).
Written 11 Dec 2026 after the owner's "Yes, write the plan". The
trial of 11 Dec 2026 (section 3) was read-only: nothing in the project, the database or the stores was changed.

## 1. The goal

Owner, 11 Dec 2026: compare our homepage with top competitors and top D2C brands. See where their homepages get the
most clicks, so we can take ideas and know how our homepage should look. The software gives the recommendations, and
they must not be generic.

## 2. What is possible, and what is not

- **Another brand's clicks cannot be seen.** Clicks are recorded only by tools installed on that brand's own site
  (its Clarity, Hotjar or GA4). Paid tools such as Similarweb estimate traffic, not clicks. A "competitor heatmap" would
  be a guess, so this page never shows or estimates one.
- **What can be seen, from facts:**
  - **Their homepage, read every week**, from the public page only: the order of the sections, headings, buttons,
    offers and prices, the top bar, the menu and the newsletter offer.
  - **What stays on their homepage week after week.** Big D2C brands test their homepage all the time, so a section
    that stays for many weeks is probably working for them. This is the closest honest signal to "where their clicks
    go", and the screen labels it as a sign, not proof.
  - **Our own homepage, from our own data:** where visitors go next (GA4, US visitors), how homepage visitors buy
    (GA4), and how far they scroll, how often they come straight back and how often scripts fail (Clarity).
  - Their real visitors' page speed (Google's Chrome UX Report). `cro/speed_tests.py` already reads any website.
- **Every idea must name one of our own figures and the competitor evidence behind it**, plus how to measure the
  result. An idea without one of our figures is dropped before it reaches the screen.

## 3. The trial (11 Dec 2026, read-only)

- **Homepages read on a phone-sized screen** (375 px, in the browser pane): Ridhi, Heather Taylor Home, John Robshaw
  and Brooklinen. All four opened; none blocked the read.
- **Read without a browser** (a plain web request, the way the server would read): the Shopify stores Ridhi, Heather
  Taylor, John Robshaw, Brooklinen and Pomegranate return every section's id and heading in their HTML, in 0.6-11 s,
  140 KB to 1.6 MB each. Les Indiennes returned no sections: its page is built in the visitor's browser. None of the
  six `robots.txt` files forbids reading the homepage.
- **Ridhi's own figures** (US visitors, 13 Nov - 10 Dec 2026):
  - Visits that start on the homepage buy more than the store as a whole: 5.6% vs 2.9% on phones, 7.9% vs 4.9% on
    computers (GA4 transactions per session).
  - Where phone visitors go next from the homepage: rectangle tablecloths 30%, quilts 22%, napkins 4%, pillow covers
    4%, search 3%. GA4 says which page they went to, not which homepage link they pressed (the hero or the category
    row); only Clarity's heatmap screen shows that.
  - Clarity (only 7-11 Dec stored so far, 85 phone visits): phone visitors scroll 18% of the homepage on average. The
    page is 8.9 phone screens long, so that is about the first 1.6 screens. 18% come straight back. A script error is
    recorded in 68% of phone homepage visits.
- **What the competitors put first** (phone):
  - Brooklinen: an offer heading with a button ("Ends Soon: 25% Off"), a gift delivery date in the top bar ("Order by
    12/18 ... by 12/24"), Gift Guide first in the menu, three bundle sections and review counts on every product card.
  - Heather Taylor: holiday in the hero, then new products, the Holiday Collection, an Ornament Shop and gifts under $50.
  - John Robshaw: one heading and one button in the hero, then favourites and categories.
  - Ridhi: a 4-photo slider with no heading or button, the first photo going to Quilts. The festival banner sits 1.4
    screens down, at the edge of what most phone visitors see. "Best Picks For You" repeats Best Sellers' quilts.
- **Five ideas came out of it**, each with its figures: put Christmas and gifting on the first phone screen (tablecloths
  first, since they take 30% of the next clicks); give the hero a heading and a button; replace the repeated Best Picks;
  test a table set (tablecloth + napkins); have a developer check the script error. This is the shape the page's ideas
  must have.

## 4. What the screen shows (CRO › Homepage ideas, one request on open)

A new sidebar page after Page attention: `{ to: '/cro', tab: 'homepage', label: 'Homepage ideas' }`. One store at a
time (on "All" it shows CRO's usual one-store message). It loads `GET /api/cro/homepage-ideas?brand=` once, with
stored answers only; nothing is read from outside when the page opens.

1. **Ideas for this week:** at most 5, most money at stake first. Each one says: what to change and where, our figure,
   the competitor evidence (brand, section, how many weeks it has stayed), how sure it is, and how to measure the
   result (for example the share of homepage next clicks to the festival collection, or the homepage order rate).
   The team can mark an idea "Done" or "Not for us"; phase 3 then shows before and after.
2. **Our homepage in numbers:** where visitors go next (top 8, phones and computers), the homepage order rate against
   the whole store, Clarity's scroll, straight-back and script-error figures, with the days they cover.
3. **Side by side:** each brand's sections top to bottom (ours first), with offers, prices and the top bar, and a mark
   on what changed since last week and how many weeks each section has stayed.
4. Notices (a site that could not be read, too few Clarity days, the weekly read is off) go to Updates, as on every
   CRO page; never boxes on the page.

At 390 px the side-by-side part becomes one brand at a time, picked from a list.

## 5. How it runs

- **Weekly, in the background, behind a switch that is off by default** (`CRO_HOMEPAGE_READ`), like the lab tests: its
  own thread in `cro/scheduler.py`, never inside the CRO round. Each store's own homepage and its brand list are read
  once a week, one site at a time, then our figures, then Claude.
- **Reading a homepage:** one plain web request per site per week, with a time limit, a clear name for Flowmerce in
  the request and no retry beyond two. A site whose `robots.txt` forbids it, or that refuses, is shown as "could not be
  read", never worked around. HTML is parsed with Python's own `html.parser` (no new package). A site built in the
  browser (Les Indiennes) gets the same "could not be read" note in phase 1.
- **Our figures:** GA4 next pages from the homepage (`pageReferrer` = the homepage, US visitors, the last 28 complete
  days, per device), GA4 homepage landing figures, and the stored Clarity rows for `/` (already read every day for Page
  attention). Reuses `seo/integrations/google.py` and `cro/attention.py`.
- **Claude:** one call per store per week through `seo/integrations/claude.py`, recorded and limited by
  `seo/services/ai_budget.py` under a new kind, `cro_homepage`. The prompt holds only page structure and our own
  totals: no customer data. Measured from the trial's size (about 15,000 words of input and 2,500 of output) on the
  current model (Opus 5.5 at $4 / $20 per million): about $0.11 per store per week, about $1 a month for both stores.
  A "Refresh" button may ask again at most once a day per store.
- **Server cost:** one homepage at a time, at most 1.6 MB of HTML, read and dropped; under 10 MB at the peak and a
  minute or two of mostly waiting, once a week. Nothing runs when the page opens.

## 6. Storage (new SQL, run by hand in Supabase)

`new-database-sql/cro_homepage.sql` (and `cro_homepage_rollback.sql`), schema `flowmerce`:
- `cro_homepage_read`: one row per store, site and week: the site's address, the business date read (YYYY-MM-DD in the
  store's time zone), the read time (UTC), status (`read`, `refused`, `not_readable`, `failed`), the message, and the
  sections as JSON. Kept 400 days, so weeks on page can be counted. Saving the same store, site and week twice
  overwrites the row.
- `cro_homepage_idea`: one row per store and week: the ideas, the figures they were built from, the cost, and the
  team's marks (Done / Not for us, by whom, when).

## 7. The brand lists

Edited on the page ("Brands we watch", at most 6 per store), kept in the app's settings table like CRO's team notes.
Suggested start (from the owner's playbook of 8 Dec 2026, `cro-drop-points.md` section 12, plus two large home-textile
D2C brands):
- **Ridhi:** John Robshaw, Heather Taylor Home, Pomegranate, Block Shop, Brooklinen, Parachute.
- **Cotton Print Club:** to be chosen by the owner.

## 8. Error strategy

- **Fails loudly:** nothing. No save, money, stock or shipping depends on it.
- **Falls back quietly (and logs why):** the switch is off or no brands are listed (the page says so in Updates); a
  site refuses or cannot be read (its column says "could not be read" with the reason); GA4 or Clarity cannot be read
  (ideas are not made that week, and the last week's stay with their date); Claude is over budget or fails (same).
- **Log only:** each site's read time and size, Claude's cost.

## 9. Files (to be approved before building)

Create:
| File | Why |
|---|---|
| `src/flowmerce/modules/cro/homepage_read.py` | Read and parse one homepage into sections; robots.txt check; week-on-week comparison |
| `src/flowmerce/modules/cro/homepage_ideas.py` | Our figures (GA4 next pages, homepage landing, Clarity `/`), the Claude prompt, the evidence check that drops ideas without our figures, the stored answer for the page |
| `new-database-sql/cro_homepage.sql`, `cro_homepage_rollback.sql` | The two tables in section 6 |
| `frontend/src/components/croHomepage.jsx` | The page in section 4 |
| `tests/unit/cro/test_homepage_read.py`, `tests/unit/cro/test_homepage_ideas.py`, `frontend/tests/cro-homepage.test.mjs` | Tests (section 10) |

Change:
| File | Why |
|---|---|
| `src/flowmerce/modules/cro/api.py` | `GET /api/cro/homepage-ideas`, the brand list save, the Refresh and idea marks |
| `src/flowmerce/modules/cro/scheduler.py` | The weekly thread behind `CRO_HOMEPAGE_READ` |
| `frontend/src/lib/cro.js`, `frontend/src/lib/routes.mjs`, `frontend/src/views/Cro.jsx` | The tab, the sidebar item, the tab switch |
| `frontend/src/demo/...` (the CRO demo answers) | A demo answer so the demo preview shows the page |
| `frontend/tests/routes.test.mjs` | The agreed menu list gains "Homepage ideas" |
| `.env.example`, `docs/development/setup.md` | The new switch |
| `CHANGELOG.md`, `docs/FILE_REGISTRY.md`, `docs/02-connectors-and-apis.md`, `docs/development/roadmap.md`, this plan | Documentation in the same change |

## 10. Tests (with teeth)

- Parsing: a saved Shopify homepage gives the sections in order with headings, buttons and prices; a page with no
  sections gives `not_readable`; a `robots.txt` that forbids `/` stops the read before the homepage is asked for.
- Weeks on page: a section present 3 weeks running counts 3; one that disappears and comes back starts again at 1; a
  week the site could not be read does not break the count.
- Week boundaries in the store's time zone: Sunday 23:59 and Monday 00:00 fall in different weeks.
- Our figures: the GA4 body has the US filter and the homepage referrer filter (both forms of the address); `/` itself
  is left out of the next pages; shares add up to at most 100%.
- The evidence check: an idea with no figure of ours is dropped; one naming a figure that is not in the facts is
  dropped; at most 5 are kept.
- Budget: a refused budget makes no Claude call and keeps last week's ideas.
- Frontend: one request on open; the sidebar order; at 390 px one brand at a time.
- Each test is checked against a deliberately broken copy of the code. A browser check at 390 px and 1280 px.

## 11. Phases

1. **Read and compare (no Claude, no cost):** the weekly read, storage, and the page's parts 2 and 3.
2. **Ideas:** Claude's weekly ideas with the evidence check (part 1).
3. **Did it work:** Done / Not for us marks and before / after for 14 days, and weeks-on-page once enough weeks are
   stored.

Each phase ships behind `CRO_HOMEPAGE_READ`, is switched on locally first, then on the server, through a pull request
into `ridhi-apps/flowmerce-main` with the owner's yes.

## 12. Open questions for the owner

1. Approve the brand list in section 7, and choose Cotton Print Club's brands.
2. Approve the Claude cost (about $1 a month for both stores, inside the $100 monthly budget).
3. Where each section sits on the page (screens down) is not in the HTML, so phase 1 compares the order of sections
   and Clarity's scroll percentage, not exact positions. Exact positions, and reading sites built in the browser such as
   Les Indiennes, need a screenshot from Google's page test cut into pieces for Claude to read. That needs one new
   Python package (Pillow) and its own approval. Leave it for later?
4. Clarity holds only a few days so far (from 7 Dec); scroll figures become reliable after about 4 weeks. Start
   phase 1 now anyway?

## 13. Undo

Switch `CRO_HOMEPAGE_READ` off (nothing is read or spent), remove the sidebar item, and run
`cro_homepage_rollback.sql` to drop the two tables.
