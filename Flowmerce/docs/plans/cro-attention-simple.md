# CRO > Page attention for someone who knows nothing about it

Owner, 25 Dec 2026: "assume a person come on this page, there is no knowledge about them ... they can take only 5 sec to
understand this". Built the same day; the design was left to the developer.

## What the page says, top to bottom

1. **The answer in one sentence**, for the device picked: "4 pages need a look: visitors click, then come straight back",
   "Nothing to fix: no page stands out", "No page stands out on tablets, but most have too few visits" (under half
   the pages judged), or "Too few visits on tablets to say".
2. **Three questions with their answers:** Do visitors find what they want? Do they click things that do nothing? Did any
   page change? The first two add every page read, quiet ones too (`totals`), in page visits: Clarity counts a visitor once
   on each page they see. Nothing is said from fewer than 30.
3. **Check these pages first:** each page beside what it is judged against, the likely cause when it got worse, what to do,
   and the two Clarity links. The page where most visits are lost comes first, not the one with the highest share.
4. **All pages** in four columns, busiest first, 10 at a time. The other figures open under a page's name.

## When a page is named

- Clearly worse than before: as in [cro-attention-changes.md](cro-attention-changes.md), or
- clearly worse than **the pages like it** (`set_beside` in `cro/attention.py`). Quick backs: collections and search results
  among themselves, product pages among themselves; the homepage and other pages only against their own earlier days. Rage and
  dead clicks: against all other pages. It needs 30 visits, 3 other pages, 5 visits with the problem, 5 points more than the
  others together and than the middle one of them (so one busy page does not set what is normal), and a difference beyond
  chance after correcting for the number of tests on that device.

Why within a kind: on 18-24 Dec 2026 about 20% of collection visits and 4% of product page visits had a quick back, on both
stores. In one list every collection looks bad and no product page ever does.

## What is not known

- "Nothing unusual" means that no clear difference was found, not that the page is proven good.

- Clarity's help does not say on which page a quick back is counted. The figures fit the page where the click was made (lists
  20%, product pages 4%), and the advice assumes that. The words on the page ("came straight back") hold either way.
- Clarity shows that visitors came back, not why. The page says "usually means".

## Way back

Revert the commit. Nothing is stored; no SQL and no setting.
