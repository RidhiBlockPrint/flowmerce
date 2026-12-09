-- =====================================================================================
-- Flowmerce · new database · "Not checked" clears a parcel's team mark again
-- Run in Supabase → SQL Editor (project ERP): paste the WHOLE file, press Run. One transaction: all or nothing.
-- Undo: team_mark_clear_rollback.sql
--
-- The fault (found 5 Dec 2026): flowmerce.set_team_mark kept the old mark whenever the new one was empty
-- (mark = coalesce(new, old)), so choosing "Not checked" in the order panel never removed a mark.
--
-- The fix, one rule:
--   * a mark, or no mark AND no note  → the parcel's mark becomes exactly that (no mark = cleared);
--   * a note with no mark             → only the note is saved, the mark stays (as before).
-- The order's history line says "Team mark: cleared" for a clear (it said "note").
--
-- Nothing else changes: same name, arguments, owner, security definer, search path and permission check, and the
-- same rights (CREATE OR REPLACE keeps the EXECUTE grants). No table or data is changed; marks already set stay.
-- =====================================================================================

begin;

create or replace function flowmerce.set_team_mark(p_tracking_id uuid, p_mark text, p_note text, p_by text)
 returns jsonb
 language plpgsql
 security definer
 set search_path to ''
as $function$
declare t flowmerce.tracking; o_id uuid; note_only boolean := p_mark is null and p_note is not null;
begin
  select * into t from flowmerce.tracking where id = p_tracking_id;
  if not found then raise exception 'Unknown shipment.' using errcode = 'P0002'; end if;
  if flowmerce.me() is not null and not (flowmerce.can_see_store(t.workspace_id, t.store_id) and flowmerce.can_edit(t.workspace_id)) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  perform set_config('flowmerce.actor', coalesce(p_by, 'app'), true);
  insert into flowmerce.team_mark (tracking_id, workspace_id, store_id, mark, note, marked_by, marked_at)
  values (t.id, t.workspace_id, t.store_id, p_mark, left(p_note, 1000), left(coalesce(p_by, 'app'), 120), now())
  on conflict (tracking_id) do update
    set mark = case when note_only then flowmerce.team_mark.mark else excluded.mark end,
        note = coalesce(excluded.note, flowmerce.team_mark.note),
        marked_by = excluded.marked_by, marked_at = now();
  select sh.order_id into o_id from flowmerce.shipment sh where sh.id = t.shipment_id;
  insert into flowmerce.order_event (workspace_id, store_id, order_id, shipment_id, type, by, title, data)
  values (t.workspace_id, t.store_id, o_id, t.shipment_id, 'mark', left(coalesce(p_by, 'app'), 120),
          'Team mark: ' || coalesce(p_mark, case when note_only then 'note' else 'cleared' end),
          jsonb_build_object('tracking_id', t.id, 'tracking_number', t.tracking_number, 'mark', p_mark, 'note', p_note));
  return (select to_jsonb(x) from (
            select tm.tracking_id, tm.mark as team_mark, tm.note as team_note, tm.marked_by as team_mark_by, tm.marked_at as team_mark_at
            from flowmerce.team_mark tm where tm.tracking_id = t.id) x);
end $function$;

commit;

-- Check after running (should say true):
-- select position('note_only' in prosrc) > 0 as fixed
--   from pg_proc p join pg_namespace n on n.oid = p.pronamespace
--  where n.nspname = 'flowmerce' and p.proname = 'set_team_mark';
