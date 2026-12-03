-- 10_indexes.sql : indexes on fact_transaction for the benchmark (configuration B).
-- Safe to run more than once. Each index is chosen for specific queries (see 05_olap_queries.sql):
--   ix_fact_time   Q2  filters a time range (time_key 696..743) and needs branch_key, is_fraud
--   ix_fact_fraud  Q3  only looks at fraud rows (about 8 thousand of 6.36 million): a PARTIAL index
-- Q1, Q4 and Q5 read a large share of the table, so an index is not expected to help them;
-- the benchmark shows whether that holds.
DROP INDEX IF EXISTS ix_fact_time, ix_fact_fraud;

CREATE INDEX ix_fact_time  ON fact_transaction (time_key) INCLUDE (branch_key, is_fraud);
CREATE INDEX ix_fact_fraud ON fact_transaction (time_key, branch_key) INCLUDE (amount) WHERE is_fraud = 1;

-- Index-only scans need the visibility map, which VACUUM builds.
VACUUM (ANALYZE) fact_transaction;
