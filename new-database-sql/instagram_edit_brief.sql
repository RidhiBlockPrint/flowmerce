-- =====================================================================================
-- Flowmerce · new database · Instagram, edit briefs: a frame-by-frame plan for editing a reel
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
--
-- Owner, 22 Dec 2026 ("Build the button"; Flowmerce/docs/plans/instagram-edit-brief.md). Needs instagram_calendar.sql
-- first. Adds TWO NEW tables and changes no existing table or row:
--   ig_edit_brief   one row a version of a post's brief: who asked, the clips a person confirmed (who and when), the
--                   post's words it was written from, where it stands, the checked plan, and what each paid call cost.
--                   The database itself allows one open brief a post, and one running brief on each copy of Flowmerce.
--   ig_clip_log     one row a raw clip, by Dropbox's fingerprint of the file, so a changed file is a new clip: its
--                   length, what Google Gemini saw, and the timed moments. No video and no picture is stored.
-- Run it BEFORE switching INSTAGRAM_EDIT_BRIEF on.
-- Written 2026-12-22. Undo: instagram_edit_brief_rollback.sql
-- =====================================================================================

begin;

create table if not exists flowmerce.ig_edit_brief (
  id            uuid primary key,
  workspace_id  uuid not null references flowmerce.workspace (id),
  store_id      uuid not null references flowmerce.store (id),
  post_id       uuid not null references flowmerce.ig_post (id) on delete cascade,
  version       integer not null check (version >= 1),
  based_on      uuid references flowmerce.ig_edit_brief (id) on delete set null,
  place         text not null check (place in ('live', 'local')),
  asked_by      text not null,
  asked_at      timestamptz not null,
  folder        text not null check (folder like 'https://%' and length(folder) <= 500),
  confirmed_by  text not null,
  confirmed_at  timestamptz not null,
  clips         jsonb not null check (jsonb_typeof(clips) = 'array'),
  options       jsonb not null check (jsonb_typeof(options) = 'object'),
  change        text not null default '' check (length(change) <= 500),
  words         jsonb not null check (jsonb_typeof(words) = 'object'),
  state         text not null check (state in ('queued', 'running', 'ready', 'failed')),
  step          text not null default '',
  try_id        uuid,
  tries         integer not null default 0,
  touched_at    timestamptz not null,
  finished_at   timestamptz,
  choice        jsonb,
  plan          jsonb,
  calls         jsonb not null default '[]' check (jsonb_typeof(calls) = 'array'),
  held          jsonb not null default '{}' check (jsonb_typeof(held) = 'object'),
  error         text check (error is null or length(error) <= 400),
  unique (post_id, version),
  check (state <> 'ready' or plan is not null)
);
comment on table flowmerce.ig_edit_brief is
  'Flowmerce Instagram: a post''s edit briefs. clips = exactly the files a person confirmed for Google; calls = each paid '
  'call with its cost in US dollars (its estimate while unanswered); held = the most it can cost, counted while it is '
  'open; try_id = the only try that may write to the row; place = the copy of Flowmerce that works on it.';
create unique index if not exists ig_edit_brief_one_open on flowmerce.ig_edit_brief (post_id) where state in ('queued', 'running');
create unique index if not exists ig_edit_brief_one_running on flowmerce.ig_edit_brief (place) where state = 'running';
create index if not exists ig_edit_brief_touched on flowmerce.ig_edit_brief (touched_at);

create table if not exists flowmerce.ig_clip_log (
  workspace_id  uuid not null references flowmerce.workspace (id),
  hash          text not null check (length(hash) between 16 and 128),
  seconds       numeric(9, 3) not null check (seconds > 0),
  seen          jsonb not null check (jsonb_typeof(seen) = 'object'),
  moments       jsonb not null check (jsonb_typeof(moments) = 'array'),
  avoid         jsonb not null check (jsonb_typeof(avoid) = 'array'),
  looked        boolean not null default false,
  updated_at    timestamptz not null default now(),
  primary key (workspace_id, hash)
);
comment on table flowmerce.ig_clip_log is
  'Flowmerce Instagram: what is known about a raw clip, by Dropbox''s fingerprint of the file. avoid = stretches with a '
  'face, a possible child or papers, never used in a brief; looked = its key moments were looked at closely.';

alter table flowmerce.ig_edit_brief enable row level security;
alter table flowmerce.ig_clip_log enable row level security;
revoke all on flowmerce.ig_edit_brief, flowmerce.ig_clip_log from public, anon, authenticated;
grant select, insert, update on flowmerce.ig_edit_brief, flowmerce.ig_clip_log to service_role;

notify pgrst, 'reload schema';

commit;

-- Check after running (changes nothing):
--   select count(*) as briefs from flowmerce.ig_edit_brief;    -- 0
--   select count(*) as clips from flowmerce.ig_clip_log;       -- 0
