-- =====================================================================================
-- Flowmerce · new database · UNDO instagram_gift_go_live.sql
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. One transaction: all or nothing.
--
-- Removes the parcel view, every held (encrypted) address, and the columns of real gift orders, so the RECORD of real
-- gifts (fee, who sent it, state) is lost. Gifts already at Amazon are not touched and still arrive: look them up in
-- Seller Central by their number. It STOPS, changing nothing, while real gift orders exist: see step 3.
--
-- Before running it:
--   1. Switch INSTAGRAM_GIFT_SEND and INSTAGRAM_GIFT_AMAZON off.
--   2. Back up: select * from flowmerce.ig_gift_order; (copy the rows out).
--   3. Real gifts, if any (run alone, it changes nothing):
--        select order_ref, state, posted_at from flowmerce.ig_gift_order where mode = 'live';
--      Only once they are backed up and the owner agrees: delete from flowmerce.ig_gift_order where mode = 'live';
-- =====================================================================================

begin;

do $$ begin
  if exists (select 1 from flowmerce.ig_gift_order where mode = 'live') then
    raise exception 'Real gift orders exist: back them up first (step 3 at the top of this file). Nothing was changed.';
  end if;
end $$;

drop view if exists flowmerce.ig_gift_parcel;
drop table if exists flowmerce.ig_gift_held;
drop index if exists flowmerce.ig_gift_order_open;
alter table flowmerce.ig_gift_order
  drop column if exists fee_cents, drop column if exists currency, drop column if exists arrive_from,
  drop column if exists arrive_by, drop column if exists sent_by, drop column if exists claimed_at,
  drop column if exists posted_at, drop column if exists accepted_at, drop column if exists reason,
  drop column if exists filled_sent_on;
alter table flowmerce.ig_gift_order drop constraint if exists ig_gift_order_mode_check;
alter table flowmerce.ig_gift_order add constraint ig_gift_order_mode_check check (mode in ('test'));
alter table flowmerce.ig_gift_order drop constraint if exists ig_gift_order_state_check;
alter table flowmerce.ig_gift_order add constraint ig_gift_order_state_check check (state in ('test', 'cancelled'));

notify pgrst, 'reload schema';

commit;
