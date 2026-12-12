# CRO Action plan → team tasks: plan (built 10 Dec 2026, switch off)

**Status (10 Dec 2026):** approved by the owner ("Yes, as recommended") and built behind `CRO_TEAM_TASKS` (off), uncommitted. `new-database-sql/team_tasks.sql` run on the new database 10 Dec 2026; the team list is empty until names are added on the Team tasks page.

Written 10 Dec 2026 for the owner. Managers' request of 10 Dec: turn the CRO Action plan into work the team does.
Flowmerce never changes the Shopify stores: "Fix" means "Assign".

## 1. What is already there (read before planning)

| Wanted | Already in Flowmerce | Gap |
|---|---|---|
| Status per issue | Each Action plan card has a stable key and a saved status Open / In progress / Done / Ignore (`flowmerce.cro_recommendation.status`) | Wording only: To do / Doing / Done |
| Who and by when | Each card already saves a free-text **owner** ("Design team") and a **due date** (`cro_recommendation.owner`, `.due_date`, `OwnerRow` in `views/Cro.jsx:1906`) plus an "Overdue" filter | No role list, no person, no record of what the task was when it was given |
| Before/after check from the Done date | **Already built**: marking a card Done starts an experiment for its page and metric from that day (`service._track_done`, `track_fields`), shown in "Did our fixes work?". It never starts twice for one card | Nothing |
| Written to the Change log on Done | Not done: the Change log is only filled by hand | New |
| Team calendar / board | None. The top-bar **Tasks** drawer lists SEO and tagging work per role, not CRO | New |
| Cleaner card | Folded card shows rank, title, kind, effort, status, owner, due, money | Needs the one line of evidence and the assign button in the folded line |

Other task-like stores today: Ads `flowmerce.ads_work_item` (+ history; status To do / In progress / Done / Skipped, owner,
due date, note), Ads Diagnosis/Actions statuses, Creative briefs. Each is tied to its own page's items.

**So this change mostly extends what exists**: the card's owner/due/status become a proper task with a role, a person and
a frozen copy of the evidence; Done adds a Change log line; a new board page shows all tasks.

## 2. How it works for the team

1. **Assign** (on every Action plan card, folded line): a small dialog with Role (Developer, Graphic designer, Listing,
   Pricing, Other), Person (from the team list), Due date. Saving makes a task that keeps a copy of the card as it was:
   page, problem, one line of evidence, the suggested fix (the card's steps) and money at stake. Assigning the same card
   again changes that task; it never makes a second one.
2. **Team tasks** (new CRO sidebar item, under Action plan): a week calendar with one row per person (Mon-Sun columns,
   tasks on their due day, overdue in red), and a list below it. Filters: role, person, status. Brand comes from the top
   bar switch (owner rule "one brand switch only"); on All, both brands' tasks show with a brand tag. On a phone (390 px)
   the calendar becomes a day-by-day list.
3. **Done**: the person (or manager) marks the task Done on the board or the card. Flowmerce then, once only:
   - writes a Change log line on the Done day (store's own time zone): "Fixed: <title> (<role>, <person>)", area from the
     role (Developer and Graphic designer → Theme, Pricing → Price, Listing and Other → Other);
   - marks the card Done, which starts the existing before/after check for that page from the Done day; the result shows
     in "Did our fixes work?" after the card's own check period (usually 14 days).
4. **Cleaner card** (12-column grid): folded = problem, money at stake, person/role, due date, status, one line of
   evidence and the Assign button. Click opens what to do, how it is measured and the numbers behind it, as today.

## 3. Decisions for the owner (please answer each)

1. **Where tasks are stored.** Recommended: **new tables in the `flowmerce` schema** (SQL below for you to run), because
   the Droplet and this computer both read that database, so the whole team sees the same tasks, with a history of who
   changed what. The alternative, the settings table, keeps one blob per store: two people saving at once overwrite
   each other and there is no history. Not recommended.
2. **One shared task table or a CRO-only one.** Recommended: **shared name and shape** (`team_task`, with a `module`
   column, `cro` for now) so Ads and Creative can move onto it later and the board can show all modules. Ads keeps
   `ads_work_item` in this change; moving it is its own later change. Alternative: `cro_task` now, rename later.
3. **People.** Team logins are still not live (branch `worktree-team-logins`, not on main). Recommended: **a fixed team
   list** you edit on a small "Team" card on the Team tasks page (first name + the roles they do; no emails or phones),
   stored in a `team_person` table. When logins go live, the list comes from them instead and tasks keep the same names.
   Please also give me the names and roles to start with.
4. **CRO layout.** Your 9 Dec note says the CRO page was deliberately left out of the 12-column grid. The managers ask
   for it on the Action plan card. OK to move **only the Action plan tab** (cards + its four figures) onto the grid now?
5. **Old owners.** Cards that already have a free-text owner/due date: show them as they are with an Assign button that
   turns them into a task (recommended, nothing copied in bulk), or copy them all into tasks once (backup + dry run with
   counts first)?
6. **Who may mark Done.** Anyone signed in (as today), or only the assigned person and managers? (Today everyone shares
   one sign-in, so "only the person" cannot really be enforced until team logins go live.) Recommended: anyone, with the
   name in the history.
7. **Google Calendar sync** stays out of this change (as asked).

## 4. Files

Create:
| File | Why |
|---|---|
| `new-database-sql/team_tasks.sql` | The two tables + people table below, for you to run |
| `new-database-sql/team_tasks_rollback.sql` | Undo |
| `src/flowmerce/modules/cro/tasks.py` | Task rules, pure: check an assignment, roles, statuses, task copy from a card, overdue, role → change-log area, the Change log text, board grouping |
| `src/flowmerce/modules/cro/task_data.py` | Reads/writes of `team_task`, `team_task_history`, `team_person` (data.py is already ~1,400 lines) |
| `tests/test_cro_tasks.py` | Rules (dates, time zones, money, roles) |
| `tests/test_cro_task_flow.py` | Assign twice = one task; Done once = one Change log line + one check; failures; switch off |
| `frontend/src/components/croTasks.jsx` | Assign dialog, Team tasks page (week calendar + list + filters), Team card |
| `frontend/src/lib/croTasks.js` | Pure helpers for the page (filters, week by person, overdue) so node tests can test them |
| `frontend/tests/cro-tasks.test.mjs` | Those helpers |
| `docs/plans/cro-team-tasks.md` | This plan, once approved |

Change:
| File | Why |
|---|---|
| `src/flowmerce/modules/cro/config.py` | Switch `CRO_TEAM_TASKS` (off by default) |
| `src/flowmerce/modules/cro/api.py` | `GET /cro/tasks` (board + people, one request), `POST /cro/tasks` (assign), `PATCH /cro/tasks/{key}` (status/person/due), `PUT /cro/team` (people list) |
| `src/flowmerce/modules/cro/service.py` | Add each card's task to `/cro/recommendations` (no extra request on the Action plan); the Done flow reuses `set_rec_status` + `_track_done` and adds the Change log line |
| `frontend/src/views/Cro.jsx` | Card: folded line + Assign; new `tasks` tab; old OwnerRow replaced while the switch is on |
| `frontend/src/lib/routes.mjs` | Sidebar item "Team tasks" (switch `croTeamTasks`) |
| `frontend/src/app/globals.css` | A few classes for the board; card on `.layout-grid` |
| `frontend/src/demo/modules/cro.js` | Demo tasks so the demo preview works |
| `frontend/tests/routes.test.mjs` | Item shown only with the switch |
| `.env.example`, `docs/development/setup.md` | The switch |
| `docs/FILE_REGISTRY.md`, `CHANGELOG.md`, `docs/development/roadmap.md`, `docs/plans/` | Docs as the rules ask |

Note: `cro/service.py`, `cro/api.py`, `views/Cro.jsx` and `globals.css` already carry the uncommitted Drop points work;
I will not touch `drop_*.py` or `croDropPoints.jsx`, and only add to the shared files.

Cleanup noticed (separate, not in this change): the Action plan still says "run db/central/122_cro_action_owner.sql"
when owners cannot be saved; on the new database the file is `new-database-sql/main_catch_up.sql`.

## 5. SQL (draft, for `new-database-sql/team_tasks.sql`; nothing run)

```sql
begin;

create table if not exists flowmerce.team_task (
  workspace_id   uuid not null references flowmerce.workspace (id),
  store_id       uuid not null references flowmerce.store (id),
  module         text not null check (module in ('cro', 'ads', 'creative')),
  source_key     text not null check (length(source_key) between 1 and 300),   -- the Action plan card's key
  title          text not null check (length(title) between 1 and 300),
  page_path      text check (page_path is null or length(page_path) <= 500),
  evidence       text check (evidence is null or length(evidence) <= 1000),
  suggested_fix  text check (suggested_fix is null or length(suggested_fix) <= 2000),
  money_at_stake_cents bigint check (money_at_stake_cents is null or money_at_stake_cents >= 0),  -- USD cents, 28 days
  role           text not null check (role in ('developer', 'graphic_designer', 'listing', 'pricing', 'other')),
  person         text check (person is null or length(person) <= 100),
  due_date       date,
  status         text not null default 'todo' check (status in ('todo', 'doing', 'done')),
  done_on        date,                 -- the Done day in the store's own time zone
  change_log_id  text,                 -- the Change log line written on Done (so it is written once)
  experiment_id  text,                 -- the before/after check started on Done
  created_by     text,
  created_at     timestamptz not null default now(),
  updated_by     text,
  updated_at     timestamptz not null default now(),
  primary key (store_id, module, source_key)          -- one task per card: assigning twice changes it
);
create index if not exists team_task_store_status_due on flowmerce.team_task (store_id, status, due_date);

create table if not exists flowmerce.team_task_history (
  id           bigint generated always as identity primary key,
  workspace_id uuid not null references flowmerce.workspace (id),
  store_id     uuid not null references flowmerce.store (id),
  module       text not null,
  source_key   text not null,
  status       text not null,
  role         text,
  person       text,
  due_date     date,
  by_user      text,
  at           timestamptz not null default now()
);
create index if not exists team_task_history_store_at on flowmerce.team_task_history (store_id, at desc);

create table if not exists flowmerce.team_person (
  workspace_id uuid not null references flowmerce.workspace (id),
  name         text not null check (length(name) between 1 and 100),
  roles        text[] not null default '{}',
  active       boolean not null default true,
  updated_by   text,
  updated_at   timestamptz not null default now(),
  primary key (workspace_id, name)
);

alter table flowmerce.team_task enable row level security;
alter table flowmerce.team_task_history enable row level security;
alter table flowmerce.team_person enable row level security;
revoke all on flowmerce.team_task, flowmerce.team_task_history, flowmerce.team_person from public, anon, authenticated;
grant select, insert, update, delete on flowmerce.team_task, flowmerce.team_task_history, flowmerce.team_person to service_role;
notify pgrst, 'reload schema';
commit;
```
Adds three new tables, changes no existing data. Rollback drops the three tables (after a copy of their rows).

## 6. Safety and rules

- **Switch** `CRO_TEAM_TASKS`, off by default: off = the Action plan exactly as today and no Team tasks item. On here
  first, then on the Droplet with your yes. Way back: switch off; then `team_tasks_rollback.sql`.
- **Safe to repeat**: one row per card (primary key); assign = update-or-add (a clash from two devices becomes an
  update). Done is one step that only succeeds when the task was not yet Done ("update … where status <> 'done'"), and
  only that call writes the Change log line and starts the check, so a double click or two devices give one line and one
  check. Done → Doing → Done again writes no second line (`change_log_id` already set).
- **Error strategy** (header of `tasks.py`): loud: assign / status saves fail with a message naming the card ("Could not
  save the task for 'Collection page /quilts converts below the store': try again"). Quiet fallback: tables not yet made
  → Assign is disabled and a note sits in Updates ("run team_tasks.sql"); the Action plan works as today. Done side
  effects (Change log line, before/after check) failing → the Done is kept, a warning names the card, the reason goes
  to the log, and the next Done press retries the missing part.
- **Time and money**: due and Done dates are store business dates (YYYY-MM-DD) in each store's own zone (CPC:
  America/Phoenix); "now" and the zone are passed in, never read inside the rules. Money at stake is kept in whole cents,
  rounded once when the task is made.
- **Light pages**: Action plan: no new request (each card's task comes inside `/cro/recommendations`). Team tasks: 1 own
  request on open (`/cro/tasks`, tasks + team list together; on All both brands in one answer), limited to open tasks
  plus Done in the last 30 days, 15 rows a page in the list. No background job, no cache, no cost (no Claude, no paid
  service).
- **Owner rules kept**: sidebar-only navigation (new item in routes.mjs, no tab strip); notices go to Updates; one brand
  switch; Shopify untouched; no customer data in tasks (pages, figures, team first names only).

## 7. Tests with teeth (written with the change)

- Assigning a card twice → one task, second save changes role/person/due; history has two lines.
- Due 31 Dec 2026 (last day of month) is accepted and is not overdue at 23:59 store time on 31 Dec, overdue at 00:00 on
  1 Jan; 29 Feb 2026 is refused (not a leap year); empty due date allowed.
- Done pressed at 06:30 UTC on 1 Dec 2026 for CPC (Phoenix, UTC-7) → Done day 30 Nov 2026: Change log date and check
  start both 30 Nov; the same moment for a store east of UTC gives 1 Dec.
- Done twice / Done on two devices / Done → Doing → Done → exactly one Change log line and one check.
- Change log write fails → task stays Done, warning returned, a second Done writes the missing line only.
- Each role maps to its Change log area; an unknown role is refused with the card named.
- Money 1,234.565 USD → 123,457 cents (rounded once); no money on the card → empty, not 0.
- Switch off → `/cro/recommendations` answer unchanged, task routes refuse, no sidebar item.
- Frontend: filters by role / person / status; a week that crosses the month end (Mon 28 Dec 2026 – Sun 3 Jan 2027)
  puts each task on the right day; overdue colour.
- Each test checked against a broken copy of the rule (it must fail).
- Browser check: Action plan and Team tasks at 1440 px and 390 px, request count and slowest request before/after.

## 8. Build order (after your yes and the SQL run)

1. Rules + tests (`tasks.py`). 2. Table reads/writes + flow tests. 3. API + switch. 4. Assign dialog + cleaner card.
5. Team tasks page. 6. Docs, reviewer, browser check at both widths, completion report. Nothing committed.
