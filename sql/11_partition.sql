-- 11_partition.sql : copy of fact_transaction partitioned by week (configuration C).
-- The copy lives in schema "part" under the SAME table name, so the 5 queries run unchanged
-- when search_path = part, public. The original table in schema public is not touched.
-- time_key = step, step 1 = Monday 2025-12-01 00:00, so each partition is exactly one week (168 hours).
-- Needs about 2 GB of extra disk. To remove it later:  DROP SCHEMA part CASCADE;
DROP SCHEMA IF EXISTS part CASCADE;
CREATE SCHEMA part;

CREATE TABLE part.fact_transaction (LIKE public.fact_transaction INCLUDING DEFAULTS)
    PARTITION BY RANGE (time_key);
ALTER TABLE part.fact_transaction ADD PRIMARY KEY (txn_id, time_key);   -- the key must include the partition column

CREATE TABLE part.fact_transaction_w1 PARTITION OF part.fact_transaction FOR VALUES FROM (1)   TO (169);
CREATE TABLE part.fact_transaction_w2 PARTITION OF part.fact_transaction FOR VALUES FROM (169) TO (337);
CREATE TABLE part.fact_transaction_w3 PARTITION OF part.fact_transaction FOR VALUES FROM (337) TO (505);
CREATE TABLE part.fact_transaction_w4 PARTITION OF part.fact_transaction FOR VALUES FROM (505) TO (673);
CREATE TABLE part.fact_transaction_w5 PARTITION OF part.fact_transaction FOR VALUES FROM (673) TO (744);

INSERT INTO part.fact_transaction SELECT * FROM public.fact_transaction;

-- Same indexes as configuration B, created on the parent (PostgreSQL builds one per partition).
CREATE INDEX ix_fact_time  ON part.fact_transaction (time_key) INCLUDE (branch_key, is_fraud);
CREATE INDEX ix_fact_fraud ON part.fact_transaction (time_key, branch_key) INCLUDE (amount) WHERE is_fraud = 1;

VACUUM (ANALYZE) part.fact_transaction;
-- No foreign keys on this copy: it exists only for the benchmark.
