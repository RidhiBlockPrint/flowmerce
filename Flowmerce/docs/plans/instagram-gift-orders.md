# Instagram: Send a gift through Amazon MCF (test first)

Owner, 21 Dec 2026: "Make the page for MCF order ... so the social media team can generate an order by themselves and
can send an item to the creator through MCF only. Make it for testing first, don't link the actual MCF thing in it;
after completion we will make it actionable and then it will go into the live website." Approved as recommended the
same day: Full access only; no Amazon call in the test; the address is checked, then thrown away; the gift order's
number is never the creator's name; a test order does NOT mark the round "Gift sent" (M1); a new table, run only with
the owner's yes. This is step 2 of three (step 1: Content board, built; step 3: the Instagram Overview).

Owner, 21 Dec 2026: "Approve as recommended, build it": G1 to G6 below as recommended. The plan review that came back
the same day added the rules marked **(review)**; they choose the safer side and invent no figure. It reverses part of
the 17 Dec 2026 rule "leave MCF out" for gifts only.

## 1. What changes for the team

1. **A new sidebar page, Instagram > Gift orders**, behind its own switch. It lists the gift orders made so far, newest
   first, 15 a page: number, brand, creator, items, speed, who made it, when, and the state (**Test, not sent** or
   **Cancelled**). The page's subtitle says plainly: "Test mode: nothing is sent to Amazon." (a line of
   text, not a notice box).
2. **New gift order** (Full access only) opens a form on that page. A **Send a gift** button on a gift round (in its
   Collaborations panel) opens the same form with the round already chosen and its "Prints sent" filled in.
3. **The form, top to bottom:**
   - **Gift round**: the round this gift belongs to (creator and brand come from it). Every gift belongs to a round.
     From the round's button it is already chosen; from the page, the team types part of a creator's handle and picks
     from that creator's open rounds (searched on the server, 15 at most). **(review)** A gift can go only to a round
     that is open: not archived, not Closed, Declined or No reply, its creator not marked "Do not work with" and not
     forgotten. Earlier stages are allowed, as the team may skip stages.
   - **Items** (G2): each print with its **size**, and beside each size **Amazon's stock** (fulfillable units, "as of
     Flowmerce's last read" with its date and time: the Droplet reads Amazon every 6 hours). Only sizes Amazon holds
     enough of can be picked: MCF ships only what is in Amazon's warehouse, unlike a made-to-order shop order.
     **(review)** When Amazon lists a size under more than one seller SKU (a SKU that changed), each SKU is its own
     choice with its own stock, so the order always names exactly one SKU.
   - **Quantity** (G3): up to 5 lines and 3 of each size.
   - **Shipping speed** (G5): Standard (the default), Expedited or Priority.
   - **Note on the packing slip** (G4; Amazon requires one, up to 750 characters): the team types it. **(review)** It
     is checked and then thrown away like the address, because a note to a creator naturally carries their name;
     it is never shown again.
   - **Delivery address** (G6, the owner's choice: United States only): name, address line 1, line 2, city, state,
     ZIP code, phone (optional). In the test a made-up address is fine.
4. **Make test order**: the server checks everything (items, stock, speed, note, address) the way Amazon will, then
   **throws the address away** and saves the order without it. The order gets a number like **RBP-GIFT-20261221-01**
   (store code, GIFT, the store's date, that day's count), never the creator's name. The round's history gets one line
   ("Test gift order RBP-GIFT-20261221-01 made, not sent"); its stages are untouched, so **Gift sent stays empty** (M1).
5. **Cancel** on a test order marks it Cancelled (Full access) and adds one history line to the round, as the live
   version will cancel at Amazon while Amazon still allows it (Received or Planning).
6. **On a phone** the list becomes cards and the form one column.

## 2. Decisions for the owner (recommendations first)

| # | Question | Recommended | Other choice |
|---|---|---|---|
| G1 | Where the form lives | Its own sidebar page "Gift orders", plus a Send a gift button on each round | Only a button on the round, no page |
| G2 | Which sizes can be picked | Only sizes Amazon holds enough of | Any size, with a warning |
| G3 | Most per gift order | Up to 5 lines and 3 of each size (Amazon allows 100 lines, 250 units) | A limit the owner names |
| G4 | Packing-slip note | The team types it each time (no wording invented for the brands) | A fixed line per brand that the owner writes |
| G5 | Shipping speeds allowed | Standard, Expedited and Priority, Standard by default | Standard only |
| G6 | Where gifts can go | United States only | Ask again when a creator outside the US agrees |

## 3. How it is built

- **Switch:** `INSTAGRAM_GIFT_ORDERS` (off by default; on locally first; only while `INSTAGRAM_CREATOR_WORK` is on,
  as gifts need rounds). Off: no page, no button, the routes answer "switched off". Nothing reaches Amazon in this
  step whatever the switch says: the code has no Amazon call to make.
- **Table:** `flowmerce.ig_gift_order`, in `new-database-sql/instagram_gift_orders.sql` with its rollback file, run
  only with the owner's yes. One row per gift order: id (made by the browser, so a double click saves once), store,
  gift round, order number (unique; letters, digits and hyphens, at most 40 characters, Amazon's limit), mode (test),
  state (test / cancelled), items (print, size, seller SKU, quantity; 1 to 5 lines), speed, "address and note
  checked" yes/no, who made and cancelled it, when, and a version for safe edits. **There is no column for any part of
  an address, name, phone or the packing-slip note**, by design; the table comment says so. Row security on; only the
  server's key may read or write it. The SQL file is in `new-database-sql/instagram_gift_orders.sql` (with its
  rollback); it is run only with the owner's yes.
- **Order number:** store code + `-GIFT-` + the store's date (`YYYYMMDD`, New York for Ridhi, Phoenix for CPC) +
  a two-digit count for that store and day. The database refuses a repeated number; the server then takes the next
  one (three tries).
- **Requests:** opening the page is one request (`GET /api/instagram/gift-orders?brand=`, the list and the shared
  frame; on All, both brands' orders). Opening the form sends nothing until a round is known. Typing a handle asks
  `GET /api/instagram/gift-orders/rounds?q=` once typing stops (open rounds of the top bar's brand, both on All;
  15 at most). Choosing a round asks `GET /api/instagram/gift-orders/choices?round=` (the round, its prints with their
  sizes and Amazon stock, read once). Saving is one `POST`; cancelling is one. So the page opens with one request of
  its own, and the form adds at most two more.
- **Sizes and stock:** a print in a round is stored by its Shopify handle. A new read-only view,
  `flowmerce.ig_gift_stock` (in the same SQL file), gives each live size of a product (`flowmerce.variant`) with
  Amazon's stock for it (`flowmerce.fba_stock`, the same match the Shipping order journey uses: variant or seller
  SKU), one row per seller SKU, so the server reads the round's prints in one request. The seller SKU Amazon will need is kept on the
  order line. A size with no Amazon row shows "not at Amazon", never 0. Stock rows Amazon stopped reporting are not
  cleared by the sync, so the date of each figure is always shown; in this test nothing ships, and the go-live preview
  from Amazon is the real check.
- **The address check** follows Amazon's model file (`fulfillmentOutbound_2020-07-01`): name, line 1, ZIP code and
  country are required, city is required in the US; Flowmerce also checks a two-letter US state, a 5- or 9-digit ZIP
  and a sensible length for each line. An error names the field, never what was typed. The checks use only text
  rules (no number conversion that could fail with the value in its message), and every failure is a plain
  "check this field" error, so the crash handler never sees an address. The address and the note are never stored,
  logged, put in history or the audit log, or sent anywhere in this step. **(review)** The audit log's line holds only
  the order number, the round id and "test".
- **Demo:** the demo backend gets a handler for these routes that, like the server, keeps no address or note (the demo
  saves its changes in the browser).
- **Who may do what:** View sees the page and the list; Full access makes and cancels orders (checked on the server,
  not just by hiding buttons).

## 4. Errors

- **Fails loudly to the person:** a save or cancel that does not go through says why and names the order number or the
  round (wrong field, too little stock, round not open, saved meanwhile by someone else). As everywhere in Instagram
  (data.py), the order is saved first and the round's history line just after; if that line fails, the order stands,
  the person is told it saved and the log says why. Saving again with the same order id gives the same order.
- **Falls back quietly:** nothing. (As built: a round's sizes and their Amazon stock come from one read of the
  `ig_gift_stock` view, so a failed read fails loudly in the form with Try again; with no sizes there is nothing to
  pick. A size Amazon does not list shows "Not at Amazon" and cannot be picked.)
- **Log only:** the order number and round id, never a creator's handle, a name or any part of an address.

## 5. Tests (written with the build)

- Order numbers: store date at midnight in New York and Phoenix, the day's count, a repeated number taking the next,
  the 40-character limit, never the creator's handle.
- Address check: each required field missing, a bad state, ZIP of 4, 5, 9 and 10 digits, a non-US country, odd values
  (numbers, lists, very long text); the error never contains the typed value; the saved row, the history, the audit
  line and the log hold no address and no note (checked on the fake database and with a captured log).
- Rounds: archived, Closed, Declined, No reply, Do not work with and forgotten are refused; an early stage is allowed.
- SKUs: a size with two Amazon SKUs gives two choices; the order keeps the one chosen; stock is shown with its date.
- Items: a size not at Amazon, stock short of the quantity, 0 and 6 lines, quantity 0 and 4, a print from the other
  brand.
- A test order leaves the round's stages and Gift sent untouched and adds one history line.
- View cannot make or cancel; the routes answer "switched off" with the switch off; saving twice with the same id
  gives one order.
- Screen: the form at 1,440 and 390 px, the switch on and off, request counts and timings.

## 6. Not in this step: going live

A separate plan with the owner's yes, under the Amazon keys rule (reads only today; each first use agreed): the form
would first ask Amazon for a preview (fees, ship and arrival dates, whether it can be filled), then create the order
with the order number as Amazon's `sellerFulfillmentOrderId` and `displayableOrderId`, and the day as
`displayableOrderDate` (both also required by Amazon); the address and the note would go to Amazon in that one
request and still never be stored. A sent gift would then mark the round's Gift sent date, and Shipping's existing MCF sync would
pick up its tracking. Before that: an ADR for Flowmerce's first write to Amazon, write access on the Amazon keys, and a
check that Shipping keeps gift orders apart from customer orders.

## 7. Files (expected)

- New: `new-database-sql/instagram_gift_orders.sql` and `_rollback.sql`; `src/flowmerce/modules/instagram/gifts.py`
  (the pure rules: numbers, address check, item checks), `gift_data.py` (reads and writes), `gift_service.py`;
  `frontend/src/components/instagramGifts.jsx`, `frontend/src/lib/instagramGifts.js`; demo handler in
  `frontend/src/demo/modules/instagram.js`; tests `tests/unit/instagram/test_gifts.py`,
  `frontend/tests/instagram-gifts.test.mjs`.
- Changed: `instagram/config.py` (switch), `instagram/api.py` (routes), `seo/api.py` (pagesOff), `.env.example`,
  `frontend/src/lib/routes.mjs` (Gift orders item), `views/Instagram.jsx`, `instagramCollabs.jsx` (Send a gift button),
  `lib/instagram.js` (page tab); docs (CHANGELOG, FILE_REGISTRY, roadmap, setup).

## 8. Way back

Switch off and restart: the page and the button disappear. The table holds only test orders with no personal data;
its rollback file drops it. The rounds keep their "Test gift order ... made" and "... cancelled" history lines.

## 9. As built (21 Dec 2026)

Built behind `INSTAGRAM_GIFT_ORDERS` (on in the local `.env` only; off on the Droplet; not released), as planned except:
the quiet stock fallback in section 4 was dropped (a round's sizes and their stock are one read, so a failed read fails
loudly with Try again; section 4 now says so). On a phone the order list and the Sizes table become cards (section
1.6). A shared link with `gift_round` opens the form only for Full access. Other differences from section 7: the demo handler is its own file, `frontend/src/demo/modules/instagramGifts.js` (registered in
`demo/index.js`), and the service tests are their own file, `tests/unit/instagram/test_gift_service.py`. The round's
history shows "Test gift order RBP-GIFT-... made, not sent" or "... cancelled" (`lib/instagramCreators.js`).

Checks run on 21 Dec 2026: `pytest` 6,072 passed; `ruff check .` and `mypy` clean; `node --test tests/` 875 passed;
`npm run build` passed. Ten broken copies of the code (an archived round, a Do not work creator, 4 of a size, the address
or the note stored, a second history line on a crossed save, the date in UTC instead of the store's day, the switch
without creator work, the screen's open-round rule, the demo keeping the address) each made a test fail. The crossed
save was first missed and got its own test.

Browser check: on the demo preview (made-up data) the Send a gift button opened the form at that round; King (0 at
Amazon) and Twin (not at Amazon) could not be picked, Queen up to 3; a 4-digit ZIP was refused with a message naming
the round, not the address; the saved order was listed, then cancelled; the address and note were nowhere in the
browser's storage or the page address; at 390 px the list and the sizes are cards and nothing scrolls sideways.

Review (21 Dec 2026, SEND BACK, all fixed): the stock-fallback and phone-card points above; a removed print's row key
(two removed prints shared one); the ZIP check now takes ASCII digits only; the shared-link form for View only; a
View-only test for make and cancel. Checks after the fixes: `pytest` (full suite), `ruff`, `mypy`, `node --test
tests/` 878 passed, `npm run build`.

SQL: `new-database-sql/instagram_gift_orders.sql` was RUN on the ERP database on 21 Dec 2026 (owner: "Run the SQL").
Checked after: `ig_gift_order` empty, row security on, only the server's key may use it; `ig_gift_stock` has Ridhi
6,271 sizes (2,577 listed at Amazon, 1,414 with stock) and CPC 1,966 (1,348 and 1,013), Amazon figures read 21 Dec
11:27 UTC. On the local app (switch on): the page opens with 1 request of its own, 0.32 s warm (0.61 s on the first
load after a restart); the creator search 0.30-0.33 s; a round's sizes 0.32-0.34 s.

Real test order, 21 Dec 2026 (owner: "Make a test order", "you check yourself"): no open round had prints chosen, so
four Ridhi best sellers were put on one imported Ridhi round (stage Gift sent) and taken off again afterwards (its
history shows both saves). Of their 34 sizes, 32 were listed at Amazon and 5 had stock; exactly those 5 could be
picked (one with 2 at Amazon allowed up to 2). RBP-GIFT-20261221-01 was made in the form: 1 Slate Blue Stripe
tablecloth 60" x 60" (RTCB120-6060, 152 at Amazon as of 11:27 UTC), Standard, with a made-up note and address. Checked
after: the order and its list hold no address or note, the server log has neither, the round has one history line
"Test gift order RBP-GIFT-20261221-01 made, not sent", and its stage and Gift sent date are unchanged. The order is
left in place as a test (Cancel is on the page). Not checked: Cancel on the ERP database (checked on the demo only),
and a real phone.
