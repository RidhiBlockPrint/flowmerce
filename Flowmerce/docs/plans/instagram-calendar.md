# Instagram module, part 1: content calendar, Today, Ideas and Scripting: plan

**Status (17 Dec 2026):** approved by the owner as recommended ("Approve as recommended", all 10 recommended
decisions), reviewer PASS on the plan. Built 17 Dec 2026 behind `INSTAGRAM_CALENDAR` (off), unit-tested and checked in
the demo at 1440 and 390 px. `new-database-sql/instagram_calendar.sql` and `access_instagram_section.sql` were
run on the ERP database on 17 Dec 2026 (the switch is still off). Not checked on live data. The reviewer's first read sent it back (17 Dec): footage
links, warnings on the Today and Verification rows, the pillar and step filters, Copy, "Move to" while at risk and a
version on Lists saves were added, and Today now reads late work apart so old steps never hide today's.

Written 17 Dec 2026 for the owner. The owner's requests of 17 Dec 2026 for the new **Instagram** module:

- Organic content only; AI-made media none, or at most 5-10% of posts if needed.
- Every post goes **Idea → Script → Shoot → Editing → Verification → Post**, each step on a timeline.
- The team **may skip** steps. The calendar **reminds** (on the date and in a Today list); it never blocks.
- Clicking a step on the calendar (for example "Script day" of a Reel that posts later) **opens that work** in its
  section (Scripting, Ideas, ...).
- The calendar and ideas are **fully editable by the Instagram team**: they can write, change or archive any idea or
  post themselves.
- Every post has a **purpose**: educational, informational, product, conversion, etc.
- Barter-only creator work and Amazon MCF gifting are **not part of this plan** (owner: leave MCF out for now).

Background research: `reports/Instagram module playbook.md` (project folder, not in Git).

## 1. What is already there (read before planning)

| Wanted | Already in Flowmerce | Gap |
|---|---|---|
| A content calendar | SEO & Blog has a **blog** calendar (`/calendar`); Creative has briefs and "Made by" | Nothing for Instagram posts |
| Tasks with a person and a due date | CRO **Team tasks** (`flowmerce.team_task`, `cro/tasks.py`, `cro/task_data.py`, `croTasks.jsx`): status, person, due date, history | Tied to CRO Action plan cards; one task per card, not six dated steps per post. Reused as the pattern, not as the table |
| A list of people | Settings → Team (`flowmerce.auth`), read through the shared helper `seo/accounts_store.py` (as Creative "Made by" does, `creative/makers.py:43`) | Nothing |
| Hidden / View / Full per section | `seo/section_access.py` (`SECTIONS`, `ADDRESS_SECTIONS`, `team_sections()`, `refusal()`); SQL `flowmerce.access_sections()` | A new section `instagram` |
| Switch a page off | `pages_off()` (`seo/api.py:246`) → `pagesOff` → `switch:` on a sidebar item (`routes.mjs`) | A new switch |
| Brand-rule wording checks | `ads/claims_guard.py` (the one list of claims and order-by / delivery-promise wording; CRO Homepage ideas and Creative already use it) and the brand's confirmed claims from Ads > Rules (`ads/service.py confirmed_claims`, read by Creative at `creative/versions.py:159`) | Not wired to Instagram text |
| Product picker | `GET /api/brands/{bid}/products` (`seo/api.py:340`, used by `ArticleEditor.jsx:278`) | Nothing |
| Month grid and dates | `components/calendar.jsx` (MonthNav, `monthDays`, `mondayOf`), `overlays.jsx` (Drawer, Dialog, toast), `notices.jsx` (`Notice`) | Nothing |
| Store time zones | `flowmerce.store.timezone`; `cro/tasks.py:142 business_day(now, tz)` | Nothing |

**So this is a new module built from existing parts**: the Team-tasks pattern (rows, history, one-step saves), the Team
list, section access, the claims guard, the product picker and the shared calendar components.

## 2. How it works for the team

A new **Instagram** entry in the sidebar (owner rule: sidebar only, no in-page tabs), behind the switch
`INSTAGRAM_CALENDAR`. Brand comes from the top-bar switch (owner rule: one brand switch); on All, both brands show with
a brand tag.

| Sidebar item | What the person does there | Step it serves |
|---|---|---|
| **Today** | Sees *their* steps due today, anything late, and the next 7 days, grouped by post. Each line: step, post title, brand, format, purpose, post date. Click = go to the work | All |
| **Calendar** | A month grid and a list. Shows post days and, with "All work" on, every step on its own day ("Script: Reel 'This quilt arrived flat', posts 24 Dec"). Filters: purpose, format, pillar, step, person, late. A post moves by changing its date | All |
| **Ideas** | The idea bank: write, edit, copy, archive ideas; "Put in calendar" makes a post with its six steps | Idea |
| **Scripting** | Posts whose Script step is open, soonest first. Opens the post on its script: hook, shot list, on-screen text, voiceover, caption draft | Script |
| **Shoot & edit** | Posts whose Shoot or Editing step is open: shot list to film, links to raw footage and the edit | Shoot, Editing |
| **Verification** | Posts waiting for checks, with the brand-rule warnings; "Send back" to Script or Editing with a note | Verification |
| **Lists** (under Advanced) | The team's own lists: purposes, pillars, formats; lead times per format; days off | — |

### 2.1 A post and its steps

- Making a post (from an idea, or from scratch on the calendar) asks for: brand, title, format, **purpose**, post date
  and time. Everything else can be filled in later.
- Each post gets the six steps. Each step has an **owner** (from Settings → Team), a **due date**, and a state:
  **To do / Done / Skipped**. Steps can be done in any order and any step can be skipped: nothing is blocked.
- **The post date** is the post's day in the **store's own time zone** (Ridhi New York, Cotton Print Club Phoenix): a
  post at 8 p.m. New York on 24 Dec sits on 24 Dec, even though it is already 25 Dec in India. The post shows both
  times ("8:00 pm New York · 6:30 am 25 Dec India").
- **Work-step due dates set themselves**, counted back from the post date with the team's lead times for that format
  (starting values below; the team changes them in Lists). A work step that lands on a day off moves to the working day
  before. **The Post step always stays on the post date**, day off or not. A step's date can also be set by hand; it
  then stays put when the post moves.
- **"Today" and "late" use India time** (decision 3), because the team works there.
- **Moving the post date** recalculates only steps that are To do and not set by hand.
- **Late / at risk:** a To-do step past its date is red; due today or tomorrow is amber. If a late step leaves fewer
  days than its lead time before the post, the post shows "at risk" with an offer to move the post date.
- **Send back:** in Verification, "Send back to Script / Editing" re-opens that step and the later work steps that were
  Done, with a note. Re-opened steps are due tomorrow (India time) at the earliest, or keep their own date if it is
  still ahead. Steps the team had **Skipped stay skipped**.
- **Purpose** shows as a coloured tag on every post, on the calendar, in Today and in every list; the calendar can filter
  by it, and the month view shows a small "mix" line (for example Educational 5 · Product 4 · Conversion 2).

Starting lead times (days before the post date; team-editable per format):

| Format | Idea | Script | Shoot | Editing | Verification | Post |
|---|---|---|---|---|---|---|
| Reel | 14 | 10 | 7 | 4 | 2 | 0 |
| Carousel | 10 | 7 | 5 | 3 | 2 | 0 |
| Single image | 7 | 5 | 4 | 2 | 1 | 0 |
| Story | 3 | 2 | 2 | 1 | 1 | 0 |

Starting **purposes** (team-editable, owner's examples first): Educational, Informational, Product, Conversion,
Inspirational, Community. Starting **pillars**: Craft and process, Styling, Product and offer, Education and care,
Customers and creators.

### 2.2 One click to the work

Every step on the calendar and in Today is a link to the place where that work is done, opened on that post:

| Step | Opens |
|---|---|
| Idea | Ideas, on the post's idea (or a new idea linked to the post) |
| Script | Scripting, with the post's script open |
| Shoot / Editing | Shoot & edit, with the post's shot list and footage links open |
| Verification | Verification, with the post's checks open |
| Post | The post itself, with "Mark posted" and a field for the Instagram link |

The address carries the post (`/instagram?tab=scripting&post=<id>`), so the link can be shared, and the browser's Back
button returns to the calendar or Today where the person was.

### 2.3 Team-editable

- Anyone with **Full** access to the Instagram section can add, change, copy, move or archive any post or idea, and
  change the Lists and lead times. **View** people see everything and change nothing (enforced on the server by the
  existing section check, not only by hiding buttons).
- Only the title is required on an idea; on a post: brand, title, format, purpose and post date.
- Nothing is deleted: posts and ideas are **archived** and can be brought back.
- Every change writes a history line (who, when, what, and an optional note, which is where "Send back" notes go),
  shown on the post and idea.
- Two people saving the same post at once: the second save is refused with "Changed by <name> a moment ago; reload to
  see it" (check-and-write in one step). Step changes count as changes to their post, so two people changing the same
  step's owner or date are caught the same way.

### 2.4 Brand rules as warnings (never blocking)

Shown on the post, in Verification and as a line in Today, until someone fixes the text or ticks "Read":

- Unconfirmed claims and order-by / delivery-promise wording in **any words the post uses**: hook, script, voiceover,
  on-screen text, caption. Checked with the shared `ads/claims_guard.py` against the brand's confirmed claims from
  Ads > Rules, read the same way Creative reads them. While Ads' claims guard is switched off, or the list cannot be
  read (Ads logs it), no claim counts as confirmed: stricter, as in Creative, so the check never shows "all clear"
  by mistake.
- More than 5 hashtags (Instagram's cap; see the playbook).
- A post marked **AI-made media** without "AI label on" ticked, or with no catalogue product picked (owner rule: AI
  pictures show only real products).
- **AI share** for the brand's month: amber above 5% of posts, red above 10%.

## 3. Decisions for the owner

| # | Question | Recommended | Other choice |
|---|---|---|---|
| 1 | Starting purposes | Educational, Informational, Product, Conversion, Inspirational, Community (team can add more) | Only the four you named |
| 2 | Keep **pillar** (the topic: craft, styling...) as well as **purpose** (the goal: educate, sell...)? | Keep both; pillar optional | Purpose only |
| 3 | Time zones | Post date in the **store's** time zone; "today" and "late" in **India** time | Everything in the store's time zone (rule of 7 Dec) |
| 4 | Days off for work steps | Sunday only, editable in Lists | Count every day |
| 5 | Lists shared by both brands or separate | Shared (one team) | Separate per brand |
| 6 | Who may change Lists and lead times | Anyone with Full on Instagram | Owner and admins only |
| 7 | Stories in the calendar from the start | Yes, with the short lead times above | Feed posts only |
| 8 | Seed the idea bank with the playbook's 22 Reel and carousel ideas (12 Reels, 10 carousels; "24" in the first draft was a miscount, corrected 17 Dec 2026) | Yes, marked "from playbook", all editable | Start empty |
| 9 | Ideas per brand | An idea can be for one brand or both | Always one brand |
| 10 | Customer quotes and reviews: the claims guard treats them as claims. Community posts quote customers | Warn, worded "Customer quote: make sure it is real and you have their permission"; one "Read" tick clears it | No warning on Community posts |

Left out of part 1 on purpose (not asked for; can come later): campaign, tag and location lists; a week view;
drag-to-move; a separate comments thread (notes live in the history).

## 4. Files

New (backend, `Flowmerce/src/flowmerce/modules/instagram/`):

| File | One job |
|---|---|
| `__init__.py` | Module docstring: what it is and its error strategy |
| `config.py` | Switch `INSTAGRAM_CALENDAR`, the team time zone, the shared database client (same pattern as `cro/config.py`) |
| `workflow.py` | Pure rules, no database: the six steps, lead times, due dates counted back (days off; Post step fixed), send back, late / at risk, Today grouping, AI share, starting lists |
| `checks.py` | Brand-rule warnings for one post, calling `ads/claims_guard.py` and the Ads confirmed-claims reader |
| `data.py` | Reads and writes the `ig_*` tables; history lines; check-and-write saves; the Team list through `seo/accounts_store.py` |
| `service.py` | Page answers (Today, Calendar month, Ideas, step lists, one post, Lists) and saves, with input checks |
| `api.py` | Routes under `/api/instagram/...`, each with the permission check and an audit line |

Changed (backend and settings):

| File | Change |
|---|---|
| `modules/seo/app.py` | `_include_instagram()` before the catch-all route |
| `modules/seo/api.py` | `pages_off()`: one row for `INSTAGRAM_CALENDAR` |
| `modules/seo/section_access.py` | New section `instagram` in `SECTIONS`, `SECTION_LABELS`, `ADDRESS_SECTIONS`; `team_sections()` hides it while the switch is off (like My creatives), so Settings → Team never saves a level the database does not know yet |
| `.env.example` | `INSTAGRAM_CALENDAR=` (off), next to `CRO_TEAM_TASKS` |

New (frontend, `Flowmerce/frontend/`):

| File | One job |
|---|---|
| `src/app/instagram/page.jsx` | Route (one line) |
| `src/views/Instagram.jsx` | Picks the page from `?tab=` |
| `src/components/instagramToday.jsx` | Today list |
| `src/components/instagramCalendar.jsx` | Month grid and list, "All work" switch, filters |
| `src/components/instagramIdeas.jsx` | Idea bank |
| `src/components/instagramPost.jsx` | The post drawer: fields, script, steps, warnings, history (used by Scripting, Shoot & edit, Verification) |
| `src/components/instagramWork.jsx` | The three step lists (Scripting, Shoot & edit, Verification): one component, filtered by step |
| `src/components/instagramLists.jsx` | Lists, lead times and days off |
| `src/lib/instagram.js` | Pure helpers: step labels and links, purpose colours, date display |
| `src/demo/modules/instagram.js` | Demo data for the demo preview |

Changed (frontend): `src/lib/routes.mjs` (Instagram in `NAV` with `switch`, and in `SECTION_OF`),
`src/demo/index.js` (register demo module).

SQL (project folder `new-database-sql/`, run by the owner): `instagram_calendar.sql` + `instagram_calendar_rollback.sql`,
and `access_instagram_section.sql` (adds the section to `flowmerce.access_sections()`, same pattern as
`access_creators_section.sql`). Run both before switching on.

Tests, new: `tests/unit/instagram/test_workflow.py`, `test_checks.py`, `test_service.py`;
`frontend/tests/instagram.test.mjs`.
Tests, changed (they list every section or sidebar item): `tests/unit/seo/test_section_access.py`,
`tests/integration/seo/test_accounts_access.py`, `tests/integration/seo/test_team_accounts.py`,
`frontend/tests/sections.test.mjs`, `frontend/tests/access-on-screen.test.mjs`, `frontend/tests/routes.test.mjs`.

Docs: `docs/FILE_REGISTRY.md`, `docs/architecture/folder-structure.md`, `docs/architecture/system-overview.md`,
`docs/development/setup.md` (switch), `docs/development/roadmap.md`, `CHANGELOG.md`, and this plan's status line.

If building shows another file must change, the work stops and asks first (PROJECT_RULES 11.7).

## 5. SQL (draft, final wording when built)

All tables in schema `flowmerce`, row-level security on, `service_role` only, like `team_tasks.sql`. New tables only;
no existing data changes. Names start `ig_`; the build first checks no table of that name exists.

```sql
ig_idea        (id uuid pk, workspace_id, store_id null = both brands, title, description, format, pillar, purpose,
                hooks jsonb, products jsonb, claim, shoot_needs, season, source, archived bool,
                version int, created_by/at, updated_by/at)
ig_post        (id uuid pk, workspace_id, store_id, idea_id -> ig_idea null, title, format, purpose, pillar,
                publish_at timestamptz (UTC) null = not dated yet, hook, script, shot_list, voiceover, on_screen_text,
                caption, cta, hashtags, audio, alt_text, products jsonb, assets jsonb, ai_media bool, ai_label_on bool,
                instagram_url, posted_at, archived bool, version int, created_by/at, updated_by/at)
ig_post_step   (post_id -> ig_post on delete cascade, step in ('idea','script','shoot','editing','verification','post'),
                owner_id -> flowmerce.auth(id) on delete set null, due_on date, due_by_hand bool,
                state in ('todo','done','skipped'), done_on date, updated_by/at; pk (post_id, step))
                -- every step save raises its post's version (check-and-write on the post)
ig_list_item   (workspace_id, kind in ('purpose','pillar','format'), key, label, colour, sort, archived;
                pk (workspace_id, kind, key))
ig_setting     (workspace_id, key in ('lead_times','days_off'), value jsonb; pk (workspace_id, key))
ig_history     (id identity, workspace_id, entity in ('post','step','idea','list','setting'), entity_id, change jsonb,
                note (max 2,000), by_user, at)
```

Lengths are capped in the table checks (titles 300, texts 5,000). Dates are `date` (YYYY-MM-DD); moments are
`timestamptz` in UTC. Until the file is run, the Instagram pages say so through `<Notice>` (the Updates drawer, owner
rule), with "Run instagram_calendar.sql".

## 6. Safety and rules

- **Switch:** `INSTAGRAM_CALENDAR` off by default; on locally first, then on the Droplet after the owner checks it. Off =
  the sidebar entry and its Settings → Team row are hidden and the routes answer "switched off". Nothing else in
  Flowmerce changes.
- **Error strategy** (written in the module docstring): saves fail loudly with a message naming the post or idea and
  what to do; Lists and lead times fall back quietly to the starting values (logged) if their table is missing; an
  unreadable confirmed-claims list counts as "none confirmed" (Ads logs it), so the check warns more, never "all clear".
- **Light pages:** each page makes **one** request of its own when it opens (Today, Calendar month, Ideas, each step
  list, Lists); opening a post is one more. Lists and the Team list come inside that one answer. Products are **not**
  sent with pages: the existing product picker loads only when someone opens a post's product field. Months are read
  one at a time; lists are paged at 50. No in-memory caches.
- **No outside services:** part 1 calls nothing outside Flowmerce's own database. No Meta, no Shopify writes, no AI.
- **Module boundaries:** the Instagram module uses only shared helpers (`seo/accounts_store.py`,
  `shipping/supabase.py`'s client, `ads/claims_guard.py` and Ads' confirmed-claims reader, as CRO and Creative already
  do); no other module's internals.
- **Access** is checked on the server (section `instagram`, View = read only), not only by hiding buttons.
- **Safe to repeat:** buttons are disabled while saving; every record has a stable id; "Put in calendar" twice for the
  same click makes one post (id made by the page).
- **Privacy:** no customer data is stored. People are referenced by their Team id; logs carry ids, not names.
- **Memory on the Droplet:** no background jobs, no warm-ups, no caches.
- **Way back:** switch off (instant, keeps everything the team wrote). Only if the module is dropped for good,
  `instagram_calendar_rollback.sql` removes the tables and everything in them. The code is one commit on `next` that
  can be reverted.

## 7. Tests with teeth

- `workflow.py`: due dates for each format; a work step on Sunday moves to Saturday; **a Sunday post keeps its Post step
  on Sunday**; two days off in a row; a post on the 1st whose steps fall in the previous month; post on 1 Jan → steps in
  December; **a post at 8 p.m. New York on 24 Dec sits on 24 Dec although India is on 25 Dec**; a post moved earlier
  past today (steps show late, not negative); hand-set dates stay; skipped steps are never late and stay skipped after
  Send back; re-opened steps due tomorrow at the earliest; late from midnight India time, not before; Today grouping and
  order; AI share at 0 posts, exactly 5% and 10%, just above.
- `checks.py`: an order-by phrase, a Christmas-delivery phrase and 6 hashtags each warn; a claim in the **voiceover** or
  script warns like one in the caption; "hand-quilted" warns for a brand that has not confirmed it and **passes for a
  brand that ticked it** (so a check that ignores the brand's ticks fails); AI-made without the AI label or without a
  product warns; an unreadable claims list warns on every claim that needs confirming (never "all clear").
- `service.py` with the fake database: create from idea makes six steps; moving a post re-dates only open, automatic
  steps; send back re-opens the right steps; a second save with an old version is refused, also for a step change;
  View access is refused a save; switch off answers "switched off".
- Section tests: `instagram` appears in the section list, and Settings → Team leaves it out while the switch is off.
- Frontend: step links point at the right page and post; purpose colours stay stable; the sidebar hides Instagram while
  the switch is off.
- A browser check of every page (desktop and 390 px phone width) on the demo preview, with the request count and the
  slowest request time in the completion report.

## 8. Build order

1. Owner answers the decisions in section 3 and approves this file list.
2. SQL files written; the owner runs them on the new database.
3. Backend rules and tests (`workflow.py`, `checks.py`), then data, service and routes with tests.
4. Frontend pages, demo data and tests; browser check.
5. Reviewer agent reads the whole change; docs updated; committed to `next` as one module commit (release-train rule).
6. Switched on locally for the team to try; on the Droplet only at the next release, with the owner's yes.

Later parts (each its own plan): the Creators list and barter collaborations (part 2, `instagram-creators.md`, the owner's next ask), then reading post results
from Meta, then publishing through Meta after app review. Amazon MCF gifting stays out until the owner decides otherwise.

## 9. The brands' own content calendars (owner, 18 Dec 2026)

The owner gave the teams' month calendars: Cotton Print Club's December 2026 and January 2027 "Content Studio" pages
(HTML) and Ridhi's December 2026 Notion table, and asked: "fill them into the calendar we have made into Flowmerce,
and take references for how we are going to use the calendar according to these sheets for both brands". The owner
approved the recommendations below ("build it including into our previous plans").

### 9.1 The import (built and run 18 Dec 2026)

Rules in `modules/instagram/content_calendars.py`, run by `scripts/import_content_calendars.py` (rehearsal first,
`--write` after the owner's yes; the way back is in its header). The calendars are kept in `data/instagram_calendars/`
(not committed).

| Calendar box | Becomes |
|---|---|
| Date | The post date. Only days from the import day on: earlier days are past, and nobody can tell which were posted |
| CPC goal (Relate, Educate, Prove, Sell) | Purpose: Community, Educational, Product, Conversion |
| CPC weekly series | Pillar (Before It Was Yours = Craft and process; Nobody Told Me This and The Cotton Edit = Education and care; The Beauty in the Details and The Friday Deal Drop = Product and offer; Dear CPC Diary = Brand story and trust; Your Home, Your Style and The Sunday Home Edit = Styling; observance days = Festive and seasonal). The series name stays at the start of the title |
| Ridhi pillar | Pillar (Production House = Craft and process, Educational = Education and care, Product-Focused = Product and offer, Festive = Festive and seasonal, Brand Story = Brand story and trust) and a purpose to match |
| Format | Reel, Carousel, Story, Single image (Ridhi's "Static Post") |
| Hook, shots, overlays, voiceover, caption, call to action | Their own boxes; hashtags at the end of a caption go to the hashtag box. Ridhi's brief is the Script; a story's text goes to On-screen text |
| Pinned comment, props, story frames, objective, edit notes, claim checks, shoot plan | Notes, each under its label |
| Products ("quilts / pillow covers") | Left empty: the calendars name product types, not products; the team picks them |
| Posting time | CPC's US Eastern slot (12 PM, 11 AM or the 7 PM founder slot); Ridhi gives none, so 12 PM Eastern. Shown on each store's own clock |
| Status | Idea and Script done on import (the calendar is the idea and the brief); Shoot, Editing, Verification and Post To do on the team's lead times. CPC January's shoot dates are kept as set by hand, and Editing and Verification are never due before them |

Two pillars are added to the team's list: **Festive and seasonal** and **Brand story and trust**. Order-by and
delivery-date wording (rule of 9 Dec 2026) is left out of every box and of Notes, judged by the same shared list the
post warnings use (`ads/claims_guard.DATE_PROMISE`), and the post's notes say so; bracketed blanks ("[sizes]",
"[founding story]") stay and the notes ask for them before Verification. Rehearsal on 18 Dec 2026: 61 posts (Ridhi 16,
CPC 45: 29 Reels, 11 Carousels, 20 Stories, 1 single image), 21 shoot dates from CPC's plan; 11 posts in the next days
arrive with 19 Shoot, Editing or Verification steps already past their date (red on Today until moved or done); one
frame left out (Ridhi 24 Dec "Last dispatch before Christmas"); 11 posts with blanks to fill. Written the same day at
the owner's yes: 61 posts and 366 steps. 11 posts (10 Ridhi, 1 CPC) carry 6 or more hashtags from the sheets and show
the "Instagram allows 5" warning until the team picks five.

### 9.2 How the teams use the calendar, after their sheets

| In the sheets | In Flowmerce |
|---|---|
| One month per brand, coloured by type, filter by type | Calendar month with the top-bar brand, purpose and pillar colours, filters and the mix line |
| A brief per day (hook, shots, caption, CTA, hashtags) | The post's drawer, the same boxes; Notes for the rest |
| Production checklist (brief approved, products ready, shot, edited, links and prices verified, scheduled, published) | The six steps, each with an owner and a due date; Verification covers links and Amazon prices |
| Batch shoot days (CPC: Monday founder, Tuesday factory, Thursday product) | Shoot & edit lists shoots by date; a shoot date can be set by hand |
| Friday deal: verify the live Amazon price before posting, never invent a saving | Verification step, and the claims and order-by checks on each post |
| Weekend Stories-only days | Story posts on the calendar |

### 9.3 Still missing (each its own owner decision; items 1 and 6 built 18 Dec 2026, the rest not built)

Items 2 to 5 are planned in `docs/plans/instagram-calendar-sheet-gaps.md` and built 18 Dec 2026 (approved as recommended).

1. **Weekly series template** (built 18 Dec 2026, owner: "Build both"; section 9.4): each brand's fixed week (CPC:
   Monday Diary or Cotton Edit, Tuesday Nobody Told Me This, Wednesday Before It Was Yours, Thursday The Beauty in the
   Details, Friday Deal Drop, weekend Stories) as a starting plan for a new month, so the team fills days instead of
   starting blank.
2. **A story plan with each feed post**: the frames, stickers and assets CPC plans per post, as their own list instead
   of Notes.
3. **Pinned comment and props as their own boxes** (today in Notes).
4. **Month counts by format** (feed posts, Reels, Carousels, Stories days, founder posts) beside the purpose mix line.
5. **A printable daily brief** of one post.
6. **Real figures for posts that ask for them** (built 18 Dec 2026 as Best-sellers; section 9.4): Ridhi's 30 Dec
   "best-sellers of 2026" story needs the top five products from real sales, which Flowmerce holds.
7. **Ridhi January 2027**: no calendar given yet. A new month needs a small code change: the readers name their month
   and year, and the script names the three files.

### 9.4 Weekly series and Best-sellers (built 18 Dec 2026; owner: "Build both")

Both need `new-database-sql/instagram_series_best_sellers.sql`, **run on the ERP database 18 Dec 2026** at the owner's
"Run the SQL" (undo: `instagram_series_best_sellers_rollback.sql`); checked through the local app the same day: Ridhi's
year in 0.6 s, CPC's last 30 days 10 products. Before it was run, a Lists save without a weekly series works as before, saving a weekly series is refused with a message
naming the file (it is written first, so nothing else is half-saved), and Best-sellers names the file to run. No new
switch: both sit inside the Instagram module, which INSTAGRAM_CALENDAR already switches.

**Weekly series** (`modules/instagram/week_series.py`, `frontend/src/components/instagramWeekSeries.jsx`):

- Instagram > Lists has a **Weekly series** card for the top-bar brand (both on All). A series is a weekday, a name
  ("The Cotton Edit"), a format, a purpose, an optional pillar and a time on the store's clock; at most 21 per brand,
  each name once per day (with or without "The"). It is saved with Save lists, in `ig_setting` under `week_series`,
  guarded by the lists' version like every Lists save, and sent only when changed. A series is checked against the
  lists as they will be after the save: it may use a pillar added in the same save, not a purpose taken out in it.
- On the calendar, for one brand with a week, Full access has **Fill month**: it first shows how many posts the month
  would get, then adds them on the team's yes: one post per series on each matching day after today, titled with the
  series name, with its six steps on the team's lead times (all To do; the team writes each day's topic as the Idea).
- **No post is late the day it is made**: a series day is filled only when every step of its format can still be met
  (a Reel's Idea is due 14 days ahead, a Story's 3). Days too soon are left out and their number shown before the
  team says yes; on 18 Dec, CPC's December Reels are too soon and its January can be filled.
- A day keeps what it has: a day that already has a post of that brand is left alone (owner, 18 Dec 2026: "Skip
  filled days"; the brands plan one post a day, so a festive or Diary post stands in for that day's series, and CPC's
  imported January is left alone). An archived post does not fill its day. A filled post's id comes from brand, day
  and series, and ids already stored are dropped, so pressing Fill twice adds nothing twice, even after the team renames
  or moves a filled post; the count shown is the count added.
- A saved series that no longer fits the lists (its purpose archived) is left out when read, and logged.

**Best-sellers** (`modules/instagram/best_sellers.py`, `frontend/src/components/instagramBestSellers.jsx`):

- Beside "Add product" on a post, **Best-sellers** lists the brand's top 10 products by units sold, this year (from
  1 January), the last 90 or the last 30 days, on the store's own days. Test, cancelled, fully refunded and re-shipped
  orders do not count. Units are the quantities ordered: an item later refunded on a partly refunded order still
  counts (the Sync job keeps no current quantity per line). **Add** puts one in the post's products; the post is saved
  with its own Save changes.
- The database counts (`flowmerce.ig_best_sellers`, read only, measured 0.3 s for Ridhi's whole 2026); one request,
  only when the list is opened. No money, customer or order number is shown.
