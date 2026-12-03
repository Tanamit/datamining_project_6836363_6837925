-- Staging tables for the generated sources. Everything is kept as it arrives (dirty).
DROP TABLE IF EXISTS stg_channel_log_a, stg_channel_log_b, stg_branch_master, stg_holiday_calendar;

CREATE TABLE stg_channel_log_a (txn_id bigint, channel text, branch_id int);
CREATE TABLE stg_channel_log_b (txn_id bigint, txn_channel text, branch_code int);
CREATE TABLE stg_branch_master (
  branch_id int, branch_name text, region text, tier text, effective_date date);
CREATE TABLE stg_holiday_calendar (
  date date, holiday_name text, is_holiday boolean, is_weekend boolean, is_payday boolean);

\copy stg_channel_log_a FROM '/data/generated/channel_log_2025_12_a.csv' CSV HEADER
\copy stg_channel_log_b FROM '/data/generated/channel_log_2025_12_b.csv' CSV HEADER
\copy stg_holiday_calendar FROM '/data/generated/holiday_calendar.csv' CSV HEADER

-- JSON file is read inside the database container (the dw user is a superuser)
INSERT INTO stg_branch_master
SELECT (j->>'branch_id')::int, j->>'branch_name', j->>'region', j->>'tier',
       (j->>'effective_date')::date
FROM jsonb_array_elements(pg_read_file('/data/generated/branch_master.json')::jsonb) AS j;

\echo '--- row counts'
SELECT 'stg_channel_log_a' AS tbl, COUNT(*) FROM stg_channel_log_a
UNION ALL SELECT 'stg_channel_log_b', COUNT(*) FROM stg_channel_log_b
UNION ALL SELECT 'stg_branch_master', COUNT(*) FROM stg_branch_master
UNION ALL SELECT 'stg_holiday_calendar', COUNT(*) FROM stg_holiday_calendar;
