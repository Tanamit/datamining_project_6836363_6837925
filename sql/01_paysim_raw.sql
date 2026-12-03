-- 01_paysim_raw.sql : create the raw PaySim table and load the CSV (no constraints on purpose,
-- so ETL can count problems instead of the load failing). txn_id = row number in the CSV.
\set ON_ERROR_STOP on
\timing on
DROP TABLE IF EXISTS paysim_raw CASCADE;
CREATE TABLE paysim_raw (
  txn_id          bigint GENERATED ALWAYS AS IDENTITY,
  step            int,
  type            text,
  amount          numeric(14,2),
  nameorig        text,
  oldbalanceorg   numeric(14,2),
  newbalanceorig  numeric(14,2),
  namedest        text,
  oldbalancedest  numeric(14,2),
  newbalancedest  numeric(14,2),
  isfraud         smallint,
  isflaggedfraud  smallint
);
\copy paysim_raw (step,type,amount,nameorig,oldbalanceorg,newbalanceorig,namedest,oldbalancedest,newbalancedest,isfraud,isflaggedfraud) FROM '/data/PS_20174392719_1491204439457_log.csv' CSV HEADER
-- Expect 6362620 rows, 8213 frauds, first amounts 9839.64, 1864.28, 181.00
SELECT COUNT(*) AS rows, SUM(isfraud) AS frauds FROM paysim_raw;
SELECT txn_id, step, type, amount FROM paysim_raw ORDER BY txn_id LIMIT 3;
