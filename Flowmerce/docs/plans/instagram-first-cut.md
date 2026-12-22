# Instagram: Make first cut (Flowmerce edits the first version of a reel)

Owner, 22 Dec 2026: "can we use this in our instagram module to actually edit the raw footage we are getting from the
team", then "Run the trial", "Run the Gemini test" and "Write the plan".

**Status: plan only. Nothing is built, and decisions F1 to F8 (section 9) wait for the owner.** It adds to a
post's Shoot and Editing stages (`instagram-post-panel.md`), the Shoot & edit column of the Content board.

## 1. What it means for the team

Today the editor opens a folder of raw clips and starts from nothing. With this, they start from two finished drafts.

1. The team puts the usable clips of one reel in one Dropbox folder and pastes its link on the post, as they can today.
2. Someone with Full access opens the post on any phone or computer, chooses which clips may be used, and presses
   **Make first cut**.
3. The office computer picks up the request, asks Google Gemini to choose the shots, and builds the reel with FFmpeg
   (a free video program).
4. The post shows **Version A** and **Version B**, each with an Open button. They are saved in Dropbox.
5. The editor picks one, adds music and polish (CapCut, for example), and pastes the final cut as today.

It is a first draft, never a finished post. It closes no step, approves nothing and posts nothing.

## 2. What the two trials showed (22 Dec 2026)

One Cotton Print Club reel ("hand block printed vs digital printed"), 27 clips, about 5½ minutes of footage. The files
are in `data/reel-trial/` (not in the repo).

| | Claude, step by step | Gemini, one request |
|---|---|---|
| Length and shots | 21 s, 8 shots and a card | 18 s, 5 shots and a card |
| Cost of choosing the shots | Not measured | **$0.073 measured** (61,680 tokens in, 7,116 out) |
| Followed the script, no faces shown | Yes | Yes |
| Weak points | Needed several corrections by hand | Little of the printing process; one shot shows design sheets with colour notes |

Measured on the office computer: 27 clips copied in 20 seconds, labelled small copies made in 10 seconds from copies
that had taken about 2½ minutes, Gemini 90 seconds with the upload, building one reel 18 to 40 seconds.

**What this does not prove:** it is one reel of silent craft footage, and nobody on the team has judged it yet. Talking
clips are unproven: the free speech reader got the workshop talk wrong. So part 0 (section 8) comes before any screen.

## 3. What the screen shows

A box called **First cut**, for Reels only. It is in the post's **Shoot** stage and its **Editing** stage, and in the full post,
so it does not disappear when Shoot is marked Done.

| State | What the team reads |
|---|---|
| Not ready | What is missing: "Paste the Dropbox folder of the raw clips" or "Write the hook or the on-screen words first" |
| Choose the folder | Which of the post's links is the raw-clips folder. Only Dropbox folders are offered: a post's links can also be the edit, the final file or Google Drive |
| Reading the folder | "Waiting for the office computer to read the folder", and when it was last seen |
| Choose the clips | The names of the clips in it, each with a tick to use or leave out, a link to look at the folder, an optional note, and **Make first cut** |
| Waiting | "Waiting for the office computer", and when it was last seen |
| Working | The step it is on: copying, choosing shots, building |
| Done | Version A and B with Open, the shots used, and **what a person must check** |
| Failed | Why, in plain words, and **Try again** |

- **Nothing goes to Google until a person has confirmed the clips:** "Everyone in these clips is an adult who agreed to be
  filmed, and nothing private is shown." Flowmerce stores who confirmed, when, and exactly which clips. Only those clips are
  copied. A clip added or replaced later is not used until somebody confirms again. The server refuses a request without this.
- **The words are checked before anything is spent.** Today's brand-rule warnings advise and never block, and a
  person can mark one as read. Here an unread warning about the words must be fixed or marked as read before the button works;
  one marked as read is listed again under "what a person must check".
- **Make another** asks for two new versions, with a note such as "show more of the printing". At most 3 requests a post.
- People with View only see the result but no button.
- The box loads with the post it belongs to. It adds no request when a page opens, and asks again every 20 seconds only
  while that post is open and its cut is unfinished.
- On a phone the two versions stack; every control has a label.

## 4. How it works

```
Any phone or computer        Live Flowmerce              Office computer                Outside
 Make first cut   ------->   saves one request   <----   asks "anything to do?"
                             (no video work)             copies the clips      <-----   Dropbox
                                                         small, silent copies  ----->   Google Gemini
                                                         builds A and B        <-----   shot list
 Version A / B    <-------   shows the links     <----   saves both reels      ----->   Dropbox
```

- **The live server does no video work.** Flowmerce has a 1 GB limit there. It stores a small request and shows the result.
- **The office computer asks; nothing calls in to it.** No door into the office network is opened. It uses the database
  key it already has, and looks every 30 seconds.
- **It is a separate small program**, `scripts/run_reel_editor.py`, not part of the local app. It does one reel at a time
  at low priority, so the person using the computer is not slowed much. The computer has 8 GB of memory: part 0 measures it.
- **If the computer is off,** requests wait in line and the post says so. Nothing is lost. The clip list
  also comes from that computer, so it waits too.

### One request, step by step

1. **Claim it** in one database step, so two programs can never take the same request.
2. **Read the folder's list** of clips and give it to the person to confirm (section 3). Nothing is copied yet. The
   program then moves on; the confirmed request joins the line and is claimed again the same way.
3. **Check before spending:** the drafts can be saved (F7); 3 to 40 clips; at most 10 minutes and 3 GB; enough free disk; the
   most this request can cost still fits the week. Then **copy the confirmed clips** and make small copies with the
   clip's number and time printed on them, **without sound**.
4. **Ask Gemini** for two different versions in a fixed shape. It gets the pictures, the post's words and the rules in
   section 5. The uploaded video is deleted from Google as soon as a shot list is accepted, or the request fails.
5. **Check the shot list in code** (section 5). A list that fails goes back once with the reasons.
6. **Look closely at the cut points:** a second, short request looks at the chosen shots at 10 pictures a second, because
   the first look sees only 3. This is the step that improved the Claude version by hand.
7. **Build both reels:** 1080 x 1920, 30 pictures a second, words in the brand's style, even loudness.
8. **Check the files** (size, length, picture and sound present), save them to Dropbox, write the result, and delete the
   working copies on the computer. Originals in Dropbox are never changed, moved or deleted.

I expect 5 to 8 minutes a request for footage like the trial's. That is an estimate from the times above.

## 5. The rules every cut follows

Checked in code, so a cut that breaks one is never shown as finished:

- 15 to 30 seconds; at least 7 shots when the footage allows; each 1.2 to 3.5 seconds and inside its clip.
- Words come only from the post (hook, on-screen words, voiceover, call to action), at most 12 at a time. They go through
  the same claims and wording checks as the post (`instagram/checks.py`), before the request is accepted. Nothing is added.
- Clips the team left out are never copied, sent or used.
- The two versions must differ: a different opening shot, and at least 3 different shots.

Asked of Gemini, and listed for the person to check, because code cannot be sure of them:

- No recognisable face, nobody who looks under 18, no paperwork, screens, prices or addresses.
- The making is shown in its real order; the strongest picture comes first; no blur, shake or hands leaving mid-move.
- Words about something the footage does not show go on a plain card, never over other footage (the trial's digital
  printing line).

**Sound:** the clips' own sound is used at an even level, or none (F6). No music is added: the editor picks a track that
is cleared for a business account. Before posting, a person listens for private talk in the background.

**AI rules:** no picture is generated or changed. Every frame is the team's own footage, cut and captioned, so it stays
outside the 5-10% limit on AI-made media and the "only our products" picture rule. Captions are only the post's words.

## 6. What it costs

| For one request (two versions) | Until 31 Dec 2026 | From 1 Jan 2027 |
|---|---|---|
| Choosing the shots | about $0.08 | about $0.17 |
| Close look at the cuts | about $0.03 | about $0.07 |
| **Total** | **about $0.11** | **about $0.24** |
| **The most it can cost** (10 minutes of clips, one list sent back, close look) | about $0.30 | **about $0.60** |

Estimates from the one measured request, assuming more words out for two versions; Google's Flash price doubles on
1 January 2027. Ten ordinary requests a week would be about $2.40.

- **Own limit: $5 a week** for Gemini, Monday to Sunday in business time, and at most $0.75 a request. It is separate from the Claude
  budget, which this does not touch. When it is reached, the button says so and the editor works as today.
- The most a request can cost is set aside before its first paid call, then replaced by the real figure from Google's answers.
  A call that never answered counts as spent.
- FFmpeg is free. Dropbox space: about 30 MB a version. The office computer's electricity is the only other cost.
- CapCut is the editor's own tool and not part of this. Start with its free version.

**If the office computer cannot stay on:** Shotstack builds videos online for about $0.30 a minute, so about $0.20 a request
(second-hand price, to be confirmed). Only the building step would change. Not planned now.

## 7. How it is built

- **Switch:** `INSTAGRAM_FIRST_CUT`, off by default; needs `INSTAGRAM_CALENDAR`, `INSTAGRAM_CONTENT_PAGE` and
  `INSTAGRAM_STAGE_PANEL`. On locally first, then on the live server. It is one setting on each computer (see Way back).
  Off, the post is exactly as today.
- **Reused:** the Dropbox connection (`seo/integrations/dropbox.py`), the Instagram database client, claims checks, the
  post panel, and the "try number" pattern of the content engine's weekly read.
- **Changed in the Dropbox helper:** a download that goes straight to disk (today it goes through memory, fine for pictures
  but not for video), and turning a pasted folder link into a folder our Dropbox account can read.
- **New, one job per file:** in `modules/instagram/`: the request and its states; the rules for a shot list (plain rules,
  no network); the weekly money limit. In a new `modules/reel_editor/`, used only by the office computer: the FFmpeg steps, and
  the round of work. The Gemini video call gets its own helper beside the picture one, with a time limit and growing waits.
- **Database** (`instagram_first_cut.sql`, with its undo file; run only with the owner's yes):
  - `ig_reel_cut`: one row a request: post, who asked, folder, the confirmed clips with who confirmed and when, note, state,
    step, try number, calls sent, money set aside and spent, both answers from Google, result links, things to check, error.
    No video is stored.
  - `ig_reel_machine`: one row: when the office computer was last seen.
  - Both are closed to everyone except the server's own key, like the other Instagram tables.
- **Load:** the office program's look every 30 seconds is one small read; an open, unfinished post asks once every 20 seconds.
  Neither keeps anything in the live server's memory.
- **Keys stay in the office computer's `.env`.** The live server needs neither the Gemini nor the Dropbox key for this.
- **No new Python package.** FFmpeg is a program installed on the office computer only (it was, for the trial).
- **Clips are untrusted files:** FFmpeg gets file names as plain arguments, never through a command line; it reads local
  files only, with a time limit on every step.
- **Result links** open the file for people who already have access to that Dropbox folder. No public link is made. Part 0
  checks that the editor's own Dropbox sign-in can open them.

**Safe to repeat.** A double press makes one request. The program gives a sign of life every minute, also during a long copy or
build; after 15 minutes without one, the request goes back in line once, then fails. An answer from an older try is ignored.

**Never paid twice without being counted.** Before each paid call the request records "sent" and its money. Both answers are saved
as they arrive, so a second try continues from them. If the computer stops between Google charging and the answer being
saved, that call cannot be recovered: it counts as spent, and is asked again only if the request's $0.75 still covers it.
A request makes at most 3 paid calls, a lost one and any automatic retry included: normally the shot list, one second try
if the list fails, and the close look.

**Errors.** Loud, on the post: the folder cannot be opened, too few or too many clips, the limit reached, Gemini refused or
gave an unusable list twice, the build failed. Quiet and logged: one missed look for work, a cleanup that will be tried
again. An upload that could not be deleted from Google is logged and tried again; how long Google would otherwise keep it
is still to be confirmed. The log names the post by its number, never people.

**Tests.** Google, Dropbox and FFmpeg are faked in the unit tests, so no test costs money: each rule in section 5 has a
test that a broken copy fails; edges are no clips, one clip, a shot ending exactly at the clip's end, a left-out clip that
Gemini still names, a double press, two programs claiming at once, a late answer, a stop between sending and saving, a clip replaced
after it was confirmed, a post with two links, a Drive link, a link to one file, an unread warning, the last cent of
the week and a week change at midnight. One real FFmpeg test builds a tiny made-up clip and is skipped where FFmpeg is missing. Sideways,
silent and iPhone HDR clips are tried in part 0. The screen gets a browser check at desktop and 390 px.

**Way back.** Switch off in **both** places: on the live server (the box disappears) and on the office computer (its program stops
taking work). Switching off only the live server would leave the program working through waiting requests. When the program
stops, waiting requests stay unsent and cost nothing. Posts are untouched, because results live in their own table. Drafts stay
in Dropbox until a person deletes them.

## 8. Parts

| Part | What the owner gets | Waits for | My own working time |
|---|---|---|---|
| **0. Proof** | The editor judges the trial reels without being told which is which. Then two versions each of 2 or 3 more reels, both brands if possible, with the better instructions. Under $2 | F1, F2, and the team's footage | under an hour |
| **A. The button** | Everything in sections 3 to 7, on this computer first | Part 0 judged good enough; F3 to F8; the SQL run | one to two hours, with tests and review |
| **B. Live** | The button for the team, the program starting by itself with the office computer | A used on some real reels; a release | under an hour, plus the release |
| **C. Later, only if wanted** | "Swap shot 3" by asking; talking clips with captions; building online instead of on this computer | Real use | not estimated |

**Part 0 passes if** the editor would start from the draft rather than from nothing in at least 2 of 3 reels. If not, we stop there,
having spent under $2.

**One order matters:** the content engine is being built in the same Instagram files now. Part A starts only when that work is
committed to `next`. When its shot plan (its part B) exists, the first cut follows it shot by shot; until then it uses the
post's hook, shot list and words.

## 9. Decisions for the owner

| | Question | Recommended | Why it needs you |
|---|---|---|---|
| F1 | Do the proof (part 0) before building any screen? | Yes, under $2 | Spends money |
| F2 | May the team's raw clips go to Google Gemini, without sound? | Yes, with the tick in section 3 | People and the workshop are in them. Google's price page says paid use is not used to improve its products |
| F3 | Which computer does the editing? | This office computer. A second one can take over later | Today's rule: "the Droplet runs all jobs, the local app runs none". This would be the one exception, for reels only |
| F4 | May its program start by itself when the computer starts? | Yes, from part B. It must be on and awake in working hours | Changes this computer's settings |
| F5 | Weekly limit for Gemini | $5, and at most $0.75 a request (about $0.24 expected) | A new cost line beside Claude's $100 a month |
| F6 | Workshop sound, or silent drafts? | Workshop sound; the editor listens before using it | Someone may be talking in the background |
| F7 | Where are the drafts saved? | One fixed folder, "Flowmerce first cuts", in the Dropbox account Flowmerce already uses, with a folder per post | Writes to Dropbox. The clips' own folder may belong to someone else and refuse our file |
| F8 | Change the content engine plan, which says "Not planned: automatic editing, or an AI that watches the footage"? | Yes: replace that line with a link to this plan, and make its "it makes no video" say "it makes no AI video" | It reverses an approved line |

**What I need from you or the team:** the editor's opinion of the two trial reels; Dropbox folders for 2 or 3 more reels;
and each brand's logo file and caption font, because the trial used plain text.

**To confirm in part 0:** that our Dropbox app can open a pasted folder link, and save drafts where the editor can open them.
The link probably needs one more read permission (`sharing.read`) and a new sign-in by the owner. If that is a problem, the
team picks the folder from a list of our own Dropbox folders instead.
