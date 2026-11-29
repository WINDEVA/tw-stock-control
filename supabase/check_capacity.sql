-- Read-only capacity check. Run in Supabase SQL Editor.
select pg_size_pretty(pg_database_size(current_database())) as database_size,
       pg_database_size(current_database()) as database_bytes;
select relname as table_name, n_live_tup as estimated_rows,
       pg_size_pretty(pg_total_relation_size(relid)) as total_size,
       pg_total_relation_size(relid) as total_bytes
from pg_stat_user_tables
where schemaname='public'
order by pg_total_relation_size(relid) desc;
