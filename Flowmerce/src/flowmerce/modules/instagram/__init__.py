"""Instagram: the content calendar, its six work steps, the idea bank and the team's own lists
(owner, 17 Dec 2026; plan: docs/plans/instagram-calendar.md, approved "as recommended").

Every post goes Idea → Script → Shoot → Editing → Verification → Post. Each step has an owner from
Settings → Team and a due date counted back from the post date; the team may skip any step. The
calendar and the Today list remind, they never block. Organic content first: AI-made media is at
most 5-10% of a brand's posts in a month, and each AI post must carry Instagram's AI label.

Part 1 calls nothing outside Flowmerce's own database: no Meta, no Shopify writes, no AI. Amazon MCF
gifting is left out (owner, 17 Dec 2026). Behind INSTAGRAM_CALENDAR (off by default).

Errors:
- loudly to the person: a save that cannot be stored (InputError or a database error naming the post
  or idea and what to do), and a save made from an older copy ("changed by someone else, reload");
- quietly, logged: the team's lists and lead times fall back to the starting values while their
  table is missing; the Team list is empty when the sign-in table does not answer; an unreadable
  confirmed-claims list counts as "nothing confirmed", so the brand-rule check warns more, never
  less.
"""
