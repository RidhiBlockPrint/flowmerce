# Instagram: Make first cut (Flowmerce edits the first version of a reel)

Owner, 22 Dec 2026: "can we use this in our instagram module to actually edit the raw footage we are getting from the
team", then "Run the trial", "Run the Gemini test" and "Write the plan". Then: "i dont want this computer to be involved, all the
processes should be done without any dependency on the hardware". So nothing here runs on an office computer.

**Status: DROPPED for now (owner, 22 Dec 2026: "Drop the full reel edit plan for now").** Nothing was built and decisions F1 to F8
are no longer needed. Instead, Claude and Gemini write a detailed frame-by-frame edit brief with music and beat drops, which the
team gives to an editor or to Claude on their own computer. The first sample is in `data/reel-trial/edit-brief/` (not in the
repo). The rest of this file is kept only in case the idea returns.

## 1. What it means for the team

Today the editor opens a folder of raw clips and starts from nothing. With this, they start from two finished drafts.

1. The team puts the usable clips of one reel in one Dropbox folder and pastes its link on the post, as they can today.
2. Someone with Full access opens the post on any phone or computer, chooses which clips may be used, and presses
   **Make first cut**.
3. A computer rented online from Google starts by itself, asks Google Gemini to choose the shots, builds the reel with
   FFmpeg (a free video program), and switches itself off. No office computer needs to be on.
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

Measured during the trial, on the office computer: 27 clips copied in 20 seconds, labelled small copies made in 10 seconds
from copies that had taken about 2½ minutes, Gemini 90 seconds with the upload, building one reel 18 to 40 seconds.

**What this does not prove:** it is one reel of silent craft footage, and nobody on the team has judged it yet. Talking
clips are unproven: the free speech reader got the workshop talk wrong. So part 0 (section 8) comes before any screen.

## 3. What the screen shows

A box called **First cut**, for Reels only. It is in the post's **Shoot** stage and its **Editing** stage, and in the full post,
so it does not disappear when Shoot is marked Done.

| State | What the team reads |
|---|---|
| Not ready | What is missing: "Paste the Dropbox folder of the raw clips" or "Write the hook or the on-screen words first" |
| Choose the folder | Which of the post's links is the raw-clips folder. Only Dropbox folders are offered: a post's links can also be the edit, the final file or Google Drive |
| Choose the clips | The names of the clips in it, each with a tick to use or leave out, a link to look at the folder, an optional note, and **Make first cut** |
| Starting | "Starting", or "Waiting: two other reels are being made" |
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
Any phone or computer       Live Flowmerce                Rented Google computer        Outside
 chooses folder   ------>   lists the clips   <---------------------------------------  Dropbox
 Make first cut   ------>   saves the request
                            and starts it     ------->    copies the clips     <------  Dropbox
                                                          small, silent copies ------>  Google Gemini
                                                          builds A and B       <------  shot list
 Version A / B    <------   shows the links   <-------    saves both reels     ------>  Dropbox
                                                          switches off
```

- **The live server does no video work.** Flowmerce has a 1 GB limit there. It lists the clips, stores a small request,
  starts the rented computer and shows the result. No video passes through it.
- **The rented computer is Google Cloud Run Jobs:** paid by the second, only while a reel is being made. There is no
  machine to buy, keep on or update. It runs the same FFmpeg steps the trial proved.
- **It holds as few keys as possible.** It has the Gemini key and one key that can only take and report reel requests. It
  has no database key and no Dropbox key: Flowmerce hands it links that work for one clip, or one saved draft, for a few
  hours.
- **At most two reels at a time.** A third waits. Each finish, each new press and each 20-second look from an open post
  first closes requests that have been silent for 15 minutes, then starts the next in line, in one database step so it
  cannot start twice. If a computer crashed and nobody has a post open, the line waits until somebody does.

### One request, step by step

1. **List the clips** when the person chooses the folder, for them to confirm (section 3). Opening a post never asks
   Dropbox. Nothing is copied yet.
2. **Check before spending,** when the button is pressed: the drafts can be saved (F7); 3 to 40 clips; at most 3 GB; the
   most this request can cost still fits the week. Then start the rented computer.
3. **It takes the request** in one database step, so two can never take the same one. It copies the confirmed clips,
   refuses more than 10 minutes of footage, and makes small copies with the clip's number and time printed on them,
   **without sound**.
4. **Ask Gemini** for two different versions in a fixed shape. It gets the pictures, the post's words and the rules in
   section 5. The uploaded video is deleted from Gemini as soon as a shot list is accepted, or the request fails. Google
   deletes uploads by itself after 48 hours if that ever fails.
5. **Check the shot list in code** (section 5). A list that fails goes back once with the reasons.
6. **Look closely at the cut points:** a second, short request looks at the chosen shots at 10 pictures a second, because
   the first look sees only 3. This is the step that improved the Claude version by hand.
7. **Build both reels:** 1080 x 1920, 30 pictures a second, words in the brand's style, even loudness.
8. **Check the files** (size, length, picture and sound present), save them to Dropbox and report the result. Switching
   off erases its working copies. Originals in Dropbox are never changed, moved or deleted.

I expect 8 to 15 minutes a request. That is an estimate: the trial's steps on a different machine. Part 0 measures it.

### Why this and not another online way

| Way | Cost | Why not first |
|---|---|---|
| **Google Cloud Run Jobs** (recommended) | About $0.16 a request; about 30 a month fit Google's free allowance | Needs a one-time setup by the owner |
| Shotstack, an online video builder | $10 buys 50 finished minutes: about $0.15 a request | Its pages do not say it takes iPhone clips or evens out sound, and it cannot save to Dropbox. The small copies for Gemini would still need a computer |
| A second DigitalOcean server | A fixed monthly price, used or not | Always on for a few minutes of work a week, and one more server to look after |
| The live server itself | Nothing extra | 1 GB limit; a reel could slow or stop Flowmerce for everyone |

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

**Sound:** Gemini never gets it. The rented computer does, to build the reel, and erases it. The clips' own sound is used
at an even level, or none (F6). No music is added: the editor picks a track that is cleared for a business account. Before
posting, a person listens for private talk in the background.

**AI rules:** no picture is generated or changed. Every frame is the team's own footage, cut and captioned, so it stays
outside the 5-10% limit on AI-made media and the "only our products" picture rule. Captions are only the post's words.

## 6. What it costs

| For one request (two versions) | Until 31 Dec 2026 | From 1 Jan 2027 |
|---|---|---|
| Choosing the shots | about $0.08 | about $0.17 |
| Close look at the cuts | about $0.03 | about $0.07 |
| Rented computer, about 15 minutes | about $0.16 | about $0.16 |
| **Total** | **about $0.27** | **about $0.40** |
| **Total while Google's free monthly allowance lasts** (about 30 requests) | **about $0.11** | **about $0.24** |
| **The most it can cost** (10 minutes of clips, one list sent back, 30 minutes of computer) | about $0.65 | **about $0.95** |

Estimates from the one measured request, assuming more words out for two versions; Gemini Flash doubles in price on 1
January 2027. The computer is 8 processors and 16 GB of memory at Google's list price on 22 Dec 2026. The free allowance
is shared with anything else on the same Google billing account. Small charges for sending the finished files out and
keeping the program at Google are not counted; part 0 shows the real bill. Ten ordinary requests a week would be about
$2.40 to $4.

- **Own limit: $5 a week** for Gemini and the rented computer together, Monday to Sunday in business time, and at most $1
  a request. It is separate from the Claude budget. When it is reached, the button says so and the editor works as today.
- The computer's time is always counted at full price, so the limit holds even when Google charges nothing.
- The most a request can cost is set aside before it starts, then replaced by the real figures. A paid call that never
  answered counts as spent.
- **Try again counts towards the same $1.** A run that never reported counts as the full 30 minutes. Try again is refused,
  with the reason, when what is left of the $1 cannot cover another run.
- **A hard stop:** the rented computer is switched off after 30 minutes whatever happens, and never restarts itself. The
  owner also sets a spending alert in Google.
- FFmpeg is free. Dropbox space: about 30 MB a version.
- CapCut is the editor's own tool and not part of this. Start with its free version.

## 7. How it is built

- **Switch:** `INSTAGRAM_FIRST_CUT`, off by default; needs `INSTAGRAM_CALENDAR`, `INSTAGRAM_CONTENT_PAGE` and
  `INSTAGRAM_STAGE_PANEL`. Off, the post is exactly as today and nothing can be started.
- **Reused:** the Dropbox connection (`seo/integrations/dropbox.py`), the Instagram database client, claims checks, the
  post panel, and the "try number" pattern of the content engine's weekly read.
- **Added to the Dropbox helper:** short-lived links to read one clip or save one draft, and turning a pasted folder link
  into a folder our Dropbox account can read.
- **New, one job per file:** in `modules/instagram/`: the request and its states; the rules for a shot list (plain rules,
  no network); the weekly money limit. In a new `modules/reel_editor/`, used only by the rented computer: the FFmpeg
  steps, and the round of work. A small helper starts the Google job. The job has its own small install file, apart from
  the live app's. The Gemini video call gets its own helper beside the picture one, with a time limit and growing waits.
- **Database** (`instagram_first_cut.sql`, with its undo file; run only with the owner's yes):
  - `ig_reel_cut`: one row a request: post, who asked, folder, the confirmed clips with who confirmed and when, note,
    state, step, try number, calls sent, money set aside and spent, both answers from Google, result links, things to
    check, error. No video is stored.
  - Closed to everyone except the server's own key, like the other Instagram tables.
- **Load on the live server:** the rented computer reports once a minute and an open, unfinished post asks once every 20
  seconds; each is one small read or write. No new timer runs there and nothing is kept in memory.
- **Three new doors for the rented computer** on the live server: take a request, report a step, finish. They accept only
  its own key, only for the request it took, and check everything it sends as untrusted.
- **Keys:** the live server needs the Dropbox keys (to be checked; blog pictures use them) and a Google key that can only
  start this one job. The Gemini key for the job is kept in Google's own key store. None is in the code, which is public.
- **No new Python package.** FFmpeg is installed only in the rented computer's install file.
- **Clips are untrusted files:** FFmpeg gets file names as plain arguments, never through a command line; it reads local
  files only, with a time limit on every step.
- **Result links** open the file for people who already have access to that Dropbox folder. No public link is made. Part 0
  checks that the editor's own Dropbox sign-in can open them.

**Safe to repeat.** A double press makes one request. The rented computer gives a sign of life every minute, also during a
long copy or build. After 15 minutes without one, the post shows "It stopped" with **Try again**; nothing restarts by
itself. An answer from an older try is ignored.

**Never paid twice without being counted.** Before each paid call the request records "sent" and its money. Both answers are saved
as they arrive, so **Try again** continues from them. If the computer stops between Google charging and the answer being
saved, that call cannot be recovered: it counts as spent, and is asked again only if the request's $1 still covers it.
A request makes at most 3 paid calls, a lost one and any automatic retry included: normally the shot list, one second try
if the list fails, and the close look.

**Private links never reach a log.** A short-lived Dropbox link opens its clip for anyone who has it. Links are made only
when the rented computer takes the request, not while it waits. The program never prints a link or a key, also when a
download fails, and FFmpeg sees only local file names.

**Errors.** Loud, on the post: Dropbox did not answer, the folder cannot be opened, too few or too many clips, the limit
reached, Gemini refused or gave an unusable list twice, the rented computer did not start or stopped, the build failed.
Quiet and logged: one missed sign of life, or an upload that could not be deleted from Gemini (Google deletes it after 48
hours). The log names the post by its number, never people.

**Tests.** Gemini, Google's job service, Dropbox and FFmpeg are faked in the unit tests, so no test costs money: each rule
in section 5 has a test that a broken copy fails; edges are no clips, one clip, a shot ending exactly at the clip's end, a
left-out clip that Gemini still names, a double press, two programs claiming at once, a late answer, a stop between
sending and saving, a clip replaced after it was confirmed, a post with two links, a Drive link, a link to one file, a
wrong key at the three doors, a crashed computer with a request waiting, two looks starting the same request, a failed
download that must leave no link in the log, Try again with too little of the $1 left, an unread warning, the last cent of
the week and a week change at midnight. One real FFmpeg test builds a tiny made-up clip and is skipped where FFmpeg is
missing. Sideways, silent and iPhone HDR clips are tried in part 0. The screen gets a browser check at desktop and 390 px.

**Way back.** Switch off on the live server: the box disappears, nothing new can start and waiting requests stay unsent. A
reel already being made stops at its next report, 30 minutes at the latest. To remove it fully, delete the job in Google.
Posts are untouched, because results live in their own table. Drafts stay in Dropbox until a person deletes them.

## 8. Parts

| Part | What the owner gets | Waits for | My own working time |
|---|---|---|---|
| **0. Proof, online** | The editor judges the trial reels without being told which is which. Then two versions each of 2 or 3 more reels, both brands if possible, **made on Google's rented computer**, with real times and the real bill. Under $5 | F1 to F3, the Google setup, the team's footage | about an hour |
| **A. The button** | Everything in sections 3 to 7, built and tested with stand-ins. The rented computer cannot reach an app that is not online, so the whole chain cannot be run yet | Part 0 judged good enough; F4 to F8; the SQL run | one to two hours, with tests and review |
| **B. Live** | Released switched off, then switched on for **one full run by one person on one reel**, before the team is told. The switch cannot be set per person, so the others with Full access will see the box during that run | A; a release | under an hour, plus the release |
| **C. Later, only if wanted** | "Swap shot 3" by asking; talking clips with captions | Real use | not estimated |

**Part 0 passes if** the editor would start from the draft rather than from nothing in at least 2 of 3 reels. If not, we
stop there, having spent under $5.

**One order matters:** the content engine is being built in the same Instagram files now. Part A starts only when that work is
committed to `next`. When its shot plan (its part B) exists, the first cut follows it shot by shot; until then it uses the
post's hook, shot list and words.

## 9. Decisions for the owner

| | Question | Recommended | Why it needs you |
|---|---|---|---|
| F1 | Do the proof (part 0) before building any screen? | Yes, under $5 | Spends money |
| F2 | May the team's raw clips go to Google Gemini, without sound, and be copied for a few minutes to a computer rented from Google? | Yes, with the confirmation in section 3 | People and the workshop are in them. Google's price page says paid use is not used to improve its products |
| F3 | Which online service does the editing? | Google Cloud Run Jobs, with its own small install file (a Dockerfile, as the live app has), and a decision record in `docs/decisions/` | A new hosting service needs your yes and a record, though Google is already used for Gemini and search data. It is one exception to "the Droplet runs all jobs", for reels only |
| F4 | Who may start a first cut? | People with Full access to Instagram | Each press spends money |
| F5 | Weekly limit for Gemini and the rented computer together | $5, and at most $1 a request ($0.24 to $0.40 expected) | A new cost line beside Claude's $100 a month |
| F6 | Workshop sound, or silent drafts? | Workshop sound; the editor listens before using it | Someone may be talking in the background |
| F7 | Where are the drafts saved? | One fixed folder, "Flowmerce first cuts", in the Dropbox account Flowmerce already uses, with a folder per post | Writes to Dropbox. The clips' own folder may belong to someone else and refuse our file |
| F8 | Change the content engine plan, which says "Not planned: automatic editing, or an AI that watches the footage"? | Yes: replace that line with a link to this plan, and make its "it makes no video" say "it makes no AI video" | It reverses an approved line |

**What I need from you or the team:** a Google Cloud project with billing switched on (only the owner can add the payment
method; I give the exact clicks); the editor's opinion of the two trial reels; Dropbox folders for 2 or 3 more reels;
and each brand's logo file and caption font, because the trial used plain text.

**To confirm in part 0:** the real minutes and bill at Google; that iPhone clips build correctly there; that Google's
alert only warns and does not stop spending (our own limits do the stopping); that our Dropbox app can open a pasted
folder link, make the short-lived links, and save drafts where the editor can open them. The link probably needs one more
read permission (`sharing.read`) and a new sign-in by the owner. If that is a problem, the team picks the folder from a
list of our own Dropbox folders instead.

**Prices and limits read on 22 Dec 2026:** cloud.google.com/run/pricing, shotstack.io/pricing and Google's Gemini file pages.
