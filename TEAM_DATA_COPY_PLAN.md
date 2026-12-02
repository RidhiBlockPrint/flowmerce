# Plan: copy the team's own entries from the old database to the new one

Written 2026-11-27. Nothing has been copied yet. This is the last data step before the live app can switch.

## What gets copied, and what does not

**Copied** — things people typed in, which cannot be downloaded again from Shopify, Meta or Google:

| Part | Old place (schema.table) | New place (flowmerce.) | Notes |
|---|---|---|---|
| CRO | `cro.store_settings` | `setting` rows `cro_alarms_enabled`, `cro_free_shipping_threshold` | one row per store and setting |
| CRO | `cro.alarm_rules` | `cro_alarm_rule` | kind + keyword become `code` (e.g. `no_product_orders:quilt`); times kept |
| CRO | `cro.alerts` | `cro_alert` | linked to the copied rule; open / resolved and their times kept |
| CRO | `cro.change_log` | `cro_change_log` | the day becomes noon store time; "who made it" kept |
| CRO | `cro.experiments` | `cro_experiment` | "Average order value" ones need `new-database-sql/cro_experiment_aov.sql` run first |
| CRO | `cro.recommendation_status` | `cro_recommendation` | open / ignored become new / dismissed |
| Ads | `ads.rules` | `setting` row `ads_rules` per store | the team's changed thresholds, as they are |
| Ads | `ads.fx_rates` | `fx_rate` (USD → INR) | every rupee rate the team set, with its start day |
| Ads | `ads.action_status` + `ads.action_history` | `ads_action_status` + `ads_action_history` | done / skipped marks and their history, times kept |
| Creative | `creative.concept` | `creative_concept` | saved ideas, times kept |
| Shipping | `ops.tracking_numbers` team marks (mark, note, by, when) | `team_mark` | matched by store + tracking number |
| Shipping | `ops.shipping_exceptions` raised by a person, still open | `ship_exception` | matched by store + tracking number |
| Shipping | `ops.amazon_mcf_sheet`: parcels today's MCF sheet no longer lists (added 30 Nov) | `mcf_sheet_row` | **add only**: never changes or removes a row the daily sheet copy wrote. Rows without a tracking number, or whose number the new copy already has, are left out |

**Not copied** — the new database already has them, or gets them on its own:

- Shopify orders and line items, fulfilments, tracking scans (the shared Shopify sync fills them).
- CRO's order copy and its sync state (`cro.orders`, `cro.order_lines`, `cro.sync_state`): no longer used.
- Ads accounts, campaigns, ads and daily figures: copied fresh from Meta and Google (90 days, done 27 Nov).
  Older history than 90 days is not in the new database; if you want it, the Ads copy can read further back.
- The Amazon MCF sheet's current rows (the daily copy brings them) and FedEx answers (asked again). **Corrected 30
  Nov:** today's sheet starts on 29 Aug 2026, so older parcels exist only in the old database's copies. They are
  now copied (see the table above, and MIGRATION_PLAN.md, "Missing Amazon parcels").

## Rehearsal, 30 Nov 2026 (nothing written)

- Amazon MCF sheet history: **add 755** (647 delivered; CPC 432, RBP 323; shipped 21 Aug to 1 Dec). 6,441 rows
  are already in the new copy and are left as they are. 264 old rows without a tracking number are left out.
- CRO alarm rules: "change 3" is only the time the live app last checked each alarm (`last_checked_at`,
  `updated_at`, 30 Nov). The rules themselves are the same.
- Everything else: already the same (5 Creative test leftovers left out, as before).

## Copy, 30 Nov 2026 (done, with your OK)

`copy_team_data.py --write` added the 755 Amazon parcels and set the 3 alarm check times. Checked right after:
- A second rehearsal shows everything "already the same" (Amazon: 7,196 rows, add 0).
- `mcf_sheet_row` has 7,196 rows and no duplicate store + MCF id + parcel. The 6,441 rows from the daily copy are
  untouched.
- On the new Shipping board, critical parcels went from 166 to 149: exactly the 17 August Amazon parcels, now
  delivered. The Amazon card counts 7,074 parcels (6,757 delivered), up from 6,319 (6,110 delivered).

**Run it once more just before the switch-over**, as for the rest.
- SEO & Blog: it still runs on its own local file, not on either database.

**Cannot be kept** — the new design stores people as user ids, not names, so these names are lost:
who logged a change-log entry (the "Who made it" name is kept), who saved an experiment or a recommendation
mark, who changed a CRO setting or the Ads rules. Who set each rupee rate is kept as a note.
The app's own history log (on the computer running Flowmerce) still records all of them.

## How it will be done

1. **A copy program in the test folder** (`Flowmerce/scripts/copy_team_data.py`). It only *reads* the old database.
2. **A rehearsal first.** It reads both databases and prints, in plain words, what it would add, change or remove
   in each table, and anything it cannot match (for example a team mark whose tracking number the new database
   does not have). It writes nothing.
3. **You check the rehearsal**, then say go. The real copy writes only the tables above, in the new database.
   I then check the pages: CRO alarms, change log and experiments, Ads rules and rupee rate, Creative ideas,
   Shipping marks.
4. **At switch-over, run it once more.** The live app keeps collecting entries until it moves, so the copy is
   re-run just before the switch. It makes these tables in the new database the same as the old ones (adding
   new entries, updating changed ones, removing ones deleted since, and removing test entries made in the new
   database meanwhile), so it is safe to run as often as needed.

## Rehearsal, 27 Nov 2026 (nothing written)

Program: `Flowmerce/scripts/copy_team_data.py` (tests: `Flowmerce/tests/unit/test_copy_team_data.py`). Old database
read through the address and key in `D:\Flowmerce Main\Flowmerce\.env` (read only). No table skipped, nothing
unmatched. What the real copy would do in the new database:

- CRO alarm rules: add 3 (Ridhi: conversion rate drop 20%, no quilt orders for 12 hours; CPC: conversion rate drop 20%)
- CRO alerts: add 5 (all resolved; 19-25 Nov)
- CRO recommendation marks: add 1 (Ridhi, a landing page marked done)
- Ads rupee rate: change 1 (the 88 starting rate: only its note, "Set by default (Daily sheet, 24 Oct 2026)")
- Shipping team marks: add 1 (a parcel marked in transit, 19 Nov)
- Nothing to copy: CRO settings, change log, experiments; Ads rules and suggestion marks; open person-raised
  shipping problems (the old database has none)
- Creative ideas: 5 left out on purpose. All are "A new idea" by "owner", saved this morning by Creative's own test
  (it did not clear CPC's Meta settings, so with the live .env it saved real rows). They are test leftovers in the
  LIVE database, not team entries. The test is fixed in this folder; the live folder still has the old test.

## Copy, 27 Nov 2026 (done, with your OK)

`copy_team_data.py --write` added the 3 alarm rules, 5 alerts, 1 recommendation mark and 1 parcel mark, and set the
rupee rate's note. A rehearsal right after showed every entry "already the same". Checked in the test app: CRO
alarms and alert history for both stores, the Ads 88 rate, the recommendation marked done, and the parcel mark on
the Shipping board (order # RBP7010, in transit). **Run it once more just before the switch-over.**

## Decisions needed

1. **Reading the old database.** The program needs the old database's address and service key. Either
   - it reads them from `D:\Flowmerce Main\Flowmerce\.env` (read only: nothing there is changed, the key is never
     shown or copied), or
   - you put them in a new file in the test folder, `Flowmerce/.env.old-db` (`OLD_SUPABASE_URL=...`,
     `OLD_SUPABASE_SERVICE_ROLE_KEY=...`).
2. **Test entries in the new database** (such as anything typed in while testing) are replaced by the old
   database's entries when the copy runs. Recommended, so the new database matches the live app exactly.
