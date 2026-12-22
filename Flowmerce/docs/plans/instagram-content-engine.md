# Instagram content engine: Flowmerce researches and writes, people approve, shoot and edit

Owner, 22 Dec 2026 (spelling tidied): "as much less human intervention as possible in writing the scripts and screen
play and video shoot angles ... flowmerce should be able to analyse the current trends running in the market in the
United States and from there should be able to get ideas for our page content for both stores ... the core that we want
to automate and reduce the human efforts of heavy research."

**Status: E1-E8 approved as recommended (owner, 22 Dec 2026); the sample was made (section 11); part A is built (owner,
22 Dec 2026: "Yes, build part A"; section 12), off everywhere, its SQL run the same day; part B is built (owner, 22 Dec 2026:
"Build part B"; section 13), off everywhere, its SQL run the same day. Part C is
built (22 Dec 2026, section 14), off everywhere, its SQL run the same day. Part D waits for the Instagram token.** It builds on the Content board (`instagram-content-board.md`) and the calmer post panel
(`instagram-post-panel.md`).

## 1. What it means

Today Flowmerce is a place to *record* the work: the team thinks of the idea, writes about 15 boxes per post and ticks
six steps. This turns it round. **Flowmerce does the research and the writing. People do what only people can: choose,
film, edit and press Post.**

| Step | Flowmerce does | A person does |
|---|---|---|
| 1 Idea | Every Monday reads US trends and similar brands, and proposes ideas per store, each with its proof | Approve, change, add a suggestion, or pass |
| 2 Script | Writes the Big Idea, the pattern it uses, theme, format, script, shot plan second by second, props, draft caption | Read it; "Good to shoot", or say what to change |
| 3 Shoot | Shows the shot sheet on a phone, one shot at a time | Film it; paste the Dropbox folder link |
| 4 Editing | Gives the editor the same plan as a cut list: order, seconds, on-screen words, sound | Edit; paste the final cut link |
| 5 Verification | Writes the final pack: caption, hashtags, mentions, picture description for blind readers (alt text), Amazon link; checks claims | Check, "Approve" |
| 6 Post | Copy buttons for each part; any making step still open closes itself (Verification does not) | Post it in Instagram; paste the post link |

**Six short touches a post, with at most three pasted links and no box that must be written** (except the short note when
a post is sent back, as today). Everything stays editable; shots are changed in the shot plan. And a team member can still start their own idea and have Flowmerce write the rest.

A press also closes the **making** steps before it: "Good to shoot" closes Idea and Script, the final cut closes Shoot and
Editing, the post link closes Post and any making step still open. Two things never happen by themselves: **Verification
closes only on "Approve" or Skip** (a post published without it still says "Posted without Verification", as today), and a
Skipped step stays Skipped ("Good to shoot" is recorded on the post for every format; a Story, whose Script step starts Skipped, shows "Frames
to read" until it is pressed). This also answers the owner's worry about updating every step by hand: on 22 Dec, 244
of 366 steps were still To do and 8 posts were past their date without being marked posted.

## 2. Where the trends come from

Checked against the official pages on 22 Dec 2026; no live calls were made. A source is used only if its own rules
allow a program to read it.

| Source | Use | What it gives | What it needs |
|---|---|---|---|
| **Claude's web search**, set to the United States | **From the start** | What US home, table and hosting publications and trend reports say now, always with the source link | Nothing new: the Claude account we already use. 1 cent a search |
| **Our own figures** | **From the start** | Best-sellers, seasons, which ideas the team approved or passed, and the Google searches that show our two stores to people in the US | One new read, built in part A: today's saved searches are worldwide. Same Google permission |
| **Competitor ads the team logs** (Creative) | **From the start** | Hooks and formats of ads the team has already saved | Nothing new; empty until the team logs some |
| **Instagram pages of brands we choose** | **When the Instagram token arrives** | Their public posts: caption, type, date, comments, likes unless hidden. Meta's pages also list Reel views; to be confirmed on the first real call | The awaited token **plus one more read-only permission, `instagram_manage_insights`**. We name the brands; it cannot discover new ones |
| **Our own Instagram results** | **When the token arrives** | Which of our posts worked, so next week's ideas learn from it | Same token, same added permission |
| YouTube search, United States | Optional, later | Popular recent short videos on a topic | A free Google key. Data must be renewed or deleted within 30 days |
| Google Trends | Apply now, do not wait for it | US search interest over 5 years | Google's early-access form; places are limited |
| Pinterest Trends | Ask first | The best fit for home decor | Pinterest forbids storing its data; needs its written permission |
| Instagram hashtag search | Not planned | Top posts of a hashtag | Meta's review; trend research is not one of the listed uses |
| Instagram trending audio | **Not used** | Trending sounds | Needs a permission to *publish*, which the owner has ruled out |
| TikTok; Meta's ad library by program | **Not possible** | | TikTok offers no such service to companies and forbids automatic reading; Meta's gives no ordinary US ads. A person can look by hand |

**Ask Meta once.** The token request so far (`instagram-sales-and-creator-finder.md`, decision 9) leaves
`instagram_manage_insights` for later. This plan needs it, and it only reads. Add it to the same request.

**What this honestly means.** From day one Flowmerce knows what is being *written about and searched for* in the US. It
does **not** yet see what is going viral inside Instagram. That arrives in part with the Instagram token, and only for
the brands we choose. No official source gives a full live list of viral Reels. **Brand patterns are therefore thin at
first:** until the token, they come only from what publications write about brands and from ads the team has logged.

## 3. The ideas (Monday)

- One research read a week serves both stores; then one idea list is written per store. "Read again" (Full access)
  replaces that week's research and only the ideas nobody has touched; approved, changed and passed ideas stay. It runs
  only if the week's money still covers the scripts and final packs already promised (section 7).
- **8 ideas per store**, so the team can choose about 5. Dates start about two weeks out, because a Reel needs 14 days
  from idea to post in the team's own lead times. Up to 2 of the 8 are "quick" (a photo or Story with short lead time)
  for something current.
- Each idea card shows, in this order: the idea in one line; Reel, carousel, photo or Story; **who it is for** (one US
  shopper in one situation, e.g. "hosts family on Sundays, 45-65"; it then steers the script, caption and hashtags);
  **why now** (the trend, with its links); **the pattern** (what similar brands do, and what we do differently); our real
  products; purpose; proposed date (the next free day with enough lead time).
- Buttons: **Approve** (makes the post, Idea already Done, writing starts), **Change**, **Add a suggestion** (one box;
  Flowmerce uses it when writing), **Pass** (with an optional reason, used next week).
- An idea without at least one source link or one of our own figures is dropped before anyone sees it. It is never
  shown as a trend. Flowmerce checks in code that each link is one its search really returned, and that any figure of ours
  is exactly the one it was given.
- **The pattern needs its own proof** too: a link, a logged ad or, later, a brand's post. Without one the card says "No brand
  pattern seen yet" instead of guessing.
- Not repeated: ideas passed, or used in the last 90 days.

**Pattern, never copy.** Flowmerce may describe the structure of what works ("opens on the finished table, then
rewinds"). It never reuses another brand's words, pictures, video or music.

## 4. The script and the shot plan

Written once the idea is approved, in the store's own voice, from the brand guides.

**The live server has no brand guides.** They are kept only on this computer because the code repository is public (the
gap the owner noted on 16 Dec). Samples made here would sound right and live scripts would not. So part B needs the
guides copied privately onto the live server, never into the repository (decision E8). With no guide, Flowmerce refuses to
write and says why.

- **Big Idea** (one sentence), **theme** (mood, light, colours, setting), **format** and length.
- **Shot plan**, one row per shot: from-to seconds · camera angle and distance · camera movement · what happens · which
  product and how it is placed · light · on-screen words · spoken words · sound.
- **Before the shoot:** products with sizes, props, place, time of day, who is needed.
- **Draft caption** and, for a Reel, three opening lines to choose from.
- A **photo** gets a layout plan (angle, arrangement, light, 2-3 alternatives), a **carousel** one row per slide, and a
  **Story** up to 10 frames, as today.

**One master copy.** The shot plan is the one that counts, edited row by row. The old Script, Shot list,
Voiceover, On-screen text and Story frames boxes are filled from it and are read-only while it exists, so the phone,
the editor, Print brief and the claims check never see different words. If the switch goes off, those boxes are
editable again; if someone changed them meanwhile, then on switching back on the boxes count and the post asks
"Rebuild the shot plan from these words?". A plan too long for those boxes counts as a failed check: it is never cut silently.

**Checked in code before the team sees it:** the seconds run from 0 to the end with no gap or overlap; the first shot is
3 seconds or less; every product exists in that store's catalogue; none of the claims on the shared list
unless confirmed, and no order-by or delivery-date wording; hashtags 5 or fewer. The list knows seven kinds of claim by
their wording; it would not catch every invented one (say, "fade-proof"), so the person at Verification still reads for
that. A failed check is sent back to Claude once; if it
still fails, the team sees the script with the problem marked, never hidden.

**Change it by asking.** "Make it 15 seconds", "we have no garden": one box, Flowmerce rewrites. At most 2 rewrites a
post, and the earlier version is kept. Words a person typed are never overwritten without asking.

**Filming stays real.** Flowmerce writes; it makes no video and no picture here. The AI media rules do not change.

### Worked example (made up to show the shape; not a real reading, trend or claim)

> **Idea, Ridhi:** "One tablecloth, three tables" · Reel, 18 seconds · Purpose: show the product in use
> **Who it is for:** a US host in her 50s who sets the table for family most weekends
> **Why now:** [trend sentence with its 2 source links] + [our own US searches for tablecloths]
> **Pattern:** [what similar brands do + its link], and ours opens on the bare table with the cloth in the air.
> **Big Idea:** one hand block-printed cloth takes a table from weekday breakfast to Sunday lunch.
> **Theme:** soft window light from the left, wood, white plates, one stem of green.

| Seconds | Camera | What happens | On-screen words | Voice / sound |
|---|---|---|---|---|
| 0-2 | From above, still | Bare table. The cloth is thrown and falls open across the frame | One cloth. | The cloth landing |
| 2-5 | Table height, slow push in | Two hands smooth a corner; the print fills the frame | Three tables. | "This is one tablecloth." |
| 5-9 | 45 degrees, still | Breakfast: two cups, toast, one plate moves in | 1. Tuesday breakfast | "Tuesday..." |
| 9-13 | Same spot, same height | Same cloth, lunch for four; a napkin is placed | 2. Friday friends | "...Friday..." |
| 13-16 | Same spot, slow pull back | Same cloth, serving bowls, a hand sets the last glass | 3. Sunday lunch | "...and Sunday." |
| 16-18 | Close, still | The print and the hem; a hand rests on it | Which is yours? | Room sound |

> **Before the shoot:** the tablecloth in the size of your table, 4 matching napkins **from our own shop**, plates,
> 2 cups, 4 glasses, 1 stem. Mark the tripod's feet: shots 3, 4 and 5 must match.

The editor sees the same rows as a cut list. The final pack then holds the caption, up to 5 hashtags, alt text (a
short description of the picture for people who cannot see it), the music note and the Amazon link.

## 5. The clips

- The shoot page has one box for the **Dropbox folder** and one for the **final cut**. Nobody types more.
- Flowmerce already has a Dropbox connection (blog pictures). A later part uses it to **see that clips have arrived in the
  post's folder and close the step itself**, and to **play the final cut inside the post**, so the checker need not leave
  Flowmerce. Videos stay in Dropbox; Flowmerce stores no video.
- Not planned: automatic editing, or an AI that watches the footage.

## 6. The final pack and Amazon links

- **Caption** written for the idea's "who it is for", with words US shoppers search for (Instagram's own advice is to put
  them in the caption).
  **Hashtags:** at most 5, Instagram's limit since December 2025.
- **Mentions:** only a creator already tied to the post in Flowmerce, or our own accounts. Never another brand, and
  never a guessed name.
- **Music:** Instagram's royalty-free Sound Collection or our own voice, the safe choice for a business account. The pack
  describes the mood; the person picks the track in Instagram.
- **Amazon link:** Flowmerce already stores Amazon's product number (ASIN) beside our sizes in its Amazon stock table, so
  it can build the product's link itself. **Not yet checked:** how many products have it, and that each opens the right
  listing. The first job of part C is to count this. When a product has no number, or Amazon holds none to sell, the
  pack uses the **brand's Amazon store page** and says why. The owner gives that address once per brand (E6).
- **Links in a caption cannot be tapped** on ordinary accounts. The pack therefore gives the link for where it works:
  the bio, a Story link sticker, and a ready reply for comments and messages. The caption says "link in bio".
- **Knowing what sold:** Amazon Attribution is Amazon's free way to count sales from a link; it is open to registered
  brands and covers organic social posts. Someone with the Amazon login makes the tagged link and pastes it once per
  product. Until then, Flowmerce cannot say what an Instagram post sold on Amazon. Our own-store links stay
  available on every post, and Instagram > Sales already counts those.

## 7. What it costs

Claude's list prices on 22 Dec 2026 for the model Flowmerce uses, and $10 per 1,000 searches. **These are estimates until the
first real run is measured.** Assumes 5 posts a week per store.

| Work | A week, both stores |
|---|---|
| Research read, up to 15 searches | $0.75 to $1.50 |
| Two idea lists | $0.40 |
| 10 scripts with shot plans | $2.20 |
| Second tries after a failed check (about 2) | $0.45 |
| 10 rewrites (one a post; 20 at the limit) | $2.20 ($4.40) |
| 10 final packs | $0.70 |
| **Total** | **about $7 a week; $9 to $10 if every rewrite is used** |

- **Own cap: $10 a week**, inside the existing $100 a month (about $23 a week). No increase is needed. The busiest week in this
  computer's record cost about $8 for everything else; the live server's own figure is checked before switching on.
- **Money is held back in this order:** final packs of approved posts, then first scripts, then rewrites, then "Read again"
  ($1.15 to $1.90). The money held covers packs due this week, including posts approved in earlier weeks.
- **Final packs (about 7 cents each) do not wait for blogs**, so a team that has filmed gets its caption. Only the shared
  weekly or monthly Claude limit can still stop one; the person then writes that caption by hand.
- For everything else blogs still come first, as with the Creative agent: this work waits if the week's blogs would no longer fit.
- The weekly record must also count the search fee; today it counts only words.
- When the cap is reached the screen says so and the team can write by hand. Nothing stops.

## 8. How it is built

- **Switch:** `INSTAGRAM_CONTENT_ENGINE`, off by default; on locally first, then on the live server, where it is on for
  everyone with Instagram access (a switch cannot be set per person). Off, Content is as today. It
  needs `INSTAGRAM_CALENDAR`, `INSTAGRAM_CONTENT_PAGE` and `INSTAGRAM_STAGE_PANEL`.
- **Reused:** the Claude helper and its fixed-form answers (`seo/integrations/claude.py`), the budget (`seo/services/ai_budget.py`) and
  the Creative agent's way of holding its own weekly limit (`creative/agent_budget.py`), the brand voice reader and timed Reel shape (`creative/prompts.py`), the
  claims list (`ads/claims_guard.py`, `instagram/checks.py`), best-sellers, lead times, the Content board and the post panel.
- **New, small files in `modules/instagram/`:** the research read; the idea writer; the script writer; the shot-plan checks (plain
  rules, no Claude); the final pack; Amazon links; the engine's budget share.
- **Two calls for the research**, because search answers carry citations: one searches and writes notes with links, the next turns
  the notes into ideas in a fixed shape. Web pages are untrusted: their text is only material to read, the call has
  no other tool, and everything shown is plain text with https links.
- **Data (new SQL file, run only with the owner's yes):** a table for each week's research (notes, links, cost); on `ig_idea` its
  state (proposed, approved, passed), week, who it is for, reasons and links; an Instagram name on the shared competitor list; on `ig_post` the big idea, theme, shot plan, final pack and
  writing state. All new fields are optional and nothing is renamed. The old boxes are filled from the shot plan
  (section 4), so today's screens and Print brief keep working.
- **No new page:** ideas arrive at the top of Content > Ideas; the rest is in the post. The shot sheet is the post's Shoot
  view on a phone. Opening Content still takes one request.
- **On the Droplet:** one weekly job on its own thread, small in memory (text only). Writing runs in the background; the card says
  "Flowmerce is writing" and the person can leave.
- **Safe to repeat:** one research row a week, one set of ideas per store and week, and one post per approved idea, even on a
  double press.

**Errors.** Loud: an approval, change or link that did not save; a script that could not be written ("Try again", naming the
post). Quiet, logged and in Updates: the Monday read failed (tried again later that day, last week's ideas stay), a
source missing, the cap reached. A script still "writing" after 35 minutes becomes "Try again" (one Claude call
may take 10 minutes and is retried up to twice; the 35 minutes start again if a failed check sends a second request); an answer that arrives from an older try is ignored.

## 9. Parts

| Part | What the team gets | Waits for |
|---|---|---|
| **A. Ideas** | Monday's ideas with proof; Approve / Change / Suggest / Pass | Owner's yes, SQL |
| **B. Script and shot plan** | Big Idea, theme, script, shots with seconds and angles, phone shot sheet, change by asking | A; brand guides on the live server |
| **C. Final pack, fewer clicks** | Caption, hashtags, mentions, alt text, Amazon link; steps that close themselves | B; the Amazon count; each brand's Amazon store address |
| **D. Learning and clips** | Chosen brands' best Reels, our own results feeding next week, Dropbox closing steps, final cut playing in the post | The Instagram token; Dropbox set on the live server |

Before part A's screen is built, one real research read and one real script per store are made and shown to the owner
(under $3, with the owner's yes). If the ideas are not good enough, we stop there cheaply.

Tests: each rule in section 4 has a test that a broken copy fails; Claude and search are faked, so no test costs money;
edges include no ideas, a made-up link, a product that left the shop, a week change at midnight, a double Approve, a
late answer from an older try and the cap at its last cent. The screens get a browser check at desktop and 390 px.

**Way back:** switch off. Approved posts stay as ordinary posts with their words in the usual boxes.

## 10. Decisions for the owner

| | Question | Recommended |
|---|---|---|
| E1 | Start with web search and our own figures, adding Instagram when the token arrives? | Yes; do not wait |
| E2 | Weekly cap for this work | $10, inside the present $100 a month (about $7 expected) |
| E3 | Ideas per week | 8 per store, Monday morning India time |
| E4 | Who approves ideas and the final pack | Anyone with Full access to Instagram; the final check by a second person when there is one |
| E5 | Which brands to study | Start from the 5 ticked in Competitors (chosen for website speed, so check they fit Instagram); up to 10 per store |
| E6 | Where the main link goes | Amazon, as asked; the own-store link stays one tap away, because only that one shows sales today. Please send each brand's Amazon store page address |
| E7 | A real sample first (one research read, one script per store, under $3) | Yes, before building any screen |
| E8 | Copy the two stores' brand guides privately onto the live server? | Yes; needed before part B goes live, only the voice and claims files. Live blogs would then read them too: better voice, slightly higher cost per blog |

## 11. What the sample showed (22 Dec 2026)

One real run outside the app: one US study, 8 ideas per store, one full script and final pack per store. Kept in
`data/instagram-content-sample/` (not in the repo). Spent $2.85 at list price, under the $3 limit.

| Step | Planned | Real |
|---|---|---|
| Study (12 searches) | $0.75-1.50 | $2.42, and it never reached the similar brands |
| Ideas, both stores | $0.40 | $0.13 |
| Script with its final pack | about $0.29 | about $0.15 |

- **A week at these prices:** 10 scripts and one rewrite each come to about $5.50; if the brand study costs as much as the
  trend study, about $8. Inside the $10 cap.
- Both scripts passed the timing, claims and hashtag checks; one out-of-season hashtag (#falltable in January) was caught.
- 5 of the 16 ideas could be approved as written, 9 needed a fix and 2 should be rejected.

What parts A and B must add because of this:
1. The similar-brand study is its own step with its own searches, so trends cannot use them all up.
2. Flowmerce opens every linked page itself and drops an idea whose page does not support it, or cannot be opened.
3. The writer sees each product's photo, not only its title ("Assorted Plain Napkins" are ten printed florals).
4. The ideas step gets the full voice and claims files. With the short version it put the daughters on camera and made up
   a family recipe.
5. Checks for season words, for protected event names ("Super Bowl"), for a posting date on every idea, and for two stores
   being given nearly the same idea.

## 12. Part A as built (22 Dec 2026)

One read is five Claude calls: US trends (6 searches at most), similar brands (6 of its own), one call that checks both
against the pages Flowmerce opened, and one idea list per store. It is refused before anything is spent when Claude, a
brand guide or the money is missing. At most $3.05 a read by the estimates in `ai_budget.py`; the first real read
replaces them.

Different from the plan above:
- The study is four steps, not two calls, because of the sample (section 11, points 1 and 2).
- A finding needs an exact quote that is on the page. The quote is only for the check and is never shown.
- US Google searches are asked from Search Console for the US only; the saved ones are worldwide.
- Left out until they have something to read: the Instagram name on the competitor list (part D) and logged competitor
  ads (the log is empty).
- Without a brand guide **no ideas are written at all**, so E8 is needed before part A is switched on at the live
  server, not only before part B.
- An untouched idea is put aside when new ones come; an idea somebody changed or commented on stays, on the day its
  card showed then, however short the notice, until that day has passed.
- Our own sales and search figures may be the reason for an idea but never its words to film.
- A try after a failed read starts from the study already paid for; "Read again" after a finished week studies afresh.
- With the switch off, none of Flowmerce's ideas is in the Idea bank. A passed idea brought back is the team's own.

To switch it on (`instagram_content_engine.sql` was run on 22 Dec 2026): set `INSTAGRAM_CONTENT_ENGINE=on`, then press "Read now" on
Content for the first read (about $2 to $3), or wait for Monday where the jobs run.

## 13. Part B as built (22 Dec 2026)

Approve writes the script in the background; on any other post at Idea or Script somebody presses "Write the script".
The post's panel shows the plan row by row, "Change it" with one request, "Good to shoot", Earlier versions, and a Shoot
view with one shot at a time for the phone. At Editing the same rows read as a cut list, and Print brief prints them.
Content lists the scripts to try again, to read and being written, each opening its post.

One script is one Claude call with the product photos, about $0.22, and a second one only when a check fails.

Different from the plan above, or decided while building:
- **The same switch as part A**, and one new table of its own (`ig_script`, one row a post). Nothing in the older tables changed.
- **Caption:** the draft goes in the post's Caption box and is edited there. A caption somebody wrote is never replaced.
- **"Good to shoot" replaces "Script done"** while a plan waits, so one press closes the step. After a rewrite it is asked again.
- **A rewrite counts for the post, not for the plan:** putting the plan away and writing anew is one of the two rewrites.
- **Seconds are typed as a length.** Later shots move along; a gap or overlap can only come from Claude and is marked.
- **Checks mark, they never block.** Claims are found by their wording, so an invented claim in new words can pass: the person
  at Verification still reads for that.
- **While the plan counts, the boxes it fills are not drawn** (and the server refuses to change them); the plan stands there.
- **"Read again" for ideas leaves the money of scripts still owed**, and so does a second try.
- **Two people on one plan:** a shot saves only on the plan it was opened from. When somebody changed the plan meanwhile it
  says so and keeps the typed words to copy. Words typed in a box just before a plan fills it stay on screen, unsaved.
- **Words over a box's limit are marked**, and never stop another shot from being saved.
- **Content's list** drops a script once the post is good to shoot, filmed or posted, or its Script step is closed by hand
  (a rewrite stays until read). Posts whose day has passed come last.
- Escape in a dialog over a side panel now closes the dialog only, on every page.

To use it: as in section 12 (`instagram_script.sql` was run on 22 Dec 2026, owner: "Run the SQL"; the app reads the empty table).
Not tried yet: a real Claude script through the app.
**Way back:** switch off (the boxes keep the words and can be typed in again), or `instagram_script_rollback.sql`, which deletes the
plans and leaves the posts.

## 14. Part C as built (22 Dec 2026)

**What the team does.** At Shoot and Editing the post asks for two links: the folder with the raw clips, and the final cut.
Saving the final cut closes Idea, Script, Shoot and Editing where they are still open and starts the final pack: caption,
hashtags, alt text, music and a ready reply. At Verification a person reads them, changes what they like and presses Approve.
At Post each part has a Copy button; saving the Instagram link closes Post and any making step still open.
**Verification closes only by Approve or Skip**, and a Skipped step stays Skipped.

One pack is one Claude call, about $0.10 (section 7 guessed $0.07), and a second one only when a check fails. At most three a post.

**The Amazon count** (22 Dec 2026, active products in the ERP): Ridhi Block Print has 672, 500 of them with an Amazon number
and 431 of those with stock at Amazon; Cotton Print Club has 312, 306 and 287. (A first count said 696, 498 and 427, and 387,
338 and 292: it used the office computer's product list of 9 Dec, which still held products that are drafts now.) Nobody has
checked that each number opens the right listing, so the post asks the person to open the link once.

Different from the plan above, or decided while building:
- **The same switch as parts A and B**, and new tables of its own (`ig_pack`, one row a post; `ig_amazon_link`).
- **The post's own boxes are what goes out.** The pack fills a box only while it is empty or still holds Flowmerce's own words.
  Where a person wrote something, theirs stays and Flowmerce's stands beside it with "Use these words". A box somebody
  emptied stays empty.
- **Approved or posted words are never replaced.** The panel's Approve waits until the pack is written (the full post's Steps list does not); a change asked for later stands
  beside the boxes, unread, until a person uses it.
- **A final cut saved again does not write a second pack**; "Change it" does, with a request.
- **The brand's Amazon store page is pasted on a post, once per brand**, and can be changed there. Until then a post without
  a product link says that it is missing.
- **Which number, when a product has several:** the one Amazon holds most of. None in stock, or no reading for 3 days: the
  store page, with the reason. A pasted tagged link is kept meanwhile, and used again when Amazon can sell it.
- **Only a creator tied to the post may be named**, and is asked for when missing. Another name is marked, never removed.
- **A Story has no pack**: Instagram shows it no caption. It keeps its links.
- **The Audio box holds the mood of the music**, not a track: the person picks one in Instagram's Sound Collection.
- **Checks mark, they never block**, as in part B.
- **Money for packs still owed is kept before ideas and scripts are written:** $0.10 for each post with a Flowmerce script that goes
  out within the next 7 days and has no pack yet (not for a Story, or a post already approved or posted).

To use it: as in section 12, with `new-database-sql/instagram_final_pack.sql` (**run 22 Dec 2026**: two empty tables, one view, 61 posts
unchanged; both links read through our own code in under 0.4 s). Not tried yet: a real Claude pack, and a real Amazon link opened from a post.
**Way back:** switch off (the words stay in the usual boxes), or `instagram_final_pack_rollback.sql`, which deletes the packs and
the pasted Amazon addresses and leaves the posts.
