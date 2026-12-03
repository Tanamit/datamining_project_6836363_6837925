-- 05_olap_queries.sql
-- Five benchmark OLAP queries, one per user use case. Run against the warehouse built by 08_etl.sql.
--
-- Tables used (as built):
--   fact_transaction(txn_id, time_key, type_key, channel_key, branch_key, amount,
--                    is_fraud, is_flagged_fraud, ...)
--   dim_time(time_key = step, week_start, hour_of_day, period_of_day, ...)
--   dim_type(type_key, type_name)   dim_channel(channel_key, channel_name)
--   dim_branch(branch_key, branch_id, branch_name, region, tier, valid_from, valid_to, is_current)  -- SCD Type 2
-- fact_transaction.branch_key points to the branch VERSION valid at transaction time,
-- so grouping by dim_branch.region gives the region the branch had then.
-- branch_key 0 is the UNKNOWN branch (orphan branch ids); Q2 and Q3 leave it out because
-- it is not a real branch.
-- Run:  docker exec -i dw_postgres psql -U dw -d dw -f /sql/05_olap_queries.sql

\pset pager off
SET work_mem = '256MB';
SET jit = off;

\echo '=== Q1 Fraud analyst: fraud rate by type x channel x hour (CUBE) ==='
SELECT
  CASE WHEN GROUPING(dt.type_name)    = 1 THEN 'ALL' ELSE dt.type_name    END AS txn_type,
  CASE WHEN GROUPING(dc.channel_name) = 1 THEN 'ALL' ELSE dc.channel_name END AS channel,
  CASE WHEN GROUPING(t.hour_of_day)   = 1 THEN 'ALL' ELSE t.hour_of_day::text END AS hour_of_day,
  COUNT(*)                                         AS txns,
  SUM(f.is_fraud)                                  AS fraud_txns,
  ROUND(100.0 * SUM(f.is_fraud) / COUNT(*), 4)     AS fraud_pct
FROM fact_transaction f
JOIN dim_type    dt USING (type_key)
JOIN dim_channel dc USING (channel_key)
JOIN dim_time    t  USING (time_key)
GROUP BY CUBE (dt.type_name, dc.channel_name, t.hour_of_day)
ORDER BY txn_type, channel, hour_of_day;

\echo '=== Q2 Fraud analyst: 6-hour rolling fraud rate per branch, last 48 hours ==='
WITH hourly AS (
  SELECT b.branch_id, t.step,
         COUNT(*)        AS txns,
         SUM(f.is_fraud) AS fraud
  FROM fact_transaction f
  JOIN dim_branch b USING (branch_key)
  JOIN dim_time   t USING (time_key)
  WHERE f.time_key BETWEEN 696 AND 743        -- parameter: the monitoring window (time_key = step)
    AND f.branch_key <> 0                     -- skip the UNKNOWN branch
  GROUP BY b.branch_id, t.step
),
rolling AS (
  SELECT branch_id, step,
         SUM(txns)  OVER w AS txns_6h,
         SUM(fraud) OVER w AS fraud_6h
  FROM hourly
  WINDOW w AS (PARTITION BY branch_id ORDER BY step
               RANGE BETWEEN 5 PRECEDING AND CURRENT ROW)
)
SELECT branch_id, step, txns_6h, fraud_6h,
       ROUND(100.0 * fraud_6h / txns_6h, 3) AS fraud_pct_6h
FROM rolling
WHERE fraud_6h >= 2 AND txns_6h >= 5      -- alert rule: at least 2 frauds among at least 5 transactions
                                            -- (a plain "2 of 2 = 100%" row is noise, not a signal)
ORDER BY fraud_6h DESC, fraud_pct_6h DESC, branch_id, step
LIMIT 50;

\echo '=== Q3 Compliance officer: top 10 branches by fraud amount per week ==='
WITH weekly AS (
  SELECT t.week_start, b.region, b.branch_id, b.branch_name,
         COUNT(*)      AS fraud_txns,
         SUM(f.amount) AS fraud_amount
  FROM fact_transaction f
  JOIN dim_branch b USING (branch_key)
  JOIN dim_time   t USING (time_key)
  WHERE f.is_fraud = 1
    AND f.branch_key <> 0                     -- skip the UNKNOWN branch
  GROUP BY t.week_start, b.region, b.branch_id, b.branch_name
),
ranked AS (
  SELECT *,
         RANK() OVER (PARTITION BY week_start ORDER BY fraud_amount DESC) AS rnk,
         SUM(fraud_amount) OVER (PARTITION BY week_start, region)         AS region_fraud_amount
  FROM weekly
)
SELECT week_start, rnk, region, branch_name, fraud_txns, fraud_amount, region_fraud_amount
FROM ranked
WHERE rnk <= 10
ORDER BY week_start, rnk;

\echo '=== Q4 Compliance officer: platform flag precision/recall by week and type ==='
WITH counts AS (
  SELECT t.week_start, dt.type_name,
         COUNT(*) FILTER (WHERE f.is_flagged_fraud = 1 AND f.is_fraud = 1) AS tp,
         COUNT(*) FILTER (WHERE f.is_flagged_fraud = 1 AND f.is_fraud = 0) AS fp,
         COUNT(*) FILTER (WHERE f.is_flagged_fraud = 0 AND f.is_fraud = 1) AS fn
  FROM fact_transaction f
  JOIN dim_type dt USING (type_key)
  JOIN dim_time t  USING (time_key)
  GROUP BY t.week_start, dt.type_name
)
SELECT week_start, type_name, tp, fp, fn,
       ROUND(100.0 * tp / NULLIF(tp + fp, 0), 2) AS precision_pct,
       ROUND(100.0 * tp / NULLIF(tp + fn, 0), 2) AS recall_pct,
       SUM(tp) OVER (PARTITION BY type_name ORDER BY week_start) AS cum_caught,
       SUM(fn) OVER (PARTITION BY type_name ORDER BY week_start) AS cum_missed
FROM counts
ORDER BY type_name, week_start;

\echo '=== Q5 Risk manager: fraud rate by time of day, with lift vs the type average ==='
-- Why time of day and not holidays: fraud count per hour is roughly constant while normal
-- volume swings, so the fraud RATE moves with the volume. Period of day shows that effect.
WITH base AS (
  SELECT dt.type_name, t.period_of_day,
         COUNT(*)        AS txns,
         SUM(f.is_fraud) AS fraud
  FROM fact_transaction f
  JOIN dim_type dt USING (type_key)
  JOIN dim_time t  USING (time_key)
  WHERE dt.type_name IN ('TRANSFER', 'CASH_OUT')   -- the only types that contain fraud
  GROUP BY dt.type_name, t.period_of_day
)
SELECT type_name, period_of_day, txns, fraud,
       ROUND(100.0 * fraud / txns, 4) AS fraud_pct,
       ROUND( (fraud::numeric / txns)
              / NULLIF(SUM(fraud) OVER (PARTITION BY type_name)::numeric
                       / SUM(txns) OVER (PARTITION BY type_name), 0), 2) AS lift_vs_type_avg
FROM base
ORDER BY type_name,
         CASE period_of_day WHEN 'night' THEN 1 WHEN 'morning' THEN 2 WHEN 'afternoon' THEN 3 ELSE 4 END;
