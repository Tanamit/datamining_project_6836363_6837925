-- 12_demo_counts.sql : row counts after ETL (live demo step 2)
-- Expected: fact 6,362,620 / dim_time 743 / dim_type 5 / dim_channel 5 / dim_branch 601 / frauds 8,213
\pset pager off
SELECT table_name, rows FROM (
            SELECT 1 AS ord, 'paysim_raw (source)' AS table_name, COUNT(*) AS rows FROM paysim_raw
  UNION ALL SELECT 2, 'fact_transaction',   COUNT(*)      FROM fact_transaction
  UNION ALL SELECT 3, 'fraud rows in fact', SUM(is_fraud) FROM fact_transaction
  UNION ALL SELECT 4, 'dim_time',           COUNT(*)      FROM dim_time
  UNION ALL SELECT 5, 'dim_type',           COUNT(*)      FROM dim_type
  UNION ALL SELECT 6, 'dim_channel',        COUNT(*)      FROM dim_channel
  UNION ALL SELECT 7, 'dim_branch',         COUNT(*)      FROM dim_branch
) x ORDER BY ord;
