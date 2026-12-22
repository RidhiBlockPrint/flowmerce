# ADR 0016: One page works without signing in, the creator's address link

- Status: approved
- Date: 2026-12-22

## Decision
Flowmerce, which until now showed nothing to anyone outside the team, gets one page that works without signing in:
`/gift-address`, with two calls, `POST /api/gift-address/check` and `POST /api/gift-address`. Each is opened by its exact
address in the sign-in gate (`frontend/src/middleware.js`, `lib/giftAddress.mjs`) and in the API (`INTERNAL_PATHS` in
`seo/app.py`), and only while `INSTAGRAM_GIFT_ADDRESS_LINK` is on. The gate passes the calls on itself with the internal
secret, as it does for sign-in, so nothing outside can reach the API directly.

A link is 32 random bytes after the `#`, so it is never part of a page request or a server log. Only its SHA-256 is stored.
It works once, for 14 days, while the round can get a gift. Every link that does not work gets the same answer.

## Rationale
The owner wants creators to fill in their own address (L2, `docs/plans/instagram-gift-go-live.md`): no retyping from
messages, and no addresses left in chats.

## Alternatives considered
- Typing the address from a message, as before: mistakes, and the address stays in Instagram messages.
- A form at another company (Google Forms and the like): creators' addresses at a third party, and no automatic deletion.
- A normal React page inside the app: it would load the app's code and Google Fonts for a visitor from outside. The page is
  one small document of its own instead, with a security policy that allows only its own script and style.

## Advantages
The address goes from the creator to the gift form without passing through anyone's messages, and is deleted by itself.

## Disadvantages
Flowmerce now has a door for the public. A person who gets hold of an unused link can type an address into it, so the team
checks the filled-in address before sending; they cannot see anything with it.

## Consequences and dependencies
`INSTAGRAM_GIFT_ADDRESS_LINK` (off), `GIFT_ADDRESS_KEY`, table `ig_gift_address` (`instagram_gift_address.sql`). The daily
deletion runs without the switch and without Amazon. Any further public page needs a decision of its own.
