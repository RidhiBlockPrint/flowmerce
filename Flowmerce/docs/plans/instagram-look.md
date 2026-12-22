# Instagram: the Flowmerce look, with small Instagram touches (plan, phases A to D built)

Owner, 21 Dec 2026: "i want to optimize the user experience and visual graphics of the overall instagram module as it seems
too outdates and imperfect. match it with our whole flowmerce theme with some instagram and social media small refrences
into the theme and usage." A sample was shown in chat the same day; the owner said "Write the plan".
Status: **written 21 Dec 2026, reviewed (sent back twice, fixed, then PASS). The owner said "Build phase A" (21 Dec
2026), taken as the decisions D1-D7 as recommended. Phase A built behind `INSTAGRAM_NEW_LOOK`, on locally only, not
released. The owner said "Build phase B" (21 Dec 2026), then "Build phase C" and "Build phase D" (21 Dec 2026); all
built behind the same switch, on locally only, not released. The clean-up in section 5 waits for the owner's yes.**

Phase A as built, beside the plan: the switch is read where it is used (`useNewLook` in `instagramLook.jsx`, as the
calendar reads `INSTAGRAM_STAGE_PANEL`), so `views/Instagram.jsx` did not change; `CreatorRing` and the caption, feed
and engagement helpers come with phases C and D, not before; `instagramCalendar.jsx` changed by one import because
`FORMAT_ICON` moved, so the calendar's Story cards show the new Story icon even with the switch off; the look's phone
rules sit in its own `@media (max-width: 760px)` at the end of `globals.css`, as the Instagram panel's do (the page's
760 px phone width), not in the shared phone block.

Phase B as built, beside the plan: the feed helpers came with phase B (the caption and engagement helpers still come
with C and D). The card's dots sit at the end of its foot and drop to a line of their own in a narrow day (1100 px).
A past week folds by what the view shows, not by any open step: in Posts when its posts are all done, in All work
when no step still to do falls due in it. Read literally, "no open step" left the Posts view with a blank past week
(a step due there for a post going out later), against the owner's no-empty-space rule; that late step still shows
on its post's card. The Feed view is its own file (`instagramFeed.jsx`) and adds, beside the grid, each pillar's
count (0 included) and how often the same format runs twice in a row, so "two Reels in a row" is a figure, not a hunt.
An earlier calendar test (`instagram-stage.test.mjs`) that pinned the cards line was updated to the new line, with
the same meaning: cards only with `INSTAGRAM_STAGE_PANEL`.

Phase C as built, beside the plan: the preview is its own file (`instagramPreview.jsx`, as the Feed is), so the post
panel's file only places it. It sits in a column of its own beside the fields, held in view while they scroll, not in
the side column under the steps: there it was below the first screen and left a blank stretch under the fields. On
screens under 1180 px the steps already move under the fields, and the preview stays beside them; on a phone it goes
under them. A Story's frames are shown one page at a time with "Frame 2 of 3" and bars at the top; blank frames are
left out, as they are when the post is saved. The caption's "more" opens the whole caption, as a follower's tap does.

Phase D as built, beside the plan: the creator ring shows initials (Flowmerce keeps no profile pictures) and is warm
once at least one of the creator's rounds has a Gift sent date. The count comes in the list's own read (PostgREST's
`gifted:ig_collab(count)` with `gifted.gift_sent_on=not.is.null`, passed as `GIFTED_COUNT` like phase A's steps embed),
only while the switch is on. Measured on the local
app: the Creators list took 0.63-0.66 s before and 0.62-0.65 s after, so the count adds nothing measurable and the
ring stays in the list; the list was already over the 0.5 s aim before this phase (it works out scores and warnings
for 50 creators), which is its own question. The followers bar runs on a log scale from 1,000 (a sliver) to 1,000,000
(full). "Not read yet" spans Followers and Engagement when no followers were typed, and stands alone in Engagement
when only that is missing. The engagement dot (good, usual, low; D6) is also on the Collaborations results table. The
results' four tiles go two by two when a brand's half of the card is narrow (both brands side by side); a figure
never breaks inside itself, and code sales in two currencies take one line per currency, none hidden. With sales
unreadable the money tile says "Not available". **Sales:** section 2.5 asked for format icons on its tables, but its
tables (lines and pages) have no post-format column to put them on. The owner then asked for a format read ("Plan a
format read", 21 Dec 2026); a read-only count the same day found no order through our own links yet, and the owner
said "Build it now". So Sales has a card of its own, "Sales from our own links", behind the same switch and read only
when opened: orders and net sales by post format, and the top 5 links. Our tracked links already carry the post's
short name (utm_campaign) and format (utm_content), and the order copy keeps both, so it needs one read-only view
(`new-database-sql/instagram_sales_links.sql`, run on the ERP database on 21 Dec 2026 at the owner's request) and no new outside read. The card
says that caption links cannot be tapped on Instagram, so most orders will come from Stories and the bio.

The module has been live for the team since 21 Dec 2026 (all four Instagram switches on at the Droplet, including
`INSTAGRAM_STAGE_PANEL`; Insta Reels role Full, Manager role View). This plan changes how the pages look and read, not
what they store: **no SQL, no new outside call, no new library, no cost.**

## 1. What looks dated today (live pages, read 21 Dec 2026 at 1440 px, signed in, nothing saved)

| Page | What the team sees now | Beside the rest of Flowmerce |
|---|---|---|
| **Today** | A "Whose work" menu, then a flat list: about 25 identical rows of brand chip, step name, post title, format, date, Late pill, person, Done, Skip. No figure, no headline. | Ads > Today and Overview open with a plan card (serif headline, coloured stripe) and big figures. |
| **Calendar** | Six dropdown filters across the top; the past days of the month are empty boxes. Cards are the calmer stage cards of 18 Dec (colour = stage, red outline = late, a small format icon). Most CPC posts sit at Shoot, so most cards share the Shoot tint, and the format icon is small. | Other modules keep filters to one row of chips. |
| **Post panel** | The calmer panel (18 Dec) with its stage line of six dots, but nothing shows how the post will look to a follower. | n/a |
| **Creators** | A table: handle, for, decision (already coloured chips: Found, Proceed, Conditional, Drop, Do not work with), score, followers, engagement, warnings, owner. Many dashes; figures are not coloured against any rule. | CRO and Creative tables colour a figure against its rule. |
| **Collaborations** | Results figures in small type, then a long table. | Sales (built 18 Dec) already uses the Flowmerce figures row and chart. |
| **Sales** | Already in the Flowmerce style. | Only light polish. |

## 2. What changes for the team

### 2.1 A small shared Instagram set (used on every page)

Built by **extending what exists**, not beside it:

- **Format icons:** the calendar's `FORMAT_ICON` map (`instagramCalendar.jsx`) moves to `lib/instagram.js` so every page
  uses it; Story gets its own ring icon (today it borrows `clock`), the others keep `video`, `copy` and `image`. Shown
  larger on rows and tiles, always with the format's name for screen readers.
- **Step dots:** the post panel's `stageDots()` (`lib/instagram.js`) and its `.ig-dot` styles gain a small size for rows
  and cards and one more mark, **late** (the current step past its due day). `stageDots()` therefore takes India's
  date as a second input (the team's "today", as the rest of the module). The date is optional: without it there is no
  late mark, so the post panel's existing call (`instagramPostStage.jsx`) keeps working unchanged in phase A. Colours stay the panel's: done green,
  current blue, skipped dashed, to come hollow; late red, like the late outline on cards. One look at a row says how far
  the post is.
- **Creator ring:** a creator's initials in a circle, ringed in warm theme colours (`--theme-peach` to
  `--theme-primary`) when we have sent them at least one gift (a round with a Gift sent date), plain grey otherwise;
  a round still at Shortlisted or reaching out does not count. Initials only: Flowmerce
  stores no profile pictures and will not fetch them. Never `--theme-good/usual/low`, which mean how a figure did.
- **Pillar colour:** the colour each pillar **already has in Lists** (the team's colour picker; all seven pillars have one
  today). Nothing new is stored and nothing is overridden. A pillar without a colour is neutral.

**Instagram references, within limits:** these are general social-media habits (format marks, story rings, a profile
grid, a phone-shaped preview). The module **never** uses Instagram's logo, its gradient or brand colours, or copies its
screens; colours come from the Flowmerce theme and the team's own list colours.

### 2.2 Today (phase A)

- A **Today's plan** card at the top, in the Ads plan-card style: the date, the brand, and a stripe coloured by how the
  week looks (`--theme-low-strong` when anything is late, `--theme-usual-strong` when something is due today,
  `--theme-good-strong` when all clear: these do mean "how it is going").
- **Three figures:** Late (the existing `late_total`), Due today, and Posts this week (posts whose open Post step is due
  today or in the next 7 days). All three come from the Today answer already loaded; they follow the "Whose work" choice
  (for one person, Posts this week counts the posts whose Post step is theirs). An "On time over 30 days" figure was
  considered and left out: a step's due day is rewritten when its post moves or is sent back, so the figure would
  compare against the new day, not the one the team was given (see decision D3).
- The three groups stay (Late, Due today, Next 7 days), each row redrawn: format icon, title, step and date, the post's
  step dots, the person as a chip, Done / Skip. **Late shows its 5 most recent, with "Show all late"**, so today's work
  is on the first screen.
- **Server change:** Today's rows carry only their own step. For the dots, the shared open-steps read
  (`data.py`/`service.py` `_open_steps`, also used by Scripting, Shoot & edit and Verification) embeds each post's six
  steps' `step`, `state` and `due_on` (the due day is needed because a row's current step is often not the row's own
  step: a Shoot row can belong to a post whose Script is still open and overdue). Those three pages get the dots too. Measured before and after on the local app; if any of
  the four pages goes over 0.5 s, the dots stay off the rows and only the step name shows.
- The AI-made media line and the Creators reminders card stay, restyled to match.

### 2.3 Calendar (phase B)

- **Cards:** the 18 Dec stage cards stay (colour = stage, red outline = late: the owner's decision of 18 Dec), with a
  larger format icon and the six step dots in the card's foot.
- **Filters:** one "Filters" button opens the purpose, format, pillar, step and person choices; chosen filters show as
  chips that clear with one click. "Late only" stays a chip.
- **Past weeks fold:** in the current month, weeks that are fully past and have no open step fold into one line
  ("1–13 Dec: 4 posts, all done"), opened with a click. No blank rows (owner's no-empty-space rule).
- **Feed preview:** a third view beside Month and List: the month's feed posts (not Stories) as a 3-column grid of
  4:5 tiles, newest first like a profile, each tile in its pillar's Lists colour with the format icon and title. It shows
  the team two Reels in a row, a pillar missing for two weeks, or a gap. A tile opens its post. See decision D7.
- The Formats line (18 Dec) moves into the "This month" card as small figures.
- Only the calmer path (`INSTAGRAM_STAGE_PANEL` on) is redrawn. The old `Chip`/`PostList` rows and the old post panel
  stay as they are until the clean-up in section 5.

### 2.4 Post panel (phase C)

- A **phone-shaped preview** beside the fields on the full post (and under the fields on a phone): for a feed post the
  hook and on-screen text over a 4:5 frame in the pillar colour, then the caption as a follower sees it (first 125
  characters, cut at a whole word, then "… more"), the hashtags and the pinned comment; for a Story or Reel a 9:16
  frame, with the story frames as numbered pages. Text only, drawn from the fields already on the screen; it updates as
  the team types.
- The Print brief (18 Dec) is unchanged.

### 2.5 Creators and Collaborations (phase D)

- **Creators:** each row starts with the creator ring and the handle; followers with a short bar; engagement coloured
  by the cut-offs the owner picks (decision D6); the existing decision chips are kept; dashes for missing numbers
  become one quiet "Not read yet".
- **Server change:** list rows do not say whether we have worked with a creator (`past_partners` means other brands).
  The creators list read embeds the count of each creator's rounds with a Gift sent date (`ig_collab.gift_sent_on`
  not empty), measured like Today's; if it
  slows the page past 0.5 s, the ring is drawn only in the creator's drawer.
- **Collaborations:** the Results figures in the Sales figures style (gifts sent, posts received, code orders, net
  sales per currency), with two rates under them: posts per gift and code orders per post. No funnel drawing: code
  orders are not a subset of posts and net sales are money, so a funnel's drop-offs would mislead. When sales are not
  available, the money figure says so, as it does today.
- **Sales:** format icons on its tables; otherwise unchanged.

## 3. What does not change

- What is stored, the rules (barter only, organic, steps skippable, Send back needs a note), the stage colours.
- **Light pages:** each page keeps its own requests (at most 3 on open). Two reads grow (section 2.2 and 2.5), both
  measured and with a stated fallback.
- Sidebar navigation, the top-bar brand switch, notices in Updates, 390 px phones, no empty space.

## 4. Files

| Phase | File | Change |
|---|---|---|
| A | `src/flowmerce/modules/instagram/config.py` | `new_look_on()`: reads `INSTAGRAM_NEW_LOOK`, only while the calendar is on |
| A | `src/flowmerce/modules/seo/api.py` | The `pagesOff` entry `instagramNewLook`, as for the other Instagram switches |
| A | `Flowmerce/.env.example` | The new switch line, off |
| A | `frontend/src/views/Instagram.jsx` | Reads `instagramNewLook` from `pagesOff` and passes it to the pages |
| A | `frontend/src/lib/instagram.js` | `FORMAT_ICON` moved here; `stageDots(post, today)` gains the late mark |
| A | `frontend/src/components/instagramLook.jsx` (new) | Small shared pieces: `FormatIcon`, `StepDots` (draws `stageDots()`), `CreatorRing`, `TodayPlan` card |
| A | `frontend/src/lib/instagramLook.js` (new) | Pure helpers the tests pin: Today's three figures from the page data, caption cut, feed tile order, engagement tone |
| A | `frontend/src/components/Icon.jsx` | One icon: story ring |
| A | `frontend/src/components/instagramToday.jsx`, `instagramWork.jsx` | Plan card, figures, redrawn `StepRow`, Late folded to 5 |
| A | `src/flowmerce/modules/instagram/data.py`, `service.py` | `_open_steps` embeds each post's `step`/`state`/`due_on` (switch on only); `_step_item` passes them on |
| A–D | `frontend/src/app/globals.css` | One section "Instagram look" at the end; phone rules in the phone block |
| B | `frontend/src/components/instagramCalendar.jsx` | Card foot, Filters button, folded weeks, Feed view |
| C | `frontend/src/components/instagramPostStage.jsx` | Phone preview on the full post |
| D | `instagramCreators.jsx`, `instagramCollabs.jsx`, `instagramSales.jsx`; `modules/instagram/creator_data.py` | Rows, rings, figures; rounds count embedded |
| all | tests: `frontend/tests/instagram-look.test.mjs` (new), `instagram-stage.test.mjs`, `tests/unit/instagram/` | see section 6 |
| all | `CHANGELOG.md`, `docs/FILE_REGISTRY.md`, `docs/development/roadmap.md`, `docs/development/setup.md` | as each phase lands |

`instagramCalendar.jsx` is 209 lines and `instagramCreators.jsx` 326; if a phase would push a file past about 400 lines,
the new parts go into their own component file instead.

## 5. Order, switch, error strategy and the way back

- **One page at a time** (owner's layout rule, 9 Dec 2026): each phase is built, shown on the local app at 1440, 1100 and
  390 px, and the next phase starts only after the owner has seen it. Each phase is one commit on `next`.
- **Behind a switch** (project rule: risky changes behind a switch). The module is live and used daily, phases A and D
  change server reads, and a revert waits for the next release (at most one deploy a day). So the new look sits behind
  **`INSTAGRAM_NEW_LOOK`**, off by default: on locally first, on at the Droplet after the owner has seen each phase
  (a settings line and a restart, no release), and back off in a minute if something breaks. The server's extra embeds
  are read only while it is on.
- **Clean-up once settled:** after the owner says the new look stays, one change removes the old look, the
  `INSTAGRAM_NEW_LOOK` switch and the pre-18-Dec paths that `INSTAGRAM_STAGE_PANEL` still keeps (old `Chip`/`PostList`
  rows and the old post panel), with that switch too. That clean-up is listed here, built only at the owner's yes.
- **Errors:** visual only. Loading and read errors keep today's `IgError` with Retry. An unknown format gets the plain
  image icon; a post whose steps did not come back shows no dots (and logs why on the server); a pillar with no colour
  is neutral; a creator whose rounds count did not come back gets a plain ring.

## 6. Tests and checks

- `node --test`:
  - `stageDots(post, today)`: a late current step marked late, including when it is not the row's own step; a current
    step due today not late (India's date at midnight decides); no date given gives no late mark; done, skipped and to come; a
    post with no steps gives no dots.
  - Today's figures: Late equals `late_total`; Due today counts the today group; Posts this week counts only Post steps,
    and a post with its Post step due on day 7 counts while day 8 does not; zero everywhere gives a calm "all clear".
  - Engagement tone at exactly each cut-off, at 0, and with no figure (no colour).
  - Feed tiles leave out Stories and archived posts and keep newest first; a pillar with no colour is neutral.
  - The caption cut at 125 characters keeps whole words, and a caption of exactly 125 is not cut.
  - Collaborations rates: 0 gifts and 0 posts show "—" (never NaN or Infinity); code orders per post shows "—" when sales
    are not available; a whole rate rounds once.
  - Source pins: pages use `FormatIcon`/`StepDots`; `FORMAT_ICON` exists once; the old look still renders with the
    switch off.
- `pytest`: the open-steps read asks for the steps embed only with the switch on; `_step_item` passes the six steps (with due days) in
  order; a post missing a step still gives the other five; the creators read asks for the count of rounds with a Gift sent date only with the
  switch on, and a creator whose only round is Shortlisted gets no warm ring.
- Broken copies of each helper must make a test fail (tests with teeth).
- Browser: each page at 1440, 1100 and 390 px on the local app with the switch on and off, nothing saved; request count
  and slowest request before and after (light pages rule).

## 7. Decisions for the owner

| # | Decision | Recommended |
|---|---|---|
| D1 | Order | **A Today + shared set → B Calendar + Feed preview → C Post preview → D Creators, Collaborations, Sales**, each shown before the next. |
| D2 | Switch | **Yes, `INSTAGRAM_NEW_LOOK`**, off by default, so the live team can go back in a minute; removed with the old look once you say it stays. |
| D3 | Today's figures | **Three: Late, Due today, Posts this week.** An On time figure needs the original due day kept when a post moves or is sent back (a new column and SQL); left for later if wanted. |
| D4 | Today's rows | **Keep Late / Due today / Next 7 days**, person as a chip, Late folded to its 5 most recent. (Alternative: group by person.) |
| D5 | Pillar colours | **The colours already set in Lists** (all seven pillars have one). Stage colours on calendar cards stay as decided on 18 Dec; pillar colour shows on Feed tiles and the post preview. |
| D6 | Engagement colours on Creators | **From our own past collaborators** (18 Dec sheets): good at 2.5% or more (their top quarter, 2.49%), usual from 1.2% (their median, 1.23%) to under 2.5%, low under 1.2%. Kept as two named numbers in one place, changeable later. |
| D7 | Where the Feed preview lives | **A third Calendar view: Month · List · Feed.** (Alternative: a card under the month, which makes the page longer.) |

## 8. Not in this plan

Profile pictures or any read from Instagram (phase B of the creators plan waits for a token); dark mode; changing the
sidebar or other modules; new data or SQL; the clean-up in section 5 (its own yes).
