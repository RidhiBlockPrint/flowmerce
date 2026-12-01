-- =====================================================================================
-- Flowmerce · new database · security fix (MIGRATION_PLAN.md, gap 4)
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
--
-- Why: the project's public key (the "anon" / publishable key, which is meant to be safe to expose) could
--   (a) call 17 functions in schema flowmerce that run with the owner's full rights (SECURITY DEFINER), among them
--       ingest_shopify_orders (insert orders), job_start / job_finish (fake sync runs), webhook_keep, set_team_mark,
--       accept_invites (accept anyone's invite), refresh_from_tracker;
--   (b) read, insert, update and delete through 7 views that run with the owner's rights and so skip row security:
--       erp_order_link, erp_sku_link, erp_mcf_notes, erp_amazon_stock, erp_sellora_sales_daily (they show ERP data
--       from schemas sales, core, planning, sellora), variant_cost, ai_daily_spend.
--   Signed-in users of any app on this project (the "authenticated" role) could do the same.
--
-- Checked before writing (30 Nov 2026, last 24 h of API logs): every call to these functions and views used the
-- SECRET service key: the shared Shopify sync (~12,000 calls: ingest_shopify_orders, webhook_*, store_app_ok,
-- job_start, job_finish) and Flowmerce (set_team_mark, erp_mcf_notes). None used the public key or a signed-in
-- user. The service key keeps every right it has today, so neither the sync nor Flowmerce changes.
--
-- What it does, in one transaction (if any step fails, nothing at all is changed):
--   0. stops with an error, changing nothing, if the service key could not read what the 7 views read;
--   1. 10 functions that write data and do not check who calls: service key only;
--   2. 3 functions that check the caller themselves (set_team_mark, approve_action, action_ready): no public key;
--      signed-in users and the service key keep them;
--   3. 4 trigger functions: nobody calls them directly any more (the triggers still fire as before);
--   4. the 7 views run with the reader's own rights (security_invoker) and the public key and signed-in users can no
--      longer use them. The service key reads them exactly as before (it may read every table underneath and is not
--      bound by row security); the role flowmerce_server keeps its grant (it cannot log in; nothing uses it).
-- NOT changed: the 7 row-security helpers (is_member, is_admin, can_edit, can_see_store, can_see_costs, member_role,
--   write_allowed): about 100 table policies call them. No table, no data, no function body, nothing outside
--   schema flowmerce.
-- Written 2026-11-30. Undo: security_lockdown_rollback.sql
-- =====================================================================================

begin;

-- ---------------------------------------------------------------- 0. the service key must keep reading the views
do $$
declare
  missing text;
begin
  select string_agg(distinct t.oid::regclass::text, ', ') into missing
  from pg_class v
  join pg_rewrite r on r.ev_class = v.oid
  join pg_depend d on d.objid = r.oid and d.classid = 'pg_rewrite'::regclass and d.refclassid = 'pg_class'::regclass
  join pg_class t on t.oid = d.refobjid and t.oid <> v.oid
  where v.oid in ('flowmerce.erp_order_link'::regclass, 'flowmerce.erp_sku_link'::regclass,
                  'flowmerce.erp_mcf_notes'::regclass, 'flowmerce.erp_amazon_stock'::regclass,
                  'flowmerce.erp_sellora_sales_daily'::regclass, 'flowmerce.variant_cost'::regclass,
                  'flowmerce.ai_daily_spend'::regclass)
    and not (has_schema_privilege('service_role', t.relnamespace, 'usage')
             and has_table_privilege('service_role', t.oid, 'select'));
  if missing is not null then
    raise exception 'The service key cannot read %, so the views were not changed (nothing was).', missing;
  end if;
end
$$;

-- ---------------------------------------------------------------- 1. write data, no caller check: service key only
revoke execute on function
  flowmerce.ingest_shopify_orders(text, jsonb, uuid),
  flowmerce.job_start(text, text, text, text, text),
  flowmerce.job_finish(uuid, uuid, text, text, jsonb, integer, integer, integer, text),
  flowmerce.refresh_from_tracker(),
  flowmerce.store_app_ok(text),
  flowmerce.store_app_uninstalled(text),
  flowmerce.webhook_keep(text, text, text, text, jsonb, jsonb),
  flowmerce.webhook_done(bigint, text),
  flowmerce.webhook_subscription_save(text, text, text, text, text),
  flowmerce.accept_invites(uuid, text)
from public, anon, authenticated;
grant execute on function
  flowmerce.ingest_shopify_orders(text, jsonb, uuid),
  flowmerce.job_start(text, text, text, text, text),
  flowmerce.job_finish(uuid, uuid, text, text, jsonb, integer, integer, integer, text),
  flowmerce.refresh_from_tracker(),
  flowmerce.store_app_ok(text),
  flowmerce.store_app_uninstalled(text),
  flowmerce.webhook_keep(text, text, text, text, jsonb, jsonb),
  flowmerce.webhook_done(bigint, text),
  flowmerce.webhook_subscription_save(text, text, text, text, text),
  flowmerce.accept_invites(uuid, text)
to service_role;

-- ---------------------------------------------------------------- 2. check the caller themselves: no public key
revoke execute on function
  flowmerce.set_team_mark(uuid, text, text, text),
  flowmerce.approve_action(uuid, text, text, text),
  flowmerce.action_ready(uuid)
from public, anon;
grant execute on function
  flowmerce.set_team_mark(uuid, text, text, text),
  flowmerce.approve_action(uuid, text, text, text),
  flowmerce.action_ready(uuid)
to authenticated, service_role;

-- ---------------------------------------------------------------- 3. trigger functions: no direct calls
-- A trigger fires whatever the caller's rights on its function; only calling the function directly is stopped.
revoke execute on function
  flowmerce.audit_row(),
  flowmerce.on_auth_user_change(),
  flowmerce.on_invite_insert(),
  flowmerce.sync_runs_insert()
from public, anon, authenticated;

-- ---------------------------------------------------------------- 4. the 7 views: reader's rights, no public key
alter view flowmerce.erp_order_link          set (security_invoker = true);
alter view flowmerce.erp_sku_link            set (security_invoker = true);
alter view flowmerce.erp_mcf_notes           set (security_invoker = true);
alter view flowmerce.erp_amazon_stock        set (security_invoker = true);
alter view flowmerce.erp_sellora_sales_daily set (security_invoker = true);
alter view flowmerce.variant_cost            set (security_invoker = true);
alter view flowmerce.ai_daily_spend          set (security_invoker = true);
revoke all on
  flowmerce.erp_order_link, flowmerce.erp_sku_link, flowmerce.erp_mcf_notes, flowmerce.erp_amazon_stock,
  flowmerce.erp_sellora_sales_daily, flowmerce.variant_cost, flowmerce.ai_daily_spend
from public, anon, authenticated;

notify pgrst, 'reload schema';

commit;

-- ---------------------------------------------------------------- report: who can use each object now
select 'function' as kind, p.oid::regprocedure::text as object,
       has_function_privilege('anon', p.oid, 'execute') as public_key,
       has_function_privilege('authenticated', p.oid, 'execute') as signed_in,
       has_function_privilege('service_role', p.oid, 'execute') as service_key
from pg_proc p
where p.pronamespace = 'flowmerce'::regnamespace and p.prosecdef
union all
select 'view', c.oid::regclass::text,
       has_table_privilege('anon', c.oid, 'select'),
       has_table_privilege('authenticated', c.oid, 'select'),
       has_table_privilege('service_role', c.oid, 'select')
from pg_class c
where c.oid in ('flowmerce.erp_order_link'::regclass, 'flowmerce.erp_sku_link'::regclass,
                'flowmerce.erp_mcf_notes'::regclass, 'flowmerce.erp_amazon_stock'::regclass,
                'flowmerce.erp_sellora_sales_daily'::regclass, 'flowmerce.variant_cost'::regclass,
                'flowmerce.ai_daily_spend'::regclass)
order by 1, 2;
