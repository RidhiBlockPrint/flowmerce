-- =====================================================================================
-- Flowmerce · new database · Instagram, a creator's private address link (part 2 of the gift go-live)
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
--
-- Owner, 22 Dec 2026 (plan approved: Flowmerce/docs/plans/instagram-gift-go-live.md, 2.2 and 4.4; "build part 2").
-- Needs instagram_creator_work.sql first. Adds ONE NEW table and changes nothing that exists:
--   ig_gift_address   the one address link a gift round can have at a time. A new link replaces the row, and with it any
--                     address already received.
--     fingerprint     SHA-256 of the link's secret. The secret itself is never stored, so the link cannot be rebuilt.
--     expires_at      a link not used by then stops working (14 days).
--     used_at         when the creator sent their address; the link stops working then.
--     secret          that address, ENCRYPTED by the server (GIFT_ADDRESS_KEY, kept only in the server's .env). Nothing
--                     in this database can read it.
-- A row is deleted when Amazon has a gift for the round, when the creator is forgotten, when an unused link runs out, or
-- 30 days after the address came in.
-- Run it BEFORE switching INSTAGRAM_GIFT_ADDRESS_LINK on.
-- Written 2026-12-22. Undo: instagram_gift_address_rollback.sql
-- =====================================================================================

begin;

create table if not exists flowmerce.ig_gift_address (
  collab_id    uuid primary key references flowmerce.ig_collab (id) on delete cascade,
  fingerprint  text not null unique check (fingerprint ~ '^[0-9a-f]{64}$'),
  expires_at   timestamptz not null,
  used_at      timestamptz,
  secret       text,
  created_by   text,
  created_at   timestamptz not null default now(),
  check ((used_at is null) = (secret is null))
);
comment on table flowmerce.ig_gift_address is
  'Flowmerce Instagram: a gift round''s private address link (only the SHA-256 of its secret) and the address the creator '
  'sent with it, encrypted by the server. Deleted when Amazon has the gift, on Forget, when unused past expires_at, or 30 '
  'days after used_at.';

alter table flowmerce.ig_gift_address enable row level security;
revoke all on flowmerce.ig_gift_address from public, anon, authenticated;
grant select, insert, update, delete on flowmerce.ig_gift_address to service_role;

notify pgrst, 'reload schema';

commit;

-- Check after running (changes nothing):
--   select count(*) as links, count(used_at) as received from flowmerce.ig_gift_address;   -- 0, 0
