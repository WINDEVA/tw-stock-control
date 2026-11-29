-- V1.1.2: separate borrowed-share short-sale balances from securities lending.
begin;
create table if not exists public.sbl_short_daily (
  symbol text not null references public.stocks(symbol),
  trading_date date not null,
  previous_balance_shares bigint not null check(previous_balance_shares>=0),
  sold_shares bigint not null check(sold_shares>=0),
  returned_shares bigint not null check(returned_shares>=0),
  adjustment_shares bigint not null,
  balance_shares bigint not null check(balance_shares>=0),
  source_url text not null,
  retrieved_at timestamptz not null default now(),
  primary key(symbol,trading_date),
  check(balance_shares=previous_balance_shares+sold_shares-returned_shares+adjustment_shares)
);
alter table public.sbl_short_daily enable row level security;
revoke all on public.sbl_short_daily from public, anon, authenticated;
grant select on public.sbl_short_daily to anon, authenticated;
grant select,insert,update,delete on public.sbl_short_daily to service_role;
drop policy if exists market_read on public.sbl_short_daily;
create policy market_read on public.sbl_short_daily for select to anon, authenticated using (true);
commit;
select tablename, rowsecurity from pg_tables where schemaname='public' and tablename='sbl_short_daily';
