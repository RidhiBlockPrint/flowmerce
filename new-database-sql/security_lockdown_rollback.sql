-- =====================================================================================
-- Flowmerce · new database · UNDO security_lockdown.sql
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. One transaction: all or nothing.
--
-- Puts back exactly the rights these objects had on 30 Nov 2026 (read from the live database before the fix):
--   * the 17 functions: EXECUTE for anon and authenticated again (granted by name, as before; PUBLIC had none);
--   * the 7 views: owner's rights again (security_invoker removed, as it was never set), and anon and
--     authenticated get SELECT, INSERT, UPDATE and DELETE back, as before.
-- The service key and flowmerce_server were never changed by the fix, so nothing is needed for them.
-- WARNING: this re-opens gap 4 (the public key can call these functions and use these views again).
-- =====================================================================================

begin;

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
  flowmerce.accept_invites(uuid, text),
  flowmerce.set_team_mark(uuid, text, text, text),
  flowmerce.approve_action(uuid, text, text, text),
  flowmerce.action_ready(uuid),
  flowmerce.audit_row(),
  flowmerce.on_auth_user_change(),
  flowmerce.on_invite_insert(),
  flowmerce.sync_runs_insert()
to anon, authenticated;

alter view flowmerce.erp_order_link          reset (security_invoker);
alter view flowmerce.erp_sku_link            reset (security_invoker);
alter view flowmerce.erp_mcf_notes           reset (security_invoker);
alter view flowmerce.erp_amazon_stock        reset (security_invoker);
alter view flowmerce.erp_sellora_sales_daily reset (security_invoker);
alter view flowmerce.variant_cost            reset (security_invoker);
alter view flowmerce.ai_daily_spend          reset (security_invoker);
grant select, insert, update, delete on
  flowmerce.erp_order_link, flowmerce.erp_sku_link, flowmerce.erp_mcf_notes, flowmerce.erp_amazon_stock,
  flowmerce.erp_sellora_sales_daily, flowmerce.variant_cost, flowmerce.ai_daily_spend
to anon, authenticated;

notify pgrst, 'reload schema';

commit;

select count(*) filter (where has_function_privilege('anon', p.oid, 'execute')) as "functions the public key can call again"
from pg_proc p
where p.pronamespace = 'flowmerce'::regnamespace and p.prosecdef;
