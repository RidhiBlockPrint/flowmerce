# Instagram: Google Gemini writes the script and camera angles

Owner, 24 Dec 2026: "set gemini to generate the script ... in detailed explanation of how we are going to shoot the reel",
then "I don't want samples ... I just want the script and shoot angles to be written into text in their boxes, frame by frame".
Built 24 Dec 2026 behind `INSTAGRAM_GEMINI_SCRIPT`, off everywhere. **Google has not been asked yet**: tests use a made-up answer.

## What the team sees

On a post at Idea or Script: **Write the script**. After about a minute or two the post's own boxes hold plain text:

| Box | What it says, for every shot with its seconds |
|---|---|
| Hook | The chosen opening line |
| Script | Big idea, theme, and what happens in each shot, step by step |
| Shot list | Camera (where the phone stands, height, distance, tilt), Movement, Product, Light |
| Voiceover / On-screen text | The words said and shown |
| Props | Products and sizes, props, place, time of day, who is needed |

The team edits the boxes like any other words. **Ask for a change** rewrites them (at most twice a post); what was there is kept
under Earlier versions. A caption, products or filming place the team chose is never replaced.

## How it works

- Same words, form and checks as the content engine's script (`script_write.py`, `script_checks.py`); only the writer differs
  (`gemini_writer.py`, `seo/integrations/gemini_text.py`, model `gemini-3.8-flash`). An answer that fails a check goes back once;
  what is still wrong is a note above the boxes ("Check before filming"), until a person changes the words. The note stays
  with its version, so bringing an earlier one back shows that one's.
- Once the words are in the boxes the plan is set aside (`script._as_text`), so the boxes count. Words too long for a box keep the
  plan instead, as before.
- Independent of `INSTAGRAM_CONTENT_ENGINE`: it never starts the weekly ideas, and Claude is not asked.

## Money and privacy

- At most $0.18 a question, two questions a press, **$10 a week** for both stores (Monday to Sunday, India time), on Google's bill.
  Counted from `ig_script.cost_usd`; a question that may have been charged counts at its most, also one
  cut off by a restart. A change has to say what to change, so an empty press costs nothing.
- Google receives the brand guide, the post's title, idea and notes, and up to 12 product photos. `store` is off, so Google
  keeps no copy for later retrieval.

## Before it goes on at the Droplet

1. The brand guides copied privately to the server, for Instagram only (owner, 28 Dec 2026: "Build Instagram-only"): in the shared
   folder the live blogs and Creative would start sending them to Claude too. Copied 28 Dec to `/opt/flowmerce/brand-guides`
   (`ridhi/`, `cpc/`). Still to do there: `- ./brand-guides/ridhi:/app/instagram-guides/ridhi:ro` and the same for `cpc` under
   `volumes:` in `docker-compose.yml`, and `INSTAGRAM_GUIDES_DIR=/app/instagram-guides` in `.env`. The container's user (10001)
   must be able to read them: `ridhi/` and `cpc/` are 755, the files 644 in UTF-8, and `brand-guides` itself stays 700. Then
   `deploy-flowmerce.sh` with the running version, which makes the container again; a plain `docker restart` reads neither the
   new volume nor `.env`. Without a guide nothing is written, the button says why and the log names the folder.
2. A release, then `INSTAGRAM_GEMINI_SCRIPT=on` and a restart. No SQL: `instagram_script.sql` and `instagram_month_plan.sql`
   were run on 22 Dec 2026.
3. The first press is the first real answer from Google: somebody reads it before the team relies on it.

**Way back:** switch it off and restart. The button leaves; every word written stays in its box.

Ideas are not part of this: they are still the content engine's (Claude, off).
