# Plan: count discount codes shoppers typed that the checkout refused

Status: **plan only, not built.** Written 10 Dec 2026 for the managers' promo code request. Building it needs the
owner's and Ravi's approval, because it adds code to the live stores' checkout, and a test on a development store
first.

## Why
The Discount codes card shows codes that worked (Shopify's sales report only sees orders). It cannot show a shopper
who typed `XMAS20`, was told the code is not valid, and left. A code printed wrongly on a flyer or an email, an ended
code still promoted in an ad, or a code with a minimum spend shoppers do not reach all look like "no orders" today,
with no sign that people tried.

## What would be built
1. **A checkout pixel (Shopify "custom pixel", Customer events).** It listens for the standard checkout event
   `alert_displayed` and keeps only alerts of type `DISCOUNT_ERROR`. Each one sends the store, the typed code (upper
   case, trimmed), the alert's message and the time. Nothing about the shopper is sent (no email, name, address or
   cart contents beyond the code).
2. **A small Flowmerce endpoint** that accepts those events, checks the store and the size of each field, and adds
   one row per event to a new table (code, store-local day, count). Repeats on the same day add to the count with the
   database's own increment, so a retried event is not counted twice by a second write.
3. **On the Discount codes card:** "Refused at checkout" per code for the chosen days, and a list of refused codes
   that are not live in Shopify (likely typos or ended codes).

## What it changes outside Flowmerce
- A custom pixel is added to each store (Settings > Customer events). That is a change to the live store, so it is
  outside the rule that Flowmerce only reads Shopify, and needs the owner's and Ravi's yes.
- The pixel sends events to a public Flowmerce address, which must accept unsigned posts from browsers. It needs a
  rate limit and a store check so it cannot be filled with junk.

## Order of work (once approved)
1. Confirm in Shopify's current documentation that `alert_displayed` with `DISCOUNT_ERROR` fires for typed codes in
   both stores' checkouts, and what the event holds.
2. Build the endpoint and table behind a switch (off), with tests.
3. Add the pixel to a **development store**, type good and bad codes, and check the counts match.
4. Owner and Ravi approve; add the pixel to Ridhi, then Cotton Print Club.
5. Show the figures on the card behind the same switch.

## Way back
Remove the custom pixel from the store (Settings > Customer events), switch the card off, and leave the table (it
holds no customer data) or drop it with a rollback SQL written alongside the create SQL.

## Open questions for the owner
- Is a public endpoint on the Droplet acceptable for this, or should events go through an existing collector?
- How long should refused-code counts be kept?
