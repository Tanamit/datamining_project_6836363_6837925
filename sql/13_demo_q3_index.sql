-- 13_demo_q3_index.sql : Q3 without and with indexes (live demo step 4)
-- Runs Q3 twice with EXPLAIN ANALYZE. Look at the line "Execution Time" in each part.
-- Benchmark medians: about 256 ms without indexes, about 7 ms with indexes (your machine may differ).
-- At the end the indexes exist again, so the database is left as configuration B.
\pset pager off
SET work_mem = '256MB';
SET jit = off;

\echo '================ PART 1: NO INDEXES (configuration A) ================'
DROP INDEX IF EXISTS ix_fact_time, ix_fact_fraud;

EXPLAIN (ANALYZE, COSTS OFF, BUFFERS OFF)
WITH weekly AS (
  SELECT t.week_start, b.region, b.branch_id, b.branch_name,
         COUNT(*) AS fraud_txns, SUM(f.amount) AS fraud_amount
  FROM fact_transaction f
  JOIN dim_branch b USING (branch_key)
  JOIN dim_time   t USING (time_key)
  WHERE f.is_fraud = 1 AND f.branch_key <> 0
  GROUP BY t.week_start, b.region, b.branch_id, b.branch_name
),
ranked AS (
  SELECT *, RANK() OVER (PARTITION BY week_start ORDER BY fraud_amount DESC) AS rnk,
         SUM(fraud_amount) OVER (PARTITION BY week_start, region) AS region_fraud_amount
  FROM weekly
)
SELECT week_start, rnk, region, branch_name, fraud_txns, fraud_amount, region_fraud_amount
FROM ranked WHERE rnk <= 10 ORDER BY week_start, rnk;

\echo '================ building indexes (10_indexes.sql), takes a short while ================'
\i /sql/10_indexes.sql

\echo '================ PART 2: WITH INDEXES (configuration B) ================'
EXPLAIN (ANALYZE, COSTS OFF, BUFFERS OFF)
WITH weekly AS (
  SELECT t.week_start, b.region, b.branch_id, b.branch_name,
         COUNT(*) AS fraud_txns, SUM(f.amount) AS fraud_amount
  FROM fact_transaction f
  JOIN dim_branch b USING (branch_key)
  JOIN dim_time   t USING (time_key)
  WHERE f.is_fraud = 1 AND f.branch_key <> 0
  GROUP BY t.week_start, b.region, b.branch_id, b.branch_name
),
ranked AS (
  SELECT *, RANK() OVER (PARTITION BY week_start ORDER BY fraud_amount DESC) AS rnk,
         SUM(fraud_amount) OVER (PARTITION BY week_start, region) AS region_fraud_amount
  FROM weekly
)
SELECT week_start, rnk, region, branch_name, fraud_txns, fraud_amount, region_fraud_amount
FROM ranked WHERE rnk <= 10 ORDER BY week_start, rnk;
