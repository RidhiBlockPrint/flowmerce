# Instagram gift orders: Amazon's stock now, and a speed-and-price meter

Owner, 21 Dec 2026, after the first test gift order: "make sure [we] are mentioning the current amazon inventory for
placing the order and a meter for checking the competitive prices among amazon standard, fast delivery". Then, after
the two ways were set out (Amazon's own quote, recommended; or a fee table kept in Flowmerce): "Write the plan".

This builds on `instagram-gift-orders.md` (test only, built, in `next`). Orders stay TEST ONLY: nothing here creates an
order at Amazon. What changes is that the form **asks Amazon two questions**: how many of these sizes it holds right
now, and what each speed would cost and when it would arrive. They are the first time a person, not a background job,
makes Flowmerce call Amazon, and the quote is the first time a delivery address goes to Amazon. Under the Amazon keys
rule (owner, 14 Dec: reads only, owner yes before each use, values never shown, keys never copied off the Droplet)
both need the owner's yes, as decisions A0 and A6 below.

## 1. What changes for the team

1. **Stock now.** When a round is chosen in New gift order, its sizes show at once with Flowmerce's stored figure
   ("152 at Amazon · as of 16:57", read every 6 hours). Then Amazon is asked for those seller SKUs and each figure turns
   into "**151 at Amazon now**". Amazon's figure **replaces** the stored one both ways: a size Amazon now holds none of
   can no longer be picked, and a size stored as 0 that Amazon now holds becomes pickable. If Amazon does not answer,
   the stored figure stays with "Amazon did not answer just now; figure from 16:57". If Amazon is busy (its "too many
   calls" answer, most likely while the 6-hourly stock read runs), the words are "Amazon is busy just now; figure from
   16:57".
2. **Compare speeds.** The button sits under the address. It turns on only once the chosen sizes are valid and the
   address passes the same check the save uses today (name, street, city, two-letter state, ZIP, United States). One
   question to Amazon gives all three speeds. The meter shows one row per speed:
   - Amazon's **fee** for this order, with all its fees added (per unit, per order, transport), in dollars. A fee not
     in US dollars shows no figure, only "Amazon quoted in another currency".
   - The **arrival** window, e.g. "Arrives 26-29 Dec", or Amazon's own note when it has no exact dates.
   - A **bar** whose length is the fee. The cheapest row is marked "Lowest price" and the soonest "Fastest". Each faster
     speed reads "+$4.10 for 3 days sooner" against Standard.
   - A speed Amazon cannot fill is greyed, with Amazon's reason.
   Picking a row sets the Shipping speed. Any change to the sizes, quantities or address after the quote clears the
   meter ("Changed since the quote: compare again"), so the meter never shows figures for a different order.
3. **At save** (only for a new order: a repeated click on an order already saved returns it as today, before any of
   this), the server asks Amazon again:
   - stock for the chosen seller SKUs only. If Amazon now holds fewer than asked, the save is refused naming the size:
     "Amazon now has 1 of Slate Blue Stripe 60x60; lower the quantity". If Amazon does not answer, the order is saved
     against the stored figure and marked "stock not rechecked";
   - with A4 yes, the preview for the chosen speed. Only this quote, which the server itself made, is kept with the
     order. The browser never sends a fee or a date.
4. Nothing changes when the switch is off or the store has no Amazon keys: stored stock only, no meter, no Amazon call.

## 2. Decisions for the owner (recommendations first)

| | Question | Recommended | Other ways |
|---|---|---|---|
| A0 | Allow Flowmerce to ask Amazon for an order **preview** (`getFulfillmentPreview`)? It is a POST and is not on the keys rule's list of allowed reads (MCF list/get/tracking, FBA stock). | Yes, as the one allowed POST, guarded in code (section 3). Amazon's description says only that it "returns a list of fulfillment order previews"; it does not say in so many words that nothing changes. Not yet checked: that the keys' Amazon role allows it (the MCF reads already work under the same outbound API). | No: build only the stock part; no meter until go-live |
| A1 | When is Amazon asked for stock? | When a round is chosen (one call; a second only if its prints have over 50 seller SKUs) and at save for the chosen lines | Only at save; or a "Check stock now" button |
| A2 | When is the quote asked? | Only when someone presses Compare speeds | On every change (many calls, half-typed addresses) |
| A3 | Can the address go to Amazon for a quote while orders are still tests? | Yes: it is the same address going to the same place the real order will send it. Flowmerce still stores and logs none of it | No: the meter waits for the go-live plan |
| A4 | Keep the server's quote with the order? | Yes: the chosen speed's fee (whole cents), arrival window (dates) and when it was quoted, in optional columns. That gives a real gift cost per round later | No: shown and forgotten (the save then needs no preview call) |
| A5 | If the quote fails, can a test order still be made? | Yes: while orders are tests the quote is advice. At go-live it becomes required | No: no quote, no order |
| A6 | Where is it first tried with real Amazon? | On the Droplet, after the next release, with the switch on for a short window you name (e.g. one hour). An `.env` switch is on for every Full-access user, so the window is the limit. The calls in that check: for one Ridhi round, 1 stock read, 1 quote (3 speeds in one call), 1 stock read and 1 quote at save, plus Amazon's login if no token is held. About 5 calls. Then the switch stays on only with your yes | A switch limited to named people (more code: a person list read at each request) |

The local app has no Amazon keys and gets none: the keys rule says they are never copied off the Droplet. Locally,
everything is built and checked against a fake Amazon. The real check is A6's window.

## 3. How it is built

- **Switch:** `INSTAGRAM_GIFT_AMAZON` (off by default), working only while `INSTAGRAM_GIFT_ORDERS` is on and the
  store's Amazon keys are set.
- **One Amazon helper:** `sync/amazon_sp.py` (`SellingPartner`) stays the only place Flowmerce talks to Amazon and is
  treated as the shared Amazon helper; Instagram calls it as it already calls `shipping.supabase`. It gains
  `preview(...)`, a POST allowed for exactly one path, `/fba/outbound/2020-07-01/fulfillmentOrders/preview`. Any other
  POST to Amazon's seller API raises before anything is sent (tested). The guard covers only the seller API host:
  Amazon's login is also a POST, to its own address, and keeps working (tested). Its "READS ONLY" header becomes "reads, plus the one order-preview
  POST, which creates nothing".
- **One pace per store:** today the 0.55 s gap is kept per `SellingPartner` object. The jobs run as a background thread
  in the same process as the web app (`sync/amazon.py`: one thread per process), so the gap moves to one shared, locked
  record per store. The form's calls then wait their turn behind the 6-hourly stock read instead of colliding with it.
  The stock read uses Amazon's stock allowance (burst 2). The quote uses the outbound allowance (burst 30), which the
  5-minute MCF job also uses, at far below its limit. This holds while the web app runs as one process: the local and
  hosted start scripts start one uvicorn process; the Droplet's own start command (ridhi-apps) is checked before the
  build. A second process would bring the collision back.
- **Form speed:** the sync jobs may wait up to 30 s per call and try 5 times. A person at the form gets **one total
  limit per request of 12 s**, login included: one retry at most, and Amazon's "wait" capped at 3 s. When the limit is
  spent, the fallback in section 1 applies. A form call never starts a retry that would run past the limit.
- **Stock:** `GET /fba/inventory/v1/summaries` with `details=true`, `granularityType=Marketplace`, the amazon.com
  marketplace and `sellerSkus` (up to 50 a call). The figure is `fulfillableQuantity`. A seller SKU asked for but
  missing from Amazon's answer counts as 0 (Amazon holds none of it), not as "not rechecked". Nothing is written to
  `fba_stock`: the 6-hourly job stays the one writer of that table.
- **Quote:** `shippingSpeedCategories` = Standard, Expedited, Priority in one call; items = the chosen seller SKUs and
  quantities (`sellerFulfillmentOrderItemId` = line 1, 2, ...); the address as typed, country US. From each preview:
  - `isFulfillable`;
  - `estimatedFees`: each `amount.value` is a decimal string, added up and turned into whole cents once, at the edge,
    and only when every `currencyCode` is USD. A half cent rounds up (half-up), once, on the total;
  - the arrival window across **all** shipments: the earliest `earliestArrivalDate` to the latest `latestArrivalDate`;
  - `shippingNotes` when there are no dates;
  - `orderUnfulfillableReasons` / `unfulfillablePreviewItems`.
  - Arrival times are turned into dates in the **delivery state's** time zone, using one table built on the US state list the address check
    already uses (a state with two zones takes its main one), not the store's zone. A Phoenix store sending to New York would otherwise show the
    wrong day. Not yet seen: what time of day Amazon gives. The A6 check records it (dates only, no address) and the
    rule is tested on it.
  - "n days sooner" = Standard's latest arrival date minus the faster speed's latest arrival date, in whole days. 0 or
    less shows no "sooner" line.
- **The meter maths** (cheapest, fastest, "+$x for n days sooner", ties, a missing speed, no dates) is one plain
  function with its own tests.
- **New routes** (Full access, like the others):
  - `GET /api/instagram/gift-orders/stock?round=`;
  - `POST /api/instagram/gift-orders/quote`. It is a POST because the address travels in its body, never in the web
    address.
- **Requests:** the page still opens with 1 request. The form adds the stock read after the sizes show, so Amazon does
  not hold up the form, and the quote only on the button. Measured in the A6 check.
- **SQL (your yes), `new-database-sql/instagram_gift_amazon.sql`:**
  - always: `stock_checked_at timestamptz` (empty = "stock not rechecked");
  - with A4 yes: `quote_fee_cents integer`, `quote_arrives_from date`, `quote_arrives_to date`, `quoted_at timestamptz`.
  - All columns are optional, so today's code keeps working. A rollback file drops them.
  - The SQL is run **before** the switch is turned on (step 1 of the A6 window), since every save under the switch
    writes `stock_checked_at`.

## 4. Errors

- **Fails loudly to the person:**
  - a save refused because Amazon now holds too few (naming the size);
  - a quote Amazon refuses: "Amazon refused this address or these items", with Amazon's own reason shown to the person
    who typed the address, and Try again.
- **Falls back quietly** (a log line says why):
  - the live stock read: the stored figure stays, labelled with its time;
  - the recheck at save when Amazon does not answer: saved against the stored figure, marked "stock not rechecked".
- **Log only:** store, round id or order number, Amazon's status code, and whether it was a retry.
- **The quote's errors are caught in their own small function.** An `AmazonError` carries up to 200 characters of
  Amazon's reason, which can repeat the address, so it is never logged, never re-raised to the crash handler, and never
  put in a history line. The `what` text names no part of the address.
- **Never logged anywhere:** the address, the note, or any key.

## 5. Tests (written with the build)

A fake Amazon, as the sync tests use, for:
- **Amazon guard:**
  - any other POST path raises with nothing sent;
  - one shared pace per store across two helper objects;
  - the 12 s limit, including a capped "wait" and the login.
- **Stock:**
  - groups of 50;
  - a stored 0 that Amazon now holds becomes pickable, and the reverse;
  - a slow answer and a "busy" answer each give their own label.
- **Quote:**
  - fees added in cents from decimal strings (3 fees, a missing fee, a half-cent);
  - a non-USD fee shows no figure;
  - two shipments give the widest window;
  - arrival dates in the delivery state's zone across midnight UTC;
  - an unfulfillable speed shows its reason;
  - the meter rules (equal prices, equal dates, a speed missing, no dates).
- **Save:**
  - a short line is refused and named;
  - a repeated click neither calls Amazon nor refuses;
  - with A4, only the server's own quote is stored, and a fee sent by the browser is ignored.
- **Privacy:** a captured log where the fake Amazon's 400 repeats the address, checked to hold no address; and no
  address in a history line, the audit line or the stored order.
- **Switch:** off, or no keys, gives today's form.
- **Broken copies** of each rule.

A browser check at desktop and 390 px, then the A6 window.

## 6. Not in this step

- Creating the order at Amazon (the go-live plan in `instagram-gift-orders.md` section 6).
- Filling the round's gift cost from the stored quote (possible once A4 is in).

## 7. Files (expected)

- **New:**
  - `src/flowmerce/modules/instagram/gift_amazon.py`: asks Amazon through `amazon_sp` and shapes the answers, with the
    meter rules;
  - `new-database-sql/instagram_gift_amazon.sql` and its rollback;
  - `tests/unit/instagram/test_gift_amazon.py`.
- **Changed:**
  - `sync/amazon_sp.py`: `preview`, the allow-list, the shared pace per store, form speed, header;
  - `instagram/config.py`: the switch;
  - `instagram/api.py`: the two routes;
  - `gift_service.py`: the recheck at save, the server's quote kept;
  - `gift_data.py`: the new columns;
  - `seo/api.py`: pagesOff;
  - `.env.example`;
  - `frontend/src/components/instagramGifts.jsx`: stock now, the meter, cleared on change, header comment;
  - `globals.css`: the meter bars, phone rules;
  - the demo handler;
  - tests: `test_gift_service.py`, `tests/unit/sync/` (allow-list, pace), `frontend/tests/instagram-gifts.test.mjs`;
  - docs: CHANGELOG, FILE_REGISTRY, roadmap, setup.

## 8. Costs and limits

- **No charge for these calls.** Amazon proposed fees for 2026 (a yearly fee plus charges on GET calls for
  third-party developers). It then announced it "will not move forward" with them, and its terms said sellers using
  the API only for their own business would not pay. Checked 21 Dec 2026 at
  https://developer.amazonservices.com/sp-api-fees-update-march-2026. Amazon's "at this time" means this can change;
  any new charge would be raised before use.
- **No daily limit** for these calls. The allowances are about 2 a second, far above what a small team will use.
- **Nothing else new:** no new package, no background job.

## 9. Way back

Set `INSTAGRAM_GIFT_AMAZON=off` and restart: the form is exactly today's. The new columns are optional and stay empty.
`instagram_gift_amazon_rollback.sql` drops them, after a backup and a count.
