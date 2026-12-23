# Plan: the shopper journey on top, one Top pages table, and Meta's names in Ads

Status: **built 19 Dec 2026** (owner's "Haan, banao" the same day). Step 1 of the manager's to-do list. Unit-tested,
checked in the browser on demo answers (desktop and 390 px) and, read only, on both stores' real data. Not released.

## 1. What the manager asked

Of the manager's notes of 19 Dec 2026, this step covers: the journey at the top of CRO (impressions, visits, ...), the
same language as Meta, a Top pages section on the Overview, and the visitor journey on Home with a link to the full
funnel. Later steps, each needing its own yes: a shorter Ideas tab, a comparison with home decor stores, and checkout
steps by Shopify pixel (`cro-payment-failure-pixel.md`, on hold).

## 2. What was built

| Part | What it does |
|---|---|
| CRO > Overview | "Shopper journey" is first, right under the day strip, with "See full funnel" (opens CRO > Conversion on the same days). It is drawn even when the Overview's own figures could not be read |
| CRO > Overview | One "Top pages" table replaces "Bounce rate" and "Best pages now": page, sessions, bounce rate, add to cart rate, conversion rate and its change. Buttons: Most visited, Best converting; five pages each |
| Home | The same five steps in small blocks, last above "Show more" (under the day strip until 23 Dec 2026), both stores added on All, with a full funnel link per store |
| Ads | Names as Ads Manager writes them: Amount spent, Purchases, Cost per purchase, Impressions, Outbound clicks, Cost per outbound click, Outbound CTR, Landing page views, Adds to cart, Checkouts initiated, Purchase ROAS |

## 3. Rules

- **"Came to store", not CTR.** The share beside Impressions is clicks from Search and ads over impressions. Ads
  Manager's CTR counts ads only, so the same word would show two different figures. The info mark says that the
  journey's steps are Shopify's, for all visitors.
- **Complete days only.** Shopify gives sessions for finished days, so Home's journey leaves today out, and Today shows
  one line saying so instead of blocks.
- **Both stores added** only on days both have reported; rates are worked out again from the sums. Impressions come
  from Google search and Meta ads; a source counts only when it was read, and has come in, for every store shown.
- **Labels only in Ads.** No calculation, target or rule changed. Meta's exact names show when only
  Meta is on screen. As soon as a Google campaign is listed, the columns say Clicks, CTR, CPC and ROAS, which are true
  for both; the Overview's Meta and Google table does the same (and names them per platform on a phone).
- **No ad figures without Ads** (owner, 11 Dec 2026): on Home, someone without the Ads page sees the four store steps,
  without Impressions.
- The glossary on Ads > Rules and the diagnosis texts still say CPA and CTR: not part of this change.
- The names of the Ads tabs are not changed: that waits for the manager's screenshot of their Ads Manager columns.

## 4. If something cannot be read

Impressions on Home fall back quietly: the blocks show without the Impressions figures and the log names the store.
The other steps come from the read Home already needs, so they fail or load with Home as before.

## 5. Load

No new Shopify read and no new request when a page opens. Home's one answer carries the journey from the daily rows it
already read, plus the stored impressions. Times before and after are in the changelog.

## 6. Undo

Revert the commit. No SQL, no setting, nothing stored.
