-- 14_olap_operations.sql
-- The five classic OLAP operations, one small query each, on the star schema.
-- (CUBE is already shown in 05_olap_queries.sql Q1; this file adds roll-up, drill-down,
--  slice, dice and pivot so each operation has its own named example.)
-- Run:  docker exec -i dw_postgres psql -U dw -d dw -f /sql/14_olap_operations.sql
\pset pager off
SET work_mem = '256MB';
SET jit = off;

\echo '=== OP1 ROLL-UP: fraud amount by region and tier, then rolled up to region, then to the grand total'
-- ROLLUP(region, tier) = GROUP BY (region, tier) + (region) + () in one pass.
-- A NULL in tier means "all tiers of that region"; NULL in both means "all regions".
SELECT COALESCE(b.region, '== ALL REGIONS ==')                    AS region,
       COALESCE(b.tier,  CASE WHEN b.region IS NULL THEN '' ELSE '(all tiers)' END) AS tier,
       COUNT(*) FILTER (WHERE f.is_fraud = 1)                      AS frauds,
       ROUND(COALESCE(SUM(f.amount) FILTER (WHERE f.is_fraud = 1), 0) / 1e6, 2) AS fraud_amount_m
FROM fact_transaction f
JOIN dim_branch b USING (branch_key)
WHERE f.branch_key <> 0
GROUP BY ROLLUP (b.region, b.tier)
ORDER BY b.region NULLS LAST, b.tier NULLS LAST;

\echo '=== OP2 DRILL-DOWN: start at the week level, then open the worst week into days, then the worst day into hours'
\echo '--- level 1: week'
SELECT t.week_start, COUNT(*) FILTER (WHERE f.is_fraud = 1) AS frauds,
       ROUND(COALESCE(SUM(f.amount) FILTER (WHERE f.is_fraud = 1), 0) / 1e6, 2) AS fraud_amount_m
FROM fact_transaction f JOIN dim_time t USING (time_key)
GROUP BY 1 ORDER BY 1;

\echo '--- level 2: days inside the week with the largest fraud amount'
WITH worst_week AS (
    SELECT t.week_start FROM fact_transaction f JOIN dim_time t USING (time_key)
    WHERE f.is_fraud = 1 GROUP BY 1 ORDER BY SUM(f.amount) DESC LIMIT 1)
SELECT t.date, COUNT(*) FILTER (WHERE f.is_fraud = 1) AS frauds,
       ROUND(COALESCE(SUM(f.amount) FILTER (WHERE f.is_fraud = 1), 0) / 1e6, 2) AS fraud_amount_m
FROM fact_transaction f JOIN dim_time t USING (time_key)
WHERE t.week_start = (SELECT week_start FROM worst_week)
GROUP BY 1 ORDER BY 1;

\echo '--- level 3: hours inside the worst day of that same week'
WITH worst_week AS (
    SELECT t.week_start FROM fact_transaction f JOIN dim_time t USING (time_key)
    WHERE f.is_fraud = 1 GROUP BY 1 ORDER BY SUM(f.amount) DESC LIMIT 1),
worst_day AS (
    SELECT t.date FROM fact_transaction f JOIN dim_time t USING (time_key)
    WHERE f.is_fraud = 1 AND t.week_start = (SELECT week_start FROM worst_week)
    GROUP BY 1 ORDER BY SUM(f.amount) DESC LIMIT 1)
SELECT t.date, t.hour_of_day, COUNT(*) AS txns,
       COUNT(*) FILTER (WHERE f.is_fraud = 1) AS frauds,
       ROUND(COALESCE(SUM(f.amount) FILTER (WHERE f.is_fraud = 1), 0) / 1e6, 2) AS fraud_amount_m
FROM fact_transaction f JOIN dim_time t USING (time_key)
WHERE t.date = (SELECT date FROM worst_day)
GROUP BY 1, 2 ORDER BY 2;

\echo '=== OP3 SLICE: fix ONE dimension (type = TRANSFER) and look at the rest (channel)'
SELECT c.channel_name, COUNT(*) AS txns,
       COUNT(*) FILTER (WHERE f.is_fraud = 1) AS frauds,
       ROUND(100.0 * AVG(f.is_fraud), 3) AS fraud_rate_pct
FROM fact_transaction f
JOIN dim_type ty USING (type_key)
JOIN dim_channel c USING (channel_key)
WHERE ty.type_name = 'TRANSFER'
GROUP BY 1 ORDER BY fraud_rate_pct DESC;

\echo '=== OP4 DICE: fix SEVERAL dimensions at once -> a smaller sub-cube'
\echo '    (type in TRANSFER/CASH_OUT) x (channel APP/WEB) x (night hours), split by region'
SELECT b.region, ty.type_name, c.channel_name, COUNT(*) AS txns,
       COUNT(*) FILTER (WHERE f.is_fraud = 1) AS frauds,
       ROUND(100.0 * AVG(f.is_fraud), 3) AS fraud_rate_pct
FROM fact_transaction f
JOIN dim_type ty    USING (type_key)
JOIN dim_channel c  USING (channel_key)
JOIN dim_time t     USING (time_key)
JOIN dim_branch b   USING (branch_key)
WHERE ty.type_name IN ('TRANSFER', 'CASH_OUT')
  AND c.channel_name IN ('APP', 'WEB')
  AND t.period_of_day = 'night'
  AND f.branch_key <> 0
GROUP BY 1, 2, 3 ORDER BY 1, 2, 3;

\echo '=== OP5 PIVOT: rows = channel, columns = transaction type, cell = fraud rate in %'
-- Postgres has no PIVOT keyword; conditional aggregation (FILTER) turns row values into columns.
SELECT COALESCE(c.channel_name, '== ALL CHANNELS ==') AS channel,
       ROUND(100.0 * AVG(f.is_fraud) FILTER (WHERE ty.type_name = 'CASH_IN'),  3) AS "CASH_IN",
       ROUND(100.0 * AVG(f.is_fraud) FILTER (WHERE ty.type_name = 'CASH_OUT'), 3) AS "CASH_OUT",
       ROUND(100.0 * AVG(f.is_fraud) FILTER (WHERE ty.type_name = 'DEBIT'),    3) AS "DEBIT",
       ROUND(100.0 * AVG(f.is_fraud) FILTER (WHERE ty.type_name = 'PAYMENT'),  3) AS "PAYMENT",
       ROUND(100.0 * AVG(f.is_fraud) FILTER (WHERE ty.type_name = 'TRANSFER'), 3) AS "TRANSFER",
       ROUND(100.0 * AVG(f.is_fraud), 3)                                         AS "ALL TYPES"
FROM fact_transaction f
JOIN dim_type ty   USING (type_key)
JOIN dim_channel c USING (channel_key)
GROUP BY ROLLUP (c.channel_name)
ORDER BY c.channel_name NULLS LAST;
