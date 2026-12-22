# Instagram: Edit brief (a frame-by-frame plan for editing a reel, with music and beat drops)

Owner, 22 Dec 2026: "Drop the full reel edit plan for now, just take the help of claude and gemini tokens to give a in
detailed frame by frame description for editing the reels with the background music and beats drops. then the teams can
use the description to be given to their local claude and get the reel edited or can be given to editors". Then: "Plan the
button".

**Status: part A is built (owner, 22 Dec 2026: "Build the button"), with the recommended answers to K2 to K8, behind
`INSTAGRAM_EDIT_BRIEF`, off everywhere.** Its SQL is not run and no real clip has been sent. Part B is not started. Two small
differences from the plan: a clip's speed is not stored, because every time is kept in seconds; and in the full post the box
goes across the top, so its shots fit a table. It replaces the dropped plan `instagram-first-cut.md`. Everything runs online: no office computer and no rented computer.

## 1. What it means for the team

1. The team puts one reel's raw clips in a Dropbox folder and pastes the link on the post, as today.
2. Someone with Full access presses **Write edit brief** on the post, from any phone or computer.
3. A few minutes later the post holds the brief: every shot, caption, beat and drop.
4. They press **Copy for Claude**, **Download** or **Print**, and hand it to an editor or to Claude on their own computer.

Flowmerce writes the instructions. It makes no video, changes no clip, closes no step and posts nothing.

## 2. What the sample showed (22 Dec 2026)

One Cotton Print Club reel, 26 clips, about 5 minutes. The sample is in `data/reel-trial/edit-brief/` (not in the repo).

- Gemini logged every clip with its actions and times for **$0.14** (101,773 tokens in, 17,021 out), in about 2 minutes.
- Claude chose the shots, placed them on the beat and wrote the brief, in this chat. Its cost was not measured.
- A preview was built from the brief's numbers alone: exactly 576 frames, with both drops and all three knocks in place.
  So the format is complete enough to follow.
- **Two things were done by hand on a computer, and the button must do them differently:** the exact frames of the key
  moments were checked at 30 pictures a second, and the knocks were found in the clips' sound. The hand check moved
  several cuts and threw out one clip Gemini had scored 8 out of 10, because its print was too pale.
- **Not known yet:** whether an editor, and Claude on a team member's computer, get the wanted reel from it. The team is
  asked to try the sample first (part 0).

**Which Gemini model: Gemini 3.8 Flash (`gemini-3.8-flash`), with its work rechecked (owner, 22 Dec 2026).** Tested that day for $0.91. Three models got the same 26 silent clips. For
the close look they got four short clips at 24 pictures a second, twice, and were scored on the ten moments checked by hand.

| Model | Moments within 3 frames | Largest miss | Faces reported in the first watch | Gemini cost from 1 Jan: watch + close look |
|---|---|---|---|---|
| Gemini 3.5 Flash-Lite | 6 and 6 of 10 | 11 frames | None, though several clips show one | $0.05 + $0.01 |
| Gemini 3.8 Flash | 8 and 8 of 10 | 5.5 frames | Yes | $0.28 + $0.05 |
| **Gemini Helium** | **10 and 10 of 10** | **2.3 frames** | Yes | $0.31 + $0.15 |

- The rule set beforehand was "the cheapest with 8 of 10", which 3.8 Flash meets. Its two misses were the dip (4 to 5 frames early) and
  the key knock (4 frames late), moments the beat depends on. **It made the same two misses both times, so asking it again does not catch
  them.** That is why the recheck in section 5 uses a different model.
- Limits of this test: one workshop, ten moments, and the first watch had each clip's name and time printed on the picture, which the button
  cannot do. The close look had no such labels.
- 3.8 Flash mentioned the possible child in IMG_1188 and Helium did not. The person's confirmation in section 3 stays the real check.
- Helium thinks longer, so its recheck needs an answer cap of at least 20,000 tokens. It may also add stray marks after its answer, which
  the reader must accept.

## 3. What the screen shows

A box called **Edit brief**, for Reels only, in the post's **Shoot** and **Editing** stages and in the full post.

| State | What the team reads |
|---|---|
| Not ready | What is missing: the Dropbox folder, or the hook, voiceover or on-screen words |
| Choose | Which link is the raw-clips folder (Dropbox folders only), and the clip names with a tick each to use or leave out |
| Options | Length (about 15, 20 or 30 seconds; about 20 to start). "We already have a track": its beats a minute and the second its drop lands. A note |
| Working | The step: copying clips, watching clips, checking key moments, writing the brief |
| Done | The brief, with Copy for Claude, Download, Print, and **what a person must check** |
| Failed | Why, in plain words, and **Try again** |

- **Nothing goes to Google until a person confirms the clips:** "Everyone in these clips is an adult who agreed to be
  filmed, and nothing private is shown." Stored: who, when and exactly which clips. A clip added or replaced later needs a
  new confirmation.
- **Ask for a change:** one box ("start with the pink cloth", "make it 15 seconds"). Claude rewrites from what is already
  known about the clips, so Google is not paid again. At most 3 rewrites a brief; the earlier versions stay readable.
- **Out of date:** if the post's words change afterwards, the brief says so and offers a rewrite.
- People with View only can read, copy and print the brief; they have no button that spends money.
- Opening a post adds no request: the box says only whether a brief exists. The brief itself, up to about 40 KB, loads
  when opened. While one is being written, an open post asks every 20 seconds.
- On a phone each shot is a card; on a computer it is a table.

## 4. What the brief contains

The same seven parts as the sample, always in this order: how to use it · settings · shots · words · music · clips not to
use and spare shots · checks before posting. Then the same edit as numbers, for Claude or a script.

- **Each shot:** clip name, first and last frame, seconds, place on the timeline, what is seen, and **the moment that
  matters in words** ("the fist touches the block at 198").
- Each such moment is also in the numbers: clip frame, reel frame, what happens, and whether it is closely checked. So are
  each clip's length and which drop is the main one. The hand-made sample lacks these three; the button's briefs will have
  them.
- **That moment is what the editor lines up, not only the number.** The Claude instructions say: before cutting, look at
  the pictures and sound up to 6 frames either side of each marked moment, and move the cut if the action is not exactly
  there. So a small timing error is corrected where the clips are, instead of spoiling the drop.
- **Beat grid:** 90, 100 or 120 beats a minute, because at 30 frames a second a beat is then exactly 20, 18 or 15 frames.
- **The reel always ends on a whole bar,** so the length is rounded: at 100 beats a minute, about 15, 20 and 30 seconds
  become 14.4, 19.2 and 28.8 (6, 8 and 12 bars). The screen shows the real length before anyone presses.
- **If the team already has a track,** the brief uses its real tempo. Each beat is worked out from the start and rounded
  once to the nearest frame, so small errors never add up. The drop goes on the bar nearest to where the edit wants it,
  and the brief says where in the track to start.
- **Music:** what to look for, search words, and what it does in each bar: build, stop, drop, thin, end. **Flowmerce does
  not name songs**, cannot listen to them and cannot promise they are cleared; a person picks from Instagram's
  royalty-free Sound Collection or a licensed track.
- **Guide track:** a simple tick-and-drum sound file with the drops in place, made in the browser when pressed, so it
  costs the server nothing. It says in its name that it is not for posting.

## 5. Who does what

| Step | Who | What |
|---|---|---|
| 1 Copy | Flowmerce | Passes each confirmed clip from Dropbox to Google in small pieces, one clip at a time. Nothing is saved on the server |
| 2 Watch | Gemini 3.8 Flash | For every clip: what is seen, camera, light, each action with its time, the steadiest part, problems, a score |
| 3 Look closely | Gemini 3.8 Flash | Up to 12 short windows around the best actions, at up to 24 pictures a second, for exact times. Also: is it sharp, and does the print read on a phone? |
| 4 Write | Claude | Chooses and orders the shots, sets them on the beat grid and writes the descriptions, from the log and the post's own words |
| 5 Check | Flowmerce, in code | The rules below. A plan that fails goes back to Claude once with the reasons |
| 5b Recheck | Gemini Helium | Times the moments the beats depend on again, up to 10 in up to 4 clips, **without being told the first answer** |
| 6 Lay out | Flowmerce, in code | Turns the checked plan into the text, tables and numbers. Tables and numbers come from one source, so they cannot disagree |

**How 3.8 Flash's work is rechecked:**
- **Within 3 frames of each other:** the moment is marked "checked twice".
- **Further apart:** Helium's time is used, because it was right on all ten in the test. The shot is moved so the action still lands on the beat,
  the rules run again, and the brief shows both times under "a person must check".
- **If the recheck fails or cannot be paid for,** the brief is still shown, with every key moment marked "not rechecked".
- **Whoever edits checks last:** the editor or Claude looks 6 frames either side of each marked moment (section 4). Every miss by 3.8 Flash in the test was
  inside that range.
- **Faces, children and private things** are not left to any model: a person confirms the clips first and ticks the checklist before posting.

**What is known about a clip is kept,** the close look included. If the folder is used for another reel, unchanged clips
are not sent or paid for again. If that reel needs a moment nobody looked at closely, the brief uses it and marks it
"check this timing". Only a Try again after a failure between steps 2 and 3 has to send clips a second time, for the close
look alone.

**Checked in code. A brief that breaks one is never shown as finished:**
- Shots follow each other with no gap or overlap and end on the last whole bar; every shot lies inside its clip.
- Every cut is on a beat, or up to 3 frames off so that the action inside the shot lands on one.
- The main drop has a marked action within 1 frame of it, and the music's silence before it lasts at least half a beat.
- Words come only from the post, at most 12 at a time, on screen for at least 1 second and 0.25 seconds a word. An unread
  brand warning must be fixed or marked as read before the button works.
- Only confirmed clips are named. Clips left out, and times marked with a face, paperwork or a possible child, are never
  used and are listed under "Do not use".
- Fixed parts (size, caption style, safe edges, loudness, the checklist) come from the code, not from an AI.

**Asked of the AI, and listed for a person to check:** real order of the making, sharpness, true print colours, and that
words about something the footage does not show go on a plain card, never over other cloth.

Clip names, Gemini's notes and the team's note are untrusted text: shown as plain text, and never followed as instructions.

## 6. What it costs

| One brief, about 5 minutes of clips | Until 31 Dec 2026 | From 1 Jan 2027 |
|---|---|---|
| Gemini 3.8 Flash watches the clips (measured) | $0.14 | $0.28 |
| Gemini 3.8 Flash looks closely ($0.03 measured on 4 clips; estimate for 12 windows) | $0.05 | $0.10 |
| Gemini Helium rechecks the key moments (measured on 4 clips) | $0.15 | $0.15 |
| Claude writes the plan (estimate) | $0.30 | $0.30 |
| **First brief from a folder** | **about $0.65** | **about $0.85** |
| **A rewrite, or another reel from the same clips** | **about $0.30** | **about $0.30** |
| **The most one can cost** (10 minutes of clips, one plan sent back) | about $1.40 | **about $1.90** |

- **Gemini:** its own limit of **$6 a week**. It is a new cost line beside Claude's budget.
- **Claude:** its own limit of **$6 a week**, inside the existing $100 a month, and blogs still come first.
- **Ten briefs a week, each rewritten once:** about $5.50 of Gemini from January (about $3.50 before) and $6 of Claude.
- The maximum is held by a cap on every answer: at most 14,000 tokens from Claude, 40,000 and 10,000 from 3.8 Flash's two looks, and 20,000 from the recheck. An answer that is cut off counts as failed.
- **To build, because today's budget code does not do it:** the most a brief can cost is kept on the brief's own row from
  the start and counts against these two limits until the real figure replaces it. A call that never answered stays
  counted at its full estimate, also in the shared Claude record. Gemini's week is added up from these rows, Monday to
  Sunday, India time like Claude's.
- Other modules do not see money set aside here. So the shared Claude limit is checked again just before Claude writes; if
  blogs used it meanwhile, the brief stops there, keeps the clip log, and Try again works next week.
- When a limit is reached, the button says so and when it starts again. The spending page gets its own line, "Instagram
  edit briefs".
- Limits per brief: 3 to 40 clips, 10 minutes, 3 GB. Lengths come from Dropbox's own details, or from Google's after the
  copy; both are free. A folder that is too long is refused before anything is paid. If neither knows a clip's length,
  that clip is named and must be left out.
- Nothing new to rent, install or subscribe to.

## 7. How it is built

- **Switch:** `INSTAGRAM_EDIT_BRIEF`, off by default; needs `INSTAGRAM_CALENDAR`, `INSTAGRAM_CONTENT_PAGE` and
  `INSTAGRAM_STAGE_PANEL`. On locally first, then on the live server.
- **Reused:** the Claude helper and its fixed-form answers, the shared budget (`ai_budget.py`, `agent_budget.py`), the
  Dropbox connection, the Instagram database client, the brand warnings (`checks.py`), the "try number" pattern of the
  weekly ideas, the post panel.
- **Added to the Dropbox helper:** each file's fingerprint and, where Dropbox knows it, its length; reading a file in
  pieces, and turning a pasted folder link into a folder our account can read.
- **New, one job per file, in `modules/instagram/`:** the brief's states and saving; the clip log (questions to Gemini);
  the plan (question to Claude); the rules in section 5, with no network; the layout into text. The Gemini video call gets
  its own helper beside the picture one, with a time limit and few retries.
- **Database** (`instagram_edit_brief.sql`, with its undo file; run only with the owner's yes):
  - `ig_edit_brief`: one row a version: post, who asked, folder, confirmed clips with who and when, options, state, step,
    try number, the post's words as used, the checked plan, things to check, calls sent, money set aside and spent, error.
  - `ig_clip_log`: one row a clip, by Dropbox's own fingerprint of the file, so a changed file is a new clip: length and
    speed, what Gemini saw, the closely checked moments, and when. No video and no picture is stored.
  - Both closed to everyone except the server's own key.
- **Load on the live server** (1 GB limit): one brief at a time in one background thread, passing 8 MB pieces, so a few
  tens of MB of memory. A second brief waits. Each brief records which copy of Flowmerce it was asked on, and only that
  copy works on it. So the local test app can never pick up a team member's brief, and once live nothing depends on an
  office computer. Up to 3 GB passes through per brief; the server's monthly traffic allowance is checked first. No new
  timer: each finish and each look from an open post starts the next in line, in one database step.
- **Google's copy** is deleted after the recheck (step 5b), or when the brief fails. If that ever fails, Google deletes
  it after 48 hours.
- **Keys:** the live server needs its Gemini and Dropbox keys. Both exist locally; the live ones are to be checked.
- **No new package, language or service.**

**Safe to repeat.** A double press makes one brief. If the server restarts, a brief silent for 15 minutes shows "It
stopped" with Try again, which continues from the clips already logged. **Each AI call for a brief has a 5-minute limit
and no automatic retries** (Claude's usual helper allows 10 minutes and two retries), so a call can never still be running
when Try again appears. The limit is measured on the clock for the whole call, and the call is closed when it is reached; a
test proves it. Before every paid call a try checks that the brief is still its own, and an answer from an older
try is ignored.

**Errors.** Loud, on the post: Dropbox did not answer, folder not found or not a folder, too few or too many clips, a clip
Google could not read (named; the person can leave it out), a limit reached, the plan failed twice. Quiet and logged: an
upload at Google not deleted. Logs name the post by number and never hold a link, a key or a person.

**Tests.** Google, Claude and Dropbox are faked, so no test costs money. Each rule in section 5 has a test that a broken
copy fails. Edges: no clips, one clip, a shot ending at the clip's last frame, a drop with no action, a left-out clip that
the AI still names, a clip replaced after it was confirmed, a track of 97.3 beats a minute, a word list too long for the
length, a double press, a restart between sending and saving, a late answer, the last cent of a week, a week change at
midnight. **The sample is a test too:** a cleaned copy, with its marked moments and clip lengths added, goes in `tests/`
and must pass every rule. Browser check at desktop and 390 px, and Copy checked on a phone.

**Way back.** Switch off: the box disappears and nothing new starts; a brief being written stops at its next step. Posts
are untouched, because briefs live in their own table. Briefs already copied keep working.

## 8. Parts

| Part | What the owner gets | Waits for | My own working time |
|---|---|---|---|
| **0. Proof** | (a) The team tries the sample: one editor, one person with Claude. (b) The first watch sent straight to Gemini 3.8 Flash, without my hand-made labels, and the recheck run on its key moments. (c) One new brief for a second reel, written the way the button would. **Under $3** | K1, K2; a second folder of clips | under an hour, apart from the team's trial |
| **A. The button** | Sections 3 to 7 without the guide track and the "We already have a track" option, on this computer first | Part 0 passes; K3 to K8; the SQL run | one to two hours, with tests and review |
| **B. Guide track and rewrites from a real track** | The guide sound, and fitting a brief to a chosen track's tempo and drop | A | under an hour |
| **C. Live** | The button for the team | A used on 2 or 3 real reels; a release | under an hour, plus the release |

**Rewrites** are rechecked only for key moments not checked before. **Part 0 passes if** the editor and the Claude user both get a usable reel from the sample with only small fixes, and
Gemini places at least 8 of the 10 hand-checked moments within 3 frames. **If only the timing fails,** the brief can still
work, because the person or Claude lines up the described moment (section 4); the owner then decides with that known.

**If the content engine's script part is built later,** its shot plan becomes the starting point of the brief. Until then
the brief uses the post's own hook, shot list and words. Gift-order work is changing some of the same Instagram files now,
so part A starts after that is committed to `next`.

## 9. Decisions for the owner

| | Question | Recommended | Why it needs you |
|---|---|---|---|
| K1 | Do the proof before building? | Yes, under $3 | Spends money |
| K2 | May clips go to Google **with their sound**? | Yes, after the confirmation in section 3. Gemini is told to use only the pictures | Until now the sound was removed first, on this computer. The live server has no video program to do that, so workshop talk would reach Google's storage until it is deleted |
| K3 | Weekly limit for Gemini | $6 | A new cost line |
| K4 | Weekly limit for Claude, inside the $100 a month | $6, blogs first | Shares the same budget as blogs and Instagram ideas |
| K5 | Who may press it | People with Full access; View only may read and copy | Each press spends money |
| K6 | May the clips pass through the live server? | Yes, in small pieces, one brief at a time | Uses its traffic and a little memory |
| K7 | Starting length and tempo | 20 seconds, 100 beats a minute | Your brands' style; changeable per brief |
| K8 | Caption style | Georgia on a cream box, until each brand's own font and colours are given | It appears in every reel |
| K9 | Who rechecks 3.8 Flash's key moments? | **Decided: Gemini Helium** (owner, 22 Dec 2026), about $0.15 a brief | 3.8 Flash repeats its own mistakes, so a second model has to do it |

**Needed from the team:** their verdict on the sample; one more folder of clips, Ridhi if possible; each brand's caption
font, colours and logo.

**To check in part 0:** that our Dropbox app may open a pasted folder link (it probably needs one more read permission,
`sharing.read`, and a new sign-in by the owner; otherwise the team picks the folder from a list); that Google accepts a
file in pieces; that Dropbox or Google gives each clip's length and speed; the live server's keys and traffic allowance.