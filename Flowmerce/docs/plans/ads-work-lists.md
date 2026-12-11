# Plan: Ads and Creative as work lists, as easy as the sheets

**Update 11 Dec 2026: the Ads pages of part A are deleted** (owner: "Yes, delete them"). Ads > Today now lists the
media buyer's work (`docs/plans/ads-today.md`); Start here, steps 1 to 6, Tests and `ADS_BUYER_PLAN` are gone. The
live offer moved to Ads > Rules, and winners move to the product's scaling campaign that spent the most (no hand
choice). Part B, the Creative briefs, stays. The rest of this plan is kept as the record of what was decided.

Status: **written and reviewed 10 Dec 2026. Part A approved by the owner ("Yes, build part A", 10 Dec 2026) with
the proposed answers in section 9, and built behind `ADS_BUYER_PLAN` (local only).** Part B built 10 Dec 2026 with
the table figures (hook and hold rate, row funnels, sorting, hooks tested; see the changelog), uncommitted and behind
`CREATIVE_VERSION_BRIEFS`; not in part B and still waiting: step 7 Judge the tests, the Done → step 3 hand-off and
holding back the losing copy (part C), and part D. Built in part A, and what was held back:
- Done: Start here with the six steps, the offer questions and the golden rules; the menu in the sheet's order with
  the classic pages under Advanced; steps 3 to 5 as their own pages; Text A, B and C on copy tests; "Write all empty
  texts" on steps 1 and 4; Ad ID on Stop losing ads; re-tests after 7 days (decision 4); on All, each plan page shows
  Ridhi, then Cotton Print Club (decision 5), one request per brand. Measured 10 Dec on the local app: Ridhi's plan
  answer 0.9 s cold, CPC's 0.8-1.1 s, under 0.1 s while kept (5 minutes), so under the 2 s line in 6.1.
- Held back: dropping the All/Meta/Google switch on plan pages (6.5), a small change kept for part C.
- Decision 7 (raise the allowance to $6 for the first week) matters for part B; part A's texts cost about $0.02 each.

Words used below: **ABO** = a testing campaign (each ad set has its own budget); **CBO** = a scaling campaign (the
campaign shares one budget); **post ID** = the Facebook post behind an ad, which keeps its likes and comments when
the same post is used in another ad; **switch** = a setting that turns a new part of Flowmerce on or off.

## 1. What the owner asked for

> "i am unable to understand the flow and use cases and working of them as it was so easy for me to understand the
> excel sheet ... check whether they are having all the data and required actions ... that they have to see and
> understand what is their next work to perform" (owner, 10 Dec 2026)

> "Yes, write the plan" (owner, 10 Dec 2026)

The outcome: the media buyer, the video editor and the static designer each open Flowmerce and see, without help,
**their next job, with everything needed to do it**, the way the three Ridhi sheets of 8-9 Dec 2026 showed it
(`Ridhi_10x_Plan_SIMPLE_9Dec26`, `Ridhi_VIDEO_Editor_Brief_8Dec26`, `Ridhi_STATIC_Designer_Brief_8Dec26`).

## 2. Why the sheets are easy, and what Flowmerce does differently today

The sheets follow three rules:

1. **One file per person.** The media buyer opens one file; the editor and the designer open their own.
2. **One row = one job**, and the row carries everything the job needs: the Ad ID to search in Ads Manager, the exact
   words to paste or record, where it goes, and a Status cell.
3. **Short numbered "How to do it" steps** at the top of each tab, written in Ads Manager's own words.

What a walk through the local app on 10 Dec 2026 found (live Ridhi figures, nothing changed), checked against the code:

**Media buyer**

| Sheet | Flowmerce today |
|---|---|
| One file, 6 steps in order | The Ads menu has 15 entries; the plan is spread over Start here, Fix old text, Re-tests, Stop losing ads, Tests and Live offer facts (under Advanced), between the older pages |
| Start here lists all 6 jobs | Start here lists steps 1, 2 and 6 only (its rows do open their step when clicked) |
| "Needs Akansha's answer" on the first page | Live offer facts, under Advanced |
| Step 1: the new text written, ready to paste | Empty until someone presses "Draft the new text", ad by ad |
| Step 2: 9 hand-picked versions | 43 versions in 13 groups, including Christmas ads 2-3 days old that spent $2 |
| Step 3: which new files to launch, where | A table of testing campaigns, with a choice per product of the scaling campaign winners move to; no list of files the editor or designer has finished |
| Step 4: Text A, B and C written for 6 winners | Only "Text A: the offer, Text B: the benefits, Text C: a story"; no words |
| Step 6: Ad ID to search | Ad name only (Fix old text and Re-tests do show the Ad ID; the long number in a name is the post ID) |
| — | The brand must be picked again each visit (All shows nothing); an All/Meta/Google switch on Meta-only pages; Ads shows $, Creative shows Ridhi in ₹; Ads > Actions repeats the old-text and fair-test cards |

**Video editor and static designer**

| Sheet | Flowmerce today |
|---|---|
| Exact words or script in every row | "No words yet" on almost every row (one static has approved words) |
| First-shot rows describe the new shot | "The new opening shot below", with nothing below until Claude is asked |
| Scene change in exact seconds | "Between 25% and 50% of the video" (scene maps left out on 10 Dec, owner's choice) |
| Ad ID, the print in the winner, how it opens, landing page | Name and figures only. Flowmerce already has the Ad ID, campaign and ad set; the screen does not show them |
| 29 winners on both sheets (22 video, 7 static); each person also makes their own format from the other kind (designer: a static from a video frame; editor: a 6-second "motion static" from a photo) | 9 video winners on the video page, 2 static winners on the static page, and no cross-format rows |
| Editor column | An empty Owner field |
| Hook rate 22% (watched 25% ÷ impressions), hold rate = ThruPlays ÷ impressions | Hook rate 37.9% (3-second views ÷ video impressions) and "watched to the end"; Flowmerce also has the sheet's 25% figure but does not show it |

**Why winners are missing from the briefs.** Flowmerce counts an ad as a winner only when that one ad is live,
has 10+ purchases and a lifetime ROAS of 2.2+, and its name starts with a code like CR396. The sheets judge the
creative as a whole. Checked on 10 Dec:

- **Each copy is judged alone.** CR155 has 138 purchases at 2.55 in its testing copy (now paused) but its live
  scaling copy has 6 at 1.80, so it is not a winner. The same happens to CR47 and CR221.
- **Paused ads are left out.** The Christmas sale statics CR445, CR446, CR449 and CR451 are now paused (on 9 Dec they
  were live and listed); CR188 (123 purchases) and the other past winners on the sheet are paused too.
- **ROAS 2.2 over the ad's whole life.** V6/CR420 (704 purchases at 1.71 on the sheet) and CR188 (2.05) fall below.
- **Name must start with a code.** Partnership ads ("whateverbeautifies", "km design") and "Quilt catalog reel" have none.
- The result: **no quilt winner at all** on the video page; the sheet has eight.

**Hand-offs between people** (the biggest gap)

1. When the editor or designer finishes a file, nothing appears on the media buyer's side as ready to launch.
2. Fix old text says "turn CR349, CR445, CR449 off when the Christmas version is live", but the static page has no
   Christmas version rows for them.
3. A copy test's winning text never reaches the editor's rows ("all new versions for that winner use this text").
4. A winner can be on the brief list and on Stop losing ads at once (on 9 Dec, CR181 was both).
5. The static sheet changes **every** static's offer to the live Christmas offer; Flowmerce's static rows keep the
   winner's offer, so a print swap of a Black Friday static would keep "Black Friday … BLACK20".

## 3. The idea

**Three work lists, one per person, built like the sheets.** Each list is a set of tables where one row is one job
and carries the Ad ID, the exact words, where it goes and a status. Each page starts with its own short numbered
"How to do it" steps. The figures stay behind the rows; they are not the first thing anyone sees.

Flowmerce still never writes to Meta: every row is done by hand in Ads Manager, then marked Done here. Team sign-in
per person is not live yet (`team-logins` branch), so "per person" means a page per role, not per signed-in user.

## 4. The pages

### 4.1 Media buyer (Ads menu)

While the plan is switched on, the Ads menu shows the plan first, in the sheet's order, and the older pages move
under Advanced until they are deleted (part D), so the menu gets shorter, not longer. Each step keeps its own
sidebar entry (the sidebar is the only navigation, owner rule):

| Sidebar entry | What it shows | Columns (one row = one job) |
|---|---|---|
| **Start here** | The 6 steps with how many jobs wait and when (Today / As files arrive / This week / Next week), each a link; the questions that need an answer (live offer, do the old codes still work), answered right here; the 6 golden rules | Step · When · Waiting |
| **1 Fix old text** | Live ads with old sale words or codes | Ad name · Ad ID (copy button) · Campaign · Ad set · What is wrong · What to do · New primary text (ready) · Status |
| **2 Re-tests** | Unspent versions, grouped into new ad sets | Ad name · Ad ID · Spent so far · Put it in campaign · New ad set name · Daily budget · Status |
| **3 Launch new files** (new) | Files marked **Done** by the editor or designer, by winner, until the file appears in Meta | File name · Winner · Test here (new ad set name) · Text to use (the winner's fixed text, or its copy-test winner) · Headline · Landing page · Winners move to · Status |
| **4 Copy tests** | Winners with enough sales, and the ones running | Winner · New ad set name · Text A · Text B · Text C (written) · Budget · Status |
| **5 Audience tests** | Proven winners, and the ones running | Winner · Ad set to duplicate · CONTROL name · TEST name · Exactly what to change · Status |
| **6 Stop losing ads** | Ads losing money in a scaling campaign | Ad name · Ad ID · Campaign · Ad set · Why (7-day spend and ROAS) · What to do · Status |
| **7 Judge the tests** (new) | Every new ad from steps 2 and 3 that reached $110 or 3 days | Ad name · Ad ID · Spent · ROAS · Answer · Status |

**Judging uses the sheet's own rule for each kind of test:**

| Test | When | Answer |
|---|---|---|
| Re-tests and new files (steps 2, 3, 7) | After $110 or 3 days | ROAS 2.2+ = win: copy the same post into the scaling campaign · 1.8-2.2 = 2 more days · under 1.8 = turn off |
| Copy tests (step 4) | After 3 days | The text with the best ROAS and at least 5 purchases wins; the editor's and designer's rows for that winner then use it; the two other texts are turned off |
| Audience tests (step 5) | $50 a day each for 5 days | TEST wins with a ROAS at least 15% above CONTROL and 10+ purchases; CONTROL is turned off either way |

Steps 4 and 5 show their running tests and answers on their own page (today they are on Ads > Tests).

**Where winners move to** (today a choice per product on Ads > Tests, saved per product) becomes a column on steps 3
and 7, with the same choice and the choices already saved kept.

Only the **losing copy** on Stop losing ads is held back: the creative stays on the brief lists, and its "copy this
ad" points at a copy that is not losing (as the sheet does with CR47: its scaling copy is turned off while the
brief copies its testing copy).

### 4.2 Video editor and static designer (Creative Strategist menu)

**Video briefs** and **Static briefs** keep their place and become the sheet's table:

| Column | What it holds |
|---|---|
| Winner header row | Name, Ad ID, a link that opens the ad in Ads Manager to watch it, campaign, landing page, results, hook rate (the sheet's 25% figure) and hold rate |
| File | The file name to save (CR396-C_9x16.mp4) |
| Order · Priority | Work top to bottom, P1 first |
| What changes | KEEP / CHANGE per part; on statics the offer is always CHANGE → the live offer from Live offer facts |
| Exact words or shot | Written in advance (section 5), every row, including the new first shot |
| Sizes | As today |
| Editor · Due date · Status | To do → In progress → **Done** (file finished; it then shows on the media buyer's step 3) → Uploaded to Meta (set by Flowmerce once the file's name appears in Meta, or by the media buyer) |

Rows added:

- **Christmas versions** for every ad whose picture or video was made for the sale (BFS, Black Friday, Thanksgiving
  in its name or text), live or recently paused, so the media buyer's "turn it off when the new version is live" can
  happen: CR349, CR445, CR446/449, CR451 today.
- **Cross-format rows**: the designer's "static from a video frame" for video winners, the editor's "motion static"
  for static winners, as the sheets do.

While Live offer facts is empty, a static's offer cell says "Fill in Live offer facts first" and its words are not
written.

Which ads count as winners is owner decision 6 (section 9).

## 5. Words written in advance

Today a person presses a button per winner (briefs) or per ad (old text) and Claude writes the words. The sheets
had every row written. Words are written **once per new row**, never again unless someone clears them.

| Option | How | Cost | Risk |
|---|---|---|---|
| **A. "Write all empty rows" button per page** (proposed) | One press starts one Claude request per winner, one after the other, with progress shown row by row; a second press while it runs does nothing, and a row that already has words is skipped, so pressing twice is safe | The briefs' button says about $0.10 per winner; the one real draft so far (CR349, two rows) cost $0.02. With the cross-format rows every winner is on both pages, so one press per page: today's 11 winners about $0.45-2.20 per brand; with up to the sheet's 29 about $1.15-5.80, plus about $0.02 per old text and copy test | It can reach the shared $3 a week per brand (briefs and old texts together) |
| B. Written by the Droplet every Monday | A background job writes the empty rows | Same money | A new background job on the live server; needs its own switch |
| C. Keep one button per winner | As today | Same per winner | The lists stay half empty, which is the problem the owner found |

**If the allowance runs out halfway**, the rows written so far are kept, the rest stay empty with "This week's
allowance is used up (resets Monday); type the words or raise the allowance", and the press can be repeated next
week (owner decision 7: keep $3 or raise it).

Every written text still goes through today's claims check (confirmed claims only, no old sale words, no discount
above the live one, no order-by dates); the briefs' approval step stays.

## 6. Smaller fixes found on the walk

1. **Brand:** with All selected, the work pages show Ridhi, then Cotton Print Club, one under the other, instead of
   "Pick Ridhi or CPC" (owner rule: the top bar is the only brand switch; All never shows Ridhi alone). This reads
   both brands' ad figures in the one request the page makes: about twice today's first-open time (3.4 s, about
   7 s on All, then 0.003 s while kept for 5 minutes). That is over the light-pages aim of 0.5 s; the reason is that
   every rule needs the last 7 days of every ad. Part A measures it and, if it stays over 2 s, brings the owner
   the choice: accept it, or keep "Pick Ridhi or CPC" on All.
2. **Re-tests:** count a version as unspent only after **7 days** live (today 3), for the plan's Re-tests only; the
   older Actions card and its tests keep 3 days until that card is removed.
3. **Money:** the work pages show $ with ₹ in brackets, as the sheets do.
4. **Ads > Actions:** its "Old sale text" and "Needs a fair test" cards (behind `ADS_ACTION_CHECKS`) go, because
   steps 1 and 2 replace them.
5. **Plan pages** lose the All/Meta/Google switch; the older Ads pages keep it.

## 7. In what order (each part is approved, built and checked on its own)

| Part | What | Why first |
|---|---|---|
| **A. Media buyer list** | Start here as the 6-step checklist with the questions; the menu reordered (older pages under Advanced); Ad ID on Stop losing ads; ready new texts on step 1; copy-test texts and running tests on step 4; audience tests on step 5; re-tests after 7 days; brand on All | The media buyer acts today (old text, losing ads) |
| **B. Editor and designer lists** | Table layout; Ad ID and Ads Manager link; the sheet's hook and hold rates; words for every row (section 5); the live offer on statics; Christmas versions; cross-format rows; the winner rule chosen in decision 6 | Gives the creative team a complete list |
| **C. Hand-offs** | Step 3 fed by Done; step 7 with each test's own rule; "winners move to" on steps 3 and 7; a copy-test winner's text on that winner's brief rows; losing ads held back from the briefs | Needs A and B in place |
| **D. Remove the old pages** | Delete the old Ads and Creative tabs (owner decision of 10 Dec), after a check of what Home and other screens still read from them | Last, so nothing is lost while the new lists settle |

Still left out, as the owner decided on 10 Dec: scene maps (frame-by-frame reading of videos), catalogue ad frames,
and the "Already made" list.

## 8. How it stays safe

- **Switches:** part A and the Ads pages of part C sit behind `ADS_BUYER_PLAN`; part B and the brief-page parts of C
  (a copy-test winner's text on brief rows, the losing copy held back) behind `CREATIVE_VERSION_BRIEFS`. Step 3 reads the
  briefs, so with only `ADS_BUYER_PLAN` on it says "Switch on the briefs to see finished files" instead of showing an
  empty list. Both are on locally only and off on the Droplet until the owner says.
- **What switching off does not undo:** the 7-day rule (6.2) and the reordered menu go away with the switch; deleting
  the old pages (part D) and removing the Actions cards (6.4) are permanent and get their own yes, with the way back
  (restore from git) written in that change.
- **Light pages:** each page opens with one request of its own, reading the stored ad figures once; the "Write all"
  button is the only thing that calls Claude. Timings measured before and after each part.
- **Data:** the team's rows stay in `flowmerce.ads_work_item` and `flowmerce.creative_version` (both exist), and the
  saved "winners move to" choices are kept. Step 3 and step 7 read those, so no new table is planned. If one turns
  out to be needed, it comes back to the owner first.
- **Money:** Claude stays inside the weekly budget ($100 a month split by week) and the briefs' allowance.
- **Tests:** each rule with tests that fail on a broken copy, at the edges: exactly $110, exactly 3, 5 and 7 days,
  ROAS exactly 2.2 and 1.8, exactly 5 and 10 purchases, exactly 15% better; a browser check on live data and at 390px.

## 9. Decisions for the owner (the proposed answer applies until the owner says otherwise)

| # | Question | Proposed |
|---|---|---|
| 1 | Is this the right shape: three work lists built like the sheets, in the order A, B, C, D? | Yes |
| 2 | While the plan is on, move the older Ads pages under Advanced so the plan comes first? | Yes |
| 3 | How are the words written in advance (section 5)? | A: a "Write all empty rows" button per page |
| 4 | When does a version count as unspent for re-tests? | After 7 days live and under $110 |
| 5 | With All selected, show both brands one under the other? | Yes |
| 6 | Which ads count as winners on the briefs? | Judge the creative as a whole (all its copies added up, paused copies included) with 10+ purchases at ROAS 2.2+; codes like CR43-3 and partnership or retargeting ads by their own name; only a losing copy held back. **This still leaves out sheet winners below 2.2 overall: V6/CR420 (704 purchases at 1.71), CR151 (1.79), CR180 (1.88), CR188 (2.05) and CR47 (2.08), unless their copies added up reach 2.2.** So add a "Brief this ad" button that puts any ad on the list by hand, for the media buyer's own picks |
| 7 | The Claude allowance for briefs and old texts | Raise it to $6 a week per brand for the first week (the whole list is written once), then back to $3; new rows after that cost cents |
| 8 | Which status hands a file to the media buyer? | Done (the file is finished); Uploaded to Meta follows when it appears in Meta |
| 9 | Should every static use the live offer instead of the winner's old offer? | Yes, as the static sheet does |
| 10 | Which hook and hold rate on the briefs? | The sheet's (watched 25% ÷ impressions; ThruPlays ÷ impressions), named on the page |

## 10. Not in this plan

Writing to Meta in any way; scene maps; catalogue frames; the "Already made" list; per-person sign-in; Google Ads
work lists; Cotton Print Club-specific rules (both brands keep the same rules, owner, 10 Dec).
