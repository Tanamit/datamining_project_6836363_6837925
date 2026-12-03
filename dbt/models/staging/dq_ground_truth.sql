-- what generate_sources.py injected; used by sql/09_dq_scorecard.sql to score the cleaning
select pg_read_file('/data/generated/dq_ground_truth.json')::jsonb as doc
