# Instagram module, part 3 phase B: suggested home-and-living creators: detailed plan

**Status (18 Dec 2026):** written at the owner's request ("Write the plan") while the Instagram token is awaited;
reviewer PASS on the second read.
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
| 4 | `GET /{ig-id}?fields=business_discovery.username(<one watched brand>){username,name,followers_count,media_count,biography,media.limit(12){caption,like_count,comments_count,timestamp,media_type,media_product_type,permalink}}` | Business discovery works for a brand we name, and gives the display name for the message's `{name}` |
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
| Competitors | `flowmerce.competitor` (CRO > Competitors) has names and websites but **no Instagram handle** | Brands to watch is the Instagram team's own list of handles (section 6) |

## 4. Where candidates come from (unchanged from the approved plan, section 3.1)

1. **People who tag Ridhi or CPC** in a post (call 3). Found via "Tagged us" (already in the list).
2. **Handles written in the captions of brands we watch** ("styled by @..."), read with business discovery (call 4).
   Found via "Named by a similar brand" (the existing `competitor_tags` entry with a clearer label, section 6).
3. **Creator Marketplace**, searched by a person in the Instagram app and typed in as today. Found via "Creator
   Marketplace" (new list entry).

Never used, stated in the job's header so no one adds them later: scraping, logging in as a person, browser bots,
bought lists, automatic messages, hashtag search (needs Meta's Public Content Access review), private details
(address, phone, personal email, followers' data). Personal accounts cannot be read through Meta's access and are
not suggested.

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
2. **Gather handles.** Per brand: the posts that tag us since the last run (call 3, paged, at most 2 pages). Then
   each watched brand's last 12 posts (one call each), keeping the `@handles` in their captions.
3. **Drop the ones already known**, in one database read: any creator in `ig_creator` (including Do not work), any
   suggestion already shown, approved or dismissed, and any handle checked in the last 90 days that was not home and
   living or not readable. Our own two accounts and the watched brands themselves are never candidates.
4. **Read each new candidate once** (business discovery: profile, display name and last 12 posts in one call), at
   most 60 a day (decision 10). Only the one Meta answer that means "not a business or creator account" (call 5
   names it) marks a candidate "not readable" for 90 days. Every other error (missing permission, bad request,
   expired token, an unknown error) stops the run with its reason and marks no candidate, so a wrong token scope or
   field name can never hide a day's candidates.
5. **Home and living** (pure rule, section 3.2 of the approved plan): at least 3 of the last 12 posts (the team can
   change the 3) use a word from the team's Home and living words, in the caption, its hashtags or the bio. How a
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
   decision B4.
8. **Rank** (pure rule, `finder.rank`): tagged us before named by a brand; then more sources (tagged both brands,
   named by two watched brands); then engagement, highest first; then the handle, so the order is always the same.
9. **Show at most 20 new a day** (decision 6). The rest stay waiting and are shown on the next days, best first; a
   waiting suggestion older than 30 days is read again before it is shown (numbers age).
10. **Close the run**: the run row gets finished time, calls made, candidates read, suggestions added and the reason
   if it stopped early.

**Stops:** "too many calls" or the usage stop ends the run for the day (the next day carries on); an expired or
missing token ends it and the Creators page says so (section 8). Retries only for network and server errors, at
most 3 with growing waits (the Ads client's rule), so retries never use up the allowance. The thread checks its stop
signal between candidates and runs at most once a day.

**Estimated cost, measured at build:** about 75 Meta calls a day (2-4 tag reads, 1 per watched brand, at most 60
candidates), far below Meta's allowance (confirmed by call 7). On the Droplet: one profile in memory at a time,
under 20 MB, about 1-2 minutes a day. No Claude (decision 8: the photo check stays off).

## 6. Lists: what the team can change

All in Instagram > Lists, in the existing Creator lists card, saved with its version like today's lists.

- **Home and living words**: the starting list of the approved plan (home decor, homedecor, interior, bedroom,
  bedding, quilt, throw, cushion, tablescape, table setting, tablecloth, hosting, dinner party, kitchen, dining,
  cottage, cottagecore, farmhouse, slow living, vintage home, block print, textile, handmade, sustainable home,
  holiday table, Christmas table, Thanksgiving table), each word mapped to a niche tag.
- **Posts that must match**: 3 of 12.
- **Followers from / to**: 5,000 / 100,000.
- **New suggestions a day**: 20 (1-50). **Profiles read a day**: 60 (1-100).
- **Never count**: words or hashtags that never count as home and living (section 5 step 5).
- **Brands to watch**: Instagram handles with a short name, at most 30. Starts empty with a hint naming the brands
  ticked in CRO > Competitors, whose handles the team types (decision B2).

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
- **Read numbers** on a creator's panel (part 2's planned phase B): one call per press, at most once an hour per
  creator, fills the numbers with "from Meta" and the date.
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
- `src/flowmerce/modules/instagram/finder.py`: pure rules: handles from captions, home and living match, size band,
  sponsored share, reasons text, rank, the day's 20.
- `src/flowmerce/modules/instagram/instagram_reads.py`: the module's only door to Meta: the four reads (own
  account, tags, business discovery, one creator's numbers), using only the Ads client's general read (`get`). It
  builds the client's account from the Instagram token (the ad-account id is not used by `get`), and turns the
  client's errors into its own messages, so an expired token says to renew the Instagram token by its own name, not
  the Ads one. Pass the client in so tests use a fake.
- `src/flowmerce/modules/instagram/finder_data.py`: reads and writes the two new tables.
- `src/flowmerce/modules/instagram/finder_job.py`: the daily run (section 5) and its thread.
- `src/flowmerce/modules/instagram/suggestion_service.py`: Approve, Not for us, Read numbers, the Suggested part of
  the Creators answer.
- `frontend/src/components/instagramSuggested.jsx`: the Suggested card and the Message button.
- Tests: `tests/unit/instagram/test_finder.py`, `test_finder_job.py`, `test_suggestion_service.py`;
  `frontend/tests/instagram-suggested.test.mjs`.

Changed:
- `instagram/config.py` (`suggestions_on`, the tokens and account ids), `api.py` (routes), `creator_frame.py`
  (the new setting, the Never count list and the Found via entry), `creator_service.py` (Suggested in the
  Creators answer; Read numbers; Forget also empties the suggestion), `collab_service.py` (I sent it opens a round).
- `seo/app.py` (start the thread where `SCHEDULER` is on), `seo/api.py` (pages switch).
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
- **Rank:** the stated order, ties broken by handle, the same every run.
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
- **B2. Brands to watch:** the team types the handles (recommended); the hint names the brands ticked in CRO >
  Competitors. Alternative: Claude looks up those brands' handles during the token check, and the team confirms them.
- **B3. Run time:** 03:30 India time, every day (recommended): a quiet hour on the Droplet, and the list is ready
  when the team starts.
- **B4. People who tag us but have under 5,000 followers:** still suggested, marked "under 5,000: a customer who
  tagged us" (recommended), because they already own and like our products. Alternative: the size band applies to
  everyone.
- **B5. The token's variable names:** `RIDHI_INSTAGRAM_TOKEN` and `CPC_INSTAGRAM_TOKEN`, or one `INSTAGRAM_TOKEN` if
  one system user covers both brands. The owner chooses when adding it.

## 13. Build order, switch-on and undo

1. Token check (section 2); results into this plan; owner approval.
2. SQL file and rollback; run on the ERP database only with the owner's yes.
3. Pure rules and their tests; the Meta door with a fake; the run with a fake Meta; the service and routes.
4. Screens, demo, browser check at 1440 and 390 px; reviewer; one module commit to `next`.
5. Switch on locally (the local app runs no background jobs, so an admin presses Run now), check the list with the
   team; then, after a release, on the Droplet.

Undo: switch `INSTAGRAM_CREATOR_SUGGESTIONS` off and restart (the thread stops, the card goes); revert the commit;
`instagram_creator_suggestions_rollback.sql` removes the two tables (approved creators stay in `ig_creator`).
