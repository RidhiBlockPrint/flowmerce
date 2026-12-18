# Instagram: what the brands' calendar sheets track that Flowmerce could not hold (plan, built)

Owner, 18 Dec 2026: "Write the plan", after the calmer post panel was finished. Source: `docs/plans/instagram-calendar.md`,
section 9.3, items 2 to 5 (items 1 and 6 are built; item 7, Ridhi's January 2027 calendar, waits for the calendar).
Status: **approved as recommended 18 Dec 2026 ("Build as recommended": all six decisions); built 18 Dec 2026, committed to
`next`, not released. SQL run 18 Dec 2026; the Notes move run 18 Dec 2026 (45 posts; way back: `scripts/move_calendar_notes.py --undo
data/undo/calendar-notes-moved-2026-12-18-122711.json --write`).**

## 1. What the sheets have and where it sits today

Counted from the three calendars the owner gave (`data/instagram_calendars/`, read on this computer, 18 Dec 2026):
61 posts imported (Ridhi 16, CPC 45). The import put every word without its own box into **Notes**, under a label.

| What the sheets plan | Posts that have it | Today in Flowmerce |
|---|---|---|
| **Props** for the shoot ("Actual linen samples, Amazon ASINs, approved offer") | 45 (all CPC) | A "Props:" line in Notes |
| **Pinned comment** under the post ("What would you choose first: a tablecloth or napkins?") | 35 (CPC; 4 of them Stories) | A "Pinned comment:" line in Notes |
| **Story frames** that go with a post: each frame's words, its sticker (poll, emoji slider, question box) and its picture | 14 (CPC December), 3 or 4 frames each | A numbered "Story frames:" block in Notes |
| **Month counts** (sheets: feed posts, Reels, Carousels, Stories days, founder posts) | the sheets' month summary | Only the purpose mix line under the calendar |
| **A printable brief of one day's post** | the sheets' day page | No print view |

Ridhi's December sheet has none of the first three. Two things are not gaps: each person's work for the day is already
on Instagram > Today (filter by person), and Notes stays for everything else the sheets carry (objective, edit notes,
shoot plan, checks).

Correction to what was said in chat on 18 Dec 2026: the sheets' "daily brief" is **one post's brief on paper**
(section 9.3, item 5), not a morning list per person; that list is already on Today.

## 2. What changes for the team

- **Props** is its own box at **Shoot**, beside the shot list, so the person shooting sees what to bring.
- **Pinned comment** is its own box, written at **Script** with the caption and call to action (decision 1 of the panel
  plan), and shown read-only at **Post**, so the person posting adds it right after publishing. A new Story does not ask
  for it; a Story that already holds one shows it, like every field with words (decision 6).
- **Story frames** is a short list on the post, written at **Script**: each frame has its words, its sticker and its
  picture or link; shown read-only at **Editing** (what to make) and **Post** (what to put up). Any format: for a Story
  post the frames are the Story; for a feed post they are the Stories that send people to it. A new Story starts with
  Script skipped (the calmer panel's rule, 18 Dec 2026), so for a Story whose Script is skipped the frames are asked for
  at **Editing**, as its hook and on-screen text already are.
- **Brand-rule checks read the new words too.** A pinned comment and story words are public, so the claims check and
  the no "order by" / Christmas-delivery wording check (owner rule, 9 Dec 2026) read them, as they read the caption.
  Props are for the team only and are not checked. (Read on the 61 imported posts: no new warnings.)
- **Under the calendar**, the "This month" line adds: feed posts, Reels, Carousels, Single images, Story days (days
  with at least one Story), for the brand on the top bar (both added on All), archived posts left out. CPC January 2027
  as imported would read: "Feed posts 21 (Reels 15 · Carousels 6 · Single images 0) · Story days 10". Founder posts:
  decision 5. Counted on the server from the month it already reads, beside the purpose mix: no new request.
- **"Print brief"** on the full post: the browser's own print (or "Save as PDF") of that post: title, date and time,
  format, each step's owner, hook, script, shot list, props, on-screen text, caption, call to action, hashtags, pinned
  comment, story frames, products and notes. A typical post fits one page; a long one runs over more. Nothing to install.
- **Both post panels get the new boxes.** The calmer panel (`INSTAGRAM_STAGE_PANEL`, on locally, off on the Droplet)
  places them by stage; the old panel shows them in its one list, so turning the calmer panel off loses nothing. "Print
  brief" is only on the calmer panel's full post: the old panel is to be removed once the calmer one is settled.
- **The 61 imported posts are tidied** (decision 2): their Props, Pinned comment and Story frames move from Notes into
  the new boxes, so nobody copies them by hand.

## 3. Decisions for the owner

1. **Story frames as a list of frames** (words, sticker, picture or link; at most 10 frames).
   *Recommended*: the sheets plan frame by frame, and the panel can show "3 frames" at a glance.
   Alternative: one plain text box (less to build; frames run together as in Notes today).
2. **Move the imported words out of Notes** into the new boxes: rehearsal with counts first, the write only at your yes.
   *Recommended*: 45 + 35 + 14 posts would otherwise be copied by hand. Alternative: leave Notes as they are.
3. **Month counts without targets.** *Recommended*: the sheets give counts, not targets, and Flowmerce never invents a
   business figure. Alternative: a target per count per brand, set on Lists.
4. **No new switch.** *Recommended*: the whole module is behind `INSTAGRAM_CALENDAR` (off on the Droplet) and the boxes
   are only added. The SQL (section 5) is a release gate instead.
5. **Founder posts.** Nothing on a post says "founder" today (CPC's founder slot is a time and a series, not a field).
   *Recommended*: leave it out of the counts for now, so no count is guessed. Alternative: name one pillar or weekly
   series that means "founder" (for example CPC's "Dear CPC Diary") and count its posts.
6. **The 4 CPC Stories with a pinned comment.** *Recommended*: move them like the rest; they show on the Story because
   they hold words, and the team can clear them. Alternative: leave those 4 in Notes.

## 4. Files

| File | Change |
|---|---|
| `new-database-sql/instagram_post_extras.sql` and `instagram_post_extras_rollback.sql` (new) | Three columns on `flowmerce.ig_post` (section 5), and their removal |
| `src/flowmerce/modules/instagram/data.py` | `POST_COLUMNS` reads the three columns; `CHECKED_COLUMNS` reads the pinned comment and frames |
| `src/flowmerce/modules/instagram/service.py` | Save and check the new fields (lengths, at most 10 frames, each frame's three parts); the month answer carries the counts |
| `src/flowmerce/modules/instagram/workflow.py` | `month_counts` beside `purpose_mix` (same archived rule, one copy) |
| `src/flowmerce/modules/instagram/checks.py` | The pinned comment and each frame's words join the words the checks read |
| `src/flowmerce/modules/instagram/content_calendars.py` | The readers keep each story frame's three parts; the rule that finds what to move (section 6) |
| `scripts/move_calendar_notes.py` (new) | Runs the move: rehearsal by default, `--write` and `--undo` at the owner's yes |
| `frontend/src/components/instagramPost.jsx` | Props and Pinned comment in `WORDS` (both panels); a small `StoryFrames` list (add, change, remove) shown by both panels |
| `frontend/src/lib/instagram.js` | Stage tables: props at Shoot, pinned comment and frames at Script, read at Editing and Post; a Story leaves out the pinned comment; a Story whose Script is skipped is asked for its frames at Editing (`peekExtras`) |
| `frontend/src/components/instagramPostStage.jsx` | Story frames in its field control; "Print brief" on the full post |
| `frontend/src/components/instagramCalendar.jsx` | The counts on the "This month" line |
| `frontend/src/app/globals.css` | Print rules: only the brief is printed |
| Tests | `tests/unit/instagram/test_service.py`, `test_workflow.py`, `test_checks.py`, `test_content_calendars.py`; `frontend/tests/instagram-stage.test.mjs` |
| Docs | CHANGELOG, FILE_REGISTRY, roadmap, setup (the SQL gate), `instagram-calendar.md` section 9.3 |

Light pages: the post still opens with one request, and the calendar with one; the counts and the print need none.

## 5. SQL (draft; run by the owner, or at "Run the SQL")

As `instagram_content_file.sql`: in one transaction, ending with `notify pgrst, 'reload schema';`.

```sql
begin;
alter table flowmerce.ig_post add column if not exists props text
  check (props is null or length(props) <= 1000);
alter table flowmerce.ig_post add column if not exists pinned_comment text
  check (pinned_comment is null or length(pinned_comment) <= 1000);
alter table flowmerce.ig_post add column if not exists story_frames jsonb not null default '[]'
  check (jsonb_typeof(story_frames) = 'array' and jsonb_array_length(story_frames) <= 10);
notify pgrst, 'reload schema';
commit;
```

The rollback file drops the three columns (and loses what was typed in them). Only columns are added: nothing renamed
or removed, and the old code keeps working beside them. **Release gate:** the code reads the new columns when a post
opens and in the work lists' checks (`data._open_steps`: Today, Scripting, Shoot & edit, Verification); the Calendar
reads only `POST_BRIEF` and is unaffected. A column the database
lacks fails those pages (error 42703), so the SQL runs before the code reaches any app, the local app included.

## 6. Safety: the notes move (decision 2)

- **Which posts:** only those the import made (`created_by = 'import: content calendars'`, as the import's own way back
  finds them).
- **What moves:** props and the pinned comment from their Notes line; the story frames **from the calendar file** (the
  frames are separate fields there; a sticker can itself contain ";", so the Notes text cannot be split back safely),
  matched by the import's post id. The files are read from the import's own first day, **18 Dec 2026**, whatever day
  the move runs (the readers leave out days before the day they are given), and a post with frames in Notes that the
  file does not match is listed, never skipped quietly. A label is moved only if its text in Notes is still exactly what the import wrote;
  anything the team rewrote stays in Notes and is listed. A box someone has already filled is never overwritten; that
  post is listed instead.
- **How it writes:** each post through the same version-checked save as the screens (`data.claim_post`), so a teammate
  with the post open gets "changed by someone else" instead of saving an old copy back; one history line per post
  ("Notes moved into Props, Pinned comment, Story frames").
- **Rehearsal first:** counts per brand and label, the posts left in Notes and why (rewritten, box already filled,
  changed since, frames not found in the file), the 4 Stories with a pinned comment; nothing written. `--write` only at the owner's yes. Run twice,
  it moves nothing the second time.
- **Backup and way back:** before writing, each touched post's Notes and version are saved to `data/undo/`.
  `--undo` puts Notes back and clears the three boxes, only on posts whose version is still the one the move left;
  a post changed since is listed for a hand fix instead.
- **Errors:** a refused save says what to change (too long, more than 10 frames), and the screen's message names the
  post, as today; typed words stay on screen.
- **Shopify, Meta and Instagram are not touched**: these are the team's own planning boxes.

## 7. Tests with teeth

- A post saves and reads back props, a pinned comment and frames; an 11th frame, and words over each limit, are refused.
- The claims and order-by checks fire on words found only in a pinned comment, and only in one frame; never on props.
- The panel asks for props at Shoot, the pinned comment and frames at Script, shows them read-only at Post; a Story
  does not ask for a pinned comment unless it holds words; a Story whose Script is skipped is asked for its frames at
  Editing; the old panel shows all three.
- The move: a CPC frame whose sticker contains ";" comes back as three parts; a rewritten line stays in Notes; a filled
  box is not overwritten; a post not made by the import is untouched; run twice, nothing moves; `--undo` restores Notes
  only on posts unchanged since; run with today after every post's date, all 14 frame posts are still matched.
- Month counts: an empty month shows zeros; archived posts and days outside the month are not counted; two Stories on
  one day are one Story day; All adds both brands.
- Browser (nothing saved): a CPC post with props, comment and frames at desktop and 390 px, in both panels; the print
  preview shows the brief and no menus.

## 8. Build order

1. The owner's decisions and approval of this plan.
2. The SQL at the owner's yes, before anything reads the new columns (local app restarted after).
3. Boxes, saves and checks (server and screen), with tests.
4. Month counts and "Print brief".
5. The notes move: rehearsal shown to the owner, then `--write` at the owner's yes.
6. Review, commit to `next`, report with the way back.

**Way back:** the screens and checks go with a revert of the commit (the columns can stay; nothing else reads them, or
the rollback SQL removes them). Moved notes come back with `--undo`.
