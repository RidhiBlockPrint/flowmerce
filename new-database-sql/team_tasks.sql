-- =====================================================================================
-- Flowmerce · new database · Team tasks: CRO Action plan cards given to a person, and the team list
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
--
-- Adds three NEW tables and changes no existing data (owner, 10 Dec 2026, managers' request: "turn the Action plan
-- into work the team does"; plan in Flowmerce/docs/plans/cro-team-tasks.md):
--   team_task          one row per card given to someone: a copy of the card as it was (page, evidence, suggested
--                      fix, money at stake), role, person, due date, status (To do / Doing / Done), the Done day and
--                      the Change log line and before/after check that Done started. The table is shared by name
--                      (`module`), so Ads and Creative can move onto it later; only CRO writes it now.
--   team_task_history  who changed what and when, newest first
--   team_person        the team list the Assign box offers (first names and the roles each person does; no emails
--                      or phones). Replaced by the team logins once those go live.
-- One card has one task: assigning it again changes that task (primary key store + module + card key).
-- Until this file is run, the Action plan works as before and Assign says the tables are missing.
-- Written 2026-12-10. Undo: team_tasks_rollback.sql
-- =====================================================================================

begin;

create table if not exists flowmerce.team_task (
  workspace_id         uuid not null references flowmerce.workspace (id),
  store_id             uuid not null references flowmerce.store (id),
  module               text not null check (module in ('cro', 'ads', 'creative')),
  source_key           text not null check (length(source_key) between 1 and 300),
  title                text not null check (length(title) between 1 and 300),
  page_path            text check (page_path is null or length(page_path) <= 500),
  evidence             text check (evidence is null or length(evidence) <= 1000),
  suggested_fix        text check (suggested_fix is null or length(suggested_fix) <= 2000),
  money_at_stake_cents bigint check (money_at_stake_cents is null or money_at_stake_cents >= 0),
  role                 text not null check (role in ('developer', 'graphic_designer', 'listing', 'pricing', 'other')),
  person               text check (person is null or length(person) <= 100),
  due_date             date,
  status               text not null default 'todo' check (status in ('todo', 'doing', 'done')),
  done_on              date,
  change_log_id        text,
  experiment_id        text,
  created_by           text,
  created_at           timestamptz not null default now(),
  updated_by           text,
  updated_at           timestamptz not null default now(),
  primary key (store_id, module, source_key)
);
create index if not exists team_task_store_status_due on flowmerce.team_task (store_id, status, due_date);
comment on table flowmerce.team_task is
  'Flowmerce team tasks: an Action plan card given to a person. money_at_stake_cents = the card''s estimate in USD '
  'cents over 28 days when it was given; done_on = the Done day in the store''s own time zone; change_log_id / '
  'experiment_id = what Done started (written once).';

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
comment on table flowmerce.team_task_history is 'Flowmerce team tasks: every change to a task, newest first.';

create table if not exists flowmerce.team_person (
  workspace_id uuid not null references flowmerce.workspace (id),
  name         text not null check (length(name) between 1 and 100),
  roles        text[] not null default '{}',
  active       boolean not null default true,
  updated_by   text,
  updated_at   timestamptz not null default now(),
  primary key (workspace_id, name)
);
comment on table flowmerce.team_person is
  'Flowmerce team list for task assignment: first name and roles only. active = false keeps old tasks readable.';

alter table flowmerce.team_task         enable row level security;
alter table flowmerce.team_task_history enable row level security;
alter table flowmerce.team_person       enable row level security;
revoke all on flowmerce.team_task, flowmerce.team_task_history, flowmerce.team_person from public, anon, authenticated;
grant select, insert, update, delete on flowmerce.team_task, flowmerce.team_task_history, flowmerce.team_person to service_role;

notify pgrst, 'reload schema';

commit;

-- ---------------------------------------------------------------- report: what is there now
select table_name as "table", count(*) as "columns"
from information_schema.columns
where table_schema = 'flowmerce' and table_name in ('team_task', 'team_task_history', 'team_person')
group by table_name
order by table_name;
