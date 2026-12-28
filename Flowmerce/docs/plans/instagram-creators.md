# Instagram module, part 2: creator research and barter collaborations: plan

**Status (17 Dec 2026):** phase A **built** as recommended (owner: "Build as recommended", all eleven decisions in
section 4 as recommended), behind `INSTAGRAM_CREATOR_WORK` (off), committed to the local `next` branch, not released.
`new-database-sql/instagram_creator_work.sql` was **run on the ERP database on 17 Dec 2026** (switch still off). Phase B (numbers from Meta) waits for the token check.
The reviewer passed this plan on the third read before it was built.

What the built SQL does differently from the draft in section 6:

- A round keeps its prints as `products` (id and title, as part 1's posts do), not `product_ids[]`.
- There is no `arrived_on`, `posted_on` or `rights` column: those are stage dates in `stages` (decision 2A keeps
  Gift sent as a typed date, `gift_sent_on`, filled from the stage).
- Added: `close_outcome` (repeat, one-off, do not work with), `kept_currency` beside the kept code results,
  `workspace_id` on `ig_collab`, and `notes` on `ig_creator`; `niche_tags` is a JSON list.
- `ig_setting.key` also allows `creator_lists`, the version the creator lists save against.
- The store column of `sq_discount_sales_daily` is `store_id` (checked on the ERP database, 17 Dec 2026).

Part 1 (the post calendar) is built behind `INSTAGRAM_CALENDAR` in the local `next` branch; its SQL was run on 17 Dec 2026.

Written 17 Dec 2026 for the owner. The owner's requests of 17 Dec 2026 that this part covers:

- **Influencer research for promotions**: find, check and keep a list of creators who suit the two brands.
- **Barter collaborations only**: products for content. No paid posts, no commission. A discount code is for
  tracking only.
- **Amazon MCF is left out entirely** (owner, 17 Dec): gifts are sent through the separate MCF tool, outside
  Flowmerce. Nothing here reads, sends or refers to MCF orders, MCF tracking or MCF fees.
- **The Instagram team shapes it**: they add, edit and archive creators and collaborations themselves, and change
  the lists (niches, where found, score weights, timings, message templates) without a developer.
- **The calendar reminds**: follow-ups and "content due" dates show in Today, the way part 1's steps do.

Background research: `reports/Instagram module playbook.md`, chapters "Find twenty right creators" and "Gifting works
about half the time" (project folder, not in Git). Where this plan uses a number the research does not give, it says
"starting value": the team can change it in Lists.

## 1. What is already there (read before planning)

| What | Where | How part 2 uses it |
|---|---|---|
| Instagram module, sidebar entry, Hidden/View/Full access | `modules/instagram/`, section `instagram` | Two new sidebar items under Instagram, under the same access section (decision 7) |
| Today list, history lines, versions on saves, team lists, days off | part 1 `service.py`, `workflow.py`, `ig_history`, `ig_list_item`, `ig_setting` | Follow-ups and content-due dates join Today and skip days off; creators and rounds reuse history, versions and lists |
| Confirmed-claims and wording checks | part 1 `checks.py` (post fields only today) | Gains one function for free text, so briefs and messages get the same warnings |
| Catalogue product picker | part 1 post form | Choose the gifted print(s) from the real catalogue |
| Team list (Settings → Team) | `flowmerce.auth` | Each creator and each round has one owner, so Today is personal |
| Per-code daily sales, both stores | `sq_discount_sales_daily` (one row per store, day and code; net sales in the shop's own currency), filled by the Sync job, live since 16 Dec | A creator's code: orders and net sales, from our own database, no Shopify call |
| Synced Shopify orders with UTM fields | sync `order_map.py` (`utm_*`, `discount_codes`) | Not used in this part (decision 9) |
| Read-only Meta client with time limits, retries and token scrubbing | `modules/ads/meta.py` | Phase B only, through the same kind of helper |
| A section called "creators" | Creative · My creatives (editors and designers) | **Name clash**: part 2's switch and keys never use the bare word "creators" |

**Not assumed:** an Instagram business account id stored in Flowmerce, and a Meta token known to carry Instagram
permissions. Today's Meta tokens are the Ads tokens.

Part 1's plan named "reading post results from Meta" as part 2 and Creators as part 3. The owner asked for creators
next, so this is part 2 and reading post results becomes a later part; part 1's plan is updated to say so.

## 2. How it works for the team

### 2.1 Two new sidebar items (no in-page tabs)

| Sidebar item | What it holds |
|---|---|
| **Creators** | The research list: every creator found, their fit, numbers, score and the decision. 50 to a page, searched and filtered on the server |
| **Collaborations** | Each barter round with a creator, grouped by stage, with what is due next. 50 to a page |

Both sit under Instagram, after Verification and before Lists.

### 2.2 A creator (research)

One record per Instagram account, shared by both brands, marked for Ridhi, CPC or both.

- **Who**:
  - handle (unique, stored without "@" and in lower case);
  - niche tags;
  - how found (customer, tagged us, competitor's tagged posts, hashtag search, similar accounts, Shopify Collabs,
    other);
  - "follows us" and "is a customer" ticks;
  - contact channel (email or DM), and a contact email only if their public profile shows one.

  A display name and a region (a US state or a country, never a street or a city) are optional. The region exists
  for the US-audience gate.
- **Four gates**, each **pass, fail or not known**:
  - a public business or creator account;
  - a US or mostly US audience;
  - no signs of fake growth;
  - a post in the last 30 days.

  A **fail** means the creator can only be dropped or left as "found".

  **Not known** still lets the team score them, but the decision can be at most "conditional" until it is known.
  The US-audience gate is usually not known until the creator shares an Insights screenshot, which is why "not
  known" exists.
- **Numbers** (typed in phase A, read from Meta in phase B):
  - followers;
  - median likes, median comments and median Reel views over the last 12 posts;
  - share of recent posts that are sponsored;
  - known brand partners;
  - audience US share, typed from the creator's screenshot when they send one.

  Flowmerce works out **engagement** as (median likes + median comments) ÷ followers, with the formula shown beside
  it, and **views ÷ followers**. With 0 followers there is no rate, never a division error.
- **Score out of 100.** For each criterion a person picks a rating from 0 to 5. The points are rating ÷ 5 × the
  criterion's weight.

  The weights are the playbook's proposal, re-weightable in Lists. Lists refuses a set of weights that does not add
  up to 100. Because a rating is stored, not points, a change of weights re-totals every score correctly, and nothing
  stored has to change.

  | Criterion | Starting weight |
  |---|---|
  | Look and niche fit (would our quilt or tablecloth look natural in their feed?) | 25 |
  | Audience fit (US share, adults who host and decorate) | 20 |
  | Engagement quality (rate, real comments) | 20 |
  | Reel performance (median views ÷ followers) | 15 |
  | Content quality (light, styling, usable photos) | 10 |
  | Disclosure habits | 5 |
  | Not over-sponsored | 5 |

  Nothing is scored by AI. The total is worked out, never typed.
- **Decision**: proceed, conditional or drop, with a short note and a **re-check date**. "Do not work with" is a flag
  with a reason, so nobody contacts them again.
- **Warnings, never blocking.** The playbook names these red flags without giving cut-offs, so the cut-offs are
  starting values in Lists (decision 4).
  - **Worked out by Flowmerce:**
    - engagement under 0.2% on an account of 50,000 followers or more;
    - median Reel views under 2% of followers (the playbook's example was about 1.5%);
    - numbers older than 30 days;
    - more than half of recent posts sponsored.
  - **Ticked by a person** (the playbook's other flags):
    - a sudden follower jump with no viral post;
    - generic comments or engagement groups;
    - an audience mostly in the wrong country.

### 2.3 A collaboration (one gift round)

One record per gift round with one creator for one brand. A creator who posts well can get a second round later,
shown as "2nd gift". **Each round has one owner**, the person handling that creator; stages carry dates, not owners.

Stages are each dated, and any stage can be skipped, as in part 1:

**Shortlisted → Warming up → Contacted (email or DM) → Follow-up 1 → Follow-up 2 → Agreed / Declined / No reply →
Print chosen → Gift sent → Content due → Posted / Not posted → Reshared → Rights asked → Rights given or refused →
Closed (repeat partner, one-off, or do not work with).**

**How the gift itself is recorded is decision 2.** The recommended way keeps MCF completely out:

- **Recommended (2A): one date, "Gift sent".** The team types it on the day they hand the gift over to be sent
  (outside Flowmerce). It is the team's own action, not MCF data. No arrival date, no tracking, no MCF number, no
  address.
  - "Did it arrive?" is due a starting value of 7 days after Gift sent.
  - Content due is a starting value of 28 days after Gift sent: the playbook's loose window after delivery, plus about a
    week for sending.
  - The team can change either date on the round.
  - Code sales count from Gift sent.
- **Other (2B): also an "Arrived" date** the team copies from the parcel's tracking.
  - This is closer to the playbook's "count from delivery", but it is typed in from MCF tracking.
  - Content due becomes Arrived + 21 days.
  - If Gift sent is filled and Arrived is still blank 10 days later, Today asks "Type the arrival date for
    @handle", so nothing stops quietly.
- **Other (2C): no gift dates at all.**
  - The team types content due by hand when the creator agrees.
  - Code sales count from Agreed.
  - "Gifts sent" counts rounds that reached Print chosen.
  - No "did it arrive?" reminder.

The other dates, all starting values in Lists:

- warming up lasts 7 days before contact is due;
- follow-up 1 is due 4 days after contact, and follow-up 2 is due 7 days after follow-up 1;
- after follow-up 2 the round shows "No reply?" for the team to close;
- after content due, at most two gentle reminders, 7 days apart.

A date that lands on a day off moves **later**, to the next working day, using part 1's days-off list. A reminder
moved later is never missed. This is a different rule from part 1's work steps, which move earlier so the work is
done before the post. A date on a working day stays where it is.

- **Posted**:
  - the Instagram link, the format and the date;
  - two ticks: disclosure is in the post itself, and the Paid partnership label is on;
  - or "Not posted", with a reason.

  The research expects about half of gifts to become posts; the page shows the real share.
- **Reshared**: one click plans a reshare in the part 1 calendar ("Reshare @handle's Reel", purpose Community), linked
  back to the round (decision 6).
- **Rights for ads**: asked, given or refused; an until-date; and a "partnership-ad code received" tick. The code
  itself is not stored (decision 8).
- **Tracking code**: the team makes the creator's discount code in Shopify themselves (Flowmerce never writes to
  Shopify) and types it on the round. Flowmerce shows the code's orders and net sales for a window that starts on the
  round's start date (decision 2) and lasts a starting value of 60 days.
  - **When a later round with the same code starts inside that window**, the earlier window ends the day before. A
    day's orders therefore belong to one round only, and a creator's total never counts an order twice.
  - Codes match whatever their capitals, and only within the round's own store.
- **Gift cost** (decision 5): an optional amount typed by the team, stored in cents.

**Changed on 24 Dec 2026 (owner: "so many dates").** The team no longer types these dates. The round shows six steps
(Shortlisted, Contacted, Agreed, Gift sent, Posted, Closed) and one button for what comes next; a press dates its stage
today, a real gift order dates Gift sent, Amazon's delivery dates the arrival, and the pasted link dates Posted. All 20
stages are still stored as above and can be corrected under "Fix a date". Rules: `round_steps.py`, `gift_arrivals.py`.

### 2.4 Messages the team sends themselves

Flowmerce never sends an email or a DM. The team copies a filled message and sends it from Instagram or the brand
mailbox.

Lists hold the team's own **templates**, with fill-ins such as `{name}`, `{post you liked}` and `{product}`:

- first message;
- follow-up;
- the "yes" agreement;
- the one-page brief;
- "did it arrive?".

The starting wording comes from the playbook. Fill-ins insert plain text only, never HTML.

The agreement and the brief carry a checklist, shown as a warning while a part is missing:

- what is sent;
- posting is optional or hoped for;
- disclosure in the post itself, plus the Paid partnership label;
- an honest opinion (never "positive");
- reshare with credit;
- ad use only through a partnership-ad code, for a stated period, at no fee.

Part 1's checks (confirmed claims; no delivery-date or "order by" wording) run on every template through one new
free-text function in `checks.py`.

### 2.5 Today and reminders

Today (part 1) gains a **Creators** group per person:

- contact due;
- follow-ups due;
- "did it arrive?";
- content due, and content late;
- re-checks due;
- under 2B, "type the arrival date".

Each row links to its record. Today reads this group separately from part 1's steps, so it never pushes steps off
the page. Nothing blocks, and skipped stages do not remind.

### 2.6 Results

The Collaborations page heads with four figures for the chosen brand and period, each named for what it counts:

- gifts sent;
- posts received (and the share of gifts that became posts);
- orders with creators' codes;
- cost per post (only where gift costs are typed).

Below the figures is one table per creator: rounds, posts, code orders, code net sales and rights given.

Code net sales are read in the shop's currency and turned into cents once. On "All" they are added only if both
shops report in the same currency; otherwise each brand's figure shows on its own line. "Media value" (EMV) is not
shown: the research advises against it.

### 2.7 Deleting a creator

A creator can ask to be forgotten. **Forget** (Full access only, with a confirmation that names the handle and says
it cannot be undone) does the following:

- **Deletes** the creator's record, their history lines, and the history lines of their gift rounds.
- **Keeps their gift rounds**, so past results do not change. Each round loses its link to the creator, its contact
  fields, its notes and its discount code (codes often hold a creator's name). Before the code is blanked, the
  round's code orders and net sales are written onto the round, so its results stay the same. The results table
  shows such rounds on one line, "Removed creator". They still count in "gifts sent", "posts received" and code
  orders.
- **Renames a reshare post** in the calendar to "Reshare (creator removed)". The title is blanked in that post's own
  history lines too, so the handle survives nowhere.
- **Leaves one history line** saying a creator was forgotten: the old id, who did it and when, with no handle or
  email.

"Do not work with" keeps only the handle, the flag and the reason, and blanks the rest (decision 11).

## 3. Phases

| Phase | What | Outside calls |
|---|---|---|
| **A** | Everything in section 2, with numbers typed by hand | None (our own database only) |
| **B** | A "Read numbers" button on a creator: public followers and the last 12 posts' likes, comments and views, from Meta's Business Discovery, through our own read-only helper | Meta, read-only, one call per press, at most once per creator per hour, no background job |

Phase B needs, before any code:

1. Each brand's Instagram business account id.
2. A check that a token carries the Instagram permissions Business Discovery needs. That check is one read-only call
   per brand, made only with the owner's yes.

If the tokens lack them, phase B waits until the owner adds them in Meta. Phase A does not depend on B. Phase B
gets its own short plan after the check.

## 4. Decisions for the owner

| # | Question | Recommended | Other option |
|---|---|---|---|
| 1 | Build phase A first, phase B only after the token check | Yes | Both together |
| 2 | How the gift is recorded (section 2.3) | **2A**: one "Gift sent" date the team types; no arrival date, nothing from MCF | **2B**: also an "Arrived" date copied from tracking; **2C**: no gift dates, content due typed by hand |
| 3 | Score: the playbook's 7 criteria, rated 0-5, weights re-weightable in Lists (must add up to 100) | Yes | Fixed weights in code |
| 4 | **Starting values**, all editable in Lists, none from research except where marked: warm-up 7 days; follow-ups +4, then +7; "did it arrive?" Gift sent + 7; content due Gift sent + 28 (2A) or Arrived + 21 (2B); two reminders 7 days apart; re-check every 90 days; code window 60 days; red flags: engagement under 0.2% (from the playbook) at 50,000+ followers, Reel views under 2% of followers, numbers older than 30 days, over half sponsored | Yes | Your own numbers |
| 5 | Gift cost: one optional amount the team types | **Product cost only**, while MCF is out | Product plus the sending fee (the MCF fee, typed by hand); no money at all |
| 6 | "Plan a reshare" adds a post to the part 1 calendar linked to the round | Yes | Reshare is only a tick |
| 7 | Access: the existing Instagram section (Hidden/View/Full) covers creators too | Yes (no new access SQL) | A separate "Instagram · Creator work" section, for example to hide contact emails from some people |
| 8 | Partnership-ad code: store only "received" and the until-date, not the code | Yes | Store the code |
| 9 | Results count discount-code orders only (from data we already store); tagged links (UTM) wait | Yes | Count UTM orders too (more work, overlaps with codes) |
| 10 | Contact details: a public contact email and the channel only; optional region, never a street or city; no postal address or phone ever stored (gifts go out through MCF, outside) | Yes | Also a phone number |
| 11 | "Forget" deletes a creator and their history for good; "Do not work with" keeps only handle, flag and reason | Yes | Archive only (nothing ever deleted) |

## 5. Files (phase A)

**New**

- `new-database-sql/instagram_creator_work.sql` and `instagram_creator_work_rollback.sql`.
- `modules/instagram/vetting.py`: pure rules for a creator. Covers the gates, ratings to score, engagement and view
  rates, and red flags. No database, no clock.
- `modules/instagram/collabs.py`: pure rules for a round. Covers stage dates and reminders, code-sales windows
  without overlap, and results. Today is passed in. A reminder date is moved off a day off by calling part 1's
  `workflow.next_working_day` with the day before. That helper always returns a later day, so calling it with the day
  before leaves a working day where it is.
- `modules/instagram/creator_data.py`: reads and writes the two new tables (paged at 50), and reads code sales from
  `sq_discount_sales_daily`.
- `modules/instagram/creator_service.py`: page answers, saves and Forget for Creators and Collaborations, with
  versions, history and the error strategy in its header.
- `frontend/src/components/instagramCreators.jsx` and `instagramCollabs.jsx`, each with its drawer.
- `frontend/src/lib/instagramCreators.js`: helpers for message fill-ins (plain text), filters and labels.
- Tests: `tests/unit/instagram/test_vetting.py`, `test_collabs.py`, `test_creator_service.py`, and
  `frontend/tests/instagram-creators.test.mjs`.

**Changed**

- `modules/instagram/checks.py`: one free-text warnings function for templates.
- `modules/instagram/api.py`: routes under `/api/instagram/creator-work/...`.
- `modules/instagram/service.py`: Today's Creators group, with one more read.
- `modules/instagram/config.py`: the `INSTAGRAM_CREATOR_WORK` switch, which needs `INSTAGRAM_CALENDAR` on.
- `modules/seo/api.py`: the switch list the sidebar reads.
- `frontend/src/lib/routes.mjs`: two sidebar items.
- `frontend/src/views/Instagram.jsx`, `instagramToday.jsx` and `instagramLists.jsx`.
- `frontend/src/demo/modules/instagram.js`: made-up creators and rounds.
- `frontend/tests/routes.test.mjs`, `frontend/tests/access-on-screen.test.mjs` and
  `tests/integration/seo/test_http.py` (the switch list).
- `.env.example` and the docs: CHANGELOG, FILE_REGISTRY, folder-structure, setup, roadmap, system overview.
- Part 1's plan (the later-parts line) and this plan's status.

**Not touched**:

- Shopify, MCF, the Ads module, Creative · My creatives.
- Part 1's code paths, except that a reshare post is made through part 1's existing create-post rule.
- Part 1's tables: only three allowed-value lists widen (section 6).

If another file must change, the work stops and asks first.

## 6. SQL (draft, final wording when built)

**New tables**

`flowmerce.ig_creator`:

- id, workspace_id, handle (lower-case, unique per workspace), display_name, region, brands (ridhi, cpc or both),
  niche_tags[], found_via, contact_channel, contact_email;
- follows_us, is_customer;
- gates (jsonb: four of pass, fail or unknown), ratings (jsonb: criterion → 0-5), red_flag_ticks (jsonb);
- decision, decision_note, recheck_on, do_not_work, do_not_work_reason;
- followers, median_likes, median_comments, median_reel_views, sponsored_share, past_partners, audience_us_share,
  numbers_read_at, numbers_source (typed or meta);
- owner_id, version, archived, created_at, created_by, updated_at, updated_by.

`flowmerce.ig_collab`:

- id, creator_id (set to empty when the creator is forgotten), store_id, round, stage, owner_id;
- stage dates (jsonb: due, done, skipped per stage), channel, product_ids[];
- gift_sent_on, arrived_on (only used under 2B), content_due_on;
- posted_url, posted_on, posted_format, disclosure_ok, partnership_label_ok, not_posted_reason, reshare_post_id
  (references ig_post, set null when that post is removed);
- rights (none, asked, given or refused), rights_until, ad_code_received;
- discount_code, gift_cost_cents, notes;
- kept_code_orders and kept_code_net_cents (filled only when the creator is forgotten);
- version, archived, and who and when as above.

Both tables have RLS on with no policies, like part 1, so only the server reaches them.

**Part 1 tables widened (nothing renamed or dropped)**: each check constraint is dropped and re-added with more
allowed values.

| Table and column | Today | Adds |
|---|---|---|
| `ig_history.entity` | post, step, idea, list, setting | creator, collab |
| `ig_list_item.kind` | purpose, pillar, format | niche, found_via, channel |
| `ig_setting.key` | lead_times, days_off, lists | creator_scoring, creator_timings, creator_templates |

**Rollback**, in this order:

1. Delete part 2's rows from `ig_history`, `ig_list_item` and `ig_setting` (only the kinds and keys above).
2. Put the three constraints back exactly as part 1 made them.
3. Drop the two new tables.

Step 1 makes step 2 work. Before running it: back up, and do a dry run that counts the rows step 1 would delete.

## 7. Safety and rules

- **Barter only**: no money paid to creators. The only money is the gift's own cost, typed by the team.
- **No sending, no scraping**: Flowmerce never messages a creator, never logs into Instagram, and never reads
  Instagram pages. Phase B uses Meta's official API only, read-only, on a button press.
- **Shopify stays read-only**: codes are made by the team in Shopify; Flowmerce only reads their sales from our own
  database.
- **Privacy**: creators are real people.
  - Only the fields in decision 10 are kept.
  - Forget deletes for good (decision 11).
  - Logs name a creator by id, never by handle or email.
  - Demo and test data are made up.
- **Brand rules as warnings**: confirmed claims; no delivery-date or "order by" wording; honest opinion and disclosure
  in briefs.
- **Light pages**: each page makes one request when it opens. Lists are paged at 50 on the server. Today makes one
  more read, for the creator reminders.
- **Safe to repeat**: records get their id on the page, and saves carry a version, as in part 1.
- **Error strategy**:
  - **Loud to the person**: saves, Forget, and (phase B) a Meta read. The message names the creator and says what to
    do.
  - **Quiet, logged**:
    - If the new tables are missing (SQL not run), the two pages show a Notice to run `instagram_creator_work.sql`,
      and Today leaves the Creators group out.
    - Missing settings rows use the starting values.
    - Code sales that cannot be read show "not available" while the rest of the page shows.
- **Way back**: switch off `INSTAGRAM_CREATOR_WORK`, run the rollback SQL (section 6), revert the commit.

## 8. Tests with teeth

Each of these is a test, and a broken copy of its rule must make it fail.

- **Score**:
  - ratings give the right total;
  - a "fail" gate blocks proceed, while "not known" allows conditional only;
  - new weights re-total old ratings;
  - weights that do not add up to 100 are refused.
- **Rates**: engagement from the typed medians; 0 followers gives no rate. A one-viral-post test belongs to phase B,
  where Flowmerce sees each post.
- **Red flags**: each flag at its edge (0.2% exactly, 50,000 followers exactly, 2% exactly, 30 days exactly) and just
  below it.
- **Round dates**:
  - follow-up, arrival and content-due dates come from the timings;
  - a date on a Sunday moves to Monday, and a date on a working day stays put;
  - a skipped stage stops its reminders;
  - reminders stop after two;
  - a Gift sent on the last day of the month counts correctly;
  - under 2B, a missing arrival date asks after 10 days.
- **Code results**:
  - only the round's window counts;
  - two rounds with the same code never count an order twice;
  - codes match whatever their capitals;
  - each store counts only its own codes;
  - no money is added across two currencies.
- **Today**: shows only the person's own creator reminders, and never pushes part 1's steps off.
- **Messages**: fill-ins never insert HTML; a missing disclosure part warns; a template with "order by" warns.
- **Handles and saves**: "@Name" and "name" are one creator; a save from an older copy is refused.
- **Forget**:
  - removes the record and its history;
  - the rounds stay, without the creator link, contact fields, notes, code or round history;
  - they still count in the results as "Removed creator", with the same code orders as before;
  - the reshare post and its history lines no longer hold the handle;
  - exactly one history line records the forget, with no handle or email.
- **Rollback**: the dry run counts the rows; after the rollback, part 1's constraints are back.
- **Screens**: no edit control and no Forget without Full access; a browser check at 1440 and 390 px.

## 9. Build order (phase A)

1. SQL draft, plus `vetting.py` and `collabs.py` with their tests.
2. Data and service, the Today group, and Forget.
3. The Creators and Collaborations screens, Lists additions, and the demo.
4. Review, docs, and a commit to `next` behind the switch, off.

Phase B is planned only after the token check (decision 1).
