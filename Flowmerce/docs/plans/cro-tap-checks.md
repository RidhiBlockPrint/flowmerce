# CRO Site health: "Why taps are slow on phones" (built, switched off)

**Status (16 Dec 2026):** built behind `CRO_TAP_CHECKS` (off), committed to the local branch `next`, not released.
The owner asked for it on 16 Dec 2026: "can we have these changes into flowmerce so that the team can see those there
and fix them ... dont build before approval", and approved this plan and all five recommended decisions the same day
("Yes, as recommended"). `CRO_LAB_TEST_READ=true` was added to the Droplet's settings on 16 Dec (backup
`.env.before-lab-tests-2026-12-16`); it takes effect at the next restart. `new-database-sql/cro_site_check.sql` was
run by the owner on 16 Dec 2026 (its report showed the table with 7 columns). Section 5 says where the build differs from what was approved.

**Hard rule:** Flowmerce and Claude only **read** the Shopify stores. Nothing here changes a store, a theme, an app,
a pixel or a tag. Flowmerce shows the problem, where it is fixed and who fixes it; the team makes the change in
Shopify, Meta Events Manager or Google Tag Manager themselves.

## 1. Why

CRO > Competitors shows Google's real-visitor figures. On phones, tap response (INP, 75th percentile, 28 days to
12 Dec 2026) is Ridhi **225 ms** and Cotton Print Club **248 ms**: "needs improvement" (good is 200 ms or less). It is
the only one of the three Core Web Vitals we fail, and all four competitors with a phone figure are under 200 ms
(the fifth, Les Indiennes, has no phone tap figure from Google).

The Action plan's existing speed cards (`recommendations.speed_items`) appear only when a page type is rated **poor**
(INP over 500 ms, with 500+ phone page loads), so today nothing tells the team about this or its causes.

## 2. What was found (16 Dec 2026, read-only)

Google's lab test (PageSpeed Insights, phone, one run, local `GOOGLE_SPEED_API_KEY`) on one product-list page per
store, plus a browser check of both stores.

| | Ridhi (`/collections/quilts`) | Cotton Print Club (`/collections/all`) |
|---|---|---|
| Google score | 59 | 83 |
| Blocking time while loading (TBT) | 266 ms | 205 ms |
| **Freshworks chat (Freshdesk/Freshchat)** | **~550 ms** phone processor time, ~780 KB | **~480 ms** (its main file 1,027 ms of script time), ~780 KB |
| Microsoft Clarity | 329 ms | 286 ms |
| Google Tag Manager / Google tags | 157 ms | 110 ms |
| Meta (Facebook) pixel | 148 ms while loading; about 60 ms on **every tap** (browser check) | about 70% of the script a tap triggers (browser check) |
| Judge.me reviews | 113 ms of script time (Google files it under "Shopify") | — |
| Klaviyo / Omnisend | Klaviyo 126 ms | Omnisend 38 ms |
| Page elements | 3,587 | **6,552** |
| Doubles found | 2 Meta pixels (theme-pasted `…931` + Shopify's Meta connection `…555`, browser check); 2 GTM containers (`GTM-TCRQTPGW`, `GTM-WRRMD563`); Judge.me's two widget files loaded twice; 2 affiliate apps (Secomapp, GoAffPro) | GoAffPro loaded twice; 2 session recorders (Clarity, Propel Replays) |
| Chat tools | Shopify chat **and** Freshworks chat | Freshworks chat; a Shopify chat button was seen in the browser check only (not in Google's test) |

Meta's public settings file for each of our pixels has **automatic events** on (`InferredEvents`, widest button
setting): on every tap the pixel searches the page for button text.

Limits: one page, one run; the browser check ran on a fast computer with the browser pane hidden, so drawing times
were not usable (script run times were). In the browser check each Google tag id also appeared twice on Ridhi; Google's
test shows it once, so that is **not confirmed** and not in the checklist. Google's tool summary files app scripts
served from Shopify's own address (Judge.me, Kaching, Propel Replays, Shopify chat) under one "Shopify" line; the build
names them from the file address instead (section 5).

## 3. What the team will see (CRO > Site health, one new section)

Site health shows one brand at a time, as today; on All it keeps its "choose one brand" message. Above the lab-test
table, a section **"Why taps are slow on phones"**:

1. **Answer first.** "On phones, Ridhi reacts to a tap in 225 ms; good is 200 ms or less. All 4 competitors with a
   figure are faster." (Worded from the stored figures, so a competitor without a figure is never counted.) (Google's 28-day figure, already stored daily by the visitor read and weekly by the Competitors read.)
2. **What runs on our pages.** One table, heaviest first: each tool (Freshworks chat, Clarity, Google tags, Meta pixel,
   Klaviyo, Judge.me, Kaching, ...), its phone processor time and download size from Google's latest lab test of the
   homepage and the busiest product-list page, and a tag **Needed by us** for tools the business relies on.
3. **Checklist.** Each check is red, amber or green, or grey "not checked" when its data is missing or older than
   3 days. One plain line of evidence, the fix, **where** it is fixed and **who** usually does it. One check is one row
   in a table in the code, so a new check is one new entry:

   | Check | Red when | Fix (done by the team, outside Flowmerce) | Where | Who |
   |---|---|---|---|---|
   | Heavy tool we can drop | A tool **not** needed by us takes 250 ms+ of phone processor time (amber 100 ms+) | Remove it, or use one tool for the job | Shopify > Apps | Developer |
   | Heavy tool we need | A **needed** tool takes 250 ms+ (amber 100 ms+) | Keep it; load it later (after the first tap or scroll) or only on the pages that need it | App settings / theme developer | Developer |
   | Two chat tools | Shopify chat and another chat widget both load | Keep one chat | Shopify > Apps / Inbox settings | Other (customer service) |
   | Meta automatic events | A pixel's public settings have automatic events on | Ads team confirms no custom conversion uses automatic button events, then switches "Automatic events" off | Meta Events Manager > pixel > Settings | Other (Ads team) |
   | Two Meta pixels | More than one pixel id on the page | Ads team confirms which pixel the ad sets use; remove the other | Theme code or Shopify > Facebook & Instagram | Other (Ads team) |
   | Two Google Tag Manager containers | More than one GTM container, or the same tag id loaded twice | Keep one, after checking which one Google Ads conversions use | Google Tag Manager / theme code | Other (Ads team) |
   | Script loaded twice | The same script file loads twice | Remove the second copy (often an app embed plus a pasted snippet) | Shopify > Online Store > Customize > App embeds | Developer |
   | Two session recorders | More than one of Clarity, Propel Replays, Hotjar, Lucky Orange | Keep Clarity (Flowmerce CRO reads it), remove the other | Shopify > Apps | Developer |
   | Two affiliate apps | More than one of GoAffPro, Secomapp affiliate, UpPromote, Refersion | Keep one | Shopify > Apps | Other |
   | Too many page elements | 3,000+ elements on a tested page (amber 1,500+; Google warns from 1,500) | Show fewer products per page, simpler menus | Theme developer | Developer |

   **Needed by us** (never told "remove"): Microsoft Clarity, Google tags / GTM (one container), the Meta pixel (one),
   Klaviyo / Omnisend, Judge.me, Kaching. The list lives next to the checks in the code; the owner can change it.
   **One card per tool:** when a tool trips two checks (Freshworks: two chat tools **and** heavy), the team sees one
   item with both reasons, so one fix is one task.
4. **Assign.** Each red item is also an **Action plan card** (kind "Site speed", stable key such as
   `tap_check:freshworks`), so the existing Assign button, Team tasks list and Done → Change log line work as today.
   Roles use the existing list (Developer, Graphic designer, Listing, Pricing, Other); Ads-team items are "Other" with
   "Ads team" in the card. Assigning to a person needs names on the Team tasks list (none yet).
5. **Did it work? (tap speed, not sales).** Marking these cards Done must **not** start the usual "Did our fixes work?"
   check, which measures conversion: `service.track_fields` would otherwise turn any unknown metric into conversion rate.
   The skip sits where Done is handled (`service._start_check` / `_track_done`): a tap-check card records "no
   before/after check: judged on the tap trend" as a success, so the Team tasks card never shows "its check has not
   started: press Done again" (`croTasks.jsx`), and the Action plan toast says the same. Instead, the new section shows the phone tap-response trend (Google's daily 28-day figure, already stored) with a
   mark on each day a tap-check card was marked Done, and says "Google's figure covers 28 days: judge the change about
   4 weeks after the mark". The checklist itself re-runs, so a fixed item turns green on its own; the card closes only
   when the team marks it Done.

At 390 px the tool table scrolls inside its card and the checklist becomes one column.

## 4. Where the data comes from (all read-only, all free)

| Source | What | When | New request? |
|---|---|---|---|
| Google PageSpeed Insights | Script time per file (`bootup-time`), every file requested with its size (`network-requests`), page elements (`dom-size-insight`) | Already fetched daily by `speed_tests.read_lab` (about 1.1 MB per answer). Today only the score, timings and 3 fixes are kept; this also keeps a short tool summary (a few KB per page) | No |
| Our own homepage HTML | Pixel ids, GTM / Google tag ids, app embeds, script tags (catches tools that load only after the cookie choice) | Already read once a week by `homepage_read.read_home` for Homepage ideas (runs only while `CRO_HOMEPAGE_READ` is on; on on the Droplet since 14 Dec 2026); the same HTML is also checked for tools, before it is dropped | No |
| Meta's public pixel settings (`connect.facebook.net/signals/config/<pixel id>`) | Whether automatic events is on | Once a week per pixel id found (2-3 small requests), through `homepage_read`'s existing public reader (time limit, tries, public-address check) | Yes, 2-3 a week |

Tool names come from the file address: a table of known hosts (Freshworks, Clarity, Google, Meta, Klaviyo, Omnisend,
Bing, ...) and, for Shopify app files, the app name in `/extensions/<id>/<app>-<version>/` (Judge.me, Kaching, Propel
Replays, ...). An unknown file is "Other (<host>)", never hidden under "Shopify".

With `CRO_HOMEPAGE_READ` off, the homepage-based checks (pixels, GTM containers, app embeds, scripts loaded twice,
Meta automatic events) stay grey "not checked", and the Updates drawer says: "Tap checks: the weekly homepage read is
off (CRO_HOMEPAGE_READ), so pixel, tag and app checks are not checked." The lab-based checks still work.

To check while building: Meta's `robots.txt` answers with an error page rather than rules; how `homepage_read`'s robots
check treats that decides whether the pixel file can be read through it. If it cannot, the check shows grey "not
checked" (never green) and the plan comes back to the owner before any new reader is written.

## 5. How it is built (after approval)

- **Order: SQL first, then code.** The SQL is run before any of this code reaches the Droplet. On undo, the code is
  reverted first, then the undo SQL.
- **Switch** `CRO_TAP_CHECKS` (off). Off: the section and cards do not show, the lab summary is neither built, saved
  nor read, and nothing new is read from Meta.
- **Database** (new file `new-database-sql/cro_site_check.sql`, owner runs it; undo `cro_site_check_rollback.sql`):
  new table `flowmerce.cro_site_check`, **one row per store**, overwritten: `lab` (the day's phone lab summary: time
  and size per tool, page elements, scripts run twice, pixel and container ids) with `lab_day`, and `home` (what our
  homepage loads, with each pixel's automatic-events setting) with `home_day`. Row level security on, server only.
  *Changed while building (16 Dec):* no `tools` column on `cro_page_speed` and no 60-day history. Only the latest
  facts are ever shown, and the tap trend comes from Google's visitor report rows already kept, so one overwritten row
  per store is smaller and leaves `cro_page_speed` untouched. The lab part and the homepage part are saved separately
  (each save sends only its own columns), so the weekly homepage read never wipes the daily lab facts.
- **Built as (16 Dec, after the reviewer's second read):** the checks that say a thing is there once or twice (two
  chats, two pixels, two containers, a script run twice, two recorders, two affiliate apps) need a homepage read
  from the last 10 days: Google's lab test gives no cookie consent, so a pixel that loads only after consent can be
  missing from it, and "only one" is never said from the lab test alone. The same Tag Manager container (or Google
  tag) loaded twice is caught by "Script loaded twice", which tells Google's tag files apart by their id. Done days
  are the store's own days. The tap trend lists the Done days under the chart ("Marked done ... judge it from ...")
  instead of marks on the line, as the shared chart has no markers. With the switch off the lab test does nothing new
  (the summary is not even built), and an answer the summary cannot read is logged and skipped, never stopping the
  day's tests.
- **Reads, as built:** with the switch on, Site health's one request gains, in its own worker, the stored row (1
  read), the 8-week tap trend (1 read) and the card statuses (the Action plan's shared short-kept read, usually
  already there); with CRO > Competitors on, also the competitor list and the newest phone tap figures (2 small
  reads, `competitor_speed.phone_tap_figures`, not the whole Competitors screen). The Action plan gains 1 read.
  Measured on live data from this computer when the switch went on locally (16 Dec): run one after another, the
  three reads took Site health from 0.30 s to 0.89 s (about 0.29 s a read), so they now run at the same time
  through the page's own runner; Site health is then about 0.31 s with the switch on or off, for both brands. The
  Action plan's extra read is about 0.29 s and runs beside its other reads.
- **Light pages:** Site health stays one request (`GET /api/cro/site-health`); the section comes inside that answer,
  with the reads listed above, each one database read, never one per figure. The tap trend uses about 56 rows of
  Google's visitor report (`cro_page_speed`, source 'field'), as today's read covers only 10 days.
- **Error strategy** (in `tap_facts.py`'s and `tap_checks.py`'s headers): nothing fails loudly (no save, money or stock involved). A failed
  read keeps the last results, shows "checked on <date>" and notes it in the Updates drawer; the reason goes to the
  log. Results older than **3 days** (lab) or **10 days** (homepage, weekly) turn grey "not checked", never green.
- **Server cost:** no new thread, timer or cache; the lab summary is cut from an answer already in memory; 2-3 small
  Meta file reads a week.

### Files

| File | Change | Why |
|---|---|---|
| `src/flowmerce/modules/cro/tap_facts.py` | **new** | What a lab test and our homepage show: the tool list and "needed by us" marks, naming a tool from a file address, the lab summary, what the homepage loads, Meta's automatic-events setting, and saving both parts to `cro_site_check` |
| `src/flowmerce/modules/cro/tap_checks.py` | **new** | The check table (red/amber/passed/not checked, one item per tool), freshness, the tap trend and Done days, competitors with a faster figure, the Site health part and the Action plan items |
| `src/flowmerce/modules/cro/homepage_read.py` | modify | Keep the homepage's HTML on the read result (`text`); `read_file`, the same careful reader (robots.txt, public hosts only, size and time limits) for Meta's public pixel settings file |
| `src/flowmerce/modules/cro/homepage_ideas.py` | modify | The weekly round saves our own homepage's facts (switch on only) |
| `src/flowmerce/modules/cro/speed_tests.py` | modify | Cut a tool summary from each phone lab answer and save the day's summaries once (switch on only) |
| `src/flowmerce/modules/cro/config.py` | modify | `tap_checks_on()` |
| `src/flowmerce/modules/cro/service.py` | modify | Add the section to `site_health()` (with the 8-week tap trend and Done days); the Action plan read of `cro_site_check`; `_start_check` / `_track_done` record "judged on the tap trend" for tap-check cards instead of starting a conversion check |
| `src/flowmerce/modules/cro/recommendations.py` | modify | Red items become Action plan cards (`tap_check_items`) |
| `frontend/src/views/Cro.jsx` | modify | `SiteHealthTab` places the new section; the Action plan's Done toast says "judged on the tap trend" for tap-check cards |
| `frontend/src/components/croTasks.jsx`, `frontend/src/lib/croTasks.js` | modify | A Done tap-check task says "judged on the tap trend on Site health" instead of the before/after line, and is not offered "press Done again" for a check it never gets |
| `frontend/src/components/croSiteHealth.jsx` | modify | The section: answer, tool table, checklist, tap trend with Done marks |
| `frontend/src/lib/speed.js` | modify | The answer line, state words and the 28-day judging date (the check words come from the server) |
| `frontend/src/demo/modules/cro.js` | modify | Made-up demo data for the section |
| `new-database-sql/cro_site_check.sql`, `cro_site_check_rollback.sql` | **new** | The table above, and the undo |
| Tests: `tests/unit/cro/test_tap_checks.py` (new), `tests/unit/cro/test_speed_tests.py`, `tests/unit/cro/test_homepage_read.py`, `tests/unit/cro/test_homepage_ideas.py`, `tests/unit/cro/test_team_task_flow.py` (Done on a tap-check card), `frontend/tests/cro-speed.test.mjs`, `frontend/tests/cro-tasks.test.mjs` | new / modify | Each check at its edges (0, exactly at a limit, one over; empty page; one pixel id seen twice; no lab test yet; data 3 days old and 4 days old), a needed tool never told "remove", one item per tool, Done on a tap-check card succeeds without a conversion check (no "press Done again"), homepage read off → grey with its note, switch off reads and saves nothing new; made-up HTML and lab answers only |
| Docs: `docs/FILE_REGISTRY.md`, `CHANGELOG.md`, `docs/development/setup.md` and `.env.example` (switch), `docs/development/roadmap.md`, `docs/plans/cro-site-health.md` (link), this plan | modify | Documentation is part of the change |

No new route (`api.py` unchanged: the section rides in the existing Site health answer). No change to the Team tasks
roles or their database check.

Checks before calling it done: pytest, ruff, mypy, `node --test tests/`, `npm run build`, a browser check of Site
health and the Action plan at desktop and 390 px on demo data and on the local app, a reviewer pass, and the time of
`/api/cro/site-health` and the Action plan request before and after.

## 6. Before building: one thing to look at

Google's daily lab test (Site health's lab table) last saved results on **10 Dec 2026** (read 11 Dec), while the daily
visitor read still runs (last 16 Dec 04:17 UTC, on the Droplet). Most likely `CRO_LAB_TEST_READ` is not switched on on
the Droplet (the 10-11 Dec tests ran from this computer, which runs no jobs now). Not confirmed. The tool table needs
the lab test running, so step 1 is to check that setting on the Droplet and, with the owner's yes, switch it on and
restart. Its cost was measured on 10 Dec: 22 tests per store a day, one at a time in their own thread, about 3 MB of
memory at the peak.

## 7. Decisions for the owner

1. **Place:** CRO > Site health (recommended; it already holds page speed) or CRO > Competitors.
2. **Scope:** the checklist above, including the tracking doubles (two pixels, two GTM containers), because they slow
   taps and also blur the ad figures (recommended), or only the speed checks.
3. **Assigning:** red items as Action plan cards with Assign (recommended; reuses Team tasks and the Change log, with
   the tap trend instead of the conversion check), or a checklist with a "Done" tick only.
4. **"Needed by us" list:** Clarity, Google tags (one container), Meta pixel (one), Klaviyo / Omnisend, Judge.me,
   Kaching. Add or remove any?
5. **Step 1:** may I check `CRO_LAB_TEST_READ` on the Droplet (one SSH command that prints only that line), and may it
   be switched on there with a restart?

## 8. Not in this plan

- Any change to the stores, themes, apps, pixels or tags (the team does those).
- Reading competitors' pages for this (their speed comes only from Google's report, as today).
- A new "Ads" role for Team tasks (needs SQL and `tasks.py`; "Other" is used instead).
- Merging `CRUX_API_KEY` (Competitors) and `GOOGLE_SPEED_API_KEY` (Site health), which read the same Google report
  with two keys: worth one key later, as its own small change.

## 9. Undo

Switch `CRO_TAP_CHECKS` off (section and cards disappear, reads and saves stop). If the SQL was run: revert the code
first and restart, then run `cro_site_check_rollback.sql` (drops `cro_site_check`). Cards already assigned stay in
Team tasks as ordinary tasks. The Droplet's `CRO_LAB_TEST_READ=true` line is undone by restoring
`/opt/flowmerce/.env.before-lab-tests-2026-12-16` (or deleting the line) and restarting.

## 10. Found while building (16 Dec 2026)

Running the finished rules on the saved lab answers and homepages of 16 Dec (before release; figures move day to day):
- **Ridhi, red:** two affiliate apps (GoAffPro and UpPromote); Freshworks chat (about 516 ms, and a second chat beside
  Shopify chat); two Google Tag Manager containers; two Meta pixels with automatic events on; Clarity about 282 ms
  (keep, load later); about 3,600 page elements; the theme's own homepage script included six times.
- **Cotton Print Club, red:** Freshworks chat (about 1,054 ms); two Google Tag Manager containers (new finding: CPC has
  two as well); automatic events on its pixel; Clarity about 284 ms; about 6,550 page elements; Propel Replays as a
  second session recorder.

## 11. The card since 25 Dec 2026

The owner asked for a card anyone understands in 5 seconds. Section 3's answer line and checklist are now three big
figures and up to four steps grouped by what to do (`lib/speed.js` `tapFigures`, `tapSteps`): **Remove** (a slow app we
do not need, an extra copy of a script, a second recorder beside Clarity), **Keep only one** (affiliate apps, pixels,
Tag Manager, chats; a slow app that is one of the choices is named here, never also under Remove), **Keep, but load later** (the apps we need, slowest first, as bars) and **Change
a setting** (Meta automatic events, page size, and any check the screen does not know yet). Amber reasons say "Can wait".
"How to do it" holds one box per check (`tapHow`): do this, where, who, and what it was found on. The card's title is "Our phone pages react slowly" or
"... fast enough" instead of "Why taps are slow on phones". The checks and the Action plan cards did not change.
