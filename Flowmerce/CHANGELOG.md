# Changelog

Format: newest first. Types: Added, Changed, Fixed, Removed, Architecture.

## 2027-01-02 (Waiting updates gathered in one version)

### Changed
- The finished work of 29-31 Dec (Creative Strategist, Instagram, Team, SEO & Blog access) joined with the live version in
  one commit (owner, 2 Jan 2027). Where CRO differed, the live CRO pages were kept.
- Not in it: the new Ads > Audiences page and the shorter CRO menu; internal reports and plans, because this repository is public.
- Way back: revert the commit. Not released.

## 2027-01-01 (CRO > Products and Customer interest: one thing at a time)

### Changed
- Products has four tabs: What to do (product groups and the pages to fix first), Refunds and prices, Bought together, All products.
  Same single request. Pressing a group opens its products.
- Plain names: Best sellers (Stars), Seen, not bought (Leaky), Slow sellers (Dead weight). The server's keys stay.
- A range too short for the product groups shows one button, "Show last 28 days".
- Bought together: ideas on top; matching designs, pairs and sets of three are one line each until opened.
- Customer interest has tabs: Push these, Send more visitors, Fix the page, We don't sell, All figures. Each line is a bar that opens to its
  figures: share of pieces sold against the 4 weeks before, or sold per 1,000 views against the whole store. The dates are said once.
- Nothing misleads while data is short: no rise or fall while weeks are missing, All products says how many days its views cover, and a part
  of the website shows no 0 while a report is not read. A part with two or more problems shows their money together again.
- Text on both pages and on the Action plan's tabs is 15 px or more. Way back: revert the change. No SQL, no setting, no server change.

### Fixed
- Price bands: the headings stand over their own columns when there is no conversion rate, and each share stands beside its bar, not on it.

## 2027-01-01 (CRO > Action plan: two short lists, filters and tabs)

### Changed
- Every problem is one line (title, one reason, money or "Ask manager"); pressing it opens its steps and buttons.
- "What to do now" is "Quick fixes": the first three show, and every payment alert; the rest behind "Show more".
- "Do these first" and the six parts are one list, "Most extra sales", with filters: Top 5 and the six parts with their number of proven problems. A problem shows once.
- Tabs: To do, Claude's ideas (his plan and the store notes), Results ("Did our fixes work?" and the morning brief), History.
- Results asks for its data when it is opened, so the page's first request reads three things, not five. In Results a failed read is said, not hidden.
- Way back: revert the change. No SQL, no setting, no server change.

### Removed
- The six tiles (`firstPlace`, `DECISIONS_OPEN`). A part's money total shows when that part is chosen and has two or more problems.

## 2026-12-31 (CRO > Action plan: six buckets by part of the website)

### Fixed
- An empty bucket says "Nothing open" also when only the ads check could not run (no Meta ad account set); the notice above still names it.
  It says "Not all data read" only when a report of the store is missing.
- `finish` in `modules/cro/priority.py` states the type of its cards: GitHub installs the newest mypy (2.5.0), which failed the release check
  that 2.4.1 passed here. Nothing on the page changes.

### Added
- Below "Do these first": Home page, Category pages, Product pages, Cart and checkout, Search and Whole store (manager's yes). Each says how
  many proven problems it has and their likely extra sales; pressing one shows its problems, smaller ones and ideas. The one worth the most is open first.
- Each card in the first five names its part of the website. The server decides it (`place` in `modules/cro/priority.py`).

### Changed
- The buckets replace the filters All / Fix / Promote / Test / Overdue / No owner. Overdue cards are still named above the list, now with their part, and counted on their bucket.
- Way back: revert the change. No SQL, no setting, no new request.

## 2026-12-31 (CRO > Action plan: "Do these first", the five that bring the most)

### Added
- "Do these first" on the Action plan: at most five actions, most extra sales first, each with one plain line of why, the likely extra sales
  and how sure it is (owner). When one is fixed or ignored the next moves up. The rest is under "Show smaller ones".
- `modules/cro/priority.py`: the rules for money, proof and order. A gap must be bigger than chance would give (2 standard errors, 5 expected orders).

### Changed
- Money on a card is extra sales only, for half of the gap. "Send more traffic" cards carried sales already made; they carry no figure now.
- A page whose orders are worth more (quilts) is judged on sales per visit, so it need not sell as often as the store.
- A collection and its weak product pages are one card; so are a landing page and a product page of the same product.
- The seven ideas from other brands stand under "Ideas to try", and what was read on Ridhi's pages is no longer said about Cotton Print Club.
- Not in the list any more: private custom orders, payments without a name, searches for a past season. Pages for a past season are never first.
- The morning brief and Claude's plan read the same figures. Claude no longer gets the other brands' ideas as findings.

### Removed
- The four tiles and "Together about" on the Action plan (they added up overlapping estimates), `recommendations.rank`, `total_open_impact`.
- Way back: revert the change. No SQL, no setting, no extra Claude run.

## 2026-12-31 (CRO > Action plan: Ignore with a note, and History)

### Added
- Every card on the Action plan (What to do now, Claude's plan, All actions) can be ignored with a reason and a note, except the two payment
  alerts (owner, after the manager's review). "Not now" comes back after 30 days; other reasons stay hidden until opened again.
- History, beside To do: what was fixed or ignored, with the day, who, the reason, the note and "Open again".
- Claude reads the ignored cards with their notes each time it writes a plan and is told not to suggest them again. Who ignored them is not sent. It also reads which
  of its own actions were fixed.
- An ignored "What to do now" card shows again when it names another problem (an ignored old code does not hide the next one).

### Changed
- Fixed cards leave the list and move to History; "Marked as fixed" and the "Done / ignored" filter are gone.
- Claude's actions have a Fixed button. Folded cards show the title, one line and the money; effort, confidence and target are inside
  ("Low confidence" stays in sight).
- Reasons are kept in the app's own settings table (`modules/cro/set_aside.py`): no SQL, no setting, no extra Claude run. Way back: revert the
  change; cards already marked keep their status.

## 2026-12-31 (Creative Strategist: new lines for the weak ones on Google, switched off)

### Added
- **Write new lines** on Creative > Google (owner, 31 Dec 2026; part 5, step 3 of `docs/plans/creative-next-ads.md`), one
  button per ad, behind the page's own `CREATIVE_GOOGLE`, **off everywhere**. Claude writes two choices for every weak
  line of the ad, to copy into Google Ads; Flowmerce changes nothing there.
- Checked in code: a line that is too long or already in the ad is thrown away; one with an unconfirmed claim, a sale
  that is over, or an offer or price that is not the live one is shown with its problem and without Copy.
- Paid only when pressed: about $0.10 an ad (an estimate), inside the $3 a week a brand of the brief words. The lines
  are kept, so the same ones are not paid for twice. No SQL, no new switch, no extra request when the page opens. Not
  run with Claude yet.
- Way back: remove `CREATIVE_GOOGLE` and restart, or revert the commit. In `next`, not released.

## 2026-12-31 (Creative Strategist: the Google ads' own lines, switched off)

### Added
- **Creative > Google** (owner, 31 Dec 2026; part 5, step 2 of `docs/plans/creative-next-ads.md`), behind
  `CREATIVE_GOOGLE`, **off everywhere**: which headlines and descriptions of the Google ads are worth replacing, which
  sell best, every line beside the others of its ad, which ones Google added by itself; pictures and videos listed
  below, without advice. One request when it opens. It shows costs, so people with only My creatives do not see it.
- The Ads job reads those lines once a day, behind `ADS_GOOGLE_ASSETS`, **off everywhere**: four questions to Google a
  day for Ridhi, free of charge, reading only. Cotton Print Club has no Google Ads account; its page says so.
- `new-database-sql/ads_google_assets.sql` makes their own table (rollback beside it); run by the owner on
  31 Dec 2026. No Claude call.
- Way back: remove the two switches and restart; the rollback file drops the table. In `next`, not released.

## 2026-12-31 (Creative Strategist: a monthly study of outside trends, switched off)

### Added
- Part 3 B of `docs/plans/creative-next-ads.md` (owner, 31 Dec 2026: once a month, at most $3), behind
  `CREATIVE_TREND_STUDY`, **off everywhere**. Once a month Claude searches the web for what people in the US do and buy
  for the home, and how table linen, quilt and bedding brands advertise; only findings proven on their page are kept. The
  AI pack and the weekly plan may rest a fresh idea on one, still at most two each, with its link and quoted words.
- The $3 is checked before each step and counts failed tries, a step cut off midway with its expected cost; blogs are
  kept first; the study has its own line, "Outside trends study", in the list of what used Claude. A search that was paid
  for is not paid again.
- No SQL to run and no new request when a page opens. Needs `CREATIVE_FRESH_IDEAS`. Switching it on starts a paid study
  of about $2, and the next on the 1st. No study was run for this build.

### Changed
- The checks that prove a finding moved from Instagram's content engine to `seo/services/market_study.py`; Instagram
  works as before.
- Way back: remove `CREATIVE_TREND_STUDY` and restart, or revert the commit; saved ideas stay. In `next`, not released.

## 2026-12-31 (Instagram: an Editing prompts box)

### Added
- Instagram, every post: an **Editing prompts** box in the Editing section (owner, 31 Dec 2026: "Add the box"), first
  above Audio and Alt text: one prompt for each 3-second shot of a reel or slide of a carousel, at most 10,000
  characters. Until now they had no box and sat in the Shot list. A plain box the team types in; the paid Edit brief
  (`INSTAGRAM_EDIT_BRIEF`) is separate and unchanged. The box stops at its limit,
  so a longer paste is cut there (watch the counter); the server refuses a longer text and saves nothing.
- With the final pack on, an empty box is only in Open full post; once it holds prompts the small panel at Editing shows
  it too. The Edit brief reads the Shot list and Notes, not this box.
- `new-database-sql/instagram_edit_prompts.sql` adds the column. Run it BEFORE this code is used, locally or on the
  Droplet: without it no post opens.
- Way back: revert the commit first, then run `instagram_edit_prompts_rollback.sql`. Not released.

## 2026-12-31 (Team: Delete person; Full means the whole job in SEO & Blog and Creative)

### Added
- Settings → Team: **Delete** beside every person (owner, 31 Dec 2026), for owners and admins. The person is signed out
  at once, cannot sign in again and leaves the list; their email can be added again as a new person. Nobody deletes the
  owner, themself or the last active admin. The database never drops a sign-in row, so the row stays with only their
  name (no email, password or role) and past work, "Made by" on ads included, still shows it. No SQL to run.

### Changed
- **Full on SEO & Blog approves and publishes** (owner, 31 Dec 2026): approve, request changes, authorize, reject and
  retry, their own blogs included. Typing PUBLISH and the server's live-publishing switch stay. The rule that a second
  person must authorize is gone. The Claude budget, brand settings and Settings stay with owners and admins.
- Creative Strategist's weekly agent is switched by people with **Full on Creative Strategist**; it asked for Full on
  SEO & Blog before.
- Way back: revert the commit. People deleted meanwhile stay switched off; add them again as new. Not released.

## 2026-12-31 (Instagram: reels of 21 seconds in 3-second shots)

### Changed
- With `INSTAGRAM_DAY_PLAN` on (owner's plan of 30 Dec 2026; "Update both", 31 Dec): a script is asked for a Reel of 21
  seconds in 7 shots of 3 seconds (was 15 to 18 seconds) and a carousel of 5 slides (was 4 or 5), unless the team asks
  otherwise. The edit brief offers and starts on "About 21 s" in place of 17 (21.6 s at 100 beats a minute; never under 21). It
  still cuts to the music, faster than 3 seconds a shot.
- Step dates are not code: they are the days on Instagram > Lists, which the live server reads too. The three-day flow (Idea 2,
  Script 1, Shoot 1, the rest 0, for Reel and Carousel) was saved there on 31 Dec at the owner's yes; no calendar date moved.
- Way back: revert the commit; no stored brief had 17 seconds. Not released.

## 2026-12-31 (Creative Strategist: fresh ideas in the AI pack and the weekly plan, switched off)

### Added
- Part 3 A of `docs/plans/creative-next-ads.md` (owner, 31 Dec 2026: "at most 2 fresh ideas each, no competitor ads"), behind
  `CREATIVE_FRESH_IDEAS`, **off everywhere**. The AI pack and the weekly plan may each hold up to two ideas our own ads have
  not tested. Each rests on an occasion 35 to 21 days away, a product that sells most by units, or the season; it is marked
  "Fresh: not tested yet" and says why now, also on To make and the brief. An idea naming a source it was not given is
  dropped. The AI pack shows "What Claude was given" and what could not be read. No new Claude call, no SQL.

### Changed
- The weekly plan says "in 1 day" and "1 product tagged for it" (this one shows with the switch off too).
- Way back: remove `CREATIVE_FRESH_IDEAS` and restart, or revert the commit; saved ideas stay. In `next`, not released.

## 2026-12-31 (Creative Strategist: "Fix this ad" on Winners and To make, switched off)

### Added
- Step 2 of part 2 of `docs/plans/creative-next-ads.md` (owner, 31 Dec 2026: "Accept all, build step 2"), behind
  `CREATIVE_FIX_ADS`, **off everywhere**. Winners says on each card whether to keep, fix or stop remaking the ad, what it is
  lacking, the winner to learn from and the first change, with "Make the fix" and the results To fix and Stop. To make
  suggests up to ten fixes, the brief says why the ad is remade, and the weekly plan hears of up to eight. No money on
  To make or the brief. No SQL, no Claude call of its own.
- On a phone the chosen result on Winners scrolls into view (this one shows with the switch off too).

### Changed
- "Not the ad" is said only when chance does not explain the few sales: 9 ads at Ridhi and 7 at Cotton Print Club over
  90 days, from 44 and 17.
- Way back: remove `CREATIVE_FIX_ADS` and restart, or revert the commit. In `next`, not released.

## 2026-12-31 (Creative Strategist: the rules of "Fix this ad", switched off, no screen yet)

### Added
- Step 1 of part 2 of `docs/plans/creative-next-ads.md` (owner, 31 Dec 2026: "Approve step 1"), behind `CREATIVE_FIX_ADS`,
  **off everywhere**: for every ad on Winners that had a fair test, whether to keep, fix or stop remaking it, what it is
  lacking beside the usual, the winner to learn from and the changes to try first. The server works it out; **no screen
  shows it yet**. No Claude call, no SQL, no new request or database read when Winners opens.
- Tests that hold My creatives' answers as they were.
- A dry run over both brands' last 90 days, reading only (plan, section 5.6). Its open numbers wait for the owner.
- Way back: remove `CREATIVE_FIX_ADS` and restart, or revert the commit. In `next`, not released.

## 2026-12-30 (CRO: less text on every page, same design)

### Changed
- Every CRO page shows fewer words (owner, 30 Dec 2026, after the managers' meeting: "less text, understood in 5 seconds"). Cards,
  charts, order, colours and buttons are as before. Repeated subtitles are gone; method notes and definitions moved behind the info mark.
- Action plan: each card under "What to do now" shows its reason in one sentence, with the rest under "How to do it". The actions in
  Claude's plan and in the ranked list all start folded (the first one stood open before), and their numbers are in a fold.
- Homepage ideas, Site health, Page clicks and Customer interest: shorter lines ("Views 51% (was 35%) · Sold 51% (was 38%)").
- The chosen days are said once, on the date button (exact dates on hover and inside the picker). A page says dates again only when
  its figures cover other days, for example when today is not complete yet. "Today is still running" stays.
- Overview > Orders: the colour key and block size are behind the info mark, and the day letters now stand under their own columns
  (they were set wider than the columns).
- Overview > Best hours to sell is a graph (owner): one bar per hour, green above, yellow around and red below the average (dashed
  line), with the best and the worst time in two boxes above it, and All days, Mon–Fri or Sat–Sun. It replaces the weekday by hour
  grid; same request and figures.
- "Do not add a new discount for now" says the result first (sales per visit now and before), then the discounts given.
- Kept on the page: Claude's whole plan summary (it warns there about too few orders), "Manager must say yes first", "Do this first", "not checked since", errors and missing-data notices.
  Same requests and figures; no SQL, no setting. Way back: revert the change.

## 2026-12-30 (Sidebar: only the menu scrolls)

### Fixed
- The Flowmerce logo at the top and Settings with the account at the bottom stay in place; only Home and the modules scroll
  (owner, 30 Dec 2026). The whole sidebar scrolled as one before, so a long menu pushed the logo off the screen.
- The cross no longer shows on computers, where it had nothing to close. On tablets and phones it closes the menu as before.
- On phones the browser's own bar no longer covers the bottom of the sidebar. Styles only. Way back: revert the change.

## 2026-12-30 (CRO > Overview: a clean Shopper journey)

### Changed
- The Shopper journey starts with the answer in one line ("Out of 100 visitors, 6 add to cart and about 3 buy. Biggest loss: ...").
  Every box has the same four lines, so counts, bars and notes line up; one bar colour, and red only on the step that loses the most.
- Every loss reads "N left". The Impressions box is dashed (it is before the store) and its bar shows its real share, where it was
  always full. The Google and Meta split is behind the title's info mark; the box still says so when a source is late or not read.
- Under 100 visits the line gives the real counts. On a narrow card the boxes go two by two. Home's small journey looks as before.
  Same requests and figures; no SQL, no setting. Way back: revert the change.

## 2026-12-29 (Instagram: Edit and Remove, the Work page, props with India stock; switched off)

### Added
- Behind `INSTAGRAM_WORK_PAGE`, **off everywhere** (owner, 29 Dec 2026: "Build all three"; plan
  `docs/plans/instagram-work-page.md`). It needs `INSTAGRAM_CALENDAR`, costs nothing and asks no AI.
  - **Edit and Remove** on every post (Work, Content, the calendar's cards and list) and open idea. Edit changes a post's
    title, date, time, format and purpose. Remove asks once and hides (archives); **Calendar > Removed** brings posts
    back, and ideas come back from Archived.
  - **Work in place of Today**, at the same address: each step as a task in plain words, "Collect the props" on the
    working day before each shoot, and buttons for one kind of work at a time. The props task has no Done button: nothing
    stores one, and the shoot takes its place on its day.
  - **Props and stock**: the post's props and products with their India stock and its date, on Work and, when pressed, on
    Shoot days. Sizes that are not in the stock copy are said to be missing, never counted as 0.
    Products that a post's shot plan adds are listed too.
- `new-database-sql/instagram_prop_stock.sql` and its rollback: a read-only view over the India stock copy of 14 Nov 2026.
  Run on 31 Dec 2026 (owner: "Run the stock SQL"); without it the lists say "India stock is not connected yet".
- Way back: bring back the posts you want (Calendar > Removed), then switch off; Today returns. Or revert the commit. Not
  released.

## 2026-12-29 (Creative Strategist: a test plan on every card and its result, switched off)

### Added
- Part 4 of `docs/plans/creative-next-ads.md` (owner, 29 Dec 2026: "Approve the list"), behind `CREATIVE_TEST_PLAN`,
  **off everywhere**. It needs `CREATIVE_TO_MAKE`, makes no Claude call and changes nothing in Meta.
  - **Test plan** on every To make card: what is tested and when the first answer comes. People with Creative Strategist
    access also see where to test, the budget a day, and the Ads rule in use in words with the team's own numbers.
  - **The test** on a Live card: "Testing: earliest answer on (date)", "Passed its test", "Did not pass", "Winner",
    "Unclear" or "Too early", and the changed thing beside the original ("Opening: 31% stay; the original 18%"). All
    copies of the new ad are added up. Spend, purchases and ROAS go only to Creative Strategist access.
  - **The lesson is kept**: once a day, after the first Meta read, the result is stored on the card; a new answer writes
    one line in its history, and the weekly plan and the AI pack are given the last ten. An answer stays; it changes
    only when the ad becomes a winner.
  - **Words are approved** only by somebody with Creative Strategist access, and never by the person who owns the card at that
    moment.
- `new-database-sql/creative_card_result.sql` and its rollback: two optional columns on the cards. Run by the
  owner on 31 Dec 2026, both columns checked through the app. Before it was run,
  a card's page works its result out when opened, the board shows none and no lesson is kept.
- Way back: remove `CREATIVE_TEST_PLAN` and restart, or revert the commit. In `next`, not released.

## 2026-12-29 (Creative briefs: the sale row is now the "Live offer version")

### Changed
- Video briefs and Static briefs (owner, 29 Dec 2026: "Rename it"): the first row of every ad made for the Black Friday
  sale was named "Christmas version (the sale it was made for is over)", out of date once Christmas had passed. It now
  reads **"Live offer version (the sale it was made for is over)"**, which is what the row asks for: the same ad with
  the old sale lines replaced by the live offer. Only the name changed (`SALE_OVER_LABEL` in
  `creative/version_briefs.py`): the row's type ("christmas"), file code (X, as in CR396-X), order, stored status and
  words are as before, Claude's drafting never saw the name, and To make still never suggests the row. Comments that
  used the old name were updated in `board.py`, `brief_winners.py`, `versions.py` and `creativeVersions.jsx`. Two new
  tests pin the name on both pages and that no row is named after Christmas. No switch, no SQL, nothing stored
  changes. In `next`, not released: the live pages show the old name until the next release. Way back: revert the
  commit.

## 2026-12-29 (Creative Strategist: plan for the next ads to make)

### Added
- `docs/plans/creative-next-ads.md` (owner, 29 Dec 2026: "Write the full plan"): a plan for the module's five gaps, in the
  owner's order: switch on the built pages for the team; "Fix this ad" (keep, fix or stop, what an ad is lacking, the
  winner to learn from, the one change); fresh ideas from occasions, best-sellers, the season, logged competitor ads and a
  paid weekly study of outside trends; a test plan on every card with the result on the Live card; Google creatives.
  Eleven decisions wait for the owner (its section 3). **Plan only: nothing is built, switched on, run or spent.** The
  reviewer sent it back four times and passed the fifth read. Way back: revert the commit.

### Changed
- The same plan now records the owner's two decisions on part 1 (29 Dec 2026). Decision 1: Winners, To make, the tag
  details, faded ads and the Video briefs and Static briefs pages all go live in one restart (the briefs pages were
  left off on 14 Dec; with them Claude drafts a version's words on a press, at most $3 a week a brand); makers get My
  creatives at Full, managers Creative Strategist at Full, the media buyer My creatives at Full beside Creative
  Strategist at View. Decision 2: for the first week anybody with My creatives at Full may approve a card's words;
  the manager-only rule comes with the first part that is built. Nine decisions remained.
- Eight of those nine are taken (owner, 29 Dec 2026): 3 fixes show on Winners and To make; 4 free rules before any paid
  picture reading; 6 an ad is live 21 days before an occasion, briefed 35 days before; 7 fresh ideas may cover Christmas
  and Black Friday from 35 to 21 days before, old ads still get no Christmas version; 8 budget and sales show only to people
  with Creative Strategist access; 9 the media buyer's test rule
  (its live setting is still to be added); 10 yes to the one read-only Google check when part 5 starts; 11 order 4, 2, 3,
  5. Decision 5 (budget of the outside study) waits for the spending by module. Nothing is built.
  Way back: revert the commit.
- **Part 1 switched on at the live server on 29 Dec 2026** by the owner: `CREATIVE_WINNERS`, `CREATIVE_TO_MAKE`,
  `CREATIVE_TAG_DETAILS`, `CREATIVE_FADED` and `CREATIVE_VERSION_BRIEFS` added to its settings file (backup
  `.env.before-creative-pages-<date>`), Flowmerce restarted on the same version, health page 200. Read-only check
  the same day, signed in as the owner: Winners, To make, Ad tags and the two briefs pages open for both brands with no
  errors (a page's own requests: 0.3 to 2.0 s on first open, under 0.9 s on second). Found: the live offer is not filled
  in on Ads > Rules, so no static words can be drafted; the briefs pages still called one row a "Christmas version"
  (renamed the same day, entry above).
  Still to do: the first paid press of Draft words, the first card and the access in Settings > Team. Way back: copy the backup
  over the settings file and restart; cards stay stored.

## 2026-12-29 (Instagram: the 2-day carousel and the 3-day Reel, step B; behind INSTAGRAM_DAY_PLAN, off)

Owner, 29 Dec 2026: "Write the plan file, then build step B behind a switch that stays off". Plan:
`docs/plans/instagram-day-plan.md`.

### Added
- `INSTAGRAM_DAY_PLAN` (off; needs `INSTAGRAM_CALENDAR`). While it is on:
  - **Step dates count working days.** A step's date is so many working days before the post's last working day, so a
    Monday Reel has its idea on Friday and its shoot on Saturday, not both on Saturday. Dates already saved do not change; a new
    post, a moved post and "Auto" on a step use the new count.
  - **The writers know who we write for**: women of 50 to 65 in the United States, and others over 35, who pay more for
    things that are well made. Ideas, scripts and the final pack carry the line; "luxury" and "premium" stay forbidden
    words. "No AI pictures" becomes "shoot it if it can be shot; AI only from the product's real photos, with Instagram's
    AI label on" (owner's choice of 29 Dec: in-house first). Today's count of a month's AI-made posts, with its marks
    above 5% and above 10%, is as it was: taking it out is the owner's to decide.
  - **Picture prompts on a carousel**: a folded section, one prompt a slide for Higgsfield or Google Gemini, put together
    by Flowmerce from the saved Script, Shot list and products, with the product photos to attach. Each carries the two
    fixed rules of every AI picture of ours (only our products, copied exactly; real photography). No product, no prompt.
    It says to shoot first, and to tick "AI-made media" and switch Instagram's AI label on. Nothing here hides AI.
    A slide that names a product the shop has no photo of, or more than three products, gets no prompt and says why; a
    product left out for want of a photo is named. No prompt says the title of a post product whose photo is not
    attached: a Shot list written for the whole carousel that names one is left out of that slide's prompt, with a note.
    The prompts are read again after every save of the post.
  - **A 17-second Reel**: the edit brief offers "About 17 s" (16.8 s at 100 beats a minute) and starts on it, and a
    finished brief has **Copy for Higgsfield**: the same checked shots, words and music as a prompt for its footage editor,
    with every time in seconds (a phone clip may not be at 30 frames a second) and without what only a person can do
    (choosing a track, licences, consent), which stays in the editor's brief.
    A script written for a Reel is 15 to 18 seconds and 5 to 7 shots; a carousel is 4 or 5 slides.
  - **Suggest a time**, beside a post's time: the two busiest hours of that weekday at the store over the last 28 days
    (CRO's own visits-by-hour read, kept 5 minutes), and "Use" to put the start of them in the time box.
- `GET /api/instagram/posts/{id}/picture-prompts` and `GET /api/instagram/best-time`: asked only when the section is
  opened or the button pressed. Opening a post asks for nothing more.

### Changed
- `week_series.steps_on_time` takes the step dates it is given, so the weekly series and a post count days the same way.
- `brief_rules.grid` accepts 17 seconds; the edit brief offers it only while the switch is on.

Nothing new is paid: no AI is asked, no SQL, no key, no timer. Flowmerce does not post or schedule on Instagram.
Not checked: Higgsfield with a real reel, or a picture made from a prompt. Checked on the real data, read only, with the
switch on for one run: a suggested time for both stores (1.7 s the first time, kept after that) and the picture prompts
(0.07 s; all 8 carousels of 30 Dec to 12 Jan answer "choose the post's products first"). Way back: take
`INSTAGRAM_DAY_PLAN` out and restart, or revert the commit.

## 2026-12-29 (Shipping: from day 4 a known problem is listed by its age)

### Changed
- An order with a known problem (a carrier or Amazon problem, customer pickup, not shipped by Amazon, a fix needed in Shopify)
  is in Yellow at 4-5 days and Orange at 6-8 (owner, 29 Dec 2026), as it is in Critical from 9 since 28 Dec. Needs checks holds
  0-3 days only. Tracking missing and Invalid tracking still come first.
- Yellow and Orange rows name the problem, as Critical rows do. Today's triage, Hand checks and their figures still have these
  orders; the Overview card counts "orange or yellow with a known problem" and "customs or carrier hold, 0-3 days".
- Home's Delivery problems counts every order on the hand-check list, so these orders stay in it; customs and carrier holds,
  left out before, are now counted too. Its to-do list names the problem ("Customs paperwork needed"), not the section.
- Analytics' "What to do today" counts known problems whatever their age, and no longer calls carrier, customs and pickup
  problems a fix in Shopify. The Shipments file (Export CSV) has a new last column, `known_problem`.
- No SQL, no setting. Way back: revert the commit.

## 2026-12-28 (Instagram: its own folder of brand guides)

### Added
- `INSTAGRAM_GUIDES_DIR`: Instagram's writers read the brand guides from a folder of their own (owner, 28 Dec 2026), so on the live
  server the blogs and Creative go on exactly as they are. Empty = the shared guides, as today. No SQL. Way back: remove the
  setting and restart.

## 2026-12-28 (Shipping: 9+ day orders with a known problem are Critical)

### Changed
- An order 9+ days on the clock is now in Critical even when the carrier or Amazon reports a problem, it waits for customer
  pickup, or it needs a fix in Shopify (owner, 28 Dec 2026). Before, it stayed in Needs checks and was missing from the
  Critical count. Needs checks keeps those orders under 9 days. Tracking missing and Invalid tracking still come first.
- An order with one Critical parcel is listed whole in Critical, also when another of its parcels needs a check.
- The Critical list names the problem on the row (for example "Waiting for customer pickup"). Today's triage and Hand checks
  still list these orders with their next step.
- The "Hand checks" figures (Analytics, Overview) count what the list shows: Critical orders with a known problem,
  and customs or carrier holds under 9 days, included.
- Follows from the same rule: Value at risk, the Home figures and the escalation CSV count these orders too.
  No SQL, no setting. Way back: revert the commit.

## 2026-12-25 (CRO > Page attention for someone who knows nothing about it)

### Changed
- Page attention starts with the answer in one sentence ("4 pages need a look: visitors click, then come straight back" or
  "Nothing to fix"), then three plain questions with their answers, then the pages to check with what to do (owner, 25 Dec 2026).
- All pages are in one table of four columns, busiest first; scroll, time, code errors and the days before open under a page's name.
  "Quick backs", "Rage clicks" and "Dead clicks" are now said in plain words; Clarity's names stay behind the info marks.

### Added
- A page is set beside the pages like it (product lists with product lists, product pages with product pages) and named only when it
  is clearly worse, by more than chance and at least 5 points. Before, a page with 26 counted visits could top the list by luck.
- `/api/cro/page-attention` also gives `kind`, `beside`, `totals` and `totals_before`. Same one request and stored rows; no SQL,
  no setting. Way back: revert the commit.

## 2026-12-25 (CRO: calendar and "Compare to" on four pages)

### Added
- Drop points, Page attention, Visitor journey and Page clicks have the shared calendar and "Compare to" (owner, 25 Dec 2026).
  They open as before: yesterday against the 28 days before, 7 days, 28 days, and 28 days ending two days ago. Limits: Page
  attention from 7 Dec 2026 (Clarity's first day) and 31 days, Page clicks 92 days ending two days ago (GA4 settles late).
- Drop points: other days than the 28 before are called "before", not "normal". Visitor journey shows each figure with the
  earlier one ("▲ from 3.1%", grey: not tested for chance). Page clicks shows "was 7.1%", and "Too little data" when no page has
  enough views, where it said no page was weak.
- `/api/cro/journey/product` (GA4's step alone, as it can take half a minute; the page does not wait for it),
  `/api/cro/journey?part=before` and `/api/cro/page-clicks/before`. `cro/kept.py` keeps the few latest answers for picked dates.

### Changed
- `/api/cro/journey` answers for the range asked; without a stored read of exactly those days it reads Shopify now. "Week by
  week" and "Changes we made" keep their own days. No SQL, no setting, no new background job. Way back: revert the commit.

## 2026-12-25 (CRO > Drop points reads in 5 seconds)

### Changed
- The step cards start with the answer in one sentence ("Biggest drop: only 34 of 79 carts reached checkout"), and each card says
  its % in counts. "Usual" is now "normal", explained above the cards with its dates (owner, 25 Dec 2026).
- "As usual" is now "No clear change": the old words also covered big differences on too few visits to be sure of.
- A picked page's Why card gives its verdict as a sentence, the question each tool answers, and Now beside Normal. Text is 16px
  or more and grows with the browser's own text size. Same figures, rules and requests; no SQL or setting. Way back: revert the commit.

## 2026-12-25 (Tests: Instagram > Sales keeps its own day)

### Fixed
- Three Instagram > Sales tests failed from 25 Dec 2026: their orders are of 18 Dec, but the routes counted the last 7 days from
  the real clock. The tests now set the day themselves. Tests only; the app is unchanged.

## 2026-12-25 (CRO > Site health: the phone tap card reads in 5 seconds)

### Changed
- "Why taps are slow on phones" is now "Our phone pages react slowly" (or "fast enough"): three big figures (ours, Google's limit,
  competitors faster than us), then up to four steps in the order to do them: Remove, Keep only one, Keep but load later,
  Change a setting (owner, 25 Dec 2026: "anyone ... can understand in 5 sec"). Text is 16px or more and grows with
  the browser's own text size. "How to do it" holds one box per fix (do this, where, who, found on), each said once. Same checks, figures and Action plan cards; no new request, SQL or setting.
- `/api/cro/site-health`: each tap reason also carries `names` (what was found), `ms` and `page`. A script
  address without a file name (CPC's Google Ads tag) is called by its tool; it showed no name before. Way back: revert the commit.

## 2026-12-24 (Shipping > Send to Amazon: how often stock is read)

### Fixed
- The page said Amazon stock is "updated every 5 minutes"; it is read every 6 hours, and the page now says so (owner, 24 Dec
  2026). Words only. A test compares them with the stock job's own schedule. Way back: revert the commit.

## 2026-12-24 (Instagram: a gift round has one next button instead of 20 date boxes)

### Changed
- A gift round shows one line (Shortlisted, Contacted, Agreed, Gift sent, Posted, Closed) and the button for what comes next, with
  the message to copy and an Undo (owner, 24 Dec 2026). A press fills in today's date. The 20 dates are kept as they were and
  are folded under "Fix a date". No switch, no SQL. Way back: revert the commit; dates already filled in stay.
- Saving the link to a creator's post also dates Posted, when it has no date yet.

### Added
- Flowmerce fills in the arrival date of a gift from Amazon's own delivery date, in the 5-minute gift job (one more small read a
  round; needs `INSTAGRAM_GIFT_AMAZON`). A date or a Skipped tick already there is never changed.

## 2026-12-24 (Instagram: Google Gemini writes the script)

### Added
- **Write the script** on a post, by Google Gemini (owner, 24 Dec 2026; `docs/plans/instagram-gemini-script.md`), behind
  `INSTAGRAM_GEMINI_SCRIPT` (off): script, camera angles, voice and on-screen words, shot by shot, as plain text in the post's own
  boxes. At most $10 a week on Google. It does not need the content engine. Not yet tried with the real Google service.

### Changed
- The Shot list a script fills has a line each for Camera, Movement, Product and Light under every shot (was one long line).
- A post's boxes on its panel are as tall as their words (they were one line high).

## 2026-12-23 (Shipping > Send to Amazon: every open order is listed)

### Fixed
- Send to Amazon lists every open order of the last 60 days. It read only the newest 400 of both brands together, so on All it
  reached back about 10 days and left out about 420 of 810, five of them ready for Amazon. A safety limit of 6,000 stays, with
  its note in Updates. Amazon's orders and stock are read in an order without ties, so no row is missed between pages, and
  the page warns when either reaches the limit. Release it together with the entry below, never alone. No SQL. Way back: revert the commit.

## 2026-12-23 (Shipping > Send to Amazon: the page opens faster)

### Fixed
- Send to Amazon compared every open order with every Amazon order of the last 60 days (389 x 3,923 on live), about 14 of the
  18 seconds the page took. The Amazon orders are now filed by order number once and looked up. The matching rule and the
  Send are unchanged. No SQL. Way back: revert the commit.

## 2026-12-23 (Shipping > Send to Amazon: refunded orders, addresses in the log)

### Fixed
- Send to Amazon no longer offers or sends a refunded, partly refunded or voided order (owner's rule of 5 Dec 2026). The list
  still showed partly refunded ones, and the last check before a send did not ask Shopify about refunds at all.
- When Amazon refuses an order, the log and the audit history keep only Amazon's status and code: its text can repeat the
  customer's address. The person sending still reads the full reason. No SQL. Way back: revert the commit.

## 2026-12-23 (Home: the shopper journey moves to the bottom)

### Changed
- Home: the shopper journey is the last card, just above "Show more", instead of under the day strip, and uses the fonts of
  Home's other tiles (owner, 23 Dec 2026). Same figures and links; CRO > Overview is unchanged. Way back: revert the commit.

## 2026-12-22 (The live copy's own code comes into this repository)

### Added
- `frontend/src/lib/base.js` (`withBase`, `stripBase`) and its use in every hand-written address, with `NEXT_PUBLIC_BASE_PATH`
  in `next.config.mjs` and the `Dockerfile`. The live app is served under `/flowmerce`; until now this was only in
  ravikumar7357/ridhi-apps, so links written here broke on live and every release was merged by hand. Not set (this
  computer): nothing changes.
- Shipping > Send to Amazon, as live since 18 Dec 2026 (its own entry below, ridhi-apps PR 446). **A send is a real order with
  Amazon's fee.** On by default in the code, because the same code goes live; `SHIPPING_MCF_SEND=off` is set in this
  computer's `.env`. The Gift orders guard (`check_write`) is unchanged. The tests blank both stores' Amazon logins.
- `frontend/tests/base-path.test.mjs`: fails when an address is written by hand without `withBase` (not one
  that arrives in data).

### Fixed
- The top search's results and My tasks open the right page with "open in new tab" on live (they left out `/flowmerce`).
- Small text on phones is 13 px again and table headings 12.5 px (owner, 11 Dec 2026): an older 12 px rule further down
  `globals.css` won here, not on live.

Stays only in ridhi-apps: `droplet/` and `docs/operations/hosting-droplet-path.md`. Its leftovers of the removed GitHub Pages demo go
at the next release. No SQL. Way back: revert the commit; remove `SHIPPING_MCF_SEND=off` from `.env` only if sending from here is wanted.

## 2026-12-22 (Claude: an answer that breaks off is never asked for twice)

### Fixed
- Newer versions of Claude's library report a line that drops while Claude is answering as a failed connection, which
  Flowmerce sends again: a blog or web-search request could have been paid for twice, and the message was wrong. Found by
  GitHub's check of the release (library 2.24; this computer has 2.9). `claude.finished` now tells it apart for every call:
  "The connection to Claude broke off", never sent again by itself. No switch, no SQL. Undo: revert the commit.
- One type named in `creative/video_details.py` for the newer type checker (mypy 2.5). Nothing runs differently.

## 2026-12-22 (Instagram posts: bio reminder, link advice, fewer boxes at Script; INSTAGRAM_CONTENT_ENGINE, off)

### Added
- **Bio link** at the Post step (owner, 22 Dec 2026: "Build phase D"; `docs/plans/instagram-content-planner-fixes.md`, 3.5): what the
  store's bio link was last set to, when and by whom, and the link this post needs, with Copy and **Bio changed**. Shown only
  while the two differ. Flowmerce cannot see or change the bio itself.
- A second ready reply without a link, for the public comment: "We have just sent you the link."

### Changed
- The link advice says private message, not "a reply": a link in a caption or a public comment cannot be tapped.
- While a post has a Flowmerce plan, the Script step keeps the caption open, folds the empty call to action, pinned comment and
  Story frames under "More words (optional)", and leaves the hashtags to the final pack. A box with words is always on screen.
  Posts without a plan are as before.

No SQL (`bio_link` in `ig_setting` is allowed since `instagram_month_plan.sql`, run 22 Dec 2026), no new paid call, no request
more. Not checked: that a link can be tapped in a private message and not in a comment (try one of each from a phone before
switching on), Bio changed on the live database, a real phone. Way back: switch the engine off (it is off everywhere) or revert
the commit.

## 2026-12-22 (Instagram > Shoot days and filming places; INSTAGRAM_CONTENT_ENGINE, off)

### Added
- **Instagram > Shoot days** (owner, 22 Dec 2026: "Build phase C"; `docs/plans/instagram-content-planner-fixes.md`, 3.4): late
  shoots first, then one card a day for the next four weeks with one list of what to have ready (each store's products apart)
  and the posts place by place. The day is the date of the post's Shoot step, so nothing new is kept up to date. A post whose
  script is not ready is grey with the reason.
- **Could be filmed together**: posts of one place at most 7 days apart, with the earliest of their days. Moving posts says
  which would become late, and names every post that could not be moved.
- **Print the day**: the list and every shot plan.
- **Filming places** on Lists, six to start with. The place is chosen on the post, on Shoot days, or by Flowmerce with the script
  while it is empty.

### Changed
- The settings and the lists of the Instagram pages are read at the same time instead of one after the other.

One request when the page opens: 0.33 to 0.60 s from this computer, of which one trip to the database is 0.31 s. No SQL, no new
paid call. Not checked: a move on live posts, a real printer, a real phone. Way back: switch the engine off (it is off
everywhere) or revert the commit; moved shoot dates and chosen places stay on the posts.

## 2026-12-22 (Instagram > Lists: who usually does each step)

### Added
- **Who usually does it** on Instagram > Lists (owner, 22 Dec 2026: "Build phase B";
  `docs/plans/instagram-content-planner-fixes.md`, 3.3): one person for each of the six steps, per store, saved with Save lists.
- Every new post starts with them: from New post, Fill month and an approved idea. The person can be changed on the post as before.
- **Give open steps to these people** counts first, then asks. It only gives steps that are To do, have nobody and belong to
  a post that is not archived. A second press changes nothing, and a person chosen meanwhile is never replaced.
- Someone who left the team is named on Lists and gets no new work. If the team list cannot be read, new posts are made without
  people and Updates says so.

No switch: it does nothing until somebody is chosen. Stored in `ig_setting` (`step_people`), allowed since
`instagram_month_plan.sql` was run on 22 Dec 2026. No page makes another request when it opens.
Not checked: the real team list (this computer cannot read it), a real phone, the button on live posts. Way back: set every
step to "Nobody yet" and save; people already given to steps stay.

## 2026-12-22 (Creative Strategist > To make: the Idea column suggests only ads that won themselves)

### Fixed
- The Idea column picked winners by adding up every ad with the same code, so it suggested ads that had not won (owner,
  22 Dec 2026, seen on CR13 and CR58). It now shows the ad of that code that did win (CR13), or suggests nothing when none
  did (CR58). An ad the media buyer picked by hand stays. The Video and Static briefs are unchanged.
- A card no longer starts with words the team saved for another ad of the same code: it takes them only when
  every ad of the code is a copy of that ad, or the brief page shows it or a copy. Way back: revert the commit; no stored data changes.

## 2026-12-22 (Creative Strategist > To make: an ad that has not won is no longer called a winner)

### Fixed
- A new version of an ad always said "A winning ad: change one thing and keep the rest", also when the ad had lost (owner,
  22 Dec 2026, seen on CR94). It now says "This ad has not won: change one thing and see if it sells better" unless the
  ad won over its life or over the last 30 days (10 or more purchases at the winning ROAS), its copies added up as on
  Winners. The first seconds say "the ad's", not "the winner's". A card already on the board keeps the brief it was started
  with. Way back: revert the commit; no stored data changes.

## 2026-12-22 (Creative Strategist > Winners: faded ads; CREATIVE_FADED, off)

### Added
- **Faded** on Winners (owner, 22 Dec 2026: "Approve as listed"): a losing ad that had 10 or more purchases before the chosen
  dates, at break-even or better with its copies counted together, is marked Faded instead of Loser, says what it sold before,
  and has its own filter. Measured on the last 30 days: 4 of Ridhi's 35 losers and 2 of CPC's 19 had faded.
- The idea prompts and the weekly agent are told which losing ads faded, to suggest a fresh version instead of avoiding the
  idea. When the earlier sales cannot be read, Claude's work goes on without them and the log says why.

The winner and loser rule is unchanged. The earlier sales are a second request, sent once the cards show: 1.0 to 1.5 s for
Ridhi and 0.7 s for CPC the first time, then kept 5 minutes; the page makes 2 requests of its own. No paid call, no table.

### Fixed
- The Creative tests no longer read `CREATIVE_VIDEO_DETAILS`, `CREATIVE_FOOTAGE` or `CREATIVE_REVIEWS` from this computer's `.env`.

Not checked: a real phone, a real Claude answer. Way back: switch `CREATIVE_FADED` off; nothing is stored.

## 2026-12-22 (Instagram content engine: the month's focus and balanced days; behind INSTAGRAM_CONTENT_ENGINE, off)

### Added
- **Month's focus** on Instagram > Content (owner, 22 Dec 2026: "Approve as recommended, build phase A";
  `docs/plans/instagram-content-planner-fixes.md`, 3.1): what each store has coming, up to 10 products to push and how many
  posts the team films a week. An idea may rest on it only when it shows one of those products.
- **Write ideas again** for one store, from the study already paid for that week: about $0.40, asked first. Ideas somebody
  changed stay, and so do the other store's.
- **Start with a suggested week** on Lists, for a store without a weekly series. Stored only by Save lists.
- `new-database-sql/instagram_month_plan.sql` (table `ig_focus`; it also prepares phases B to D) and its rollback. Run
  on the ERP database 22 Dec 2026 (owner): 61 posts unchanged.

### Changed
- Ideas are written for named days of the store's weekly series, two to four weeks ahead, as many as the team can film,
  instead of a loose list of 8. A store that is fully planned gets none and the page says why; if neither needs any, nothing is
  read or spent.
- A waiting idea keeps its day while its script can be on time, then moves to the next open day of its format. Without one its
  card says "Too late for this day".
- Approving an idea on a day where Fill month put a post nobody touched fills that post in; no second post.
- An idea with a price or discount in it is dropped, and marked in a script or caption: offers stay with people.

Not checked: a real read with Claude, a real phone. Way back: switch `INSTAGRAM_CONTENT_ENGINE` off.

## 2026-12-22 (Instagram: what gifts cost and brought in, part 4 of real gifts; INSTAGRAM_GIFT_RESULTS, off)

### Added
- **Totals on Gift orders** (owner, 22 Dec 2026: "build part 4, the totals and Attribution";
  `docs/plans/instagram-gift-go-live.md`, 2.5 and 2.6): gifts sent in 30, 90 or 365 days, products, Amazon's fees and the worth.
  Costs typed by hand on older rounds stand beside them. A cancelled or never shipped gift counts as nothing; a lost one counts.
- **Each gift's Amazon link.** The round's panel keeps the tagged Attribution link, with Copy Amazon link and Copy number, and
  says when a gift shipped without one.
- **Amazon sales report.** The weekly Attribution file is uploaded for its brand and days. The same days replace the earlier
  report; overlapping days are refused. A name without a gift number can be linked by hand and stays linked.
- **Results by creator**: Amazon sales and own-store code sales apart, minus what the gifts were worth. It says "not yet profit";
  with the owner's percentage per brand it also shows an estimated profit.
- `new-database-sql/instagram_gift_results.sql` and its rollback. Run on the ERP database 22 Dec 2026 (owner).

### Changed
- With the switch on, a round with a gift cost typed by hand asks once, before its gift is sent, whether that is the same gift.
- Forget a creator also deletes their Amazon links and empties their names in the reports; the figures stay.

### Fixed
- People with View access to Instagram, and no Full access to Instagram or Home, still got code sales and typed gift costs on
  Collaborations, a round and a creator. The server now empties them there too, as the owner decided for Instagram money. This
  part has no switch.

Not checked: a real Attribution file (the column names come from the earlier creator app), the SQL on any database, a real phone.
Way back: switch `INSTAGRAM_GIFT_RESULTS` off.

## 2026-12-22 (Instagram content engine part C: final pack, Amazon links, fewer clicks; behind INSTAGRAM_CONTENT_ENGINE, off)

### Added
- **Flowmerce writes the final pack** (owner, 22 Dec 2026: "Build part C"; `docs/plans/instagram-content-engine.md`, section 14):
  caption, at most 5 hashtags, alt text, the mood of the music and a ready reply, each with a Copy button. It never replaces words
  a person wrote; its own stand beside them. About $0.10, at most three a post.
- **Two links instead of five boxes** at Shoot and Editing: the raw clips' folder and the final cut.
- **The Amazon link of a post**: the product's own listing while Amazon has stock, a tagged link somebody pasted, or the brand's
  Amazon store page with the reason.
- `new-database-sql/instagram_final_pack.sql` (tables `ig_pack`, `ig_amazon_link`, view `ig_amazon_listing`) and its rollback. Run
  22 Dec 2026 at the owner's yes: 61 posts unchanged.

### Changed
- With the switch on: saving the final cut closes Idea, Script, Shoot and Editing, and saving the Instagram link closes Post and any
  making step still open. Verification closes only when a person approves or skips it.
- With the switch on: ideas and scripts keep back the money of final packs still owed.

### Fixed
- When one of an Instagram page's side-by-side reads failed, the others went on after the page had answered; the page now waits for them.
  (Found by a test that failed now and then.) No switch.

### Architecture
- `claude_run.py` (one paid Claude write in the background) and `written_row.py` (the row that locks it) are shared by scripts
  and packs; the script works as before.

Not checked: a real Claude pack, a real phone, the SQL on the real database, that each Amazon link opens the right product.
Way back: switch off `INSTAGRAM_CONTENT_ENGINE`; the words stay in the post's boxes.

## 2026-12-22 (Creative > Customer words, redesign step 4 part C; CREATIVE_REVIEWS, off)

### Added
- **Customer words** (owner, 22 Dec 2026: "Approve as listed"; `docs/plans/creative-material.md`). Why people buy, what worries them
  and how they say it, by product type, with how many reviews say it and how many of those were imported.
- Reviews are read from Judge.me when a person asks, at no cost, and kept without the customer's name, email or phone. Claude
  sorts one product type at a time for at most $1, inside the shared Claude limit.
- A To make brief shows the few that fit its product, and Claude's plans and packs get the themes.
- `new-database-sql/creative_reviews.sql` and its rollback: two new tables. Not run yet.

Not checked: Judge.me's real answers (no key yet, and its field names are not documented), a real phone, the SQL on the real
database, a real Claude sorting. Way back: switch `CREATIVE_REVIEWS` off.

## 2026-12-22 (Creative: footage and product facts on a brief, redesign step 4 part B; CREATIVE_FOOTAGE, off)

### Added
- **Footage** (owner, 22 Dec 2026: "Approve as listed"; `docs/plans/creative-material.md`). A To make brief finds pictures and
  videos in Dropbox by name and keeps up to 30 of them as links. The files stay in Dropbox.
- **Product.** A brief can be given a product, and shows its price, sizes, up to 6 store photos and how many were sold in the last
  90 store days. Price, sizes and photos are read from Shopify when a person asks, with the date shown. No spend, no revenue.
- `new-database-sql/creative_footage.sql` and its rollback: four optional columns. Not run yet.

Opening a brief with a product takes about 0.64 s on the local app (0.31 s without): the units are counted from the orders each
time. Not checked: a real phone, the SQL on the real database. Way back: switch `CREATIVE_FOOTAGE` off.

## 2026-12-22 (Creative: what happens in a winner's video, redesign step 4 part A; CREATIVE_VIDEO_DETAILS, off)

### Added
- **What happens in the video** (owner, 22 Dec 2026: "Approve as listed"; `docs/plans/creative-material.md`). From a Winners card
  a person confirms the ad's finished file in Dropbox and presses Read; Google Gemini notes each shot, the words on screen, what
  is said, the music and the opening. At most $0.10 a video and $3 a week. The notes say "not checked" until a person checks them.
- Winners shows the shots on screen where viewers left; a brief shows the original shot by shot; Claude's plans and packs get
  the notes a person checked.
- `new-database-sql/creative_video_details.sql` and its rollback. Run on 22 Dec 2026 (owner: "Run it and switch on"); on locally only.

### Fixed
- Two ads with the same code, but no headline from Meta, no longer share tags unless their names are the same. No switch.

First real video read on 22 Dec 2026 (Ridhi CR420, 23 seconds, 51 s wait, $0.03); its notes were confirmed by the owner. Then Ridhi CR396 ($0.03) and CR493 ($0.02), also confirmed by the owner.
Not checked: a real phone. Way back: switch `CREATIVE_VIDEO_DETAILS` off.

## 2026-12-22 (Shipping: Gift items, part 3 of real gifts; shown with INSTAGRAM_GIFT_AMAZON, off)

### Added
- **Shipping > Shipments > Gift items** (owner, 22 Dec 2026: "build part 3, the Shipping gift items filter";
  `docs/plans/instagram-gift-go-live.md`, 2.4): gifts to creators on their way, with creator, items, state, and each
  parcel's carrier, tracking and last scan. Delivered gifts leave the list. No money and no address is shown.
- Overview > Find an order finds gifts by gift or tracking number, in a table of their own.

### Changed
- Tests now pin that a gift changes no customer list, count, data-source line or analytics figure.

Not checked: a real gift, the real database, a real phone. Way back: switch off `INSTAGRAM_GIFT_AMAZON` (this also stops
Gift orders asking Amazon), or revert this one commit. No SQL.

## 2026-12-22 (Instagram: Edit brief on a Reel, part A; behind INSTAGRAM_EDIT_BRIEF, off)

### Added
- **Edit brief** on a Reel at Shoot, Editing and in the full post (owner, 22 Dec 2026: "Build the button";
  `docs/plans/instagram-edit-brief.md`): a person ticks the raw clips in the post's Dropbox folder, confirms everyone in
  them agreed to be filmed, and gets a frame-by-frame plan with words, music and beat drops to copy, download or print.
- Gemini 3.8 Flash watches the clips and looks closely at their key moments, Claude chooses the shots, Flowmerce works out
  every frame and checks the rules in code. Google's copies are deleted. (A second timing of the key moments by Gemini
  Helium was built and taken out the same day, at the owner's word: the brief asks whoever edits to check them by eye.)
- What is known about a clip is kept, so the same clip is not paid for again. A change is written without Google, at most
  three times. At most about $1.65 a brief; $6 a week each for Google and Claude, and the blogs come first.
- `new-database-sql/instagram_edit_brief.sql` (two new tables) and its rollback. **Run 22 Dec 2026** (owner: "Set it up");
  the switch is on for the owner's computer only, off on the live server.

### Changed
- `claude.py` can be given a limit on the clock for one call; every existing call behaves as before.
- `dropbox.py` can list the videos behind a folder link and pass a file on in pieces. It still changes nothing it reads.

Not checked: a real clip, Google or Claude. The box was opened against the real database. Way back: switch off `INSTAGRAM_EDIT_BRIEF`, or
revert this one commit; `instagram_edit_brief_rollback.sql` removes the tables.

## 2026-12-22 (Instagram content engine part B: script and shot plan; behind INSTAGRAM_CONTENT_ENGINE, off)

### Added
- **Flowmerce writes the script** (owner, 22 Dec 2026: "Build part B"; `docs/plans/instagram-content-engine.md`, section 13): approving
  an idea starts it, or "Write the script" on any post at Idea or Script. Big Idea, theme, three opening lines, and one row a
  shot with seconds, camera, movement, action, product, light, words, voice and sound; what to have ready; a draft caption.
- **Checked before anybody sees it** (seconds, products in that store's catalogue, claims, season, protected names, lengths). A failed
  check goes back once; what is still wrong is marked beside its shot.
- **On the post:** change a shot by hand, ask for a change (two rewrites a post), Good to shoot, earlier versions, a Shoot view for the
  phone, a cut list at Editing, and the plan on Print brief. Content lists the scripts waiting for somebody.
- `new-database-sql/instagram_script.sql` (table `ig_script`; run on the ERP database 22 Dec 2026, owner: "Run the SQL") and its rollback.

### Changed
- While a shot plan counts, the post's Script, Shot list, Voiceover, On-screen text, Props and Story frames boxes are filled from it.
- "Read again" for ideas keeps back the money of scripts still owed; the Claude usage line is called "Instagram content".

### Fixed
- Escape in a dialog over a side panel closed the panel too, on every page; it now closes the dialog only.
- The Instagram tests' made-up database mixed up two reads made at the same moment, so a test failed now and then.

## 2026-12-22 (Creative Strategist > To make, redesign step 3 part B; behind CREATIVE_TO_MAKE, off)

### Added
- **To make** (owner, 22 Dec 2026: "Approve as listed"; `docs/plans/creative-winners-and-to-make.md`): a board from Idea to
  Brief, Making, Review and Live. Idea shows the weekly plan, saved ideas and one next version of each winner; only what
  somebody starts goes further. Open to everyone with My creatives; no money on it.
- **One-page brief** per card: the ad to work from, the one change, the first 3 seconds, words, what they may claim, product
  photos, sizes, owner, due date, note and what was done. Making starts only with an owner, a due date and approved words.
- **Live** by itself when an ad with the version's code is in Meta, or when a person links the new ad.
- **Make a new version** on Winners and **Add to board** on the AI pack. An approved new ad of the weekly plan goes on the board,
  and the weekly plan's task opens the board.
- `new-database-sql/creative_cards.sql` (tables `creative_card`, `creative_card_history`) and its rollback. Run on the live
  database 22 Dec 2026 (owner: "Run it and switch on"); Winners and To make are on locally only.

## 2026-12-22 (Creative Strategist > Winners, redesign step 3 part A; behind CREATIVE_WINNERS, off)

### Added
- **Winners** (owner, 22 Dec 2026: "Approve as listed"; `docs/plans/creative-winners-and-to-make.md`): a picture card per
  creative with purchases, spend, ROAS and cost per purchase, its tags and who checked them, and for videos the quarter
  where viewers left and what to fix. Copies count together. Filters for video or static, and winners, average or losers.

### Changed
- The Creative figures are read from the database side by side instead of one after another (12.6 s to about 3 s on the first
  open for Ridhi), and the list of ads once instead of twice. The figures themselves are the same.

## 2026-12-22 (Instagram > Gift orders: the creator's private address link, part 2; behind INSTAGRAM_GIFT_ADDRESS_LINK, off)

### Added
- **Copy address link** on a gift round (owner, 22 Dec 2026: "build part 2, the private address link";
  `docs/plans/instagram-gift-go-live.md` 2.2): the creator opens a private link, without signing in, and types their own
  delivery address. The round then says Address received and the gift form fills itself. A link works once, for 14 days; New
  link replaces it.
- The received address is encrypted, given only to people who may send gifts, and deleted once Amazon has the gift, on
  Forget, on a new link, or after 30 days.
- `new-database-sql/instagram_gift_address.sql` (run on the ERP database 22 Dec 2026, owner: "Run the SQL") and its rollback.

### Architecture
- ADR 0016: Flowmerce's first page for people outside the team, `/gift-address`, and its two calls.

## 2026-12-22 (Instagram > Gift orders: real gifts through Amazon, part 1; behind two switches, off)

### Added
- **Send gift to Amazon** (owner, 22 Dec 2026: "Approve, build part 1"; `docs/plans/instagram-gift-go-live.md`), behind
  `INSTAGRAM_GIFT_AMAZON` and `INSTAGRAM_GIFT_SEND`: Amazon's stock now, Compare speeds (fee and arrival per speed), a last
  check with the full cost, then one order at Amazon under the gift's own number. The list shows its state, tracking and
  worth (Amazon's listed price plus Amazon's fee); a gift can be cancelled until Amazon packs it.
- **Never sent twice:** a send is claimed first, placed once and never repeated by itself. When Amazon does not answer,
  Flowmerce looks the number up every 5 minutes; only the identical gift can be sent again, under the same number.
- The creator's address and note are encrypted while a gift is being sent, and deleted once Amazon has it, on cancel, or
  after 30 days. The round's Gift sent date is filled in, and taken back on a cancel.
- `new-database-sql/instagram_gift_go_live.sql` (run on the ERP database 22 Dec 2026, owner: "Run the SQL") and its rollback.

### Changed
- Address lines on the gift form are limited to the lengths Amazon already takes from us (name and city 50, lines 60).
- Gift parcels are left out of customers' Amazon parcels in Shipping.
- `cryptography` is now named in the `[seo]` extras.

### Architecture
- ADR 0015: Flowmerce's first writes to Amazon, limited in code to gift numbers.

## 2026-12-22 (Creative Strategist: fix the tags, step 2; behind CREATIVE_TAG_DETAILS, off)

### Added
- **Fix first on Ad tags** (owner, 22 Dec 2026: "Approve as listed"): the 25 creatives with the most spend in the dates
  viewed that no person has checked, then any whose copies have different tags, each with its picture, product search and
  one Save for all copies. The top 25 are about two thirds of each brand's ad spend.
- **Offer and audience** on our own ads, and a **product type** read from the ad's product, name and link in the words of
  Ads; "Not known" when none of them says. Claude is asked for offer and audience too.
- `new-database-sql/creative_tag_details.sql` (two optional columns) and its rollback. Run on 22 Dec 2026 (owner).

### Changed (only while the switch is on)
- **Copies share their tags.** Ads are copies when code, format, product type in the name and headline all match; the code
  alone is not enough, because codes are reused (CR491 is a quilt ad and a tablecloth ad). A person's choice wins over
  Claude's, and a real answer over "other". Claude is asked once per creative, and never for a new copy of a tagged one.
  Claude's answer is never saved over tags a person saved meanwhile. Confirming ads confirms their copies too.
- Known limit: the version briefs (`versions.py`) still read each ad's own tags.
- The season is the day the ad was made in Meta, not the first day in the dates viewed.
- "Other" and untagged ads come last on Insights and get no verdict.
- Way back: remove `CREATIVE_TAG_DETAILS` and restart. Saved tags stay.

## 2026-12-22 (Instagram > Content: this week's ideas, content engine part A)

### Added
- **This week's ideas on Instagram > Content** (owner, 22 Dec 2026: "Yes, build part A"; plan
  `docs/plans/instagram-content-engine.md`), behind `INSTAGRAM_CONTENT_ENGINE`, off everywhere. Every Monday from 8:00
  India time Flowmerce studies US trends and similar brands with Claude's web search and writes 8 ideas a store, each
  with who it is for, why now with its links, our own figure, what similar brands do, how ours differs, real products and
  a free posting day. One press on Approve makes the post, its Idea step done and the reasons in its notes. Change, Add a
  suggestion and Pass (with an optional reason the next read is told) are the other choices. "Read again" asks first,
  with its cost.
- **Nothing unproven reaches the team.** Flowmerce opens every linked page itself; a finding stays only when an exact
  quote and its figures are on that page. An idea is left out when it has no confirmed source or figure of ours, uses a
  product the store does not sell, makes an unconfirmed claim, puts our own sales or search figures in the words to
  film, does not fit the season it posts in, names a protected event or another brand, or repeats an idea or post of
  the last 90 days or of the other store.
- **A failed read does not pay twice.** The confirmed study is stored at once and the next try that week starts from it;
  a read that lost the week to a newer one stops before it writes another idea list.
- `seo/integrations/claude_search.py`: Claude's web search as a helper, limited per call, US location.
- SQL `new-database-sql/instagram_content_engine.sql` (one new table, 12 optional columns on `ig_idea`) and its rollback.
  Run on the live database on 22 Dec 2026 at the owner's yes; the 22 ideas there were unchanged.

### Changed
- The Claude budget counts the web search fee ($0.01 a search) and shows Instagram ideas as a line of its own. The rule
  that keeps money for the blogs is now shared by the Creative agent and Instagram (`agent_budget.check_blogs_first`).
- The retry loop of a Claude call is one helper used by both kinds of call (`claude.with_retries`); it behaves as before.

Way back: switch off `INSTAGRAM_CONTENT_ENGINE` (Content is as before; approved posts stay), or revert this one commit.

## 2026-12-22 (CRO > Homepage ideas: the demo's last read time stands still)

### Fixed
- The demo's "Last read" time moved with the clock on a Tuesday before 17:00 UTC, so the "Check again now" test failed
  on those days only. It is now Tuesday 17:00 UTC, or the day before while Tuesday is not over: the same on every
  request and never later than now. A new test checks every weekday. Demo data only; live CRO figures are unchanged.
  Way back: revert this one commit.

## 2026-12-22 (Creative Strategist: figures you can trust, step 1)

### Changed
- **One winner rule on every Creative page** (owner, 22 Dec 2026: "Approve as listed"; no switch). An ad is judged after
  the test spend on Ads > Rules ($110) and 1,000 impressions; it wins at the winning ROAS on Ads > Rules (2.2) **and** 10
  or more purchases, the number the Briefs ask for; it loses below break-even. Over 30 days Ridhi goes from 43 winners
  to 16 and CPC from 19 to 3. The rules form keeps only minimum impressions and break-even, and links to Ads > Rules for
  the other two; the old saved values stay in `creative_rule`, unused. Code: `service.judging_rule`. The setting
  `CREATIVE_MIN_IMPRESSIONS` is removed: Insights now uses the store's own minimum impressions too.
- **Top winners** lead with the best seller and show each creative once, with its purchases.
- **Hook and hold rate are the media buyer's sheet's everywhere in Creative**, as on the Briefs: hook = watched 25% ÷
  times shown (was 3-second views), hold = real ThruPlays ÷ times shown (was a stand-in: watched 75% ÷ 3-second views).
  Hold shows "—" when ThruPlays were not read for every day. The figures are lower than before; the ads are the same.
- "Hook" on Performance by group is now "Caption opening": it groups the ad's text, not the video's first seconds.

### Fixed
- Picture ads no longer get a hook rate, "Unknown format" is never named best, and a catalogue template
  (`{{product.name}}`) is not an opening.
- Claude's older advice shows its age and is marked out of date (written on the old figures, or over a week old). New
  advice is told to use the figures' currency and no field names. The Claude budget reads "this week", not "today".

No SQL, no stored data changed. Way back: revert this one commit.

## 2026-12-22 (SEO & Blog: Learning improves the blogs without changing their character)

### Fixed
- **Learning reads only what people did** (owner, 22 Dec 2026). Flowmerce's automatic approvals, its quality check and
  Claude's own revisions were counted as the team's choices; they no longer are. A draft's lesson is now what a person
  changed, saved version by saved version.
- **The weekly look recovers from a restart.** A run cut off in the middle blocked that brand's look for good; it is now
  closed as failed and tried again after an hour. Any other unexpected error waits 6 hours, with its cost recorded.
- **Quiet weeks add up:** a week with too few choices is no longer forgotten; its choices count at the next look.
- **Topic ideas nobody picked** are read in the week they turn two weeks old; before, they were never read after the first look.

### Changed
- **The brand's voice wins over every lesson**, and a lesson is guidance, never a template. Lessons that would put the same
  sentence or layout in every blog, or that rest on a single example, are not proposed.
- Learning shows "Check carefully" on lessons suggested before this change and on those quoting set wording.
- A person still approves every lesson. No switch, no SQL. Way back: revert this commit.

## 2026-12-22 (SEO & Blog: fresh pictures instead of repeated ones)

### Added
- **Repeated blog pictures get a different touch** (owner, 22 Dec 2026: keep 7-8 pictures a blog, but Flowmerce should
  notice a repeat and change its look; plan approved with "Build it"), behind `SEO_FRESH_PICTURES` (off everywhere).
  While a blog is being written, a store photo another blog of the brand already shows (or this one shows twice) is replaced by a new picture of
  the same product, made from its real photo with another view, light and setting (at most 3 a blog, each paid for once,
  about $0.13 each plus about $0.04 for Claude's print check). A planned lifestyle scene that repeats a product gets its
  own camera view at no extra cost. The view given is remembered, so the next blog with that product gets another. The
  repeated photo stays in the text until its replacement passed the print check; if that fails or is late, an unused
  store photo of the same kind takes its place, else the original stays. Approved and live blogs are never changed.
  Three real samples (22 Dec 2026): the print check passed the good one and refused two with an invented border and a blank
  patch, so a fresh picture is now told to show only what the product photo shows (`AS_PHOTOGRAPHED`).
  Three columns are added by themselves to the local `article_scenes` table (`replaces_url`, `touch`, `shown_json`); no
  SQL to run. Nothing is paid for a picture that could not be used (the blog went to review, the photo left the text, the
  switch went off, or the print check cannot run). Code: `services/picture_variety.py`. Way back: clear `SEO_FRESH_PICTURES` and restart.

## 2026-12-21 (Instagram > Gift orders, test only)

### Added
- **Instagram > Gift orders, TEST ONLY** (owner, 21 Dec 2026: "Make the page for MCF order ... make it for testing
  first"; plan approved with "Approve as recommended, build it"; `docs/plans/instagram-gift-orders.md`), behind
  `INSTAGRAM_GIFT_ORDERS` (on locally only, needs `INSTAGRAM_CREATOR_WORK`): a Gift orders page after Collaborations
  and a "Send a gift" button on each open round (Full access only). The team picks up to 5 sizes of the round's prints
  (3 of each at most, only sizes Amazon holds by Flowmerce's last stock read), the shipping speed, the packing-slip note
  and a US address; everything is checked as Amazon MCF will check it, the address and the note are then dropped, and
  the order is saved as a test with the store day's number (for example RBP-GIFT-20261221-01, never the creator's name).
  Nothing is sent to Amazon, and the round's Gift sent date is not set; the round's history gets "Test gift order ...
  made, not sent" (and "... cancelled"). New table `flowmerce.ig_gift_order` and view `ig_gift_stock` in
  `new-database-sql/instagram_gift_orders.sql`, run on the ERP database on 21 Dec 2026 at the owner's yes. On a phone
  the list and the sizes are cards. Off: the page and the button disappear and the routes answer 404.

## 2026-12-21 (Instagram > Content and lists of 15)

### Added
- **Instagram > Content** (owner, 21 Dec 2026: "all the pipeline of the content making ... in one tab named Content",
  approved with "Start step 1"; `docs/plans/instagram-content-board.md`), behind `INSTAGRAM_CONTENT_PAGE` (on locally
  only): Ideas, Script, Shoot & edit and Verification as four columns of one board, with the same buttons as their old
  pages. Opening it is one request (`GET /api/instagram/content`, the shared settings read once and the four lists side
  by side); each column pages on its own. The four old sidebar items step aside, and their old links open Content at
  that column. Off: everything as before.

### Changed
- **Every long Instagram list shows 15 rows a page** with Previous / Next (owner, 21 Dec 2026: "break them into 10 or
  15 items"): ideas, work steps, creators and gift rounds are now paged 15 at a time by the server (was 50), and
  Today's groups and creator reminders, the Calendar list view, the Collaborations creator table, a creator's rounds
  and history and a post's history page 15 at a time on screen. No switch; the Feed grid and the Calendar's day cards
  stay as they were.

## 2026-12-21 (Instagram > Sales: sales from our own links)

### Added
- **"Sales from our own links"** on Instagram > Sales (owner, 21 Dec 2026: "Plan a format read", then "Build it now";
  `docs/plans/instagram-look.md`, phase D), behind `INSTAGRAM_NEW_LOOK` (on locally only), read only when opened:
  orders and net sales from our tracked links by post format, and the top 5 links (a post's short name, the bio or
  Story link). Counts orders whose first visit came through a Flowmerce link (utm_source=instagram, utm_medium=social);
  test, cancelled and fully refunded orders left out; money hidden from View only and not added across currencies.
  New read-only view `new-database-sql/instagram_sales_links.sql`, run on the ERP database on 21 Dec 2026 at the
  owner's request ("Run the SQL"): 0 rows, matching `shop_order`, server role only; the card reads in about 0.33 s.
  A read-only count the same day found no order through our links yet, so the card is empty until links are used.

### Undo
- Set `INSTAGRAM_NEW_LOOK` off and restart; to remove the view, run `instagram_sales_links_rollback.sql`; to take the
  code out, revert the commit on `next`.

## 2026-12-21 (Instagram: the Flowmerce look, phase D)

### Added
- **Creators and Collaborations in the new look** (owner, 21 Dec 2026: "Build phase D"; plan
  `docs/plans/instagram-look.md`, 2.5), behind `INSTAGRAM_NEW_LOOK` (on locally only). Creators: each row starts with
  the creator's initials in a ring, warm in the theme's peach and blue once we have sent them a gift, plain otherwise;
  followers with a short bar; engagement with a dot by the owner's cut-offs (good from 2.5%, usual from 1.2%, low
  under); one quiet "Not read yet" where no numbers were typed. Collaborations: the four results as tiles, with posts
  per gift, code orders per post and gift cost per post under them; the money tile says "Not available" when sales
  could not be read; engagement dots on the results table. Sales is unchanged (its tables have no post format).
- The creators list read counts each creator's rounds with a Gift sent date, only while the switch is on (no extra
  request; measured 0.62-0.65 s against 0.63-0.66 s before). A count that does not come back gives a plain ring and a
  log line.

### Undo
- Set `INSTAGRAM_NEW_LOOK` off (or remove it) and restart; to take the code out, revert the commit on `next`.

## 2026-12-21 (Instagram: the Flowmerce look, phase C)

### Added
- **Post preview** on the full post (owner, 21 Dec 2026: "Build phase C"; plan `docs/plans/instagram-look.md`, 2.4),
  behind `INSTAGRAM_NEW_LOOK` (on locally only): a phone-shaped card in a column beside the fields (under them on a
  phone), held in view while they scroll. Feed pictures and carousels are drawn 4:5 and Reels 9:16, in the pillar's
  Lists colour, with the hook and on-screen text on the frame; under it the caption as a follower first sees it (cut at
  the last whole word inside 125 characters, then "more" to read it all), the hashtags and the pinned comment. A Story
  shows its frames one numbered page at a time, with bars at the top. Drawn from the words on screen, typed or saved,
  so it changes as the team types; nothing is read or saved and no picture is shown. No server change.

### Undo
- Set `INSTAGRAM_NEW_LOOK` off (or remove it) and restart; to take the code out, revert the commit on `next`.

## 2026-12-21 (Instagram: the Flowmerce look, phase B)

### Added
- **Calendar, new look** (owner, 21 Dec 2026: "Build phase B"; plan `docs/plans/instagram-look.md`, 2.3), behind
  `INSTAGRAM_NEW_LOOK` with `INSTAGRAM_STAGE_PANEL` (on locally only): each card shows the post's six step dots and a
  larger format icon; one "Filters" button holds purpose, format, pillar, step and person, and each chosen filter
  shows as a chip that clears with one click; "Late only" is a chip; in the current month, past weeks that show nothing
  still open fold into one line ("1-13 Dec: no posts"; "all done" only when every post those days is finished), which
  opens with a click; "This month" shows the feed total and each format as small figures with their icons (a format
  no longer on Lists still counted).
- **Feed**, a third view beside Month and List: the month's feed posts (no Stories) as a profile grid, three across,
  newest first, each tile in its pillar's colour from Lists, with the format icon, title, day and a Late mark; beside it
  each pillar's count (0 included; "No pillar" and "Other pillars" when any, so the counts add up) and how often the
  same format runs twice in a row; the Posts / All work switch is hidden there. A tile opens its post.
  Everything comes from the calendar's one existing request; no server change.

### Undo
- Set `INSTAGRAM_NEW_LOOK` off (or remove it) and restart; to take the code out, revert the commit on `next`.

## 2026-12-21 (Instagram: the Flowmerce look, phase A)

### Added
- **Today's plan** on Instagram > Today (owner, 21 Dec 2026: "Build phase A"; plan `docs/plans/instagram-look.md`):
  a plan card in the Ads style with three figures (Late, Due today, Posts this week) counted from the Today answer
  already loaded, one plain line and a stripe (red while anything is late, amber while something is due today). Late
  shows its 5 most recent until "Show all late".
- Work rows on Today, Scripting, Shoot & edit and Verification show the format's icon, the title, the post's six step
  dots (done, skipped, now, late, to come) and the person as a chip; Done and Skip work as before. A Story icon of its
  own. Behind `INSTAGRAM_NEW_LOOK` (off; on in the local `.env` only). While on, the work lists also read each post's
  steps (step, state, due day): timed locally, no slower than with the switch off.

### Changed
- The format icons are kept in one place (`lib/instagram.js`); the calendar's Story cards show the new Story icon.

### Undo
- Set `INSTAGRAM_NEW_LOOK` off (or remove it) and restart; to take the code out, revert the commit on `next`.

## 2026-12-21 (Instagram switched on at the Droplet)

### Changed
- The owner said "Switch them on": `INSTAGRAM_CALENDAR`, `INSTAGRAM_CREATOR_WORK`, `INSTAGRAM_SALES` and
  `INSTAGRAM_STAGE_PANEL` added to the Droplet's `/opt/flowmerce/.env` and the app restarted (same image, c143d225).
  Checked signed in: Today, Calendar, Ideas, Scripting, Shoot & edit, Verification, Sales, Creators, Collaborations,
  Lists and one post open with no error; nothing saved.

### Undo
- Copy `/opt/flowmerce/.env.bak-20261221-instagram` back over `.env` (or delete the four lines) and restart with
  `sudo /opt/flowmerce/deploy-flowmerce.sh <current tag>`.

## 2026-12-19 (CRO and Home: the shopper journey on top, one Top pages table; Ads: Meta's names)

### Added
- **Home: the shopper journey** under the day strip (owner, 19 Dec 2026: "Haan, banao"; plan
  `docs/plans/cro-overview-home-meta.md`): impressions, sessions, add to cart, checkout and purchases for the period's
  complete days, both stores added on All, with a full funnel link per store. Today shows one line instead, since
  Shopify gives sessions for complete days only. Someone without Ads sees it without Impressions. `GET /api/cro/home-period` carries `journey` and `seen`.
- CRO Overview: "See full funnel" on the journey opens the Conversion tab on the same days.

### Changed
- **CRO Overview:** the shopper journey is first, under the day strip. "Bounce rate" and "Best pages now" are one
  "Top pages" table with Most visited and Best converting. "Revenue per visit" is "Revenue per session".
- "CTR" beside Impressions is "came to store" (also on Drop points): it counts Search and ads together, so it is not
  Ads Manager's CTR.
- **Ads: Meta's names** for the columns and figures (Amount spent, Purchase ROAS, Outbound clicks, Adds to cart,
  Checkouts initiated and the rest). Names only: no calculation, target or rule changed. With a
  Google campaign in the table the columns say Clicks, CTR, CPC and ROAS, true for both. Long headings wrap, so the Campaigns table is no wider than before.

Load: no new request and no new Shopify read. First answers on the local app, before and after: Home yesterday, both
stores (cold) 5.3 s and 5.2 s; Home 7 days, Ridhi 0.55 s and 0.55 s; Home 30 days, both stores 0.62 s and 0.68 s;
landing-bounce 0.61 s and 0.61 s.

Undo: revert the commit. No SQL, no setting.

## 2026-12-18 (Instagram: props, pinned comment, story frames, month counts, a printable brief)

### Added
- **Three boxes on a post** the brands' calendar sheets keep (owner, 18 Dec 2026: "Build as recommended"; plan
  `docs/plans/instagram-calendar-sheet-gaps.md`): Props for the shoot (asked at Shoot), the Pinned comment (written at
  Script, shown at Post; a new Story does not ask for it) and Story frames, a list of at most 10 frames, each with its
  words, sticker and picture (written at Script, shown at Editing, Verification and Post; a Story whose Script is
  skipped is asked for them at Editing). Both post panels show them.
- The brand-rule checks (claims and no order-by wording) also read the pinned comment and each frame's words and
  sticker; props are for the team and are not checked.
- Under the calendar, "This month" adds the counts by format: feed posts, each format on Lists, and Story days (days
  with a Story, per brand). Counted on the server with the month already read: no new request. Counts only, no targets.
- "Print brief" on the full post (calmer panel): the browser prints only the post's brief (or saves it as a PDF).
- `scripts/move_calendar_notes.py`: moves the imported posts' Props, Pinned comment and Story frames out of Notes into
  the boxes. Rehearsal by default; `--write` only at the owner's yes; frames are taken from the calendar files; a line
  the team rewrote, a box already filled or frames the files do not match stay in Notes and are listed; each post is
  saved version-checked with one history line; each post saved is added at once to a backup in `data/undo/` with the
  version its save left (a post refused is not in it), and `--undo` puts Notes back only where nobody changed the post
  since, naming the rest.
- `new-database-sql/instagram_post_extras.sql` (and its rollback): the three columns on `flowmerce.ig_post`.
  **Release gate:** run it before this code reaches any app, the local app included: opening a post and the work lists
  (Today, Scripting, Shoot & edit, Verification) read the new columns. Run on the ERP database 18 Dec 2026 (owner:
  "Run the SQL"); the Droplet reads the same database, so the gate is met.
- The Notes move ran 18 Dec 2026 (owner: "Run the move"): 45 CPC posts, Props 45, Pinned comment 35, Story frames 14,
  none refused, nothing left in Notes. Backup `data/undo/calendar-notes-moved-2026-12-18-122711.json` (kept locally).

### Changed
- `scripts/import_content_calendars.py`: its calendar reader is public (`read_calendars`), so the move reads the same
  files the same way. The CPC December reader keeps each story frame's three parts.

Undo: revert the commit (the columns can stay, or `instagram_post_extras_rollback.sql` removes them once the code is
gone); moved Notes come back with `move_calendar_notes.py --undo <backup> --write`. No switch: the module is already
behind `INSTAGRAM_CALENDAR`.

## 2026-12-18 (Instagram: Stories start without Script; Send back says what to change)

### Added
- **Two workflow rules** (owner, 18 Dec 2026: "Build part C"; plan `docs/plans/instagram-post-panel.md`, phase C,
  decisions 4 and 5), on the server, behind the same `INSTAGRAM_STAGE_PANEL` switch:
  - a new Story, from New post or Fill month, starts with its Script step Skipped (no script, voiceover or caption to
    write); the step keeps its due date, so the team can set it back to To do. Other formats keep all six steps, and
    posts already stored are not changed. Rule `workflow.SKIPPED_AT_START`.
  - Send back from Verification needs a note saying what to change; without one it is refused, naming the post, and
    nothing changes. On screen the button waits for the note ("What to change (needed)").
- `tests/unit/instagram/conftest.py`: every Instagram test starts with the switch off, since the local `.env` is loaded
  into the environment.

Undo: set `INSTAGRAM_STAGE_PANEL` off and restart: Send back takes an empty note again and new Stories get all six
steps. Stories created while it was on keep Script Skipped until the team sets it back. No SQL.

## 2026-12-18 (Instagram: calmer calendar cards)

### Added
- **Calendar cards that say where each post is** (owner, 18 Dec 2026: "Build part B"; plan
  `docs/plans/instagram-post-panel.md`, phase B, decision 3: colour shows the stage). Behind the same
  `INSTAGRAM_STAGE_PANEL` switch. Each card shows the format icon, a short title, the stage word in its colour, the
  initials of who has that step and a red "Late" only when late; the brand dot only on All. Purpose and pillar stay
  filters. A day shows three cards, then "+N more", which opens the rest of that day in place ("Show less" folds it).
  On a phone (760 px or narrower, where the month grid shrinks) the calendar opens as the list, whose rows say what a
  card says; chosen there, the month grid keeps a two-letter stage code (Sh = Shoot) and "Late" on each card, with a
  key under the grid. No new request: the month read already
  carries steps and owners. Rules `cardFacts`, `initials`, `dayCards` in `lib/instagram.js`.

Undo: set `INSTAGRAM_STAGE_PANEL` off and restart: today's purpose-coloured chips (four a day) and list are back,
unchanged (checked in the browser). No SQL.

## 2026-12-18 (Instagram: a post opens on its current stage)

### Added
- **A calmer post panel** (owner, 18 Dec 2026: the side panel was "too much cluttered"; plan
  `docs/plans/instagram-post-panel.md`, phase A, approved with the five recommended decisions). Behind
  `INSTAGRAM_STAGE_PANEL` (off by default; on locally only). A post opens on its current stage: six labelled dots,
  this step's person, due date and Done (Skip under "…", Send back at Verification), the Move to offer while at risk,
  the checks still to read folded to one line, and only that stage's fields (at Shoot: 3 inputs and 9 buttons, against
  34 and 26). Fields follow the format (a Story has no script, voiceover, caption or hashtags), unless they already hold
  words. "Open full post" widens the same panel: every stage as a folding section, every step beside it, then checks
  and history; unsaved words carry across. `components/instagramPostStage.jsx`, rules in `lib/instagram.js`.

### Changed
- `instagramPost.jsx` shares its pieces (draft, save, steps, Send back, warnings, links) with the new panel; with the
  switch off the old panel is unchanged (checked in the browser).

### Fixed
- Send back (old and new panel) keeps the chosen step and the note when the server refuses it, instead of clearing
  them; `useSave` now answers whether the save worked.

Undo: set `INSTAGRAM_STAGE_PANEL` off (or remove it) and restart; nothing is stored differently. No SQL.

## 2026-12-18 (Instagram: replacing the influencer Excel sheets)

### Added
- **Weekly outreach on Instagram > Collaborations** (owner, 18 Dec 2026: "Build items 1 to 3"): per brand and per
  Monday-to-Sunday week, the last eight weeks of outreach (new and returning), agreed, gifts sent, posted and
  conversion, counted from the steps' own dates; replaces the CPC sheet "weekly influencer status". Read only when
  "Show weeks" is pressed, so the page opens with the same requests as before. `instagram/outreach_weeks.py`.
- **Content file link on a gift round**: one box for the Dropbox or Drive link to the creator's content (replaces the
  CPC sheet's "dropbox uploaded" column); https only; Forget clears it. Needs
  `new-database-sql/instagram_content_file.sql` (run on the ERP database 18 Dec 2026 at the owner's "Run the SQL";
  598 rounds read back with the column; undo `instagram_content_file_rollback.sql`).
- **The pillow-cover gift sheet in the past-creators import**: "Copy of Mwc Instagram influence" (CPC) is read with
  its day-first dates (Excel's month-first misreads, such as 12 January for 01-12-2026, are turned back); a link to
  the creator's Reel makes the round Posted. Rehearsal 18 Dec 2026: 30 rounds and 2 creators to add (28 open, 2
  posted); written 18 Dec 2026 at the owner's "Write them" (Flowmerce now 1,884 creators, 628 rounds).

- The weekly card says "Partly counted" if it ever stops at its 2,000-round read limit.
- The import counts a creator in a gift sheet without a status column (the pillow covers) as worked with
  (conditional); on the other sheets the status still decides.

Owner decisions the same day ("Keep out, archive"): addresses, phone numbers and emails stay out of Flowmerce; the
Amazon Creator Connections, partnership-ads and GoAffPro sheets are archived, not built. Undo: revert the commit; run
the content-file rollback SQL only after the revert is live.

## 2026-12-18 (Shipping: Send to Amazon, MCF)

### Added
- Shipping > **Send to Amazon** (owner's request, 18 Dec 2026): open Shopify orders of the last 60 days that Amazon's
  own stock (FBA) can ship, Amazon's price and arrival dates for Standard / Expedited / Priority, sending an order to
  Amazon as a Multi-Channel Fulfillment order, and the tracking of every MCF order. Same rules as the team's Apps
  Script (`Mcf.gs` / `McfTrack.gs`) and the R1 ERP screen: the MCF id is `SHOP-<order>` (`SHOP-<order>-2` after a
  cancelled try), an order ships only from its own store's Amazon account, Amazon's MCF list decides what was sent,
  and late is judged on the US calendar day.
  - Backend `shipping/mcf_send.py`; routes `GET /api/shipping/mcf`, `POST /api/shipping/mcf/preview`,
    `POST /api/shipping/mcf/send`, `GET /api/shipping/mcf/track`. The page makes one request when it opens; prices and
    live tracking load only when asked.
  - Sending creates a real order at Amazon, which charges its fee. It needs `SHIPPING_MCF_SEND` not set to off, the new permission
    `shipping:mcf_send` (administrators only), the order number typed to confirm, and a second tick for an order Amazon
    can ship only part of. One send at a time per order; a repeat, or an open MCF order, is answered "already sent".
    Every send, repeat and failure is audited.
  - The customer's address is read live from Shopify for the send and never stored, logged or shown (only city, state
    and country). Nothing is written to Shopify.
  - `amazon_sp.py` gained `post()` (its only caller is the send).
- Switches, both **ON by default** (owner, 18 Dec 2026: "everything on for now"): `SHIPPING_MCF_PAGE=off` hides the
  page; `SHIPPING_MCF_SEND=off` stops sending (prices and tracking stay). Works on the new database (`flowmerce` schema)
  only.
- Undo: set `SHIPPING_MCF_SEND=off` (no more sends) and `SHIPPING_MCF_PAGE=off` (page leaves the sidebar, reads
  nothing) in the Droplet's `.env` and restart. To
  remove the code, delete `shipping/mcf_send.py`, `frontend/src/components/shippingMcf.jsx`, `frontend/src/lib/mcf.js`
  and their tests, and revert the small edits listed in the file registry.

## 2026-12-18 (Instagram: weekly series and best-sellers)

### Added
- **Weekly series and Fill month** (owner, 18 Dec 2026: "Build both"): Instagram > Lists keeps each brand's fixed week
  (day, series name, format, purpose, pillar, time); the calendar's Fill month shows how many posts a month would get
  and adds them on yes, one Idea-stage post per series on each matching day after today, never twice and never on a
  day that already has a post of that brand (owner: "Skip filled days"). A day too soon for its format's lead times is left out and counted, so no filled
  post is late the day it is made. `instagram/week_series.py`, `instagramWeekSeries.jsx`.
- **Best-sellers on a post**: beside Add product, the brand's top 10 products by units sold (this year, 90 or 30 store
  days; no test, cancelled, fully refunded or re-shipped orders), each with Add; first for Ridhi's 30 Dec story.
  `instagram/best_sellers.py`, `instagramBestSellers.jsx`.
- `new-database-sql/instagram_series_best_sellers.sql` (run on the ERP database 18 Dec 2026 at the owner's "Run the SQL"): allows the `week_series` setting and adds the
  read-only `ig_best_sellers` function. Plan: `docs/plans/instagram-calendar.md` 9.4. Undo: revert the commit, and
  `instagram_series_best_sellers_rollback.sql` once the SQL is run.

## 2026-12-18 (Instagram: the brands' content calendars)

### Added
- **The brands' content calendars go onto Instagram > Calendar** (owner, 18 Dec 2026: "build it including into our
  previous plans"): `modules/instagram/content_calendars.py` reads CPC's December 2026 and January 2027 Content Studio
  pages and Ridhi's December 2026 Notion table, and `scripts/import_content_calendars.py` rehearses (counts) or, with
  `--write` after the owner's yes, adds one post per planned day from today on, with Idea and Script done, CPC's shoot
  dates, two new pillars (Festive and seasonal, Brand story and trust), no order-by wording (the shared list the post
  warnings use) and the blanks flagged. Rehearsal: 61 posts (Ridhi 16, CPC 45; 11 arrive with steps already late). Plan: `docs/plans/instagram-calendar.md`, section 9, with what is still
  missing (weekly series template, story plan per post, pinned comment and props boxes, format counts, daily brief).
  Tests: `tests/unit/instagram/test_content_calendars.py`. Run with `--write` on 18 Dec 2026 at the owner's
  yes ("Write them"): 61 posts, 366 steps and the two pillars are in the calendar; a second run adds nothing. Undo: revert the
  commit; after a `--write`, the SQL in the script's header.

## 2026-12-18 (Back keeps the SEO date range)

### Changed
- **Back and Forward keep the date range chosen on SEO & traffic and the article editor** (owner, 18 Dec 2026:
  "Keep the SEO date range on Back too"), the same way they keep the top-bar brand. Going Back to a step that showed
  another range now shows the range picked last, and that range is written into its address; only a link sets the
  range it names. Files: `frontend/src/lib/address.mjs` (`rangeStep`, `keptRangeStep`), `lib/app.jsx`
  (`useRangeInAddress`), `frontend/tests/address-choices.test.mjs`. Back across a full page load (after a reload)
  still opens what that address names, as a link would. Undo: revert the commit.

## 2026-12-18 (Back keeps the top-bar brand)

### Changed
- **Back and Forward keep the brand chosen in the top bar** (owner, 18 Dec 2026: "keep the top bar brand on Back").
  Going Back to a page that was viewed on another brand now shows it on the brand picked in the top bar, and that
  brand is written into its address; before, Back switched the brand to the one the earlier page was viewed on. Only
  a link (a shared link, an alert) still opens the brand it names. Closing a panel with X follows the same rule, so
  the one-shot "closed with Back" flag is gone. Files: `frontend/src/lib/address.mjs` (`keptBrandStep`),
  `lib/nav.js` (`cameThroughHistory`), `lib/app.jsx` (`useBrandInAddress`), `frontend/tests/address.test.mjs`.

### Fixed
- **Back was not recognised as Back:** Next.js draws the earlier page inside its own Back handler, before the
  listener Flowmerce added on the first page, so every Back arrived looking like a click. `lib/nav.js` now listens as
  soon as it loads. This also makes the step-1 rule work as intended: a Back step without a stored depth counts as the
  first step, so the top bar's Back button never leaves Flowmerce. Undo: revert the commit.

## 2026-12-18 (Filters kept in links)

### Changed
- **Shared links open the same view** (step 2 of the link fix; owner said "go ahead" on the list approved the same
  day). These choices are now in the address, so a copied link opens them and a filter click adds no Back step:
  - Shipping: In production age group and stage (`group`, `stage`; a group or stage the list does not offer shows all),
    the Analytics period (`period=90`), the check type on Overview and Hand checks (`check`), and the open order
    (`order`, `order_brand`): a shared link opens the order, Back or X closes it.
  - CRO > Landing pages: the view, week or month compare, page type and sort (`lp_view`, `lp_by`, `lp_type`, `lp_sort`).
  - Home: the period (`period=7d`).
  - Instagram > Calendar: Posts or All work, Month or List (`show`, `view`).
  - SEO & traffic and the article editor: the top bar's date range (`range=28d`, or `range=custom&from=&to=`); a link's
    range is remembered like a picker click.
  - Files: `frontend/src/lib/address.mjs` (`choiceFrom`, `withChoice`, `rangeFromLink`, `withRange`, `sameRange`),
    `lib/nav.js` (`useQueryChoice`), `lib/app.jsx` (`useRangeInAddress`), `components/Shell.jsx`,
    `components/shippingProduction.jsx`, `views/Shipping.jsx`, `components/croLanding.jsx`, `views/Cro.jsx`,
    `views/Home.jsx`, `components/instagramCalendar.jsx`; new `frontend/tests/address-choices.test.mjs` (15 tests).
    A choice a link names that the list on screen does not offer (an old check type, a page type of the other
    brand, an order brand this sign-in lacks) shows all instead of an empty list (`offeredChoice`).
    No new request, no switch. Undo: revert the commit.

## 2026-12-18 (Instagram: past creators from the outreach sheets)

### Added
- **Past-creators import** (owner, 18 Dec 2026: "Build it"; plan `docs/plans/instagram-creator-suggestions.md`,
  4a): `scripts/import_past_creators.py` turns the team's two outreach workbooks into Instagram creators (handle,
  name, country, followers, likes and comments on a typical post; a creator we worked with is "conditional", the most
  the app allows before the four gates are marked) and gift rounds (one per creator, brand and ship day; Posted from
  the sheet, on the gift date when the sheet has no post date; rounds not still waiting are closed on the import day,
  and their notes say so). Only the named columns are read: phones, emails, home addresses and order ids stay in the
  sheets, and the script prints counts. Discount codes come only from the owner's codes file. It only adds: a
  creator the team has keeps its record, a forgotten creator is never added back. Rehearsal by default; `--write`
  only after the owner's yes; the way back is in the script's header. Rehearsal on 18 Dec: 1,882 creators and 598
  gift rounds to add, 62 still open, 6 with a confirmed code; nothing written yet.

### Changed
- **Collaborations results per creator** show **Engagement** (likes and comments on a typical post ÷ followers) and
  rank by code orders, then posts, then engagement (owner: who brought the most purchases and engagement). The
  period results read up to 2,000 gift rounds in pages of 1,000 (was one read of 500), since a year of past gifts is
  about 600.
- **The past-creators import was run** on the owner's yes (18 Dec 2026: "create this data into the flowmerce schema
  only"; Setu is being closed and its 11 creator gift orders were left there): 1,882 creators and 598 gift rounds
  added to the flowmerce schema, matching the rehearsal; no contact details stored. The year of rounds that
  Collaborations results and Sales read now carries only the columns they use (320 KB instead of 720 KB); the same
  figures. Measured on this computer: Collaborations about 1.2-2.1 s, Sales about 1.2 s, nearly all of it five reads in
  a row at about 0.3 s each from here; the database answers the rounds read in 3 ms.
- **Collaborations reads side by side** (owner, 18 Dec 2026: "yes speed up"): settings, lists, the page of rounds and
  the period's rounds are read at the same time, then the code sales (one read per store, also side by side); the
  period's rounds are read up to today only (a later round changes no count). The side-by-side helper moved from
  Sales to `instagram/side_by_side.py`, shared by both pages and the creator pages' frame. Same figures; on this
  computer Collaborations now takes 0.34 s (Ridhi, 30 days), 0.9 s (90 days) and 1.2 s (365 days; was 1.2, 1.8 and
  2.1 s); what remains at 365 days is the year of rounds' download (320 KB, about 1 s from here).

## 2026-12-18 (Links open the right brand; Back keeps every step)

### Fixed
- **Shared links and Back, every module** (Ads tester review 18 Dec 2026; owner approved the plan as recommended the
  same day). Shared frame only, no Ads file changed, no new request, no switch.
  - A link with `?brand=ridhi`, `?brand=cpc` or `?brand=all` opens that brand (and this browser remembers it, as a
    top-bar click would). The address now always names the brand, so a copied link opens the same brand; the top bar
    stays the only brand switch. Alert links (`/automation?brand=`) and CRO's "Open Experiments" link now work. A
    brand the sign-in may not open is not used: the brand on screen stays and the browser console says why.
  - Moving to another tab from inside a page (Ads Overview to Today or Campaigns, CRO Overview, Shipping "All hand
    checks") is a Back step again; filters still replace the step. Back to a step taken on another brand shows that
    brand again.
  - Closing an Instagram post, creator or round panel goes Back, so the next Back no longer lands on the same list; X
    on a creator's round goes straight to the list, and a top-bar click made while a panel was open stands.
  - Sidebar links name the brand on screen: a click on the page already open adds no Back step, and a link opened in
    a new browser tab keeps the brand.
  - The top bar's Back button no longer leaves Flowmerce when the page was opened from a message or email: it goes to
    the page's parent.
  - Files: new `frontend/src/lib/address.mjs` and `frontend/tests/address.test.mjs` (28 tests); `lib/nav.js`,
    `lib/app.jsx`, `components/Shell.jsx`, `views/Instagram.jsx`, `views/Articles.jsx` (its own `?brand=` tidy-up
    removed). Undo: revert the commit.

## 2026-12-18 (Ads: the owner's answers to the tester review)

### Changed
- **Ads, the owner's answers to the tester review** (owner, 18 Dec 2026: "Go with suggestions";
  `docs/plans/ads-module.md`, "Tester review"). No switch, no SQL, no new outside call.
  - Today: a Stop card wins over an Add card for the same ad. An ad with its own rule gets the losing-ad Stop card
    only when its own rule says Stop.
  - Campaigns / Today: an ABO → CBO move never pauses an ad added in the last 72 hours, and holds its budget raise
    when the campaign's budget changed in the last 72 hours (both counted in real hours from the start or change). A
    proven winner is stopped only after two weak weeks in a row, on Campaigns and on Today's losing-ad card alike;
    one weak week makes it Hold, with the reason.
  - Diagnosis: "proven worse" now holds across the six funnel steps together (fewer false alarms), and findings
    resting on purchases Meta is still filling in are marked **Early**.
  - Checks: a vertical-video "fixed" mark shows the problem again after 30 days without "Read again now".
  - Today's Google cards: "riddhi" counts as Ridhi's own name, so a search for it is never suggested as a negative
    keyword (the one misspelling in a year of Ridhi's search terms; owner: "Add riddhi").
  - Audiences: groups with 1 to 4 sales are marked "few sales"; a line says the lists split the same sales.
  - Overview and the company view: a range that includes today compares its finished days with as many days of the
    comparison, so a half day is never compared with a full one; the tile shows both figures and the comparison's
    dates end on the last day compared ("…, today left out"). In the company view a brand still on its today alone
    adds nothing to the change. The funnel and Campaigns comparisons are unchanged.

## 2026-12-18 (Instagram: phase B plan for suggested creators)

### Added
- **Plan for suggested home-and-living creators** (owner, 18 Dec 2026: "Write the plan", while the Instagram token
  is awaited): `docs/plans/instagram-creator-suggestions.md`. A daily read on the Droplet of the posts that tag us
  and the captions of brands the team watches, through Meta's official access only; at most 60 profiles read and
  20 new suggestions a day; Approve, Not for us, Message and I sent it on Instagram > Creators. Reviewer PASS on
  the second read. Revised the same day after the owner's answers: the system finds creators itself (brands like
  ours, creators they name, a manual check by handle), people who tag us only under the owner's rule, and the
  creators we worked with before analysed for sales and engagement (Work with again). Reviewer PASS again. Waits
  for the owner's list, the token, a read-only token check and the owner's approval; nothing built.

## 2026-12-18 (Instagram > Sales and tracked links, switched off)

### Added
- **Instagram module, part 3, phase A** (owner, 18 Dec 2026: "approve the plan as recommended, build phase A";
  `docs/plans/instagram-sales-and-creator-finder.md`), behind `INSTAGRAM_SALES` (off; works only while
  `INSTAGRAM_CALENDAR` is on). No new access, no outside call, no background job.
  - **Instagram > Sales** (new sidebar page, before Creators): orders and net sales Instagram brought over 7, 30 or 90
    days against the days before, each brand on its own store day. Counted from the buyer's first visit as Shopify
    records it: "Instagram ads" (an Instagram visit tagged as paid) and "Our own Instagram" (posts, bio, stories,
    tagged `utm_source=instagram`/`ig`). Test, cancelled and fully refunded orders are left out; net is total minus
    refunds. Share of all orders, 13 weeks as a chart, and creator-code sales beside the total, never added (they
    may count later-refunded orders). On All the brands are added, with each brand's figure under it; money is
    never added across two currencies. "Where they landed" (top store pages) loads only when opened.
  - **Who sees money** (owner's decision 5): owners, admins and Full access to Instagram or Home. View-only roles get
    orders and shares; the server empties the amounts.
  - **Tracked links**: a card on Lists with each brand's bio and story links (and one with the team's own word),
    and a "Copy tracked link" box on every post, tagged with the post's short name and format. Built on the screen,
    nothing saved; changing the bio is done on Instagram.
  - **Database**: two read-only grouping views, `ig_visit_daily` and `ig_visit_pages`
    (`new-database-sql/instagram_sales.sql`, rollback drops only the views). **Run on the ERP database 18 Dec 2026**
    at the owner's request; the views' 90-day order counts and totals equal `shop_order`'s for both brands, and the
    30-day figures equal a direct count to the cent. One page open reads the visit view once (1 read of 1,000 rows
    for 7/30 days, 2 for 90 days) and the creator codes beside it. Local app, measured 18 Dec (switch on locally
    only): 30 days about 0.45 s; 90 days and "Where they landed" about 1 s, because each read of 1,000 rows is one
    round trip of about 0.3-0.5 s from this computer to the database, run one after another (the database itself
    answers in about 0.1 s). Every stored Instagram referrer is instagram.com, l.instagram.com or www.instagram.com,
    so the host rule misses none (no Android-app addresses).
  - The "Facebook & Instagram shop" line stays hidden until the owner names sales channels 2329312 / 3890849
    (decision 4).

## 2026-12-18 (Ads: fixes from the tester review)

### Fixed
Found by a workflow test of the whole Meta Ads module (owner, 18 Dec 2026: "fix all those which can be done without
my decision"). No switch, no new request when a page opens, no database change. The points that need an owner
decision are listed in `docs/plans/ads-module.md` (Tester review) and were not changed.
- **Meta read problems show.** Overview's account line warns when the last read failed (with Meta's reason), when an
  account was never read, or when Meta figures are more than 3 hours old; an expired sign-in now says "has expired", and one with only hours left "expires within a day".
- **Campaigns headline** adds only the campaigns the filters show, keeps Meta and Google apart (no Google ROAS judged
  against the Meta target), and counts "Meta below target"; Google rows get no target colour. Ad sets with the same
  name are no longer merged into one group row.
- **Past days on Overview** say "The call on <date>" and no longer show today's to-do list as if it were for then.
  Today's store line says "not final" while the last days' ad spend is still missing, and hides "Not spending" cards
  then.
- **Marks:** Diagnosis Done or Skip holds 7 days, then a leak still found is open again. Budget, rule and offer
  cards get their own mark per call, so marking one no longer hides a later, different one (old marks of these
  three kinds show once more). A mark button no longer flashes back before the page has reloaded.
- **Campaign types:** a campaign budget set as a lifetime budget counts as CBO. Product lines match whole words
  ("alts" no longer matches "salts"), items before shapes ("Round quilt" is Quilt), "striped" and "scalloped" count.
- **Comparison days** must end before the chosen days start; the page says what to pick.
- **Audiences:** a product with spend and no sales says "No sales at all" (was "Nothing to fix"); "too little spend
  to judge" is said as such. Reasons say "all products" or "this product line" (was "the whole account").
- **Rules:** "Red" cannot be above "Green", "Lower" above "Raise", or "Stop" above "Scale"; a rupee rate less than
  half or more than double today's is refused as a typing slip; the highest live discount may be 0 (check off);
  errors name the setting as the page shows it; unsaved changes (only the fields typed in, so a rule someone else
  saved meanwhile is never put back) survive moving between tabs, and closing the tab asks.
- **Meta read:** stops for Meta's ad-account and app limits too, and asks Meta nothing more in a round once a limit
  is reached; a Meta API version Meta no longer accepts is not retried every 5 minutes; a failed sign-in check keeps
  the saved expiry; an unexpected error lets go of the account's lock; Diagnosis logs a store report it could not read.
- **Smaller:** Today says how many cards of a kind wait past the six shown; "Open Set-up check" opens the list the
  problem is in; Checks shows "What to do" on phones; the Look again day says it is the ad account's day; the hook
  tooltip says 3-second views ÷ impressions; ad statuses other than active or paused show their own name; a test ad
  with no post id no longer says "post None"; days live cannot be negative for past ranges.
- Files: `modules/ads/` (`audiences.py`, `data.py`, `meta.py`, `metrics.py`, `service.py`, `setup_checks.py`,
  `sync.py`, `today.py`, `today_service.py`), `frontend/src/views/Ads.jsx`, `components/adsAudiences.jsx`,
  `adsChecks.jsx`, `adsOverview.jsx`, `adsToday.jsx`, `lib/ads.js`, the demo, and tests (new
  `tests/unit/ads/test_tester_fixes.py`, `frontend/tests/ads-tester-fixes.test.mjs`).
- Way back: revert this commit; nothing is stored differently, except that marks made after it on budget, rule and
  offer cards use the new ids and would show once more.

## 2026-12-18 (Tests: two Ads tests stay offline)

### Fixed
- **Two Ads tests no longer read the local `.env`** (owner, 18 Dec 2026). The Checks tests clear `ADS_CHECK_FIX` (on
  locally, it made the page read the team's "fixed" marks from the database, which the offline guard refuses), and the
  one-ad read test clears `CPC_META_AD_ACCOUNT_ID`. Both pass with those settings on or off.

## 2026-12-18 (CRO Why checkouts are left: ways to pay over 30 days)

### Changed
- **The ways-to-pay tiles in "Why payments fail" cover the last 30 complete days** (owner, 18 Dec 2026), the same
  days as Shopify's reasons below them, and the line above them names those days. Before, they followed the page's
  range, so with one day picked they showed 0% failed next to a month of failed tries. Same one ShopifyQL read, now
  asked for 30 days (`checkout_why.payment_window`, shared with `payment_failures`); no new request. The kept
  answer now carries the store's today in its key. Card brands and card countries still follow the page's days.
  A way to pay in "What stands out" and the "Ways to pay" table under All figures say "Last 30 complete days: ...",
  since they stand beside figures for the page's days; a reading stopped early keeps the 30-day ways answer instead
  of asking Shopify again (reviewer).

## 2026-12-18 (Ads > Audiences: clearer page)

### Changed
- **Ads > Audiences is easier to read** (owner, 18 Dec 2026: "B's layout with C's tables", B's age and gender grid,
  clearer names). No switch; same one request when the page opens, no new database reads.
  - Four answers first: best age group, best placement, biggest waste, and the best device (All products) or the top
    buyer state (one product). The server picks them (`audiences.highlights`): the best is the highest Meta ROAS
    among rows that have spent enough to judge and are not flagged; the biggest waste is the flagged row with the
    most spend, a no-sale row before a low-ROAS one.
  - Age and gender is a grid of women and men by age, oldest first, each box coloured against the list (`age_grid`,
    `grid_tone`): deep green at or above its Meta ROAS, light green under it, amber under half, red no sales, grey too
    little spend to judge, "No spend" where Meta spent nothing. Age or gender Meta could not tell is one share under
    the grid. Every list row carries the same colour ("tone"), so a box and its flag never disagree.
  - The other lists are tables with a Meta ROAS bar, two columns with no gap; "Needs attention" sits beside them and
    a tap on a row shows what to do.
  - Names: Showing "All products" (was "Whole account"), "Who buys: age and gender", "Where ads show", "Device ads
    are seen on", "Where ads show, by device", "Needs attention" (was "To look at"), "Where buyers live (US states)",
    "Winning ads to remake for …"; columns "% of ad spend", "Meta ROAS" (Meta's own figure, not blended), "Why it's
    flagged", "Items sold"; the first column names the row (Age group, Placement, Device) instead of "Segment";
    "No sales". The Ads > Today cards made from these rows now say "All products · Where ads show" and so on.
  - Phones: two answers a row; the Purchases column hides and "Why it's flagged" moves under the group's name.
- Files: `modules/ads/audiences.py`, `service.py`, `today.py`, `frontend/src/components/adsAudiences.jsx`,
  `globals.css` (the `aud-` rules), the demo (`demo/modules/ads.js`) and tests (`test_audiences.py`,
  `test_today.py`, `frontend/tests/demo-ads.test.mjs`).
- Way back: revert this commit; nothing is stored, so no data changes.
- **"Meta only" instead of the platform switch** on the Ads pages that have Meta figures only (Audiences, Checks,
  Creatives, ABO → CBO, Diagnosis; owner, 18 Dec 2026). There the All / Meta / Google switch changed nothing, and
  Google quietly sent you back to the Overview. Overview and Campaigns keep the switch. File: `frontend/src/views/Ads.jsx`;
  test in `frontend/tests/demo-ads.test.mjs`.

## 2026-12-17 (Ads Checks: Mark fixed and Read again now, switched off)

### Added
- **Mark fixed and Read again now on Ads > Checks** (owner, 17 Dec 2026; `docs/plans/ads-check-fixed.md`), behind
  `ADS_CHECK_FIX` (off). A person with Full access to Ads can mark a problem fixed: it moves to Clear at once ("waiting
  for Meta to confirm") and comes back to To fix, with who marked it, if a Meta read that started after the mark still
  finds it. "Not fixed" takes a mark back. "Read again" reads one ad from Meta now (1-2 calls, once per ad every 5
  minutes, on the live copy only) for its page, offer, claim and picture checks. The mark is the same as Today's for
  that card, so both pages agree; a Done Checks card on Today also reopens when a later read still finds it. A vertical
  version mark waits for Read again (the hourly read does not read pictures again). Every mark and read again is in the
  audit log. No SQL; no Claude spend.

### Changed
- A Checks problem's id no longer shifts when another problem on the same ad goes: offer and claim problems are named by
  their words, others counted within their own check. Some Today set-up cards marked Done or Dismissed before this show
  again once.

## 2026-12-17 (Instagram: creators and barter gifting, switched off)

### Added
- **Instagram module, part 2, phase A** (owner, 17 Dec 2026; `docs/plans/instagram-creators.md`, built as
  recommended), behind `INSTAGRAM_CREATOR_WORK` (off; works only while `INSTAGRAM_CALENDAR` is on). Two new sidebar
  pages, **Creators** and **Collaborations**, and a creators part on Lists. Barter only: no fees, nothing paid.
  - **Creators**: one record per Instagram handle (shared by both brands). The team types the numbers read on the
    profile (followers, median likes, comments and Reel views, sponsored share, US audience); engagement and view
    rates and red flags follow (starting cut-offs: engagement below 0.2% from 50,000 followers, Reel views below 2%,
    numbers older than 30 days, over 50% sponsored). Four gates (public, mostly US, no bought followers, posted in
    30 days) decide which decisions are allowed; seven criteria rated 0-5, weighted to 100, give the score.
    Search, a decision filter and archive. Only a public email, a contact channel and an optional region are kept: no
    address or phone. "Do not work with" keeps only the handle, the flag and the reason; **Forget** deletes the
    creator and their history for good (the handle must be typed), and rounds keep only their counted code results.
  - **Collaborations**: one gift round per creator and brand, through 20 stages (shortlisted to closed), each dated
    or skipped by hand; "Gift sent" is a date the team types (Amazon MCF left out). Reminders follow the team's
    timings (warm-up 7 days, follow-ups +4 then +7, arrival check +7, content due +28, two gentle reminders 7 days
    apart, re-check 90 days), moved off days off. Results per brand for 30/90/365 days: gifts sent, posts received,
    discount-code orders and net sales (from the Sync job's stored sales, never Shopify; "not available" when they
    cannot be read), gift cost per post (product cost, typed), and a line per creator. **Plan a reshare** puts a
    Community post in the calendar with its six steps, linked to the round.
  - **Today** gets a Creators card (late, today, next 7 days) linking to the round or creator.
  - **Messages** (first message, follow-up, agreement, brief, arrival check) are filled in as plain text to copy;
    the team edits them on Lists, with warnings for claims not confirmed and agreement or brief parts missing.
  - Choosing "Closed as" (repeat partner, one-off, do not work with) closes the round that day, so it stops
    reminding. A creator marked "Do not work with", or with a round closed that way, gets no reminders and no new
    round; marking them also clears their earlier history lines, keeping one.
  - A typed date more than 5 years from today (a stage, content due, rights, a re-check) is refused, and a stage
    date saves when the box is left, not on each keystroke.
  - Results show the share of gifts that became posts.
  - Saves carry the record's version; ids are made on the page, so a double click saves once.
  - Needs `new-database-sql/instagram_creator_work.sql` (run on the ERP database 17 Dec 2026). Phase B (reading creator numbers from Meta) waits
    for a token check with the owner.

### Changed
- Instagram Today reads the stored settings once and passes them on (it read them twice).

## 2026-12-17 (Instagram: the post calendar, switched off)

### Added
- **Instagram module, part 1** (owner, 17 Dec 2026; `docs/plans/instagram-calendar.md`, approved as recommended),
  behind `INSTAGRAM_CALENDAR` (off). A new sidebar module with Today, Calendar, Ideas, Scripting, Shoot & edit,
  Verification and Lists (Advanced).
  - Every post goes **Idea → Script → Shoot → Editing → Verification → Post**. Each step has an owner and a due date
    counted back from the post date by format (Reel, Carousel, Single image, Story); a step due on a day off moves to
    the working day before. A date set by hand stays until "Auto". Steps can be skipped: the calendar reminds, never
    blocks. Verification can send a post back to Script or Editing with a note.
  - **Today** lists late, due today and next 7 days, for everyone or one person. **Calendar** shows posts on their
    post date or every open step on its due day (All work), as a month or a list, filtered by purpose,
    format, pillar, step, person and late. A step links to the page where its work is done, with the post open over it.
  - Every post has a **purpose** (educational, informational, product, conversion, inspirational, community; the team
    edits the list), a pillar and a format. The month's purpose mix and each brand's **share of posts with AI-made
    media** (amber above 5%, red above 10%) show on Today and the calendar.
  - The post panel checks the words against the confirmed claims (Ads claims list), more than 5 hashtags, and AI media
    without Instagram's AI label; each warning can be ticked as read.
  - The team writes, edits, copies and archives ideas (22 starting ideas from the playbook) and puts one in the
    calendar.
  - Shoot & edit keeps the **footage and edit links** on the post. A post **at risk** (a step late) offers "Move to"
    the first date that gives every open step its lead time again. Today and Verification rows show how many
    warnings a post still has.
  - Today reads late work apart from this week's, most recent first, so old steps never push today's off the page;
    past 200 late steps it says how many there are.
  - Saves carry the post's (or the lists') version: a change from an older copy is refused with who changed it
    first. A new post or idea gets its id on the page, so a double click saves one. If a post's steps cannot be stored
    after the post itself was saved, the message names the post and says what to do.
  - Needs `new-database-sql/instagram_calendar.sql` and `access_instagram_section.sql` (run on the ERP database 17 Dec 2026). One request when a
    page opens; no outside service, no Claude spend, no background job.

### Changed
- Settings → Team lists the **Instagram** access section only while its switch is on (as My creatives already was);
  the sidebar now leaves out a whole module whose switch is off (before, only single pages could be switched off).
## 2026-12-18 (CRO: payment alerts in What to do now)

### Added
- Two red cards, first in "What to do now" (owner, 18 Dec 2026; `docs/plans/cro-decisions.md`, section 4): "Check the
  checkout now" when the orders that usually come do not (12 at Ridhi, 8 at Cotton Print Club), and "Find out why payments
  failed" when 5 or more tries, and 10 or more for every 100 shoppers, failed on one day. Shopify's payment report is about
  a day late, so the second one is too. Same switch (`CRO_DECISIONS`, off), no SQL, no email, no new request from the page.

## 2026-12-18 (CRO: What to do now, the gaps against other stores)

### Added
- "What to do now" also lists the nine gaps the competitor report found and its first checks did not cover (owner, 18 Dec
  2026; `docs/plans/cro-decisions.md`, section 3). Flowmerce checks two from what it already stores (two chat tools,
  product pages Google's phone test cannot finish). The team checks seven and presses **Fixed**; each says how to check it
  in a minute and can be opened again. Five cards stand open, the rest behind "Show more"; large changes say "Start in
  January". Same switch (`CRO_DECISIONS`, off), no SQL, no Claude, no new request from the page.

### Fixed
- An Action plan status read at the moment it was being saved could show the old status for up to two minutes.

## 2026-12-18 (CRO: Action plan, What to do now)

### Added
- Action plan: "What to do now" (owner, 18 Dec 2026; `docs/plans/cro-decisions.md`), the first card. Flowmerce decides
  from the store's own figures and says what to do, why, who does it, whether the manager must say yes, and gives a
  message to copy. Five checks: old codes still running, a spend offer far above the average order, a second store-wide
  discount, more discount without more sales per visit, and past-season or "worldwide shipping" words on the homepage.
  Rules only (no Claude, no cost); it never changes the store. What the figures cannot settle is marked "Not sure yet",
  and what could not be checked is named. Switch `CRO_DECISIONS`, off by default.
- **Route:** `GET /api/cro/decisions` (part of the Action plan's one request).

### Changed
- The list of live discount codes now also reads each code's end date from Shopify (read only).

## 2026-12-18 (CRO: Homepage ideas, Check again now)

### Added
- Quick fixes for our homepage: "last checked" with the date and time, and "Check again now" (owner, 18 Dec 2026;
  `docs/plans/cro-homepage-ideas.md` section 19). It reads our own homepage at once (about 2 seconds, no Claude cost),
  so a fix shows without waiting for Tuesday. A read that does not work keeps the last good one and says why.
- **Route:** `POST /api/cro/homepage-ideas/check`.

### Changed
- Quick fixes gives the reason when our homepage could not be read (the card used to disappear), and "Each homepage,
  part by part" shows when each site was read instead of the week.
- The weekly read no longer replaces a good read of our homepage with a failed one. The Offers calendar compares the
  newest week in which we and a watched brand were both read.

## 2026-12-18 (CRO: Site health, Us against the benchmark)

### Added
- Site health: "Us against the benchmark" (manager's request of 17 Dec 2026, "site health : metrics benchmark";
  `docs/plans/cro-speed-benchmark.md`), the first card of the tab. One line with the answer ("5 of 6 main figures are
  good. Fix first: on phones, the page reacts to a tap in 228 ms; good is 200 ms or less."), then per figure, phones
  first: ours, Google's good limit, the best compared competitor by name, our place ("5th of 6") and the result, with
  one line of advice under a figure that is not good. Ours and theirs are both Google's Chrome UX Report, so the
  comparison is fair. The competitor columns follow `CRO_COMPETITORS`; off, it shows us against Google only.

### Changed
- Google's good limit under "Store speed for shoppers" is 15px and shown on phones too (it was small, grey and hidden).
- Site health is quicker with the tap checks on: the competitor list and their figures are read at the same time, once
  for the whole tab (about 0.33 s, was about 0.62 s, with Shopify's part already kept; from this computer).

### Removed
- The "Google Chrome report" card: the benchmark card has its figures.

## 2026-12-17 (CRO: Page attention, Got worse / Got better)

### Added
- Page attention: Got worse / Got better (manager's request of 17 Dec 2026, "clarity - filter page increase decrease";
  `docs/plans/cro-attention-changes.md`). This week (the 7 days before today) against the week before, per page and
  device: quick backs, rage and dead clicks are judged with a two-proportion test corrected for the tests within the
  device view shown, each needing 30 sessions in both weeks. A filter "All pages · Got worse · Got better" (worst
  change first), each figure's move under it ("▲ 5 pts", red or green only when beyond chance; scroll and time shown,
  not judged), a Result column, and "Changed Dec 12" on pages marked in the change log in the two weeks. Compared only
  once each week has 5 of 7 days read, a day counting once both daily Clarity reads (whole pages and devices) are
  stored (from 19 Dec); until then one line says when. Still one request; the answer is
  kept per store (for the day once yesterday's Clarity read is stored, otherwise one hour). Ridhi's first open about
  4 s (two weeks read once, was about 2.4 s on every open), then about 14 ms.

- Page attention says why (owner, 17 Dec 2026: "flowmerce me bhi pata chale ki why page decrease"): under a page that
  got worse or better, one box in plain words with what changed ("Quick backs went from 24% to 42%: more visitors leave
  this page at once..."), the likely cause (the team's own change-log words for that page, "The team changed this page
  on Dec 12 (...). Check that change first.", or where else to look when nothing was marked) and what to do for the
  figure that moved most. Clarity tells what changed, never why, so the cause is the change log's, given as likely.
  The change log now sends each change's words (newest 3 per page, 200 characters) with its day.

### Changed
- Page attention's table text is 15px and dark grey instead of small light grey (owner: big fonts).

## 2026-12-17 (CRO: Why checkouts are left, Phase A)

### Changed
- Why checkouts are left easier to read (owner, 17 Dec 2026: "make text clearly visible ... conjusted hai"):
  sentences in dark ink instead of light grey, more line height and room in and between the boxes, each box in
  separate lines (what, how many, what it means), "What to do" in its own green-edged box, and the ways to pay as
  four tiles with a big percentage (two a row on phones) instead of one dotted line (`waysShown` replaces `waysLine`).

### Added
- "Why payments fail" on Why checkouts are left (owner, 17 Dec 2026: "batao kyu ho rahe hai payments failed"). The
  ways to pay compared (card typed in by hand, Shop Pay, Apple Pay, PayPal...) come with the card, as a line and an
  "All figures" table. Shopify's reasons are a second request, only on "Show the reasons Shopify gives": the error codes
  on failed payment tries (not refunds, captures or voids) of the last 30 complete days' paid orders (bank said no, possible fraud, card details typed wrong, bank
  check not passed, store setup, other), each with what to do. Shopify's payment report has no reason column (21 names
  tried), and shoppers who left after a failure leave no reason anywhere; the card says so. The read takes about 24 s
  for Ridhi and 10 s for CPC, so a full answer is kept per store until the store's day ends (owner: "Din mein ek baar
  padho"); later opens took 14-18 ms. No customer field is asked for. New `cro/payment_failures.py`, route
  `GET /api/cro/checkout-why/payments` (same switch).

### Changed
- "All figures" on Why checkouts are left in plain words (owner, 17 Dec 2026: "Like the rest" was not understood in 3
  seconds): each table says in one line what it compares; columns Left / Checkouts + orders / Left % / Other products
  (Failed / Payment attempts / Failed % / Other cards for cards); the result reads Normal or Too few to judge as plain
  text and only "Left more · check" (amber) and "Left less" (green) as chips, with one key line above the tables.
  Product names keep a readable width on phones. `verdictWords`, `VERDICT_KEY`, `CHECKOUT_TABLES` in `lib/cro.js`.

### Added
- CRO > Cart & checkout > "Why checkouts are left" (owner's "Haan, banao" 17 Dec 2026; `docs/plans/cro-checkout-why.md`
  Phase A, read only), behind `CRO_CHECKOUT_WHY` (off by default). One card, loaded only when "Show" is pressed (1
  request, `GET /api/cro/checkout-why`): checkouts left and their value, bought later, and each product, basket size,
  discount code, card brand and card country compared with the rest of the store (two-proportion test, Bonferroni over
  the groups checked together, at least 30 on each side). "Likely a reason" lines come first with what to do and the
  extra value left; shipping is told from the orders; the rest is said plainly as not explained. At most the last 30
  complete days; Shopify's abandoned checkouts are read without any customer field, nothing is stored. If the reading
  stops early (more than 1,000 checkouts, Shopify slow or not answering) only the days read in full are shown, for the
  checkouts, the orders and the reports alike, and an answer with a part missing is not kept, so the next open asks
  again. Shipping is said as a plain fact from the orders, with no verdict; the likely reasons' amounts are marked as
  overlapping. A deleted product is matched to its orders by its title. Shopify's "Unknown" card rows (mostly wallets)
  are left out of the card comparison.
  `modules/cro/checkout_why.py`, `components/croCheckoutWhy.jsx`; words in `lib/cro.js` (`checkoutReasons`,
  `shippingLine`, `countryName`). Checked on live data 17 Dec 2026: Ridhi 30 days, 288 checkouts, about 2.6-5.7 s
  (CYBER20 checkouts left more); CPC about 1-3 s ($200+ baskets and Mastercard payments stand out).

## 2026-12-17 (Homepage ideas: only the fix, and where on the page)

### Changed
- Homepage ideas, "Ideas for this week" (owner, 17 Dec 2026: "too much text, only important suggestions the manager can
  fix at once"): each idea shows its title, Where and What to change, then the buttons; the why, our figures, how we
  will know and the other brands' words sit under one "Why this helps" fold. Only the 3 likeliest ideas show ("Likely
  to help" first, Claude's order kept within a level); the rest are under "More ideas (n)". `ideasFirst` in
  `frontend/src/lib/cro.js`.
- Homepage ideas, "Quick fixes" (owner: "which page are you talking about?"): every fix now has the same parts, so a
  new check fits as it is: the page (Homepage, with a link to our store), Where (each part by its number and name, as
  "Each homepage, part by part" shows it, with the page's own words, e.g. "Strip at the very top: …SALE UP TO 70% OFF
  + 90 Days…") and What to do. The offers title lists the offers. `placeName`, `quoteWith`, `offerPlaces` in
  `lib/cro.js`. The page's last 14 px text is 15 px. Tests: `frontend/tests/cro-homepage.test.mjs`.

## 2026-12-17 (CRO plain words, phase 2b: the other CRO pages)

### Changed
- Visitor journey, Page attention, Customer interest, Homepage ideas, Competitors, Team tasks, Action plan, Experiments
  and Change log use the phase 1 words (owner, 17 Dec 2026): the journey steps read Product view rate, Add to cart rate,
  Checkout rate and Conversion rate, counted in Sessions (not visits); Page attention counts Sessions and shows Scroll
  depth. Long lead lines, sources and "how it is worked out" notes moved behind info marks; what stays on the page is
  one short line ("3 to fix · week of 8 Dec", "Based on … · biggest impact first"). Customer interest's small text is
  now 15 px. Competitors' speed figures say "page loads". Figures, calculations and requests are unchanged; Alarms
  already read short and were left as they were. Tests: `frontend/tests/cro-plain-words.test.mjs` (3 more).

## 2026-12-17 (CRO plain words, phase 2a: the data tabs)

### Changed
- Conversion, Landing pages, Site health, Cart & checkout, Sales and the rest of Products use the same Meta Ads words
  as phase 1 (owner, 17 Dec 2026: "Phase 2 start karo"): Sessions (not visits), Conv. rate, Add to cart rate, Checkout
  rate, Bounce rate, Search CTR, Landing page views and Cost / Left per LPV on Ads × landing pages, Lost sales (not
  "left on the table"), Success rate for payments; the front page reads "Homepage". Long card subtitles and footnotes
  moved behind info marks, among them the "Bounce" box on Landing pages (a box on the page, against the notices rule).
  Figures, calculations and requests are unchanged. Tests: `frontend/tests/cro-plain-words.test.mjs` (new).
- Site health's speed figures say "page loads", not "visits" or "sessions": Shopify and Google count each page load
  (`site_health.py` `*_view_count`), so one shopper who opens ten pages counts ten times (reviewer, 17 Dec 2026).
- Ads × landing pages: "Left / LPV" stays "left", never "profit": it is before product costs; the phone card now says
  so too. Full funnel: the % beside a step reads "of step before", and its info mark says the points after it are the
  change in the share of all sessions.

## 2026-12-17 (CRO plain words, phase 1: Meta Ads names, one short line, the rest behind ⓘ)

### Changed
- CRO Overview, Drop points, Page clicks and Products speak like Meta Ads (owner, 17 Dec 2026: the HODs and the manager
  could not follow the CRO wording; "understood in 3 seconds"). Each card is a Meta name, one big number and one short
  line; definitions, last year, industry medians, 95% ranges and "how to read" moved behind the info mark. Figures and
  calculations are unchanged, and no request was added (the same 1 request per page as before).
  - Drop points: Seen → Impressions (with CTR), Visits → Sessions, the steps → Product view rate, Add to cart rate,
    Checkout rate, Purchase rate; each card "140 carts · Usual 13.8%" and its verdict ("▼ 348 fewer carts", "As
    usual"); gaps in a few words ("Meta: not read (see Updates)", "Google: blog pages only"); the "Why" measures as
    Conversion rate, Add to cart rate, Engagement rate, Rage clicks.
  - Page clicks: rates in % ("Add to cart rate 6.8%", "Collection click rate 44.1%", "Lost sales ~$7,315"), phone
    against computer as "Phone lower: 7.7% vs 8.6% on computer", ranges and the verdict rule behind info marks,
    shorter "What to do" lines.
  - Products: "559 pairs bought together", columns Orders, % of orders, Bought with, Reverse, Lift, Confidence (High,
    Medium, Low, Too few orders), Extra orders; the long notes behind "How to read" and "Confidence" info marks.
  - Overview: the journey steps Sessions, Add to cart, Checkout, Purchases (and CTR on Impressions); "Where visitors
    leave at once" is "Bounce rate"; "Sessions by day"; Best pages now shows Sessions and Conv. rate.
- The info mark opens on a click or tap too (it was hover only, so phones never showed it), in the browser's own
  popover at 15 px, like Creative Strategist's column notes. It is exported from `croOverview.jsx` for the CRO pages.

## 2026-12-17 (CRO Overview: shorter journey blocks, smaller Best hours, Best pages now; Experiments in the Action plan dropdown)

### Added
- "Best pages now" under Best hours to sell (owner, 17 Dec 2026: "top 5 best pages jo abhi kafi acha kar rahe hai"): the
  five landing pages whose visitors bought most often on the chosen days, with visits, the share that bought and the
  change in points against the days before. Only pages with enough visits (30 on one day, 100 on more) and at least
  one sale. `cro/landing.py` `best_pages`, returned as `best` by `bounce_summary` from the read the bounce card already
  makes: no new request, no new Shopify read. On "Yesterday" a store may have fewer than five such pages (CPC had 3).
  One line per page beside another card (a long address ends in "…", the full one on hover); on a phone the address
  has its own line above the figures. When the card is not shown (no page qualifies, an error), Best hours is alone in
  its column and its day rows grow to fill it, as before (reviewer, 17 Dec 2026).
- The store's front page reads "Homepage" instead of a bare "/", in Best pages now and in "Where visitors leave at once"
  (owner, 17 Dec 2026: "page ka name he nhi aa raha"); `pageName` in `croOverview.jsx`.

### Changed
- Shopper journey (owner, 17 Dec 2026: "white space hai, cards ko small karo"): the Impressions block says its sources in
  one short line ("Google late · Meta 10.8K") with an info mark holding the full words (blog pages, "not in yet", up to
  which day Google has come in), and "5.0% visited" instead of "came to the store", so it fits beside the count. Its
  four lines made every block as tall as it; at 1920 px the five blocks are now 125 px tall (about 230 px before).
  At about 1440 px the Bought line ("51 60.0% of checkouts") can still break into two lines and set the height.
- Best hours to sell (owner: "thoda small karo"): the card keeps its own height with 16 px boxes instead of stretching
  to the taller "Average order and channels" card beside it (281 px instead of 517 px on real data). Best pages now
  sits under it as the column's last section, so the two columns still end level (owner rule of 24 Nov 2026); the card
  beside it can be some 40-60 px taller than its own content, depending on how many sales channels there are.
- Sidebar: Experiments moved into the Action plan dropdown (Action plan, Team tasks, Experiments). While
  `CRO_TEAM_TASKS` is off the dropdown holds Action plan and Experiments.
- Tests: `test_landing_bounce.py` (the best five by the share that bought, ties to the busier page, too few visits and
  no sale left out, 30 visits on one day, no comparison); `cro-overview.test.mjs` (the short line and the info mark's
  words, "visited", Best pages under Best hours from the bounce answer, the demo answer); `routes.test.mjs` (the
  dropdown's three pages, two with Team tasks off, a one-page dropdown is a plain page). All 16 deliberate breaks
  caught (before the layout fixes for the card; those are pinned by source checks and the browser). pytest 4529, ruff, mypy, node 521, build: all passed. Browser on real data (Ridhi and CPC) at 1440 px,
  1920 px and 390 px (no page overflow).
- Way back: `git revert` of this change.
## 2026-12-17 (Ads: rules for specific ads, switched off)

### Added
- **Rules for specific ads** (owner, 17 Dec 2026; `docs/plans/ads-ad-rules.md`), behind `ADS_AD_RULES` (off). Ads >
  Rules gets "Rules for specific ads": a person with Full access to Ads can add, change, switch off and delete a rule for
  one ad, an ad set, a campaign or a product line. A rule holds its own numbers (they replace the brand rules for those
  ads: verdicts, fair tests, proven bench, move to CBO, a campaign's size and budget calls; the most specific rule wins)
  and/or up to 3 conditions with an action (Stop, Lower or Raise the budget, Fix, Look), which become a "Rule" fix on
  Checks and a card on Today. An ad judged by its own rule says so in its reason. Two switched-on rules for the same ads
  may not set the same number. Every change is in the audit log. Needs `new-database-sql/ads_ad_rules.sql` (not run).
  No Claude spend, no Meta reads; the ads to pick from are read only when the form opens.

### Fixed
- Three claims-guard tests (`test_checks_service`, `creative/test_agent`, `creative/test_version_briefs`) failed when
  the local `.env` had `ADS_CLAIMS_GUARD=on`; they now clear the setting themselves.

## 2026-12-17 (Ads Overview: shorter plan, Meta against Google in one table)

### Changed
- **Ads > Overview reworked for managers, team leads, directors and the CEO** (owner, 17 Dec 2026, chose option B with
  option C's lines from samples inspired by Triple Whale, Northbeam, Polar and Motion). No switch (owner's choice);
  still one request when the page opens, no new database reads, no AI cost.
  - **Today's plan is one band, about half its old height** (182 px against 358 px at 1440 px): the spend call and the
    budget on one line, a slim meter, and the top 3 to-dos of Ads > Today as one-line items.
  - **Four headline figures**: store sales, ad spend, blended ROAS (store sales per $1 of all ads) and the daily goal, which
    keeps its "Change goal" pencil and the "days reached it" line.
  - **Meta and Google in one table**: share of spend, spend, sales each claims, platform ROAS, purchases, cost per purchase,
    CTR, CPM, CPC and a 14-day ROAS line, each money figure with its change; a store total row (store sales, blended
    ROAS, orders, ad cost per order). Up to 1366 px the claimed sales and the 14-day line make way; up to 1180 px and on
    phones each platform is a card.
  - **"What it means"**: up to three plain lines under the table, written by fixed rules (`ads/metrics.py`
    `platform_lines`): which platform returns more per $1, which brings most purchases, and a "Watch" line when a
    platform's ROAS fell or its cost per purchase rose by 10% or more.
  - **Charts**: ad spend a day and ROAS a day, split by Meta and Google (the blended ROAS against the target).
  - The overview answer (`GET /api/ads/overview`) gains per platform impressions, clicks, CTR, CPM, CPC and the
    previous period's purchases and cost per purchase, plus `ad_total` and `platform_lines`.

- **Each Overview figure is named for what it counts** (owner, 17 Dec 2026): the big ROAS tile is "Blended ROAS"
  (store sales ÷ all ad spend; also the brand cards, the ROAS chart's line and the company view's "Company blended ROAS" tile), the table's column is "Platform ROAS"
  (each platform's own claim), the goal tile is "Daily goal · last 7 days", the plan says "Ad spend a day (7-day avg)"
  and names its meter "Blended ROAS", and the day and period strips say "store sales and blended ROAS" in their heading.
  **Store sales** now leaves bulk orders out, like every other store figure on the page (its tooltip names the bulk
  orders not counted), so store sales ÷ ad spend equals the Blended ROAS beside it.
### Removed
- From the Overview: the average order value figure, the goal's ring and 7-day columns, the four small figures box and
  the two Meta and Google cards (store orders and ad cost per order moved into the table's total row). Way back: revert
  this commit on `next`.

## 2026-12-17 (Meta Ads phase 3: the offer and claims guard, switched off)

### Added
- **The offer and claims guard** (owner, 17 Dec 2026; `docs/plans/ads-claims-guard.md`), behind `ADS_CLAIMS_GUARD`
  (off). One list of claims from the owner's notes (`ads/claims_guard.py`): hand-quilted, a customer count, free
  shipping, no customs fees, 46% / 45% off, reviews and ratings, a delivery-date promise. Ads > Rules gets "Claims our
  ads may make", ticked per brand (a date promise can never be ticked; each save is in the audit log). A live ad whose
  text makes an unconfirmed claim is a "Claim" fix on Ads > Checks and a Set-up check card on Today. Brief words and
  Creative agent ideas with an unconfirmed claim cannot be approved. Needs `new-database-sql/ads_claims.sql`; until
  then nothing counts as confirmed. No Claude spend, no Meta reads.

### Changed
- **Creative's brief words use the shared claims list** (always, switch or not): "46% or 45% off a product" is now a
  claim to check (the owner's notes list it as unconfirmed), free shipping and no customs fees are two claims, and a
  delivery promise is judged with CRO's reviewed words ("delivered by DHL" is no longer a promise), plus relative days
  and delivery times ("ships by tomorrow", "arrives in 5 days"; a dispatch time like "ships within 3 days" is not one). Claude's
  instructions for the briefs list the brand's allowed and forbidden claims from the same list.
- **CRO's homepage ideas** read the date-promise words from the shared guard, which now also drops ideas promising
  a relative day or a delivery time ("arrives in 5 days").

## 2026-12-16 (Ridhi returns are 90 days; Competitors phase 2 dropped)

### Fixed
- **Ridhi's brand voice file says 90-day returns**, not 30 (owner, 16 Dec 2026: "make it 90 days"; the live policy is
  90 days). `seo/knowledge/ridhi/02-brand-voice-bible.md`, the Store facts table that Claude reads before writing a
  blog or brief. Cotton Print Club's files still say 30 days: that is CPC's own policy and was not changed.

### Changed
- **Competitors, phase 2: no paid system** (owner, 16 Dec 2026). The paid traffic tools compared on 10 Dec
  (Similarweb, Semrush, SE Ranking, Ahrefs, Attention Insight) are not bought or trialled; the plan
  `docs/plans/competitors.md` records the decision. No code changed.

## 2026-12-16 (CRO Homepage ideas: no order-by date or Christmas delivery promise)

### Changed
- **Claude's homepage ideas never suggest an order-by date** (owner, 16 Dec 2026: "Add the rule", applying the rule
  of 9 Dec 2026: no order-by date or Christmas delivery promise until a real date is set from the shipping times).
  Claude's instructions say so, and `cro/homepage_claude.py` drops any idea about the order-by signal or worded as a
  delivery promise ("order by" or "arrive by" a date or holiday, last day to order, any deadline or shipping cut-off,
  "Christmas delivery"), counted as `order_by_promise` in the log (the page shows only how many ideas were left out).
  "Arrive by phone" or "in order by price" are kept, and brands' own quotes may still say it. The "They do it, we
  don't" cards no longer suggest an order-by line or "the last shipping day". Found on the first live run (15 Dec
  2026), where Ridhi's top idea was a Christmas order-by date.

## 2026-12-16 (CRO Site health: why taps are slow on phones, switched off)

### Added
- **"Why taps are slow on phones" on CRO > Site health** (owner, 16 Dec 2026: "can we have these changes into
  flowmerce so that the team can see those there and fix them"; plan `docs/plans/cro-tap-checks.md`, approved "Yes, as
  recommended"), behind the new switch `CRO_TAP_CHECKS` (off by default). Our phone tap figure against Google's 200 ms
  and the competitors we track; what slows taps (heavy tools, two chats, two Meta pixels, two Tag Manager containers,
  Meta automatic events, scripts run twice, two session recorders, two affiliate apps, too many page elements), each
  with its fix, where it is made and who makes it; the tools on our phone pages with the ones we need marked; and the
  8-week tap trend with the days fixes were marked Done. Tools we need (Clarity, Google tags, Meta pixel, Klaviyo,
  Omnisend, Judge.me, Kaching) are never told to go, only to load later. Red items are also Action plan cards with
  Assign; Done writes the Change log line and starts no conversion check (the fix is judged on the tap trend about 4
  weeks later). Flowmerce only reads the stores. New files `cro/tap_facts.py`, `cro/tap_checks.py`; the facts come
  from the daily lab test (`speed_tests.py`) and the weekly homepage read (`homepage_ideas.py`), plus one read a week of
  Meta's public pixel settings file (`homepage_read.read_file`, robots.txt obeyed). New table
  `flowmerce.cro_site_check` (`new-database-sql/cro_site_check.sql`, run by the owner 16 Dec 2026; undo `cro_site_check_rollback.sql`).
  Site health stays one request.

### Changed
- Site health's tap section reads its four stored parts at the same time (the page's own runner, `service._together`).
  Measured on live data from this computer when the owner had it switched on locally (16 Dec 2026): one after another
  they took Site health from 0.30 s to 0.89 s; together it is about 0.31 s with the switch on or off, for both brands.
  The switch stays off on the Droplet.
- Team tasks: a Done task from a tap-speed card is no longer offered "press Done again" for a check it never gets.

## 2026-12-16 (Ads: Checks' ad pictures are saved again)

### Fixed
- The Droplet never saved any ad pictures for Ads > Checks (the 9:16 check): the database refuses a batch whose rows
  have different fields ("All object keys must match", in the Droplet's log on 16 Dec), and the row for an ad shown
  from an existing post had no width and height. That row now carries empty ones (`ads/sync.py` `media_rows`), and a
  test checks every row of a mixed read has the same fields. Checks: full pytest 4,396 pass; the new test fails on the
  old code.

## 2026-12-16 (Tests: two Home tests no longer fail after the SEO tests)

### Fixed
- `tests/unit/seo/test_core.py` left an imported Cotton Print Club Search Console row (12 clicks) in the shared test
  database, so Home's "no data means empty, not zero" tests failed whenever they ran after it. Each Search Console
  test now adds and removes its own row. Test-only: the Home page itself was right. Checks: full pytest 4,395 pass;
  with the clean-up removed the two Home tests fail again.

## 2026-12-16 (CRO: the Impressions step always on; Team tasks in an Action plan dropdown)

### Changed
- CRO Overview: the Shopper journey's Impressions step no longer needs a switch (owner, 16 Dec 2026: "switch hata do").
  `CRO_JOURNEY_SEEN` is removed from `cro/config.py`, `.env.example` and `setup.md`; a value left on a server is
  ignored. `service.journey_seen` always reads Google and Meta for the days shown (about 0.3-0.6 s on real data, part of
  the Overview's one combined request; no new request, no background work).
- CRO sidebar: the Action plan is a dropdown right under the Overview with "Action plan" and "Team tasks" in it (owner,
  16 Dec 2026: "team task ko action plan me dropdown me add karo"). While `CRO_TEAM_TASKS` is off, Team tasks is hidden
  and the Action plan is a plain page in the same place. `lib/routes.mjs` lets a group sit among a module's everyday
  pages (`moduleLists` opens a one-page group into that page, `pagesOf` lists a list's pages with groups opened up);
  `Shell.jsx` draws it as the other folded groups (it opens on its own page, folds when another page opens).
- Tests: `test_journey_seen.py` (always on, whatever the old switch says); `routes.test.mjs` (the dropdown, the plain
  page with Team tasks off, an empty group gone, the names and addresses kept); `cro-batch3.test.mjs` (page order).
  All 6 deliberate breaks of the dropdown code were caught. pytest 4526, ruff, mypy, node 520, build: all passed.
- Checked in the browser on real data (test API with `CRO_TEAM_TASKS` on for the check only): the dropdown at 1440 px
  and 390 px (opens and folds, no page overflow); the Overview's five journey blocks with no switch set.
- Way back: `git revert` of this change (the switch comes back, off by default; Team tasks goes back to its own line).

## 2026-12-16 (CRO Overview: percentages and an Impressions step on the Shopper journey)

### Added
- **Percentages in the Shopper journey's blocks** (owner, 16 Dec 2026: "isme percentage bhi do"): next to each count, its
  share of the step before as the bar shows it: Added to cart "7.9% of visits", Reached checkout "60.1% of carts",
  Bought "69.3% of checkouts" (Ridhi, last 7 days, local app). Bought keeps its "% of visits" line.
- **An Impressions step before Visited** (same day: "ek 5th card bhi add karo impressions ka"), behind the new switch
  `CRO_JOURNEY_SEEN` (off until switched on, local first, then the Droplet): Google search and Meta ad showings on the
  chosen days, the share that came to the store (search clicks and ad landing page views), each source's own count,
  and up to which day Google's figures have come in (they arrive 2-3 days late, so on "Yesterday" Google says "not in
  yet" instead of 0, and when no source has a figure the count is "—", not 0). Checked with real figures (switch on
  for a test API only): Ridhi's last 30 days 37,944 showings, 2.2% came to the store; CPC 23,574, 1.7%; Google is
  stored up to 9 Dec locally, because the local app runs no background jobs. It is not the step before
  Visited, because visits also come from email, direct and other links, so its bar is full like Visited's. A source
  that cannot be read shows "not read" (Meta has no ad account in the local `.env`); the other still counts.
- `GET /api/cro/journey-seen` (`service.journey_seen`, pure `service.seen_totals`), one more part of the Overview's
  combined request: still one request on open. Switched off it answers `{"on": false}` without reading (30 ms locally);
  switched on it read Ridhi's 30 days in about 0.3 s and one day in 0.75 s (Google search only, read-only).
- Tests: `tests/unit/cro/test_journey_seen.py` (the sums and share, landing page views not clicks, a source not read
  or with no showings, the switch reading nothing, the days asked for, Google late by one day, one day with only Meta while Google is late; 11 of 12 deliberate
  breaks caught at first, the 12th after one more test), `frontend/tests/cro-overview.test.mjs` (the percentages, the step order, the demo answer) and
  `frontend/tests/cro-landing-bounce.test.mjs` (the Overview's part list now ends with `seen`). Checked in the
  browser: the demo at 1440 px (five blocks in a row) and 390 px (two columns, nothing wider than the page), and the
  local app with Ridhi's real figures.
- Read by the reviewer agent: no crash or wrong figure; fixed its points on a late Google ("not in yet", no date line
  when Google was not read), the wording ("came to the store", since Meta counts landing page views) and the bar's
  tooltip matching the figure. Not changed: a range ending today counts today's visits but not today's showings.
- Way back: `CRO_JOURNEY_SEEN` off removes the Impressions step; `git revert` this commit removes the percentages too.

## 2026-12-16 (CRO Products: sets of three, behind CRO_BASKET_RULES)

### Added
- **Sets of three on CRO › Products › Bundles** (owner, 16 Dec 2026; phase 3 of `docs/plans/cro-basket-analysis.md`),
  below the pairs: three products bought together in 5+ orders, each set as one rule "orders with the first two that
  also had the third" (the one of its three rules with the highest confidence), with orders together, that share, how
  many times chance and the trust label, corrected (Bonferroni) over every set counted. Counted the Apriori way (only
  sets whose three pairs are each in 5+ orders); orders with more than 12 products are left out of every figure of the
  table, and the card says how many. Listed only when the days hold 300+ orders with 3+ products; otherwise one line
  says there are too few. `baskets.sets_of_three`, called by `trusted_analysis` only, so only with `CRO_BUNDLES` and
  `CRO_BASKET_RULES` on. No new request, read, database change or library.
- Its own pass over the baskets, not inside `_tally` as the plan said: the 12-product cap changes N and the single
  counts for this table only, so the pairs keep their own base.
- Real figures (read-only, 16 Dec): Ridhi, last 60 days, 409 orders with 3+ products and 16 sets, all real links,
  mostly a quilt with its bed pillow cover and piping pillow cover in one design (Mughal Buta Blue: 34 orders over the
  whole copy, every one with both covers also had the quilt). CPC: 92 orders with 3+ products in 60 days (too few);
  over the whole copy 446 and 6 sets (tablecloth, napkins and tissue box cover or lampshade).
- Time: the Bundles figures take 55 ms for Ridhi's 60 days (about 50 before) and 142 ms for the whole copy (about 125).
- Tests: `tests/unit/cro/test_baskets.py` (the 300 limit at 299/300, the figures of a set, 4 vs 5 orders, the Apriori
  rule and the correction count, the 12/13-product cap on every figure, an order with no lines in N as for pairs, the
  tie-breaks, 15 rows most orders first, one product twice, the switch; 22 of 23 deliberate breaks caught, the 23rd
  changing nothing), `frontend/tests/cro-batch4.test.mjs` (demo answer and card). Read by the reviewer agent: no
  serious bugs; its small points (the same N as pairs, tie-break tests, a sharper one-product-twice test) were fixed.
- Way back: `CRO_BASKET_RULES` off hides it; `git revert` this commit removes it.

## 2026-12-16 (CRO Products: matching designs, behind CRO_BASKET_RULES)

### Added
- **Matching designs on CRO › Products › Bundles** (owner, 16 Dec 2026; phase 2 of `docs/plans/cro-basket-analysis.md`):
  of the orders with 2+ products, the share holding two or more products of one design (one print or colour), and the
  15 designs bought that way most, each with its orders, usual combination of product types (for example Pillow covers
  + Quilts) and revenue. The design is read from product titles (`cro/designs.py`): mixed sets, plain pillow inserts and
  custom or personalised orders have none (any title with "custom", "personalised", "for" or "listing": a misspelt
  "COSTOM LISTING FOR ..." with a shopper's name was in Ridhi's copy). Shown only with `CRO_BUNDLES` and
  `CRO_BASKET_RULES` both on (the second is off on the Droplet); no new request, read, database change or library. `service.product_insights` adds it (one line), because
  `products.py` already imports `baskets.py`, so `baskets.py` could not import the new file.
- Gate checked first (read-only, whole order copies, 16 Dec): 97.5% of Ridhi's and 99.2% of CPC's sold lines get a
  design (the plan asked for 8 in 10). That counts names given; the list of names was also read through by hand and
  holds no shopper's name. Real figures, last 60 days: Ridhi 58% of 2+-product orders had a matching design (mostly a
  quilt with its pillow covers), CPC 62% (mostly a tablecloth with its napkins).
- Time: the designs add 28 ms to Ridhi's last 60 days and 72 ms to the whole copy (the basket figures themselves take
  about 50 and 125 ms); each title is read once per request.
- Tests: `tests/unit/cro/test_designs.py` (real titles of both stores, custom orders never giving a name in any
  wording, sizes, the figures and their edges; 18 of 19 deliberate breaks caught, the 19th removed as unneeded code),
  `tests/unit/cro/test_baskets.py` (the switch), `frontend/tests/cro-batch4.test.mjs` (demo answer and card).
- Way back: `CRO_BASKET_RULES` off hides it (with the trust check); `git revert` this commit removes it.

## 2026-12-16 (CRO Overview: the "Net sales by day" chart removed)

### Removed
- The "Net sales by day" chart on CRO › Overview (owner, 16 Dec 2026: "pls remove this"), with what only it used: the
  `SalesChart` component and its event-label sizing and `useWidth` (`components/croOverview.jsx`), `salesWindow`,
  `niceAxis` and `eventLabelRows` (`lib/cro.js`) and their tests, and its styles (`.ov-chart`, `.ov-brush`, `.ov-tip`,
  `.ov-evlab`, `.ov-peak` and the rest, `globals.css`). Orders by day still show in the 14-day strip and the Orders
  blocks, and Home keeps its own sales chart.
- The Overview's combined request no longer reads the calendar's events or the change log, and its sales-by-day read no
  longer reads the 28 days before (only the chart drew them); the Orders blocks still read their days (`views/Cro.jsx`).
  Still one request on open, with 14 parts instead of 16. Test in `frontend/tests/cro-overview.test.mjs`.
- Way back: `git revert` this commit.

## 2026-12-16 (CRO Overview: a compact top row)

### Changed
- The five cards at the top of CRO › Overview (Sales, Orders, Store conversion, Site health, Visits by day) are smaller
  (owner, 16 Dec 2026: "compact, still clear at a glance"). Less padding and gap; big numbers 40/34/30 px → 32/28/26 px
  and the conversion figure 46 → 38 px; gauge 340 → 270 px wide; visit bars 160 → 90 px; order blocks 150 → 100 px (ten
  7 px blocks still fit); donut 112 → 90 px; speed rings 54 → 42 px; Revenue and Average order 22 → 19 px. Labels,
  chips, legends and tips keep their size. The row went from 589 to 479 px at 1440 px wide (demo, measured).
- Only `.ov-trio` rules in `globals.css` and three number sizes in `components/croOverview.jsx`; the shared `.ov-card`
  and `.ov-big` rules used by other pages are unchanged. Test in `frontend/tests/cro-landing-bounce.test.mjs`.
- The cards sit right under their date line ("… last order 24 min ago"): 8 px instead of 18 (owner: "a little higher";
  `views/Cro.jsx`).

## 2026-12-16 (CRO sidebar: compact, every tool kept)

### Changed
- The CRO sidebar listed 19 pages in a row. On top now: Overview, Action plan, Experiments, Site health (and Team tasks
  while `CRO_TEAM_TASKS` is on). The rest sit in three folded groups that open on a click, and by themselves while one
  of their pages is open (owner, 16 Dec 2026): **Where they drop** (Drop points, Visitor journey, Page attention, Page
  clicks, Landing pages, Cart & checkout), **Sales & products** (Conversion, Sales, Products, Customer interest) and
  **Ideas** (Homepage ideas, Competitors). Advanced is unchanged. No page was removed and every address stays the same.
- `lib/routes.mjs`: a module may have `groups` (`moduleLists` drops a group left with no page; `moduleItems`, the
  default tab and the page names include them). `components/Shell.jsx`: one `NavGroup` draws the groups and Advanced.
  `globals.css`: a group reads like a page (13 px, darker than Advanced). Tests: `routes.test.mjs` and the CRO
  placement tests.
- Team tasks: the owner chose to switch it off rather than delete it. It is already off on this computer
  (`CRO_TEAM_TASKS` not set); on the live server it is turned off by whoever keeps the server settings.

## 2026-12-16 (Creative agent: work ids never clash)

### Fixed
- The weekly Creative agent gave each piece of work the id "moment-number". When a new plan was made in the same
  millisecond as the last one, new work could take the id of approved work carried over, and "done" then found the
  new, open piece ("This is already open"). It failed the check on GitHub on 16 Dec 2026, a fast machine. An id
  already in use is now skipped (`creative/agent.py`); test
  `test_two_plans_in_one_millisecond_never_share_an_id` in `tests/unit/creative/test_agent.py`. In real use plans are
  a week apart, so no saved plan was affected.

## 2026-12-16 (CRO Page clicks, phase 2: "Did the fix work?")

### Added
- CRO › Page clicks › **"We changed this page"** under each weak product page and collection, and a **"Did our changes
  work?"** card (owner's "Yes, build it", 16 Dec 2026; `docs/plans/cro-page-clicks.md`, phase 2). A mark is one CRO
  change-log line that starts with the page ("[/collections/all] Sorted by best selling"; the owner chose this over a
  new column, so no SQL). Each page marked in the last 120 days (newest 10) shows the 28 days before the change against
  the days since. GA4 is read day by day, US visitors, and the change day is left out. The result allows for the whole
  shop's own change in the same days. "Better" or "Worse" only when the two 95% ranges do not touch; "Too early" under
  a week or 100 views since the change; "Too few views" under 100 views in the 28 days before.
- **"Week by week"** under each weak page and change: the page's last 13 weeks against the whole shop,
  `GET /api/cro/page-clicks/weeks`, read only when opened (0.6-1.7 s).
- `cro/page_changes.py`, `components/croPageChanges.jsx`; tests `tests/unit/cro/test_page_changes.py` and more in
  `frontend/tests/cro-page-clicks.test.mjs`; 45 deliberately broken copies of the code each made a test fail.
- Reviewer fixes before commit: "Too few views" for a page quiet before the change (it said "Too early" for ever), one
  read per store at a time with at most 2 GA4 requests at once, the 1000-character limit checked with the page, and
  the docs' read times corrected.

### Changed
- `POST /api/cro/change-log` takes an optional `page` (a product, collection, search or own page of the shop; anything
  else is a 400). `GET /api/cro/page-clicks` now includes `changes`, read alongside the rest. It is still one request;
  cold 3 to 6 s, measured 16 Dec 2026 (GA4's speed varies), then a few ms. `page_clicks.site_pattern` is shared by both.
- The weeks table shows the week's Monday ("7 Dec"), so it fits a phone without scrolling sideways.


## 2026-12-16 (Team access: the old Supabase-era fallback removed)

### Removed
- `section_access.levels_from_access_row` no longer turns a row's `sections` list into full access when the row has
  no `section_levels` (owner, 16 Dec 2026, after a cross-check). That fallback served the Supabase sign-in's view
  before `access_roles.sql`; its only caller, `accounts.access_of`, always sends the levels, so it could not run. A
  row without levels now opens nothing, tested in `tests/unit/seo/test_section_access.py`. Way back: revert this commit.

## 2026-12-16 (Creative > My creatives: editors and designers see their own ads, no money; switched off)

### Added
- Creative Strategist > My creatives (owner, 14 Dec 2026), behind `CREATIVE_CREATORS` (off): each ad's hook rate,
  average watch, how many are still watching along the video (a graph against the team's middle), click, cart and
  conversion rate, first and last day shown and a View the ad link, each beside the team's usual, with up to two
  plain sentences on what to look at and the openings that stop the most and fewest people. No money anywhere: no
  spend, sales, ROAS or cost is sent to the page (`creative/creators.py`, `components/creativeCreators.jsx`).
  Filters: Made by (opens on "My ads" for someone who signs in), format, hook, running or stopped, search, sort;
  15 ads a page. Opens with one request (about 1.2 s locally, like Video hooks at 1.5 s); an opened ad, one more.
  Running means shown in the last 3 days before today; for dates that end earlier the page does not guess, and the
  Running / Stopped filter leaves (a role saved in Settings → Team while the switch is off loses its My creatives level).
- Made by on Ad tags: one maker per ad, picked from Settings → Team only, set per row or on all ads shown
  (`creative/makers.py`, `components/creativeMakers.jsx`), kept in its own table `flowmerce.creative_ad_maker` so a
  maker never marks Claude's tags as hand-checked. Rides in Ad tags' existing combined request.
- The access section "Creative · My creatives" (`creators`), so a designer can be given this page without the rest of
  Creative, which shows money. Everyone with Creative gets it at the same level (`seo/section_access.py`).
- SQL to run before switching on: `new-database-sql/creative_makers.sql`, `access_creators_section.sql` (each with a
  rollback).

### Changed
- The sidebar shows Creative to someone with only My creatives, with that one page, and Creative opens on it for them
  (`lib/routes.mjs` `moduleLists`, `firstOpenTab`).
- Settings → Team lists the new section only while the switch is on (`seo/team.py`, `team_sections`), because the
  database refuses it until `access_creators_section.sql` has run.
- The Creative ad read also carries link clicks, add to cart, watch seconds, video length and the day the ad was made.

### Checks
- pytest (creative, seo, integration/seo): all pass except 2 Home tests that fail the same way on the last commit
  without this change; ruff and mypy clean on the new files; node tests 502 pass; `npm run build` passes. Deliberate
  breaks of the hold graph and comparisons were caught by tests. Browser: My creatives and an opened ad on live Ridhi
  figures at 1440 and 390 px. Not checked: the Made by pickers with real people (this computer has no team list), a
  designer signing in with only My creatives (needs the SQL and the Droplet).

## 2026-12-15 (Sync step 5: Shopify's instant messages move from Firebase into Flowmerce, switched off)

### Added
- `modules/sync/webhooks.py`, `webhook_setup.py`, `api.py`: Shopify's webhooks of the closing Firebase backend
  (`docs/plans/sync-backend-move.md` section 5e). `POST /api/hooks/shopify` checks Shopify's signature, keeps each
  message once and saves the changed order again within seconds, through the same database functions as Firebase.
  The webhook job points the app's 12 webhooks at `SYNC_WEBHOOK_URL`. Off until `NEW_DB_FLOWMERCE_FILLS` lists
  `shopify.webhooks`; the webhook job also needs `SYNC_WEBHOOK_URL`, which changes the live stores' settings (owner's
  go first). No SQL to run.
- `OrderReader.one` and `orders.save_one`: one order read again and saved the way the 15-minute job saves it.

### Changed
- The sign-in gates (`seo/app.py`, `frontend/src/middleware.js`) let exactly one more address through without
  signing in: `POST /api/hooks/shopify`. Every other method and spelling still needs a session.
- Unlike Firebase, only the topic and ids of a message are kept, never the customer's name, email or address.

### Fixed
- Shopify's site-search report: search days stay open for 14 days instead of 4, because Shopify fills that report in
  late. Firebase's saved rows for 2 and 5 Dec were short and 3 Dec and 6-10 Dec were missing; the first refresh after
  switch-on reads 2-15 Dec again.

### Checks
- pytest (sync tests 318), ruff and mypy clean; 12 deliberate breaks of the webhook code and 3 of the search fix were
  each caught by a test. Not checked: a real Shopify message through the Droplet's front door (needs switch-on).

## 2026-12-15 (Sync step 4: Shopify's reports move from Firebase into Flowmerce, switched off)

### Added
- `modules/sync/analytics.py`, `analytics_map.py`: the Shopify reports job of the closing Firebase backend
  (`docs/plans/sync-backend-move.md` section 5d). Shopify's own reports (ShopifyQL) into the 10 `sq_*` tables, with
  the same questions, row shapes and database function (`sq_ingest`) as Firebase, carrying on from its cursor (all
  tables done to 10 Dec 2026). Off until `NEW_DB_FLOWMERCE_FILLS` lists `shopify.analytics` and the sync-app keys
  are set; round length `SYNC_ANALYTICS_MINUTES` (default 5). No SQL to run.

### Checks
- pytest passed (sync tests 235), ruff and mypy clean on `modules/sync`; 8-9 Dec read again from Shopify with the new
  code (read only): rows and totals identical to Firebase's for 9 of the 10 reports, both stores. Site search
  differs because Shopify fills it in for days after Firebase marked them final (plan 5d); not changed.

## 2026-12-15 (CRO Page clicks, phase 1)

### Added
- CRO › **Page clicks**, its own sidebar page after Customer interest (owner, 14 Dec 2026: "each page tracking click rate
  product page landing page … more reliable and scalable"; `docs/plans/cro-page-clicks.md`). For the last 28 days GA4 has
  finished (US visitors): each product page's Add to cart clicks per 100 views against products of its own kind (a quilt
  against quilts), each collection's product pages opened per 100 views against all collections, the homepage and search,
  phone against computer per kind, and about what the weak product pages cost (Shopify orders per add-to-cart x price).
  A page is judged only with 100 views and when its whole 95% range is on one side, against the other pages of its kind
  (itself left out). The money is a rough figure, likely high (GA4 counts clicks, Shopify counts visits).
- `GET /api/cro/page-clicks` (`cro/page_clicks.py`): four GA4 reads, one Shopify read and the product list at once, kept
  in memory per store for its days. One request when the page opens; measured cold 3.0 s (Ridhi), 1.5-2.7 s (CPC), then a
  few ms. Nothing is stored and nothing is written anywhere.
- First read (15 Nov - 12 Dec 2026), Ridhi: 6.7 Add to cart clicks per 100 product page views (tablecloths 7.8, quilts
  4.5); the phone clearly lower than the computer for tablecloths, quilts and napkins; about $7,112 missed on 24 weak
  product pages; `/collections/all` leads to 17 product pages per 100 views against 43.7 for collections.

## 2026-12-14 (Sync step 3: Amazon MCF orders and FBA stock move from Firebase into Flowmerce)

### Added
- `modules/sync/amazon.py`, `amazon_sp.py`, `amazon_map.py`: the Amazon jobs of the closing Firebase backend
  (`docs/plans/sync-backend-move.md` section 5c). `amazon.mcf` every round (orders, items, parcels, tracking) and
  `amazon.fba` every 6 hours (stock per SKU), through the same database functions, carrying on from Firebase's
  cursors. Off until `NEW_DB_FLOWMERCE_FILLS` lists them and the store's new `AMAZON_RBP_*` / `AMAZON_CPC_*` keys
  are set; round length `SYNC_AMAZON_MINUTES` (default 5). No SQL to run.

### Fixed
- FBA stock: Firebase asked Amazon for the stock counts on the first page only, so later pages were saved as 0 units
  (Ridhi showed 2 units at Amazon, Shopify's Amazon location about 28,200), and Ridhi's run never finished in its
  40 seconds, reading ~1.55 million rows in 2 days. Every page now asks for the counts; the job has 180 seconds.

### Checks
- pytest passed (51 new sync tests), ruff and mypy clean; 18 deliberate breaks, all caught; reviewer PASS, its points
  fixed (one connection pool per round, Retry-After of 0 waits, an MCF order refusal never logs Amazon's text). Not yet run against
  Amazon: no Amazon keys on this computer or the Droplet.

## 2026-12-14 (Ads pages: the account and rules kept until a save)

### Changed
- **Ads > Checks opened in about 0.7 s after 5 quiet minutes** (owner asked, 14 Dec 2026). Every Ads page first read
  the ad account (3 reads one after another) and the team's rules, kept only 5 minutes. When Flowmerce fills Ads
  itself (`NEW_DB_FLOWMERCE_FILLS` lists `ads`), both change only when this app saves them (a sync's start and end,
  a rules save), and every save clears them, so they are now kept until a save, at most an hour (`ads/data.py`
  `KEEP_SECONDS`). The hour caps how long a change saved elsewhere (the local app shares the database; the Ads
  back-fill script) takes to show. When the database team fills Ads, they stay 5 minutes. A read that a save
  overtakes is not kept, and saving rules reads the saved rules fresh (`rules_as_saved`), so a save never writes an
  older copy back. Measured locally against the database, Checks after 6 quiet minutes: Ridhi 0.60 s to 0.42 s,
  CPC 0.40 s to 0.23 s. Other small rows (newest saved day, exchange rate, Google campaigns) stay 5 minutes. Tests:
  `tests/unit/ads/test_kept_reads.py` (one per save that must clear them). Undo: revert this change; no setting or
  stored data.

## 2026-12-14 (CRO Overview: where visitors leave at once)

### Added
- CRO › Overview › **Where visitors leave at once**, after the shopper journey (owner, 14 Dec 2026: "bounce back
  rate at landing pages on the overview"). For the chosen complete days (shown on the card): the bounce of the 200
  busiest landing pages together, against the comparison over the pages seen in both periods (so a page new this
  time cannot make the store look changed); the five busiest landing pages with their visits, bounce and change in
  points; the pages whose bounce rose 5 points or more marked red and named, with what to check; a link to the
  Landing pages tab. Bounce is Shopify's (a visit that saw only one page; bots left out).
- `GET /api/cro/landing-bounce` (`cro/landing.py` `bounce_summary`): two Shopify reads, the same two the Landing
  pages tab starts with (same text, so either reuses the other's cached answer). The Overview still makes one
  request (its combined request has one more part).
- Checks: pytest (12 new tests), ruff, mypy; node tests (4 new); a break-check of 17 deliberate breaks, all caught.
  Reviewer's points fixed: the change "together" uses only pages seen in both periods; when Shopify does not send
  the days before, the card says so and the log names it; the card shows its dates.
  On live data (Ridhi): the card's part takes about 0.9-1.3 s the first time for a new range and 0.02 s after; the
  Overview's combined request took about 1.1 s for a new day with or without it. Opening many new ranges within a
  minute can hit Shopify's report allowance (1,000 points a minute per store); the card then shows why and the rest
  of the page is unaffected. After a restart (nothing cached) the Overview's combined request took about 3-3.6 s
  with the card. Browser check at 1600 and 390 px.


## 2026-12-14 (CRO Customer interest: what our shoppers want, and what to push)

### Added
- CRO › **Customer interest**, its own sidebar page after Homepage ideas (owner, 14 Dec 2026: "pata lage customer ka
  interest kisme hai"; `docs/plans/cro-customer-interest.md`). What shoppers look at (GA4 product views, US
  visitors), want (add-to-carts), buy (our orders) and search for (our search box and Google), grouped by category,
  tablecloth shape, edge, colour and print, the last four whole weeks against the four before. Groups are compared
  by their share of views and of pieces sold, so a store-wide rise such as Black Friday does not make everything look
  like it is rising. Four cards, each line with its proof and one "What to do": **Push these**, **Few see them, but
  they sell**, **Looked at, not bought** and **Searched for, we don't sell** (searches whose words are in none of our
  product names, such as "duvet cover"). Then all the figures, one way of looking at a time.
- `modules/cro/interest.py` and `interest_words.py`: a weekly read per store (from Thursday noon, store time) from the
  CRO round, behind `CRO_INTEREST_READ` (off by default): one row per store and week in the new table
  `flowmerce.cro_interest_week` (`new-database-sql/cro_interest.sql`, undo `cro_interest_rollback.sql`; not yet
  run). The first read goes eight weeks back; a part that failed is read again 6 hours later. `GET /api/cro/interest`
  reads the stored weeks only: the page makes one request when it opens.
- Checks: pytest (96 new tests), ruff, mypy; node tests (9 new); a break-check of 52 deliberate breaks, all caught; a
  dry-run read of 8 Ridhi weeks against live GA4, Search Console and the order copy (nothing saved; about 2 s and
  70-90 KB per week); browser check of the demo at 390 and 1280 px. Reviewer's points fixed: a retry reads only the
  part that failed and keeps the rest; a round stops at the first week Google fails; a part saved as "not set up"
  is read once Google is set up; "Few see them" is measured within its own way of looking (shape counts only
  tablecloths); the store's time zone is never guessed as UTC; a group gone to nothing still shows; other words
  for the same thing ("xmas") work after the words are made singular; sales are named "before discounts", and
  the page says orders are from every country while views are US only.
- Switched on locally 14 Dec 2026 (`cro_interest.sql` run by the owner, `CRO_INTEREST_READ=on`): the first read
  saved 8 weeks for each store in 32 s. Found in that check and fixed: Cotton Print Club's GA4 has no product views
  before 16 Nov 2026 (and Search Console nothing before 9 Nov), so a week GA4 has no views for is now left out of
  the figures (its sales too) and the cards wait until eight weeks have views; the page says how many have them. The four cards
  now sit one under the other, full width, their lines up to three a row (owner: no empty space beside them).

## 2026-12-14 (CRO Homepage ideas: a plainer page and "Quick fixes for our homepage")

### Added
- CRO › Homepage ideas › **Quick fixes for our homepage**, first on the page (owner's "Haan, box ke saath", 14 Dec
  2026; `docs/plans/cro-homepage-ideas.md` section 18). Flowmerce checks our own newest read three ways, with no Claude
  and no cost:
  - the main photo (the first part below the strip at the top) has words or a button;
  - one offer, not several (each "N% off" in the strip and the headings once; "$N off" amounts count as one ladder);
  - no words from a season that is over (Thanksgiving, Black Friday, Cyber Monday, Halloween, Fall, Christmas,
    Valentine's Day), on the store's own day.
  Each fix says what was seen, where, and what to do. On Cotton Print Club's read of 14 Dec 2026 it finds all three: a
  main photo with no words, 3 offers (70% off, 45% off, $105 / $135 off) and "Thanksgiving" and "Fall" in part 10.

### Changed
- CRO › Homepage ideas is easier to read (owner, 14 Dec 2026: "page optimize karo jisse samaj aye... user friendly
  karo"):
  - **Order:** what to do first (Quick fixes, Ideas for this week, Changes we made, What other brands do), then the
    figures, then the detail.
  - **Parts of a homepage in plain words:** "Strip at the very top", "Main photo", "Offer banner", "Trust badges",
    "Instagram", "Our story" and so on, named from the part's own words when the theme's name says nothing ("Cpc bf
    deals", "Custom content"); "Block from an app" instead of "App block". The strip at the top drops the copy themes
    repeat; prices read as "Prices shown: $22.99 to $67.99".
  - **"Each homepage, part by part"** (was "Homepages, top to bottom") is folded until "Show the homepages" is pressed.
  - **"Our homepage in numbers"**: each figure has one line on what it means and what to do; "Script error" is now
    "Visits with a broken script". Its pages-opened-next table is gone: "Where our homepage visitors go" shows them,
    and until the parts are linked it shows GA4's pages by name instead of an empty card.
  - **Text size:** the page's text is 14 px or more (body 15, headings 17-21), including the Phones / Computers
    switch, tags, the Offers calendar and Brands we watch. Left as it was: the shared Clarity links part's small
    "Address copied" note.
- "They do it, we don't" says "in the strip at the very top" instead of "in the top bar".
- Checks: node tests (the homepage file 29 tests, 7 of them new); break-check of the helpers, every deliberate break
  caught. Reviewer's points fixed: product parts no longer read as offers or reviews, "100% off" and "$105.00 off"
  are read right, messages the theme separates are compared whole, prices keep their own money sign and commas, and
  the Phones / Computers switch stays when only one device has pages. Browser check on the
  demo at 1280 and 390 px. No server change; the page still makes one request when it opens.

## 2026-12-14 (CRO Bundles: a trust check on every pair, switched off on the Droplet)

### Added
- **Trust check on CRO > Products > Bundles** (owner, 14 Dec 2026; phase 1 of `docs/plans/cro-basket-analysis.md`;
  behind `CRO_BASKET_RULES`, off by default, on in the local `.env` only). Every pair bought together now carries a
  label: Real link (5+ orders together, and so unlikely to be luck that we are 95% sure not even one listed real link
  is luck), Looks linked, could be luck (passes on its own, not after that strict allowance), Could be chance, or Too
  few orders (under 5); and "extra orders" (orders together beyond what chance gives). Bundle ideas need a real link
  instead of lift above 1. One-sided Fisher's exact test with the Bonferroni correction (each chance times the
  number of pairs bought together at least once; the owner chose "few but highly accurate ideas" over the gentler
  Benjamini-Hochberg first built), in the new `cro/basket_stats.py` (Python's `math` only, no new library). No new
  request or read.
- Measured on real orders 14 Dec: the basket figures take 42 ms instead of 24 ms for Ridhi's last 60 days and 116 ms
  instead of 66 ms for the whole copy (10,138 orders). Ridhi keeps 68 of 92 ideas (60 days) and 152 of 206 (whole
  copy); CPC keeps 19 of 21 (60 days) and 49 of 81 (whole copy).
- Undo: set `CRO_BASKET_RULES=false` (or remove it) and restart; the Bundles card is exactly as before, with
  `CRO_BUNDLES` still on.

## 2026-12-14 (Sync: Shopify products, stock, refunds and returns move from Firebase, switched off)

### Added
- **The Shopify catalog and refunds jobs now exist in the Flowmerce backend** (owner, 14 Dec 2026; Firebase stopped
  all its jobs at about 05:49 UTC that day). `modules/sync/catalog.py`: about hourly the shop, locations, collections
  and changed products with variants, stock per location, pictures and collections, plus a full pass once a day that
  marks products no longer in Shopify as removed; then order lines are linked to their product and Meta/Google orders
  get their attribution. About every 25 minutes, refunds (with lines) and returns. Same rules and cursor as Firebase;
  no refund notes or customer details. **Off** until `NEW_DB_FLOWMERCE_FILLS` lists `shopify.catalog` and/or
  `shopify.refunds`. Checked read only on real data: 26 of 26 refunds and the product rows match Firebase's.

### Fixed
- **Three gaps the Firebase job had** (owner asked, 14 Dec 2026): 12 Ridhi and 2 CPC collections were never saved
  (Firebase's older Shopify API version hides them; Flowmerce's sees them); stock held at Shopify's **Amazon
  Fulfillment** location was dropped (now read, saved as an `amazon_fba` location); pictures shared by two listings
  stayed with one of them. The last two need `new-database-sql/sync_catalog_pictures_locations.sql` (undo file
  beside it) run before the catalog job is switched on.

### Changed
- The orders job's run log, thread, Shopify login and retries moved into `sync/job_runs.py` and
  `sync/shopify_store.py` so every sync job shares them. The orders job works as before (its 47 tests unchanged).

## 2026-12-14 (Sync: the Shopify orders job moves from Firebase into Flowmerce, switched off)

### Added
- **The Shopify orders copy now exists in the Flowmerce backend** (owner, 14 Dec 2026: the Firebase backend that fills
  the shared database will close). New module `modules/sync/`: every 15 minutes, for Ridhi then Cotton Print Club, the
  orders changed since the last run (10-minute overlap) are read from Shopify with the store's own sync app and saved
  through the database's own functions, one page at a time, exactly as Firebase does. No note text, names, emails,
  phones or street addresses are passed on. **Off** until `NEW_DB_FLOWMERCE_FILLS` lists `shopify.orders`; needs
  `FLOWMERCE_RBP_CLIENT_ID` / `_SECRET` and `FLOWMERCE_CPC_CLIENT_ID` / `_SECRET` on the Droplet. Checked on 50 real
  orders (read only, nothing saved): the rows match what Firebase saved, field for field.
- Plan for the whole move: `docs/plans/sync-backend-move.md` (steps 2-5: refunds, catalog, Amazon MCF and FBA,
  analytics, instant updates).

## 2026-12-14 (the public GitHub Pages demo removed)

### Removed
- The public demo website at ridhiblockprint.github.io/flowmerce (owner, 14 Dec 2026: "delete the demo thing",
  website only). The CI jobs `Build demo for GitHub Pages` and `Deploy demo to GitHub Pages` are gone, with what only
  that build used: the static-export branch of `frontend/next.config.mjs` and the pre-built article pages in
  `app/articles/[id]/page.jsx`. GitHub Pages is switched off for the repository. The demo figures stay: the local
  `frontend-demo` preview and the screen tests use them. Way back: revert this change and switch Pages on again
  (Settings → Pages → Source: GitHub Actions).

## 2026-12-14 (the `cryptography` dependency removed)

### Removed
- `cryptography` from the `seo` extra in `pyproject.toml` (owner, 14 Dec 2026: "remove the unused cryptography
  package too"). It sealed each person's Supabase tokens in `identity.py`, which was removed with the old Supabase
  sign-in the same day; no Flowmerce code imports it any more. It stays installed because `google-auth` needs it,
  so the image and memory use do not change. Way back: add the line again.

## 2026-12-14 (Five small fixes found while switching on the Droplet's CRO and Creative pages)

### Fixed
- **Every CRO switch takes "on"** (owner's "Yes, start the fixes", 14 Dec 2026). `CRO_CODE_HEALTH`, `CRO_BUNDLES`,
  `CRO_GOAL_PACE`, the six CRO read switches in `cro_config()`, `CRO_HOMEPAGE_READ` and `CRO_HOMEPAGE_IDEAS` took only `true`/`1`/`yes`, so
  `CRO_BUNDLES=on` on the Droplet left bundles off. One reader in `cro/config.py` (`switch_on`, words in
  `SWITCH_ON_WORDS`: on, 1, true, yes; any case) now serves every CRO switch.
- **Video and Static briefs leave the sidebar while `CREATIVE_VERSION_BRIEFS` is off** (they showed, then opened a
  "switched off" note). The server's `pagesOff` list is now one table of sidebar names and switch readers.
- **A blog that publishes itself never updates an existing Shopify article.** If the article is already linked to a
  Shopify article, or Shopify already has one at its address (handle), Flowmerce sends nothing: the request waits under
  Publishing for a person, the calendar slot says why, and the audit log has `publish.auto_refused`. If Shopify cannot
  be asked, the blog also waits for a person and the slot says so. Shopify's article list is read once per automatic
  send. A person's own publish still adopts an existing article as before (the retry-after-a-lost-answer case).
- **An idle Meta ad account is asked for its audience once a day, not every hourly run.** With no spend in the 30 days
  Meta returns no rows, nothing was saved, and the two requests repeated each run. The app now remembers the empty
  window per account until the next day (a restart costs at most one more read; a failed read is still retried).
- **View-only people see no change buttons on CRO and Ads** (team sign-in, the same rule as Shipping). They still see
  the figures, statuses, owners, notes and marks; Sync now, goals, notes, experiments, alarms, the change log, the
  Action plan's statuses, Assign and Start experiment, team tasks, homepage marks, watched brands, the competitor list,
  the Ads goal, diagnosis marks, rules, the live offer and Today's marks are left out. A View-only person never asks
  Claude for a new CRO plan, not even the automatic first ask. No CRO text tells them to press a button they do not
  have. The server already refused all of these.

### Tests
- `tests/unit/cro/test_switch_words.py` (new), and new tests in `tests/integration/seo/test_http.py`,
  `tests/unit/seo/test_auto_publish.py`, `tests/unit/ads/test_audiences.py`, `frontend/tests/routes.test.mjs` and
  `frontend/tests/access-on-screen.test.mjs`. A broken copy of each fix made its tests fail. The reviewer's first read sent it back (a Shopify failure during the new check
  crashed the blog step, `CRO_HOMEPAGE_READ`, button hints, a second Shopify read); all four fixed and tested.

### Not checked
- No browser check of a View-only sign-in: on this computer everyone is "full". Checked by reading the source (tests)
  and the build only.

## 2026-12-14 (Ads > Checks and CRO promo codes: no wait for Shopify's code list)

### Fixed
- **Ads > Checks took 4.3 s on the first open each hour** (owner asked, 14 Dec 2026). Shopify's list of live discount
  codes (872 for Ridhi, 652 for CPC) takes 3-4 s to read and was kept an hour, so the first person each hour waited.
  Now, once the hour is up, the last list is answered at once while a fresh one is read in the background; a list
  older than 3 hours is not used, and the page waits for Shopify as before. A failed background read keeps the last
  list, goes to the log and is tried again after 10 minutes. CRO's Discount codes card uses the same reader. Measured
  locally: 4.26 s before, 0.00 s after the hour. `cro/shopify.py`, tests in `tests/unit/cro/test_promo_codes.py`.
  Undo: revert this change; no setting or stored data is involved.

## 2026-12-14 (CRO Homepage ideas: Claude's "Ideas for this week", phase B)

### Added
- CRO › Homepage ideas › **Ideas for this week**: at most 5 ideas a week for our homepage from Claude (owner's "Haan,
  (a) banao", 14 Dec 2026; `docs/plans/cro-homepage-ideas.md` section 17). Each idea shows:
  - what to change and where;
  - why, with our figures;
  - the brands' own words;
  - how we will know;
  - how sure it is;
  - "We did this" / "Not for us".
- **Code checks every idea** (`cro/homepage_claude.py`): every quote must be in that brand's stored homepage words and
  every figure must match ours, or the idea is left out and counted.
- **When it runs:** weekly, once a store's homepage read is complete, and with "Make new ideas" at most once a day.
- **Routes:** `POST` / `GET /api/cro/homepage-ideas/make`.
- **Switch:** `CRO_HOMEPAGE_IDEAS` (off by default). **Budget kind:** `cro_homepage`, estimate $0.20.
- **Tests:** `tests/unit/cro/test_homepage_claude.py` (new) and `frontend/tests/cro-homepage.test.mjs`; 45
  deliberately broken copies of the code each made a test fail.
- **Reviewer fixes before commit:**
  - other ideas get keys that are new each time ideas are made, so a mark never moves to a different idea;
  - an idea made again since can still be undone;
  - a failed try counts as the day's one press;
  - the weekly call waits while the button's call runs;
  - a refused budget books no cost;
  - quotes match whole words only, ignoring invisible marks;
  - the button also needs `CRO_HOMEPAGE_READ`.

### Changed
- `homepage_ideas.mark` also accepts one of Claude's own ideas (`idea-<week>-<n>`).
- The page answer carries `ideas`, and the weekly read asks for ideas once it is complete.

### Known limits
- Ideas need at least 2 watched brands read; Cotton Print Club has none yet.
- The cost of a live call is not yet measured.

## 2026-12-14 (CRO Homepage ideas: "Did it work?")

### Added
- CRO › Homepage ideas › **"We did this" / "Not for us"** on each idea of "What other brands do that we don't", and a
  **"Changes we made"** card (owner's "Haan, banao", 14 Dec 2026; `docs/plans/cro-homepage-ideas.md` section 16).
  "We did this" asks the day the change went live, writes one CRO change-log line and starts one 14-day check of the
  homepage's order rate in CRO › Experiments; the card shows how far the check is ("Checking: day 5 of 14"), links to
  the result, and GA4's weekly homepage order rate before and after. `POST /api/cro/homepage-ideas/mark`.
- Tests in `tests/unit/cro/test_homepage_ideas.py` and `frontend/tests/cro-homepage.test.mjs`; 30 deliberately broken
  copies of the code each made a test fail (35 after the reviewer's fixes).
- Reviewer fixes before commit: the day box uses the store's own day (it refused saves made in India before 10:30
  in the morning), each new week's row starts with the current marks so they never age out, a retry with the note
  changed reuses the change-log line, and a store row without a usable time zone counts days in UTC instead of failing.

### Changed
- The Homepage ideas answer reads up to 14 stored weeks of our figures (was 1), for the marks and before / after.

### Known limits
- A before and after is not a fair test, least of all over Christmas; Shopify's check covers all devices together; the
  weekly "after" figure comes about 4 weeks after the change.

## 2026-12-14 (Flowmerce's own sign-in, step 7: the Supabase sign-in code removed)

### Removed
- Owner, 14 Dec 2026 ("remove the old supabase sign-in code now"), after two days of the team on the own sign-in:
  the Supabase Auth sign-in (ADR 0012's password check) is gone. Deleted `modules/seo/identity.py`,
  `modules/seo/team_supabase.py`, `tests/integration/seo/test_supabase_identity.py`,
  `tests/integration/seo/test_team_supabase.py` and `tests/fixtures/supabase.py`. The settings `FLOWMERCE_SIGN_IN`
  and `FLOWMERCE_SUPABASE_KEY` are no longer read; the Droplet's two lines are harmless until the owner deletes them.
- Settings → Team no longer sends `signIn` or `canAddPeople`; the screen's "needs the Supabase secret key" notes and
  its Supabase wording are gone (`teamAccess.jsx`, `lib/team.mjs`, `lib/passwords.mjs`).

### Changed
- Flowmerce's own sign-in is on whenever the hosted copy has `FLOWMERCE_SUPABASE_URL` and
  `FLOWMERCE_SUPABASE_SECRET_KEY` (`config.own_sign_in_on`). Without them the owner key and the server's local
  accounts sign in, as before ADR 0012, and the server says so at start. So a lost key line re-opens the owner key
  as a full admin even after an owner has a password (before, it fell back to the Supabase sign-in, where the owner
  key signed nobody in).
- What the own sign-in borrowed from `identity.py` moved into its own files: the HTTP client (with `set_transport` for
  tests) into `accounts_store.py`; the local record each person mirrors, the store-to-brand map and the record's
  password marker into `accounts.py`. The marker keeps its old value, `disabled$supabase`, because records hold it.
- `team.py` calls `team_accounts.py` directly (no `backend()` choice); its errors are `team_accounts.TeamError`.
- The tests of what each section allows moved to `tests/integration/seo/test_accounts_access.py`, and the Team rules
  that were only tested against the Supabase stand-in were added to `test_team_accounts.py`.
- ADR 0012 is marked superseded by ADR 0014; the hosting guide, setup guide, `.env.example`, roadmap (D10) and file
  registry follow.

### Not done
- The owner's and admin's old logins in Supabase's shared `auth.users` are untouched (they no longer open Flowmerce);
  deleting them is a live data change for its own yes. The local `identity_sessions` table is no longer used or
  made; existing copies are left as they are. `cryptography` in `pyproject.toml` was only for `identity.py`; it is
  left for a separate clean-up.

### Way back
- Revert this change and deploy again. There is no settings switch back any more.

## 2026-12-12 (Ads: Checks covers planned ads, vertical versions, scaling ad sets, fresh creative and page loads)

### Added
- **Ads > Checks, point 7 of the team's feedback** ("every running and planned campaign has the right landing page and
  the creatives it needs"; owner chose each part, no switch):
  - **Planned ads:** ads built in Meta and never spent (paused, or in review), made in the last 30 days, get the same
    checks as live ads (landing page, offer and codes, a vertical version, a new ABO ad set's budget), marked
    "Not live yet". An ad with any saved spend is never planned, even before its lifetime total is refreshed.
  - **Vertical version:** an ad whose images and videos have no 9:16 one (Meta crops it for Stories and Reels). Ads
    shown from an existing post and carousels are not judged.
  - **Video and still mix:** a CBO scaling campaign whose live ads are all videos or all stills.
  - **Ads per scaling ad set:** a live CBO ad set with fewer than 3 live ads (ABO test ad sets are left alone).
  - **Fresh creative:** a product line still spending with no new ad made in 30 days.
  - **Page loads:** an ad with 30+ clicks to the site in 7 days where under 70% reach the page (to look at; a rule of
    thumb, Meta sets none). From figures already saved.
  - The four numbers are on Ads > Rules ("Set-up checks").
- **Ads > Today:** page, budget, ads-per-ad-set, fresh-creative and page-load problems become "Set-up check" cards
  (page loads at Medium confidence); a planned ad's card says "Not live yet". The vertical and mix checks stay on
  Checks, as nearly every square picture would otherwise fill Today.
- **The Ads sync's picture step** (once per ad): which images and videos each live or planned ad uses and their size,
  read from Meta's image library and the ad account's video library (Meta refuses a single video's details to this
  app), at most 100 ads a run, into the new table `flowmerce.ads_ad_media` (`new-database-sql/ads_media.sql`, not run
  yet). Until it is run the vertical check waits and the page says so, as it does for ads whose pictures are not
  read yet or that Meta gave no size for. A problem is logged and never fails the sync.

### Undo
- Restore the code saved in `backups/ads-campaign-checks-2026-12-12/` (`meta.py`, `data.py`, `sync.py`,
  `setup_checks.py`, `service.py`, `metrics.py`, `today.py`, `adsChecks.jsx`, `lib/ads.js`, the demo, the four test
  files there), delete `tests/unit/ads/test_ad_media.py`, and run `new-database-sql/ads_media_rollback.sql` if
  `ads_media.sql` was run. For the docs, delete this entry and the point-7 words in `docs/FILE_REGISTRY.md` and
  `docs/plans/ads-module.md`.

## 2026-12-12 (CRO Homepage ideas: "Where our homepage visitors go")

### Added
- CRO › Homepage ideas › **Where our homepage visitors go** (owner's "Haan, phase 1 banao", 12 Dec 2026;
  `docs/plans/cro-homepage-ideas.md` section 15): GA4's 8 most-opened pages after our homepage, each with the parts of
  our homepage that link to it, the parts whose links lead to none of them, Clarity's average scroll in words, and
  the links to Clarity's own heatmap. Phones and computers apart; large plain text. New `cro/homepage_attention.py`.
- Tests: `tests/unit/cro/test_homepage_attention.py`, more in `test_homepage_read.py`, `test_homepage_ideas.py` and
  `frontend/tests/cro-homepage.test.mjs`; 23 deliberately broken copies of the code each made a test fail.
- Reviewer fixes before commit: GA4 paths are folded like the links (a product opened from a collection, a market's
  language folder), our myshopify.com address counts as ours, an odd `%` in a page path no longer breaks the page,
  an empty device's figures no longer raise, and the wording says only what the figures show.

### Changed
- The weekly homepage read keeps up to 20 link targets per part of the page, for our own homepage only (watched
  brands are stored without them); the page's side-by-side view does not receive them.

### Known limits
- Fills in after the next weekly read of our homepage (older reads have no links). Only the 8 most-opened next pages
  are known. A page linked from several parts is shown under each: GA4 says which page was opened, not which link was
  pressed. The weekly reader was refused (403) by both our stores from the local computer on 12 Dec 2026.

## 2026-12-12 (Shipping: an Amazon hand-off's Journey follows the partner's parcel)

### Fixed
- **Order panel, Journey:** an Amazon MCF order Amazon handed to FedEx or UPS (#8268 CPC on the live site, 12 Dec
  2026) listed Amazon's old number as a second "Parcel dispatched", Amazon's stale word as the latest scan and no
  delivery, while the FedEx parcel below it said delivered. The Journey now takes its parcel lines from the panel's
  own parcels (`production.with_parcels`), so it shows one dispatch, the newest scan the parcel lists and the delivery.
  A sent parcel the panel does not list (dispatched before the tracking window) keeps its lines from the raw rows,
  and a parcel's latest scan is the newest of its listed scans and its own last scan (# RBP8268: FedEx's stored list
  stopped before the delivery). Only with `SHIPPING_ORDER_JOURNEY` on. Tests: `JourneyFromPanelParcelsTest` in `tests/unit/shipping/test_order_desk.py`.
  Undo: revert this change (`api._with_story` back to `_order_story` alone).

## 2026-12-12 (Ads: whole-account device, placement and age suggestions, on Audiences and Today)

### Added
- **Ads > Audiences, "Whole account"** (team feedback, 12 Dec 2026, point 6: change suggestions strictly from data;
  owner approved, no switch). The first choice of the product picker judges every campaign together, in four lists:
  device (tablets = iPad and Android tablets together), platform and placement, the full combination, and age and
  gender. Same rule as the product lines, against the whole account: spent 1.5× the account's cost per purchase and
  sold nothing, or ROAS under 50% of the account's (both on Ads > Rules). From Meta's saved 30-day read: no new Meta
  calls, no Claude.
- **Ads > Today, "Placement or audience" cards** for the flagged device, placement and age rows (not the full
  combinations, which overlap them and are thin). Money at stake per day: all of a no-sale row's spend; for a low-ROAS
  row, the part that missed the account's ROAS. Medium confidence (Meta's estimates). Done / Later / Dismiss as usual.
  Today reads the saved figures once more (one small database read); until `ads_audience.sql` is run there are none.

### Changed
- A row Meta could not name (unknown placement or gender, devices other than phones, tablets and desktop) is shown but
  never flagged, on product lines too: nobody can exclude "unknown" (live read, 12 Dec 2026: most of Ridhi's no-sale
  rows were of this kind).

### Undo
- Restore the code saved in `backups/ads-account-audiences-2026-12-12/` (`audiences.py`, `service.py`, `today.py`,
  `today_service.py`, `adsAudiences.jsx`, the demo, `test_audiences.py`, `demo-ads.test.mjs`), and remove the additions
  at the end of `tests/unit/ads/test_today.py` and `test_today_service.py` (and the `no_audience_read` fixture there).
  For the docs, delete this entry and the point-6 words in `docs/FILE_REGISTRY.md` and `docs/plans/ads-module.md`
  instead of restoring their copies: other work has changed those files since. No SQL to undo.

## 2026-12-12 (Ads: Audiences, who buys each product, where, and what to remake)

### Added
- **Ads > Audiences** (team feedback, 12 Dec 2026, point 5; owner approved, no switch). One product line at a time:
  - **Who buys:** Meta's 30-day spend, purchases and ROAS by age and gender, and by platform, placement and device
    (Meta's own estimates). Read once a day by the Ads sync, two Meta requests per brand, into the new table
    `flowmerce.ads_audience` (`new-database-sql/ads_audience.sql`, not yet run; undo `ads_audience_rollback.sql`).
    Until it is run the page says so and shows the rest.
  - **To look at:** a segment that spent at least 1.5× the line's cost per purchase and sold nothing, or sold at under
    50% of the line's ROAS, with what to do (a value rule, or excluding the placement). Both numbers are on Ads > Rules,
    "Audiences". Suggestions only.
  - **Where buyers live:** US states by items sold of that product, from Shopify's sales report for the same days
    (counts and sales only, no customer detail; Meta gives no purchases by state or city), counted in the store's own
    days. One report a day per brand; if it ever reaches its 5,000-row limit the page says counts may be low. A store
    product joins a line by what it is (Shopify's product type, else whole words of its title: tablecloth, runner,
    quilt, pillow or cushion, tree skirt), then a tablecloth by its shape, so napkins, placemats and a stripe table
    runner never count as tablecloths (checked on both stores' real titles, 12 Dec 2026).
  - Spend in campaigns whose name names no product is stated in the page's opening line, since it is in no line.
  - **Remake for this product:** up to 3 proven ads (Creatives' proven rule) of a related line not yet shown in this
    line's campaigns, and the line's best running ad to test them against. Related lines (owner): rectangle, round
    and stripe tablecloths and table runners; quilts and pillow covers; tree skirts stand alone.
- Read-only towards Meta and Shopify.

### Undo
- Delete `ads/audiences.py`, `frontend/src/components/adsAudiences.jsx` and `tests/unit/ads/test_audiences.py`; restore
  the files saved in `backups/ads-audiences-2026-12-12/` (`meta.py`, `data.py`, `sync.py`, `service.py`, `api.py`,
  `metrics.py`, `Ads.jsx`, `lib/ads.js`, `routes.mjs`, the demo, the two screen tests and the three docs) and remove
  the `audience_saved` line from `tests/unit/ads/test_sync_service.py`. If the SQL was run, run
  `ads_audience_rollback.sql`.

## 2026-12-12 (Ads: ABO → CBO, winners to move with the changes to make)

### Changed
- **Ads > ABO → CBO** (was "ABO to CBO gap" under Advanced; team feedback, 12 Dec 2026, point 4; owner approved, no
  switch). Now in the main Ads menu.
  - **The rule:** a test ad still running in testing with at least 8 purchases and a ROAS above 1.9 since it started
    (two new settings on Ads > Rules, "ABO → CBO"). Paused test ads are no longer listed. The old rule (ROAS 2.2,
    3 purchases, $220) stays for Creatives' proven ads and Today's test results (owner).
  - **Changes to make**, per scaling campaign, in order: pause its weakest delivering ads (lowest 7-day ROAS, the
    biggest spender first among equals) when the winners would take it past its most delivering ads (Rules, 8); add
    each winner as a new ad from its existing post so likes and comments come with it; keep the test ad running; raise
    the daily budget by at most one budget step (20%). A scaling campaign already past its most ads is named even with
    nothing to add. Delivering means running now and spent in the last 3 days. A test campaign whose name names no
    product says there is nowhere to move its winners.
  - **Today:** the "Scale a winner" cards name the post, what to pause first and the budget step, and open ABO → CBO.
  - Read-only: Flowmerce changes nothing in Meta.

### Undo
- Delete `tests/unit/ads/test_graduation.py`; restore the files saved in `backups/ads-graduation-2026-12-12/`
  (`metrics.py`, `service.py`, `today.py`, `Ads.jsx`, `lib/ads.js`, `routes.mjs`, the demo, `demo-ads.test.mjs`,
  `routes.test.mjs` and the three docs), or remove by hand: `move_cbo_*` settings, `ready_for_cbo`, `cbo_move`,
  `_gap_row`, `_cbo_moves`, `_move_steps`, `CboMove`. Saved `move_cbo_*` values on Ads > Rules are ignored once the
  settings are gone. No database change.

## 2026-12-12 (Ads: Checks, set-up mistakes on live ads)

### Added
- **Ads > Checks** (team feedback, 12 Dec 2026, point 3; owner approved, no switch): every live Meta ad (catalogue ads
  left out) and every new ABO ad set, both brands, checked for set-up mistakes. Its own sidebar page under Today.
  - **Landing page:** the product the ad set's name (else the campaign's) names, against the page the ad's link opens,
    read from the store's saved products and collections. A quilt ad opening a tablecloth, a square tablecloth ad
    opening a rectangle one, or a page no longer on sale is *to fix*; the home page, another page or a product
    Flowmerce has not read is *to look at*. Ads with no saved link (made from an existing post) are counted in a note,
    not judged.
  - **Offer and code:** the ad's words against the live offer (Ads > Rules) and the store's live discount codes
    (Shopify, read only, kept 1 hour): an ended sale, a bigger discount than the live one, or a code the store does not
    have ("code", "promo code", "coupon code" or "discount code" followed by a code in capitals). Offers inside a
    picture or video cannot be read. Shopify's reader keeps only the first code of each discount, so the second code
    of a multi-code discount would be called not live.
  - **Budget:** a new ABO ad set (oldest ad under 7 days old) above $20 a day.
  - Wrong ones first, then by money spent in 7 days; a fixed ad moves to *Clear* on the next read. Nothing is saved.
  - A name's "Round 2" is a test round, not a round tablecloth. A store reader that fails on the database is named
    in a note and that check is skipped; any other error fails the page loudly.
- **Today: "Set-up check" cards** for the clear landing-page and budget mistakes, linking to Checks. Today never waits
  for Shopify's codes.

### Changed
- Today's *Old sale text* cards now compare the ad with the live offer: a discount the live offer gives is no longer
  flagged, and with no live offer the 70% cap applies as before.

### Undo
- Delete `src/flowmerce/modules/ads/setup_checks.py`, `frontend/src/components/adsChecks.jsx`,
  `tests/unit/ads/test_setup_checks.py` and `test_checks_service.py`; remove the Checks parts of `ads/service.py`
  (`checks`, `setup_inputs`, `setup_problems` and helpers, `_old_offer_cards`' live offer), `ads/api.py` (`/checks`),
  `ads/today.py` (`setup_cards`, the `setup` group), `ads/today_service.py` (the set-up source), `metrics.discounts_in`,
  and the frontend lines in `lib/ads.js`, `lib/routes.mjs`, `views/Ads.jsx`, the demo and their tests. No database
  change.

## 2026-12-12 (Ads: the Overview's MER tile is called ROAS)

### Changed
- **Ads > Overview: the big "MER" tile and its daily chart are called "ROAS"** (team feedback, 12 Dec 2026; owner
  chose plain "ROAS"). The figure is unchanged: store sales for every $1 of all ad spend, bulk orders left out; the
  tile's help says it is also called MER. The daily and weekly sales strip, and the Company view (top bar on All:
  "Company ROAS" tile, its chart, the brand cards and its note) say "ROAS" too. The smaller "Meta ROAS" tile (sales
  Meta claims) stays. The Rules settings and Today's wording still say MER.
  Undo: once committed, revert the commit; before that, copy `views/Ads.jsx`, `components/adsOverview.jsx`,
  `demo/modules/ads.js`, `ads/service.py` and `tests/ads-layout.test.mjs` back
  from `backups/ads-mer-to-roas-2026-12-12/` and remove this entry.

## 2026-12-12 (Shipping: Amazon-shipped website orders follow Amazon's tracking)

### Changed
- **Shipping: AFTN orders without a TikTok id follow Amazon's tracking** (owner, 12 Dec 2026). Website and other
  sales-app orders the team sent with Amazon shipping (AFTN number) are now linked to their Amazon MCF order by brand
  + Shopify order number, if Amazon received that MCF order from the day before the order up to 60 days after it
  (`AFTN_ORDER_MATCH_DAYS`). Until now only TikTok orders were linked (by TikTok order id, which still wins); the
  rest counted as delivered without proof. Live data: all 27 such orders link (17 delivered by Amazon, 10 from
  May-June with no Amazon status keep the 2 Dec fallback), so nothing reopens today; new ones show in transit,
  delayed or "Waiting for Amazon tracking". `board.link_aftn`, `_in_order_window`, `_package_to_follow`; tests in
  `tests/unit/shipping/test_board.py`. Undo: drop the order-number branch in `link_aftn` and its six tests.

## 2026-12-12 (Ads: more figures per campaign and ad set)

### Added
- **Ads > Campaigns: column sets Money, Delivery and Funnel** (team feedback, 12 Dec 2026: more data per campaign
  and ad set to judge a campaign's health). Campaign, Spend and ROAS always show. Money: sales, purchases, cost per
  purchase, average order, 3-day ROAS. Delivery: impressions, CPM, clicks, CTR, CPC, hook rate. Funnel: page views,
  add to cart, checkouts, each step's rate and cost per add to cart. Every figure shows its change against the
  comparison days. Ad set rows (and Google's ad groups) carry the same figures as their campaign. Figures come from
  the rows Flowmerce already saves: no new Meta or Google call, still one request (`/api/ads/campaigns`, 1.07 s on a
  first read of Ridhi's live data). Reach and frequency are left out (they would need their own Meta read), and
  so is a click-to-page rate: Meta counts more page views than outbound clicks (108% on live data). Meta's "Clicks"
  are outbound clicks (people who left Meta for the site); Google's are all clicks. "Checkout → buy" is purchases
  of checkouts (`checkout_buy_rate`); an ad's own `purchase_rate` stays purchases of add to cart.
  `metrics.row_figures`, `metrics.figures_without_funnel`, `metrics.add_up`; tests
  `tests/unit/ads/test_campaign_figures.py`.
  Undo: once committed, revert the Ads commit. Before that, copy back only the code and test files from
  `backups/ads-columns-2026-12-12/` (metrics.py, service.py, lib/ads.js, views/Ads.jsx, demo/modules/ads.js,
  test_google.py, demo-ads.test.mjs), delete `tests/unit/ads/test_campaign_figures.py`, remove these Ads lines
  from the docs by hand and restart the app. No database change.

### Removed
- The campaign rows' `prev_spend` and `prev_roas` (and `service.camp_prev`): nothing read them once the comparison
  figures moved under `prev`. An ad's own `prev_spend` and `prev_roas` stay (Creative's briefs read them).

### Fixed
- Meta campaigns' CTR showed "—" although the clicks were saved.

## 2026-12-12 (Shipping: the order desk, behind SHIPPING_ORDER_JOURNEY)

The owner asked, as a shipping and production head would, for In production to work like the shipped orders, for a
Delivered section and for one search that opens any order's whole journey. Everything is behind the new setting
`SHIPPING_ORDER_JOURNEY` (off by default); while it is off every page is as before.

### Added
- **In production, order panel:** an order opens the same panel as a shipped order (journey, team actions, notes, order
  check). New buttons for an order not dispatched yet: **Cancelled**, **Refunded**, **Moved to another process** (says
  where it went) and **On hold** (says why). They are saved in Flowmerce only (`shipping_order_marks.production_*`,
  four new columns added on start); Shopify is never changed. Cancelled, Refunded and Moved take the order off the
  list into "closed before dispatch"; On hold keeps it listed with its reason. Each can be undone.
- **In production, stage filters** with counts: Not started, Fabric ready, Cutting, Stitching, QC, Press, Ready, Ready
  2+ days not sent, With Amazon, Waiting for printer, Out of stock, On hold. **"Received, not started"** (not in the
  ERP yet, or only planned) is its own figure beside the age groups. An order Ready in the ERP for 2+ calendar days
  (India time) and not dispatched gets a red "Ready, not sent" pill.
- **Shipments > Delivered:** parcels delivered in the last 60 calendar days in India time (today included), newest
  first, with the delivery date. Shown only there and in the order search, never in the active lists or figures
  (owner, 12 Dec 2026). The window is set once on the server (`DELIVERED_SHOWN_DAYS`); the screen shows its number.
- **Overview > Find an order:** an order or tracking number (3+ letters or digits) finds the order wherever it is (not
  dispatched, closed before dispatch, a shipping section, delivered, resolved, cancelled), the order with that number
  first, at most 5 results (owner); opening it shows its whole journey (placed, production step, Amazon, each parcel's dispatch, scans, delivery).
  An order dispatched longer ago than the board follows (120 days, Amazon 45) says "Dispatched, older than the tracking
  window", never "not dispatched". `GET /api/shipping/find`.

### Changed
- The order panel's save answers with the journey too, so it stays on screen after a save.
- `/api/auth/me` lists `shippingJourney` in `pagesOff` while the setting is off.
- With the setting off the server answers as before too: the save route refuses the production actions ("Unknown
  action.") and notes on orders the board does not track (404), and Delivered and its export list nothing.
- A failed save in the order panel keeps the reason the person typed.
- Order search: an order with one parcel delivered and another still open says "Shipping: <section> · 1 of 2
  parcels delivered", not "Delivered" (owner spotted #RBP8727, 12 Dec; it stays open by the 4 Dec rule).
- Order panel (owner, 12 Dec): the Stock card shows only for an order accepted but not in production yet (not in the
  ERP, or only planned) and not closed by the team; other orders send no stock read. A dispatched order's journey has
  no production step any more, and the line under "Journey" gives its carriers' word instead. A parcel's tracking
  history shows its 5 newest scans with "Show all N scans" for the rest. Order search shows at most 5 results.
- Amazon (MCF) hand-offs as one parcel, behind the new setting `SHIPPING_MCF_ONE_TRACKING` (off): when Amazon's record
  says Amazon Logistics and Shopify names the delivery partner (or the other way round) for the same box, shipped
  within a day from Amazon's location, the board shows one parcel with the partner's number, and that number's
  history; Amazon's number stays as a reference line. Never paired: two different partners, a blank or "Other"
  carrier, or a parcel sent from India (the hub puts the order's Amazon link on every parcel, so that link alone is
  not proof; reviewer). On the 12 Dec data: 4 doubled parcels become one, all delivered; no order changes list. With
  the ERP's production steps unreadable, no order shows the Stock card (each would look not started), and the log
  says why.

- **Stock on the order journey:** the order panel lists each item with its stock in India and at Amazon (FBA), each
  figure with its date. Tables chosen by the owner 12 Dec: `planning.india_stock` (one row per SKU; a one-time copy
  from the ERP of 14 Nov 2026, shown "as of 14 Nov" by the owner's choice) and `flowmerce.fba_stock` (the order's own
  store). A SKU a list does not hold says "not found", never 0. Read from a new read-only view
  `flowmerce.order_stock`, one small request per panel; `new-database-sql/shipping_order_stock.sql` was **run by
  the owner on 12 Dec** (undo: `shipping_order_stock_rollback.sql`): of the last 60 days' order items, India stock was
  found for 73% (CPC) and 57% (Ridhi), Amazon stock for 79% and 65%, every Amazon match in the order's own store. The
  stock read takes about 0.05 s per panel once warm.

### Not done yet
- India stock is not kept up to date: the copy into `planning.india_stock` belongs to the ERP project, not Flowmerce.
- Unsent orders older than 60 days are still not read (the database view stops there).

Undo: remove `SHIPPING_ORDER_JOURNEY` (every page as before; saved marks stay unused). To remove the code, revert this
change; the four `production_*` columns can stay, nothing else reads them.
## 2026-12-12 (CRO Homepage ideas: "They do it, we don't")

### Added
- CRO › Homepage ideas › **They do it, we don't** (owner's "Haan, phase A banao", 12 Dec 2026;
  `docs/plans/cro-homepage-ideas.md` section 14), from the competitor research of the same day: ten things a homepage
  can do to sell (order-by date for delivery, gift card, gift guide, shop the look, heading on the first screen, craft
  near the top, store rating, loyalty, free gift over an amount, press), ours against the watched brands read this
  week, what they show and we don't first. Each tick keeps the words it came from ("See the words"). Same answer as
  the page, so still one request on open.
- `cro/homepage_signals.py` (pure) and `GET /api/cro/homepage-sites/suggest`: "From the competitor list" in Brands we
  watch offers the store's active direct competitors that have a website in CRO › Competitors' list, asked only when
  pressed.
- Tests: `tests/unit/cro/test_homepage_signals.py`, more in `test_homepage_ideas.py`, `test_homepage_read.py` and
  `frontend/tests/cro-homepage.test.mjs`; 22 deliberately broken copies of the new code each made a test fail, and 16
  more after the reviewer fixes.
- Card made plain and readable (owner, 12 Dec 2026): "What other brands do that we don't", with "Ideas to try" (each with why it helps,
  "What we can do" and the brands' own words), "We already do this" and one line for what nobody shows; text 14-21 px
  instead of 11.5-12.5 px; each signal in `homepage_signals.py` now carries a plain `todo` line.
- Reviewer fixes before commit: free shipping, delivery, gift wrapping or monogramming "with every order" is no free
  gift; loyalty needs a programme word; "featured in our ..." is no press; a rating needs its number (and "175k+
  reviews" counts); more order-by forms; "From the competitor list" reads nothing while `CRO_COMPETITORS` is off; the
  page reads only the listed sites' rows; Updates says when no watched brand was read.

### Changed
- Brands we watch: at most 12 per store (was 6). Ridhi's suggested list is now the playbook's direct competitors this
  reader can read (John Robshaw, Heather Taylor Home, Pomegranate, August Table, Juliska, Kim Seybert, Furbish Studio,
  Maison d'Hermine, Amanda Lindroth, Block Shop) instead of the list with Brooklinen and Parachute. A saved list is
  not changed.

### Known limits
- Only the headings, buttons and first 240 characters of each section's text are kept by the read, so words further
  down are missed; "near the top" is by section order. Non-Shopify pages and pages built in the browser are not read.
- On 12 Dec 2026 Cloudflare refused the reader on 11 of 15 sites from this computer; not yet checked from the Droplet.
- None of the 16 direct competitors has a website in the competitor list yet, so "From the competitor list" offers
  none until the team adds them (CRO › Competitors, Edit list; that page is behind `CRO_COMPETITORS`).

## 2026-12-12 (Flowmerce's own sign-in: nobody is made to change their password)

### Changed
- Owner, 12 Dec 2026, after the first sign-in on the Droplet: the password an owner or admin gives on Settings → Team
  works straight away and stays until the person changes it themselves (account menu → Change password). The forced
  "Choose your own password" box, and the server's hold on every other call until a password was chosen, are removed
  (`accounts.py`, `app.py`, `api.py` no longer sends `mustChangePassword`, `Shell.jsx`). New people and resets save
  `must_change_password = false`; the two people moved across on 12 Dec still carry `true`, which nothing reads now.
  A reset is recorded in the table's history as "password_set", with the owner or admin who gave it as the actor.
- The owner key still signs in as the owner only until an owner has a password; the owner sets one from the account
  menu when they want.

### Fixed
- Typing in the forced password box pulled the cursor back to the first field on every key (the box was rebuilt with
  a new close action each time, and the dialog re-focused on every rebuild). The box is gone, and `Dialog`
  (`overlays.jsx`) now focuses once when it opens, whatever the screen around it passes.

### Not checked
- No browser check: the Change password box only shows in the hosted app with a real sign-in (the demo has no account
  menu). To check after the deploy: open account menu → Change password and type in each box.

### Way back
- Revert this change; or, as before, unset `FLOWMERCE_SIGN_IN` on the Droplet and restart.

## 2026-12-12 (Flowmerce's own sign-in, steps 1-4: behind a switch, off)

### Architecture
- ADR 0014 (owner, 12 Dec 2026): Flowmerce's logins move out of Supabase's shared sign-in store into its own locked
  table `flowmerce.auth` (`new-database-sql/flowmerce_auth.sql`, run 12 Dec 2026 on the ERP project).

### Added
- `seo/accounts.py` and `seo/accounts_store.py`: with `FLOWMERCE_SIGN_IN=flowmerce` (plus the Supabase URL and secret
  key) on the hosted copy, Flowmerce checks passwords against that table. Eight wrong passwords in a row pause the
  account for 15 minutes, kept in the table. A new or reset person must choose their own password before anything
  else opens (the server refuses other calls; the Change password box opens by itself and cannot be closed). The
  owner key signs in only until an owner has a password. Each session reads its person again once a minute.
- `/api/auth/me` says `identity: "flowmerce"` and adds `mustChangePassword` and `hasPassword` to `access`.
- Tests: `tests/unit/seo/test_accounts.py`, `tests/integration/seo/test_accounts_sign_in.py`, the stand-in table
  `tests/fixtures/accounts.py`, and the current-password rule in `frontend/tests/session.test.mjs`.
- Step 3, `seo/team_accounts.py`: with the own sign-in on, Settings → Team keeps people, their stores and the named
  roles in the new tables. A person and their sign-in are one row, added in one step (no half-made person to undo);
  a new or reset person must choose their own password at their next sign-in, and a reset signs them out everywhere
  at once and clears any pause. Any person may be reset (every sign-in in the table is Flowmerce's own). A role or
  access change applies at the person's next click. Every change names the owner or admin in the table's history.
  The page still makes one request when it opens (four table reads behind it). The screen's wording follows the
  sign-in (`teamWording`, `isOnlineTeam` in `frontend/src/lib/team.mjs`); with Supabase sign-in it is unchanged.
  Tests: `tests/integration/seo/test_team_accounts.py`, `frontend/tests/team.test.mjs`.

### Changed
- `identity.enabled()` is off while the own sign-in is on, so only one of the two ever signs people in
  (`config.own_sign_in_on`). The local people list cannot be changed under either online sign-in.

- Step 4, `new-database-sql/flowmerce_auth_move_people.sql`: copies the active owners and admins from today's
  Supabase people list into `flowmerce.auth` (same workspace, role and brands, no password, `moved_from_user_id`
  kept). Dry run on 12 Dec 2026: 2 people (1 owner, 1 admin), no picked brands, nothing to refuse, no other members
  on Supabase. Moved on 12 Dec 2026 at the owner's yes; the check showed 2 people (1 owner, 1 admin), none with a
  password, 2 "added" history lines, and the Supabase people list unchanged.

### Known limits
- Off everywhere until step 4 (move the owner and admin across). With the switch on today only the owner key would
  get in, until the owner adds people on Settings → Team.
- A sign-in's own saves (time, wrong-password count, new password) are sent once, not retried, so a wrong password
  is never counted twice; a brief Supabase error during a correct sign-in asks the person to try again.
- Role changes and deletions name the admin's workspace as well as the role (the secret key passes the database's
  row rules), so a role of another workspace cannot be changed from here (reviewer, 12 Dec).
- If the stores picked for a new person cannot be saved, the person is added with no store and the message says so
  (the Supabase path removes the half-made person instead; here the person and sign-in are one row already saved).
- Not checked against the real table: the combined read of a person with their workspace, stores and access role
  (`accounts_store.PERSON`, each link named by its constraint, checked in the database on 12 Dec). The tests use a
  stand-in; the first real read is at step 4.
- A wrong password for a real account also saves its count (one more database write), so close timing could tell
  that an account exists; the pauses limit how often anyone can try.
- Reviewer fixes before commit: a Supabase outage is tried once a minute with one 5-second try (it could have held
  every page up); a person with no password yet costs the same check as a wrong password; a wrong password whose
  count cannot be saved is still "wrong password" and still counted by the in-memory pauses; the Team and people-list
  wording no longer says Supabase under the own sign-in.
- No browser check yet: the forced Change password box and Settings → Team under the own sign-in need the hosted
  frontend with a test table.

### Way back
- Leave `FLOWMERCE_SIGN_IN` unset (the default). Once set on the Droplet: remove it and recreate the container.

## 2026-12-12 (CRO Offers calendar, phase 1; committed 12 Dec 2026)

### Added
- CRO › Homepage ideas › **Offers calendar** (owner, 12 Dec 2026; `docs/plans/cro-offers-calendar.md`): what each
  homepage offered week by week for the last 12 weeks, newest first, ours first. Each cell shows the biggest store-wide
  discount, the free-shipping threshold, events, a deadline and codes. Above it, one line compares ours with the
  watched brands (biggest discount; free shipping: ours, and how many of theirs offer it with their lowest
  and highest minimum order). Loaded only when the card is opened, so the page still makes
  one request on open. Phones show one brand at a time.
- `cro/homepage_offers.py`: reads the offers from the sections the weekly read already stores (no new outside
  request). A discount on product cards is kept apart from a store-wide one. `GET /api/cro/homepage-offers`.
- The weekly read saves each homepage's offers (`cro_homepage_read.offers`), once `new-database-sql/cro_offers.sql`
  has added that column (undo: `cro_offers_rollback.sql`); until then reads are saved as before. Reads stored earlier
  get their offers from their own sections, up to 100 per run (the whole 12-week calendar in one run).
- Reviewer fixes before commit: the calendar reads only the watched sites, newest week first (brands watched
  earlier could push this week past the row limit); free shipping takes a threshold only from "over / of / on /
  spend $N" or "$N+" (not "free shipping + $25 off"), rounds $49.99 up to $50 and reads "$1,200"; capital words
  ("NO CODE NEEDED") are not codes; "save 30-70%" and "buy one, get one" are read; a product grid's badges and
  product names are no longer store-wide offers; the comparison skips a failed week and brands not yet filled.
- Tests: `tests/unit/cro/test_homepage_offers.py`, more in `frontend/tests/cro-homepage.test.mjs`.

### Done after building
- 12 Dec 2026: the owner ran `cro_offers.sql` in Supabase; the 8 stored reads (7 Ridhi, 1 CPC) were
  filled after a dry run (a second run filled 0).

### Known limits
- Only what the homepage shows: offers in the cart, by email or in a pop-up are not seen. A section's text is kept up
  to 240 characters, so an offer far down a long section can be missed.

## 2026-12-12 (Team sign-in comes to main; live on the Droplet)

Owner, 12 Dec 2026: per-person sign-in with Hidden / View only / Full per section (built on the team-logins branch,
24-25 Nov and 11 Dec 2026) comes to main through a pull request, with GitHub main (ceb1e7d8) brought into the branch first. The same
work reached the Droplet copy through ravikumar7357/ridhi-apps PR #309 (deployed 12 Dec 2026), and the owner switched
it on there the same day by adding `FLOWMERCE_SUPABASE_URL`, `FLOWMERCE_SUPABASE_KEY` and
`FLOWMERCE_SUPABASE_SECRET_KEY` to the Droplet's `.env`. The local app is unchanged: on this computer it still opens
without signing in.

### Fixed
- `tests/fixtures/seo.py` also blanks `FLOWMERCE_SUPABASE_URL`, `FLOWMERCE_SUPABASE_KEY` and
  `FLOWMERCE_SUPABASE_SECRET_KEY`: with them in a developer's `.env`, 29 hosted sign-in tests went to the live ERP
  project and the network guard turned the run red.

### Changed
- `tests/conftest.py`: main's network guard kept, plus the Supabase test fixtures (`tests.fixtures.supabase`).
- Status lines now say the sign-in is live on the Droplet: `docs/FILE_REGISTRY.md`, ADR 0012
  (`docs/decisions/0012-supabase-sign-in.md`), `docs/operations/hosting-digitalocean.md`, and the 11 Dec entries below.

### Way back
- On the Droplet: restore `/opt/flowmerce/.env.before-team-sign-in` and recreate the container on the image it already
  runs (a plain restart keeps the old settings; see `docs/operations/hosting-digitalocean.md`); the one shared sign-in
  works again. Full undo: revert the pull request's merge commit on main (and PR #309 in ravikumar7357/ridhi-apps).

### Not done yet
- Ads, CRO and Creative Strategist still show change buttons to a person with View only; the server refuses the change.
- ADR numbers 0011 and 0012 are each used twice; `teamAccess.jsx` and `lib/team.mjs` read `NEXT_PUBLIC_BASE_PATH`
  directly; no test yet for Home skipping the CRO and Ads reads; `cryptography` is not listed in
  `docs/development/setup.md`; the hosting doc and `lib/clientIp.mjs` still describe the old wrong-password pause.

## 2026-12-11 (Team sign-in: hide what a person cannot use)

Owner, 11 Dec 2026: step 6. Built on the team-logins branch. Apart from the audit export below, the server
already refused all of this, so the change is what people see, not what they may do.

- **Fixed** (security) The audit log could be downloaded by a team member with SEO & Blog at Full: Data management's
  "Export a report" offered it through `/api/data/export/audit`, which the server counted as SEO & Blog's, while
  `/api/audit` was refused. That address is now a Settings address (owners and admins only,
  `section_access.py`), and the list leaves the Audit log out for anyone who does not see that Settings page. Found
  by the reviewer; the gap came with step 3 of this branch and was never live.

- **Changed** Settings follows the server's rule for people who sign in through Supabase: owners and admins see every
  Settings page; everyone else sees only Data management, and only when they may open SEO & Blog (its addresses are
  SEO & Blog's). Someone with no Settings page left gets no Settings link (the Shipping team, the Meta ads team).
  Your own computer, local sign-in and the demo are unchanged (`lib/routes.mjs` `settingsItems`). A Settings address
  typed by hand shows "This Settings page is not part of your access" instead of a failed load (`pageAllowed`).
- **Changed** Shipping at "view" (for example the Meta ads team): Refresh now, Sync MCF sheet now, Check FedEx now,
  Check DHL now, the tracking-sheet check and the team-mark picker are left out, and the order drawer shows what the
  team recorded (checked, flagged, outcome, notes) without buttons. Texts that name those buttons ("then Check
  FedEx now", "Refresh now does it at once") leave that part out too. People at "full" see Shipping as before.
- **Added** `useChangeable(module)` and `useSettingsPages()` in `lib/app.jsx`, so a screen asks the shared rules;
  `frontend/tests/access-on-screen.test.mjs` pins the frame, Data management and the Shipping controls behind them.
- Not done: Ads, CRO and Creative Strategist still show their change buttons at "view" (the server refuses them with
  a message). Their screens have unsaved work in the main folder, so changing them on this branch would clash; each
  is a few lines with `useChangeable` once that work is committed. SEO & Blog hides its buttons through its existing
  permission checks (a person with SEO & Blog at "view" is a Viewer); not re-checked page by page in this step.
  Three links still point non-admins at Settings pages they cannot open: Home's "Data as of" (to Data management,
  for someone without SEO & Blog; Home has unsaved work in the main folder too), and the "set it up under
  Integrations" links on SEO & Blog's figures and Automation. Following one now shows the note above.
- Checks: frontend tests 274 passed; pytest 2,308 passed (30 subtests); ruff and mypy (155 files) clean; deliberate
  breaks of each new rule and guard were all caught (21 on the screens, 1 on the server); reviewer PASS after one
  SEND BACK.
- **Checked in the browser** (2026-12-11, at 1440 and 390 px; two temporary previews of the branch and one test
  sign-in on the ERP project with SEO & Blog and Ads at "full" and Shipping at "view", all removed afterwards; the
  owner set the test password). The menu showed SEO & Blog, Shipping and Ads only; Settings led straight to Data
  management, with no Audit log in its report list, and the server refused the audit workbook (403). Typed
  addresses to Team, Integrations and Audit log showed the lock note; `/settings/xyz` showed "Page not found".
  Shipping had no Refresh now, no Sync, no Check FedEx/DHL and no sheet check; the order drawer showed the
  read-only "Team actions" card with no team-mark picker. Ads > Actions kept its Done and Skip buttons. No
  sideways scroll at 390 px.

## 2026-12-11 (Team sign-in: checked with test sign-ins on the ERP project)

Owner, 11 Dec 2026: step 5. Three test sign-ins (an Ads team person, a Shipping team person, a test admin) and two
test roles were made on the ERP project by SQL, used, and removed the same day; the project is back to 1 member and
no roles. Flowmerce's audit log keeps the history lines of the test changes.

- **Checked against the real Supabase** (branch server code): each person's levels and the server lock per section
  (Ads team: Ads full, Shipping view only, the rest hidden; Shipping team: Shipping only; neither opens Team);
  the Team page (one request, 0.27-0.37 s); a role change reaching its person at their next click; one store only;
  switching off signs out at once; own access refused; Add person and Reset password say the secret key is
  missing; a viewer's own token cannot make itself admin in Supabase (0 rows changed).
- **Checked in the browser** (two temporary previews of the branch, removed afterwards with their 131 MB build
  folder): sign-in as each person, desktop and 390 px; menus show only the person's sections; Home hidden sends
  them to their first section; the Team page's edit, new-role and save; a name-only edit keeps the role.
- **Changed** People table on Settings → Team: role and status sit under each name, and the row buttons show icons
  only on phones (with their full names for screen readers), so the table fits 390 px without scrolling sideways.
- Found, not changed: a person who is not an admin still sees the Settings link (Integrations, Brands, Data
  management), which the server refuses (to be fixed in step 6 with the View only buttons).
- **Owner row set** (owner, 11 Dec 2026): the workspace had no "owner", only an admin. An owner sign-in was made
  on the ERP project for the owner's own email, with every section and all stores; the password was generated
  inside Postgres and never seen, so the owner sets it in Supabase. The earlier member stays an admin.

## 2026-12-11 (Team sign-in: Settings → Team)

Owner, 11 Dec 2026: step 4 of per-person sign-in. Built on the team-logins branch; nothing was written to
the ERP project by this step.

- **Added** Settings → Team for the online workspace with Supabase sign-in (`modules/seo/team.py`, its Supabase calls
  in `team_supabase.py`, screen `components/teamAccess.jsx`). Roles: a name and Hidden / View only / Full for each of
  Home, SEO & Blog, Shipping, CRO, Ads, Creative Strategist; editing a role changes it for its people at their next
  click. People: add (own sign-in, generated password shown once), give a role or Admin, choose stores, switch off
  and on, reset a password. One request when the page opens (`GET /api/users/team`).
- **Rules on the server**: owners and admins only; the owner's row is changed in Supabase only; nobody changes their
  own access or switches themself off; one active owner or admin always remains; a role still given to someone
  cannot be deleted; a named role makes the person "viewer" in the database (choice A).
- **Added** setting `FLOWMERCE_SUPABASE_SECRET_KEY` (host only), needed to add people and reset passwords. Without it
  the page still edits roles and access, and says why the two buttons are off.
- **Changed** `/api/users` no longer returns the read-only Supabase people list (the Team page reads
  `/api/users/team`); `identity.list_members` and `identity.ROLE_NOTES` removed.
- **Changed** The stand-in Supabase used by tests moved to `tests/fixtures/supabase.py` and learned roles, stores and
  the secret-key sign-in calls.
- **Shared sign-ins are never taken over** (the ERP project's sign-ins also open other apps): an email that already
  has a sign-in is refused, not added; a password is reset only for sign-ins Flowmerce made (marked in Supabase
  when made), others in Supabase; only the owner resets an admin's password; every read asks for the admin's own
  workspace only. A reset password is still that person's password for every app on the shared project.
- **Editing someone keeps their role unless you pick another**: a person with no role yet shows "Choose a role"
  and keeps having none when only their name or stores change. The handover's sign-in address keeps the app's
  folder (`/flowmerce/login`). Row buttons wrap on a phone.
- **Half-made changes say so**: a half-added person has their workspace rows and sign-in removed; when Supabase
  does not answer while making a sign-in, the message says to check before adding again; a run-out sign-in is
  told to sign in again. Not built: buttons in View only sections still show (the server refuses them).
- Tests: `tests/integration/seo/test_team_supabase.py` (38), `tests/unit/seo/test_team_rules.py` (9) and
  `frontend/tests/team.test.mjs` (5). Eighteen deliberate breaks of the rules (last admin, own access, owner row,
  undoing a half-made person, the next-click re-read, sign-out after a reset, unknown stores, choice A, the secret
  key, resetting a sign-in made elsewhere, admins resetting admins, the Flowmerce mark, the workspace filter, a
  run-out sign-in, an edit sending an unpicked role, the sign-in address) each made tests fail. Not run: a browser
  check (the branch folder has no installed packages; planned for step 5 with test sign-ins), `next build`, the
  real ERP project.

## 2026-12-11 (Team sign-in: the server lock per section)

Owner, 11 Dec 2026: step 3 of per-person sign-in, with choice A (team members are "viewer" in the database; Flowmerce
checks the levels). Built on the team-logins branch.

- **Added** `modules/seo/section_access.py`: every `/api` address belongs to one section (Home, SEO & Blog, Shipping,
  CRO, Ads, Creative Strategist), Settings or "open". Hidden refuses reading, View only refuses every change, Full
  allows (route permissions still apply). Settings and addresses in no section: owners and admins only.
- **Changed** Sign-in reads each person's levels from `my_access.section_levels` (before that column existed: their
  sections at full). The Flowmerce role follows the SEO & Blog level: full = SEO Manager, else Viewer; owners and
  admins = Admin. `/api/auth/me` returns the levels and the named role.
- **Changed** Creative Strategist is its own section (it used to open with Ads); Home is a section.
- **Changed** Home's server reads (`/api/home`, `/api/home/page`) leave out SEO & Blog figures and article counts and
  the Shipping summary for people who cannot open them; Home's sales tiles need CRO, its ad tile needs Ads, and are
  not asked for otherwise. The frame asks for SEO tasks and shows the article search only for people with SEO & Blog,
  and asks for the tagging list only for people with Creative at full. A person without Home lands on their first
  section (the address is replaced, so Back does not bounce).
- **Changed** Non-admins get "Only owners and admins can open Settings" for Team, Audit and Integrations (they used to
  get an empty Team list).
- **Added** `new-database-sql/access_roles_named_role_wins.sql` (+ rollback), run on the ERP project on 2026-12-11 at
  the owner's request (view's grants, settings and 12 columns unchanged; 1 member, no roles): a named role's levels
  apply as they are (the first file capped a viewer at view, which choice A rules out).
- Tests: `tests/unit/seo/test_section_access.py` (new; one fails when any API address has no section) and new cases in
  `test_supabase_identity.py` for the Ads team, the Shipping team, SEO full vs view, admins, Home without SEO.
  Five deliberate breaks of the code (view letting changes through, an address left out, an unknown level trusted,
  Home keeping SEO figures, Settings open to all) each made tests fail. Checks: pytest 2,259 passed, ruff (the two new files also linted and type-checked on their own with `--strict`, as
  `modules/seo` is left out of the project-wide lint), mypy,
  frontend tests 256, compile check of the frame. Not run: a browser check (no installed packages in the branch
  folder), `next build`, signing in against the real project.
- Not yet: buttons in View only sections still show (the server refuses them with a message); CRO's sales chart
  loses its calendar shading for people without SEO & Blog (the calendar is an SEO & Blog address); switching
  Creative's weekly agent needs SEO & Blog at full (owner to decide).

## 2026-12-11 (Team sign-in: access roles in the database)

Owner, 11 Dec 2026: step 2 of per-person sign-in, Hidden / View only / Full per section for named roles.

- **Added** `new-database-sql/access_roles.sql` (+ `access_roles_rollback.sql`), written against the structure read from
  the ERP project that day, and **run there the same day at the owner's request** (in one transaction; afterwards
  `my_access` has 12 columns, no roles yet, the one member unchanged). Adds `flowmerce.access_role` (a named role and its level per section),
  an optional `member.access_role_id`, the section list in one place (`access_sections()`), and three columns at
  the end of `my_access` (`access_role_id`, `access_role_name`, `section_levels`). Owners and admins always get
  every section (owner's answer that day), also an admin whose `member.sections` were trimmed; a viewer is capped
  at "view"; everyone else without a named role keeps today's access (`member.sections` at full, Creative with Ads).
  Same read and write rules as `member`; changes go to the existing `audit_log`.
- **Added** ADR 0012: the approved design for named roles (2026-12-11 addition).
- Checked without changing anything: the level rules and the allowed-values check against made-up rows, and the
  view's query planned (EXPLAIN) against the real tables with a stand-in for `access_role`, which does not exist yet.
  Not checked: running the file itself (no test copy of the database).

## 2026-12-11 (Team sign-in branch brought up to date with main, again)

Owner request 2026-12-11: step 1 of per-person sign-in with Hidden / View only / Full per section. Main (5c79e76b, which
includes the CRO Drop points, Site health and Visitor journey work) merged into the team-logins branch.
Checks are listed in the completion report of that day.

- **Changed** The sidebar keeps main's switched-off pages (`pagesOff`) and menu badges, and still shows only the
  modules a person was given. Settings items follow main's `navItemShown` and the branch's hosted-only rule.
- **Changed** `/api/auth/me` returns main's `pagesOff` beside the person's access.
- **Changed** `docs/operations/hosting-digitalocean.md` lists the two Supabase sign-in settings as "leave out for now".

## 2026-12-11 (Shipping: Invalid tracking says which parcel needs the check)

The owner saw numbers that scan under "Invalid tracking". An order is listed in its worst parcel's section with all its
parcels, so a parcel moving fine appeared there beside its sister parcel that has no carrier word.

### Changed
- **Shipments list:** a parcel listed only because of its order shows its own state ("On track 0-3 days") and "Listed with
  its order: another parcel is in Invalid tracking" (the same for Tracking missing, Needs checks and the late lists). In
  an order of several parcels, the one in a hand-check section says "This parcel needs the check". `parcelStatus` in
  `frontend/src/lib/shipping.js`; tests in `frontend/tests/shipping-parcel-status.test.mjs`.

### Fixed
- **"· 2 parcels" counts one brand's order only.** Ridhi and Cotton Print Club share order numbers; the parcel count (list
  and order panel) now keys on brand and order number (`_packages`, `_order_key` in `shipping/board.py`), so an order is
  never given the other brand's parcels. No count changed on 11 Dec (no active number shared by both brands).
- **An order number both brands use is never opened as one order.** On both brands together, the order panel and its
  notes and marks refuse such a number with "Order … exists in both Ridhi Block Print and Cotton Print Club. Pick one brand at the
  top, then open the order again." (409), instead of listing both brands' parcels together and saving a note to the
  first one's store. The screen already opens every order with its own brand (5 Dec), so this guards links and calls
  made without one (`_find` in `shipping/board.py`).
- Undo: revert `parcelStatus` and its use in `ShipmentsTable` (`frontend/src/components/shipping.jsx`), delete the test
  file, and revert `_packages` / `_order_key` / `public_row` / the order panel's `counts` / `_find` in
  `shipping/board.py` with the three tests in `test_board.py`.

## 2026-12-11 (CRO Homepage ideas, phase 1; committed 11 Dec 2026, not pushed)

### Added
- CRO › **Homepage ideas**, its own sidebar page after Page attention (owner, 11 Dec 2026;
  `docs/plans/cro-homepage-ideas.md`). Nobody can see another brand's clicks, so the page shows what each watched brand
  puts on its homepage, top to bottom (sections, headings, buttons, prices, marked New or Changed since the week before,
  and what is gone), next to our own homepage's figures per device: how often visits that start on the homepage order
  against the whole store, where visitors go next (GA4, US visitors, 28 days), and scroll, quick-backs and script errors
  (stored Clarity rows). One request when the page opens. On phones one brand is shown at a time, picked from a list.
- Watched brands per store (`app_settings` `cro_homepage_sites:{brand}`), at most 6, edited on the page
  (`PUT /api/cro/homepage-sites`, audited). Ridhi starts from a suggested list; CPC from none.
- Weekly read behind `CRO_HOMEPAGE_READ` (off by default), on its own background thread (`cro-homepage`): plain web
  requests named `FlowmerceHomepageCheck/1.0` that obey `robots.txt` and stop at a refusal; no browser, no sign-in, no
  Shopify write. Only public websites: a saved address must be a website name (no IP address, localhost or .local
  name), and every host reached, redirects included, must resolve to public addresses. The read waits until Tuesday
  noon store time so Sunday's GA4 and Clarity figures are in; the figures cover the four whole weeks before. Stored in `flowmerce.cro_homepage_read` and `flowmerce.cro_homepage_idea` (kept 400 days); needs
  `new-database-sql/cro_homepage.sql` (undo: `cro_homepage_rollback.sql`). No Claude in phase 1.
- Tests: `tests/unit/cro/test_homepage_read.py`, `tests/unit/cro/test_homepage_ideas.py`,
  `frontend/tests/cro-homepage.test.mjs`.
- `cro_homepage.sql` run in Supabase and switched on locally 11 Dec 2026; the first read saved all 8 homepages and both stores' figures (switch off on the Droplet).

### Known limits
- Sections a homepage fills in with JavaScript after it loads (for example Brooklinen's product rows) are not in the
  read. Sites that are not built on Shopify sections show "could not be read".

## 2026-12-11 (CRO screens easier to read on phones; pushed 11 Dec 2026)

### Changed
- Phones (640 px and narrower, the whole app): text a size bigger with more room (body 15 px, small text 14 px, the
  smallest 13 px, tables 14 px, wider letter, word and line spacing; owner, 11 Dec 2026). The phone body text was 13.5 px.
  Computers keep their sizes.
- CRO Site health on phones: Google's names (LCP, "lab only"), the long shopper explanations and the typical-visit line
  are left out; Google's lab test rows show the page, its phone score and the biggest fix, with the computer score in
  the opened page; the speed tables leave out page loads. Shorter card notes on every width.
- CRO Overview's Site health tile and the speed tables say "Page shows", "Reacts to a tap" and "Page jumps" instead of
  LCP, INP and CLS (Google's names stay in the hover text); a tap's time is in seconds and a page's jumps are a word
  (Hardly, A bit, A lot) from Google's rating (`lib/speed.js` `plainVital`). The search line reads "Shoppers who
  searched: x% bought · others y%".
- CRO Landing pages › Ads × landing pages on phones: one card per page with ad spend, conversion, what is left per ad
  visit and the verdict; the full table stays on computers.
- Visitor journey and Page attention are their own pages in the sidebar, right after Drop points; Landing pages keeps
  views 1-6.
- CRO Sales: Discount codes first, then the sales breakdown and order health.

## 2026-12-11 (CRO pages and Home no longer freeze when many people open them at once)

### Fixed
- **Every CRO page and Home's figures could hang for good when many people opened them at the same moment.** CRO
  reads through one shared set of 24 background workers (`cro/service.py` `_together`). Three requests hand a step
  to a worker that then waits on more reads from the same 24: Home's period tiles (`GET /api/cro/home-period`,
  each store's read, so 2 workers per visitor on All and 1 for one brand), and Drop points' grid and one page's
  Why (the stored GA4 and Clarity read, 1 worker each). Once about 24 of these ran at once, every worker waited on
  reads none of them could start and nothing answered again until the app restarted. Shown with the test's fake
  reads, 4 runs each: Home on All froze with 16 people every time (12 people: once), Home for one brand and the
  Why with 24, the Drop points grid with 32 (24 people: twice). Ads Diagnosis reads CRO's site health on this pool
  too, so it would have stopped with it. Found while checking CRO for the Ads freeze fixed today; the same fix.
  - Now a read that no worker has started yet is run by the thread that is waiting for it, so nobody ever waits
    on a read stuck in the queue. With free workers the reads still run at the same time, so pages are not
    slower. The note above the pool, which said its jobs never use it, is corrected.
  - Tests: `tests/unit/cro/test_read_pool.py` (17 tests, about 3 s: answer order, reads still side by side, one
    worker, the first error, each of the 4 requests on a one-worker pool, and the crowds above). Today's code
    failed 10 of them; with the fix all pass.
  - Undo: revert this change. By hand: in `src/flowmerce/modules/cro/service.py`, `_together`, put back
    `return [f.result() for f in futures]` and its old one-line docstring, put back the old comment above
    `_pool`, and delete `tests/unit/cro/test_read_pool.py`.

## 2026-12-11 (Ads pages no longer freeze when a few people open them at once)

### Fixed
- **Every Ads page could hang for good when a few people opened Ads pages at the same moment.** The Ads pages
  read the database through one shared set of 8 background workers (`service._together`). Some pages hand a step
  to a worker that then waits on more reads from the same 8: Company (Home and Ads Overview on All) and Actions
  (also loaded by Ads Overview for one brand) tie up 2 workers per visitor, Campaigns 1-2, Creatives and CRO's
  "Ads x landing pages" 1. With four people opening Company at once, all 8 workers waited on reads none of them
  could start, and every Ads page stopped answering (shown with the test's fake data, 4 runs out of 4; found by
  the Ads > Today review, 11 Dec 2026).
  - Now a read that no worker has started yet is run by the thread that is waiting for it, so nobody ever waits
    on a read stuck in the queue. With free workers the reads still run at the same time, so pages are not
    slower. This also covers pages added later that nest the same way.
  - Tests: `tests/unit/ads/test_read_pool.py` (8 tests: answer order, reads still side by side, one worker,
    the first error, and 4 to 8 people opening Company, Actions and Campaigns at once).
  - Undo: revert this change. By hand: in `src/flowmerce/modules/ads/service.py`, `_together`, put back
    `return [f.result() for f in futures]` and its old two-line docstring, and delete
    `tests/unit/ads/test_read_pool.py`.

## 2026-12-11 (Tests stay off the network)

### Fixed
- **Tests no longer read the live database on a developer's computer** (owner, 11 Dec 2026). The app loads the local
  `.env` when it is imported, so every test got the live Supabase address and key and the Google service account.
  26 tests (24 CRO, 1 Ads, 1 SEO Home, some of them from background read pools) made 285 reads of the live database
  on every local run; with the uncommitted work of that day it was 43 tests and one Google sign-in. Nothing was
  written. GitHub's test run has no `.env` and was never affected.
  - `tests/fixtures/seo.py` now blanks `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY` and `GOOGLE_SERVICE_ACCOUNT_FILE`
    for every test, next to the picture and Dropbox keys it already blanked. Tests see no database and no Google
    service account set up, as on GitHub. Other keys in `.env` (Google Ads, Meta, Shopify) still reach the test
    process; no test used them, and the guard below refuses any call they would make.
  - New guard in `tests/conftest.py`: every real HTTP request and every connection or name lookup for another
    computer is refused with `NetworkInTestError`. Refusals made before the summary, including reads a test left
    queued on a background pool (finished before the list is printed), are listed under "network calls refused"
    and turn the run red even when every test passed. The last line can still read "N passed": the red section
    and the exit code are the signal.
  - Timed with the network blocked: the full suite took 151 s before and 85 s after (the old run waited on retries
    of refused reads). A normal local run before the fix was not timed.
  - Only test files and these notes changed; no app code.
  - Undo: take the three names out of the list in `tests/fixtures/seo.py` and restore `tests/conftest.py` to its
    previous version (a docstring and the `pytest_plugins` line), for example with
    `git checkout df2a3e91 -- tests/conftest.py` from `Flowmerce/` (unchanged since the first commit).

## 2026-12-11 (CRO Drop points: GA4 page figures count US visitors only; pushed 11 Dec 2026)

### Changed
- The daily GA4 page report behind Drop points' GA4 votes (`cro/behaviour.py`, `GA4_COUNTRY`) asks for visitors in
  the United States only (owner, 11 Dec 2026), as the Visitor journey already does: GA4 kept bot visits from abroad
  that Shopify leaves out. GA4 rows stored before the change still count every country; removing and reading them
  again waits for the live server to run this code (`docs/plans/cro-drop-points.md` section 7).

### Fixed
- Drop points read stored GA4 and Clarity rows 1,000 at a time ordered by day alone, so past 1,000 rows a row could
  repeat or go missing between pages. The order is now unique (day, page address, device; `drop_funnel.STORED_ORDER`).

## 2026-12-11 (CRO Visitor journey: GA4 counts US visitors only; pushed 11 Dec 2026)

### Changed
- The Visitor journey's "viewed a product" step (GA4) counts visitors in the United States only (owner, 11 Dec 2026;
  `cro/journey.py` `GA4_COUNTRY`). CPC's GA4 counted about 20,000 bot visits from Singapore, Brazil and other countries
  that Shopify leaves out, so it showed 27,678 computer visitors against Shopify's 7,894; with the filter it is 8,558
  against 7,686. The screen says "US people". Findings in `docs/plans/cro-journey.md` section 5.

## 2026-12-11 (Ads: the pages Today replaced are deleted)

### Removed
- **Ads > Actions, Search terms, Funnel, Tests and the media buyer's plan pages** (Start here and steps 1 to 6), with
  their routes (`/api/ads/actions`, `/search-terms`, `/tests`, `/plan`, `/plan/tests`, `/plan/items/...`,
  `/plan/facts`), demo answers and tests (owner, 11 Dec 2026: "Yes, delete them"; `docs/plans/ads-today.md`, step 2).
  Deleted files: `modules/ads/buyer_service.py`, `frontend/src/components/adsPlan.jsx`, `adsTests.jsx`,
  `tests/unit/ads/test_buyer_copy_tests.py`. Every changed file was first copied to
  `backups/ads-old-pages-2026-12-11/` (local only), which is the way back.
- **The switches `ADS_TODAY`, `ADS_ACTION_CHECKS` and `ADS_BUYER_PLAN`.** Left in an `.env` they do nothing.

### Changed
- Ads > Today, its old-sale-text and fair-test cards and Home's Ad funnel box (in the Home change) are always on. The Ads menu is Today,
  Overview, Campaigns, Creatives, and under Advanced Diagnosis, ABO to CBO gap and Rules.
- Overview's "Today's plan" box lists Today's top 4 cards, and its button opens Today.
- The live offer is edited on Ads > Rules (`PATCH /api/ads/rules/offer`, at most 200 characters, audit entry
  `ads.live_offer_saved`); Rules still opens if the offer cannot be read.
- Where a product's winners move to is no longer picked by hand: the ABO to CBO gap and Creative's briefs (in the Creative change) use the
  product's scaling campaign that spent the most (`service.launch_map`). `buyer_plan.py` keeps only the losing-ads
  rule; `ad_tests.py` only what Today and the briefs use. No database change.

## 2026-12-11 (Ads > Today: one list of what to change, ranked by money)

### Added
- **Ads > Today** (owner, 11 Dec 2026; `docs/plans/ads-today.md`), behind `ADS_TODAY` (off; on in the local `.env`).
  The media buyer's one list a day for the brand in the top bar: first the store's sales per $1 of all ads above, at
  or below the break-even (new Rules setting "Break-even MER", 3.0), with Meta's and Google's claims shown apart,
  then every change the existing rules call for (stop,
  budget, scale a winner, new version, old sale text, fair test, losing ads, ad sets not spending for 3 days, test
  results, next tests, Diagnosis's "act" findings, Google negative and own keywords), ranked by money per day, at
  most 6 of a kind, 15 a page. Ads younger than 3 full days, ads in their test and running tests wait under "Not
  today" with the day to look again.
  - **Stalled tests** (owner, 11 Dec 2026): live test ads still under the $110 test spend after 14+ full days get one
    card per ad set. ABO ads with a purchase at ROAS 2.2+ are re-tested in their own ad set ($110 over 3 days), the
    rest and every CBO ad are turned off. They leave the waiting list; Today's Fair test card keeps ads under 14 days.
    Retargeting and bottom-of-funnel ad sets ("retarget", "remarket", "BOF" or "BOFU" in the campaign or ad set
    name) are left out, as they spend little by nature (owner, 11 Dec 2026).
    Any other card about a stalled ad (Fair test, Old sale text, Next test) is left out, so no ad shows twice; an
    old sale in a re-test's text is named on its line. Ads are named in full, as codes repeat. On 11 Dec: Ridhi 16
    ad sets (36 ads off, 5 re-tests), CPC 11 (18 off, 4 re-tests), 6 shown at a time like every kind. The demo has
    one such ad.
  - Done, Dismiss (with a reason) and Look again (a day up to 60 days ahead) per card, with Undo and a history. A Done
    or Dismiss holds 7 days, so a rule that still applies brings the card back.
  - Read-only towards Meta and Google: Done only records the change the buyer made there.
  - One request when the page opens; the ad rows are read once for every rule. Measured locally: 0.93 s for a first
    read of CPC (Actions alone 0.89 s), 0.07 s once kept.
  - With the switch on, the Ads menu leads with Today, Diagnosis moves under Advanced, and Funnel, Actions, Tests,
    Search terms and the plan steps leave the menu (their pages still open from old links). Home gains a folded "Ad
    funnel" box for its own days, read only when opened; on All each brand's funnel shows on its own.
  - The reason and look-again day need `new-database-sql/ads_today.sql`, run in Supabase by the owner on 11
    Dec 2026 (undo `ads_today_rollback.sql`). Where it has not been run, a mark says which file to run and
    saves nothing.
  - New `ads/today.py` (rules), `ads/today_service.py` (the answer and marks), `GET /api/ads/today`,
    `POST /api/ads/today/mark`, `frontend/src/components/adsToday.jsx`; tests `tests/unit/ads/test_today.py`,
    `test_today_service.py`, `frontend/tests/ads-today.test.mjs`. The demo answers Today and shows its menu.
  - Undo: remove `ADS_TODAY` and restart.

### Changed
- `ads/service.py`: each ad row also carries its last 3 days' spend, and the Actions rules can run on rows already read
  (`_action_cards`). `ads/data.py` reads and saves a mark's reason and look-again day (`action_marks`); a mark from
  Actions or Diagnosis now clears an older Today reason and day (saved as before until `ads_today.sql` is run).
- `routes.mjs`: an Ads menu entry may be moved under Advanced by any of several switches (`demote` takes a list).

## 2026-12-11 (Creative Strategist in US dollars)

### Changed
- **Creative Strategist shows Ridhi in US dollars** (owner, 11 Dec 2026), behind `CREATIVE_IN_DOLLARS` (off; on in
  the local `.env`). Ridhi's Meta account reports in rupees. With the switch on, every ad figure Creative shows or
  gives Claude is turned into dollars at the rupee rate the team keeps on Ads > Rules, so Ads and Creative show the
  same dollars. That covers spend, revenue and cost per purchase on Overview, Ad tags, Video hooks, Concepts results
  and "About this ad", plus the spend floors. The Video and Static briefs drop their "(₹…)" brackets.
  - The minimum spend to judge an ad stays stored in rupees: Ridhi's ₹1,000 shows as $11.36. Dollars typed on the
    Rules form are saved back in rupees, and an unchanged $11.36 keeps ₹1,000 exactly.
  - One rate for everything: today's, in the ad account's time zone, as Ads uses. Figures and the rule are
    therefore always turned at the same rate, whatever period is picked.
  - With no rate set, or an ad account or rate that can't be read, the page keeps rupees, labelled so, and the log
    says why. Switched off, the Rules page reads nothing extra.
  - `ads/data.py` gains `per_dollar(currency, day)`, the one quiet rate reader that Ads' "$ (₹)" figures and
    Creative share. The Creative tests now clear a `CREATIVE_IN_DOLLARS` set in the local `.env`
    (`tests/unit/creative/conftest.py`).
  - CPC was already in dollars and is unchanged.
  - Claude's recommendations and concepts saved before the change still quote rupees in their text.
  - New `creative/dollars.py`; tests in `tests/unit/creative/test_creative_in_dollars.py`.
  - Undo: remove `CREATIVE_IN_DOLLARS` and restart.

## 2026-12-11 (CRO Page attention, Open in Clarity and the Visitor journey; pushed 11 Dec 2026)

### Added
- CRO › Landing pages › **7. Page attention** (managers' meeting of 10 Dec 2026; `docs/plans/cro-journey.md`): each
  landing page's Clarity figures over the last 7 stored days (quick backs, rage and dead clicks, script errors, scroll,
  time on page) per device, worst first; pages under 30 Clarity visits are counted, not ranked. Built from the stored
  Clarity rows only (`cro/attention.py`, `GET /api/cro/page-attention`): no extra Clarity call.
- **Open heatmap / Watch recordings** buttons on Page attention and under the Drop points Why card: they open the
  store's Clarity project and copy the page's address (Clarity has no documented deep link). Hidden until
  `RIDHI_CLARITY_PROJECT_ID` / `CPC_CLARITY_PROJECT_ID` are set.
- CRO › Landing pages › **8. Visitor journey** (`cro/journey.py`, `GET /api/cro/journey`): visits → viewed a product
  (GA4, people) → cart → checkout → order (Shopify, visits) over 28 complete days, for the store, per device and for
  the 15 busiest landing pages, with average minutes to checkout and an estimate of the minutes in checkout (Shopify's
  time to first purchase minus time to first checkout). Read once per store's day in the CRO round behind
  `CRO_JOURNEY_READ` (off), stored in `flowmerce.cro_journey`, kept 90 days.
- `seo/integrations/google.py`: `ga4_run_funnel_report` (GA4 Data API v1alpha `runFunnelReport`, same time limit and
  retries as `ga4_run_report`).
- `new-database-sql/cro_journey.sql` (and `_rollback.sql`): table `flowmerce.cro_journey`. Run in Supabase on 11 Dec 2026;
  first real reads saved the same day with `CRO_JOURNEY_READ` on locally.
- Tests: `tests/unit/cro/test_attention.py`, `tests/unit/cro/test_journey.py`, `frontend/tests/cro-journey.test.mjs`.

### Changed
- The CRO round's answer carries `journey`; the round tests fake it, so a switched-on `.env` never calls Shopify or GA4.
- The Drop points answer carries `clarity` and `home` for the Why card's buttons (no extra request).

## 2026-12-10 (CRO Site health in plain words, with Google's lab tests and visitor report)

### Added
- CRO › Site health shows every speed measurement in plain words (owner, 10 Dec 2026; `docs/plans/cro-site-health.md`):
  "Main content shows in", "Page reacts to a tap in", "Page jumps while loading", "First text or picture shows in",
  "Store starts answering in", each with Google's full name and limits, a Good / Needs work / Poor mark and a line on
  what it means for shoppers; phones and computers side by side, phones first; the typical (median) visit below.
  The words live in `frontend/src/lib/speed.js`; Google's limits and ratings stay on the server.
- Shopify's FCP, TTFB and median LCP are read with the other speed figures (`site_health.py`; FCP 1.8 s / 3.0 s and
  TTFB 0.8 s / 1.8 s added to `LIMITS`).
- Google PageSpeed lab tests once a day for the homepage and the 10 busiest landing pages, mobile and desktop, in their
  own background thread (`cro/speed_tests.py`, switch `CRO_LAB_TEST_READ`, page count `CRO_LAB_TEST_PAGES`): score,
  lab timings and Google's top 3 fixes in plain words. A page Google cannot finish in 180 s is shown as "Did not finish".
- Google's Chrome UX Report for each store's website once a day in the CRO round (switch `CRO_CRUX_READ`); the reader
  takes any website, for a later competitor comparison.
- `seo/integrations/google.py`: `pagespeed_run` and `crux_record` (key `GOOGLE_SPEED_API_KEY` in a request header,
  time limits, retries with growing waits; a lab time-out is not retried). A Google time-out is now its own state
  (`timeout`) and is retried like a network failure for GA4 and Search Console; a 404 is `not_found`.
- `new-database-sql/cro_page_speed.sql` (and `_rollback.sql`): table `flowmerce.cro_page_speed`. Run in Supabase on 10 Dec 2026.
- `.env.example`: every setting name the app reads, without values.

### Changed
- Site health moved out of Advanced to right after Overview in the sidebar (`routes.mjs`, `lib/cro.js` `TABS`).
- `VITALS`, `RATING` and `fmtVital` moved to `lib/speed.js`; `lib/cro.js` re-exports them.
- The CRO round's answer carries `visitor_report`; the round tests fake it, so a switched-on `.env` never calls Google.

## 2026-12-10 (CRO Drop points: the Seen card says why a source has no figures)

### Fixed
- Drop points' Seen card said "No impressions for these days" whenever it had no figures, also when Google search was
  not read or had nothing stored and when Meta ads were not set up (found in the real-data check of 10 Dec 2026: Search
  Console had 5,769 Ridhi and 3,532 CPC impressions stored for those days). The answer now carries `seen_read`
  (`drop_funnel.seen_read`: `read`, `none_stored` or `not_read` per source, all devices only) and the card gives each
  source without figures one line saying why (`seenGaps` in `lib/cro.js`): not read (reason in Updates), only blog
  pages read, nothing stored for these days, or no showings. Meta lines name ads with a saved link, the only ones the
  Ads module counts. A source with figures shows them, as before, and the other source now gets its own line instead of
  disappearing; the lines follow the answer's own device, not the switch, while a new answer loads. No new request.
  Tests: `test_drop_funnel.py` (2), `cro-drop-points.test.mjs` (5).
- `test_search_impressions_join_url_spellings_of_one_blog_page` read `CRO_GSC_PAGE_READ` from the local `.env` and
  failed with it on; it now clears the switch itself, as the tests in `test_search_pages.py` do.

## 2026-12-10 (CRO Drop points onto main: the CRO work only)

The Drop points work was handed over as a zip and as the branch `cro-drop-points`, both copies of a working folder
that also held unfinished Ads work (the media buyer's plan), app-wide glass, motion, phone and tablet styles, and files
that were not in either copy. This branch, `cro-drop-points-dev`, starts from `main` and brings in the CRO work only
(owner, 10 Dec 2026). The entries below dated 7-10 Dec are the CRO ones from that branch.

### Added
- `seo/integrations/shopify.py`: `ask_once` and `SlowDown`, which CRO's report reads needed and the handover did not
  contain. `ask_once` asks Shopify once and never sleeps; a 429 or THROTTLED answer raises `SlowDown` with Shopify's
  Retry-After and the answer's `extensions` (the report allowance). `_gql` is unchanged. Tests:
  `tests/unit/seo/test_shopify_ask_once.py` (9).
- "Drop points" in the CRO menu, after Experiments (`lib/routes.mjs`, `tests/routes.test.mjs`).

### Changed
- `ads/service.py`: only `ad_spend_with_links` passes each ad's `impressions` on (Drop points' "Seen" step). The
  branch's media buyer's plan (`ad_tests`, work items) is not in here.
- `globals.css`: only the CRO styles (Drop points, the Why card, the Overview's level cards and day strip, the date
  picker on tablets, a CRO-only phone block). The glass, motion, loading-outline, tablet-sidebar and Shipping phone
  styles are not in here.

### Removed
- "Do these first" and "What moved orders" from the CRO Overview, as the branch has it (owner, 10 Dec 2026), and their
  styles.

## 2026-12-10 (Ads and Creative: the sheet's figures on the work lists, and part B of the briefs)

The Creative half of this entry (work lists, briefs, versions) comes with the Creative change.

### Added
- **Hook rate and hold rate as the media buyer's sheet counts them** (owner, 10 Dec 2026): hook rate = people who
  watched 25% ÷ impressions; hold rate = ThruPlays ÷ impressions. Shown with their formulas on Stop losing ads,
  Re-tests and the Video and Static briefs, next to spend, ROAS and average watch time. An image ad shows "—"; a
  carousel of videos counts as a video once someone watched 25% of it.
- **ThruPlays** come with the same daily Meta read (one more field, no new request) into the new column
  `ads_daily.video_thruplays` (`new-database-sql/ads_thruplays.sql`, not yet run; undo with
  `ads_thruplays_rollback.sql`). Days before it show "—", never a guess.
- **Funnel per row**: on Stop losing ads (the ad's ad set) and Re-tests (the ad), a Funnel button opens impressions →
  link clicks → landing page views → add to cart → checkout → purchases, with the share kept and lost at each step and
  what one person there cost (spend ÷ people), over 7 or 30 days. On the briefs, the funnel of the winner's creative
  (every copy and version) or its product. One request, only when opened (`GET /api/ads/plan/funnel`).
- **Every work-list table sorts** by clicking a column (again to reverse); card lists (copy tests, briefs) get "Sort
  by". **Hooks tested** (different opening lines tried by ads that spent) on copy tests and briefs. Money shows as
  $ with ₹ at the day's rate and its % change against the period before of the same length.
- **Briefs, part B of `docs/plans/ads-work-lists.md`** (behind `CREATIVE_VERSION_BRIEFS`): a winner is the creative
  as a whole, its paused copies added up (10+ purchases at ROAS 2.2+, decision 6), shown through its live copy; CR43-3
  is a creative of its own and ads without a code go by name; "Brief this ad" puts any ad on by its Ad ID (and Take
  off removes it); each winner shows its Ad ID, Ads Manager link and landing page; ads made for the sale (BFS, Black
  Friday, Thanksgiving, Cyber Monday) get a Christmas version first; each page gets one row from the other format's
  winners (a motion version of a static, a video frame of a video); every static row uses the live offer, and a
  static cannot be drafted until the offer is filled in (decision 9); "Write all empty rows" drafts winner by winner;
  Claude's allowance is $6 this first week (to 13 Dec), then $3 (decision 7).
### Changed
- The briefs judge a weak hold on the share of people past the hook who watch to the end, so a weak hook no longer
  also counts as a weak hold.
- Undo: revert the files listed in `docs/FILE_REGISTRY.md` under "sheet figures" and run
  `new-database-sql/ads_thruplays_rollback.sql` if the SQL file was run. Nothing is committed.

## 2026-12-10 (Ads: the media buyer's plan, steps 1, 2 and 6)

### Added
- **Ads gets the media buyer's plan: Start here, Fix old text, Re-tests, Stop losing ads and Live offer facts**
  (owner, 10 Dec 2026, from the "Ridhi - Media buyer action plan" sheet of 9 Dec 2026, rebuilding the Ads and Creative
  modules around the three sheets). Free rules over the ad figures of the last 7 days
  (`modules/ads/buyer_plan.py`), one page answer with the team's saved rows and the brand's offer facts
  (`modules/ads/buyer_service.py`), one screen (`frontend/src/components/adsPlan.jsx`):
  - **Fix old text** lists live ads whose words name a sale that is over, offer more than the store's highest live
    discount, or use an old sale code the team has named. One item per post, so the same post in a testing and a
    scaling campaign is fixed once. Each says what to do; a code the team marked dead turns the ad off today instead
    of being edited, and a sale built into the picture or video is turned off once its new version is live. The new
    text can be typed or drafted by Claude (about $0.02, only on a press), and is checked against the confirmed
    claims, old sale words and prices the ad or the live offer does not state.
  - **Re-tests** groups versions in testing campaigns that ran 3 days or more without their $110, at most 4 per new
    ad set, with the ad set name, campaign and daily budget to use.
  - **Stop losing ads** lists live ads in a scaling campaign that spent $500 or more in 7 days at a ROAS under 1.50:
    turn the AD off, and lower the campaign budget by 15-20% unless a winner in the same campaign can take the spend.
  - **Live offer facts** (one card per brand): the live offer in the words to use, the old sale codes, and whether
    they still work. Every drafted text uses them.
  Every row keeps the team's status, owner and due date in `flowmerce.ads_work_item` beside Ads > Tests. Behind
  `ADS_BUYER_PLAN` (off everywhere). Checked on 10 Dec on live Ridhi figures: 9 texts to fix (CR396 and CR432 among
  them), 43 versions in 13 re-test ad sets, and the sheet's own three losing ads (CR47, CR227, CR181). One request
  when a page opens, 3.4 s cold and 0.003 s warm; Cotton Print Club 0.5 s. 57 new tests
  (`tests/unit/ads/test_buyer_plan.py`); every rule was broken on purpose and the tests caught it.

### Changed
- `new-database-sql/ads_work_items.sql` (run in the ERP database by the owner on 10 Dec 2026) now also carries the plan's three row kinds
  (`fix_text`, `retest`, `stop_loser`), a `new_text` column, and a new `flowmerce.ads_offer_facts` table. Undo:
  `ads_work_items_rollback.sql`.
- The claims check reads a price with a comma only between thousands, so "now $36.99, hand block printed" is no longer
  reported as a new price (`modules/creative/version_words.py`); it can now also rewrite a live ad's primary text, and
  takes the live offer as words it may use.
- After review (10 Dec 2026): a new ad text is also checked against the brand's highest live discount (70%), and
  Claude is told that ceiling; the check shows straight after a draft or a typed save; a post is judged by the same ad
  whose words are shown and rewritten; an old code ending in a sign ("SAVE20!") is found; a Claude failure on "Draft
  the new text" says so (502 `claude_error`) instead of "Something went wrong"; the allowance message names both
  brief words and ad texts; `ads_work_items.sql` now also brings a 9 Dec table up to the 10 Dec shape.

### Fixed
- Two tests no longer depend on the real date or the real database: the plan's page tests pin today, and an Ads >
  Tests check (`test_an_unreachable_database_does_not_ask_for_the_sql_file`) no longer drops its fakes and reads the
  live table, which it started doing once `ads_work_items.sql` was run.

## 2026-12-10 (Competitors: speed comparison and competitor ads log)

### Added
- **CRO > Competitors** (owner, 10 Dec 2026; plan `docs/plans/competitors.md`), behind `CRO_COMPETITORS` (off): our
  store(s) beside the competitors ticked "compare speed", with phone and desktop loading time (LCP), response (INP)
  and layout shift (CLS) from Google's Chrome UX Report, measured the same way for everyone, and the phone loading time
  by week. The answer comes first ("On phones, Ridhi loads in 2.3 s; 1 of 3 competitors with figures is faster").
  On All, both stores show, each compared with its own competitors. A site without figures says why.
- **The competitor list**: the playbook's 90 brands in its 5 groups (direct block print brands, the rest inspiration),
  edited in the Edit list drawer (website, group, which brand it competes with, compare speed, stop tracking), with a
  Meta Ad Library search link for each. Nothing is deleted; "stop tracking" keeps the name on logged ads.
- **Weekly speed read** in the CRO job (`cro/competitor_speed.py`, `seo/integrations/google.py` `crux_history`): free,
  needs `GOOGLE_SPEED_API_KEY` (the key Site health uses; called `CRUX_API_KEY` before the 11 Dec sync with GitHub); asks each website and device once a week after Google's Monday update; the first read brings
  about six months of weekly figures. A refused key waits until the next day, Google's quota an hour.
- **Creative Strategist > Competitor ads** (not in this change yet: it comes with the Creative work), behind
  `CREATIVE_COMPETITOR_ADS` (off): the team logs a competitor's ad by
  hand (no reading of their sites): link, screenshot (pasted or chosen, shrunk in the browser, kept in a private
  bucket), 3-second hook (type and words), angle, proof, offer, CTA, format, product type, landing page, first day
  seen running (30+ days is marked). Ours-vs-theirs shares by hook type and product type come first.
- **Three hook types** from the playbook for our ads and theirs: price and value, table hosting, mix and match.
- Database: `new-database-sql/competitors.sql`, run on the new database (Ridhi Apps, schema `flowmerce`) on 10 Dec 2026
  at the owner's request: 90 brands, empty speed tables and ads log, private bucket, one hook-type check. Undo
  `competitors_rollback.sql`.
### Changed
- The Google helper signs in with an API key when one is given, and a 404 answer is now `not_found` instead of
  `error` (no existing caller depended on it).
- Undo (order matters, `docs/plans/competitors.md`): switch both settings off; revert the files listed in
  `docs/FILE_REGISTRY.md` under "Competitors" (the three hook types first: no switch hides them) and restart; then run
  `competitors_rollback.sql` if the SQL was run, and empty and delete the `competitor-ads` bucket by hand. Nothing is
  committed.

## 2026-12-10 (CRO: team tasks)

### Added
- **Team tasks** (managers, 10 Dec 2026; plan `docs/plans/cro-team-tasks.md`), behind `CRO_TEAM_TASKS` (off):
  - **Assign** on each Action plan card: role (Developer, Graphic designer, Listing, Pricing, Other), person, due date.
    The task keeps the card's page, evidence, suggested fix and money at stake. Assigning again changes only the
    assignment.
  - **CRO > Team tasks**: a week calendar (a row per person, a column per day), the list, filters for role, person and
    status, and the team list (names and roles, both brands share it). On All both brands' tasks show, each tagged.
  - **Done** (anyone may press it; their name is in the task's history) writes one line to the Change log
    ("Fixed: … (Role, person)") dated the store's own day, and starts the before/after check from that day. Pressing
    Done twice (or on two devices at once) writes nothing more. A Change log line or check that failed is tried
    again by pressing Done again, still dated the first Done day; a press that stopped half-way is taken over after
    5 minutes, and a line already written is found again, never written twice.
  - New tables `flowmerce.team_task`, `team_task_history`, `team_person` (`new-database-sql/team_tasks.sql`, run 10 Dec 2026).
### Changed
- While the switch is on, the Action plan's four figures sit on the 12-column grid, and each card's folded line shows
  the problem with one line of evidence, who does it with the due date and status, the money at stake and Assign.
  Old free-text owners stay as they are.
- Undo: set `CRO_TEAM_TASKS=false` and restart. To remove the code: delete `cro/tasks.py`, `cro/task_data.py`,
  `components/croTasks.jsx`, `lib/croTasks.js` and their tests, and revert the team-task lines in `cro/service.py`,
  `cro/api.py`, `cro/config.py`, `seo/api.py`, `views/Cro.jsx`, `lib/cro.js`, `routes.mjs`, `globals.css` (`.tt-*`,
  `.rec3-*`) and the demo. Tables: `team_tasks_rollback.sql`.

## 2026-12-10 (SEO & Blog: article scorecard)

### Added
- **Article scorecard** (owner, managers' meeting 10 Dec 2026; plan `docs/plans/article-scorecard.md`). The old
  "Traffic by article" page is now **SEO & Blog > Article scorecard**, in the everyday list under Articles. Each published
  article shows what it is made of and what it earns:
  - picture: the featured picture and the pictures in the text, as AI banner, AI lifestyle, catalogue photo or "Not
    recorded" (uploaded in Shopify, so Flowmerce cannot say; most imported articles);
  - products featured, links out (to articles and products) and links in (from the brand's other live articles);
  - words, headings and the published date;
  - GA4 visits, Search Console clicks and position, and sales.
- Clicking an article opens its scorecard drawer, which loads only when opened (`GET /articles/{id}/scorecard`). The
  list makes one request (`GET /analytics/scorecards`): about 0.08 s for both brands on the local app (the old traffic
  list: 0.02 s); the drawer about 0.05 s.
- Everything is worked out from stored rows on each request: nothing new is saved, no new job, nothing written to Shopify.

### Changed
- Sales on this page show only while `SEO_BLOG_ORDERS` is on (owner, 10 Dec 2026); before, the page showed figures
  from any earlier read. Refunded orders still count as nothing.
- The page shows the scorecard figures only: impressions, CTR, engagement and key events stay on the Search Console and
  GA4 pages and in the article's Performance tab.
- The sidebar can mark a page's default tab (`defaultTab: true` in `routes.mjs`), so Search Console stays the default
  for `/analytics` while the scorecard sits higher in the list.
- Undo: delete `services/scorecard.py`, `components/articleScorecard.jsx`, `lib/scorecard.js` and their tests, and
  revert the scorecard lines in `api.py`, `analytics.py` (`articles` argument), `views/Analytics.jsx`, `routes.mjs`,
  `globals.css` (`.sc-*`) and the demo. No stored data changed.

## 2026-12-10 (CRO: weekly and monthly goal pace)

### Added
- **The monthly goal split by week** (managers' request, 10 Dec 2026; behind `CRO_GOAL_PACE`, off by default). With
  it on, the Monthly goal card on the CRO Overview compares this month's sales through yesterday with where the store
  usually is by now, instead of a straight line, and adds two tiles:
  - **This week** (Monday to Sunday, store time): target, sales by yesterday, "On pace" or "Behind by $X". A week
    across two months takes each day's target from its own month.
  - **Projected month end:** sales so far divided by the share of the month that usually sells by now; "Too early to
    tell" until 20% of the usual month has passed.
- How the days are weighted, said on the card: the same month a year ago, day matched to the same weekday 52 weeks
  back, when that month had sales on 80% of its days; else each weekday's usual sales over the last 12 weeks (8 with
  sales needed); else evenly, with the card saying there is too little history. On 10 Dec Cotton Print Club used last
  year and Ridhi the weekday pattern (2 days of sales in Dec 2025).
- Only complete days are compared, so the pace does not jump at midnight; today's sales so far show on their own
  line (the Overview's own today figure, never added to the pace). One Shopify daily-sales read of about a
  year per store, kept 6 hours (measured 10 Dec: 1.5 s, then instant); it rides in the Overview's existing batch, so
  no new page request. If Shopify cannot be read, the card says so and keeps the plain bar.
- Undo: set `CRO_GOAL_PACE=false` (or remove it) and restart; the straight-line bar comes back unchanged.

## 2026-12-10 (CRO: bundles)

### Added
- **What people buy together, and bundle ideas** (managers' request, 10 Dec 2026; behind `CRO_BUNDLES`, off by
  default). With it on, CRO > Products shows a Bundles card in place of Bought together:
  - **Bundle ideas:** pairs bought together in at least 5 orders, more often than chance, ranked by the strongest link
    (lift) or by revenue, top 8 each. On 10 Dec the strongest links were matching sets, such as a quilt with its own
    pillow cover; the biggest earners were different pairs, which is why both rankings are there.
  - **Bought together:** every pair in 2+ orders, for products or for product types. Each pair shows its share of all
    orders (support), the chance the second is in the basket when the first is (both ways), how many times more often
    than chance (lift), and revenue ($ and % of all product revenue, price x units before discounts).
- Worked out from the orders the tab already reads (`cro/baskets.py`): no new request, read or cache. Measured on
  10 Dec: 24 ms for Ridhi's 3,900 orders over 60 days. Nothing mentions stock: every print is made to order.
- Undo: set `CRO_BUNDLES=false` (or remove it) and restart; the old Bought together card comes back unchanged.

## 2026-12-10 (CRO: promo code health)

### Added
- **Is each promo code working and being used?** (managers' request, 10 Dec 2026; behind `CRO_CODE_HEALTH`, off by
  default). On CRO > Sales, the Discount codes card now shows per code:
  - revenue (net sales) in $ and as a share of all net sales;
  - orders and revenue against the comparison period, or "new" for a code not used then.
- **"Codes to check"** under the table:
  - live campaign codes in Shopify with no orders in the chosen days, among codes live for at least one whole day
    before the last chosen day in the store's time zone (live since, uses ever);
  - codes that stopped: 2 or more orders in the comparison period, none now.
- The live-code list comes from one read-only Shopify call per store per hour (`cro/shopify.py` `live_discounts`).
  One-use codes made for a single shopper (about 1,100 at Ridhi and 630 at Cotton Print Club on 10 Dec) are left out
  and counted in a note. If the call fails, the card says so and still shows every other figure, and the call is
  tried again at most every 10 minutes. The first open in an hour takes 3-6 s longer (measured 10 Dec: Ridhi 5.7 s,
  Cotton Print Club 3.1 s; later opens 0.6-0.7 s). Memory: under 1 MB for both stores' kept lists.
- Plan only, not built: counting codes the checkout refused (`docs/plans/cro-failed-discount-codes.md`); needs the
  owner's and Ravi's approval and a development store test.
- Undo: set `CRO_CODE_HEALTH=false` (or remove it) and restart; the card is exactly as before.


### Added
- **The Ads plan is one work list in the sheet's order** (owner approved part A of `docs/plans/ads-work-lists.md`,
  10 Dec 2026, with the proposed answers to its decisions). Behind `ADS_BUYER_PLAN`, as before:
  - Start here lists all six steps with what waits and when, the live offer questions answered on the page, and the
    sheet's six golden rules.
  - Steps 3, 4 and 5 are the parts of Ads > Tests as their own pages (`/api/ads/plan/tests`): where to launch, copy
    tests, audience tests.
  - Step 4 shows each copy test's Text A (the offer), B (the benefits) and C (a story). Claude writes all three in one
    call on a press, once per winner (`buyer_service.draft_copy_texts`), stored in the row's `new_text`; each text gets
    the same claims check as an old-text fix.
  - "Write all empty texts" on steps 1 and 4: one row at a time with progress shown, texts already there are kept,
    and texts written before the allowance runs out stay (`writeEach` in `frontend/src/lib/ads.js`).
  - Step 6 shows each losing ad's Ad ID.
  - With All chosen in the top bar, each plan page shows Ridhi, then Cotton Print Club, one under the other (one
    request per brand; form fields are named per brand so both fit on one page). The other Ads pages still ask for one
    brand.

### Changed
- While `ADS_BUYER_PLAN` is on, the Ads menu shows Start here and steps 1 to 6 first and moves Overview to Tests to the
  top of Advanced (`moduleLists` in `routes.mjs`; `/api/auth/me` lists `adsBuyerPlan` as off when it is off). Live
  offer facts moved from Advanced onto Start here. The demo lists the plan as switched off.
- Re-tests count a version as unspent only after 7 days live (`buyer_plan.RETEST_DAYS`, plan decision 4), not 3: on
  10 Dec Ridhi's list went from 43 to 33 versions. Ads > Actions keeps 3 days (`metrics.STARVED_DAYS`).
- The Tests answer carries today's date, the highest live discount and each copy candidate's headline, primary text
  and last 7 days.
- After review (10 Dec 2026):
  - A copy test's three texts are kept only when Claude wrote all three. They are stored with curly quotes and dashes
    as they are, and each text is cut at a word to fit the 2,000-character row. A cut text ends in " …" and its check
    says so.
  - Start here counts steps 4 and 5 from the ad figures it already read, instead of reading them a second time.
  - "Write all empty texts" waits while a single Draft is still running, so no row is paid for twice.
  - The status fields, the empty-list line and "Write all" live once in `components/ads.jsx`.
  - The briefs and the plan share one Claude call helper (`creative.versions.draft_words`, renamed from `_call`).
  - The allowance message says ad texts can be typed straight into Ads Manager.
- Text C of a copy test is a scene in the brand's voice, never an invented "I"/"my sister" story (owner, 10 Dec
  2026). A copy text that speaks as "I", "my" or "me" shows a problem on step 4
  (`version_words.first_person_problems`).
- "Write again" on step 4 (owner, 10 Dec 2026): a copy text with a warning can be written again by Claude, told what
  was wrong (about $0.02); the other two texts stay. A text without a warning is never rewritten, and the swap happens
  only while the saved texts are still the ones read (`buyer_service.redraft_copy_text`, `data.replace_draft_text`,
  `POST /api/ads/plan/items/{item_id}/texts/{key}/redraft`).

## 2026-12-10 (CRO: the product list and the store time zone come from the database)

### Changed
- **CRO › Products and Ads diagnosis read the product list from the database, not Shopify** (owner, 10 Dec 2026: pages
  never call Shopify when opened; plan `docs/plans/pages-read-from-database.md`, step 1). Titles, types and "from $X"
  prices come from `flowmerce.product` and `flowmerce.variant`, which the shared sync refreshes every hour; removed
  products and variants are left out (`modules/cro/data.py` `product_catalog`). Checked on 10 Dec: the same 1,060 Ridhi
  and 504 Cotton Print Club products and prices as Shopify's own list.
- **CRO reads each store's time zone from the database, not Shopify** (same plan, step 1). Nearly every CRO page
  request used to ask Shopify for it (kept 6 hours, asked again after every restart). It now comes from
  `flowmerce.store.timezone`, read once per process (`modules/cro/data.py` `store_zone`); UTC, with a log line, when
  it cannot be read. Before the switch the database had Cotton Print Club on America/New_York while its Shopify store
  is on America/Phoenix; the database team corrected it on 10 Dec at 05:30 UTC at the owner's request. A restart
  picks up a corrected zone.

### Removed
- The Shopify product-list and shop-information reads in `modules/cro/shopify.py` (`product_catalog`,
  `warm_catalog`, `shop_info`).

## 2026-12-09 (CRO: the Action plan no longer runs Claude by itself)

### Changed
- **Opening CRO › Action plan no longer asks Claude for a plan** (owner, 9 Dec 2026: the section is to be removed). The
  page's once-a-day automatic request (`auto: true`) now only answers the saved plan; only "Refresh" spends from the
  Claude budget (`modules/cro/ai_advice.py` `start`).

## 2026-12-09 (SEO & Blog: calendar blogs publish themselves)

### Added
- **Calendar blogs go to Shopify with no person authorizing them** (owner, 9 Dec 2026: "every blog published on Shopify
  automatically ... no delay and no authorization on the publishing part"). With the new switch `SEO_AUTO_PUBLISH` on, a
  blog the automatic pipeline wrote, pictured and checked is sent to Shopify the moment it is finished, hidden until
  10:00 on its calendar day; if that time has already passed it goes live at once. Each send is recorded as
  "publish.authorize_auto" in the audit log, and the blog's calendar slot says what happened
  (`services/auto_blog.py` `publishes_itself`, `services/publishing.py` `send_automatically`,
  `services/calendar_plan.py` `run_publish_entry`).

### Changed
- **The owner's read-only rule for Shopify blogs is lifted for these blogs only.** Products, orders and shipping stay
  read-only.
- **What still stops a blog:**
  - A blog whose final quality check still has open points waits for a reviewer, as before.
  - Blogs written by a person also wait for a reviewer.
  - `ALLOW_LIVE_PUBLISH` stays the server's master switch.
  - A send Shopify refuses is marked failed under Publishing, where a person can retry it.

### Known limits
- **Off by default.** Turn it on locally first, then on the Droplet. The Droplet also needs `SCHEDULER=true` before it
  writes any blog.
- **Blogs already waiting are not sent.** They were finished before the switch existed and still need one click under
  Publishing.
- **Undo:** set `SEO_AUTO_PUBLISH=false`; blogs go back to waiting for a reviewer.

## 2026-12-09 (Ads: a reached Meta request limit waits for the hourly round)

### Fixed
- **The Meta copy kept Ridhi's request limit full** (owner, 9 Dec 2026). When Meta answered that an ad account had used
  90% of its limit, the Ads job tried every account again 5 minutes later, as for a network blip. Each retry spent
  more of Meta's processing-time allowance (91% for Ridhi, 62% for CPC; requests were only 1%), and this computer and
  Render both ran the job, so from 08:00 UTC Ridhi failed every run (16-22 runs an hour instead of 2). A reached
  limit now waits for the normal hourly round (`ads/scheduler.py`, `LASTING`); other passing failures still retry
  in 5 minutes. Test: `tests/unit/ads/test_google.py`. This computer's `.env` now has `ADS_SYNC_MINUTES=0`, so only
  Render copies the ad accounts (the local app still reads the shared database).

### Changed
- **The Meta copy reads ad creatives only when needed** (owner, 9 Dec 2026: "Yes, build it"). Measured the same day:
  reading every ad with its creative and 600 px picture used 86% of Meta's hourly processing time for CPC's 1,050
  ads, while every other request together used under 2%. Behind `ADS_LIGHT_CREATIVES` (off by default; on locally,
  off on Render), an hourly round asks Meta for the cheap ad list (about 1%) and reads the full creative only for ads
  that are new or on a changed creative (a dry run on 9 Dec: 0 of 1,050 CPC ads and 4 of 758 Ridhi ads). Every other
  ad keeps its saved picture and copy; its status, name and ad set still update every round. The full round (about
  once a day) still reads every creative: Meta's picture links expire 1.3-4.5 days after reading, and paused ads are
  shown too. So the heavy read runs about once a day instead of every hour. Files: `ads/light_ads.py` (new), `ads/sync.py` (`save_ads`),
  `ads/meta.py` (`ad_list`, `ads(ids)`), `ads/data.py` (saved creative id), `ads/config.py`
  (`light_creatives_on`). Tests: `tests/unit/ads/test_light_ads.py`, `tests/unit/ads/test_meta.py`. Undo: remove the
  setting.

## 2026-12-09 (Creative Strategist > Video briefs and Static briefs: the media buyer's sheets, phase 2)

The owner's video editor and static designer sheets, as two Creative Strategist pages (owner, 9 Dec 2026: "Yes, build
Phase 2"). Behind `CREATIVE_VERSION_BRIEFS` (off by default; off locally and on Render). Saving needs
`new-database-sql/creative_versions.sql` run in Supabase (not run yet). Nothing is written to Meta.

### Added
- **Video briefs and Static briefs** (sidebar items under Creative Strategist): one block per winning ad (active, 10+
  purchases at the win ROAS of Ads > Rules, a creative code such as CR396; at most 30, P1 still winning this week,
  P2 winning over 30 days, P3 later) with its results, hook rate and share who watch to the end against the account's
  usual, where viewers leave (in seconds when the video length is known), the testing campaign, the new ad set name and
  the scaling campaign a winner moves to (from Ads > Tests). One row per new file to make: what changes (everything
  else KEEP), the exact words, what the editor needs, sizes, file name, and whether it is already in Meta (an ad named
  `CR396-C`). A weak hook puts the three hook versions first; few viewers to the end puts the scene change and short
  cut first. Print swaps name 1-2 other active prints of the winner's collection (every print is made to order).
- **Status, owner, due date, note and words per row**, saved one field at a time with a history line
  (`flowmerce.creative_version`, `creative_version_history`). Words a person types are a draft until someone approves
  them; changing approved words makes them a draft again. An approval only lands on the words the approver saw (the
  row must be unchanged since the page opened). Flowmerce's own fixed words are never saved over, and a version
  already in Meta keeps showing "Uploaded to Meta" until someone picks another status.
- **"Draft words"**: one Claude call per winner (low effort, about $0.05-0.15) writes the words of the rows that have
  no words at all, saved as drafts; a person's typed draft or an earlier draft is never replaced, so a second press
  costs nothing. Capped at $3 a week per brand inside the shared Claude budget; refused before any
  spending when saving is not ready. A claims guard flags unconfirmed claims (hand-quilted, free shipping, customer
  counts, reviews, star ratings), order-by, ships-by or holiday delivery wording, a sale day that is over and any price or % the winner
  does not already use. Flowmerce's own words (print to use, where to cut, lifestyle, story) need no approval.
- Files: `creative/version_briefs.py` (the rules), `creative/version_words.py` (prompt and claims guard),
  `creative/versions.py` (page, saving, drafting), routes in `creative/api.py`, `frontend/src/components/creativeVersions.jsx`,
  tests `tests/unit/creative/test_version_briefs.py` (78).

### Changed
- `tests/unit/ads/test_ad_tests.py`: the rule-words test sets `ADS_SHEET_TEST_RULE` itself, so the local `.env` no
  longer decides its result.

### Architecture
- Claude is called through `claude._structured` with the module's own prompt, as the other Creative outputs do, rather
  than a new function in the SEO Claude helper. Scene-by-scene maps are not built: Flowmerce keeps only the video id,
  not the video.

## 2026-12-09 (Shipping: the health list checked against real orders)

The owner's health export (285 Ridhi rows, 165 orders) was checked parcel by parcel against the board. Five rules
listed parcels wrongly or hid them; each is fixed in `shipping/board.py` with tests in `tests/unit/shipping/test_board.py`
(`HealthListCheckedTest` and the updated `test_parcel_delivered_by_another_carrier_leaves_the_delay_figures`).

### Fixed
- **FedEx India's paperwork hold is Customs.** 72 Ridhi parcels have sat in New Delhi since 5-7 Dec with "Improper or
  missing paperwork, contact Customer Service". FedEx's own answer only says "Shipment exception"; Shopify's scan has
  the reason. While the carrier's own last word is only a bare "Shipment exception", Shopify's newest scan now
  counts for the customs check, and "paperwork" is a customs word. A carrier reason of its own ("Recipient not
  available") still wins over Shopify's older words, so an address problem is never filed as customs. Live: Customs paperwork needed 4 -> 76, carrier problem 78 -> 6.
- **"Archived in Shopify, but the parcel has a problem" judges the parcel itself**, not the worst parcel of its order:
  6 parcels moving normally left the list.
- **"Lost or returned, no next step" skips parcels already sent again** (the board's own reshipped signals: same
  items sent again, another carrier delivered the order, a replacement order). Ridhi 12 -> 9 (# RBP8259, # RBP9008,
  # RBP9203), CPC 7 -> 4.
- **A Shopify scan that only says a label exists is not a carrier scan.** It no longer becomes the parcel's last scan,
  so a parcel FedEx never received is listed as "Carrier never received it" (# RBP6838, # RBP8727) instead of
  "Carrier scans missing" (2 -> 0). `is_label_only` is the one test for label-only words.

### Changed
- **A tracked parcel sent after the order was delivered stays open** (owner, 9 Dec 2026), as partly delivered, and as
  never received once the carrier has said nothing for 3 days. Before, any parcel the carrier never scanned, and any
  extra Amazon parcel (#7254), closed with the delivered order. A later fulfilment with no tracking number still
  closes (# RBP6462). Live: 6 more parcels open (# RBP8701, # RBP8727, # RBP8970, # RBP9332, # RBP9504, CPC #9167),
  5 of them Amazon parcels moving now.
- Live result (local, 9 Dec): Ridhi 285 rows / 165 orders -> 281 / 167; CPC 52 / 44 -> 50 / 42.
- Undo: revert the edits to `shipping/board.py` (`CUSTOMS_RE`, `customs_text`, `is_label_only`, `with_shopify_scans`,
  `scans_missing`, `health_rows`, `_sent_after_delivery`, `_mark_order_delivered`) and their tests.

## 2026-12-09 (Ads > Tests: the media buyer's sheet, phase 1)

From the owner's review of the Ridhi media buyer's action plan (Phase 1, approved 9 Dec 2026). Nothing is written to
Meta: the team makes each test in Ads Manager and Flowmerce reads it back by its ad set name.

### Added
- **Ads > Tests** (new sidebar item under Ads, Meta only; one request when it opens, `GET /api/ads/tests`):
  - *Where to test, where winners move*: every testing (ABO) campaign with the scaling (CBO) campaign its winners move
    to. The team may choose another scaling campaign; the choice also moves Gap and Actions.
  - *Copy tests*: winners with 20+ purchases at ROAS 2.2+ (6 at most, one per creative) with the ad set name to use
    (`CODE | Copy test | date`) and the budget; running copy tests ("CODE | Copy test" ad sets) are judged after 3 days
    (best ROAS with 5+ purchases).
  - *Audience tests*: proven winners (30+ purchases at ROAS 2.2+) with the three tests from the sheet (placements,
    optimise for purchases, audience suggestions), the CONTROL and TEST ad set names, $50 a day for 5 days, 2 at a
    time; running tests compare TEST with CONTROL (ROAS 15% higher and 10+ purchases wins).
  - Per row: status, owner and due date, saved with `PATCH /api/ads/tests/{item}` (audited as `ads.test_item_saved`).
- **The media buyer's judging rule** behind `ADS_SHEET_TEST_RULE` (off by default): from $110 up to $220 a test ad
  wins at ROAS 2.2 (ABO: "graduate", copy the same post), gets 2 more days between 1.8 and 2.2, and is turned off
  under 1.8. Under $110 and from $220 the Daily sheet's rules stand.
- 13 new settings on the Rules tab (three groups: judging a test, copy tests, audience tests). The Rules tab refuses
  a "more days" ROAS above the win ROAS, and extra days that would reach the proven spend.
- `ads/ad_tests.py` (test ad set names, candidates and answers, pure functions); `data.work_items` and
  `set_work_item`.
- `new-database-sql/ads_work_items.sql` (tables `flowmerce.ads_work_item` and `ads_work_item_history`, RLS on) and its
  `_rollback.sql`. Until it is run the page shows every figure and says saving is not ready.
- `tests/unit/ads/test_ad_tests.py` (54 tests); `frontend/src/components/adsTests.jsx`; the demo answers both routes.

### Notes
- `copy_winner_purchases` = 20 is Flowmerce's starting value: the sheet named its 6 winners without a number.
- Live Ridhi read (9 Dec, read-only): 7 testing campaigns mapped, copy candidates CR396, CR208, CR180, CR228, CR445,
  CR432 (the sheet chose CR396, CR432, CR372, CR155, V6/CR420, CR208); 8 audience candidates; no test running yet.
- Undo: remove `ADS_SHEET_TEST_RULE`; run `new-database-sql/ads_work_items_rollback.sql`; revert the files above.

## 2026-12-09 (Ads Actions: old sale text and starved test ads)

From the owner's review of three Claude-on-Meta reports (Step A, approved 9 Dec 2026). Behind `ADS_ACTION_CHECKS`,
off by default; nothing is written to Meta.

### Added
- **"Old sale text" cards on Ads > Actions:** a live ad whose primary text or headline still names Thanksgiving,
  Black Friday, Cyber Monday or Christmas after that day (the 90 days before it count as current), or offers more off
  than the store's highest live discount. Catalogue campaigns are left out. They come first in the list.
- **"Needs a fair test" cards:** a live ad in a testing (ABO) campaign that has run 3 days or more and spent less than
  the test spend ($110), so it was never judged. The newest 10 are shown. Scaling (CBO) campaigns are left out, since
  Meta itself decides which ads get money there.
- **Rules tab › Live offer › Highest live discount (%):** 70 for both brands (owner, 9 Dec 2026); 0 turns the discount
  check off.
- The ad sync's stored ad text (`ads_creative.primary_text`, `headline`) is now read for the Actions list (new
  database only).
- `tests/unit/ads/test_action_checks.py`: 29 tests with fixed dates (sale-day edges including the 90-day lead,
  discount phrasings, "100% cotton", starved-ad edges, catalogue left out, at most 10 cards, switch off, order), and
  one test in `test_new_database.py` that the ad's words are read from `ads_creative`.
- Each fair-test card adds the new ad set's daily budget (test spend ÷ 3, $37) to the "daily budget" line on Actions.
- The sale-day check uses the ad account's today, so Black Friday words are flagged from the Saturday. When no live ad
  has saved words (the old database), the log says why no "Old sale text" card appears.

### Checked
- Read-only on live Ridhi data with the switch on: 15 old-sale cards and 10 fair-test cards (48 starved test ads in all);
  the Actions answer took 0.30-0.40 s warm both off and on (the two checks alone take about 6 ms).
- Demo: Rules tab field shown at desktop and 390 px; no console errors. Its hint says it works only while the checks
  are switched on.

### Not checked
- Cotton Print Club live data; the Actions tab in a browser against the live app (only the demo was opened).
- Words inside pictures and videos are not read; only the ad's first primary text is checked; retired discount codes
  (for example BLACK20) are not checked yet.

## 2026-12-09 (Shipping Overview and Analytics on the shared layout grid)

Owner approved 9 Dec 2026 ("Yes, build it"), after the Creative Insights and Ads pages.

### Changed
- **Shipping > Overview:** the Active shipments ring and the four figures beside it are now two exact halves (one class,
  `ship-hero`, because Home shares `.ov-hero` and is untouched). Same content; the halves stack below 1000 px.
- **Shipping > Analytics:** the six-figure band is now separate boxes on the shared grid: Active shipments and
  Critical (9+ days) as the two large boxes, then Days since last scan, Hand checks, Value at risk and Carriers in use
  as four small ones. On a phone the large boxes are full width and the small ones two across. Click-throughs and colours kept.
- **Overview hero made shorter (owner, 9 Dec 2026):** smaller ring, tighter legend rows and figure boxes, shorter bar pictures, all scoped to Shipping (`.ship-page .ship-hero`). Demo height 366 px to 283 px; 8 legend rows still fit. Backup: `data/undo/globals.before-ship-compact-2026-12-09.css`.
- **Journey boxes and section headings shortened too:** under `.ship-page` only (padding, 20 px figures, 18 px headings). Demo: boxes about 83 px, triage heading starts about 40 px higher. Backup: `data/undo/globals.before-ship-compact2-2026-12-09.css`.
- **Triage chips and rows tightened:** chips 24 px, rows 44-48 px (about 8 px less each), smaller age badges and tags, under `.ship-page` only. Backup: `data/undo/globals.before-ship-compact3-2026-12-09.css`.
- **Medium widths (1001-1280 px, sidebar open):** found at 1100 px that names like "Tracking missing" and the week dates were cut off after the halves change; the ring now shrinks to 96 px and the day ranges hide there. 390 px re-checked: stacked, no sideways scroll (the filter chips scroll inside their own strip, as before). At 1100 px the triage rows stack to about 77 px (existing narrow-screen layout, not changed). Backup: `data/undo/globals.before-ship-compact4-2026-12-09.css`.
- **Narrow triage rows (701-1100 px):** the reason now sits beside the order instead of under it, so rows are 45-48 px instead of 77 px; on a phone it stays under with less padding (rows about 96 px, no clipping). Backup: `data/undo/globals.before-ship-compact5-2026-12-09.css`.
- No list, count or section was added, removed or overlapped (one order, one section stays true). In production,
  Shipments and Hand checks are lists and were left alone.
- Files: `frontend/src/views/Shipping.jsx`, `frontend/src/app/globals.css` (old `.ship-band`/`.ship-cell` rules replaced
  by `.ship-box`; new Shipping grid rules at the end), new `frontend/tests/shipping-layout.test.mjs` (9 tests).

### Not checked
- Demo data only (no live Shipping data); Safari and Firefox; the other Shipping tabs were not changed or re-checked.
- Browser checks at 1440, 1100 and 390 px passed (no sideways scroll). Not committed; goes in with the Shipping commit.

### To undo
- Undo by hand, because both files also hold other uncommitted work: put back the old hero class and the old band and
  `BandCell` in `Shipping.jsx`, the old `.ship-band`/`.ship-cell` rules in `globals.css`, remove the "Shipping on the
  layout grid" section at its end, and delete `frontend/tests/shipping-layout.test.mjs`. The copies in
  `data/undo/*ship*2026-12-09*` show the old text.

## 2026-12-09 (Ads Overview on the shared layout grid)

Second page on the grid the owner chose (option C with B's order), after Creative Strategist Insights. The CRO page,
the other Ads tabs and the Ads company view are unchanged.

### Changed
- **Order on the Ads Overview:** the Day strip, Today's plan, then MER and Store sales as two equal large boxes, then
  Ad spend and Meta ROAS as small boxes beside the four supporting figures (Store orders, Average order, Ad cost per
  order, Meta purchases, now two by two in one box), then Daily sales goal beside Meta and Google, then the two charts.
  Before, the goal and the platforms were the only pair; the four figures ran as a thin strip of their own.
- **Equal rows:** every row's boxes are the same height, so the page is about 300 px shorter (2,112 px against 2,423
  at 1440 px wide, with demo data) and has no half-empty boxes.
- **Up to 1280 px wide** (laptop with the sidebar open, tablet): the half-width boxes take the whole row and the four
  figures run four across again. **Phone:** one column; Ad spend and Meta ROAS stay two across.
- **Changed from the approved plan, after seeing the real page:** the plan put the goal card beside Ad spend and Meta
  ROAS, with the four figures in one full-width box. With the goal card beside them, the two small tiles stretched to
  462 px and were mostly empty, so the four figures now sit two by two in a half-width box beside the two small tiles,
  and the goal card sits beside Meta and Google. The owner accepted this change on 9 Dec 2026.
- No figure, chart or request was added or removed; the page still reads from the same one combined request.
- Removed the `.ads-pair` styles from `globals.css`: the goal and platforms pair they laid out no longer exists, and nothing else used them.

### Not checked
- Only the demo's sample data was seen (Ridhi, platform All). Live figures, the Meta-only and Google-only views, a
  brand with a missing platform, and Safari and Firefox were not looked at.
- Between 1281 and about 1400 px the two-by-two figures box is narrow (about 450 px); it was not measured there.

### To undo
- Copy `Flowmerce/data/undo/Ads.before-layout-grid-2026-12-09.jsx` over `frontend/src/views/Ads.jsx`. That file also
  holds other uncommitted Ads work from before, which the copy contains, so the copy is the state just before this
  change.
- Remove the "Ads Overview on the layout grid" section at the end of `globals.css` (backup before the change:
  `Flowmerce/data/undo/globals.before-ads-layout-grid-2026-12-09.css`).
- Delete `frontend/tests/ads-layout.test.mjs`.

## 2026-12-09 (Creative Strategist Insights on one shared layout grid)

The owner was not satisfied with the alignment of the boxes and charts and chose option C (one strict grid with three
box sizes) with option B's order (the answer first), tried first on Creative Strategist > Insights. The CRO page and
every other page are unchanged for now.

### Changed
- **Insights figures:** Revenue and ROAS are the two large boxes on top (equal size), then Spend, CTR, Cost per
  purchase and Best format as four equal small boxes. Before, six equal tiles ran across in a row of 6 / 3 / 2.
- **Order on the page:** figures, Performance by group, Recommendations, then the winners and losers detail.
  Recommendations moved up from the bottom: it says what to do, so it comes before the long tables.
- **Tablet and phone:** small boxes pair up up to 1280 px wide (tablet and small laptop); on a phone the large boxes go full width and the small ones
  stay two across.
- **Shared grid:** `.layout-grid` with `.span-3` (small), `.span-6` (large), `.span-12` (wide), one 16 px gap, equal
  heights per row, at the end of `globals.css`. Other pages move over one by one when the owner approves.

### Not checked
- The demo has no sample data for this page ("No demo data for GET /creative/insights"), so the tiles were checked in
  the browser by putting the same markup and styles into the page (desktop 1440, tablet 900, phone 390): equal sizes,
  straight edges, no sideways scroll. The real page with live data, and the Recommendations and winners sections in
  their new place, were not seen. Safari and Firefox were not tested.
- The winners and losers table has ten columns, so it stays full width; it was not put beside Recommendations.

### To undo
- Copy `Flowmerce/data/undo/Creative.before-layout-grid-2026-12-09.jsx` over `frontend/src/views/Creative.jsx`.
- Remove the "layout grid" section at the end of `globals.css` and put back the three `.cc-kpis` lines (see
  `Flowmerce/data/undo/globals.before-layout-grid-2026-12-09.css`; that copy also holds other uncommitted work from
  before, so restore only those lines by hand).
- Delete `frontend/tests/creative-layout.test.mjs`.

## 2026-12-09 (CRO Drop points: the Why of each page on the screen)

### Added
- **Drop points phase 4** (owner, 9 Dec 2026, "Yes, build it"; `docs/plans/cro-drop-points.md` sections 4, 5 and 10): the
  phase 3 rules now reach the screen.
  - **Page list:** two new columns for the 15 pages shown: "At stake" (orders lost x the store's average order) and "Why"
    (three small marks for Shopify, GA4 and Clarity: red worse, green better, grey as usual, hollow too little data;
    then the verdict and the likely cause in one line). List order is unchanged (one average order, so money has the
    same order as orders lost). A page with no drop shows no money.
  - **Why card** for the picked page: the verdict, each source's vote with its figures now and usually (clues such as
    engaged sessions are marked and do not vote), the likely cause with where the fix starts, or "Cause unclear", or for
    sources that disagree a pointer to the Clarity recordings.
  - **Updates notice** "Clarity cannot vote yet" until Clarity has 21 days of its own figures (it has 0 on 9 Dec), so
    until then a drop point needs Shopify and GA4 to agree.
  - **Requests:** opening the tab is still one request (the Why of the 15 pages comes inside it; stored GA4 and Clarity
    rows and the order copy are read together, right after Shopify's reports because they need the pages shown;
    nothing new is asked of Shopify). Memory: each kept page answer now also holds Shopify's page rows (about 2,100
    rows a period for Ridhi, roughly 2 MB a key, estimated not measured), kept 5 minutes per brand, range and device
    as before. Picking a page makes
    one more, `/api/cro/drop-points/why`, because only that card needs the page's mobile speed (one Shopify report).
  - Server: `cro/drop_cards.py` (new, pure: puts one page's votes, money and cause together, Clarity's "PC" read as
    desktop), `cro/service.py` (`_drop_run` kept like a page answer, `drop_points_page`, `drop_point_why`,
    `PageBehaviour`, `_average_order`), `cro/drop_funnel.py` (`read_clarity`), `cro/site_health.py` (`page_speed`),
    `cro/ads_landing.py` (per-ad landing-page views, for the "one ad sends most visits" evidence), `cro/api.py` (route).
    Frontend: `croDropPoints.jsx` (`WhyCard`, vote marks), `views/Cro.jsx`, `lib/cro.js`, `demo/modules/cro.js`.
  - Votes exist only for the pages shown. The promise-mismatch cause works for ads only (no search terms are stored
    per page); until Clarity votes, causes lean on Shopify and GA4 and are mostly "Unclear".
  - Checked: demo and live Ridhi at desktop and 390 px (no sideways page scroll). Live, one day (7 Dec): opening the
    tab made 1 request of its own, 1.8-3.0 s the first time (Shopify's six reports, as before) and 0.2-0.4 s once
    Shopify's answers were kept; the Why request took 0.5-0.6 s.
  - Tests: `tests/unit/cro/test_drop_cards.py` (21; 8 broken copies were each caught), changes in `test_drop_funnel.py`,
    5 new in `frontend/tests/cro-drop-points.test.mjs`.

### Changed
- `ads_landing.by_page` ads entries now carry `lpv` (landing-page views). The "Biggest drop" chip is red.

### Not done (phase 5, not approved yet)
- Claude's wording of the action plan and the "Start experiment" link.

### Slip to know about
- While tidying the new files I ran `ruff format src` on the whole folder. It rewrote layout (not meaning) in files
  outside CRO. Ten that had no owner changes were put back with git. Eleven Shipping files that carry the owner's
  uncommitted work (`amazon_mcf`, `api`, `board`, `config`, `fedex`, `mcf_sheet`, `mcf_sync`, `rules`, `service`,
  `shopify_source`, `supabase`) and the untracked `shipping/production.py` stay re-laid-out; the full Python tests
  pass (the one failure is the Ads test that failed before).

### To undo
- Delete `cro/drop_cards.py` and `tests/unit/cro/test_drop_cards.py`; in `cro/service.py` put `drop_points` and
  `drop_points_page` back to the earlier single function (no `_drop_run`, `PageBehaviour`, `_average_order`,
  `_judge_pages`, `drop_point_why`); remove `read_clarity`/`_read_stored` in `drop_funnel.py`, `page_speed` in
  `site_health.py`, the `/drop-points/why` route in `api.py`, the `lpv` key in `ads_landing.py`; in the frontend remove
  `WhyCard`, `VoteMarks`, `WhyLine` and the two grid columns, the `w` request in `Cro.jsx`, the phase 4 helpers in
  `lib/cro.js`, the demo `dpWhy`/`dropPointWhy` and the "phase 4" block after the Drop points styles in `globals.css`.

## 2026-12-08 (Smooth page changes and loading outlines shaped like the page)

The owner approved the next two steps after the Apple motion set; the iPhone check was skipped at the owner's request.

### Changed
- **Choosing a page in the sidebar** now fades the old page out and the new one in, a little lifted, while the top bar
  and the sidebar stay still (about a third of a second). If the hosted app is slow to answer, the fade lets go after
  0.6 s so the screen never looks frozen; the page then changes as before. Ctrl/Cmd-clicks (new tab), the page already
  open, people who ask for less motion and browsers without the feature (Firefox, Safari before 18) work exactly as
  before. Links inside pages are unchanged.
  Clicking a second page while a fade is still running takes over: the screen ends on the second page and the fade
  ends once, when that page arrives.
- **The loading outline has the shape of the page that is coming**: Home's large tile beside the small ones, an
  overview's date controls, three cards and charts, or a list's filter chips and table rows. Other pages keep the
  general outline. When the data arrives the outline fades out over the page instead of being swapped for it; a page
  that needs no wait shows at once, as before. Which page gets which outline is one table, `lib/placeholders.js`.
- No new requests or server work: page request counts are unchanged.

### Not checked
- A real iPhone (skipped at the owner's request), Safari and Firefox.
- The fade on the hosted app: in the demo preview a page the server had not prepared yet took up to 1.5 s (development
  mode only); a prepared page arrived in 0.2 s and the whole fade took 0.5 s.

### To undo
- Delete `frontend/src/components/pageTransition.js`, `frontend/src/lib/placeholders.js` and
  `frontend/tests/page-change.test.mjs`; in `components/Shell.jsx` remove `createPageChanger`, `PageChange`,
  `PageArrival` and the `onClick` on the sidebar links; in `components/LoadGate.jsx` go back to one `PagePlaceholder`
  without `outline`, `leaving` and `fading`; remove the "page changes fade" section at the end of `app/globals.css` and
  the outline rules after `.load-gate-row`.

## 2026-12-08 (CRO Drop points: the rules for votes, money at stake and causes)

### Added
- **Drop points' rules (phase 3)** (owner, 8 Dec 2026; `docs/plans/cro-drop-points.md` section 4), as plain
  functions in `cro/drop_points.py`. Not on the screen yet: phase 4 wires them in.
  - Three witnesses vote on a page and device against its own usual 28 days, with the funnel's 95% test: Shopify
    (orders out of visits), GA4 (add-to-carts out of sessions) and Clarity (visits with rage clicks, dead clicks or
    quick backs; higher is worse). A witness needs 21 days of its own figures and 30 visits.
  - Two "worse" make a drop point, even if the third source says "better" (owner, 9 Dec 2026). One "worse" puts
    the page on watch; one "worse" with a "better" means the sources disagree and no cause is given.
  - Money at stake: orders lost x the store's average order, in cents, rounded once. Pages without a usual have no
    money figure and come after the priced ones, most visits first.
  - The likely cause from a fixed table of six patterns, named only with all of its evidence, otherwise "Unclear".
    "Many searches found nothing" was left out: Shopify's searches are not tied to a page.

### Changed
- **The GA4 page report reads 31 days back once** (`cro/behaviour.py`, `ga4_ranges`), so GA4 can vote at once
  instead of from about 26 Dec. When the history is short, the daily read also asks the days 4-31 back in four
  week-long pieces, newest first, each saved before the next. "Short" means: within the last 31 days, the oldest
  day that all three reads (page, page x device, page x channel) have stored is under 29 days back, or one of them
  has none. So a read that fails part-way, even half-way through a piece, is done again next time, and so is the
  first read after the read was switched off for a while (`oldest_ga4_day`). Which day a stored row covers is now
  one helper (`behaviour.stored_day`, the middle of its window), also used by the funnel's GA4 figures. Only where `CRO_GA4_PAGE_READ` is on (locally); it runs on the first GA4 read after the
  local app restarts. Expected size, from the first reads' figures: about 500 rows a day for Ridhi and 340 for
  Cotton Print Club, so about 24,000 rows (not measured).
- 66 new tests (`tests/unit/cro/test_drop_points.py`) and 17 in `test_behaviour_ga4.py` (including days in Los
  Angeles and Kolkata); 23 broken copies of the rules were each caught by a test.

### To undo
- Delete `cro/drop_points.py` and its test. In `cro/behaviour.py` make `read_ga4_pages` read `[GA4_DAYS]` only
  (drop `ga4_ranges` and `oldest_ga4_day`; `stored_day` can stay). Rows the history read saved are ordinary GA4 rows; they can stay.

## 2026-12-08 (Shipping on a phone)

From the phone work (owner, 8 Dec 2026: the CEO reads Flowmerce mostly on a phone); only Shipping's part goes live here.

### Changed
- **Shipments:** below 640px the five filters fold behind one Filters button that counts the filters set
  (`activeFilterCount` in `lib/shipping.js`), and each order is a card (order and days on top, status below).
- **Hand checks:** each order is a card: order and its type on top, what is wrong across the whole card below.

## 2026-12-08 (CRO Drop points: an Industry line on three cards)

### Added
- **Drop points shows how home stores usually do** (owner, 8 Dec 2026). Under three of the whole store's cards a muted
  line gives Littledata's median for Home & Furniture Shopify stores (78 stores, 31 Aug - 28 Nov 2026) with our own
  share counted the same way: Visits "Industry 1.0% of visits buy · ours 3.8%" (mobile 1.1%, desktop 1.3%), Added to
  cart "Industry 5.9% of visits add to cart" (all devices only), Bought "Industry 44.0% of checkouts buy" (all
  devices only). The best fifth of stores shows on hover. The source is named and linked in the funnel heading.
  Cards without a published figure (Viewed a product, Reached checkout, Seen, tablets, single pages) get no line.
  Context only: it never changes a verdict.
  - `cro/industry.py` (new): the fixed table and `lines`; `cro/drop_funnel.build` adds `store.industry` and
    `industry_source`. Frontend: `industryText` (`lib/cro.js`), `IndustryLine` (`croDropPoints.jsx`), the heading
    link (`views/Cro.jsx`), demo figures (`demo/modules/cro.js`).
  - The 16 direct competitors from the owner's competitor playbook are in `docs/plans/cro-drop-points.md`
    (open question 5) as the competitors to watch.
  - 12 new tests (`tests/unit/cro/test_industry.py`, 4 in `frontend/tests/cro-drop-points.test.mjs`). Browser check
    on live Ridhi data, desktop and 390 px.

### To undo
- Delete `cro/industry.py` and its test, remove the `industry` and `industry_source` lines from
  `drop_funnel.build`, and remove `industryText`, `IndustryLine`, the heading link and the demo `DP_INDUSTRY` figures.

## 2026-12-08 (CRO: no more silent 20-second waits when Shopify's report allowance runs out)

### Fixed
- **A CRO page no longer waits 20 seconds in silence when Shopify is busy** (owner, 8 Dec 2026). Cotton Print Club's
  Drop points once took 23 s and came back empty. Shopify allows each store 1,000 report points a clock minute; one
  Drop points query costs about 34 and the page asks six at once (measured the same day). After a restart the
  background warm-up re-reads every CRO view, so a page opened then could find the minute used up. The shared Shopify
  helper then waited 2 + 4 + 6 + 8 s without a log line and gave up. The cause is the best fit to the numbers, not
  seen in a log (there was none).
  - `seo/integrations/shopify.py`: every wait and the final give-up are logged with the brand. New `ask_once` asks
    once and raises `SlowDown` (or `TooManyRequests` for HTTP 429) with Shopify's cost figures. `_gql` keeps its
    waits for every other caller (orders, articles, Shipping, Creative), pinned by tests before the change.
  - `cro/shopify.py`: report reads ask once (`report_gql_for`, used by `cro/conversion.run`). When the allowance is
    used up the page says so at once: "...used up for this minute... Try again in about 40 seconds." Each answer
    notes what is left; within one minute the lowest figure wins, and a time without a zone is read as UTC.
  - `cro/service.py`: the warm-up waits until Shopify's minute resets whenever fewer than 400 points
    (`WARM_RESERVE`) are left, at most 60 s, so a page opened meanwhile has room.
  - 33 new unit tests (`tests/unit/seo/test_shopify_slow_down.py`, `tests/unit/cro/test_report_allowance.py`, one
    added to the warm-up test). Live check: both stores' Drop points read through the new path (about 2.5 s). Not
    checked live: the "used up" message, which would mean using up a store's allowance on purpose.

### To undo
- In `cro/conversion.py` put back `shopify.gql_for(store)` and remove `_leave_room_for_pages` from `warm_views`.
  That restores the old waits; the logging can stay.

## 2026-12-08 (CRO Drop points: a note when Google's search figures are not in yet)

### Added
- **Drop points says when Google's search figures are not in yet** (owner, 8 Dec 2026). Google sends its final search
  figures 2-3 days late, so a range ending yesterday showed no Google search line, or too few showings, without a
  reason. When the range ends after the last day Google covers, the Updates drawer now says so. With
  `CRO_GSC_PAGE_READ` on it names that day (the newest stored Search Console day, one small read in parallel with the
  page's others). Otherwise, or if that read fails (logged), it says the last days "may" have none yet, from the usual
  3-day delay (`search_pages.SETTLE_DAYS`). One device has no Google line, so no note. Code: `service._search_reaches`,
  `service._search_late`, `search_pages.stored_newest_day`; title in `views/Cro.jsx`. 14 unit tests.
  Checked in the browser at desktop and 390 px with the switch off. With the switch on (named day) it is checked by
  tests only, until the local app is restarted.

### To undo
- Remove `_search_reaches`/`_search_late`/`GoogleReach` and the fourth read in `service.drop_points`,
  `stored_newest_day` and `SETTLE_DAYS` in `search_pages.py`, the `search_late` title in `views/Cro.jsx` and the tests.
  No stored data changes.

## 2026-12-08 (Apple motion: one rhythm, cards that rise as you scroll, a top bar that gets out of the way)

The owner approved the motion ideas taken from Apple's MacBook page and Liquid Glass article (parts A-F).

### Changed
- **One motion rhythm (A).** Every entrance, chart draw and slide now uses four named timings and three named curves
  measured on apple.com, instead of 26 typed-in values. Charts and bars draw in 0.5 s (some took up to 1.2 s).
- **Cards rise into place as you scroll to them (B)** on every page, instead of all cards moving at once on open.
  Cards already on screen are simply there. The rise is over once a card is 96 px onto the screen, so no card is ever
  left faded, and it ends at a fixed place, so cards that never lifted on hover still don't. Rows that scroll inside
  their own box (the Calendar agenda) keep their old entrance. Browsers that cannot tie motion to scrolling show every
  card at once.
- **Top bar (C):** clear while the page is at the top, glass once the page scrolls under it. On computers the page
  behind a drawer is softly blurred as well as dimmed (not on phones, to keep them smooth; not behind dialogs, whose
  own glass would lose its blur).
- **Phone top bar (D)** slides away while reading down and comes back on the first scroll up. It stays while anything
  in it is in use (an open brand menu).
- **Phones (E):** the 14-day strip and the pipeline summary stop neatly on a card when swiped; chip rows and switches
  settle on a chip. Switches and menus have nested corners (pill 8 px inside a 12 px frame, menu rows 7 px inside 14 px).
- **Finishing touches (F):** arrows on buttons and links nudge 2 px toward where they lead; big Home, Creative and Ads
  figures sit a little tighter; charts wait to draw until their card scrolls into view, so every chart is seen drawing.
- Everything is off for anyone who asks the phone or computer for less motion; nothing adds requests or server work.

### Not checked
- A real iPhone or iPad (checked at 390 px and 778 px in the browser pane on 12 pages, including Calendar).
- Safari and Firefox. Safari 26 (iPhone, 2025) can tie motion to scrolling, so the CEO's iPhone most likely gets the
  scroll rise and the clear top bar: a real-iPhone check matters. Older Safari and Firefox show cards at once.

### To undo
- Remove the "Apple motion" section at the end of `frontend/src/app/globals.css` and the motion settings in its
  `:root`, putting back the typed-in curves (a copy of the file from just before is kept, not committed, at
  `Flowmerce/data/undo/globals.before-apple-motion-2026-12-08.css`); delete
  `components/topbarTuck.js`, `components/chartsInView.js` and `tests/apple-motion.test.mjs`; remove their two lines
  from `components/Shell.jsx` and the `icon-<name>` class from `components/Icon.jsx`.

## 2026-12-08 (Date picker fits on tablets and small laptops)

### Fixed
- **The date picker and "Compare to" panels** on the CRO and Ads pages no longer run under the sidebar or past the
  right edge of the screen on tablets and small laptops (seen at 780 px: the panel was 748 px wide, started under the
  76 px sidebar strip and made the page scroll sideways). The open panel now stays inside the page area, 16 px from
  the sidebar and the scrollbar, and narrows when the page area is narrower than the panel. On tablets (761-1024 px)
  the presets column is a little narrower so the two months keep their weekday names apart. Phones (one column) and
  wide screens look as before. Code: `fitInside` in `frontend/src/lib/cro.js`, `useFit` in
  `frontend/src/components/croDates.jsx`, a tablet rule after the `.dp-*` phone rule in `app/globals.css`.
- Checked in the browser on the demo preview at 390, 780, 1060 and 1280 px on CRO Overview and Ads Overview: both
  panels inside the page area, no sideways scroll. Not checked on a real tablet.
- To undo: put back the old `useFit` in `croDates.jsx`, remove `fitInside` from `lib/cro.js` and its six tests from
  `tests/cro-dates.test.mjs`, and remove the `@media (min-width: 761px) and (max-width: 1024px)` `.dp-*` rule.

## 2026-12-08 (Glass: lit edges, a lens rim and a light that follows the mouse)

The owner compared five glass styles side by side (a demo page outside the app, after studying Apple's MacBook page
and its Liquid Glass announcement) and chose "option 3" for its look and low cost.

### Changed
- **Small floating parts** (the top bar, menus, date and month pickers, the tag reminder, messages and the selected
  All / Ridhi / CPC and Day / Week / Month pill) are now two layers: a frosted centre and a clearer, brighter rim that
  lets the colours behind show at the edge, like the edge of a lens. Light catches the top-left edge and a faint shade
  sits on the bottom-right, so the glass reads as thick and rounded. The top bar's rim is thinner so page text never
  reads through it. The selected pill sits on the switch's solid track, so it gets the lit edges, rim and light without
  a blur (a blur there would only repeat the grey and cost work on every switch).
- **Large panels** (drawers, dialogs, the sliding sidebar, search results) keep one frosted layer with the same lit
  edges: the rim needs a second blur, which would cost too much on a big area.
- **The light follows the mouse** on computers (`components/glassShine.js`, started once by `Shell.jsx`; 8 tests in
  `tests/glass-shine.test.mjs`): one listener for the whole app, at most one update per screen refresh, and the light's
  position is registered as not passed down, so moving it re-styles only the glass part, not the tables inside a
  drawer. Phones, tablets and people who ask for less motion get a still light.
- No new requests, packages or server work. "Reduce transparency" still gives solid panels.

### Fixed
- **Pop-ups inside a page were never frosted** (date picker, month picker, tag reminder, messages): the opening "rise"
  animation kept its end state, which stops the browser from blurring what is behind anything inside it. The page
  wrapper (`.content > .load-gate`), messages, the tag reminder, the month picker and "Show more" sections now use
  fill `backwards`. Cards and tiles keep `both` on purpose: switching them would also switch on hover lifts that have
  never worked, a visible change not asked for. So a menu inside a card is still solid-looking rather than frosted.
- Not checked: Safari on a real iPhone or Mac (the -webkit- versions are written but untested), and frame rates on a
  real phone.
- **To undo:** in `globals.css` put back the earlier glass block (the "glass (only where the browser can blur)" rules
  and `--glass-edge`, plus the three `@property --shine-*` lines), remove `.content > .load-gate { ... }` and change the
  four `rise ... backwards` back to `both`; delete `components/glassShine.js` and
  `tests/glass-shine.test.mjs` and the two `startGlassShine` lines in `Shell.jsx`.

## 2026-12-08 (Phone: Hand checks as cards, bigger touch areas for small links)

### Changed
- **Shipping > Hand checks on a phone:** each order is now a card (order number and check type on top, what is wrong
  across the card below) instead of a table row squeezed to 88-257 px tall; rows are now 80-155 px. A long type such as
  "Amazon parcel not on the Shopify order" wraps beside the order number instead of covering it (`.check-list`, added
  to the table in `views/Shipping.jsx`). Computers keep the table.
- **Small links are easier to tap on a phone:** article and topic titles, keyword and store links, CRO page paths and
  sort headers, Shipping order numbers and age totals now have a touch area at least 32 px tall without anything on
  the page moving. The journey flags keep their look and get a clear touch layer around them. Shipping > Analytics
  legend keys get real 32 px rows (their touch areas would otherwise have overlapped). Checked on all 50 pages at
  390 px: no tap targets under 32 px left, no new sideways scrolling, and no two links whose touch areas overlap. The
  coloured bar segments on Shipping > Analytics stay thin on purpose: the legend keys below do the same thing.
- Not checked: a real phone, and links inside drawers and dialogs (they sit outside the page area, so they are not
  enlarged yet).
- **To undo:** remove the Hand checks and touch-area lines in the phone block of `globals.css` (from "Shipments and
  Hand checks" to `.segbar-key { min-height: 32px; }`, keeping the Shipments rules as `.ship-list` only) and the
  `check-list` class in `views/Shipping.jsx`.

## 2026-12-08 (Whole-app check: overlaps fixed, smoother motion)

Every page (50) was checked in the browser at 390, 820 and 1280 px for sideways scrolling, cut-off or overlapping
text and broken pictures (owner, 8 Dec 2026).

### Fixed
- **Shipping > Hand checks on a phone** slid sideways: the "All types" drop-down grew to its longest option. Drop-downs
  on a phone now stay inside their card.
- **Ads > Diagnosis on a phone:** "What moved ROAS" ran past the card's edge; its columns now fit a phone.
- **CRO > Conversion, "vs comparison" column:** two lines of figures were squashed on top of each other in a 14 px grey
  bar, because the cell and the discount share bar used the same style name. The cell has its own style now (`.cro-vs-lines`).
- **Ads > Campaigns, Kind column:** a long kind ran under the green Active pill; it now ends in "…" with the full text
  on hover.
- **CRO > Overview chart:** event labels close together (Thanksgiving, Black Friday) drew over each other; a label that
  would overlap now sits a row higher (`eventLabelRows` in `lib/cro.js`, 5 tests in `cro-overview.test.mjs`); on a
  narrow chart (a phone) they show the star only (the Table view and screen readers give the name).

### Changed
- **Smoother on tablets and computers:** the moving background draws at most 30 times a second instead of at the
  screen's full rate (60-120), and holds still while the page scrolls (`ambient.worker.js`, `AmbientBackground.jsx`,
  4 tests in `ambient.test.mjs`). It moves too slowly for the difference to show, and the glass top bar no longer has to
  re-blur on every frame.
- The Ads verdict dot's pulse and the CRO Overview's day window now move by scale and slide (done by the graphics
  chip) instead of repainting or re-laying out the page on every frame. The pulse ring is now the dot's own colour (was
  grey). `.ovbar-fill` in globals.css is unused (no page draws it): a cleanup for later.
- Not checked: frame rates on a real phone or tablet (the browser preview was not on screen, so no frame counts were
  taken). The pause seen on first opening CRO > Overview (61-132 ms) was the development server preparing the page;
  later openings had no pause.
- **To undo:** revert these lines in `globals.css` (phone drop-down and Diagnosis rules, `.cro-vs-lines`, `.ov-evlab.icon-only`, the verdict dot,
  `.ov-win`), `views/Cro.jsx`, `views/Ads.jsx`, `components/croOverview.jsx`, `lib/cro.js`, `ambient.worker.js` and
  `AmbientBackground.jsx`, and delete `tests/ambient.test.mjs` and the five new tests in `cro-overview.test.mjs`.

## 2026-12-08 (Glass layers and sizes for every screen)

### Changed
- **Floating layers are frosted glass** (owner, 8 Dec 2026: "liquid glass, as minimal as Apple"): the top bar, the
  sliding sidebar, side drawers, dialogs, menus, search results, date pickers and messages blur what is behind them.
  Cards, tiles, tables and charts stay solid so figures read cleanly. Glass is at least 72% opaque (84% where text
  sits) and falls back to solid colour when the browser has no blur or the person asks for less transparency; the
  sliding and pop-up motion stops when they ask for less motion. The selected Day / Week / Month button is a raised
  white pill (it fades in; it does not slide between buttons). The top bar gains a soft shadow once the page scrolls.
  Rules in the "Liquid glass and screen sizes" section at the end of `frontend/src/app/globals.css`.
- **Four screen sizes** (phone up to 640 px, tablet 641-1024, laptop 1025-1439, wide 1440 and up): page titles and
  headline figures keep their phone size up to 640 px and today's computer size from 1025 px, and grow smoothly on
  tablets in between (computers are unchanged; on a phone the tile figures of Home and the SEO & Blog Overview go from 40 to 32 px). Home's small
  tiles shrink their number when a tile is narrow; on a tablet, cards sit two to a row and an odd last card takes the
  full row.
- **Tablet sidebar is a strip of module tiles** (76 px, names on hover and to screen readers). Tapping the open
  module's tile, the account chip, or the menu button opens the full sidebar over the page, with a Close button
  (`useTabletWidth` in `components/Shell.jsx`). Computers (1025 px and wider) keep today's sidebar; phones keep the
  slide-in menu.
- Checked in the browser at 390, 820, 1024, 1280 and 1920 px: no sideways scrolling, desktop sidebar unchanged.
  Not checked on a real iPhone, iPad or Android device; older pages keep about 25 of their own size breakpoints.
- **To undo:** delete the "Liquid glass and screen sizes" section at the end of `globals.css`, put back the phone
  sizes it replaced (`.page-title` 22 px and `.kpi-value` 21 px below 640 px, `.hb-huge` 44 px below 700 px,
  `.ads-kpi-value` 28 px below 640 px), and remove `useTabletWidth`, `strip` and the account-chip click in `Shell.jsx`.

## 2026-12-08 (Flowmerce on a phone)

### Changed
- **Every page reads better on a phone** (owner, 8 Dec 2026: the CEO reads Flowmerce mostly on a phone). Phone-only
  rules (below 640 px wide) at the end of `frontend/src/app/globals.css`; the desktop layout is unchanged (checked at
  1280 px). Buttons, chips and Day / Week / Month are at least 36-40 px tall (before: 12 to 92 controls a page under
  32 px; after: 0 on Home, Shipments and Ads, 1-4 text links on CRO). Small labels are at least 12 px (Home: 66 below
  11.5 px before, 11 after). No Back link (the menu is the way back); a single page button such as Refresh now sits
  beside the title. Period and chip rows stay on one line and slide sideways. On the Ads Campaigns, CBO health and ads
  tables the name column stays in view while the rest slides (opt-in class `sticky-first`, so other tables keep their
  row tints). The top bar, page edges and messages leave room for the iPhone notch and home bar, upright and sideways. Form fields use 16 px text so the iPhone does not zoom in.
- **Home on a phone:** Orders, Average order, Conversion and Visits sit two to a row (`hb-small` on the small tiles in
  `components/home.jsx`), and the operations figures too; the page is about 15% shorter (3,188 px to 2,645 px).
- **Shipments on a phone:** the five drop-downs and Export CSV fold behind one **Filters** button that counts the
  filters set ("Filters (1)"; a changed sort is not counted, since it hides no order), and each order is a card (order and days since the last scan on top, status below)
  instead of a table row (`ship-list` in `components/shipping.jsx`, `ShipmentsTab` in `views/Shipping.jsx`). The first
  orders now show on the first screen. The filters work as before (same address parameters); new
  `activeFilterCount` in `lib/shipping.js` with 4 tests (`frontend/tests/shipping-filters.test.mjs`).
- **Ads Overview on a phone:** the headline figures come before Today's plan (`ads-strip` in `views/Ads.jsx`).
- **No moving background on a phone** (`components/AmbientBackground.jsx`): it only cost battery there.
- Not checked on a real iPhone or Android phone (browser at 390 px only); the notch spacing in particular needs a real
  iPhone. Some CRO chart labels are still under 12 px.

## 2026-12-08 (SEO & Blog: a stopped blog can be tried again)

### Added
- **CRO > Drop points: Google search for every page** (owner, 8 Dec 2026). The Seen step used Search Console figures
  for blog pages only, which is 6-10% of the times Google shows our stores (measured the same day; collections are
  39-45%). `cro/search_pages.py` now stores clicks and impressions for every page once a day in
  `flowmerce.cro_behaviour_daily` (`source='gsc'`, every page kept, 400 days, about 420 rows a day for both stores);
  the first read goes back 400 days so "last year" works at once. Asked through the new
  `google.gsc_search_analytics` (time limit and retries shared with GA4's call). The label then says "Google search"
  instead of "Google search, blog pages". Only pages on the store's own hosts count (`clarity.store_hosts`, shared
  with Clarity): the properties are whole domains. The GA4 page read and this read now share one daily-read wrapper
  (`behaviour.DailyRead`), and both remove old rows by the read's own time instead of the clock. Behind
  `CRO_GSC_PAGE_READ` (off); needs `new-database-sql/cro_search_pages.sql` (undo: `cro_search_pages_rollback.sql`).
  35 unit tests, 2 screen tests.
- **CRO > Drop points: where visitors drop, as a funnel** (owner, 8 Dec 2026; `docs/plans/cro-drop-points.md`). A new
  CRO tab shows step cards Seen → Visits → Viewed product → Added to cart → Reached checkout → Bought for the chosen
  dates and device, each against our usual 28 days before and the same days last year ("348 fewer carts than usual"),
  with the biggest drop marked. Below, the 15 landing pages losing the most orders against their own usual, each step
  tinted worse or better, with GA4 engaged, scrolled and time per visit; picking a page switches the cards to it, and
  "Next" pages through the rest on the server. Seen counts Meta ad impressions and Google search impressions for blog
  pages only (search for product pages comes later). Read only, one request when the tab opens
  (`GET /api/cro/drop-points`, `cro/drop_funnel.py`); a missing source shows as an Updates notice. Ad impressions are
  now passed on by `ads/service.ad_spend_with_links`, and `seo/services/analytics.search_pages` is new. 40 unit tests
  (`tests/unit/cro/test_drop_funnel.py`) and 8 screen tests (`frontend/tests/cro-drop-points.test.mjs`); checked in the
  browser on demo data and on live data for both stores.
- **CRO drop points, phase 2: GA4's page report** (owner, 8 Dec 2026; `docs/plans/cro-drop-points.md`). Once per
  store's local day the CRO round reads the last 3 GA4 days per page, per page x device and per page x channel:
  page views, sessions, engaged sessions, engagement time, users, 90% scrolls, add to carts, checkouts and
  purchases. Rows go to `flowmerce.cro_behaviour_daily` as `source='ga4'`, one per GA4 day in the GA4 property's own
  time zone; re-reading a day overwrites it. Pages under 5 sessions a day are skipped. GA4 is asked through the new
  `google.ga4_run_report` (60 s limit, 3 attempts for network failures and 5xx only). Behind `CRO_GA4_PAGE_READ`
  (off by default; switched on in the local app on 8 Dec at the owner's request, still off on Render). The first
  saved read stored 1,525 rows for Ridhi and 1,014 for Cotton Print Club (3 days x page, device, channel); a repeat
  read left the counts unchanged. 39 unit tests (`tests/unit/cro/test_behaviour_ga4.py`, including the CRO round filing both reads).

### Changed
- **The other CRO tabs on a phone** (owner, 8 Dec 2026; every tab checked at 390 px). Eight wide tables keep their
  first column pinned while the figures slide, with names capped at 160 px: Conversion (by device, by channel, by
  country and US state), Landing pages (Ads x landing pages, 1,518 px wide before, 601 px now), Products (Bought
  together, All products), Sales (Discount codes), Alarms (Rules). No text under 12 px on a phone: table headings,
  pills, Action plan labels, chart axes and the small figures on Conversion, Cart & checkout, Products and Sales.
  The heading size is a shared style, so other modules' table headings are 12 px on phones too. Desktop unchanged.
  `sticky-first` on those tables in `views/Cro.jsx`; rules in the `app/globals.css` phone block.
- **CRO Overview on a phone** (owner, 8 Dec 2026; checked at 390 px). The Store conversion gauge comes first, the
  holidays in Net sales by day show as stars only (their names overlapped; the Table view still lists them), and the
  note on Visits by day stays inside its card, so the page no longer slides sideways. Its small labels (day letters,
  heatmap hours, gauge ends, peak and vitals) are now 12 px, like the other CRO tabs. Desktop unchanged.
  `app/globals.css` (phone block) and `tipSide` in `components/croOverview.jsx`.
- **CRO > Drop points on a phone** (owner, 8 Dec 2026; checked at 390 px). The step cards sit two to a row, with Seen
  and Bought across the full width, instead of one per row (about 300 px less scrolling). In the page table the page
  name stays pinned on the left while the steps slide sideways, and a picked page keeps its tint. Phones and narrow
  screens only; desktop is unchanged. CSS in `app/globals.css` plus the shared `sticky-first` class on the table in
  `components/croDropPoints.jsx`.

### Removed
- **CRO Overview: "Do these first" and "What moved orders"** (owner, 8 Dec 2026). Both cards are gone from the
  Overview; the actions and their money stay on the Action plan tab. The Overview now asks one request fewer when it
  opens (the "Do these first" batch) and its combined read no longer asks `/cro/traffic-changes`, which other CRO tabs
  still use. Code: `TopActions` removed from `views/Cro.jsx`, `MoversCard` from `components/croOverview.jsx`, the
  `.ov-todo` styles from `app/globals.css`.

### Fixed
- **CRO Overview: the three cards line up** (owner, 8 Dec 2026). The Store conversion card sat about 40 px lower
  than Sales and Site health, because the row lined its cards up at the bottom. The row now stretches all three to
  the same height and the conversion card spreads its parts evenly. CSS only (`.ov-trio` in `app/globals.css`).
- **A paid blog draft is no longer thrown away over a long picture description** (owner, 8 Dec 2026). On 7 Dec the
  Ridhi blog for 11 Dec ("How to Host Christmas Dinner at Home") stopped: Claude wrote the article ($0.77), but one
  lifestyle picture's alt text ran past 250 characters, a limit Claude had never been told, so the whole draft was
  rejected. Claude is now told the limits (alt text 250, description 800; `SCENE_ALT_MAX`, `SCENE_DESCRIPTION_MAX` in
  `integrations/claude.py`), and a picture description or alt text that is still too long is shortened at a word and
  logged (`services/ai_results.py`). Every other check, including unsafe markup and the our-products-only picture
  rules, still rejects the draft.
- **No underline on the Overview's results tiles** when the mouse is over them (owner, 8 Dec 2026): the hover style
  for every link was overriding the tiles' own (`.bo-tile:hover` in `globals.css`).

### Added
- **Try again / Plan again** for a blog that did not happen (`auto_blog.plan_again`, `POST /api/blog/slots/{id}/plan-again`,
  `PlanAgainButton` in `components/calendar.jsx`), on the SEO & Blog Overview's day panel and the Content calendar:
  "Try again" for a stopped or missed blog, "Plan again" for a cancelled one (Overview only; the Content calendar does
  not show cancelled blogs). It keeps the blog's day and topic, starts at once if the day is within 5 days, and says
  roughly what it costs. Refused, with the reason, when the day is today or past, an article was already written (open
  it instead), or the topic is already on another day.

### Known limits
- "Move to another day" for a planned blog is not built; cancel it and use "Blog on a day".
- A missed blog cannot be tried again in practice: it is only marked missed once its day has come, and Try again needs a
  day still ahead. Use "Blog on a day" for a later day.
- The stopped blog's own message still reads as Claude's technical reason.

## 2026-12-08 (Ads: figures before 1 June)

### Added
- **Ads back-fill** (owner, 8 Dec 2026): `scripts/ads_backfill.py` (rules in `modules/ads/backfill.py`) copies,
  once, the ad days older than each account's first copy. The new database was first loaded from 1 Jun 2026 and the
  hourly sync only re-reads recent days, so Home showed $0 of ad spend for every earlier month although Meta and
  Google hold them. It reads from `--since` up to the day before the stored history starts, with the sync's own
  readers, saving functions and lock, and moves the account's first day back only when every span is saved. A dry
  run (the default) only reads and prints rows and spend. Dry run 8 Dec from 1 Dec 2025: Ridhi Meta 913 rows,
  Rs 25,82,241.73; Ridhi Google 1,515 rows, $904.84; CPC Meta 2,922 rows, $68,775.42 (both Meta totals equal what
  Meta's own reporting shows for those months). Written the same day on the owner's yes (same counts, exit 0); the
  accounts now start on 1 Dec 2025 and Home shows May 2026 ad spend as $10,756 for Ridhi. 17 unit tests.

### Changed
- **Home Ads and Channels tiles** say "No ad data before <day>" for days before the stored ad history, instead of
  $0 of spend, and "ad figures from <day>" when the chosen days start before it. The Ads answers
  (`/api/ads/overview`, `/api/ads/company`) now carry `data_from`: the later first day of the accounts shown.
  No new request. Code: `ads/service.py` (`data_from`), `frontend/src/lib/ads.js` (`adsCoverage`),
  `frontend/src/components/home.jsx`. Tests: `tests/unit/ads/test_sync_service.py`, `frontend/tests/ads-coverage.test.mjs`.

## 2026-12-07 (CRO: plan for "Where visitors drop", and phase 1: the daily Clarity read)

### Added
- **Daily Microsoft Clarity read** (owner approved phase 1 of `docs/plans/cro-drop-points.md`, 7 Dec 2026), off
  until `CRO_CLARITY_READ=true`. From the first CRO round after each store's midnight, it reads Clarity's last 24
  hours (pages, pages x device, pages x channel) into the new table `flowmerce.cro_behaviour_daily`, and logs every
  call in `flowmerce.cro_clarity_call`. A read counts as done only once its rows are saved, so a failed read is
  tried again next round. It makes at most 8 calls in any 24 hours (Clarity allows 10 a day), stops for 24 hours
  after a refused token or Clarity's limit, and removes rows after 400 days. It runs after both stores' orders and
  alarms, so a slow Clarity never delays them. Code: `cro/clarity.py`, `cro/behaviour.py`, hooked into
  `cro/scheduler.py`. SQL: `new-database-sql/cro_behaviour_daily.sql` (run by the owner the same day). Tokens:
  `RIDHI_CLARITY_TOKEN`, `CPC_CLARITY_TOKEN`. First real read the same day: Clarity answers `Url`, not `URL`
  (the first read saved nothing), so the page field is now read whatever its case. Only the store's own web
  address and its myshopify address are kept (Shopify theme previews are skipped and counted). Findings are in
  `docs/02-connectors-and-apis.md` §4.4. Then, on the owner's yes, Clarity is stored **one row per page**: ad tags
  had split one page into up to 249 web addresses (2,150 rows from one Ridhi read, now 149 pages). Counts are
  added up, click shares are worked out over all the page's sessions, and scroll depth and time are weighted by
  visits; a figure with no rule is left out and logged. 60 unit tests.
  The 3,009 rows saved per web address that morning were rebuilt as 627 page rows on the owner's yes (backup
  and dry run first; one-off script kept outside the project).
- `docs/plans/cro-drop-points.md`: plan (phase 1 built, see above) to find where shoppers leave each page, using Shopify, GA4
  and Microsoft Clarity as three witnesses (a page counts only when two agree), with Meta ads and Search Console as
  context, a fixed table of causes and a page-specific fix. Waits for the owner's yes, phase by phase.

## 2026-12-07 (SEO & Blog: revenue from blogs)

### Added
- **Revenue from blogs** (owner, 7 Dec 2026): Shopify orders whose customer visited a blog article before buying,
  with the money going to the first blog article they read (also under a market prefix such as /en-ca; not the
  blog's index or tag pages). Fully refunded orders do not count. "Last 30 days" uses each store's own dates. Shown on Home (a "Blog revenue · 30 days" tile in the
  small row), on SEO & Blog > Overview (first tile, with the top article) and as Orders and Revenue columns in
  Traffic by article. No page makes an extra request.
- `seo/services/blog_orders.py`, `list_orders_with_journey` in `seo/integrations/shopify.py` (read-only order query),
  table `blog_orders` (migration in `seo/db.py`; only blog orders, no customer details), demo figures, and
  `tests/unit/seo/test_blog_orders.py`.
- Switch `SEO_BLOG_ORDERS=true`, **off by default**: while off, nothing is read and the tiles show "—". When on, the
  6-hour Performance tracking refresh also reads orders (first time 60 days, then only orders changed since the last
  read). Switched on locally first; Render later, with the owner's yes.

### Changed
- **SEO & Blog > Overview redesigned** (owner, 7 Dec 2026: a dashboard the CRO and heads of department can read at a
  glance). Top: four results cards for the last 30 days against the 30 before: revenue from blogs (with its daily
  columns), the blog conversion rate (orders from blog readers divided by visits that began on a blog page, over the
  visitors card's days; on All only brands with both figures count), blog visitors (Google Analytics) and Google clicks (Search Console, which settles about 3 days late, so
  its 30 days end 3 days ago). On All each card shows both brands added, with each brand's share under it (owner's
  choice "Combined with split", this page only). Then the top 5 articles (money first, then clicks, then visitors)
  beside "Dates ahead" (the next 3 seasonal dates from the blog calendar); both stretch so their bottoms line up.
  The "Needs you" panel was removed (owner, 7 Dec 2026); blogs to authorize stay on Publishing and its sidebar count.
  The ring and six small tiles became one slim bar for the automatic blogs (next 4 weeks by state, average quality,
  projected clicks, Claude cost). Featured images open with "Show", so the page makes 2 requests on open instead of 3.
- `blog_orders.revenue()` reads each brand's orders once and also gives each brand's and each article's share, the
  30 days before and the money per day; `analytics.blog_results()` and `analytics.top_articles()` give the results
  band, reusing those orders so the top articles add up to the revenue card; `blog_orders.orders_in_windows()` counts
  blog orders in the visitors card's days and the days before, in one read, for the conversion rate; `analytics.article_rows()` is
  `article_performance()` with the orders passed in; Home's `Columns` takes a `format`.
- Home: the small row holds five tiles; on a tablet the last one spans the row so there is no gap.

Known limits: Shopify shows only the last 60 days of orders, and about 8% of orders have no first landing page, so
the figure is a minimum. Not yet copied to the ERP database. For the first days after blog orders are first read, the conversion
rate's "30 days before" misses a couple of days of orders (that window starts 62 days back, the first read 60), so it
reads a little low until the stored history covers it.
Undo: remove `SEO_BLOG_ORDERS` (nothing is read; the tiles show "—"). To remove the code, delete the new files and
revert the edits listed above; the empty `blog_orders` table can stay.

## 2026-12-07 (Shipping: In production page, phase 1)

### Added
- Shipping > **In production** (owner, 7 Dec 2026): orders placed but not dispatched yet, in four groups by calendar
  days waiting in India time (0-4, 5-8, 9-12, 13+). Orders sent to Amazon (MCF) that Amazon has not shipped show the
  stage "With Amazon", read from Amazon's own MCF data as on the Shipping board (shipped or cancelled by Amazon wins
  over the team's note). Partly fulfilled orders are tagged "Partially shipped" and stay in the shipping lists for the
  parcel already sent (the owner's chosen exception to one place per order); a split order whose other part is at
  Amazon shows "With Amazon", and one whose Amazon part shipped is not listed. Left out: cancelled, refunded and
  partly refunded orders, and orders the board counts as sent from Amazon instead (out-of-stock note, Amazon MCF
  location). Clicking an order shows its journey: placed, sent to Amazon, each parcel dispatched, its latest
  scan and delivery, then what it is waiting for.
- `shipping/production.py` (the rules), `GET /api/shipping/production` (one request; reads the board already loaded
  for the other Shipping pages, no extra database read), `components/shippingProduction.jsx`, the sidebar item, demo
  answers, and tests `tests/unit/shipping/test_production.py` and `frontend/tests/shipping-production.test.mjs`.
- Switch `SHIPPING_PRODUCTION_PAGE=on`, **off by default**: while off, the page says it is switched off and reads
  nothing. Switch it on locally first, then on Render.
- Known limits: the database lists orders with nothing sent for 60 days after they were placed (partly shipped orders
  are listed at any age). Production stages (cutting, QC, press...) are phase 2 and need a new database view.
- Checked on real orders (local, 7 Dec): three rules were fixed before release. An Amazon parcel with a tracking
  number but no ship date counts as shipped; a fully fulfilled order is never listed whatever its MCF note says;
  a sent parcel carrying Amazon's own tracking is Amazon's parcel, not a request still at Amazon. The "With
  Amazon" hint shows the word of the request still waiting.
- **Run 7 Dec on the ERP database** `new-database-sql/shipping_production_stage.sql` (undo: `_rollback.sql`), phase 2: a read-only view
  `flowmerce.order_production_stage`, one row per waiting Shopify order with its slowest line's production step
  (planned, fabric ready, cutting, stitching, QC, press, ready) and the board's "Need from printer" / "OOS" flags.
  It runs with its owner's rights like `erp_order_link`, readable by Flowmerce's server account only.
- In production shows each order's **production step** (the ERP step of its slowest item, with when it got there),
  "Waiting for printer" and "Out of stock" pills, and the step in the order's journey. Orders the ERP has no items
  for say "Not in the ERP". The view (about 1,900 rows on 7 Dec, two pages of 1,000, each worked out by the
  database) took the page from 0.16-0.54 s to up to 0.97 s, so the steps of both brands are kept in memory for
  5 minutes (owner's OK, 7 Dec; under 1 MB; `STEPS_KEEP_SECONDS` in `shipping/api.py`). A failed read is not kept,
  and "Refresh now" reads them again. An order with
  two ERP rows shows the slower one with all items and flags. If the view cannot be read, the page shows the
  orders without steps ("Step not read"), says so, and logs why. Live check (7 Dec): of 1,016 waiting orders, 737 have a step
  (272 nothing recorded yet, 147 planned, 122 fabric ready, 13 cutting, 46 stitching, 46 QC, 55 press, 36 ready),
  194 waiting for printer, 150 out of stock; 279 are not in the ERP (most placed in the last 4 days or with Amazon).
- The **In production** sidebar item is hidden while `SHIPPING_PRODUCTION_PAGE` is off (owner, 7 Dec 2026), so no one
  opens a page that only says it is switched off. `/api/auth/me` (the answer every page already asks for on opening, no
  extra request) now lists `pagesOff`; the sidebar item carries `switch: 'shippingProduction'` and `navItemShown` in
  `lib/routes.mjs` leaves it out. Typing the address still opens the page, which says it is switched off. The demo
  shows every page. Tests: `tests/integration/seo/test_http.py` (off, empty, on) and `frontend/tests/routes.test.mjs`.
- Undo: remove `SHIPPING_PRODUCTION_PAGE` (the page reads nothing and leaves the sidebar). To remove the code, delete the new files and
  revert the edits to `shipping/api.py`, `shipping/config.py`, `seo/api.py` (`pages_off`), `views/Shipping.jsx`,
  `components/Shell.jsx`, `demo/modules/core.js`, `lib/routes.mjs`,
  `lib/shipping.js`, `demo/modules/shipping.js`, `tests/routes.test.mjs` and `tests/integration/seo/test_http.py`.

## 2026-12-07 (Ads: the credential check works again)

### Fixed
- `scripts/ads_check_access.py` crashed before checking anything: it was written on 25 Nov for the first Ads module
  and still imported `ads/google.py` and `metric_row`, which went when the Ads teammate's module replaced it. It now
  uses today's Ads settings and clients. Per brand and platform it names the `.env` values that are empty (and a
  Google customer ID without ten digits), shows the ad account's name, currency and time zone, when a Meta token
  stops working, and the spend and impressions of the last complete days in the store's time zone. Still read-only.
  The list of every account a token can see and Meta's usage meter were dropped: today's clients have no such calls.
  Run on 7 Dec against the real accounts: Ridhi Meta and Google and CPC Meta answered; CPC Google is not set up.
- Tests: `tests/unit/ads/test_check_access_script.py` (no network).
- Undo: restore the script with `git checkout <commit before this> -- scripts/ads_check_access.py` and delete the test.

## 2026-12-07 (Working rules: CLAUDE.md and new project rules)

### Added
- `CLAUDE.md` at the top of the repository, so Claude reads `PROJECT_RULES.md` and the project's commands and traps at
  the start of every session (before, the rules were only read when someone opened them).

### Changed
- `PROJECT_RULES.md`, adopted from the owner's general working rules: an error strategy stated per feature; time in
  UTC with business dates in the store's time zone; time limits and retries for outside calls that never use up a
  daily limit; risky changes behind a switch that is off by default; saves and syncs safe to repeat, with a dry run
  before bulk changes; tests that fail on broken code and cover date and time edges; find the cause before fixing;
  the completion report now says how to undo the change.
- Undo: delete `CLAUDE.md` and revert this `PROJECT_RULES.md` change with git.

## 2026-12-07 (CRO: the top strip follows the date picker, week on week and month on month)

### Changed
- The CRO Overview's "Last 14 days" strip now follows the date picker. Pick weeks (Last N weeks, Week to date) and it
  shows the last 12 weeks; pick months, quarters or a year (Last N months, Month to date, a quarter, Year to date) and
  it shows the last 12 months. Each tile has its orders, the change against the week or month before (green up, red
  down) and a line coloured by how well it converted against the other tiles. The unfinished current week or month is
  compared with the same days of the one before. Clicking a tile picks that week or month and keeps the strip in weeks
  or months (?g=week|month). A week or month whose figures start part-way is left out. Other picks keep the 14 days.
- A Day / Week / Month switch sits beside the strip's title, so the strip can be changed without opening the date
  picker. It changes only the strip, not the chosen dates, and holds until the date picker is used again.
- The same Day / Week / Month switch on the Ads Overview's strip (store sales, ad spend and MER a week or month, the
  change in store sales against the one before, the bar coloured by MER against the spend call's lines; it follows the
  date picker as on CRO) and on Home, where a new strip above the tiles shows total sales and orders by day, week or
  month for the brand chosen in the top bar (both added on All), coloured by conversion. Clicking a Home tile shows
  that day, week or month in every tile below, against the same number of days before (GET /api/cro/home-period
  takes period=custom&from=&to=); a period button, or the same tile again, goes back.
- CRO Overview: picking two or more days (a week or month tile, or dates from the picker) now shows exactly those days
  in Net sales by day (against the same number of days before), Visits by day and Average order. The first two get a
  button for the chosen length (e.g. 7D, 30D), selected, beside 7D / 14D / 28D. They now read the whole chosen month;
  before, they read 28 days, so a month was cut short and a week showed four weeks. Best hours to sell keeps its 28
  days (fewer would leave most hours empty).
- Ads Overview (one brand and the company view): the two daily charts under the strip now draw exactly the chosen
  days, named in their titles, so picking a day, week or month tile changes them too. Before, they always drew at least
  14 days, so a picked week showed the week before as well and looked unchanged. One chosen day keeps the 14 days
  ending on it (one point cannot make a line).
- Home's Month strip on All was slow: 24 s the first time on the local app (each store about 3 s alone). The strip
  read the CRO page's full conversion report for a year, which also asks Shopify for a year's split by device that the
  strip never shows; six year-long analytics queries at once got Cotton Print Club throttled, and each refusal waits
  2, 4, 6 then 8 s. The strip now reads only each store's daily visits (`cro/company.py` `_daily_visits`): 6.0 s the
  first time, 0.008 s after. If Shopify's visits cannot be read, the strip keeps its sales and shows visits as not
  reported (logged). The demo now holds about 13 months of sample days (was 70), so its Month strip shows 12 months
  and its Week strip 12 weeks; before, it showed 3 months and 10 weeks.
- Day / Week / Month switch on Home, CRO and Ads: while the new strip loaded (seconds for a year on the real app), the
  page kept the answer for the unit before and drew it under the new one, so Week showed 2 weeks and Month showed only
  Oct, Nov and Dec, and a tile clicked then picked from those. The strip now shows its loading block until the answer
  for the chosen unit arrives (`lib/cro.js` `stripReady`). Only the demo hid this: it answers at once.
- Ads Overview (one brand and the company view): the Day / Week / Month strip now leads the page, under the date
  picker, as on Home and CRO. It used to sit near the bottom, in the card with the two daily charts; those charts stay
  where they were and still follow a picked tile.
- The Ads demo also holds about 13 months of sample days (was 90), so the Ads Overview's Month strip shows 12 months
  for one brand and for the company view. Only the demo changes.
- Home: picking a week or month tile now draws exactly those days in the Sales chart (against the same number of
  days before), the Orders and Visits columns, the Average order line and the ad spend line in the Ads tile. Before,
  the Sales chart always drew at least 14 days and the small tiles their last 6-14 days, so a picked month was cut
  short and a week showed the week before too. One picked day, or a period button, keeps today's charts.
  (`cro/company.py` `chart_start`; `lib/cro.js` `tileDays`. A picked week early on shows only its finished days.)
- The Ads company view (top bar on All) gets the same strip with Day / Week / Month: both brands' store sales, ad spend
  and MER added up. The brands have different spend-call lines, so the bar there compares each tile's MER with the
  other tiles shown (above usual, usual, below usual).

### Added
- GET /api/ads/days (daily spend, store sales and MER for up to 366 days), GET /api/ads/company-days (the same for both
  brands added up) and GET /api/cro/home-strip (Home's days for
  the last 14 days, 13 weeks or 12 months ending today). Both are read in the page's one batch request.

## 2026-12-05 (SEO & Blog: a refused picture key says what is wrong)

### Fixed
- When Google Gemini refuses GEMINI_API_KEY, the picture window now says which problem it is: not a valid key,
  restricted to other IP addresses, websites or apps, limited to other Google APIs, the Gemini API switched off in the
  key's project, or the project suspended. It names the key by its last 4 characters so it can be compared with the
  working one. Before, every case said only "Gemini rejected the API key", and a wrong key showed as a refused request.

## 2026-12-05 (SEO & Blog: AI pictures stop inventing a plain green tablecloth)

### Fixed
- AI pictures kept showing a plain green tablecloth the store does not sell. Picture plans written before the 2 Dec
  own-products rule asked for "a plain green cloth, no printed patterns", and no tablecloth photo was sent with them.
  That wording is now taken out before a picture is made, and every textile a picture names (tablecloth, runner,
  napkins, placemats, stockings, cushions, quilts) gets the closest real catalogue product as a reference photo (a
  third napkin makes room for a missing tablecloth). A textile with no product is left out ("bare wooden table").
- Picture studio "Change": the original description is no longer sent again, so "remove the tablecloth" or "use our
  tablecloth" is followed; asking for a textile attaches the matching product photo.
- Every picture looked like the same room: AI pictures now take only Light, Colour palette, Mood and Avoid from the
  brand's visual style; walls, table, props and camera come from each scene.
- A copy-paste banner prompt without product photos now asks for no fabric at all instead of "plain, solid fabric".

## 2026-12-05 (SEO & Blog: Flowmerce learns from the team's choices)

### Added
- **Learning** (SEO & Blog, Advanced): once a week per brand Flowmerce reads what the team did since the last look:
  topics chosen, rejected and passed over, how AI drafts were changed before approval, change and revision requests,
  pictures remade, discarded or kept, and which articles get search clicks. One Claude call (about $0.40 a brand, from
  the shared weekly budget; nothing is spent when there are fewer than 3 new choices) proposes short lessons with their
  evidence, e.g. "Prefer topics about sizes and fit".
- A lesson is used only after a person approves it (the wording can be edited first). Approved lessons go into the
  topic and writing prompts and the picture prompts of that brand; the fact and own-products rules always win over a
  lesson. Lessons can be rejected, retired, restored, or written by hand; a new lesson can replace an older one.
- "Look now" runs the look at once instead of waiting for the week.

## 2026-12-05 (Shipping: Hand checks match Amazon's real MCF timings)

Checked against Amazon's own data (9,965 MCF parcels since 1 Jun: 9 in 10 ship within 2 business days of the request
and arrive 1-2 business days after shipping).

### Fixed
- An **Amazon (MCF) request not shipped** for an order Shopify already shows sent another way (part from India, or a
  request nobody cancelled) was never shown; it is now an "Amazon has not shipped it" hand check after 3 days, naming
  the other parcel and saying to cancel Amazon's part if it is not needed (# RBP9829, #9190, # RBP10092, #9127, #9048,
  #8955).
- A stuck Amazon request no longer closes because another parcel of the order was delivered (#9143, #9049, #9167).
- A second Amazon box still moving is no longer closed by the first box's delivery, including when one Shopify
  fulfilment lists both numbers: the order shows as partly delivered (#9268, # RBP9734).
- Amazon's **DELIVERY_ATTEMPTED** status was ignored; it is now an "Amazon reports a problem" hand check worded as a
  failed delivery attempt (# RBP8489).
- A parcel waiting at the post office or a pickup point ("available for pickup", "ready for pickup") is its own hand
  check, **Waiting for customer pickup** (button "Tell customer"), not an Amazon delay; it counts under "held" in the
  health check (owner, 5 Dec 2026: # RBP9854).

### Changed
- Amazon's **"delayed"** flag is a hand check only once the parcel's expected date has passed (Amazon flags parcels
  delayed the day after shipping). Live: 8 orders shipped 2-4 Dec, due 4-5 Dec, left Hand checks for now.
- Live Hand checks: 45 to 50 orders.

### Tests
- `tests/unit/shipping/test_board.py`: 5 new tests. 207 shipping tests pass; ruff and mypy clean (also fixed an import
  order in fedex.py and a return type in shopify_source.py).

## 2026-12-05 (SEO & Blog: discard a made picture)

### Added
- Pictures window: "Discard" for a lifestyle picture that was made (or failed, or is waiting) but is not in the text.
  It leaves the article's list, so neither "Add made pictures" nor a Claude revision puts it in later; the file stays in
  Shopify Files and Dropbox; audited. Not for a picture in the text (use Remove) or one being made.
  `POST /api/articles/{id}/scenes/{sceneId}/discard`.

## 2026-12-05 (Shipping: partly refunded orders leave every list)

### Changed
- An order Shopify shows as **partly refunded** now counts as refunded, like a full refund: out of every list and the
  active figures, listed under Resolved as "Refunded (partly)" (owner, 5 Dec 2026: # RBP9718, $10.16 of $52.99, was a
  hand check). Live: 4 orders, active 710 to 706; # RBP6372 left Today's triage. Resolved orders (team or carrier
  outcome) were already out of every list.

### Tests
- `tests/unit/shipping/test_board.py`: a partly refunded order is in no list and shows under Resolved. 202 shipping
  tests pass.

## 2026-12-05 (Shipping: no "Note says not ready"; routine customs clearance is not a hold)

### Removed
- The **Note says not ready** hand check (and its health-check line and "Update note" button). The order note ("in
  stitching", "ready to ship") is a reminder the team writes for itself, not shipping data: a parcel in transit follows
  its tracking only (owner, 5 Dec 2026). Live: 18 orders out of Today's triage.

### Fixed
- FedEx's "Package available for clearance" (every international parcel reaching US customs) counted as **Customs
  paperwork needed**: 6 Ridhi parcels on 5 Dec. It is a routine step and no longer a hold; "MID required" and the like
  still are. Live: customs 7 to 1 (#8702, MID). Today's triage now 47.

### Tests
- `tests/unit/shipping/test_board.py`: a note saying "in stitching" is no hand check; "available for clearance" is no
  customs hold. 201 shipping tests pass.

## 2026-12-05 (Shipping: a Lost filter on Shipments)

### Added
- **Lost** filter next to Resolved on the Shipments tab (`cat=lost`): only orders resolved as Lost, by a team mark or
  outcome or by the carrier's own word ("dispose of the shipment", destroyed). Live: 5 orders. No extra request.

### Tests
- `tests/unit/shipping/test_board.py`: the Lost filter lists only the lost parcels. 201 shipping tests pass.

## 2026-12-05 (Shipping: Amazon hand checks wait 2 days, split MCF orders, one brand per order panel)

### Changed
- **Shipped by Amazon, unfulfilled in Shopify** is a hand check only once Amazon shipped it 2+ days ago
  (`AMAZON_FULFIL_DAYS`): marking it fulfilled in Shopify takes the team a day or two (owner, 5 Dec). Before that the
  parcel is on its normal clock. Live: 41 orders to 1.
- **Amazon parcel not on the Shopify order** is no longer a hand check: these are split orders (part from India with
  FedEx International Priority, part from Amazon's US stock), both parcels real and tracked (checked 5 Dec: # RBP10045,
  # RBP8453 and 6 more, FedEx parcels received 3-4 Dec and moving). The Amazon parcel is listed as one more parcel of
  the order. Live: 27 orders to 0. Today's triage 129 to 63.

### Fixed
- The order panel opened every order with that number in both brands: Ridhi #5798 (DHL, label only) and CPC #5798
  (FedEx, delivered 31 Aug) showed as one order. It now opens with the row's brand and says it in the title
  ("Order #5798 · Ridhi").

### Tests
- `tests/unit/shipping/test_board.py`: 2-day wait (0.3, 1.5 and 2.1 days); a split MCF order is not a hand check.
  201 shipping tests pass.

## 2026-12-05 (Shipping: Flowmerce asks FedEx again on the new database)

### Fixed
- Since the move to the new database (1 Dec) the hourly FedEx check was off there ("the database team fills carrier
  tracking"), but nothing filled `flowmerce.fedex_tracking` (0 rows), so FedEx parcels Shopify never heard about showed
  as Invalid tracking even when FedEx had delivered them (CPC #8268 delivered 24 Nov, Ridhi # RBP9559 delivered 1 Dec).
  The FedEx check now follows the DHL switch: with `fedex` in `NEW_DB_FLOWMERCE_FILLS` Flowmerce asks FedEx and saves
  into `flowmerce.fedex_tracking` itself (owner, 5 Dec 2026). Same table shape and rights as `dhl_tracking`: no
  database change.
- First check, 5 Dec 05:22 UTC from the local app: 482 open FedEx parcels asked, 482 saved (478 received by FedEx,
  4 label only, 0 unknown). Invalid tracking went from 4 orders to 0.

### Needs
- `fedex` added to `NEW_DB_FLOWMERCE_FILLS` locally (`ads,dhl,fedex`). On Render it is still `ads,dhl`: add `fedex`
  there together with the Shipping commit, or the hourly check does not run there (the hosted board already reads the
  saved answers).

### Tests
- `tests/unit/shipping/test_fedex.py`: off on the new database without `fedex` in the list; checks and saves with it.

## 2026-12-05 (Shipping: "Checked – number is correct" takes an order off Invalid tracking)

### Added
- Team mark **Checked – number is correct** in the order panel: for a number the carrier has not scanned yet but the team
  has confirmed is right. The order leaves Invalid tracking (and today's triage) for 5 days from the mark
  (`CHECKED_HOLD_DAYS`) and sits in its clock band meanwhile; if the carrier has still said nothing by then it is listed
  again. The panel shows the date it comes back. Saved on the parcel in the shared database (the `checked` value it
  already allowed): no database change, nothing sent to Shopify or the carrier.

### Fixed
- "Not checked" in the order panel never cleared a team mark: the app refused it ("Choose a mark or write a note") and
  the database's `set_team_mark` kept the old mark whenever the new one was empty. The app now sends the clear (no mark
  and no note = cleared; a note alone still keeps the mark). The database half is
  `new-database-sql/team_mark_clear.sql` (undo: `team_mark_clear_rollback.sql`), run on the live ERP database on
  5 Dec 2026 (checked after: fixed, security definer, empty search path and EXECUTE rights unchanged).

### Tests
- `tests/unit/shipping/test_board.py`: checked within the hold, checked longer ago, not checked.
- `tests/unit/shipping/test_shipping.py`: no mark and no note is sent as a clear. 199 shipping tests pass.

## 2026-12-04 (Creative: an ad's details on Video hooks)

### Changed
- Video hooks: the name of an ad opens its details below it instead of going straight to Facebook: its campaign (status,
  goal, budget, result of all its ads in the chosen dates), ad set, the ad's own result, headline and text, with the
  buttons "Open the ad" and "Open the page it links to".

### Added
- `GET /api/creative/ad-details`, asked only when an ad is opened (the page itself still sends one request). Read from
  what the Ads module already keeps: no Meta call, no Claude call, no database change.

### Tests
- `tests/unit/creative/test_about_ad.py` (new).

## 2026-12-04 (Creative: what each Video hooks column means)

### Added
- Video hooks: a small "i" at each column of the list, and at "Usual for this store", says in plain words what the figure
  means, with the store's own usual share as the example. No extra request.

## 2026-12-04 (Creative: open the ad from Video hooks)

### Added
- Video hooks: the name of every video, and the ad to learn from, opens the ad itself (its Facebook post) in a new tab;
  "Copy for editors" carries the same links. They are made from the post number the Ads sync already keeps (`post_id`):
  no extra request, no Meta call, no database change.

## 2026-12-04 (Creative: video hooks)

### Added
- Creative Strategist, "Video hooks": for each video ad, how many of the people at the start of each part (0-25, 25-50,
  50-75, 75-95%) were still watching at its end, and whether that is strong or weak for the store. "Make these next"
  names at most five videos for the editors: a running video that sells and has a weak part (which part to make new,
  which ad to learn from, what to keep), or a winner to make more of. They can be copied or saved to Concepts. Ads that
  sell on Amazon or Etsy are never suggested. What the scenes show is left to the editors.
- Worked out from the Meta figures already kept: no Claude call, no Meta call, no database change. The weekly agent and
  the AI pack read the suggestions as facts in the calls they already make.
- `GET /api/creative/video-hooks`; the page sends one request.
- "This week" shows what each part of Flowmerce used of the week's Claude budget.

### Changed
- The weekly agent may spend $1.50 a week for both brands (was $2.50), tagging $0.10 of it per brand (was $0.15), and
  its plan is shorter. Blogs still come first in the shared budget.

### Tests
- `tests/unit/creative/test_watch.py` (new).

## 2026-12-04 (Creative: result tracking)

### Added
- Creative Strategist, Concepts: every saved idea shows how far it is: Idea, Brief, Ad live, Result. "Link ad" says which
  Meta ads were made from it (the likeliest first, search by CR number; one ad belongs to one idea). The result is the
  linked ads' own spend, sales and ROAS since they were made, judged together by the store's winner / loser rule; below
  its minimum spend the idea stays "Ad live". A weak result of an ad that sells on Amazon or Etsy asks to check the
  sales there. Ideas can be filtered by step, dropped and brought back; nothing is deleted and Meta is only read.
- The weekly agent reads where each saved idea stands and how those that became ads did (at most 10 facts in its one
  call; no extra Claude call).
- `GET /api/creative/concepts/{id}/ads`, `PATCH /api/creative/concepts/{id}/tracking`; `GET /api/creative/concepts` also
  answers with `stage`, `ads` and `result`. Links are kept in `app_settings` (`creative_tracking:<brand>`); no database
  change. The page still sends one request; the ads to choose from are read only when "Link ad" opens.

### Tests
- `tests/unit/creative/test_tracking.py` (new).

## 2026-12-03 (Creative: weekly agent, after its first plan)

### Fixed
- The weekly agent no longer judges a print, colour, hook, style, format or category from fewer than 3 ads.
- An ad that sells on Amazon or Etsy (by its link, or by its words when the link is not known) is never suggested to be
  stopped: Meta misses sales made there. Its fact says so, and the agent asks to check the sales there first.

## 2026-12-03 (Creative: weekly agent)

### Added
- Creative Strategist, "This week": every Monday from 8:00 (India) the agent reads the products from Shopify, tags new
  ads and products, and writes a plan of at most five pieces of work per brand: a new ad, a new version of an ad, an ad
  to stop, or a small job. Each is approved or skipped (with a reason it reads next week). Approving an ad idea saves it
  in Concepts and Claude writes its designer brief; other work stays until marked done. It never changes an ad, a budget
  or the shop. Off until switched on (both brands); "Run now" writes one brand's plan at once.
- Every figure shown is Flowmerce's own: Claude gets numbered facts and answers with their numbers; work that rests on
  no known fact, or asks to stop an ad that is not losing, is dropped. No plan is written (and nothing is spent) when
  the Meta figures are more than 3 days old or no ad has enough data.
- Blogs come first in the shared Claude budget: the agent may spend $2.50 a week for both brands, tagging $0.15 of it
  per brand, and only while $2 for every blog still to write this week plus $2 stays free (`creative/agent_budget.py`).
  Buttons people press keep the shared limit only.
- The plan waiting for a decision, or approved and not finished, is in the Tasks list.
- `GET/PATCH /api/creative/agent`, `POST /api/creative/agent/run`, `/decide`, `/brief`. Kept in `app_settings`; no
  database change. `/api/creative/to-tag` also answers with the plan's counts, so the frame makes no extra request.

### Changed
- `tagging.tag_ads`, `tagging.tag_products` and `generate.designer_brief` take the `kind` a call is recorded as.

### Tests
- `tests/unit/creative/test_agent.py` (new).

## 2026-12-03 (Creative: tagging reminder)

### Added
- A daily reminder of the tagging left to do: a card in the corner of whichever page is open, once a day in each
  browser, for both brands. It lists new ads without tags (last 7 days), products without tags, and "Sync products from
  Shopify" when that was last done more than 7 days ago. "Later" hides it until tomorrow; nothing to do, no card.
- The same work is in the Tasks list until it is done; opening an entry also picks its brand.
- `GET /api/creative/to-tag` (`service.to_tag`): counts only, both brands, kept 5 minutes; `?fresh=1` after tagging.

### Changed
- The menu's number next to Ad tags comes from it and also shows with "All" picked. The frame still makes one request
  for this (it replaces the one to `/api/creative/new-ads`). No background job, no Claude cost, no database change.

### Tests
- `tests/unit/creative/test_to_tag.py` (new).

## 2026-12-03 (Creative: new ads)

### Added
- Ad tags: a "New ads" box lists the ads made in Meta in the last 7 days by name, under the day they were made (today,
  yesterday, then older days), also before they have delivered. A click opens an ad's tags; "Tag N new with Claude"
  tags the new ones. It says when Meta was last read, and warns when that failed or is more than 6 hours old.
- Ad tags: All / New / Not tagged / To review buttons with their counts (replacing the "To review" tick box), and a
  "New" mark with the date in the table. Old links with `review=1` still work.
- The menu shows the number of new ads without tags next to Ad tags (one brand picked in the top bar).
- `GET /api/creative/new-ads` (`service.new_ads`): reads only the last 7 days of ads, kept until the next Ads sync, and
  only their tags. The Ad tags page still opens with one request of its own; the frame makes one more, small request on
  its own, so nothing waits for it. No background job, no Claude cost, no database change.

### Tests
- `tests/unit/creative/test_new_ads.py` (new).

## 2026-12-02 (Team sign-in branch brought up to date with main)

Owner request 2026-12-02: resolve the team-logins branch against main, on the branch only (not live). Verified: Python
suite (1,364 passed; the 2 Creative brand-voice tests need the git-ignored brand guides, which this copy lacks), the
sign-in tests (61, 3 new), frontend tests (156), `next build`. Not checked: signing in against the real project, the
Docker image, Render.

- **Changed** Sections: Ads is now a section like Shipping and CRO (menu and API). Creative opens with the Ads section,
  because Supabase has no Creative section. Home's combined read leaves out the Shipping summary for a person without
  the Shipping section.
- **Changed** The sidebar keeps main's Home items and "Modules" group, showing only the modules a person was given.
- **Changed** The sign-in lockout stays in the API (ADR 0011); the address it uses comes from `lib/clientIp.mjs`, so
  `CLIENT_IP_HEADER` (DigitalOcean) still applies.

## 2026-12-02 (SEO & Blog: undo)

### Added
- Article editor: Undo and Redo buttons (Ctrl+Z / Ctrl+Y outside the text boxes) step through every change since the
  article was opened, picture changes included, and still work after a save. "Undo changes" opens a window with those
  steps and every saved version; any of them can be put back whole or one part at a time (a field, or one section of
  the text under its heading). Putting back only changes the editor: Save keeps it. Replaces the History tab.
- "Back to topics" (Blog pipeline drafts and the article editor): a draft started from a topic by mistake ("Write
  myself" or "Draft with Claude") is removed and its topic is approved again. Only before it is approved, scheduled or
  sent to Shopify; recorded in the audit log. `POST /api/articles/{id}/back-to-topic`.

## 2026-12-02 (Creative: re-tag ads Claude tagged blind)

### Added
- Ad tags: "Re-tag 20" makes Claude's unconfirmed tags again for the ads shown, highest spend first, when they date
  from before it was given the ad's picture and text (`tagging.SEES_ADS_SINCE`). Tags a person set or confirmed are
  never touched; ads with neither picture nor text are skipped; the shared Claude limit applies.
  `POST /api/creative/tags/run` takes `{"retag": true, "adIds": [...]}`; its answer then has `oldLeft`.
  No new request when the page opens, no database change.

## 2026-12-02 (Creative: ad pictures and text on the new database)

On the new database the Ad tags page showed no pictures and most tags were "Other": the page never read the
picture, and Claude was given neither the ad's text nor a picture big enough to see a print in.

### Fixed
- Insights and Ad tags read each ad's picture, primary text, headline and link from `ads_creative`
  (`creative/service.py` `new_db_ads`, also used by `tagging.py`). The text is there once `main_catch_up.sql` has run
  and the Ads sync has run after it.
- Tagging downloads Meta's ad picture and sends the picture itself, not its link. Only `*.fbcdn.net` is fetched; a
  picture that cannot be used is left out and the ad is tagged from its text.

### Changed
- The Meta sync asks for 600 x 600 ad pictures (Meta's default is 64 x 64) and reads the small ones if Meta refuses.
  Not yet tried against the live Meta API.

### Tests
- `tests/unit/creative/test_tag_pictures.py` (new); `test_new_database.py`, `test_new_database_tags.py` and
  `ads/test_meta.py` extended.

## 2026-12-02 (AI pictures: only our products; Claude budget by week)

### Changed
- AI pictures follow an owner hard rule (`PROJECT_RULES.md` section 4): only real Ridhi and CPC catalogue products,
  sent as their store photos and copied exactly; no other fabric, plain or patterned; no tassels, fringe or trims the
  photo does not show; no matching product means no picture and nothing spent. A fixed realism instruction goes with
  every picture. Claude's lifestyle scenes now list 1-3 exact product titles (`article_scenes.products_json`, added as
  a column if missing), and featured banners always name 1-2 products.
- Picture studio: a "Products in the picture" chooser (Flowmerce's suggestion first; remove or search to add, up to 3);
  `GET /api/articles/:id/studio?slot=` returns the suggestion, `POST .../studio/make` takes `products`.
- Claude budget: $100 a month split by week, no daily limit (was $90 a month split by day). The old fields
  (`todayUsd`, `dailyLimitUsd`, `remainingTodayUsd`, `resetsAt`, error code `daily_limit`) now carry the week, so
  existing screens keep working; new fields `period`, `weekStart`, `weekUsd`, `weekLimitUsd`. Screens say "this week".

### Fixed
- Pictures and "Make failed again" did nothing on a computer with `SCHEDULER=false`: a person's request now starts the
  picture worker (`image_prompts.person_asked`).
- Pictures window: curly quotes and dashes showed as garbled characters.

## 2026-12-02 (Project rules: light pages)

### Changed
- `PROJECT_RULES.md` section 4: owner rule "Light pages" (few requests, read data once, least code, no new load on
  the hosted server without a check, proof in the completion report). Documentation only.

## 2026-12-01 (New database: Flowmerce copies Meta and Google Ads again)

Flowmerce now owns schema `flowmerce` and takes data streams over one at a time. Ads is the first.

### Added
- `NEW_DB_FLOWMERCE_FILLS` (comma separated, today `ads`): the streams Flowmerce copies itself on the new
  database. Without it nothing changes: the Ads job stays off there and "sync now" answers "off".
- `ADS_FIRST_LOAD_DAYS` (default 90): how far back an ad account's first copy reads.

### Changed
- First copy into the new database, 1 Jun to 1 Dec 2026: Ridhi Meta 13,178 rows, Ridhi Google 10,878, CPC Meta
  8,009, none dropped. Ad-level spend now equals the account totals (Ridhi Nov: Rs 8,313,962 both), and ads carry
  their text and link for Creative.

## 2026-12-01 (New database: CRO owners; Creative version settled)

Two versions of "Creative Strategist on the new database" were written the same day. The GitHub one (entry below:
`creative_tags.sql`, `newdb.py` as a translating client) is kept; the local one (shared product tables,
`creative_product_tag`) was dropped in the merge.

### Added
- `new-database-sql/main_catch_up.sql` (undo: `_rollback.sql`): `amazon_mcf_aftn`, `cro_recommendation.owner` /
  `due_date`, and `ads_save_ads` now also keeps each ad's primary text, headline and link in `ads_creative`.
  Creative's tables are NOT in this file: run `creative_tags.sql` for them.

### Changed
- CRO on the new database: owners and due dates are kept on `cro_recommendation`.
- The old database behaves exactly as before.

## 2026-12-01 (Creative Strategist on the new database: tags, rules, briefs)

On the new database Creative had only `creative_concept`, so the Products, Ad tags and Rules pages, Insights and
designer briefs stopped ("Could not load this"). Their tables now exist there too, and the old tags can be copied.

### Added
- `new-database-sql/creative_tags.sql` (+ rollback): `creative_product`, `creative_ad_tag`, `creative_season`,
  `creative_rule`, `creative_collection`, `creative_brief`, keyed by workspace_id / store_id, row level security on,
  service_role only; default seasons and rules for RBP and CPC. Not run anywhere yet.
- `scripts/copy_creative_tags.py`: copies products with their tags (and who confirmed them), ad tags, seasons,
  rules and collections from the old database; rehearsal by default, `--write` to copy. Uses copy_team_data.py's
  read-only old-database connection and mirror.
- `modules/creative/newdb.py`: Creative's client on the new database. The old table names and `store` code are
  translated to `creative_*` and `store_id`, so every existing call works on both databases unchanged.

### Changed
- Ads to tag come from `flowmerce.ads_ad` (by its platform id) on the new database. It keeps no ad copy, so Claude
  tags those ads from the name and image.
- Designer brief routes take a concept's uuid (new database) as well as its number (old database).

### Tests
- `tests/unit/creative/test_new_database_tags.py` (7 tests). Full suite: 1206 passed, 1 skipped.

## 2026-12-01 (Creative Strategist: far less hand review of tags)

Owner request: after tagging, reviewing every tag by hand takes too long; automate it.

### Added
- `modules/creative/review.py`: a free rule check (no Claude call). The Shopify product type, else the title, names the
  category ("Tablecloth", "Napkins", "Pillow Cover", "Christmas Stocking"...) and, for Christmas items, the season.
  When Claude agrees, the product needs no review. On Ridhi's 701 products waiting for review, the rules agree on 632.
- Product tagging confirms a product at once when the rules agree with Claude.
- `POST /api/creative/products/auto-confirm` ("Check with rules"), `POST /products/apply-rules` ("Use the rules for
  the rest": where the rules know the category and Claude chose another, e.g. a Christmas stocking tagged "other",
  the rules' category is set and confirmed), `POST /products/confirm` and `POST /tags/confirm` (confirm many at once,
  up to 1,000).
- Product context: a banner with those buttons while products wait for review, a "Rule: …" hint under a category or
  season the rules disagree with, and "Confirm all N shown" on the To review filter.
- Ad tags: "To review" now lists only Claude's tags on ads with enough spend to be judged (small ads change no
  decision), with "Confirm all N shown".
- `tests/unit/creative/test_review.py` (16 tests). `pytest tests/unit/creative`: 128 passed; `node --test tests/`: 136.

## 2026-11-30 (CRO: D2C playbook in the Action plan)

The manager shared D2C brands to learn CRO from. Their product pages (Boll & Branch, Blueland, The Oodie; Fable
blocked automated visits) were compared with ridhiblockprint.com; what they do and the store does not yet do became
seven Action plan items. Flowmerce never changes the store: each item says what to change and where.

### Added
- `modules/cro/playbook.py`: review count by the title, delivery date by Add to cart (from Shipping's real times),
  free gift above the usual basket (amount from the average order, share of orders already above it), pay-in-4,
  review summary, a clear first-order offer, giftable badge and gift note. Each has the brand it was seen at, why,
  where to change it, steps, and a 21-day measure (conversion, or average order for the gift).
- Action plan: "D2C playbook" filter with an intro note; cards show "Where to change it". Owner, due date and
  Done-then-measured work as for every action. Demo mode lists the same items.

## 2026-11-30 (CRO: from a dashboard to an action plan)

The manager asked why CRO was built when Shopify shows the same dashboard. Most report tabs do match Shopify
Analytics; what Shopify does not give is what to do next, what it is worth, who does it, and whether it worked.

### Added
- Overview: "Do these first" card on top: the three open actions worth the most (owner, overdue), open opportunity,
  fixes being measured, fixes that worked, and what they earned (95%-confident conversion wins x average order).
- Marking an action Done starts measuring it: an experiment linked by `rec_key`, starting that day, on the action's
  own metric and page, for its "check after" days. "Did our fixes work?" on the Action plan shows each verdict.
- Owner (team or role) and due date per action, Overdue and No owner filters, overdue warning
  (`db/central/122_cro_action_owner.sql`; the page works before it is run).
- Ads x landing pages: Meta spend per page the ads link to, next to that page's Shopify conversion, cost per ad visit
  and what is left per ad visit; Fix page / Scale verdicts that join the Action plan (merged into a page's own
  landing fix so the money is not counted twice). New `GET /api/cro/ads-landing`, `ads.service.ad_spend_with_links`.
- Morning brief (`GET /api/cro/brief`): yesterday vs the usual weekday, a broken-checkout check (completion vs the
  same weekday), open alarms, overdue actions, today's three actions, fixes measured. Copy for WhatsApp, Share on
  WhatsApp and Email on the Action plan; emailed each morning when `CRO_BRIEF_EMAIL_TO` and `SMTP_*` are set.

### Changed
- Sidebar: "Action plan" (was Recommendations, under Advanced) and Experiments now come right after the Overview.
- Report tabs say their figures match Shopify Analytics and are the evidence behind the Action plan.

## 2026-11-30 (Creative Strategist: a clearer AI pack page)

Owner request: the AI pack page looked too plain.

### Changed
- Header card with a primary "Ask Claude / Write a new pack" button and a meter of today's Claude budget; the button is
  off, with a plain note, when the budget left is below the pack's estimate.
- A note when the pack is 2 or more days old; idea count by funnel stage beside the date.
- "What Claude saw in your figures" summary with its caveat; each idea is a numbered card: the hook as a highlighted
  quote, alternative hooks as chips, angle / message / who it's for / offer side by side, and "Why this idea" as a
  ticked list. "Save to Concepts" is the card's main button.
- Production notes open as tabs (Static, Carousel, Reel, Story, UGC brief, A/B test) instead of one long list; Reel
  shots show their second, UGC "do not say" items are crossed.
- Frontend only, no API change. `node --test tests/`: 131 passed.

## 2026-11-30 (Creative Strategist: tests never save a concept to the live database)

The Concepts page showed 11 empty "A new idea" cards (Ridhi, saved by "owner" on 27 and 30 November). They came from the
test `test_saving_a_concept_is_refused_in_demo_mode`: it relied on "no credentials" meaning demo mode, so on a machine
whose `.env` has a Meta account and Supabase keys the save went through to the live `creative.concept`.

### Fixed
- `test_saving_a_concept_is_refused_in_demo_mode` and the route test of the same name set `CREATIVE_DEMO=true`
  themselves, so they can never write to a live Supabase. One long test line wrapped (ruff clean).
  `pytest tests/unit/creative`: 112 passed. The 11 rows already saved are removed separately, with the owner's go-ahead.

## 2026-11-30 (Creative Strategist: only current ads)

Owner request: do not show ads that are "not in the current ad list"; show only the ads that exist now.

### Changed
- Ads with figures in `ads.daily` but no row in `ads.ads` (archived or deleted in Meta; the Ads sync lists only current
  ads) are left out of every Creative page: Insights, What wins and loses, Ad tags and the recommendations. Ridhi, last
  30 days: 376 ads instead of 400; the "unknown format" group (24 ads, about Rs 1.26 lakh spend) is gone, so totals
  drop by that spend. If `ads.ads` returns nothing at all, every row is kept rather than blanking the page.
- `pytest tests/unit/creative`: 112 passed.

## 2026-11-30 (Creative Strategist: Save rules works again)

### Fixed
- **Save rules** failed with "invalid input syntax for type integer: \"1000.0\"": the minimum impressions went to the
  integer column `creative.rule.min_impressions` as a decimal. It is now sent as a whole number.
  New test `test_saved_rule_sends_impressions_as_a_whole_number`; `pytest tests/unit/creative`: 112 passed.

## 2026-11-30 (Creative Strategist: a more professional Insights page)

Owner request: the page looked too plain; better fonts and a professional look.

### Changed
- **Insights** opens with six KPI tiles: spend, revenue, ROAS, CTR, cost per purchase and the best format's hook rate
  (with the worst one under it). They replace the "Format: hook rate" card.
- The By format / By hook / By platform tables are one "Performance by group" card with a switch, so the page is
  shorter. Group names are capitalised; ROAS is green above the account's ROAS and red below 1x; the hook and hold rate
  have a small bar; "Enough data" is a coloured dot.
- Creative pages use the app's sans font (Plus Jakarta Sans) for card titles and section headings instead of the serif;
  cards have rounder corners and a soft shadow. Styles are scoped to `.creative-page`; other modules are unchanged.
- Frontend only, no API change. `node --test tests/`: 131 passed.

## 2026-11-30 (Shipping: one hourly FedEx check, not two)

Owner request 2026-11-30, after the hourly checks at 09:20 UTC ran twice, 35 seconds apart: the hosted and the local
app share one schedule through `ops.sync_runs`, but the second app had read the last check's time before the first
started, then spent ~35 s building the board. Verified: 28 FedEx tests (3 new) pass; ruff and mypy clean on
`fedex.py`.

- **Fixed** The hourly job looks up the last FedEx check again right before it starts. If any app started one within
  the last half interval (30 minutes by default), it skips and loads the answers that app just saved instead of asking
  FedEx again. "Check FedEx now" always runs.

## 2026-11-30 (Creative Strategist: less scrolling)

Owner request: the Creative pages needed too much scrolling; keep the same look.

### Changed
- **Product context**: 50 products per page with Previous / Next; status buttons with counts (All, Not tagged,
  To review, Confirmed) replace the "Needs review only" box; category and print filters.
- **Ad tags**: 50 ads per page with Previous / Next.
- **Insights**: the group tables show the top 8 rows and "What wins and loses" the top 10, each with a "Show all" button.
- Long ad and product names stay on one line (cut with "…", full name on hover).
- Frontend only, no API change. `node --test tests/`: 131 passed.

## 2026-11-30 (SEO & Blog: a topic is drafted once)

Owner question 2026-11-30: "why claude is drafting 2 same blogs together??". The Blog pipeline showed one topic twice
under Claude is writing. Cause: two calendar drafting tasks (New Year's Eve and New Year's Day) both picked the same topic
by its words and each started a run; Claude wrote it once (one shared job, charged once), but Stop on either row would
have cancelled the other one's draft too. Verified: 3 new tests in `tests/unit/seo/test_blog_ai.py`, the SEO suites
(565 passed; the 2 Home tests that depend on test order fail as before and pass alone) and the frontend tests (131 passed).

- **Fixed** A drafting task only picks a topic no other work has claimed: another drafting task, a blog being written, a
  Claude drafting job in progress, or a topic a person put on a day. A task with nothing left to pick waits for its
  research task; a task whose chosen topic is already being written is skipped with the reason.
- **Fixed** Starting a draft for a topic that already has a run, an article or a Claude job is refused instead of
  starting a second run on the same job.
- **Fixed** Runs already sharing one Claude job are merged on the next tick: the oldest carries on, the others end, and
  the calendar task behind each extra one is freed (skipped, topic cleared) so Plan again drafts a different topic.
- **Fixed** Stop never cancels a Claude job another run is still waiting for.
- **Changed** The Blog pipeline names runs started by the content calendar "Calendar task" (they showed as "Write a blog").
- **Fixed** (tests) The automatic-blog tests no longer leave a pause row for Ridhi behind, which broke a later test.

## 2026-11-30 (New database: Flowmerce runs none of its own data jobs; the database team fills the data)

Owner's decision, 30 Nov 2026: the database team fills and refreshes all source data on the new database, old and
new. Flowmerce only reads it and writes what people type in. Why now: if the hosted app ran on the new database with
its jobs on, it would write the Ads tables (and the Amazon copy and FedEx answers) alongside the database team's
feeds. That means two writers on the same tables.

Verified:
- 873 unit tests pass, 3 of them new. The same 9 earlier failures are left out, unrelated.
- The jobs trial (`jobs-trial-new-db`) ran on the new database with SCHEDULER, AMAZON_MCF_SYNC and FEDEX_CHECK_MINUTES
  all on. It started only the CRO alarms and logged "FedEx check not started" and "Amazon MCF sheet copy not
  started". After 3 minutes, no Ads, Amazon or FedEx run had been written.
- The three buttons answer "off" through the API.
- The Shipping card was checked in the browser.

- **Changed** `shipping/config.py`: `DATABASE_TEAM_FILLS`, the message every refused job gives.
- **Changed** `ads/scheduler.py`: on the new database the job is not enabled; `run_once()` and `sync_one()` (`POST
  /api/ads/sync`) answer `state: "off"`.
- **Changed** `shipping/mcf_sync.py`: on the new database the daily copy does not start and `sync()` answers "off"
  without reading the sheet. Its new-database copy path is removed as dead code; `row_for_sheet_row` stays for
  `copy_team_data.py`.
- **Changed** `shipping/fedex.py`: on the new database the check does not start, `check()` answers "off", and
  `state()` says `byDatabaseTeam`.
- **Changed** `shipping/board.py` `amazon_state()`: `byDatabaseTeam`, no schedule, next copy or problem on the new
  database.
- **Changed** Shipping page, Data source card, on the new database:
  - it says the database team fills the data and Flowmerce only reads it;
  - the Amazon and FedEx lines say who fills them;
  - "Sync MCF sheet now" and "Check FedEx now" are gone;
  - the footer names the real sources.
- **Changed** `docs/development/setup.md`: the new-database rule, job by job.

## 2026-11-30 (New database: SQL written for the public-key holes in schema flowmerce, gap 4; deferred, not run)

Owner request 2026-11-30. Why: the project's public key could call 17 functions that run with the owner's full rights
(ingest orders, fake sync runs, tick parcels, accept anyone's invite). It could also read, insert, update and delete
through 7 views that show ERP data from other schemas with the owner's rights. Signed-in users of any app could do
the same.

Checked before writing:
- In the last 24 h of API logs, every call to these used the secret service key: the shared Shopify sync about
  12,000 times, Flowmerce 133 times. None came with the public key or a signed-in user (the ERP apps sign in through
  Firebase, but call other functions).
- All 17 signatures resolve.
- The service key can read everything under the 7 views.

**Deferred by the owner the same day**: not run until the full build is complete. The gap stays open until then.

- **Fixed (not applied)** `new-database-sql/security_lockdown.sql` (undo: `_rollback.sql`, which restores the exact earlier rights):
  - 10 data-writing functions with no caller check: service key only.
  - `set_team_mark`, `approve_action`, `action_ready`: no public key.
  - 4 trigger functions: no direct calls (the triggers still fire).
  - The 7 views: `security_invoker = true`, and the public key and signed-in users lose access.

  The 7 row-security helpers used by about 100 table policies are left as they are. No table, data or function
  body changes. The file stops, changing nothing, if the service key could not read what the views read.

## 2026-11-30 (Shipping: a parcel any source calls delivered is closed)

Owner's rule, 30 Nov 2026: if any source (Shopify, the carrier, Amazon, another parcel of the order) says a parcel was
delivered, Flowmerce shows it closed, with no Critical and no check, whatever the carrier. Only Flowmerce changes.

What was checked:
- Every open parcel on the new board (580) against every source, read-only.
- Amazon's public tracking for all 204 open Amazon parcels: 143 delivered, including 104 August "invalid tracking"
  parcels no database had; 6 "delivered" answers dated months before shipping are not trusted.

Verified:
- 158 tests pass (Shipping, copy, tick tool), 8 of them new.
- On a running new-database server, the code change alone closed 7 parcels.
- The tick tool's rehearsal would tick 132 parcels. **Written the same day with the owner's OK**: 132 ticks.
- On the new board: open parcels 580 → 418, invalid tracking 174 → 59, critical 38 → 37.
- Then, with the owner's OK, Flowmerce's Amazon "Sync now" copied today's MCF sheet (6,375 rows) into the new
  database. It now has 7,251 Amazon rows, 6,875 delivered, and the run is logged OK. That closed 11 more parcels:
  open parcels 408, invalid tracking 48, critical 37.

- **Fixed** `shipping/board.py` `says_delivered()`: "delivered" in any wording counts ("Package delivered near the
  front door"). It does not count when it is "not delivered", "out for delivery", "attempted", "will be delivered" or
  "to the sender". Before, only a scan starting with "Delivered" counted.
- **Fixed** `shipping/amazon_mcf.py`: Amazon's word also applies to fulfilment rows that read a shared tracking
  number, not only to tracking rows.
- **Fixed** `shipping/board.py`: delivered parcels older than the 100-day window still close their order's other
  parcels. They are loaded as evidence only (`Snapshot.old_delivered`), never listed or counted.
- **Added** `scripts/mark_carrier_delivered.py`: ticks as Delivered (a Flowmerce team mark, by "Amazon tracking
  check", with the source and date in the note) the parcels the carrier's own tracking calls delivered.
  - It has a rehearsal mode.
  - It never changes a person's mark.
  - It never ticks a delivery dated more than 10 days before shipping.
- **Changed** `scripts/copy_team_data.py`: the team-mark mirror keeps those ticks; a person's mark in the old
  database still wins.

## 2026-11-30 (New database: the Shipping board reads Shopify's evidence the way the old database did)

Owner request 2026-11-30: fix the extra "critical" parcels on the new Shipping board (`MIGRATION_PLAN.md`, gap 2).
Why: the new view `flowmerce.flow_board` showed 149 critical (old database: 39) and only 6 invalid tracking (old:
117). Three reasons:
- Shopify's FULFILLED with no carrier word read as in transit.
- No parcel had a last scan time.
- A delivery Shopify recorded was lost when Shopify later showed another word.

Verified read-only on the live new database:
- The file's exact query runs, with the same rows per kind as the current view (17,904 tracking, 735 shipment,
  96 Amazon, 860 order).
- 105 more deliveries; scan times on 14,670 parcels (before: 0).
- Estimate with the board's day rules for the 166 parcels that were critical: 36 critical, 109 invalid tracking,
  20 delivered, 1 on track.

**Run by the owner the same day.** Its report matched the test: 3,763 label-only parcels now pending, 14,670 with
a scan time, 14,187 delivered. The board afterwards, same code on both databases:
- Critical: 38 on the new database vs 39 on the old one.
- Invalid tracking: 132 vs 120.
- The new board shows 164 more open parcels. They are real: most were dispatched 20–30 Nov, and the old database
  lacks them because the old app's per-store Shopify read has not succeeded since 19 Nov.

- **Fixed** `new-database-sql/shipping_board_evidence.sql` (undo: `_rollback.sql`, from a copy the file saves in
  `fm_backup.view_defs`). Same 38 columns, names, types and order. Changes for `tracking` and `shipment` rows:
  - (a) A fulfilment Shopify marked delivered stays delivered (returns keep their own status).
  - (b) Shopify's `FULFILLED` / `MARKED_AS_FULFILLED` with no carrier event and no scan is "pending", as in the old
    database, so the board flags invalid tracking after 3 days instead of ageing it as late.
  - (c) The last scan time and place come from Shopify's newest tracking event when the tracking row has none.

  No table and no shared function is changed. Fixing (b) at the source (`status_map`, used by
  `ingest_shopify_orders`) is left to the database owner.

## 2026-11-30 (New database: copy the Amazon MCF history the sheet no longer has)

Owner request 2026-11-30: track the Amazon parcels the new database is missing, then add the copy. Why: today's MCF
sheet starts on 29 Aug 2026, so 755 parcels exist only in the old database's sheet copies (647 delivered). Nothing in
the new database has them: they are in none of Shopify's tables, `mcf_order` / `mcf_package` (empty), the ERP's MCF
notes or its sales orders. 324 of them are not Shopify orders at all. On the new board, the missing Amazon deliveries
made August parcels look critical. Verified: the 12 copy tests pass (2 new), and ruff is clean. The rehearsal on both
databases (nothing written) showed add 755, change none. **Written the same day with the owner's OK.** Checked after:
- A second rehearsal adds 0.
- `mcf_sheet_row` has 7,196 rows and no duplicate keys.
- Critical parcels on the new board went from 166 to 149 (the 17 August Amazon parcels, now delivered).

- **Added** `scripts/copy_team_data.py` part "Amazon MCF sheet history". It turns the old `ops.amazon_mcf_sheet`
  rows into `mcf_sheet_row` rows through the daily copy's own `row_for_sheet_row`. It is **add only**: a row the
  daily copy wrote is never changed or removed, and rows go in 500 at a time as plain inserts, so a clash is refused,
  never overwritten. Rows without a tracking number, or whose number the new copy already has under another MCF id /
  parcel, are left out and counted.
- **Changed** The copy report can now show one more line per part (here: how many are delivered, per store, ship
  dates) and count left-out rows by reason.

## 2026-11-30 (New database: archived Meta ads keep their days; Shipping banner follows the shared sync)

Owner request 2026-11-30: fix the two gaps found by the old-vs-new check (`MIGRATION_PLAN.md`, gaps 1 and 3). Why: on
the new database Ridhi's ad-level Meta spend for 1–26 Nov was 10.9% below the account total, because Meta's lists
leave out archived and deleted ads, ad sets and campaigns, and `ads_replace_daily` silently dropped their days. The
Shipping banner also said "No refresh has finished yet", although the shared Shopify sync had run minutes before.
Verified: 862 unit tests pass, 3 of them new. The 9 tests that were failing before these changes still fail, for
unrelated reasons: 8 read the deleted `db/central` files and 1 trips over a leftover `.next-quiet-8789` build. Ruff is
clean on the changed Python files. The banner was checked on a running server against the new database. The new SQL's
placeholder logic was checked with read-only queries on the live new database. **The SQL file has not been run yet.**

- **Fixed** `ads/meta.py`: the daily insights now also ask for `ad_name`, `adset_id`, `adset_name`, `campaign_id` and
  `campaign_name`, and each daily row carries them. The old database's `replace_daily` ignores these keys.
- **Fixed** `new-database-sql/ads_keep_unlisted_ads.sql` (undo: `_rollback.sql`): before saving the days,
  `ads_replace_daily` makes a placeholder campaign, ad set and ad (status ARCHIVED) for anything the figures name but
  the database lacks. It never changes an existing row, and it adds what it still cannot keep to `rows_failed` on the
  running `sync_run`. It also clears `first_day` of both Meta accounts, so the next Ads round re-reads 90 days.
- **Changed** `ads/sync.py`: counts ad-days saved only in the account total, logs a warning and returns them as
  `dropped`.
- **Changed** Ads page: status ARCHIVED reads "Archived or deleted".
- **Fixed** `shipping/board.py` `freshness()`: on the new database the shared Shopify sync (`shopify.orders`) decides
  freshness even when leftover `poll` / `import` rows from trials exist.

## 2026-11-30 (SEO & Blog: 7-8 pictures per blog, telling the title's journey)

Owner request 2026-11-30, after the picture-led change below: "fill at least 7-8 photos telling the whole journey of the
blog's title". Verified: the blog tests (24 passed, 2 new), the Python suite (1,046 passed; the same 11 Creative
Strategist tests fail on this computer's `.env`, unrelated), the frontend tests (131 passed) and a production build.

- **Changed** Claude plans the pictures first: 7-8 moments of the title's journey, in story order, and writes 7-8 short
  sections around them, one picture each. A moment a product shows gets that product photo; the others become lifestyle
  scenes (now up to 5 a blog, was 3).
- **Changed** The target is 8 pictures in the body (`auto_blog` inlineImages, was 5). Product photos fill what the
  lifestyle scenes do not (all of it when automatic images are off), going first into sections without a picture, never
  into the FAQ or a section waiting for its scene. A scene that cannot be made is replaced by a product photo.
- **Changed** The quality check wants at least 7 pictures (was 5); the editor's score and the pictures card aim for 7-8.
- **Changed** The default daily limit for AI pictures is 20 (was 10), since a blog may now use up to 6. A limit already saved
  in Flowmerce keeps its value; the monthly budget is unchanged.

## 2026-11-30 (SEO & Blog: picture-led blogs, shorter text and more pictures)

Owner request 2026-11-30 (the manager and CEO): blogs with more images and less content, attractive enough to reuse as
marketing content in emails. Decided with the owner: 600-900 words; pictures from both the store's product photos and AI
lifestyle scenes; no separate email version for now. Verified: 9 new unit tests (`tests/unit/seo/test_blog_scenes.py`),
the Python suite (1,044 passed; 11 Creative Strategist tests fail because they expect demo mode and this computer's `.env`
runs it live, unrelated), the frontend tests (131 passed), a production build, and the editor's new card in the demo.
Not yet tried with a real image API key (the lifestyle pictures need one and automatic images switched on).

- **Changed** Claude writes 600-900 words (was 900-1,800): a short answer, then 4-6 short sections of 2-4 sentences, each
  followed by its picture, and a short FAQ only if needed. This overrides the longer length in the brand documents.
- **Added** Pictures inside every Claude draft: 4-6 product photos placed by Claude after the sections they illustrate
  (figure, alt text, a caption linking the product), topped up from the store's catalogue to 5 when fewer fit
  (`auto_blog` setting inlineImages, was 3).
- **Added** AI lifestyle scenes (`services/blog_scenes.py`, table `article_scenes`, migration 10): Claude names 2-3 scenes
  the product photos cannot show; the image API makes each (no specific product, no words), it goes to Shopify Files and
  under its heading while the article is still a draft. Same spending limits and worker as the AI featured image.
  Write a blog, calendar drafting tasks and automatic blogs wait for the pictures (at most 45 minutes) before approval;
  a Claude revision keeps them.
- **Added** "Pictures in the article" in the article editor: how many pictures the text holds (aim 5+), each lifestyle
  scene with its picture and state, "Add to the article" and "Make again"
  (`GET /api/articles/{id}/scenes`, `POST .../scenes/insert`, `POST .../scenes/retry`).
- **Changed** The quality check and the editor's SEO score: length 600-900 words (over about 950 asks Claude to
  shorten), and at least 5 pictures in the body with alt text.

## 2026-11-30 (Creative Strategist: tagging on Claude Haiku 5.5)

Tag all on Claude Opus 5.5 used the whole day's Claude limit ($2.99 of $3.00), which also stops SEO, CRO and AI packs
for the rest of the day. Owner's choice: tag on the small model.

### Changed
- Product and ad tagging use **Claude Haiku 5.5** (`CREATIVE_TAGGING_MODEL` overrides it). AI packs, designer briefs and
  variations keep `CLAUDE_MODEL` (Opus 5.5). At Haiku's prices all ~1,100 items cost well under $1.
- `seo/integrations/claude._structured` takes an optional per-call `model`; the server-side refusal fallback is not sent
  to Haiku models, which do not take it.
- `ai_budget`: the `creative_tagging` estimate is $0.005 per call (was $0.03).
- `tests/unit/creative/test_tagging_model.py` (3 tests, fake Anthropic client). `pytest -q`: 1065 passed.

## 2026-11-30 (Creative Strategist: tag everything with one click)

Owner request: tagging 20 at a time wastes time.

### Added
- **Tag all with Claude** on Product context and Ad tags: a background job tags every untagged item, 20 per batch and
  3 Claude calls at a time, shows progress (done, failed, left), and stops by itself at today's Claude limit with a
  clear message (start it again the next day to continue). Model unchanged (owner's choice: Claude Opus 5.5); daily
  limit unchanged ($3). Routes `GET/POST /api/creative/tag-all?brand=&kind=products|ads`.
- The job never sends the same item twice in one run, even if a save did not stick, and skips items Claude declined,
  so it cannot loop or burn the Claude budget.
- `tests/unit/creative/test_tag_all.py` (5 tests).

### Changed
- "Tag 20 with Claude" also runs 3 calls at a time.

## 2026-11-30 (Creative Strategist: complete figures, rupees, named ads)

### Fixed
- **Only the first 1,000 rows were read.** Supabase returns at most 1,000 rows per request, whatever `limit` asks, so
  the Creative page read only part of the period. `service.select_all` now reads 1,000 at a time in a stable order; used
  for ad figures, ads, products, collections and tags. Ridhi, last 30 days (read-only check): 4,162 daily rows and 400
  ads, ₹80.5 lakh spend, where the page had shown 1,000 rows, 179 ads and ₹20 lakh; verdicts 58 winners, 74 average,
  67 losers, 200 too early (was 33 / 23 / 24 / 94).
- **Rupees shown as dollars.** The currency came from the brand's first ad account, which Supabase returned as the Google
  (USD) one; the figures are Meta's (INR). The Meta account's currency is used now.
- **Blank ads.** Ads with figures but no row in `ads.ads` (archived or deleted in Meta; the Ads sync lists current ads
  only) are named "Ad <id> (not in the current ad list)". 24 such ads for Ridhi in the last 30 days.
- `tests/unit/creative/test_reads.py` (3 tests, a fake Supabase that caps requests at 1,000 rows).

## 2026-11-30 (Creative Strategist: ads tied to collections and products)

Found on the live data (read-only, Ridhi): of 733 ads, 514 link to a Shopify collection page, 177 have no link and none
links to a `/products/...` page, so no ad was tied to a product and print, color and category could not be compared.

### Added
- `db/central/121_creative_collections.sql` (+ rollback): `creative.collection` (each store's collections with their
  product handles), `creative.ad_tag.category` and `creative.ad_tag.product_handle`. **Not run in Supabase yet.**
- "Sync from Shopify" also reads collections (5 per request, 150 products each, read-only).
- An ad's collection comes from its `/collections/<handle>` link; a new **Collection** grouping on Insights.
- Claude's ad tagging also gives the category and, only when clear, the one product shown, chosen from the products of
  the ad's collection (or, with no collection link, the products whose titles match the ad's name). Both can be set by
  hand in the Ad tags editor.
- Category falls back from the ad's tag to its product to the category most of its collection's products share.
- `tests/unit/creative/test_collections.py` (8 tests).

### Validation
- `pytest -q`: 1054 passed. `node --test tests/`: 131 passed. `npm run build`: succeeded. ruff and mypy clean for
  `modules/creative`.
- **Not verified:** the SQL in Supabase, the collections read against the live Shopify store, Claude picking products
  live.

## 2026-11-30 (Shipping: FedEx check retries FedEx's one-off errors; long lines wrapped)

Owner approval 2026-11-30, after the first hosted check (run from the hosted app's "Check FedEx now": 150 asked, 149
saved). Verified: 25 FedEx tests (2 new) and the full suite pass except the 2 Creative tests that need the git-ignored
brand-voice files; ruff back below its count before the FedEx commit (board.py 318, was 321), mypy unchanged.

- **Fixed** Inside a batch FedEx sometimes fails one number with its own "INTERNAL.SERVER.ERROR" (a different number
  each time). The check now asks those numbers once more, 3 seconds later; if that second request fails as a whole,
  the first answers are still saved and the next hourly check asks again.
- **Changed** The 26 lines over 100 characters that the FedEx commit added to `board.py`, `api.py` and
  `scheduler.py` are wrapped (CI's ruff count had risen by 22). No behaviour change.

## 2026-11-30 (Shipping: FedEx tracking tested live with production keys)

The owner put FedEx production keys in the local `.env`. First live check: 150 open FedEx parcels asked in 9 s, 149
answered and saved in `ops.fedex_tracking` (one passing FedEx error, answered on the next try), 146 received by FedEx,
3 label only, none unknown. Board effect: 8 Yellow and 1 Critical to On track (FedEx had newer scans than Shopify's
copy), 3 Critical to Invalid tracking as "Not received by FedEx" (CPC #6066, Ridhi #3485 and #5501: FedEx has had only
the label since 18 Aug, 3 Sep and 15 Sep). Seen in the browser: the Hand checks filter, and the order drawer of
# RBP8608 with FedEx's scans and "Business closed - No delivery attempt". 144 shipping tests pass; ruff and mypy clean.

- **Fixed** FedEx's production server sends two status codes; the summary one (DU "Delivery updated", OW "On the way")
  hides exceptions, so `fedex.parse` now reads the detailed code (DE, AF, IT, OD, DL ...) first.
- **Fixed** The expected date falls back to FedEx's COMMITMENT time and standard transit window (the live estimate
  window is usually empty).
- **Fixed** A label-only parcel no longer shows a "received" place (the live answer still carries FedEx's origin site).

## 2026-11-30 (Shipping: Amazon MCF status for older parcels and TikTok Shop parcels)

Owner request 2026-11-30: track the Invalid-tracking parcels from the Amazon MCF data where possible. On 23 Nov none of
the 154 matched: 122 were sent before the MCF sheet's first day (25 Aug), and 26 are TikTok Shop orders whose only
number in Shopify is Amazon's AFTN, which the sheet does not hold (Shopify keeps no TikTok order number either).
Decided: the team adds the older MCF orders to the sheet, and Flowmerce reads an optional `AFTN` column.

- **Added** `AFTN` column support: `mcf_sheet.parse` reads it (only `AFTN` + digits), the daily copy stores it in
  `ops.amazon_mcf_aftn` (`db/central/119_amazon_mcf_aftn.sql`, to be run by the owner; until then it is skipped), and
  `amazon_mcf.overlay` matches a Shopify parcel by its AFTN as well as its tracking number, without adding it twice.
- **Changed** `docs/operations/amazon-mcf-data-loading.md`: how to add a `History` tab with older MCF orders (already
  read, no code change) and the `AFTN` column.

## 2026-11-28 (Creative Strategist: outputs from the tag data)

Owner request 2026-11-28: the "Main outputs / actions" part (hooks, UGC scripts, static ads, carousels, Reels and
Stories; designer briefs; fresh variations from winning concepts). Decision record:
[ADR 0013](docs/decisions/0013-creative-outputs.md).

### Added
- The AI pack reads the tag patterns (verdicts by hook, visual, format, print, color, category, season and product, and
  the top winning and losing ads with their copy) and writes a **Story** (3-4 frames, 9:16) for every concept.
- `POST /api/creative/ads/{ad_id}/variations`: Claude's variations of one real ad; a **Variations** button on winners in
  the Ad tags tab, each variation can be saved to Concepts.
- Designer briefs: `POST /api/creative/concepts/{id}/designer-brief`, `GET .../designer-briefs`,
  `POST /api/creative/briefs/{id}/approve`; kept as drafts in `creative.brief` (no new SQL). On each saved concept a
  **Designer brief** section: write with Claude, copy, approve.
- `seo/services/ai_budget.py`: estimates `creative_tagging` 0.03, `creative_ad_variations` 0.20,
  `creative_designer_brief` 0.25.
- `tests/unit/creative/test_outputs.py` (6 tests, fake Claude and Supabase).

### Validation
- `pytest -q`: 1015 passed. `node --test tests/`: 131 passed. `npm run build`: succeeded. ruff and mypy --strict clean
  for `modules/creative` and `modules/ads`.
- Browser (isolated demo instance): Concepts shows the Designer brief section (disabled in demo), Ad tags renders.
- **Not verified:** any live Claude call for the new parts, the Variations dialog and the Story in a real pack.

## 2026-11-28 (Creative Strategist: what it monitors and uses)

Owner request 2026-11-28: build the "What it monitors / uses" part of the Creative Strategist (product, print, color,
category and season; winning and losing patterns; performance by hook, visual and format), merged into the existing
module for both stores. Decision record: [ADR 0012](docs/decisions/0012-creative-monitoring-and-tags.md).

### Added
- `db/central/120_creative_tags.sql`: `ads.ads.primary_text`, `headline`, `link_url`; tables `creative.product`,
  `creative.ad_tag`, `creative.season` (seeded for RBP and CPC), `creative.rule` (RBP ₹1,000 / CPC $50 minimum spend,
  1,000 impressions, target ROAS 2.0, break-even 1.0). Rollback in `db/central/rollback/`. Run by the owner on 2026-11-28
  under its first name `118_creative_tags.sql`; renumbered to 120 because `main` also took 118 and 119 (Shipping).
- `modules/creative/taxonomy.py` (fixed tag vocabulary), `patterns.py` (verdicts, rates, grouping by hook, visual, format,
  print, color, category, season and product), `products.py` (Shopify products, read-only), `tagging.py` (Claude tags ads
  and products; manual edits are never overwritten; shared daily Claude limit, kind `creative_tagging`).
- Routes: `GET /api/creative/patterns`, `/taxonomy`, `/rules`, `/products`; `PUT /rules`, `/seasons`;
  `POST /products/sync`, `/products/tag`, `/tags/run`; `PATCH /products/{handle}`, `/tags/{ad_id}`.
- `/creative` tabs **Ad tags** and **Product context** (sidebar), and on Insights: verdict counts, top winners and losers,
  "What wins and loses" by tag, and the rules and season calendar editors (`components/creativeTags.jsx`).
- `tests/unit/creative/test_tags_patterns.py` (12 tests).

### Changed
- Ads module: `meta.py` also reads each ad's copy and link (`ad_copy`); `sync.py` saves it through `data.save_ads`, which
  saves without the copy (and logs what to run) while 120 has not been run, so the Ads sync never fails because of it.
- `creative/service.py` reads the copy from `ads.ads` (hooks are grouped once 120 has run) and answers patterns, rules
  and seasons; `api.py` explains 404 / 412 and names 120 when tables are missing.
- `frontend/src/lib/routes.mjs` and `frontend/tests/routes.test.mjs`: the two new menu items.
- Insights (owner request, same day): the top of the tab keeps only "Format: hook rate (3s video views)". The four KPI
  tiles, the daily spend and daily ROAS/CTR charts, and the "Format: ROAS" and "Hook: click-through rate" cards were
  removed from the page (`GET /api/creative/trend` stays in the backend, unused by the page).

### Validation
- `pytest -q`: 1009 passed. `node --test tests/` (frontend): 131 passed. `npm run build`: succeeded. ruff and
  mypy --strict: no issues in `modules/creative` and `modules/ads` (the repository's older findings elsewhere unchanged).
- **Not verified:** the SQL in Supabase, any live Meta / Shopify / Claude call for the new parts, and the new tabs in a
  browser.
## 2026-11-27 (Shipping: less empty space on the Overview)

Owner request 2026-11-27: "there is a lot of white space in the shipping dashboard, reduce the dashboard". Measured on
the live page (1,440 px wide): each row of Today's triage kept a 236 px column for its problem tags, while most rows have
one 112 px tag, and that squeezed the reason onto two lines; the escalation download sat alone on a row of its own.
Checked in the demo preview at 1,440, 1,280 and 1,101 px (columns line up, nothing overflows) and below 1,100 px (the
stacked rows as before); frontend tests and the production build pass.

- **Changed** Today's triage rows share one set of columns (CSS subgrid), each as wide as its widest cell on the page and
  no wider, so the reason gets the room and fits on one line on a desktop screen; rows are a little less tall (padding
  9 px instead of 12 px). Browsers without subgrid keep the old fixed columns.
- **Changed** "Escalation list (CSV)" moved from its own row above the ring into the triage heading, beside "All hand
  checks" (shown only when there are critical orders, as before).

## 2026-11-27 (Shipping: FedEx's own tracking, so FedEx acknowledgement can be checked)

Owner request 2026-11-27: use the FedEx tracking API on the Shipping dashboard so the FedEx orders' acknowledgement can
be checked; plan approved the same day. Why: on 27 Nov the board had 2,097 FedEx parcels (151 open), only 627 with any
carrier scan, and every "delivered" was Shopify's word. Verified: 21 new unit tests and all 136 shipping tests pass
(the full suite: 994 passed, 11 Creative tests fail on this computer's `.env` demo setting, unrelated), the 9 Shipping
demo tests pass; ruff and mypy --strict clean on the new Python; in the browser against the live board (FedEx "not set
up" line, the order drawer with and without FedEx data, the FedEx lines shown with sample data injected in the browser
only). The owner ran `118_fedex_tracking.sql` and added keys to the local `.env` the same day; they are FedEx **test
(sandbox)** keys, which FedEx's production server refuses ("Sandbox credentials not allowed"). Against FedEx's test
server sign-in, tracking and reading the answers worked (FedEx's canned sample parcels, nothing saved). That run showed
FedEx can send only the delivery scan, so the "received" place now falls back to FedEx's origin site instead of the
delivery city, and test keys now get their own plain message. **Not yet run on real parcels**: needs production keys.

- **Added** `shipping/fedex.py`: every hour (`FEDEX_CHECK_MINUTES`, default 60) Flowmerce asks the FedEx Track API about
  every open FedEx parcel on the board (not delivered by any evidence, inside the 120-day window), 30 numbers per
  request, and saves FedEx's answer per tracking number in `ops.fedex_tracking` (new `db/central/118_fedex_tracking.sql`).
  Each check is logged in `ops.sync_runs` (source `fedex`, kind `poll`); two checks never run at once. A parcel FedEx
  calls delivered is not asked about again. No signer name or address is kept; the keys stay in `.env`.
- **Added** Acknowledgement: a FedEx parcel is "received by FedEx" from its pickup / tender time or first scan after the
  label (with the time and city), "not received by FedEx: label created" while FedEx only has the label, or "FedEx does
  not know this tracking number". The order drawer shows it with FedEx's status, place, expected date, exception reason
  and service, and FedEx's own scans as the tracking history.
- **Changed** On the board FedEx's answer wins over Shopify's for FedEx parcels (status, newest physical scan, delivery
  time, expected date), as Amazon's already does for MCF parcels; nothing undoes a delivery. A FedEx "delivered" takes
  the order off every list (delivered by any evidence).
- **Changed** Invalid tracking also holds, after the same 3 grace days and only with no carrier scan anywhere: a FedEx
  number FedEx does not know (new check type "FedEx doesn't know the number", next step Fix tracking in Shopify) and a
  label FedEx never received the parcel for, or a cancelled FedEx shipment ("Not received by FedEx", next step Check
  with FedEx). A number FedEx does not know but that has scans is left alone (FedEx clears old history).
- **Added** `POST /api/shipping/fedex/check` ("Check FedEx now" on the Data source card, audited) and a FedEx line on that
  card: set up or not, last and next check, and how many open FedEx parcels FedEx has received, has only the label for,
  or does not know.
- **Setup** `FEDEX_API_KEY`, `FEDEX_SECRET_KEY` (production keys of a FedEx Developer project with the Track API), optional
  `FEDEX_CHECK_MINUTES`, `FEDEX_API_URL` (FedEx's sandbox only), `FEDEX_TIMEOUT_SECONDS`; see `docs/development/setup.md`.

## 2026-11-27 (Home: the CEO dashboard, layout "A · Bento"; one colour theme for every dashboard)

Owner requests 2026-11-27: Home showed only sales; it should show what is going on in the business for the CEO, with
the Meta and Google Ads figures of both brands; no headline sentence and no recommendations; one dashboard that adds
both brands on All and shows one brand on Ridhi or CPC; the CRO Overview's colours on every dashboard; and, after a
first version copied the CRO Overview too closely, three researched layouts to choose from
(`design-mockups/home-ceo/`: A Bento, B Briefing, C Chart first). The owner chose **A · Bento**. Verified on demo data
only: frontend tests 131 passed (4 Home tests), CRO and Ads unit tests 242 passed (14 new), ruff and mypy --strict
clean on the changed Python, production build passes, and in the browser (All, Ridhi and CPC on every period).
Checked on the live site the same day: All, Ridhi and CPC load on every period, and both stores' orders, sales,
visits and ad spend add up to the All figures. Creative Strategist has no demo data, so its new colours were not seen.

- **Changed** Home is the Bento dashboard, the same for All, Ridhi and CPC, with a period switch (Today, Yesterday,
  7 days, 30 days, Month to date) against the period before: a large Sales tile (total sales, the days drawn against
  the days before, net / returns / discounts), Orders, Average order, Conversion (on the last 28 days' usual band) and
  Visits tiles, a wide Ads tile (ad spend and its Meta / Google split, sales per $1 of ads on the cut back / hold /
  grow zones with the target, ad cost per order), the brands' share of sales (one brand: Meta's and Google's share of
  the ad spend), the month's goal and pace, and a row of operations figures (delivery problems, on time, decisions
  waiting, data freshness). Figures only; the to-do list, content pipeline, blog clicks, brand report and automation
  runs stay under "Show more".
- **Added** `GET /api/cro/home-period?brand=&period=` (`cro/company.py`): one store's CRO figures for the period, or
  both stores added together: orders, sales, visits, checkouts and monthly goals are added; conversion, average order
  and revenue per visit are worked out again from the sums (never averaged); too-early is judged on the totals; only
  days both stores have reached are shown. Also the sales chart (at least 14 days, with the days before), the daily
  figures, each brand's share of sales and the month's goal. Demo answer too; the demo stores have sample monthly goals
  (demo data version 6).
- **Added** `GET /api/ads/company` also returns `platforms`: each platform's spend over both brands and its share (spend
  can be added; what a platform claims as sales, and its ROAS, stays per brand). Demo answer too.
- **Changed** One colour theme for every dashboard, taken from the CRO Overview (`--theme-*` in `globals.css`): sage
  green good, amber usual, salmon below usual (with stronger steps for thin lines), navy for the figure in focus and its
  light blue for the rest. Moved onto it: the Ads Overview (spend call stripes and dot, cut back / hold / grow meter,
  goal ring and bars, charts and sparklines, funnel and drop-off bars), SEO & Blog's ring and meters, Creative
  Strategist's tiles and charts, Shipping's age-band ring, and Home. Text keeps the darker green / brown / red inks.
  Shipping's other charts followed the same day (`views/Shipping.jsx`): the on-time bar (green / amber / salmon), the
  delivery-time bars and the delivered-by-week bars (light blue, the latest week navy), and the Analytics tab's two line
  charts, which had been given no colour and so drew no line at all (now navy).

- **Fixed** (found on the live site the same day) On Today, the Ads tile compared the ad accounts' day, which runs ahead
  of the stores' day ($1,711 spent by 03:30 store time against $199 of sales), with the whole day before, so sales per
  $1 of ads showed 0.12 (down 94%) and ad cost per order $570 (up 1,000%). Today now shows the ad spend so far without a
  change; both ratios, and each brand's sales per $1 of ads on All, are for complete days only, like Conversion and
  Visits. The monthly goal tile's empty state reads "Not every store has a monthly sales goal yet" (one brand: "No
  monthly sales goal set for this store yet").

## 2026-11-27 (Ads: "All" in the top bar shows both brands together)

Owner report 2026-11-27 (screen recording): on the Ads page "All" and "Ridhi" showed the same figures, because Ads
showed one brand at a time and quietly fell back to Ridhi. Owner decision: both brands combined. Verified: Ads tests 85
passed, demo tests (Ads 19), frontend tests 127 passed, and in the browser on demo and real data (20 to 26 Nov: company
ad spend $30,842 = Ridhi $22,461 + CPC $8,381, store sales $54,011, company MER 1.75 against 2.05 the week before).

- **Added** The company view on the Ads Overview (top bar on All, page switch "Both", the default there): company ad
  spend (Meta and Google, both brands), both stores' sales, company MER and ad cost per order with their change and
  trend; one card per brand with its own spend call, spend, sales, MER, share of company spend, Meta / Google split and
  daily goal, and "Open" to go to that brand; the days, with each brand's MER. `GET /api/ads/company` (and the demo).
- **Changed** Only spend, store sales and orders are added across brands; platform-claimed sales, ROAS, rules and goals
  stay per brand. Campaigns, Creatives, Funnel, Actions and the other tabs stay one brand at a time (Ridhi / CPC).

## 2026-11-27 (Ads phase 3: Google Ads next to Meta)

Owner request 2026-11-27: start phase 3 (Google Ads). Read-only checks of the Google login on 27 Nov: it reaches Ridhi's
account (135-111-7947, USD, India time) without a developer token, a second unused "Ridhi Block Print" account, a manager
account with no accounts under it, and one closed account; **no Cotton Print Club account**. Ridhi, 20 to 26 Nov: $854.43
spent, 56.8 purchases worth $7,105.64; the new client reproduces those figures exactly. Verified: Ads tests 83 passed
(25 new, no network), ruff and mypy clean on Ads, frontend tests 126 passed, a production build. Verified on
real data after the owner ran `db/central/117_ads_google.sql`: the first Ridhi read (30 Aug to 27 Nov, 7,465 rows,
49 s) stores $854.44 / 56.8 purchases / $7,105.64 for 20 to 26 Nov, and the Overview, Campaigns and Search terms tabs
show it (86% of Google's claimed sales came from brand search, on $104 of $854).

- **Added** `modules/ads/google_ads.py`: a read-only Google Ads API client (v26, REST): account, campaigns, and daily
  figures per campaign, ad or asset group, search term, keyword and product. Purchases are Google's primary purchase
  conversions; the "Ridhi Shopify (web) click" action (filed as a purchase, worth $1) and the secondary web purchase tag
  (the same orders again) are left out.
- **Added** `modules/ads/google_sync.py` and `db/central/117_ads_google.sql` (`ads.g_campaigns`, `ads.g_daily`, functions
  g_replace, g_days, g_sum): the hourly job reads each brand's Google account after its Meta account, 90 days on the
  first run, 28 days nightly, 3 days otherwise.
- **Changed** Overview: "All" adds Google spend to Meta's; MER, cost per order, the goal's spend and the spend call use
  both. Meta and Google each keep their own ROAS (claimed sales are never added together). The spend call waits until
  both accounts are read to the range's end.
- **Changed** Campaigns, Funnel and Search terms show Google: campaign type (Performance Max, Search, Display, ...), brand
  search marked, ad groups and asset groups under each campaign; Google's impressions, clicks and purchases; keywords,
  search terms and products with the share of Google's sales that came from brand search.
- **Changed** A brand without a Google account says so calmly (which `.env` line is missing, or that the first read has not
  finished) instead of a red "could not load" box. "All" still works with Meta only.
- **Fixed** The background job brought the next round forward (5 minutes) after any failure, re-reading every account;
  failures that waiting does not fix (no access, closed account, refused sign-in) now wait for the normal round, and
  missing Google tables are a calm "waiting", so Meta's hourly allowance is not spent on retries.

## 2026-11-25 (Hosted copy: sign-in through Supabase Auth)

Owner request 2026-11-25, after the handover for the ERP's Supabase project (schema `flowmerce`, publishable key only):
build sign-in on that design. Verified: the Python suite (848, 28 new in `test_supabase_identity.py`), frontend tests
(114, 1 new), `next build` in hosted mode, and a hosted-mode copy on this computer signing in against the real project
with the supplied login, read-only (11 checks: wrong password refused, owner key refused, sign-in, who is signed in, no
token in any answer, people list from Supabase, people cannot be added here, sign-out), plus the Team page in the
browser. Not checked: a viewer or a restricted person on the real project (the supplied login is an admin), changing a
password on the real project, the Docker image, and the live Render workspace.

- **Architecture** [ADR 0012](docs/decisions/0012-supabase-sign-in.md): with `FLOWMERCE_SUPABASE_URL` and
  `FLOWMERCE_SUPABASE_KEY` set, Supabase Auth checks the password and `flowmerce.my_access` says what the person may
  open. Their tokens stay on the server, encrypted. Access is read again at most once a minute.
- **Added** `modules/seo/identity.py`: Supabase sign-in, token renewal, sign-out, password change, `my_access`, the
  member list, and the `identity_sessions` table.
- **Added** Role "viewer" (looks, changes nothing). Supabase roles map to Flowmerce permissions: owner and admin to
  Admin, manager and editor to SEO Manager, viewer to Viewer. A viewer's changing request is refused on every route.
- **Added** Sections: the menu shows only the modules a person was given, and the Shipping and CRO APIs refuse a
  person without that section. The brand switch offers only the person's stores.
- **Changed** Settings → Team is a read-only list from Supabase in this mode; adding or changing people in Flowmerce
  answers 409. The owner key signs nobody in.
- **Changed** `is_role` accepts only the three roles the local `users` table allows.
- **Added** Dependency `cryptography` (seals the stored tokens).
- **Not done** Shipping, CRO and SEO & Blog still read their earlier data sources; see the ADR's "Not done here".

## 2026-11-25 (Creative Strategist: Claude writes the creative)

Owner request 2026-11-25, from a product spec the owner shared (purpose, what it monitors, main outputs). Read against
the repository's own handoff (section 3.4) first: the spec is more concrete than the handoff and adds product context,
UGC scripts, carousels, Reels and Stories, and fresh variations from winning concepts. This change covers the output
half. Verified: the Python suite (876 tests, 24 new, all passing), ruff on every new file, `mypy --strict` with no
error in either new module, the route tests through the real application, and **three calls to the live Claude API**
with the owner's approval (two billed, $0.65 in total on a $3.00 daily limit). The third produced four concepts across
the funnel, every field filled, a 63-word summary and a 31-word caveat, with the brand guide's own forbidden claims
("thread count", "women artisans", "exotic, ethnic or tribal") appearing in each concept's do-not-say list and the
offer stated only on the bottom-of-funnel concept, citing the published store policy. **Not verified:** the live read
path from a real ad account, since the figures Claude saw were the samples.

- **Added** `modules/creative/prompts.py`: the two asks and their JSON schemas. A **creative pack** gives 3-5 concepts,
  each with a hook, two or three alternative hooks, the angle and the figures behind it, a static ad, a 3-5 frame
  carousel, a 15-30 second Reel shot list, a UGC creator brief with the claims it must not make, and a one-variable
  test. **Variations** rework one concept that already performs, changing a single variable.
- **Added** `modules/creative/generate.py`: the call itself, in a background thread like CRO's action plan, with the
  answer cleaned before it is stored (an unknown enum, a wrong type or a missing object becomes a safe default, never
  invented text) and one pack kept per store in `app_settings`.
- **Fixed** The output schema asked for content that structured outputs cannot enforce. The first live call obeyed
  the schema and still returned one concept with an empty Reel shot list, no UGC talking points and no test variants,
  because `required` is satisfied by an empty array; adding `minItems: 3` then had the second call refused outright
  ("For 'array' type, 'minItems' values other than 0 or 1 are not supported"). Structured outputs accept `minItems` of
  0 or 1 and no `maxItems` at all, so every array now carries `minItems: 1` (which does force content), the counts are
  stated as hard rules in the prompt, and the ceilings are applied in `clean_pack`. A test walks both schemas and
  fails on any array constraint the API would refuse, so this costs no further round trips to discover.
- **Added** Routes `GET /api/creative/pack` (reads, never spends), `POST /api/creative/pack` (asks Claude in the
  background) and `POST /api/creative/variations` (answers in the request, stores nothing). Both writes are audited.
- **Added** `ai_budget.ESTIMATE_USD` entries `creative_pack` (0.60) and `creative_variations` (0.20), so the existing
  daily Claude limit refuses a request that does not fit before anything is sent.
- **Changed** Only a brand's voice and claims files are sent to Claude, capped at 30,000 characters. Ridhi's full
  knowledge set is about 195,000 characters; the master brief and the AEO playbook say little about ad copy and would
  cost more per call than the answer is worth.
- **Fixed** The samples broke the brand guide, which the first live call flagged: "Flat 50% off" exceeds the guide's
  "up to 40% off", "free shipping over 1999" contradicts free standard shipping on all orders, the copy was in Hindi
  for a brand whose guide sets US customers aged 35-70, and the figures were in rupees for stores that sell in USD.
  All four are corrected. In dollars a $1,000 spend floor is a real bar for a brand of this size, so several sample
  groups are now honestly marked "too early to judge" instead of all being judged.
- **Fixed** The sample figures and concepts now talk about tablecloths and pillow covers. Read from Shopify on
  2026-11-25: Ridhi has 1,045 products (196 tablecloths, 88 pillow covers, placemats, napkins, runners) and Cotton
  Print Club 493. The samples written earlier that day were about clothing, which made the page look like it belonged
  to another shop.
- **Architecture** The spec's "product, print, color, category and season" is **not built**, because the data is not
  there to build it on. Read-only from Shopify on 2026-11-25: `productType` is empty on 569 of Ridhi's 1,045 products
  and 361 of CPC's 493, and is inconsistently cased where it is set ("quilt" beside "Pillow Cover"); colour and print
  appear only inside the product title, where the most common opening words are "Block", "Hand", "Cotton" and
  "Ruffle", so a first-word rule would not find a colour; the only variant option is Size; and season is recorded
  nowhere, since tags such as "Thanksgiving Table Cover" sit on 58 of any 60 products and so carry no information.
  Season would have to be derived from sales history instead. Left with the owner: whether the team will fill in
  category and colour in Shopify, or whether Flowmerce should guess from the title and label the guess as one.
- **Architecture** No AI output is written to Supabase. A pack lives in the local `app_settings` table like CRO's
  plan; saving a concept to `creative.concept` waits until `116_creative.sql` has actually been run.

## 2026-11-25 (Ads and Creative Strategist: read-only foundation, demo mode)

Owner request 2026-11-25: build the AI-powered marketing intelligence tool, starting with what can be done before the
manager hands over the Meta and Google Ads credentials. Read-only throughout: nothing in this change creates, pauses
or alters an ad, a budget or a campaign, and the Meta write scope (`ads_management`) is deliberately not asked for.
Verified: the Python suite (852 tests, 63 new, all passing), ruff on every new file, `mypy --strict` with no error in
either new module, the eight route tests that drive the real application, and the local app itself: the API was started on 127.0.0.1 and every new route answered 200 with demo figures, checked from the terminal and from /api/docs in a browser. **Not verified:** nothing has been run
against a live Meta or Google Ads account, and neither new SQL file has been run in Supabase, so the live read path
is written but untested. The pre-existing `mypy` findings in `modules/shipping/` and the project-wide ruff findings
in legacy files are unchanged.

- **Added** `db/central/115_ads.sql`: schema `ads` with `ad_account`, `campaign`, `ad_group`, `ad` (keeping the ad's
  own headline and body, which Creative Strategist reads), `daily_metric` (one row per day per entity, with the
  platform's own purchase figures), `sync_state`, the `begin_sync`/`end_sync` lock pair modelled on CRO's, and the
  `v_ad_daily` view. RLS on with no policies, service_role only, like 080 and 112.
- **Added** `db/central/116_creative.sql`: schema `creative` with `insight`, `concept`, `brief` and `test`, plus
  `delete_concept` and `delete_test`. A brief cannot leave draft without a recorded approver, and a test cannot be
  concluded without a learning, because the loop depends on that learning.
- **Added** `src/flowmerce/modules/ads/`: credentials read per store from `.env`, a Meta Marketing API client (pinned
  Graph version, cursor paging, insights with `time_increment=1`, purchases read as `omni_purchase` falling back to
  `purchase`, and the `x-fb-ads-insights-throttle` header read so a sync can slow down), a Google Ads REST client
  (refresh-token exchange with an in-memory access token, `googleAds:searchStream`, `listAccessibleCustomers`, GAQL
  reads, micros converted to currency), a connection status that calls no platform, and a per-platform spend and
  performance summary. Routes `/api/ads/status` and `/api/ads/summary`.
- **Added** `src/flowmerce/modules/creative/`: grouping of ad-level figures by creative format, by hook (the first six
  words of the ad's copy, normalised so the same opening groups together) and by platform, with CTR, ROAS, CPA, hook
  rate and hold rate, and a best/worst/median comparison that ignores groups with too little data. Briefs are written
  by rule for now, not by a model. Routes `/api/creative/insights`, `/concepts` and `/concepts/{id}/brief`.
- **Added** `scripts/ads_check_access.py`: a read-only check to run once the credentials arrive. It lists what is
  missing, which accounts the credentials can see, and the recent spend. It prints no token, secret or URL.
- **Fixed** Hook rate is left empty for a group with no video views at all (an image or a search ad)
  instead of being reported as 0%. Found by running the local app on 2026-11-25: a flat 0% put still
  images into the "best and worst video opening" comparison, where they came last by definition. A
  hook-rate comparison now weighs only the formats that actually have video.
- **Added** Demo mode for both modules: while no ad account is connected, every answer is built from fixed sample
  figures and carries `"source": "demo"`, so the pages can be built and reviewed first. `DEMO_MODE=true` forces it on
  and `ADS_DEMO=false` cannot defeat it.
- **Changed** `modules/seo/app.py` mounts the two new routers the way Shipping and CRO are mounted: if either module
  fails to import, the others still start. Because that makes a broken module silent, the route tests drive the real
  application to prove both are actually mounted.
- **Changed** `pyproject.toml`: ruff's test-only ignores now include `S105`/`S106`, since the API client tests hand
  the clients obviously fake tokens ("test-token", "client-secret"); a real credential in a test would be the bug.
- **Architecture** Google Ads developer tokens were sunset on 2026-09-09 and API access now follows the Google Cloud
  project that issued the OAuth credentials. The header is accepted but ignored today and Google says it will be
  rejected in a future major version, so the client never sends one. What matters instead is the project's access
  level: at Test level a production account cannot be read at all, and the API answers
  `CLOUD_PROJECT_NOT_APPROVED_FOR_PRODUCTION`. This replaces the developer-token plan in
  `docs/02-connectors-and-apis.md` section 3.2 and is the open roadmap item B7 ("Google Ads developer token level")
  in a new form: the question is now which access level the Cloud project holds.
- **Architecture** Both ad APIs are called over REST with `httpx`, already a project dependency. Google's official
  `google-ads` package would be a new dependency, which the project rules require the owner to approve first.

## 2026-11-24 (Hosted copy: each person signs in with their own account)

Owner request 2026-11-24: separate logins for each team member; everyone can open every section; the admin creates
accounts and hands over the password. Verified: the Python suite (820, 31 new in `test_hosted_auth.py`), frontend tests
(113, 8 new), `next build` in hosted and local mode, the local smoke test (`ci_smoke.py --web`), the hosted probe (23
checks) against a hosted-mode copy on this computer with an empty database, and in the browser: sign-in, Team page,
adding a person, a reviewer's menu, and an ended session returning to sign-in. Not checked: the Docker image (no Docker
on this computer; the CI job "Hosted container" covers it) and the live Render workspace.

- **Architecture** [ADR 0011](docs/decisions/0011-hosted-team-sign-in.md): on the hosted copy the Python API decides who
  is signed in. Every `/api` call acts as the person whose session it carries, with their role; the Next.js middleware
  stays the public gate and hands sign-in to the API. Local operator mode and the demo are unchanged. No database change.
- **Added** Settings → Team (administrators, hosted copy only): add a person with a generated password shown once,
  edit name, email and role, reset a password, deactivate and reactivate. Deactivating, resetting or changing a role
  signs that person out at once.
- **Added** Account menu on the hosted copy: the signed-in person's name and role, Change password (their other
  devices are signed out) and Sign out.
- **Added** The owner key: `admin` with `FLOWMERCE_LOGIN_PASSWORD` signs in as the first administrator. It is the first
  way in and the way back in; changing it in Render signs everyone out once.
- **Changed** The sign-in page asks for an email. Wrong passwords pause sign-in per person (8 from one address, 20 from
  any) instead of pausing everyone behind one address after 5. Sign-ins, failed sign-ins for real accounts, sign-outs
  and password changes are in the audit log under the person's own name.
- **Changed** `PATCH /api/users/{id}` can correct an email, checks a new password before changing anything, and keeps
  an administrator's own session when they edit their own name or email.
- **Changed** `scripts/hosted_probe.py` also checks that a person signs in as themselves, that a role is enforced, that
  a browser cannot call the sign-in API or pose as the server, and that deactivating signs a person out
  (`--gate-only` leaves those out).
- **Removed** `frontend/src/views/Users.jsx` (unmounted read-only list), replaced by `views/Team.jsx`.

## 2026-11-24 (Ads pages about twice as fast; repeat visits instant; Home asks for sales once)

Owner request 2026-11-24: test the loading speed of every page, newly built ones especially, then speed up Ads. Measured
on a production build with real data: every page outside Ads was ready in 0.2-1.5 s; the Ads tabs took 1.5-4.7 s
because each answer made 2-10 Supabase round trips one after another, at 0.3-0.9 s each. Verified: Python suite (872
passed, 3 new Ads tests), ruff and mypy clean on Ads, frontend tests (121 passed), Ads answers timed against the real
database, and Home in the browser (production build).

- **Changed** Ads answers are kept 5 minutes (at most 24, a few MB; `ads/data.py answer`), cleared by every change (rules,
  rupee rate, marked suggestions) and every Meta read: repeat visits went from 0.7-2.8 s to instant.
- **Changed** Ads reads that do not depend on each other go out at the same time (account and rules; Meta days, store
  days, newest saved day and rate; the campaign, ad set and ad lists; ads and marks), and the account, rules, rupee
  rate and newest saved day are kept 5 minutes. First visit after a Meta read: Overview tab 4.7 s to 2.2 s (Ridhi) and
  3.0 s to 1.5 s (CPC), its figures in about 0.8 s; other tabs 0.4-1.3 s (were 1.5-2.5 s).
- **Fixed** Home asked `/api/cro/home` twice: the sales card was built in a different place while Home loaded, so it was
  built again (and fetched again) when Home arrived. It now keeps its place; Home is ready in 0.2-0.4 s (was 1.3 s).

## 2026-11-24 (Ads: the Overview redesigned for directors and heads of department)

Owner request 2026-11-24: drop the small lines under the figures, make the change and "was" values readable at a glance,
make the page less plain (like the CRO Overview), make the $20,000 goal editable and eye-catching, explain the scaling
gate, and lead with what helps plan today's work. Verified: Ads Python tests (58 passed), ruff and mypy clean, frontend
tests (121 passed), and in the browser on demo data (1440 wide and tablet, no sideways scroll, no console errors, the goal
edited and saved) and on real data from the local backend (Ridhi).

- **Changed** The Overview opens with "Today's plan": the spend call in plain words ("Cut ad spend by about 15%", "Keep
  total spend steady", "Room to spend up to 20% more"), today's daily spend against the suggested one, a meter of store
  sales per $1 of ads with the 3-day and 7-day figures on the cut back / hold / grow zones, and the top 4 open suggestions
  from the Actions tab. It replaces the "scaling gate" panel (`components/adsOverview.jsx`, new).
- **Changed** Four headline figures (ad spend, store sales, MER, Meta ROAS) in large type with a coloured change chip, the
  earlier value in bold and a 14-day sparkline; four smaller ones under them. Definitions moved into the (i) tooltips.
- **Changed** The daily sales goal is an animated ring and bar, edited in place ("Change goal", saved to the Rules), with
  what is still missing, the spend now, the spend the goal needs, and the last 7 days as columns against the goal line.
- **Changed** The last 14 days use the CRO day tiles (sales, MER, coloured bar; click a day to open it).
- **Fixed** A missing MER (Meta days not saved yet) no longer reads as "cut back": the gate says "No spend call yet"
  (`state: "unknown"`) when either figure is missing or the last days' ad spend is not all saved. `GET /api/ads/overview`
  also returns `meta_saved_to`, and the plan says so when Meta's figures stop before the range ends.
- **Removed** `GatePanel`, `DayStrip` and `GoalBar` from `components/ads.jsx` (replaced by the above).

## 2026-11-24 (Calendars: any month and year, scrolling between months; the overview's calendar is interactive)

Owner request 2026-11-24: the calendar should move to any month and year, show that month's events and let you schedule
there, like a full calendar; the SEO & Blog overview's calendar should be interactive, not static. Verified: the Python
suite (869 passed, with 2 new API tests), the frontend tests (121 passed), a production build, and in the browser (demo,
1920 x 945): the month picker jumps to March next year with its events, one scroll over the month moves exactly one
month without scrolling the page, and clicking a day on the overview shows its blogs with Open and Cancel.

- **Added** Month navigation on both calendars (`components/calendar.jsx`): arrows, the month name as a button that opens
  a year with its twelve months (any year), Today, PageUp / PageDown, and the mouse wheel or trackpad over the calendar
  (one month per scroll).
- **Changed** The overview's blog calendar is interactive: any month, click a day to see its events and blogs beside the
  month (status, message, quality, Open article, Cancel / Stop), and "Blog on a day" / "Blog on this day" open the same
  form as the Content calendar.
- **Changed** `GET /api/calendar` also returns the blog slots in its range (`slots`) and `today`, so a far month shows
  the blogs put on it. The Content calendar reads them from there.
- **Added** The demo answers `GET /api/calendar` (built-in events for any year, the demo's blogs and tasks), so the
  Content calendar and the overview's calendar work in the demo too.

## 2026-11-24 (Every module: no tab strips on pages; a stronger sidebar)

Owner request 2026-11-24: remove the tab bar under each module's title (the left sidebar already has those pages), and
make the sidebar show the modules as important. Verified: the frontend tests (120 passed, with new ones for the menu),
a production build, and in the browser (demo): CRO, Ads, Shipping, Topics / Keywords and the SEO & traffic pages, with no
console errors. The Ads session (editing Ads.jsx, Cro.jsx and globals.css at the same time) agreed the edits first.

- **Removed** The tab strips on Shipping, Conversion (CRO), Ads, Topics & keywords and SEO & traffic. The sidebar is the
  way between them; each page's title now names the tab on screen, under the module's name (`lib/routes.mjs tabLabel`).
  The article editor keeps its Edit / Preview / Review / Publishing tabs (they belong to one article).
- **Changed** Topics, Keywords, Search Console, GA4 traffic and Traffic by article are their own entries under SEO & Blog
  → Advanced (they were tabs). A page's first listed tab is its default (`defaultTab`), so links stay short.
- **Changed** The sidebar: each module has its own colour (from the logo's threads: SEO & Blog coral, Shipping blue,
  CRO green, Ads purple), a colour tile with its icon, its name and a one-line description; the open module is a tinted
  panel holding its pages, with a rail and a raised pill for the page on screen; counts sit on the module's tile; Home
  is drawn the same way and the modules sit under a "Modules" heading. Sidebar 260 px wide.

## 2026-11-24 (SEO & Blog: put a topic on a day; the content calendar on one screen)

Owner requests 2026-11-24: (1) the calendar should fit on one page; (2) the calendar should take topics for a day, and
Flowmerce should draft the blog and do everything else by itself, publishing it on that day. Owner decision (asked): the
written blog still waits for one click (Authorize) before it goes to Shopify; nothing is published unread.
Verified: the full Python suite (859 passed) and the frontend tests (111 passed); in the browser on a throwaway copy of
this computer's database with no API keys, at 1920 x 945: the month, the side panel and the List view fit the window
exactly, and a topic put on 3 Dec shows on the calendar ("Claude writes it on 28 Nov") and in the Blog pipeline.

- **Added** "Blog on a day" (`POST /api/blog/slots`; calendar header, a day's panel, "Blog for this" on an event, and
  "Put on a day…" on a topic in the Blog pipeline): a new or existing topic and a go-live day. Flowmerce writes it 5 days
  before (at once if sooner) with the automatic blog chain (draft, images, quality check, one revision, approval) and
  makes a publish request for 10:00 that day, waiting for Authorize. It runs even while automatic blogs are switched off,
  but waits while automation is paused for the brand. A topic already written by hand is put forward for the day instead.
  One blog per brand per day; a planned automatic blog on that day becomes the topic's blog.
- **Changed** The content calendar fits the window: the day cells share the height left on screen, the "Next 14 days"
  strip is gone, the side panel has tabs (This day, Coming up, Claude limit) and scrolls inside itself, and the schedule
  table is the "List" view.
- **Architecture** `auto_blogs.topic_id` is added by `db.EXTRA_COLUMNS` (added once if missing) instead of a numbered
  migration, so it does not depend on the image-prompt migrations that are not committed yet.
- **Fixed** Tests no longer read the developer's `ALLOW_LIVE_PUBLISH` from `.env` (`tests/fixtures/seo.py` sets it off);
  switching live publishing on in `.env` had made 4 SEO tests fail.

## 2026-11-24 (Ads and CRO: Shopify-style date picker and "Compare to")

Owner request 2026-11-24: the Ads page should filter dates like the CRO picker built on the `worktree-team-logins`
branch (commit 7ad11ee), with a real comparison choice instead of a single on/off box. The owner chose to bring that
picker over and share it. Only its date-picker parts were brought over (the same commit's other CRO changes, the
removed "What to do next" card, sentences under the conversion rate and landing-page countries, stay on the branch, and
it also needs earlier unmerged CRO commits). Verified: frontend tests 119 passed, CRO tests 130 and Ads tests 58
passed, ruff and mypy --strict on both modules, and in the browser on real data (CPC): picking Last 30 days and
"Previous year (match day of week)" changes the address and the requests; CRO opens with the picker, older links
(`?r=last7`) still work, no console errors.

- **Added** `frontend/src/components/croDates.jsx` and `tests/cro-dates.test.mjs` (from the branch, unchanged): the
  date picker (Today, Yesterday, Last..., Period to date, Black Friday Cyber Monday, Quarters, Custom range; two-month
  calendar; Apply) and "Compare to" (Previous period, Previous year, Previous year (match day of week), Custom, No
  comparison). Its styles are appended to `app/globals.css`.
- **Changed** CRO: `lib/cro.js`, `components/cro.jsx`, `modules/cro/periods.py`, `service.py`, `api.py` and
  `tests/unit/cro/test_ranges.py` as on the branch; `views/Cro.jsx` and `demo/modules/cro.js` take only the range and
  comparison parts.
- **Changed** Ads: the range bar is the same picker; every range tab compares (the Campaigns and Creatives "before"
  columns follow it); `/api/ads/*` take `compare` = previous, previous_year, previous_year_dow, custom (`cfrom=`) or
  none; a range may end today (still running); a comparison before the first loaded day says so.

## 2026-11-24 (Ads module, phase 2: Meta data, database and routes; not yet run live)

Owner approved phase 2 of `docs/plans/ads-module.md` on 2026-11-24. Verified: the 48 new Ads unit tests and the full
Python suite (848 passed; 4 SEO tests about the live-publishing switch fail, not related to Ads), ruff and mypy
--strict on the new module, and read-only runs against both real Meta accounts: the sync and every page answer worked
on real Meta data and real `cro.orders`, with schema `ads` stood in by an in-memory copy (nothing was written). Ridhi's
17-23 Oct added up from ad-level rows reproduces the Daily sheet (spend Rs 1,982,437.52, 297 purchases, 14,665 page
views, 1,824 carts, 591 checkouts). Not done: `115_ads.sql` has not been run (no local PostgreSQL to run it on first).

- **Added** `src/flowmerce/modules/ads/`: read-only Meta client, hourly background sync into schema `ads` (90 days
  first, 28 days nightly, 3 days otherwise), the rules, and `/api/ads/*` (settings, overview, campaigns, creatives,
  funnel, gap, actions, rules, sync) answering the `/ads` screens with real figures. Google Ads answers "not connected
  yet" (phase 3); "All" uses Meta spend only and says so.
- **Added** `db/central/115_ads.sql` (+ rollback): schema `ads`. Store sales are orders as placed from `cro.orders`, by
  the store's day in Shopify's time zone (New York for Ridhi, Phoenix for CPC); `ops.stores.timezone` says Los Angeles
  for both and is not used.
- **Added** ADR 0011 (how ad data is read and kept).
- **Changed** `modules/seo/app.py`: mounts `/api/ads` and starts the Ads background job, like Shipping and CRO.
- **Changed** from the plan: the Funnel's second step is link clicks (the Daily sheet's funnel), not outbound clicks;
  video length is not read (Meta refuses it to an `ads_read` token).
- **Changed** after the first live reads (same day): Meta requests are retried 3 times with pauses after a network
  failure (5, 15, 45 s; a connection that does not open in 15 s counts as failed); the background job tries again
  after 5 minutes when an account failed or was locked, instead of waiting the full hour; a first load stopped
  part-way keeps what it saved when that reaches into the last 28 days; the Overview says how far Meta figures are
  saved when that is short of the chosen days. Owner approved two screen fixes in `views/Ads.jsx`: long real
  ad and campaign names end in "..." (full name on hover) so tables fit their card, and the ad detail no longer
  prints a video length Meta does not give. Checked on real data for both brands; the backend changes apply after
  the next restart.

## 2026-11-24 (Ads module, phase 1: the screens, on sample numbers)

Owner approved phase 1 of `docs/plans/ads-module.md` on 2026-11-24: the Ads screens, run on sample numbers before the
live Meta and Google data is connected. Verified: the frontend tests (110 passed: 93 before, 17 new), the frontend
JavaScript-only check, and in the browser on the demo copy: every tab for both brands and all three platform choices,
expanding campaigns and ads, marking a suggestion done, saving the rules, a layout check of each tab for sections that
end unevenly or tables wider than their card, and phone width. Not done: no backend, database table or live data; with
real data the page says Ads is not connected yet.

- **Added** Ads (`/ads`, sidebar "Ads"): Meta and Google Ads next to the store's own sales, one brand at a time, with a
  platform switch (All / Meta / Google) and any date range of complete days with its comparison, all kept in the
  address. Tabs: Overview (spend, store sales, MER on all ad spend, orders, each platform's ROAS, ad cost per store
  order, the scaling gate, the road to the daily sales goal, days coloured by MER, Meta and Google side by side),
  Campaigns (CBO health with the budget call; every campaign with its ad sets), Creatives (Meta: every ad's verdict
  and reason, 3-day / lifetime ROAS, CTR, cart rate, hook and video drop-off, weakest step; new ads, tests and the
  winners bench), Funnel, Actions (rule-based suggestions the team marks done or skipped, with a history), and under
  Advanced: Search terms (Google), ABO to CBO gap (Meta) and Rules (every threshold, the rupee rate, the daily goal and
  the bulk-order limit, per brand). Read-only toward the ad accounts.
- **Added** Sample data for every `/api/ads/*` route (`frontend/src/demo/modules/ads.js`): invented "Demo" accounts,
  campaigns and ads, no real account names or figures. The demo's browser snapshot version is now 5.

## 2026-11-24 (SEO & Blog: drafts stay in Flowmerce, one Blog pipeline page, stop and cancel Claude, no empty space)

Owner requests 2026-11-24: (1) a way to pause "Write a blog", or an explanation of what it does; (2) the blog steps are
spread over several pages (topic in one, draft in another, and a drafted blog could not be found or scheduled); (3) do not
push drafts to Shopify's hidden section, only an authorized publish or schedule goes to Shopify; (4) the calendar has no
way to cancel a Claude task for a day; (5) no empty space under, above or beside any section, in any module.
Verified: the full Python suite (804 passed), the frontend tests (93 passed), and in the browser (demo, plus the real app
on a throwaway copy of this computer's database with no API keys): calendar cancel, the Blog pipeline from review to
Schedule…, Write a blog → Stop, and a layout check of every page for sections ending unevenly.

- **Added** Blog pipeline (`/pipeline`, SEO & Blog): every blog in building order on one page, 1 Topics, 2 Claude is
  writing, 3 Drafts & review, 4 Ready to schedule, 5 Scheduled, 6 Live, with each step's button beside the blog. It
  replaces Write it yourself (`/write` redirects here). The SEO & Blog menu now follows the same order: Overview, Blog
  pipeline, Content calendar, Publishing, Articles.
- **Added** "Schedule…" (pipeline and the article's Publishing tab): pick the go-live date and time; an admin can also
  authorize it in the same step by typing PUBLISH. Once authorized it goes to Shopify hidden until that time.
- **Added** Stop for "Write a blog" while it runs, and for any Claude task in the pipeline: unfinished Claude jobs are
  cancelled, nothing is approved (`POST /api/autopilot/{id}/stop`). "Pause automatic blogs" is also on the calendar.
- **Added** Cancel on the calendar: "Cancel this blog" for a planned automatic blog, "Stop writing" for one Claude is
  writing (`POST /api/blog/slots/{id}/cancel`; the old `/skip` still works), and "Cancel" (with "Plan again") for research,
  draft and publish tasks.
- **Changed** Drafts never go to Shopify. Write a blog, the automatic blogs, calendar drafting tasks and the 6-hour rule
  approve the blog and keep it in Flowmerce. Articles already saved to Shopify as hidden drafts before today stay there
  (Flowmerce updates them by handle when they are published).
- **Removed** "Save as hidden Shopify draft" (editor button, `POST /api/articles/{id}/shopify-draft`, the `shopify:draft`
  permission) and the Automation stage "Shopify draft".
- **Changed** No empty space beside or under sections, app-wide (`globals.css`): side-by-side columns end level, the
  calendar's day cells grow to match the day panel, cards in a row are the same height, and the article editor's side
  panel travels with the editor. Written into `docs/development/coding-standards.md` for new modules.

## 2026-11-24 (SEO & Blog: scheduled publishing goes to Shopify hidden, with a visibility date)

Owner report 2026-11-24: authorizing a scheduled blog failed with "Shopify rejected the publish: article Can't set
isPublished to true and also set a future publish date." Owner's rule: an authorized schedule saves the article in
Shopify as hidden, with Shopify set to make it visible at the chosen date and time.
Verified: 4 new unit tests (`tests/unit/seo/test_publish_schedule.py`), the full Python suite (802 passed) and the
frontend tests (93 passed). Not yet tried against a real Shopify store.

- **Fixed** Scheduling sent `isPublished: true` with the future `publishDate`, which Shopify refuses. A schedule now sends
  `isPublished: false` + `publishDate`, and fails with a clear message if Shopify does not keep the date.
- **Changed** A scheduled article is no longer marked live until Shopify shows it (the Shopify sync switches it to
  published then). It is not listed as a Shopify draft, and "Save as hidden Shopify draft" is refused for it so a draft
  save cannot change or clear the schedule.


## 2026-11-24 (CRO: Shopify-style date picker and comparison; tidier Overview)

Owner requests 2026-11-24: a date picker and comparison like Shopify's; remove the sentences under the conversion
rate; remove the Overview's "What to do next" card. Verified: CRO tests (143, 1 new), ruff and mypy --strict on the CRO
module, the Python suite (only the older `test_unfinished_pages_are_not_mounted` failure), frontend tests (104, 6 new),
the API smoke test, `next build`, and demo mode in the browser (presets, Last N, calendar pick, Apply, custom
comparison, phone width without sideways scroll). Not checked on live data: the new comparisons' figures.

- **Changed** The CRO date bar is a Shopify-style picker (`frontend/src/components/croDates.jsx`): one button with the
  range's name opens the presets on the left as a parent-child tree (Today, Yesterday; Last > 7 / 30 / 90 / 365 days,
  last week, month, quarter, year; Period to date > week, month, quarter, year to date; Black Friday Cyber Monday >
  years; Quarters > the last five; Custom range) and the start and end dates with a two-month calendar on the right;
  nothing changes until Apply. The panel moves left when it would run past the window. "Compare to" offers Shopify's
  five choices: Previous period (now the default, as in Shopify, instead of the 4-week weekday average for one day),
  Previous year, Previous year (match day of week), Custom (pick the first day; same length) or No comparison; older
  links with "a week earlier" or "4-week average" still open. The chosen comparison stays when the dates change.
  Ranges that move with time keep their key in the address (`?r=last-30-days`, `mtd`, `q-2026-3`, `bfcm-2025`); older
  links (`last7`, `this_month`...) still work.
- **Added** Comparisons `previous_year`, `previous_year_dow` and `custom` (with `cfrom`, the first day) in
  `modules/cro/periods.range_plan`, `service.RangeQuery.compare_from` and every CRO report's `?cfrom=`; the demo
  answers them too.
- **Removed** The sentences under the Overview's conversion rate ("of visits ended in an order", "Better than N of the
  last 28 days"); only the reason for a missing rate (today is not complete) is still shown.
- **Removed** The Overview's "What to do next" card (with its tick-boxes); Claude's plan and the checks stay on the
  Recommendations tab. The Overview no longer asks for recommendations or Claude's plan.
- **Changed** A landing page's deep dive now covers the whole window (its cards in a centred column up to 1,200 px)
  instead of a panel on the left.
- **Removed** "Top countries (month on month)" from a landing page's deep dive, with its two Shopify queries
  (`landing_detail.page_detail` no longer returns `countries`). Countries by store stay on the Conversion tab.

## 2026-11-23 (Shipping and CRO: no tab bar under the title)

Owner request 2026-11-23: the tab bars on Shipping (Overview, Shipments, Hand checks) and CRO (Overview, Conversion,
Landing pages, ...) repeat the sidebar's module menu, so they are removed.

- **Removed** The tab bar (and its "Advanced" toggle) on the Shipping and Conversion (CRO) pages. Every section is still
  opened from the sidebar (Advanced sections from its Advanced group) and by links on the pages; addresses (`?tab=`) are
  unchanged. The page title now names the open section, e.g. "Shipping · Hand checks".

## 2026-11-23 (Before pushing today's CRO work: hosted memory, Claude cost estimate, demo answers)

Owner: test today's work and push it to main, but first fix the concerns found. Today's CRO work runs more Shopify
reports at once on a hosted app that ran out of memory this morning, a deep Claude plan costs more than its pre-call
estimate, and the public demo (GitHub Pages) had no answers for the new routes.
Verified: the Python suite (only the older failure `test_unfinished_pages_are_not_mounted`), `ruff check .` and mypy
with no new errors (the older ones are all in the shipping module), CRO tests (141), frontend tests (96, 5 new), the API
smoke test, a Next.js build, and demo mode in the browser (landing pages' six views, the deep dive and Recommendations
without errors). Not verified: memory on Render after the deploy (watch its Metrics and Events), the container build
(no Docker on this computer; CI builds it).

- **Added** `CRO_READ_WORKERS` (default 8, 1-16): how many ShopifyQL queries one CRO report runs at the same time
  (`traffic.run_many`). The hosted image sets 3, so the deep recommendations and the landing page deep dive start
  fewer threads at once on Render's 512 MB.
- **Changed** The pre-call estimate of a CRO Claude plan (`ai_budget.ESTIMATE_USD["cro_advice"]`) from $0.30 to $0.60:
  the deep plan cost $0.37-0.59 a store in its first runs, so a call no longer overshoots today's limit.
- **Added** Demo answers (`frontend/src/demo/modules/cro.js`) for `/cro/store-notes`, `/cro/landing-compare`,
  `/cro/landing-funnel`, `/cro/landing-daily` and `/cro/landing-page`, worked out from the demo's own days, with tests
  (`frontend/tests/cro-landing.test.mjs`). The demo's landing page list is one list (`DEMO_PAGES`).

## 2026-11-23 (CRO: each landing page's own funnel in its deep dive)

Owner request 2026-11-23: see the funnel landing page wise. Verified: CRO tests (141; the deep-dive test now also
checks the page funnel, which caught a name clash in `funnel_counts` before it shipped), ruff and mypy --strict on the
CRO module, frontend tests (91), and the local app with live Ridhi data: /collections/quilts shows 3,085 visits, 1,026
viewed a product, 116 added to cart, 50 reached checkout, 28 purchased, as in Funnel by page; the Mobile switch shows
2,652 visits, as in the devices table; MoM works; no console errors.

- **Added** "Funnel for this page" in each landing page's deep dive (under What changed): visits, viewed a product,
  added to cart, reached checkout and purchased, each with its count, share of visits and share of the step before,
  a grey bar for the other period and the change in points; WoW or MoM; all devices or one (Mobile, Desktop, Tablet);
  checkout abandonment and purchase rate below. `landing_detail.page_detail` asks Shopify for the page's funnel by
  device and product view for both weeks and both months (4 more queries); `page_funnel` adds it up.

## 2026-11-23 (CRO: landing pages in six views, with funnel by page and date-wise)

Owner request 2026-11-23: the Landing pages tab gets the CRO prototype's six views. Verified: CRO tests (141, 2 new),
ruff and mypy --strict on the CRO module, frontend tests (91), and the local app with live Ridhi data on a second, quiet
API: funnel by page and date-wise match the prototype (for example /collections/quilts 3,085 sessions, 1,026 viewed a
product, 116 added to cart, 50 reached checkout, 28 purchased; date-wise 30-day totals 19,193 / 5,893 / 5,331 / ...),
choosing pages works through the API and an unsafe path is refused. Not checked: CPC, demo mode (no answers for the new
routes).

- **Changed** The Landing pages tab shows six views: 1. All landing pages (tiles and the page table), 2. Week / Month
  compare, 3. Funnel by page, 4. Date-wise, 5. Page type, source, device, 6. Page × source grids. 1, 5 and 6 follow the
  date range above as before; 2, 3 and 4 use fixed windows of complete days. Every page name opens its deep dive.
- **Added** Funnel by page (`GET /api/cro/landing-funnel?mode=week|month`, `landing_detail.funnel_pages`): every
  landing page's sessions, viewed a product, added to cart, reached checkout and purchased, each as a share of sessions
  with its change and as a count with the share of the step before; five sorts (sessions, best purchase rate, biggest
  purchase-rate drop, biggest add-to-cart drop, most checkout abandonment).
- **Added** Date-wise (`GET /api/cro/landing-daily?paths=`, `landing_detail.pages_daily`): dates down, pages across,
  one metric at a time (sessions, conversion, bounce, add to cart, orders, revenue, revenue per visit), 7/14/30/60
  days with a total / average row and CSV; the busiest 8 pages of the last 30 days to start, pages removed with × or
  added from a search of the busiest 200 (up to 12).

## 2026-11-23 (CRO: landing pages week on week, month on month and a deep dive per page)

Owner request 2026-11-23: compare landing pages week on week and month on month, and give a deep dive for every
landing page; the deep dive opens in a side panel (first on the right; the owner then asked for the left). Laid out like the CRO prototype's "Week /
Month compare" and page deep dive. Verified: CRO tests (139, 4 new), ruff and mypy --strict on the CRO module,
frontend tests (91), and the local app with live Ridhi data on a second, quiet API: the compare table and the deep dive
of /collections/quilts match the prototype's figures (for example 3,085 vs 3,959 sessions, -22.1%; 7 Nov: 525
sessions, 47.24% bounce, 1.71% conversion, $1,592), desktop and phone width, no console errors. Not checked: CPC, and
demo mode (it has no answer for the new routes, so the views show an error there).

- **Added** `modules/cro/landing_detail.py` with `GET /api/cro/landing-compare?mode=week|month` (every landing page
  Shopify lists, up to 200: sessions, bounce, add to cart, conversion, orders, revenue, revenue per visit, both periods
  and the change; pages under 100 visits in either period marked low data) and `GET /api/cro/landing-page?path=` (one
  page: 60 days by day, week and month compare, traffic sources and devices WoW and MoM, countries MoM, what changed).
  Complete days ending yesterday, bots left out. The path is checked before it goes into ShopifyQL.
- **Added** `frontend/src/components/croLanding.jsx`: on the Landing pages tab a switch between "All landing pages" and
  "Week / Month compare" (page-type filter, six sorts); a page name or "Deep dive" opens the page's deep dive in a
  left-side panel: what changed, WoW and MoM side by side, date-wise 7/14/30/60 days with CSV download, the 60-day
  trend, traffic sources, devices and top countries.

## 2026-11-23 (CRO: Claude's recommendations become a data-driven deep dive)

Owner request 2026-11-23: the recommendations were too simple and generic; they must be deep, data-driven and
actionable. Phase 1 (Claude's plan) approved and done; phase 2 (deeper rule-based checks) not started. Why the plans
were generic: Claude saw only part of the figures (no landing pages, GA4 product views, payments, free shipping,
discount codes, customers, page speed, site search, hours), the prompt capped every field at a few words, and Claude
knew nothing about the store's setup, so it guessed (for example "switch on abandoned-checkout emails").
Verified: CRO unit tests (132, 4 new), ruff and mypy --strict on the CRO module, frontend tests (91), `next build`.
The whole Python suite has one failure that predates this (`test_unfinished_pages_are_not_mounted`). Not verified:
a real run against the Claude API (costs money; the owner presses Refresh), and the new card on screen with a real plan.

- **Changed** `modules/cro/ai_advice.py`: Claude reads every CRO report for the last 30 complete days against the 30
  before, compact and without customer details, plus the rule-based findings with the team's status. A new prompt asks
  for root causes found by combining reports, a conservative money impact with its arithmetic, exact targets and
  steps, and how to measure each action; it forbids generic advice and advice that assumes setup Claude cannot see.
  Each action now has target, diagnosis, evidence lines, `impact_usd` and `impact_math`, steps, measure (metric,
  baseline, goal, check after N days), experiment metric and page, confidence and what to check first. Claude runs at
  high effort. Plans are saved as version 2; an older plan from today no longer stops the once-a-day automatic ask.
- **Added** Store notes for Claude: `GET/PUT /api/cro/store-notes` (audited), kept per store in `app_settings`
  (`cro_notes:<brand>`, up to 3,000 characters), sent to Claude with the figures; a card under the plan on
  Recommendations (hidden in demo mode, which has no answer for it yet).
- **Changed** Recommendations tab: the plan's summary and total money at stake; each action shows target, money at
  stake, diagnosis, the numbers, how to know it worked, confidence, what to check first and "Start experiment" (fills
  the Experiments form). The Overview's "What to do next" shows each action's money at stake. Older plans keep their
  layout with a note to Refresh.
- **Note** A deep-dive plan costs more than the earlier ones ($0.07-0.09): the first real one (Ridhi, 23 Nov) cost
  $0.59. The pre-call estimate in `seo/services/ai_budget.py` (0.30) was left unchanged.
- **Changed** (same day, owner: the cards looked spread out and confusing) Each action is now folded to one heading
  line (number, instruction, target, effort, confidence, area, money at stake); the first one is open. Opened, it reads
  in one fixed order: problem, check first, what to do, measure with "Start experiment", and the numbers and the money
  arithmetic behind a "show" link. The prompt now caps each field (for example diagnosis 2 sentences, 3-5 evidence lines
  of up to 20 words, 3-5 one-sentence steps) so new plans stay short; plans already saved keep their longer text until
  Refresh. Checked on the local app (desktop and phone width, no sideways scroll, no console errors) with the saved
  Ridhi plan.
- **Changed** (same day, owner: "phase 1 again on the full recommendation system, include all landing pages") Phase 2
  done together with this. The rule-based Ranked checks are now deep too (`modules/cro/recommendations.py`): each has
  a problem (diagnosis), steps naming the page, product, device or term, a measure and the experiment metric and page.
  Every landing page Shopify lists (up to 200) is checked; a poorly converting page is diagnosed from its own rates
  against the store's: a content page with no route to products, visitors leaving at once (bounce), browsing without
  adding to cart, or adding to cart and not buying, each with its own steps. Contact, help, policy, account and cart
  pages are left out. New checks with a money estimate where the figures allow: the funnel step that breaks on one
  device, orders just under the free-shipping amount, searches that find nothing or get few clicks, discounts given
  without a code, products refunded at twice the store's rate; without one: slow mobile page types and products
  bought together. `service.recommendation_list` also reads the funnel per device, page speed and site search, discount
  codes and the Products tab report (all at once with the other reads). Claude now gets every landing page with
  enough visits (not the busiest 25) and is told to read all of them and group pages with a shared cause.
  The Ranked checks use the same folded card as Claude's plan (status buttons inside). Verified: CRO tests (135, 3 new),
  ruff and mypy --strict on the CRO module, frontend tests (91); a live read of Ridhi's checks on a second, quiet API
  (72 checks in 7 s, no source skipped).

## 2026-11-23 (Shipping: one section per order, clock from the last scan, dispatched parcels only)

Owner request 2026-11-23, after reviewing every separation rule of the Shipping page: stop tracking orders that are not
sent yet; a carrier scan resets the clock; an order must appear in one list only (checking Critical, No movement and
Exceptions meant checking the same order several times); "Carrier unconfirmed" was confusing (it listed parcels with a
carrier and a tracking number), so it becomes "Tracking missing", and a number no carrier ever reported on is "Invalid
tracking"; delivered by any source means delivered. Decided with the owner: every band (Critical included) counts from
the last scan; strict one place per order; orders older than 60 days are loaded from Shopify, and the board tracks open
parcels dispatched in the last 120 days (a no-limit dry run would have added ~1,775 open parcels back to 2022).
Verified: 114 shipping unit tests, the full Python suite (781 passed; the one failure, `app/login` existing, is from
the 18 Nov sign-in commit and unrelated), and the board built from the live Supabase data (501 active parcels: 117 on
track, 288 yellow, 3 orange, 8 critical, 9 tracking missing, 30 invalid tracking, 46 fix in Shopify).

- **Changed** The clock: days since the last carrier scan (since dispatch while there is none). On track 0-3, Yellow 4-5,
  Orange 6-8, Critical 9+. The Grey band (orders not sent) is gone.
- **Changed** One section per order, first that applies to any of its parcels: Tracking missing > Invalid tracking (a
  number with no carrier status or scan 3+ days after dispatch, whatever the carrier) > Fix in Shopify (Amazon shipped
  but Shopify unfulfilled, an Amazon parcel the Shopify order does not list, a tracking number on two parcels) >
  Critical > Orange > Yellow > On track. The order's other parcels are listed with it ("this parcel: ..." in the label).
- **Changed** Delivered by any evidence (status, a last scan saying "Delivered", Amazon's word on the order, a team mark
  or outcome, another parcel, a shared number) is plain Delivered: in no list, never under Resolved.
- **Changed** Team marks (Delivered / Lost / Couldn't deliver / Still in transit) can be recorded on any open parcel;
  Lost and Couldn't deliver move it to Resolved.
- **Changed** "Checks and exceptions" tab is now "Hand checks": one row per order in the three hand-check sections.
  Home's "Delivery problems" = Critical + hand checks.
- **Removed** The Unfulfilled tab and `/api/shipping/unfulfilled`; orders not sent yet (Shopify unfulfilled, or with
  Amazon but not shipped, or a cancelled / unfulfillable Amazon order) are not shown anywhere.
- **Removed** No movement, Carrier exceptions, Carrier unconfirmed, Scan missing, Past promised date and Delivered but
  not marked (filters, KPIs, check types); the "Marked DONE but not fulfilled" list; the verify list and
  `/api/shipping/export/verify`; the "Stuck first" sort.
- **Added** `shopify_source.backfill_store()` and `scripts/shipping_backfill.py` (dry run by default, `--write` to store):
  loads each store's orders placed 60 to 120 days ago once (both store apps hold `read_all_orders`). Open parcels of
  orders older than 60 days are re-read from Shopify once a day (newer ones every 2 hours, as before). A dry run on
  23 Nov found 2,810 (RBP) and 1,331 (CPC) such orders not yet stored, 449 of their parcels not delivered in Shopify.
- **Changed** Open parcels dispatched more than 120 days ago (`board.TRACK_DAYS`) are not listed.

## 2026-11-23 (SEO & Blog: automatic featured images from an image API)

Owner request 2026-11-23: a fully automatic chain, Claude writes the prompt, an image API makes the picture with the real
product photo, and the picture becomes the blog's featured image. Verified with stand-ins only (12 new tests; the SEO
unit and integration tests show only the 3 older failures plus the local CLI one; frontend tests 93 and build; both
screens in demo mode; migration 9 on a copy of the local database). Not run against a real image API: no key yet.
Both stores' Shopify apps already have the write_files permission the upload needs (checked read-only).

- **Added** `integrations/image_gen.py`: Google Gemini (`GEMINI_API_KEY`, default model `gemini-3-pro-image`, Nano Banana
  Pro, about $0.134 a picture) or OpenAI (`OPENAI_API_KEY`, default `gpt-image-2`, exact WIDTHxHEIGHT); `IMAGE_PROVIDER`
  and `IMAGE_MODEL` to choose. Request formats from the providers' documentation of 2026-11-23 (Gemini's newer
  `interactions` endpoint); answers are read defensively and the picture's type comes from its bytes.
- **Added** `services/ai_images.py`: after each prompt, the picture is made, stored in Shopify Files, checked by Claude
  against the real product photo (about $0.04; a failed check is made once more, then left to a person), and attached
  as the featured image of articles still being written. Articles in review, approved, scheduled or live keep their
  image; the new one waits in the editor ("Use this picture"). Optional Pinterest picture. Limits: pictures a day
  (default 10) and dollars a month (default $25), kept in the new table `image_generations` (migration 9).
- **Changed** Automatic blogs wait (at most 45 minutes) for their picture before they are approved and saved as hidden
  Shopify drafts, so the picture is part of the approved content; new autopilot step `image`.
- **Changed** Migration 8 is back to its first form (the local database already ran it); the Pinterest prompt and payoff
  columns moved to migration 9.
- **Added** Editor: an "AI picture" section (preview, print check, Use this picture, Make a new picture). SEO & Blog:
  "Automatic pictures" switches (on/off, print check, Pinterest) and the daily and monthly limits.

## 2026-11-23 (SEO & Blog: AI image prompts for featured images)

Owner request 2026-11-23: write one prompt per blog that any AI image tool (ChatGPT, Gemini, …) can use to make the
featured image, built from the store's existing images and the article; sized for each store's blog page; different
for every article; made for every new draft, with an option for past drafts and live blogs. Verified: 11 new tests,
the SEO unit and integration tests (the same 3 integration failures as on main before this change), the frontend tests
(91) and build, and both screens in demo mode. Tried with real Claude on a copy of the local database (2 articles per
store, about $0.37 in all, recorded only in the copy): styles $0.06 per brand, prompts $0.04-0.09 each. Fixes from that
trial: product matching ranks by product type and name (a quilt article had been given a lampshade), Claude names
products instead of photo numbers, and the brand's writing "Never" note is no longer pasted into image prompts. Prompts
for a brand whose automation is paused wait until it is resumed; the screens say so. Then two prompts were run in Google Nano Banana Pro
(through the ElevenLabs Creative connection, with the real product photo attached): both kept the print faithfully and
came out at the right size; the runner picture copied the product photo's layout, so prompts now say to take only the
product from the photo, and the steps say to set the aspect ratio in the tool (image tools often copy the photo's shape).
After the owner's review as a professional blog editor (clean but catalogue-like, the picture did not show the answer, no
human moment, nothing for Pinterest), Claude's brief now asks for the article's payoff shown in the picture, a moment
with hands or a partly seen person (faces out of frame), editorial framing (never the centred catalogue shot), a little
natural imperfection and one focal point that reads small; and every article also gets a tall Pinterest pin prompt
(2:3, 1,000 × 1,500, calm space at the top for a title). Banner safe zones now also allow for the wide crop of social
link previews. Re-run on the 2 test articles: about $0.10 each. The new images were not generated: the ElevenLabs
account's free plan reached its daily image limit.

- **Added** `services/image_prompts.py`, table `image_prompts` (migration 8) and `/api/articles/{id}/image-prompt`,
  `/api/image-prompts`, `/api/image-prompts/backfill` (and `/cancel`), `/api/image-prompts/style`.
- **Added** The brand's visual style: Claude reads up to 12 photos the store already uses (live blog banners, then
  product photos) and describes light, palette, surfaces, props, composition and mood. Read once, kept 60 days,
  "Read the photos again" redoes it (about $0.15).
- **Added** A prompt per article (about $0.10): from the title, keyword, summary, headings and opening, the visual style,
  up to 4 matching product photos (at most 2 used as references) and the last 30 concepts used for the brand, which it
  must not repeat. Flowmerce adds the size, the reference-photo instruction and the exclusions itself. Sizes measured on
  the live themes: Ridhi (Yuva) square 1:1, 2048 × 2048; CPC (Nimbus) 4:3, 2400 × 1800 with a safe zone for the 10:7
  article banner. Recommended tool: Google Gemini (Nano Banana Pro), because it keeps a real product photo most faithfully.
- **Added** Every article created from 2026-11-23 on is queued once it has 150 words (Claude drafts and articles written
  in Flowmerce). Shopify imports and older articles: "Create prompts for past drafts / live blogs" on SEO & Blog. Past
  articles only run when today's Claude limit still has room for one automatic blog, so they never hold up new work.
- **Added** Article editor, Featured image card: the prompt with Copy, the photos to attach, suggested alt text ("Use
  it") and file name, the tool and steps. The image preview now uses the store's shape instead of 16:9.
- **Changed** `claude._structured` accepts content blocks (text and images by link).
- Brand rule kept (Ridhi master brief): a real product appears only from its real photo as a reference; a generated
  picture is never presented as a photograph of the actual item.

## 2026-11-23 (Fix: hosted app crashing out of memory)

The live app on Render showed "Request failed (503)". Render's events: since the 2026-11-21 18:56 deploy the instance
ran out of memory (over 512 MB) at 09:35 and 10:24 and failed its health check at 10:07 and 10:52; each time Render
restarted it and pages answered 503 for about 30 s. The CRO speed-ups keep more in memory: up to 4,000 Shopify answers
for 6 hours, and a warm-up that reads every CRO tab's default view after each 15-minute round. Fine locally, too much
beside Next.js and Litestream in 512 MB. Verified: CRO tests (129, 1 new), the Python suite (only the older failure
`test_unfinished_pages_are_not_mounted`), ruff and mypy --strict on the CRO module. Not verified before pushing: memory
on Render itself (watch its Metrics and Events after the deploy).

- **Added** `CRO_WARM_VIEWS` (default `true`): `false` skips the warm-up after each round; pages read Shopify when
  opened (first visit to a CRO tab about 1-2 s slower). The order sync, alarms and product list still run.
- **Added** `CRO_CACHE_MAX` (default `4000`): how many ShopifyQL answers are kept in memory.
- **Changed** The hosted image (Dockerfile) sets `CRO_WARM_VIEWS=false`, `CRO_CACHE_MAX=500` and
  `MALLOC_ARENA_MAX=2` (glibc otherwise gives each of the app's many threads its own memory arena). The local app is
  unchanged.

## 2026-11-21 (CRO: faster pages and filter changes)

Owner request 2026-11-21: data showing, page loading and filter changes were too slow; check desktop and mobile and
make it faster locally before pushing. Pushed to main together with the Overview tiles below, after the owner's
go-ahead. Measured on the local app (production build, live Ridhi data) before and after, the same way (browser timings
of the page and its requests):

| | Before | After |
|---|---|---|
| Overview, normal visit | 2.9 s (4.3 s on a fresh load) | 0.9 s (0.3 s when its answers are cached) |
| Overview, range not seen yet | 2.5 s behind the loading placeholder | 0.6-0.8 s, the page stays and changes at once |
| Overview, range seen before | 2.5 s (all 17 requests sent again) | 0.1 s (only the range's own requests) |
| First visit: Landing pages / Products / Sales | 2.1 / 1.5 / 1.4 s | 0.13 / 0.11 / 0.13 s |
| First visit: Cart & checkout / Conversion | 2.4 / 0.3 s | 0.8 / 0.15 s |

Why it was slow: every CRO page waited about 2 s for /cro/settings before asking for any figures; a range change
rebuilt the Overview; Shopify answers were kept only 10 minutes and several reads ran one after another; Supabase
(about 0.4 s a request from here) reopened its secure connections after 5 s idle (about 1 s a request then); and Shopify
allows each store 1,000 report (ShopifyQL) points a minute (a query costs 2-22), so bursts of uncached queries were
throttled (reads then waited 25-45 s). Verified: CRO tests (128, 7 new), the whole Python suite (one failure that
predates this: `test_unfinished_pages_are_not_mounted`), ruff and mypy --strict on the CRO module, frontend tests (91),
`next build`, demo mode on desktop and phone width (no sideways scroll), and the local app as above. A first view of
a range that is neither the default nor seen in the last 6 hours still reads Shopify (about 0.6-2 s).

- **Changed** CRO pages no longer wait for /cro/settings: each store's timezone is known up front
  (`storeTimezone` in `lib/cro.js`; the one settings reports wins when it answers), so the figures are asked at once.
- **Changed** the Overview keeps its page on screen (dimmed after 350 ms) while a new range loads and then changes all
  at once, without the loading placeholder; requests that do not depend on the range are not sent again (it was
  rebuilt for every range). Other tabs dim a card that is loading a new answer instead of showing old figures as new.
- **Changed** Shopify answers for days that are over and settled (3 hours after the store's midnight) are kept 6 hours
  instead of 10 minutes; answers that reach today keep 10 minutes. GA4 answers likewise once GA4 has finished a day
  (2 days). At most 4,000 answers are kept.
- **Added** a background warm-up (`service.warm_views`, in every 15-minute round after all stores' order sync and
  alarms, so it never delays them; the first round runs 30 s after start-up): every CRO tab's default view (yesterday
  against the 4-week average) and the Overview's other cards are read one at a time, pausing 2 s after each read that
  went to Shopify so pages opened meanwhile keep most of the per-minute budget (measured: about 65 s a store with
  nothing cached, a few seconds afterwards).
- **Changed** Supabase connections for CRO are kept open 55 s between requests (httpx closed them after 5 s), and the
  small page reads (sync state, settings, statuses, change log) are reused for 2 minutes instead of 30 s; any change
  made in the app still forgets them at once. Every change-log window (60, 63, 90, 365 days) is cut from one read.
- **Changed** reads that ran one after another now run together: the conversion trend's four Shopify queries, the KPI
  overview's sales report and conversion read, /cro/settings' Supabase reads, and the recommendation list's Shopify and
  Supabase reads. A query group runs up to 8 queries at once (was 4); the shared read pool has 24 threads (was 6).
- **Fixed** the Net sales chart's controls on phones (they pushed the page up to 18 px wider).

## 2026-11-21 (CRO Overview: Sales and Site health tiles)

Owner approval 2026-11-21 (design canvas "CRO Overview Drafts", artboard 12). Pushed to main together with the speed
work above. Verified: frontend tests (91), `next build`, the Overview in demo mode on desktop (the three top columns now
end level) and phone width (no sideways scroll).

- **Added** two tiles above Orders and Visits on the CRO Overview (`SalesTile`, `HealthTile` in
  `components/croOverview.jsx`), so the space beside Store conversion is no longer empty: Sales (total sales for the
  chosen days against the comparison, and a ring of where the gross sales went: net sales, returns, discounts) and
  Site health (mobile LCP / INP / CLS as rings of good page loads, coloured by Google's rating, and how site searchers
  convert, for the 7 days ending two days ago, because Shopify publishes page speed 1-2 days late). The Overview reads
  two more answers it already had routes for (`/cro/sales-breakdown`, `/cro/site-health`) and still appears all at once.
- **Fixed** the Net sales chart's controls on phones: they wrap instead of pushing the page 18 px wider.

## 2026-11-21 (CRO: batch 5, new vs returning customers; page loading)

Owner approvals 2026-11-21: batch 5 plan with the recommended answers and its sample screens (design canvas "CRO Overview
Drafts", artboards 10 and 11); then, for this push, the CRO emails (alarm and daily numbers emails, the Alarms tab's
email setup) and the path to the first purchase (it needs the same migration) are held back for more work on Monday
and are not in this commit. No `read_customers` scope and no customer identity. Pushed together with batches 1-4 after
testing: CRO tests (122), the whole Python unit suite (one failure that predates this:
`test_unfinished_pages_are_not_mounted`), ruff and mypy --strict on the CRO module, frontend tests (91) and `next build`;
the reads were run against both live stores (read-only).

- **Added** `src/flowmerce/modules/cro/customers.py` and `GET /api/cro/customers` (default: last 28 complete days):
  new vs returning customers from Shopify's sales report (`new_or_returning_customer`: orders, share, net sales,
  average order) and its returning customer rate, against the comparison. Shopify decides who is new or returning.
- **Changed** the Sales tab: a New vs returning customers card below Discount codes.
- **Changed** page loading: the background job keeps each store's Shopify product list cached (read at start-up and
  again when under an hour of its 6 hours is left, `shopify.warm_catalog`), so the Products tab and the
  recommendations (which the Overview waits for) no longer pay the ~2 s it takes to read.
- **Changed** `conversion.run`: a ShopifyQL query already being read is not asked again (a second caller waits for that
  answer; the Overview asks some figures twice), and at most 10 run at once per store.
- Measured on both live stores (read-only): every CRO read answers in about 0.1 s warm; with nothing cached the
  Overview took 3.6-3.8 s (its slowest read is the recommendations) and other tabs 0.6-2.8 s. Firing every tab at once
  with nothing cached, right after many test runs, made Shopify throttle report queries (reads waited 25-45 s, a few
  failed with an explained error); a cap of 6 parallel queries did not prevent it and slowed the Overview to 5.8 s, so
  the cap is kept at 10. Answers stay cached 10 minutes (`CRO_CACHE_SECONDS`).

## 2026-11-21 (CRO: batch 4, deeper product analysis from Shopify and GA4)

Owner approvals 2026-11-21: batch 4 plan; product views from GA4 instead of Microsoft Clarity (money and orders from
Shopify, GA4 only for what Shopify cannot see: views and add-to-carts per product); the sample screens (design canvas
"CRO Overview Drafts", artboards 8 Products and 9 Sales). Built together with batches 1-3, to be committed together
after testing. Verified: CRO tests (119, 13 new in `tests/unit/cro/test_products_deeper.py`), ruff and mypy --strict on
the CRO module, frontend tests (90, 4 new in `tests/cro-batch4.test.mjs`) and `next build`. Product insights, discount
codes and the recommendations were run read-only against both live stores; both tabs were checked in the browser in
demo mode on desktop and phone width (no sideways page scroll). Not yet seen with live data in the full app. No new
table or setting: GA4 uses the SEO module's existing Google service account and GA4 property ids.

- **Added** `src/flowmerce/modules/cro/products.py`: Shopify's sales per product id (gross, discounts, refunds, net,
  items, orders), refunds per product, discount codes (with vs without a code; an order with two codes is under both
  codes, so "with a code" = all orders - orders without one), products bought together (pairs in the same order, share
  of the first product's orders, how many times more often than chance), price bands by each product's "from" price,
  and GA4 product views and add-to-carts (GA4's item id holds the Shopify product id, so products match by id).
- **Added** product groups (Stars, Hidden gems, Leaky, Dead weight): each product's conversion (orders / GA4 views over
  the same days) against its own category, with the small-sample adjustment (orders + 200 x category rate) / (views +
  200); a category with fewer than 3 viewed products is compared with all products, and a category where nothing sold
  makes no Star. The leaky pages are ranked by money left on the table (views x conversion gap x price). Groups wait
  until GA4 has 7 days of views in the range (CPC's GA4 only started on 19 Nov) and say so; everything else shows.
- **Added** leaky products to Recommendations (the top five with $50+ left on the table), ranked with the other
  impact-ranked checks.
- **Added** routes `GET /api/cro/product-insights` and `GET /api/cro/discount-codes` (default: last 28 complete
  days); `shopify.product_catalog()` reads each product's title, type and lowest variant price (cached 6 hours).
- **Changed** the Products tab to the approved design: the four groups (clicking one filters the table), fix first,
  refunds per product (highest rate / most refunded), price bands, bought together, and every product with net sales,
  refund %, views, add to cart, conversion and group. Removed: the top / middle / low thirds ring and the best-sellers
  list (the groups and the table, sorted by net sales, replace them).
- **Added** a Discount codes card on the Sales tab: orders with vs without a code against the comparison, and the top
  codes (sortable by orders or average order) with their average order against orders without a code.
- Note: CPC's GA4 property is on Pacific time while the store is on Arizona time (a one-hour shift at each day's edge);
  Ridhi's matches. Napkins convert far above other categories (often added from a tablecloth page without a napkin
  page view), which can make an ordinary napkin look leaky.

## 2026-11-21 (CRO: batch 3, and the approved screen designs for batches 1-3)

Owner approvals 2026-11-21: batch 3 plan; the sample screens (design canvas "CRO Overview Drafts", row "Batches 1-3")
for Conversion, Landing pages, Cart & checkout (with four extra improvements), Site health, Recommendations and
Experiments; Site health, Recommendations and Experiments go under Advanced; the Overview's design stays as it is (only
new content is added). Built together with batches 1 and 2, to be committed together after testing. Verified: CRO tests
(106, 10 new in `tests/unit/cro/test_recommendations_experiments.py`), the whole Python unit suite (one failure that
predates this: `test_unfinished_pages_are_not_mounted`), ruff and mypy --strict on the CRO module, frontend tests (86,
5 new in `tests/cro-batch3.test.mjs`) and `next build`. The recommendation list and experiment results were run
read-only against the live Ridhi store. Every changed screen was checked in the browser in demo mode, on desktop and
phone width (no sideways page scroll). Not yet seen with live data in the full app, and `db/central/114` has not been
run in Supabase yet: until it is, statuses, experiments and the saved free-shipping amount explain that it is missing.

- **Added** `db/central/114_cro_tracking.sql`: `cro.recommendation_status` (the team's status per recommendation
  key), `cro.experiments` (the experiment log) with `cro.delete_experiment()`, and
  `cro.store_settings.free_shipping_threshold`. Run it in Supabase after 112 and 113.
- **Changed** Recommendations (now under Advanced): Claude's plan stays on top; below it every check is ranked by an
  estimated money impact over the last 28 days (visits x conversion gap x average order), with fix / promote / test,
  effort, the evidence and the formula. New checks from the prototype: landing pages converting well below the store,
  bounce jumps with falling conversion, pages and sources worth more traffic, weak devices and sources, the store
  converting less than before, and payment methods failing more than the rest. Each item has Open / In progress /
  Done / Ignore, saved for the whole team; done and ignored items leave the Overview's "What to do next".
- **Added** an Experiments tab (under Advanced): the team logs a test (name, expectation, metric, dates, optional
  landing page, owner), or starts one from a recommendation; the result comes from Shopify, comparing the test days with
  the same number of days just before, with a two-proportion confidence (a win or loss only at 95% and 200+ visits a
  side) and the change-log entries of those days.
- **Changed** Conversion, Landing pages, Cart & checkout and Site health to the approved designs: the full funnel with
  the comparison as grey bars, sortable device and channel tables with the change against the comparison, places side
  by side; landing-page tiles (the bounce tile filters the table), search / type filter / sort, and a grid with
  conversion, add to cart or bounce against the grid's own "All" row and column; Site health as rating-coloured tiles.
- **Changed** Cart & checkout (owner's improvements): an abandonment chart with a tooltip per day, change-log markers
  and the earlier days dashed (replacing the two abandonment charts); payments as share bars with a success chip each and
  the change against the comparison; order values and items per order side by side as compact rows; a line at the
  free-shipping amount, which is now typed on the card and saved per store for everyone (`.env` stays a fallback).
- **Changed** the CRO menu: Landing pages joins the everyday tabs; Site health, Recommendations and Experiments are under
  Advanced, on the page and in the sidebar.
- **Added** routes `POST /api/cro/recommendations/status`, `GET/POST /api/cro/experiments`,
  `PATCH/DELETE /api/cro/experiments/{id}`; `PATCH /api/cro/settings` also takes `free_shipping_threshold`. Demo mode
  answers all of them.

## 2026-11-21 (CRO: new views from the new CRO prototype, batch 2)

Owner request, batch 2 of 5 (built together with batch 1; both to be committed together after testing). Verified: CRO
tests (96, 22 new in `tests/unit/cro/test_traffic.py` and `test_landing_site.py`), the whole Python unit suite (one
failure that predates this: `test_unfinished_pages_are_not_mounted`), ruff and mypy --strict on the CRO module, frontend
tests (81, 7 new in `tests/cro-batch2.test.mjs`) and `next build`. Every new report was run read-only against the live
Ridhi store (each answers in under 2 s; every ShopifyQL dataset used also answers for CPC). The new tabs and cards were
checked in the browser in demo mode, on desktop and phone width (no sideways page scroll). Not yet seen in the full app
with live data (the local API was not running) and not yet on the hosted app.

- **Added** a Landing pages tab: per landing page its visits, bounce rate, add-to-cart and conversion rate, revenue and
  revenue per visit (ShopifyQL `sales` by the order's landing page), top traffic source, and a warning when a page's
  bounce rate is 5+ points above the comparison; bounce and conversion by page type, traffic source or device; and a
  pages x traffic source (or page type x device) grid shaded against its average.
- **Added** a Site health tab: page speed (Google's Core Web Vitals at the 75th percentile, with Google's ratings) by
  device against the comparison, by page type and for the busiest mobile pages, with a daily mobile trend; and site
  search (share of visits that search, how searchers convert against everyone else, top searches, searches that found
  nothing). Shopify publishes both about 1-2 days late; the tab says so when nothing is out yet.
- **Added** to the Conversion tab: traffic sources with revenue per visit, and conversion by country and US state.
- **Added** to Cart & checkout: payment methods and wallets with the payment success rate, items per order, and order
  values in $25 bars. With a free-shipping amount set (`CRO_FREE_SHIPPING_RBP` / `CRO_FREE_SHIPPING_CPC` in `.env`), the
  bars just under it are marked and the share of orders just short of it is shown; not set yet.
- **Added** to the Overview: revenue per visit (complete days only), "What moved orders" (each change in purchases split
  into a visits part and a conversion part, by device and source, as the three biggest sentences), the best hours to
  sell (conversion by weekday and hour over the last 28 days, store time; orders by hour when Shopify's hourly visits
  cannot be read), and average order value by day with sales by channel.
- **Added** routes `/api/cro/landing-pages`, `/landing-grids`, `/traffic-changes`, `/geo`, `/site-health`,
  `/overview-trends`, `/checkout-extras`, `/buy-heatmap`; `/api/cro/overview` also returns `sessions` and
  `revenue_per_session`. Demo mode answers all of them (and batch 1's device funnel).
- Not done: the two new tabs are not yet in the sidebar's CRO list (`frontend/src/lib/routes.mjs` was outside the
  approved files); they are on the CRO page's tab bar.

## 2026-11-21 (CRO: figures that match Shopify, from the new CRO prototype, batch 1)

Owner request: bring the new features of the updated CRO prototype (cro-automation-main) into the CRO module, batch 1
of 5 (still to come: new views, recommendation status and experiments, deeper product analysis, and email or
customer-data features that need an owner decision). Verified: CRO tests (74, 7 new), the whole Python
unit suite (one failure that predates this: `test_unfinished_pages_are_not_mounted`), ruff and mypy --strict on the
CRO module, frontend tests (74) and `next build`. Run read-only against the live Ridhi store: every new ShopifyQL query
answers, bots were about 9-10% of the sessions counted before, and for 14-20 Nov the device funnel's sessions equal
the daily totals. The Conversion tab's funnel was checked in the browser (desktop and phone) with those live figures.
Not run in the full app (the local API was not running) and not yet on the hosted app.

- **Fixed** sessions, conversion rate, the funnel and the device/channel split leave bots out
  (`human_or_bot_session = 'Human'`), as Shopify Analytics does, so they match Shopify's own reports.
- **Changed** revenue on the Overview, the sales breakdown and the sales chart come from Shopify's sales report
  (ShopifyQL `sales`), which counts a refund on the day it was made, not on the day of the order. Orders and average
  order value stay from the order copy. Ranges that reach today keep the order copy for today (and for the comparison
  day lined up with it), because that comparison stops at the same time of day. If Shopify does not answer, the order
  copy is used as before; the answers say which was used (`revenue_source` / `source`).
- **Changed** the conversion-rate alarm compares yesterday with the average of the same weekday over the 4 weeks before
  (was: the day before). Days with fewer than 30 sessions are not judged, and it needs at least 3 usable past weeks.
  The recommendations and Home still compare with the day before.
- **Added** the Conversion tab's funnel has a "Viewed a product" step and an All / Mobile / Desktop / Tablet switch,
  with each step's change in points against the comparison (`funnel` and `baseline_funnel` in `/api/cro/conversion`).

## 2026-11-21 (One Python version everywhere: 3.14)

Owner decision ([ADR 0010](docs/decisions/0010-one-python-version.md)). Before: the hosted app ran Python 3.12, this
computer 3.14.7, CI both, and the docs said 3.10+, 3.12+ or 3.13.

- **Changed** the hosted image (`Dockerfile`) runs `python:3.14-slim-trixie` (was 3.12).
- **Changed** `pyproject.toml`: `requires-python = ">=3.14,<3.15"`; mypy checks for 3.14 (ruff follows
  `requires-python`).
- **Changed** CI runs lint, types, tests and the smoke test on 3.14 only (one Python job instead of two).
- **Changed** `scripts/run_flowmerce.py` stops with a clear message on any Python other than 3.14 (it accepted 3.10+).
- **Added** `.python-version` (3.14) and ADR 0010; README, setup, coding standards, architecture and CI/CD docs updated.

## 2026-11-21 (Every page appears all at once)

Owner request. Verified: frontend tests (74, 6 new in `tests/load-gate.test.mjs`) and `next build` pass; checked in
the browser in demo mode (each request answers after 90-250 ms) by moving between Home, Shipping, CRO and its tabs,
Blog, Articles, Topics, Calendar, Publishing, Analytics, Automation, Brands and Write: each showed one placeholder,
then the whole page, with nothing arriving afterwards; revisits and tabs needing no new data showed at once; the
article editor kept unsaved text across its tabs; a brand switch on an open page did not bring the placeholder back.
Not checked with live data (the local app was not running).

- **Changed** every page (and every `?tab=`) appears all at once: one placeholder until the data it asked for on
  opening has answered, then the whole page, with entrance animations playing on show. Built into the shared loader
  (`useApi` reports first loads to `components/LoadGate.jsx`, bookkeeping in `lib/loadGate.js`), so no page was edited.
  Remembered answers show at once; filter changes keep the page up; after 10 s a page shows whatever is still loading.
  Data fetched outside `useApi` (Audit page, a few widgets) still fills in on its own.

## 2026-11-20 (Smooth background; CRO Overview appears all at once)

Owner request. Verified: frontend tests (68) and `next build` pass; checked in the browser on a preview server with live
data, in development and production mode: the background is drawn by the worker (one canvas), the worker file ships in
the build, no console errors; switching the Overview's range shows one placeholder, then every part at once (1.4 s).
Not checked: the page fallback in a browser without OffscreenCanvas.

- **Fixed** the moving background stuttered: it drew only 15 frames a second and on the page's own thread, so page
  work held it up. It now draws every frame, moves by elapsed time, and runs in a Web Worker on an OffscreenCanvas
  (`components/ambient.worker.js`); browsers without that draw the same thing on the page.
- **Changed** CRO Overview appears all at once: one placeholder shaped like the page until every request has answered
  (an error shows in its own card), instead of cards arriving one by one. A new range waits the same way. The monthly
  goal is loaded with the rest.

## 2026-11-20 (CRO Overview rebuilt as design A2)

Owner request: build design A2 (the approved "Gauge trio" in the content calendar's colours). Verified: frontend tests
(68, 6 new in `tests/cro-overview.test.mjs`) and `next build` pass; checked in the browser on a preview server with
live data for Ridhi and CPC: a single day, last 7 days, picking a day from the strip, the chart's 7/14/28 days, area,
bars, table and the hover tooltip, and phone width. Not checked: the CSV download in a browser, and demo mode.

- **Changed** CRO Overview layout: a "Last 14 days" strip like the calendar's (orders per day, a line coloured by how
  well the day converted; click a day to look at it), then three cards: orders with the last 7 days as blocks, store
  conversion as a gauge with the store's own bands over the last 28 days (below usual, usual, strong) and its rank,
  revenue and average order, and visits by day coloured by conversion (14 or 28 days, hover for the day's figures).
- **Changed** the sales chart: the last 7, 14 or 28 days of the chosen range against the same number of days before,
  calendar events (Halloween, Diwali, ...) shaded, the busiest day labelled, a dotted daily average, a tooltip with both
  periods and the change, area/bars/table, net sales/total sales/orders, CSV download and an 8-week strip showing the
  part drawn. Store changes in those days are still listed under it.
- **Changed** shopper journey, "What to do next" and the monthly goal use the calendar's lane chips (impact, area,
  priority); the goal has its own card. The tinted tiles, the gradient score card and the ring journey are removed.
- **Added** `lib/cro.js` helpers for the Overview (`salesWindow`, `conversionScale`, `conversionBand`, `niceAxis`,
  `toCsv`) with tests.

## 2026-11-20 (Article editor: Claude box in the side panel)

Verified: frontend tests and `next build` pass; checked in the browser on the local app (article 50).

- **Changed** article editor: "Claude instructions" (revise this draft, standing instructions) is the first box in the
  right-hand panel, so it is reachable without scrolling past the article. Owner request.
- **Removed** the "Ownership" box (assignee, topic, first imported, kept in step via, created, last saved) from the
  editor's side panel. Owner request.
- **Changed** the Claude box is only a text box and an "Ask Claude to revise" button: the title, help texts, the
  Claude spend line, the brand-documents list and the "Standing instructions" editor are gone. Saved standing
  instructions still go with every Claude request; they are edited under Settings → Brands. Owner request.
- **Changed** Settings → Brands → "Voice and automation": a "Standing instructions for Claude" box and the list of brand
  documents Claude reads (moved from the article editor). Saved with the other brand settings; admins only.

## 2026-11-20 (Design round 3 built: CRO store pulse, checkout health, calendar day panel)

Owner request: build the three round-3 samples (`design-mockups/redesign-samples-v3.html`). Verified: CRO backend tests
(67, 3 new in `tests/unit/cro/test_goals.py`), ruff and `mypy --strict` for `modules/cro`, frontend tests, `next build`;
checked in the browser on the local app with live data: CRO Overview and Cart & checkout, and the calendar's Month,
2 weeks and Agenda views with the day panel. A monthly goal was not saved (that is the owner's figure to enter).

- **Changed** CRO Overview is a "store pulse": a score card with three rings (visits; carts that reached checkout;
  checkouts that paid) around the conversion rate, a mood line, the revenue, and the month's revenue goal as a bar with
  today's pace mark (set or change the goal on the card). Four tinted tiles (orders, conversion, average order,
  sessions) with small trend lines and a hover note on what each means. The journey as four steps, each with a ring of
  the share that got through from the step before and how many left. "What to do next" can be ticked off (remembered
  in this browser for that plan).
- **Changed** CRO Cart & checkout: a checkout health score out of 100 from four checks (carts kept, checkouts finished,
  visits that bought, mobile against desktop; 25 points each in proportion to the typical store), half-circle gauges
  with the typical store marked (green when better, red when behind), and the day charts in blue and umber with a filled
  area, a dashed "Typical" line and the best and worst day marked. Device and channel splits are coloured bars of the
  share of sessions with each one's conversion rate. Conversion tab charts get the same reference line and markers.
- **Changed** content calendar: filter chips for each kind of item and each brand; the selected day sits beside the
  calendar (under it on narrow screens) as a timeline with times, then "Schedule another task" with the cost of a
  Claude task; hovering an item lights up the other steps of the same blog; each event's chain shows research, draft
  and live progress; a bar on each day shows how full it is; Month, 2 weeks and Agenda views.
- **Added** `GET/PUT /api/cro/goal?brand=` (`modules/cro/goals.py`, kept in `app_settings` as `cro_goal:<brand>`,
  audited); `api.put` in `lib/api.js`; `Gauge` in `components/motion.jsx`; `LineChart` options `refLine`, `area`,
  `extremes`; sparklines draw themselves.

## 2026-11-20 (Content calendar: colour lanes and a day panel)

Verified: frontend tests, SEO backend tests and `next build` pass; checked in the browser on the local app (month grid,
two-week strip, the 24 Nov day panel and its schedule form). Owner request after the design samples.

- **Changed** Content calendar: every kind of item has its own colour (event, publish by, research, draft, publish
  request, goes live, automatic blog) with a brand dot; a "Next 14 days" strip sits on top (today in ink, one bar per
  kind of item); days lift on hover and items pop in. The automatic blogs (`/api/blog/overview`) are on the calendar too;
  their own publish request and go-live are not listed a second time.
- **Added** clicking a day opens a panel: first "What Flowmerce does this day" (each item with its state, message and
  next step: Skip, Remove, Open article), then "Schedule another task" for that day (the same form as "Schedule a
  task"; past days cannot take a new task).
- **Fixed** an article whose publish request still waits for a reviewer no longer reads "Scheduled on Shopify"; it says it
  goes live once a reviewer authorizes it (`/api/calendar` `scheduledPublishes` now carries the article status).

## 2026-11-20 (Clearer CRO action plan; featured image from a link or the computer)

Verified: backend unit tests pass except the existing `test_unfinished_pages_are_not_mounted` (5 new in
`tests/unit/seo/test_image_upload.py`); frontend tests and `next build` pass. Checked in the browser on the local app:
CRO Recommendations and the article editor's Featured image card. **Not run live:** an upload from the computer. The
stores' Shopify access tokens do not have the `write_files` scope (checked read-only), so until it is added an upload
shows how to add it and asks for a link instead.

- **Changed** CRO Recommendations: the summary paragraph under "Claude's action plan" is gone. Each action is a numbered
  card: the instruction as its heading, impact and effort tags, then "What to do" (numbered steps) beside "Why" (one
  line) and "The numbers" (short bullets), and what it improves. Claude is asked for shorter fields from now on (a title
  of up to 10 words, a one-sentence reason, 2-4 figures). The Overview's "What to do next" shows the same numbers.
- **Changed** article editor, Featured image: "Choose from N products" is replaced by "From a link" (paste any https://
  image address) and "From your computer" (drop or choose a JPG, PNG, WebP or GIF up to 15 MB). An uploaded file is
  stored in the brand's Shopify Files and its CDN address becomes the image URL. Also "Remove image".
- **Added** `POST /api/images/upload?brand=&filename=&alt=` (raw file body, no new dependency), `services/images.py`
  (type checked from the file's first bytes, size limit, audit), `integrations/shopify.upload_image` (staged upload,
  fileCreate, waits for processing). Needs the Shopify scope `write_files`.

## 2026-11-20 (Claude CRO action plan; automatic blogs; SEO & Blog overview; Advanced menus; motion everywhere)

Owner requests of 2026-11-20 and decisions taken the same day: automatic blogs stay HIDDEN Shopify drafts until a reviewer
authorizes them; two a week per brand (Tuesday and Friday); rarely used pages go into an "Advanced" group inside each
module; automatic blogs are OFF until an admin starts them in ONE copy of Flowmerce (this computer or the hosted copy).
Verified: backend unit tests pass except the existing `test_unfinished_pages_are_not_mounted` (13 new: 8 in
`tests/unit/seo/test_auto_blog.py`, 5 in `tests/unit/cro/test_ai_advice.py`); ruff and `mypy --strict` clean for
`modules/cro`; frontend tests pass; `next build` passes. See the session report for what was checked in the browser.
Not run live: an automatic blog end to end (it is off), and the Claude CRO plan was tried only as far as noted in the report.

- **Added** CRO Recommendations: "Claude's action plan". Claude reads the store's last 30 days (orders, revenue,
  conversion funnel, device and channel split, products, order health, the rule-based findings, the change log; no
  customer details) and returns up to 8 ranked actions with impact, effort, the figures behind each and the steps. Same
  ANTHROPIC_API_KEY and the same daily Claude limit as SEO & Blog (kind `cro_advice`, about $0.30). Opening the tab asks
  once a day per store; Refresh asks again. The Overview's "What to do next" shows its top 3. `GET/POST /api/cro/ai-advice`.
- **Added** automatic blogs (`services/auto_blog.py`): two slots a week per brand, 4 weeks ahead. Five days before a slot,
  "Write a blog" runs with no person involved (topic research with upcoming events, topic and keywords picked, draft with
  every field filled), then Flowmerce adds up to 3 product photos to the body, runs the new quality check, sends what
  Claude can fix back once, approves it as "Flowmerce (auto)", saves a hidden Shopify draft and puts a publish request for
  the slot's day on the content calendar. Nothing goes live without a reviewer. About $2 of Claude per blog.
- **Added** the AEO / GEO / LLMO quality check (`services/answer_checks.py`): required fields, SEO, answer engines (direct
  answer first, question headings, FAQ, lists), AI search (facts and figures, brand named, sources, product links) and AI
  readability (short paragraphs, descriptive headings, images with alt text). `GET /api/articles/{id}/answer-checks`.
- **Added** SEO & Blog → Overview (`/blog`): the blogs of the next 4 weeks as a ring, figures beside it (waiting for a
  reviewer, live in 30 days, average quality, projected monthly clicks at today's Search Console clicks per live
  article (none until there are 28 days of data and 3 live articles), Claude cost), a
  five-week blog calendar, "Coming up" rows with quality by group, Skip, and Start / Pause automatic blogs.
- **Added** SEO & Blog → Advanced → Write it yourself (`/write`): the manual tools in order (topic, approval, draft,
  images and checks, review, publish), each opening its page.
- **Changed** the sidebar: every module lists its everyday pages and a collapsed "Advanced" group. SEO & Blog: Overview,
  Articles, Content calendar, Publishing; Advanced: Write it yourself, Topics & keywords, SEO & traffic, Automation.
  Shipping and Conversion (CRO) list their tabs; Advanced: Shipping Analytics; CRO Alarms and Change log. Tab bars
  keep the same tabs behind an "Advanced" toggle.
- **Changed** Shipping Overview: the subtitle, the "Good afternoon. N orders need you today." heading and the summary
  paragraph under it are gone; the cards and charts are unchanged; "Escalation list (CSV)" stays when there are critical
  orders.
- **Changed** CRO visuals: a visitor-journey card (conversion ring against the typical store, funnel bars), abandonment
  rings on Cart & checkout, a revenue-by-product-group ring and best-seller bars on Products, an order-health ring on Sales.
- **Changed** motion across the app (`components/motion.jsx`, CSS "motion, second pass"): figures count up, rings and
  lines draw themselves, bars grow, cards arrive one after another, the active tab's underline slides in, critical
  pills pulse. The count-up writes into its own text node (no re-render per frame) and everything is off for reduced
  motion; tab and filter changes do not wait on any of it.
- **Architecture** SQLite migration 7: table `auto_blogs`; `autopilot_runs.slot_id`, `autopilot_runs.revise_job_id`
  (autopilot step `revise`). Settings `app_settings` keys `auto_blog` and `cro_advice:<brand>`. `ai_budget.ESTIMATE_USD`
  gains `cro_advice`.

## 2026-11-20 (Faster tab and filter changes)

Measured on the hosted copy before the change: a filter click 0.35-0.45 s, a tab 0.4-1.1 s, the first view after 5
idle minutes up to 2.7 s. Verified: 113 shipping tests (2 rewritten for the new board rule, 2 new) and all backend unit
tests pass except the existing `test_unfinished_pages_are_not_mounted`; 54 frontend tests; Next.js build. Checked in the
browser on a local copy (tabs, filter chips, sort, reload, browser Back, Articles filter): Overview 166-213 ms → 27-74 ms,
Analytics 112-125 ms → 38-63 ms locally. Not yet measured on the hosted copy.

- **Fixed** a tab, filter, sort or page click no longer asks the server for the page again before loading its data
  (`lib/nav.js` uses the browser's history API, which Next.js watches, instead of `router.replace`). One round trip less
  per click (~135 ms hosted), and the tab or chip highlights at once.
- **Changed** a list, tab or filter already opened in this browser tab shows its last answer straight away while a fresh
  one loads (`lib/api.js` `useApi`, up to 60 answers); any save, edit or delete empties this memory.
- **Changed** Shipping works out the Overview, Checks, Unfulfilled and Analytics figures once per built board instead of on
  every request (`board.py` `_memoized`; 0.3-0.7 s each on the hosting's CPU, and one such request held up the others).
- **Changed** a Shipping board older than 5 minutes, or from before a data refresh, keeps answering while its replacement
  is built in the background; pages only wait for a brand's first board, Refresh now, or a team mark or outcome.

## 2026-11-20 (Faster pages; fuller Home Shipping card and Shipping overview)

Verified: backend 687 passed, 1 failed (the existing `test_unfinished_pages_are_not_mounted`); 10 new CRO tests in
`tests/unit/cro/test_reads.py`; ruff and `mypy --strict` clean for `modules/cro`; frontend tests pass; `next build`
passes. Timed read-only on live data: CRO's order copy loads in 2.2 s for
Ridhi (was 6.7 s) and 1.7 s for CPC (was 3.1 s); repeated CRO settings / alarms / Home reads 0.01 s (were 0.8 / 1.9 /
0.5 s). Checked in the browser with a preview build reading the live API (port 3001, deleted afterwards): Home,
Shipping overview and Analytics at 1440 and 1200 px and at phone width (no sideways scroll). Remembered answers in
`useApi` come from commit c5d575b (another session), not from this change. **Not yet in the running app:** it needs a
restart.

- **Changed** CRO keeps its order copy ready: once older than 2 minutes it is still shown at once and reloaded in the
  background (a copy older than 30 minutes is reloaded first). Both stores are loaded, with the Home summary, when
  Flowmerce starts. Pages of orders and line items are read at the same time, and Home reads both stores at once.
- **Changed** CRO settings, alarm rules, alerts, change log and sync state are kept for 30 seconds and forgotten on
  every change Flowmerce makes to them (and after each order sync). Alarm checks and the sync lock still read the
  database every time.
- **Changed** the moving background draws about 15 frames a second instead of 60 (same look, a quarter of the work);
  page and card fade-ins take 0.2 s instead of up to 0.6 s.
- **Changed** Home: the Shipping card is as tall as Sales and shows active parcels by age (ring and legend), delivered
  and on time in 30 days, delivery problems, and the oldest delivery problems (each opens the order).
- **Changed** the ring cards (Active shipments, Articles live): the total sits inside a larger ring, the label and pill
  on top, and each legend row has a bar and a percentage of its share.
- **Changed** Shipping overview tiles each show a small picture: on-time against the 90% goal, delivery days (1-2 to
  9+), critical parcels by carrier, and delivered by week.
- **Changed** the article editor never shows a remembered copy of an article: `useApi(path, { remember: false })`
  (on top of c5d575b's remembered answers) always loads it fresh and does not keep it.
- **Fixed** Shipping Analytics: "Value at risk" no longer sits alone on a second row (one row of seven on wide
  screens, 4 + 3 otherwise).

## 2026-11-20 (CRO: any date range; sales first on Home)

Verified: 49 CRO backend tests pass (10 new in `tests/unit/cro/test_ranges.py`); full backend suite 677 passed, 1 failed
(the existing `test_unfinished_pages_are_not_mounted`); ruff and `mypy --strict` clean for `modules/cro`; frontend
tests 61 pass (2 new); `next build` passes. Read-only live check through the service layer: 1-15 Nov for Ridhi gave
876 orders against 714 in the 15 days before, conversion 1.98% against 1.54%, and Shopify accepted the date-based
ShopifyQL queries; the Home summary answered for both stores. Checked in the browser in demo mode (preview on port
3001, deleted afterwards): Home order, the range picker, a custom 2-15 Nov range, and the phone layout of both
pages. **Not yet seen in the running app:** it needs a restart to load the new backend and frontend.

- **Added** any date range on the CRO page: quick picks (Today, Yesterday, Last 7 / 14 / 30 days, This month,
  Last month) and "Pick dates..." (a calendar from-to; the same day twice = one day). Compare with the previous
  period of the same length, the same days a week earlier, the 4-week weekday average (single day) or nothing.
  The range is in the address (`?r=custom&from=...&to=...&cmp=...`) and applies to Overview, Conversion,
  Cart & checkout, Products and Sales. Quick picks use the store's own "today" (Shopify timezone).
- **Added** API: `from`, `to` (YYYY-MM-DD) and `compare` on `/api/cro/overview`, `sales-breakdown`, `sales-trend`,
  `order-health`, `products`, `conversion`, `segments` (the older `period` / `days` still work); ShopifyQL by
  explicit dates; ranges up to 366 days; orders older than the 63-day snapshot are read on demand.
- **Added** `GET /api/cro/home`: per store, yesterday and today so far (orders and net sales against the 4-week
  weekday average / same time last week), yesterday's conversion rate and the last 14 days. It never fails: a store
  that cannot be read says why.
- **Changed** Home: Sales (daily orders and net sales, Ridhi and CPC separate, 14-day charts) on the left and the
  Shipping snapshot on the right come first, then Today's to-do, then the SEO & Blog block (content pipeline,
  article journey). Sales also shows while the SEO data is loading or failed. The two shipping figures that were
  in the SEO block are removed (they are in the Shipping card above).
- **Added** a note when a range starts before CRO's order copy (20 Sep 2026 for Ridhi): order figures before then
  are missing; sessions and conversion are complete.
- **Changed** the Overview sales chart can show net sales, total sales or orders; store changes logged in the
  chosen days are listed under it.

## 2026-11-20 (CRO module, phase 3: the Conversion (CRO) page)

Verified: frontend tests 59 pass (5 new in `tests/demo-cro.test.mjs`; `routes.test.mjs` and `demo-all.test.mjs` extended);
`next build` passes (`/cro` 9.5 kB). Checked in the browser in demo mode on a separate preview build (port 3001, own
`NEXT_DIST_DIR`, deleted afterwards): every tab renders, logging and removing a change works, editing an alarm
works, and the phone layout (375 px) has no sideways scroll. **Not checked on live data:** the local Flowmerce
(ports 8787/3000) was not running at the time; the running app shows the page only after its frontend is rebuilt.

- **Added** menu entry "Conversion (CRO)" (`/cro`, after Shipping) with tabs Overview (KPI cards against the
  same-weekday baseline with "too early to compare", 14-day sales trend against the 14 days before, top
  recommendations, recent store changes), Conversion (daily conversion rate and sessions, funnel, day table),
  Cart & checkout (abandonment trends next to industry references, device and channel splits), Products (top /
  average / low), Sales (gross-to-total breakdown, 30-day order health), Recommendations, Alarms (switch all or
  one rule on/off, edit name / threshold / keyword, add a product alarm, alert history) and Change log (add, remove).
- **Added** one store at a time: the page follows the top bar's Ridhi / CPC, and shows its own Ridhi / CPC
  switch when the top bar says All (conversion rates of two stores are never added together). "Sync now" reads
  the store's latest orders.
- **Added** plain explanations instead of zeros: missing Shopify analytics access (`reports_access_missing`),
  CRO not set up, the `cro` schema not reachable, and "first order load still running".
- **Added** demo data for every `/api/cro/*` route (`src/demo/modules/cro.js`); demo snapshot version 2.

## 2026-11-19 (Shipping: delivered in Shopify means delivered in Flowmerce)

- **Fixed** an order Shopify shows as delivered could stay on the Shipping board as "no tracking / pending" (CPC #6948).
  Two causes: (1) Flowmerce's own Shopify copy was last read before the delivery, and the order then passed the 60-day
  limit of Flowmerce's Shopify keys, so the copy never updated, while the refresh ignored the hub's newer "delivered".
  `ops.refresh_from_shopify_orders()` (105) now counts a fulfilment as delivered when the hub's copy of it says so,
  unless Shopify cancelled it. (2) Two orders sent in one parcel share one tracking number (#6948 and #6949), but
  only one of them owned the tracking row, so the other showed "Tracking missing". `ops.flow_board` (108) now gives
  that order the shared parcel's number, status and last scan, plus the real dispatch time instead of the time
  Flowmerce stored the row. The board resolves both orders as Delivered once the shared number is delivered.
- **Fixed** any tracking number on a parcel's Shopify fulfilment now counts, not only the one its row shows: CPC #8446
  lists TBA336415473219 (delivered by Amazon on 18 Nov), whose tracking row belongs to #8426, and stayed on the board.
- **Fixed** "Marked DONE by the team, but Shopify shows not fulfilled" (Checks tab) listed delivered orders, many marked
  critical with "Package delivered near the front door" from Amazon (114 rows, now 47). Delivered orders, by any
  source, are left out.
- **Fixed** dispatch time is the earlier of the Shopify fulfilment and the carrier's first movement (108): # RBP8183 went
  out through Amazon on 5 Nov but was entered in Shopify on 19 Nov, and showed "On track, 0 days".
- **Fixed** the age figures add up to the active total: the Overview ring, "Shipments by age" and "Aging by carrier"
  now include the parcels no carrier reports on ("Unconfirmed", 58), and the Overview headline names every open-check
  type (it named 4 of 8, so 53 orders read as 41).
- **Fixed** the team's "still in transit" count no longer includes a parcel whose order was delivered after the mark
  (# RBP7010); the order drawer shows the Amazon (MCF) line only on the Amazon parcel, not on a FedEx parcel of the same
  order; the drawer has side padding (its text touched or was cut at the left edge on narrow screens).
  **Run `db/central/105_refresh_from_shopify_orders.sql` and `108_flow_board_amazon.sql` (or `supabase_setup.sql`) in the
  Supabase SQL editor.** 108 changed again after the first run today, so run it once more.

## 2026-11-19 (Shorter lists on Content calendar and Publishing)

- **Changed** long lists no longer stretch the page; they use the same Previous / Next pager as the other lists.
  Content calendar: "Coming up" shows 5 events per page (it used to stop at 8, so every upcoming event can now be
  reached) and "Schedule this month" 10 rows per page. Publishing: Failed, Waiting for authorization, Ready to request,
  Scheduled by Flowmerce, Scheduled in Shopify and Unpublished in Shopify show 5 per page. Display only; no data or
  behaviour changed.

## 2026-11-19 (Blog: one-click "Write a blog", the 6-hour rule, calmer pages)

Verified: 620 backend tests pass (new: 8 autopilot / 6-hour-rule tests; the 1 failure is the existing
`test_unfinished_pages_are_not_mounted`; `tests/unit/cro`, another session's work in progress, was not run), 54 frontend
tests, Next.js build. Home, Automation, Shipping and Articles checked in the browser on a copy of the data. "Write a blog"
was not clicked live (it would have saved a real hidden draft to Shopify); its chain is covered by tests.

- **Added** "Write a blog" (Articles, Content calendar, Automation): one click runs topic research, picks and approves the
  best new topic, writes the draft, picks an image if needed, approves it and saves it as a HIDDEN Shopify draft, with live
  progress. About $1.20 of the daily limit; one run per brand at a time. Owner decision 2026-11-19.
- **Added** the 6-hour rule: an article scheduled on the content calendar that nobody approved by 6 hours before its
  publish time is approved automatically and saved as a hidden Shopify draft. Nothing is ever published automatically; an
  article a reviewer sent back with changes requested is never auto-approved.
- **Changed** calendar drafting tasks run the same chain (they also approve the event's proposed topic).
- **Changed** every automatic approval is recorded as "Flowmerce (auto)" in review history, topic notes and the audit log.
  Claude is told that automatic approval of hidden drafts is allowed, so it does not flag it.
- **Changed** page subtitles are one short line. Pages, cards and dialogs animate in gently; buttons and cards respond to
  hover and clicks; all motion is off when the computer asks for reduced motion.
- **Changed** Home, SEO & traffic, Automation and Shipping show only the daily essentials; the rest is under "Show more"
  (remembered per browser). Automation shows only stages that need attention.
- **Architecture** new table `autopilot_runs` (migration 6). New `services/autopilot.py`, `components/More.jsx`.

## 2026-11-19 (CRO: "sales declining" needs real volume)

Verified: 39 CRO tests pass (1 new, 1 updated); ruff and `mypy --strict` clean. Checked read-only on both stores'
live order copy. The running server picks the change up only after a restart.

- **Changed** a product is reported as declining only when it sold at least 5 units and $300 in the week before
  (`metrics.DECLINE_MIN_UNITS` / `DECLINE_MIN_REVENUE`, owner decision). On 19 Nov this cut Ridhi's 116 candidate
  drops to 14 and CPC's 80 to 13. The top three shown changed from quilts going from 2 sales to 0 to drops such as
  Oak Brown Quilt 9 -> 2 sold ($1,346 -> $248). The evidence line now shows units sold in both weeks.

## 2026-11-19 (CRO: safer order sync after the first live run)

Observed: Ridhi's first CRO order load stopped at 2,100 of its orders (placed 20 Sep - 6 Nov) and left its lock held,
with no error recorded; CPC never started. A thread dump (py-spy, installed in `.venv` only) of the running server
showed it had no CRO job at all (it started at 09:31 UTC, before CRO was mounted). The sync was run by another,
short-lived Flowmerce process that exited mid-load. Which process it was is not established. Meanwhile the
Recommendations page showed false "quilt orders stalled" and "sales declining" items from the partial data.

Verified: 38 CRO tests pass (6 new); full suite 658 passed, 1 failed (the existing
`test_unfinished_pages_are_not_mounted`); ruff and `mypy --strict` clean for `modules/cro`. Not re-run live.

- **Fixed** `SCHEDULER=false` (used by the smoke test and other short-lived runs) now also stops the CRO background
  job, so such runs never sync live data (`scheduler.enabled()`).
- **Fixed** the sync saves its progress (`cro.sync_state.cursor`, only moving forward) and refreshes its lock after
  every batch of 50 orders, so an interrupted load continues where it stopped instead of re-reading 60 days.
- **Fixed** a lock not refreshed for 10 minutes belongs to a process that died and is cleared (compare-and-set, so a
  live sync keeps its lock). Previously it blocked the store for 30 minutes.
- **Fixed** until a store's first order load has finished, every order-based response carries
  `order_data.first_load_complete = false` with a note, and Recommendations skips its order-based checks (listed in
  `skipped`). Alarms already waited for a finished sync.

## 2026-11-19 (CRO module, phase 2: backend, order copy, `/api/cro`)

Verified: 32 new tests in `tests/unit/cro/` pass; full suite 652 passed, 1 failed (the existing
`test_unfinished_pages_are_not_mounted`, about the `login` page folder); ruff and `mypy --strict` clean for
`modules/cro` (the 53 project-wide mypy findings are all in existing Shipping files). Read-only live checks:
112 is recorded as applied in Supabase; the `cro` schema is **not yet exposed** in the Data API (PGRST106);
Shopify order + line-item reads work on both stores; ShopifyQL is **refused** on both stores (no `read_reports` /
Level 2 customer data yet). Not verified: 113 has not been run; no sync, alarm or page tested against live data.

- **Added** `src/flowmerce/modules/cro/`, ported from the CRO prototype and rebuilt on Flowmerce's foundations:
  brand-aware (`ridhi`/`cpc`), Supabase through Shipping's REST client (schema `cro`), Shopify through each brand's
  existing app (one app per store for every module), `require_perm("view")` on every route and the audit log on
  every change. Routes under `/api/cro`: overview, sales-breakdown, sales-trend, order-health, products, conversion,
  funnel, segments, recommendations, benchmarks, alarms (list/create/update), alerts, settings, sync, status,
  change-log (list/add/delete).
- **Added** background job (`CRO_SYNC_MINUTES`, default 15): copies new Shopify orders into `cro.orders` /
  `cro.order_lines`, reloads the page snapshot, checks the alarms. Started next to Shipping's refresher in
  `seo/app.py`; a CRO failure never stops SEO or Shipping.
- **Added** `db/central/113_cro_orders.sql` (owner chose a CRO-owned order copy): `cro.orders`, `cro.order_lines`,
  `cro.sync_state`, functions `save_orders`, `begin_sync` / `end_sync` (per-store lock), `delete_change_log`; drops
  112's `cro.daily_sales` view, which the code does not use. Rollback 112 now also covers 113.
- **Added** dependency `tzdata` (seo extra, owner-approved): Windows has no timezone database, and CRO splits orders
  into the store's local days.
- **Changed** from the prototype: conversion rate is computed from Shopify's session counts (no 0.025-vs-2.5 guess);
  the "revenue pacing" recommendation compares today with the same weekday last week, not yesterday; the product
  alarm uses a keyword setting instead of the hard-coded "quilt", and waits while the order copy is stale; alarms
  are shown in the app only (no email); timezone comes from Shopify (fallback `ops.stores`, then UTC).
- **Removed** nothing from Flowmerce. Not ported from the prototype: its SQLAlchemy models and migrations, its own
  Shopify client and embedded-app login, the API-key and CORS setup, test endpoints, SMTP email, the Vite/TypeScript
  frontend.

## 2026-11-19 (CRO module, phase 1: the `cro` schema in Supabase)

Not verified: the SQL has not been run (no PostgreSQL on this computer); it was checked by reading only. No Python
or frontend code yet: the CRO pages and API come in later phases.

- **Added** `db/central/112_cro.sql` (and its copy `supabase/112_cro.sql`): schema `cro` with `store_settings`,
  `alarm_rules` (conversion-rate drop, no orders for a product keyword; thresholds editable), `alerts` (the database
  refuses a second open alert per rule and a second conversion-drop alert per day) and `change_log`, plus the view
  `cro.daily_sales` (orders and revenue per store per local day from `ops.orders`). Default rules: RBP conversion drop
  20% and no quilt orders for 12 hours; CPC conversion drop 20%. RLS on; only `service_role` / `flowmerce_app` get rights.
  Reads `ops.orders` / `ops.stores` only; never writes `ops`, `seo` or `public`.
- **Added** `db/central/rollback/112_rollback_cro.sql`: drops schema `cro` only; refuses while the team has recorded
  alerts, change-log entries, settings or added/edited rules, unless `flowmerce.allow_cro_rollback_with_data = 'yes'`.
- **Changed** `scripts/build_supabase_setup.py` includes 112, and the generated header says to expose `cro` as well
  as `ops`; `supabase_setup.sql` regenerated (112 appended, nothing else changed).
- **Known gap** `ops.orders` has no subtotal / discounts / shipping / tax / refunded amounts filled, and `ops.items` is
  never filled, so the sales breakdown, top products and the quilt alarm still need a data source (phase 2 decision).

## 2026-11-19 (Blog: Claude writes with each brand's own guides; content calendar; daily Claude limit)

Verified: 611 backend tests pass (new: 19 in `tests/unit/seo/test_blog_ai.py`; the 1 failure is the existing
`test_unfinished_pages_are_not_mounted`, about the `login` page folder), 54 frontend tests, Next.js build. Checked
in the browser on a copy of the data (calendar, planning). One real draft per brand was written on that copy.

- **Added** brand knowledge: CPC's and Ridhi's own guides (voice, claims, products, playbooks) in
  `modules/seo/knowledge/<brand>/`, sent as cached context with every Claude request for that brand.
- **Added** drafts fill every field the SEO check scores (the rules are in the prompt) and pick a featured image from
  the synced product photos. Claude's notes (claims to confirm, recommendations, admin checks, sources, next article,
  photo brief) are stored with the draft (`articles.ai_notes_json`) and shown beside it. An image that is not a
  product photo is removed; a link that is not a known page is listed for a person to check.
- **Added** "Claude instructions" in the article editor: standing instructions per brand (sent after the brand
  documents) and "Revise this draft" (AI job `content_revision`, saved as a new version through the normal save path).
- **Added** Ask Claude buttons for a new topic (ideas, keywords) and for an article's SEO fields. Nothing is saved
  until the person applies the suggestion.
- **Added** the daily Claude limit: monthly budget / days in the month, no carry-over. Every call is recorded with its
  token counts and estimated cost (`claude_usage`); a call that would pass today's limit is refused, and a queued job
  waits for the next day without using a retry. Budget $90 a month (about $3 a day), which is also the ceiling; admins can set it lower on the Content calendar page. A warning shows on every SEO & Blog page, in the limit meter and after Ask Claude once 80% of the day or the month is used.
- **Added** Content calendar (SEO & Blog): built-in events and seasons with publish-by dates, the team's own events,
  a schedule (research, draft, publish request) run by the scheduler within the daily limit, and "Plan upcoming
  events" (at most one Claude task per day). A scheduled publish only creates a publish request; a reviewer still
  authorizes it. Topic research is told about upcoming events.
- **Changed** drafts get the products whose names match the topic first (with their images), not the first 60.
- **Architecture** new tables `app_settings`, `claude_usage`, `calendar_events`, `content_schedule`, column `articles.ai_notes_json` (migration 5).

## 2026-11-19 (Shipping pages load faster: the built board is cached)

Verified: 103 shipping tests (new: one build serves repeated requests, a new snapshot / team mark / 5 minutes
rebuilds it, 6 parallel requests make one build), 592 backend tests pass (the 1 failure also fails on 7cd0758),
54 frontend tests, build, smoke test, no new mypy or ruff findings. Locally a repeated Shipping request went
from 128 ms to 6 ms; on the hosting's small CPU each request rebuilt the board in ~2 s.

- **Changed** every Shipping request used to rebuild the whole board from the cached snapshot (every parcel
  enriched, Amazon laid over it, the reship / delivered rules). The built board is now kept per brand and reused
  until the snapshot is reloaded, a team mark or outcome changes it, or 5 minutes pass; parallel requests for one
  brand wait for a single build. After each background reload (scheduler, MCF sheet sync, stale cache) the "all"
  board is built in the background so the next page does not wait.

## 2026-11-19 (Shipping: a delivered order is never an alert)

Verified: 100 shipping tests (new: a no-tracking fulfilment on a delivered order, a last scan that says
"Delivered"), 589 backend tests pass (the 1 failure also fails on 7cd0758), 54 frontend tests, build, smoke test,
no new mypy or ruff findings. Live board: Critical 10 -> 7, Checks 152 -> 63 orders, "Dispatched without tracking
number" 105 -> 18; no delivered order is left in any alert list.

- **Changed** once ANY parcel of an order is delivered (Shopify, carrier, Amazon MCF, or a last scan that says
  "Delivered"), every other open parcel of that order is shown as Delivered and leaves Critical, exceptions, Checks,
  Reshipped and Unfulfilled. # RBP6462: DHL 2375772626 and 7282291785 delivered on 20 Oct; its fulfilment with no
  tracking number (dispatched 17 Nov) no longer shows "Dispatched without tracking number". This replaces the
  narrower rules (same-carrier split, sent after the delivery, still scanning), which kept those parcels open.
- **Changed** a parcel whose carrier's last scan starts with "Delivered" counts as delivered even when its status
  did not catch up.

## 2026-11-19 (Shipping: Unfulfilled tab; unfulfilled orders out of Critical)

Verified: 99 shipping tests (new: unfulfilled orders are never Critical, on their own list with waiting bands),
54 frontend tests (demo: the Unfulfilled tab total = its KPI, the shipment list has no not-dispatched order),
production build. Live board: 721 unfulfilled orders move to the new tab (357 waiting 9+ days, 17 with Amazon);
Critical goes from 367 to 10, all of them dispatched parcels.

- **Added** Shipping > **Unfulfilled** tab (`GET /api/shipping/unfulfilled`): every order with no parcel sent yet
  (Shopify unfulfilled, or with Amazon but not shipped), one row per order, longest waiting first, with the order
  date, days waiting (0-3 / 4-5 / 6-8 / 9+ filter), Amazon's status and the next step. An Overview tile
  "Unfulfilled orders (not sent yet)" opens it.
- **Changed** not-dispatched orders leave the shipment list, Critical, the delay KPIs and Checks; the summary's
  `stage.preDispatch` and the analytics "Not dispatched" bar count the Unfulfilled tab. The "Marked DONE but not
  fulfilled" check still sees them.

## 2026-11-19 (Shipping: an order another carrier delivered leaves Critical / exceptions)

Verified: 94 shipping tests (new: a USPS label that never moved while UPS delivered leaves the delay figures; a
same-carrier parcel, one sent after the delivery, and one still scanning stay), live board: 14 parcels move to
Reshipped (13 Critical 9+ days, 1 Yellow; 1 carrier exception), including #5680.

- **Changed** an order that has arrived counts as Delivered, not Critical or Reshipped: an open parcel is resolved as
  "Delivered" (by the order) when the parcel that replaced it was delivered, or when it is an extra Amazon parcel and
  every parcel on the Shopify order was delivered (#7254: TBA335054863307 said "delivery date unavailable" while
  both items arrived in TBA335061903868 and TBA335580914603). Live: 18 parcels in 17 orders (17 were Critical); the
  Reshipped list keeps only the 3 whose replacement is still on its way.
- **Changed** a parcel sent again by the same carrier counts too ("Delivered by a later parcel"): the delivered
  parcel was sent 3+ days after the stuck one (parcels sent together are a split and stay). # RBP6127 leaves Critical.
- **Fixed** an Amazon parcel missing from the Shopify order was never checked for a second MCF order, so #7254's
  first parcel (MCF 29 Sep, sent again 16 Oct and delivered) stayed Critical.
- **Changed** Checks > Exceptions shows one row per order, with every issue as its own tag (#6927 had a "Carrier
  exception" row and a "No movement" row). The type filter keeps an order that has that tag; `exceptions.total` and
  the type counts count orders, `exceptions.issues` the issues.
- Live board after the change: 153 orders in Checks (191 issues, no order twice); 21 parcels in Reshipped.
- **Changed** a fifth Reshipped signal, "Delivered by another carrier": an undelivered parcel leaves Critical,
  exceptions and every delay figure when a parcel of a different carrier delivered the same order, and the open
  parcel was sent at least 2 days before that delivery with no scan since. It is listed under Checks > Reshipped
  ("close the old fulfilment in Shopify"). Same-carrier parcels (possible splits), parcels sent after the delivery
  (exchanges, more items), parcels still scanning, and parcels with no known carrier stay on the board.

## 2026-11-18 (Fix: delivered DHL parcel on an older order still shown as critical)

Verified: 581 backend tests (new: a hub-only "failure" is Carrier unconfirmed, a failure with carrier events stays
critical, a team Delivered mark clears it), live board: #4434 leaves Critical (440 -> 439), no other parcel changes.

- **Fixed** #4434 (DHL 8695920855, delivered in Charlotte on 9 Oct) was "Critical 9+ days" with a carrier exception.
  The order is older than Shopify's 60-day window (the store app has no `read_all_orders` scope), so Flowmerce sees
  only the hub's copy: Shopify's last word "failure" (25 Oct) and no carrier events, so the earlier "delivered stays
  delivered" fix could not apply. Such a parcel is now **Carrier unconfirmed**: checked by hand on the carrier page and
  closed with the team's Delivered / Lost mark, never counted critical. Python only (`board.py`); no SQL to run.

## 2026-11-18 (Shipping: MCF sheet history; audit findings)

Verified: 583 backend tests (new: every tab with the MCF columns is read, a notes tab is ignored, the newest copy of an
MCF order wins across tabs, tab list from .env), and a live read of the sheet (1,124 rows, tab Tracking).

- **Changed** the daily MCF sheet copy reads every tab that has the `MCF id` and `Brand` columns, so the ERP team can add
  older MCF orders in the same tab or a separate one (e.g. `History`). `AMAZON_MCF_SHEET_TABS` can name the tabs.
- **Audit (read-only):** of 1,289 Amazon parcels whose tracking was typed into Shopify by hand (Sep 136, Oct 652,
  Nov 501), Shopify never receives scans: Shopify does not track Amazon numbers itself; only the Amazon Fulfillment app
  sends scans for orders it ships. The MCF sheet held MCF orders from November only (7 rows from October, none from
  September), so 886 such parcels had no delivery data. Requested: the ERP team adds September-October MCF orders.

## 2026-11-18 (Shipping: Resolved - delivered, lost, returned, refunded leave Critical)

Verified: 580 backend tests (team outcome out of Critical and the active total, kept on a fresh read, undo, bad
outcome refused; carrier "dispose" = lost, Amazon UNDELIVERABLE = returned, a delay stays a delay; a team "lost" parcel
mark moves to Resolved), production build, live board.

- **Checked** the 444 Critical orders against Shopify: none archived, none fully refunded, no returned / lost tags; 421
  are orders Shopify still shows unfulfilled. Delivered parcels and cancelled / fully refunded orders were already out.
- **Added** the team's outcome for an order: **Delivered / Lost / Returned / Refunded** buttons in the order panel
  (saved in Flowmerce with who and when, audited, undoable). The order leaves Critical and every active / delay figure.
- **Added** automatic outcomes from the carrier: "dispose of the shipment" / destroyed / lost = Lost; returned or
  returning to sender, Amazon UNDELIVERABLE = Returned. Live: 6 parcels (#5748, # RBP6808 lost; #6739, #8141, #8268,
  # RBP8257 returned). A team "lost" mark on a parcel also moves it to Resolved.
- **Added** the **Resolved** filter on the Shipments tab, showing each outcome and who set it.

## 2026-11-18 (Fix: parcels Shopify never got a carrier scan for were shown as critical)

Verified: 578 backend tests (new: a named carrier never scanned for 26 days is unconfirmed, one shipped yesterday keeps
its clock, one with real scans stays critical), production build, live board.

- **Fixed** a USPS / DHL / FedEx parcel with no carrier scan at all ran the delay clock and became "Critical 9+ days"
  with no evidence of a delay (e.g. # RBP7437: USPS delivered it on 22 Oct, the number was entered in Shopify on
  23 Oct and Shopify never received a scan). Like Amazon parcels, a parcel with no carrier update 3+ days after
  dispatch is now **Carrier unconfirmed**: checked by hand with the tracking link and the team's Delivered / Lost
  marks, never counted critical. Live: 46 parcels (36 USPS, 8 DHL Express, 1 FedEx, 1 DHL eCommerce); Red 9+ 488 -> 443.

## 2026-11-18 (Fix: delivered DHL parcels shown as critical after a stray carrier event)

Verified: the 105 upgrade test on a local Postgres (24 checks, new: a FAILURE event after DELIVERED keeps the parcel
and its shipment delivered), and the live Shopify data (6 affected DHL parcels).

- **Fixed** in `105_refresh_from_shopify_orders.sql`: the newest carrier event decided a parcel's status, so DHL's stray
  "FAILURE" events (no text, up to 18 days after "Delivered") turned delivered parcels into critical exceptions, e.g.
  # RBP6563, # RBP6411, # RBP6621, # RBP6658 and #7044 at the top of "Most critical". Once the carrier has scanned a
  parcel DELIVERED it now stays delivered, as in Shopify (which keeps its delivery time). Run the updated 105 in
  Supabase; the next refresh corrects the 6 parcels and closes their exceptions.

## 2026-11-18 (Fix: "Request failed (500)" on Refresh now)

Verified: 577 backend tests, production build, and Refresh now through the website: HTTP 200 after 30.2 s (was 500 at
exactly 30.0 s).

- **Fixed** Refresh now (and Sync MCF sheet now) showed "Request failed (500)" although the refresh finished. The
  website forwards `/api/*` to the Python server and Next.js gave up after 30 seconds; a refresh takes 25-35 s (read both
  Shopify stores, merge in Supabase, reload the Shipping data). `frontend/next.config.mjs` now waits up to 3 minutes.
- **Changed** the Shipping data reload runs its four Supabase reads at the same time (14.8 s -> 9.1 s), and the two
  Shopify stores are read at the same time.

## 2026-11-18 (Shipping: the MCF sheet is copied into Supabase daily at 09:00 IST)

Verified: 574 backend tests (09:00 IST schedule and catch-up, copy without names, failed / interrupted / concurrent
runs, Supabase-only reads, works before 111 and without 109, a parcel sent after a replacement order is not
"replaced"), 109 + 111 on a local Postgres (re-run in any order, unpacked-then-packed order, API data wins, closed to
browser keys, one copy at a time), the real sheet's 1,079 rows through table -> view -> board with the same figures as
reading the sheet directly, and the production build.

- **Added** `db/central/111_amazon_mcf_sheet.sql`: `ops.amazon_mcf_sheet` (one row per MCF id + parcel, no names) and
  its rows in `ops.amazon_mcf_packages` (columns `source`, `synced_at` added). 109 no longer replaces the view once
  111's table exists.
- **Added** `shipping/mcf_sync.py`: the daily copy at 09:00 IST (the sheet is refreshed around 04:30-05:00 IST), a
  catch-up copy when the server was off at 09:00, hourly retries after a failure, logged in `ops.sync_runs`.
- **Added** `POST /api/shipping/amazon-mcf/sync` and the **Sync MCF sheet now** button on the Data source card, which
  also shows the last and next copy and why a copy failed.
- **Changed** the Shipping page reads Amazon data only from Supabase; it no longer reads the sheet on a page load.
- **Fixed** a parcel shipped after a replacement order was placed was listed as replaced by it.

## 2026-11-18 (Shipping: Amazon MCF data from the MCF tracking sheet)

Verified: 566 backend tests (sheet column mapping, customer names never kept, IST dates, Supabase-then-sheet fallback,
unreadable-sheet reasons, same-day split is not a reship, Amazon parcel missing from a fulfilled Shopify order,
unfulfillable label, out for delivery), production build, and a dry run of the real sheet (1,079 MCF orders) against
the live board.

- **Added** `shipping/mcf_sheet.py`: reads the team's "Sellora MCF Tracking" Google Sheet through Flowmerce's Google
  service account (read-only scope). Supabase's `ops.amazon_mcf_packages` is used instead once it has rows.
- **Changed** the reship rule for Amazon: a second MCF order counts as a reship only when sent 3+ days after the
  first. In the sheet, 117 of 119 Shopify orders with several MCF orders were same-day splits.
- **Added** the check "Amazon parcel not on the Shopify order" (89 Amazon parcels whose tracking number is missing
  from a Shopify order that shows other tracking numbers, mostly FedEx / DHL).
- **Added** Amazon's OUT_FOR_DELIVERY status and the "Amazon cannot ship it (unfulfillable)" label.
- **Changed** the Data source card: shows the Amazon source (sheet / Supabase), or why the sheet could not be read and
  which service account to share it with.
- Dry-run effect on the live board: about 470 Amazon parcels move to delivered (most had no update in Shopify),
  86 unfulfilled orders become Amazon parcels, "carrier unconfirmed" falls from 1,381 to 1,011.

## 2026-11-17 (Shipping: Amazon MCF data loaded by the team)

Verified: 354 backend tests (Amazon delivery, unfulfilled order with an MCF order, not-shipped MCF order, cancelled MCF order, second MCF order = reship, ambiguous order number left alone), 109 on a local Postgres copy with sample Amazon API answers (including a check that no name, street or phone reaches the view), 54 frontend tests, production build, and the live page without 109 (unchanged).

- **Added** `db/central/109_amazon_mcf_intake.sql`: `ops.amazon_mcf_orders` (getFulfillmentOrder payloads) and `ops.amazon_mcf_tracking` (getPackageTrackingDetails payloads), loaded by the team as JSON, and the read-only view `ops.amazon_mcf_packages` (one row per package, no personal data).
- **Added** `shipping/amazon_mcf.py`: Amazon's word is laid over the board. A parcel with a tracking number Amazon knows takes Amazon's status; **Amazon DELIVERED = delivered in Flowmerce** with Amazon's time and events. An unfulfilled Shopify order with an MCF order becomes Amazon's parcels. A second MCF order for the same Shopify order is a fourth Reshipped signal.
- **Added** the Amazon data state (orders loaded, delivered, last loaded) to the Shipping page's Data source card.
- **Added** `docs/operations/amazon-mcf-data-loading.md` (what to load and how). The direct-read plan is marked replaced.

## 2026-11-17 (Shipping: Reshipped section; Amazon MCF direct-read plan)

Verified: 349 backend tests (reship rules, including "a split shipment is not a reship"), 54 frontend tests, production build, and the Checks tab on live data.

- **Added** the **Reshipped** section (Shipping > Checks, the "Reshipped" filter and an Overview tile): a parcel, or a not-dispatched order, that never arrived but was sent again is taken out of every delay figure and listed with the next step "close the old fulfilment in Shopify (or cancel the Amazon MCF order)". Signals: a replacement order whose note says "replacement for #NNNN" (same store); a later parcel of the same order with the same Shopify items (`ops.shipments.items`); the order note says reshipped / resent and a later parcel exists. First live run: 17 old parcels (11 Ridhi, 6 CPC), all through replacement orders. Notes are read only for orders that mention replacement or reshipping, and only the order number they refer to is kept.
- **Changed** the "note says DONE" list wording: DONE is the team's internal note that the shipping team handled the order, not proof of an Amazon shipment.
- **Checked** MCF tracking in Shopify: of the hub's Amazon packages with a tracking number, 99 have it in the Shopify order, 16 have no Shopify fulfilment, 3 have a different number. Of 2,071 Amazon / MCF parcels in Shopify, 764 got a delivery update and 1,283 never had any.
- **Added** `docs/plans/amazon-mcf-direct-read.md`: reading Amazon MCF through the Selling Partner API so that an order Amazon delivered is shown as delivered (matched by tracking number), with what to set up in Seller Central.

## 2026-11-17 (Shipping: Amazon MCF status from the hub)

Verified: 347 backend tests, 54 frontend tests, production build, 108 on a local Postgres copy (run twice), and the live board after 108 was run in Supabase.

- **Added** `db/central/108_flow_board_amazon.sql`: `ops.flow_board` gains `amazon_status`, `amazon_at`, `amazon_ref`, `amazon_tracking`, `amazon_checked_at` from the hub's own Amazon (MCF) check in `public.hub_orders` (packages with route `mcf`). An order Shopify shows as unfulfilled but Amazon has a package for becomes one `amazon` row per package instead of a "not dispatched" order. Supabase has no other Amazon table (checked with `supabase/find_amazon_tables.sql`).
- **Changed** the rules: an order Amazon shipped counts as dispatched (Amazon's tracking number and link); a parcel sent through Amazon (MCF, Amazon or unnamed carrier) with no carrier update is "check by hand", because Amazon reports delivery to neither Shopify nor Flowmerce; a package Amazon has not shipped keeps the clock from the order date.
- **Added** the problem type "Shipped by Amazon, unfulfilled in Shopify" (next step: mark it fulfilled in Shopify with Amazon's tracking number), an "Amazon says" column in the "note says DONE" list, and Amazon's status in the order drawer.
- **Note** coverage: the hub's Amazon data starts about 12 Oct 2026 and has no delivery status. At the first run: 22 unfulfilled orders have an Amazon package (16 shipped by Amazon), 18 of 163 "note says DONE" orders have an Amazon record. Full coverage needs Amazon's own data (Selling Partner API).

## 2026-11-17 (Shipping: the redesigned page on real data)

Verified: 345 backend tests (15 new for the page's rules), 54 frontend tests, production build, the new view on a local Postgres copy, and every tab opened in a browser against the live Supabase data (Overview, Shipments with filters, order drawer with the carrier timeline, Checks and exceptions, Analytics; a team flag set and removed again).

- **Added** `db/central/107_flow_board.sql` (also in `supabase/` and the one-file setup): the read-only view `ops.flow_board`, one row per tracking number, per fulfilment without a tracking number, and per undispatched order from the last 60 days. From the hub's order copy it takes only the destination city and state and a yes/no "note says DONE"; never the note text, names, street addresses, e-mails or phone numbers.
- **Added** `shipping/board.py`: days-in-stage categories (clock from order date before dispatch, from dispatch date after), no movement (5+ days without a scan), carrier unconfirmed (Amazon / unknown carrier with no carrier update; checked by hand, never critical), value at risk (order totals, each order once), "note says DONE but not fulfilled", six exception types, delivery performance (on time = by the end of the promised day; parcels without a promised date are left out of the share), carrier scorecard, CSV exports and the tracking-sheet preview (writes nothing). Cancelled and refunded orders are left out.
- **Changed** `/api/shipping/summary`, `/shipments` and `/shipments/{order}` to the new page's shapes; **added** `/analytics`, `/checks`, `/export/{shipments,escalation,verify}`, `/import/sample`, `/import/preview`, `/shipments/{order}/note`. The earlier per-parcel detail moved to `/api/shipping/parcel/{tracking_id}`. Refresh, team marks, `/carriers`, `/diagnostics` and `/export.csv` are unchanged.
- **Added** team actions on an order (checked, flagged for escalation, notes), stored in Flowmerce's own database (new migration: `shipping_order_marks`, `shipping_order_notes`) and written to the audit log; flagged orders join the escalation list. The order drawer also records team marks on parcels checked by hand.
- **Changed** the Shipping page to the redesigned frontend page with a Refresh now button and the real data-source status.
- **Changed** loading: the whole board is read once (about 14 seconds) and kept until the next refresh; the 15-minute refresh reloads it in the background, so pages do not wait. A team mark updates the kept copy at once.
- **Note** about 440 of the ~520 critical items are orders not yet marked fulfilled in Shopify 9+ days after ordering (many are also in "note says DONE but not fulfilled").

## 2026-11-17 (New look from the redesigned frontend, on real data)

Verified: 330 backend tests, 54 frontend tests, production build, and every page opened in a browser against the real backend (Home, Articles and an article, Topics, Publishing, SEO & traffic, Automation, Settings: Integrations, Brands, Data, Audit log, Shipping).

- **Changed** the web interface to the redesigned frontend from `D:\Flowmerce\frontend` (new sidebar and menu, Home, Articles, Settings section). It runs on **real data by default**; the synthetic demo data only appears if `NEXT_PUBLIC_FLOWMERCE_DATA_SOURCE=demo` is set on purpose. The old frontend is kept in `backups/frontend-before-redesign-20261117-154329/`.
- **Changed** old addresses (`/blogs`, `/seo`, `/workspace`, `/integrations`, `/audit`) now redirect to their new pages; their page files were removed.
- **Kept** the working Shipping page (Supabase, Refresh now, problems, carriers) inside the new layout. The redesign's own Shipping page (days-in-stage buckets, value at risk, checks, notes) is not used yet: the backend has no endpoints for it.
- **Added** to `GET /api/home`: article counts per brand, the daily Search Console clicks trend, and a Shipping snapshot (`shipping.service.home_snapshot`: parcels on the way, delivered in 30 days, delivery problems, no carrier updates, the four oldest open problems). The snapshot is `null` if Supabase is not set up or unreachable, so Shipping can never break Home.
- **Changed** demo wording that showed on real data (page title, Home labels, a Shopify draft hint in the article editor).

## 2026-11-17 (Shipping reads Shopify directly)

Verified: 39 Shipping unit tests pass; the new `105` tested on a local PostgreSQL 17 (upgrade over the earlier setup and fresh install; 20 checks incl. carrier events, real delivery time, ETA, cancelled fulfillments, delay opening/closing, no change on a second run). Ridhi's Shopify app answers on all 11 scopes. **Not yet verified:** `105` re-run in Supabase and the first live Ridhi load (owner step first); CPC keys still pending.

- **Added** `modules/shipping/shopify_source.py`: reads orders, fulfillments, tracking, line items and carrier events straight from each store's Shopify Admin API with the keys in `.env` (RIDHI_/CPC_SHOPIFY_*). Keys never go to Supabase; no customer details are read. First run per store: one bulk export of the last 60 days; later runs: changes since the last run plus a 2-hourly re-check of open parcels. One store failing never stops the other.
- **Added** `ops.shopify_orders` (in `105`) holding what Flowmerce read from Shopify; `ops.refresh_from_shopify_orders()` now prefers it over `public.orders.raw` for the same order: the newest carrier event decides the status, Shopify's own delivery time and ETA are used, and each carrier event becomes a scan (placeholder status scans are removed once real events exist). Carrier problems close when tracking moves on.
- **Changed** `service.refresh()` reads Shopify first, then merges; freshness pills add "Shopify direct (RBP/CPC)"; refresh toast names a store that could not be read. Added `scripts/shipping_refresh.py`.

## 2026-11-17 (Shipping reads the hub's public tables)

Verified: 32 Shipping unit tests pass; frontend production build passes; in-process API smoke test passes. `105_refresh_from_shopify_orders.sql` tested on a local PostgreSQL 17 with a copy of the live `public.orders` / `public.sync_runs` / `public.stores` data: fresh install and upgrade over the earlier setup both work, first refresh builds 1,690 shipments / 1,695 tracking numbers in about 0.5 s, a second refresh changes nothing, status changes, cancellations, exception closing and team marks behave as described. **Not yet verified:** the new SQL has not been run in Supabase (owner step); the full SEO pytest suite was not run (pytest not installed in `.venv`).

- **Fixed** every Shipping refresh failing with `column s.carrier_name does not exist`: the refresh expected the old tracker tables (`public.shipments` with tracker columns, `public.order_checks`, `public.manual_status`), which this database does not have.
- **Changed** the refresh to `ops.refresh_from_shopify_orders()` (`db/central/105_refresh_from_shopify_orders.sql`): reads `public.orders` and the Shopify fulfillments in `public.orders.raw`, plus the hub's `public.sync_runs` for freshness, for both stores. Still never writes to `public.*`. Shopify's `shipment_status` words are mapped through `ops.status_map`; each new word becomes one scan row timed by Shopify's update of the fulfillment; "delivered" uses that time and stays not carrier-confirmed. Fulfillments stored with only `createdAt` (5,051 on 2026-11-17) are skipped and reported as `fulfillments_incomplete`.
- **Changed** `ops.set_team_mark()` moved into `105`; `080_security.sql` grants read on `public.stores/orders/sync_runs` (not the tracker tables); `110_validate.sql` sections D–I check the new source; Shipping page freshness pills show "Flowmerce refresh" and the hub's "Shopify nightly check" per store, and the refresh toast reports skipped fulfillments.
- **Removed** `db/central/100_tracker_refresh.sql` and `ops.refresh_from_tracker()` (dropped by `105`); `SHIPPING_TRACKER_STORE` setting.
- **Added** `docs/shipping-schema-needs.md` (repo root `docs/`): what the hub's schema fails to capture for shipping and what to add.

## 2026-11-17 (Shipping module on the central Supabase database)

Verified: 27 Shipping unit tests pass (`python -m unittest discover -s tests/unit/shipping`); frontend production build passes; in-process API smoke test passes (SEO routes 200, Shipping reports `schema_missing` until the SQL is run). **Not yet verified:** the SQL has not been run in Supabase; the full SEO pytest suite was not run (pytest not installed in `.venv`).

- **Added** Shipping module `src/flowmerce/modules/shipping/` (Supabase REST client on `httpx`, rules, service, `/api/shipping/*` routes, 15-minute background refresh) and the `/shipping` page (Overview, Shipments, Problems, Carriers, detail drawer with scan history, team check, CSV export with formula guard).
- **Architecture** central database SQL in `db/central/` (schemas `ops` + `seo`), one-file `supabase_setup.sql`, repeatable `ops.refresh_from_tracker()` that never writes the tracker's `public.*` tables. See `docs/architecture/central-database.md`.
- **Fixed** (in Flowmerce's view of the data) parcels Shopify reports as `NOT_DELIVERED` / `DELAYED` being shown as "fulfilled" by the tracker; deliveries reported only by Shopify are now labelled not carrier-confirmed; carrier spellings unified.
- **Changed** `seo/app.py` mounts the Shipping routes and starts its refresher inside guards, so a Shipping failure cannot stop SEO. Sidebar gains an Operations → Shipping entry.
- **Added** `.env.example` Shipping variables (names only); scripts `shipping_inspect_supabase.py`, `shipping_smoke.py`, `build_supabase_setup.py`.

## 2026-11-14 (Batch A: data accuracy and sync reliability)

Code and tests written; **tests not yet run** (the development shell is blocked by the TEMP/TMP setting). Not verified against live Shopify or Google.

- **Fixed** Search Console URL variants (www/non-www, http/https, `?query`, trailing slash) overwriting each other: rows are now added together per page before saving (position weighted by impressions), as GA4 already did. Applies to the days each routine sync re-reads; older stored days change only through a reviewed re-sync.
- **Changed** demo data to an explicit demo mode (`DEMO_MODE`, default `false`). Normal mode reads only live-API and imported rows, never demo rows, even for a brand with no real data (the report says why it is empty). Demo mode reads demo rows only, so one report never mixes the two; loading demo data is refused outside demo mode; Home never shows synthetic figures; exports never contain demo rows in either mode; a banner marks every page in demo mode (`/api/auth/me` and `/api/home` return `demoMode`).
- **Fixed** the article "By article" view showing 0 for hidden drafts or articles published after the range: shown as no value.
- **Fixed** a failed scheduled refresh waiting 6 hours: retries after 30 min, 1 h, 2 h, 4 h, then every 6 h; the 6-hour timer counts successful runs only.
- **Fixed** two syncs of the same source and brand running at once (scheduler and Sync now): the second is refused with 409.
- **Fixed** integrations stuck on "syncing" after the server stopped mid-sync: marked interrupted at startup (last success kept).
- **Fixed** product pruning when the Shopify listing stopped at its page limit, the public feed assuming 50 entries per page, and Shopify's `Retry-After` being ignored.
- **Added** separate tracking of authentication, API access, sync and data received: the Test button stores its result (`details.lastCheck`) without touching the sync status; syncs store row counts, the latest data date and any gap; `GET /api/integrations` returns a `health` block per integration.
- **Added** an explanation for empty analytics ranges (`source.state`: not set up, not synced, syncing, sync failed, no rows, partial).
- **Added** `article.shopify_sync` (current sync path: Admin API or public feed) next to the unchanged `origin`, and `article.unpublished_in_shopify` (published here but hidden in Shopify; flagged and audited, never demoted automatically). Imported Shopify drafts are refreshed from Shopify only while nobody has edited them in Flowmerce.
- **Added** `python -m flowmerce.modules.seo.maintenance` (`db-report` read-only, `backup` verified, `resync-preview`, `resync-apply --confirm`) and `db.backup_database`.
- **Changed** `GA4_PROPERTY_ID` accepts `properties/123` and uses the number.
- No database schema change; no migration added.

## 2026-11-14 (Shopify: Dev Dashboard app credentials)

- **Added** client-credentials sign-in for the SEO module's Shopify connection: when `RIDHI_SHOPIFY_ADMIN_TOKEN` / `CPC_SHOPIFY_ADMIN_TOKEN` is empty, `<BRAND>_SHOPIFY_CLIENT_ID` and `<BRAND>_SHOPIFY_CLIENT_SECRET` (a Dev Dashboard app in the same organisation as the store) are exchanged for a short-lived Admin API token, cached in memory and refreshed once on a 401. A static `shpat_…` token still takes precedence. Settings documented in `.env.example`.
- Checked against the Ridhi store: shop found, `news` blog with 21 articles, 586 active products.
- 3 new tests (463 in total).

## 2026-11-07 (Flowmerce logo)

- **Added** the approved Flowmerce logo ("Concept B, Thread F") as `frontend/src/components/Logo.jsx` (`Logo`, `LogoMark`, `AppIcon`) with light and dark colour sets driven by `--fl-*` CSS variables in `globals.css`, and static SVGs in `frontend/public/brand/` (mark, logo, logo with tagline, on dark and on light; app icon).
- **Changed** the sidebar, loading splash and sign-in panel to use it, and replaced `frontend/public/favicon.svg` with the new app icon. The old four-petal mark was removed from `Icon.jsx`.
- Rebuilt by hand from the approved PNG image; swap in the designer's vector files when available.

## 2026-11-04 (AI job bridge: review fixes, round 5)

- **Fixed** a concurrency race in worker-health tracking: the dispatch failure and its `mark_error` now run in one transaction (both or neither), and `integrations/status.py` `mark_success` / `mark_error` accept an optional `at` (the moment the outcome was observed) so a delayed, older result can never overwrite a newer one (a tie goes to success; the failure audit line is written only when the row is). Callers that pass no `at` behave exactly as before; no schema change.
- 7 new tests (460 in total).

## 2026-11-04 (AI job bridge: review fixes, round 4)

- **Fixed** dispatch-failure handling in `_dispatch()`: the status check followed by a separate health update is gone. A dispatch error now goes straight to `_after_failure()` with the dispatch lease token, and the worker is marked unavailable only if that call actually applied a failure to this dispatch attempt. A worker that already reported `succeeded` or `failed` (or a job cancelled meanwhile) keeps its terminal state and result, uses no retry, and is not marked unavailable.
- 4 new tests (453 in total).

## 2026-11-04 (AI job bridge: review fixes, round 3)

- **Fixed** a callback-versus-dispatch race: a valid worker callback now releases the dispatch lease token (only the worker's inactivity deadline remains), so a dispatch request that times out afterwards cannot requeue or fail a job the worker is running; a late acknowledgement only fills missing identifiers and never overwrites newer callback state.
- **Fixed** the pause bypass: the runner no longer claims a paused brand's pending jobs, a manual retry of a paused brand's job is 423 `paused`, running jobs are not interrupted, cancelling still works, and resuming releases waiting jobs immediately. The dashboard shows "waiting: automation is paused" and disables Retry for a paused brand.
- **Fixed** malformed fields: `event_type` and `status` (callbacks) and `status` (worker acknowledgements) are type-checked before dictionary/set membership, so lists and objects give a controlled 400 / `invalid_response` instead of a `TypeError`.
- 76 new tests (449 in total).

## 2026-11-04 (AI job bridge: review fixes)

- **Fixed** synchronous Claude paths: `workflow.run_stage()` now queues topic research and content generation as AI jobs (`create_job`) instead of calling Claude in the request; the inline runners were removed so nothing can bypass the queue. Same for the topic "Draft with Claude" button (`POST /api/topics/{id}/article` answers 202 with the job, `articleId: null`) and the retry of an old failed AI run. Permissions, brand validation, pause and human approval are unchanged; non-AI stages run as before. The stage setup gap now accepts an external worker as a valid method. Automation shows "Queue AI job", opens the created job's status, and follows it; Topics sends you to Automation.
- **Fixed** lease ownership: every claim gets a unique lease token; every execution-side write requires that token **and** an unexpired lease; shutdown releases only its own runner's claims. Regression test with a real `Runner` (claim, expire, reclaim, stale result rejected).
- **Fixed** external worker readiness: `WORKFLOW_WEBHOOK_SECRET` is required (provider status `missing: webhook_secret`, 412 on creation, waiting jobs are not dispatched); an unsafe `AI_CALLBACK_URL` is reported; the secret is never sent to the worker.
- **Fixed** idempotency: a key is bound to a fingerprint of brand, task type and normalised input (409 `idempotency_conflict` on any difference); replays survive a used-up topic; concurrent duplicates are safe.
- **Fixed** topic count: a topic research job records its requested (or default) count and a result with more topics is rejected with nothing created.
- 54 new tests (373 in total).

## 2026-11-04 (AI job bridge: Flowmerce <-> Claude)

- **Added** persistent AI jobs ([ADR 0009](docs/decisions/0009-ai-job-bridge.md)): migration 2 adds `ai_jobs` and `ai_job_events` (additive; existing data untouched); `services/ai_jobs.py` (state machine, de-duplication by idempotency key or active input, atomic claim with leases, bounded runner, recovery, graceful shutdown, retry policy), `services/ai_results.py` (strict result validation; results become `proposed` topics or one `draft` article only), `integrations/ai_worker.py` (external worker contract v1: https/loopback only, bearer token, `Idempotency-Key`, no redirects, retry classification, `Retry-After`, bounded backoff).
- **Added** API `GET/POST /api/ai/jobs`, `GET /api/ai/jobs/{id}`, `POST .../retry`, `POST .../cancel`; an **AI jobs** card on Automation (provider state, progress, history, retry, cancel, new job) and an **AI job execution** card on Integrations. With no executor configured, job creation answers 412 `pending_setup` and creates nothing.
- **Changed** `POST /api/hooks/workflow`: the secret is checked before the body is read; the body is capped at 64 KB of actual bytes (413 otherwise); a body with `job_id` is an AI job callback (strict fields, `event_id` idempotency, per-job `sequence` ordering, stale/finished/out-of-order rejection, progress never backwards, one transaction, audited). Same route and `X-Workflow-Secret` header.
- **Changed (behaviour)** the legacy webhook body (no `job_id`): an invalid or missing `status` is now 400 instead of silently `succeeded`; `result` is refused; timestamps are validated. It still logs one run row per call and is due for retirement (roadmap F15).
- **Changed** `integrations/claude.py`: classified errors (`ClaudeError`, still a `RuntimeError`), explicit timeout, bounded retries for rate limits / 5xx / connection errors (never auth, invalid request or timeouts), usage metadata without prompts or keys. `workflow.py` shares its context builders with AI jobs; a run that belongs to an AI job is retried from the AI jobs list; the startup sweep leaves active jobs' runs to the job recovery.
- **Not done / not verified:** no live Anthropic or worker call was made (tests use a mocked Claude and a loopback fake worker); no standalone worker service; single process per SQLite file only; no in-app rate limiting (gateway job).
- 241 new tests (319 in total).

## 2026-11-04 (Shipping module removed)

- **Removed** the whole Shipping module so it can be built separately on another device and merged back later: `modules/shipping`, the `/shipping` pages and components, its tests, `scripts/import_shipping_data.py`, `db/master_shipping.sql`, ADRs 0007 and 0008, the `SHIPPING_*`, SMTP, `ALERT_*`, Supabase and `TRACK17` settings in `.env.example`, the `shipping:update` permission, the shipping sync in the scheduler and the shipping checks in `scripts/ci_smoke.py`.
- Removed the six `shipping_*` tables from `data/blog-ops.sqlite` and moved `data/master.sqlite`, `data/shipments.json`, the shipping backups and the incoming tracker folders out of the repository (copy kept outside it).
- Left the planning documents (`docs/01`-`03`, `db/schema.sql`, `architecture-map.html`, product handoff) unchanged: they describe the target design.

## 2026-10-31 (Shipping: master database schema, schema only)

- Added the planned **master database schema** from the owner's "Ridhi Shopify Database" design ([ADR 0008](docs/decisions/0008-master-database-for-shipping.md)): the tables `stores`, `orders`, `items`, `shipments` and `events` with the design's names and columns, created empty in `data/master.sqlite` at startup, plus the matching Postgres DDL for Supabase (`db/master_shipping.sql`). **Nothing fills the tables.**
- Removed an overreach from the first attempt (a Shopify sync into the tables, a "Sync master data" card, API endpoints and a 6-hourly background job). The filled database (54 MB, with customer details) was moved to `backups/` and not deleted.
- 3 schema tests.

## 2026-10-31 (Shipping rebuilt around orders, and the rules added since)

Owner decisions: classify by delivery status, delay measured in days from the fulfilled date, the same days for every carrier.

- **Order-level model** (`modules/shipping/orders.py`, `/api/shipping/orders...`): every order is in one group: Delivered, In transit (0-3 days), Delayed (yellow 4-5, orange 6-8, red 9-12, critical 13+), Not refreshed, Unfulfilled, Lost / missing (team mark, or no carrier update for 14+ days), No tracking ID and No carrier tracking. Needs action is an overlay: no scan for 5+ days and a delivery that took 13+ days. Pages: Overview, Orders (with an order drawer and a team check per shipment) and Analytics (transit time per carrier).
- **Unfulfilled** orders are their own section with no delay tier: the app tracks the shipment, so the clock starts when the order is marked fulfilled.
- **Delivered by rule:** an order whose note says DONE while Shopify shows it unfulfilled is Amazon MCF and counts as delivered once 5+ days old (tag "Amazon MCF"); a mixed order whose partner-carrier parcels (DHL, USPS, FedEx, ...) are delivered and whose only open parcels are Amazon's counts as delivered (tag "Amazon part unconfirmed"). A team mark of lost still wins.
- **Not refreshed:** Shopify only returns orders from the last 60 days, so an older open order stops updating (e.g. #4368). Such an order is no longer counted as In transit / Delayed; the real fix is the `read_all_orders` scope.
- **Tracking-service lookup** (`tracking.py`, "Check with tracking service", `TRACK17_API_KEY`) for parcels Shopify never marks delivered. Not verified against the live service.
- Tried and **reverted** at the owner's request: counting archived Shopify orders as delivered (it emptied Delayed), keeping lost/missing out of every total, hiding phantom rows with a re-check button.
- Current data (orders): delivered 2,985; in transit 209; delayed 322; not refreshed 10; unfulfilled 392; lost / missing 16; needs action 29.

## 2026-10-30 (Shipping: packages fulfilled by hand)

- New category **"Fulfilled by hand, tracked package delivered"** (`covered`). A package with no tracking number (marked fulfilled by hand in Shopify, e.g. MCF orders) used to stay "carrier unconfirmed" even when the order's tracked packages were delivered. It is now covered when Shopify says the whole order is FULFILLED and every package that has a tracking number is delivered. It leaves the unconfirmed queue and the active counts, has its own tag, count (Overview legend, Shipments tile, quick view, Checks tile) and `view=covered` filter, and a team mark on the package still overrides it. Nothing is changed in Shopify or deleted. On the current data: 108 packages covered, unconfirmed 811 -> 700 (e.g. order #5311). Amazon tracking is a separate piece of work.

## 2026-10-30 (Shipping live data import)

- Imported the live tracker data from Supabase (read-only): 4,409 shipments, 35 sync runs, 3,753 order checks, 38 manual marks; the 104 stale rows from the old 17 Oct snapshot were removed with the new `--prune` option (backups taken first). Counts now match the owner's live dashboard (1,089 active, 786 unconfirmed, 21 stuck, 195 on track, 32 yellow; critical and orange differ by one because a shipment crossed a threshold between the screenshot and the import).

## 2026-10-30 (Shipping data capture, second pass)

### Fixed / Added
- Compared with the owner's live tracker screenshots: the classification logic matches the original dashboard exactly (cross-checked against the original JavaScript on the same file: identical counts), so the differences came from data. The delivered `shipments.json` is a 17 Oct snapshot (the newer zip's copy is byte-identical), and the live dashboard also reads Supabase tables that were not in either zip.
- Ported the newer tracker code: order total / currency on every shipment (value at risk), order checks (Shopify note, fulfilment and financial status) saved on each sync, cancelled / refunded orders left out, hourly refresh when credentials are set, the daily alert digest (`alerts.py`, manual `POST /api/shipping/alerts/send`; needs SMTP in `.env`, nothing is scheduled).
- `scripts/import_shipping_data.py --from-supabase`: read-only copy of shipments, sync runs, order checks and manual status from Supabase (needs `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY` in `.env`; dry run, backup and verification as before). Schema version 2 adds the new columns to existing databases.
- Overview: "Since your last visit" banner, Print summary, a 7 / 30 day / all-dates range for the weekly chart, and a Delivered link.
- Tests: 12 new (order totals, order checks, schema upgrade, Supabase import with a fake server, alert digest).

### Not done
- Command palette (Ctrl+K), notifications bell and the dark theme toggle from the original dashboard; the live Supabase data itself (needs the owner's credentials or exports).

## 2026-10-30 (Shipping module)

### Added
- **Shipping module** integrated from the delayed-order-tracker project ([ADR 0007](docs/decisions/0007-shipping-module-and-database.md)): `src/flowmerce/modules/shipping/` (repo, schema, aging, normalize, carriers, shopify, sync, service, importer, api), endpoints under `/api/shipping/...`, and the `/shipping` pages (overview, shipments, analytics, checks) in Flowmerce's design with a shipment drawer, quick views, filters, server-side paging, CSV exports (escalation, verify, filtered), team check for Amazon/unknown carriers, notes and a Home card.
- Five `shipping_*` tables in the Flowmerce SQLite database (SEO schema untouched); `scripts/import_shipping_data.py` (dry run, backup, verification). 3,524 shipments and 5 sync runs imported and verified.
- Read-only Shopify sync (`read_orders`, `read_fulfillments`, client-credentials token); scheduler refresh every 12 hours when credentials exist; `shipping:update` permission; `SHIPPING_*` settings in `.env.example`.
- Ported tracker tests (42) and new HTTP tests; `ci_smoke.py` checks the shipping API and routes.

### Changed
- Lost on purpose: the Supabase login, the GitHub Actions daily trigger and the Chart.js CDN; notes moved from browser storage to the database. Ruff and mypy exceptions added for the ported code (roadmap B8).

### Validation
- `pytest -q` 129 passed; `ruff check .` and `mypy` pass; `npm run build` succeeds; `ci_smoke.py --web` all 42 checks pass; browser check on the real imported data (overview, shipments with filters, paging and drawer, analytics, checks).
- **Not verified:** a live Shopify sync, `manual_status` / `order_checks` data, Supabase, and the GitHub CI run.

## 2026-10-30 (Ridhi keyword workbook, read-only)

### Added
- `modules/seo/services/keyword_file.py` and `GET /api/keyword-file`: read the newest `data/ridhi-keyword-db-*.xlsx` (sheets Keyword DB, New keywords, Opportunities) without writing to the database or the file. Numbers are taken only from the sheet (blank stays blank). Ridhi only.
- `frontend/src/views/KeywordFile.jsx`: "Ridhi keyword research" section on Topics & keywords (All / Opportunities / New this run, cluster filter, search, volume, KD, Search Console figures, recommended action).
- `tests/unit/seo/test_keyword_file.py`.

### Validation
- `pytest -q` 78 passed, `ruff` and `mypy` pass, `npm run build` succeeds; browser check against the real workbook showed 170 keywords (44 opportunities, 55 new).

## 2026-10-29 (Next.js JavaScript frontend, one launcher)

### Changed
- **Frontend migrated from Vite + React Router + TypeScript to Next.js 15 (App Router) + React 19 in JavaScript/JSX only** ([ADR 0006](docs/decisions/0006-nextjs-javascript-frontend.md)). All 33 files under `frontend/web/src` were converted to `.js`/`.jsx` under `frontend/src` (`pages/` became `views/` so it cannot clash with Next.js's Pages Router) and routing moved to real route folders in `frontend/src/app/` (`blogs/[id]`, `workspace/[brand]`, ...). `frontend/web/` (including `index.html`, `tsconfig.json`, `dist/`), `vite.config.ts`, `main.tsx` and `App.tsx` were removed; `package.json` now depends on `next`, `react` and `react-dom` only, with scripts bound to `127.0.0.1`.
- `frontend/next.config.mjs` forwards `/api/*` to `http://127.0.0.1:8787`, redirects `/login` to Home and adds basic security headers. `components/Providers.jsx` loads the local operator (`/api/auth/me`) and opens the dashboard directly.
- **Only working pages are visible.** The sidebar and Home list Home and the SEO & Blog pages. Planned projects, shared "planned" pages, future-scope entries and Home's demonstration-data mode were removed from the UI; unknown addresses (including `/users`, `/shipping`, `/approvals`) show a not-found page with a link to Home. `Login`, `Planned` and `Users` sources are kept but not mounted. No database rows were touched.
- `modules/seo/app.py` no longer serves `frontend/web/dist` (API only; strict `default-src 'none'` CSP on its responses).
- `scripts/run_flowmerce.py` (new) starts the API on 127.0.0.1:8787 and Next.js on 127.0.0.1:3000, opens the browser and stops both on Ctrl+C, with clear errors for missing Node/npm, failed installs and busy ports. `scripts/run_seo.py` forwards to it; `run_seo.bat` calls the new launcher.
- `scripts/ci_smoke.py` rewritten for local operator mode (no sign-in; `--web` also starts the built frontend and checks its routes). `.github/workflows/ci.yml`: the frontend job runs `npm ci` and `npm run build` (no type-check); the smoke job builds the frontend and runs `ci_smoke.py --web`. `.gitignore`: `frontend/.next/`, `frontend/out/`.
- Documentation: `PROJECT_RULES.md` (Python backend, Next.js/JavaScript frontend), README, setup, roadmap, system overview, folder structure, file registry, CI and troubleshooting guides, ADR 0002 note, ADR 0005 update and new ADR 0006.

### Added
- `tests/unit/test_frontend_javascript_only.py`: fails if TypeScript or Vite files or dependencies return, if the App Router routes are missing, or if unfinished pages are mounted.

### Validation
- `pytest -q`: 75 passed. `ruff check .` and `mypy`: pass. `npm run build` (Next.js 15.5.28): succeeded. `python scripts/ci_smoke.py --web`: all 35 checks passed (run on port 8799). A browser check on an isolated instance confirmed `/login` lands on Home with no sign-in, Home shows real empty records and the sidebar lists only working pages.
- **Not verified:** a full `run_flowmerce.py` start on ports 8787/3000 (an older API process, not started by this work, occupied 8787 and was left running; only the "port in use" error path was exercised), the GitHub CI run, a connection from another computer, and anything against the real database or live services.

### Not done
- No frontend unit tests or linting; Next.js 16 not adopted; `.env.example` may still mention the ignored `ADMIN_PASSWORD`; the `Host`-header check against DNS rebinding (F14).

## 2026-10-29 (local operator mode)

### Changed
- **No sign-in; local computer only** ([ADR 0005](docs/decisions/0005-local-operator-mode.md)). The dashboard opens without an email, password or session. `modules/seo/app.py` refuses every request that does not come from a loopback address (403 `local_only`) before serving the dashboard, its assets or any API path; missing or unparsable addresses fail closed and forwarded-IP headers are ignored. The only exemption is `POST /api/hooks/workflow`, which keeps its own `X-Workflow-Secret` check. The CSRF header, permission checks, audit log and live-publishing safeguards are unchanged.
- Local requests act as the first active administrator record (`auth.local_operator`). `GET /api/auth/me` returns it with its permissions; `POST /api/auth/login` and `/api/auth/password` answer 410 and verify nothing; `/api/auth/logout` is harmless.
- First-run bootstrap creates an administrator record if no active administrator exists, even when other users exist, and never generates, shows, logs or writes a password (`ADMIN_PASSWORD` is ignored; an old `data/initial-admin.txt` is left in place and unused).
- Frontend: `App.tsx` loads the operator and opens the dashboard directly (`/login` redirects to Home); `Shell.tsx` shows a "Local operator mode" indicator instead of the account menu, password change and sign-out; `Users.tsx` is a read-only list with a note.
- Tests: `tests/integration/seo/test_http.py` rewritten and `test_home.py` updated for loopback and remote clients; `tests/fixtures/seo.py` gained client helpers.

### Validation
- 70 Python tests pass (34 before), `ruff check .` and mypy pass, `npm run typecheck` exit 0, `npm run build` succeeded. A browser check on an isolated test instance confirmed the dashboard opens directly, `/login` redirects, the controls are gone and the existing SEO pages load.
- **Failing / not verified:** `scripts/ci_smoke.py` now fails (it signs in with the old first-run password), so the CI `Smoke test` job would fail if pushed; a connection from another computer over a real network was not tried; nothing was run against the real database.

### Not done
- `scripts/ci_smoke.py`, `docs/operations/ci-cd.md`, `docs/operations/troubleshooting.md` and `.env.example` still describe sign-in (outside the approved files). `Login.tsx` is unused but kept. A `Host`-header check against DNS rebinding was not added.

## 2026-10-29 (CI, Stage A)

### Added
- `.github/workflows/ci.yml`: continuous integration on GitHub Actions. Jobs: `Python 3.12` and `Python 3.14` (`pip install -e ".[dev,seo]"`, `ruff check .`, `mypy`, `pytest -q`); `Frontend` (Node 24, `npm ci`, `npm run typecheck`, `npm run build`, built UI saved as an artifact); `Smoke test` (boots the app on a throwaway folder). No secrets, read-only permissions, Actions pinned to commit hashes.
- `.github/dependabot.yml`: weekly update pull requests for pip, npm and GitHub Actions.
- `scripts/ci_smoke.py`: Python smoke test (12 checks) usable locally and in CI.
- `docs/operations/ci-cd.md` and `docs/decisions/0004-ci-cd-github-actions.md`.

### Changed
- Roadmap F1 (CI) now Implemented, not yet run on GitHub; new F12 (deployment) recorded as Planned and awaiting approval. README, setup and file registry updated.

### Validation
- `scripts/ci_smoke.py` ran locally twice (with and without the built UI): all checks passed, no temporary folders left behind; `ruff check .` passes; the 34 Python tests, mypy, `npm run typecheck` and the build still pass. The pinned Action hashes were verified against GitHub's API.
- **Not validated:** the workflows have not run on GitHub; the YAML could not be machine-parsed locally; Python 3.12 and Linux have not been exercised.

### Not done
- Deployment, release artifacts and a container image (not approved); GitHub settings (branch protection, Dependabot alerts) are manual steps for the owner; `docs/architecture/folder-structure.md` does not yet list the new `.github/` folder.

## 2026-10-29 (Home: real SEO data, Stage 1)

### Added
- `GET /api/home` (`modules/seo/api.py`, new `modules/seo/services/home.py`): a read-only summary of real SEO & Blog records for the Home page. It needs the `view` permission, supports `?brand=`, and returns a fixed 28-day metric window ending 3 days before today, each metric with its source. Approvals use the same role filtering as `/api/tasks` (review, publish authorization and topic decisions only). Alerts reuse the existing alert logic; jobs come from `workflow_runs`; syncs from `integration_status` (attempted integrations only, no error text). "Latest reports" is always empty with an explanation, because dated reports do not exist. Figures from synthetic demo fixtures are never returned as metrics: they are withheld and flagged (`withheld`, `demoFixturesLoaded`).
- `tests/integration/seo/test_home.py`: 11 tests (authentication, permission, role filtering, brand filter, unavailable sources, real-versus-demo separation, no secrets, no mutation).

### Changed
- `modules/seo/api.py`: the task-building logic of `/api/tasks` moved into `_tasks_for()` (behaviour unchanged) so `/api/tasks` and `/api/home` agree.
- `frontend/web/src/lib/home.ts`, `pages/Home.tsx`: demo mode now defaults to OFF; with it off Home shows real records from `/api/home` (with loading, error and empty states), with it on it shows a small synthetic sample and makes no request. The two are never mixed. The fictional Meta ads, shipment, conversion and landing-page demo rows were removed; the sample covers only the SEO & Blog project and every row says "Sample".
- `frontend/web/src/components/Shell.tsx`: `/publishing` is requested only on SEO pages, `/tasks` only on SEO pages and Home, and the Tasks control is shown only there (previously both ran on every route change).
- `frontend/web/src/pages/Login.tsx`: sign-in tagline "Ecommerce in a Flow." and description "A shared workspace for your e-commerce operations and growth."

### Validation
- 34 Python tests pass (23 existing + 11 new), `ruff check .` and mypy pass; `npm run typecheck` exit 0; `npm run build` succeeded. Browser checks on an isolated test instance (temporary folder, seeded test records, no `.env`): sign-in text, demo off by default, real values and sources, CPC demo fixtures withheld, request counts per route, demo mode on and off. Not run against real data or live accounts.

### Not done
- The Planned project cards still say "Latest report: No reports yet" (`components/home.tsx` was outside the approved scope). Home still has no data for the unbuilt projects, by design.

## 2026-10-29 (branding fix)

### Changed
- `frontend/web/src/pages/Login.tsx`: sign-in page heading "Blog Ops" -> "Flowmerce". `frontend/web/src/styles.css`: first-line comment updated. `frontend/package.json`: name `flowmerce-web` and an accurate description (the UI must be built; `dist/` is git-ignored).
- Roadmap F8 updated.

### Not changed
- `package-lock.json` (its root name is still `blog-ops`); the blog-specific sign-in tagline.

### Validation
- `npm ci --dry-run` exit 0 and lockfile unchanged; `npm run typecheck` exit 0; `npm run build` succeeded and the built assets contain no "Blog Ops"; 23 Python tests and ruff pass. The sign-in page was not re-opened in a browser.

## 2026-10-29 (main dashboard)

### Added
- Shared application shell and Home / Morning Brief page in `frontend/web/src`: `lib/routes.ts`, `lib/home.ts`, `pages/Home.tsx`, `pages/Planned.tsx`, `components/home.tsx`. Home shows module cards for the six projects (real status chips), demonstration-only metrics, approvals, alerts, reports and job activity (all badged "Demo", switchable off to show empty states), and quick navigation. Unbuilt pages and Merchandising Automation (future scope) use a shared "Planned" page with no controls.
- Icons `home`, `library`, `settings`.

### Changed
- `Shell.tsx`: Flowmerce name and tagline "Ecommerce in a Flow"; sidebar generated from the route registry; SEO pages grouped under SEO & Blog Content; date picker and search only on SEO pages; skip-to-content link.
- `App.tsx`: `/` is now Home; the former Overview is at `/seo`; all other SEO addresses unchanged.
- `index.html` title; `styles.css` additions (reuses existing tokens).
- `docs/development/setup.md` (Node and git-ignored `dist` instructions), README, folder structure, system overview, file registry, roadmap (module names and order from the handoff, priorities reconciled).

### Not done
- Backend data for Home (no API, no live integrations, no approvals or jobs); dark theme; sign-in page still says "Blog Ops"; no frontend lint or tests; not checked with real data.

### Validation
- `npm run typecheck` exit 0; `npm run build` succeeded; 23 Python tests, ruff and mypy pass; browser checks on an isolated test instance (all routes, brand switching, phone and tablet widths, keyboard focus). One contrast defect found and fixed (status tag text 2.77:1 to 4.99:1).

## 2026-10-29 (approval policy)

### Added
- `PROJECT_RULES.md` section 11: phase-based file-modification policy. Setup-phase permission has ended; every product-development change now needs the owner's explicit approval. Documentation only.

## 2026-10-29 (product handoff)

### Added
- `docs/product/Flowmerce_Project_Handoff.md`: the owner's product specification, copied unchanged from Downloads (identical per byte comparison). Documentation only.

## 2026-10-29 (module priority)

### Changed
- `docs/development/roadmap.md`: recorded the owner's decision that SEO & Blog Automation is the first module, added a blueprint-vs-code gap table for it, updated the recommended next task. Documentation only.

## 2026-10-29 (rules and roadmap)

### Added
- `PROJECT_RULES.md`: permanent engineering rules, approval requirements, reporting and handover rules (records existing ADR 0001/0002 approvals; decides nothing new).
- `docs/development/roadmap.md`: actual status of every component, open decisions (SQLite vs PostgreSQL, UI framework, module priority) and last check evidence. Documentation only; no code, test, schema, frontend or dependency changes.

### Changed
- `README.md`, `docs/FILE_REGISTRY.md`: links and entries for the two new files.

## 2026-10-29 (GitHub)

### Added
- Remote `origin` = `https://github.com/RidhiBlockPrint/Flowmerce.git`. The remote's placeholder initial commit was merged (our README kept) and `main` pushed as a fast-forward, tracking `origin/main`.

## 2026-10-29 (git)

### Added
- Git repository initialised on branch `main` with one initial commit; `.env`, `data/`, `backups/` and `.venv/` verified as ignored.

## 2026-10-29 (blog-ops removed)

### Removed
- Original `blog-ops/` folder (code duplicated in `src/flowmerce/modules/seo` and `frontend/`). Its `make_zip.py` and local `.venv` were not carried over.

### Changed
- `.env`, `data/` and `backups/` moved from `blog-ops/` to the repository root (verified byte-for-byte; the module opened the database and found 1 user). `.gitignore` and ruff exclusions no longer mention `blog-ops`. README, setup, troubleshooting, system overview, folder structure, registry and ADR 0003 updated.

### Validation
- 23 tests pass after the removal.

## 2026-10-29 (verification)

### Fixed
- `pyproject.toml`: added the legacy `blog-ops/` folder to ruff `extend-exclude`; `ruff check .` previously reported 829 errors, all in that untouched copy. Now passes.

### Fixed (migration completed)
- Copied the missing backend files (`auth`, `config`, `db`, `permissions`, `util`, `cli`, `main`, `services/*`, `integrations/*`) from `blog-ops/backend` into `src/flowmerce/modules/seo/`; `config.ROOT` now resolves to the repository root (override `FLOWMERCE_ROOT`); `cli.py`/`main.py` docstrings point at the new module path.
- Migrated the tests: `blog-ops/tests` -> `tests/unit/seo/test_core.py`, `tests/integration/seo/test_http.py`, fixtures in `tests/fixtures/seo.py` (registered via new `tests/conftest.py`; imports `backend.` -> `flowmerce.modules.seo.`).
- Validation: 23 tests pass, `ruff check .` and strict `mypy` pass, and a smoke test of `startup()` returned 200 for `/` and `/api/docs` with a temporary data dir.

### Found, not fixed
- The entry below lists migrated tests (`tests/unit/seo`, `tests/integration/seo`, `tests/fixtures/seo.py`) and a "23 tests pass" result. Those test files are not on disk; `pytest` collects 8 tests (all foundation tests) and they pass. Original tests remain in `blog-ops/tests/`. Needs a decision on re-migrating them.
- The test `test_python_dash_m_health` requires `pip install -e .` (use a venv); it fails against a bare interpreter.

## 2026-10-29 (later): blog-ops migrated into the new structure

### Architecture
- `blog-ops/backend` copied to `src/flowmerce/modules/seo` (relative imports unchanged); `blog-ops/web` + npm/Vite config copied to `frontend/`; tests split into `tests/unit/seo`, `tests/integration/seo` with shared fixtures in `tests/fixtures/seo.py`.
- Integrations (`shopify`, `google`, `claude`, status) stay inside `modules/seo/integrations` for now: they import the seo module's config and error types, so moving them to the top-level `integrations/` would invert the dependency direction.

### Changed
- `modules/seo/config.py`: `ROOT` is now the repository root (override `FLOWMERCE_ROOT`); `.env` and `data/` are read from there. `modules/seo/app.py` serves `frontend/web/dist`.
- `run.py` -> `scripts/run_seo.py` (installs `.[seo]` from `pyproject.toml`); `run.bat` -> `scripts/run_seo.bat`; `.vscode/` and `.env.example` merged into the root.
- `pyproject.toml`: new `seo` extra (dependencies from `blog-ops/requirements.txt`), pytest import mode and paths, ruff/mypy exclusions for legacy code.

### Not done
- Original `blog-ops/` not removed; `make_zip.py` not migrated; `.env`, `data/` and backups not copied (secrets/data); frontend not rebuilt or type-checked (no Node run); no git repository initialised.

### Validation
- 23 tests pass (15 migrated blog-ops tests + 8 foundation tests) on Python 3.13; the baseline of the original blog-ops was 15/15. Server smoke test: `/` and `/api/docs` return 200 with a temporary data directory.

## 2026-10-29

### Added
- Python engineering foundation: `pyproject.toml`, `src/flowmerce/` package (`config`, `core`, `modules`, `main`), CLI commands `version` and `health`.
- Tests: 4 settings tests, 3 CLI unit tests, 1 process-level integration test.
- Root `.gitignore` and `.env.example`.
- Documentation set under `docs/` (architecture, development, operations, FILE_REGISTRY, ADRs 0001-0003).

### Changed
- Root `README.md` rewritten to describe real status. The previous version (planning-draft status and file table) is preserved verbatim as `docs/architecture/planning-v0.1-readme.md`.

### Architecture
- ADR 0001: Python-first. ADR 0002: owner-approved exceptions (TypeScript/JavaScript for web UI, SQL for schema). ADR 0003 (proposed): migrate `blog-ops` into the new structure.
