# Switch day: moving the hosted Flowmerce to the new database

The step-by-step list for Phase 2 of [MIGRATION_PLAN.md](MIGRATION_PLAN.md). Rehearsed on 30 Nov 2026 (results at
the end). Nothing is pushed to GitHub before this day: everything goes up in one push, in step 3.

## Go / no-go: all of these must be true the day before

1. **The database team's data is in and refreshes daily:**
   - Meta and Google Ads, including the days of ads Meta's lists leave out (archived or deleted).
   - Carrier scans.
   - Amazon MCF parcels from 1 Jun.
   - The 11 CRO analytics tables (`sq_*`).
2. **Gap 6 is built and checked:** Creative Strategist's tags, collections, patterns, rules and "Tag all" work on the
   new database.
3. **Gap 4 (security) is decided.** Either the ERP, HR and Sellora owners confirmed and `security_lockdown.sql` was
   run (check the API logs again first), or you chose to switch with it still open.
4. **A last rehearsal ran clean.** I repeat the checks below: every page on the new database answers, and every
   number that differs from the old database has a known reason.
5. **`D:\Flowmerce Main` holds everything,** committed locally, with GitHub's newer commits merged in and all tests
   passing.
6. **You have the new database's address and service key ready** (Supabase dashboard → Project Settings → API). They
   go only into Render's settings and the Main `.env`, never into chat or a committed file.
7. **You have the current Render values written down** (old address and key), for going back.
8. If the separate sign-in branch (`team-logins`) has been merged by then: decide which Supabase project its
   `FLOWMERCE_SUPABASE_URL` / `FLOWMERCE_SUPABASE_KEY` point at.

## The switch (about 30 minutes, outside the team's working hours)

| # | Who | Step | Done when |
|---|---|---|---|
| 1 | Claude | In `D:\Flowmerce Main`: check the branch is clean, merge GitHub's `main`, run all tests | 948+ Python and 131 frontend tests pass |
| 2 | Claude | Rehearse the team-data copy, from the test folder's `Flowmerce` folder: `.venv\Scripts\python.exe scripts\copy_team_data.py` (writes nothing, ~30 s) | Only "last checked" times of alarm rules differ |
| 3 | You (Claude can run it) | Push Main to GitHub. Render builds the new code **with the old settings** | Render shows the deploy as Live, and the hosted Shipping page looks as before |
| 4 | You | Tell the team to stop typing into Flowmerce for about 15 minutes (notes, ticks, alarms) | — |
| 5 | Claude | The real copy: the same command with `--write` | It reports the same counts as step 2 |
| 6 | You | Render → Environment: set `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY` to the new database, `SHIPPING_SCHEMA=flowmerce`, `SHIPPING_REFRESH_MINUTES=0`. Save; Render deploys again | Render shows the deploy as Live |
| 7 | Both | The checks below, on the hosted app | Every check passes |
| 8 | You | Tell the team they can use Flowmerce again | — |
| 9 | Claude | Point the local app at the new database too: the same four settings in `D:\Flowmerce Main\Flowmerce\.env`, then restart `run_seo.bat` | The local Shipping page matches the hosted one |

**Steps 3 and 6 must stay in this order.** A settings change makes Render deploy the code it already has. The old code
cannot read the new database, so the new code has to be live first. It runs on the old database without trouble:
checked on 30 Nov.

## Checks after step 6

- **Shipping:**
  - The banner says the data is fresh.
  - The board shows the late-November parcels the old database was missing.
  - The Amazon, FedEx and Ads data-source cards say the database team fills that data.
- **CRO:** the overview for both stores, alarms and alerts, Sync now (it answers that the shared sync fills orders).
- **Ads:** the overview for both brands and All, with data up to yesterday.
- **Creative:** Insights, Trend, Concepts, plus Patterns, Rules and Products (gap 6).
- **SEO & Blog:** unchanged. It keeps its own local file, backed up by Litestream.
- **Sign-in:** works as before.

## Going back (only in the first 1–2 days)

1. Render → Environment: the old `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY`, `SHIPPING_SCHEMA=ops`,
   `SHIPPING_REFRESH_MINUTES=15`. Save; Render deploys again. The same code works on both databases.
2. Do the same in the local `.env` and restart `run_seo.bat`.
3. Anything the team typed into the new database in the meantime is not copied back automatically. It has to be
   re-entered, which is why going back should be decided within a day or two.

## After the switch

- **On the day:** take a full backup (`pg_dump`) of the old database and keep it for at least 30 days. The free
  project may pause once nothing uses it.
- **After 30 days:** retire the old project.
- **Delete the old SQL folders** (`Flowmerce/db/central`, `supabase/`) from Main, so nobody runs them against the new
  database.
- **If gap 4 was left open:** run the security fix now.

## Rehearsal, 30 Nov 2026 (15:20–15:40 IST)

What ran (nothing was written to either database):
- **The team-data copy, in rehearsal mode:** 26 seconds. Every kind of entry is already the same in both databases,
  except the "last checked" time of 3 alarm rules (both apps check alarms every 15 minutes).
- **Main's committed code (`e4c06c6`)** with Main's settings plus the step 6 changes (port 8794), compared with the
  same code on the old database (port 8793). Every page was called on both.

| Area | Result on the new database |
|---|---|
| Shipping | Works. More open parcels than the old database, because the old one has missed new Shopify shipments since 19 Nov |
| CRO | Works. Sales, products, customers, discounts and order health match the old database number for number. The AOV baseline differs slightly (known) |
| Ads | Works. Meta spend matches. Google purchases are lower and the budget light shows "unknown", because the new database's Ads data stops on 27 Nov (gap 5, database team) |
| Creative | Insights, Trend and Concepts work, but see 330 of Ridhi's 356 ads (archived or deleted ads are missing, gap 1, database team). **Patterns, Rules and Products fail (gap 6)** |
| Old database | One diagnostics page timed out after 62 seconds: the free project is getting slow |

Rehearsal tools (in the test folder's `.claude/launch.json`): `switch-rehearsal-8794` (Main's code, new database,
nothing runs by itself) and `main-quiet-8793` (Main's code, old database).
