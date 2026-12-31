# CRO Action plan: "What to do now" (decisions)

**Status (18 Dec 2026):** phase 1 built behind `CRO_DECISIONS` (off), on the local branch `next`, not released.
The owner asked for it on 18 Dec 2026: make something so that they do not have to be asked, because they are the
developer and do not know the business; Flowmerce should look, think and say what to do. Approved the same day
("Haan, banao"). Phase 2, the nine gaps of section 3, was approved and built the same day ("Haan, banao").
Phase 3, the payment alerts of section 4, likewise ("payment fail alert", "Haan, banao").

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

## 3. The nine gaps against other stores (`modules/cro/store_gaps.py`)

The competitor report of 18 Dec 2026 found 13 gaps; the checks above cover four. The other nine stand in the same list:

| Gap | Store | Who checks it | When |
|---|---|---|---|
| False "sold" numbers | Cotton Print Club | the team | now, first in the list |
| A sale timer that starts again | both | the team | now, first in the list |
| Two chat tools | either | Flowmerce: the homepage read and Google's phone test (`tap_checks.py`'s rule) | now |
| Add to Cart too low | both | the team | now |
| Heavy product pages | either | Flowmerce: a quarter or more of at least 6 phone tests of product pages in 7 days did not finish | later |
| No delivery date, hidden size help, no wishlist | both | the team | later |
| No size filter | Ridhi | the team | later |

- **The team's gaps** sit in the theme, which our Shopify app may not read (`read_themes` is refused). The card says when
  it was seen and how to check it in a minute. **Fixed** saves the status the Action plan already has
  (`cro_recommendation`, key `store_gap:...`): no new table, no SQL. It moves to History (31 Dec 2026), which
  shows the day and who, and can be opened again there. Every card but a payment alert can also be ignored with a reason. Flowmerce cannot tell whether it really was fixed.
- **Later** means "Start in January" from 15 November to 31 December; after that those cards simply stand last.
- Five cards stand open, the rest behind "Show more".
- The chat card can also stand under "All actions" as a phone tap card (`CRO_TAP_CHECKS`). Marking that one Done does not
  remove this one; it goes away when only one chat tool loads.

## 4. The two payment alerts (`modules/cro/payment_alert.py`)

Red cards, always first in the list. They say "check", never "payments are broken": a quiet day looks the same.

| Alert | Fires when | How soon |
|---|---|---|
| No orders | the orders that usually come in the time since the last one reach **12** (Ridhi) or **8** (Cotton Print Club) | Ridhi: 2 to 3 hours by day. Cotton Print Club: 4 to 5 hours in the morning, 6 to 13 from noon on. Later at night |
| Failed payments | on one complete day, **5 or more** payment tries failed and they are **10 or more for every 100** shoppers who tried to pay | about a day later |

- **Usual orders** are the average per hour of the store's day over 28 complete days, brought down when the last 7 days
  were slower, so the weeks after a sale do not raise false alerts. The silence runs from
  the newest order in the database up to the last good order sync, never to "now"; a sync more than 45 minutes old is
  named as not checked. After the next order the card goes away within about half an hour.
- **Shopify's payment report is late**: about 16 hours on 18 Dec 2026. A day counts once the report holds 80% of that
  day's orders in our own copy (complete days held 85% or more, the unfinished one 51 to 53%); only yesterday or the day
  before is judged. So failures themselves can never be shown live; the first alert is for a payment that stopped.
- **Tried on the past** (18 Dec 2026): no orders, 33 days, no false alert (quietest spell 9.7 usual orders at Ridhi, 6.3
  at Cotton Print Club). Failed payments, 90 days: 4 at Ridhi, 6 at Cotton Print Club, worst 30 Nov (12 tries, 61 shoppers).
- **Not seen:** one way to pay that stops while another still brings orders (any order ends the silence). A public holiday
  can look like silence.
- **Only on the page.** Nothing is sent: email is not set up (`brief_mail.py` could carry it) and needs the owner's yes.
- No SQL, nothing stored. One more small Shopify question when the list is rebuilt (at most every 15 minutes per store).

## 5. Sources

Shopify: live discount codes (kept an hour; now also their end date), code use, sales and visits, countries we ship
to. Ours: the last good read of our own homepage (weekly; over 8 days old is "not sure", over 21 days is not used) and
the order copy. The answer is kept 15 minutes with the Action plan. A source that cannot be read is named on the card
("Could not be checked now: ..."), is logged, and that answer is not kept. Figures too thin to judge by, and an old
homepage read, are named there too, so "nothing to do" is not said of them.

## 6. What it cannot check yet

- **The policy pages' text.** The stores' apps do not have Shopify's `read_legal_policies` permission, so "worldwide"
  is checked on the homepage only; the card reminds the team to read the shipping policy too. Cotton Print Club's
  homepage does not say it, so its policy page is not caught.
- **Easter, spring and summer words**: not in the season list.
- **"Quick fixes for our homepage"** (Homepage ideas) has its own, older season list in `frontend/src/lib/cro.js`: from
  August it calls Fall and, in September, Christmas "over" before they begin. It was not part of this change.
- **The team's seven gaps by itself.** The stores answered 429 (too many requests) to plain page reads on 18 Dec 2026, so
  product pages are not read. With Shopify's `read_themes` permission some may become automatic; that needs a test first.

## 7. Way back

Remove `CRO_DECISIONS`: the card goes away and nothing is read. Only the "Fixed" marks are stored, as Action plan statuses; they do no harm when the
switch is off. There is no SQL.
