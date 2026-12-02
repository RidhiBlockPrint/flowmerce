-- =====================================================================================
-- flowmerce schema · fixes found in the 30 Nov 2026 check (structure export, no data)
-- NOT RUN. Review, then run once in Supabase -> SQL Editor (as postgres).
-- Safe to run again: every statement replaces or skips what already exists.
-- =====================================================================================

begin;

-- -------------------------------------------------------------------------------------
-- 1. Owner-rights job, webhook and invite functions: only the server may run them.
--    Today anon and every signed-in person can run them, and they check nobody.
--    (Trigger functions keep working: Postgres checks EXECUTE only when the trigger is created.)
-- -------------------------------------------------------------------------------------
revoke execute on function
  flowmerce.ingest_shopify_orders(text, jsonb, uuid),
  flowmerce.webhook_keep(text, text, text, text, jsonb, jsonb),
  flowmerce.webhook_done(bigint, text),
  flowmerce.webhook_subscription_save(text, text, text, text, text),
  flowmerce.store_app_ok(text),
  flowmerce.store_app_uninstalled(text),
  flowmerce.job_start(text, text, text, text, text),
  flowmerce.job_finish(uuid, uuid, text, text, jsonb, integer, integer, integer, text),
  flowmerce.try_lock(uuid, text, integer),
  flowmerce.release_lock(uuid, text, jsonb, boolean),
  flowmerce.purge_raw(integer, integer),
  flowmerce.trim_old_data(integer, integer, integer, integer),
  flowmerce.refresh_from_tracker(),
  flowmerce.accept_invites(uuid, text),
  flowmerce.sync_runs_insert(),
  flowmerce.on_auth_user_change(),
  flowmerce.on_invite_insert(),
  flowmerce.audit_row(),
  flowmerce.apply_scan(),
  flowmerce.action_guard(),
  flowmerce.set_updated_at()
from public, anon, authenticated;

grant execute on function
  flowmerce.ingest_shopify_orders(text, jsonb, uuid),
  flowmerce.webhook_keep(text, text, text, text, jsonb, jsonb),
  flowmerce.webhook_done(bigint, text),
  flowmerce.webhook_subscription_save(text, text, text, text, text),
  flowmerce.store_app_ok(text),
  flowmerce.store_app_uninstalled(text),
  flowmerce.job_start(text, text, text, text, text),
  flowmerce.job_finish(uuid, uuid, text, text, jsonb, integer, integer, integer, text),
  flowmerce.refresh_from_tracker(),
  flowmerce.purge_raw(integer, integer),
  flowmerce.trim_old_data(integer, integer, integer, integer)
to flowmerce_server;

-- The Ads sync functions today run only for service_role. Let the server run them too.
grant execute on function
  flowmerce.ads_begin_sync(uuid),
  flowmerce.ads_end_sync(uuid, boolean, text, boolean, date, integer),
  flowmerce.ads_replace_daily(uuid, date, date, jsonb),
  flowmerce.ads_save_ads(uuid, jsonb),
  flowmerce.ads_save_campaigns(uuid, jsonb),
  flowmerce.ads_save_groups(uuid, jsonb),
  flowmerce.ads_save_lifetime(uuid, timestamptz, jsonb),
  flowmerce.ads_g_replace(uuid, text, date, date, jsonb)
to flowmerce_server;

-- Read helpers the Ads screens call for signed-in people.
grant execute on function
  flowmerce.ads_account_days(uuid, date, date),
  flowmerce.ads_ad_windows(uuid, date, date, date, date),
  flowmerce.ads_g_days(uuid, date, date),
  flowmerce.ads_g_sum(uuid, text, date, date),
  flowmerce.ads_rate_on(uuid, text, date),
  flowmerce.ads_store_days(text, text, date, date, numeric)
to authenticated, flowmerce_server;

-- -------------------------------------------------------------------------------------
-- 2. Tables the server fills: let flowmerce_server write them.
--    It still acts as one member (flowmerce.as_user), so can_see_store() applies.
-- -------------------------------------------------------------------------------------
do $$
declare t text;
begin
  foreach t in array array[
    'ads_account','ads_campaign','ads_group','ads_ad','ads_creative','ads_daily',
    'ads_breakdown_daily','ads_keyword','ads_search_term_daily','ads_google_item_daily','ads_change',
    'mcf_sheet_row','mcf_order','mcf_package','mcf_item',
    'tracking','scan',
    'seo_workflow_run','gsc_page_daily','gsc_page_query_period','ga4_landing_page_daily','ga4_product_daily',
    'ai_job','sync_run']
  loop
    execute format('grant select, insert, update, delete on flowmerce.%I to flowmerce_server', t);
    execute format('drop policy if exists server_write on flowmerce.%I', t);
    execute format($p$create policy server_write on flowmerce.%I for all to flowmerce_server
                     using (flowmerce.can_see_store(workspace_id, store_id))
                     with check (flowmerce.can_see_store(workspace_id, store_id))$p$, t);
  end loop;
end $$;

-- ai_job_event has no store column.
grant select, insert on flowmerce.ai_job_event to flowmerce_server;
drop policy if exists server_write on flowmerce.ai_job_event;
create policy server_write on flowmerce.ai_job_event for insert to flowmerce_server
  with check (flowmerce.is_member(workspace_id));

-- People write their own SEO workflow runs (Flowmerce starts runs from the screen).
drop policy if exists write_team on flowmerce.seo_workflow_run;
create policy write_team on flowmerce.seo_workflow_run for all to authenticated
  using (flowmerce.can_see_store(workspace_id, store_id) and flowmerce.can_edit(workspace_id))
  with check (flowmerce.can_see_store(workspace_id, store_id) and flowmerce.can_edit(workspace_id));

-- -------------------------------------------------------------------------------------
-- 3. Tables with row-level security on but no policy: nobody can use them today.
-- -------------------------------------------------------------------------------------
do $$
declare t text;
begin
  foreach t in array array['ads_action_status','ads_action_history','creative_concept']
  loop
    execute format('drop policy if exists read_own on flowmerce.%I', t);
    execute format('drop policy if exists write_team on flowmerce.%I', t);
    execute format($p$create policy read_own on flowmerce.%I for select to authenticated, flowmerce_server
                     using (flowmerce.can_see_store(workspace_id, store_id))$p$, t);
    execute format($p$create policy write_team on flowmerce.%I for all to authenticated, flowmerce_server
                     using (flowmerce.can_see_store(workspace_id, store_id) and flowmerce.can_edit(workspace_id))
                     with check (flowmerce.can_see_store(workspace_id, store_id) and flowmerce.can_edit(workspace_id))$p$, t);
  end loop;
end $$;

drop policy if exists read_own on flowmerce.ads_google_item_daily;
create policy read_own on flowmerce.ads_google_item_daily for select to authenticated, flowmerce_server
  using (flowmerce.can_see_store(workspace_id, store_id));

-- -------------------------------------------------------------------------------------
-- 4. Team marks: the name comes from the signed-in member, not from the caller.
--    Direct writes to team_mark are closed; marks go through set_team_mark() only.
-- -------------------------------------------------------------------------------------
create or replace function flowmerce.set_team_mark(p_tracking_id uuid, p_mark text, p_note text, p_by text)
 returns jsonb
 language plpgsql
 security definer
 set search_path to ''
as $function$
declare t flowmerce.tracking; o_id uuid; v_by text;
begin
  select * into t from flowmerce.tracking where id = p_tracking_id;
  if not found then raise exception 'Unknown shipment.' using errcode = 'P0002'; end if;
  if flowmerce.me() is null then
    raise exception 'not signed in' using errcode = '42501';
  end if;
  if not (flowmerce.can_see_store(t.workspace_id, t.store_id) and flowmerce.can_edit(t.workspace_id)) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  select left(coalesce(m.display_name, 'member'), 120) into v_by
    from flowmerce.member m where m.workspace_id = t.workspace_id and m.user_id = flowmerce.me();
  perform set_config('flowmerce.actor', v_by, true);
  insert into flowmerce.team_mark (tracking_id, workspace_id, store_id, mark, note, marked_by, marked_at)
  values (t.id, t.workspace_id, t.store_id, p_mark, left(p_note, 1000), v_by, now())
  on conflict (tracking_id) do update
    set mark = coalesce(excluded.mark, flowmerce.team_mark.mark),
        note = coalesce(excluded.note, flowmerce.team_mark.note),
        marked_by = excluded.marked_by, marked_at = now();
  select sh.order_id into o_id from flowmerce.shipment sh where sh.id = t.shipment_id;
  insert into flowmerce.order_event (workspace_id, store_id, order_id, shipment_id, type, by, title, data)
  values (t.workspace_id, t.store_id, o_id, t.shipment_id, 'mark', v_by,
          'Team mark: ' || coalesce(p_mark, 'note'),
          jsonb_build_object('tracking_id', t.id, 'tracking_number', t.tracking_number, 'mark', p_mark, 'note', p_note));
  return (select to_jsonb(x) from (
            select tm.tracking_id, tm.mark as team_mark, tm.note as team_note, tm.marked_by as team_mark_by, tm.marked_at as team_mark_at
            from flowmerce.team_mark tm where tm.tracking_id = t.id) x);
end $function$;

drop policy if exists write_team on flowmerce.team_mark;

-- order_event: whoever writes a row, "by" is the signed-in member.
create or replace function flowmerce.order_event_by()
 returns trigger
 language plpgsql
 security definer
 set search_path to ''
as $function$
begin
  if flowmerce.me() is not null then
    select left(coalesce(m.display_name, 'member'), 120) into new.by
      from flowmerce.member m where m.workspace_id = new.workspace_id and m.user_id = flowmerce.me();
  end if;
  return new;
end $function$;
revoke execute on function flowmerce.order_event_by() from public, anon, authenticated;
drop trigger if exists order_event_by on flowmerce.order_event;
create trigger order_event_by before insert or update on flowmerce.order_event
  for each row execute function flowmerce.order_event_by();

commit;

-- -------------------------------------------------------------------------------------
-- 5. Server sign-in (run separately, AFTER choosing a password; never paste it in chat).
--    me() already expects session_user = 'flowmerce_server' plus flowmerce.as_user.
--    a) Create one Supabase Auth account for the server and a member row for it
--       (role 'editor', all_stores true). Note its auth user id.
--    b) alter role flowmerce_server login password '<set in the SQL Editor>';
--    c) Put the pooler connection string for flowmerce_server in Render as
--       FLOWMERCE_SERVER_DB_URL, and the server account's user id as FLOWMERCE_SERVER_USER_ID.
-- -------------------------------------------------------------------------------------
