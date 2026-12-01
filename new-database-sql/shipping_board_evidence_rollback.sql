-- =====================================================================================
-- Flowmerce · new database · UNDO shipping_board_evidence.sql
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. One transaction: all or nothing.
--
-- Puts flowmerce.flow_board back exactly as it was before shipping_board_evidence.sql, from the copy that file
-- saved in fm_backup.view_defs. Stops with an error (changing nothing) if that copy is not there.
-- The board then reads Shopify's data the earlier way again (see that file for what that means).
-- =====================================================================================

begin;

do $$
declare
  b fm_backup.view_defs;
begin
  select * into b from fm_backup.view_defs where view_name = 'flowmerce.flow_board before shipping_board_evidence';
  if b.view_name is null then
    raise exception 'No saved copy of flowmerce.flow_board was found, so nothing was changed.';
  end if;
  execute format('create or replace view flowmerce.flow_board%s as %s',
                 coalesce(' with (' || array_to_string(b.reloptions, ', ') || ')', ''), b.definition);
  if b.comment is not null then
    execute format('comment on view flowmerce.flow_board is %L', b.comment);
  end if;
end
$$;

revoke all on flowmerce.flow_board from public, anon, authenticated;
grant select on flowmerce.flow_board to service_role;

notify pgrst, 'reload schema';

commit;

select pg_get_viewdef('flowmerce.flow_board'::regclass, true) like '%fd.delivered_at%' as "new rules still there";
