-- =====================================================================================
-- Flowmerce · new database · Flowmerce's own sign-in table, locked to Flowmerce's server
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once. Needs access_roles.sql.
--
-- Owner, 12 Dec 2026: Flowmerce's logins move out of Supabase's shared sign-in store (auth.users, used by Sellora,
-- ERP and Setu too) into one highly protected table in the flowmerce schema. Flowmerce's own server checks passwords
-- and manages people and roles. Owner's answers that day: passwords kept and checked by Flowmerce; a forgotten
-- password is reset by an owner or admin on Settings → Team (no emails); you and the admin are moved across and each
-- set a new password once.
--
-- Adds, and changes no existing table or row:
--   flowmerce.auth           one row per person who may sign in to Flowmerce: email, name, role (owner, admin,
--                            member), named access role (flowmerce.access_role), scrambled password, on/off.
--   flowmerce.auth_store     which brands (flowmerce.store) a person sees when all_stores is off.
--   flowmerce.auth_history   append-only: who was added, whose password was set or reset, whose access changed, who
--                            was switched off. Never holds a password, scrambled or not.
--
-- How it is protected:
--   * Row rules are on and nobody gets any right except Flowmerce's server: the full-access key Flowmerce uses
--     today (service_role) and Flowmerce's own database login (flowmerce_server), for later. The public key (anon),
--     signed-in Supabase users (authenticated) and everyone else (public) get nothing: not even a count.
--   * A person is never deleted (switch them off instead), the table cannot be emptied, and the last active owner
--     cannot be removed or switched off.
--   * History is written by the database itself on every change, so no change can skip it, and nobody may change or
--     delete a history line.
--   * Passwords are stored scrambled (scrypt$16384$salt$hash, made by Flowmerce's auth.hash_password); a value in any
--     other shape is refused.
--   Limit (owner told, 12 Dec 2026): any server holding this project's full-access key can still reach every table.
--   Once Flowmerce connects as flowmerce_server, the service_role rights below can be taken away.
--
-- Who did a change: Flowmerce's server sends its acting person's id in the header X-Flowmerce-Actor; the history
-- reads it from PostgREST's request.headers. A change made in the SQL Editor has an empty actor and says so. When the
-- server later connects directly as flowmerce_server, it must set request.headers itself (set_config, per change).
-- Two owners demoted at the same moment: Postgres refuses one with "deadlock detected"; the screen says try again.
-- Written 2026-12-12. Run on the ERP project (Ridhi Apps) on 2026-12-12 at the owner's request. Undo: flowmerce_auth_rollback.sql
-- =====================================================================================

begin;

-- ---------------------------------------------------------------- 0. needs the access roles
do $$
begin
  if to_regclass('flowmerce.access_role') is null then
    raise exception 'Run access_roles.sql first: flowmerce.auth links each person to a flowmerce.access_role.';
  end if;
end $$;

-- ---------------------------------------------------------------- 1. the people who may sign in
create table if not exists flowmerce.auth (
  id                   uuid not null default gen_random_uuid() primary key,
  workspace_id         uuid not null references flowmerce.workspace (id) on delete restrict,
  email                text not null check (email = lower(btrim(email)) and email ~ '^[^@\s]+@[^@\s]+\.[^@\s]+$'),
  name                 text not null check (length(btrim(name)) between 1 and 80),
  role                 text not null default 'member' check (role in ('owner', 'admin', 'member')),
  access_role_id       uuid,
  all_stores           boolean not null default true,
  password_hash        text check (password_hash ~ '^scrypt\$[0-9]+\$[A-Za-z0-9+/=]+\$[A-Za-z0-9+/=]+$'),
  must_change_password boolean not null default true,
  is_active            boolean not null default true,
  moved_from_user_id   uuid unique,   -- the Supabase sign-in (auth.users) this person was moved from; no link to it
  password_changed_at  timestamptz,
  last_sign_in_at      timestamptz,
  failed_sign_ins      integer not null default 0 check (failed_sign_ins >= 0),  -- wrong passwords in a row
  locked_until         timestamptz,  -- sign-in paused until then; kept here so a restart does not clear it
  created_at           timestamptz not null default now(),
  updated_at           timestamptz not null default now(),
  foreign key (workspace_id, access_role_id) references flowmerce.access_role (workspace_id, id)  -- in use: kept
);
create unique index if not exists auth_email_key on flowmerce.auth (email);
create index if not exists auth_workspace_idx on flowmerce.auth (workspace_id);
comment on table flowmerce.auth is
  'Flowmerce sign-in (owner, 12 Dec 2026): one row per person, read and written only by Flowmerce''s server. '
  'password_hash is scrypt, empty until the person sets one. Never deleted: switch off with is_active.';
comment on column flowmerce.auth.must_change_password is
  'True for a new person and after a reset by an owner or admin: the person chooses their own at the next sign-in.';

-- ---------------------------------------------------------------- 2. which brands a person sees
create table if not exists flowmerce.auth_store (
  auth_id    uuid not null references flowmerce.auth (id) on delete restrict,
  store_id   uuid not null references flowmerce.store (id) on delete cascade,
  created_at timestamptz not null default now(),
  primary key (auth_id, store_id)
);
comment on table flowmerce.auth_store is
  'Flowmerce sign-in: the brands a person sees when flowmerce.auth.all_stores is off.';

-- ---------------------------------------------------------------- 3. the history (append-only, no passwords)
create table if not exists flowmerce.auth_history (
  id        bigint generated always as identity primary key,
  at        timestamptz not null default now(),
  auth_id   uuid not null,                -- no link: a history line outlives anything
  email     text not null,                -- the person's email at the time, so a line reads on its own
  actor_id  uuid,                         -- who did it (flowmerce.auth.id); empty = SQL Editor or unknown
  event     text not null check (event in ('added', 'password_set', 'password_reset', 'access_changed',
                                           'details_changed', 'switched_off', 'switched_on',
                                           'store_added', 'store_removed')),
  details   jsonb not null default '{}'::jsonb
);
create index if not exists auth_history_person_idx on flowmerce.auth_history (auth_id, at desc);
comment on table flowmerce.auth_history is
  'Flowmerce sign-in history, written by triggers on flowmerce.auth and flowmerce.auth_store. Never changed or '
  'deleted; never holds a password.';

-- ---------------------------------------------------------------- 4. the rules the database keeps itself
-- Who is acting: Flowmerce's server sends X-Flowmerce-Actor; anything that is not a uuid counts as unknown.
create or replace function flowmerce.auth_actor()
returns uuid
language plpgsql
stable
set search_path to ''
as $$
declare
  v text;
begin
  v := nullif(current_setting('request.headers', true), '')::jsonb ->> 'x-flowmerce-actor';
  if v ~ '^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$' then
    return v::uuid;
  end if;
  return null;
exception when others then
  return null;   -- headers that are not JSON: the change still goes through, with an unknown actor
end $$;

-- One history line per kind of change. Sign-ins only move last_sign_in_at and leave no line (they would drown it).
create or replace function flowmerce.auth_write_history()
returns trigger
language plpgsql
security definer
set search_path to ''
as $$
declare
  who uuid := flowmerce.auth_actor();
begin
  if tg_op = 'INSERT' then
    insert into flowmerce.auth_history (auth_id, email, actor_id, event, details)
    values (new.id, new.email, who, 'added',
            jsonb_build_object('name', new.name, 'role', new.role, 'access_role_id', new.access_role_id,
                               'all_stores', new.all_stores, 'moved_from_user_id', new.moved_from_user_id));
    return new;
  end if;
  if new.password_hash is distinct from old.password_hash then
    insert into flowmerce.auth_history (auth_id, email, actor_id, event)
    values (new.id, new.email, who, case when new.must_change_password then 'password_reset' else 'password_set' end);
  end if;
  if (new.role, new.access_role_id, new.all_stores) is distinct from (old.role, old.access_role_id, old.all_stores) then
    insert into flowmerce.auth_history (auth_id, email, actor_id, event, details)
    values (new.id, new.email, who, 'access_changed',
            jsonb_build_object('from', jsonb_build_object('role', old.role, 'access_role_id', old.access_role_id,
                                                          'all_stores', old.all_stores),
                               'to',   jsonb_build_object('role', new.role, 'access_role_id', new.access_role_id,
                                                          'all_stores', new.all_stores)));
  end if;
  if (new.email, new.name) is distinct from (old.email, old.name) then
    insert into flowmerce.auth_history (auth_id, email, actor_id, event, details)
    values (new.id, new.email, who, 'details_changed',
            jsonb_build_object('from', jsonb_build_object('email', old.email, 'name', old.name),
                               'to',   jsonb_build_object('email', new.email, 'name', new.name)));
  end if;
  if new.is_active is distinct from old.is_active then
    insert into flowmerce.auth_history (auth_id, email, actor_id, event)
    values (new.id, new.email, who, case when new.is_active then 'switched_on' else 'switched_off' end);
  end if;
  return new;
end $$;

create or replace function flowmerce.auth_store_write_history()
returns trigger
language plpgsql
security definer
set search_path to ''
as $$
declare
  v_auth  uuid;
  v_store uuid;
begin
  if tg_op = 'INSERT' then
    v_auth := new.auth_id; v_store := new.store_id;
  else
    v_auth := old.auth_id; v_store := old.store_id;
  end if;
  insert into flowmerce.auth_history (auth_id, email, actor_id, event, details)
  select a.id, a.email, flowmerce.auth_actor(),
         case when tg_op = 'INSERT' then 'store_added' else 'store_removed' end,
         jsonb_build_object('store_id', v_store)
    from flowmerce.auth a where a.id = v_auth;
  return null;   -- an AFTER trigger: the value is ignored
end $$;

-- The last active owner cannot be demoted or switched off (rows locked, so two changes at once cannot both pass).
create or replace function flowmerce.auth_keep_an_owner()
returns trigger
language plpgsql
set search_path to ''
as $$
begin
  if new.workspace_id <> old.workspace_id then
    raise exception 'A Flowmerce sign-in cannot move to another workspace (%): add the person there instead.',
      old.email using errcode = 'check_violation';
  end if;
  if old.role = 'owner' and old.is_active and (new.role <> 'owner' or not new.is_active) then
    perform 1 from flowmerce.auth
     where workspace_id = old.workspace_id and role = 'owner' and is_active
     for update;
    if not exists (select 1 from flowmerce.auth
                    where workspace_id = old.workspace_id and role = 'owner' and is_active and id <> old.id) then
      raise exception 'Flowmerce needs at least one active owner: % is the last one. Make someone else owner first.',
        old.email using errcode = 'check_violation';
    end if;
  end if;
  -- A sign-in (last_sign_in_at, failed_sign_ins, locked_until) is not an update of the person.
  if (new.email, new.name, new.role, new.access_role_id, new.all_stores, new.password_hash,
      new.must_change_password, new.is_active)
     is distinct from
     (old.email, old.name, old.role, old.access_role_id, old.all_stores, old.password_hash,
      old.must_change_password, old.is_active) then
    new.updated_at := now();
  end if;
  return new;
end $$;

-- Refuses with the words given in the trigger (tg_argv[0]).
create or replace function flowmerce.auth_refuse()
returns trigger
language plpgsql
set search_path to ''
as $$
begin
  raise exception '%', tg_argv[0] using errcode = 'insufficient_privilege';
end $$;

drop trigger if exists auth_history_write on flowmerce.auth;
create trigger auth_history_write after insert or update on flowmerce.auth
  for each row execute function flowmerce.auth_write_history();
drop trigger if exists auth_keep_an_owner on flowmerce.auth;
create trigger auth_keep_an_owner before update on flowmerce.auth
  for each row execute function flowmerce.auth_keep_an_owner();
drop trigger if exists auth_no_delete on flowmerce.auth;
create trigger auth_no_delete before delete on flowmerce.auth
  for each row execute function flowmerce.auth_refuse('A Flowmerce sign-in is never deleted: switch the person off (is_active = false).');
drop trigger if exists auth_no_truncate on flowmerce.auth;
create trigger auth_no_truncate before truncate on flowmerce.auth
  for each statement execute function flowmerce.auth_refuse('flowmerce.auth cannot be emptied.');

drop trigger if exists auth_store_history_write on flowmerce.auth_store;
create trigger auth_store_history_write after insert or delete on flowmerce.auth_store
  for each row execute function flowmerce.auth_store_write_history();

drop trigger if exists auth_history_append_only on flowmerce.auth_history;
create trigger auth_history_append_only before update or delete on flowmerce.auth_history
  for each row execute function flowmerce.auth_refuse('Flowmerce sign-in history is never changed or deleted.');
drop trigger if exists auth_history_no_truncate on flowmerce.auth_history;
create trigger auth_history_no_truncate before truncate on flowmerce.auth_history
  for each statement execute function flowmerce.auth_refuse('Flowmerce sign-in history cannot be emptied.');

-- ---------------------------------------------------------------- 5. the lock
alter table flowmerce.auth         enable row level security;
alter table flowmerce.auth_store   enable row level security;
alter table flowmerce.auth_history enable row level security;

-- Only flowmerce_server needs row rules (service_role passes row rules by design); nobody else has a rule, so
-- nobody else sees a single row.
drop policy if exists server_only on flowmerce.auth;
create policy server_only on flowmerce.auth for all to flowmerce_server using (true) with check (true);
drop policy if exists server_only on flowmerce.auth_store;
create policy server_only on flowmerce.auth_store for all to flowmerce_server using (true) with check (true);
drop policy if exists server_read on flowmerce.auth_history;
create policy server_read on flowmerce.auth_history for select to flowmerce_server using (true);

-- Start from nothing, then give exactly these. No delete on people, no write at all on history (triggers write it).
revoke all on flowmerce.auth, flowmerce.auth_store, flowmerce.auth_history
  from public, anon, authenticated, flowmerce_server, service_role;
grant select, insert, update         on flowmerce.auth         to service_role, flowmerce_server;
grant select, insert, delete         on flowmerce.auth_store   to service_role, flowmerce_server;
grant select                         on flowmerce.auth_history to service_role, flowmerce_server;

-- The functions: none is for anyone outside the database's own triggers.
revoke all on function flowmerce.auth_actor(), flowmerce.auth_write_history(), flowmerce.auth_store_write_history(),
                       flowmerce.auth_keep_an_owner(), flowmerce.auth_refuse()
  from public, anon, authenticated;

notify pgrst, 'reload schema';

commit;

-- ---------------------------------------------------------------- report: what is there now
select 'people in flowmerce.auth' as "what", count(*)::text as "value" from flowmerce.auth
union all
select 'history lines', count(*)::text from flowmerce.auth_history
union all
select 'rights for the public key, signed-in users or everyone (must be 0)', count(*)::text
  from unnest(array['flowmerce.auth', 'flowmerce.auth_store', 'flowmerce.auth_history']) as t(name)
  cross join unnest(array['anon', 'authenticated', 'public']) as r(grantee)
  cross join unnest(array['select', 'insert', 'update', 'delete', 'truncate', 'references', 'trigger']) as k(kind)
 where has_table_privilege(r.grantee, t.name, k.kind)
union all
select 'row rules on (must be 3)', count(*)::text
  from pg_class c join pg_namespace n on n.oid = c.relnamespace
 where n.nspname = 'flowmerce' and c.relname in ('auth', 'auth_store', 'auth_history') and c.relrowsecurity;
