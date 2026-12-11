# Ads > Today: one list of what to change, ranked by money

Owner, 11 Dec 2026. Status: **steps 1 and 2 built locally, uncommitted.** Since step 2 Today has no switch: it is
always on, and the pages it replaced are deleted.

## Why

The owner found the Ads module gave "no actionable thing to perform": many number pages, and suggestions spread over
Actions, Tests, Diagnosis and Search terms. The media buyer needs one list a day: what to change, where, and how much
money it is about.

## The owner's decisions (11 Dec 2026)

- A winner is an ad with Meta ROAS 2.2 or more (the Rules tab's `win_roas`).
- The break-even is a store-wide figure above 3: Shopify sales (bulk orders left out) ÷ all ad spend (Meta and Google)
  over the last 7 full days. It is the Rules tab's new "Break-even MER" (`break_even_mer`, default 3.0).
- A customer of one brand counts as new for the other brand.
- Flowmerce stays read-only towards Meta and Google: Done only records that the buyer made the change in Ads Manager
  or Google Ads.
- Delete the number pages, Actions, Search terms and Tests; take the funnel to Home and remove its own page.

## Step 1 (built): Today

### What the page shows (`/ads?tab=today`, one brand at a time)

1. **The answer first:** the store's sales per $1 of all ads for the last 7 full days, above, at or below the
   break-even (exactly at it is not "above": the brand makes money only above it), with what Meta and Google each
   claim shown apart. The claims are never added together, as on Overview: both can claim the same order.
2. **Do today:** one ranked list of cards. Each card says what to do, where (campaign › ad set), now → proposed, the
   evidence, the confidence and the money per day. The most money per day comes first, then the higher confidence.
   At most 6 cards of one kind; 15 cards a page. The kinds and their sources:

   | Kind | Source (existing rules, read once) |
   |---|---|
   | Stop, Budget, Scale a winner, New version | The suggestion rules (`service._action_cards`) |
   | Old sale text, Fair test | Two checks in the same rules (`service._action_cards`) |
   | Stop (scaling campaigns) | The media buyer's losing ads (`buyer_plan.losing_ads`) |
   | Not spending | New: an ad set whose live ads all spent $0 in their last 3 full days |
   | Stalled tests | New (owner, 11 Dec 2026): one card per ad set with live test ads still under the $110 test spend after 14+ full days. Retargeting and bottom-of-funnel ad sets are left out (a campaign or ad set name with "retarget", "remarket", "BOF" or "BOFU"): they spend little by nature and wait as before. An ABO ad with at least 1 purchase at ROAS 2.2+ is re-tested in a new ad set ($110 over 3 days); every other one, and every CBO ad, is turned off. The money is what they spend a day now. Any other card about a stalled ad (Fair test, Old sale text, Next test, Stop) is left out, so no ad shows twice; an old sale in a re-test's text is named on its line. Ads are named in full; an ad set of only stalled ads gets no Not spending card as well |
   | Test result | Copy and audience tests with an answer (`ad_tests`) |
   | Next test | Proven winners worth a copy or audience test (`ad_tests`) |
   | Diagnosis | Diagnosis findings marked "act", money at stake ÷ 7 days |
   | Google | Search terms of the last 30 full days: a negative keyword for a non-brand term with no purchase after the test spend, an own keyword for a term with enough purchases at the winner ROAS |

3. **Not today** (folded): ads still in their test, under 14 full days, and tests without an answer (with the day to
   look again), snoozed
   cards, cards marked in the last 7 days (with Undo) and the history of marks.

A stop or new-version card for an ad with fewer than 3 full days moves to the waiting list: it is too early to judge.

### Marks

- **Done** (in Ads Manager or Google Ads, or just Done for a site fix from Diagnosis): the card leaves the list for 7
  days. If the rule still calls for it after that, it comes back.
- **Dismiss:** needs a reason of 3 to 300 characters; the card leaves the list for 7 days.
- **Look again:** a day from tomorrow to 60 days ahead (3 days ahead is offered first); the card comes back that day.
- **Undo** puts a card back at once. Every mark is kept in the history with who, when, the reason and the day.

Marks share `flowmerce.ads_action_status` and `ads_action_history` with Diagnosis. The reason and the
look-again day need `new-database-sql/ads_today.sql`, run in Supabase by the owner on 11 Dec 2026; where it has not
been run, a mark says which file to run and saves nothing. Undo of the SQL: `ads_today_rollback.sql`.

### The menu

- Today leads the Ads menu; Overview, Campaigns and Creatives stay; Overview is still the page `/ads` opens.
- Diagnosis sits under Advanced, beside the ABO to CBO gap and Rules.
- Home has a folded "Ad funnel" box for Home's own days. It asks for the funnel only when opened; on All each
  brand's funnel shows on its own, because platform figures are never added across brands.

### Errors

- Loudly: a mark that cannot be saved (before `ads_today.sql` is run it names that file), a mark on a card that has
  left the list, a Dismiss without a reason, a Look again day outside the next 60 days; Meta not read yet (as on
  every Ads page); the ad rows not read within 60 s ("reload Today in a minute").
- Quietly, with a log line: Diagnosis, Google, the store line, the marks or the history that cannot be read, or not
  within the same 60 s. The page lists "Couldn't check ..." under Updates and every other card still shows. A
  brand with no Google Ads account shows no Google cards and no note; the log says why.
- Marks from Diagnosis clear an older Today reason and look-again day, so a Done there after a snooze on
  Today is not kept as a snooze. Before `ads_today.sql` is run they save as before (logged), and so does an Undo on
  Today; Done, Dismiss and Look again on Today need the file.

### Load

One request when the page opens (`/api/ads/today`, plus the shared `/api/ads/settings`). It reads the ad rows once for
all the rules and its six sources at the same time on Today's own pool of 6 workers, so Today never waits on the
read workers its own sources use (sharing them, three Today pages opened at once froze every Ads page: reviewer, 11
Dec 2026). It keeps the answer 5 minutes (a mark clears it). Measured on the
local app on 11 Dec 2026: 0.93 s for a first read of CPC (Actions alone took 0.89 s), 0.07 s once kept.

### Way back

Step 1 alone could be switched off; since step 2 Today has no switch (see step 2's way back). The SQL columns are
optional and can stay, or be dropped with `ads_today_rollback.sql`.

## Step 2 (built 11 Dec 2026, uncommitted): the old pages deleted

The owner said Today works ("Yes, Today works, delete the old pages") and approved the list ("Yes, delete them").

**Deleted,** with their routes, demo answers and tests: Actions, Search terms, the Funnel page, Tests, and the media
buyer's plan pages (Start here and steps 1 to 6: Fix old text, Re-tests, Launch, Copy tests, Audience tests, Stop
losing ads). The switches `ADS_TODAY`, `ADS_ACTION_CHECKS` and `ADS_BUYER_PLAN` went with them: Today, its two checks
and Home's funnel box are always on, and a setting left in an `.env` does nothing.

**Kept:** the rules Today ranks (`service._action_cards`, `buyer_plan.losing_ads`, `ad_tests`, `search_terms`);
`/api/ads/funnel` for Home's funnel box; what Creative's version briefs need (`service.launch_map`,
`/api/ads/plan/funnel`, the live offer and the rupee rate); every database table (`ads_work_item` is no longer
written; nothing was dropped).

**Changed:**
- Overview's "Today's plan" box lists Today's top 4 cards (its own read of `/api/ads/today`, still 3 requests when
  Overview opens), and its button opens Today.
- The live offer (the words the briefs and the old-text check use) is edited on Ads > Rules, under the rules:
  `PATCH /api/ads/rules/offer`, at most 200 characters, empty clears it, audit entry `ads.live_offer_saved`. Saving
  needs `ads_work_items.sql` (run 10 Dec 2026); if the offer cannot be read the Rules page still shows and says so.
- Where a product's winners move to is no longer picked by hand: the ABO to CBO gap and the briefs use the product's
  scaling (CBO) campaign that spent the most, as before the Tests page. A choice saved on Tests is no longer read.

**Way back:** every file was copied to `backups/ads-old-pages-2026-12-11/` (local only, not in Git) before it was
changed. Copy them back over the working files and restart the app; once this is committed, revert the commit
instead. No database change to undo.

## Known limits

- The target MER on the Rules tab is 2.5, below the 3.0 break-even; the two are separate settings.
- Diagnosis's money at stake is an estimate, yet it ranks beside real spend, so Diagnosis cards often lead the list.
- Some Diagnosis advice mentions stock and sold-out items, which does not fit "every print is made to order" (owner,
  9 Dec 2026). That text belongs to Diagnosis and is not changed here.
- The "stop at 3 times the target cost per purchase" rule from the first plan was dropped (plan 2).
