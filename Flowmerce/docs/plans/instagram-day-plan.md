# Instagram: the 2-day carousel and the 3-day reel

**Changed by the owner's plan of 30 Dec 2026** (built 31 Dec 2026, "Update both"; the text below says what holds now, the
sections dated 29 Dec say what was true then):

- **A reel is 21 seconds in 7 shots of 3 seconds, a carousel 5 pictures** (was 15 to 18 seconds; 4 or 5 pictures). The edit
  brief offers "About 21 s" in place of 17: 21.6 s at 100 beats a minute, 21.3 s at 90, 22 s at 120 (whole bars, rounded up).
  **The 3-second shots are the script's rule only.** The edit brief still cuts to the music, mostly 2 to 4 beats a shot (1.2 to
  2.4 s at 100; `brief_plan.py`); whether it should keep 3 seconds too is the owner's to decide.
- **Reel and carousel both take 3 days**: day 1 idea; day 2 script and shoot; day 3 edit, check and post.
- **Step dates are not in the code.** They are the days on Instagram > Lists, stored in the database the live server uses too.
  **Saved on 31 Dec 2026 at the owner's yes**, for Reel and Carousel: Idea 2, Script 1, Shoot 1, the rest 0 (before: Reel 2, 2, 1;
  Carousel 1, 1, 0). No date on the calendar moved. Way back: put the old days back on Lists
  (`data/undo/instagram-step-days-2026-12-31.json`). The live server counts plain days until `INSTAGRAM_DAY_PLAN` is on there.

Owner, 29 Dec 2026 ("Plan for implementation", then "Write plan, build B"): a carousel is made in 2 days and a reel in 3, and
Flowmerce carries the team through each day:

- **Carousel.** Day 1: the idea (what the post targets, says and does) and the start of the pictures, from AI prompts Flowmerce
  gives for the software the team uses. Day 2: finish, review, post. 4 to 5 pictures.
- **Reel.** Day 1: idea, script, props. Day 2: the shoot, frame by frame with camera angles, light and where the props lie.
  Day 3: the edit, from a very detailed prompt for an AI editor, to a reel of 15 to 18 seconds; review; post.
- **Posting.** At the best time Flowmerce suggests, with hashtags, tags, description and links.
- **For whom.** US women of 50 to 65 (and others over 35) with money to spend on higher-priced pieces.

The owner's answers the same day: AI pictures are **in-house first** (shoot whenever it can be shot; AI only for a picture that
cannot be shot, always from the product's real photos, with Instagram's AI label on; no fixed limit); the team makes pictures in
**Higgsfield and Google Gemini** and edits reels in **Higgsfield**.

## What was done on 29 Dec 2026 (no code)

- Instagram > Lists: a carousel's Idea and Script 1 day before the post, the rest on the post day; a reel's Idea and Script 2
  days before, Shoot 1 day before, the rest on the post day.
- The calendar of 30 Dec 2026 to 12 Jan 2027 was written (28 posts, both stores) and the 16 imported posts of those days
  archived. Way back: `data/undo/instagram-calendar-2026-12-29.json`.

## Three steps

| Step | What | State |
|---|---|---|
| **A** | Switch on what is already built and released: the calmer post panel, the script and camera-angle writer (`INSTAGRAM_GEMINI_SCRIPT`), the edit brief (`INSTAGRAM_EDIT_BRIEF`) | Waits for the owner: guide folders connected on the Droplet, the switches, one restart. Paid: a script at most $0.36 a post, a brief at most $1.65 |
| **B** | The five new parts below, behind `INSTAGRAM_DAY_PLAN` | **This plan.** Built; on locally only since 29 Dec 2026 |
| **C** | Caption, hashtags, alt text and links (the final pack), today tied to `INSTAGRAM_CONTENT_ENGINE` | Waits for the owner's decision on weekly ideas |

## Step B: what the team sees with `INSTAGRAM_DAY_PLAN` on

1. **Step dates count working days.** "2 days before" means two days the team works. A reel posted on a Monday gets its Idea
   on Friday and its Shoot on Saturday, without anybody setting a date by hand. Work that would fall on a day off moves to the
   working day before, and the steps before it keep their distance from it.
2. **Every writer writes for the same reader.** The ideas, the script and the final pack are told who reads them (the line
   above, `engine_write.AUDIENCE`). A reel is planned for 21 seconds in 7 shots of 3 seconds, a carousel for 5 slides.
3. **Picture prompts on a carousel.** A section on the post, read only when opened: one prompt a slide, ready to copy into
   Higgsfield or Gemini, with the links of the product photos to attach. The section starts with "Shoot it if you can".
   - The prompt is put together by Flowmerce, not written by an AI: the slide's own words from the Script and Shot list boxes,
     then the two fixed rules every AI picture of ours carries (`blog_scenes.strict_products_rule`, `blog_scenes.REALISM`).
   - Only the post's own products, at most 3 a picture: the ones the slide names, else the post's first three.
   - **No product, no prompt** (owner's hard rule of 2 Dec 2026): a post with no product chosen, or whose products have no
     photo, gets none and says what to do. A slide that names a product without a photo, or more than three products, gets
     no prompt and says why; a product left out for want of a photo is named above the slides.
   - **No prompt says the title of a post product whose photo is not attached to it**, or the picture tool would invent
     that product. So a Shot list written for the whole carousel that names a product a slide does not show is left out of
     that slide's prompt, and the slide says so. A title is known across capitals, line breaks and extra spaces.
   - Read again after every save of the post, so a copied prompt never holds older words or products.
   - No words in the picture: the slide's words are added afterwards.
   - It reminds the team to tick "AI-made media" and to switch Instagram's AI label on; the post's existing warning does the
     rest. Nothing is hidden from Instagram: the label is what keeps the reach.
4. **A 21-second reel and a prompt for Higgsfield.** The edit brief offers "About 21 s" and starts on it (9 bars at 100 beats a
   minute, 21.6 s; 21.3 s at 90, 22 s at 120). A finished brief has **Copy for Higgsfield**: the same checked shots, words and music
   as plain text for Higgsfield's footage editor, which starts by forbidding new footage, people, cloth and words. Every
   time in it is in seconds (a phone clip may not be at 30 frames a second), and what only a person can do (choosing a
   track, licences, consent) stays in the editor's brief.
5. **Suggest a time.** Beside the post's time: the two hours of that weekday in which the store had most visits over the last
   28 days, with the start of them as the time to post. One press, one request; nothing is read until somebody asks.

## How it works

- `config.day_plan_on()`: `INSTAGRAM_DAY_PLAN`, only while `INSTAGRAM_CALENDAR` is on. Every page's answer carries
  `day_plan`, so the screens show the new parts only then.
- `workflow.working_due_dates` beside `workflow.due_dates`; `service._due_dates` chooses. Dates already stored do not change;
  a new post, a moved post and "Auto" on a step use the new count.
- `picture_prompts.py`: pure. `day_plan.picture_prompts_page` reads the post and the store's saved product list
  (`seo.services.sync.products_for`), then `GET /api/instagram/posts/{id}/picture-prompts`.
- `best_time.py`: pure. `day_plan.best_time_page` asks CRO's own `buy_heatmap(brand, 28)` (kept 5 minutes, shared with the CRO
  page), then `GET /api/instagram/best-time`. When Shopify's hourly visits cannot be read, CRO answers with orders by hour and
  the line says so.
- `brief_rules.LENGTHS` gains 21; `brief.py` offers it only while the switch is on. `brief_layout.higgsfield_text` is made from
  the same `rows(plan)` as the editor's brief, so the two cannot disagree.

## What it costs

Nothing new is paid. The picture prompts and the Higgsfield prompt are text put together by Flowmerce; the pictures and the
edit are made on the team's own Higgsfield and Gemini accounts. "Suggest a time" is 4 Shopify report questions at most once
in 5 minutes a store, the same ones the CRO page asks. No new table, no SQL, no timer, no cache of its own.

## Not checked, not built

- Higgsfield's footage editor was read from its own description (it edits supplied clips to a written brief); **no real reel
  has been sent through it**. The first one is the test: read what comes back before the team relies on it.
- Big brands' edit patterns and trending music are not chosen by Flowmerce: no service gives them. The brief keeps its request
  box ("start on the reveal"), and a person picks the track.
- Flowmerce does not post or schedule on Instagram.
- **Today's count of AI-made posts still marks a month above 5% and above 10%** (`workflow.AI_AMBER_SHARE`,
  `AI_RED_SHARE`; owner, 17 Dec 2026). The owner's "in-house first" of 29 Dec named no fixed limit, so the marks no longer
  say what the rule is; taking them out, or keeping them as a plain count, is the owner's to decide and was not part of step B.
- The calendar import (`content_calendars.py`, run once on 18 Dec) keeps counting plain days: it is not run again.
- A picture prompt knows a product by its full title only. A product spoken of in other words ("the new cloth") is not
  caught by name; the strict rule inside every prompt (only the attached products, no other fabric) covers it. A slide
  heading with no words after it gets no card.
- The audience line is one line of code. A box for it on Lists needs a small SQL change (`ig_setting` allows named keys only).
- Instagram's own figures (when our followers are online) are not read: there is no working Instagram connection. Store
  visits stand in for them.

## Error strategy

- Loud: a post or store that cannot be read (the usual Instagram errors, naming the post).
- Quiet, said on the screen: no product chosen, a product without a photo (named, and a slide that names it gets no
  prompt), a slide naming more than three products, a whole-carousel Shot list naming a product a slide does not show
  (left out of that prompt, with a note), a Script or Shot list box too long to hold the shot plan, a script
  without "Slide 1" lines, too few visits to suggest a time, Shopify's hourly visits not readable (orders are used; when
  nothing can be read the line says so and the reason is logged).
- Log only: nothing.

## Switching on, and the way back

Off by default. On locally first (`INSTAGRAM_DAY_PLAN=on` in `.env`, restart), then on the Droplet at a release with the
owner's yes. Way back: take the line out and restart; step dates set while it was on stay as they are, and "Auto" on a step
gives it the old date again.

## Tests

`tests/unit/instagram/`: `test_workflow.py` (working days: Monday reel, Sunday post, every day off, a week of days off),
`test_picture_prompts.py`, `test_best_time.py`, `test_brief_rules.py` and `test_brief.py` (21 s, the Higgsfield text),
`test_day_plan.py` (the switch: off changes nothing; the audience line; the two page answers). Frontend:
`tests/instagram-day-plan.test.mjs` for the small helpers and where the parts show.

## Checked on 29 Dec 2026

- All Python tests (7,886), `ruff`, `mypy`, all frontend tests (1,171) and the build pass. 52 deliberately broken copies of
  the new rules each made a test fail.
- On the real data, read only, with the switch on for one run and the `.env` untouched: a suggested time for both stores
  (Ridhi, a Monday: 09:00; Cotton Print Club, a Monday: 07:00; 1.7 s the first time, kept for 5 minutes after), and the
  picture prompts (0.07 s). All 8 carousels of 30 Dec to 12 Jan answer "choose the post's products first": none has a
  product yet. With the switch off both addresses answer 404 and a post page is as before (0.2 to 0.4 s either way).
- On the demo screens: the folded prompts on a carousel (none on a Reel), Suggest a time with Use, the 17-second choice,
  Copy for Higgsfield, at desktop and phone width, with no console errors.
- Not checked: the older post panel in a browser (its parts are pinned by tests), a real picture made from a prompt, a
  real reel through Higgsfield.
