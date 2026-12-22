-- =====================================================================================
-- Flowmerce · new database · Creative Strategist > what happens in an ad's video
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
--
-- Owner, 22 Dec 2026 (redesign step 4, part A; docs/plans/creative-material.md). One NEW table; no existing row is
-- read or changed:
--   creative_video   one row per ad creative whose finished video a person chose in Dropbox: the file and its fingerprint,
--                    the notes Google Gemini made of it (shots, words on screen, voice, music), who checked them, and what
--                    each reading cost. The video itself stays in Dropbox.
-- Until this file is run the box says that notes cannot be kept, and nothing is sent to Google.
-- Security as for the other creative_* tables: row level security on, the server (service_role) only.
--
-- Written 2026-12-22. Run on 2026-12-22 (owner). Undo: creative_video_details_rollback.sql
-- =====================================================================================

begin;

create table if not exists flowmerce.creative_video (
  id            uuid primary key default gen_random_uuid(),
  workspace_id  uuid not null references flowmerce.workspace (id),
  store_id      uuid not null references flowmerce.store (id),
  ad_id         text not null check (ad_id ~ '^[0-9]{1,30}$'),               -- ads_ad.external_id; copies of the ad share the row
  file_path     text not null check (length(file_path) between 2 and 1000),
  file_name     text not null check (length(file_name) between 1 and 300),
  file_size     bigint not null check (file_size > 0),
  file_hash     text not null check (length(file_hash) between 16 and 128),   -- Dropbox's fingerprint: a replaced file is noticed
  seconds       numeric(9, 3) check (seconds is null or seconds > 0),
  state         text not null default 'file' check (state in ('file', 'reading', 'ready', 'failed')),
  details       jsonb check (details is null or jsonb_typeof(details) = 'object'),
  error         text check (error is null or length(error) <= 400),
  calls         jsonb not null default '[]' check (jsonb_typeof(calls) = 'array'),   -- [{at, usd, answered}]: the weekly limit counts these
  chosen_by     text not null default '' check (length(chosen_by) <= 200),
  checked_by    text check (checked_by is null or length(checked_by) <= 200),
  checked_at    timestamptz,
  created_at    timestamptz not null default now(),
  updated_at    timestamptz not null default now(),
  constraint creative_video_one_per_ad unique (store_id, ad_id),
  constraint creative_video_ready_has_notes check (state <> 'ready' or details is not null)
);
create index if not exists creative_video_updated on flowmerce.creative_video (updated_at desc);
comment on table flowmerce.creative_video is
  'Flowmerce Creative Strategist: the finished video of an ad (in Dropbox) and what happens in it, shot by shot.';

alter table flowmerce.creative_video enable row level security;
revoke all on flowmerce.creative_video from public, anon, authenticated;
grant select, insert, update on flowmerce.creative_video to service_role;

notify pgrst, 'reload schema';

commit;

-- ---------------------------------------------------------------- report: what is there now
select table_name as "table", count(*) as "columns"
from information_schema.columns
where table_schema = 'flowmerce' and table_name = 'creative_video'
group by table_name;
