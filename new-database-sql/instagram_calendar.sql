-- =====================================================================================
-- Flowmerce · new database · Instagram, part 1: the content calendar, its six work steps, the idea bank and the
-- team's own lists
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
--
-- Owner, 17 Dec 2026 (plan approved "as recommended": Flowmerce/docs/plans/instagram-calendar.md). Adds SIX NEW
-- tables and changes no existing data:
--   ig_idea        the idea bank: ideas the team writes, edits and archives (store_id empty = for both brands)
--   ig_post        one row per planned post: brand, title, format, purpose, post moment and its words
--                  (hook, script, shot list, voiceover, on-screen text, caption...), products, AI flags
--   ig_post_step   the six work steps of each post (idea, script, shoot, editing, verification, post): owner from
--                  Settings → Team, due date, To do / Done / Skipped
--   ig_list_item   the team's own lists: purposes, pillars and formats (empty = Flowmerce's starting lists)
--   ig_setting     lead times per format and the days off (empty = Flowmerce's starting values); its 'lists' row
--                  carries the version that stops a Lists save from an older copy overwriting a newer one
--   ig_history     every change, who and when, with an optional note ("Send back" notes live here)
-- It also adds the 22 starting ideas from the Instagram playbook to each workspace's idea bank (owner's decision 8),
-- marked source = 'playbook', all editable. Running the file again adds none twice.
-- Until this file is run, the Instagram pages say the tables are missing. Run access_instagram_section.sql too,
-- and both BEFORE switching INSTAGRAM_CALENDAR on.
-- Written 2026-12-17. Undo: instagram_calendar_rollback.sql
-- =====================================================================================

begin;

create table if not exists flowmerce.ig_idea (
  id           uuid primary key default gen_random_uuid(),
  workspace_id uuid not null references flowmerce.workspace (id),
  store_id     uuid references flowmerce.store (id),
  title        text not null check (length(title) between 1 and 300),
  description  text check (description is null or length(description) <= 5000),
  format       text check (format is null or length(format) <= 60),
  pillar       text check (pillar is null or length(pillar) <= 60),
  purpose      text check (purpose is null or length(purpose) <= 60),
  hooks        jsonb not null default '[]' check (jsonb_typeof(hooks) = 'array'),
  products     jsonb not null default '[]' check (jsonb_typeof(products) = 'array'),
  shoot_needs  text check (shoot_needs is null or length(shoot_needs) <= 2000),
  season       text check (season is null or length(season) <= 100),
  source       text check (source is null or length(source) <= 100),
  archived     boolean not null default false,
  version      integer not null default 1,
  created_by   text,
  created_at   timestamptz not null default now(),
  updated_by   text,
  updated_at   timestamptz not null default now()
);
create index if not exists ig_idea_workspace on flowmerce.ig_idea (workspace_id, archived, updated_at desc);
comment on table flowmerce.ig_idea is
  'Flowmerce Instagram idea bank. store_id empty = an idea for both brands; source = where it came from '
  '(team, playbook, story poll, creator, competitor audit); archived ideas are kept, never deleted.';

create table if not exists flowmerce.ig_post (
  id             uuid primary key default gen_random_uuid(),
  workspace_id   uuid not null references flowmerce.workspace (id),
  store_id       uuid not null references flowmerce.store (id),
  idea_id        uuid references flowmerce.ig_idea (id) on delete set null,
  title          text not null check (length(title) between 1 and 300),
  format         text not null check (length(format) between 1 and 60),
  purpose        text not null check (length(purpose) between 1 and 60),
  pillar         text check (pillar is null or length(pillar) <= 60),
  publish_at     timestamptz not null,
  publish_day    date not null,
  hook           text check (hook is null or length(hook) <= 1000),
  script         text check (script is null or length(script) <= 5000),
  shot_list      text check (shot_list is null or length(shot_list) <= 5000),
  voiceover      text check (voiceover is null or length(voiceover) <= 5000),
  on_screen_text text check (on_screen_text is null or length(on_screen_text) <= 2000),
  caption        text check (caption is null or length(caption) <= 5000),
  cta            text check (cta is null or length(cta) <= 300),
  hashtags       text check (hashtags is null or length(hashtags) <= 500),
  audio          text check (audio is null or length(audio) <= 300),
  alt_text       text check (alt_text is null or length(alt_text) <= 1000),
  notes          text check (notes is null or length(notes) <= 5000),
  products       jsonb not null default '[]' check (jsonb_typeof(products) = 'array'),
  assets         jsonb not null default '[]' check (jsonb_typeof(assets) = 'array'),
  ai_media       boolean not null default false,
  ai_label_on    boolean not null default false,
  read_warnings  jsonb not null default '[]' check (jsonb_typeof(read_warnings) = 'array'),
  instagram_url  text check (instagram_url is null or length(instagram_url) <= 500),
  posted_at      timestamptz,
  archived       boolean not null default false,
  version        integer not null default 1,
  created_by     text,
  created_at     timestamptz not null default now(),
  updated_by     text,
  updated_at     timestamptz not null default now()
);
create index if not exists ig_post_store_day on flowmerce.ig_post (store_id, publish_day);
create index if not exists ig_post_workspace_day on flowmerce.ig_post (workspace_id, archived, publish_day);
comment on table flowmerce.ig_post is
  'Flowmerce Instagram post plan. publish_at = the post moment (UTC); publish_day = its date in the store''s own '
  'time zone (the day the calendar shows it on). version rises with every change to the post or its steps, so a '
  'save made from an older copy is refused. read_warnings = the brand-rule warnings someone ticked as read.';

create table if not exists flowmerce.ig_post_step (
  post_id     uuid not null references flowmerce.ig_post (id) on delete cascade,
  step        text not null check (step in ('idea', 'script', 'shoot', 'editing', 'verification', 'post')),
  owner_id    uuid references flowmerce.auth (id) on delete set null,
  due_on      date not null,
  due_by_hand boolean not null default false,
  state       text not null default 'todo' check (state in ('todo', 'done', 'skipped')),
  done_on     date,
  updated_by  text,
  updated_at  timestamptz not null default now(),
  primary key (post_id, step)
);
create index if not exists ig_post_step_due on flowmerce.ig_post_step (due_on, state);
comment on table flowmerce.ig_post_step is
  'Flowmerce Instagram work steps, six per post. due_on = the team''s work day (India time decides "today"); '
  'due_by_hand = set by a person, so moving the post leaves it; done_on = the day it was marked Done.';

create table if not exists flowmerce.ig_list_item (
  workspace_id uuid not null references flowmerce.workspace (id),
  kind         text not null check (kind in ('purpose', 'pillar', 'format')),
  key          text not null check (key ~ '^[a-z0-9_]{1,40}$'),
  label        text not null check (length(label) between 1 and 60),
  colour       text check (colour is null or colour ~ '^#[0-9a-fA-F]{6}$'),
  sort         integer not null default 0,
  archived     boolean not null default false,
  updated_by   text,
  updated_at   timestamptz not null default now(),
  primary key (workspace_id, kind, key)
);
comment on table flowmerce.ig_list_item is
  'Flowmerce Instagram lists the team edits (purposes, pillars, formats). No rows of a kind = the starting list.';

create table if not exists flowmerce.ig_setting (
  workspace_id uuid not null references flowmerce.workspace (id),
  key          text not null check (key in ('lead_times', 'days_off', 'lists')),
  value        jsonb not null,
  version      integer not null default 0,
  updated_by   text,
  updated_at   timestamptz not null default now(),
  primary key (workspace_id, key)
);
comment on table flowmerce.ig_setting is
  'Flowmerce Instagram settings: lead_times = {format: {step: days before the post}}, days_off = [ISO weekday 1-7]; '
  'the lists row''s version goes up by one with every Lists save.';

create table if not exists flowmerce.ig_history (
  id           bigint generated always as identity primary key,
  workspace_id uuid not null references flowmerce.workspace (id),
  entity       text not null check (entity in ('post', 'step', 'idea', 'list', 'setting')),
  entity_id    text not null check (length(entity_id) between 1 and 200),
  change       jsonb not null default '{}',
  note         text check (note is null or length(note) <= 2000),
  by_user      text,
  at           timestamptz not null default now()
);
create index if not exists ig_history_entity on flowmerce.ig_history (entity, entity_id, at desc);
comment on table flowmerce.ig_history is 'Flowmerce Instagram: every change, newest first, with an optional note.';

alter table flowmerce.ig_idea      enable row level security;
alter table flowmerce.ig_post      enable row level security;
alter table flowmerce.ig_post_step enable row level security;
alter table flowmerce.ig_list_item enable row level security;
alter table flowmerce.ig_setting   enable row level security;
alter table flowmerce.ig_history   enable row level security;
revoke all on flowmerce.ig_idea, flowmerce.ig_post, flowmerce.ig_post_step, flowmerce.ig_list_item,
  flowmerce.ig_setting, flowmerce.ig_history from public, anon, authenticated;
grant select, insert, update, delete on flowmerce.ig_idea, flowmerce.ig_post, flowmerce.ig_post_step,
  flowmerce.ig_list_item, flowmerce.ig_setting, flowmerce.ig_history to service_role;

-- The Instagram playbook's 22 starting ideas (12 Reels, 10 carousels; deep-research report of 17 Dec 2026, see
-- Flowmerce/docs/plans/instagram-calendar.md), for both brands, all editable.
insert into flowmerce.ig_idea (workspace_id, title, format, pillar, purpose, hooks, source, created_by, updated_by)
select w.id, v.title, v.format, v.pillar, v.purpose, v.hooks::jsonb, 'playbook', 'playbook', 'playbook'
from flowmerce.workspace w
cross join (values
  ('Vacuum-packed quilt cut open and puffing up in real time', 'reel', 'product_offer', 'product', '["This quilt arrived flat."]'),
  ('Quilt flipped on the bed, side A then side B', 'reel', 'product_offer', 'product', '["Which side would you sleep on?"]'),
  ('Block-stamp sound: the thud, the lift, a close-up of the repeat', 'reel', 'craft', 'inspirational', '[]'),
  ('From wood to table: carved block, dye tray, stamping, set table', 'reel', 'craft', 'educational', '["This runner started as a block of wood."]'),
  ('What made to order means: order, printing, packing', 'reel', 'craft', 'informational', '["Every print is made to order. Here is what that means."]'),
  ('One quilt three ways: foot of bed, sofa throw, picnic', 'reel', 'styling', 'inspirational', '["3 ways to use one quilt."]'),
  ('Set the table in 30 seconds: tablecloth, runner, napkins, placemats', 'reel', 'styling', 'inspirational', '["Thanksgiving table, 30 seconds."]'),
  ('Before and after: bed or table refresh, same angle and light', 'reel', 'styling', 'product', '["Same table. One change."]'),
  ('Crumple-and-drape close-up of the cotton', 'reel', 'product_offer', 'product', '["Pre-washed before it ever reaches you."]'),
  ('Meet the hands: one artisan, one fact, one print', 'reel', 'craft', 'community', '["Meet one of the artisans behind our prints."]'),
  ('POV: your guests ask where the tablecloth is from', 'reel', 'styling', 'conversion', '["POV: your guests ask where the tablecloth is from"]'),
  ('Day in the workshop: dye vats, drying lines, packing', 'reel', 'craft', 'informational', '["6 a.m. at the print table."]'),
  ('What is hand block printing? in 8 slides', 'carousel', 'education_care', 'educational', '[]'),
  ('How to care for a block-printed quilt', 'carousel', 'education_care', 'educational', '[]'),
  ('One print, five products: quilt, cushion, runner, napkin, placemat', 'carousel', 'product_offer', 'product', '[]'),
  ('Colour pairing: what goes with indigo, rust or sage', 'carousel', 'styling', 'inspirational', '[]'),
  ('Reversible quilt = two looks, front and back per slide', 'carousel', 'product_offer', 'product', '[]'),
  ('Macro detail swipe of the print repeat and texture', 'carousel', 'craft', 'inspirational', '[]'),
  ('Tablescape recipe card with product tags per slide', 'carousel', 'styling', 'conversion', '[]'),
  ('Gift guide by recipient: hostess, housewarming', 'carousel', 'product_offer', 'conversion', '[]'),
  ('Customer photo roundup (with permission, as a Collab post)', 'carousel', 'customers', 'community', '[]'),
  ('Block print vs screen print vs digital print', 'carousel', 'education_care', 'educational', '[]')
) as v (title, format, pillar, purpose, hooks)
where not exists (
  select 1 from flowmerce.ig_idea i
  where i.workspace_id = w.id and i.source = 'playbook' and i.title = v.title
);

notify pgrst, 'reload schema';

commit;

-- ---------------------------------------------------------------- report: what is there now
select table_name as "table", count(*) as "columns"
from information_schema.columns
where table_schema = 'flowmerce'
  and table_name in ('ig_idea', 'ig_post', 'ig_post_step', 'ig_list_item', 'ig_setting', 'ig_history')
group by table_name
order by table_name;
select count(*) as "starting ideas" from flowmerce.ig_idea where source = 'playbook';
