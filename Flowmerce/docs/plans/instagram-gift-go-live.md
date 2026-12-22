# Instagram gift orders: sending real gifts through Amazon MCF

Status: approved 22 Dec 2026 (owner: "Approve, build part 1"). **Part 1 is built** behind `INSTAGRAM_GIFT_AMAZON` and
`INSTAGRAM_GIFT_SEND`, both off; tested against a fake Amazon only, SQL run 22 Dec 2026, not released. **Part 2 is built**
(owner, 22 Dec 2026: "build part 2, the private address link") behind `INSTAGRAM_GIFT_ADDRESS_LINK`, off; its SQL file
was run 22 Dec 2026; not released. **Part 3 is built** (owner, 22 Dec 2026: "build part 3, the Shipping gift items
filter"); it needs no SQL, shows while `INSTAGRAM_GIFT_AMAZON` is on, and is not released. **Part 4 is built** (owner,
22 Dec 2026: "build part 4, the totals and Attribution") behind one more switch, `INSTAGRAM_GIFT_RESULTS`, off; its SQL file
`instagram_gift_results.sql` was run 22 Dec 2026; no real Attribution file has been tried. Not released.

As built, part 4 (2.5, 2.6, 4.6) says these points more exactly:
- A gift counts once Amazon has it, on its store's own day it was sent. Cancelled, refused and unfulfillable gifts count as
  nothing; one that left and was lost or returned still counts. A gift without a price, a fee or US dollars is counted, left out
  of the money, and named.
- The results follow the gifts **sent** in the period and count everything they brought in so far, also later. A typed cost
  nobody has explained counts beside the order; the round asks.
- Changing a typed cost forgets the answer "it is the same gift", so the round asks again.
- A round goes with its order: dated on the other side of the period's first day, its code sales still stand beside its order.
- A creator without a link and without a code is "Not tracked"; what their gifts were worth still counts as cost.
- The report's columns are found by name: campaign or ad group; clicks (click-throughs); purchases; units sold; product sales;
  and, in a daily report, the date. The names come from the files the earlier creator app read in December 2026. The
  period is typed, because the usual files hold no dates. Rows without any figure are skipped and counted; a file without one
  of these figure columns, or with a cell that cannot be read (an Excel formula too), is refused whole, naming the column or row; other currencies are not added and are named.
- The gift number may stand in the ad group or the campaign name. Links must be full amazon.com links with their `maas=` tag.
- Known limit: a round with two gifts on either side of the period's first day shows all its code sales beside the second gift
  only, because a code does not say which gift it belongs to. A longer period shows both.
- Known limit: a forgotten creator's name comes back if somebody uploads an old report again.

As built, part 3 (2.4) says these points more exactly:
- The list holds gifts Amazon has: problems first, then the one sent longest ago, 15 a page. Tests, gifts still being
  checked and gifts not sent stay in Instagram > Gift orders. A gift with one of two parcels delivered stays listed.
- Overview > Find an order shows gifts in a table of their own, delivered ones too. In the Shipments search, when no customer
  order matches, "Look in Gift items" carries the text over.
- No price, fee, note or address is sent to Shipping.
- Known limit: a gift with a problem (lost, returned, part-filled) stays at the top of the list; nothing closes it yet.
- A failed read shows an error on the list; in Find an order the customer orders still show, with a line about the gifts.

As built, part 2 differs from the text below in these points:
- `ig_gift_address` holds one row per round, its current link: a new link, a delivered gift or the clean-up deletes the row,
  so there is no "deleted time" column. The round's history says when a link was made and when an address came.
- The address link is shown once, when it is made (only its fingerprint is stored). Lost it: New link.
- A received address is deleted after 29 days, so the daily clean-up keeps the page's "within 30 days".
- Check before the switch goes on at the Droplet: that its proxy passes on each visitor's own network address
  (`CLIENT_IP_HEADER`, `lib/clientIp.mjs`; otherwise 10 wrong links by anyone pause every creator for 15 minutes), and that
  the link opens under `/flowmerce`.
- A new link asks first when one is already out, or when an address has already come (that address is deleted).

As built, part 1 differs from the text below in three points:
- 2.1.7: an earlier gift of the round stops a send until the sender has been shown it; they can then send if they mean to.
- 4.2.6: a gift Amazon never answered for can be dropped when Amazon still does not have it after 30 days, or after 1 day
  when it can no longer be sent again (its address is gone or the round has ended).
- Names: the held address is `gift_hold.py`, and the check of unclear orders
  and the daily deletion are one small job of their own, `gift_jobs.py` (not in `sync/amazon.py`), so an address is
  deleted on time even when the Amazon jobs or the gift switches are off.

Builds on `instagram-gift-orders.md` (the test page, built) and `instagram-gift-amazon-checks.md` (Amazon's stock now and
the speed-and-price meter, planned). It takes in that second plan as part 1 and settles its open decisions A0 to A6
(section 3).

## 1. What the owner decided (22 Dec 2026)

1. **No manager approval.** The person who prepares a gift sends it.
2. **A private link** where the creator fills in their own address, which then fills the gift order.
3. **No maximum number of gifts.** Instead, a running record of how many were sent and what they were worth (product cost
   + MCF cost), so the profit or loss of this marketing can be worked out.
   Later the same day: the product is valued at its **Amazon listed price**; creators put an **Amazon link** in their post,
   and sales are followed on Amazon.
4. **Every gift order made in Flowmerce has its own unique number.** Its tracking shows in Instagram and also in Shipping,
   under a separate Gift items filter.
5. **The owner places the first real order.** Claude never sends one, and never asks Amazon for a quote.

## 2. What changes for the team

### 2.1 Making and sending a gift (Instagram > Gift orders)

1. Open the creator's gift round and press **Send a gift**, or start from the Gift orders page (both exist today).
2. Pick prints, sizes and quantities. Each size shows **Amazon's stock now**.
3. The **address** fills itself when the creator has used the private link (2.2). It can also be typed, as today.
4. Write the packing-slip note.
5. **Compare speeds** shows Amazon's fee and arrival dates for Standard, Expedited and Priority.
6. **Send gift to Amazon** opens one last check: the items, the address, the speed, the fee and the product value, with the
   words "Amazon will pack and ship this". Confirming places the order.
7. If the round already has a gift with Amazon, that check says so and names the earlier order. It warns; it does not
   block, because a second gift can be intended.

Full access to Instagram sends and cancels, as with test orders. View sees the list without money.

### 2.2 The creator's address link

1. **Copy address link** on the gift round makes a private link. The team sends it to the creator on Instagram.
2. The creator opens a simple page with the brand's name: name, street, apartment, city, state, ZIP code, phone (optional).
   United States only. No sign-in. The page shows nothing else about the gift, the creator or Flowmerce.
3. After **Send my address** the link stops working. The round shows **Address received**, and the gift form fills itself.
4. A link lasts 14 days. **New link** replaces it, for example when the creator made a mistake.
5. The page says in one line what the address is used for and that it is deleted once Amazon has the order.

### 2.3 Following a gift

| State | Meaning | Who moves it |
|---|---|---|
| Test, not sent | A test order, as today | Person |
| Checking with Amazon | Amazon did not answer clearly; Flowmerce asks again | Flowmerce |
| Not sent | Stopped before sending, refused by Amazon, or not found there; the reason says which, and what can be done (4.2) | Flowmerce |
| With Amazon | Amazon accepted it | Flowmerce |
| Shipped | A parcel has left, with carrier and tracking link | Flowmerce |
| Delivered | Every parcel has arrived | Flowmerce |
| Problem | Amazon cannot fill it, or the parcel is lost or coming back | Flowmerce |
| Cancelled | Cancelled at Amazon | Person |

- When Amazon accepts the order, the round's **Gift sent** date is filled with the store's date, if it is empty. The team's
  own reminders (arrival check, content due) then start as they do today.
- **Cancel** asks Amazon and works only while Amazon still allows it (Received or Planning). If Amazon is already packing,
  the page says it is too late. While an order is Checking with Amazon it cannot be cancelled or changed.
- After a cancel, the round's Gift sent date is looked at again, but only if Flowmerce filled it and nobody changed it: it
  becomes the date of another gift still going to that round, or is cleared when there is none.

### 2.4 Shipping > Shipments > Gift items

- A new **Gift items** filter lists gift parcels: order number, brand, creator's handle, items, carrier, tracking, last scan
  and state. The order search finds them by gift number or tracking number.
- Gifts are **never** mixed into customer orders: not in the other filters, the Overview figures, Hand checks or Analytics.
- Delivered gifts leave this list, following the existing rule that Shipping does not show delivered orders. They stay in
  Instagram > Gift orders.

### 2.5 How many gifts, and what they were worth

At the top of Gift orders, for the chosen period and brand:

- **Gifts sent**, and units
- **Product value** (Amazon listed price)
- **MCF cost**
- **Total worth** (the two added)

Each order shows its own three figures. A creator's results show the same totals beside their code sales.

- **Product value** is the price on Amazon at the moment of sending, times the quantity, copied onto the order so a later
  price change does not rewrite old gifts. If Amazon gives no price, the sender types it before sending; it is never $0.
- **MCF cost** is Amazon's fee quote at the moment of sending. Amazon's final charge can differ slightly, so it is labelled
  "Amazon's quote".
- A gift that never shipped (cancelled, refused, or Amazon could not fill it) counts as nothing. A lost or returned gift
  still counts.
- Rounds from before this page keep the gift cost typed by hand. When a round with a typed cost gets its first real order,
  the last check asks: "Is the typed cost this same gift?" Yes: the order's figures replace it. No: both count, because the
  creator had two gifts. The answer can be changed on the round.

### 2.6 Sales from the creator's Amazon link, and the result

**Why a special link is needed.** An ordinary Amazon link leaves nothing on the order that says which creator sent the buyer,
so sales cannot be shared out from Amazon's order list. Amazon's free tool for this is **Amazon Attribution**: a tagged link
for each creator, whose clicks, purchases and sales Amazon reports. It counts purchases within 14 days of the click and gives
the sale to the last tagged link clicked. The earlier creator app (Setu) was built around the same links and files.

1. Someone with the Amazon Ads login makes one tagged link per gift and names it with the gift number.
2. They paste it on the gift round. **Copy Amazon link** gives it to the team to send to the creator. The round warns when a
   gift has shipped and no link is saved.
3. Once a week someone downloads Amazon's Attribution report and uploads it in Gift orders. Flowmerce matches rows by gift
   number and lists any it cannot match, for a person to link.

Per creator, per brand and in total:

> **Sales minus gift worth = Amazon sales from the creator's link + our own store's sales with the creator's code − gift worth**

- The two kinds of sales are shown separately and never overlap: one is bought on Amazon, the other in our store.
- This is **not yet profit**, and the screen says so: the products sold also cost money, and Amazon takes its fees. With the
  figure in L3, a second line shows **Estimated profit = sales × what is left of a sale − gift worth**.
- A listed price includes our margin, so it is higher than what the gift really cost. The result therefore errs on the
  cautious side.
- A creator with neither a tagged link nor a code shows "Not tracked". Their gift worth still counts in the totals, on its
  own line.
- Not counted: buyers who saw the post and searched Amazon themselves, and purchases more than 14 days after the click.

## 3. Decisions for the owner

Everything in section 1 is settled. These are left; the recommendation is what gets built on "approve as recommended".

| # | Question | Recommended | Other choice |
|---|---|---|---|
| L1 | Allow Flowmerce three more actions at Amazon: get a quote, create a **gift** order, cancel a **gift** order? This changes the "reads only" rule of 14 Dec. | Yes, limited in code to order numbers that contain `-GIFT-` (4.1) | No: the page stays a test |
| L2 | How long is a creator's address kept? | Encrypted, and deleted when Amazon confirms the order; at most 30 days if no gift is sent. A repeat gift needs a new link. | Keep it for the next gift: easier, but Flowmerce then holds creators' home addresses |
| L3 | Out of every $100 sold, how much is left after product cost and Amazon's fees? Needed for estimated profit. | The owner gives one percentage per brand; until then only "Sales minus gift worth" shows | No profit line |
| L4 | Can a gift go out when Amazon gives no quote? | No: no fee, no send. Otherwise the cost record has holes | Send without a fee |
| L5 | Use one Amazon Attribution link per gift to follow Amazon sales? | Yes: free; one weekly report upload | Ordinary links: no sales can be shown per creator |

Settled here from the earlier plan, unless the owner objects: A0 is L1. A1 and A2: stock is asked when a round is chosen and
at send; the quote only on the button and at send. A3: the address goes to Amazon for the quote. A4: the quote is kept. A5
is L4 for real orders; a test order can still be made without a quote. A6: the owner's own first order is the real check
(section 7).

## 4. How it is built

### 4.1 Amazon

- One more read: the listed price of the chosen seller SKUs (`getPricing`, up to 20 a call). It falls under L1's yes. Whether
  the keys' role allows it is not confirmed; if not, prices are typed.
- `sync/amazon_sp.py` stays the only place that talks to Amazon. It gains exactly three writes; any other write raises
  before anything is sent:
  1. `POST /fba/outbound/2020-07-01/fulfillmentOrders/preview`
  2. `POST /fba/outbound/2020-07-01/fulfillmentOrders`, only when both order numbers in the body match
     `^(RBP|CPC)-GIFT-[0-9]{8}-[0-9]{2,3}$`
  3. `PUT /fba/outbound/2020-07-01/fulfillmentOrders/{number}/cancel`, only for a number of that shape
- So Flowmerce cannot create or cancel a customer's MCF order, even by mistake.
- Amazon's keys stay on the Droplet. The local app has none, so it cannot send. The keys already read MCF orders; whether
  their Amazon role also allows creating them is **not confirmed**. The owner's first quote and first order show it.
- One shared pace per store, and a 12 s limit for a person at the form, as in the earlier plan.
- Fields sent: marketplace, order number (also as the number printed for the creator), date, note, speed, address, and the
  seller SKUs with quantities. Name, address lines and other fields are checked against Amazon's limits first; a field that
  is too long is refused by name, never cut short.

### 4.2 Never sending the same order twice

1. Every order has one number, made before sending and unique in the database. Amazon refuses a second order with the same
   number.
2. The server first **claims** the order (one database step that stores Checking with Amazon and the time), so two clicks or
   two people give one send, and a crash after this point leaves an order the 5-minute job can find and settle.
3. It asks Amazon for stock and the quote again. Too little stock stops the send. A fee higher than the one the person saw
   also stops it and shows the new fee. A stop here
   puts the order back to Not sent with our reason, and it can be edited, since nothing went to Amazon.
4. It saves the costs, then sends once, with no automatic repeat.
5. If the answer is lost, the state is **Checking with Amazon**. Flowmerce looks the number up now and then every 5 minutes
   with the existing MCF job. Found: With Amazon. Still not found after 30 minutes: **Not sent**, and a person may press Send
   again. That uses the **same number**, so even a very late first order cannot become a second parcel.
6. After an unclear send, only the **identical** order can be sent again; its items, address, note and speed are locked. To
   change anything, Amazon must first confirm that number is **cancelled**; only then can a new order be made. "Not found" is
   not enough, because the first order may still arrive late: then the same order is sent again under its own number, and
   cancelled if it is not wanted. An order Amazon clearly refused can be corrected and sent again.
7. If Amazon says the number already exists, Flowmerce looks it up, compares the items, and treats it as placed. If the items
   differ, the state is Problem and a person looks at it in Seller Central.

These numbers (`RBP-GIFT-…`) differ from the operations app's (`SHOP-…`). Amazon therefore cannot notice the same gift being
sent from both apps, so creator gifts should be sent from Flowmerce only once this is live.

### 4.3 Tracking

- The existing MCF job reads both stores' MCF orders every 5 minutes, so gift parcels arrive by themselves. No new job.
- Gift numbers do not match the pattern that links MCF orders to Shopify orders (checked in the sync's migrations 21 and
  22), so a gift cannot attach itself to a customer order. A test keeps it that way.
- A view, `flowmerce.ig_gift_parcel`, joins gift orders to their MCF parcels. Instagram and the Gift items filter both read
  it, so they cannot disagree. Shipping reads it only when the filter is opened or a search is made.
- Shipped, Delivered and Problem are worked out from Amazon's figures when read. The states before that are stored:
  Checking with Amazon (from the claim onward, with its time), Not sent, With Amazon and Cancelled.
- **Kept out of customer Shipping in one place:** gift numbers are dropped where Shipping loads Amazon's parcels
  (`amazon_mcf.load`), before any linking or counting. Without this, the data-source line on Shipping's Overview would count
  them.

### 4.4 The address link

- One public page, `/gift-address`, and two public calls: check a link, save an address. Each is opened by exact path in the
  sign-in gate, like the two existing hooks. Everything else stays behind sign-in.
- The secret (32 random bytes) sits after the `#` in the link, which browsers do not send to servers, so it is not in web
  logs. The page sends it in the request body. Only its fingerprint (SHA-256) is stored.
- Every bad link (wrong, used, expired, replaced) gets the same answer. Tries are limited per network address, and a request
  over 4 KB is refused.
- The page is bare: no menu, no sign-in call, no Flowmerce data, nothing loaded from other companies (today the shared layout
  loads Google Fonts), its own title with the brand's name, and "do not index".
- The address is stored encrypted with a key kept only in the Droplet's `.env` (`GIFT_ADDRESS_KEY`). It is shown only to Full
  access, in the gift form and the last check. It is never in history, the audit log, the server log or an error message.
- It is deleted when Amazon is confirmed to have the order, when a new link replaces it, or after 30 days. The clean-up is
  its own small daily step on the server. It does not depend on Amazon's keys, the MCF job or any gift switch, and an address
  past 30 days is refused when read even if the clean-up has not run. Its load is one small delete a day, with nothing kept
  in memory; the measured figure goes in the completion report.
- From Send until Amazon confirms, the address **and the packing-slip note** are held encrypted with the order, whether typed
  or from a link, so an unclear send can be repeated exactly. Both are deleted on confirmation. This changes the current rule
  that Flowmerce never stores an address or a note; the notes in the SQL files and the module are updated to say so.
- **Forget** a creator deletes their links and any address or note first. It is refused while one of their gifts is Checking
  with Amazon. A link also stops working when the round ends or the creator is marked Do not work with.
- Encryption uses the free Python package `cryptography`. It is already installed with the app (Google's sign-in package needs
  it), but it would now be named in `pyproject.toml`; approving this plan approves that.

### 4.5 Database (each file run only with the owner's yes)

`new-database-sql/instagram_gift_go_live.sql`, with a rollback file:

- `ig_gift_order`: allows `mode = live` and the new stored states, and adds optional columns for the fee, arrival dates, quote
  time, sent by, sent time, Amazon's reason, stock check time, and whether Flowmerce filled the round's Gift sent date. Each
  item line gains its Amazon price, currency, and whether the price was typed. Existing test orders are untouched.
- `ig_gift_address`: one row per link: round, fingerprint, expiry, used time, encrypted address, deleted time.
- `ig_gift_held`: one row per order being sent: the encrypted address and note, deleted on confirmation.
- `ig_collab` gains one optional column: whether the typed gift cost is the same gift as the order (2.5).
- `ig_gift_link` (the tagged link of each gift) and `ig_gift_link_sales` (one row per link and report period: clicks,
  purchases, units, sales). `ig_setting` allows one more key, for L3's percentages.
- `ig_gift_parcel`: the read-only tracking view.
- Row security on; only the server's key may read or write.

It replaces the earlier plan's `instagram_gift_amazon.sql`, which was never written.

### 4.6 Money

- Whole cents, rounded once. The product value is the price Amazon returned to the server, never one the browser sent, unless
  the person typed it; a typed price is marked.
- Attribution reports: the same period uploaded again replaces the old figures; a period that partly overlaps one already
  saved is refused with both dates, so no sale is counted twice. The file is read as data only, with a size limit. Its columns
  come from the earlier creator app; one real report from the owner is still needed to confirm them.
- Costs in a currency other than the quote's are not added; the order says so.
- Money follows the existing Instagram rule: owners, admins and Full access see it. Others get the answer without it. The
  existing filter empties only net sales, so it is extended to every new fee, cost, worth and result field.

### 4.7 Switches

| Switch | Turns on | Default |
|---|---|---|
| `INSTAGRAM_GIFT_ORDERS` (exists) | The page | off on the Droplet |
| `INSTAGRAM_GIFT_AMAZON` | Stock now and quotes | off |
| `INSTAGRAM_GIFT_SEND` | Real orders and cancelling; needs the one above and the store's Amazon keys | off |
| `INSTAGRAM_GIFT_ADDRESS_LINK` | The creator's page; needs `GIFT_ADDRESS_KEY` | off |
| `INSTAGRAM_GIFT_RESULTS` (added with part 4) | Totals, Amazon links, the report, results by creator; needs `INSTAGRAM_GIFT_AMAZON` | off |

With `INSTAGRAM_GIFT_SEND` off, the page is the test page. With it on, the page says so plainly, and the button reads "Send
gift to Amazon". Turning it off stops new sends; orders already with Amazon keep their tracking and can still be cancelled.

### 4.8 Page speed

Gift orders still opens with one request, which carries the totals. The form adds the sizes, then Amazon's stock. The Gift
items filter is one request. Timings before and after go in the completion report.

## 5. Errors

- **Fails loudly to the person:** any send or cancel that did not go through, with the order number and what to do next; too
  little stock; a higher fee; no quote; an address Amazon refuses.
- **Falls back quietly, and logs why:** Amazon's stock when choosing sizes (the stored figure and its time are shown); the
  round's history line; tracking that is late (the last known state and its time are shown).
- **Loud, but never undoes a sent gift:** if Amazon accepted the order and a later save fails, the page says the gift is with
  Amazon and must not be sent again. The 5-minute job repairs the record.
- **Log only:** order number, store, Amazon's status code. Amazon's reason can repeat an address, so its text is shown to the
  sender but not logged. What is stored is Amazon's error code and our own wording.

## 6. The parts, in order

| Part | What | Depends on |
|---|---|---|
| 1 | Stock now, speed meter, send, cancel, states, Amazon price and fee saved with the order | L1, L4 |
| 2 | The creator's address link | L2 |
| 3 | Shipping's Gift items filter and search | Part 1 |
| 4 | Gift totals, tagged links, report upload, results | Part 1, L3, L5 and one real Attribution report |

Each part is built, tested, reviewed and committed to `next` separately. They are released together, on the owner's word,
because the release of `next` is on hold and there is at most one deployment a day. An ADR records Flowmerce's first writes
to Amazon and its first public page.

## 7. The first real order (placed by the owner)

1. Run the SQL (owner's yes), release, and turn the switches on.
2. The owner opens a gift round with prints chosen, and opens its address link on a phone to fill in an address they know.
3. The owner presses **Compare speeds**. This is the first check that the keys may ask for quotes. If Amazon refuses, stop: the
   Amazon role needs changing in Seller Central, and nothing has been sent.
4. The owner sends one low-cost item. Claude only reads the result in the app.
5. Check together: the order in Seller Central under the same number, the fee, the round's Gift sent date, the address deleted,
   Shipping's Gift items filter, and later the tracking and delivery.
6. If wanted, the owner tests Cancel on a second order straight after placing it.
7. Then the team starts.

## 8. Tests

A fake Amazon throughout; no test reaches the network.

- **Amazon guard:** every other write is refused before sending, including a create or cancel with a customer's number.
- **Sending once:** two clicks, two people, a lost answer that did or did not go through, "already exists", a late first order,
  a crash after the claim and one after sending, an identical retry allowed, a changed one refused, "already exists" with
  other items, and a change asked for while Amazon says "not found" and the first order then lands late.
- **Before sending:** stock short by one, stock 0, a higher fee, no quote, switch off, no keys, View access.
- **Cancel:** Received, Planning, Processing, already cancelled; the Gift sent date kept when a person changed it, and moved to
  the other gift's date when the round has two.
- **Link:** wrong, used, expired at the exact moment, replaced, two people at once, too many tries, a very long request;
  sign-in still required for every neighbouring address.
- **Address:** absent from logs, history, the audit line and errors, including when Amazon repeats it; deleted on
  confirmation, on Forget and at 30 days with Amazon's job off; unreadable with a wrong key. The same for the note.
- **Creator's page:** no sign-in call, no request to another company, nothing about Flowmerce in it.
- **Shipping:** a gift never changes a customer order, a count (the data-source line included) or an analytics figure; two
  parcels with one delivered.
- **Link sales:** the same report twice, overlapping periods, an unknown name, no purchases, a refund making sales negative.
- **Money:** no price from Amazon, a typed price, two currencies, half cents, a cancelled gift, one Amazon could not fill, a lost gift, a typed cost
  that is and is not the same gift, a creator without a code in the total, month end in New York and Phoenix; View users get
  no money field at all.
- **Broken copies** of each rule must fail a test. Browser checks at desktop and 390 px, including the creator's page.

## 9. Costs and risks

- Amazon charges its MCF fee per parcel, shown before every send. No new monthly cost; `cryptography` is free.
- **No approval and no limit** means a mistake costs a real parcel. What protects against it: the last check, Full access only,
  up to 5 sizes and 3 of each in one gift (the existing rule), the warning for a second gift, and cancelling.
- **The first public page** is a new way in from outside, which is why it can only check a link and save an address.
- **Amazon's stock is shared with customers.** A gift takes a unit that could have been sold.

## 10. Not included

Creators choosing their own products, addresses outside the United States, sending automatically, Amazon's final charge from
its finance reports, reading Attribution by API (Flowmerce has no Amazon Ads keys), messages to creators, and any change to the operations app.

## 11. Files

- **New:** `instagram/gift_amazon.py`, `gift_send.py`, `gift_address.py`, `gift_cleanup.py` (the daily step), `gift_money.py`; `frontend/src/app/gift-address/`; the
  SQL file and its rollback; the ADR; tests for each.
- **Changed:** `sync/amazon_sp.py`, `sync/amazon.py` (unclear orders); `instagram/api.py`, `config.py`, `gifts.py`,
  `gift_data.py`, `gift_service.py`, `collab_service.py`, `creator_service.py` (Forget), `sales.py` (hiding money); Shipping's
  `amazon_mcf.py`, shipments route, search and filter list; `middleware.js`, `components/Providers.jsx`, `app/layout.jsx`;
  `seo/api.py` (switches); `instagramGifts.jsx`, `instagramCollabs.jsx`, `globals.css`; demo handlers; `.env.example`,
  `pyproject.toml`; CHANGELOG, FILE_REGISTRY, roadmap, setup.

## 12. Way back

Turn `INSTAGRAM_GIFT_SEND` off and restart: no new gift can be sent, and orders with Amazon keep their tracking. Turn the link
switch off: the public page answers as if it did not exist, and stored addresses are still cleaned up. The rollback SQL
removes the new tables, view and columns, after a
backup and a count; it refuses to run while live gift orders exist, so the record of real gifts is not lost.
