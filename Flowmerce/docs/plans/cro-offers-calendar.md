# Plan: CRO Offers calendar and "did our change work?"

Status: **phase 1 built and committed; column added in Supabase 12 Dec 2026** (owner's "Yes, build phase 1", 12 Dec 2026). Phases 2 and 3 are not
approved. Phase 1 adds only the `offers` column (section 6's `source` column and day table come with phases 2 and 3).
Written 12 Dec 2026 after the owner chose "Offers calendar + results". The checks in section 3 were read-only: nothing in the project, the database or the stores was changed.

## 1. The goal

Owner, 11-12 Dec 2026: make Homepage ideas more useful and more scalable. Show what competitors do, what we can do,
and give insights Shopify and other platforms do not. This plan covers two of the ideas offered on 12 Dec:

- **Offers calendar.** Which brand runs which offer, and when: how much off, the free-shipping threshold, codes,
  deadlines, events (Black Friday, Gift guide). This year's weeks are built as the weekly read goes on. Last year's
  weeks come from the Internet Archive. With both, the team can plan our own sales ahead of competitors' sales.
- **Did our change work?** When our own homepage or our offer changes, the app notices it on the day, writes it in
  the change log, and measures orders before and after with the experiment maths CRO already has. Nobody has to
  remember to log it.

Not in this plan: competitor ads (Meta Ad Library trial), Claude's weekly brief (Homepage ideas phase 2), money lost
per drop point.

## 2. What is possible and what is not

- We see only what a shopper sees on a public homepage. We never see competitors' sales, clicks or results, so a
  competitor's offer can be shown but never "measured".
- Competitors' full product and price lists cannot be read. On 12 Dec 2026, 5 of the 6 watched brands refused
  `/products.json` (403); only Parachute answered. We do not work around a refusal.
- An offer is read from words on the homepage (top bar, hero, banners). An offer shown only in the cart, by email or
  in a pop-up is not seen.
- Last year comes from the Internet Archive (web.archive.org), only for the days it saved. A large brand has many
  days; a small brand may have very few.
- Our own results come from Shopify's sessions report, as in Experiments today. A before/after comparison is not an
  A/B test: ads, the season or a sale in the same days also move the number. The page says so, as Experiments does.

## 3. What the checks showed (12 Dec 2026, read-only)

**Offers in this week's stored reads.** A simple word reader over the sections already stored found:

| Site | Offer words found |
|---|---|
| ridhiblockprint.com | Sale, up to 70%, 10% / 15% off, 45-47% off on products |
| cottonprintclub.com | Sale, up to 70%, $105 / $135 off, code XMAS15, free shipping on all orders |
| brooklinen.com | 25% off, up to 40%, ends soon, gift guide, free shipping over $100 |
| pomegranateinc.com | 25% off, 40% off (with a countdown timer), gift guide, free shipping over $150 |
| heathertaylorhome.com | Free ground shipping over $250 |
| johnrobshaw.com | Free ground shipping, sale |
| parachutehome.com | Free shipping on every order, gift guide |
| blockshoptextiles.com | Sale |

The first insight comes from this week's data alone: our discounts (up to 70%) are much deeper than the watched
brands' (25-40%), and our free shipping starts lower than theirs ($100-$250).

**Last year from the Internet Archive.**

| Site | Saved days, Nov-Dec 2025 | Example |
|---|---|---|
| brooklinen.com | 23 | 26 Nov 2025: "25% off, Black Friday"; 17 Dec 2025: free shipping only. |
| pomegranateinc.com | 2 | 2 Dec 2025: free shipping over $150. |

Our section reader worked on the archived pages unchanged (11 and 16 sections). Each page took 8-12 s, and the list
of saved days took about 1 s.

## 4. What we build

### A. Offer reader (pure, no new requests)

`offers(sections)` reads the stored sections of one site and week and returns:
- the biggest "% off" and "up to %";
- "$ off" amounts;
- the free-shipping threshold ($ amount, or "all orders");
- codes;
- deadlines ("order by 12/18", "ends soon / today");
- event words (Black Friday, Cyber Monday, gift guide, Christmas, Memorial Day, Labor Day, July 4th).

Each offer keeps the section it came from (top bar, hero, banner). Product-card prices ("45% off" on one product)
are kept apart from store-wide offers, so one sale product does not look like a store-wide sale.

### B. Offers calendar (on the Homepage ideas page)

- **Layout.** A card "Offers calendar" below "Homepages, top to bottom". Rows are the brands, ours first; columns are
  the weeks.
  - Default: the last 12 weeks. A switch shows the same weeks last year.
  - Each cell shows the biggest offer, the free-shipping threshold and an event word. Empty weeks stay empty.
  - Phones (390 px): one brand at a time, as a list of weeks.
- **Comparison line.** "Our biggest offer this week: up to 70%. Watched brands: 25-40%. Free shipping: ours from $X,
  theirs $100-$250."
- **Next season.** A short "this time last year" list for the coming 4 weeks: "Last year Brooklinen started 25% off
  on 26 Nov." It appears only where last year's data exists.
- **Loading.** The calendar is loaded only when the card is opened (rule "a tab, drawer or Show more loads only when
  opened"). The page then makes 2 requests at most.

### C. Last year from the Internet Archive

- **What is read.** For each watched brand and our own stores, one saved homepage per week for the 52 weeks before
  the first live read. It uses the Archive's public list of saved days and its original-page address (`id_`).
- **Polite and light.** One request at a time with a short pause. At most 10 pages per store per hourly check, inside
  the existing `cro-homepage` thread. Filling one store's year takes about a day of checks and is never repeated; a
  week the Archive did not save is marked "not saved" and not asked again.
- **Storage.** The same table, marked `source = 'archive'`. These rows never take part in "New / Changed" marks.

### D. Did our change work?

- **Daily read.** Our own homepage is read **once a day**: 1 request per store, about 6-9 s. Competitors stay weekly.
  This dates a change to the day, which a before/after needs.
- **What counts as a change.**
  - A section is added, removed, or its headings change.
  - The offer changes (for example "up to 70%" becomes "up to 50%", or the free-shipping threshold moves).
  - Text noise does not count. A rolling top bar can change its order, and the comparison ignores that.
- **When a change is found:**
  1. One line goes in the CRO change log (`cro_change_log`), as if the team had written it: "Homepage: new section
     'Best picks'; offer up to 70% → up to 50%".
  2. An experiment starts automatically, if the owner agrees (open question 2), the way "fix marked done" already
     starts one (`service._track_done`):
     - section changes: homepage visits (`/`), conversion rate, 14 days against the 14 days before;
     - offer changes: the whole store's conversion rate, plus average order value.
     It is linked by `rec_key = homepage:<store>:<date>`, so it is never added twice. The result and confidence come
     from the existing `experiments.result`.
- **Screen.** A small list "Our homepage changes" on Homepage ideas shows each change with "Did it work?" (Won / Lost
  / Too early / Not sure) and a link to the experiment.

## 5. How it runs and what it costs

| Part | When | Requests | Server cost |
|---|---|---|---|
| Competitors' homepages | weekly (as now) | 6 per store | as now |
| Our homepage | **daily** (new) | 1 per store | about 8 s a day, one page in memory at a time |
| Last year (Archive) | until filled, at most 10 per hourly check | about 52 per site, once | fills within about a day, then nothing |
| Offer reader, change check | after each read | none | milliseconds |
| Page | on open | 1 (+1 when the calendar is opened) | reads `site, week_start, offers` only, at most 64 weeks |

It stays behind `CRO_HOMEPAGE_READ`. The archive fill gets its own switch, `CRO_HOMEPAGE_ARCHIVE` (off), so it can be
stopped on its own.

## 6. Storage (new SQL, run by the owner in Supabase)

`new-database-sql/cro_offers.sql` (with a rollback file):
- `cro_homepage_read`:
  - new column `offers jsonb not null default '{}'` (small; the calendar reads only this);
  - new column `source text not null default 'live'` (`live` or `archive`).
- `cro_homepage_day` (new): our own homepage, one row per store and day (date, sections, offers, read_at). It is used
  to spot a change on the day. Kept 90 days; the weekly table keeps the long history.
- `KEEP_DAYS` for `cro_homepage_read` goes from 400 to 800 days, so last year's season stays next to this year's.
- **Backfill (with your yes):** fill `offers` for the rows already stored, from their own sections. First a dry run
  that shows the counts, then the backup and the real run.

## 7. Error strategy

- **Loud:** nothing. No save, money or stock depends on it.
- **Quiet, logged:**
  - an Archive request that fails: tried at the next check, never more than 3 times a week;
  - a week the Archive did not save: marked, not asked again;
  - a daily read that fails: tomorrow's read compares with the last good one;
  - an experiment that cannot be started: the change is still logged, and the reason is shown.
- **Never:** a failed or refused read counts as a change. It cannot start an experiment or show sections as "gone".

## 8. Files (to be approved before building)

| File | Change |
|---|---|
| `src/flowmerce/modules/cro/homepage_offers.py` (new) | offer reader, change check, calendar answer |
| `src/flowmerce/modules/cro/homepage_archive.py` (new) | Internet Archive saved-day list and page read (polite, own switch) |
| `src/flowmerce/modules/cro/homepage_ideas.py` | daily read of our homepage, offers saved with each read, change log and experiment on a change, KEEP_DAYS |
| `src/flowmerce/modules/cro/api.py` | `GET /api/cro/homepage-offers` (the calendar, loaded when opened) |
| `frontend/src/components/croHomepage.jsx` | Offers calendar card, "Our homepage changes" list |
| `frontend/src/lib/cro.js` | offer words and cell text |
| `frontend/src/demo/modules/cro.js` | demo answers (made-up brands) |
| `new-database-sql/cro_offers.sql`, `cro_offers_rollback.sql` (new) | section 6 |
| tests: `tests/unit/cro/test_homepage_offers.py`, `test_homepage_archive.py` (new), `test_homepage_ideas.py`, `frontend/tests/cro-homepage.test.mjs` | |
| docs: setup (`CRO_HOMEPAGE_ARCHIVE`), `.env.example`, CHANGELOG, FILE_REGISTRY, connectors doc (Internet Archive), roadmap | |

## 9. Tests (with teeth)

- **Offer reader:** "Up to 70%" against "70% off" against one product's "45% off"; "$105 off"; free shipping
  "over $100", "on all orders", and none; codes; "order by 12/18"; no offer; a price that only looks like a threshold.
- **Change check:**
  - a section added, removed or renamed;
  - the offer changed;
  - the same content in another order (no change);
  - a failed read (never a change).
- **Days and weeks (store time):** a change seen just after midnight is dated that day; the daily read once a day,
  at month end and at year end.
- **Experiment from a change:** started once per day; a repeat run adds nothing; the before window is the 14 days
  before the change.
- **Archive:**
  - a week with no saved page;
  - the saved-day list failing;
  - a saved page that is not a Shopify page;
  - the 10-per-check limit;
  - never a request to any host but web.archive.org;
  - the switch off.
- **Screen:** the calendar at 390 px and 1280 px, empty weeks, last year switch, and 1 request on open (2 when
  opened). Every check also gets a deliberately broken copy that must fail.

## 10. Phases

1. **Offers from the reads we already have**, the calendar card (this year) and the backfill. No new outside calls.
2. **Daily read of our homepage**, the change log line and "Did it work?" experiments.
3. **Last year from the Internet Archive** (own switch).

Each phase is a separate PR. The switch stays off on the Droplet until it has run locally.

## 11. Open questions for the owner

1. Is the order of phases right, or should last year's calendar (phase 3) come first for the coming sale season?
2. When our homepage changes, should the experiment **start by itself** (it can be deleted), or should the team be
   asked first in Updates? Suggested: start by itself, as "fix marked done" does today.
3. Is it fine to read web.archive.org? It is a public library of saved web pages, read politely; the page will name
   it as the source.
4. CPC has no watched brands yet; its calendar would show only CPC. Which brands should CPC watch?

## 12. Undo

- Turn the switches off: the reads stop and the page keeps what is stored.
- Run `cro_offers_rollback.sql` to drop the new columns and the day table.
- Revert the PR, then delete the experiments and change-log lines whose `rec_key` starts with `homepage:` (dry run
  with counts first).
