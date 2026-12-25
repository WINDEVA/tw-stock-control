-- DRAFT ONLY: reviewed separately from any production migration.
-- PostgreSQL 17, fresh isolated acceptance required. No application data DML.
-- Only application-owned public tables and postgres creator's public defaults.
BEGIN;
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '60s';

DO $preflight$
DECLARE
  market text[] := ARRAY['stocks', 'stock_daily', 'market_daily', 'fundamentals', 'institutional_flows', 'margin_short', 'shareholder_weekly', 'etf_holdings', 'sbl_short_daily', 'news_events', 'price_levels'];
  private_tables text[] := ARRAY['watchlist', 'trade_plans', 'trade_reviews'];
  tab text;
  rel oid;
  priv text;
BEGIN
  IF current_setting('server_version_num')::int NOT BETWEEN 170000 AND 179999
     OR current_user <> 'postgres' THEN
    RAISE EXCEPTION 'Expected PostgreSQL 17 and application creator';
  END IF;
  FOREACH tab IN ARRAY (market || private_tables) LOOP
    rel := to_regclass(format('public.%I', tab));
    IF rel IS NULL OR NOT EXISTS (
      SELECT 1 FROM pg_class c
      WHERE c.oid = rel AND c.relkind = 'r' AND c.relrowsecurity
        AND pg_get_userbyid(c.relowner) = 'postgres'
    ) THEN
      RAISE EXCEPTION 'Target relation missing, different owner, or RLS not enabled';
    END IF;
    IF tab = ANY(market) THEN
      FOREACH priv IN ARRAY ARRAY['SELECT','INSERT','UPDATE'] LOOP
        IF NOT has_table_privilege('service_role', rel, priv) THEN
          RAISE EXCEPTION 'Expected ingest privilege missing; no expansion';
        END IF;
      END LOOP;
      IF NOT has_table_privilege('anon', rel, 'SELECT')
         OR NOT has_table_privilege('authenticated', rel, 'SELECT') THEN
        RAISE EXCEPTION 'Expected market read access missing';
      END IF;
    ELSE
      IF has_table_privilege('anon', rel, 'SELECT') THEN
        RAISE EXCEPTION 'Unexpected anonymous personal-table access';
      END IF;
      FOREACH priv IN ARRAY ARRAY['SELECT','INSERT','UPDATE','DELETE'] LOOP
        IF NOT has_table_privilege('authenticated', rel, priv)
           OR has_table_privilege('service_role', rel, priv) THEN
          RAISE EXCEPTION 'Unexpected personal-table role contract';
        END IF;
      END LOOP;
    END IF;
  END LOOP;
  -- A schema-scoped REVOKE cannot cancel global default grants.
  -- Fail before changes if unexpected global default extras reach app roles.
  IF EXISTS (
    SELECT 1 FROM pg_default_acl d
    CROSS JOIN LATERAL aclexplode(d.defaclacl) a
    CROSS JOIN pg_roles r
    WHERE d.defaclrole = 'postgres'::regrole AND d.defaclnamespace = 0
      AND d.defaclobjtype = 'r' AND r.rolname IN ('anon','authenticated','service_role')
      AND a.privilege_type IN ('DELETE','TRUNCATE','REFERENCES','TRIGGER','MAINTAIN')
      AND CASE WHEN a.grantee = 0 THEN true
               ELSE pg_has_role(r.oid, a.grantee, 'USAGE') END
  ) THEN
    RAISE EXCEPTION 'Global defaults require separate scope approval';
  END IF;
END
$preflight$;

REVOKE DELETE, TRUNCATE, REFERENCES, TRIGGER, MAINTAIN
ON TABLE public.stocks, public.stock_daily, public.market_daily, public.fundamentals, public.institutional_flows, public.margin_short, public.shareholder_weekly, public.etf_holdings, public.sbl_short_daily, public.news_events, public.price_levels
FROM service_role RESTRICT;

REVOKE TRUNCATE, REFERENCES, TRIGGER, MAINTAIN
ON TABLE public.watchlist, public.trade_plans, public.trade_reviews
FROM service_role RESTRICT;

ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public
REVOKE DELETE, TRUNCATE, REFERENCES, TRIGGER, MAINTAIN
ON TABLES FROM anon, authenticated, service_role RESTRICT;

DO $verify$
DECLARE
  market text[] := ARRAY['stocks', 'stock_daily', 'market_daily', 'fundamentals', 'institutional_flows', 'margin_short', 'shareholder_weekly', 'etf_holdings', 'sbl_short_daily', 'news_events', 'price_levels'];
  private_tables text[] := ARRAY['watchlist', 'trade_plans', 'trade_reviews'];
  tab text;
  rel oid;
  priv text;
BEGIN
  FOREACH tab IN ARRAY (market || private_tables) LOOP
    rel := to_regclass(format('public.%I', tab));
    IF NOT EXISTS (SELECT 1 FROM pg_class WHERE oid = rel AND relrowsecurity) THEN
      RAISE EXCEPTION 'RLS postcondition failed';
    END IF;
    FOREACH priv IN ARRAY ARRAY['TRUNCATE','REFERENCES','TRIGGER','MAINTAIN','DELETE'] LOOP
      IF has_table_privilege('service_role', rel, priv) THEN
        RAISE EXCEPTION 'Effective forbidden privilege remains';
      END IF;
    END LOOP;
    IF tab = ANY(market) THEN
      FOREACH priv IN ARRAY ARRAY['SELECT','INSERT','UPDATE'] LOOP
        IF NOT has_table_privilege('service_role', rel, priv) THEN
          RAISE EXCEPTION 'Ingest privilege postcondition failed';
        END IF;
      END LOOP;
      IF NOT has_table_privilege('anon', rel, 'SELECT')
         OR NOT has_table_privilege('authenticated', rel, 'SELECT') THEN
        RAISE EXCEPTION 'Market read postcondition failed';
      END IF;
    ELSE
      IF has_table_privilege('anon', rel, 'SELECT') THEN
        RAISE EXCEPTION 'Personal anonymous postcondition failed';
      END IF;
      FOREACH priv IN ARRAY ARRAY['SELECT','INSERT','UPDATE','DELETE'] LOOP
        IF NOT has_table_privilege('authenticated', rel, priv)
           OR has_table_privilege('service_role', rel, priv) THEN
          RAISE EXCEPTION 'Personal role postcondition failed';
        END IF;
      END LOOP;
    END IF;
  END LOOP;
  -- Verify effective extras in the postgres/public creator scope; do not
  -- mutate platform-managed creators, other schemas, or global defaults.
  IF EXISTS (
    SELECT 1 FROM pg_default_acl d
    CROSS JOIN LATERAL aclexplode(d.defaclacl) a
    CROSS JOIN pg_roles r
    WHERE d.defaclrole = 'postgres'::regrole
      AND d.defaclnamespace IN (0, 'public'::regnamespace)
      AND d.defaclobjtype = 'r' AND r.rolname IN ('anon','authenticated','service_role')
      AND a.privilege_type IN ('DELETE','TRUNCATE','REFERENCES','TRIGGER','MAINTAIN')
      AND CASE WHEN a.grantee = 0 THEN true
               ELSE pg_has_role(r.oid, a.grantee, 'USAGE') END
  ) THEN
    RAISE EXCEPTION 'Effective forbidden application default remains';
  END IF;
END
$verify$;

-- This draft has no runtime verification. Deliberately rollback even if the
-- isolated preconditions pass; an approved deployable migration must be
-- generated separately after real isolated PostgreSQL role/ACL tests.
ROLLBACK;
