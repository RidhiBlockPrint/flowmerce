# Instagram: one Content page and lists of 15

Owner, 21 Dec 2026: "i want all the pipeline of the content making which includes ideas, scripting, shoot & edit,
verification in one tab named Content", and "all the lists we have in our whole instagram module are too long to scroll
so break them into 10 or 15 items list". Approved as recommended the same day ("Start step 1"). This is step 1 of three
(step 2: Send a gift, test only; step 3: the Instagram Overview); each has its own plan.

## What changes for the team

1. **One sidebar item, Content**, in place of Ideas, Scripting, Shoot & edit and Verification. It opens a board with
   four columns, in the order the work goes: **Ideas · Script · Shoot & edit · Verification**. No tab strip (sidebar
   rule). Each column has its count, its own Previous / Next, and the same buttons as today: New idea, Put in calendar,
   Edit, Copy and Open / Archived on Ideas; Done and Skip on the steps. A card opens its post on top, as now.
2. **Links keep working.** Today, the Calendar, a post's step links and old bookmarks (`?tab=scripting`) open Content
   with that column brought into view and the post open on top; the address is rewritten in place, so Back is not
   doubled.
3. **Lists of 15.** Every list in the Instagram module that can grow past 15 shows 15 rows a page with Previous / Next
   (the owner's 15-row rule of 2 Dec 2026, already used on Creative). Lists the server pages (ideas, work steps,
   creators, rounds) now ask for 15 a page instead of 50, so each page also loads less.
4. **On a phone** the columns stack, Ideas first; at middle widths they sit two by two.

## How it is built

- **Switch:** `INSTAGRAM_CONTENT_PAGE` (off by default; on locally first; only while `INSTAGRAM_CALENDAR` is on).
  Off, the four pages are back exactly as before. It stores nothing, so switching off is the way back. The 15-row lists
  do not need the switch: they change only how many rows a page shows.
- **One request on open:** `GET /api/instagram/content` reads the shared settings (lists, people, today) once and the
  four first pages side by side, and answers each column shaped like its own address (`/instagram/ideas`,
  `/instagram/work/<kind>`), so the page files each part under that address (`useApi` parts). Paging a column asks
  only that column's own address.
- **Sidebar:** a menu item may name the switch that retires it (`retiredBy`); the four old items name
  `instagramContent`, so they leave the sidebar when Content arrives, with no second list of items.
- **Rows:** each column is the same card as its old page (`IdeaBank`, `WorkList`), so Done / Skip, New idea, Put in
  calendar, Edit and Copy are one piece of code on both, and the two never differ.

## Errors

Same as the pages it replaces: a failed read shows the shared error box with Retry (the Instagram tables missing goes
to Updates with the file to run); Done / Skip fail loudly with the post's title; a save from an older copy says who
changed it first. Nothing new is stored.

## Not in this step

No new fields, no new stored data, no change to how steps are worked out. The Today, Calendar, Sales, Creators and
Collaborations pages keep their places; only their long lists get pages of 15.

## As built (21 Dec 2026, local `next`, not released)

- **Server:** `GET /api/instagram/content` (`service.content_page`): the frame once, then the Ideas page and the three
  work lists side by side (`side_by_side.together`). `PAGE_SIZE = 15` in `service.py`, shared by `creator_frame.py`;
  every paged answer now says its `page_size`. Switch reader `config.content_page_on()`, in `pagesOff` as
  `instagramContent`.
- **Screen:** `components/instagramContent.jsx` (`ContentPage`); `lib/instagram.js` (`CONTENT_COLUMNS`, `IG_ROWS`,
  `pageFor`, `lastPage`); `routes.mjs` (Content item, `retiredBy`); `views/Instagram.jsx` rewrites an old address in
  place. `PageFoot` (Previous / Next, "Page 2 of 4") under every server-paged list; the shared `Paged` (15) on Today's
  groups and creator reminders, the Calendar list view, the Collaborations creator table, a creator's rounds and
  history, and a post's history.
- **Widths, measured:** four columns of 336 px on a 1,920 px screen; two by two on a 1,440 px laptop (four would be
  about 265 px each, too narrow for an idea row and its three buttons); one column on a phone (375 px, nothing wider
  than the screen). Columns share a height; a shorter one's card grows (no-empty-space rule).
- **Left as they were:** the Feed (a picture grid of one month) and the Calendar's day cards (already folded per day);
  Today's Late keeps its fold of 5 before paging; the handle picker and Lists editor are short.
- **Speed (local app, this computer to the ERP database):** the board opens with one request of its own, about 0.9 s,
  the same as one old work page alone (0.9 s each), because the four lists are read side by side. The time is the
  shared frame read, not this change; Today is slower still (2.4 s) and is worth its own look.
- **Way back:** `INSTAGRAM_CONTENT_PAGE=off` and restart: the four pages and their sidebar items return. The 15-row
  pages have no switch; reverting the commit brings back 50 a page.
