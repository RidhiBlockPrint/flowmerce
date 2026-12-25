# Plan: CRO Page attention, "Got worse / Got better" (read only)

Status: **built 17 Dec 2026** (owner: "Haan, banao", with 5 of 7 days, the correction within the device view shown,
each device judged on its own, Part B now, and the whole table in 15px text). Not pushed. Differences from the plan
below, most from the reviewer's read of the build: a day counts as read only when both Clarity reads are stored, the
whole-page rows and the per-device rows (so the partial first read of 6 Dec does not count, and comparisons start on
19 Dec); "two windows on one day" is settled per page and device, not per day, because the two reads are saved and
retried apart (CPC, 14 Dec: devices at 07:03 UTC, whole pages at 07:22); the answer is kept for the day only once
yesterday has both reads; two opens at once read once; "New this week" needs sessions this week; a figure with none in
either week is "No clear change" and not counted in the correction; days read "Dec 16" as elsewhere in the app; the
sessions show "was N" under them. Added the same day (owner: "flowmerce me bhi pata chale ki why page decrease"):
under a page that got worse or better, a box says why in plain words (which figure moved, the likely cause from the
change log's own words, what to do). Left as it is: a read that fills exactly 8,000 rows also drops its oldest day (it
cannot tell whether that day was cut). Revised the same day after the reviewer read it against the code (the weeks are
calendar days, the kept answer, the base for each figure, the correction, the read cut, Homepage ideas sharing the
read).

Asked by: the manager, in the team chat (17 Dec 2026): "please let us know when CRO points are implemented ... clarity -
filter page increase decrease". The owner: "Clarity wala filter ka plan banao". Read here as: on Page attention, show
which pages got worse or better than the week before in Clarity's figures, and filter to them (question 1 checks this).

## 1. The goal

Page attention lists each landing page's Clarity figures for the last 7 days: quick backs, rage clicks, dead clicks,
script errors, scroll depth and time on page, worst first, with a device filter. It does not say whether a page is
getting worse or better. So a page that breaks after a theme update, an app or a page edit looks the same as a page
that was always weak.

The change: each page's figures next to the week before, a plain verdict per page (Got worse / Got better / No clear
change / Too few to judge), and a filter **All pages · Got worse · Got better** with counts. In 3 seconds the team
sees which pages to open in Clarity first.

## 2. What was checked on 17 Dec 2026 (read only)

- **What the screen has now.** `cro/attention.py` reads the stored Clarity rows (`flowmerce.cro_behaviour_daily`,
  source clarity, channel all) for the 7 calendar days before today (`DAYS = 7`; a day with no stored read is simply
  missing). Homepage ideas reads the same 7 days through `attention.stored` (`homepage_ideas.py`), so that read must not
  change. It ranks pages with at least `MIN_VISITS = 30`
  sessions by their worst share of quick backs, rage clicks and dead clicks. `frontend/src/components/croAttention.jsx`
  shows it with the device switch. There is no earlier week, no change and no filter by change.
- **Days stored.** Clarity has been read once a day since 7 Dec 2026. Ridhi has 9 days (7-15 Dec), CPC 10 (7-16 Dec);
  about 800-1,100 Clarity sessions a day for Ridhi and 350-1,400 for CPC. Each read is a 24-hour window from about 05:00
  UTC (Ridhi) or 07:00 UTC (CPC), so each lands on the right store day; Ridhi's 16 Dec read was simply not stored yet on
  17 Dec. A read retried late in the day (after about 12:00 UTC) would land on the next day (`behaviour.stored_day` takes
  the window's middle): part 3.1 guards against two windows on one day.
- **Drop points** already judges Clarity shares week against usual with a plain 95% test and no correction for the
  number of tests (`drop_funnel.verdict`); it tests a handful of figures, this screen would test about a hundred.
- **Pages that can be compared.** With 4 days against the 4 before (8-11 against 12-15 Dec), 19 Ridhi pages and 12
  CPC pages had at least 30 sessions in both. With 7 against 7 there will be more.
- **Speed of the read now.** The page has no kept answer: every open reads the rows again. 7 days took 2.4 s for
  Ridhi (2,264 rows, 1.9 MB) and 1.6 s for CPC. 14 days took 3.4 s (3,738 rows, 9 days stored) and 2.5 s; a full 14
  days will be about 5,000 rows for Ridhi. That is over the 0.5 s aim already, before this change (part 4 fixes it).

## 3. What gets built

### 3.1 The two weeks (backend, `cro/attention.py`)
- **This week:** the 7 calendar days before today (on 17 Dec: 10-16 Dec), as now. **Week before:** the 7 days before
  those (3-9 Dec). Today is never read. Early in the morning, before that night's Clarity read has landed, this week has
  6 days; the screen names any missing day ("16 Dec not read yet").
- **One read** of the 14 days, split by `stored_day` (the "read data once" rule): a new `days` argument on
  `attention.stored`, default 7, so Homepage ideas keeps reading 7. `READ_PAGES` goes from 6 to 8 (8,000 rows; a full
  14 days is about 5,000 for Ridhi). If the read is still cut, the oldest day (half read, because the order is newest
  first) is dropped whole, and logged.
- **Two windows on one day** (a late retry): the one that starts earlier is kept, the other is left out and logged.
- A week is compared only with at least **5 of its 7 days** stored (question 4): fewer days mix the weekdays unevenly
  (weekends behave differently). Shares stay fair with a missing day, because they are per session, not totals.

### 3.2 What counts as a change
- Compared per page and device on the three figures that rank a page: **quick backs, rage clicks, dead clicks**. Each
  is Clarity's count of sessions with the problem out of the sessions Clarity counted for that problem (`went / of`,
  `drop_points.clarity_shares`), not out of all visits. Script errors are shown, not judged (mostly apps and tags, as now). Scroll depth and
  time on page get their change shown, but are not judged (Clarity gives no per-session spread to test them).
- A change is **real** only when it is beyond chance: the two-proportion test of the checkout card
  (`checkout_why.chance(went, of, went, of)`, 95%), corrected (`basket_stats.corrected`) for the tests made **within
  the device view shown** (about 35 pages × 3 figures), counting only figures with enough sessions. Not across all
  four devices together: "All devices" holds the device rows, so those tests are not independent, and correcting over
  about 600 tests would flag almost nothing. Without any correction, about 5 of every 100 tests would show a change by
  chance each week (question 5).
- Each figure needs at least 30 sessions in its own base (`of`) in both weeks; otherwise that figure is **Too few to
  judge**.

### 3.3 The verdict per page
| Verdict | When |
|---|---|
| **Got worse** (red) | at least one of the three got worse beyond chance |
| **Got better** (green) | at least one got better beyond chance, and none got worse |
| **No clear change** (plain text) | both weeks have enough sessions, nothing moved beyond chance |
| **Too few to judge** (plain text) | some sessions the week before, but a figure under 30 in either week |
| **New this week** (plain text) | no sessions at all the week before (wins over Too few) |

- Pages are compared **before** today's cuts: a page with 30+ sessions last week but under 30 this week is still
  listed, as "Fewer visits now" under No clear change, so a page whose traffic collapsed does not vanish. The filter
  counts are worked out over all compared pages, before the list is cut to the first 50.

Each judged figure keeps its own result, so the screen can say *what* got worse ("Rage clicks 4% → 9%").

### 3.4 The screen (`croAttention.jsx`, words in `lib/cro.js`)
- A filter beside the device switch: **All pages (52) · Got worse (3) · Got better (2)**. "Got worse" lists the
  biggest worsening first.
- In each figure's cell, the change under the share: "9% **▲ 5 pts**" in red when worse beyond chance, "▼ 3 pts" in
  green when better, plain grey otherwise.
- A Result column with the verdict, in the plain words of the checkout card. Only Got worse and Got better get a
  coloured chip.
- One line under the title: "This week 10-16 Dec against 3-9 Dec. Got worse = more sessions with a quick back, rage
  click or dead click, beyond chance."
- New text at 15 px or more (owner's rule). The table's existing small text is left as it is, unless the owner wants
  the whole table enlarged (question 3).

### 3.5 Before enough days are stored
Until the week before has 5 stored days (on 19 Dec: 5-11 Dec holds 7-11 Dec), the filter and the change column are
hidden. One line says: "Week-on-week changes start on 19 Dec: Clarity has been read since 7 Dec." Nothing else
changes.

### 3.6 Part B, optional: the change log
The team already marks changed pages ("We changed this page" on Page clicks: a `[page]` line in the CRO change log,
`page_changes.page_of`). A page marked in these two weeks gets a chip **"Changed 12 Dec"**, so a "Got worse" next to it
points at the cause. One more small read (the change log) in the same request. Only if the owner wants it (question 2).

## 4. Load and cost (light pages rule)

- **Requests on open:** still 1 (`/api/cro/page-attention`, the same route with more in its answer). Part B adds no
  request.
- **Server work:** one read of 14 days: 3.4 s for Ridhi's 9 stored days (3,738 rows), about 4.5 s for a full 14
  (measured 17 Dec 2026, local). Today's 7-day read is 2.4 s.
- **Kept answer:** today nothing is kept, so every open costs 2.4 s. The shared page answers (`data.recent`) are
  forgotten at every order sync, every 15 minutes on Render, so they would not help. Instead the answer is kept in
  `attention.py` per store, as `payment_failures.py` does: kept for the store's day once this week's newest stored day
  is yesterday (the night's Clarity read has landed, and nothing else changes the rows that day); before it lands,
  kept 1 hour, so the morning read shows within the hour. Later opens: a few milliseconds. The local app runs no sync,
  so the timing is checked on both.
- **Memory:** one kept answer per store is the ranked pages only (about 50 pages × 4 devices of numbers), a few tens of
  KB. The raw rows (about 4 MB as JSON for 14 days) are dropped after ranking, as now.
- **No call to Clarity:** everything comes from the stored rows. Clarity's 10 calls a day are not touched.
- The report states the request count and the slowest time, before and after.

## 5. Time

Days are the store's own (`behaviour.stored_day`, as now). The weeks are worked out from the store's today, passed in,
so tests set the date: the last day of a month, a week across the clock change (1 Nov), a missing day.

## 6. Privacy

Clarity rows hold page addresses and counts only, no visitor data. Nothing new is read.

## 7. Error strategy

- **Fails loudly:** nothing (a read-only screen).
- **Falls back quietly:** the week before cannot be read, or has under 4 stored days: the screen shows this week as
  now, without the filter, and says why under Updates (logged). This week cannot be read: as now.
- **Log only:** a cut read (over `READ_PAGES`), as now.

## 8. Files (once approved)

| File | Change |
|---|---|
| `src/flowmerce/modules/cro/attention.py` | `stored(days=)`, one 14-day read split by day; `compare()` per page and device; verdict; the kept answer; `READ_PAGES` 8 |
| `src/flowmerce/modules/cro/service.py` | `page_attention` passes the store's today (unchanged shape) |
| `src/flowmerce/modules/cro/page_changes.py` (part B only) | reused as is: `page_of` for the change-log chips |
| `frontend/src/components/croAttention.jsx` | the filter, the change under each share, the Result column |
| `frontend/src/lib/cro.js` | words: verdicts, change text, the filter's labels |
| `frontend/src/demo/modules/cro.js` | the demo answer gets the before week |
| `tests/unit/cro/test_attention*.py`, `frontend/tests/cro-attention*.test.mjs` | the tests below |
| `CHANGELOG.md`, `docs/FILE_REGISTRY.md`, this plan | documentation |

No new table, no SQL, no new package, no new switch. It only adds to a read-only screen, and the page falls back to
today's view when the week before is short.

**Tests (with teeth):** worse and better beyond chance and not; the correction within one device view; 30 on each
figure's own base; a page new this week against one with a few sessions; a page whose visits collapsed still listed;
filter counts before the cut to 50; the week split on calendar days (month end, clock change); a missing day and the
morning before the read lands; two windows on one day; a cut read dropping its half-read oldest day; under 5 days hides
the comparison; Homepage ideas still reads 7 days; the kept answer (for the day once yesterday is stored, one hour
before); each break run against a deliberately broken copy. A browser check at desktop and 390 px.

## 9. Way back

Revert the commit. Nothing is stored, so nothing needs cleaning.

## 10. Later (each needs the owner's yes)

- Stronger evidence when the team changes a page: Clarity before and after the change date (like Page clicks' "Did
  the fix work?", which uses GA4).
- A short weekly note ("3 pages got worse this week") in the morning brief.

## 11. Questions for the owner

1. Does the manager's "filter page increase decrease" mean **pages that got worse / better than last week**? Or a
   filter by page type (product, collection, homepage)? This plan builds the first.
2. Part B (the "Changed 12 Dec" chip from the change log): yes or later?
3. Enlarge the whole Page attention table to 15 px (the owner's font rule), or only the new parts?
4. Compare once each week has **5 of 7 days** (from 19 Dec, recommended), or only full weeks of 7 (from 21 Dec, and a
   week with one missed read is never compared)?
5. "Beyond chance": corrected within the device view (recommended: fewer false alarms, so a red "Got worse" is worth
   opening), or the plain 95% test as Drop points uses (more pages flagged, about 5 in 100 by chance)?
6. Judge each device separately (the device switch changes the verdicts, recommended), or only all devices together?

## 12. Any dates (owner, 25 Dec 2026)

The page opens as before (7 days against the 7 before) and can show any days against any others, up to 31 each. A period
counts with the same share as a week's 5 of 7 days. The words say the dates instead of "this week" and "the week before".

## 13. The page made simple (owner, 25 Dec 2026)

The table of nine columns, worst first, is replaced: see [cro-attention-simple.md](cro-attention-simple.md). Got worse and Got
better are judged as described here.
