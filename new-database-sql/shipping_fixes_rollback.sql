-- =====================================================================================
-- Flowmerce · new database · UNDO shipping_fixes.sql
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. One transaction: all or nothing.
--
--   * drops flowmerce.flow_board
--   * puts flowmerce.tracking_scans and flowmerce.sync_runs back exactly as saved by shipping_fixes.sql
--     (definition, options, grants, owner, comment and any triggers)
--   * drops the column flowmerce.sync_run.rows_failed (any counts written to it since are lost)
--   * drops the backup schema fm_backup
--
-- Stops without changing anything if the backup is missing, or if another view has since been built on
-- tracking_scans or sync_runs (those would have to be dropped first: the error names them).
-- After running: set SHIPPING_SCHEMA back (or remove the line) in Flowmerce/.env and restart Flowmerce.
-- =====================================================================================

begin;

drop view if exists flowmerce.flow_board;

do $$
declare
  v     record;
  a     record;
  t     text;
  deps  text;
begin
  if to_regclass('fm_backup.view_defs') is null or not exists (select 1 from fm_backup.view_defs) then
    raise exception 'No backup found (fm_backup.view_defs). Nothing was changed.';
  end if;

  for v in select * from fm_backup.view_defs order by view_name loop
    select string_agg(distinct r.ev_class::regclass::text, ', ') into deps
    from pg_depend d join pg_rewrite r on r.oid = d.objid
    where d.refobjid = v.view_name::regclass and r.ev_class <> v.view_name::regclass;
    if deps is not null then
      raise exception '% is used by: %. Nothing was changed.', v.view_name, deps;
    end if;

    execute format('drop view %s', v.view_name);
    execute format('create view %s%s as %s', v.view_name,
                   coalesce(' with (' || array_to_string(v.reloptions, ', ') || ')', ''), v.definition);
    execute format('alter view %s owner to %I', v.view_name, v.owner_name);
    -- a re-created view picks up the schema's default grants (which may include anon): remove them all,
    -- then give back exactly the saved ones
    execute format('revoke all on %s from public', v.view_name);
    for a in select distinct x.grantee from pg_class c, aclexplode(c.relacl) x
             where c.oid = v.view_name::regclass and x.grantee not in (0, c.relowner) loop
      execute format('revoke all on %s from %I', v.view_name, pg_get_userbyid(a.grantee));
    end loop;
    for a in select x.grantee, x.privilege_type from aclexplode(coalesce(v.acl, '{}'::aclitem[])) x loop
      execute format('grant %s on %s to %s', a.privilege_type, v.view_name,
                     case when a.grantee = 0 then 'public' else quote_ident(pg_get_userbyid(a.grantee)) end);
    end loop;
    if v.comment is not null then
      execute format('comment on view %s is %L', v.view_name, v.comment);
    end if;
    foreach t in array v.triggers loop
      execute t;
    end loop;
  end loop;
end
$$;

alter table flowmerce.sync_run drop column if exists rows_failed;

drop schema fm_backup cascade;

notify pgrst, 'reload schema';

commit;

select 'shipping fixes undone' as result;
