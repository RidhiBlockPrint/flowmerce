# ADR 0015: Flowmerce places gift orders at Amazon

- Status: approved
- Date: 2026-12-22

## Decision
Flowmerce, which only read from Amazon until now, may make three writes at Amazon's Selling Partner API, for Instagram
gift orders only: ask for a fee quote, create a gift order, cancel a gift order. `sync/amazon_sp.check_write` refuses
every other write before anything is sent, and allows a create or cancel only for a number that reads
`RBP-GIFT-YYYYMMDD-NN` or `CPC-GIFT-YYYYMMDD-NN`. A creator's address is held encrypted (`cryptography`, Fernet) only
until Amazon has the order, 30 days at most.

## Rationale
The owner wants gifts sent from Flowmerce without a manager's approval and without a Shopify order, tracked where the
creator work is done (`docs/plans/instagram-gift-go-live.md`, approved 22 Dec 2026, L1, L2 and L4).

## Alternatives considered
- A Shopify order that Amazon fulfils: writes to Shopify, which stays read-only, and mixes gifts into sales.
- The live operations app's Amazon page: another system, with no link to the creator's round.
- Not holding the address: a lost answer from Amazon could then only be settled by a new order, which risks two parcels.

## Advantages
One place for the gift, its cost and its tracking. The guard sits in the one file that talks to Amazon, so new code
cannot reach a customer's order by mistake.

## Disadvantages
Flowmerce can now spend money (Amazon's fee) and stock. An encryption key has to be kept on the server.

## Consequences and dependencies
Two switches, off by default (`INSTAGRAM_GIFT_AMAZON`, `INSTAGRAM_GIFT_SEND`), `GIFT_ADDRESS_KEY`, the SQL file
`instagram_gift_go_live.sql`, and a seller-app role at Amazon that allows outbound orders (not confirmed yet). A create is
sent once and never repeated by itself; `gift_send.py` describes how an unanswered one is settled.
