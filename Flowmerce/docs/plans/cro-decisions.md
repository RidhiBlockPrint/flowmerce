# CRO Action plan: "What to do now" (decisions)

**Status (18 Dec 2026):** phase 1 built behind `CRO_DECISIONS` (off), on the local branch `next`, not released.
The owner asked for it on 18 Dec 2026: make something so that they do not have to be asked, because they are the
developer and do not know the business; Flowmerce should look, think and say what to do. Approved the same day
("Haan, banao").

**Hard rule:** Flowmerce only **reads** the stores. It never stops a code or changes a page; the team does.

## 1. What it does

The first card of CRO > Action plan. Each decision has: what to do, why (with the store's own figures), who does it,
whether the manager must say yes first, how to do it step by step, and a button that copies a ready message. Rules
only: no Claude, no cost. A finding the figures cannot settle is marked **Not sure yet** and says what to look at first.

## 2. The five checks (`modules/cro/decisions.py`)

| Check | Fires when | Decision |
|---|---|---|
| Old codes | a live code for everyone, no end date, 5+ orders in the last 7 complete days, and either a finished sale's name (CYBER20 from 8 Dec) or started before the main code | a finished sale's code: take it off the homepage if it is there, then stop it. Any other: not sure, find who uses it first |
| Spend offer | the lowest "Spend $N, get ..." on the homepage is 2+ times the average order and under 5% of orders reach it | take it off while a main code runs or when discounts do not pay; else change it to about 1.3 times the average order, with a reward near 10% |
| Many offers | another "N% off" whose words say it is for the whole store ("site wide", "everything"), beside the main code and the biggest "up to" sale | take the other one off |
| Discounts | discounts up 20%+ and sales per visit up less than 2% (28 complete days against the 28 before; 100+ orders and 1,000+ visits in each) | no new discount for 14 days. Always "not sure": the season changed too |
| Wrong words | a season that is over, in our own words (not reviews, articles or products); or "worldwide shipping" when the checkout ships to under 100 countries | change the words |

**The main code** is the live code our homepage advertises (the most used when it names several), never a finished
sale's code: from 28 December XMAS15 becomes the old one by itself. If the homepage names none, no code is called the
one to keep.

**When a season is over** (`SEASONS`): from a few days after it until shops start on the next one (Fall: 1 Dec to 31 Jul;
Christmas: 28 Dec to 30 Jun, because "Christmas in July" is a real sale). Days between are left alone.

## 3. Sources

Shopify: live discount codes (kept an hour; now also their end date), code use, sales and visits, countries we ship
to. Ours: the last good read of our own homepage (weekly; over 8 days old is "not sure", over 21 days is not used) and
the order copy. The answer is kept 15 minutes with the Action plan. A source that cannot be read is named on the card
("Could not be checked now: ..."), is logged, and that answer is not kept. Figures too thin to judge by, and an old
homepage read, are named there too, so "nothing to do" is not said of them.

## 4. What it cannot check yet

- **The policy pages' text.** The stores' apps do not have Shopify's `read_legal_policies` permission, so "worldwide"
  is checked on the homepage only; the card reminds the team to read the shipping policy too. Cotton Print Club's
  homepage does not say it, so its policy page is not caught.
- **Easter, spring and summer words**: not in the season list.
- **"Quick fixes for our homepage"** (Homepage ideas) has its own, older season list in `frontend/src/lib/cro.js`: from
  August it calls Fall and, in September, Christmas "over" before they begin. It was not part of this change.
- **Phase 2 (not built, needs a test first):** "sold" counts that are not real, a countdown that restarts, and delivery
  days on product pages. The stores answered 429 (too many requests) to plain page reads on 18 Dec 2026.

## 5. Way back

Remove `CRO_DECISIONS`: the card goes away and nothing is read. Nothing is stored and there is no SQL.
