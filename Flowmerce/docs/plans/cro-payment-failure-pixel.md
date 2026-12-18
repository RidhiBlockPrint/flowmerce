# Plan: why payments fail for shoppers who leave (checkout pixel)

Status: **on hold (owner, 18 Dec 2026): no development store will be set up for testing.** The plan's first step
needs one, so nothing goes ahead. Restarting needs a new decision from the owner on how to test.

Written 18 Dec 2026 at the owner's request ("Write the plan"), as Phase B of
`cro-checkout-why.md`. Nothing here is built or added to a store. Building needs the owner's yes; adding the pixel to
the live stores also needs Ravi's yes, after a test on a development store.

## 1. Why

The CRO Payments card counts failed payment attempts (191 in the owner's screenshot of 18 Dec, "incl. retries"), but
Shopify keeps no reason for most of them:

- Shopify's `payment_attempts` report has no reason column (21 column names tried on 17 Dec 2026, all refused).
- The "Why payments fail" block (`cro/payment_failures.py`, live since 18 Dec) reads error codes from orders. A code
  exists only when the shopper failed and then paid on a later try: about 1 in 100 orders.
- A shopper who gave up after a failed payment leaves no order, so their reason is lost.

The biggest gap on the screenshot is the "None" wallet row (cards typed by hand): 82 failed of 719 attempts, 89.7%
success, against 98%+ for Shop Pay and Apple Pay. Today we cannot say whether those are wrong card details, bank
declines or something in our checkout.

**Outcome for the CRO manager:** for the last 30 complete days, "Payment errors shoppers saw at checkout", grouped into the same
plain reasons as today's block (bank declined, card details wrong, card check failed, other), with counts, including
shoppers who left.

## 2. What Shopify offers (checked in Shopify's documentation, 18 Dec 2026)

Shopify's web pixel standard event **`alert_displayed`** fires in checkout whenever a shopper sees an alert: an inline
field message or a warning banner. Its `alert` holds:

| Field | What it is | Do we send it? |
|---|---|---|
| `type` | One of `PAYMENT_ERROR`, `INPUT_INVALID`, `INPUT_REQUIRED`, `DISCOUNT_ERROR`, `CHECKOUT_ERROR`, `CONTACT_ERROR`, `DELIVERY_ERROR`, `INVENTORY_ERROR`, `MERCHANDISE_ERROR` | Yes |
| `target` | Which part of the page, e.g. `cart.deliveryGroups[0].deliveryAddress.address1` | Yes, only for payment targets |
| `message` | The words the shopper saw, e.g. "Your card was declined" | Yes, for payment alerts only |
| `value` | What was in the field when the alert showed | **Never.** For a payment field this could be part of a card number |

Source: shopify.dev, Web Pixels API, standard event `alert_displayed`. Event available only on checkout.

**Not yet known; the development-store test (section 7, step 1) settles these:**
1. Whether a bank decline from Shopify Payments shows as `PAYMENT_ERROR` (with a message) or only as a general
   `CHECKOUT_ERROR`.
2. Whether a typed card number, expiry or CVC error shows as `INPUT_INVALID` with a payment `target`. Card fields sit
   in Shopify's own secure frame, so they may not fire at all.
3. Whether Shop Pay, Apple Pay and Google Pay failures fire anything. They run in their own windows, so probably not.
   If not, the new figures cover typed cards (the "None" row), which is where most failures are.
4. Whether messages come in the shopper's language (both stores sell in English, so likely one set of messages).

If test 1 and test 2 both fail, the pixel cannot answer the question, and we stop there with nothing changed on the
live stores.

## 3. What would be built

1. **One custom pixel per store** (Shopify admin > Settings > Customer events > Add custom pixel). About 20 lines. It
   listens only to `alert_displayed`, keeps alerts of type `PAYMENT_ERROR`, and `INPUT_INVALID` / `INPUT_REQUIRED`
   whose `target` is a payment field, and sends `{store, type, target, message}` with `navigator.sendBeacon` as a
   **plain-text body** (a JSON body would make the browser ask our server's permission first, and the send would be
   dropped); the server reads the JSON out of that text. No email, name, address, cart, client id, checkout id or
   field value is read or sent.
   - The same pixel can later also send `DISCOUNT_ERROR` for `cro-failed-discount-codes.md`, so the two plans share
     one pixel and one address. That part is only added with its own yes.
   - Privacy setting in Shopify: purpose "Analytics", "Does not qualify as data sale". Shoppers in regions that ask
     for consent and say no are not counted, so the figures are a floor, and the card says so.
2. **A small Flowmerce address, `POST /api/hooks/checkout-alert`**: the rules in a new file
   `modules/cro/checkout_alerts.py`, the route in its own small router outside `/api/cro` (the way `sync/api.py`
   holds `/api/hooks/shopify`). It must be let through **both** sign-in gates: `HOOK_PATHS` in
   `frontend/src/middleware.js` (the website's gate; without it every post gets 401 on the Droplet) and `HOOK_PATHS`
   in `seo/app.py`. Because anyone can read a pixel's code, it cannot hold a secret, so the address protects itself:
   - answers 404 while the switch `CRO_CHECKOUT_ALERTS` is off (default off);
   - accepts only the two known store names, the listed alert types, a body under 1 KB, a `message` under 200 and
     a `target` under 120 characters; anything else is dropped and counted in the log, not stored;
   - stores at most 2,000 alerts per store per day; the check and the count go in one database step, so two posts
     at once cannot pass the cap together;
   - never stores the shopper's IP address or browser details.
3. **One table, `flowmerce.cro_checkout_alerts`** (`new-database-sql/cro_checkout_alerts.sql` and
   `cro_checkout_alerts_rollback.sql`): one row per store, store day, type, target group and message, with a count
   raised by the database's own increment. No customer data; rows older than 400 days are deleted by one line added
   to the CRO round (`cro/scheduler.py`).
4. **On the "Why payments fail" block** (`frontend/src/components/croCheckoutWhy.jsx`, behind the same switch): a
   second list, "Errors shoppers saw at checkout", per reason group, for **the same last 30 complete days** as
   today's "failed then paid" list, so the two can be compared. It comes inside the existing
   `/api/cro/checkout-why/payments` answer: no extra request (light pages rule).

**Reasons.** Each message is put in a `payment_failures.REASONS` group by one table, `MESSAGE_GROUPS`. That table can
only be filled once the development-store test (section 7, step 1) shows Shopify's real messages, so it is filled
then; until a message is in it, it counts as "other".

## 4. The figures can be faked, and the guards

The address is open, so anyone who finds it could post made-up alerts. What that could do and what stops it:

- **Their own words on the CRO screen:** only messages listed in `MESSAGE_GROUPS` are shown with their words. An
  unlisted message is stored but shown only as "other (N unknown messages)"; its words go to the log (cut to 200 characters, nothing else added) for the
  developer, who adds it to the table if it is Shopify's. All text is shown as plain text, never as page code.
- **Inflated counts:** possible within the cap. The list says the counts come from shoppers' browsers and are a
  guide, not an exact figure, and the first live week is checked against Shopify's own failed-attempt count.
- **Real alerts blocked by filling the cap:** on a day the cap is reached, the list says "Too many alerts on <day>,
  the rest were not counted" for that day instead of a figure. A real day is far below 2,000: the Payments card
  showed 191 failed attempts over its whole period, a handful a day.
- Ravi may also add a request limit for this address in the Droplet's web server.

## 5. Error strategy

- **Fails loudly:** nothing; this is an extra list and no save, money, stock or shipping depends on it.
- **Falls back quietly:** the table cannot be read, so the list says "Checkout alerts could not be read" and the
  "failed then paid" list shows as today; the reason goes to the log.
- **Log only:** a post that fails the checks, a database write that fails (the pixel never waits for or reads the
  answer, so a lost alert is only logged), the cap reached (once per store per day). While the switch is off the
  address answers 404 without logging, so a pixel left installed makes no log noise.

## 6. Cost and load

- Shopify: free (custom pixels are part of every plan).
- Droplet: one small database write per alert, a handful a day per store at today's numbers (2,000 a day at the
  most). No new job, timer or cache; nothing kept in the app's memory.
- Checkout speed for shoppers: the pixel runs in Shopify's sandbox and sends with `sendBeacon`, so it does not hold
  up the checkout.

## 7. Order of work (each step waits for the yes before it)

1. **Development store test first** (not Ridhi or CPC), with a throwaway pixel that only writes the alerts to the
   browser console: pay in Shopify Payments test mode with Shopify's published test cards (declined, insufficient
   funds, wrong CVC, expired), a typed wrong card number, and a Shop Pay test. Write down which alerts fired and the
   exact messages. This answers section 2's four questions and fills `MESSAGE_GROUPS`. If the pixel sees no payment
   alerts, stop: nothing built, nothing changed on the live stores.
2. **Owner yes to build** the address, table and list behind `CRO_CHECKOUT_ALERTS` (off), with tests: field checks,
   dropped bodies, the cap (including two posts at once), the count increment, the message-to-reason table,
   unknown messages shown as "other", midnight in the store's time zone, an empty day, the table not answering.
   Documents updated in the same change: `docs/FILE_REGISTRY.md`, `CHANGELOG.md`, `docs/development/roadmap.md`,
   `.env.example` (the new switch). Committed to `next`.
3. **SQL run by the owner** on the ERP project (`new-database-sql/cro_checkout_alerts.sql`).
4. **Released** with the next release train (one PR, at most one deployment a day), switch still off.
5. **Owner and Ravi yes**, then: switch on on the Droplet, the pixel added to Ridhi, a week of figures checked
   against Shopify's failed-attempt count, then Cotton Print Club. The owner (or Ravi) adds the pixel in Shopify
   admin; Flowmerce never writes to the stores (owner rule, 30 Nov).

## 8. Way back

- Remove the custom pixel in Shopify admin (Settings > Customer events): alerts stop at once.
- Switch `CRO_CHECKOUT_ALERTS` off: the address answers 404 and the list disappears.
- The table holds no customer data; keep it, or run `cro_checkout_alerts_rollback.sql`.
- Full undo of the code: revert its commit on `next`; once released, the revert goes to main with the next release (or as an urgent-fix PR).

## 9. Questions for the owner

1. Is a public address on the Droplet (`/flowmerce/api/hooks/checkout-alert`) acceptable, guarded as in sections 3
   and 4?
2. Which development store do we test on, and who creates it (Ravi, or the owner's Shopify Partner account)?
3. Should the pixel also send refused discount codes (`cro-failed-discount-codes.md`) from the start, or payments
   only first?
4. Keep 400 days of counts, like Site health?
