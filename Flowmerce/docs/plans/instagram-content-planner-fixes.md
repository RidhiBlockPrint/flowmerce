# Instagram > Content: five fixes from the planner's walkthrough (plan)

Owner, 22 Dec 2026: "give the walkthrough of the content section to a professional content planning person and you are the
same person judgeing the same walkthrough", then "Write the plan" for the five fixes that came out of it.
Status: **approved 22 Dec 2026 ("Approve as recommended, build phase A"), all eight recommendations.** Phase A is
**built** (22 Dec 2026, section 11), off everywhere, its SQL run the same day. Phase B is **built** (22 Dec 2026, section 12),
not released. Phase C is **built** (22 Dec 2026, section 13), off everywhere. Phase D is **built** (22 Dec 2026, section 14), off
everywhere: all five fixes are now built. It adds to `instagram-content-engine.md` (parts A to
C, built 22 Dec 2026, off everywhere), `instagram-content-board.md` and `instagram-post-panel.md`.

**In short:** the team fills one box a month and one list of people once. After that Flowmerce's ideas follow the month's
plan and each store's own weekly pattern, every step has a person, posts that can be filmed together are shown together,
and the post asks for less. No new paid service, and no new kind of Claude call.

## 1. What is wrong today

Read on 22 Dec 2026 from the live calendar through the module's own code (counts only), and in the code itself.

| Fix | What happens today | Evidence |
|---|---|---|
| 1. Month's focus | Nobody can tell Flowmerce about a launch or a product to push. Ideas come from trends, best-sellers and Google searches only | `engine_write.Material` has no such input |
| 2. Balance | The request says "Mostly reels", never names a carousel, and asks for no balance of purposes. Up to 8 ideas a store, whatever the team can film | `engine_write.py:185`, `engine_checks.IDEAS_SHOWN` |
| 3. People | The 61 posts of December and January have 366 steps. **None has a person.** Approve sends none | `engine_ideas._post_request` |
| 4. Shoot days | Each post has its own shot plan and "Have ready" list. Nothing shows which posts share a place or a day | `instagramScript.jsx`, one post at a time |
| 5. Smaller | The link advice suggests "a reply" without saying a private message; nobody is reminded to change the bio link; Script asks for hashtags the final pack writes later, and shows boxes Flowmerce does not write | `instagramPack.jsx:141`, `instagram.js` `PEEK_ASKS.script` |

**Found while checking: Cotton Print Club has a post on every day up to 31 January.** The engine only uses free days, so its
eight ideas would all get dates from 1 February on. An idea that rests on this week's trend would go out about six weeks
later. Ridhi is the opposite: nothing is planned after December. Fix 2 deals with this.

**Already there and reused, not rebuilt:**
- The **weekly series** on Lists: each store's fixed week of day, name, format, purpose and time. Cotton Print Club's is
  saved: 2 carousels, 3 reels and 2 stories. Ridhi's is empty. The engine does not read it today.
- A post can already be created with a person on each step (`service._insert_post`); only nobody sends them.
- The Shoot step already has a date, and a date set by hand already stays when the post moves.
- The team's lists, the product picker, Best-sellers, the printed brief, and the 15-rows-a-page lists.

## 2. Decisions for the owner (recommendation first)

| # | Question | Recommended | Other choice |
|---|---|---|---|
| P1 | Who fills the month's focus, and how much? | **One small box per store and month**: what is coming (free text), products to push, posts to film a week. All optional. Left empty, ideas are written from trends and sales, as today | A form with campaigns, dates and budgets: more typing |
| P2 | Where does the balance come from? | **Each store's weekly series.** Ridhi has none, so I suggest one to start from (section 3.2) and the team changes it | A separate balance setting: a second place to keep right |
| P3 | What if a store's calendar is full? | **Write no new ideas for weeks that start more than 4 weeks after that Monday**, and say so on the page. It saves about $0.40 a week for that store | Keep writing ideas for dates far ahead |
| P4 | One set of people, or one per store? | **One per store**, on Lists | One for both |
| P5 | What about the 61 posts already planned? | **A button that first shows the count**, then gives open steps without a person to the usual person. Nobody already named is replaced | Leave them; only new posts get people |
| P6 | Where does the shoot-day view live? | **Its own line in the sidebar, "Shoot days"**, because pages have no tabs inside them (your rule) and it is used on a phone at the shoot | Inside the Shoot & edit column |
| P7 | How is "same place" known? | **A short list of filming places on Lists**; Flowmerce picks one for each script. Free text never matches exactly | Compare the free text: unreliable |
| P8 | May an idea rest on the month's focus alone? Today every idea needs a confirmed web trend or one of our own figures, or it is dropped, so a launch idea would be thrown away | **Yes.** The card then says "Your plan for February" as its reason and never calls it a trend | No: a launch is used only when a trend happens to fit it |

## 3. The design

### 3.1 This month's focus

A box above "This week's ideas" on Content, for the top bar's store (both on All). It shows the month the next ideas are
for, and has an arrow to the month after.

| Field | Example | How it is used |
|---|---|---|
| What is coming | "New quilt range from 8 February" | Given to Claude as the team's plan for that month, once a product is picked below |
| Products to push | up to 10, from the product picker or "Add best-sellers" | Always among the products offered, with their photos |
| Posts to film a week | 5 | How many days get an idea (3.2). Empty: every day of the weekly series |

- About half of the ideas should use a pushed product. If fewer than two do, the page says so; ideas are not refused.
- **An idea may rest on the plan only when it shows a product picked under Products to push.** Only products that are in the
  shop with a photo can be picked, so a launch is used once it can really be filmed. Text without a product is not given to
  Claude: it could present an older quilt as the new one. The box then says: "Choose the products too: without one Flowmerce
  cannot use this. For a launch, add them once they are in the shop, about three weeks before." (Ideas for the week of 8
  February are written on 25 January.) A picked product that has left the shop is skipped and named.
- **Offers stay with people.** An idea with a price, discount or sale in it is dropped, and in a script or caption it is
  marked, even when the focus names one: a wrong offer is a promise to customers. (The check for a price such as "$49" is
  new.) A Friday Deal day gets a product idea, and a person adds the offer.
- A focus changed after Monday's ideas does not change them. **"Write ideas again"** does it for one store from the web study
  already paid for that week: about $0.40 instead of $3.05. Ideas somebody changed, approved or passed stay, and so do the
  other store's. If it fails, the earlier ideas stay and nothing is tried again by itself. A second press while it runs
  starts nothing. A run cut off by a restart leaves the week as finished, so the Monday job does not read again for it.
- When a month has no focus yet, the box says so and names the dates the next ideas are for. No email, no blocking.

### 3.2 A balanced week, sized to what can be filmed

Ideas are written **for named days**, not as a loose list, one a day (a day with two series gets the one that is not a
Story). A store that has saved no weekly series uses the suggested week below until the team saves its own. For each store:

1. **Which week.** The week that starts two weeks after this Monday. If it needs nothing or has no open day, the week after
   it, up to a week that starts four weeks after this Monday.
2. **How many.** "Posts to film a week", or every day of the weekly series when that is empty, **minus the posts already
   planned in that week** (an idea somebody changed counts too: it keeps its day). A week belongs to the month it starts in.
3. **Which days.** The days of the weekly series that are still open and whose script can still be ready on time.
4. **Too many open days?** Stories are left out first. Then a day of the format with the most days left; on a tie, the later day.
5. **Two more to choose from:** the first two days the following week still needs, if that week is within the limit. Never
   more than 8 ideas a store, as today. Today's limit of two photos or Stories goes, since the series now sets the balance.

*Example.* Ridhi films 5 a week, uses the week below, and has one post planned on Thursday 21 January. On Monday 4 January
the week is 18 to 24 January. It needs 4 more. Five days are open, so Saturday's Story is left out: ideas for Monday,
Tuesday, Wednesday and Friday, plus Monday 25 and Tuesday 26 January to choose from. Read on Wednesday 6 January instead,
the days are the same.

Claude gets these days with their format and purpose, writes one idea for each, and three second choices. An idea is kept
only if it fits its day. A second choice is used only when the first one fails the checks. A day that ends without an idea
is named on the page.

**A waiting idea keeps its day** while its script can still be on time (approving closes the Idea step anyway). After that
it takes the next open day of the series with the same format, within the same limit. If there is none, the card
says "Too late for this day": change the date or pass. Today an untouched idea moves as soon as its Idea step is late, to any free day, even a Sunday, which would
undo the balance within a day or two.

**Fill month and the ideas work together.** Fill month puts a post with only the series name on every day. Such a post counts
as open while nobody has changed anything on it. Approving an idea for that day fills that
post in; no second post is made.

**A full calendar (P3).** A store that needs nothing, or has no open day, within the limit gets no ideas that Monday, and the page says why:
"Cotton Print Club is planned to 31 January. New ideas start on Monday 4 January, for the week of 1 February." If neither
store needs anything, the read does not start and nothing is spent. That week then counts as looked at: it does not start by
itself later if a day opens, but a person can press Read now. The posts already planned can get their scripts from the post
itself, as today.

**Suggested starting week for Ridhi**, for the team to change on Lists before it is saved:

| Mon | Tue | Wed | Thu | Fri | Sat |
|---|---|---|---|---|---|
| Carousel, educational | Reel, product | Single image, inspirational | Reel, informational | Reel, conversion | Story, community |

It is offered by a "Start with a suggested week" button on Lists and is stored only by Save lists.

### 3.3 A usual person for each step

- A **"Who usually does it"** card on Lists: six steps, one person each, per store. People come from Settings > Team.
- Every new post gets them: from Approve, Fill month and New post. A person can be changed on the post as today.
- **"Give open steps to these people"** counts first (for example "120 open steps of 30 posts have nobody"), then asks. It
  only fills steps that are To do, have nobody, and belong to posts that are not archived. Pressing it twice changes
  nothing the second time.
- Someone who has left the team is not given new work; Lists shows that the step needs another person.
- If the team list cannot be read, new posts are made without people and the page says so. It never treats that as "everybody left".
- Today already filters by person, so each person's list works as soon as steps have people.

### 3.4 Shoot days

A new page, Instagram > Shoot days. **The shoot day is the date of the post's Shoot step**, so there is nothing new to keep
up to date.

- **Late shoots at the top**, then one card per day, soonest first, for the next 4 weeks. Within a day, one part per place.
  A shared shopping-style list on top: every product with its size, props, who is needed, time of day. Then each post with
  its number of shots, its length, and a link to its shot plan.
- **"Could be filmed together"**: posts of the same place whose Shoot dates are within 7 days of each other. The day offered is
  the earliest of their Shoot dates, if it is today or later and no unfinished script among them is due after it.
  Otherwise nothing is offered. The person picks the posts and can choose
  another day; the page warns if that makes something late.
- A post whose script is not ready is shown greyed with the reason, never hidden.
- **Print the day**: one list and all shot plans, using the existing print layout.
- Both stores can share a day on All. Their products are listed apart, so they are never mixed in one picture.
- One request on open. A page holds whole days, up to about 15 posts; a day is never cut in two, so its list is
  complete. At 390 px the cards stand in one column.

**Filming places** is a new list on Lists. Starting list: Dining table, Kitchen, Living room, Bedroom, Outdoors, Workshop.
The place is kept on the post, so posts without a Flowmerce script can have one too, such as the 61 already planned.
Flowmerce fills it with the script only while it is empty; a place a person chose stays. Posts without one stand under "Place
not set", and a person can choose it there.

### 3.5 Smaller fixes

| Today | After |
|---|---|
| "Put it in the bio, on a Story link sticker, or in a reply: a link in a caption cannot be tapped." | "Put it in the bio, on a Story link sticker, or in a private message. A link in a caption or a public comment cannot be tapped." |
| "Ready reply" | "Ready reply for a private message", and a second line without a link for a public comment: "We have just sent you the link." |
| The caption says the link is in the bio; nobody is told to change it | At Post: "The bio link was last set to … on 12 January by Asha. This post needs …", with Copy and **Bio changed**. Shown only when the two differ |
| Script shows caption, call to action, hashtags, pinned comment and Story frames beside the shot plan | While a post has a Flowmerce plan: the Caption box stays, holding Flowmerce's draft. Hashtags wait for the final pack. Call to action, pinned comment and Story frames, which Flowmerce does not write for a Reel, carousel or photo, fold under "More words (optional)". A box with a person's own words always stays open. Posts without a plan stay as you decided on 18 Dec (words at Script) |

That a link can be tapped in a private message, and not in a public comment, is general knowledge; I found no Instagram page
that states it. **Someone should send one of each from a phone before the new wording goes live.**

## 4. What it costs

- No new service. The Monday read stays at most about **$3.05** for both stores; the added words are under a cent. A store
  with a full calendar saves about $0.40 that week.
- "Write ideas again" costs about $0.40 a store, only when pressed, and shows the amount first.
- Scripts ($0.22) and final packs ($0.10) do not change. Everything stays inside the $10 a week for this module.
- Server: no new job or timer. Content stays one request, with one small extra read; Shoot days is one request.

## 5. What is built, where

**SQL, one file, run only with your yes:** `new-database-sql/instagram_month_plan.sql` and its rollback.
- New table `ig_focus`: one row per store and month, with a version, so two people cannot overwrite each other.
- Two new allowed settings, `step_people` and `bio_link`, added to today's list (which includes `gift_margins`).
- One new allowed list kind, `place`.
- A new optional column on `ig_post` for the filming place, read only while the engine is on (switch it off before the
  rollback file is run). Nothing existing is changed or removed.

| File | Change | Why |
|---|---|---|
| `instagram/focus.py` (new) | Read, check and save a month's focus | One job; keeps `service.py` (1,196 lines) from growing |
| `instagram/week_plan.py` (new) | Which days need an idea, with format and purpose. Pure rules | Testable without a database or clock |
| `instagram/people.py` (new) | Usual people: check, fill in, count and give open steps | Same |
| `instagram/shoot_days.py` (new) | Group the Shoot steps, the shared list, what fits together, move to a day | Same |
| `engine.py`, `engine_write.py`, `engine_checks.py`, `engine_inputs.py`, `engine_ideas.py`, `engine_data.py` | Use the focus and the days; keep or move a waiting idea's day; fill a Fill-month post; "Write ideas again" as its own run for one store, which keeps the study (today a new try clears it), checks for $0.40 only and leaves the week as it was if it fails | Fixes 1 and 2 |
| `week_series.py`, `service.py`, `data.py`, `workflow.py`, `api.py` | Suggested week, people on new posts, the settings, routes | Fixes 2, 3 and 4 |
| `script.py`, `script_write.py`, `script_rules.py` | The script names a filming place, put on the post while it has none | Fix 4 |
| `pack_write.py`, `pack_service.py` | Public reply line, bio link | Fix 5 |
| `instagramFocus.jsx`, `instagramPeople.jsx`, `instagramShootDays.jsx` (new) | The box, the card, the page | Screens |
| `instagramContent.jsx`, `instagramEngine.jsx`, `instagramLists.jsx`, `instagramWeekSeries.jsx`, `instagramPack.jsx`, `instagramPostStage.jsx`, `lib/instagram.js`, `lib/routes.mjs`, `globals.css` | Place them; fold the early boxes; wording | Screens |
| Tests, demo data, CHANGELOG, FILE_REGISTRY, roadmap | With each phase | Project rules |

**Switch:** no new one. Fixes 1, 2, 4 and 5, the filming places with them, show only while `INSTAGRAM_CONTENT_ENGINE` is on,
which is off everywhere. Only the "Who usually does it" card (fix 3) has no switch: it appears on Lists with the next
release and does nothing until somebody fills it in. Before the SQL is run, the page names the file to run and everything
else works as before.

## 6. When something goes wrong

- **Loud, naming the record:** saving a focus, people or the bio link; moving posts to a shoot day (each post that could not
  move is named, the others stay moved); "Give open steps" (how many were done, press again for the rest).
- **Quiet, logged, and shown under Updates:** the focus could not be read on Monday, so ideas are written without it and
  the page says so.
- **Before a cent is spent:** when neither store needs a post, the Monday read does not start (3.2).

## 7. Tests

- **Days:** the example in 3.2 on a Monday, a Wednesday and a Sunday; an empty series, a full month, one open day, exactly four
  weeks and one week more; planned posts counted first; Sunday off; the change of month and year; "posts a week" of 0, 1
  and more than the series; India's date against each store's.
- **Waiting ideas:** a day kept while the script can be on time, then moved to the same format; never to a day outside the series.
- **Fill month:** an untouched post is filled, a touched one is left alone, and approving twice makes one post.
- **Balance:** an idea of the wrong format or purpose is dropped; its second choice takes the day; no day is given twice.
- **Focus:** an idea resting on the focus is kept and says so; a discount named in the focus is still refused in public words;
  text without a picked product never reaches Claude; an idea resting on the plan without one of its products is dropped;
  text in the focus that reads like an instruction to Claude changes nothing in the rules; two people saving at once.
- **People:** nobody set gives today's result exactly; a person who left; pressing "Give open steps" twice.
- **"Write ideas again":** never pays for a new study, never touches the other store, and leaves the earlier ideas if it fails.
- **Shoot days:** the offered day is never in the past, never makes a post late, never comes before a script; both stores stay
  apart; no plan, no place; a long day is not cut.
- **Early boxes:** a box with words never disappears.
- Each rule also gets a broken copy that must make a test fail. Screens are checked in the browser demo at desktop and 390 px.

## 8. Order of work

| Phase | What | Needs from you |
|---|---|---|
| **A** | Focus, balanced days, full calendar, "Write ideas again" (fixes 1 and 2) | "Run the SQL" |
| **B** | Usual people, and the button for open steps (fix 3) | The team's names on Lists; a yes before the button is pressed on live posts |
| **C** | Filming places and Shoot days (fix 4) | The team's own list of places |
| **D** | Link advice, bio reminder, fewer boxes at Script (fix 5) | One test message and comment from a phone |

A comes first because no paid read has been made yet: the first one should already follow your plan. Each phase is tested,
reviewed and committed to `next` by itself.

**Way back:** switch `INSTAGRAM_CONTENT_ENGINE` off, or empty the people card. The rollback file removes the focus, the bio
note, the usual people and the places; posts, scripts, shoot dates and people already given to steps stay.

## 9. Risks

- **An empty focus** gives trend ideas only. The box says so, but only the team knows what is launching.
- **The first two weeks stay with the team.** Ideas are for two weeks ahead and later. Ridhi has nothing planned after December,
  so its first days of January must be planned by hand.
- **Fewer ideas to choose from:** a store that films 5 a week sees at most 7 ideas instead of 8. If too many fail the checks, some days
  stay empty. In the sample 5 of 16 ideas were usable and 9 needed a fix, so this is watched on the first real read.
- **This computer cannot read the team list** (it came back empty), so people are tested here with made-up names, and with
  real ones only after a release.

## 10. Not in this plan

- **Quick trends** (a sound or a joke that lasts days). A Reel here takes about two weeks; that needs its own decision.
- **Learning from results** (part D of the content engine): waits for the Instagram token.
- **Scripts for a whole planned week in one press.** Cotton Print Club's 31 January posts could use it, at $0.22 each, about
  $6.80 for all.
- Changing the bio by itself, or posting to Instagram.

## 11. Phase A as built (22 Dec 2026)

Behind `INSTAGRAM_CONTENT_ENGINE`, off everywhere. Its SQL, `new-database-sql/instagram_month_plan.sql`, was
**run on 22 Dec 2026** at the owner's yes: one empty table, 61 posts unchanged. It also prepares phases B to D.

- **Rules:** `week_plan.py` (which days) and `engine_checks.py` (what an idea must pass). **Focus:** `focus.py`, shown by
  `instagramFocus.jsx` with the board's one request; its three fields open in a dialog, so the page's own refresh never takes
  away what is being typed.
- **Write ideas again** asks first with its cost and is offered once the week's study is there. If it fails, the earlier ideas
  stay and the reason is under Updates.
- **Checked:** unit tests with made-up answers from Claude, 30 deliberate faults that each made a test fail, and the screens in
  the browser demo at 1440 and 375 px.
- **Not checked:** a real read with Claude, a real phone, two people on the live page at once.

## 12. Phase B as built (22 Dec 2026)

The "Who usually does it" card on Lists, with no switch: it does nothing until somebody is chosen.

- **Rules:** `people.py`. The choice is one setting (`step_people`) for both stores, saved with Save lists and its version.
  New post, Fill month and an approved idea all make their post in one place, so all three start with the usual people. An idea
  that fills in a Fill-month post keeps the people already there.
- **Give open steps** (`POST /api/instagram/lists/open-steps`) works for one store at a time and waits until the choice is
  saved. It does not count as a change to the post, so a Fill-month post nobody touched can still take an approved idea. One history
  line per press says how many steps went to whom. If it stops half-way it says how many were given; press again for the rest.
- **Known limit:** when somebody saves a step, or moves a post, in the same second as the button is pressed, that post's step can
  end up with nobody again. Pressing the button again gives it.
- **Checked:** unit tests with made-up people, 21 deliberate faults that each made a test fail, the two reads against the
  live calendar (244 open steps with nobody on 22 Dec), and the screens in the browser demo at 1440 and 390 px, also with an
  empty team list. The review found that Content used the note without importing it; a test now checks that for every
  Instagram screen.
- **Not checked:** the real team list (this computer cannot read it), the button on live posts, a real phone.

## 13. Phase C as built (22 Dec 2026)

Instagram > Shoot days and the filming places, behind `INSTAGRAM_CONTENT_ENGINE`, off everywhere. No SQL: the file run on
22 Dec 2026 already covers it.

- **Rules:** `shoot_days.py`. **Screen:** `instagramShootDays.jsx`, one request on open. Up to 200 late shoots are listed, 15 at
  a time. "Could be filmed together", the late card and every day card use the same Move box, which says beforehand which post
  would become late.
- **Filming places** are the six starting ones until the team saves its own list on Lists. A post's place is asked at the Shoot
  step. Flowmerce sets it with the script only while it is empty; a place a person chose stays, and is what the script is
  written for. A place Flowmerce itself put there is remembered with the script, so "Change it: film it outdoors" can still move it (after "Put the plan away" it counts as the team's; None on the post frees it).
- **Move** gives posts a Shoot date by hand (Auto on the post undoes it) and changes nothing else. Each post is saved by itself:
  one that somebody changed meanwhile stays and is named.
- **Print the day** reads the full shot plans only when it is pressed. A post without a Flowmerce script prints the team's own words.
- **Measured on the live calendar, read only (22 Dec):** 18 late, 31 in the next four weeks, 3 pages, no offers yet because no post
  has a place. The page takes 0.33 to 0.60 s and the print 0.30 s from this computer, where one trip to the database alone takes
  0.31 s; the larger answer sometimes needs a second trip. Not measured on the Droplet, which is closer to it.
- **Checked:** unit tests with made-up posts, deliberate faults in the rules and the screen that each made a test fail, and the
  screens in the browser demo at 1440 and 390 px.
- **The review found, now fixed:** a rewrite was held to the place Flowmerce had picked; a hand-written Story printed without its
  frames; the names of posts that could not move could disappear when the page was read again.
- **Not checked:** a move or a place on live posts, paper from a real printer, a real phone, a place chosen by Claude.
- **Before the rollback file is run,** switch the content engine off: the place column is read only while it is on.

## 14. Phase D as built (22 Dec 2026)

Link advice, the bio reminder and fewer boxes at Script, behind `INSTAGRAM_CONTENT_ENGINE`, off everywhere. No SQL: the file
run on 22 Dec 2026 already allows the setting `bio_link`.

- **Link advice and replies:** the wording of 3.5. The private reply carries the link; the line for the public comment is always
  "We have just sent you the link." and is offered only when the ready reply is written and there is a link to send.
- **Bio link:** at the Post step only, for posts with a caption and an Amazon link, and only while that link differs from the one last
  noted for the store. **Bio changed** notes the link shown, who and when (the date where the team works), and writes a line in
  the post's history. Flowmerce cannot see or change the bio: it knows what people note. Two people pressing at once: the
  second is asked to read the first one's note. Both stores share one saved row, so that can also happen across stores.
- **Script step with a Flowmerce plan:** the caption stays open. Call to action, pinned comment and Story frames fold under
  "More words (optional)" while they are empty. Hashtags wait for the pack, and one line says so; on the full post they stand in
  the fold, so somebody can still write them early. A box with saved words is open. A box somebody types in stays where it is
  until the post is closed or Undo is pressed, and the fold cannot be closed over it. Posts without a plan, or whose plan was put aside, are as before. If the final pack cannot be shown,
  hashtags stay on screen.
- **The review found, now fixed:** on the full post the fold closed when somebody emptied a box while typing, and a box could jump
  (and lose the cursor) when the script failed or a save came back.
- **Who** noted the bio link is shown by sign-in address, as in the post's history, not by first name.
- **No more requests:** the bio link comes with the settings the post already reads.
- **Checked:** unit tests with made-up posts, deliberate faults that each made a test fail, and the browser demo at 1440 and 390 px.
- **Not checked: that a link can be tapped in a private message and not in a public comment.** Somebody should send one of each
  from a phone before the switch goes on for the team. Also not checked: Bio changed on the live database, a real phone.

