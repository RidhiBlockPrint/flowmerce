# Creative Strategist: the missing material (redesign step 4)

Owner, 22 Dec 2026: "Approve as listed". Three parts, each behind its own switch, off by default. Nothing is written to
Meta, Shopify, Dropbox or Judge.me.

| Part | What | Switch | SQL file (run it first) | State |
|---|---|---|---|---|
| A | What happens in a winner's video | `CREATIVE_VIDEO_DETAILS` | `creative_video_details.sql` | Built 22 Dec 2026, off everywhere, SQL not run |
| B | Footage and product facts on a brief | `CREATIVE_FOOTAGE` | `creative_footage.sql` | Built 22 Dec 2026, off everywhere, SQL not run |
| C | Customer words from reviews | `CREATIVE_REVIEWS` | `creative_reviews.sql` | Being built |

## The five decisions (owner, 22 Dec 2026)
1. Finished ad videos may go to Google, with sound.
2. Paid buttons need full Creative access. Designers read the results.
3. Designers may see a product's price and units sold. Ad spend and ROAS stay hidden from them.
4. Reviews come through a Judge.me key the owner puts in `.env`. Part C waits for it.
5. Imported reviews are used for themes, labelled, and never quoted.

## Limits
- Gemini: at most $0.10 a video and $3 a week (Monday to Sunday, India), both brands together. About $0.05 a video is expected.
- Claude sorting reviews: at most $1 a run, inside the shared weekly Claude limit.
- Nothing paid runs by itself. A person presses a button that says what it costs.

## Part A: what happens in the video
- **Finding the file.** Meta does not give our app the video. The team saves finished videos in Dropbox under the ad's code, so
  the box on a Winners card suggests files with that code, or searches by name. A person confirms the file.
- **Reading.** Google watches the file once and notes each shot, the words on screen, what is said, the music and the opening.
  Its copy is deleted afterwards. The same file is paid for once, also when it is chosen for two ads or both brands. "Read again"
  is the only way to pay a second time.
- **Checking.** The notes say "not checked" until a person has compared them with the video. Only checked notes reach Claude.
- **Where they show.** Winners: the shots on screen where viewers left. A brief: the original, shot by shot, without money.
- **Copies.** Copies of one creative share its video. An ad whose headline Meta did not give is now a copy only of an ad with the
  very same name; before, all such ads with one code shared tags (CR251, 2 ads). This correction has no switch.
- **Who.** Looking through Dropbox, choosing, reading and checking need full Creative access. Others see the notes.
- **Too long.** A video of about 4 minutes or more, or a file over 500 MB, is refused.
- **Failures.** A failed reading says why and can be started again. Money is set aside before Google is asked, and given back when
  nothing was charged.

## Part B: footage and product facts
- **Footage.** The brief searches the names of pictures and videos in Dropbox, inside the folder the blog's picker may read. It keeps
  the place and the name, at most 30 files a brief. A file moved or renamed later has to be attached again.
- **Product.** A person chooses it; a version of an ad brings the ad's own product. Price, sizes and photos come from Shopify when
  the person presses the button, and are kept with their date. Units sold are counted from the orders of the last 90 store days,
  without test, cancelled, fully refunded and re-shipped orders. A part refund still counts, as on Instagram's best-sellers.
- **Who.** Searching and changing need full access to the board. Others see what is attached.
- **Speed.** A brief with a product opens in about 0.64 s on the local app, over the 0.5 s aim, because the units are counted fresh.

## Going back
Switch the part off: the pages are as before and what was saved stays stored. The `_rollback.sql` files remove the new tables and
columns. Each part is one commit, so it can also be reverted.
