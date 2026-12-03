-- 09_dq_scorecard.sql : data quality before vs after cleaning, scored against the generator's ground truth
-- found_before = measured on the staging tables, expected = injected by generate_sources.py,
-- after = measured on the warehouse tables.
\pset pager off
WITH gt AS (SELECT doc FROM dq_ground_truth),
raw AS (
    SELECT txn_id, channel, branch_id FROM stg_channel_log_a
    UNION ALL
    SELECT txn_id, txn_channel, branch_code FROM stg_channel_log_b
),
dedup AS (
    SELECT txn_id, channel, branch_id FROM stg_channel_log_a
    UNION
    SELECT txn_id, txn_channel, branch_code FROM stg_channel_log_b
),
m AS (
    SELECT 'duplicate rows (exact copies, across both files)'::text AS metric,
           (SELECT COUNT(*) FROM raw) - (SELECT COUNT(*) FROM dedup)                      AS found_before,
           (SELECT (doc->'injected_unique'->>'duplicate_rows_added')::bigint FROM gt)     AS expected,
           (SELECT COUNT(*) - COUNT(DISTINCT txn_id) FROM stg_channel_clean)              AS after_clean
    UNION ALL
    SELECT 'channel is null',
           (SELECT COUNT(*) FROM dedup WHERE channel IS NULL),
           (SELECT (doc->'injected_unique'->>'null_channel')::bigint FROM gt),
           (SELECT COUNT(*) FROM fact_transaction f JOIN dim_channel c USING (channel_key)
             WHERE c.channel_name IS NULL)
    UNION ALL
    SELECT 'channel in lowercase',
           (SELECT COUNT(*) FROM dedup WHERE channel <> UPPER(channel)),
           (SELECT (doc->'injected_unique'->>'lowercase_channel')::bigint FROM gt),
           (SELECT COUNT(*) FROM dim_channel WHERE channel_name <> UPPER(channel_name))
    UNION ALL
    SELECT 'branch_id not in branch master (orphan)',
           (SELECT COUNT(*) FROM dedup d WHERE NOT EXISTS (SELECT 1 FROM stg_branch_master b WHERE b.branch_id = d.branch_id)),
           (SELECT (doc->'injected_unique'->>'orphan_branch_id')::bigint FROM gt),
           (SELECT COUNT(*) FROM fact_transaction WHERE branch_key IS NULL)     -- 0 = all mapped (to the UNKNOWN branch)
    UNION ALL
    SELECT 'region spelled in lowercase (branch master)',
           (SELECT COUNT(*) FROM stg_branch_master WHERE region <> INITCAP(region)),
           (SELECT (doc->'branch_master'->>'lowercase_region_rows')::bigint FROM gt),
           (SELECT COUNT(*) FROM dim_branch WHERE region <> INITCAP(region))
    UNION ALL
    SELECT 'branches with 2 versions (SCD2 history)',
           (SELECT COUNT(*) FROM (SELECT branch_id FROM stg_branch_master GROUP BY 1 HAVING COUNT(*) > 1) x),
           (SELECT (doc->'branch_master'->>'branches_with_region_change')::bigint FROM gt),
           (SELECT COUNT(*) FROM (SELECT branch_id FROM dim_branch WHERE branch_id > 0 GROUP BY 1 HAVING COUNT(*) > 1) x)
    UNION ALL
    SELECT 'branches with exactly one current version (should be 500)',
           NULL, 500,
           (SELECT COUNT(*) FROM (SELECT branch_id FROM dim_branch WHERE branch_id > 0 AND is_current GROUP BY 1 HAVING COUNT(*) = 1) x)
    UNION ALL
    SELECT 'SCD2 versions overlapping in time (should be 0)',
           NULL, 0,
           (SELECT COUNT(*) FROM dim_branch a JOIN dim_branch b
              ON a.branch_id = b.branch_id AND a.branch_key < b.branch_key
             AND a.valid_from <= b.valid_to AND b.valid_from <= a.valid_to WHERE a.branch_id > 0)
    UNION ALL
    SELECT 'PaySim rows with no channel-log row (should be 0)',
           (SELECT COUNT(*) FROM paysim_raw p WHERE NOT EXISTS (SELECT 1 FROM stg_channel_clean c WHERE c.txn_id = p.txn_id)),
           0,
           (SELECT COUNT(*) FROM fact_transaction f JOIN dim_channel c USING (channel_key) WHERE c.channel_name = 'UNKNOWN')
             - (SELECT (doc->'injected_unique'->>'null_channel')::bigint FROM gt)
)
SELECT metric, found_before, expected, after_clean,
       CASE WHEN expected IS NULL THEN '-'
            WHEN found_before IS NULL THEN CASE WHEN after_clean = expected THEN 'PASS' ELSE 'CHECK' END
            WHEN found_before = expected THEN 'PASS' ELSE 'CHECK' END AS detected_all
FROM m;

\echo '--- not errors, but flagged for the model: balance arithmetic does not hold (kept, never deleted)'
SELECT dt.type_name, COUNT(*) AS n,
       COUNT(*) FILTER (WHERE NOT f.balance_consistent) AS balance_inconsistent,
       ROUND(100.0 * COUNT(*) FILTER (WHERE NOT f.balance_consistent) / COUNT(*), 1) AS pct
FROM fact_transaction f JOIN dim_type dt USING (type_key)
GROUP BY 1 ORDER BY 1;
