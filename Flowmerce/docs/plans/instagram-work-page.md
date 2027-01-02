# Instagram: Edit and Remove, the Work page, props with India stock

Owner, 29 Dec 2026: "i want to add a button if we want to remove or edit a idea", "i want a work tab in the module which will
tell the social media team that what they are going to do today like they may have work for editing a reel, thinking and
reviewing a idea, props selection for a shoot", "the prop selection thing we can have data from the erp database that which
items in inventory are there for photoshoot".

The owner's answers the same day: Remove **hides, and can be brought back**; Today **becomes** Work (no second page beside
it); props use the **India stock** we already hold, with its date. Then: "Build all three", switched off.

Everything here waits for **`INSTAGRAM_WORK_PAGE`** (off everywhere; it needs `INSTAGRAM_CALENDAR`). Off, the screens are as
before. It costs nothing to run and sends nothing anywhere.

## What the team sees with the switch on

1. **Edit and Remove on every post and idea.** On the rows of Work, Content and the calendar's list, and on a calendar card
   when the pointer is on it (or it has the keyboard). Edit opens a small form (title, date, time, format, purpose); every
   other word is in the post itself. Remove asks once, then hides the post or idea. It is the same as Archive.
   **Calendar > Removed** lists the hidden posts, newest first, with Bring back. Hidden ideas stay under Archived.
   The week's ideas Flowmerce wrote keep their own Approve, Change and Pass.
2. **Work, in place of Today.** Same address and same rows; each says the task in plain words ("Write the slides", "Edit the
   reel", "Check it before it goes out"). Buttons on top show one kind of work at a time, with how many there are.
3. **Collect the props.** A task of its own, on the working day before each shoot (today, when that day is past). It opens to
   the post's own props and its products, each with the India stock count and the date of that count. It has no Done
   button, because nothing stores one: on the shoot day it gives way to the shoot, which shows the same list.
   Shoot days has the same list for a day behind "Props and stock", read only when pressed.

## The stock figure

- `planning.india_stock` is **one copy from the ERP, made 14 Nov 2026**, and not updated since. Its date is always shown.
- It has no mark for photoshoot items and does not say whether an item is in the studio.
- One figure a product: its sizes added up. When only some sizes are in the copy it says so ("14 in India for 3 of 4
  sizes"); with none it says "not found", never 0.
- The list holds the team's products and, while the post's shot plan counts, those the plan adds.
- Flowmerce's server account cannot read that table, so it needs one read-only view, `flowmerce.ig_prop_stock`
  (`new-database-sql/instagram_prop_stock.sql`). **The owner's yes comes before it is run.** Until then the list says
  "India stock is not connected yet" and the rest works.

## Rules

- Loud: a save, a removal or a Bring back that fails, named with the post or idea; an older copy is refused.
- Loud too: a post that cannot be read. Quiet, logged: stock that cannot be read. The props are listed without it.
- Requests: Work still opens with one. Edit, Removed and a day's stock are read when pressed.

## Way back

Take `INSTAGRAM_WORK_PAGE` out and restart: Today is back and the buttons leave. Bring back any
post you still want **before** that: the Removed list leaves with the switch, and a hidden post then opens only from its
own direct link. Removed ideas stay under Archived either way. `instagram_prop_stock_rollback.sql` drops the view; it holds no data.
