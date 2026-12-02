-- 119: AFTN numbers from the Amazon MCF sheet, so Shipping can track TikTok Shop parcels.
-- Safe to run more than once. Adds one small table; changes no other table, no view and no data.
--
-- TikTok Shop orders that Amazon ships through MCF reach Shopify with only Amazon's AFTN number (AFTN + digits),
-- while the MCF sheet lists them under TikTok's order number and the carrier's tracking number. When the sheet has an
-- "AFTN" column, Flowmerce's daily copy (mcf_sync.py) stores AFTN -> MCF id + parcel here, and the Shipping board reads
-- the parcel's Amazon status through it. Until this runs, the copy skips the AFTN numbers and everything else works.
-- No personal data: an Amazon reference number and the MCF id only.

create table if not exists ops.amazon_mcf_aftn (
  aftn         text primary key check (aftn ~ '^AFTN[0-9]+$'),   -- Amazon fulfillment tracking number, upper case
  sfo_id       text not null,                                    -- MCF id (ops.amazon_mcf_sheet.sfo_id)
  package_key  text not null default '',                         -- Parcel ('' until Amazon packs it)
  store        text references ops.stores(id),
  synced_at    timestamptz not null default now()                -- the last copy that saw it in the sheet
);

create index if not exists amazon_mcf_aftn_parcel on ops.amazon_mcf_aftn (sfo_id, package_key);

alter table ops.amazon_mcf_aftn enable row level security;
revoke all on ops.amazon_mcf_aftn from public, anon, authenticated;
grant select, insert, update, delete on ops.amazon_mcf_aftn to service_role;
do $$ begin
  if exists (select 1 from pg_roles where rolname = 'flowmerce_app') then
    execute 'grant select on ops.amazon_mcf_aftn to flowmerce_app';
  end if;
end $$;

notify pgrst, 'reload schema';
