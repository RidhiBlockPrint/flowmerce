# Instagram module, part 3 phase B: suggested home-and-living creators: detailed plan

**Status (18 Dec 2026):** written at the owner's request ("Write the plan") while the Instagram token is awaited;
reviewer PASS on the second read. **Revised the same day after the owner's answers** on B2, B3 and B4 (sections 4,
4a, 5, 6, 12): the system finds creators itself, people who tag us follow the owner's rule, and past collaborators
are analysed. **Built 18 Dec 2026 (owner: "Build it"):** section 4a as `scripts/import_past_creators.py` and
`instagram/past_creators.py`, with these differences from the text below: "Work with again" is the existing
Collaborations results table per creator, now with Engagement and ranked by code orders, then posts, then
engagement (extend, not a new card); it shows the chosen period (30, 90 or 365 days, top 50), so a creator gifted
more than a year ago does not appear there (their record and rounds stay on Creators); link sales are not built
(the sheets give no link campaign words); the sheets have no post dates for Ridhi, so Posted carries the gift date
and the round's notes say so; old rounds are closed on the import day; creators we worked with are "conditional"
(the app allows no more before the four gates are marked) with no re-check date; codes come from the owner's codes
file only. Engagement is the typed figure from the outreach sheet (likes and comments on a typical post), not yet
engagement on the posts about us: that needs the Instagram token (phase B). Also decided with "Build it": good engagement for creators who tag us is **2.5%** (the top quarter of our
own collaborated creators; 3% was too strict) and **mahjong** joins the topic words.
**Nothing is built.** This is the detailed version of phase B in `instagram-sales-and-creator-finder.md` (section 3),
whose decisions 6, 7, 8 and 10 the owner approved as recommended on 18 Dec 2026. Before any code:

1. The owner adds the Instagram token to `.env` and tells Claude the variable names only (section 2).
2. Claude runs the read-only token check (section 2) and writes its results into this plan. Every point marked
   *(confirm)* is then either confirmed or changed, and a changed point is shown to the owner again.
3. The owner approves this plan, including the new decisions in section 12 and the file list in section 10.

## 1. What the owner asked for, and what phase B gives

The owner, 17 Dec 2026: "a legal and ethical way for finding the creators that we can barter with so that our
Instagram team don't have to search daily", with "only home and living" creators, and the team able to message a
creator directly once their analytics suit us.

The owner, 18 Dec 2026: "I don't want that our team manually fills the Instagram data of other creators to analyse;
our system should be capable by itself to search for them, and if they want to check some creators manually that
should also be an option", with priority on "creators creating content in home and living, block printing,
handmade articles, dining and decor, bedroom decoration, etc. according to our products". And: "we don't want
customers who already know us", except creators we have never worked with who tagged us and have 10,000 followers,
or 5,000 and above with good engagement. The owner will also share the creators we worked with before, to find who
brought the most engagement and purchases and to promote new products through them (section 4a).

Phase B gives the team, every morning, a **Suggested** list on Instagram > Creators: at most 20 new home-and-living
creators a day, best fit first, each with the reasons in plain words and the numbers Meta shows publicly. The team
approves a suggestion (it becomes a creator in part 2's list, numbers filled) or dismisses it for good. Once
approved, Message opens the creator's Instagram chat with the first-message template copied, and I sent it starts
part 2's gift round. A person always sends the first message.

## 2. The token check (first step, read-only, about 10 calls)

Run by Claude once the owner says the token is in `.env`: a one-off Python check in the session's scratch folder
that reads the token from `.env` through the Ads module's read-only client (the same client decision B1 reuses), and
prints only answers and field names, never the token. It is not project code. Nothing is posted, sent or changed. The calls (Graph API, version pinned as Ads pins it, `v27.0`):

| # | Call | What it settles |
|---|---|---|
| 1 | `GET /me/accounts?fields=name,instagram_business_account{id,username}` | Each brand's Instagram business account id, and that both Pages are assigned to the token |
| 2 | `GET /{ig-id}?fields=username,followers_count,media_count` (each brand) | The token reads our own accounts |
| 3 | `GET /{ig-id}/tags?fields=id,username,caption,timestamp,permalink,media_type&limit=50` (each brand) | Posts that tag us can be read, and they carry the poster's handle *(confirm)*; whether `instagram_manage_comments` is needed for this *(confirm)* |
| 4 | `GET /{ig-id}?fields=business_discovery.username(<one watched brand>){username,name,website,followers_count,media_count,biography,media.limit(12){caption,like_count,comments_count,timestamp,media_type,media_product_type,permalink}}` | Business discovery works for a brand we name; gives the display name for the message's `{name}` and the account's own website *(confirm the field)*, used to find brands' handles (section 4) |
| 5 | The same for one known home creator, and for one personal account | It works for creator accounts; **the exact Meta error a personal (not business or creator) account gives** *(confirm the code)*, the only answer that marks a candidate "not readable" (section 5) |
| 6 | Call 5 asking also for a Reel's view count field *(confirm the field name)* | Whether other accounts' Reel views are readable; if not, part 2's views red flag stays blank for suggestions and the page says so |
| 7 | The usage headers of every answer | Meta's allowance for these reads, to set the daily caps safely |

The two account ids from call 1 are not secret; they go into `.env` as `RIDHI_INSTAGRAM_ACCOUNT_ID` and
`CPC_INSTAGRAM_ACCOUNT_ID` (settings in one place). The results are written into this section, then the plan goes to
the owner.

## 3. What is already there to build on (checked 18 Dec 2026)

| Need | Already in the code | Used how |
|---|---|---|
| The creator record | `flowmerce.ig_creator` (part 2): handle, brands, niche tags, found via, the numbers (followers, median likes/comments/Reel views, sponsored share), `numbers_source` ('typed' or 'meta'), `numbers_read_at`, `do_not_work` | Approve writes a creator here with `numbers_source = 'meta'`; no new creator table |
| Fit rules | `instagram/vetting.py`: `engagement_rate`, `red_flags`, `score`, the team's cut-offs in Lists | Run unchanged on suggestions, so a suggestion and a creator are judged alike |
| Lists and settings | `ig_list_item` (kind, key, label) and `ig_setting` (key, JSON value), each limited by a database check | New list entries and one new setting key (section 6) |
| Message templates | `creator_frame.STARTING_TEMPLATES`, edited by the team in Lists | The Message button copies the first message, filled in |
| A read-only Meta helper | `ads/meta.py` `MetaClient`: only GET, token in the header and scrubbed from errors, retries for network and server errors (5, 15, 45 s), stops at 90% of Meta's usage with `rate_limited` | Reused (decision B1) |
| Background jobs | One daemon thread per module, started in `seo/app.py`, only where `SCHEDULER` is on (the Droplet), e.g. `cro/scheduler.py` | `instagram/finder_job.py` follows the same pattern |
| Competitors | `flowmerce.competitor` (CRO > Competitors) has names and websites but **no Instagram handle** | Brands to watch starts from these competitors; the system finds each one's Instagram handle by matching its website (section 4) |

## 4. Where candidates come from: the system finds them itself

Nobody types a creator's numbers. With the token, every number comes from Meta; the team only decides.

**What Meta's official access allows.** It has no search of Instagram by topic that names the people behind the
posts: its hashtag search returns posts without their author, and needs Meta's Public Content Access review *(confirm
in the token check)*. So the system finds creators the way a person would, by following accounts outward from ones it
can name, every day, automatically:

1. **Brands like ours.** For each brand ticked in CRO > Competitors, the system finds the brand's Instagram handle
   itself, once: it tries the handles the brand's name and website suggest, and keeps one only when that account's own
   website matches the brand's website (call 4). Then it reads that brand's last 12 posts and keeps the `@handles` in
   their captions ("styled by @...", "shot by @..."). Found via "Named by a similar brand". The team can add or remove
   a brand in Lists; a brand whose handle cannot be found this way is listed there for the team to give its handle.
2. **Creators named by good creators.** Every creator the system has judged home and living (suggested, approved, or
   one of our past collaborators, section 4a) has their last 12 captions read for the `@handles` they name:
   collaborations, features, friends. Good home creators mostly name other home creators, so the list grows by itself
   and stays on topic. Found via "Similar accounts" (already in the list). One step out per creator, each creator's
   captions read again at most once a month.
3. **People who tag Ridhi or CPC**, only under the owner's rule (decision B4): never worked with us, and 10,000
   followers or more, or 5,000 or more with good engagement. Found via "Tagged us".
4. **A manual check, as an option.** The team types only a handle (seen on Instagram or in Instagram's Creator
   Marketplace); the system reads the profile and numbers itself and judges it like any suggestion. Found via the
   team's choice ("Creator Marketplace" is a new entry).

Paid creator databases that search by topic are not planned (they cost money every month); they would be weighed
only on the owner's yes.

Never used, stated in the job's header so no one adds them later: scraping, logging in as a person, browser bots,
bought lists, automatic messages, private details (address, phone, personal email, followers' data). Personal
accounts cannot be read through Meta's access and are not suggested.

## 4a. Creators we worked with before (owner, 18 Dec 2026)

The owner will share the creators we collaborated with. From the list the system:

1. **Imports them** into Instagram > Creators with their past gift rounds (part 2's tables: `ig_creator`, and
   `ig_collab` with its discount code and post link), as "worked with us", so they are never suggested as new.
   The file's "barter or paid" and "sales figure we already know" go into the round's notes, shown as "owner's
   figure" beside the counted one and never added to it (`kept_code_orders` stays reserved for Forget). **A dry
   run shows the counts first; the real import writes the ERP database the live app uses, so it runs only on the
   owner's yes after seeing those counts.** Running it twice changes nothing (one creator per handle, one round per
   creator, brand and gift-sent date). One history line records the import.
2. **Reads their numbers from Meta** (followers, engagement now), and the likes and comments on their posts that
   tagged us, as far back as Meta's tags read goes *(confirm how far)*.
3. **Counts the sales they brought** with part 2's own rule (`collabs.code_results`: orders that used the round's
   discount code in its code window, net of refunds). The window opens on the day the gift was sent, so the file
   needs that date; a round without it shows "no gift-sent date: sales not counted", never a guessed day. Links:
   only when the file gives the link's campaign word (`utm_campaign`), orders whose first visit carried that word
   are counted too *(to check on real orders first)*; otherwise link sales are not counted. Our stored orders carry their discount codes from
   December 2021 for Cotton Print Club but only from 28 December 2025 for Ridhi, so older Ridhi collaborations show
   engagement only, and the page says so. A collaboration with neither a code nor a tracked link cannot be tied to
   sales; it shows engagement only, never a guessed figure.
4. **Shows a "Work with again" list** on Instagram > Collaborations: past creators ranked by sales, then by engagement
   on their posts about us, each with what we sent and when, to choose who promotes new products.
5. **Uses them as starting points** for section 4 step 2: the creators they name are read first.

Steps 1, 3 and 4 need no Instagram token (only our own orders), so they can be built and used **before** the token
arrives, as soon as the owner sends the list. Steps 2 and 5 wait for the token, so until then Work with again ranks
by sales only (plus any likes and comments the file gives), and says so.

What the list needs, per creator (a spreadsheet, Excel or CSV): Instagram handle; brand (Ridhi, CPC or both); **the
date the gift was sent** (needed to count code sales); products sent; links to their post(s) about us; the discount code they used, if any; the link they used and its campaign word, if any;
barter or paid; any sales figure we already know. **Leave out addresses, phone numbers and emails**: they are not
needed. The file goes in `Flowmerce/data/` (never committed) and is read only by the import.

## 5. The daily run (on the Droplet only)

Once a day at a quiet hour (decision B3), behind `INSTAGRAM_CREATOR_SUGGESTIONS` (off), which needs
`INSTAGRAM_CREATOR_WORK` on.

1. **Claim the day.** The day is the team's day (India time, `TEAM_TIMEZONE`), so 03:30 and 23:59 India time are
   the same run day. The run claims the day's row in `ig_finder_run` (unique per workspace and day) in one step: it
   inserts it, or takes it over only when that row **did not finish** and started more than 30 minutes ago (the run
   died, for example in a Droplet restart) or **stopped early because Meta was down** (server errors or no connection
   after the retries). A run stopped by Meta's allowance ("too many calls" or the usage stop) waits for the next day,
   so no one calls Meta again while it is still limited. A finished day, or one being run right now, is never claimed twice. Section 7's Run now uses
   the same claim.
2. **Gather handles** (section 4): the watched brands' last 12 posts (one call each); the captions of home-and-living
   creators not read in the last 30 days, past collaborators first (at most 20 a day); the posts that tag us since the
   last run (call 3, paged, at most 2 pages). Brands' handles not found yet are looked up first (at most 3 tries per
   brand, once).
3. **Drop the ones already known**, in one database read: any creator in `ig_creator` (including Do not work), any
   suggestion already shown, approved or dismissed, and any handle checked in the last 90 days that was not home and
   living or not readable. Our own two accounts, the watched brands, and anyone we worked with before (section 4a)
   are never candidates.
4. **Read each new candidate once** (business discovery: profile, display name and last 12 posts in one call), at
   most 60 a day (decision 10). Only the one Meta answer that means "not a business or creator account" (call 5
   names it) marks a candidate "not readable" for 90 days. Every other error (missing permission, bad request,
   expired token, an unknown error) stops the run with its reason and marks no candidate, so a wrong token scope or
   field name can never hide a day's candidates.
5. **Home and living** (pure rule, section 3.2 of the approved plan): at least 3 of the last 12 posts (the team can
   change the 3) use a topic word, in the caption, its hashtags or the bio. Topic words are of two kinds: **our own
   product words**, read from the catalogue at each run (the product types of both stores' active products, such as
   tablecloth, napkins, pillow cover, table runner, placemat, quilt, coaster, curtain, tree skirt, Christmas stocking,
   kitchen towel, apron, lampshade), so a new product type counts from the next day; and the **owner's topics** in
   Lists (section 6). How a
   word matches, with capitals ignored:
   - in ordinary text, as a whole word or with a plural ending (s, es): "quilts", "cushions" match;
   - in a hashtag, when the hashtag starts with the word (spaces in the word ignored): #tablescapes, #homedecorideas,
     #slowlivingathome match;
   - never when the text or hashtag is on the team's **Never count** list, which starts with: throwback,
     throwbackthursday, throwdown (so "throw" does not catch them).
   The matched words map to niche tags. A profile that fails keeps only its handle, the date and "not home and living",
   so it is not read again for 90 days.
6. **Numbers and flags** with part 2's rules: followers, median likes and comments, engagement, sponsored share
   (captions with #ad, #gifted, #sponsored or "paid partnership"), last post date, red flags. Reel views only if call
   6 confirms they are readable.
7. **Fits our size**: 5,000 to 100,000 followers (decision 7, changeable in Lists). People who tagged us follow
   the owner's rule instead (B4): 10,000 followers or more, or 5,000 or more with good engagement, with no upper
   limit.
8. **Rank** (pure rule, `finder.rank`), the owner's priority first: how strongly they are home and living (how many
   of their 12 posts match, and how many match our own product words, step 5); then engagement, highest first; then
   more sources (named by two brands or creators, tagged us); then the handle, so the order is always the same.
9. **Show at most 20 new a day** (decision 6). The rest stay waiting and are shown on the next days, best first; a
   waiting suggestion older than 30 days is read again before it is shown (numbers age).
10. **Close the run**: the run row gets finished time, calls made, candidates read, suggestions added and the reason
   if it stopped early.

**Stops:** "too many calls" or the usage stop ends the run for the day (the next day carries on); an expired or
missing token ends it and the Creators page says so (section 8). Retries only for network and server errors, at
most 3 with growing waits (the Ads client's rule), so retries never use up the allowance. The thread checks its stop
signal between candidates and runs at most once a day.

**Estimated cost, measured at build:** about 100 Meta calls a day (2-4 tag reads, 1 per watched brand, at most 20
creators' captions, at most 60 new profiles; plus up to 3 tries once per brand whose handle is not known yet), far
below Meta's allowance (confirmed by call 7). On the Droplet: one profile in memory at a time,
under 20 MB, about 1-2 minutes a day. No Claude (decision 8: the photo check stays off).

## 6. Lists: what the team can change

All in Instagram > Lists, in the existing Creator lists card, saved with its version like today's lists.

- **Topic words** (besides our product words, read from the catalogue): the owner's priorities, home and living,
  block printing, handmade, dining and decor, bedroom decoration (owner, 18 Dec 2026), as a starting list: home decor,
  homedecor, home and living, interior, block print, blockprint, hand block printed, handmade, handcrafted, artisan,
  textile, dining, dining table, table decor, tablescape, table setting, hosting, dinner party, bedroom, bedroom decor,
  bedding, cushion, throw, kitchen, cottage, cottagecore, farmhouse, slow living, vintage home, sustainable home,
  holiday table, Christmas table, Thanksgiving table, mahjong (owner, 18 Dec 2026). Each word maps to a niche tag; the team can add or remove words.
- **Posts that must match**: 3 of 12.
- **Followers from / to**: 5,000 / 100,000.
- **New suggestions a day**: 20 (1-50). **Profiles read a day**: 60 (1-100).
- **Never count**: words or hashtags that never count as home and living (section 5 step 5).
- **Brands to watch**: filled by the system from CRO > Competitors, each with the handle it found and checked
  (section 4); the team can add or remove brands, and gives a handle only where the system could not find one. At
  most 30.
- **Good engagement** for people who tagged us: 2.5% (decision B4, owner 18 Dec 2026), changeable.

These are stored as one new setting, `creator_finding` (`ig_setting`), because Instagram handles contain dots and
`ig_list_item` keys may not. Found via: suggestions from watched brands' captions use the existing entry
`competitor_tags`, renamed on screen from "Competitor's tagged posts" to "Named by a similar brand" (its key stays,
so creators already saved keep it). The label changes in `creator_frame.py`'s starting list, and the SQL changes
the stored label only where it is still the starting wording "Competitor's tagged posts", so a label the team
already rewrote is kept. One new entry, "Creator Marketplace".

## 7. The screens

- **Instagram > Creators: Suggested**, a card above the creator list when there are suggestions. It holds at most
  20 open suggestions: each morning's run tops it up to 20 from the waiting list (so at most 20 new a day, decision
  6), and it shows 15 rows with Show more (the 15-row list rule). An open suggestion nobody acts on for 14 days goes
  back to waiting, behind newer ones, and is read again before it is shown again (section 5 step 9). Each row: handle
  (link to the profile), followers, engagement, topics matched, red flags, and the reasons ("tagged Ridhi twice ·
  4.1% engagement · tablescapes and hosting"). The card's foot says when the last run finished and how many it read.
  - **Approve**: the creator is added to Creators with the numbers, "numbers from Meta" and the date, Found via and
    niche tags; the team then does part 2's gates and decision as today.
  - **Not for us**: hidden for good, with an optional reason from a short list (not our style, too big, too small,
    sponsored too often, other).
  - **Message** (on approved creators): opens `https://ig.me/m/<handle>` in a new tab and copies the first message,
    filled with the creator's display name (from Meta, or the handle when Meta has none) and the brand. The team
    picks the print. Nothing is sent by Flowmerce.
  - **I sent it**, beside Message: the team says the message went. It opens a gift round for that brand at part 2's
    Contacted stage, dated today, so part 2's follow-up reminders start (approved plan, section 3.4). It uses part
    2's own round creation; pressing it twice opens one round.
- **Check a creator** (the manual option, section 4 step 4): a box on Creators where the team types only a handle;
  the system reads the profile and numbers and shows the same row as a suggestion, with Approve and Not for us. One
  Meta call per check.
- **Read numbers** on a creator's panel (part 2's planned phase B): one call per press, at most once an hour per
  creator, fills the numbers with "from Meta" and the date. Nobody types numbers once the token is in.
- **Instagram > Collaborations: Work with again** (section 4a): a card ranking past creators by sales, then by
  engagement on their posts about us, with what we sent and when; a creator is opened from it as today. Loaded when
  the card is opened, not when the page opens.
- **Run now** in the Suggested card's foot, for admins only: starts the day's run when section 5's claim allows it (not run
  today, or today's run died or stopped early), so a finished day never runs twice. The local app runs no background jobs, so this is how it is tried
  locally; on the Droplet it recovers a day whose run failed.
- **Lists**: section 6.
- **Light pages**: the suggestions and the last run's row come inside the existing Creators answer, read side by
  side with its other reads (two more database reads in the same request), so the page makes the same number of
  requests when it opens. The Creators answer's time is measured before and after at build and reported; Today is not
  changed. Read numbers is one request on press.
- Demo answers with made-up handles; checked at 1440 and 390 px.

## 8. Errors: what fails loudly, what falls back quietly

- **Loud to the person:** Approve, Not for us, Message copy and Read numbers. A refusal names the handle and says what
  to do ("@handle is already in Creators", "Meta did not answer: try again in a minute"). Buttons are disabled while
  saving; pressing twice gives the same result (the suggestion's status is claimed in one step).
- **Quiet, logged and shown as a Notice:** the daily run failing or stopping early (token expired or missing,
  allowance reached, Meta down). Creators then shows the last good list and a Notice: "Suggestions were last updated
  on 19 Dec. Meta said the token has expired: ask the owner to renew it." The rest of Instagram works.
- **Log only:** per run, counts (read, not home and living, not readable, added) and the stop reason. Handles are not
  written to the log; the token never is (the Ads client scrubs it).

## 9. Privacy and what is stored

Only public business or creator profile figures and what the team types. Per suggestion: the handle, the brand(s)
that found it and how, up to 3 links to the public posts that tagged us or named them (for the "{post you liked}"
fill-in), the numbers of section 5, the matched words (not the captions), the status and dates. No photos, no
captions, no follower lists. A "not home and living" or "not readable" row keeps only handle, status and dates. A
dismissed row keeps handle and reason. If a creator asks to be forgotten, part 2's Forget deletes their creator
record as today and also empties their suggestion row down to handle, status "forgotten" and the date: nothing else.
That one line is kept on purpose, so the daily run never suggests them again (a person who asked not to be
contacted must not come back on the list). The Forget box says so.

## 10. Files

New:
- `new-database-sql/instagram_creator_suggestions.sql` and `_rollback.sql`: tables `ig_creator_suggestion` (one row
  per workspace and handle: sources, post links, numbers, matched words, reasons, status 'waiting' / 'shown' /
  'approved' / 'dismissed' / 'not_home' / 'not_readable' / 'forgotten', display name, dismiss reason, shown on,
  checked on, recheck after, version) and `ig_finder_run` (one row per workspace and day: started, finished, calls, read, added, stop reason);
  widens `ig_setting`'s key check with `creator_finding` and `ig_history`'s entity check with `suggestion`; adds the
  Creator Marketplace Found via entry and renames the label of `competitor_tags`; RLS on, server role only. Rollback drops the two tables and puts the checks back (stored
  suggestions are lost; approved creators stay in `ig_creator`).
- `src/flowmerce/modules/instagram/finder.py`: pure rules: handles from captions, topic words (our product words
  plus the owner's topics), home and living match, size band and the tagged-us rule, sponsored share, reasons text,
  rank, the day's 20, a brand's handle accepted only when its website matches.
- `src/flowmerce/modules/instagram/past_creators.py` and `scripts/import_past_creators.py`: reads the owner's list
  (section 4a), dry run with counts, then the import into `ig_creator` / `ig_collab`, safe to run twice; the Work
  with again ranking (pure rule, reusing `collabs.code_results`).
- `src/flowmerce/modules/instagram/instagram_reads.py`: the module's only door to Meta: the four reads (own
  account, tags, business discovery, one creator's numbers), using only the Ads client's general read (`get`). It
  builds the client's account from the Instagram token (the ad-account id is not used by `get`), and turns the
  client's errors into its own messages, so an expired token says to renew the Instagram token by its own name, not
  the Ads one. Pass the client in so tests use a fake.
- `src/flowmerce/modules/instagram/finder_data.py`: reads and writes the two new tables.
- `src/flowmerce/modules/instagram/finder_job.py`: the daily run (section 5) and its thread.
- `src/flowmerce/modules/instagram/suggestion_service.py`: Approve, Not for us, Read numbers, the Suggested part of
  the Creators answer.
- `frontend/src/components/instagramSuggested.jsx`: the Suggested card, Check a creator, Message and I sent it.
- `frontend/src/components/instagramWorkAgain.jsx`: the Work with again card.
- Tests: `tests/unit/instagram/test_finder.py`, `test_finder_job.py`, `test_suggestion_service.py`,
  `test_past_creators.py`;
  `frontend/tests/instagram-suggested.test.mjs`.

Changed:
- `instagram/config.py` (`suggestions_on`, the tokens and account ids), `api.py` (routes), `creator_frame.py`
  (the new setting, the Never count list and the Found via entry), `creator_service.py` (Suggested in the
  Creators answer; Read numbers; Forget also empties the suggestion), `collab_service.py` (I sent it opens a round).
- `seo/app.py` (start the thread where `SCHEDULER` is on), `seo/api.py` (pages switch).
- `instagram/data.py`: the catalogue's product types of both stores, read once per run (`flowmerce.product`, active
  only), and the CRO > Competitors names and websites (`flowmerce.competitor`), read only.
- `frontend/src/components/instagramCreators.jsx`, `instagramCreatorLists.jsx`, the demo, `.env.example`.
- Docs: CHANGELOG, FILE_REGISTRY, roadmap, setup (`INSTAGRAM_CREATOR_SUGGESTIONS`, the token and id names),
  folder structure, system overview, this plan's status.

## 11. Tests with teeth

- **Handles from captions:** `@linen.and.light`, a handle at the end of a sentence, an email address (not a handle),
  our own handles and the watched brand itself are left out, the same handle twice counts once.
- **Home and living:** 3 of 12 matching passes, 2 fails; capitals and hashtags (#Tablescape) match; plurals
  ("quilts", #tablescapes, #cushions) and compound hashtags (#homedecorideas) match; a word inside a longer ordinary
  word does not ("throwback" in text); a Never count hashtag (#throwbackthursday) does not; an empty bio and 0 posts
  fail.
- **Size band:** 4,999 and 100,001 out, 5,000 and 100,000 in; decision B4's rule for people who tagged us.
- **Rank:** more home-and-living posts first, then product words, then engagement; ties broken by handle; the same
  every run.
- **Topic words:** a product type added to the catalogue counts from the next run; an archived product's type no
  longer counts when no active product has it.
- **Tagged us (B4):** never worked with us and 10,000 followers in; 5,000 with 2.5% engagement in, 5,000 with 2.4% out;
  9,999 with 2% out; 4,999 out whatever the engagement; a creator we worked with before is never suggested.
- **Brand handles:** a handle whose account website matches the competitor's website is kept (with and without
  `www.`, `https://`, a trailing slash); a different website is refused; no match leaves the brand for the team.
- **Creators named by creators:** one step out only; a creator's captions read again only after 30 days; at most 20
  a day, past collaborators first.
- **Past creators import:** the dry run writes nothing and shows the counts; running the import twice gives the same
  creators and rounds; a row with an address, phone or email column is refused with the column named; a handle
  already in Creators gets the rounds added, not a second creator.
- **Work with again:** sales first, then engagement; a round without a code or link campaign word shows engagement
  only and never a sales figure; a round without a gift-sent date shows "sales not counted"; the owner's figure is
  shown beside, never added; a link campaign word from the file counts orders whose first visit carried that exact
  word, and a different or missing word counts none; Ridhi rounds before 28 Dec 2025 say "no stored orders then".
- **The day's 20:** 21 waiting shows 20, the 21st first tomorrow; a 31-day-old waiting suggestion is read again.
- **Known handles are never read again:** a creator, Do not work, dismissed, approved, not home within 90 days.
- **The run:** a second run on a finished day does nothing; a run that died (not finished, started over 30 minutes
  ago) or stopped early for Meta being down is claimed again, a run in progress or one stopped by the allowance is
  not; 23:59 and 00:01 India time
  are different run days; a "too many calls" answer stops and records why; an expired token stops, marks no
  candidate, and the Creators answer carries the Notice naming the Instagram token; a missing-permission or
  bad-request answer stops and marks no candidate; only the "not a business account" answer marks one not
  readable; at most 60 profiles read; the thread stops when asked. Meta is a fake passed in; time is a test input.
- **Approve twice** gives one creator; Approve of a handle already in Creators is refused with its name.
- **The card:** 25 waiting gives 20 open, the next morning tops up only what was acted on; an open suggestion left 14
  days goes back to waiting; I sent it twice opens one round at Contacted.
- **Forget:** a forgotten creator's suggestion keeps only handle, status and date, and the next run does not suggest
  them again even when they tag us.
- **Privacy:** no caption text and no handle in the stored log lines; the token never in an error.
- **Switch:** off hides Suggested and Read numbers, the routes answer 404 and the thread does not start.
- **Run now:** refused for anyone but admins; on a finished day it does nothing; on a day whose run died it runs.
- **Mutation check:** breaking each rule (band edges, the 3-of-12, the 90 days, the daily 20, the rank order) fails a
  test.

## 12. Decisions for the owner (recommended first)

- **B1. The Meta helper.** A (recommended): the Instagram module reuses the Ads module's read-only client
  (`ads/meta.py`) unchanged (only its general read), through its own small door (`instagram_reads.py`) that gives
  its own error messages. One place keeps the token scrubbing,
  retries and usage stop. This is an exception to the project rule that modules do not import each other's
  internals, which is why it needs your yes. B: move the client to a shared place used by both: cleaner, but it
  changes Ads files while another session works on Ads; better as its own later change. C: a copy in Instagram:
  two copies to keep in step (not recommended).
- **B2. Decided by the owner (18 Dec 2026):** the system finds creators and brands' handles itself; the team never
  types creators' numbers, and may check a creator by typing only the handle (section 4).
- **B3. When the daily search runs** (the automatic search of section 5: it reads the brands and creators, judges the
  new profiles and tops up the Suggested list): 03:30 India time, every day (recommended), a quiet hour on the
  Droplet, so the list is ready when the team starts work.
- **B4. Decided by the owner (18 Dec 2026):** no customers who already know us, except creators we never worked with
  who tagged us and have 10,000 followers or more, or 5,000 or more with good engagement. **Good engagement = 2.5%
  or more** (likes and comments on a typical post ÷ followers; owner, 18 Dec 2026): among the 222 creators of 5,000+
  followers we finished a collab with, the middle is 1.2% and the top quarter starts at 2.5% (our own outreach sheet);
  only 19% reach 3%. The team can change it in Lists. Recommended: no upper follower limit for them.
- **B5. The token's variable names:** `RIDHI_INSTAGRAM_TOKEN` and `CPC_INSTAGRAM_TOKEN`, or one `INSTAGRAM_TOKEN` if
  one system user covers both brands. The owner chooses when adding it.

## 13. Build order, switch-on and undo

0. **Before the token** (needs only the owner's list and approval): the past-creators import and Work with again
   (section 4a steps 1, 3, 4), with tests, reviewer and one commit to `next`; the dry run's counts go to the owner
   and the real import runs only on the owner's yes. Ranked by sales only until the token.
1. Token check (section 2); results into this plan; owner approval.
2. SQL file and rollback; run on the ERP database only with the owner's yes.
3. Pure rules and their tests; the Meta door with a fake; the run with a fake Meta; the service and routes.
4. Screens, demo, browser check at 1440 and 390 px; reviewer; one module commit to `next`.
5. Switch on locally (the local app runs no background jobs, so an admin presses Run now), check the list with the
   team; then, after a release, on the Droplet.

Undo: switch `INSTAGRAM_CREATOR_SUGGESTIONS` off and restart (the thread stops, the card goes); revert the commit;
`instagram_creator_suggestions_rollback.sql` removes the two tables (approved creators stay in `ig_creator`).
