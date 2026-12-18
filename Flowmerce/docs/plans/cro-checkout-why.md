# Plan: CRO "Why checkouts are left" (Phase A, read only)

Status: **18 Dec 2026: the ways-to-pay tiles cover the last 30 complete days** (owner: "Yes, change tiles"), the
same days as Shopify's reasons below them, whatever range the page shows; the line above the tiles names the days
(`checkout_why.payment_window`, `PAYMENT_DAYS`). Card brands and card countries still follow the page's days.
"Why payments fail" added 17 Dec 2026 (owner: "batao kyu ho rahe hai payments failed", then "Din mein
ek baar padho"): ways to pay compared, and Shopify's error codes on failed tries grouped into plain reasons, read once
per store day (`cro/payment_failures.py`). It covers only shoppers who paid on a later try; the reasons of shoppers who
left after a failure need Phase B. **Phase A built 17 Dec 2026** (owner's "Haan, banao", with the bands and the 30-day cap as proposed), behind
`CRO_CHECKOUT_WHY`, on locally only. Two changes found while building: the "Payment attempts failed" tile was left out
(the Payments card just below already shows it), and Shopify's "Unknown" card rows are left out of the card comparison
(they are mostly wallets, so US cards were being compared with Apple Pay). Plan written 17 Dec 2026 after the owner's request ("analyse this" on a long checkout
and payment brief, then "Haan, Phase A plan"); revised the same day after the reviewer read it against the code.
Phase A only reads Shopify and our own stored orders; it changes nothing on the stores, adds no table and no SQL.
Building it waits for the owner's yes. Facts about Shopify below were checked on 17 Dec 2026 against its
documentation and by read-only calls to both stores (counts only, no customer data); items marked *(to confirm)*
were not.

## 1. The goal

Show the team **where money is left in checkout, and the likely reason**, in the same plain words as the rest of
CRO. Not just "40% of checkouts were left", but which products, which basket sizes, which cards and which codes are
left most, each with its evidence and an honest label:

- **Fact**: a count we read directly ("46 payment attempts failed on US cards").
- **Likely**: a group is left clearly more often than **the rest of the store**, beyond chance after the correction
  for testing many groups at once, so it is a probable reason.
- **Not explained**: what the patterns do not cover. Shown plainly, with what would find out more (Phase B and C),
  never hidden and never turned into a made-up share.

A reason is never shown as a fact when it is only a pattern. No promise of money won back.

## 2. What was checked on 17 Dec 2026 (read only)

| Question | Answer |
|---|---|
| Which payment gateways? | Both stores: **Shopify Payments** (98-99 of the last 100 orders) and Shop Cash. No Razorpay, Cashfree, PayU, UPI, net banking or cash on delivery, so that part of the brief does not apply. |
| Abandoned checkouts readable? | Yes, `abandonedCheckouts` (GraphQL Admin) answers with our current app, without any customer field; a page of 100 with 5 line items each was accepted on both stores. Last 100: Ridhi from 7 Dec (about 10 a day), Cotton Print Club from 17 Nov. |
| What does one hold? | Created and completed time, total, subtotal, tax, duties, discount total, discount codes **that were applied**, the taxes-included flag, and line items (product, variant, quantity, prices). **No shipping line and no "step reached".** |
| Which checkouts are listed? | Shopify lists a checkout as abandoned only once the shopper gave an email or phone (or was logged in) *(to confirm in Shopify's help)*. So the count is lower than the tab's "Checkout abandonment" figure, which counts sessions. |
| Why a payment failed? | Not available. Shopify's `payment_attempts` report counts failed attempts by method, wallet, **card brand** and **card country** (both checked: they answer) but has no reason column (`payment_failure_reason`, `payment_attempt_error_code`, `payment_gateway` were refused). Order transactions carry an error code only for buyers who later paid: 1 in the last 100 orders. So Phase A shows **where** payments fail, not why. |
| GA4 checkout steps? | GA4 has `begin_checkout`, `add_payment_info` (both stores) and `add_shipping_info` (CPC only), but counts **more purchases than checkout starts** (Ridhi: 2,270 purchases, 1,463 checkout starts in 30 days). Not used as counts. |

## 3. What Phase A builds

One new card, **"Why checkouts are left"**, on the Cart & checkout tab, below Checkout health. It loads only when
opened (a "Show" fold), for the dates picked on the page, **capped at the last 30 complete days** (a longer range
shows the last 30, said on the card). The last 3 days carry a note: "some may still be bought".

**Top line (tiles):**
- **Checkouts left**: open checkouts in the days (not completed), count and value: "value left in checkout", not
  "lost revenue". The info mark says: counted only after a shopper gave an email or phone, so lower than the
  session-based abandonment above; one shopper may start more than one checkout for the same cart.
- **Bought later**: listed checkouts Shopify marks completed, count and value. Info mark: only purchases through the
  same checkout; a shopper who bought in a new checkout still shows as left.
- **Payment attempts failed**: taken in the browser from the tab's existing `/cro/checkout-extras` answer (no new
  read). Failure rate = 1 - successful payments ÷ unique payment attempts, the same base as the Payments card's
  success rate.

**Reasons (one line each; each with Fact / Likely, the evidence behind the info mark, and one "What to do"):**

| Reason checked | How | Notes |
|---|---|---|
| Certain products are left more | Per product: **checkouts** containing it that were left ÷ (left checkouts + orders containing it), against the same share for the rest of the store | Counts checkouts, not units (one decision each). A completed checkout counts only as its order. At least 30 on each side; Bonferroni correction (`basket_stats.corrected`); the two-proportion test from `drop_funnel.verdict`. |
| Big baskets are left more | Same share by basket band, on the subtotal after discounts on both sides, in cents: [0, 5,000), [5,000, 10,000), [10,000, 20,000), 20,000 and up | Same tests. |
| Card payments fail by brand or card country | Failed attempts and success rate by card brand and by card country (US vs others) | ShopifyQL `payment_attempts`; counts are Fact, the cause stays not known. At least 30 attempts per group. Kept apart from the existing `payment_method` Action plan rule (different keys). |
| Discount codes | Share of left checkouts that carry an applied code against the share of orders that do, per code | Shopify keeps only codes that were **accepted**, so this never says a code failed: the wording is "often in left checkouts". Codes on orders come from the existing sales-by-code read (`products.discount_codes`). |
| Shipping cost | Share of **orders** that paid shipping in the same days | Left checkouts cannot show this (no shipping until the address step). Today: "Shipping was free on N of M orders" as a plain fact, no verdict. |
| Phone vs computer | Already on Checkout health | Linked, not repeated. |

Each Likely reason shows its **extra value**: (group left share - rest-of-store share) × group checkouts × the
group's average checkout value, so reasons are not counted twice through one big basket. "Not explained" is shown
as a sentence with the Phase B and C links, not as a share.

Left out of Phase A (reviewer, 17 Dec 2026): the tax reason (tax appears only after the address step, so left
checkouts would always look less taxed), payment error codes from orders (a new paged read for about 1 in 100
orders), the Action plan cards and a payment-failure alarm (see section 9).

## 4. Load and cost (light pages rule)

- Opening the Cart & checkout tab: unchanged; the card asks nothing until opened.
- Opening the card: **1 request**, `GET /api/cro/checkout-why?brand=&from=&to=`. On the server:
  - abandoned checkouts for at most 30 days, in pages of about 25-50 with line items *(page size set by measuring
    Shopify's query cost when built)*, with an overall time limit; past it the card shows what was read with
    "first N checkouts";
  - 2 ShopifyQL reads (failed attempts by card brand and by card country) and the existing sales-by-code read;
  - the stored orders snapshot (`data.snapshot`, 63 days in memory), so 30 days need no new orders read.
    Cancelled orders are left out. The snapshot does not say the sales channel *(to confirm that POS and draft
    orders are rare enough on both stores to leave in; otherwise add the channel to the snapshot)*.
- The answer is kept for the store and dates through the same `data.recent` keeping every CRO answer uses (a few
  minutes); no new background job, no warm-up on Render, nothing in the Action plan rebuild.
- Aim: under 2 s for 7 days and under 5 s for 30 days on the local app *(to measure)*. If 30 days is too slow, the
  owner chooses between a shorter cap and a small daily summary table (section 10).

## 5. Money and time

- Every amount becomes whole cents once, at the edge: `int(Decimal(amount) * 100)` rounded half up, from
  `shopMoney`, and only when `currencyCode` is the shop's currency (others are counted and named, not added).
- Days are the store's own days (`data.store_zone`): the picked dates are turned into UTC moments for Shopify's
  `created_at` filter, and checkouts and orders are grouped by local day. Today is never included.

## 6. Privacy

Asked fields only: totals, tax, duties, discount totals, applied discount codes, line items' product, variant,
quantity and prices, created and completed time, the taxes-included flag. **Never** the customer, email, phone,
name, address, note, the recovery link, or a checkout's id or name in a log. Nothing is stored. Card data stays
Shopify's: we read only its counts by brand and country. *(To confirm: whether checkouts older than 60 days need
the `read_all_orders` scope; the 30-day cap avoids it.)*

## 7. Error strategy

- Fails loudly: nothing (this is an extra card).
- Falls back quietly: abandoned checkouts, ShopifyQL or orders not answering, or the time limit reached: the card
  shows what it has and says which part is missing; the reason goes to the log.
- Only the log: Shopify's allowance waits (as the other CRO reads; the shared helper waits when the store's
  allowance is used up, which the order sync shares).

## 8. Files (once approved)

- New `src/flowmerce/modules/cro/checkout_why.py`: comparisons, extra value and labels as pure functions; the reads
  separate.
- `src/flowmerce/modules/cro/shopify.py`: the abandoned checkouts query and its pager with the time limit.
- `src/flowmerce/modules/cro/service.py` (the answer, kept through `data.recent`), `api.py` (the route),
  `config.py` (switch **`CRO_CHECKOUT_WHY`**, off by default).
- New `frontend/src/components/croCheckoutWhy.jsx`; `frontend/src/views/Cro.jsx` (the fold on Cart & checkout,
  passing the payments figures it already has); `frontend/src/lib/cro.js` (words);
  `frontend/src/demo/modules/cro.js` (demo answer).
- Tests: `tests/unit/cro/test_checkout_why.py` and `frontend/tests/cro-checkout-why.test.mjs`. Edges: 0 left; all
  bought later; a completed checkout not counted twice; a checkout with no lines or a deleted product; taxes included;
  another currency; cancelled orders left out; a group under 30 (too little); the Bonferroni correction changing a
  verdict; a basket exactly on a band edge; a range longer than 30 days; the page limit and the time limit reached
  (partial answer); a Shopify error half way; the store's midnight and a daylight-saving change; the switch off
  (route answers 404). Each checked with a deliberately broken copy. A browser check at 1920 and 390 px.
- Docs: CHANGELOG, FILE_REGISTRY, `docs/development/setup.md` and `.env.example` (the switch), roadmap.

## 9. Way back

Switch `CRO_CHECKOUT_WHY` off: the card disappears and the route answers 404. Phase A stores nothing, so nothing
needs cleaning. Full undo: revert the commit.

## 10. Later (each needs the owner's yes)

- **A2, Action plan and alarm:** Likely reasons as Action plan cards (outside the 28-day rebuild, so its load does
  not grow), and a "payment failures above X% yesterday" alarm. The alarm needs a SQL change on the old database
  (its rule kinds are fixed in `db/central/112_cro.sql`), judged once per store day with at least 30 attempts.
- **Daily summary table** (if 30 days on open is too slow): one row per store, day and product / band / code with
  counts and cents only, filled once a day by the CRO job. Needs SQL and the owner's yes.
- **Phase B, checkout pixel:** a Shopify custom pixel (Settings > Customer events) sends the checkout steps
  (contact, shipping, payment info submitted) and refused discount codes (`alert_displayed`, see
  `cro-failed-discount-codes.md`) to a small Flowmerce endpoint. It changes the live stores and adds load on our
  server, so it needs the owner's and Ravi's yes and a development store test first. The payment part is planned
  in `cro-payment-failure-pixel.md` (18 Dec 2026).
- **Phase C, checkout survey:** one question ("What stopped you today?") to shoppers who leave, or after purchase.
  Needs an app or a theme change.
- Not planned: Indian gateways and methods (not used), a data warehouse or event streaming (not needed at our
  volume, and against the 512 MB limit).

## 11. Questions for the owner

1. Build Phase A as above, behind `CRO_CHECKOUT_WHY`, local first?
2. Basket bands $0-50, $50-100, $100-200, $200+ (or others)?
3. Cap the card at the last 30 complete days?
