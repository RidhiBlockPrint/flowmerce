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

Edited on the page ("Brands we watch", at most 12 per store since 12 Dec 2026, was 6), kept in the app's settings table like CRO's team notes. Since 12 Dec 2026 the editor can also add brands from the competitor list (section 14).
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

## 14. "They do it, we don't" (phase A of the competitor learning plan, owner's "Haan, phase A banao" 12 Dec 2026)

Why: the competitor research of 12 Dec 2026 (13 homepages of the playbook's direct competitors and Pottery Barn, read
in a browser) showed what is worth learning: what they show on their homepage that we don't, with the words as proof.
This makes that count every week from the reads Flowmerce already stores. Claude's ideas (phase 2 above) and "did it
work" (phase 3 above) come later, each with its own approval.

- **The signals** (`cro/homepage_signals.py`, pure, no new web reads): an order-by date for delivery, a gift card, a
  gift guide or gift shop, shop the look, a heading on the first screen, the craft named near the top (top bar and the
  first 3 sections), a store rating or review count (product grids left out), loyalty or rewards, a free gift over an
  amount (free shipping and returns are no gift) and press mentions. Each tick keeps the words it came from and the
  section's number.
- **The count** (`gaps`): per signal, which watched brands read successfully show it and whether we do. What they show
  and we don't comes first, most brands first. Brands not read (refused, failed, not yet) do not count; if our own
  homepage was not read, nothing is called a gap.
- **The page:** a "They do it, we don't" card at the top of CRO › Homepage ideas, from the same answer (still one
  request on open). Each row: the signal, "We don't" when it is a gap, how many brands show it, ours, and "See the
  words". One column of rows, so it reads the same at 390 px.
- **The brand list:** at most 12 per store (was 6). Ridhi's suggested list is now the direct competitors this reader
  can read (John Robshaw, Heather Taylor Home, Pomegranate, August Table, Juliska, Kim Seybert, Furbish Studio, Maison
  d'Hermine, Amanda Lindroth, Block Shop). Brooklinen and Parachute, on the old list, are no longer read unless the team
  adds them back; their stored reads stay. "From the competitor list" (`GET /api/cro/homepage-sites/suggest`, asked
  only when pressed) offers the active direct competitors of that store with a website from CRO › Competitors' list;
  on 12 Dec 2026 none of the 16 had a website yet. While `CRO_COMPETITORS` is off it reads nothing and says so.
- **Plain card (owner, 12 Dec 2026):** the card is titled "What other brands do that we don't" and lists "Ideas to try"
  (why it helps, "What we can do", and "See what they wrote"), then "We already do this"; places read "in the top bar",
  "near the top of the page" (first 3 parts) or "further down the page"; text is 14 px or larger.
- **Reviewer fixes (12 Dec 2026):** a service before "with" is no free gift ("free express shipping with your
  order", gift wrapping, monogramming); loyalty needs a programme word (not "reward yourself" or "the perks of
  linen"); press skips "featured in our ..."; a rating needs its number ("175k+ reviews", "rated 4.9"; five stars on a
  testimonial are one person's); more order-by forms ("Order by: 12/14", "cut-off: Dec 15", "last day to order"); the
  page reads only the listed sites' rows; when no watched brand was read, Updates says so instead of the card simply
  being absent.
- **Limits:** the read keeps headings, buttons and the first 240 characters of each section's text, so words further
  down a long section are missed; "near the top" is by section order, not screen position; pages built in the
  visitor's browser (Les Indiennes) and pages that are not Shopify (Saffron Marigold, D'Ascoli, Pottery Barn) are not
  read. Cloudflare refused our reader on 11 of 15 sites from this computer on 12 Dec 2026; whether it does from the
  Droplet is to be checked before relying on the weekly read there (no work-around).
- **Cost:** about 2.6 ms of work per page open and 3.4 KB more in the answer; the page answer took 0.11-0.13 s on live
  Ridhi data (local app) with 5 of 11 sites read. With 12 brands read every week the page reads up to 104 rows (8
  weeks), each with its sections, where it read up to 56 before. No Claude, no new table, no new switch: it shows whatever `CRO_HOMEPAGE_READ` has read.
- **Undo:** revert the change; nothing is stored, so nothing needs cleaning up. A saved brand list keeps working (a
  list of more than 6 would be cut to the first 6 by the old code).

## 15. "Where our homepage visitors go" (owner's "Haan, phase 1 banao", 12 Dec 2026)

Why: the owner asked for a competitor heatmap. A competitor's clicks cannot be seen by anyone outside that company, and
Clarity's export API has no click positions for our own site either (only the average scroll and click problems), so
a true heatmap cannot be built here. This card comes as close as real figures allow.

- **What it shows** (CRO › Homepage ideas, after "What other brands do that we don't", phones and computers apart):
  GA4's 8 most-opened pages after our homepage (the figures the weekly round already saves), each with the parts of
  our homepage that link to it ("Linked from: Main photo (near the top of the page), Shop by Categories ..."), or
  "Not linked from the homepage itself" for pages reached through the menu, search or the footer; then "Parts that
  send nobody to these pages": parts with links that lead to none of those pages; Clarity's average scroll in words;
  and the existing "Open heatmap / Watch recordings" links to Clarity's own screens for the real clicks.
- **How:** the weekly read keeps up to 20 link targets per part of the page (`homepage_read.parse`, `links`; 20 fits
  a product grid, Ridhi's best sellers had 13), for our own homepage only: watched brands are stored without them.
  `homepage_attention.onward` matches them to GA4's paths, folding both sides the same way (`same_page`: a product
  reached inside a collection, `/collections/x/products/y`, is the same page as `/products/y`; a market's language
  folder such as `/en-us/` is dropped; links to our myshopify.com address count as ours, other sites are left out). The links stay
  on the server: the side-by-side view does not receive them.
- **Shown per page, not per part:** on 12 Dec 2026 Ridhi's quilts page was linked from four parts of the homepage
  (main photo, categories, crafted, rooms) and GA4 cannot say which link was pressed, so a share per part would count
  the same visits four times.
- **First figures:** reads stored before 12 Dec 2026 have no links, so the card says it fills in after the next weekly
  read (or Sync now). A trial on 12 Dec 2026 with our live homepage's links (taken in a browser) and the stored GA4
  figures: on phones rectangle tablecloths 21.2% and quilts 17.3% of onward page views, both linked from the main
  photo and Shop by Categories; Best Picks, New Arrivals, Bring Color to the Table, Customer Reviews and From Our
  Journal led to none of the 8 most-opened pages (rechecked after the reviewer's fixes: GA4 reported those products
  at `/products/...`).
- **Wording (reviewer, 12 Dec 2026):** "Parts whose links lead to none of these pages" (not "send nobody": they may
  send a few visitors to other pages), and "No part of our homepage (as last read) links here" for pages reached
  another way. The Clarity sentence shows only when the store has a Clarity project id.
- **Limits:** only the 8 most-opened next pages are known (53% of onward page views on phones in the trial). The
  weekly reader was refused (403) by both our stores from the local computer on 12 Dec 2026; whether the server's
  weekly read gets through is not checked yet. The scroll figure is an average, not "how many reached each part"
  (that needs each part's height on screen: a headless browser or a monthly figure typed in from Clarity, not
  approved).
- **Cost:** no new request when the page opens (it comes in the existing answer); the matching took 0.25 ms on
  Ridhi's 17 parts; the card's part of the answer was about 6.5 KB; our read stores about 9 KB more per week.
- **Undo:** revert the change. Stored links are ignored by the old code.

## 16. "Did it work?" (owner's "Haan, banao", 14 Dec 2026; phase C of the competitor learning plan)

Why: the team is changing the homepage for Christmas (order-by date in the top bar, a gifts section, the gift card), and
the owner wants to know two weeks later whether more homepage visitors bought.

- **What the team does:** each idea of "What other brands do that we don't" has two buttons. **"We did this"** asks
  the day it went live on the store (today unless changed, at most 60 days back, not after today) and an optional
  short note. **"Not for us"** folds the idea into "Not for us (n)", with "Bring back".
- **What "We did this" saves:** the mark, one line in the CRO change log ("Homepage: Gift guide (note)", area theme),
  and one check in CRO › Experiments: the order rate of visits that start on the homepage (`/`), 14 days from the day it
  went live against the 14 days before, from Shopify (`experiments.py`: at least 200 visits a side, 95% sure). Pressing
  it again keeps the first mark; a retry after a half-saved try finds the line and check already saved (same day and
  idea, even with the note changed) and makes no second one. The day box defaults to the store's own day (New York
  for Ridhi, as the server checks it), not the viewer's day in India.
- **"Changes we made" card:** each change with "Checking: day 5 of 14" (complete days, as Experiments counts them, up to
  yesterday in the store's own time), then "The check is finished. See the result in Experiments", a link to
  Experiments, and GA4's weekly homepage order rate before and after (phones and computers): the newest stored 28 days
  that end before the day it went live, and the first 28 days that start on or after it, which come with the weekly
  read about 4 weeks later (the card gives the date). "Undo" removes the mark; the change-log line and the check stay
  until deleted on their own tabs.
- **Where marks live:** in `cro_homepage_idea.marks` of our newest stored week (the column made on 7 Dec for this). The
  newest mark of an idea wins across the 14 weeks the page reads, and each new week's row starts with the team's
  current marks (only on its first save, so a retry of that week's figures does not overwrite a mark made since);
  marks therefore do not age out. No new table, no new SQL. Two marks saved in the same second can overwrite each
  other (the second save writes the whole set); pressing again fixes it, and a lost "We did this" finds its line and
  check again.
- **Limits:** a before and after is not a fair test (the card says so): Christmas, sales and ads change sales too, and
  the change log shows what else changed. Shopify's check is for all devices together. Ridhi has about 1,600 visits
  starting on the homepage in 14 days (3,178 in the 4 weeks 9 Nov to 6 Dec), above the 200 needed; Cotton Print Club
  is not checked. Marks can be saved only after the first weekly read has stored a week.
- **Cost:** the page still makes one request when it opens; that request reads up to 14 stored weeks of our figures
  instead of 1 (0.11-0.13 s on live Ridhi data, local app, 36 KB answer). Pressing "We did this" reads the change log
  and Experiments once and writes up to 3 rows. No Claude, no Shopify call on this page.
- **Also shown elsewhere:** the checks carry `rec_key` `homepage:<idea>`, so they also appear where CRO lists its
  fixes' results (Recommendations' "Did our fixes work?" and the morning brief).
- **Undo:** revert the change. Stored marks are ignored by the old code; change-log lines and checks stay and can be
  deleted on their own tabs.

## 17. "Ideas for this week": Claude's ideas, held to evidence (owner's "Haan, (a) banao", 14 Dec 2026; phase B)

- **What it is:** a card at the top of CRO › Homepage ideas with at most 5 ideas for our homepage, written by Claude.
  Each idea says what to change and where, why (one or more of our figures), which brands do it (their exact words),
  how we will know, and how sure it is. "We did this" / "Not for us" work as in section 16: an idea about one of the ten
  signals shares that signal's mark; another idea's key is `idea-<made, UTC YYYYMMDDHHMMSS>-<n>`, new each time ideas
  are made, so a mark never moves to a different idea. An idea made again since can still be undone.
- **The evidence check, in code** (`cro/homepage_claude.py`, `check`): an idea is kept only if
  - it quotes at least one watched brand that was read in the last 4 weeks (not us), and every quote is in that brand's
    stored words, as whole words. Spaces, capitals, double quote marks, dashes and invisible marks are ignored; a quote
    is at least 2 words and 8 characters. A quote with "…" in the middle is dropped;
  - it names at least one of our figures, every one matching the stored figure to 0.1;
  - its measure is one Flowmerce reads: the homepage order rate, the next-page share of a page in our figures, or
    Clarity scroll;
  - it is not about a signal already marked done or not for us;
  - it promises no delivery date (owner, 16 Dec 2026, applying the rule of 9 Dec: no order-by date or Christmas
    delivery promise until a real date is set from the shipping times). Claude is told so, and an idea about the
    order-by signal, or whose own words say "order by", "last day to order", a shipping cut-off or deadline, "Christmas
    delivery", "before Christmas", any deadline, or "order/arrive/ship/deliver by" a date or holiday, is dropped as
    `order_by_promise` (`DEADLINE_WORDS`; counted in the log, the page shows only how many ideas were left out).
    "Arrive by phone", "in order by price" or "delivered by DHL" are kept. Brands' quotes may still say it: only our
    idea's own words are checked. The "They do it, we don't" cards no longer suggest an order-by line or "the last
    shipping day" (order-by date: "not for us yet"; gift card: on the homepage and in the top bar). Found on the first live run (15 Dec 2026): Ridhi's top idea was a
    Christmas order-by date in the top bar.

  Dropped ideas are counted by reason in the log and as "N ideas left out" under the card.
- **What Claude gets:** each homepage's sections (headings, buttons, prices, start of the text), the signal table, our
  named figures (for example `phone.home_order_rate_pct = 5.6`) and the team's marks. No customer data and no names of
  who marked.
- **When:**
  - **Weekly:** once a store's weekly read is complete (no site left to retry, GA4 read), one call. A week that already
    has ideas or an error is not asked again, so a failure never spends twice. It waits while the button's call runs.
    A week not ready then (too few brands, no figures) gets no ideas by itself; the button can ask once it is ready.
  - **On request:** "Make new ideas" asks again, at most once a day per store (the store's own day; a failed try counts,
    as it was paid for). It is refused before anything is spent when either switch is off, Claude is not set up, fewer
    than 2 brands were read, the figures are missing, or the week's budget is used up. Pressed while ideas are being
    made, it answers that they are. While Claude writes, the page asks
    `GET /api/cro/homepage-ideas/make` every 5 seconds, and only then.
- **Storage:** `cro_homepage_idea.ideas` of the newest stored week (an object: `made_at`, `by`, `model`, `brands`,
  `items`, `dropped`, and `error` / `error_at` when the newest try failed) and `cost_usd` (added up per week). No new
  SQL.
- **Switch and cost:** `CRO_HOMEPAGE_IDEAS` (off by default; needs `CRO_HOMEPAGE_READ`). Budget kind `cro_homepage`,
  estimate $0.20 a call. Expected about $0.10-0.15 a call: about 37,000 characters of reads, medium effort, up to 16k
  tokens out. Not yet measured on a live call.
- **Error strategy:**
  - **Loud:** the button's refusals.
  - **Quiet and logged:** the weekly call not ready, over budget or failing. The error is kept with the week and shown in
    Updates, and the last ideas made stay on the page.
- **Limits:**
  - Ideas need at least 2 watched brands read. On 14 Dec 2026 one week was stored (7 Dec, 6 brands read for Ridhi).
    Whether the Droplet's reads are refused by Cloudflare is still to be checked, and Cotton Print Club has no watched
    brands, so it gets no ideas.
  - The check stops made-up quotes and figures, not a weak idea; "Not for us" is the last filter.
  - A week with a site that keeps failing gets its ideas only once the read is complete.
  - Christmas traffic colours any check of December changes.
- **Undo:** switch `CRO_HOMEPAGE_IDEAS` off (nothing is asked or spent and the card goes), or revert the change. Stored
  ideas stay in the column and the old code ignores them.

## 18. A plainer page and "Quick fixes for our homepage" (owner's "Haan, box ke saath", 14 Dec 2026)

Why: the owner found the page hard to follow ("kuch samaj ni aa raha"): theme names such as "Cpc bf deals" and "App
block", the strip at the top shown twice, figures in 11.5 px with no meaning, a duplicate pages table and long detail
before the things to do. Frontend only (`croHomepage.jsx`, `lib/cro.js`); no server change, still one request on open.

- **Order:** Quick fixes, Ideas for this week, Changes we made, What other brands do that we don't, Where our homepage
  visitors go, Our homepage in numbers, Each homepage part by part (folded), Offers calendar (opened on demand),
  Brands we watch.
- **Quick fixes** (`homepageChecks(site, today)`, pure; `today` is the store's own day, passed in):
  - **Main photo:** the first part below the strip, when it has pictures and no heading or button (a first part
    with no pictures is not checked).
  - **Offers:** the strip's words and every heading; each "N% off" counts once, all "$N off" amounts count as one
    (a spend-more ladder). Buttons are left out ("Quilts up to 61% off" is one sale's detail). Two or more is a fix.
  - **Season words over:** Thanksgiving from 1 Dec to 31 Oct; Black Friday and Cyber Monday from 8 Dec to 31 Oct;
    Halloween from 8 Nov to 31 Aug; Fall as a season ("Fall collection", "for fall", never "fall in love") from 1 Dec
    to 31 Aug; Christmas from 28 Dec to 30 Sep; Valentine's Day from 16 Feb to 30 Nov. The first place each is seen
    is named.
  - Only our own store, and only once its homepage is read; a watched brand gets no fixes.
- **Plain names** (`sectionName`): a kind that says what the part is wins ("hero" is "Main photo"); otherwise the
  part's words name it (an offer before trust badges, then reviews, sign-up, our story, Instagram); then generic kinds
  ("custom_content" is "Content block"); any kind with "product" in it is "Product row" before its words are read
  ("Sale price" and "(120 reviews)" are no offer); a numbered app block is "Block from an app". `topStripText`
  compares messages the theme separates (| · •) whole and, inside one message, drops any run of 4 or more words
  already said (shorter repeats stay); `pricesText` gives the range with the price's own money sign.
- **Figures:** each with one line of meaning; `orderRateVerdict` calls homepage visits lower or higher than the store
  when they differ by more than a tenth.
- **Limits:** the season dates are fixed rules, not a calendar of each year's sales; a theme that writes an offer in a
  button only, or as a picture, is not counted; the checks read the newest read of our homepage, so a fix made today shows as
  fixed after the next weekly read, or at once with "Check again now" (section 19).
- **Undo:** revert the change (one page and its helpers).

## 19. "Last checked" and "Check again now" (owner's "Haan, jod do", 18 Dec 2026)

Why: a teammate took the "3 different offers" fix for an old one. It was right (all three offers were on the site that
day), but the card showed only the week, and after a fix it would have stayed until the next Tuesday.

- **Card:** Quick fixes says when our homepage was last read, in the store's time. If it could not be read, the card
  gives the reason instead of disappearing. "Each homepage, part by part" shows each site's own read time too.
- **Button:** `POST /api/cro/homepage-ideas/check` (`homepage_ideas.check_now`) reads our own homepage only, at once
  (about 2 seconds), and saves it as our row of this week. No Claude, no GA4, nothing about the watched brands, the
  figures or the team's marks. At most once a minute per store. Not shown to a person who may only view CRO.
- **A read that does not work** saves nothing: the person is told why, and the last good read stays.
- **The weekly read still comes:** a check made before Tuesday noon does not stand in for it (`too_early`), and a weekly
  read that fails does not replace a good check. The Offers calendar compares the newest week in which we and a watched
  brand were both read.
- **Limits:** a check replaces our earlier read of the same week, offers included, so the calendar keeps the newest one.
  The tap checks' list of tools is renewed by the weekly read only; after a check between Tuesday noon and that read
  (within the hour) it waits for the next week.
- **Undo:** revert the change; nothing new is stored.
