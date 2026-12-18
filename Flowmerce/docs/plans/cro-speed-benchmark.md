# Plan: CRO Site health, "Us against the benchmark" (read only)

Status: **built 18 Dec 2026** (owner: "Haan, Site health benchmark banao", with the three recommended answers of
section 8). On the local branch `next`, not released. Differences from the plan below: the competitors' figures are kept
about 2 minutes, not an hour, so a change to the competitor list shows soon; their two reads run at the same time
instead; "5 of 6" counts the three main figures on phones and computers, and the other two are listed apart as "Also
measured"; page jumps of 0 show as "0.00"; and a line says so when no competitor is ticked "compare speed".

Asked by: the manager, in the team chat (17 Dec 2026): "please let us know when CRO points are implemented: site
health : metrics benchmark". The owner, 18 Dec: "Haan, plan banao". Read here as: for every speed figure, show at a
glance our figure, the benchmark, the competitors, and whether we pass.

## 1. What is there today

- Every figure on Site health has Google's rating (Good / Needs work / Poor). The limit itself ("Good: 2.50 s or
  less") is in small grey text and is hidden on phones (`hide-sm` in `SpeedRows`).
- Competitors' figures are on CRO > Competitors. On Site health they appear only as one sentence, for taps on phones,
  inside "Why taps are slow on phones" (behind `CRO_TAP_CHECKS`).
- All the data is already stored: our figures daily, the competitors' weekly, both from Google's record of real Chrome
  visits (28 days). Nothing new has to be read from Google.

## 2. What the real figures say (stored figures, read 18 Dec 2026)

Ours: 28 days to 15 Dec. Competitors: 28 days to 12 Dec. Five competitors are compared. "Best" is the best competitor.

| | Good is | Ridhi | Cotton Print Club | Best competitor |
|---|---|---|---|---|
| Phone: main content shows in | 2.50 s or less | 1.30 s, good, 5th of 6 | 1.44 s, good, 5th of 6 | 0.89 s (Pomegranate) |
| **Phone: page reacts to a tap in** | 200 ms or less | **228 ms, needs work, 5th of 5** | **252 ms, needs work, 5th of 5** | 97 ms (Saffron Marigold) |
| Phone: page jumps while loading | 0.10 or less | 0.01, good | 0.01, good | none (3 of 5) |
| Computer: main content shows in | 2.50 s or less | 1.21 s, good, 5th of 6 | 1.09 s, good, 4th of 6 | 0.89 s (John Robshaw) |
| Computer: page reacts to a tap in | 200 ms or less | 137 ms, good, 6th of 6 | 112 ms, good, 5th of 6 | 45 ms (Les Indiennes) |
| Computer: page jumps while loading | 0.10 or less | 0.03, good | 0.01, good | 0.03 (Pomegranate) |

So both stores pass 5 of 6, and the one miss is the same: **taps on phones**. The screen should say exactly that first.

## 3. What the team will see

One card at the top of Site health, **"Us against the benchmark"**. It takes the place of the "Google Chrome report"
card, which shows the same figures without the benchmark, so the page does not get longer.

1. **The answer, in one line:** "5 of 6 figures are good. Fix first: on phones, the page reacts to a tap in 228 ms;
   good is 200 ms or less."
2. **A table, phones first, then computers.** Columns: what is measured (plain words), **Us**, **Good is**, **Best
   competitor** (figure and name), **Our place** ("5th of 6"), **Result** (Google's Good / Needs work / Poor).
3. **First text shows in** and **Store starts answering in** stay as rows with the benchmark only: competitors' figures
   are not stored for these two.
4. **What to do,** under a figure that is not good: one line. For taps it points to "Why taps are slow on phones" when
   that section is on. A good figure gets no advice, even when competitors are faster.
5. **Page jumps** shows no place: 0.00 against 0.01 is not a difference a shopper can see.

Text is 15px or more. At 390 px each figure becomes a small block (Us, Good is, Best competitor, Our place), with no
sideways scroll and nothing hidden.

**"Store speed for shoppers"** (Shopify's figures for the chosen days) stays, and its "Good: 2.50 s or less" becomes
readable, 15px and shown on phones too. Its figures differ a little from the new card because Shopify counts every
browser and Google only Chrome. The info mark says so. Competitors are never set beside Shopify's figures, as that would
not be a fair comparison.

## 4. Rules

- The limits and ratings come from the server's `site_health.LIMITS`, as today. No second copy.
- Our figure is the daily one, the same as the tap section shows, so one page never shows two figures for one thing.
- A competitor counts only with a figure from the last 3 weeks (`NEWEST_WEEKS`). "5th of 5" counts only those with a
  figure. Our place is 1 + the competitors strictly better than us, so a tie shares the better place.
- With no competitor figure the cell says "No figure" and no place is shown. With none of ours, the row says "Google has
  too few Chrome visits" and is left out of "5 of 6".

## 5. How it is built

| File | Change |
|---|---|
| `modules/cro/competitor_speed.py` | `newest_figures(brand, now)`: every compared competitor's newest figures, both devices, three measures, in one read. It replaces `phone_tap_figures`, which reads the same rows for taps only |
| `modules/cro/speed_benchmark.py` (new) | The rules of section 4: best competitor, our place, how many are good, which to fix first |
| `modules/cro/tap_checks.py` | Takes its tap figures from `newest_figures`, so they are read once |
| `modules/cro/service.py` | `site_health` adds `benchmark` to the same answer |
| `frontend/src/components/croSiteHealth.jsx`, `lib/speed.js`, `views/Cro.jsx` | The card and its words; the old Chrome report card goes |
| `frontend/src/demo/modules/cro.js` | Demo figures |
| Tests | New `test_speed_benchmark.py`, additions to `test_competitor_speed.py`, `test_tap_checks.py`, `cro-speed.test.mjs` |
| `CHANGELOG.md`, `docs/FILE_REGISTRY.md`, `docs/development/roadmap.md` | Kept current |

No SQL, no new package, no background job, no new call to Google. Shopify is only read, as today.

- **Switch:** no new one. The competitor columns follow `CRO_COMPETITORS`. With it off, the card shows us against
  Google's benchmark only.
- **Light page:** Site health stays at one request. It gains two small database reads (the competitor list and their
  newest figures), run beside the page's other reads and kept for an hour, as they change once a week. Target: under
  0.5 s. The time before and after goes in the completion report.

**When something fails.** Nothing here saves, so nothing fails loudly. If competitors cannot be read, the card shows us
against Google, a note says so, and the reason goes to the log.

## 6. Tests

A figure exactly on the limit and just over it; ties for a place; no competitor with a figure; a competitor with a phone
figure only; a figure older than 3 weeks; our own figure missing; `CRO_COMPETITORS` off; a failed read; taps and the card
sharing one read. Then deliberately broken copies of the code, and a browser check on both stores at desktop and 390 px.

## 7. Limits and the way back

- Google's figures cover 28 days, so a fix shows slowly: judge it about 4 weeks later.
- The place is among the competitors ticked "compare speed" on CRO > Competitors, not the whole market.
- To undo: `git revert` the one commit. Nothing is stored, so nothing has to be cleaned up.

## 8. Questions for the owner

1. **Which competitor figure?** Recommended: the best one, with its name, plus our place. Other choice: the middle
   competitor, a softer target.
2. **Replace the "Google Chrome report" card?** Recommended: yes, since the new card holds all its figures. Other choice:
   keep both, with the same figures shown twice.
3. **Is this what the manager means by "metrics benchmark"?** This plan covers speed, which is what Site health measures.
   Conversion benchmarks (add to cart, checkout) are already on Drop points.
