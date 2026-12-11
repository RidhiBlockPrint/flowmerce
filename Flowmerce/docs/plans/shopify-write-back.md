# Plan: fix Shipping problems in Shopify from inside Flowmerce

Status: **plan only, not approved (5 Dec 2026).** Flowmerce stays **read-only** toward Shopify (owner, 30 Nov and
4 Dec 2026: "Stay read-only"). Nothing in this plan is built, and no write access is added to the store apps, until
the owner approves it in writing. Until then the Shipping page detects, opens the exact Shopify order, and records the
team's outcome inside Flowmerce.

## Why

Most Shipping hand checks end with a person opening the Shopify order and typing something Flowmerce already knows:
Amazon's tracking number, the carrier, the order. Doing it from the Hand checks row would:

- save the copy-paste and the tab switching (one click instead of five or six steps);
- avoid typing mistakes in tracking numbers (Flowmerce fills the number from Amazon's or the carrier's own data);
- record who fixed what and when, in Flowmerce's audit log;
- clear the hand check at once, instead of waiting for the next Shopify sync.

## What it would change

Only fulfilments and tracking numbers on orders. Nothing else on the store: no products, prices, customers, refunds,
order notes, tags, theme or blog.

| Hand check | Button | What Flowmerce writes to Shopify |
|---|---|---|
| Shipped by Amazon, unfulfilled in Shopify | **Mark fulfilled** | A fulfilment for the order's open items with Amazon's carrier and tracking number |
| Amazon parcel not on the Shopify order | **Add tracking** | Amazon's tracking number added to the order's fulfilment |
| Tracking missing | **Add tracking** | The number the team types, after Flowmerce checks it with the carrier |
| Duplicate tracking (wrong number on one order) | **Fix tracking** | The corrected number on that one fulfilment |
| Fulfilment cancelled, parcel still moving | **Fulfil again** | A new fulfilment with the number the carrier is still scanning |

### Not part of this plan

- **Amazon has not shipped it**: the fix is in Amazon Seller Central (cancel or check stock). Flowmerce has no Amazon
  write access, and this plan does not add any.
- **Waiting for customer pickup**: the fix is a message to the customer (a separate decision about sending e-mail).
- **Carrier reports a problem / delay / hold**: the fix is a case with the carrier.
- Refunds, cancellations, reships, editing orders or customer details: never.

## How one fix works

1. **Preview.** The person clicks the button on the Hand checks row. Flowmerce re-reads the order from Shopify right
   then and shows exactly what will be written: store, order, items, carrier, tracking number, and whether the
   customer gets Shopify's shipping e-mail (**off by default**).
2. **Confirm.** Nothing is written until the person clicks **Confirm** in that window.
3. **Write.** Flowmerce sends one change to Shopify for that one order. If the order changed since the preview
   (already fulfilled, number already there, order cancelled or refunded), it stops and says why. Nothing is written
   twice: the same fix sent again is recognised and skipped.
4. **Check.** Flowmerce reads the order back from Shopify and confirms the number is on it.
5. **Record.** The audit log gets who, when, which order, what was written, and Shopify's answer. The row leaves Hand
   checks with "Fixed in Shopify by <name>". A failure stays on the row with Shopify's message.

One order at a time. No bulk fixes in the first version.

## Safety

- **Off switch.** A setting `SHOPIFY_SHIPPING_WRITES` (default **off**). Off means the buttons are not shown and the
  server refuses every write. Turning it off stops everything at once, with no code change.
- **Who may do it.** A new permission, `shipping:write` ("Fix fulfilments and tracking in Shopify"), given to Admin
  only at first. The server checks it on every write; hiding the button is only a convenience.
- **Where.** Local app only until per-person sign-in is live on the hosted app (branch `worktree-team-logins`), so
  every change is tied to a real person.
- **Narrow access.** The store apps get only the fulfilment scopes listed below, not general order editing.
- **No customer surprises.** Shopify's "your order has shipped" e-mail stays off unless the person ticks it.
- **Limits.** Shopify's rate limits are respected; a failed write is never retried on its own.
- **Undo.** A wrong fulfilment can be cancelled in Shopify as today; the audit log says exactly what was written.

## Shopify details (to confirm on a test store first)

- Writes use the Admin GraphQL API version the app already uses (`SHOPIFY_API_VERSION`, now 2025-10):
  `fulfillmentCreate` (new fulfilment with tracking) and `fulfillmentTrackingInfoUpdate` (add or change the number).
- Extra access the two store apps (Ridhi, Cotton Print Club) would need, added and approved by the owner in each
  store's admin:
  - `read_merchant_managed_fulfillment_orders`, `write_merchant_managed_fulfillment_orders` (orders at your own
    locations: India, USA warehouse, Shop);
  - `read_third_party_fulfillment_orders`, `write_third_party_fulfillment_orders` (orders assigned to the Amazon MCF
    app's location).
- **Open question.** Orders assigned to the Amazon MCF app's location may only be fulfillable by that app or from the
  Shopify admin, not by another app. If a test shows Shopify refuses, "Mark fulfilled" for those orders is dropped and
  stays a one-click link to the Shopify order.

## Rollout

| Step | What | Who |
|---|---|---|
| 0 | Owner approves this plan (or changes it). Until then: read-only. | Owner |
| 1 | Build behind the off switch: preview, confirm, write, check, audit; tests with a fake Shopify. Writes stay off. | Flowmerce |
| 2 | Owner adds the fulfilment scopes to a **test / development store** app. Try every button there, including the Amazon MCF location question. | Owner + Flowmerce |
| 3 | Owner adds the scopes to the Ridhi and Cotton Print Club apps. Turn writes on in the **local** app, Admin only. Fix a handful of real orders and check each in Shopify. | Owner |
| 4 | After a week with no problems: hosted app, once per-person sign-in is live; decide who else gets `shipping:write`. | Owner |

Effort: about two to three working days for step 1, plus the testing in steps 2 and 3.

## What the owner has to decide

1. Approve Shopify writing for the five fixes above (or a smaller set, for example only "Add tracking").
2. Whether Shopify's shipping e-mail may ever be sent from Flowmerce, or must always stay off.
3. Who gets the `shipping:write` permission after Admin.
4. Add the fulfilment scopes to the store apps (Flowmerce cannot do this).

## Until then (read-only)

Read-only improvements that need no approval and could be done now:

- **Copy** buttons next to the tracking number and carrier on each Hand checks row, so the fix in Shopify is one
  paste.
- The Shopify order link opens straight on the fulfilment part of the order.
- "Fixed in Shopify" outcome on the row, which the team clicks after fixing it there (recorded in the audit log).
