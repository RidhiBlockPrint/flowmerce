# Instagram: a calmer calendar and post panel (plan, approved; built)

Owner, 18 Dec 2026: "I personally didn't like the calendar system, because when I open any day's task the right side
window is too much cluttered." Research: `reports/Content calendar and post panel design.md` (outside `Flowmerce/`),
built from four research notes in `research_notes/Content calendar and post panel design/`. Status: **approved 18 Dec
2026 with the five recommended decisions ("Approve, build A"); phases A, B and C built 18 Dec 2026** behind
`INSTAGRAM_STAGE_PANEL` (on locally only, off on the Droplet). Still to do once settled: remove the old panel and the
switch in their own commit (section 3.1). Built detail for B: the list on a phone carries the
card's facts (no purpose or per-step pills), and "+N more" also offers "Show less".

## 1. What is wrong today, and what already works

**The problem (counted in the local app, 18 Dec 2026, post "The Friday Deal Drop · New Year Edit"):** opening a post
shows one 460 px side panel with, in one scroll: the "Check before posting" box, all six steps (each with To do /
Done / Skipped, a person and a date), "Send back to", then the post's fields (title, date, time, format, purpose,
pillar, hook, script, shot list, voiceover, on-screen text, caption, call to action, hashtags, audio, alt text, notes,
products, footage and edit links, AI media, Instagram link; with Sales on, the tracked-link builder) and the history:
**34 inputs and 26 buttons**. A person opening the post to do one step has to find their part among everything else.

**What the research says** (report, first two sections): every tool studied (Notion, Airtable, ClickUp, Linear,
Loomly, Buffer) opens an item in three layers: a small calendar card, a light peek for status and the next action, and
a full page for writing. Airtable's own rule: a side sheet for browsing many records, full screen for "many fields or
frequent comments". Baymard: the number of form fields hurts usability more than the number of steps. NN/g: designs
with more than two levels of show/hide "typically have low usability". No tool studied changes its form by production
stage; showing only the current stage is the report's own proposal, built from Airtable's status-based visibility,
Jira's "hide when empty", ClickUp's fields by task type and CoSchedule's per-stage checklists.

**Already in Flowmerce, so not rebuilt** (the report proposed some of these):
- Step dates count back from the post date, and moving a post moves its open steps ("Auto" gives a step its counted
  date back). While a post is at risk, the server offers a safe new date ("Move to …").
- Verification can send a post back to Script or Editing, with an optional note.
- Role lists exist as sidebar routes: Today, Scripting, Shoot & edit, Verification. No new "My work" route is needed.
- Undated ideas live on Ideas, off the calendar.
- A step change saves at once; the words have one "Save changes".
- A full-screen drawer already exists in CRO (`.drawer:has(.lp-dive)` in `globals.css`), so the full post view
  reuses it instead of adding a new page.

## 2. Decisions for the owner (recommendation first)

1. **Where caption, call to action and hashtags are written.** *Recommended: at Script*, beside the hook and script,
   so Verification checks finished words (copy before design is the order in ClickUp's social workflow guide).
   Alternative: at Editing. (The tracked link is not a stored field today; it stays the existing builder at Post.)
2. **Stories and Verification.** *Recommended: Stories keep Verification*, because the brand-rule checks (no "order
   by" wording, claims guard) apply to Story text too. Alternative: Stories skip it.
3. **What colour means on a calendar card.** Today a chip is coloured by purpose. *Recommended: colour shows the
   stage* (Idea, Script, Shoot, Editing, Verify, Post, Posted), always with the stage word beside it, never colour
   alone; purpose and pillar stay as filters. Alternative: keep purpose colours.
4. **Which steps a format starts without.** *Recommended: a new Story starts with Script set to Skipped* (no script,
   voiceover or caption). Reels, carousels and static posts keep all six, because their caption is written at Script
   (decision 1). The report also suggested static posts skip Script; that only fits if decision 1 is "at Editing".
   Existing posts are not changed. Applies to New post and to Fill month alike.
5. **Needs changes must say what.** *Recommended:* in phase C, "Send back" from Verification requires a short note
   (today it is optional), so the writer or editor knows what to change. Alternative: keep it optional.

## 3. The design

### 3.1 Three layers

| Layer | Opens from | Shows | Requests |
|---|---|---|---|
| Calendar card | Calendar month or list | Format icon, short title, stage word + colour, owner's initials, a red "late" mark only when late; on All, the brand dot | None new: the month request already carries steps and owners |
| Post peek (the side panel) | Clicking a card, or `?post=<id>` | Only the current stage (3.2) | One, as today: `GET /api/instagram/posts/<id>` |
| Full post | "Open full post" in the peek, or "Edit on full post" beside a preview (built: not kept in the address) | Every stage as a section in one scroll; the current one open, the rest folded to one line | None: the same panel widened, using the answer already loaded |

The peek and the full post are **one component holding one draft**: going from the peek to the full post (or back)
keeps unsaved words. No tabs anywhere (sidebar-only rule): the full post uses folding sections.

### 3.2 The current stage

Worked out on the screen from the post's steps, as plain data (`currentStage` in `lib/instagram.js`):
- **Archived** post: "Archived", with "Back in the calendar".
- **Posted** when the Post step is Done, whatever else is open. If Verification is still To do (not Skipped), the
  peek says so ("Posted without Verification") instead of asking for an approval.
- **Finished** when every step is Done or Skipped but Post is Skipped.
- Otherwise the **first step in order that is To do**.

### 3.3 The post peek

Same frame at every stage, top to bottom:
1. **Title bar:** title; date and time on the store's clock with India time; format; brand on All. "Open full post"
   and close.
2. **Stage line:** six small labelled dots (done, skipped, current, later), the current stage's name and who has it.
   It shows status; it is not navigation.
3. **This step:** owner, due date (with "Auto" when dated by hand, as today), **Done**; Skip in a "…" menu. While the
   post is at risk, the existing "Move to {safe date}" offer shows here.
4. **What this stage needs**, each item a field, or a ✓ line with "Add" when empty. Long text shows as a two-line
   preview with "Edit", which widens to the full post at that section.
5. **Checks:** the brand-rule warnings stay as today (each with its "Read" tick), as one line "N checks to read" that
   opens in place. It is open by itself at Verification and Post, and never hidden while a check is unread. (Placing a
   check beside its own field would need the server to say which field it came from; not in this plan.)
6. A sticky footer with **Save changes** only when words were edited.

| Stage | The peek asks for | Read only in the peek |
|---|---|---|
| Idea | title, post date, format, purpose, pillar; products for a product post | notes preview |
| Script | hook, script (slide text for a carousel), on-screen text, voiceover (Reel); caption, call to action, hashtags (if decision 1 is Script) | notes preview |
| Shoot | shot list; the links list (add the footage link); products | hook, script preview |
| Editing | the links list (add the edit link); audio (Reel, Story); alt text (carousel, static); AI-made media; for a Story whose Script is Skipped, also hook and on-screen text (the words the checks read) | shot list preview, on-screen text (other formats) |
| Verification | **Done** and **Send back** (to Script or Editing, with a note), as today | the links list, caption, hashtags, call to action, alt text; checks open |
| Post | post time; Instagram link once posted; with Sales on, the tracked-link builder as today | caption and hashtags to copy |
| Posted / Finished | the Instagram link while it is empty (Done may have been pressed before pasting it) | Instagram link once filled, Sales link |

Footage and edit links stay **one list of named links** as today; the peek shows the same list at Shoot and Editing.
About 6 to 8 inputs and 3 to 4 buttons at any stage, against 34 and 26 today.

### 3.4 Fields by format

A field that does not apply to the format is not drawn, **unless it already holds words** (nothing typed is ever
hidden). Instagram facts not yet confirmed are marked "check" and stay drawn until checked.

| Format | Not drawn |
|---|---|
| Reel | nothing |
| Carousel | voiceover, audio (check: carousels can carry music) |
| Story | script, voiceover, caption, hashtags, alt text (check) |
| Static | script, voiceover, audio |

### 3.5 The full post

One column of sections, Idea to Post, on the 12-column grid: the current stage open, done stages folded to one line
("Script ✓ · writer's initials · 12 Dec"), later stages folded with their due date. A side column (stacked under the
title on a phone) holds every step's owner, due date, state and "Auto", the Move to offer, Send back and Archive. The
checks and the history fold at the bottom. One Save for the words, as today.

### 3.6 The calendar

- Card as in 3.1. At most three cards a day; a fourth and more become "+N more" (exactly three shows no "+0"), which
  opens that day's list in place.
- "All work" shows step chips ("Shoot: Deal Drop") as today, coloured by their step.
- **On a phone (390 px) the calendar opens in List**, and the peek and full post fill the screen.
- The post date is changed as today: the date field (Idea stage and full post) or the Move to offer. No drag-to-move
  (it would also need a non-drag way to do the same; WCAG 2.2, 2.5.7).

## 4. Phases

| Phase | What | Server change | SQL |
|---|---|---|---|
| A | Current stage, post peek, fields by format, full post (3.2–3.5); Verification keeps today's Done and Send back | the switch only | none |
| B | Calendar cards, "+N more", List on phones (3.6); decision 3 | none | none |
| C | Decision 4 (new Story without Script, in `_insert_post`, so New post and Fill month both follow it); decision 5 (note required on Send back) | `service._insert_post`, `service.send_back`, both only while the switch is on | none |

Each phase is built, tested, browser-checked at desktop and 390 px, reviewed and committed to `next` on its own.

## 5. Switch, safety and the way back

- **Switch `INSTAGRAM_STAGE_PANEL`** (off by default; `instagram/config.py`, reported to the screens beside
  `instagramSales`). Off: today's panel, chips and server rules, unchanged. On: the new peek, full post and cards, and
  the phase C rules. Switched on locally first, then on the Droplet after the owner has tried it.
- **Way back:** set `INSTAGRAM_STAGE_PANEL=off` and restart. Phases A and B store nothing differently. Phase C only
  affects posts created while it is on (their Script step stays Skipped, which the team can set back to To do) and
  Send backs made while it is on. Once settled, the old panel and the switch are removed in their own commit.
- **Error strategy** (unchanged): saves fail loudly with a toast naming the post; a refused save keeps the person's
  words on screen; step changes save at once and say "Saved".
- **Light pages:** opening the calendar stays one request of its own; opening a post stays one; the full post adds
  none; products and Best-sellers still load only when pressed.

## 6. Files

| File | Change |
|---|---|
| `frontend/src/components/instagramPost.jsx` | Shares its pieces with the new panel; the old body stays until the switch is removed. (Built: `views/Instagram.jsx` chooses the panel by the switch.) |
| `frontend/src/components/instagramPostStage.jsx` (new) | The stage peek and the full post's sections, one draft (keeps `instagramPost.jsx` near its present size) |
| `frontend/src/lib/instagram.js` | `currentStage(post)`, the per-stage field table and the per-format table, as plain data |
| `frontend/src/components/instagramCalendar.jsx` | Cards, "+N more", List on phones (phase B) |
| `frontend/src/app/globals.css` | The full post width (reusing the CRO full-screen drawer rule) and the stage dots |
| `src/flowmerce/modules/instagram/config.py`, `modules/seo/api.py` | The switch |
| `src/flowmerce/modules/instagram/service.py` | Phase C only |
| Tests | `frontend/tests/instagram-stage.test.mjs`; backend tests for phase C |
| Docs | this plan, CHANGELOG, FILE_REGISTRY, roadmap, `.env.example` and setup (the switch) |

## 7. Tests with teeth

- Current stage: the first To do step in order; Post Done with Verification still To do is "Posted without
  Verification"; every step Skipped is Finished; an archived post is Archived; a step sent back makes that step
  current again.
- Each stage's peek shows its fields and no others; each format hides only its fields; a hidden field with words is
  shown; an unread check is never hidden.
- Moving between peek and full post keeps unsaved words.
- A day with three posts shows three cards and no "+0 more"; four shows three and "+1 more"; on All a card carries
  the brand.
- Phase C: with the switch on, a new Story (New post and Fill month) starts with Script Skipped and Send back without a
  note is refused; with it off, both behave as today.
- Browser: a post at each stage, desktop and 390 px; the switch off shows today's panel unchanged.

## 8. Not decided here

Left for later, each its own owner decision: a stored tracked link per post; separate footage and edit link fields,
and Verification re-opening when the edit changes after approval (the report's proposal, after Frame.io's "Needs work
needs a new version"); placing each check beside its field; a cross-post Shoot list grouped by location or product;
comments on a post; drag-to-move on the calendar; autosave of words.
